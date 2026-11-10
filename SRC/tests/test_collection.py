# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""🃏 The library's Collection (ROAD-3574): what the bench owns — its boxes and the shelf's spares.

The shelf is the bench's (bench.json `shelf`), written by Bench.set_shelf through the same _save as a patch,
so each spare is an occurrence in bench.ifc (IfcGroup 'Shelf', not in the room) and the twin round-trips;
the search's view=collection counts it, its chips narrow it, and 8160 never writes it.

Run: python -I -m unittest discover -s SRC/tests -p test_collection.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
from bim import bench_ifc as B  # noqa: E402
from bim import lenses  # noqa: E402
from bim.bench import Bench  # noqa: E402
from bim.collection import Collection  # noqa: E402
from bim.store import Library  # noqa: E402

SEED = SRC / "bench" / "seed.bench.json"
LIB = None
PART = "keysight/34401a"


def library():
    global LIB
    if LIB is None:
        LIB = Library(SRC / "library")
        LIB.get("")
    return LIB


class Shelf(unittest.TestCase):
    def test_a_spare_is_an_occurrence_and_the_twin_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = Bench(library(), tmp, SEED)
            before = len(bench.doc["instances"])
            bench.set_shelf(PART, 2)
            state = json.loads(Path(tmp, "bench.json").read_text("utf-8"))
            twin = Path(tmp, "bench.ifc").read_text("utf-8")
            self.assertEqual(state["shelf"], {PART: 2})
            self.assertEqual(len(state["instances"]), before)          # a spare is never an instance
            self.assertEqual(twin, B.build(state, library()))
            self.assertEqual(B.bench_from_ifc(twin), state)
            self.assertEqual(B.unmapped(state), [])
            E = B.parse_minimal(twin)
            tags = sorted(e.args[7] for e in E.values() if str(e.args[7] if len(e.args) > 7 else "").startswith("shelf:"))
            self.assertEqual(tags, ["shelf:%s#1" % PART, "shelf:%s#2" % PART])
            shelf_group = [e for e in E.values() if e.type == "IFCGROUP" and e.args[2] == "Shelf"]
            self.assertEqual(len(shelf_group), 1)
            contained = [e for e in E.values() if e.type == "IFCRELCONTAINEDINSPATIALSTRUCTURE"]
            spares = {e.id for e in E.values() if str(e.args[7] if len(e.args) > 7 else "").startswith("shelf:")}
            self.assertFalse(spares & {o.id for r in contained for o in r.args[4]})   # stock, not in the room
            self.assertNotIn("shelf:", B.build(state, library(), kits=True))         # nor in the rig's BOM
            bench.set_shelf(PART, 0)
            state = json.loads(Path(tmp, "bench.json").read_text("utf-8"))
            self.assertNotIn("shelf", state)
            self.assertEqual(B.bench_from_ifc(Path(tmp, "bench.ifc").read_text("utf-8")), state)

    def test_a_bad_count_or_part_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = Bench(library(), tmp, SEED)
            with self.assertRaises(KeyError):
                bench.set_shelf("nobody/nothing", 1)
            for bad in (-1, 1000, "x", True, None, [1]):
                with self.assertRaises(ValueError, msg=bad):
                    bench.set_shelf(PART, bad)
            self.assertFalse(Path(tmp, "bench.json").exists())


class CollectionLens(unittest.TestCase):
    def test_counts_chips_and_owned_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = Bench(library(), tmp, SEED)
            col = Collection(library(), bench)
            on_bench = col.bench_counts().get(PART, 0)
            stamp = col.stamp()
            self.assertEqual(col.set_shelf(PART, 1), {"id": PART, "bench": on_bench, "shelf": 1, "owned": on_bench + 1,
                                                     "found": 0, "tier": "owned"})
            self.assertNotEqual(col.stamp(), stamp)                    # the socket's watch sees it
            r = lenses.search(library(), "34401a", view="collection", collection=col)
            c = r["collection"]
            self.assertEqual(c["chips"]["trade"], 1)
            self.assertEqual(r["parts"][0]["id"], PART)                # owned first
            self.assertEqual(r["parts"][0]["shelf"], 1)
            self.assertIn("hidden", c["team_needs"])
            trade = lenses.search(library(), "34401a", view="collection", collection=col, own="trade")
            self.assertEqual([p["id"] for p in trade["parts"]], [PART])
            self.assertEqual(trade["collection"]["chips"], c["chips"])  # the chips count the whole result
            missing = lenses.search(library(), "34401a", view="collection", collection=col, own="missing")
            self.assertNotIn(PART, [p["id"] for p in missing["parts"]])

    def test_three_tiers_owned_discovered_library(self):
        """Owned = declared (bench/shelf); discovered = found by the Discovery Engine, not declared; library = the rest."""
        class Found:
            def __init__(self, ids):
                self.ids = ids

            def listing(self, states, unidentified=False):
                return {"items": [{"part": {"id": i}, "state": "online"} for i in self.ids]}
        with tempfile.TemporaryDirectory() as tmp:
            lib = library()
            bench = Bench(lib, tmp, SEED)
            owned = next(iter(Collection(lib, bench).bench_counts()))
            other = next(pid for pid in lib.parts if pid not in Collection(lib, bench).bench_counts())
            bench.instances = Found([other, other, owned])
            col = Collection(lib, bench)
            counts = col.counts()
            self.assertEqual((counts[other]["tier"], counts[other]["found"], counts[other]["owned"]), ("discovered", 2, 0))
            self.assertEqual(counts[owned]["tier"], "owned")            # declared wins over found
            r = lenses.search(lib, "", view="collection", collection=col, per=500)
            t = r["collection"]["tiers"]
            self.assertEqual(t["owned"] + t["discovered"] + t["library"], r["collection"]["parts"])
            tiers = [p.get("tier", "library") for p in r["parts"]]
            self.assertEqual(tiers, sorted(tiers, key=("owned", "discovered", "library").index))   # owned, discovered, library
            only = lenses.search(lib, "", view="collection", collection=col, own="discovered", per=500)
            self.assertIn(other, [p["id"] for p in only["parts"]])
            self.assertTrue(all(p["tier"] == "discovered" for p in only["parts"]))


if __name__ == "__main__":
    unittest.main()
