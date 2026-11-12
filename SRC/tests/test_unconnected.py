# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Declared but unconnected (bim/unconnected.py): GET /api/bim/bench/unconnected lists an instance's declared
terminals with no connection; GET /api/bim/bench/frame maps a device panel's frame elements onto the bench
instance its device is (by identity, never an IP alone), says what is at each far end or that it needs
connecting, and proposes a far end from the element's words when one candidate clearly leads."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
from bim import unconnected as U  # noqa: E402
from bim.bench import Bench  # noqa: E402
from bim.server import Handler  # noqa: E402
from bim.store import Library  # noqa: E402

SEED = SRC / "bench" / "seed.bench.json"
LIB = None
GATEWAY = "00:30:d3:05:70:7e"
RESOURCE = "TCPIP::44.44.44.222::gpib7,10::INSTR"


def library():
    global LIB
    if LIB is None:
        LIB = Library(SRC / "library")
        LIB.get("")
    return LIB


class Live:
    """The registry as the router's panel leaves it: the box under the gateway's MAC, no serial."""
    def __init__(self, gateway_mac=GATEWAY):
        self.rows = [{"key": f"mac:{GATEWAY}/gpib7,10", "state": "online", "resource": RESOURCE}]
        if gateway_mac:
            self.rows.append({"key": f"mac:{gateway_mac}", "state": "online", "unidentified": True,
                              "mac": gateway_mac, "address": "44.44.44.222"})

    def listing(self, states, unidentified=False):
        return {"items": [r for r in self.rows if unidentified or not r.get("unidentified")]}


class Panels:
    def __init__(self):
        self.lock = threading.RLock()
        self.by_key = {"3235_44-44-44-222-gpib7-10": {"key": "3235_44-44-44-222-gpib7-10", "resource": RESOURCE,
                                                      "serial": None, "model": "3235"}}


def coax_card(slot=0):
    rows = [U.parse_el(f"row:{slot}:{(i + 1) * 10}:SCOPE IN {i + 1}") for i in range(4)]
    labels = ["Patch Panel OUT", "Patch Panel IN", "HP-xformer 1 IN", "HP-xformer 2 IN",
              "TO AMPLIFIER L", "TO AMPLIFIER R", "From Signal Gen", "From Signal Gen"]
    return rows + [U.parse_el(f"column:{slot}:{i + 1}:{lab}") for i, lab in enumerate(labels)]


