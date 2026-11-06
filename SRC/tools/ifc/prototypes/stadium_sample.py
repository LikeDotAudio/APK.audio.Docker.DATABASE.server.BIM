# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell. The owner's stadium JSON "schemas" (2026-11-06) rebuilt as one IFC4X3_ADD2 model.
"""Usage: python stadium_sample.py out.ifc   — then: python ../apk_ids.py apk-av.ids out.ifc"""
import sys, ifcopenshell, ifcopenshell.api as A, ifcopenshell.guid as G, ifcopenshell.validate as V

f = A.run("project.create_file", version="IFC4X3_ADD2")
proj = A.run("root.create_entity", f, ifc_class="IfcProject", name="Stadium AV sample")
A.run("unit.assign_unit", f)  # SI with mm length
for unit in ("ELECTRICCURRENTUNIT", "ELECTRICVOLTAGEUNIT", "POWERUNIT", "FREQUENCYUNIT", "MASSUNIT"):
    pass  # assign_unit's defaults already include these SI units
ctx = A.run("context.add_context", f, context_type="Model")
body = A.run("context.add_context", f, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)

def spatial(cls, name, parent):
    e = A.run("root.create_entity", f, ifc_class=cls, name=name)
    A.run("aggregate.assign_object", f, products=[e], relating_object=parent); return e
site = spatial("IfcSite", "Stadium", proj); bld = spatial("IfcBuilding", "South Bowl", site)
upper = spatial("IfcBuildingStorey", "Bowl Upper Concourse", bld); ctrl_st = spatial("IfcBuildingStorey", "Level 1", bld)
ctrl = spatial("IfcSpace", "Control Room", ctrl_st)

def bounded(name, lo, hi, measure):
    return f.create_entity("IfcPropertyBoundedValue", Name=name, LowerBoundValue=f.create_entity(measure, lo),
                           UpperBoundValue=f.create_entity(measure, hi))
def single(name, v, measure):
    return f.create_entity("IfcPropertySingleValue", Name=name, NominalValue=f.create_entity(measure, v))
def listv(name, vals, measure):
    return f.create_entity("IfcPropertyListValue", Name=name, ListValues=[f.create_entity(measure, x) for x in vals])
def pset(obj, name, props):
    ps = f.create_entity("IfcPropertySet", GlobalId=G.new(), Name=name, HasProperties=props)
    if obj.is_a("IfcTypeObject"): obj.HasPropertySets = list(obj.HasPropertySets or []) + [ps]
    else: f.create_entity("IfcRelDefinesByProperties", GlobalId=G.new(), RelatedObjects=[obj], RelatingPropertyDefinition=ps)
def qto_weight(obj, qto, kg):
    q = f.create_entity("IfcElementQuantity", GlobalId=G.new(), Name=qto,
                        Quantities=[f.create_entity("IfcQuantityWeight", Name="GrossWeight", WeightValue=kg)])
    if obj.is_a("IfcTypeObject"): obj.HasPropertySets = list(obj.HasPropertySets or []) + [q]
    else: f.create_entity("IfcRelDefinesByProperties", GlobalId=G.new(), RelatedObjects=[obj], RelatingPropertyDefinition=q)

def port(owner, name, direction, system, connector, gender, subtype=None, protocols=None, pinout=None, conductor=None):
    p = A.run("system.add_port", f, element=owner)
    p.Name, p.FlowDirection, p.PredefinedType, p.SystemType = name, direction, "CABLE", system
    props = [single("ElectricalConnectionType", connector, "IfcLabel"),
             f.create_entity("IfcPropertyEnumeratedValue", Name="ConnectionGender", EnumerationValues=[f.create_entity("IfcLabel", gender)])]
    if subtype: props.append(single("ConnectionSubtype", subtype, "IfcLabel"))
    if protocols: props.append(listv("Protocols", protocols, "IfcIdentifier"))
    if conductor: props.append(f.create_entity("IfcPropertyEnumeratedValue", Name="ConductorFunction",
                                               EnumerationValues=[f.create_entity("IfcLabel", c) for c in conductor]))
    pset(p, "Pset_DistributionPortTypeCable", props)
    if pinout: pset(p, "APK_Terminal", [listv("Pinout", pinout, "IfcLabel")])
    return p

