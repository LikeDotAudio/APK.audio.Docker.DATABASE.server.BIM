# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE NETWORK PLAN ON THE BENCH — VLANs, subnets and media streams (IFC-CORE-DELTAS network-discovery-3/4).

The bench document (apk.bim.bench/1, bench.py) carries one more list, `systems`, written through
PUT / DELETE /api/bim/bench/systems/<id>. It is the PLAN, what the site is designed to be — the
IPAM, Switch and MoIP editors write it; discovery and NMOS IS-05 stay the live truth:

    {"id": "V10", "kind": "vlan",   "name": "Dante Primary", "vlan_id": 10, "dscp"?: 46, "profile"?: "Dante",
     "members": [{"ref": "U3", "pin": "U3:N1", "tagged"?: true}]}            # access ports, or tagged (a trunk)
    {"id": "S10", "kind": "subnet", "name": "Dante Primary", "parent": "V10", "cidr": "10.10.10.0/24",
     "gateway"?: "10.10.10.1", "dns"?: ["10.10.30.5"], "dhcp_start"?: "...", "dhcp_end"?: "..."}
    {"id": "F1",  "kind": "stream", "name": "ST2110-30-MAIN", "parent"?: "V10", "group": "239.69.10.2",
     "port": 5004, "transport"?: "ST2110-30", "format"?: "L24/48k", "channels"?: 2, "bandwidth_mbps"?: 2.1,
     "redundancy"?: "Hitless ST 2022-7",
     "members": [{"ref": "U3", "pin": "U3:N1", "role": "sender"}, {"ref": "U7", "pin": "U7:N1", "role": "receiver"}]}

Counts (allocated / total), a stream's status, IS-05 activations, IS-07 events and PTP state are live or
derived and are never stored here. A CIDR, a gateway or a multicast group is a DESIGN value of the plan,
never the identity of a device (identity stays serial / MAC / NMOS id).

NATIVE STORE, IFC PROJECTION (owner 2026-11-06, ROAD-3598 answer 6): these rows ARE the plan, stored in
bench.json; bench.ifc is projected from them on every write and is never loaded as the store (a twin edited
or lost changes no plan; tests/test_data_policy.py). read() is the import of a model, not the store.

THE IFC (emit(), called by bench_ifc._Model.build; read(), by bench_ifc.bench_from_ifc — lossless):

    IfcDistributionSystem 'Network' (DATA, ObjectType 'SITE NETWORK') ─IfcRelServicesBuildings─▶ IfcBuilding
      ─IfcRelAggregates─▶ each VLAN   IfcDistributionSystem DATA, ObjectType 'VLAN', Name = id, LongName = name,
                                      APK_Vlan {VlanId, Dscp, AvProfile}, Pset_DistributionSystemCommon.Reference
                                      'vlan/<vid>'; its ports by IfcRelAssignsToGroup 'Members'; a tagged member's
                                      port carries APK_NetworkPort.TaggedVlans
           ─IfcRelAggregates─▶ each subnet  IfcDistributionSystem DATA, ObjectType 'SUBNET', APK_Subnet
                                      {Cidr, Gateway, DnsServers, DhcpPoolStart, DhcpPoolEnd}
           ─IfcRelAggregates─▶ each stream  IfcDistributionCircuit AUDIOVISUAL, ObjectType = its transport,
                                      APK_MediaStream {MulticastGroup, UdpPort, Format, Channels, BandwidthMbps,
                                      Redundancy, Transport}; senders and receivers by two IfcRelAssignsToGroup
                                      named 'Senders' / 'Receivers'
      (a stream with no VLAN, and a VLAN, aggregate under 'Network')

