# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The CAD's concepts become BIM entries (ROAD-3587 step 2): valid parts, found by the library's
search, with everything the CAD needs to draw the same symbol in ext.cad."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import part as P  # noqa: E402
from bim.store import Library  # noqa: E402
from importers import import_cad_catalog as I  # noqa: E402

CATALOG = {"math": [{"id": "math.add", "name": "MATH_ADD", "description": "A + B", "size": {"w": 1, "h": 1},
                     "glyph": [[{"x": 0, "y": 0}, {"x": 1, "y": 1}]],
                     "ports": [{"id": "A", "side": "input", "domain": "numeric"}, {"id": "SUM", "side": "output", "domain": "numeric"},
                               {"id": "PWR", "side": "power"}]}],
           "adapter": [{"id": "adapter.st2110_gateway", "name": "ST2110_GW", "size": {"w": 2, "h": 1}, "glyph": [],
                        "ports": [{"id": "IN", "side": "input", "domain": "video"}, {"id": "CLK", "side": "control", "domain": "clock"}]}]}


class CadCatalog(unittest.TestCase):
    def test_each_definition_is_a_valid_searchable_concept(self):
        with tempfile.TemporaryDirectory() as tmp:
            cat = Path(tmp) / "catalog.json"
            cat.write_text(json.dumps(CATALOG))
            I.main(["--catalog", str(cat), "--library", tmp])
            lib = Library(tmp)
            add = lib.get("concept/math-add")
            self.assertEqual(P.problems(add), [])
            self.assertEqual((add["category"], add["class"], add["stage"]), ("Concepts", "Concept · Math & Logic", "declared"))
            self.assertEqual([(p["side"], p["domain"], p.get("signal")) for p in add["ports"]],
                             [("input", "signal", "numeric"), ("output", "signal", "numeric"), ("supply", "power", None)])
            self.assertEqual(add["ext"]["cad"]["definition"], "math.add", "the CAD can draw the same symbol again")
            gw = lib.get("concept/adapter-st2110-gateway")
            self.assertEqual([(p["side"], p["domain"]) for p in gw["ports"]], [("input", "video"), ("connection", "clock")])
            hits = lib.library_search("st2110 gateway")
            self.assertEqual([p["id"] for p in hits["parts"]], ["concept/adapter-st2110-gateway"])


if __name__ == "__main__":
    unittest.main()
