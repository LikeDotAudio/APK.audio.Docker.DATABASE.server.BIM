# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The library app on its own port (ROAD-3570): the page, the read-only API with the
filter drawer's facets, the CSV, and the socket — query, stream, push, reconnect."""
import base64
import json
import os
import socket
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import libraryapp as A  # noqa: E402
from bim import part as P  # noqa: E402
from bim.store import Library  # noqa: E402


def write(root, maker, model, category, **extra):
    (root / maker).mkdir(exist_ok=True)
    (root / maker / "_maker.json").write_text(json.dumps({"id": maker, "name": maker.title()}))
    part = {"id": f"{maker}/{P.slug(model)}", "maker": maker, "manufacturer": maker.title(), "model": model,
            "category": category, **extra}
    (root / maker / f"{P.slug(model)}.bim.json").write_text(json.dumps(P.normalise(part)))


class WS:
    """A minimal RFC 6455 client: enough to talk to the library socket."""

    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=5)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /library/ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            head += self.s.recv(1)
        assert b" 101 " in head and A.ws_accept(key).encode() in head, head
        self.f = self.s.makefile("rb")

    def send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(data)
        head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, "big"))
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self, until=None, timeout=5):
        self.s.settimeout(timeout)
        while True:
            op, data = A.ws_read(self.f)
            if op is None:
                return None
            msg = json.loads(data)
            if until is None or msg.get("type") == until:
                return msg

    def close(self):
        self.s.close()


