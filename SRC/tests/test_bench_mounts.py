# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""A mount checked on the server (ROAD-3582, IFC-CORE-DELTAS racks-2), bim/racks.py:

  * PUT /api/bim/bench/mounts/<ref> refuses (422, nothing written) a mount in no rack, an ru off the rack's
    units, or over another device on the same face; front and rear are separate rails;
  * a payload over the rack's static load rating lands, with the rack_overload warning;
  * GET /api/bim/rollup?rig=bench is bench_ifc.rollups (bim/rollup.py) + a per-rack summary + the problems.
"""
import copy
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tests"))
from bim import bench_ifc as B  # noqa: E402
from bim import racks as K  # noqa: E402
from bim.bench import Bench  # noqa: E402
from bim.server import Handler  # noqa: E402
import test_bench_racks as T  # noqa: E402   (its rack fixture: R1 42 U rated 40 kg, two 2 U amps, a 1 U PDU)


class Lib(dict):
    def maybe_reload(self):
        return None


def bench(tmp, kg=None):
    doc, lib = T.doc(**({"kg": kg} if kg is not None else {}))
    b = Bench(Lib(lib), tmp, None)
    b.doc = dict(doc, source=None)
    return b


class TheRule(unittest.TestCase):
    def setUp(self):
        self.doc, self.lib = T.doc()

    def why(self, ref, mount):
        return [p["why"] for p in K.mount_problems(self.doc, self.lib, ref, mount)]

    def test_heights_and_capacity(self):
        self.assertEqual(2, K.height_u(self.lib["test/amp"]))
        self.assertEqual(1, K.height_u(self.lib["test/speaker"]))      # no rack units: 1 U
        self.assertEqual(42, K.capacity_u(self.lib["test/rack42"]))

    def test_a_free_slot_fits(self):
        self.assertEqual([], self.why("S1", {"in": "R1", "ru": 20, "face": "front"}))
        self.assertEqual([], self.why("U1", {"in": "R1", "ru": 34, "face": "front"}))   # its own units are free to it

    def test_bounds(self):
        self.assertIn("U1 is 2 U: at U42 it reaches U43, over the top of R1 (42 U)",
                      self.why("U1", {"in": "R1", "ru": 42, "face": "front"}))
        self.assertTrue(self.why("U1", {"in": "R1", "ru": 0, "face": "front"}))
        self.assertTrue(self.why("U1", {"in": "R1", "ru": 2.5, "face": "front"}))
        self.assertTrue(self.why("U1", {"in": "R1", "ru": True, "face": "front"}))
        self.assertTrue(self.why("U1", {"in": "R1", "ru": 3, "face": "side"}))
        self.assertTrue(self.why("U1", {"in": "S1", "ru": 3}))                     # the speaker is no rack
        self.assertTrue(self.why("R1", {"in": "R1", "ru": 3}))
        self.assertTrue(self.why("U1", {"in": "R1", "ru": 3, "shelf": 1}))
        self.assertEqual("http_not_found", K.mount_problems(self.doc, self.lib, "nobody", {})[0]["code"])

    def test_no_overlap_per_face(self):
        # U1 holds U34-U35 front; U2 holds U10-U11 rear; P1 holds U1 front
        self.assertIn("U35 on the front of R1 is already held by U1",
                      self.why("S1", {"in": "R1", "ru": 35, "face": "front"}))
        self.assertIn("U10-U11 on the rear of R1 is already held by U2",
                      self.why("U1", {"in": "R1", "ru": 10, "face": "rear"}))
        self.assertEqual([], self.why("U1", {"in": "R1", "ru": 10, "face": "front"}))   # the other rail
        self.assertTrue(self.why("S1", {"in": "R1", "ru": 1}))                          # no face is the front


class PutMount(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_refused_writes_nothing(self):
        b = bench(self.tmp.name)
        before = copy.deepcopy(b.doc)
        with self.assertRaises(K.MountRefused) as cm:
            K.put_mount(b, "S1", {"in": "R1", "ru": 34, "face": "front"})
        self.assertEqual("bad_input", cm.exception.problems[0]["code"])
        self.assertEqual(before, b.doc)
        self.assertFalse(b.state.exists() or b.twin.exists())

    def test_lands_with_both_files_and_the_overload_warning(self):
        b = bench(self.tmp.name)          # rated 40 kg: 20 + 20 + 3 kg is already over it
        out = K.put_mount(b, "S1", {"in": "R1", "ru": 20, "face": "rear"})
        self.assertEqual({"in": "R1", "ru": 20, "face": "rear"}, out["mount"])
        self.assertEqual(["rack_overload"], [w["code"] for w in out["warnings"]])
        self.assertTrue(b.state.is_file() and b.twin.is_file())
        stored = json.loads(b.state.read_text("utf-8"))
        self.assertEqual(out["mount"], next(i for i in stored["instances"] if i["ref"] == "S1")["mount"])
        self.assertEqual(B.build(stored, b.library), b.twin.read_text("utf-8"))

    def test_unmount_and_a_rating_that_holds(self):
        b = bench(self.tmp.name, kg=500)
        out = K.put_mount(b, "U1", {"in": None})
        self.assertEqual((None, []), (out["mount"], out["warnings"]))
        self.assertNotIn("mount", next(i for i in b.doc["instances"] if i["ref"] == "U1"))
        with self.assertRaises(KeyError):
            K.put_mount(b, "nobody", {"in": "R1", "ru": 3})

    def test_rollup_body(self):
        b = bench(self.tmp.name)
        body = K.rollup_body(b)
        stored = {k: v for k, v in b.doc.items() if k != "source"}
        self.assertEqual(B.rollups(stored, b.library), body["rollup"])
        self.assertEqual(43, body["racks"]["R1"]["payloadKg"])
        self.assertEqual(42, body["racks"]["R1"]["capacity_u"])
        self.assertIs(True, body["racks"]["R1"]["overload"])
        self.assertEqual(B.rack_problems(stored, b.library), body["problems"])
        with self.assertRaises(KeyError):
            K.rollup_body(b, "drawing-7")


class OverHttp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        Handler.bench = bench(self.tmp.name)
        Handler.library = Handler.bench.library
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}/api/bim"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        Handler.bench = None
        Handler.library = None
        self.tmp.cleanup()

    def call(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_put_and_rollup(self):
        status, body = self.call("PUT", "/bench/mounts/S1", {"in": "R1", "ru": 34})
        self.assertEqual((422, "bad_input"), (status, body["code"]))
        self.assertIn("already held by U1", body["error"])
        self.assertEqual("R1", body["problems"][0]["rack"])
        status, body = self.call("PUT", "/bench/mounts/S1", {"in": "R1", "ru": 20, "face": "front"})
        self.assertEqual(200, status)
        self.assertEqual("rack_overload", body["warnings"][0]["code"])
        self.assertEqual(404, self.call("PUT", "/bench/mounts/nobody", {"in": "R1", "ru": 3})[0])
        status, body = self.call("GET", "/rollup?rig=bench")
        self.assertEqual(200, status)
        self.assertEqual(43, body["racks"]["R1"]["payloadKg"])          # the speaker states no weight
        self.assertEqual(930, body["racks"]["R1"]["watts"])             # 2 x 450 W + its 30 W
        self.assertEqual(404, self.call("GET", "/rollup?rig=elsewhere")[0])


if __name__ == "__main__":
    unittest.main()
