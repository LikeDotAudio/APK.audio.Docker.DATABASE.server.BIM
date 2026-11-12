# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import instances as I  # noqa: E402
from bim.store import Library  # noqa: E402

ROSTER = []


class FakeEngine(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps(ROSTER).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def row(make, model, iid, serial="", online=True, last_seen=None, ip="44.44.44.222"):
    import time
    return {"key": f"res:TCPIP::{ip}::INSTR", "address": ip, "mac": None, "name": f"{make} {model}",
            "identity": {"id": iid, "ip": ip, "protocol": "visa", "family": "DMM", "make": make, "model": model,
                         "serial": serial, "is_online": online, "last_seen": last_seen or int(time.time())}}


class InstanceMemory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.lib = Library(root / "library")
        self.lib.save({"id": "keysight/34401a", "maker": "keysight", "manufacturer": "Keysight", "model": "34401A",
                       "category": "Test & Measurement", "aka": ["HEWLETT-PACKARD", "AGILENT TECHNOLOGIES"],
                       "ports": [{"group": "HI", "side": "input", "count": 1}]})
        self.engine = ThreadingHTTPServer(("127.0.0.1", 0), FakeEngine)
        threading.Thread(target=self.engine.serve_forever, daemon=True).start()
        self.reg = I.Instances(self.lib, root / "state", f"http://127.0.0.1:{self.engine.server_port}")

    def tearDown(self):
        self.engine.shutdown()
        self.tmp.cleanup()

    def test_identity_is_never_an_ip(self):
        self.assertEqual(I.identity_key(row("HP", "34401A", "44.44.44.222")), None)
        self.assertTrue(I.identity_key(row("HP", "34401A", "usb:ABC")).startswith("usb:"))
        self.assertTrue(I.identity_key(row("HP", "34401A", "usb:ABC", serial="MY123")).startswith("serial:"))

    def test_links_by_aka_and_stubs_the_unknown(self):
        ROSTER[:] = [row("HEWLETT-PACKARD", "34401A", "usb:A"), row("Rigol", "DS9999Z", "usb:B")]
        self.reg.poll()
        items = {r["key"]: r for r in self.reg.listing()["items"]}
        self.assertEqual(items["usb:A"]["part"]["id"], "keysight/34401a")
        self.assertEqual(items["usb:B"]["part"]["id"], "rigol/ds9999z")
        self.assertEqual(self.lib.get("rigol/ds9999z")["sources"], ["discovered"])
        self.assertEqual(self.lib.get("rigol/ds9999z")["stage"], "stub")

    def test_an_error_queue_reply_is_never_a_device_or_a_part(self):
        ROSTER[:] = [row("+0", '"No error"', "res:gpib7,6"), row("-113", '"Undefined header"', "res:gpib7,7")]
        self.reg.records["res:old"] = {"key": "res:old", "make": "-410", "model": '"Query INTERRUPTED"', "died_at": 1}
        self.reg.poll()
        self.assertEqual(self.reg.listing()["items"], [])
        self.assertIsNone(self.reg.resolve("+0", '"No error"'))
        self.assertIsNone(self.lib.get("plus-0/no-error"))

    def test_an_unnamed_device_is_remembered_by_its_engine_id_never_its_ip(self):
        cast = {"key": "mac:54:60:09:d1:52:ee", "mac": "54:60:09:d1:52:ee", "address": "44.44.44.164", "identity": None,
                "name": "Chromecast-Audio-1c83723cb497af181e22f159052ab753", "is_online": True,
                "services": [{"wire": "dnssd", "name": "Chromecast-Audio-1c83723cb497af181e22f159052ab753"}]}
        by_ip = {"key": "ip:44.44.44.170", "address": "44.44.44.170", "identity": None, "name": "44.44.44.170"}
        ROSTER[:] = [cast, by_ip]
        self.reg.poll()
        self.assertEqual(self.reg.listing()["items"], [])           # no part: not an instance
        rows = self.reg.listing(unidentified=True)["items"]
        self.assertEqual([r["key"] for r in rows], ["mac:54:60:09:d1:52:ee"])
        self.assertEqual(rows[0]["ids"], ["1c83723c-b497-af18-1e22-f159052ab753"])

    def test_an_unnamed_row_is_named_by_its_own_model_string(self):
        # ROAD-3737: the switch the engine cannot *IDN? — identity null, its model string from SNMP
        self.lib.save({"id": "trendnet/teg-240ws", "maker": "trendnet", "manufacturer": "Trendnet",
                       "model": "TEG-240WS", "category": "Network", "class": "Switch"})
        self.lib.save({"id": "google/chromecast", "maker": "google", "manufacturer": "Google", "model": "Chromecast"})
        self.lib.save({"id": "google/google-cast-group", "maker": "google", "manufacturer": "Google",
                       "model": "Google Cast Group", "ext": {"virtual": {"hardware": False}}})
        teg = {"key": "mac:00:14:d1:1e:a0:5f", "mac": "00:14:d1:1e:a0:5f", "address": "44.44.44.156",
               "vendor": "TRENDnet, Inc.", "name": "44.44.44.156", "identity": None, "models": ["TEG-240WS 3.02.03"],
               "is_online": True}
        audio = {"key": "mac:54:60:09:d1:52:ee", "mac": "54:60:09:d1:52:ee", "vendor": "Google, Inc.",
                 "name": "Chromecast-Audio-1c83", "identity": None, "models": ["Chromecast Audio"]}
        hosting = {"key": "mac:54:60:09:e5:07:ce", "mac": "54:60:09:e5:07:ce", "vendor": "Google, Inc.",
                   "name": "Chromecast-Audio-5587", "identity": None, "models": ["Google Cast Group"]}
        ROSTER[:] = [teg, audio, hosting]
        self.reg.poll()
        items = {r["key"]: r for r in self.reg.listing()["items"]}
        self.assertEqual(list(items), ["mac:00:14:d1:1e:a0:5f"])
        sw = items["mac:00:14:d1:1e:a0:5f"]
        self.assertEqual(sw["part"]["id"], "trendnet/teg-240ws")
        self.assertEqual((sw["model"], sw["firmware"], sw["name"]), ("TEG-240WS", "3.02.03", "Trendnet TEG-240WS"))
        self.assertNotIn("unidentified", sw)
        rest = {r["key"]: r for r in self.reg.listing(unidentified=True)["items"]}
        self.assertTrue(rest["mac:54:60:09:d1:52:ee"]["unidentified"])   # "Audio" is no version: never a Chromecast
        self.assertTrue(rest["mac:54:60:09:e5:07:ce"]["unidentified"])   # a hosted virtual group never names a box
        self.assertIsNone(self.lib.get("google/chromecast-audio"))       # a free-form string makes no stub
        # a maker's name in front of the model, and the part leaving the library: unnamed again
        self.assertEqual(self.reg.part_of_presented({"models": ["Trendnet TEG-240WS"]})[0]["id"], "trendnet/teg-240ws")
        self.lib.delete("trendnet/teg-240ws")
        self.reg.poll()
        self.assertEqual(self.reg.listing()["items"], [])
        self.assertNotIn("part", self.reg.records["mac:00:14:d1:1e:a0:5f"])

    def test_a_presented_instruments_panel_keeps_its_box_online(self):
        class Panels:
            shown = []
            def presented(self, at="Instruments/"):
                return list(self.shown)
            def for_instance(self, rec):
                return None
        self.reg.panels = Panels()
        gw = {"key": "mac:00:30:d3:05:70:7e", "mac": "00:30:d3:05:70:7e", "address": "44.44.44.222", "identity": None,
              "name": "44.44.44.222", "is_online": True, "services": [{"wire": "ping", "name": "0.2 ms"}]}
        # a box the registry already knew (engine era), and one it never saw
        self.reg.records["old"] = {"key": "old", "make": "HP", "model": "34401A", "part": "keysight/34401a",
                                   "resource": "TCPIP0::44.44.44.222::gpib7,22::INSTR", "died_at": 1, "last_seen": 1}
        Panels.shown = [{"model": "34401A", "type": "DMM", "resource": "TCPIP::44.44.44.222::gpib7,22::INSTR", "serial": ""},
                        {"model": "34401A", "type": "DMM", "resource": "TCPIP::44.44.44.222::gpib7,23::INSTR", "serial": ""}]
        ROSTER[:] = [gw]
        self.reg.poll()
        online = {r["key"] for r in self.reg.listing()["items"] if r["state"] == "online"}
        self.assertEqual(online, {"old", "mac:00:30:d3:05:70:7e/gpib7,23"})   # never an IP key
        Panels.shown = Panels.shown[:1]           # the second box left: its panel was emptied
        self.reg.poll()
        states = {r["key"]: r["state"] for r in self.reg.listing()["items"]}
        self.assertEqual(states, {"old": "online", "mac:00:30:d3:05:70:7e/gpib7,23": "graveyard"})

    def test_dies_is_remembered_and_comes_back_the_same(self):
        ROSTER[:] = [row("HEWLETT-PACKARD", "34401A", "usb:A")]
        self.reg.poll()
        first = self.reg.get("usb:A")
        self.assertEqual(first["state"], "online")
        ROSTER[:] = []
        self.reg.poll()
        self.assertEqual(self.reg.get("usb:A")["state"], "graveyard")
        self.assertEqual(self.reg.listing(("online",))["total"], 0)
        self.reg.records["usb:A"]["died_at"] -= I.RECENT_SECS + 10
        self.assertEqual(self.reg.get("usb:A")["state"], "remembered")
        ROSTER[:] = [row("HEWLETT-PACKARD", "34401A", "usb:A", ip="10.9.9.9")]   # back, at another address
        self.reg.poll()
        back = self.reg.get("usb:A")
        self.assertEqual((back["state"], back["first_seen"], back["part"]["id"]), ("online", first["first_seen"], "keysight/34401a"))
        self.assertEqual(back["address"], "10.9.9.9")

    def test_stale_is_not_trusted_and_state_persists(self):
        import time
        ROSTER[:] = [row("HEWLETT-PACKARD", "34401A", "usb:A", last_seen=int(time.time()) - I.TRUST_SECS - 5)]
        self.reg.poll()
        self.assertEqual(self.reg.get("usb:A")["state"], "graveyard")
        again = I.Instances(self.lib, Path(self.tmp.name) / "state", None)
        self.assertIn("usb:A", again.records)

    def test_engine_down_keeps_memory(self):
        ROSTER[:] = [row("HEWLETT-PACKARD", "34401A", "usb:A")]
        self.reg.poll()
        self.reg.source = "http://127.0.0.1:9"
        self.reg.poll()
        listing = self.reg.listing()
        self.assertFalse(listing["source_ok"])
        self.assertEqual(listing["total"], 1)


if __name__ == "__main__":
    unittest.main()
