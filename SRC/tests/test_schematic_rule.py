# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The schematic rule (IFC-CORE-DELTAS cad-6): every IfcRelConnectsPorts runs SOURCE -> SINK.

  oracle.connection_problems  RelatingPort SOURCE (or SOURCEANDSINK), RelatedPort SINK (or SOURCEANDSINK),
                              never a port to itself, a RealizingElement only ever a cable
  apk-av.ids                  'Every port a schematic joins says which way the signal runs': each port the CAD
                              schematic names (APK_SchematicPort) is SOURCE, SINK or SOURCEANDSINK

The bench model passes it; a port joined the wrong way round, or realized by something not a cable, fails it.
Needs IfcOpenShell + ifctester; skips without them.

  cd SRC && python3 -m unittest tests.test_schematic_rule -v
"""
import json
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))

try:
    import ifcopenshell  # noqa: E402
    import ifcopenshell.api  # noqa: E402
    import oracle  # noqa: E402
    import apk_psets  # noqa: E402
    MISSING = None
except ImportError as e:  # stdlib-only environment: skip, never fail
    MISSING = str(e)

RULE = "Every port a schematic joins says which way the signal runs"


def model(relating_flow, related_flow, realizing=None, tagged=True):
    A = ifcopenshell.api
    f = A.run("project.create_file", version="IFC4X3_ADD2")
    A.run("root.create_entity", f, ifc_class="IfcProject", name="rule")
    a = A.run("root.create_entity", f, ifc_class="IfcAudioVisualAppliance", name="SRC")
    z = A.run("root.create_entity", f, ifc_class="IfcAudioVisualAppliance", name="SNK")
    pa = f.create_entity("IfcDistributionPort", GlobalId=ifcopenshell.guid.new(), Name="OUT", FlowDirection=relating_flow)
    pz = f.create_entity("IfcDistributionPort", GlobalId=ifcopenshell.guid.new(), Name="IN", FlowDirection=related_flow)
    A.run("nest.assign_object", f, related_objects=[pa], relating_object=a)
    A.run("nest.assign_object", f, related_objects=[pz], relating_object=z)
    if tagged:
        for p, pid in ((pa, "OUT"), (pz, "IN")):
            ps = A.run("pset.add_pset", f, product=p, name="APK_SchematicPort")
            A.run("pset.edit_pset", f, pset=ps, properties={"PortId": f.createIfcIdentifier(pid)})
    real = None
    if realizing:
        real = A.run("root.create_entity", f, ifc_class=realizing, name="W-001")
    f.create_entity("IfcRelConnectsPorts", GlobalId=ifcopenshell.guid.new(), Name="w1", RelatingPort=pa, RelatedPort=pz,
                    RealizingElement=real)
    return f


def rule(f):
    return next(r for r in oracle.ids_results(f) if r[0] == RULE)


@unittest.skipIf(MISSING, f"IfcOpenShell tools not importable: {MISSING}")
class SchematicRule(unittest.TestCase):
    def test_source_to_sink_through_a_cable_passes(self):
        for a, z in (("SOURCE", "SINK"), ("SOURCEANDSINK", "SINK"), ("SOURCE", "SOURCEANDSINK"), ("SOURCEANDSINK", "SOURCEANDSINK")):
            f = model(a, z, realizing="IfcCableSegment")
            self.assertEqual(oracle.connection_problems(f), [], (a, z))
            self.assertTrue(rule(f)[1], (a, z))
            self.assertEqual(rule(f)[2], 2)

    def test_the_wrong_way_round_fails(self):
        problems = oracle.connection_problems(model("SINK", "SOURCE"))
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("RelatingPort 'OUT' is SINK", problems[0])
        self.assertIn("RelatedPort 'IN' is SOURCE", problems[1])
        self.assertEqual(len(oracle.connection_problems(model("SOURCE", "SOURCE"))), 1)

    def test_a_port_that_says_no_direction_fails_both_halves(self):
        f = model("NOTDEFINED", "SINK")
        self.assertEqual(len(oracle.connection_problems(f)), 1)
        self.assertFalse(rule(f)[1])
        # a port no schematic names is not the IDS rule's business
        self.assertTrue(rule(model("NOTDEFINED", "SINK", tagged=False))[1])

    def test_only_a_cable_realizes_a_connection(self):
        problems = oracle.connection_problems(model("SOURCE", "SINK", realizing="IfcFurniture"))
        self.assertEqual(len(problems), 1)
        self.assertIn("not a cable", problems[0])

    def test_the_bench_model_follows_the_rule(self):
        from bim import bench_ifc as B
        from bim.store import Library
        lib = Library(SRC / "library")
        lib.get("")
        doc = json.loads((SRC / "bench" / "seed.bench.json").read_text("utf-8"))
        f = ifcopenshell.file.from_string(B.build(doc, lib))
        self.assertGreater(len(f.by_type("IfcRelConnectsPorts")), 0)
        self.assertEqual(oracle.connection_problems(f), [])

    def test_the_schematic_sets_are_declared(self):
        for name in ("APK_SchematicPort", "APK_SchematicWire", "APK_SchematicGroup", "APK_SchematicLayout"):
            self.assertIn(name, apk_psets.APK)
        placement = {row[0] for row in apk_psets.APK["APK_Placement"][1]}
        self.assertLessEqual({"PlacementId", "DefinitionId", "Extra"}, placement)


if __name__ == "__main__":
    unittest.main()
