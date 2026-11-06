# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Racks on the bench (ROAD-3582 power-3 + racks, IFC-CORE-DELTAS racks-2/power-3), bim/bench_ifc.py:

  * a rack instance is an IfcElementAssembly placed in the space, aggregating an IfcFurniture frame typed by its
    part's IfcFurnitureType TECHNICALCABINET, and the instances mounted in it (aggregated, not contained), each
    at z = FirstUnitHeight + (ru - 1) x 44.45 mm, a rear one turned 180 degrees, with APK_RackPosition;
  * the mount reads back (lossless), and a mount in something that is no rack is reported;
  * the roll-ups are bim/rollup.py's: APK_PowerRollup + APK_RackQuantities.LoadedGrossWeight per rack, the
    bench's heat as Pset_SpaceThermalLoad.EquipmentSensible; an overloaded rack is rack_overload;
  * where IfcOpenShell is installed: 0 schema + EXPRESS-rule statements, and every name is on its template.
"""
import copy
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import bench_ifc as B  # noqa: E402
from bim import part as P  # noqa: E402
from bim import rollup as R  # noqa: E402

try:
    import ifcopenshell  # noqa: E402
    import ifcopenshell.util.element as UE  # noqa: E402
    import ifcopenshell.util.placement as UP  # noqa: E402
    import ifcopenshell.util.pset  # noqa: E402
    import oracle  # noqa: E402
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    HAVE_IFC = True
except ImportError:
    HAVE_IFC = False

LIB = {
    "test/rack42": {"id": "test/rack42", "manufacturer": "Test", "model": "Rack42", "name": "Rack 42",
                    "category": "Infrastructure", "class": "Rack & Enclosure",
                    "physical": {"rack_units": 42, "width_mm": 600, "depth_mm": 1000, "weight_kg": 72},
                    "ifc": {"psets": {"APK_Rack": {"StaticLoadRating": 40, "FirstUnitHeight": 100, "UsableDepth": 800,
                                                   "RackUnits": 42, "RailStandard": "EIA-310"}}}},
    "test/amp": {"id": "test/amp", "manufacturer": "Test", "model": "Amp", "name": "Power amplifier",
                 "category": "Audio", "class": "Amplifier",
                 "power": {"watts": 450}, "physical": {"rack_units": 2, "weight_kg": 20, "mount": "rack"}},
    "test/pdu": {"id": "test/pdu", "manufacturer": "Test", "model": "PDU", "name": "Rack PDU 8",
                 "category": "Power", "class": "Power", "physical": {"rack_units": 1, "weight_kg": 3}},
    "test/speaker": {"id": "test/speaker", "manufacturer": "Test", "model": "Speaker", "name": "Desk speaker",
                     "category": "Audio", "class": "Loudspeaker", "power": {"watts": 30}},
}
DOC = {
    "schema": "apk.bim.bench/1", "name": "Rack test",
    "instances": [
        {"ref": "U1", "name": "Amp A", "part": "test/amp", "mount": {"in": "R1", "ru": 34, "face": "front"},
         "terminals": []},
        {"ref": "R1", "name": "Rack A", "part": "test/rack42", "terminals": []},
        {"ref": "U2", "name": "Amp B", "part": "test/amp", "mount": {"in": "R1", "ru": 10, "face": "rear"},
         "terminals": []},
        {"ref": "P1", "name": "PDU", "part": "test/pdu", "mount": {"in": "R1", "ru": 1}, "terminals": []},
        {"ref": "S1", "name": "Speaker", "part": "test/speaker", "terminals": []},
    ],
    "connections": [],
}


def doc(**rating):
    d = copy.deepcopy(DOC)
    lib = copy.deepcopy(LIB)
    if rating:
        lib["test/rack42"]["ifc"]["psets"]["APK_Rack"]["StaticLoadRating"] = rating["kg"]
    return d, lib


class Rollups(unittest.TestCase):
    def test_rig_tree(self):
        d, lib = doc()
        node = B.rig_node(d, lib)
        self.assertEqual(["R1", "S1"], [n["id"] for n in node["parts"]])
        rack = node["parts"][0]
        self.assertEqual(["R1/frame", "U1", "U2", "P1"], [n["id"] for n in rack["parts"]])
        self.assertEqual(40, rack["capacityKg"])
        self.assertTrue(rack["parts"][3]["passThrough"])      # the PDU passes its loads through

    def test_figures_and_overload(self):
        d, lib = doc()
        res = B.rollups(d, lib)
        rack = res["parts"][0]
        self.assertEqual(72 + 20 + 20 + 3, rack["weightKg"])
        self.assertEqual(43, rack["payloadKg"])
        self.assertTrue(rack["overload"])
        self.assertEqual(900, rack["watts"])                 # frame and PDU draw nothing they do not state
        self.assertEqual(930, res["heatW"])                  # + the loose speaker; all assumed from power
        self.assertTrue(res["heatAssumed"])
        self.assertEqual([{"code": "rack_overload", "rack": "R1", "payload_kg": 43, "capacity_kg": 40}],
                         B.rack_problems(d, lib))
        d, lib = doc(kg=500)
        self.assertEqual([], B.rack_problems(d, lib))
        self.assertIs(False, B.rollups(d, lib)["parts"][0]["overload"])

    def test_same_rule_as_rollup(self):
        d, lib = doc()
        self.assertEqual(R.rollup(B.rig_node(d, lib)), B.rollups(d, lib))


class Model(unittest.TestCase):
    def setUp(self):
        self.doc, self.lib = doc()
        self.text, self.lost = B.report(self.doc, self.lib)

    def test_lossless(self):
        self.assertEqual([], self.lost)
        self.assertEqual(self.doc, B.bench_from_ifc(self.text))

    def test_deterministic(self):
        self.assertEqual(self.text, B.build(copy.deepcopy(self.doc), self.lib))

    def test_mount_in_no_rack_is_reported(self):
        d, lib = doc()
        d["instances"][0]["mount"]["in"] = "S1"
        _, lost = B.report(d, lib)
        self.assertIn(("U1.mount", "mounted in 'S1', which is no rack on the bench"), lost)
        d["instances"][0]["mount"] = {"in": "R1", "ru": 3, "face": "side"}
        _, lost = B.report(d, lib)
        self.assertIn("U1.mount.face", [w for w, _ in lost])

    def test_unknown_mount_key_is_unmapped(self):
        d, _ = doc()
        d["instances"][0]["mount"]["slot"] = 4
        self.assertIn("U1.mount.slot", B.unmapped(d))


@unittest.skipUnless(HAVE_IFC, "IfcOpenShell not installed (tests/requirements-test.txt)")
class WithIfcOpenShell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.lib = doc()
        cls.text = B.build(cls.doc, cls.lib)
        cls.f = ifcopenshell.file.from_string(cls.text)
        cls.by_tag = {e.Tag: e for e in cls.f.by_type("IfcElement") if e.Tag}

    def test_validates_with_express_rules(self):
        self.assertEqual("IFC4X3_ADD2", self.f.schema_identifier)
        self.assertEqual([], oracle.statements(self.f, express_rules=True))

    def test_frame_typed_and_aggregated(self):
        rack = self.by_tag["R1"]
        self.assertTrue(rack.is_a("IfcElementAssembly"))
        (frame,) = self.f.by_type("IfcFurniture")
        ftype = UE.get_type(frame)
        self.assertEqual(("IfcFurnitureType", "TECHNICALCABINET"), (ftype.is_a(), ftype.PredefinedType))
        self.assertEqual(rack, UE.get_aggregate(frame))
        self.assertEqual(40, UE.get_psets(frame)["APK_Rack"]["StaticLoadRating"])
        space = UE.get_container(rack)
        self.assertTrue(space.is_a("IfcSpace"))
        for tag in ("U1", "U2", "P1"):
            el = self.by_tag[tag]
            self.assertEqual(rack, UE.get_aggregate(el), tag)
            self.assertEqual((), el.ContainedInStructure, tag)   # aggregated, not contained itself
        self.assertEqual(space, UE.get_container(self.by_tag["S1"]))
        self.assertTrue(self.by_tag["P1"].is_a("IfcElectricDistributionBoard"))

    def test_ru_positions_mm(self):
        rack_z = UP.get_local_placement(self.by_tag["R1"].ObjectPlacement)[2][3]
        for tag, ru in (("U1", 34), ("U2", 10), ("P1", 1)):
            m = UP.get_local_placement(self.by_tag[tag].ObjectPlacement)
            self.assertAlmostEqual(rack_z + 100 + (ru - 1) * P.RU_MM, m[2][3], places=2)
            pos = UE.get_psets(self.by_tag[tag])["APK_RackPosition"]
            self.assertEqual(("R1", ru), (pos["Rack"], pos["StartUnit"]))
        rear = UP.get_local_placement(self.by_tag["U2"].ObjectPlacement)
        self.assertAlmostEqual(-1.0, rear[0][0])                  # turned 180 degrees about z
        self.assertAlmostEqual(800, rear[1][3])                   # at the far rail (UsableDepth)
        self.assertEqual("REAR", UE.get_psets(self.by_tag["U2"])["APK_RackPosition"]["Face"])

    def test_rollups_in_the_model(self):
        res = B.rollups(self.doc, self.lib)
        rack = UE.get_psets(self.by_tag["R1"])
        self.assertEqual(res["parts"][0]["weightKg"], rack["APK_RackQuantities"]["LoadedGrossWeight"])
        self.assertEqual(43, rack["APK_PowerRollup"]["Payload"])
        self.assertIs(True, rack["APK_PowerRollup"]["Overloaded"])
        (space,) = self.f.by_type("IfcSpace")
        sp = UE.get_psets(space)
        heat = sp["Pset_SpaceThermalLoad"]["EquipmentSensible"]
        self.assertEqual(res["heatW"], heat["SetPointValue"] if isinstance(heat, dict) else heat)
        self.assertIs(True, sp["APK_PowerRollup"]["HeatAssumed"])

    def test_names_on_their_templates(self):
        t = ifcopenshell.util.pset.get_template("IFC4X3")
        tp = t.get_by_name("Pset_SpaceThermalLoad")
        self.assertIn("IfcSpatialElement", tp.ApplicableEntity)
        self.assertEqual(("P_BOUNDEDVALUE", "IfcPowerMeasure"),
                         next((p.TemplateType, p.PrimaryMeasureType) for p in tp.HasPropertyTemplates
                              if p.Name == "EquipmentSensible"))
        sch = ifcopenshell.schema_by_name("IFC4X3_ADD2")
        self.assertIn("TECHNICALCABINET", sch.declaration_by_name("IfcFurnitureTypeEnum").enumeration_items())


if __name__ == "__main__":
    unittest.main()
