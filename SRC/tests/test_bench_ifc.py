# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The bench as one IFC4X3 model (bim/bench_ifc.py, ROAD-3581): lossless both ways, deterministic, written as
a twin beside bench.json on every patch, and — where IfcOpenShell is installed (tests/requirements-test.txt) —
0 schema + EXPRESS-rule statements, every Pset_ on its template, every APK_ set declared, every occurrence
typed, every port joined at most once per role, and the signal tracer walking a patched cable.

Run: python -I -m unittest discover -s SRC/tests -p test_bench_ifc.py (the IfcOpenShell half skips without it).
"""
import collections
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import bench_ifc as B  # noqa: E402
from bim.bench import Bench  # noqa: E402
from bim.data import ifc_vocab as V  # noqa: E402
from bim.store import Library  # noqa: E402

try:
    import ifcopenshell  # noqa: E402
    import ifcopenshell.util.pset  # noqa: E402
    import ifcopenshell.util.system  # noqa: E402
    import oracle  # noqa: E402
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    import importlib.util  # noqa: E402
    _spec = importlib.util.spec_from_file_location("apk_trace", SRC / "tools" / "ifc" / "trace.py")
    T = importlib.util.module_from_spec(_spec)   # tools/ifc/trace.py (the name 'trace' is the stdlib's)
    _spec.loader.exec_module(T)
    HAVE_IFC = True
except ImportError:
    HAVE_IFC = False

SEED = SRC / "bench" / "seed.bench.json"
LIB = None


def library():
    global LIB
    if LIB is None:
        LIB = Library(SRC / "library")
        LIB.get("")   # load the index once
    return LIB


def seed():
    return json.loads(SEED.read_text("utf-8"))


def entities(text):
    return B.parse_minimal(text)


def psets(E):
    """object id -> {set name: {prop: value}} through IfcRelDefinesByProperties (the minimal reader)."""
    out = {}
    for e in E.values():
        if e.type == "IFCRELDEFINESBYPROPERTIES":
            pdef = E[e.args[5].id]
            props = {}
            members = pdef.args[4] if pdef.type == "IFCPROPERTYSET" else pdef.args[5]
            for r in members:
                p = E[r.id]
                props[p.args[0]] = B._plain(p.args[2] if p.type.startswith("IFCPROPERTY") else p.args[3])
            for o in e.args[4]:
                out.setdefault(o.id, {})[pdef.args[2]] = props
    return out


def fan_out_ports(doc):
    uses = collections.Counter(B._end_key(c[e]) for c in doc["connections"] for e in ("a", "b"))
    return sum(n for n in uses.values() if n > 1)


def declared_ends(doc):
    return len({B._end_key(c[e]) for c in doc["connections"] for e in ("a", "b") if not c[e].get("pin")})


def audio_pair(doc):
    """An unused audio output and another instance's unused audio input."""
    used = {B._end_key(c[e]) for c in doc["connections"] for e in ("a", "b")}
    outs = [(i["ref"], t) for i in doc["instances"] for t in i["terminals"]
            if t["side"] == "output" and t["domain"] == "audio" and ("pin", i["ref"], t["pin"]) not in used]
    ins = [(i["ref"], t) for i in doc["instances"] for t in i["terminals"]
           if t["side"] == "input" and t["domain"] == "audio" and ("pin", i["ref"], t["pin"]) not in used]
    a = outs[0]
    b = next(x for x in ins if x[0] != a[0])
    return {"ref": a[0], "pin": a[1]["pin"]}, {"ref": b[0], "pin": b[1]["pin"]}


def free_declared_port(doc):
    """{ref, port}: a port an instance's part declares, the instance never showed, and no connection ends."""
    used = {B._end_key(c[e]) for c in doc["connections"] for e in ("a", "b")}
    for inst in doc["instances"]:
        shown = {t.get("terminal") for t in inst["terminals"]}
        for n, row in enumerate((library().get(inst["part"]) or {}).get("ports") or []):
            for name, _ in B.ifc.terminals(row, n):
                if name not in shown and ("port", inst["ref"], name) not in used:
                    return {"ref": inst["ref"], "port": name}
    raise AssertionError("the seed has no free declared port")


