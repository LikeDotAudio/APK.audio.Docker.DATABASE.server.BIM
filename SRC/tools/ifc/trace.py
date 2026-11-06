# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell (pip install ifcopenshell). Never imported by the stdlib-only server.
"""Trace signal paths through an IFC4X3 port graph.

Port owner      : IfcRelNests (ifcopenshell.util.system.get_port_element) - not IfcRelConnectsPortToElement.
Across a cable  : IfcRelConnectsPorts (get_connected_port).
Through a device: an IFC model has no standard word for a device's internal routing. By default a SINK
                  reaches every SOURCE/SOURCEANDSINK port of the same device and system ("may reach").
                  Pass routes={device GlobalId: {in port name: [out port names]}} for the real routing,
                  e.g. a matrix's crosspoints taken from the live bus.
Checks          : SOURCE->SOURCE and SINK->SINK patches; ports of different SystemType patched together.
"""
import sys, ifcopenshell, ifcopenshell.util.system as U

def label(p):
    e = U.get_port_element(p)
    return f"{e.Name if e else '?'} · {p.Name} ({p.FlowDirection})"

def outs_of(port, routes):
    dev = U.get_port_element(port)
    if not dev: return []
    sibs = [q for q in U.get_ports(dev) if q != port]
    r = (routes or {}).get(dev.GlobalId)
    if r is not None:
        return [q for q in sibs if q.Name in r.get(port.Name, [])]
    return [q for q in sibs if q.FlowDirection in ("SOURCE", "SOURCEANDSINK") and q.SystemType == port.SystemType]

def trace(model, routes=None):
    problems = []
    for rel in model.by_type("IfcRelConnectsPorts"):
        a, b = rel.RelatingPort, rel.RelatedPort
        if a.FlowDirection == b.FlowDirection and a.FlowDirection in ("SOURCE", "SINK"):
            problems.append(f"{a.FlowDirection}->{b.FlowDirection}: {label(a)} = {label(b)}")
        if a.SystemType != b.SystemType:
            problems.append(f"system {a.SystemType} vs {b.SystemType}: {label(a)} = {label(b)}")
    def fed(dev):  # does anything patched arrive at this device?
        return any(q.FlowDirection == "SINK" and U.get_connected_port(q) for q in U.get_ports(dev) or [])
    starts = [p for p in model.by_type("IfcDistributionPort") if p.FlowDirection == "SOURCE"
              and U.get_connected_port(p) and not fed(U.get_port_element(p))]
    paths = []
    def walk(port, path, seen):
        far = U.get_connected_port(port)
        if not far:
            paths.append(path); return
        path = path + [far]
        if far.FlowDirection == "SOURCE":
            problems.append("signal arrives at an OUTPUT: " + "  →  ".join(label(x) for x in path))
            paths.append(path); return
        nxt = [o for o in outs_of(far, routes) if o.id() not in seen]
        if not nxt:
            paths.append(path); return
        for o in nxt:
            walk(o, path + [o], seen | {o.id()})
    for s in starts:
        walk(s, [s], {s.id()})
    return paths, problems

def networks(model):
    """Bidirectional (SOURCEANDSINK) links, e.g. Ethernet/Dante, have no start or end: report what each
    device can reach. A device joins its links together (a switch forwards), so a network is a connected
    component of devices over IfcRelConnectsPorts. Returns [(SystemType, [device names])], largest first."""
    parent = {}
    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    systems = {}
    for rel in model.by_type("IfcRelConnectsPorts"):
        a, b = U.get_port_element(rel.RelatingPort), U.get_port_element(rel.RelatedPort)
        if not a or not b: continue
        parent[find(a.id())] = find(b.id())
        systems[a.id()] = systems[b.id()] = rel.RelatingPort.SystemType
    groups = {}
    for e in list(parent):
        groups.setdefault(find(e), []).append(model.by_id(e))
    out = [(systems.get(g[0].id()), sorted(x.Name or x.GlobalId for x in g)) for g in groups.values()]
    return sorted(out, key=lambda x: -len(x[1]))

if __name__ == "__main__":
    m = ifcopenshell.open(sys.argv[1])
    paths, problems = trace(m)
    for p in paths:
        print("  →  ".join(label(x) for x in p))
    for pr in problems: print("PROBLEM", pr)
    nets = networks(m)
    if nets:
        print(f"{len(nets)} connected network(s): " + "; ".join(f"{s} {len(d)} devices" for s, d in nets[:8]))