def av_type(cls, name, pt, maker, model, volts, hz, amps, heat_w, kg, ru=None, idle_w=None, inrush=None):
    t = A.run("root.create_entity", f, ifc_class=cls, name=name, predefined_type=pt)
    pset(t, "Pset_ManufacturerTypeInformation", [single("Manufacturer", maker, "IfcLabel"), single("ModelReference", model, "IfcLabel")])
    pset(t, "Pset_ElectricalDeviceCommon", [bounded("RatedVoltage", *volts, "IfcElectricVoltageMeasure"),
         bounded("NominalFrequencyRange", *hz, "IfcFrequencyMeasure"), bounded("RatedCurrent", 0., amps, "IfcElectricCurrentMeasure"),
         single("HeatDissipation", heat_w, "IfcPowerMeasure")])
    qto_weight(t, "Qto_AudioVisualApplianceBaseQuantities" if cls.startswith("IfcAudio") else "Qto_CommunicationsApplianceBaseQuantities", kg)
    extra = [single(k, v, m) for k, v, m in (("RackUnits", ru, "IfcInteger"), ("HeatDissipationIdle", idle_w, "IfcPowerMeasure"),
             ("InrushCurrent", inrush, "IfcElectricCurrentMeasure")) if v is not None]
    if extra: pset(t, "APK_AVDevice", extra)
    return t

def occ(t, name, where):
    o = A.run("root.create_entity", f, ifc_class=t.is_a()[:-4], name=name, predefined_type=t.PredefinedType)
    A.run("type.assign_type", f, related_objects=[o], relating_type=t)
    A.run("spatial.assign_container", f, products=[o], relating_structure=where); return o

# ---- Schema 1 + 2: DSP and amplifier, every terminal a port (pinouts from the port-topology JSON)
dsp_t = av_type("IfcAudioVisualApplianceType", "Open Architecture DSP Core", "USERDEFINED", "Example", "DSP-2U",
                (100., 240.), (50., 60.), 1.5, 180., 8.5, ru=2, idle_w=60., inrush=20.)
dsp_t.ElementType = "DSP"
amp_t = av_type("IfcAudioVisualApplianceType", "Multi-Channel Digital Amplifier", "AMPLIFIER", "Example", "AMP-4x2000",
                (100., 240.), (50., 60.), 16., 2200., 14.2, ru=2, idle_w=150., inrush=45.)
dsp = occ(dsp_t, "DSP-01", ctrl); amp = occ(amp_t, "AMP-01", ctrl)
ins = [port(dsp, f"MIC/LINE IN {i}", "SINK", "AUDIOVISUAL", "Phoenix 3.5mm 3-pin", "FEMALE", pinout=["+", "-", "Gnd"]) for i in (1, 2)]
d_out = port(dsp, "LINE OUT 1", "SOURCE", "AUDIOVISUAL", "Phoenix 3.5mm 3-pin", "FEMALE", pinout=["+", "-", "Gnd"])
for side in ("PRIMARY", "SECONDARY"):
    port(dsp, f"DANTE {side}", "SOURCEANDSINK", "DATA", "etherCON RJ45", "FEMALE", protocols=["Dante", "AES67", "SMPTE ST 2110-30", "PTPv2"])
port(dsp, "RS-232", "SOURCEANDSINK", "CONTROL", "Phoenix 3.5mm 3-pin", "FEMALE", subtype="RS-232", pinout=["Tx", "Rx", "Gnd"])
port(dsp, "AC IN", "SINK", "ELECTRICAL", "IEC 60320 C14", "MALE", conductor=["PHASE_L1", "NEUTRAL", "PROTECTIVEEARTH"])
a_in = port(amp, "IN A", "SINK", "AUDIOVISUAL", "Phoenix 3.5mm 3-pin", "FEMALE", pinout=["+", "-", "Gnd"])
for ch in (1, 2):  # one 4-pin Euroblock carries TWO outputs: two ports, one connector
    port(amp, f"SPK OUT CH{ch}", "SOURCE", "AUDIOVISUAL", "Phoenix 5.08mm 4-pin", "FEMALE", pinout=[f"CH{ch}+", f"CH{ch}-"])
port(amp, "AC IN", "SINK", "ELECTRICAL", "powerCON TRUE1", "MALE", conductor=["PHASE_L1", "NEUTRAL", "PROTECTIVEEARTH"])
A.run("system.connect_port", f, port1=d_out, port2=a_in, direction="SOURCE")

# ---- Schema 3: board + breaker
board_t = A.run("root.create_entity", f, ifc_class="IfcElectricDistributionBoardType", name="Amp rack panel", predefined_type="DISTRIBUTIONBOARD")
pset(board_t, "Pset_ElectricalDeviceCommon", [bounded("RatedVoltage", 230., 400., "IfcElectricVoltageMeasure"),
     bounded("RatedCurrent", 0., 125., "IfcElectricCurrentMeasure"), single("NumberOfPoles", 4, "IfcInteger")])
