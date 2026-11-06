# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""One cable per terminal (ROAD-3581, simulation-bench-3): PUT /api/bim/bench/connections/<id> refuses with
409 + contracts/problems code bench_terminal_in_use a patch whose a or b end another connection already ends.
IfcPort.ConnectedTo / ConnectedFrom are each SET [0:1]. It holds everywhere (ROAD-3598 answer 10): the assumed
switch and access point have one port per link, and a stored bench from before is migrated on load."""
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
from bim.bench import BACKUP, Bench, TerminalInUse, split_shared_terminals  # noqa: E402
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

    def test_the_seed_shares_no_terminal_one_fabric_port_per_link(self):
        self.assertEqual(self.bench.shared_terminals(), [])
        self.assertEqual(len(self.bench.doc["connections"]), 113)   # nothing dropped
        inst = {i["ref"]: i for i in self.bench.doc["instances"]}
        fabric = [t for t in inst["U106"]["terminals"] if t.get("group") == "fabric"]
        cell = [t for t in inst["U107"]["terminals"] if t.get("group") == "cell"]
        self.assertEqual((len(fabric), len(cell)), (102, 11))
        # the old terminal is the first port: same pin, id (so GlobalId), now named `<name> 1`
        self.assertEqual((fabric[0]["pin"], fabric[0]["terminal"]), ("U106:C1", "fabric 1"))
        self.assertEqual((cell[0]["pin"], cell[0]["terminal"]), ("U107:C1", "cell 1"))
        self.assertEqual(next(t for t in inst["U107"]["terminals"] if t["pin"] == "U107:C2")["terminal"], "uplink")
        self.assertEqual(len({t["pin"] for i in inst.values() for t in i["terminals"]}),
                         sum(len(i["terminals"]) for i in inst.values()))
        self.assertEqual(split_shared_terminals(json.loads(json.dumps(self.bench.doc))), [])   # idempotent
        self.assertEqual(B.build(self.bench.doc, library()).count("FansOutOf"), 0)

    def test_a_stored_bench_with_a_shared_fabric_is_migrated_with_a_backup(self):
        doc = {"schema": "apk.bim.bench/1", "name": "Bench", "instances": [
            {"ref": "S", "name": "Assumed Switch", "part": "unidentified/assumed-switch", "kind": "assumed",
             "terminals": [{"pin": "S:C1", "id": "C1", "side": "connection", "index": 1, "terminal": "fabric",
                            "domain": "network", "signal": "assumed switch fabric — 3 wired endpoint(s)",
                            "node": "S_C1_fabric", "status": "declared", "sheet": {"dx": 1, "dy": 2}}]},
        ] + [{"ref": r, "name": r, "part": "unidentified/assumed-switch", "kind": "device",
              "terminals": [{"pin": f"{r}:C1", "id": "C1", "side": "connection", "index": 1, "terminal": "eth0",
                             "domain": "network"}]} for r in ("D1", "D2", "D3")],
            "connections": [{"id": f"L{n}", "kind": "assumed", "medium": "wired", "domain": "network",
                             "a": {"ref": f"D{n}", "pin": f"D{n}:C1", "terminal": "eth0"},
                             "b": {"ref": "S", "pin": "S:C1", "terminal": "fabric"}} for n in (1, 2, 3)]}
        state = Path(self.tmp.name) / "old"
        state.mkdir()
        text = json.dumps(doc, indent=1) + "\n"
        (state / "bench.json").write_text(text, "utf-8")
        bench = Bench(library(), state, SEED)
        self.assertEqual((state / BACKUP).read_text("utf-8"), text)   # the document before, as it was
        self.assertEqual(bench.shared_terminals(), [])
        stored = json.loads((state / "bench.json").read_text("utf-8"))
        self.assertEqual([c["b"] for c in stored["connections"]],
                         [{"ref": "S", "pin": f"S:C{n}", "terminal": f"fabric {n}"} for n in (1, 2, 3)])
        twin = (state / "bench.ifc").read_text("utf-8")
        self.assertEqual(twin, B.build(stored, library()))
        self.assertIn(B.ifc.guid("bench", "Bench", "inst", "S", "port", "C1"), twin)   # the old terminal keeps its GlobalId
        Bench(library(), state, SEED)   # a second load changes nothing, keeps the first backup
        self.assertEqual((state / BACKUP).read_text("utf-8"), text)
        self.assertEqual(json.loads((state / "bench.json").read_text("utf-8")), stored)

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
        # an assumed (seed) connection's terminal counts too: a used fabric port takes no patch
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
