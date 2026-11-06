# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""GET /api/bim/site.json — the site IFC model as JSON, keyed by GlobalId (network-discovery-5/7).

`project(text)` reads an IFC4X3 STEP text (the site.ifc bench_ifc.build writes) with the stdlib reader
(bim/ifc_read.py) and renders exactly what it holds as plain JSON, so a reader with no STEP parser — the
Rust netbox-sync (`--from-model`), a browser page — sees the model, not a second opinion about it:

    {"schema": "apk.bim.site-json/1", "ifc_schema": "IFC4X3_ADD2",
     "spine":    {"site": {guid, name}, "building": ..., "storey": ..., "spaces": [{guid, name}]},
     "types":    [{guid, entity (the STEP name, IFCAUDIOVISUALAPPLIANCETYPE), name, part, manufacturer, model, category, class}],
     "devices":  [{guid, entity, name, tag, type, part, manufacturer, model, serial, identity_key,
                   device_id, mac, space, interfaces: [{guid, name, pin, system, flow, connector}]}],
     "cables":   [{guid, id, kind, medium, domain, tag, length_mm, part,
                   a: {device, interface}, b: {device, interface}}],
     "vlans":    [{guid, id, name, vid, dscp, profile, members: [interface guid], tagged: [interface guid]}],
     "prefixes": [{guid, id, name, prefix, gateway, dns, dhcp_start, dhcp_end, vlan (vid), vlan_guid}],
     "streams":  [{guid, id, name, transport, group, port, format, channels, bandwidth_mbps, redundancy,
                   vlan (vid), vlan_guid, senders: [interface guid], receivers: [interface guid]}]}

