# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim.panels import ROOT, BusPanels  # noqa: E402

DMM = {"key": "34401A_ASRL-dev-ttyUSB3", "device": {"type": "DMM", "model": "34401A", "resource": "ASRL/dev/ttyUSB3::INSTR",
       "write_topic": "APK.audio/System/Protocols/visa/Device/DMM/34401A/DevttyUSB3/Write", "serial": ""},
       "placements": [{"at": "Device_Consoles", "frames": [{"path": "x", "content": {"big": "x" * 1000}}]}, {"at": "Instruments/4_DMM"}]}
SCOPE = {"key": "54641D_MY42000747", "device": {"type": "Oscilloscope", "model": "54641D", "resource": "TCPIP::44.44.44.222::gpib7,6::INSTR",
         "serial": "MY42000747"}, "placements": [{"at": "Device_Consoles"}]}


class Panels(unittest.TestCase):
    def setUp(self):
        self.p = BusPanels()
        self.p.feed(f"{ROOT}/{DMM['key']}", json.dumps(DMM).encode())
        self.p.feed(f"{ROOT}/{SCOPE['key']}", json.dumps(SCOPE).encode())
        self.p.feed(f"{ROOT}/Discovered-0_All", json.dumps({"key": "Discovered-0_All"}).encode())

    def test_keeps_identity_not_frames(self):
        rec = self.p.by_key[DMM["key"]]
        self.assertEqual(rec["at"], ["Device_Consoles", "Instruments/4_DMM"])
        self.assertNotIn("frames", json.dumps(rec))
        self.assertNotIn("Discovered-0_All", self.p.by_key)   # a view, not a device
        self.assertEqual(rec["prefix"], "APK.audio/System/Protocols/visa/Device/DMM/34401A/DevttyUSB3")

    def test_matches_by_resource_then_serial(self):
        self.assertEqual(self.p.for_instance({"resource": "ASRL/dev/ttyUSB3::INSTR", "model": "34401A"})["key"], DMM["key"])
        self.assertEqual(self.p.for_instance({"resource": "TCPIP::other::INSTR", "serial": "MY42000747", "model": "54641D"})["key"], SCOPE["key"])
        self.assertIsNone(self.p.for_instance({"resource": "nope", "serial": "MY42000747", "model": "OTHER"}))
        self.assertIn("34401a", self.p.models())
        # discovery writes TCPIP0::, the panel TCPIP:: — one board, one device
        self.assertEqual(self.p.for_instance({"resource": "tcpip0::44.44.44.222::gpib7,6::INSTR"})["key"], SCOPE["key"])

    def test_empty_payload_is_the_device_leaving(self):
        self.p.feed(f"{ROOT}/{DMM['key']}", b"")
        self.assertIsNone(self.p.for_instance({"resource": "ASRL/dev/ttyUSB3::INSTR"}))

    def test_no_broker_no_panels(self):
        self.assertFalse(BusPanels(None).start())


if __name__ == "__main__":
    unittest.main()