class DeclaredButUnconnected(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bench = Bench(library(), self.tmp.name, SEED)
        self.cfg = U.config()

    def tearDown(self):
        self.tmp.cleanup()

    def doc(self):
        return U._doc(self.bench)

    def test_the_router_declares_168_and_none_is_connected(self):
        body = U.instance_body(self.doc(), "U19")
        self.assertEqual((body["declared"], body["connected"], body["unconnected"]), (168, 0, 168))
        self.assertEqual(body["summary"], "0 of 168 terminals connected · 168 need connecting")
        self.assertEqual(len(body["items"]), 168)

    def test_a_patch_moves_a_terminal_to_connected_with_its_far_end(self):
        self.bench.put_connection("P1", {"a": {"ref": "U19", "pin": "U19:O53"}, "b": {"ref": "U20", "pin": "U20:O1"}})
        body = U.instance_body(self.doc(), "U19")
        self.assertEqual(body["summary"], "1 of 168 terminals connected · 167 need connecting")
        row = body["connected_terminals"][0]
        self.assertEqual(row["pin"], "U19:O53")
        self.assertEqual(row["far"]["ref"], "U20")
        self.assertEqual(row["far"]["label"], "33210A · MY48000299 · OUT")
        self.assertNotIn("U19:O53", [t["pin"] for t in body["items"]])
        summary = {r["ref"]: r for r in U.summary_body(self.doc())["items"]}
        self.assertEqual(summary["U19"]["unconnected"], 167)

    def test_each_crosspoint_label_finds_its_terminal_by_the_config_pattern(self):
        body = U.frame_body(self.doc(), "U19", coax_card(0), self.cfg, library())
        by = {e["code"]: e for e in body["elements"]}
        self.assertEqual(by["X0-R10"]["pin"], "U19:I57")
        self.assertEqual(by["X0-C01"]["terminal"], "X0-C01 SIGNAL GEN")
        self.assertEqual(by["X0-R10"]["state"], "needs_connecting")
        # the sheet left columns 4, 5, 7 and 8 blank: the bench declares no terminal there
        self.assertEqual({c for c, e in by.items() if e["state"] == "not_declared"}, {"X0-C04", "X0-C05", "X0-C07", "X0-C08"})
        self.assertEqual(body["frame"]["needs_connecting"] + body["frame"]["not_declared"], 12)

    def test_a_clear_lead_is_a_proposal_and_a_tie_is_not(self):
        by = {e["code"]: e for e in U.frame_body(self.doc(), "U19", coax_card(0), self.cfg, library())["elements"]}
        # "to 33:33210A" in the terminal's own signal: one 33210A on the bench, and its OUT
        self.assertEqual((by["X0-C01"]["proposal"]["ref"], by["X0-C01"]["proposal"]["pin"]), ("U20", "U20:O1"))
        # "to 06:54641D-001": two 54641Ds — candidates, no proposal
        self.assertIsNone(by["X0-R10"]["proposal"])
        self.assertEqual({c["ref"] for c in by["X0-R10"]["candidates"][:2]}, {"U27", "U28"})

    def test_a_used_far_end_is_never_proposed_again(self):
        self.bench.put_connection("P1", {"a": {"ref": "U19", "pin": "U19:O53"}, "b": {"ref": "U20", "pin": "U20:O1"}})
        el = [U.parse_el("column:1:1:Patch Panel OUT")]
        row = U.frame_body(self.doc(), "U19", el, self.cfg, library())["elements"][0]
        self.assertNotIn("U20:O1", [c["pin"] for c in row["candidates"]])
        connected = U.frame_body(self.doc(), "U19", [U.parse_el("column:0:1:x")], self.cfg, library())["elements"][0]
        self.assertEqual(connected["state"], "connected")
        self.assertEqual(connected["far"]["pin"], "U20:O1")

    def test_a_relay_channel_is_its_number(self):
        row = U.frame_body(self.doc(), "U19", [U.parse_el("channel::701:Ch 1 (L)")], self.cfg, library())["elements"][0]
        self.assertEqual(row["terminal"], "701 Left / Odd")

    def test_the_panel_finds_its_instance_through_the_gateway_mac(self):
        bench = Bench(library(), self.tmp.name, SEED, Live())
        self.assertEqual(U.resolve(bench, Live(), Panels(), wants=["Device_Consoles", "3235_44-44-44-222-gpib7-10"]),
                         ("U19", "gpib"))
        self.assertEqual(U.resolve(bench, Live(), None, wants=[RESOURCE])[0], "U19")

    def test_an_address_alone_finds_nothing(self):
        bench = Bench(library(), self.tmp.name, SEED, Live(gateway_mac=None))
        ref, why = U.resolve(bench, Live(gateway_mac=None), Panels(), wants=["3235_44-44-44-222-gpib7-10"])
        self.assertIsNone(ref)
        self.assertIn("no bench instance", why)

    def test_the_tunables_are_config_not_code(self):
        self.assertEqual(self.cfg["frame"]["row"], "X{slot}-R{n}")
        self.assertIn("in", self.cfg["propose"]["stop"])
        self.assertEqual(U.code("column", "1", "6", self.cfg), "X1-C06")


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        Handler.library = library()
        Handler.instances, Handler.panels = Live(), Panels()
        Handler.bench = Bench(library(), cls.tmp.name, SEED, Handler.instances)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}/api/bim"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        Handler.instances = Handler.panels = None
        cls.tmp.cleanup()

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_unconnected_summary_and_one(self):
        code, body = self.get("/bench/unconnected")
        self.assertEqual(code, 200)
        self.assertIn("U19", [r["ref"] for r in body["items"]])
        code, body = self.get("/bench/unconnected?ref=U19")
        self.assertEqual((code, body["unconnected"], body["joined_by"]), (200, 168, "ref"))
        self.assertEqual(self.get("/bench/unconnected?ref=U999")[0], 404)

    def test_frame_by_the_frame_path(self):
        q = urllib.parse.urlencode([("path", "Device_Consoles/3235_44-44-44-222-gpib7-10/0_Coax/0_left.json"),
                                    ("el", "row:0:10:SCOPE IN 1"), ("el", "column:0:1:Patch Panel OUT"), ("free", "1")])
        code, body = self.get("/bench/frame?" + q)
        self.assertEqual((code, body["ref"], body["joined_by"]), (200, "U19", "gpib"))
        self.assertEqual(body["summary"], "0 of 168 terminals connected · 168 need connecting")
        self.assertEqual(body["elements"][1]["proposal"]["pin"], "U20:O1")
        self.assertTrue(body["free"])
        self.assertNotIn("U19", {f["ref"] for f in body["free"]})


if __name__ == "__main__":
    unittest.main()