Interfaces are a device's ports with SystemType DATA (a fan-out port folds into the terminal it fans out
of). `device_id` is APK_Identity.DeviceId — only ever serial-based (contracts src/ifc-identity.ts); a
device without one has none here. A device's `name` is its BIM instance name, and that is what NetBox
calls it (owner 2026-11-06, ROAD-3598: netbox-sync --from-model names a device by it, then by
`device_id`, then by its GlobalId, and finds its row by the GlobalId). Nothing live is in it
(address, state, last seen): the model never holds them.
"""
from . import ifc_read as R

SCHEMA = "apk.bim.site-json/1"


def _psets(f, e):
    return R.get_psets(f, e)


def project(text):
    f = R.parse_step(text)
    by_type = {}
    for e in f.entities:
        by_type.setdefault(e.type, []).append(e)

    def one(t):
        rows = by_type.get(t) or []
        return {"guid": rows[0].args[0], "name": rows[0].args[2]} if rows else None

    out = {"schema": SCHEMA, "ifc_schema": R.schema_of(f),
           "spine": {"site": one("IFCSITE"), "building": one("IFCBUILDING"), "storey": one("IFCBUILDINGSTOREY"),
                     "spaces": [{"guid": e.args[0], "name": e.args[2]} for e in by_type.get("IFCSPACE") or []]},
           "types": [], "devices": [], "cables": [], "vlans": [], "prefixes": [], "streams": []}

    # types and what each occurrence is typed by
    type_of = {}
    for rel in by_type.get("IFCRELDEFINESBYTYPE") or []:
        t = R.deref(f, rel.args[5])
        for o in rel.args[4] or []:
            type_of[o.id] = t
    for t in sorted({id(t): t for t in type_of.values() if t}.values(), key=lambda t: t.id):
        P = _psets(f, t)
        m, a = P.get("Pset_ManufacturerTypeInformation", {}), P.get("APK_Part", {})
        out["types"].append(_drop({"guid": t.args[0], "entity": t.type, "name": t.args[2],
                                   "part": a.get("PartId"), "manufacturer": m.get("Manufacturer"),
                                   "model": m.get("ModelReference"), "category": a.get("Category"),
                                   "class": a.get("Class")}))

    # where each element is, and who owns each port
    space_of = {}
    for rel in by_type.get("IFCRELCONTAINEDINSPATIALSTRUCTURE") or []:
        s = R.deref(f, rel.args[5])
        for o in rel.args[4] or []:
            space_of[o.id] = s
    owner = {}
    for rel in by_type.get("IFCRELNESTS") or []:
        for p in rel.args[5] or []:
            owner[p.id] = rel.args[4].id
    port_psets = {}

    def pp(p):
        if p.id not in port_psets:
            port_psets[p.id] = _psets(f, p)
        return port_psets[p.id]

    # a fan-out port is its terminal: '<terminal> / <connection>' with APK_Terminal.FansOutOf = the pin
    main_of, iface_guid, device_guid = {}, {}, {}
    cables = {e.id for e in by_type.get("IFCCABLESEGMENT") or []}
    for e in sorted(space_of, key=int):
        el = f.by_id[e]
        if el.id in cables:
            continue
        P = _psets(f, el)
        t = type_of.get(el.id)
        TP = _psets(f, t) if t else {}
        ident, bench = P.get("APK_Identity", {}), P.get("APK_BenchInstance", {})
        m = TP.get("Pset_ManufacturerTypeInformation", {})
        ports = R.ports(f, el)
        by_pin = {pp(p).get("APK_Terminal", {}).get("Pin"): p for p in ports if pp(p).get("APK_Terminal", {}).get("Pin")}
        ifaces = []
        for p in ports:
            T = pp(p).get("APK_Terminal", {})
            fan = T.get("FansOutOf")
            if fan:
                main = by_pin.get(fan) or next((q for q in ports if fan == "port:" + str(q.args[2])), None)
                if main is not None:
                    main_of[p.id] = main.id
                    continue
            main_of[p.id] = p.id
            iface_guid[p.id] = p.args[0]
            device_guid[p.id] = el.args[0]
            system = _enum(p.args[9] if len(p.args) > 9 else None)
            if system != "DATA":
                continue
            cab = pp(p).get("Pset_DistributionPortTypeCable", {})
            ifaces.append(_drop({"guid": p.args[0], "name": p.args[2], "pin": T.get("Pin"), "system": system,
                                 "flow": _enum(p.args[7]), "connector": cab.get("ElectricalConnectionType")}))
        sp = space_of.get(el.id)
        out["devices"].append(_drop({
            "guid": el.args[0], "entity": el.type, "name": el.args[2],
            "tag": el.args[7] if len(el.args) > 7 else None, "type": t.args[0] if t else None,
            "part": bench.get("Part") or TP.get("APK_Part", {}).get("PartId"),
            "manufacturer": m.get("Manufacturer"), "model": m.get("ModelReference"),
            "serial": P.get("Pset_ManufacturerOccurrence", {}).get("SerialNumber"),
            "identity_key": ident.get("IdentityKey"), "device_id": ident.get("DeviceId"),
            "mac": ident.get("MacAddress"), "space": sp.args[0] if sp else None, "interfaces": ifaces}))

    # cables: a real one is an IfcCableSegment between two IfcRelConnectsPorts; a bare link is one rel
    def end(port_id):
        main = main_of.get(port_id, port_id)
        return {"device": device_guid.get(main), "interface": iface_guid.get(main)}

    seg_ends = {}
    for rel in by_type.get("IFCRELCONNECTSPORTS") or []:
        a, b = rel.args[4].id, rel.args[5].id
        seg = owner.get(a) if owner.get(a) in cables else owner.get(b) if owner.get(b) in cables else None
        if seg is None:
            C = pp(f.by_id[a]).get("APK_Connection", {})
            out["cables"].append(_drop({"guid": rel.args[0], "id": rel.args[2], "kind": C.get("Kind"),
                                        "medium": C.get("Medium"), "domain": C.get("Domain"),
                                        "a": end(a), "b": end(b)}))
            continue
        dev = b if owner.get(a) == seg else a
        seg_ends.setdefault(seg, []).append((rel.args[2], dev))
    for seg, ends in seg_ends.items():
        e = f.by_id[seg]
        P = _psets(f, e)
        C, Q = P.get("APK_Connection", {}), P.get("Qto_CableSegmentBaseQuantities", {})
        out["cables"].append(_drop({"guid": e.args[0], "id": C.get("ConnectionId") or ends[0][0], "kind": C.get("Kind"),
                                    "medium": C.get("Medium"), "domain": C.get("Domain"), "tag": e.args[7],
                                    "length_mm": Q.get("Length"), "part": C.get("CablePart"),
                                    "a": end(ends[0][1]), "b": end(ends[1][1]) if len(ends) > 1 else None}))

    # the network plan (bim/network.py)
    systems = [e for t in ("IFCDISTRIBUTIONSYSTEM", "IFCDISTRIBUTIONCIRCUIT") for e in by_type.get(t) or []]
    sysP = {e.id: _psets(f, e) for e in systems}
    parent = {}
    for rel in by_type.get("IFCRELAGGREGATES") or []:
        for p in rel.args[5] or []:
            parent[p.id] = rel.args[4].id
    groups = {}
    for rel in by_type.get("IFCRELASSIGNSTOGROUP") or []:
        groups.setdefault(rel.args[6].id, []).append((rel.args[2], [iface_guid.get(main_of.get(o.id, o.id)) for o in rel.args[4] or []]))
    tagged = {}
    for pid, P in port_psets.items():
        for vid in (P.get("APK_NetworkPort") or {}).get("TaggedVlans") or []:
            tagged.setdefault(vid, []).append(iface_guid.get(main_of.get(pid, pid)))

    def vlan_of(e):
        p = f.by_id.get(parent.get(e.id))
        V = sysP.get(p.id, {}).get("APK_Vlan") if p is not None else None
        return (V.get("VlanId"), p.args[0]) if V else (None, None)

    for e in sorted(systems, key=lambda e: e.id):
        P = sysP[e.id]
        if "APK_Vlan" in P:
            V = P["APK_Vlan"]
            members = [g for name, ports in groups.get(e.id, []) for g in ports if g]
            out["vlans"].append(_drop({"guid": e.args[0], "id": e.args[2], "name": e.args[5], "vid": V.get("VlanId"),
                                       "dscp": V.get("Dscp"), "profile": V.get("AvProfile"), "members": members,
                                       "tagged": [g for g in tagged.get(V.get("VlanId"), []) if g in members]}))
        elif "APK_Subnet" in P:
            V = P["APK_Subnet"]
            vid, vg = vlan_of(e)
            out["prefixes"].append(_drop({"guid": e.args[0], "id": e.args[2], "name": e.args[5], "prefix": V.get("Cidr"),
                                          "gateway": V.get("Gateway"), "dns": V.get("DnsServers"),
                                          "dhcp_start": V.get("DhcpPoolStart"), "dhcp_end": V.get("DhcpPoolEnd"),
                                          "vlan": vid, "vlan_guid": vg}))
        elif "APK_MediaStream" in P:
            V = P["APK_MediaStream"]
            vid, vg = vlan_of(e)
            g = dict((name, ports) for name, ports in groups.get(e.id, []))
            out["streams"].append(_drop({"guid": e.args[0], "id": e.args[2], "name": e.args[5],
                                         "transport": V.get("Transport"), "group": V.get("MulticastGroup"),
                                         "port": V.get("UdpPort"), "format": V.get("Format"), "channels": V.get("Channels"),
                                         "bandwidth_mbps": V.get("BandwidthMbps"), "redundancy": V.get("Redundancy"),
                                         "vlan": vid, "vlan_guid": vg, "senders": [x for x in g.get("Senders", []) if x],
                                         "receivers": [x for x in g.get("Receivers", []) if x]}))
    return out


def _enum(v):
    return v.value if isinstance(v, R.Enum) else None


def _drop(d):
    return {k: v for k, v in d.items() if v is not None}