class BenchIfc(unittest.TestCase):
    """Standard library only: the projection, its reader and the twin."""

    def test_every_seed_field_has_an_ifc_home(self):
        self.assertEqual(B.unmapped(seed()), [])
        _, lost = B.report(seed(), library())
        self.assertEqual(lost, [])

    def test_the_seed_round_trips_with_both_readers(self):
        doc = seed()
        text = B.build(doc, library())
        self.assertEqual(B.bench_from_ifc(text), doc)
        real = B._parse
        try:
            B._parse = B.parse_minimal   # the standard-library reader, whether or not ifc_read is here
            self.assertEqual(B.bench_from_ifc(text), doc)
        finally:
            B._parse = real

    def test_two_builds_are_byte_identical(self):
        doc = seed()
        a = B.build(doc, library())
        b = B.build(json.loads(json.dumps(doc)), library())
        self.assertEqual(a, b)
        self.assertIn("FILE_SCHEMA(('IFC4X3_ADD2'));", a)

    def test_one_port_per_terminal_declared_end_and_fan_out(self):
        doc = seed()
        E = entities(B.build(doc, library()))
        sets = psets(E)
        bench = {e.id for e in E.values() if "APK_BenchInstance" in sets.get(e.id, {})}
        self.assertEqual(len(bench), len(doc["instances"]))
        nested = sum(len(e.args[5]) for e in E.values() if e.type == "IFCRELNESTS" and e.args[4].id in bench)
        terminals = sum(len(i["terminals"]) for i in doc["instances"])
        self.assertEqual(nested, terminals + declared_ends(doc) + fan_out_ports(doc))
        # every port joins at most one IfcRelConnectsPorts (IfcPort.ConnectedTo / ConnectedFrom are SET [0:1])
        ends = collections.Counter(a.id for e in E.values() if e.type == "IFCRELCONNECTSPORTS" for a in e.args[4:6])
        self.assertEqual(max(ends.values()), 1)
        self.assertEqual(sum(1 for e in E.values() if e.type == "IFCRELCONNECTSPORTS"), len(doc["connections"]))

    def test_identity_is_never_an_address_and_serials_are_where_iso_puts_them(self):
        doc = seed()
        E = entities(B.build(doc, library()))
        sets = psets(E)
        serials = [s["Pset_ManufacturerOccurrence"]["SerialNumber"] for s in sets.values() if "Pset_ManufacturerOccurrence" in s]
        self.assertEqual(len(serials), sum(1 for i in doc["instances"] if (i.get("identity") or {}).get("serial")))
        for s in sets.values():
            for k, v in (s.get("APK_Identity") or {}).items():
                if k != "IdentityRead":
                    self.assertFalse(any(B.is_ip(x) for x in (v if isinstance(v, list) else [v])), (k, v))
        macs = [s["APK_Identity"].get("MacAddress") for s in sets.values() if "APK_Identity" in s]
        self.assertIn("00:0a:92:ff:fe:01:56:a3", macs)
        bad = json.loads(json.dumps(doc))
        bad["instances"][0]["identity"] = {"mac": "44.44.44.10"}
        _, lost = B.report(bad, library())
        self.assertEqual(lost, [("U1.identity.mac", "an address is never identity")])

    def test_sheet_seats_are_annotations_on_their_occurrence(self):
        doc = seed()
        E = entities(B.build(doc, library()))
        sets = psets(E)
        occ_of = {E[o].args[7]: o for o, s in sets.items() if "APK_BenchInstance" in s}
        for o in occ_of.values():
            self.assertFalse({"SheetX", "SheetY", "SheetWidth", "SheetHeight"} & set(sets[o]["APK_BenchInstance"]))
        seats = {}
        for e in E.values():
            if e.type == "IFCRELASSIGNSTOPRODUCT":
                for a in e.args[4]:
                    self.assertEqual(E[a.id].type, "IFCANNOTATION")
                    seats.setdefault(e.args[6].id, []).append(a.id)
        with_sheet = [i for i in doc["instances"] if i.get("sheet")]
        self.assertEqual(sum(len(v) for v in seats.values()), len(with_sheet))
        for inst in with_sheet:
            (ann,) = seats[occ_of[inst["ref"]]]
            seat = sets[ann]["APK_SheetSeat"]
            self.assertEqual(seat, {"Sheet": "Bench", "Width": inst["sheet"]["w"], "Height": inst["sheet"]["h"]})
            at = E[E[E[ann].args[5].id].args[1].id]
            self.assertEqual(B._plain(E[at.args[0].id].args[0]), [inst["sheet"]["x"], inst["sheet"]["y"], 0.0])
        ctx = [e for e in E.values() if e.type == "IFCGEOMETRICREPRESENTATIONSUBCONTEXT" and e.args[0] == "Annotation"]
        self.assertEqual([(c.args[1], c.args[8].value) for c in ctx], [("Plan", "GRAPH_VIEW")])
        # a seat with no place cannot be written, and says so
        bad = json.loads(json.dumps(doc))
        bad["instances"][0]["sheet"] = {"w": 10}
        _, lost = B.report(bad, library())
        self.assertEqual([w for w, _ in lost], ["U1.sheet"])

    def test_groups_and_derived_systems(self):
        doc = seed()
        E = entities(B.build(doc, library()))
        groups = {e.id: e.args[2] for e in E.values() if e.type == "IFCGROUP"}
        self.assertEqual(sorted(groups.values()), sorted({i["group"] for i in doc["instances"]}))
        member = collections.Counter(o.id for e in E.values() if e.type == "IFCRELASSIGNSTOGROUP"
                                     and e.args[6].id in groups for o in e.args[4])
        self.assertEqual(len(member), len(doc["instances"]))
        self.assertEqual(set(member.values()), {1})
        systems = {e.args[6].value: e.args[2] for e in E.values() if e.type == "IFCDISTRIBUTIONSYSTEM"}
        self.assertEqual(systems, {"DATA": "network wired via U106", "COMMUNICATION": "network wireless via U107"})

    def test_spine_names_come_from_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = Path(tmp) / "config.ini"
            ini.write_text("[site]\nspace = Studio B\n", "utf-8")
            names = B.spine_names(ini)
        self.assertEqual(names, {"site": "Site", "building": "Building", "storey": "Level 0", "space": "Studio B"})
        text = B.build(seed(), library(), names=names)
        self.assertIn("IFCSPACE(", text)
        self.assertIn("'Studio B'", text)
        self.assertEqual(B.spine_names(Path("/nonexistent/config.ini"))["space"], "The Lab")

    def test_a_patch_writes_the_twin_and_round_trips_with_its_cable(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = Bench(library(), tmp, SEED)
            a, b = audio_pair(bench.doc)
            row = bench.put_connection("Bench:X1", {"a": a, "b": b, "domain": "audio", "why": "patched on the bay",
                                                    "cable": {"tag": "W-001", "length_mm": 1500, "colour": "blue"}})
            self.assertEqual(row["cable"], {"tag": "W-001", "length_mm": 1500, "colour": "blue"})
            state = json.loads(Path(tmp, "bench.json").read_text("utf-8"))
            twin = Path(tmp, "bench.ifc").read_text("utf-8")
            self.assertEqual(twin, B.build(state, library()))
            self.assertEqual(B.bench_from_ifc(twin), state)
            E = entities(twin)
            cables = [e for e in E.values() if e.type == "IFCCABLESEGMENT"]
            self.assertEqual([(c.args[2], c.args[7]) for c in cables], [("Bench:X1", "W-001")])
            rels = [e for e in E.values() if e.type == "IFCRELCONNECTSPORTS" and e.args[2] == "Bench:X1"]
            self.assertEqual(len(rels), 2)
            self.assertEqual(psets(E)[cables[0].id]["Qto_CableSegmentBaseQuantities"], {"Length": 1500.0})
            # a declared part port the instance never showed can be patched too — a free one (one cable per terminal)
            free = next({"ref": i["ref"], "pin": t["pin"]} for i in bench.doc["instances"] for t in i["terminals"]
                        if t["domain"] == "network" and i["ref"] not in ("U106", "U107")
                        and not any(B._end_key(c[e]) == ("pin", i["ref"], t["pin"]) for c in bench.doc["connections"] for e in "ab"))
            used_port = next(c["a"] for c in bench.doc["connections"] if c["a"].get("port"))
            with self.assertRaises(PermissionError):
                bench.put_connection("Bench:X2", {"a": dict(used_port), "b": free, "domain": "network"})
            port_end = free_declared_port(bench.doc)
            bench.put_connection("Bench:X2", {"a": port_end, "b": free, "domain": "network", "medium": "wireless"})
            state = json.loads(Path(tmp, "bench.json").read_text("utf-8"))
            self.assertEqual(B.bench_from_ifc(Path(tmp, "bench.ifc").read_text("utf-8")), state)
            with self.assertRaises(ValueError):
                bench.put_connection("Bench:X3", {"a": a, "b": b, "cable": {"length_mm": -1}})
            self.assertTrue(bench.delete_connection("Bench:X1"))
            twin = Path(tmp, "bench.ifc").read_text("utf-8")
            self.assertNotIn("IFCCABLESEGMENT(", twin)
            self.assertEqual(B.bench_from_ifc(twin), json.loads(Path(tmp, "bench.json").read_text("utf-8")))
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["bench.ifc", "bench.json", "bench.seed-base.json"])

    def test_a_twin_that_cannot_be_built_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = Bench(library(), tmp, SEED)
            a, b = audio_pair(bench.doc)
            real = B.build
            B.build = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
            try:
                with self.assertRaises(RuntimeError):
                    bench.put_connection("Bench:X1", {"a": a, "b": b})
            finally:
                B.build = real
            self.assertEqual(list(Path(tmp).iterdir()), [])
            self.assertFalse(any(c["id"] == "Bench:X1" for c in bench.doc["connections"]))

    def test_the_site_model_adds_registry_devices_and_still_reads_back_the_bench(self):
        doc = seed()
        inst = next(i for i in doc["instances"] if (i.get("identity") or {}).get("serial"))
        registry = [
            {"key": "serial:keysight:34401a:MY0001", "part": "keysight/34401a", "name": "Keysight 34401A",
             "serial": "MY0001", "mac": None, "firmware": "11-5-2", "protocol": "visa", "address": "44.44.44.20"},
            {"key": "mac:00:11:22:33:44:55", "part": inst["part"], "serial": inst["identity"]["serial"],
             "firmware": "A.01", "protocol": "visa"},
            {"key": "TCPIP0::44.44.44.21::INSTR", "part": "keysight/34401a"},
            {"key": "mac:aa:bb:cc:dd:ee:ff", "unidentified": True},
        ]
        text = B.build(doc, library(), registry)
        self.assertEqual(B.bench_from_ifc(text), doc)
        self.assertNotIn("44.44.44.20", text)
        self.assertNotIn("44.44.44.21", text)
        E = entities(text)
        sets = psets(E)
        keys = {s["APK_Identity"]["IdentityKey"]: o for o, s in sets.items() if (s.get("APK_Identity") or {}).get("IdentityKey")}
        self.assertIn("serial:keysight:34401a:MY0001", keys)
        new = E[keys["serial:keysight:34401a:MY0001"]]
        self.assertEqual(new.args[0], B.ifc.guid("inst", "serial:keysight:34401a:MY0001"))
        self.assertEqual(sets[new.id]["APK_Identity"]["Firmware"], "11-5-2")
        matched = E[keys["mac:00:11:22:33:44:55"]]
        self.assertEqual(matched.args[7], inst["ref"])   # the bench occurrence lends itself, no second one
        part = library().get("keysight/34401a")
        nested = next(len(e.args[5]) for e in E.values() if e.type == "IFCRELNESTS" and e.args[4].id == new.id)
        self.assertEqual(nested, sum(len(B.ifc.terminals(r, i)) for i, r in enumerate(part["ports"])))


