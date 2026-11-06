# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""bim/network.py clean() against the contracts' golden vectors (contracts/vectors/bim_bench_systems.json,
the zod mirror contracts/src/bim-bench.ts, ROAD-3582): every valid row is stored exactly as written, every
invalid one is refused — so the server and the TypeScript schema cannot drift apart.

The vectors live in the root repository; outside the monorepo (this repo checked out alone) the test skips.

Run: python -I -m unittest discover -s SRC/tests -p test_bench_systems_vectors.py
"""
import json
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
from bim import network  # noqa: E402


def _vectors():
    for up in SRC.parents:
        p = up / "contracts" / "vectors" / "bim_bench_systems.json"
        if p.is_file():
            return json.loads(p.read_text("utf-8"))
    return None


VEC = _vectors()


def terminal(end):
    """Every {ref, pin} is a terminal here: the vectors test the plan's own rules, not the seed's pins."""
    return {"ref": end["ref"], "pin": end["pin"]} if end.get("ref") and end.get("pin") else None


@unittest.skipIf(VEC is None, "contracts/vectors/bim_bench_systems.json is not beside this checkout")
class Vectors(unittest.TestCase):
    def doc(self, sid):
        return {"systems": [dict(r) for r in VEC["context"] if r["id"] != sid]}

    def test_valid_rows_store_unchanged(self):
        for case in VEC["valid"]:
            row = dict(case["row"])
            sid = row.pop("id")
            with self.subTest(case["why"]):
                self.assertEqual(network.clean(sid, row, self.doc(sid), terminal), case["row"])

    def test_invalid_rows_are_refused(self):
        for case in VEC["invalid"]:
            row = dict(case["row"])
            sid = row.pop("id")
            with self.subTest(case["why"]):
                with self.assertRaises(ValueError):
                    network.clean(sid, row, self.doc(sid), terminal)


if __name__ == "__main__":
    unittest.main()
