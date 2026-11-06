# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""power-3 (ROAD-3582): bim/rollup.py gives exactly what contracts/src/ifc/rollup.ts gives, case for case
(contracts/vectors/ifc/rollup.json — add cases there)."""
import json
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
from bim import rollup as R  # noqa: E402


def _vectors():
    for up in Path(__file__).resolve().parents:
        v = up / "contracts" / "vectors" / "ifc" / "rollup.json"
        if v.is_file():
            return json.loads(v.read_text(encoding="utf-8"))
    return None


VECTORS = _vectors()


@unittest.skipUnless(VECTORS, "contracts/vectors/ifc/rollup.json not found above this checkout")
class Vectors(unittest.TestCase):
    def test_every_case(self):
        self.assertGreater(len(VECTORS["cases"]), 20)
        for c in VECTORS["cases"]:
            with self.subTest(c["name"]):
                self.assertEqual(c["expect"], R.rollup(c["node"]))


class Rules(unittest.TestCase):
    def test_declared_kit_total_wins(self):
        self.assertEqual(50.5, R.rollup({"weightKg": 50.5, "parts": [{"weightKg": 38.5}, {"weightKg": 12}]})["weightKg"])
        self.assertEqual(50.5, R.rollup({"parts": [{"weightKg": 38.5}, {"weightKg": 12}]})["weightKg"])

    def test_round_like_javascript(self):
        self.assertEqual(0.003, R.r3(0.0025))     # Math.round rounds half up; round() would give 0.002
        self.assertEqual(0.3, R.total([0.1, 0.2])["value"])

    def test_unknown_is_never_zero(self):
        self.assertIsNone(R.rollup({"parts": [{}, {}]})["weightKg"])
        self.assertEqual(0, R.total([])["value"])


if __name__ == "__main__":
    unittest.main()