@unittest.skipUnless(HAVE_IFC, "IfcOpenShell + pytest not importable (pip install -r SRC/tests/requirements-test.txt)")
class BenchIfcOracle(unittest.TestCase):
    """What IfcOpenShell says about the model."""

    @classmethod
    def setUpClass(cls):
        cls.doc = seed()
        cls.text = B.build(cls.doc, library())
        cls.f = ifcopenshell.file.from_string(cls.text)

    def test_the_schema_names_are_iso(self):
        S = ifcopenshell.ifcopenshell_wrapper.schema_by_name("IFC4X3_ADD2")
        for info in V.mapping()["entities"].values():
            occ = info["occurrence"]
            want = tuple(a.name() for a in S.declaration_by_name(occ).all_attributes())
            self.assertEqual(B.OCCURRENCE_ATTRS.get(occ, B.ELEMENT_ATTRS), want, occ)
        tmpl = ifcopenshell.util.pset.get_template("IFC4X3")
        for set_name, rows in B.STANDARD.items():
            t = tmpl.get_by_name(set_name)
            got = {h.Name: (h.TemplateType, h.PrimaryMeasureType) for h in t.HasPropertyTemplates}
            for name, row in rows.items():
                self.assertEqual(got[name], row, (set_name, name))

    def test_the_seed_bench_validates_with_express_rules(self):
        self.assertEqual(self.f.schema_identifier, "IFC4X3_ADD2")
        self.assertEqual(oracle.statements(self.f, express_rules=True), [])
        self.assertEqual(oracle.pset_problems(self.f), [])

    def test_a_patched_bench_and_the_site_model_validate(self):
        doc = json.loads(json.dumps(self.doc))
        a, b = audio_pair(doc)
        doc["connections"].append({"id": "Bench:X1", "kind": "patched", "medium": "wired", "domain": "audio",
                                   "a": a, "b": b, "cable": {"tag": "W-001", "length_mm": 1500}})
        registry = [{"key": "serial:keysight:34401a:MY0001", "part": "keysight/34401a", "serial": "MY0001"}]
        for text in (B.build(doc, library()), B.build(doc, library(), registry)):
            f = ifcopenshell.file.from_string(text)
            self.assertEqual(oracle.statements(f, express_rules=True), [])
            self.assertEqual(oracle.pset_problems(f), [])

    def test_every_occurrence_is_typed_contained_and_its_ports_nested(self):
        for e in self.f.by_type("IfcElement"):
            self.assertEqual(len(e.IsTypedBy), 1, e.Tag)
            self.assertEqual(len(e.ContainedInStructure), 1, e.Tag)
            self.assertEqual(e.ContainedInStructure[0].RelatingStructure.Name, "The Lab")
        for p in self.f.by_type("IfcDistributionPort"):
            self.assertIsNotNone(ifcopenshell.util.system.get_port_element(p), p.Name)
        space = self.f.by_type("IfcSpace")[0]
        chain = []
        node = space
        while node.Decomposes:
            node = node.Decomposes[0].RelatingObject
            chain.append(node.is_a())
        self.assertEqual(chain, ["IfcBuildingStorey", "IfcBuilding", "IfcSite", "IfcProject"])

    def test_seats_are_graph_view_annotations_assigned_to_their_occurrence(self):
        anns = self.f.by_type("IfcAnnotation")
        self.assertEqual(len(anns), sum(1 for i in self.doc["instances"] if i.get("sheet")))
        for ann in anns:
            (rel,) = [r for r in ann.HasAssignments if r.is_a("IfcRelAssignsToProduct")]
            self.assertEqual(rel.RelatingProduct.Tag, ann.Name)
            self.assertEqual(ann.ContainedInStructure, ())   # the space contains devices and cables only
            self.assertEqual(ann.ObjectPlacement.PlacementRelTo.PlacesObject[0].is_a(), "IfcSpace")
            for rep in ann.Representation.Representations:
                ctx = rep.ContextOfItems
                self.assertEqual((ctx.ContextIdentifier, ctx.ContextType, ctx.TargetView), ("Annotation", "Plan", "GRAPH_VIEW"))
        for occ in self.f.by_type("IfcElement"):
            self.assertIsNone(occ.ObjectPlacement)   # its room position, not the sheet seat

    def test_a_wirelist_query_gives_back_every_connection(self):
        U = ifcopenshell.util.system
        got = set()
        for rel in self.f.by_type("IfcRelConnectsPorts"):
            a, b = U.get_port_element(rel.RelatingPort), U.get_port_element(rel.RelatedPort)
            got.add((rel.Name, a.Tag, b.Tag))
        want = {(c["id"], c["a"]["ref"], c["b"]["ref"]) for c in self.doc["connections"]}
        self.assertEqual(got, want)

    def test_the_tracer_walks_a_patched_cable(self):
        self.assertEqual(T.trace(self.f)[1], [])   # the seed: network SOURCEANDSINK only, nothing to start from
        doc = json.loads(json.dumps(self.doc))
        a, b = audio_pair(doc)
        doc["connections"].append({"id": "Bench:X1", "kind": "patched", "medium": "wired", "domain": "audio",
                                   "a": a, "b": b, "cable": {"tag": "W-001"}})
        f = ifcopenshell.file.from_string(B.build(doc, library()))
        paths, problems = T.trace(f)
        self.assertEqual(problems, [])
        walked = [[(ifcopenshell.util.system.get_port_element(p).Tag or ifcopenshell.util.system.get_port_element(p).Name, p.Name)
                   for p in path] for path in paths]
        self.assertTrue(any(w[1][1] == "A" and w[2][1] == "B" and w[3][0] == b["ref"] for w in walked if len(w) >= 4), walked)
        self.assertTrue(all(re.match(r"^[0-9A-Za-z_$]{22}$", e.GlobalId) for e in f.by_type("IfcRoot")))
        self.assertEqual(len({e.GlobalId for e in f.by_type("IfcRoot")}), len(f.by_type("IfcRoot")))


if __name__ == "__main__":
    unittest.main()
