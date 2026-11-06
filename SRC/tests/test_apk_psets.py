# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""tools/ifc/apk_psets.py -> apk-psets.ifc: APK's own property-set templates.

  cd SRC && python3 -m unittest tests.test_apk_psets -v

Needs IfcOpenShell (+ pytest for EXPRESS rules); skips without it. Checks: the committed
apk-psets.ifc is what apk_psets.py builds (byte-identical, so it is never stale), it validates with
0 schema + EXPRESS-rule statements, and every APK_ property the hub mapping table names
(contracts/ifc/mapping.json, when the monorepo is beside this repo) is declared here with the same
TemplateType and measure.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
TOOLS = SRC / "tools" / "ifc"
sys.path.insert(0, str(TOOLS))
MAPPING = SRC.parents[3] / "contracts" / "ifc" / "mapping.json"

try:
    import apk_psets  # noqa: E402  (imports ifcopenshell)
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    MISSING = None
except ImportError as e:  # stdlib-only environment: skip, never fail
    apk_psets, MISSING = None, str(e)


@unittest.skipIf(MISSING, f"IfcOpenShell tools not importable: {MISSING}")
class ApkPsets(unittest.TestCase):
    def test_committed_file_is_fresh_and_valid(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "apk-psets.ifc"
            self.assertEqual(apk_psets.build(str(out)), 0)
            self.assertEqual(out.read_bytes(), (TOOLS / "apk-psets.ifc").read_bytes(),
                             "apk-psets.ifc is stale: run tools/ifc/apk_psets.py")

    def test_names_are_never_reserved(self):
        for name in [*apk_psets.APK, *apk_psets.QTO]:
            self.assertTrue(name.startswith("APK_"), name)

    @unittest.skipUnless(MAPPING.is_file(), "contracts/ifc/mapping.json not beside this repo")
    def test_every_mapped_apk_property_is_declared(self):
        m = json.loads(MAPPING.read_text(encoding="utf-8"))
        declared = {}
        for table in (apk_psets.APK, apk_psets.QTO):
            for name, (_, props) in table.items():
                for pn, tt, measure, _ in props:
                    declared[(name, pn)] = (tt, measure)
        sets = [m["weight_fallback"]["set"]]
        for f in [*m["part_fields"], *m["port"]["fields"], *m["occurrence_fields"]]:
            s = f.get("set")
            if s and s.startswith("APK_"):
                sets.append(s)
                self.assertIn((s, f["property"]), declared, f)
                self.assertEqual(declared[(s, f["property"])], (f["template_type"], f["measure"]), f)
        wf = m["weight_fallback"]
        self.assertEqual(declared[(wf["set"], wf["quantity"])][0], "Q_WEIGHT")


if __name__ == "__main__":
    unittest.main()
