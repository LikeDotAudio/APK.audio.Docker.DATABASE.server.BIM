# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell (pip install ifcopenshell). Never imported by the stdlib-only server.
"""APK's own property sets, declared the IFC way: IfcPropertySetTemplate in an IfcProjectLibrary (IFC4X3_ADD2).

Only what ISO 16739-1:2024 has no word for goes here. The rest of the old "Pset_AVDeviceExtended" maps to
standard names (see STANDARD below) and must be written there, never duplicated in APK_*.
Usage: python apk_psets.py [out.ifc]   (default apk-psets.ifc), then validates the file.
"""
import sys, ifcopenshell, ifcopenshell.api as A, ifcopenshell.validate as V, ifcopenshell.guid as G

STANDARD = {  # old name -> where ISO 16739-1:2024 already has it
    "UnitWeight": "Qto_<Entity>BaseQuantities.GrossWeight (IfcQuantityWeight, kg)",
    "ThermalDissipationPeak": "Pset_ElectricalDeviceCommon.HeatDissipation (IfcPowerMeasure, W)",
    "NominalVoltageRange": "Pset_ElectricalDeviceCommon.RatedVoltage (bounded 100..240 V) + NominalFrequencyRange (bounded 50..60 Hz)",
    "MaxCurrentDraw": "Pset_ElectricalDeviceCommon.RatedCurrent (bounded, A)",
    "PowerInletType": "power port: Pset_DistributionPortTypeCable.ElectricalConnectionType (+ ConnectionSubtype, ConnectionGender)",
    "BreakingCapacityKA": "Pset_ProtectiveDeviceTypeCircuitBreaker.ICU60947 (IfcElectricCurrentMeasure, A: 25 kA = 25000)",
    "TripCurve (Type B/C/D)": "Pset_ProtectiveDeviceTypeCircuitBreaker.PerformanceClasses (list) — TrippingCurveType is only LOWER/UPPER",
    "ContinuousCurrentRating / board RatedCurrent": "Pset_ElectricalDeviceCommon.RatedCurrent",
    "PhaseCount / 3-phase": "Pset_ElectricalDeviceCommon.NumberOfPoles + port ConductorFunction PHASE_L1..L3, NEUTRAL, PROTECTIVEEARTH",
    "protocols / clocking (Dante, AES67, ST 2110, PTPv2)": "data port: Pset_DistributionPortTypeCable.Protocols (list of IfcIdentifier)",
    "Fastener Quantity / M12 / Grade": "one IfcMechanicalFastener occurrence each, typed; NominalDiameter / NominalLength attributes; grade in ObjectType",
    "RedundantPower": "Pset_ElectricalDeviceCommon.NumberOfPowerSupplyPorts, or derived: >= 2 supply ports",
}

APK = {
    "APK_AVDevice": ("IfcDistributionElement,IfcDistributionElementType", [
        ("RackUnits", "P_SINGLEVALUE", "IfcInteger", "Height in rack units (1 U = 44.45 mm)."),
        ("DepthWithCabling", "P_SINGLEVALUE", "IfcPositiveLengthMeasure", "Mounting depth incl. rear connectors and cable bend radius, mm. Draw it as a 'Clearance' representation too."),
        ("HeatDissipationIdle", "P_SINGLEVALUE", "IfcPowerMeasure", "Heat output idle/standby, W. Peak is the standard HeatDissipation."),
        ("InrushCurrent", "P_SINGLEVALUE", "IfcElectricCurrentMeasure", "Peak switch-on surge current, A, for breaker coordination."),
    ]),
    "APK_Terminal": ("IfcDistributionPort", [
        ("Pinout", "P_LISTVALUE", "IfcLabel", "Pin labels in connector order, e.g. +, -, Gnd (Euroblock) or Tx, Rx, Gnd (RS-232)."),
        ("Face", "P_SINGLEVALUE", "IfcLabel", "front | rear | top | side: which face of the device the terminal is on."),
        ("PatchBay", "P_SINGLEVALUE", "IfcLabel", "Patch-bay landing of this terminal on the bench."),
    ]),
    "APK_Rigging": ("IfcElement,IfcElementType", [
        ("SafeWorkingLoad", "P_SINGLEVALUE", "IfcMassMeasure", "Rated safe working load, kg (rigging frames, fly bars, shackles, hoists)."),
        ("WindLoadCoefficient", "P_SINGLEVALUE", "IfcReal", "Drag coefficient Cd for wind-load checks on flown or outdoor elements."),
    ]),
}

def build(path):
    f = A.run("project.create_file", version="IFC4X3_ADD2")
    proj = A.run("root.create_entity", f, ifc_class="IfcProject", name="APK.audio")
    A.run("unit.assign_unit", f)
    lib = A.run("root.create_entity", f, ifc_class="IfcProjectLibrary", name="APK.audio property sets")
    A.run("project.assign_declaration", f, definitions=[lib], relating_context=proj)
    for name, (applies, props) in APK.items():
        t = A.run("pset_template.add_pset_template", f, name=name)
        t.ApplicableEntity = applies; t.TemplateType = "PSET_TYPEDRIVENOVERRIDE"
        t.Description = "APK.audio: properties ISO 16739-1:2024 has no name for."
        for pn, tt, measure, desc in props:
            p = A.run("pset_template.add_prop_template", f, pset_template=t, name=pn, description=desc,
                      template_type=tt, primary_measure_type=measure)
        f.create_entity("IfcRelDeclares", GlobalId=G.new(), RelatingContext=lib, RelatedDefinitions=[t])
    f.write(path)
    log = V.json_logger(); V.validate(f, log, express_rules=True)
    return len(log.statements)

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "apk-psets.ifc"
    print(out, "validation errors:", build(out))
