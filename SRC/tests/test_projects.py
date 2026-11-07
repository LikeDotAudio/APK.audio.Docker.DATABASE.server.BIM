# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""ROAD-3577: projects are IfcProjects whose instances are occurrences; the bench is project #1;
a device list imports; placing / freeing is a write on 8150, pushed over the 8160 socket."""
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
from bim import bench_ifc, ifc  # noqa: E402
from bim import libraryapp as A  # noqa: E402
from bim import projects as PR  # noqa: E402
from bim import server as S  # noqa: E402
from bim.store import Library  # noqa: E402
from test_library_app import WS, write  # noqa: E402


class FakeBench:
    def __init__(self, instances):
        self.lock = threading.RLock()
        self.doc = {"schema": bench_ifc.SCHEMA, "name": "Bench", "instances": instances, "connections": []}


DEVICES = [{"make": "Acme", "model": "Mixer 8", "name": "FOH mixer", "location": "FOH"},
           {"make": "acme", "model": "AMP-2", "name": "Stage amp", "location": "Stage left", "id": "AMP1"},
           {"make": "Nobody", "model": "X-1", "name": "Mystery box", "location": "Rack B"}]


class Model(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "lib"
        root.mkdir()
        write(root, "acme", "Mixer 8", "Audio", ports=[{"group": "OUT", "side": "output"}])
        write(root, "acme", "Amp 2", "Amplifier", model_aka=["AMP-2"])
        self.lib = Library(root)
        self.bench = FakeBench([{"ref": "U1", "name": "Bench mixer", "part": "acme/mixer-8", "group": "Desk", "kind": "device"},
                                {"ref": "N1", "name": "fabric", "part": "acme/mixer-8", "kind": "assumed"}])
        self.p = PR.Projects(self.lib, Path(self.tmp.name) / "state", self.bench)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_bench_is_project_one_and_its_rows_are_bench_ifc_occurrences(self):
        v = self.p.view("bench")
        self.assertEqual(self.p.ids()[0], "bench")
        self.assertEqual([i["id"] for i in v["instances"]], ["U1"], "an assumed node is not a device to place")
        gid = v["instances"][0]["occurrence"]["globalId"]
        self.assertEqual(gid, ifc.guid("bench", "Bench", "inst", "U1"))
        self.assertIn("'%s'" % gid, self.p.ifc("bench"), "the palette row IS bench.ifc's occurrence")
        self.assertEqual(v["instances"][0]["ref"]["part"], "acme/mixer-8")
        self.assertEqual(v["globalId"], ifc.guid("bench", "Bench", "project"))

    def test_import_resolves_keeps_the_unmatched_and_exports_ifc(self):
        v = self.p.import_devices("stadium", {"name": "Stadium", "devices": DEVICES})
        by = {i["id"]: i for i in v["instances"]}
        self.assertEqual(by["D1"]["part"], "acme/mixer-8")
        self.assertEqual(by["AMP1"]["part"], "acme/amp-2", "a model alias resolves")
        self.assertIsNone(by["D3"]["part"])
        self.assertIn("no part in the library", by["D3"]["unresolved"])
        self.assertEqual((v["total"], v["available"], v["unresolved"]), (3, 3, 1))
        text = self.p.ifc("stadium")
        self.assertIn("IFCPROJECT('%s'" % ifc.guid("bench", "stadium", "project"), text)
        for i in v["instances"]:
            self.assertIn("'%s'" % i["occurrence"]["globalId"], text, f"{i['id']} is an occurrence of the project model")
        self.assertEqual(bench_ifc.unmapped(self.p.ifc_doc("stadium")), [], "every project field has an IFC home")
        csv = self.p.import_devices("club", {"csv": "make,model,name,location\nAcme,Mixer 8,Desk,Booth\n"})
        self.assertEqual(csv["instances"][0]["part"], "acme/mixer-8")
        with self.assertRaises(PermissionError):
            self.p.import_devices("bench", {"devices": []})

    def test_assign_free_counts_and_one_drawing_at_a_time(self):
        self.p.import_devices("stadium", {"devices": DEVICES})
        got = []
        self.p.listeners.append(got.append)
        row = self.p.assign("stadium", "D1", {"drawing": "FOH.dxf", "sheet": "Model", "placement": 7})
        self.assertEqual(row["globalId"], ifc.guid("bench", "stadium", "inst", "D1"))
        v = self.p.view("stadium", drawing="FOH.dxf")
        self.assertEqual((v["placed"], v["available"], v["here"]), (1, 2, 1))
        self.assertEqual(v["by_category"]["Audio"], {"placed": 1, "available": 0, "here": 1})
        with self.assertRaises(PermissionError):
            self.p.assign("stadium", "D1", {"drawing": "Stage.dxf"})
        self.assertFalse(self.p.unassign("stadium", "D1", drawing="Stage.dxf"), "a stale drawing frees nothing")
        self.assertTrue(self.p.unassign("stadium", "D1", drawing="FOH.dxf"))
        self.assertEqual(self.p.view("stadium")["placed"], 0)
        self.assertEqual([m["event"] for m in got], ["assigned", "assigned"])
        again = PR.Projects(self.lib, Path(self.tmp.name) / "state", self.bench)
        self.assertEqual(again.view("stadium")["total"], 3, "projects.json persists")


class Doors(unittest.TestCase):
    """Writes on 8150 only; 8160 reads the same and pushes {"type": "projects"} over its socket."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "lib"
        root.mkdir()
        write(root, "acme", "Mixer 8", "Audio")
        self.lib = Library(root)
        self.projects = PR.Projects(self.lib, Path(self.tmp.name) / "state", None)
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

    def test_write_on_8150_read_and_pushed_on_8160(self):
        ws = WS(self.app.server_address[1])
        self.assertEqual(ws.recv()["type"], "hello")
        code, v = self.call("PUT", self.w + "/projects/stadium", {"name": "Stadium", "devices": DEVICES[:1]})
        self.assertEqual((code, v["total"]), (200, 1))
        self.assertEqual(ws.recv()["event"], "imported")
        self.assertEqual(self.call("PUT", self.r + "/projects/stadium", {"devices": []})[0], 405, "8160 is read-only")
        code, row = self.call("PUT", self.w + "/projects/stadium/assignments/D1", {"drawing": "FOH.dxf", "sheet": "Model"})
        self.assertEqual(code, 200)
        push = ws.recv()
        self.assertEqual((push["type"], push["event"], push["instance"], push["assignment"]["drawing"]),
                         ("projects", "assigned", "D1", "FOH.dxf"))
        code, v = self.call("GET", self.r + "/projects/stadium?drawing=FOH.dxf")
        self.assertEqual((code, v["here"], v["instances"][0]["assigned"]["drawing"]), (200, 1, "FOH.dxf"))
        self.assertEqual(self.call("PUT", self.w + "/projects/stadium/assignments/D1", {"drawing": "B.dxf"})[0], 409)
        self.assertEqual(self.call("DELETE", self.w + "/projects/stadium/assignments/D1?drawing=FOH.dxf")[0], 200)
        self.assertIsNone(ws.recv()["assignment"])
        code, listing = self.call("GET", self.w + "/projects")
        self.assertEqual([i["id"] for i in listing["items"]], ["bench", "stadium"])
        with urllib.request.urlopen(self.r + "/projects/stadium.ifc", timeout=5) as r:
            self.assertIn("IFCPROJECT(", r.read().decode())
        ws.close()


if __name__ == "__main__":
    unittest.main()
