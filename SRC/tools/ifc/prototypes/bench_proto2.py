import json, sys, uuid, ifcopenshell, ifcopenshell.api as api, ifcopenshell.api.project as P, ifcopenshell.validate, ifcopenshell.guid as IG, ifcopenshell.util.element as UE, ifcopenshell.util.system as US
seed = json.load(open(sys.argv[1])); NS = uuid.UUID("6f1d3a52-7c0b-4b8e-9a51-6b8f0a7d3e11")
gid = lambda *k: IG.compress(uuid.uuid5(NS, "/".join(k)).hex)
f = P.create_file(version="IFC4")
proj = api.run("root.create_entity", f, ifc_class="IfcProject", name="Bench"); proj.GlobalId = gid("bench","project")
api.run("unit.assign_unit", f, length={"is_metric": True, "raw": "MILLIMETERS"})
model = api.run("context.add_context", f, context_type="Model")
graph = api.run("context.add_context", f, context_type="Plan", context_identifier="Annotation", target_view="GRAPH_VIEW", parent=api.run("context.add_context", f, context_type="Plan"))
chain = []
for cls, name in (("IfcSite","Site"),("IfcBuilding","Building"),("IfcBuildingStorey","Ground"),("IfcSpace","The Lab")):
    e = api.run("root.create_entity", f, ifc_class=cls, name=name); e.GlobalId = gid("bench", cls)
    api.run("aggregate.assign_object", f, products=[e], relating_object=(chain[-1] if chain else proj)); chain.append(e)
spc = chain[-1]
def pset(el, name, props):
    props = {k: v for k, v in props.items() if v not in (None, "")}
    if props:
        api.run("pset.edit_pset", f, pset=api.run("pset.add_pset", f, product=el, name=name), properties=props)
types, occ, ports = {}, {}, {}
def port(o, ref, key, name, side, idx, extra):
    p = api.run("system.add_port", f, element=o); p.GlobalId = gid("bench", ref, "port", key)
    p.Name = name; p.FlowDirection = {"input":"SINK","output":"SOURCE"}.get(side,"SOURCEANDSINK"); p.PredefinedType="CABLE"; p.SystemType="AUDIOVISUAL"
    pset(p, "Pset_DistributionPortCommon", {"PortNumber": idx}); pset(p, "APK_Terminal", extra); return p
for inst in seed["instances"]:
    pid = inst["part"]
    if pid not in types:
        types[pid] = api.run("root.create_entity", f, ifc_class="IfcAudioVisualApplianceType", name=pid, predefined_type="USERDEFINED"); types[pid].GlobalId = gid(pid, "type")
    o = api.run("root.create_entity", f, ifc_class="IfcAudioVisualAppliance", name=inst["name"][:60], predefined_type="USERDEFINED"); o.GlobalId = gid("bench", inst["ref"]); o.Tag = inst["ref"]
    api.run("type.assign_type", f, related_objects=[o], relating_type=types[pid]); api.run("spatial.assign_container", f, products=[o], relating_structure=spc)
    ident = inst.get("identity") or {}
    pset(o, "Pset_ManufacturerOccurrence", {"SerialNumber": ident.get("serial")})
    pset(o, "APK_Identity", {"MacAddress": ident.get("mac"), "NmosOrDeviceId": ident.get("uuid"), "UsbSerial": ident.get("usb")})
    seat = inst["sheet"]
    ann = api.run("root.create_entity", f, ifc_class="IfcAnnotation", name=f"seat {inst['ref']}"); ann.GlobalId = gid("bench", inst["ref"], "seat", "Bench")
    api.run("geometry.edit_object_placement", f, product=ann, matrix=__import__("numpy").array([[1,0,0,seat["x"]],[0,1,0,seat["y"]],[0,0,1,0],[0,0,0,1.]]), is_si=False)
    api.run("spatial.assign_container", f, products=[ann], relating_structure=spc)
    f.createIfcRelAssignsToProduct(gid("bench", inst["ref"], "seat-rel"), None, None, None, [ann], None, o)
    pset(ann, "APK_SheetSeat", {"Sheet": "Bench", "Width": seat["w"], "Height": seat["h"]})
    for t in inst["terminals"]:
        ports[t["pin"]] = port(o, inst["ref"], t["id"], t["terminal"], t["side"], t["index"], {"Pin": t["pin"], "PatchBay": t.get("bay"), "CapturePoint": t.get("topic"), "Domain": t.get("domain")})
    occ[inst["ref"]] = o
used = set(); n = {"rel": 0, "fanport": 0, "declared": 0}
def end(e, cid):
    p = ports.get(e.get("pin")) if e.get("pin") else None
    if p is None:   # a declared part port the instance never showed: materialise it on the occurrence
        k = "decl:" + e["port"]; p = ports.get(e["ref"] + "#" + e["port"])
        if p is None:
            p = ports[e["ref"] + "#" + e["port"]] = port(occ[e["ref"]], e["ref"], k, e["port"], "connection", 0, {"Status": "declared"}); n["declared"] += 1
    if p.id() in used:   # the fabric: one terminal, many cables -> one port per cable
        p = port(occ[e["ref"]], e["ref"], "fan:" + cid, f"{p.Name} / {cid}", "connection", 0, {"FansOutOf": p.Name}); n["fanport"] += 1
    used.add(p.id()); return p
for c in seed["connections"]:
    a, b = end(c["a"], c["id"]), end(c["b"], c["id"])
    cls = "IfcCableSegment" if c.get("medium") == "wired" else "IfcVirtualElement"
    r = api.run("root.create_entity", f, ifc_class=cls, name=c["id"], **({"predefined_type": "CABLESEGMENT"} if cls == "IfcCableSegment" else {})); r.GlobalId = gid("bench", "conn", c["id"])
    api.run("spatial.assign_container", f, products=[r], relating_structure=spc)
    pset(r, "APK_Connection", {"ConnectionId": c["id"], "Kind": c["kind"], "Medium": c.get("medium"), "Domain": c.get("domain"), "Why": c.get("why")})
    f.createIfcRelConnectsPorts(gid("bench", "conn", c["id"], "rel"), None, c["id"], c.get("why"), a, b, r); n["rel"] += 1
sysm = api.run("system.add_system", f, ifc_class="IfcDistributionSystem"); sysm.Name = "Assumed network fabric"; sysm.PredefinedType = "DATA"
api.run("system.assign_system", f, products=[occ["U106"], occ["U107"]], system=sysm)
f.write("bench2.ifc"); log = ifcopenshell.validate.json_logger(); ifcopenshell.validate.validate(f, log)
print(n, "validate errors", len(log.statements), log.statements[:2])
# reverse projection: connections back to JSON
g = ifcopenshell.open("bench2.ifc"); back = []
for r in g.by_type("IfcRelConnectsPorts"):
    ps = UE.get_psets(r.RealizingElement)["APK_Connection"]
    def e(p):
        o = US.get_port_element(p); t = UE.get_psets(p).get("APK_Terminal", {})
        return o.Tag, t.get("Pin")
    back.append((ps["ConnectionId"], ps["Kind"], e(r.RelatingPort), e(r.RelatedPort)))
print("round-tripped", len(back), back[:2])