class LibraryApp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for i in range(30):
            write(self.root, "keysight", f"K-{i:02d}", "Test & Measurement",
                  ports=[{"group": "IN", "side": "input", "count": 2, "connector": "BNC", "domain": "signal"}],
                  physical={"rack_units": 2} if i % 2 else {})
        write(self.root, "acme", "Mixer 8", "Audio", ports=[{"group": "OUT", "side": "output", "connector": "XLR", "domain": "audio"}],
              seeded={"fields": ["ports"]}, sources=["symbols-seed"])
        self.lib = Library(self.root)
        self.httpd, self.hub = A.serve(self.lib, 0, "127.0.0.1", every=0.2)
        self.port = self.httpd.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def get(self, path):
        return urllib.request.urlopen(self.base + path, timeout=5)

    def test_the_page_stands_alone(self):
        r = self.get("/library")                # → /library/, where its relative files resolve
        self.assertTrue(r.url.endswith("/library/"))
        html = r.read().decode()
        self.assertIn("text/html", r.headers["Content-Type"])
        self.assertIn("<title>BIM Library</title>", html)
        self.assertNotIn("/APK:OS", html)
        self.assertNotIn("/FrontEnd", html)
        self.assertEqual(self.get("/library/apk-bim-library.js").status, 200)

    def test_facets_narrow_as_filters_apply(self):
        allp = json.load(self.get("/api/bim/search?per=5"))
        self.assertEqual(allp["total"], 31)
        cats = {r["value"]: r["count"] for r in allp["facets"]["category"]}
        self.assertEqual(cats, {"Test & Measurement": 30, "Audio": 1})
        racked = json.load(self.get("/api/bim/search?per=5&f_rack_units=2%20RU"))
        self.assertEqual(racked["total"], 15)
        self.assertEqual({r["value"]: r["count"] for r in racked["facets"]["connector"]}, {"COAX-BNC": 15})   # stored as its canonical id
        self.assertEqual({r["value"]: r["count"] for r in racked["facets"]["rack_units"]}, {"2 RU": 15, "not rack": 16},
                         "a column is counted with every OTHER filter, so it still shows its alternatives")
        seeded = json.load(self.get("/api/bim/search?f_stage=seeded"))
        self.assertEqual([p["model"] for p in seeded["parts"]], ["Mixer 8"])
        empty = json.load(self.get("/api/bim/search?q=nothing-like-it"))
        self.assertEqual((empty["total"], empty["parts"]), (0, []))

    def test_sort_and_csv_of_the_whole_filtered_result(self):
        by_ports = json.load(self.get("/api/bim/search?sort=ports&per=1"))["parts"][0]
        self.assertEqual(by_ports["maker"], "keysight")
        r = self.get("/api/bim/search.csv?f_rack_units=2%20RU&per=1")
        rows = r.read().decode().strip().splitlines()
        self.assertIn("text/csv", r.headers["Content-Type"])
        self.assertEqual(len(rows), 1 + 15, "every filtered part, not one page")

    def test_read_only(self):
        req = urllib.request.Request(self.base + "/api/bim/parts/acme/mixer-8", data=b"{}", method="PUT")
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req)
        self.assertEqual(err.exception.code, 405)

    def test_the_cad_and_the_touch_panel_builder_pass_through_and_nothing_else(self):
        """ROAD-3687: a part's OPEN / EDIT TOUCH PANEL opens the builder here, from the same upstream as the CAD."""
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        seen = []

        class Up(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                body = b"<!doctype html>ok"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        up = ThreadingHTTPServer(("127.0.0.1", 0), Up)
        threading.Thread(target=up.serve_forever, daemon=True).start()
        old = {k: os.environ.get(k) for k in ("APK_BIM_CAD", "APK_BIM_OSAPI")}
        os.environ["APK_BIM_CAD"] = os.environ["APK_BIM_OSAPI"] = f"http://127.0.0.1:{up.server_address[1]}"
        try:
            for path in ("/APK:Softapps/EDITORS/EDITORS.TouchPanelBuilder/run.html",
                         "/APK:Softapps/EDITORS/EDITORS.CAD.Like.audio/dist/index.html",
                         "/FrontEnd/apkos-frame-host.html", "/APK:OS/Midi/heartbeat/heartbeat-clock.js"):
                r = self.get(path)
                self.assertEqual((r.status, r.read()), (200, b"<!doctype html>ok"))
                self.assertIn("text/" if path.endswith(".js") else "text/html", r.headers["Content-Type"])
            # the builder's instrument library on :8160 alone (ROAD-3704): read-only routes, query kept
            for path in ("/api/instrument/api", "/api/os/instrument/families", "/api/instrument/panel?model=34401A"):
                r = self.get(path)
                self.assertEqual(r.status, 200)
                self.assertIn("application/json", r.headers["Content-Type"])
            self.assertEqual(seen, ["/APK%3ASoftapps/EDITORS/EDITORS.TouchPanelBuilder/run.html",
                                    "/APK%3ASoftapps/EDITORS/EDITORS.CAD.Like.audio/dist/index.html",
                                    "/FrontEnd/apkos-frame-host.html", "/APK%3AOS/Midi/heartbeat/heartbeat-clock.js",
                                    "/api/instrument/api", "/api/os/instrument/families",
                                    "/api/instrument/panel?model=34401A"])
            for path in ("/APK:Softapps/EDITORS/EDITORS.Other/index.html", "/APK:OS/index.html", "/api/instrument/status?model=x",
                         "/api/devices", "/api/os/devices"):
                with self.assertRaises(urllib.error.HTTPError) as err:
                    self.get(path)
                self.assertEqual(err.exception.code, 404, path)
            self.assertEqual(len(seen), 7, "only the listed softapps and read-only routes are fetched")
            os.environ["APK_BIM_OSAPI"] = ""
            with self.assertRaises(urllib.error.HTTPError) as err:
                self.get("/api/instrument/api")
            self.assertEqual(err.exception.code, 404, "empty APK_BIM_OSAPI switches it off")
        finally:
            up.shutdown()
            up.server_close()
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_the_socket_answers_queries_and_pushes_a_part_edit_and_reconnects(self):
        ws = WS(self.port)
        self.assertEqual(ws.recv("hello")["read_only"], True)
        ws.send({"type": "search", "id": 1, "q": "k-0", "per": 50})
        r = ws.recv("results")
        self.assertEqual((r["id"], r["total"]), (1, 10))
        ws.send({"type": "tree"})
        self.assertEqual(ws.recv("tree")["total"], 31)
        ws.send({"type": "put", "id": 9})
        self.assertIn("read-only", ws.recv("error")["error"])
        # a part edited in the library (a save through 8150, the same process) is pushed
        part = dict(self.lib.get("acme/mixer-8"))
        part["description"] = "edited"
        self.lib.save(part)
        msg = ws.recv("changed", timeout=5)
        self.assertIn("acme/mixer-8", msg["ids"])
        ws.close()
        ws2 = WS(self.port)                     # reconnect: a fresh socket is served the same
        ws2.recv("hello")
        ws2.send({"type": "search", "id": 2, "filters": {"stage": ["seeded"]}})
        self.assertEqual(ws2.recv("results")["parts"][0]["model"], "Mixer 8")
        ws2.close()

    def test_a_toast_is_said_as_a_logline_through_the_servers_bus(self):
        # ROAD-3738: the page on :8160 has no /mqtt; it says its toast up the socket, BIM says it on the bus
        heard = []
        httpd, _hub = A.serve(self.lib, 0, "127.0.0.1", every=0.2, say=lambda topic, payload: heard.append((topic, payload)) or True)
        try:
            port = httpd.server_address[1]
            health = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/bim/health", timeout=5).read())
            self.assertEqual(health["log"], "APK.audio/System/Log/bim-library/<level>")
            ws = WS(port)
            self.assertTrue(ws.recv("hello")["log"])
            ws.send({"type": "search", "id": 1, "q": "k-0"})     # a query waiting is not replaced by a line
            ws.send({"type": "log", "id": 7, "level": "warn", "message": "not counted: HTTP 401",
                     "subject": "lens:collection", "source": "spoofed", "topic": "APK.audio/elsewhere"})
            got = {m["type"]: m for m in (ws.recv(), ws.recv())}   # either may come first
            self.assertTrue(got["logged"]["said"])
            self.assertEqual(got["results"]["id"], 1)
            topic, payload = heard[0]
            line = json.loads(payload)
            self.assertEqual(topic, "APK.audio/System/Log/bim-library/warn")   # the server names topic and source
            self.assertEqual((line["schemaVersion"], line["source"], line["level"], line["message"], line["subject"]),
                             (1, "bim-library", "warn", "not counted: HTTP 401", "lens:collection"))
            self.assertRegex(line["ts"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
            ws.send({"type": "log", "id": 8, "level": "shout", "message": "x"})
            self.assertEqual(ws.recv("logged")["said"], False)
            for i in range(A.LOG_BURST + 5):                      # a chatty page is held to its burst
                ws.send({"type": "log", "level": "info", "message": f"n{i}"})
            ws.send({"type": "log", "id": 9, "level": "info", "message": "last"})
            self.assertEqual(ws.recv("logged")["said"], False)
            self.assertEqual(len(heard), A.LOG_BURST)
            ws.close()
        finally:
            httpd.shutdown()
            httpd.server_close()
        # no bus (this suite's own app): the line is not said, and the page is told so
        ws = WS(self.port)
        self.assertFalse(ws.recv("hello")["log"])
        ws.send({"type": "log", "id": 1, "level": "info", "message": "x"})
        self.assertFalse(ws.recv("logged")["said"])
        ws.close()

    def test_a_newer_query_supersedes_one_still_waiting(self):
        conn = A.Connection(None, self.lib)
        conn.offer({"type": "search", "id": 1})
        conn.offer({"type": "search", "id": 2})
        self.assertEqual(conn.pending["id"], 2)


if __name__ == "__main__":
    unittest.main()
