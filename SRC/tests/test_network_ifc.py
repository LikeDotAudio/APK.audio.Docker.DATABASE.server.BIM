# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The network plan on the bench (bim/network.py, IFC-CORE-DELTAS network-discovery-3/4/5/7): VLANs and
subnets as IfcDistributionSystem DATA, planned media streams as IfcDistributionCircuit, stored through
PUT /bench/systems, read back losslessly, every row carrying its GlobalId, and the site model as JSON
(bim/site_json.py) — where IfcOpenShell is installed, 0 schema + EXPRESS-rule statements.

Run: python -I -m unittest discover -s SRC/tests -p test_network_ifc.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import bench_ifc as B, ifc, network, site_json  # noqa: E402
from bim.bench import Bench  # noqa: E402
from bim.store import Library  # noqa: E402

try:
    import ifcopenshell  # noqa: E402
    import oracle  # noqa: E402
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    HAVE_IFC = True
except ImportError:
    HAVE_IFC = False

SEED = SRC / "bench" / "seed.bench.json"
LIB = None


def library():
    global LIB
    if LIB is None:
        LIB = Library(SRC / "library")
        LIB.get("")
    return LIB


def seed():
    return json.loads(SEED.read_text("utf-8"))


def network_pins(doc, n=3):
    """n network terminals of n different instances."""
    out, seen = [], set()
    for i in doc["instances"]:
        for t in i["terminals"]:
            if t.get("domain") == "network" and i["ref"] not in seen:
                out.append({"ref": i["ref"], "pin": t["pin"]})
                seen.add(i["ref"])
                break
        if len(out) == n:
            return out
    raise AssertionError("the seed has fewer than %d networked instances" % n)


def plan(doc):
    a, b, c = network_pins(doc)
    return [
        {"id": "V10", "kind": "vlan", "name": "Dante Primary Audio", "vlan_id": 10, "dscp": 46, "profile": "Dante",
         "members": [dict(a), dict(b, tagged=True)]},
        {"id": "V30", "kind": "vlan", "name": "AV Control", "vlan_id": 30, "members": [dict(b, tagged=True), dict(c)]},
        {"id": "S10", "kind": "subnet", "name": "Dante Primary Audio", "parent": "V10", "cidr": "10.10.10.0/24",
         "gateway": "10.10.10.1", "dns": ["10.10.30.5"], "dhcp_start": "10.10.10.100", "dhcp_end": "10.10.10.200"},
        {"id": "F1", "kind": "stream", "name": "ST2110-30-MAIN", "parent": "V10", "group": "239.69.10.1", "port": 5004,
         "transport": "ST2110-30", "format": "L24/48k", "channels": 8, "bandwidth_mbps": 6.5,
         "redundancy": "Hitless ST 2022-7",
         "members": [dict(a, role="sender"), dict(b, role="receiver")]},
        {"id": "F2", "kind": "stream", "group": "239.69.10.2", "port": 5004, "bandwidth_mbps": 2,
         "members": [dict(c, role="sender")]},
    ]


def with_plan():
    doc = seed()
    doc["systems"] = plan(doc)
    return doc


def entities(text):
    return B.parse_minimal(text)


def psets(E):
    out = {}
    for e in E.values():
        if e.type == "IFCRELDEFINESBYPROPERTIES":
            pdef = E[e.args[5].id]
            props = {E[r.id].args[0]: B._plain(E[r.id].args[2]) for r in pdef.args[4]}
            for o in e.args[4]:
                out.setdefault(o.id, {})[pdef.args[2]] = props
    return out