board = A.run("root.create_entity", f, ifc_class="IfcElectricDistributionBoard", name="Main Amp Rack Panel A", predefined_type="DISTRIBUTIONBOARD")
A.run("type.assign_type", f, related_objects=[board], relating_type=board_t); A.run("spatial.assign_container", f, products=[board], relating_structure=ctrl)
pset(board, "Pset_ElectricalDeviceCommon", [bounded("RatedCurrent", 0., 125., "IfcElectricCurrentMeasure"), single("NumberOfPoles", 4, "IfcInteger")])
brk = A.run("root.create_entity", f, ifc_class="IfcProtectiveDevice", name="CB-A1 C32", predefined_type="CIRCUITBREAKER")
A.run("spatial.assign_container", f, products=[brk], relating_structure=ctrl)
pset(brk, "Pset_ProtectiveDeviceTypeCircuitBreaker", [single("ICU60947", 25000., "IfcElectricCurrentMeasure"),
     listv("PerformanceClasses", ["C"], "IfcLabel")])
pset(brk, "Pset_ElectricalDeviceCommon", [bounded("RatedCurrent", 0., 32., "IfcElectricCurrentMeasure")])
circ = A.run("system.add_system", f, ifc_class="IfcDistributionCircuit"); circ.Name = "Circuit A1 (amp rack)"; circ.PredefinedType = "ELECTRICAL"
A.run("system.assign_system", f, products=[board, brk, amp], system=circ)

# ---- Schema 4 + the scoreboard: assemblies, typed occurrences, one fastener each
def assembly(name, pt, where):
    a = A.run("root.create_entity", f, ifc_class="IfcElementAssembly", name=name, predefined_type=pt); a.AssemblyPlace = "SITE"
    A.run("spatial.assign_container", f, products=[a], relating_structure=where); return a
board_led_t = av_type("IfcAudioVisualApplianceType", "LED tile matrix 24 x 12 m", "DISPLAY", "Example", "LED-WALL",
                      (230., 400.), (50., 60.), 65., 12500., 1450.)
score = assembly("South Bowl Main LED Scoreboard", "ACCESSORY_ASSEMBLY", upper)
wall = A.run("root.create_entity", f, ifc_class="IfcAudioVisualAppliance", name="Main LED Tile Matrix", predefined_type="DISPLAY")
A.run("type.assign_type", f, related_objects=[wall], relating_type=board_led_t)
proc_t = av_type("IfcCommunicationsApplianceType", "LED video sending processor", "USERDEFINED", "Example", "SEND-2U",
                 (100., 240.), (50., 60.), 2., 120., 6.0, ru=2)
proc_t.ElementType = "LED sending processor"
proc = A.run("root.create_entity", f, ifc_class="IfcCommunicationsAppliance", name="LED Sending Processor 1", predefined_type="USERDEFINED")
proc.ObjectType = "LED sending processor"
A.run("type.assign_type", f, related_objects=[proc], relating_type=proc_t)
port(proc, "AC IN", "SINK", "ELECTRICAL", "IEC 60320 C14", "MALE")
bolt_t = A.run("root.create_entity", f, ifc_class="IfcMechanicalFastenerType", name="M12 x 40 grade 8.8", predefined_type="BOLT")
bolt_t.NominalDiameter, bolt_t.NominalLength = 12., 40.
bolts = []
for i in range(64):
    b = A.run("root.create_entity", f, ifc_class="IfcMechanicalFastener", name=f"M12 bolt {i+1}", predefined_type="BOLT")
    b.NominalDiameter, b.NominalLength = 12., 40.; bolts.append(b)
A.run("type.assign_type", f, related_objects=bolts, relating_type=bolt_t)
A.run("aggregate.assign_object", f, products=[wall, proc, *bolts], relating_object=score)

array = assembly("Line-array cluster L", "SUPPORTINGASSEMBLY", upper)
spk_t = av_type("IfcAudioVisualApplianceType", "Line-array module", "SPEAKER", "Example", "LA-12", (100., 240.), (50., 60.), 4., 400., 38.5)
mods = [occ(spk_t, f"LA-L {i+1}", upper) for i in range(4)]
for m in mods: A.run("spatial.unassign_container", f, products=[m])
bar = A.run("root.create_entity", f, ifc_class="IfcDiscreteAccessory", name="Fly bar", predefined_type="BRACKET")
pset(bar, "APK_Rigging", [single("SafeWorkingLoad", 500., "IfcMassMeasure"), single("WindLoadCoefficient", 1.2, "IfcReal")])
qto_weight(bar, "Qto_DiscreteAccessoryBaseQuantities", 14.)
shackles = [A.run("root.create_entity", f, ifc_class="IfcMechanicalFastener", name=f"Shackle {i+1}", predefined_type="USERDEFINED") for i in range(2)]
for s_ in shackles: s_.ObjectType = "Shackle"; s_.NominalDiameter = 16.
A.run("aggregate.assign_object", f, products=[*mods, bar, *shackles], relating_object=array)

out = sys.argv[1] if len(sys.argv) > 1 else "stadium.ifc"
f.write(out)
log = V.json_logger(); V.validate(f, log, express_rules=True)
print(out, f.schema, "entities", len(list(f)), "validation errors", len(log.statements))
for s_ in log.statements[:5]: print("  ", s_.get("message", "")[:200])
