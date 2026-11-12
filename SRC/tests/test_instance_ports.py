# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""ROAD-3688: one instance's own ports (a connector dropped on it in the CAD) — written on 8150, read on
both doors, pushed over the 8160 socket; the part type is never touched."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import ifc  # noqa: E402
from bim import instance_ports as IP  # noqa: E402
from bim import libraryapp as A  # noqa: E402
from bim import projects as PR  # noqa: E402
from bim import server as S  # noqa: E402
from bim.store import Library  # noqa: E402
from test_library_app import WS, write  # noqa: E402
from test_projects import DEVICES, FakeBench  # noqa: E402

DROPPED = {"ports": [{"id": "RECEIVER_1", "side": "input", "label": "RECEIVER 1", "connector": "DANTE-RX2",
                      "domain": "network", "junk": "dropped"}],
           "port_connectors": {"RECEIVER_0": "DANTE-RX2"}}


class Model(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "lib"
        root.mkdir()
        write(root, "acme", "Mixer 8", "Audio", ports=[{"group": "OUT", "side": "output"}])
        self.lib = Library(root)
        self.bench = FakeBench([{"ref": "U1", "name": "Bench mixer", "part": "acme/mixer-8", "kind": "device"}])
        self.p = PR.Projects(self.lib, Path(self.tmp.name) / "state", self.bench)
        self.ip = IP.of(self.p)

    def tearDown(self):
        self.tmp.cleanup()

    def test_put_get_persist_and_clear(self):
        self.assertEqual(self.ip.get("bench", "U1")["ports"], [], "no own ports until a connector is dropped")
        got = []
        self.p.listeners.append(got.append)
        rec = self.ip.put("bench", "U1", DROPPED)
        self.assertEqual(rec["globalId"], ifc.guid("bench", "Bench", "inst", "U1"), "keyed by the occurrence")
        self.assertEqual(rec["ports"], [{"id": "RECEIVER_1", "side": "input", "label": "RECEIVER 1",
                                         "connector": "DANTE-RX2", "domain": "network"}], "the CAD's Port shape, nothing else")
        self.assertEqual(rec["port_connectors"], {"RECEIVER_0": "DANTE-RX2"})
        self.assertEqual(rec["part"], "acme/mixer-8")
        self.assertEqual(got[-1]["event"], "ports")
        again = IP.InstancePorts(self.p, Path(self.tmp.name) / "state")
        self.assertEqual(again.get("bench", "U1")["port_connectors"], {"RECEIVER_0": "DANTE-RX2"}, "persists")
        self.assertEqual(self.lib.get("acme/mixer-8")["ports"], [{"group": "OUT", "side": "output"}],
                         "the part type is not touched")
        self.ip.put("bench", "U1", {"ports": [], "port_connectors": {}})
        self.assertEqual(self.ip.get("bench", "U1")["ports"], [], "an empty write is back to the type's ports")
        self.ip.put("bench", "U1", DROPPED)
        self.assertTrue(self.ip.delete("bench", "U1"))
        self.assertFalse(self.ip.delete("bench", "U1"))

    def test_own_ports_are_the_occurrences_apk_placement_in_the_project_ifc(self):
        """ROAD-3708: the record lands in projects/<id>.ifc as the occurrence's APK_Placement.Ports /
        PortConnectors and reads back; an instance without own ports carries none."""
        from bim import bench_ifc
        self.p.import_devices("stadium", {"name": "Stadium", "devices": DEVICES})
        self.ip.put("stadium", "D1", DROPPED)
        text = self.p.ifc("stadium")
        self.assertIn("IFCPROPERTYSET(", text)
        self.assertIn("'Ports'", text)
        self.assertIn("'PortConnectors'", text)
        back = {i["ref"]: i for i in bench_ifc.bench_from_ifc(text)["instances"]}
        self.assertEqual(back["D1"]["ports"], self.ip.get("stadium", "D1")["ports"])
        self.assertEqual(back["D1"]["port_connectors"], {"RECEIVER_0": "DANTE-RX2"})
        self.assertNotIn("ports", back["D3"])
        self.assertEqual(bench_ifc.unmapped(self.p.ifc_doc("stadium")), [])
        rows = {r["id"]: r for r in self.p.view("stadium")["instances"]}   # the palette's Project view
        self.assertEqual((rows["D1"]["ports"][0]["id"], rows["D1"]["port_connectors"]), ("RECEIVER_1", {"RECEIVER_0": "DANTE-RX2"}))
        self.assertNotIn("ports", rows["D3"])
        bench = IP.of(PR.Projects(self.lib, Path(self.tmp.name) / "state", self.bench))   # a restart reads it from disk
        self.assertEqual(bench.get("stadium", "D1")["port_connectors"], {"RECEIVER_0": "DANTE-RX2"})
        self.ip.delete("stadium", "D1")
        self.assertNotIn("'PortConnectors'", self.p.ifc("stadium"))

    def test_refuses_what_is_not_a_port_or_an_instance(self):
        with self.assertRaises(LookupError):
            self.ip.put("bench", "U9", DROPPED)
        with self.assertRaises(LookupError):
            self.ip.put("nowhere", "U1", DROPPED)
        for body in ({"ports": [{"id": "A", "side": "left"}]}, {"ports": [{"side": "input"}]},
                     {"ports": [{"id": "A", "side": "input"}, {"id": "A", "side": "output"}]},
                     {"ports": "A"}, {"port_connectors": {"A": ""}}):
            with self.assertRaises(ValueError, msg=json.dumps(body)):
                self.ip.put("bench", "U1", body)


class Doors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "lib"
        root.mkdir()
        write(root, "acme", "Mixer 8", "Audio")
        self.lib = Library(root)
        self.projects = PR.Projects(self.lib, Path(self.tmp.name) / "state", None)
        self.projects.import_devices("stadium", {"devices": DEVICES[:1]})
        handler = type("H", (S.Handler,), {"library": self.lib, "bench": None, "instances": None, "panels": None,
                                           "projects": self.projects})
        self.api = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.api.serve_forever, daemon=True).start()
        self.app, _ = A.serve(self.lib, 0, "127.0.0.1", every=0.2, projects=self.projects)
        self.w = f"http://127.0.0.1:{self.api.server_address[1]}/api/bim"
        self.r = f"http://127.0.0.1:{self.app.server_address[1]}/api/bim"

    def tearDown(self):
        for s in (self.api, self.app):
            s.shutdown()
            s.server_close()
        self.tmp.cleanup()

    def call(self, method, url, body=None):
        req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_write_on_8150_read_on_both_pushed_on_8160(self):
        ws = WS(self.app.server_address[1])
        self.assertEqual(ws.recv()["type"], "hello")
        url = "/projects/stadium/instances/D1/ports"
        self.assertEqual(self.call("PUT", self.r + url, DROPPED)[0], 405, "8160 is read-only")
        code, rec = self.call("PUT", self.w + url, DROPPED)
        self.assertEqual((code, rec["ports"][0]["id"]), (200, "RECEIVER_1"))
        push = ws.recv()
        self.assertEqual((push["type"], push["event"], push["instance"]), ("projects", "ports", "D1"))
        for door in (self.w, self.r):
            code, rec = self.call("GET", door + url)
            self.assertEqual((code, rec["port_connectors"]), (200, {"RECEIVER_0": "DANTE-RX2"}))
        self.assertEqual(self.call("PUT", self.w + "/projects/stadium/instances/D9/ports", DROPPED)[0], 404)
        self.assertEqual(self.call("PUT", self.w + url, {"ports": [{"id": "x", "side": "up"}]})[0], 422)
        code, rec = self.call("DELETE", self.w + url)
        self.assertEqual((code, rec["ports"]), (200, []))
        # the project routes beside it still answer
        self.assertEqual(self.call("PUT", self.w + "/projects/stadium/assignments/D1", {"drawing": "FOH.dxf"})[0], 200)
        ws.close()


if __name__ == "__main__":
    unittest.main()