GlobalIds: bench/<name>/network, bench/<name>/system/<id>[/<role>]. Standard library only.
"""
import ipaddress
import re

KINDS = ("vlan", "subnet", "stream")
SYSTEM_KEYS = {"id", "kind", "name", "parent", "members",
               "vlan_id", "dscp", "profile",                                  # vlan
               "cidr", "gateway", "dns", "dhcp_start", "dhcp_end",            # subnet
               "group", "port", "transport", "format", "channels", "bandwidth_mbps", "redundancy"}   # stream
MEMBER_KEYS = {"ref", "pin", "tagged", "role"}
ROLES = ("sender", "receiver")
ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
OBJECT_TYPE = {"vlan": "VLAN", "subnet": "SUBNET"}
DEFAULT_TRANSPORT = "MEDIA STREAM"


# ---- the stored shape --------------------------------------------------------------------------------
def _int(body, key, lo, hi, required=False):
    v = body.get(key)
    if v is None:
        if required:
            raise ValueError(f"{key} is required")
        return None
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ValueError(f"{key} is a whole number {lo}..{hi}")
    return v


def _text(body, key, required=False):
    v = body.get(key)
    if v in (None, ""):
        if required:
            raise ValueError(f"{key} is required")
        return None
    if not isinstance(v, str):
        raise ValueError(f"{key} is text")
    return v


def _address(body, key, required=False):
    v = _text(body, key, required)
    if v is not None:
        try:
            ipaddress.ip_address(v)
        except ValueError:
            raise ValueError(f"{key} is an IP address") from None
    return v


def clean(sid, body, doc, terminal):
    """The stored row for PUT /bench/systems/<sid>, or ValueError naming what is wrong.

    `terminal(end)` is Bench._terminal: a member must be a terminal of a bench instance ({ref, pin})."""
    if not ID_RE.match(sid or ""):
        raise ValueError("a system id is 1-64 of A-Z a-z 0-9 _ . : -")
    if not isinstance(body, dict):
        raise ValueError("a system is a JSON object")
    extra = set(body) - SYSTEM_KEYS
    if extra:
        raise ValueError(f"unknown keys {sorted(extra)}: a system is {sorted(SYSTEM_KEYS)}")
    kind = body.get("kind")
    if kind not in KINDS:
        raise ValueError(f"kind is one of {KINDS}")
    row = {"id": sid, "kind": kind, "name": _text(body, "name")}
    others = {s.get("id"): s for s in doc.get("systems") or [] if s.get("id") != sid}
    parent = _text(body, "parent")
    if parent is not None:
        if (others.get(parent) or {}).get("kind") != "vlan":
            raise ValueError(f"parent {parent!r} is not a VLAN on the bench")
    if kind == "vlan":
        if parent is not None:
            raise ValueError("a VLAN has no parent (it sits in the site network)")
        row.update(vlan_id=_int(body, "vlan_id", 1, 4094, True), dscp=_int(body, "dscp", 0, 63),
                   profile=_text(body, "profile"))
        if any(s.get("kind") == "vlan" and s.get("vlan_id") == row["vlan_id"] for s in others.values()):
            raise ValueError(f"VLAN {row['vlan_id']} is already on the bench")
    elif kind == "subnet":
        if parent is None:
            raise ValueError("a subnet names its VLAN (parent)")
        cidr = _text(body, "cidr", True)
        try:
            net = ipaddress.ip_network(cidr, strict=True)
        except ValueError:
            raise ValueError("cidr is a network in CIDR notation (10.10.10.0/24)") from None
        row.update(cidr=str(net), gateway=_address(body, "gateway"))
        dns = body.get("dns")
        if dns not in (None, []):
            if not isinstance(dns, list):
                raise ValueError("dns is a list of addresses")
            for d in dns:
                _address({"dns": d}, "dns", True)
            row["dns"] = list(dns)
        row.update(dhcp_start=_address(body, "dhcp_start"), dhcp_end=_address(body, "dhcp_end"))
        for k in ("gateway", "dhcp_start", "dhcp_end"):
            if row.get(k) and ipaddress.ip_address(row[k]) not in net:
                raise ValueError(f"{k} {row[k]} is not in {net}")
    else:
        group = _address(body, "group", True)
        if not ipaddress.ip_address(group).is_multicast:
            raise ValueError("group is a multicast address (239.x.x.x, ff3x::)")
        row.update(group=group, port=_int(body, "port", 1, 65535, True), transport=_text(body, "transport"),
                   format=_text(body, "format"), channels=_int(body, "channels", 1, 65535),
                   redundancy=_text(body, "redundancy"))
        bw = body.get("bandwidth_mbps")
        if bw is not None:
            if isinstance(bw, bool) or not isinstance(bw, (int, float)) or not bw > 0:
                raise ValueError("bandwidth_mbps is a positive number")
            row["bandwidth_mbps"] = bw
    row["parent"] = parent
    members = body.get("members")
    if members not in (None, []):
        if kind == "subnet":
            raise ValueError("a subnet has no members: its VLAN does")
        if not isinstance(members, list):
            raise ValueError("members is a list of {ref, pin}")
        out, seen = [], set()
        for m in members:
            if not isinstance(m, dict) or set(m) - MEMBER_KEYS:
                raise ValueError(f"a member is {sorted(MEMBER_KEYS)}")
            end = terminal({"ref": m.get("ref"), "pin": m.get("pin")})
            if not end or not end.get("pin"):
                raise ValueError(f"member {m.get('ref')}/{m.get('pin')} is not a terminal of a bench instance")
            one = {"ref": end["ref"], "pin": end["pin"]}
            if kind == "vlan":
                if m.get("role") is not None:
                    raise ValueError("a VLAN member has no role")
                if m.get("tagged") not in (None, False, True):
                    raise ValueError("tagged is true or false")
                if m.get("tagged"):
                    one["tagged"] = True
            else:
                if m.get("role") not in ROLES:
                    raise ValueError(f"a stream member's role is one of {ROLES}")
                if m.get("tagged") is not None:
                    raise ValueError("a stream member is not tagged")
                one["role"] = m["role"]
            key = (one["ref"], one["pin"])
            if key in seen:
                raise ValueError(f"{one['pin']} is a member twice")
            seen.add(key)
            out.append(one)
        if kind == "stream":   # stored senders first: the IFC holds them in two groups, so the order is theirs
            out = [m for m in out if m["role"] == "sender"] + [m for m in out if m["role"] == "receiver"]
        row["members"] = out
    return {k: v for k, v in row.items() if v is not None}


def children(doc, sid):
    return [s.get("id") for s in doc.get("systems") or [] if s.get("parent") == sid]


def unmapped(doc):
    out = []
    for s in doc.get("systems") or []:
        out += ["%s.%s" % (s.get("id"), k) for k in s if k not in SYSTEM_KEYS]
        for m in s.get("members") or []:
            out += ["%s.member.%s" % (s.get("id"), k) for k in m if k not in MEMBER_KEYS]
    return out


def guid_roles(sid):
    return ("system", sid)


# ---- IFC out -----------------------------------------------------------------------------------------
def emit(M):
    """Write the doc's systems into the bench model M (bench_ifc._Model, after its terminals are written)."""
    from .bench_ifc import s
    systems = M.doc.get("systems") or []
    if not systems:
        return
    g = M.g
    net = M.add("IFCDISTRIBUTIONSYSTEM('%s',%s,'Network',%s,'SITE NETWORK',$,.DATA.)" % (
        g("network"), M.oh, s("The site's planned data network: its VLANs, subnets and media streams")))
    M.pset("Pset_DistributionSystemCommon", [("Reference", "network")], [net], lambda *r: g("network", "common", *r))
    M.add("IFCRELSERVICESBUILDINGS('%s',%s,$,$,%s,(%s))" % (g("network", "serves"), M.oh, net, M.building))
    ref_of, tagged = {}, {}
    for sysrow in systems:
        sid, kind = sysrow.get("id"), sysrow.get("kind")
        gid = lambda *r, i=sid: g("system", i, *r)  # noqa: E731
        if kind == "stream":
            transport = sysrow.get("transport") or DEFAULT_TRANSPORT
            ent = "IFCDISTRIBUTIONCIRCUIT('%s',%s,%s,$,%s,%s,.AUDIOVISUAL.)" % (
                gid(), M.oh, s(sid), s(transport), s(sysrow.get("name")))
            reference = "stream/%s:%s" % (sysrow.get("group"), sysrow.get("port"))
            table = [("APK_MediaStream", [("MulticastGroup", sysrow.get("group")), ("UdpPort", sysrow.get("port")),
                                          ("Format", sysrow.get("format")), ("Channels", sysrow.get("channels")),
                                          ("BandwidthMbps", _real(sysrow.get("bandwidth_mbps"))),
                                          ("Redundancy", sysrow.get("redundancy")),
                                          ("Transport", sysrow.get("transport"))])]
        else:
            ent = "IFCDISTRIBUTIONSYSTEM('%s',%s,%s,$,%s,%s,.DATA.)" % (
                gid(), M.oh, s(sid), s(OBJECT_TYPE[kind]), s(sysrow.get("name")))
            if kind == "vlan":
                reference = "vlan/%s" % sysrow.get("vlan_id")
                table = [("APK_Vlan", [("VlanId", sysrow.get("vlan_id")), ("Dscp", sysrow.get("dscp")),
                                       ("AvProfile", sysrow.get("profile"))])]
            else:
                reference = "subnet/%s" % sysrow.get("cidr")
                table = [("APK_Subnet", [("Cidr", sysrow.get("cidr")), ("Gateway", sysrow.get("gateway")),
                                         ("DnsServers", sysrow.get("dns")), ("DhcpPoolStart", sysrow.get("dhcp_start")),
                                         ("DhcpPoolEnd", sysrow.get("dhcp_end"))])]
        ref = ref_of[sid] = M.add(ent)
        M.sets(ref, gid, [("Pset_DistributionSystemCommon", [("Reference", reference)])] + table)
        groups = {}
        for m in sysrow.get("members") or []:
            port = M.pin_port.get((m.get("ref"), m.get("pin")))
            if port is None:
                M.lost.append(("%s.members" % sid, "%s is not a terminal on the bench" % m.get("pin")))
                continue
            name = "Members" if kind == "vlan" else ("Senders" if m.get("role") == "sender" else "Receivers")
            groups.setdefault(name, []).append(port)
            if m.get("tagged"):
                tagged.setdefault((port, m.get("pin")), []).append(sysrow.get("vlan_id"))
        for name in ("Members", "Senders", "Receivers"):
            if groups.get(name):
                M.add("IFCRELASSIGNSTOGROUP('%s',%s,%s,$,(%s),$,%s)" % (
                    gid(name.lower()), M.oh, s(name), ",".join(groups[name]), ref))
    under = {}
    for sysrow in systems:
        parent = sysrow.get("parent")
        under.setdefault(ref_of.get(parent) or net, []).append(ref_of[sysrow["id"]])
    for whole, parts in under.items():
        key = "network" if whole == net else next(i for i, r in ref_of.items() if r == whole)
        M.add("IFCRELAGGREGATES('%s',%s,$,$,%s,(%s))" % (
            g("network", "aggregates") if whole == net else g("system", key, "aggregates"), M.oh, whole, ",".join(parts)))
    for (port, pin), vids in tagged.items():
        M.pset("APK_NetworkPort", [("TaggedVlans", vids)], [port], lambda *r, p=pin: g("network", "port", p, *r))


