# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import part as P  # noqa: E402
from bim.store import Library  # noqa: E402


class LibraryTree(unittest.TestCase):
    """Library Equipment's left rail and blocks (ROAD-3568)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        for maker, model, extra in [("acme", "a1", {"ports": [{"group": "IN", "side": "input", "count": 2, "connector": "XLR"}]}),
                                    ("acme", "a2", {"ports": [{"group": "OUT", "side": "output"}], "seeded": {"fields": ["ports"]}, "sources": ["symbols-seed"]}),
                                    ("zeta", "z1", {})]:
            (root / maker).mkdir(exist_ok=True)
            (root / maker / "_maker.json").write_text(json.dumps({"id": maker, "name": maker.title()}))
            part = {"id": f"{maker}/{model}", "maker": maker, "manufacturer": maker.title(), "model": model, "category": "Audio", **extra}
            (root / maker / f"{model}.bim.json").write_text(json.dumps(P.normalise(part)))
        self.lib = Library(root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_tree_counts_category_and_maker_and_leaves_stubs_out(self):
        stages = {p["id"]: p.get("stage") for p in self.lib.parts.values()}
        want = sum(1 for s in stages.values() if s in P.LIBRARY_STAGES)
        tree = self.lib.tree(P.LIBRARY_STAGES)
        self.assertEqual(tree["total"], want)
        audio = tree["categories"][0]
        self.assertEqual(audio["category"], "Audio")
        self.assertEqual(sum(m["count"] for m in audio["makers"]), audio["count"])
        self.assertNotIn("zeta", [m["maker"] for m in audio["makers"]], "a stub is not in the library view")

    def test_each_category_lists_its_kinds_with_a_sample_part(self):
        """📖 Catalog › Home's tiles: every kind once, counts adding up, a sample from the kind."""
        tree = self.lib.tree(P.LIBRARY_STAGES)
        for cat in tree["categories"]:
            self.assertEqual(sum(k["count"] for k in cat["classes"]), cat["count"])
            for k in cat["classes"]:
                sample = self.lib.get(k["sample"])
                self.assertEqual((sample.get("class") or ""), k["class"])
                self.assertIn("sample_ports", k)

    def test_a_block_is_what_the_cad_draws_and_nothing_heavier(self):
        b = P.block(self.lib.get("acme/a1"))
        # the connector rides along: the CAD draws each port's plug outside the block, named
        # (the owner, 2026-11-07: "i would like to see the connectors"); nothing heavier does
        self.assertEqual(b["ports"], [{"group": "IN", "side": "input", "connector": "XLR3", "count": 2}])   # "XLR" read to its vocabulary id
        self.assertNotIn("connector_as_declared", b["ports"][0])
        self.assertEqual(b["id"], "acme/a1")


    def test_a_port_with_no_connector_takes_the_librarys_best_guess_marked_as_one(self):
        # the owner, 2026-11-07: "look for the best guess in the library"
        decl = [{"ports": [{"group": "AC IN", "side": "input", "domain": "power", "connector": "IEC-C14"}]}] * 3 \
            + [{"ports": [{"group": "Main", "side": "input", "domain": "video", "connector": "COAX-BNC"}]}] * 3
        try:
            P.set_connector_guesses(P.connector_guesses(decl))
            b = P.block({"id": "x/y", "ports": [{"group": "AC-In", "side": "input", "domain": "power"},
                                                 {"group": "IN", "side": "input", "domain": "video", "count": 4},
                                                 {"group": "OUT", "side": "output", "domain": "rf"},
                                                 {"group": "LAN", "side": "input", "domain": "network", "connector": "RJ45"}]})
            self.assertEqual(b["ports"][0]["connector"], "IEC-C14")          # by its words and domain
            self.assertTrue(b["ports"][0]["connector_guess"])
            self.assertEqual(b["ports"][1]["connector"], "COAX-BNC")         # by its domain and side
            self.assertNotIn("connector", b["ports"][2])                     # nothing to go on: none
            self.assertNotIn("connector_guess", b["ports"][3])               # declared stays declared
        finally:
            P.set_connector_guesses(None)
            P._GUESS.update({"by_name": {}, "by_domain": {}})

if __name__ == "__main__":
    unittest.main()
