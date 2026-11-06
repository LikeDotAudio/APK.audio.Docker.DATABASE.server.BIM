# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The Symbols seed sync fills only what a part lacks, marks it unverified, and is idempotent."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "importers"))
import sync_symbols_seeds as S  # noqa: E402
from bim.part import dumps, normalise  # noqa: E402

GOOD = {"divId": "DIV-A50000001", "manufacturer": "Acme Pro", "modelNumber": "RX-100", "description": "A receiver",
        "pr_argo": {"device": {"name": "RX-100", "Diversified_mneumonic": "AMP"},
                    "blocks": [{"block_class": "AUDIO-IN", "members": [
                        {"label": "IN", "direction": "input", "connector": {"type": "XLR", "count": 2}, "ports": ["1", "2"]}]}],
                    "physical_properties": {"dimensions": {"height": {"value": 1, "unit": "RU"}, "depth": {"value": 300, "unit": "mm"}},
                                            "weight": {"value": 2, "unit": "kg"}}}}
FAILED = {"divId": "DIV-A50000002", "manufacturer": "Acme Pro", "modelNumber": "RX-200", "description": "A box",
          "pr_argo": {"device": {"error": "not an AV device"}, "blocks": [{"block_class": "X", "members": [
              {"label": "IN", "direction": "input", "connector": {"type": "XLR", "count": 1}}]}]}}


class SeedSync(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.lib, self.seeds = root / "library", root / "Seeds"
        (self.lib / "acme-pro").mkdir(parents=True)
        (self.seeds / "Acme Pro").mkdir(parents=True)
        (self.lib / "acme-pro" / "_maker.json").write_text(json.dumps({"id": "acme-pro", "name": "Acme Pro"}))
        stub = normalise({"id": "acme-pro/rx-100", "maker": "acme-pro", "manufacturer": "Acme Pro", "model": "RX-100",
                          "description": "A receiver", "category": "Other", "sources": ["symbols-stub"]})
        (self.lib / "acme-pro" / "rx-100.bim.json").write_text(dumps(stub))
        for d in (GOOD, FAILED):
            (self.seeds / "Acme Pro" / f"{d['divId']}.json").write_text(json.dumps(d))

    def tearDown(self):
        self.tmp.cleanup()

    def part(self, model):
        return json.loads((self.lib / "acme-pro" / f"{model}.bim.json").read_text())

    def test_fills_a_stub_marks_it_seeded_and_creates_the_missing(self):
        S.sync(str(self.seeds), str(self.lib))
        p = self.part("rx-100")
        self.assertEqual(p["stage"], "seeded")
        self.assertEqual(p["seeded"]["from"], "symbols-seed (AI-enriched 2026-01)")
        self.assertEqual(p["seeded"]["fields"], ["category", "class", "physical", "ports"])
        self.assertEqual((p["category"], p["physical"]["rack_units"], p["ports"][0]["count"]), ("Audio", 1, 2))
        self.assertIn("symbols-seed", p["sources"])
        self.assertNotIn("DIV-A5", json.dumps(p))                     # the allowlist keeps the divId out
        failed = self.part("rx-200")
        self.assertEqual(failed["stage"], "stub")                       # a failed enrichment gives no ports
        self.assertNotIn("ports", failed)

    def test_a_rerun_changes_nothing(self):
        S.sync(str(self.seeds), str(self.lib))
        before = {f: f.read_bytes() for f in self.lib.rglob("*.json")}
        tally, _ = S.sync(str(self.seeds), str(self.lib))
        self.assertEqual({f: f.read_bytes() for f in self.lib.rglob("*.json")}, before)
        self.assertNotIn("filled", tally)
        self.assertNotIn("created", tally)

    def test_an_edited_or_maker_declared_part_is_never_touched(self):
        for src in ("edited", "maker-page"):
            stub = normalise({"id": "acme-pro/rx-100", "maker": "acme-pro", "manufacturer": "Acme Pro", "model": "RX-100",
                              "category": "Other", "sources": [src]})
            (self.lib / "acme-pro" / "rx-100.bim.json").write_text(dumps(stub))
            S.sync(str(self.seeds), str(self.lib))
            self.assertEqual(self.part("rx-100"), stub)

    def test_relabel_marks_corpus_only_parts_seeded_and_spares_the_rest(self):
        ports = [{"group": "IN", "side": "input", "count": 1}]
        for model, src in (("rx-300", ["symbols"]), ("rx-400", ["manual", "symbols"])):
            (self.lib / "acme-pro" / f"{model}.bim.json").write_text(dumps(normalise(
                {"id": f"acme-pro/{model}", "maker": "acme-pro", "manufacturer": "Acme Pro", "model": model.upper(),
                 "category": "Audio", "ports": ports, "sources": src})))
        self.assertEqual(self.part("rx-300")["stage"], "declared")
        S.relabel(str(self.lib))
        self.assertEqual(self.part("rx-300")["stage"], "seeded")
        self.assertEqual(self.part("rx-300")["seeded"]["fields"], ["ports"])
        self.assertEqual(self.part("rx-400")["stage"], "declared")      # a manual stated it
        self.assertEqual(S.relabel(str(self.lib)).get("seeded -> seeded", 0), 0)   # idempotent
        self.assertNotIn("declared -> seeded", S.relabel(str(self.lib)))

if __name__ == "__main__":
    unittest.main()
