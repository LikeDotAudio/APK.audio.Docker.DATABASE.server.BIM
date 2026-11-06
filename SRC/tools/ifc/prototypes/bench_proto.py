import json, sys, ifcopenshell, ifcopenshell.api as api, ifcopenshell.validate, ifcopenshell.util.system as US, ifcopenshell.util.element as UE
seed = json.load(open(sys.argv[1]))
import ifcopenshell.api.project; f = ifcopenshell.api.project.create_file(version="IFC4")
proj = api.run("root.create_entity", f, ifc_class="IfcProject", name="Bench")
api.run("unit.assign_unit", f, length={"is_metric": True, "raw": "MILLIMETERS"})
ctx = api.run("context.add_context", f, context_type="Model")
site = api.run("root.create_entity", f, ifc_class="IfcSite", name="Site")
bld = api.run("root.create_entity", f, ifc_class="IfcBuilding", name="Building")
sto = api.run("root.create_entity", f, ifc_class="IfcBuildingStorey", name="Ground")
spc = api.run("root.create_entity", f, ifc_class="IfcSpace", name="The Lab")
api.run("aggregate.assign_object", f, products=[site], relating_object=proj)
api.run("aggregate.assign_object", f, products=[bld], relating_object=site)
api.run("aggregate.assign_object", f, products=[sto], relating_object=bld)
api.run("aggregate.assign_object", f, products=[spc], relating_object=sto)
types, occ, ports, groups = {}, {}, {}, {}
for inst in seed["instances"]:
    pid = inst["part"]
    if pid not in types:
        types[pid] = api.run("root.create_entity", f, ifc_class="IfcAudioVisualApplianceType", name=pid, predefined_type="USERDEFINED")
    o = api.run("root.create_entity", f, ifc_class="IfcAudioVisualAppliance", name=inst["name"][:60], predefined_type="USERDEFINED")
    o.Tag = inst["ref"]
    api.run("type.assign_type", f, related_objects=[o], relating_type=types[pid])
    api.run("spatial.assign_container", f, products=[o], relating_structure=spc)
    ident = inst.get("identity") or {}
    if ident.get("serial"):
        ps = api.run("pset.add_pset", f, product=o, name="Pset_ManufacturerOccurrence")
        api.run("pset.edit_pset", f, pset=ps, properties={"SerialNumber": ident["serial"]})
    if ident.get("mac") or ident.get("uuid"):
        ps = api.run("pset.add_pset", f, product=o, name="APK_Identity")
        api.run("pset.edit_pset", f, pset=ps, properties={k: v for k, v in {"MacAddress": ident.get("mac"), "DeviceId": ident.get("uuid")}.items() if v})
    g = inst["group"]
    if g not in groups:
        groups[g] = api.run("group.add_group", f, name=g)
    api.run("group.assign_group", f, products=[o], group=groups[g])
    for t in inst["terminals"]:
        p = api.run("system.add_port", f, element=o)
        p.Name = t["terminal"]; p.FlowDirection = {"input":"SINK","output":"SOURCE"}.get(t["side"],"SOURCEANDSINK")
        p.PredefinedType = "CABLE"; p.SystemType = "AUDIOVISUAL"
        ps = api.run("pset.add_pset", f, product=p, name="Pset_DistributionPortCommon")
        api.run("pset.edit_pset", f, pset=ps, properties={"PortNumber": t["index"]})
        if t.get("bay") or t.get("topic"):
            ps = api.run("pset.add_pset", f, product=p, name="APK_Terminal")
            api.run("pset.edit_pset", f, pset=ps, properties={k: v for k, v in {"Pin": t["pin"], "PatchBay": t.get("bay"), "CapturePoint": t.get("topic")}.items() if v})
        ports[t["pin"]] = p
    occ[inst["ref"]] = o
sysm = api.run("system.add_system", f, ifc_class="IfcDistributionSystem"); sysm.Name = "Assumed network fabric"; sysm.PredefinedType = "DATA"
ok = fan = skip = 0
for c in seed["connections"]:
    a, b = ports.get(c["a"].get("pin")), ports.get(c["b"].get("pin"))
    if not a or not b: skip += 1; continue
    if a.ConnectedTo or a.ConnectedFrom or b.ConnectedTo or b.ConnectedFrom:
        fan += 1
        api.run("system.assign_system", f, products=[occ[c["a"]["ref"]], occ[c["b"]["ref"]]], system=sysm)
        continue
    rel = api.run("system.connect_port", f, port1=a, port2=b, direction="NOTDEFINED")
    ok += 1
print("connected", ok, "fan-out (port already used)", fan, "skipped (declared port, no terminal)", skip)
f.write("bench.ifc")
log = ifcopenshell.validate.json_logger()
ifcopenshell.validate.validate(f, log)
print("validate errors", len(log.statements), log.statements[:3])
print("RelConnectsPorts", len(f.by_type("IfcRelConnectsPorts")), "ports", len(f.by_type("IfcDistributionPort")), "groups", len(f.by_type("IfcGroup")))
# try a second connect_port on the fabric port to see API behaviour
fab = ports["U106:C1"]
print("fabric ConnectedTo", fab.ConnectedTo, "ConnectedFrom", [r.RelatingPort.Name for r in fab.ConnectedFrom])
