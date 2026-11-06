# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""ROAD-3598: GET /api/bim/cobie hands the rig's .ifc (bom.ifc) to the FM handover worker and answers its workbook.

Standard library: a stand-in worker on a loopback port records what the BIM server POSTs. Where IfcOpenShell +
ifcfm are installed, the real worker (SRC/workers/ifcfm/cobie_worker.py) answers instead and the xlsx it makes
for the seed bench carries Component / Type / Space rows.

Run: python -I -m unittest discover -s SRC/tests -p test_cobie_route.py
"""
import io
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "workers" / "ifcfm"))
from bim import bom, cobie  # noqa: E402
from bim import server as S  # noqa: E402
from bim.store import Library  # noqa: E402

try:
    import cobie_worker as W  # noqa: E402
    import openpyxl  # noqa: E402
    HAVE_WORKER = True
except ImportError:
    HAVE_WORKER = False

LIB = Library(SRC / "library")
LIB.get("")
LIB.maybe_reload = lambda: None
DOC = json.loads((SRC / "bench" / "seed.bench.json").read_text("utf-8"))


@contextmanager
def env(**kw):
    old = {k: os.environ.get(k) for k in kw}
    os.environ.update(kw)
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@contextmanager
def serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield "http://127.0.0.1:%d" % srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


class _Bench:
    lock = threading.RLock()
    doc = DOC


def bim():
    return serve(type("H", (S.Handler,), {"library": LIB, "bench": _Bench(), "instances": None, "panels": None}))


class Route(unittest.TestCase):
    def test_posts_the_bom_ifc_and_answers_the_workbook(self):
        seen = {}

        class Fake(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                seen["path"] = self.path
                seen["body"] = self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("X-APK-COBie-Skipped", "")
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"PK")

        with serve(Fake) as worker, env(APK_BIM_IFCFM=worker), bim() as base:
            with urllib.request.urlopen(base + "/api/bim/cobie?rig=bench&format=csv", timeout=60) as r:
                self.assertEqual(r.read(), b"PK")
                self.assertIn('filename="bench.cobie.zip"', r.headers["Content-Disposition"])
                self.assertEqual(r.headers["Content-Type"], "application/zip")
        self.assertEqual(seen["path"], "/cobie?format=csv")
        self.assertEqual(seen["body"], bom.ifc_text(DOC, LIB), "the worker is handed bom.ifc, every kit expanded")

    def test_off_unreachable_and_bad_format(self):
        with bim() as base:
            for worker, query, code in (("", "", 503), ("http://127.0.0.1:9", "", 503), ("http://127.0.0.1:9", "&format=pdf", 400)):
                with env(APK_BIM_IFCFM=worker), self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(base + "/api/bim/cobie?rig=bench" + query, timeout=60)
                self.assertEqual(cm.exception.code, code, (worker, query))
                self.assertIn("code", json.loads(cm.exception.read()))

    def test_worker_url_from_config(self):
        with env(APK_BIM_IFCFM="x"):
            os.environ.pop("APK_BIM_IFCFM")
            self.assertEqual(cobie.worker_url(), "http://ifcfm:8170")


@unittest.skipUnless(HAVE_WORKER, "IfcOpenShell + ifcfm + openpyxl not installed")
class RealWorker(unittest.TestCase):
    def test_bench_xlsx_has_component_type_space(self):
        with serve(W.Handler) as worker, env(APK_BIM_IFCFM=worker), bim() as base:
            with urllib.request.urlopen(base + "/api/bim/cobie?rig=bench", timeout=300) as r:
                data = r.read()
                self.assertTrue(r.headers["Content-Type"].startswith("application/vnd.openxmlformats"))
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True)
        rows = {name: max(0, wb[name].max_row - 1) for name in ("Component", "Type", "Space")}
        for name, n in rows.items():
            self.assertGreater(n, 0, "%s sheet empty" % name)


if __name__ == "__main__":
    unittest.main()
