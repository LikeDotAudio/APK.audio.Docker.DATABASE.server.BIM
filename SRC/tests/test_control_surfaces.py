# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Wall stations, control surfaces and touch panels are BIM parts; generic Flow blocks stay Concepts
(ROAD-3598 answers 7 and 8, owner 2026-11-06).

  cd SRC && python3 -m unittest tests.test_control_surfaces -v

Stdlib: the hub mapping types the three classes IfcUnitaryControlElementType CONTROLPANEL; every Concepts
part (the CAD catalogue's Flow / Math / Adapter blocks) has no IFC type, its twin an IfcProjectLibrary; a
loudspeaker's acoustic definition makes it a described part. With the editors and node beside this repo:
the committed library holds every form factor and screen preset as import_control_surfaces.py writes it.
With IfcOpenShell: each control part's twin validates (schema + EXPRESS rules, 0 statements, 0 pset
problems) and its type is IfcUnitaryControlElementType CONTROLPANEL with GlobalId part/<id>.
"""
import io
import json
import shutil
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "importers"))
from bim import ifc, part as P, twin  # noqa: E402
from bim.data import ifc_vocab as V  # noqa: E402
import import_control_surfaces as I  # noqa: E402

LIBRARY = SRC / "library"
CONTROL = sorted(p for p in LIBRARY.glob("*/*.bim.json")
                 if json.loads(p.read_text("utf-8")).get("class") in ("Wall Station", "Control Surface", "Touch Panel"))

try:
    import ifcopenshell  # noqa: F401
    sys.path.insert(0, str(SRC / "tools" / "ifc"))
    import oracle  # noqa: E402
    MISSING = None
except ImportError as e:
    MISSING = str(e)


class Mapping(unittest.TestCase):
    def test_the_three_classes_are_control_panels(self):
        for cls in ("Wall Station", "Control Surface", "Touch Panel"):
            t = V.ifc_type_for({"category": "Control", "class": cls, "name": "x", "model": "x"})
            self.assertEqual([t["entity"], t["predefined"]], ["IfcUnitaryControlElementType", "CONTROLPANEL"], cls)

    def test_concepts_stay_untyped(self):
        concepts = [p for p in LIBRARY.glob("*/*.bim.json") if json.loads(p.read_text("utf-8")).get("category") == "Concepts"]
        if not concepts:
            self.skipTest("no library beside this repo")
        flow = [p for p in concepts if json.loads(p.read_text("utf-8")).get("class") == "Concept · Flow"]
        self.assertTrue(flow, "the CAD catalogue's Flow blocks are Concepts")
        for p in concepts:
            text = twin.ifc_path(p).read_text("utf-8")
            self.assertNotRegex(text, r"IFC\w+TYPE\(", p.name)
            self.assertIn("IFCPROJECTLIBRARY(", text, p.name)

    def test_an_acoustic_definition_describes_a_part(self):
        base = {"id": "generic/x", "maker": "generic", "manufacturer": "Generic", "model": "x", "category": "Audio",
                "class": "Loudspeaker", "sources": ["acoustic-presets"]}
        self.assertEqual(P.normalise(base)["stage"], "stub")
        spec = {"ifc": {"psets": {"APK_LoudspeakerType": {"Sensitivity": 90, "EnclosureVolume": 12}}}}
        self.assertEqual(P.normalise({**base, **spec})["stage"], "declared")
        seeded = {**base, **spec, "seeded": {"from": "a table", "fields": ["ifc"]}}
        self.assertEqual(P.normalise(seeded)["stage"], "seeded")


@unittest.skipUnless(I.SURFACE.is_file() and I.TOUCH.is_file() and shutil.which("node") and (LIBRARY / "generic").is_dir(),
                     "the editors, node or the library is not beside this repo")
class Committed(unittest.TestCase):
    def test_the_library_holds_every_form_factor_and_screen(self):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = I.main(["--check"])
        self.assertEqual(rc, 0, out.getvalue())
        data = I.read_editors()
        ids = [ff["part"] for ff in data["FORM_FACTORS"].values()] + [p["part"] for p in data["SCREEN_PRESETS"] if not p.get("fit")]
        for pid in ids:
            self.assertTrue((LIBRARY / (pid + twin.SUFFIX)).is_file(), pid)


@unittest.skipIf(MISSING, f"IfcOpenShell not importable: {MISSING}")
class Twins(unittest.TestCase):
    def test_control_parts_validate_and_type_as_control_panels(self):
        if not CONTROL:
            self.skipTest("no library beside this repo")
        for path in CONTROL:
            pid = json.loads(path.read_text("utf-8"))["id"]
            f = oracle.open_text(twin.ifc_path(path).read_text("utf-8"))
            self.assertEqual(oracle.statements(f), [], pid)
            self.assertEqual(oracle.pset_problems(f), [], pid)
            (t,) = f.by_type("IfcTypeObject")
            self.assertEqual([t.is_a(), t.PredefinedType, t.GlobalId],
                             ["IfcUnitaryControlElementType", "CONTROLPANEL", ifc.guid("part", pid)], pid)


if __name__ == "__main__":
    unittest.main()
