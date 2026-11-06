# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Identity aliases (ROAD-3581): a registry record first filed by its MAC that later reads its serial moves to
the serial: key and keeps the mac: one in `aliases`, so its first_seen, its bindings and its IFC GlobalId hold."""
import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
from bim import bench_ifc as B  # noqa: E402
from bim import ifc  # noqa: E402
from bim import instances as I  # noqa: E402
from bim.store import Library  # noqa: E402

ROSTER = []
MAC = "00:0a:92:00:00:31"


class FakeEngine(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps(ROSTER).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def unnamed():
    return {"key": f"mac:{MAC}", "mac": MAC, "address": "44.44.44.31", "identity": None, "name": "lab-box",
            "is_online": True, "last_seen": int(time.time())}


def named(serial="MY0031"):
    return {"key": f"mac:{MAC}", "mac": MAC, "address": "44.44.44.31", "name": "Keysight 34401A",
            "identity": {"make": "Keysight", "model": "34401A", "serial": serial, "protocol": "visa",
                         "is_online": True, "last_seen": int(time.time())}}


class Aliases(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.lib = Library(root / "library")
        self.lib.save({"id": "keysight/34401a", "maker": "keysight", "manufacturer": "Keysight", "model": "34401A",
                       "category": "Test & Measurement", "ports": [{"group": "HI", "side": "input", "count": 1}]})
        self.engine = ThreadingHTTPServer(("127.0.0.1", 0), FakeEngine)
        threading.Thread(target=self.engine.serve_forever, daemon=True).start()
        self.reg = I.Instances(self.lib, root / "state", f"http://127.0.0.1:{self.engine.server_port}")

    def tearDown(self):
        self.engine.shutdown()
        self.engine.server_close()
        self.tmp.cleanup()

    def site_occurrence(self):
        """(GlobalId, APK_Identity) of the registry's one device in the site model."""
        recs = json.loads(json.dumps(list(self.reg.records.values())))
        doc = {"schema": B.SCHEMA, "name": "Bench", "instances": [], "connections": []}
        E = B.parse_minimal(B.build(doc, self.lib, recs))
        for rel in (e for e in E.values() if e.type == "IFCRELDEFINESBYPROPERTIES"):
            pdef = E[rel.args[5].id]
            if pdef.args[2] == "APK_Identity":
                occ = E[rel.args[4][0].id]
                props = {E[r.id].args[0]: B._plain(E[r.id].args[2]) for r in pdef.args[4]}
                return occ.args[0], props
        return None, None

    def test_mac_then_serial_keeps_the_first_key_and_its_global_id(self):
        ROSTER[:] = [unnamed()]
        self.reg.poll()
        first = self.reg.records[f"mac:{MAC}"]
        born = first["first_seen"]
        ROSTER[:] = [named()]
        self.reg.poll()
        key = "serial:keysight:34401a:MY0031"
        self.assertEqual(sorted(self.reg.records), [key])   # moved, not doubled
        rec = self.reg.records[key]
        self.assertEqual((rec["aliases"], rec["first_seen"], rec["key"]), ([f"mac:{MAC}"], born, key))
        self.assertNotIn("unidentified", rec)
        self.assertEqual(I.first_key(rec), f"mac:{MAC}")
        self.assertEqual(self.reg.get(f"mac:{MAC}")["key"], key)   # the old key still finds it
        gid, ident = self.site_occurrence()
        self.assertEqual(gid, ifc.guid("inst", f"mac:{MAC}"))
        self.assertEqual((ident["IdentityKey"], ident["IdentityAliases"]), (key, [f"mac:{MAC}"]))
        # saved and read back
        again = I.Instances(self.lib, Path(self.tmp.name) / "state")
        self.assertEqual(again.records[key]["aliases"], [f"mac:{MAC}"])

    def test_a_key_another_row_still_answers_to_is_never_taken(self):
        gateway = unnamed()
        ROSTER[:] = [gateway]
        self.reg.poll()
        ROSTER[:] = [gateway, named()]   # the gateway's MAC, and an instrument behind it that shares it
        self.reg.poll()
        self.assertIn(f"mac:{MAC}", self.reg.records)
        self.assertNotIn("aliases", self.reg.records["serial:keysight:34401a:MY0031"])

    def test_a_record_with_no_alias_keeps_its_key_guid(self):
        ROSTER[:] = [named()]
        self.reg.poll()
        gid, ident = self.site_occurrence()
        self.assertEqual(gid, ifc.guid("inst", "serial:keysight:34401a:MY0031"))
        self.assertNotIn("IdentityAliases", ident)

    def test_an_address_is_never_an_alias(self):
        rec = {"key": "serial:x:y:1", "aliases": ["ip:44.44.44.9", "mac:aa:bb:cc:dd:ee:ff"]}
        self.assertEqual(I.first_key(rec), "mac:aa:bb:cc:dd:ee:ff")
        self.assertEqual(B._Model.aliases(rec), ["mac:aa:bb:cc:dd:ee:ff"])


if __name__ == "__main__":
    unittest.main()
