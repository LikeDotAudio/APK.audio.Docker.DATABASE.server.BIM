# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""One cable per terminal (ROAD-3581, simulation-bench-3): PUT /api/bim/bench/connections/<id> refuses with
409 + contracts/problems code bench_terminal_in_use a patch whose a or b end another connection already ends.
IfcPort.ConnectedTo / ConnectedFrom are each SET [0:1]. The seed's shared assumed fabric is kept and listed."""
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
from bim import bench_ifc as B  # noqa: E402
from bim.bench import Bench, TerminalInUse  # noqa: E402
from bim.server import Handler  # noqa: E402
from bim.store import Library  # noqa: E402

SEED = SRC / "bench" / "seed.bench.json"
PROBLEMS = SRC.parents[3] / "contracts" / "problems" / "problems.json"
LIB = None


def library():
    global LIB
    if LIB is None:
        LIB = Library(SRC / "library")
        LIB.get("")
    return LIB


def free_pins(doc, domain, n):
    used = {B._end_key(c[e]) for c in doc["connections"] for e in ("a", "b")}
    out = [{"ref": i["ref"], "pin": t["pin"]} for i in doc["instances"] for t in i["terminals"]
           if t["domain"] == domain and ("pin", i["ref"], t["pin"]) not in used]
    return out[:n]


class OneCablePerTerminal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bench = Bench(library(), self.tmp.name, SEED)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_seed_keeps_its_shared_fabric_and_lists_it(self):
        shared = {(r["ref"], r.get("pin") or r.get("port")): len(r["connections"]) for r in self.bench.shared_terminals()}
        self.assertEqual(shared, {("U106", "U106:C1"): 102, ("U107", "U107:C1"): 11})
        self.assertEqual(len(self.bench.doc["connections"]), 113)   # nothing dropped

    def test_a_second_patch_on_a_used_terminal_is_refused(self):
        a, b, c = free_pins(self.bench.doc, "audio", 3)
        self.bench.put_connection("Bench:P1", {"a": a, "b": b, "domain": "audio"})
        for body in ({"a": a, "b": c}, {"a": c, "b": b}):
            with self.assertRaises(TerminalInUse) as cm:
                self.bench.put_connection("Bench:P2", dict(body, domain="audio"))
            self.assertEqual(cm.exception.code, "bench_terminal_in_use")
            self.assertEqual(cm.exception.other, "Bench:P1")
        self.assertEqual([x["id"] for x in self.bench.doc["connections"] if x["kind"] == "patched"], ["Bench:P1"])
        # the same id again is an update of itself, not a second cable; moving an end frees the old one
        self.bench.put_connection("Bench:P1", {"a": a, "b": c, "domain": "audio"})
        other = next(p for p in free_pins(self.bench.doc, "audio", 5) if p != b)
        self.bench.put_connection("Bench:P2", {"a": b, "b": other, "domain": "audio"})
        # an assumed (seed) connection's terminal counts too: the shared fabric takes no patch
        with self.assertRaises(TerminalInUse):
            self.bench.put_connection("Bench:P3", {"a": {"ref": "U106", "pin": "U106:C1"},
                                                   "b": free_pins(self.bench.doc, "network", 1)[0]})
        self.assertTrue(self.bench.delete_connection("Bench:P1"))
        self.bench.put_connection("Bench:P4", {"a": a, "b": c, "domain": "audio"})   # free again

    def test_the_problem_code_is_in_the_catalogue(self):
        if not PROBLEMS.is_file():
            self.skipTest("contracts/ not beside this repo")
        entry = json.loads(PROBLEMS.read_text("utf-8"))["problems"][TerminalInUse.code]
        self.assertTrue(entry["title"] and entry["cause"] and entry["fix"])


class TheServerAnswers409(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        Handler.library = library()
        Handler.bench = Bench(library(), self.tmp.name, SEED)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}/api/bim"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        Handler.bench = None
        self.tmp.cleanup()

    def put(self, cid, body):
        req = urllib.request.Request(f"{self.base}/bench/connections/{cid}", method="PUT", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_put_twice_on_one_terminal(self):
        a, b, c = free_pins(Handler.bench.doc, "audio", 3)
        self.assertEqual(self.put("Bench:P1", {"a": a, "b": b, "domain": "audio"})[0], 200)
        status, body = self.put("Bench:P2", {"a": c, "b": b, "domain": "audio"})
        self.assertEqual(status, 409)
        self.assertEqual(set(body), {"error", "code", "status"})
        self.assertEqual((body["code"], body["status"]), ("bench_terminal_in_use", 409))
        self.assertIn("Bench:P1", body["error"])
        # an assumed row is still refused as before (409, not this code)
        status, body = self.put("L1", {"a": a, "b": c})
        self.assertEqual((status, body["code"]), (409, "bad_input"))


if __name__ == "__main__":
    unittest.main()
