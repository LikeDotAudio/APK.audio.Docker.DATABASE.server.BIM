# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "importers"))
from bim.bench import Bench, SCHEMA  # noqa: E402
from bim.store import Library  # noqa: E402
import import_bench as IB  # noqa: E402


def pin(ref, pid, side, term, domain, point, bay=""):
    return {"pin": f"{ref}:{pid}", "ref": ref, "side": side, "index": int(pid[1:]), "terminal": term, "domain": domain,
            "signal": "", "connector": bay, "node": f"{ref}_{pid}", "dx": 0.0, "dy": 0.0, "x": 0, "y": 0,
            "point": point, "topic": f"APK.audio/System/CapturePoints/{point}", "status": "identified", "link": ""}


def device(ref, name, family, brand="", kind="device"):
    return {"ref": ref, "name": name, "family": family, "kind": kind, "block": f"DEV_{ref}", "x": 10.0, "y": 20.0,
            "w": 96.0, "h": 96.0, "make": brand.lower(), "brand": brand, "icon": "", "about": ""}


BENCH = {"Bench": {"blocks": {
    "Devices": {"data": [
        device("U1", "33210A · MY48000299", "Lab Instruments", "Keysight"),
        device("U2", "Kitchen speaker", "Google and Apple", "Google"),
        device("U3", "Den speaker", "Google and Apple", "Google"),
        device("U4", "printer-ish", "Other"),
        device("U5", "🔀 Assumed Switch", "Assumed Network Fabric", kind="assumed"),
    ]},
    "Pins": {"data": [
        pin("U1", "O1", "output", "OUTPUT", "signal", "Generator/MY48000299/OUTPUT", "card 1 · BNC 3"),
        pin("U2", "I1", "input", "MAINS IN", "power", "cast_Speaker/Kitchen/MAINS_IN"),
        pin("U2", "C1", "connection", "44.44.44.10", "network", "cast_Speaker/Kitchen/net"),
        pin("U3", "I1", "input", "MAINS IN", "power", "cast_Speaker/Den/MAINS_IN"),
        pin("U3", "C1", "connection", "44.44.44.11", "network", "cast_Speaker/Den/net"),
        pin("U4", "C1", "connection", "44.44.44.12:631", "network", "dnssd/x/44.44.44.12_631"),
        pin("U5", "C1", "connection", "fabric", "network", ""),
    ]},
    "Links": {"data": [
        {"link": "L1", "kind": "assumed", "medium": "wired", "domain": "network", "a_pin": "U2:C1", "a_ref": "U2",
         "b_pin": "U5:C1", "b_ref": "U5", "why": "on the switch"},
    ]},
}}}