class NetworkPlan(unittest.TestCase):
    def test_every_plan_field_has_an_ifc_home_and_round_trips(self):
        doc = with_plan()
        self.assertEqual(B.unmapped(doc), [])
        text, lost = B.report(doc, library())
        self.assertEqual(lost, [])
        self.assertEqual(B.bench_from_ifc(text), doc)
        real = B._parse
        try:
            B._parse = B.parse_minimal
            self.assertEqual(B.bench_from_ifc(text), doc)
        finally:
            B._parse = real
        self.assertEqual(text, B.build(json.loads(json.dumps(doc)), library()))   # byte-identical

    def test_vlan_subnet_stream_entities(self):
        doc = with_plan()
        E = entities(B.build(doc, library()))
        S = psets(E)
        name = doc["name"]
        sysg = lambda sid: ifc.guid("bench", name, "system", sid)  # noqa: E731
        by_gid = {e.args[0]: e for e in E.values() if e.args and isinstance(e.args[0], str)}
        net = by_gid[ifc.guid("bench", name, "network")]
        self.assertEqual((net.type, net.args[6].value), ("IFCDISTRIBUTIONSYSTEM", "DATA"))
        v10, s10, f1 = by_gid[sysg("V10")], by_gid[sysg("S10")], by_gid[sysg("F1")]
        self.assertEqual((v10.type, v10.args[4], v10.args[5], v10.args[6].value),
                         ("IFCDISTRIBUTIONSYSTEM", "VLAN", "Dante Primary Audio", "DATA"))
        self.assertEqual(S[v10.id]["APK_Vlan"], {"VlanId": 10, "Dscp": 46, "AvProfile": "Dante"})
        self.assertEqual((s10.args[4], S[s10.id]["APK_Subnet"]["Cidr"]), ("SUBNET", "10.10.10.0/24"))
        self.assertEqual((f1.type, f1.args[4], f1.args[6].value), ("IFCDISTRIBUTIONCIRCUIT", "ST2110-30", "AUDIOVISUAL"))
        self.assertEqual(S[f1.id]["APK_MediaStream"]["MulticastGroup"], "239.69.10.1")
        agg = {e.args[4].id: [r.id for r in e.args[5]] for e in E.values() if e.type == "IFCRELAGGREGATES"}
        self.assertEqual(agg[net.id], [v10.id, by_gid[sysg("V30")].id, by_gid[sysg("F2")].id])
        self.assertEqual(agg[v10.id], [s10.id, f1.id])
        grp = {(e.args[6].id, e.args[2]): [r.id for r in e.args[4]] for e in E.values() if e.type == "IFCRELASSIGNSTOGROUP"}
        pins = {S.get(p.id, {}).get("APK_Terminal", {}).get("Pin"): p.id for p in E.values() if p.type == "IFCDISTRIBUTIONPORT"}
        a, b, c = network_pins(doc)
        self.assertEqual(grp[(v10.id, "Members")], [pins[a["pin"]], pins[b["pin"]]])
        self.assertEqual(grp[(f1.id, "Senders")], [pins[a["pin"]]])
        self.assertEqual(grp[(f1.id, "Receivers")], [pins[b["pin"]]])
        self.assertEqual(S[pins[b["pin"]]]["APK_NetworkPort"], {"TaggedVlans": [10, 30]})
        serves = [e for e in E.values() if e.type == "IFCRELSERVICESBUILDINGS" and e.args[4].id == net.id]
        self.assertEqual(len(serves), 1)

    def test_clean_refuses_what_is_not_a_plan(self):
        doc = with_plan()
        bench_terms = Bench.__new__(Bench)
        bench_terms.doc, bench_terms.library = doc, library()
        t = bench_terms._terminal
        bad = [
            ("X", {"kind": "vlan", "vlan_id": 0}),
            ("X", {"kind": "vlan", "vlan_id": 10}),                       # VLAN 10 is V10's
            ("X", {"kind": "vlan", "vlan_id": 11, "parent": "V10"}),
            ("X", {"kind": "subnet", "cidr": "10.0.0.0/8"}),               # no VLAN
            ("X", {"kind": "subnet", "cidr": "10.0.0.1/8", "parent": "V10"}),
            ("X", {"kind": "subnet", "cidr": "10.0.0.0/8", "parent": "V10", "gateway": "11.0.0.1"}),
            ("X", {"kind": "stream", "group": "10.1.1.1", "port": 5004}),  # not multicast
            ("X", {"kind": "stream", "group": "239.1.1.1", "port": 5004, "members": [{"ref": "U1", "pin": "U1:C1"}]}),
            ("X", {"kind": "vlan", "vlan_id": 12, "members": [{"ref": "U1", "pin": "nope"}]}),
            ("X", {"kind": "vlan", "vlan_id": 12, "address": "10.1.1.1"}),
            ("bad id!", {"kind": "vlan", "vlan_id": 12}),
        ]
        for sid, body in bad:
            with self.assertRaises(ValueError, msg=body):
                network.clean(sid, body, doc, t)
        row = network.clean("F9", {"kind": "stream", "group": "239.1.1.9", "port": 5004, "members": [
            {"ref": "U1", "pin": "U1:C1", "role": "receiver"}, {"ref": "U6", "pin": "U6:C1", "role": "sender"}]}, doc, t)
        self.assertEqual([m["role"] for m in row["members"]], ["sender", "receiver"])   # stored senders first
        self.assertEqual(network.clean("V10", {"kind": "vlan", "vlan_id": 10, "members": [
            {"ref": "U1", "pin": "U1:C1", "tagged": False}]}, doc, t)["members"], [{"ref": "U1", "pin": "U1:C1"}])

    def test_put_and_delete_write_the_twin_and_refuse_orphans(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = Bench(library(), tmp, SEED)
            for row in plan(bench.doc):
                bench.put_system(row["id"], {k: v for k, v in row.items() if k != "id"})
            state = json.loads(Path(tmp, "bench.json").read_text("utf-8"))
            twin = Path(tmp, "bench.ifc").read_text("utf-8")
            self.assertEqual(twin, B.build(state, library()))
            self.assertEqual(B.bench_from_ifc(twin), state)
            self.assertEqual([s["id"] for s in state["systems"]], ["V10", "V30", "S10", "F1", "F2"])
            with self.assertRaises(PermissionError):
                bench.delete_system("V10")                                  # S10 and F1 sit in it
            self.assertTrue(bench.delete_system("S10"))
            self.assertTrue(bench.delete_system("F1"))
            self.assertTrue(bench.delete_system("V10"))
            self.assertFalse(bench.delete_system("V10"))
            for sid in ("V30", "F2"):
                bench.delete_system(sid)
            state = json.loads(Path(tmp, "bench.json").read_text("utf-8"))
            self.assertNotIn("systems", state)
            self.assertNotIn("APK_Vlan", Path(tmp, "bench.ifc").read_text("utf-8"))

    def test_every_row_the_pages_show_carries_its_globalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = Bench(library(), tmp, SEED)
            for row in plan(bench.doc):
                bench.put_system(row["id"], {k: v for k, v in row.items() if k != "id"})
            view = bench.view()
            gids = {e.args[0] for e in entities(bench.ifc()).values() if e.args and isinstance(e.args[0], str)}
            rows = view["instances"] + [t for i in view["instances"] for t in i["terminals"]] \
                + view["connections"] + view["systems"]
            for r in rows:
                self.assertRegex(r["guid"], r"^[0-3][0-9A-Za-z_$]{21}$")
                self.assertIn(r["guid"], gids, r.get("ref") or r.get("pin") or r.get("id"))
            self.assertEqual([s["guid"] for s in bench.systems()["items"]], [s["guid"] for s in view["systems"]])
            self.assertNotIn("guid", json.loads(Path(tmp, "bench.json").read_text("utf-8"))["systems"][0])

    def test_site_json_projects_the_model(self):
        doc = with_plan()
        registry = [{"key": "serial:keysight:34401a:MY0001", "part": "keysight/34401a", "serial": "MY0001",
                     "address": "44.44.44.20"}]
        text = B.build(doc, library(), registry)
        j = site_json.project(text)
        self.assertEqual((j["schema"], j["ifc_schema"]), ("apk.bim.site-json/1", "IFC4X3_ADD2"))
        self.assertEqual(j["spine"]["spaces"][0]["name"], "The Lab")
        self.assertNotIn("44.44.44.20", json.dumps(j))
        devs = {d["guid"]: d for d in j["devices"]}
        self.assertEqual(len(devs), len(doc["instances"]) + 1)
        ext = devs[ifc.guid("inst", "serial:keysight:34401a:MY0001")]
        self.assertEqual((ext["serial"], ext["identity_key"], ext["manufacturer"]), ("MY0001", "serial:keysight:34401a:MY0001", "Keysight"))
        iface = {i["guid"]: (d["guid"], i) for d in j["devices"] for i in d["interfaces"]}
        a, b, c = network_pins(doc)
        g = lambda p: ifc.guid("bench", doc["name"], "inst", p["ref"], "port", p["pin"].split(":", 1)[1])  # noqa: E731
        self.assertTrue(all(g(p) in iface for p in (a, b, c)))
        vlans = {v["vid"]: v for v in j["vlans"]}
        self.assertEqual(vlans[10]["members"], [g(a), g(b)])
        self.assertEqual(vlans[10]["tagged"], [g(b)])
        self.assertEqual(vlans[30]["tagged"], [g(b)])
        self.assertEqual([(p["prefix"], p["vlan"], p["gateway"]) for p in j["prefixes"]], [("10.10.10.0/24", 10, "10.10.10.1")])
        f1 = next(s for s in j["streams"] if s["id"] == "F1")
        self.assertEqual((f1["group"], f1["port"], f1["vlan"], f1["senders"], f1["receivers"]),
                         ("239.69.10.1", 5004, 10, [g(a)], [g(b)]))
        self.assertEqual(next(s for s in j["streams"] if s["id"] == "F2").get("vlan"), None)
        conns = {c["id"]: c for c in j["cables"]}
        self.assertEqual(len(conns), len(doc["connections"]))
        for c in doc["connections"]:
            self.assertEqual(conns[c["id"]]["a"]["device"], ifc.guid("bench", doc["name"], "inst", c["a"]["ref"]))
            self.assertEqual(conns[c["id"]]["b"]["device"], ifc.guid("bench", doc["name"], "inst", c["b"]["ref"]))


@unittest.skipUnless(HAVE_IFC, "IfcOpenShell + pytest not importable (pip install -r SRC/tests/requirements-test.txt)")
class NetworkPlanOracle(unittest.TestCase):
    def test_the_plan_validates_with_express_rules_and_every_set_is_declared(self):
        doc = with_plan()
        for text in (B.build(doc, library()),
                     B.build(doc, library(), [{"key": "serial:keysight:34401a:MY0001", "part": "keysight/34401a"}])):
            f = ifcopenshell.file.from_string(text)
            self.assertEqual(oracle.statements(f, express_rules=True), [])
            self.assertEqual(oracle.pset_problems(f), [])
            vlan = next(s for s in f.by_type("IfcDistributionSystem") if s.ObjectType == "VLAN" and s.LongName == "Dante Primary Audio")
            ports = [o for r in vlan.IsGroupedBy for o in r.RelatedObjects]
            self.assertEqual([p.is_a() for p in ports], ["IfcDistributionPort"] * 2)
            subnet = vlan.IsDecomposedBy[0].RelatedObjects[0]
            self.assertEqual((subnet.ObjectType, subnet.is_a()), ("SUBNET", "IfcDistributionSystem"))
            circuit = next(c for c in f.by_type("IfcDistributionCircuit") if c.Name == "F1")
            self.assertEqual(sum(len(r.RelatedObjects) for r in circuit.IsGroupedBy), 2)
            net = next(s for s in f.by_type("IfcDistributionSystem") if s.ObjectType == "SITE NETWORK")
            self.assertEqual([b.is_a() for r in net.ServicesBuildings for b in r.RelatedBuildings], ["IfcBuilding"])


if __name__ == "__main__":
    unittest.main()
