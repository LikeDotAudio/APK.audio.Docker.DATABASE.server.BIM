# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""bom-fm-6: the FM handover worker (SRC/workers/ifcfm/cobie_worker.py) makes COBie 2.4 from the bench IFC.

Run: python -I -m unittest discover -s SRC/tests -p test_cobie_worker.py
Skips cleanly without IfcOpenShell or ifcfm (pip install -r SRC/workers/ifcfm/requirements.txt, or APK_IFCFM_SRC).
"""
import csv
import io
import json
import os
import sys
import threading
import unittest
import urllib.request
import zipfile
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "workers" / "ifcfm"))
from bim import bench_ifc as B  # noqa: E402
from bim.store import Library  # noqa: E402

try:
    import ifcopenshell  # noqa: F401
    import cobie_worker as W
    HAVE = True
except ImportError as e:   # no IfcOpenShell, or no ifcfm (and no APK_IFCFM_SRC)
    HAVE, WHY = False, str(e)

LIB = None


def bench_text():
    global LIB
    if LIB is None:
        LIB = Library(SRC / "library")
        LIB.get("")
    doc = json.loads((SRC / "bench" / "seed.bench.json").read_text("utf-8"))
    return doc, B.build(doc, LIB)


def sheet(zbytes, name):
    with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
        return list(csv.DictReader(io.StringIO(z.read(name + ".csv").decode("utf-8"))))


@unittest.skipUnless(HAVE, "IfcOpenShell + ifcfm not installed" if not HAVE else "")
class CobieWorker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.text = bench_text()
        cls.zip, cls.report = W.cobie(cls.text, "csv")

    def test_component_per_bench_occurrence(self):
        """Component rows == the bench's typed device occurrences (cables are COBie Connections, not Components)."""
        f = ifcopenshell.file.from_string(self.text)
        import ifcopenshell.util.element as E
        typed = {o.id() for t in f.by_type("IfcTypeProduct") for o in E.get_types(t)}
        cables = {o.id() for o in f.by_type("IfcCableSegment")}
        rows = sheet(self.zip, "Component")
        self.assertGreater(len(rows), 0)
        self.assertEqual(len(rows), len(typed - cables), "one Component per typed device occurrence; cables are Connections")
        names = {r["Name"] for r in rows}
        tags = {i.get("name") or i["ref"] for i in self.doc["instances"]}
        self.assertTrue(names & tags, "Component names are the bench's devices")

    def test_type_sheet_carries_the_maker(self):
        rows = sheet(self.zip, "Type")
        self.assertTrue(rows)
        self.assertTrue(any(r.get("Manufacturer") not in ("", "-", "N/A", None) for r in rows))

    def test_report_names_every_sheet_and_any_skipped_one(self):
        for name in ("Facility", "Floor", "Space", "Type", "Component", "System", "Connection", "Job", "Contact"):
            self.assertIn(name, self.report["sheets"])
        self.assertIsInstance(self.report["skipped"], dict)
        with zipfile.ZipFile(io.BytesIO(self.zip)) as z:
            self.assertEqual(json.loads(z.read("report.json"))["skipped"], self.report["skipped"])
        self.assertEqual(self.report["sheets"]["Space"], 1, "the bench's one IfcSpace (The Lab)")

    def test_the_pinned_pair_skips_no_sheet(self):
        """On the image's pins (requirements.txt) every cobie24 sheet extracts, Coordinate included (ROAD-3598)."""
        pins = dict(l.split("==") for l in (SRC / "workers" / "ifcfm" / "requirements.txt").read_text("utf-8").split()
                    if "==" in l and not l.startswith("#"))
        from importlib.metadata import version
        if (version("ifcopenshell"), version("ifcfm")) != (pins["ifcopenshell"], pins["ifcfm"]):
            self.skipTest("not the pinned ifcopenshell / ifcfm pair")
        self.assertIn("Coordinate", self.report["sheets"])
        self.assertEqual(self.report["skipped"], {})

    def test_not_an_ifc_is_refused(self):
        with self.assertRaises(ValueError):
            W.cobie("{}", "csv")
        with self.assertRaises(ValueError):
            W.cobie(self.text, "pdf")

    def test_ids_report(self):
        rep = W.ids(self.text, str(SRC / "tools" / "ifc" / "apk-av.ids"))
        self.assertTrue(rep["specifications"])
        for s in rep["specifications"]:
            self.assertLessEqual(s["passed"], s["applicable"])

    def test_http(self):
        srv = W.ThreadingHTTPServer(("127.0.0.1", 0), W.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            base = "http://127.0.0.1:%d" % srv.server_address[1]
            health = json.loads(urllib.request.urlopen(base + "/health", timeout=10).read())
            self.assertTrue(health["ok"])
            req = urllib.request.Request(base + "/cobie?format=csv", data=self.text.encode("utf-8"), method="POST",
                                         headers={"Content-Type": "model/step"})
            with urllib.request.urlopen(req, timeout=120) as r:
                self.assertEqual(r.headers["Content-Type"], "application/zip")
                self.assertEqual(len(sheet(r.read(), "Component")), len(sheet(self.zip, "Component")))
            bad = urllib.request.Request(base + "/cobie", data=b"not ifc", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(bad, timeout=10)
            self.assertEqual(cm.exception.code, 400)
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
