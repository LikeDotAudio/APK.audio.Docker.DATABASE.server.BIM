# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell. The owner's Ward-Beck L2042 snippet (2026-11-06) as a valid IFC4X3_ADD2 model.
"""A modular console: frame = assembly, each module an occurrence of its module TYPE (the BIM part),
ports nested on the module, and the insert going out to the jackfield and back, because the normal lives
in the jackfield, not in the channel. Usage: python console_sample.py out.ifc"""
import sys, ifcopenshell, ifcopenshell.api as A, ifcopenshell.guid as G, ifcopenshell.validate as V

f = A.run("project.create_file", version="IFC4X3_ADD2")
proj = A.run("root.create_entity", f, ifc_class="IfcProject", name="Ward-Beck console sample"); A.run("unit.assign_unit", f)
def sp(cls, name, parent):
    e = A.run("root.create_entity", f, ifc_class=cls, name=name); A.run("aggregate.assign_object", f, products=[e], relating_object=parent); return e
room = sp("IfcSpace", "Control Room A", sp("IfcBuildingStorey", "Level 1", sp("IfcBuilding", "Studio", sp("IfcSite", "Site", proj))))

def lab(n, v): return f.create_entity("IfcPropertySingleValue", Name=n, NominalValue=f.create_entity("IfcLabel", v))
def pset(o, name, props):
    ps = f.create_entity("IfcPropertySet", GlobalId=G.new(), Name=name, HasProperties=props)
    if o.is_a("IfcTypeObject"): o.HasPropertySets = list(o.HasPropertySets or []) + [ps]
    else: f.create_entity("IfcRelDefinesByProperties", GlobalId=G.new(), RelatedObjects=[o], RelatingPropertyDefinition=ps)
def typ(cls, name, model, pt="USERDEFINED", et=None):
    t = A.run("root.create_entity", f, ifc_class=cls, name=name, predefined_type=pt)
    if et: t.ElementType = et
    pset(t, "Pset_ManufacturerTypeInformation", [lab("Manufacturer", "Ward-Beck Systems"), lab("ModelReference", model)]); return t
def occ(t, name, tag, obj_type=None):
    o = A.run("root.create_entity", f, ifc_class=t.is_a()[:-4], name=name, predefined_type=t.PredefinedType)
    o.Tag = tag
    if obj_type: o.ObjectType = obj_type
    A.run("type.assign_type", f, related_objects=[o], relating_type=t); return o
def port(o, name, d, desc, conn="TT bantam" , sysT="AUDIOVISUAL"):
    p = A.run("system.add_port", f, element=o); p.Name, p.Description, p.FlowDirection, p.PredefinedType, p.SystemType = name, desc, d, "CABLE", sysT
    pset(p, "Pset_DistributionPortTypeCable", [lab("ElectricalConnectionType", conn)]); return p

frame_t = typ("IfcElementAssemblyType", "L2042 modular frame 20x4x2", "L2042", pt="USERDEFINED", et="Console frame")
m470_t = typ("IfcAudioVisualApplianceType", "M470 input channel", "M470", et="Console input module")
m472_t = typ("IfcAudioVisualApplianceType", "M472 state-variable EQ", "M472", et="Console EQ module")
jf_t = typ("IfcDistributionBoardType", "Console jackfield", "JF-TT", pt="DISTRIBUTIONFRAME")

frame = A.run("root.create_entity", f, ifc_class="IfcElementAssembly", name="Ward-Beck L2042 Console", predefined_type="USERDEFINED")
frame.ObjectType, frame.AssemblyPlace, frame.Tag = "Console frame", "FACTORY", "L2042-01"
A.run("type.assign_type", f, related_objects=[frame], relating_type=frame_t)
A.run("spatial.assign_container", f, products=[frame], relating_structure=room)
ch1 = occ(m470_t, "WBS M470 - Input Channel 01", "CH-01", "Console input module")
eq1 = occ(m472_t, "WBS M472 - Equalizer 01", "EQ-01", "Console EQ module")
jf = A.run("root.create_entity", f, ifc_class="IfcDistributionBoard", name="Console jackfield", predefined_type="DISTRIBUTIONFRAME")
A.run("type.assign_type", f, related_objects=[jf], relating_type=jf_t)
A.run("aggregate.assign_object", f, products=[ch1, jf], relating_object=frame)  # modules sit in the frame
A.run("aggregate.assign_object", f, products=[eq1], relating_object=ch1)       # owner: EQ belongs to channel 1

mic = port(ch1, "MIC 1 IN", "SINK", "Balanced 150-ohm mic input", conn="XLR-3")
snd = port(ch1, "CH1 INSERT SEND", "SOURCE", "Insert send to jackfield")
ret = port(ch1, "CH1 INSERT RETURN", "SINK", "Insert return from jackfield")
out = port(ch1, "CH1 DIRECT OUT", "SOURCE", "Post-insert direct out", conn="XLR-3")
jin = port(jf, "CH1 SEND (top row)", "SINK", "Jack: channel 1 insert send")
jout = port(jf, "CH1 RETURN (bottom row)", "SOURCE", "Jack: channel 1 insert return")
pset(jf, "APK_PatchPoint", [lab("NormalMode", "half-normal"), lab("Normals", "CH1 SEND (top row) -> CH1 RETURN (bottom row)")])
A.run("system.connect_port", f, port1=snd, port2=jin, direction="SOURCE")
A.run("system.connect_port", f, port1=jout, port2=ret, direction="SOURCE")
src = A.run("root.create_entity", f, ifc_class="IfcAudioVisualAppliance", name="Studio mic 1", predefined_type="MICROPHONE")
A.run("spatial.assign_container", f, products=[src], relating_structure=room)
A.run("system.connect_port", f, port1=port(src, "OUT", "SOURCE", "mic out", conn="XLR-3"), port2=mic, direction="SOURCE")

path = sys.argv[1] if len(sys.argv) > 1 else "console.ifc"; f.write(path)
log = V.json_logger(); V.validate(f, log, express_rules=True)
print(path, f.schema, "validation errors", len(log.statements)); [print("  ", s["message"][:200]) for s in log.statements[:5]]
