import sys; sys.dont_write_bytecode=True
import ifcopenshell, ifcopenshell.api as A, ifcopenshell.validate, ifcopenshell.util.element as UE, ifcopenshell.util.system as US
f = A.run("project.create_file", version="IFC4")
proj = A.run("root.create_entity", f, ifc_class="IfcProject", name="Bench")
A.run("unit.assign_unit", f, length={"is_metric": True, "raw": "MILLIMETERS"})
lib = A.run("root.create_entity", f, ifc_class="IfcProjectLibrary", name="APK.audio BIM library")
A.run("project.assign_declaration", f, definitions=[lib], relating_context=proj)
ctx = A.run("context.add_context", f, context_type="Model")
body = A.run("context.add_context", f, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)
t = A.run("root.create_entity", f, ifc_class="IfcAudioVisualApplianceType", name="QSC CX-Q 2K4", predefined_type="AMPLIFIER")
A.run("project.assign_declaration", f, definitions=[t], relating_context=lib)
# ports on the TYPE
ports=[]
for i in range(1,5):
    p = A.run("system.add_port", f, element=t); p.Name=f"IN {i}"; p.FlowDirection="SINK"; p.PredefinedType="CABLE"; p.SystemType="AUDIOVISUAL"; ports.append(p)
    ps = A.run("pset.add_pset", f, product=p, name="Pset_DistributionPortCommon"); A.run("pset.edit_pset", f, pset=ps, properties={"PortNumber": i})
    ps = A.run("pset.add_pset", f, product=p, name="Pset_DistributionPortTypeCable"); A.run("pset.edit_pset", f, pset=ps, properties={"ConnectionType":"OTHER","ConnectionSubtype":"Phoenix 3.5mm 3-pin","ConnectionGender":"FEMALE","Protocols":["AES67"]})
ac = A.run("system.add_port", f, element=t); ac.Name="AC IN"; ac.FlowDirection="SINK"; ac.PredefinedType="CABLE"; ac.SystemType="ELECTRICAL"
ps = A.run("pset.add_pset", f, product=ac, name="Pset_DistributionPortTypeCable"); A.run("pset.edit_pset", f, pset=ps, properties={"ConnectionType":"ACPLUG","ConnectionSubtype":"IEC 60320 C14","ConnectionGender":"MALE"})
pw = f.createIfcPropertyBoundedValue("Power", None, f.createIfcPowerMeasure(400.0), None, None, None)
ps.HasProperties = list(ps.HasProperties)+[pw]
ps = A.run("pset.add_pset", f, product=t, name="Pset_ElectricalDeviceCommon")
ps.HasProperties=[f.createIfcPropertyBoundedValue("RatedVoltage",None,f.createIfcElectricVoltageMeasure(240.),f.createIfcElectricVoltageMeasure(100.),None,None)]
ps = A.run("pset.add_pset", f, product=t, name="Pset_ManufacturerTypeInformation"); A.run("pset.edit_pset", f, pset=ps, properties={"Manufacturer":"QSC","ModelReference":"CX-Q 2K4","ArticleNumber":"CXQ-2K4"})
ps = A.run("pset.add_pset", f, product=t, name="APK_Part"); A.run("pset.edit_pset", f, pset=ps, properties={"ApkId":"qsc/cx-q-2k4","RackUnits":1})
q = A.run("pset.add_qto", f, product=t, name="Qto_AudioVisualApplianceBaseQuantities"); A.run("pset.edit_qto", f, qto=q, properties={"GrossWeight": 8.6})
# geometry as representation map
import ifcopenshell.api.geometry
rep = A.run("geometry.add_wall_representation", f, context=body, length=482.6, height=44.45, thickness=400.)
A.run("geometry.assign_representation", f, product=t, representation=rep)
# spine
site = A.run("root.create_entity", f, ifc_class="IfcSite", name="Site")
bld = A.run("root.create_entity", f, ifc_class="IfcBuilding", name="Building")
sto = A.run("root.create_entity", f, ifc_class="IfcBuildingStorey", name="Level 1")
spc = A.run("root.create_entity", f, ifc_class="IfcSpace", name="Studio A", predefined_type="INTERNAL")
A.run("aggregate.assign_object", f, relating_object=proj, products=[site]); A.run("aggregate.assign_object", f, relating_object=site, products=[bld])
A.run("aggregate.assign_object", f, relating_object=bld, products=[sto]); A.run("aggregate.assign_object", f, relating_object=sto, products=[spc])
wall = A.run("root.create_entity", f, ifc_class="IfcWall", name="W1", predefined_type="PARTITIONING")
A.run("spatial.assign_container", f, relating_structure=sto, products=[wall])
bnd = f.createIfcRelSpaceBoundary(ifcopenshell.guid.new(), None, None, None, spc, wall, None, "PHYSICAL", "INTERNAL")
amp = A.run("root.create_entity", f, ifc_class="IfcAudioVisualAppliance", name="AMP1")
A.run("type.assign_type", f, related_objects=[amp], relating_type=t)
A.run("spatial.assign_container", f, relating_structure=spc, products=[amp])
A.run("geometry.edit_object_placement", f, product=amp)
spk = A.run("root.create_entity", f, ifc_class="IfcAudioVisualAppliance", name="SPK1", predefined_type="SPEAKER")
A.run("spatial.assign_container", f, relating_structure=spc, products=[spk])
f.createIfcRelConnectsElements(ifcopenshell.guid.new(), None, "wall mount", None, None, wall, spk)
ps = A.run("pset.add_pset", f, product=amp, name="Pset_ManufacturerOccurrence"); A.run("pset.edit_pset", f, pset=ps, properties={"SerialNumber":"ABC123"})
sp = A.run("system.add_port", f, element=spk); sp.Name="IN"; sp.FlowDirection="SINK"; sp.PredefinedType="CABLE"; sp.SystemType="AUDIOVISUAL"
occ_ports = US.get_ports(amp)
print("occurrence ports after assign_type:", len(occ_ports), [p.Name for p in occ_ports][:3])
op = A.run("system.add_port", f, element=amp); op.Name="OUT 1"; op.FlowDirection="SOURCE"; op.PredefinedType="CABLE"; op.SystemType="AUDIOVISUAL"
A.run("system.connect_port", f, port1=op, port2=sp, direction="SOURCE")
sysm = A.run("system.add_system", f, ifc_class="IfcDistributionSystem"); sysm.PredefinedType="AUDIOVISUAL"; sysm.Name="PA"
A.run("system.assign_system", f, products=[amp, spk], system=sysm)
cab = A.run("root.create_entity", f, ifc_class="IfcCableSegment", name="C1", predefined_type="CABLESEGMENT")
f.write("proto.ifc")
log = ifcopenshell.validate.json_logger(); ifcopenshell.validate.validate(f, log, express_rules=True)
print("validate:", len(log.statements)); [print(' ', (s.get('message') or '')[:300]) for s in log.statements[:8]]
print([r.is_a() for r in t.IsNestedBy or []], [r.is_a() for r in (t.HasPropertySets or [])][:6])
