# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""tools/ifc/editors_census.py --pages: the model-page census (ROAD-3583 r4).

  python3 -m unittest discover -s SRC/tests -p test_editors_pages.py -v

Standard library only. The scan itself, on a made-up Softapps tree: a CAD block save, a save picker or a JSON
download with no saveModel is MISSING, the same app calling saveModel offers .ifc, a CSV download is no model
save. And the real allowlist (when the monorepo's Softapps is beside this repo): every NATIVE_BY_DESIGN app is
there, never calls saveModel, and carries its 'IFC and this app' section; EDITORS.SnpWrangler offers .ifc.
"""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools" / "ifc"
spec = importlib.util.spec_from_file_location("editors_census", TOOLS / "editors_census.py")
C = importlib.util.module_from_spec(spec)
sys.modules["editors_census"] = C
spec.loader.exec_module(C)


def _app(root, rel, files):
    for name, text in files.items():
        p = Path(root) / rel / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, "utf-8")


class Scan(unittest.TestCase):
    def test_a_model_save_without_save_model_is_missing(self):
        with tempfile.TemporaryDirectory() as root:
            _app(root, "EDITORS/EDITORS.A", {"js/app.js": "btn.onclick = () => host.save(model.toBlock(), meta);\n"})
            _app(root, "EDITORS/EDITORS.B", {"js/app.js": "host.save(b);\nawait S.saveModel(b, { toIfc });\n"})
            _app(root, "TIME/TIME.C", {"js/a.js": "const t = JSON.stringify(m);\na.download = 'plan.json';\n"})
            _app(root, "TIME/TIME.D", {"js/a.js": "a.download = 'rows.csv';\n"})
            _app(root, "TIME/TIME.E", {"js/a.js": "await window.showSaveFilePicker({ suggestedName: 'x' });\n",
                                       "vendor/x.js": "saveModel", "tests/a.test.mjs": "saveModel"})
            _app(root, "TIME/TIME.F", {"vendor/apk-softapp/apk-softapp.js": "host.save(block)\n"})
            c = C.page_census(root)
        self.assertEqual(c["ifc"], ["EDITORS/EDITORS.B"])
        missing = {rel: sorted({k for k, _f, _l in saves}) for rel, saves in c["missing"]}
        self.assertEqual(missing, {"EDITORS/EDITORS.A": ["cad-block"], "TIME/TIME.C": ["json-download"],
                                   "TIME/TIME.E": ["save-picker"]})
        self.assertEqual(c["problems"], [])

    def test_an_allowlisted_app_must_say_why_and_never_call_save_model(self):
        with tempfile.TemporaryDirectory() as root:
            rel = next(iter(C.NATIVE_BY_DESIGN))
            _app(root, rel, {"js/a.js": "await S.saveModel(m, {});\n"})
            c = C.page_census(root)
        self.assertEqual(len(c["problems"]), 2, c["problems"])
        self.assertIn("calls saveModel now", c["problems"][0])
        self.assertIn(C.IFC_SECTION, c["problems"][1])


@unittest.skipUnless(C.SOFTAPPS.is_dir(), "the monorepo's Softapps is not beside this repo")
class TheRealTree(unittest.TestCase):
    def test_the_allowlist_holds(self):
        c = C.page_census()
        self.assertEqual(c["problems"], [])
        self.assertEqual(sorted(rel for rel, _why in c["native"]), sorted(C.NATIVE_BY_DESIGN))
        for why in C.NATIVE_BY_DESIGN.values():
            self.assertTrue(why.startswith("native by design: "), why)

    def test_the_snp_wrangler_offers_ifc(self):
        if not (C.SOFTAPPS / "EDITORS" / "EDITORS.SnpWrangler").is_dir():
            self.skipTest("no EDITORS.SnpWrangler checkout")
        self.assertIn("EDITORS/EDITORS.SnpWrangler", C.page_census()["ifc"])


if __name__ == "__main__":
    unittest.main()
