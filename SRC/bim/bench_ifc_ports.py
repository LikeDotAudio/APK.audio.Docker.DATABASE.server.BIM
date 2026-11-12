# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BENCH MODEL, ports and connections (bim/bench_ifc.py): each terminal's IfcDistributionPort nested
on its occurrence, the fan-out of a terminal ending N > 1 connections, a declared {ref, port} end, each
connection (a bare IfcRelConnectsPorts or an IfcCableSegment with ports A and B) and the derived systems.
"""
import re

from . import ifc, port_signal
from .data import ifc_vocab as V
from .bench_ifc_common import is_cabled, s


class _Ports:
    """_Model's ports, connections and derived systems (bim/bench_ifc.py)."""

    # ---- ports --------------------------------------------------------------------------------------
    def port(self, gid, name, desc, flow, system):
        ref = self.add("IFCDISTRIBUTIONPORT('%s',%s,%s,%s,$,$,$,%s,.%s.,%s)" % (
            gid, self.oh, s(name), s(desc), "." + flow + "." if flow else "$",
            V.mapping()["port"]["predefined_type"], "." + system + "." if system else "$"))
        self.port_info[ref] = (flow, system)
        return ref

    @staticmethod
    def flow_system(name, side, domain, group=None):
        m = V.mapping()["port"]
        earth = re.compile(m["earthing"]["match"], re.I)
        if earth.search(str(name or "")) or earth.search(str(group or "")):
            return m["earthing"]["flow"], m["earthing"]["system"]
        system = m["system"].get(domain, "SIGNAL") if domain in m["system"] else ("SIGNAL" if domain else None)
        return m["flow"].get(side or "", "NOTDEFINED"), system

    @staticmethod
    def type_rows(part):
        """{casefolded port name: row} and {group: row} of a part's port rows, as ifc.terminals names them."""
        by_name, by_group = {}, {}
        for i, row in enumerate((part or {}).get("ports") or []):
            for name, _ in ifc.terminals(row, i):
                by_name.setdefault(str(name).casefold(), row)
            if row.get("group"):
                by_group.setdefault(row["group"], row)
        return by_name, by_group

    def cable_words(self, port, connector, row, gid):
        """Pset_DistributionPortTypeCable from the terminal's own connector, else its type port row's."""
        src = {"connector": connector} if connector else row
        cable = ifc.connector_words(src)[0] if src and src.get("connector") else {}
        said = port_signal.protocols(row, self.port_info.get(port[0], (None, None))[1]) if row else None
        if said:   # the type row's own list, else the stream ids its words name (bim/port_signal.py)
            cable["Protocols"] = said
        if not cable:
            return
        ref = self.W.pset("Pset_DistributionPortTypeCable", list(cable.items()), "ports/" + port[1])
        if ref:
            self.add("IFCRELDEFINESBYPROPERTIES('%s',%s,$,$,(%s),%s)" % (gid("Pset_DistributionPortTypeCable", "rel"), self.oh, port[0], ref))

    def terminal(self, ref, term, uses, conns, by_name, by_group):
        tid = term.get("id")
        gid = lambda *r: self.g("inst", ref, "port", tid, *r)  # noqa: E731
        row = by_name.get(str(term.get("terminal") or "").casefold()) or by_group.get(term.get("group"))
        flow, system = self.flow_system(term.get("terminal"), term.get("side"), term.get("domain"), term.get("group"))
        main = self.port(gid(), term.get("terminal"), term.get("signal"), flow, system)
        self.pin_port[(ref, term.get("pin"))] = main
        sheet = term.get("sheet") or {}
        self.sets(main, gid, [
            ("Pset_DistributionPortCommon", [("PortNumber", term.get("index"))]),
            ("APK_Terminal", [("Pin", term.get("pin")), ("TerminalId", tid), ("Group", term.get("group")),
                              ("Domain", term.get("domain")), ("Side", term.get("side")), ("Card", term.get("card")),
                              ("PatchBay", term.get("bay")), ("Node", term.get("node")), ("Status", term.get("status")),
                              ("Link", term.get("link")), ("CapturePoint", term.get("topic")),
                              ("CapturePointPath", term.get("point")), ("SheetDx", sheet.get("dx")),
                              ("SheetDy", sheet.get("dy")), ("Connector", term.get("connector"))]),
        ])
        self.cable_words((main, "%s/%s" % (ref, tid)), term.get("connector"), row, gid)
        return [main] + self.fan_out(("pin", ref, term.get("pin")), main, term.get("terminal"), term.get("pin"),
                                     term.get("domain"), term.get("side"), uses, conns, gid)

    def fan_out(self, key, main, name, marker, domain, side, uses, conns, gid):
        ends = uses.get(key) or []
        if len(ends) == 1:
            self.end_port[ends[0]] = main
            return []
        out = []
        flow, system = self.port_info[main]
        for ci, e in ends:
            cid = conns[ci].get("id")
            p = self.port(gid("fan", cid, e), "%s / %s" % (name, cid), None, flow, system)
            self.pset("APK_Terminal", [("FansOutOf", marker), ("Domain", domain), ("Side", side)], [p],
                      lambda *r, c=cid, e=e: gid("fan", c, e, "APK_Terminal", *r))
            self.end_port[(ci, e)] = p
            out.append(p)
        return out

    def declared_port(self, ref, name, uses, conns, by_name):
        gid = lambda *r: self.g("inst", ref, "port", "decl:%s" % name, *r)  # noqa: E731
        row = by_name.get(str(name or "").casefold()) or {}
        domain = row.get("domain") or conns[uses[("port", ref, name)][0][0]].get("domain")
        flow, system = self.flow_system(name, row.get("side"), domain, row.get("group"))
        main = self.port(gid(), name, row.get("signal"), flow, system)
        self.pset("APK_Terminal", [("Status", "declared"), ("Group", row.get("group")), ("Domain", domain),
                                   ("Side", row.get("side"))], [main], lambda *r: gid("APK_Terminal", *r))
        self.cable_words((main, "%s/decl:%s" % (ref, name)), None, row or None, gid)
        return [main] + self.fan_out(("port", ref, name), main, name, "port:%s" % name, domain, row.get("side"),
                                     uses, conns, gid)

    def connection(self, ci, c, library):
        cid = c.get("id")
        pa, pb = self.end_port.get((ci, "a")), self.end_port.get((ci, "b"))
        if not pa or not pb:
            self.lost.append(("%s" % cid, "an end names no terminal of an instance on the bench"))
            return
        why = c.get("why")
        conn_props = [("ConnectionId", cid), ("Kind", c.get("kind")), ("Medium", c.get("medium")), ("Domain", c.get("domain"))]
        if not is_cabled(c):
            self.add("IFCRELCONNECTSPORTS('%s',%s,%s,%s,%s,%s,$)" % (self.g("conn", cid), self.oh, s(cid), s(why), pa, pb))
            self.pset("APK_Connection", conn_props, [pa], lambda *r: self.g("conn", cid, "APK_Connection", *r))
            return
        cable = c.get("cable") or {}
        gid = lambda *r: self.g("conn", cid, "cable", *r)  # noqa: E731
        type_ref = None
        if cable.get("part"):
            type_ref, t, entity = self.type_of(str(cable["part"]), library)
            if entity != "IfcCableSegment":
                type_ref = None   # a cable part whose type is not a cable segment: the segment stays untyped
        seg = self.element("IfcCableSegment", gid(), cid, None, cable.get("tag"), type_ref,
                           predefined=None if type_ref else "CABLESEGMENT")
        self.cables[ci] = seg
        _, system = self.flow_system(None, None, c.get("domain"))
        ends = []
        for end, dev in (("A", pa), ("B", pb)):
            dflow = self.port_info[dev][0]
            flow = {"SOURCE": "SINK", "SINK": "SOURCE"}.get(dflow, "SOURCEANDSINK")
            ends.append(self.port(gid("end", end), end, None, flow, self.port_info[dev][1] or system))
        self.nest(seg, ends, gid("nests"))
        self.add("IFCRELCONNECTSPORTS('%s',%s,%s,%s,%s,%s,$)" % (self.g("conn", cid, "A"), self.oh, s(cid), s(why), pa, ends[0]))
        self.add("IFCRELCONNECTSPORTS('%s',%s,%s,%s,%s,%s,$)" % (self.g("conn", cid, "B"), self.oh, s(cid), s(why), ends[1], pb))
        self.sets(seg, gid, [
            ("APK_Connection", conn_props + [("CablePart", cable.get("part")), ("CableStatus", cable.get("status")),
                                             ("CableColour", cable.get("colour"))]),
            ("Qto_CableSegmentBaseQuantities", [("Length", cable.get("length_mm"))]),
        ])

    def systems(self, conns):
        """Each connected component of one domain (wireless apart) — derived here, never stored."""
        order = {i.get("ref"): n for n, i in enumerate(self.doc.get("instances") or [])}
        comps = {}
        for ci, c in enumerate(conns):
            a, b = (c.get("a") or {}).get("ref"), (c.get("b") or {}).get("ref")
            if a not in self.occ or b not in self.occ or (ci, "a") not in self.end_port or (ci, "b") not in self.end_port:
                continue
            key = (str(c.get("domain") or ""), "wireless" if c.get("medium") == "wireless" else "wired")
            comps.setdefault(key, []).append((ci, a, b))
        out = []
        for (domain, medium), edges in comps.items():
            parent = {}

            def find(x):
                while parent.setdefault(x, x) != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x
            for _, a, b in edges:
                parent[find(a)] = find(b)
            members = {}
            for ci, a, b in edges:
                members.setdefault(find(a), []).append((ci, a, b))
            for group in members.values():
                out.append((min(ci for ci, _, _ in group), domain, medium, group))
        for _, domain, medium, group in sorted(out, key=lambda x: x[0]):
            degree = {}
            for _, a, b in group:
                degree[a] = degree.get(a, 0) + 1
                degree[b] = degree.get(b, 0) + 1
            hub = sorted(degree, key=lambda r: (-degree[r], order.get(r, 1 << 30)))[0]
            refs = sorted(degree, key=lambda r: order.get(r, 1 << 30))
            objs = [self.occ[r] for r in refs] + [self.cables[ci] for ci, _, _ in group if ci in self.cables]
            if medium == "wireless":
                pre = "COMMUNICATION"
            else:
                pre = self.flow_system(None, None, domain)[1] or "NOTDEFINED"
            ref_key = "%s/%s/%s" % (domain or "-", medium, hub)
            gid = lambda *r, k=ref_key: self.g("system", k, *r)  # noqa: E731
            sysref = self.add("IFCDISTRIBUTIONSYSTEM('%s',%s,%s,%s,$,$,.%s.)" % (
                gid(), self.oh, s("%s %s via %s" % (domain or "unnamed", medium, hub)),
                s("Derived on export from the bench's %s connections; never stored" % (domain or "unnamed")), pre))
            self.add("IFCRELASSIGNSTOGROUP('%s',%s,$,$,(%s),$,%s)" % (gid("members"), self.oh, ",".join(objs), sysref))
            self.pset("Pset_DistributionSystemCommon", [("Reference", ref_key)], [sysref], lambda *r: gid("common", *r))
            self.add("IFCRELSERVICESBUILDINGS('%s',%s,$,$,%s,(%s))" % (gid("serves"), self.oh, sysref, self.building))
