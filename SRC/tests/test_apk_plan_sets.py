# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""What the editors write is declared, and the oracle fails what is not (ROAD-3582 r3).

  cd SRC && python3 -m unittest tests.test_apk_plan_sets -v

Needs IfcOpenShell + ifctester + pytest; skips without them. Checks: every set and measure of
tools/ifc/apk_psets_plans.py is an IFC4X3_ADD2 name and is merged into apk_psets.APK; the oracle reports an
APK_ set or property apk_psets.py does not declare, a value of another measure, a set on an entity its
ApplicableEntity does not name, and an undeclared set no relationship attaches; apk-av.ids fails a SUBNET
system without APK_Subnet.Cidr and a space that is not aggregated under a storey. The whole run over every
editor's own exported fixtures is tools/ifc/editors_census.py.
"""
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC / "tools" / "ifc"))

try:
    import ifcopenshell  # noqa: E402
    import ifcopenshell.api as A  # noqa: E402
    import ifctester  # noqa: E402,F401
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    import apk_psets  # noqa: E402
    import apk_psets_plans  # noqa: E402
    import oracle  # noqa: E402
    MISSING = None
except ImportError as e:  # stdlib-only environment: skip, never fail
    MISSING = str(e)


def model():
    f = A.run("project.create_file", version="IFC4X3_ADD2")
    project = A.run("root.create_entity", f, ifc_class="IfcProject", name="t")
    A.run("unit.assign_unit", f)
    site = A.run("root.create_entity", f, ifc_class="IfcSite", name="Site")
    building = A.run("root.create_entity", f, ifc_class="IfcBuilding", name="Building")
    storey = A.run("root.create_entity", f, ifc_class="IfcBuildingStorey", name="Level 1")
    A.run("aggregate.assign_object", f, products=[site], relating_object=project)
    A.run("aggregate.assign_object", f, products=[building], relating_object=site)
    A.run("aggregate.assign_object", f, products=[storey], relating_object=building)
    return f, project, storey


def pset(f, owner, name, props):
    ps = A.run("pset.add_pset", f, product=owner, name=name)
    ps.HasProperties = [f.createIfcPropertySingleValue(k, None, v, None) for k, v in props]
    return ps


def spec(f, name):
    return [row for row in oracle.ids_results(f) if row[0] == name][0]


@unittest.skipIf(MISSING, "IfcOpenShell/ifctester/pytest not importable: %s" % MISSING)
class PlanSets(unittest.TestCase):
    def test_every_name_is_ifc4x3_add2_and_merged(self):
        schema = ifcopenshell.ifcopenshell_wrapper.schema_by_name("IFC4X3_ADD2")
        for table in (apk_psets_plans.APK_PLANS, apk_psets_plans.APK_PLANS_EXTEND):
            for name, (applies, props) in table.items():
                self.assertIn(name, apk_psets.APK)
                for e in applies.split(","):
                    schema.declaration_by_name(e)  # raises on a name the schema does not have
                    self.assertIn(e, apk_psets.APK[name][0].split(","))
                declared = {row[0]: row for row in apk_psets.APK[name][1]}
                for row in props:
                    schema.declaration_by_name(row[2])
                    self.assertIn(row[1], oracle.PROPERTY_CLASS)
                    self.assertEqual(declared[row[0]][1:3], row[1:3], (name, row[0]))

    def test_a_declared_set_passes(self):
        f, _, storey = model()
        task = A.run("root.create_entity", f, ifc_class="IfcTask", name="U1")
        task.IsMilestone = False
        pset(f, task, "APK_Readiness", [("StageCode", f.createIfcIdentifier("d3"))])
        item = A.run("root.create_entity", f, ifc_class="IfcCostItem", name="line")
        pset(f, item, "APK_Procurement", [("Status", f.createIfcLabel("Quoted")), ("LeadTime", f.createIfcDuration("P3W"))])
        self.assertEqual(oracle.pset_problems(f), [])
        self.assertEqual(oracle.statements(f), [])

    def test_undeclared_sets_properties_measures_and_entities_fail(self):
        f, _, storey = model()
        wall = A.run("root.create_entity", f, ifc_class="IfcWall", name="W")
        task = A.run("root.create_entity", f, ifc_class="IfcTask", name="U1")
        pset(f, wall, "APK_NoSuchSet", [("X", f.createIfcLabel("x"))])
        pset(f, task, "APK_Readiness", [("StageCode", f.createIfcIdentifier("d1")), ("Invented", f.createIfcLabel("y"))])
        pset(f, wall, "APK_CadWall", [("Layer", f.createIfcLabel("Walls"))])          # IfcIdentifier, not IfcLabel
        pset(f, wall, "APK_Readiness", [("StageCode", f.createIfcIdentifier("d1"))])  # a task's set on a wall
        f.createIfcPropertySet(ifcopenshell.guid.new(), None, "APK_Loose", None,       # attached to nothing
                               [f.createIfcPropertySingleValue("Y", None, f.createIfcLabel("y"), None)])
        got = "\n".join(oracle.pset_problems(f))
        self.assertIn("APK_NoSuchSet on IfcWall: not declared", got)
        self.assertIn("APK_Readiness on IfcTask.Invented: not a property apk_psets.py declares", got)
        self.assertIn("APK_CadWall on IfcWall.Layer: IfcLabel, apk_psets.py says IfcIdentifier", got)
        self.assertIn("APK_Readiness on IfcWall: apk_psets.py declares it for IfcTask only", got)
        self.assertIn("APK_Loose (attached to nothing): not declared", got)

    def test_a_subnet_without_its_prefix_fails_the_ids(self):
        name = "Planned subnets carry their prefix"
        f, _, _ = model()
        subnet = A.run("root.create_entity", f, ifc_class="IfcDistributionSystem", name="S10", predefined_type="DATA")
        subnet.ObjectType = "SUBNET"
        vlan = A.run("root.create_entity", f, ifc_class="IfcDistributionSystem", name="V10", predefined_type="DATA")
        vlan.ObjectType = "VLAN"
        self.assertEqual(spec(f, name)[1:3], (False, 1))   # the VLAN is not a subnet: one applicable
        pset(f, subnet, "APK_Subnet", [("Cidr", f.createIfcLabel("10.10.10.0/24"))])
        self.assertEqual(spec(f, name)[1:3], (True, 1))

    def test_a_space_only_contained_fails_and_one_in_a_space_passes(self):
        name = "Every space is part of a storey"
        f, _, storey = model()
        room = A.run("root.create_entity", f, ifc_class="IfcSpace", name="Room")
        A.run("aggregate.assign_object", f, products=[room], relating_object=storey)
        booth = A.run("root.create_entity", f, ifc_class="IfcSpace", name="Booth")
        A.run("aggregate.assign_object", f, products=[booth], relating_object=room)
        self.assertEqual(spec(f, name)[1:3], (True, 2))
        loose = A.run("root.create_entity", f, ifc_class="IfcSpace", name="Loose")
        f.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), None, None, None, [loose], storey)
        self.assertEqual(spec(f, name)[1:3], (False, 3))


if __name__ == "__main__":
    unittest.main()
