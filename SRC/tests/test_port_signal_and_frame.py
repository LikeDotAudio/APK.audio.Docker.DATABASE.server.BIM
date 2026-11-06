# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""ROAD-3580 steps 2-3: per-port protocols from the signal-formats vocabulary, and a rack's frame.

  * a port's words name a contracts/ifc/signal-formats.json id EXACTLY (its group, a list item of its
    signal, an item of its protocols) -> Pset_DistributionPortTypeCable.Protocols when the format's slot is
    Protocols and its SystemType is the port's; Codec / Container / MediaFormat -> APK_Signal; prose never;
  * the words are derived, so the twin reads back to the part unchanged;
  * a Rack & Enclosure part also writes the mapping's frame, an IfcFurnitureType TECHNICALCABINET aggregated
    into its IfcElementAssemblyType, and still reads back as ONE part.
IfcOpenShell checks (schema + EXPRESS rules) run when it is installed and skip cleanly when it is not.
"""
import json
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import ifc, ifc_read, port_signal, part as P  # noqa: E402

try:
    import oracle  # noqa: E402  (imports ifcopenshell)
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    MISSING = None
except ImportError as e:
    oracle, MISSING = None, str(e)


def _part(pid, ports, **kw):
    base = {"schema": "apk.bim.part/1", "id": pid, "maker": pid.split("/")[0], "manufacturer": "Test Maker",
            "model": pid.split("/")[1].upper(), "name": "Test " + pid.split("/")[1], "category": "Audio",
            "class": "Audio I/O", "ports": ports}
    base.update(kw)
    return P.normalise(base)


DANTE = _part("test-maker/dante-box", [
    {"group": "DANTE", "side": "connection", "domain": "network", "connector": "RJ45", "count": 2},
    {"group": "LAN", "side": "connection", "domain": "network", "connector": "RJ45", "signal": "Dante / AES67"},
    {"group": "CTRL", "side": "connection", "domain": "network", "connector": "RJ45",
     "signal": "64 ch Network Audio Dante (2x 2 RJ45)"},
    {"group": "VIDEO OUT", "side": "output", "domain": "video", "connector": "BNC", "signal": "SAP"},
    {"group": "STREAM", "side": "output", "domain": "video", "connector": "BNC", "signal": "H.264, MPEG-TS"},
    {"group": "AES", "side": "connection", "domain": "network", "connector": "RJ45", "protocols": ["AES67", "PTPv2"]},
])

RACK = _part("test-maker/rack-42", [], category="Infrastructure", **{"class": "Rack & Enclosure"},
             physical={"rack_units": 42, "width_mm": 600, "depth_mm": 1000, "height_mm": 2000, "weight_kg": 80})


class Words(unittest.TestCase):
    def test_exact_words_only(self):
        rows = DANTE["ports"]
        self.assertEqual(["DANTE"], port_signal.protocols(rows[0]))          # the whole group
        self.assertEqual(["DANTE", "AES67"], port_signal.protocols(rows[1])) # each list item of the signal
        self.assertIsNone(port_signal.protocols(rows[2]))                    # prose is never searched
        self.assertIsNone(port_signal.protocols(rows[3]))                    # SAP is a DATA protocol, not a video port's
        self.assertEqual({"Codec": ["H.264"], "Container": ["MPEG-TS"]},
                         {k: v for k, v in port_signal.formats(rows[4]).items()})
        self.assertEqual(["AES67", "PTPv2"], port_signal.protocols(rows[5]))  # its own list, as said
        self.assertIsNone(port_signal.derived_protocols(rows[5]))

    def test_resolve_is_case_and_space_blind_only(self):
        self.assertEqual("ST2110-30", port_signal.resolve("st 2110-30")["id"])
        self.assertIsNone(port_signal.resolve("64 ch Network Audio Dante"))   # prose is not an alias
        self.assertIsNone(port_signal.resolve(""))

    def test_one_protocol_one_canonical_id(self):
        """ROAD-3598 answer 9: aliases and the CAD's flow variants write the protocol's canonical id."""
        for word in ("AES67", "aes-67", "Dante / AES67", "Ravenna / AES67", "AES67-RX", "DANTE-AES67"):
            self.assertEqual("AES67", port_signal.resolve(word)["id"], word)
        self.assertEqual("DANTE", port_signal.resolve("DANTE-TX8")["id"])
        self.assertEqual("ST2110-30", port_signal.resolve("ST2110-30-RX16")["id"])
        self.assertEqual(["AES67"], port_signal.protocols({"group": "DANTE / AES67", "domain": "network"}))
        self.assertEqual(["DANTE", "AES67"], port_signal.protocols({"group": "NET", "signal": "Dante / AES67",
                                                                     "domain": "network"}))

    def test_power_and_earth_ports_carry_nothing(self):
        self.assertEqual({}, port_signal.formats({"group": "DANTE", "domain": "power"}))
        self.assertEqual({}, port_signal.formats({"group": "DANTE", "domain": "network"}, "EARTHING"))


class Twin(unittest.TestCase):
    def test_protocols_and_signal_written(self):
        text = ifc.build(DANTE)
        self.assertEqual(1, text.count("IFCPROPERTYLISTVALUE('Protocols',$,(IFCIDENTIFIER('DANTE')),$)"))
        self.assertEqual(1, text.count("IFCPROPERTYLISTVALUE('Protocols',$,(IFCIDENTIFIER('DANTE'),IFCIDENTIFIER('AES67')),$)"))
        self.assertIn("IFCPROPERTYLISTVALUE('Protocols',$,(IFCIDENTIFIER('AES67'),IFCIDENTIFIER('PTPv2')),$)", text)
        self.assertIn("IFCPROPERTYLISTVALUE('Codec',$,(IFCIDENTIFIER('H.264')),$)", text)
        self.assertIn("IFCPROPERTYLISTVALUE('Container',$,(IFCIDENTIFIER('MPEG-TS')),$)", text)
        self.assertIn("'APK_Signal'", text)
        self.assertNotIn("IFCIDENTIFIER('SAP')", text)

    def test_round_trip_keeps_the_part(self):
        for part in (DANTE, RACK):
            with self.subTest(part=part["id"]):
                back = P.normalise(ifc_read.part_from_ifc(ifc.build(part)))
                self.assertEqual(ifc_read.carried(part), back)
                self.assertNotIn("derived_protocols", ifc_read.gaps(part))

    def test_a_list_equal_to_the_words_is_a_gap_not_a_loss(self):
        part = _part("test-maker/said", [{"group": "DANTE", "side": "connection", "domain": "network",
                                          "connector": "RJ45", "protocols": ["DANTE"]}])
        self.assertIn("derived_protocols", ifc_read.gaps(part))
        self.assertEqual(ifc_read.carried(part), P.normalise(ifc_read.part_from_ifc(ifc.build(part))))

    def test_rack_writes_its_frame(self):
        text = ifc.build(RACK)
        self.assertIn("IFCELEMENTASSEMBLYTYPE('%s'" % ifc.guid("part", RACK["id"]), text)
        frame = [ln for ln in text.splitlines() if "=IFCFURNITURETYPE(" in ln]
        self.assertEqual(1, len(frame))
        self.assertIn("'%s'" % ifc.guid("part", RACK["id"], "frame"), frame[0])
        self.assertTrue(frame[0].endswith(".NOTDEFINED.,.TECHNICALCABINET.);"))
        self.assertIn("IFCRELAGGREGATES('%s'" % ifc.guid(RACK["id"], "frame", "aggregates"), text)
        self.assertIn("IFCPROPERTYSINGLEVALUE('NominalHeight',$,IFCPOSITIVELENGTHMEASURE(2000.),$)", text)
        self.assertEqual(1, len(ifc_read.parts_from_ifc(text)))   # the frame is the rack's, not a part
        self.assertEqual(text, ifc.build(json.loads(json.dumps(RACK))))   # deterministic


@unittest.skipIf(MISSING, "IfcOpenShell / pytest not installed: %s" % MISSING)
class Validated(unittest.TestCase):
    def test_schema_express_psets(self):
        for part in (DANTE, RACK):
            with self.subTest(part=part["id"]):
                f = oracle.open_text(ifc.build(part))
                self.assertEqual([], [s.get("message") for s in oracle.statements(f, True)])
                self.assertEqual([], oracle.pset_problems(f))

    def test_frame_in_the_assembly(self):
        f = oracle.open_text(ifc.build(RACK))
        (frame,) = f.by_type("IfcFurnitureType")
        (rel,) = [r for r in f.by_type("IfcRelAggregates") if frame in r.RelatedObjects]
        self.assertEqual("IfcElementAssemblyType", rel.RelatingObject.is_a())
        self.assertEqual("EquipmentRack", rel.RelatingObject.ElementType)
        self.assertTrue(any(frame in r.RelatedDefinitions and r.RelatingContext.is_a("IfcProjectLibrary")
                            for r in f.by_type("IfcRelDeclares")))

    def test_network_ids_spec_passes_where_the_words_say(self):
        f = oracle.open_text(ifc.build(_part("test-maker/dante-only", [
            {"group": "DANTE", "side": "connection", "domain": "network", "connector": "RJ45", "count": 2}])))
        spec = [ok for name, ok, _, _ in oracle.ids_results(f) if name == "Network ports list their protocols"]
        self.assertEqual([True], spec)


if __name__ == "__main__":
    unittest.main()
