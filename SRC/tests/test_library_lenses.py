# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The library's lenses (ROAD-3573) and the snapshot's search words (ROAD-3578): every
lens is the same filtered result shaped by BIM, its aggregates counted over the whole
result, and the snapshot finds what the live index finds.

    python3 -m pytest PODS/POD.database/DATABASE.server.BIM/SRC/tests/test_library_lenses.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import lenses as LZ  # noqa: E402
from bim import libraryapp as A  # noqa: E402
from bim.store import Library  # noqa: E402
from test_library_app import write  # noqa: E402


class Lenses(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "library"
        root.mkdir()
        for i in range(12):
            write(root, "keysight", f"344{i:02d}A", "Test & Measurement", **{"class": "DMM"},
                  ports=[{"group": "HI", "side": "input", "domain": "signal", "connector": "banana", "count": 2},
                         {"group": "GPIB", "side": "bidirectional", "domain": "control", "connector": "IEEE-488"}],
                  physical={"rack_units": 2, "width_mm": 212, "height_mm": 88} if i % 3 == 0 else {},
                  model_aka=[f"HP{i}"])
        write(root, "acme", "Mixer 8", "Audio", **{"class": "Mixer"}, seeded={"fields": ["ports"]}, sources=["symbols-seed"],
              ports=[{"group": "OUT", "side": "output", "domain": "audio", "connector": "XLR", "count": 8}],
              power={"watts": 40}, description="an eight channel desk with dante")
        write(root, "acme", "Box", "Audio", stage="stub")                 # not in the library's stages
        self.lib = Library(root)

    def tearDown(self):
        self.tmp.cleanup()

    def body(self, **q):
        return A.search_body(self.lib, {k: str(v) for k, v in q.items()})

    def test_blocks_is_unchanged_and_every_lens_is_the_same_result(self):
        base = self.body(q="keysight", per=5)
        self.assertEqual(base["view"], "blocks")
        self.assertIn("ports", base["parts"][0])
        for view in ("table", "cards", "connectors", "rack", "quality"):
            r = self.body(q="keysight", per=5, view=view)
            self.assertEqual((r["total"], r["view"]), (12, view), view)
            self.assertEqual([p["id"] for p in r["parts"]], [p["id"] for p in base["parts"]], f"{view}: same page, same order")
            self.assertEqual(r["facets"]["category"], base["facets"]["category"], f"{view}: same facets")

    def test_table_rows_carry_ports_by_side_ru_and_connectors(self):
        row = next(p for p in self.body(view="table", per=50)["parts"] if p["id"] == "keysight/34400a")
        self.assertEqual(row["sides"], {"in": 2, "out": 0, "control": 1, "power": 0})
        self.assertEqual((row["rack_units"], row["connectors"]), (2, {"BANANA": 2, "GPIB": 1}))   # canonical ids (bim/connectors.py)

    def test_connectors_rack_and_quality_are_counted_over_the_whole_result(self):
        m = self.body(view="connectors", per=1)["matrix"]
        self.assertEqual({c["connector"]: c["parts"] for c in m["columns"]}, {"BANANA": 12, "GPIB": 12, "XLR3": 1})
        self.assertEqual(next(c for c in m["columns"] if c["connector"] == "XLR3")["ports"], 8)
        rack = self.body(view="rack", per=1)["rack"]
        self.assertEqual((rack["racked"], rack["unracked"], rack["ru_total"]), (4, 9, 8))
        q = {f["field"]: f for f in self.body(view="quality", per=1)["quality"]["fields"]}
        self.assertEqual((q["ports"]["declared"], q["ports"]["seeded"], q["ports"]["missing"]), (12, 1, 0))
        self.assertEqual((q["rack_units"]["declared"], q["rack_units"]["missing"]), (4, 9))
        self.assertEqual((q["power"]["seeded"], q["power"]["declared"]), (1, 0), "a seeded part's field counts as seeded")
        filtered = self.body(view="connectors", per=1, f_connector="XLR3")
        self.assertEqual(filtered["total"], 1, "a matrix cell is the drawer's connector filter")

    def test_compare_aligns_the_pinned_parts_ports(self):
        r = self.body(view="compare", ids="keysight/34400a,acme/mixer-8,nope/none")
        self.assertEqual([p["id"] for p in r["parts"]], ["keysight/34400a", "acme/mixer-8"])
        self.assertEqual(r["parts"][0]["ports"][0]["connector"], "BANANA")

    def test_the_snapshot_finds_what_the_live_index_finds(self):
        hay = {}
        recs = {pid: LZ.snapshot_record(self.lib, p, hay) for pid, p in self.lib.parts.items()}
        offline = lambda p: " ".join([p["id"], p.get("manufacturer", ""), p.get("model", ""), p.get("name", ""),
                                      p.get("class", ""), p.get("category", ""), hay.get(p["id"], "")]).lower()
        for q in ("keysight 344", "hp3", "banana", "ieee-488", "dante", "xlr", "gpib", "eight desk", "mixer"):
            words = q.split()
            live = {pid for pid in self.lib.parts if all(w in self.lib.hay[pid] for w in words)}
            snap = {pid for pid, r in recs.items() if all(w in offline(r) for w in words)}
            self.assertEqual(snap, live, q)
        mixer = recs["acme/mixer-8"]
        self.assertEqual((mixer["w"], mixer["ports"][0]["connector"]), (40, "XLR3"))
        self.assertIn("p", mixer["has"])


class ConnectorVocabulary(unittest.TestCase):
    """GET /api/bim/connectors: the closed connector vocabulary, or a 404 that says why (ROAD-3587)."""

    def test_served_when_vendored_and_says_why_when_not(self):
        was = A.CONNECTORS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                A.CONNECTORS = Path(tmp) / "connectors.json"
                self.assertIsNone(A.connectors_body())
                A.CONNECTORS.write_text(json.dumps({"schema": "apk.ifc.connectors/1", "connectors": [{"id": "XLR3-M"}]}))
                self.assertEqual(A.connectors_body()["connectors"][0]["id"], "XLR3-M")
        finally:
            A.CONNECTORS = was


if __name__ == "__main__":
    unittest.main()