class BenchSeed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        lib = root / "library"
        (lib / "keysight").mkdir(parents=True)
        (lib / "keysight" / "_maker.json").write_text(json.dumps({"id": "keysight", "name": "Keysight"}))
        (lib / "keysight" / "33210a.bim.json").write_text(json.dumps(
            {"id": "keysight/33210a", "maker": "keysight", "manufacturer": "Keysight", "model": "33210A", "stage": "declared"}))
        (lib / "google").mkdir()
        (lib / "google" / "_maker.json").write_text(json.dumps({"id": "google", "name": "Google"}))
        self.lib = Library(lib)
        self.doc, self.parts = IB.build(BENCH, self.lib)
        for p in self.parts:
            self.lib.save(p)
        self.seed = root / "seed.bench.json"
        self.seed.write_text(json.dumps(self.doc))
        self.state = root / "state"

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_device_ties_to_a_part(self):
        parts = {i["ref"]: i["part"] for i in self.doc["instances"]}
        self.assertEqual(parts["U1"], "keysight/33210a")
        self.assertEqual(parts["U2"], "google/cast-speaker")
        self.assertEqual(parts["U3"], "google/cast-speaker")
        self.assertEqual(parts["U4"], "unidentified/dns-sd-host")
        self.assertEqual(parts["U5"], "unidentified/assumed-switch")
        view = Bench(self.lib, self.state, self.seed).view()
        self.assertEqual(view["schema"], SCHEMA)
        self.assertEqual((view["total"], len(view["connections"])), (5, 1))
        self.assertTrue(all(i["part"] for i in view["instances"]))

    def test_a_type_part_holds_only_what_every_instance_showed_and_no_address(self):
        speaker = self.lib.get("google/cast-speaker")
        self.assertEqual([p["group"] for p in speaker["ports"]], ["MAINS IN"])
        self.assertEqual(speaker["stage"], "stub")   # seen, not declared
        self.assertEqual(speaker["sources"], ["bench"])

    def test_terminals_keep_bay_topic_and_identity(self):
        u1 = next(i for i in self.doc["instances"] if i["ref"] == "U1")
        self.assertEqual(u1["identity"], {"serial": "MY48000299"})
        t = u1["terminals"][0]
        self.assertEqual((t["bay"], t["topic"], t["id"]), ("card 1 · BNC 3", "APK.audio/System/CapturePoints/Generator/MY48000299/OUTPUT", "O1"))

    def test_a_device_declared_in_the_seed_after_the_state_joins_the_bench(self):
        bench = Bench(self.lib, self.state, self.seed)
        bench.put_connection("P1", {"a": {"ref": "U1", "pin": "U1:O1"}, "b": {"ref": "U3", "pin": "U3:I1"}, "domain": "signal"})
        doc = json.loads(Path(self.seed).read_text("utf-8"))
        doc["instances"].append({"ref": "U900", "name": "Console", "part": doc["instances"][0]["part"],
                                 "kind": "device", "terminals": []})
        doc["instances"][0]["name"] = "renamed in the seed"
        Path(self.seed).write_text(json.dumps(doc), "utf-8")
        again = Bench(self.lib, self.state, self.seed)
        refs = [i["ref"] for i in again.doc["instances"]]
        self.assertEqual(again.doc["source"], "state")
        self.assertEqual(refs.count("U900"), 1)                           # the new device joined, once
        self.assertIn("P1", [c["id"] for c in again.doc["connections"]])  # the state's patch survived
        self.assertNotEqual(again.doc["instances"][0]["name"], "renamed in the seed")  # never over the state's

    def test_a_patch_is_written_back_to_state_and_an_assumed_link_is_not_a_patch(self):
        bench = Bench(self.lib, self.state, self.seed)
        row = bench.put_connection("P1", {"a": {"ref": "U1", "pin": "U1:O1"}, "b": {"ref": "U3", "pin": "U3:I1"}, "domain": "signal"})
        self.assertEqual(row["kind"], "patched")
        again = Bench(self.lib, self.state, self.seed)
        self.assertEqual(again.doc["source"], "state")
        self.assertIn("P1", [c["id"] for c in again.doc["connections"]])
        with self.assertRaises(PermissionError):
            again.put_connection("L1", {"a": {"ref": "U1", "pin": "U1:O1"}, "b": {"ref": "U3", "pin": "U3:I1"}})
        with self.assertRaises(ValueError):
            again.put_connection("P2", {"a": {"ref": "U1", "pin": "U1:O9"}, "b": {"ref": "U3", "pin": "U3:I1"}})
        self.assertTrue(again.delete_connection("P1"))
        with self.assertRaises(PermissionError):
            again.delete_connection("L1")

    def test_live_state_joins_by_serial_never_address(self):
        class Live:
            def listing(self, states, unidentified=False):
                return {"items": [{"key": "serial:keysight:33210a:MY48000299", "state": "online", "serial": "MY48000299",
                                   "address": "44.44.44.222"}]}
        view = Bench(self.lib, self.state, self.seed, Live()).view(with_parts=True)
        u1 = next(i for i in view["instances"] if i["ref"] == "U1")
        self.assertEqual(u1["live"], {"key": "serial:keysight:33210a:MY48000299", "state": "online"})
        self.assertNotIn("live", next(i for i in view["instances"] if i["ref"] == "U2"))
        self.assertIn("google/cast-speaker", view["parts"])

    def test_live_state_joins_by_nmos_or_announced_id(self):
        uid = "1c83723c-b497-af18-1e22-f159052ab753"
        doc = json.loads(self.seed.read_text())
        doc["instances"][1]["identity"] = {"uuid": uid}
        doc["instances"][2]["identity"] = {"uuid": "87628b11-f4dc-5791-a31c-4614e991f396"}
        self.seed.write_text(json.dumps(doc))

        class Live:
            nmos_live = {"87628b11-f4dc-5791-a31c-4614e991f396"}

            def listing(self, states, unidentified=False):
                assert unidentified, "the bench must see the unnamed devices too"
                return {"items": [{"key": "mac:54:60:09:d1:52:ee", "state": "online", "unidentified": True, "ids": [uid]}]}
        view = Bench(self.lib, self.state, self.seed, Live()).view()
        refs = {i["ref"]: i for i in view["instances"]}
        r1, r2 = doc["instances"][1]["ref"], doc["instances"][2]["ref"]
        self.assertEqual(refs[r1]["live"], {"key": "mac:54:60:09:d1:52:ee", "state": "online"})
        self.assertEqual(refs[r2]["live"]["key"], "nmos:87628b11-f4dc-5791-a31c-4614e991f396")


    def test_an_instance_without_identity_joins_on_its_announced_id_or_bus_root(self):
        doc = json.loads(self.seed.read_text())
        a, b = doc["instances"][1], doc["instances"][2]
        a.pop("identity", None); b.pop("identity", None)
        a["name"] = "Chromecast-Audio-1c83723cb497af181e22f159052ab753"
        b["name"] = "Den speaker"
        b["terminals"] = [{"pin": "x", "point": "cast_Speaker/APK.audio_System_Protocols_chromecast_Device_Speaker_Den/MAINS_IN"}]
        self.seed.write_text(json.dumps(doc))

        class Live:
            def listing(self, states, unidentified=False):
                return {"items": [
                    {"key": "serial:google:chromecast-audio:1c83723cb497af181e22f159052ab753", "state": "online",
                     "serial": "1c83723cb497af181e22f159052ab753"},
                    {"key": "serial:google:google-home:fc04", "state": "graveyard", "serial": "fc04",
                     "resource": "APK.audio/System/Protocols/chromecast/Device/Speaker/Den"},
                    {"key": "x", "state": "online", "address": "44.44.44.11"}]}
        refs = {i["ref"]: i for i in Bench(self.lib, self.state, self.seed, Live()).view()["instances"]}
        self.assertEqual(refs[a["ref"]]["live"]["by"], "uuid")
        self.assertEqual(refs[a["ref"]]["live"]["state"], "online")
        self.assertEqual(refs[b["ref"]]["live"], {"key": "serial:google:google-home:fc04", "state": "graveyard", "by": "topic"})

    def test_services_gpib_and_usb_identities_join_and_assumed_says_so(self):
        doc = json.loads(self.seed.read_text())
        a, b, c = doc["instances"][0], doc["instances"][1], doc["instances"][2]
        for i in (a, b, c):
            i.pop("identity", None)
        a["terminals"] = [{"pin": "p", "point": "dnssd/APK.audio_System_Protocols_dnssd_Device__raop__tcp_A61D0FBB7EAD_Living_Room/44.44.44.150_7000"}]
        b["terminals"] = [{"pin": "p", "point": "Unknown/APK.audio_System_Protocols_visa_Device_X/TCPIP_44.44.44.222_gpib7_11_INSTR"}]
        c["kind"] = "assumed"
        self.seed.write_text(json.dumps(doc))

        class Live:
            def listing(self, states, unidentified=False):
                return {"items": [
                    {"key": "mac:28:ff:3c:8f:13:6a", "state": "online", "unidentified": True, "mac": "28:ff:3c:8f:13:6a",
                     "address": "44.44.44.150", "services": [["mdns", "_raop._tcp", "A61D0FBB7EAD@Living Room"]]},
                    {"key": "mac:00:30:d3:05:70:7e", "state": "online", "unidentified": True, "mac": "00:30:d3:05:70:7e",
                     "address": "44.44.44.222"},
                    {"key": "serial:hp:4263a:3145J01840", "state": "graveyard", "serial": "3145J01840",
                     "resource": "TCPIP0::44.44.44.222::gpib7,11::INSTR"}]}
        refs = {i["ref"]: i for i in Bench(self.lib, self.state, self.seed, Live()).view()["instances"]}
        self.assertEqual(refs[a["ref"]]["live"], {"key": "mac:28:ff:3c:8f:13:6a", "state": "online", "by": "service"})
        self.assertEqual(refs[b["ref"]]["live"], {"key": "serial:hp:4263a:3145J01840", "state": "graveyard", "by": "gpib"})
        self.assertNotIn("live", refs[c["ref"]])
        self.assertIn("assumed", refs[c["ref"]]["no_live"])

        b["terminals"].append({"pin": "q", "point": "DMM/0/TCPIP_44.44.44.222_gpib7_2_INSTR"})
        self.seed.write_text(json.dumps(doc))
        merged = {i["ref"]: i for i in Bench(self.lib, self.state, self.seed, Live()).view()["instances"]}[b["ref"]]
        self.assertNotIn("live", merged)
        self.assertIn("2 GPIB addresses", merged["no_live"])

    def test_a_seed_identity_reaches_the_state_instance_without_one(self):
        bench = Bench(self.lib, self.state, self.seed)
        bench.put_connection("P1", {"a": {"ref": "U1", "pin": "U1:O1"}, "b": {"ref": "U3", "pin": "U3:I1"}, "domain": "signal"})
        doc = json.loads(self.seed.read_text())
        doc["instances"][1]["identity"] = {"usb": "EQAKb2A8J14"}
        self.seed.write_text(json.dumps(doc))
        again = Bench(self.lib, self.state, self.seed)
        self.assertEqual(again.doc["source"], "state")
        self.assertEqual(again.doc["instances"][1]["identity"], {"usb": "EQAKb2A8J14"})

    def test_seed_terminals_and_geometry_reach_a_saved_bench_never_over_a_persons_change(self):
        """ROAD-3717: the seed later gives U1 a new terminal and a bigger box; the state keeps what a
        person changed (U1's x, a terminal they removed from U3) and takes the rest."""
        bench = Bench(self.lib, self.state, self.seed)
        bench.put_connection("P1", {"a": {"ref": "U1", "pin": "U1:O1"}, "b": {"ref": "U3", "pin": "U3:I1"}, "domain": "signal"})
        self.assertTrue(bench.seed_base.is_file(), "the first save records the seed it took in")
        u1 = next(i for i in bench.doc["instances"] if i["ref"] == "U1")
        u3 = next(i for i in bench.doc["instances"] if i["ref"] == "U3")
        self.assertTrue(u3["terminals"], "U3 has a terminal to remove")
        u1.setdefault("sheet", {"x": 0, "y": 0, "w": 96, "h": 96})["x"] = 1234.5          # a person moved it
        gone = u3["terminals"].pop()["pin"]                                                 # and removed one
        bench._save()
        doc = json.loads(self.seed.read_text())
        s1 = next(i for i in doc["instances"] if i["ref"] == "U1")
        s3 = next(i for i in doc["instances"] if i["ref"] == "U3")
        s1["sheet"] = {**(s1.get("sheet") or {"x": 0, "y": 0}), "x": 10.0, "w": 200.0, "h": 150.0}
        s1["terminals"].append({"pin": "U1:E31", "id": "E31", "side": "input", "index": 31, "terminal": "EDAC 2 pin 31",
                                "domain": "signal", "signal": "analog"})
        s1["terminals"][0]["connector"] = "BNC female"   # a field the state's terminal never had
        s3["terminals"][-1]["signal"] = "changed in the seed"
        self.seed.write_text(json.dumps(doc))
        again = Bench(self.lib, self.state, self.seed)
        self.assertEqual(again.doc["source"], "state")
        a1 = next(i for i in again.doc["instances"] if i["ref"] == "U1")
        a3 = next(i for i in again.doc["instances"] if i["ref"] == "U3")
        self.assertEqual((a1["sheet"]["x"], a1["sheet"]["w"], a1["sheet"]["h"]), (1234.5, 200.0, 150.0))
        self.assertIn("U1:E31", [t["pin"] for t in a1["terminals"]])
        self.assertEqual(a1["terminals"][0].get("connector"), "BNC female")
        self.assertNotIn(gone, [t["pin"] for t in a3["terminals"]], "a terminal a person removed stays removed")
        self.assertIn("P1", [c["id"] for c in again.doc["connections"]])
        self.assertIn("U1:E31", json.loads(self.state.joinpath("bench.json").read_text())["instances"][0]["terminals"][-1]["pin"])
        third = Bench(self.lib, self.state, self.seed)   # nothing new: nothing arrives twice
        self.assertEqual(third.seed_arrived, [])
        self.assertEqual([t["pin"] for t in third.doc["instances"][0]["terminals"]].count("U1:E31"), 1)

    def test_a_state_without_a_seed_base_takes_only_what_it_lacks(self):
        bench = Bench(self.lib, self.state, self.seed)
        bench.put_connection("P1", {"a": {"ref": "U1", "pin": "U1:O1"}, "b": {"ref": "U3", "pin": "U3:I1"}, "domain": "signal"})
        bench.seed_base.unlink()   # a state written before ROAD-3717
        doc = json.loads(self.seed.read_text())
        s1 = doc["instances"][0]
        s1["sheet"] = {**(s1.get("sheet") or {"x": 0, "y": 0, "w": 96}), "w": 300.0}
        s1["terminals"].append({"pin": "U1:N1", "id": "N1", "side": "input", "index": 9, "terminal": "new", "domain": "signal", "signal": "x"})
        self.seed.write_text(json.dumps(doc))
        again = Bench(self.lib, self.state, self.seed)
        a1 = again.doc["instances"][0]
        self.assertIn("U1:N1", [t["pin"] for t in a1["terminals"]], "a new terminal arrives")
        self.assertEqual(a1.get("sheet", {}).get("w"), bench.doc["instances"][0].get("sheet", {}).get("w", 300.0),
                         "with no base a value the state has is never replaced")
        self.assertTrue(again.seed_base.is_file(), "the base is recorded for next time")

    def test_a_decided_part_replaces_a_placeholder_and_a_box_drawn_twice_has_one_live_node(self):
        bench = Bench(self.lib, self.state, self.seed)
        bench.doc["instances"][2]["part"] = "unidentified/visa-instrument"
        bench._save()
        doc = json.loads(self.seed.read_text())
        doc["instances"][2]["same_box_as"] = doc["instances"][1]["ref"]
        self.seed.write_text(json.dumps(doc))
        again = Bench(self.lib, self.state, self.seed)
        self.assertEqual(again.doc["instances"][2]["part"], doc["instances"][2]["part"])
        self.assertNotIn("live", again.view()["instances"][2])

class FamilyLanding(unittest.TestCase):
    def test_a_counted_port_group_is_named_the_way_a_sheet_names_it(self):
        part = {"ports": [{"group": "CH", "side": "input", "count": 2},
                          {"group": "IN", "side": "input", "count": 2, "labels": ["L", "R"]},
                          {"group": "LAN", "side": "connection"}]}
        self.assertEqual([n for _, n, _ in IB.port_names(part)], ["CH 1", "CH 2", "IN L", "IN R", "LAN"])


if __name__ == "__main__":
    unittest.main()
