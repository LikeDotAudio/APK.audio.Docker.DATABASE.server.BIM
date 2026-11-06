# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The BOM as a query over occurrences (ROAD-3582 bom-fm-1): the part's `assembly`, the type's kit as IFC4X3
Type Element Aggregation (bim/ifc.py write_kit), the maker's IfcActor, GET /api/bim/bom and bom.ifc.

Where IfcOpenShell is installed: 0 schema + EXPRESS-rule statements on the part twin and on bom.ifc, every
BOM line's qty == the occurrences ifcopenshell.util.element.get_types gives its type, the screws aggregated
under an IfcElementAssembly ACCESSORY_ASSEMBLY, and the maker assigned by IfcRelAssignsToActor.

Run: python -I -m unittest discover -s SRC/tests -p test_bom.py
"""
import json
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import bench_ifc as B  # noqa: E402
from bim import bom, ifc, ifc_read  # noqa: E402
from bim import part as P  # noqa: E402

try:
    import ifcopenshell  # noqa: E402
    import ifcopenshell.util.element as UE  # noqa: E402
    import ifcopenshell.validate  # noqa: E402
    import oracle  # noqa: E402
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    HAVE_IFC = True
except ImportError:
    HAVE_IFC = False


def part(maker, model, **kw):
    return P.normalise({"id": P.part_id(maker, model), "maker": maker, "manufacturer": kw.pop("manufacturer", maker.upper()),
                        "model": model, **kw})


SCREW = part("apk", "rack-screw-10-32", manufacturer="APK.audio", category="Accessories",
             physical={"diameter_mm": 4.83, "length_mm": 12.7},
             ifc={"entity": "IfcMechanicalFastenerType", "predefined_type": "SCREW",
                  "element_type": "Robertson (square-drive) screw"}, sources=["owner"])
EARS = part("apk", "rack-ears-2u", manufacturer="APK.audio", category="Accessories",
            ifc={"entity": "IfcDiscreteAccessoryType", "predefined_type": "BRACKET",
                 "psets": {"APK_Rigging": {"SafeWorkingLoad": 40}}}, sources=["owner"],
            assembly=[{"part": SCREW["id"], "qty": 2, "role": "fastener", "place": "factory"}])
AMP = part("powersoft", "dci-4-600", manufacturer="Powersoft", category="Audio", **{"class": "Amplifier"},
           physical={"rack_units": 2}, power={"watts": 200, "voltage_v": "100-240"}, sources=["owner"],
           assembly=[{"part": SCREW["id"], "qty": 4, "role": "fastener", "place": "site"},
                     {"part": EARS["id"], "qty": 1, "role": "mount", "place": "site"}])


class Lib:
    def __init__(self, *parts):
        self.parts = {p["id"]: p for p in parts}

    def get(self, pid):
        return self.parts.get(pid)


def rig(*parts_):
    return {"schema": B.SCHEMA, "name": "Bench", "instances": [
        {"ref": "U%d" % (i + 1), "name": "Amp %d" % (i + 1), "part": pid} for i, pid in enumerate(parts_)],
        "connections": []}


class PartAssembly(unittest.TestCase):
    def test_valid_kit_saves(self):
        self.assertEqual(P.problems(AMP), [])

    def test_bad_lines_are_named(self):
        bad = dict(AMP, assembly=[{"part": "nope", "qty": 0, "role": "glue", "place": "moon", "x": 1},
                                  {"part": AMP["id"], "qty": 1, "role": "mount"}])
        why = " | ".join(P.problems(bad))
        for word in ("unknown keys x", "assembly[0].part", "assembly[0].qty", "assembly[0].role", "assembly[0].place",
                     "the part itself"):
            self.assertIn(word, why)

    def test_same_line_folds(self):
        p = P.normalise(dict(AMP, assembly=[{"qty": 2, "part": SCREW["id"], "role": "fastener", "place": "site"},
                                            {"part": SCREW["id"], "qty": 3, "role": "fastener", "place": "site"}]))
        self.assertEqual(p["assembly"], [{"part": SCREW["id"], "qty": 5, "role": "fastener", "place": "site"}])

    def test_screw_size_round_trips(self):
        back = P.normalise(ifc_read.part_from_ifc(ifc.build(SCREW)))
        self.assertEqual((back["physical"]["diameter_mm"], back["physical"]["length_mm"]), (4.83, 12.7))
        self.assertEqual(back, ifc_read.carried(SCREW))

    def test_screws_are_square_drive(self):
        self.assertEqual(P.problems(SCREW), [])
        phillips = dict(SCREW, ifc=dict(SCREW["ifc"], element_type="Phillips pan-head screw"))
        self.assertTrue(any("Robertson" in w for w in P.problems(phillips)))


class TypeKit(unittest.TestCase):
    def test_twin_carries_the_kit_and_reads_it_back(self):
        text = ifc.build(AMP)
        self.assertIn("IFCELEMENTASSEMBLY(", text)
        self.assertEqual(text.count("IFCMECHANICALFASTENER("), 4)
        back = P.normalise(ifc_read.part_from_ifc(text))
        self.assertEqual(back["assembly"], AMP["assembly"])
        self.assertEqual(back, ifc_read.carried(AMP))
        self.assertEqual(text, ifc.build(json.loads(json.dumps(AMP))))   # deterministic

    def test_maker_actor(self):
        text = ifc.build(AMP)
        self.assertIn("IFCACTOR('%s'" % ifc.guid("maker", "powersoft"), text)
        self.assertIn("IFCACTORROLE(.MANUFACTURER.,$,$)", text)
        self.assertIn("IFCRELASSIGNSTOACTOR(", text)

    @unittest.skipUnless(HAVE_IFC, "IfcOpenShell is not installed")
    def test_twin_validates(self):
        f = ifcopenshell.file.from_string(ifc.build(AMP))
        log = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(f, log, express_rules=True)
        self.assertEqual(log.statements, [])
        t = f.by_type("IfcAudioVisualApplianceType")[0]
        (rel,) = t.IsDecomposedBy
        (asm,) = rel.RelatedObjects
        self.assertEqual((asm.is_a(), asm.PredefinedType, asm.AssemblyPlace), ("IfcElementAssembly", "ACCESSORY_ASSEMBLY", "SITE"))
        names = sorted(o.Name for o in asm.IsDecomposedBy[0].RelatedObjects)
        self.assertEqual(names, [EARS["id"]] + [SCREW["id"]] * 4)
        (actor,) = f.by_type("IfcActor")
        self.assertEqual(actor.TheActor.Identification, "powersoft")
        self.assertEqual([o.id() for r in actor.IsActingUpon for o in r.RelatedObjects], [t.id()])
        self.assertEqual(actor.IsActingUpon[0].ActingRole.Role, "MANUFACTURER")
        self.assertEqual(oracle.pset_problems(f), [])


class Query(unittest.TestCase):
    LIB = Lib(SCREW, EARS, AMP)

    def test_two_amps_give_eight_screws_plus_the_ears_own(self):
        b = bom.body(rig(AMP["id"], AMP["id"]), self.LIB)
        q = {line["type"]: line["qty"] for line in b["lines"]}
        # 2 amps; each 4 screws + 1 pair of ears, each pair with 2 factory screws
        self.assertEqual(q, {AMP["id"]: 2, EARS["id"]: 2, SCREW["id"]: 2 * 4 + 2 * 2})
        screw = next(line for line in b["lines"] if line["type"] == SCREW["id"])
        self.assertEqual(screw["drive"], bom.ROBERTSON)
        self.assertTrue(screw["kit"])
        self.assertEqual(len({o["globalId"] for line in b["lines"] for o in line["occurrences"]}), b["totals"]["occurrences"])
        self.assertEqual(b["totals"], {"types": 3, "occurrences": 16, "devices": 2, "kit_units": 14})
        self.assertEqual(b["lines"][0]["type"], AMP["id"])   # devices first

    def test_cycle_and_missing_are_warned_not_looped(self):
        a = part("x", "a", sources=["owner"], physical={"rack_units": 1}, category="Audio",
                 assembly=[{"part": "x/b", "qty": 1, "role": "accessory"}, {"part": "x/gone", "qty": 1, "role": "supply"}])
        b_ = part("x", "b", sources=["owner"], physical={"rack_units": 1}, category="Audio",
                  assembly=[{"part": "x/a", "qty": 1, "role": "accessory"}])
        body = bom.body(rig("x/a"), Lib(a, b_))
        self.assertEqual({line["type"]: line["qty"] for line in body["lines"]}, {"x/a": 2, "x/b": 1, "x/gone": 1})
        self.assertTrue(any("cycle" in w for w in body["warnings"]))
        self.assertTrue(any("x/gone" in w for w in body["warnings"]))

    def test_bom_ifc_is_lossless_for_the_bench(self):
        doc = rig(AMP["id"], AMP["id"])
        text = bom.ifc_text(doc, self.LIB)
        self.assertEqual(B.bench_from_ifc(text)["instances"], B.bench_from_ifc(B.build(doc, self.LIB))["instances"])

    @unittest.skipUnless(HAVE_IFC, "IfcOpenShell is not installed")
    def test_bom_ifc_counts_equal_the_query(self):
        doc = rig(AMP["id"], AMP["id"])
        body = bom.body(doc, self.LIB)
        f = ifcopenshell.file.from_string(bom.ifc_text(doc, self.LIB))
        self.assertEqual(oracle.statements(f), [])
        self.assertEqual(oracle.pset_problems(f), [])
        by_gid = {e.GlobalId: e for e in f.by_type("IfcElement")}
        for line in body["lines"]:
            (t,) = [x for x in f.by_type("IfcTypeObject") if x.GlobalId == ifc.guid("part", line["type"])]
            self.assertEqual(len(UE.get_types(t)), line["qty"], line["type"])
            for o in line["occurrences"]:
                self.assertIn(o["globalId"], by_gid)
        amp = by_gid[ifc.guid("bench", "Bench", "inst", "U1")]
        (asm,) = [x for r in amp.IsDecomposedBy for x in r.RelatedObjects]
        self.assertEqual((asm.PredefinedType, asm.AssemblyPlace), ("ACCESSORY_ASSEMBLY", "SITE"))
        parts = [x for r in asm.IsDecomposedBy for x in r.RelatedObjects]
        screws = [x for x in parts if x.is_a("IfcMechanicalFastener")]
        self.assertEqual(len(screws), 4)
        self.assertEqual(UE.get_type(screws[0]).ElementType, "Robertson (square-drive) screw")
        self.assertEqual((screws[0].NominalDiameter, UE.get_type(screws[0]).NominalLength), (4.83, 12.7))
        failed = [(n, r) for n, ok, _, r in oracle.ids_results(f) if not ok]
        self.assertEqual(failed, [])
        self.assertIsNone(screws[0].ContainedInStructure or None)   # a kit unit is part of its device
        makers = {a.TheActor.Identification for a in f.by_type("IfcActor")}
        self.assertEqual(makers, {"apk", "powersoft"})


class Route(unittest.TestCase):
    def test_get_bom(self):
        from http.server import ThreadingHTTPServer
        from bim import server as S

        class _B:
            lock = threading.RLock()
            doc = rig(AMP["id"])

        lib = Lib(SCREW, EARS, AMP)
        lib.maybe_reload = lambda: None
        handler = type("H", (S.Handler,), {"library": lib, "bench": _B(), "instances": None, "panels": None})
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            base = "http://127.0.0.1:%d/api/bim" % srv.server_address[1]
            got = json.loads(urllib.request.urlopen(base + "/bom?rig=bench").read())
            self.assertEqual(got["schema"], bom.SCHEMA)
            self.assertEqual({line["type"]: line["qty"] for line in got["lines"]}, {AMP["id"]: 1, EARS["id"]: 1, SCREW["id"]: 6})
            text = urllib.request.urlopen(base + "/bom.ifc").read().decode()
            self.assertTrue(text.startswith("ISO-10303-21;"))
            with Store({}) as store, env(APK_BIM_MODEL_STORE=store):
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(base + "/bom?rig=drawing-9")
                self.assertEqual(cm.exception.code, 404)
                self.assertEqual(json.loads(cm.exception.read())["code"], bom.NOT_STORED)
            # a drawing the archive holds: its placements' lines
            drawing = B.build(rig(AMP["id"], AMP["id"]), lib)
            with Store({"studio": {"studio-20261106T120000Z.ifc": drawing}}) as store, env(APK_BIM_MODEL_STORE=store):
                got = json.loads(urllib.request.urlopen(base + "/bom?rig=studio").read())
                self.assertEqual({line["type"]: line["qty"] for line in got["lines"]}, {AMP["id"]: 2, EARS["id"]: 2, SCREW["id"]: 12})
                self.assertTrue(got["source"].endswith("/studio/studio-20261106T120000Z.ifc"))
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(base + "/bom?rig=bad%20id")
                self.assertEqual(cm.exception.code, 400)
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(base + "/bom.ifc?rig=studio")
                self.assertEqual(cm.exception.code, 404)
        finally:
            srv.shutdown()
            srv.server_close()


class env:
    """Set environment variables for a with-block."""
    def __init__(self, **kw):
        self.kw, self.old = kw, {}

    def __enter__(self):
        import os
        for k, v in self.kw.items():
            self.old[k] = os.environ.get(k)
            os.environ[k] = v

    def __exit__(self, *exc):
        import os
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class Store:
    """A stand-in model archive: {project: {name: text}} served as Storage-Portal's /api/files/ifc/ does
    (a project folder lists [{name, type, mtime, size}] as JSON, an unknown one is 404)."""
    def __init__(self, projects, mtimes=None):
        self.projects, self.mtimes = projects, mtimes or {}

    def __enter__(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                parts = urllib.parse.unquote(self.path).strip("/").split("/")
                files = outer.projects.get(parts[0]) if parts and parts[0] else None
                if files is None or len(parts) > 2 or (len(parts) == 2 and parts[1] not in files):
                    self.send_response(404)
                    self.end_headers()
                    return
                if len(parts) == 1:
                    data = json.dumps([{"name": n, "type": "file", "mtime": outer.mtimes.get(n, "Fri, 06 Nov 2026 12:00:00 GMT"),
                                        "size": len(t)} for n, t in files.items()] + [{"name": "sub", "type": "directory"}]).encode()
                else:
                    data = files[parts[1]].encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return "http://127.0.0.1:%d/" % self.srv.server_address[1]

    def __exit__(self, *exc):
        self.srv.shutdown()
        self.srv.server_close()


class Drawing(unittest.TestCase):
    """GET /api/bim/bom?rig=<drawing> (ROAD-3582 r4): the same lines over a drawing's .ifc placements."""
    LIB = Lib(SCREW, EARS, AMP)

    def q(self, body):
        return {line["type"]: line["qty"] for line in body["lines"]}

    def test_a_drawing_counts_as_the_bench_does(self):
        doc = rig(AMP["id"], AMP["id"])
        bench = bom.body(doc, self.LIB)
        # kits not in the file: expanded from the library; kits in the file (bom.ifc): counted as they are, not twice
        for text in (B.build(doc, self.LIB), bom.ifc_text(doc, self.LIB)):
            got = bom.drawing_body(text, self.LIB, "studio")
            self.assertEqual(self.q(got), self.q(bench))
            self.assertEqual(got["totals"], bench["totals"])
            self.assertEqual(len({o["globalId"] for line in got["lines"] for o in line["occurrences"]}), got["totals"]["occurrences"])
            amps = next(line for line in got["lines"] if line["type"] == AMP["id"])
            self.assertEqual([o["globalId"] for o in amps["occurrences"]],
                             [ifc.guid("bench", "Bench", "inst", "U1"), ifc.guid("bench", "Bench", "inst", "U2")])
            self.assertFalse(amps["kit"])
            self.assertTrue(next(line for line in got["lines"] if line["type"] == SCREW["id"])["kit"])

    def test_a_types_own_kit_is_not_a_placement(self):
        # a part twin holds its type's kit as occurrences under the type: none of them is placed
        self.assertEqual(bom.drawing_occurrences(ifc.build(AMP)), [])

    def test_the_newest_stored_version_of_that_drawing(self):
        old = B.build(rig(AMP["id"]), self.LIB)
        new = B.build(rig(AMP["id"], AMP["id"]), self.LIB)
        files = {"studio-20261105T090000Z.ifc": old, "studio-20261106T090000Z.ifc": new, "other.ifc": old, "studio.json": "{}"}
        with Store({"lab": files}, {"studio-20261105T090000Z.ifc": "2026-11-05T09:00:00Z",
                                    "studio-20261106T090000Z.ifc": "2026-11-06T09:00:00Z"}) as base:
            text, url = bom.fetch_drawing("studio", "lab", base=base)
            self.assertEqual(text, new)
            self.assertTrue(url.endswith("/lab/studio-20261106T090000Z.ifc"))
            with self.assertRaises(bom.NotStored):
                bom.fetch_drawing("nowhere", "lab", base=base)
            with self.assertRaises(bom.NotStored):
                bom.fetch_drawing("studio", base=base)   # project defaults to the drawing id: none
        with self.assertRaises(ValueError):
            bom.fetch_drawing("../etc", base="http://127.0.0.1:9/")
        with self.assertRaises(bom.NotStored):   # nobody answers
            bom.fetch_drawing("studio", base="http://127.0.0.1:9/")


if __name__ == "__main__":
    unittest.main()