def _real(v):
    """A bandwidth as IfcReal: always a float, so 6 Mbit/s is written 6. and reads back as 6.0 (== 6)."""
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v


# ---- IFC in ------------------------------------------------------------------------------------------
def read(E, ty, sets, owner, ref_of):
    """The `systems` list of a bench model (bench_ifc.bench_from_ifc's tables), [] when it has none."""
    from .bench_ifc import _rid
    kind_of = {}
    for i in sorted(E):
        if ty[i] not in ("IFCDISTRIBUTIONSYSTEM", "IFCDISTRIBUTIONCIRCUIT"):
            continue
        S = sets.get(i, {})
        if "APK_Vlan" in S:
            kind_of[i] = "vlan"
        elif "APK_Subnet" in S:
            kind_of[i] = "subnet"
        elif "APK_MediaStream" in S:
            kind_of[i] = "stream"
    if not kind_of:
        return []
    parent, members, tagged = {}, {}, {}
    for i in sorted(E):
        t = ty[i]
        if t == "IFCRELAGGREGATES":
            whole = _rid(E[i].args[4])
            for p in E[i].args[5] or []:
                if _rid(p) in kind_of:
                    parent[_rid(p)] = whole if whole in kind_of else None
        elif t == "IFCRELASSIGNSTOGROUP":
            grp = _rid(E[i].args[6])
            if grp in kind_of:
                members.setdefault(grp, []).append((E[i].args[2], [_rid(o) for o in E[i].args[4] or []]))
    for port, S in sets.items():
        for vid in (S.get("APK_NetworkPort") or {}).get("TaggedVlans") or []:
            tagged.setdefault(port, set()).add(vid)
    out = []
    for i, kind in kind_of.items():
        e, S = E[i], sets.get(i, {})
        row = {"id": e.args[2], "kind": kind, "name": e.args[5]}
        if kind == "vlan":
            V = S["APK_Vlan"]
            row.update(vlan_id=V.get("VlanId"), dscp=V.get("Dscp"), profile=V.get("AvProfile"))
        elif kind == "subnet":
            V = S["APK_Subnet"]
            row.update(cidr=V.get("Cidr"), gateway=V.get("Gateway"), dns=V.get("DnsServers") or None,
                       dhcp_start=V.get("DhcpPoolStart"), dhcp_end=V.get("DhcpPoolEnd"))
        else:
            V = S["APK_MediaStream"]
            row.update(group=V.get("MulticastGroup"), port=V.get("UdpPort"), transport=V.get("Transport"),
                       format=V.get("Format"), channels=V.get("Channels"), bandwidth_mbps=V.get("BandwidthMbps"),
                       redundancy=V.get("Redundancy"))
        p = parent.get(i)
        row["parent"] = E[p].args[2] if p else None
        ms = []
        for name, ports in members.get(i, []):
            for port in ports:
                T = sets.get(port, {}).get("APK_Terminal", {})
                m = {"ref": ref_of.get(owner.get(port)), "pin": T.get("Pin")}
                if kind == "vlan":
                    if row.get("vlan_id") in tagged.get(port, ()):
                        m["tagged"] = True
                else:
                    m["role"] = "sender" if name == "Senders" else "receiver"
                ms.append(m)
        if kind == "stream":
            ms = [m for m in ms if m["role"] == "sender"] + [m for m in ms if m["role"] == "receiver"]
        row["members"] = ms or None
        out.append({k: v for k, v in row.items() if v is not None})
    return out
