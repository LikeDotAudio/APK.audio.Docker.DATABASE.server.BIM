# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""A value whose unit the part file does not assign carries it on the property (acoustics-3/4).

  cd SRC && python3 -m unittest tests.test_property_units -v

A part file's IfcUnitAssignment is mm, kg, W, V, A, Hz, ohm (bim/ifc.py SI_UNITS): adding a plane-angle or a
volume unit to it would rewrite every one of the library's twins. So APK_LoudspeakerType's coverage
(IfcPlaneAngleMeasure) and enclosure (IfcVolumeMeasure) name their unit on the property itself
(IfcPropertySingleValue.Unit -> IfcConversionBasedUnit 'degree' / 'litre', apk_psets_acoustic.py
PROPERTY_UNITS), and the unit is written only into a file whose values use it. Stdlib: the writer, the vendored
schema and the round trip. With IfcOpenShell: 0 schema + EXPRESS statements, 0 pset problems (the oracle holds
the unit to the declaration), and apk-psets.ifc gives each template its PrimaryUnit.
"""
import json
import re
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import ifc, ifc_block, ifc_read, part as P  # noqa: E402

try:
    import ifcopenshell  # noqa: E402
    import oracle  # noqa: E402
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    MISSING = None
except ImportError as e:
    MISSING = str(e)

LIBRARY = SRC / "library"
SPEAKER = {
    "schema": P.SCHEMA, "id": "test/coax-12", "manufacturer": "Test", "maker": "test", "model": "Coax 12",
    "name": "Test Coax 12", "category": "Audio", "class": "Loudspeaker",
    "ifc": {"psets": {"APK_LoudspeakerType": {"Sensitivity": 93, "CoverageHorizontal": 90, "CoverageVertical": 60,
                                              "EnclosureVolume": 44, "Pattern": "horn"}}},
}
PLAIN = {"schema": P.SCHEMA, "id": "test/amp", "manufacturer": "Test", "maker": "test", "model": "Amp",
         "name": "Test Amp", "category": "Audio", "class": "Amplifier"}


def by_id(text):
    return {int(m.group(1)): m.group(2) for m in re.finditer(r"^#(\d+)=(.*);$", text, re.M)}


class Writer(unittest.TestCase):
    def test_the_schema_names_the_units(self):
        apk = ifc_block.schema()["apk"]["APK_LoudspeakerType"]
        self.assertEqual(apk["props"]["CoverageHorizontal"][1], "IfcPlaneAngleMeasure")
        self.assertEqual(apk["props"]["EnclosureVolume"][1], "IfcVolumeMeasure")
        self.assertEqual(apk["units"], {"CoverageHorizontal": "degree", "CoverageVertical": "degree",
                                        "EnclosureVolume": "litre"})
        units = ifc_block.schema()["apk_conversion_units"]
        self.assertEqual((units["degree"]["UnitType"], units["litre"]["UnitType"]), ("PLANEANGLEUNIT", "VOLUMEUNIT"))

    def test_coverage_and_volume_name_their_unit_once(self):
        text = ifc.build(P.normalise(dict(SPEAKER)))
        rows = by_id(text)
        props = {re.match(r"IFCPROPERTYSINGLEVALUE\('(\w+)'", v).group(1): v for v in rows.values()
                 if v.startswith("IFCPROPERTYSINGLEVALUE(")}
        units = {k: v for k, v in rows.items() if v.startswith("IFCCONVERSIONBASEDUNIT(")}
        self.assertEqual(sorted(re.search(r"'(\w+)'", v).group(1) for v in units.values()), ["degree", "litre"])
        for name, unit, measure in (("CoverageHorizontal", "degree", "IFCPLANEANGLEMEASURE(90.)"),
                                    ("CoverageVertical", "degree", "IFCPLANEANGLEMEASURE(60.)"),
                                    ("EnclosureVolume", "litre", "IFCVOLUMEMEASURE(44.)")):
            self.assertIn(measure, props[name])
            ref = int(re.search(r",#(\d+)\)$", props[name]).group(1))
            self.assertIn("'%s'" % unit, rows[ref], name)
        self.assertTrue(props["Sensitivity"].endswith(",$)"), "a measure the file assigns names no unit")
        self.assertNotIn("PLANEANGLEUNIT", rows[min(k for k, v in rows.items() if v.startswith("IFCUNITASSIGNMENT"))])

    def test_a_part_that_uses_no_such_value_writes_no_such_unit(self):
        text = ifc.build(P.normalise(dict(PLAIN)))
        self.assertNotIn("IFCCONVERSIONBASEDUNIT", text)
        self.assertNotIn("PLANEANGLEUNIT", text)

    def test_the_round_trip_keeps_the_numbers_of_the_json(self):
        part = P.normalise(dict(SPEAKER))
        back = ifc_read.part_from_ifc(ifc.build(part), pid=part["id"])
        got = back["ifc"]["psets"]["APK_LoudspeakerType"]
        self.assertEqual((got["CoverageHorizontal"], got["CoverageVertical"], got["EnclosureVolume"]), (90, 60, 44))

    def test_the_library_speaker_twins_are_written_so(self):
        twin = LIBRARY / "tannoy" / "dmt-12.ifc"
        if not twin.is_file():
            self.skipTest("the library is not checked out")
        part = json.loads((LIBRARY / "tannoy" / "dmt-12.bim.json").read_text("utf-8"))
        self.assertEqual(twin.read_text("utf-8"), ifc.build(P.normalise(part)))
        self.assertIn("IFCPROPERTYSINGLEVALUE('CoverageHorizontal',$,IFCPLANEANGLEMEASURE(90.),#", twin.read_text("utf-8"))


@unittest.skipIf(MISSING, "IfcOpenShell: %s" % MISSING)
class Validated(unittest.TestCase):
    def test_zero_statements_and_the_oracle_holds_the_unit(self):
        f = ifcopenshell.file.from_string(ifc.build(P.normalise(dict(SPEAKER))))
        self.assertEqual(oracle.statements(f, express_rules=True), [])
        self.assertEqual(oracle.pset_problems(f), [])
        prop = [p for p in f.by_type("IfcPropertySingleValue") if p.Name == "CoverageHorizontal"][0]
        self.assertAlmostEqual(prop.Unit.ConversionFactor.ValueComponent.wrappedValue, 0.017453292519943295)
        # a property stripped of its unit is a problem the oracle names
        prop.Unit = None
        self.assertTrue(any("CoverageHorizontal" in p and "degree" in p for p in oracle.pset_problems(f)))

    def test_apk_psets_templates_carry_the_primary_unit(self):
        f = ifcopenshell.open(str(SRC / "tools" / "ifc" / "apk-psets.ifc"))
        tmpl = {(t.Name, p.Name): p for t in f.by_type("IfcPropertySetTemplate") for p in t.HasPropertyTemplates or []}
        self.assertEqual(tmpl[("APK_LoudspeakerType", "CoverageVertical")].PrimaryUnit.Name, "degree")
        self.assertEqual(tmpl[("APK_LoudspeakerType", "EnclosureVolume")].PrimaryUnit.Name, "litre")
        self.assertIsNone(tmpl[("APK_LoudspeakerType", "Sensitivity")].PrimaryUnit)


if __name__ == "__main__":
    unittest.main()
