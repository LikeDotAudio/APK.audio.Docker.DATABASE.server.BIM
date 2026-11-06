# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell (pip install ifcopenshell). Never imported by the stdlib-only server.
"""APK's own property sets, declared the IFC way: IfcPropertySetTemplate in an IfcProjectLibrary (IFC4X3_ADD2).

Only what ISO 16739-1:2024 has no word for goes here. The rest of the old "Pset_AVDeviceExtended" maps to
standard names (see STANDARD below) and must be written there, never duplicated in APK_*.
Usage: python apk_psets.py [out.ifc]   (default apk-psets.ifc), then validates the file.
"""
import sys, uuid, ifcopenshell, ifcopenshell.api as A, ifcopenshell.validate as V, ifcopenshell.guid as G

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
        ("ApparentPower", "P_SINGLEVALUE", "IfcPowerMeasure", "The maker's apparent-power rating in VA (volt ampere), as Pset_TransformerTypeCommon.PrimaryApparentPower does: a VA rating, never read as W."),
    ]),
    "APK_Terminal": ("IfcDistributionPort", [
        ("Pinout", "P_LISTVALUE", "IfcLabel", "Pin labels in connector order, e.g. +, -, Gnd (Euroblock) or Tx, Rx, Gnd (RS-232). Default from contracts/ifc/connectors.json."),
        ("PinCount", "P_SINGLEVALUE", "IfcInteger", "Number of pins/contacts of the connector (contracts/ifc/connectors.json `pins`)."),
        ("Face", "P_SINGLEVALUE", "IfcLabel", "front | rear | top | side: which face of the device the terminal is on."),
        ("PatchBay", "P_SINGLEVALUE", "IfcLabel", "Patch-bay landing of this terminal on the bench."),
        ("Group", "P_SINGLEVALUE", "IfcLabel", "The part's port row this terminal was expanded from (count > 1 rows give one port per terminal)."),
        ("Domain", "P_SINGLEVALUE", "IfcLabel", "audio | video | midi | signal | network | control | clock | power | rf | usb | mechanical."),
        ("Side", "P_SINGLEVALUE", "IfcLabel", "input | output | connection | supply, as the part declares it (FlowDirection is derived)."),
        ("Block", "P_SINGLEVALUE", "IfcLabel", "The panel section the terminal sits in."),
        ("Card", "P_SINGLEVALUE", "IfcLabel", "The option card that carries the terminal."),
        ("SourceImpedance", "P_SINGLEVALUE", "IfcElectricResistanceMeasure", "Output (source) impedance, ohm."),
        ("InputImpedance", "P_SINGLEVALUE", "IfcElectricResistanceMeasure", "Input (load) impedance, ohm."),
        ("NominalLevel", "P_SINGLEVALUE", "IfcReal", "Nominal signal level. The value's IfcPropertySingleValue.Unit is the dBu, dBV or dBm IfcContextDependentUnit (contracts/ifc/units.json); never a bare number, never converted."),
        ("MaximumLevel", "P_SINGLEVALUE", "IfcReal", "Maximum (clip) level, with its dBu, dBV or dBm unit like NominalLevel."),
        # an occurrence port on the bench (bim/bench_ifc.py, ROAD-3581): the bench terminal it is
        ("Pin", "P_SINGLEVALUE", "IfcIdentifier", "The bench pin <ref>:<id> (U1:I1) this port is."),
        ("TerminalId", "P_SINGLEVALUE", "IfcIdentifier", "The terminal's id on its instance (I1, O2, C1)."),
        ("Node", "P_SINGLEVALUE", "IfcIdentifier", "The terminal's net-list node name on the bench sheet."),
        ("Status", "P_SINGLEVALUE", "IfcLabel", "identified | declared | unknown | offline: how the bench knows the terminal."),
        ("Link", "P_SINGLEVALUE", "IfcLabel", "The link word the bench sheet gave the terminal."),
        ("CapturePoint", "P_SINGLEVALUE", "IfcLabel", "The bus topic of the capture point that measures this terminal (a name, not data)."),
        ("CapturePointPath", "P_SINGLEVALUE", "IfcLabel", "The capture point's path under CapturePoints/."),
        ("SheetDx", "P_SINGLEVALUE", "IfcLengthMeasure", "The terminal's offset on the bench sheet from its seat, x, mm."),
        ("SheetDy", "P_SINGLEVALUE", "IfcLengthMeasure", "The terminal's offset on the bench sheet from its seat, y, mm."),
        ("Connector", "P_SINGLEVALUE", "IfcLabel", "The connector as the bench declared it, before the closed vocabulary (Pset_DistributionPortTypeCable)."),
        ("FansOutOf", "P_SINGLEVALUE", "IfcIdentifier", "IfcPort joins one IfcRelConnectsPorts per role, so a terminal ending N connections is N ports: each names the pin (or port:<name>) it fans out of."),
    ]),
    "APK_Part": ("IfcElementType", [
        ("PartId", "P_SINGLEVALUE", "IfcIdentifier", "The BIM part id <maker>/<model> (also the uuid5 key of the type's GlobalId)."),
        ("Stage", "P_SINGLEVALUE", "IfcLabel", "declared | seeded | stub."),
        ("Category", "P_SINGLEVALUE", "IfcLabel", "The store department (one of the 11 categories)."),
        ("Class", "P_SINGLEVALUE", "IfcLabel", "The part's finer class word."),
        ("Symbol", "P_SINGLEVALUE", "IfcLabel", "The part's symbol glyph."),
        ("Mount", "P_SINGLEVALUE", "IfcLabel", "How the part mounts (rack, desk, wall, ...)."),
    ]),
    "APK_Identity": ("IfcElement", [
        ("IdentityKey", "P_SINGLEVALUE", "IfcIdentifier", "Who the device IS: serial:, mac: or nmos: key. Never an IP; an address- or hash-derived id is a bus key, not identity (contracts src/ifc-identity.ts)."),
        ("DeviceId", "P_SINGLEVALUE", "IfcIdentifier", "The bus deviceId, only when it is serial-based."),
        ("MacAddress", "P_SINGLEVALUE", "IfcIdentifier", "Lowercase aa:bb:cc:dd:ee:ff."),
        ("NmosNodeId", "P_SINGLEVALUE", "IfcIdentifier", "AMWA IS-04 node id (UUID)."),
        ("NmosDeviceId", "P_SINGLEVALUE", "IfcIdentifier", "AMWA IS-04 device id (UUID)."),
        ("AnnouncedIds", "P_LISTVALUE", "IfcIdentifier", "Ids the device states in its own service names (e.g. a Cast id)."),
        ("UsbSerial", "P_SINGLEVALUE", "IfcIdentifier", "USB iSerial."),
        ("Protocol", "P_SINGLEVALUE", "IfcLabel", "The protocol the device was found on."),
        ("Firmware", "P_SINGLEVALUE", "IfcLabel", "Firmware the device reports."),
        ("UsbById", "P_SINGLEVALUE", "IfcIdentifier", "The /dev/serial/by-id name of the USB adapter (it carries the adapter's iSerial)."),
        ("IdentityRead", "P_SINGLEVALUE", "IfcText", "How and when the identity was read, as evidence."),
    ]),
    "APK_BenchInstance": ("IfcElement", [
        ("Part", "P_SINGLEVALUE", "IfcIdentifier", "The BIM part <maker>/<model> the bench instance is (its type's APK_Part.PartId)."),
        ("Kind", "P_SINGLEVALUE", "IfcLabel", "device | assumed: discovered or drawn from what the bench implies."),
        ("Make", "P_SINGLEVALUE", "IfcLabel", "The maker word the bench sheet used."),
        ("Brand", "P_SINGLEVALUE", "IfcLabel", "The brand the bench sheet shows."),
        ("Icon", "P_SINGLEVALUE", "IfcLabel", "The glyph the bench sheet draws."),
        ("NoLive", "P_SINGLEVALUE", "IfcText", "Why the instance has no live state to join."),
        ("SameBoxAs", "P_SINGLEVALUE", "IfcIdentifier", "The ref of the instance that is the same physical box, drawn twice."),
        ("Declared", "P_SINGLEVALUE", "IfcLabel", "Who declared the instance, and when."),
        ("SheetX", "P_SINGLEVALUE", "IfcLengthMeasure", "Its seat on the bench sheet, x, mm (a schematic coordinate, not a room position)."),
        ("SheetY", "P_SINGLEVALUE", "IfcLengthMeasure", "Its seat on the bench sheet, y, mm."),
        ("SheetWidth", "P_SINGLEVALUE", "IfcLengthMeasure", "Its seat's width on the bench sheet, mm."),
        ("SheetHeight", "P_SINGLEVALUE", "IfcLengthMeasure", "Its seat's height on the bench sheet, mm."),
    ]),
    "APK_Connection": ("IfcElement,IfcDistributionPort", [
        ("ConnectionId", "P_SINGLEVALUE", "IfcIdentifier", "The bench connection id (also the IfcRelConnectsPorts Name). On the cable, or on the a-end port of a bare link, since a relationship takes no property set."),
        ("Kind", "P_SINGLEVALUE", "IfcLabel", "assumed | patched."),
        ("Medium", "P_SINGLEVALUE", "IfcLabel", "wired | wireless."),
        ("Domain", "P_SINGLEVALUE", "IfcLabel", "The signal domain the connection carries (network, audio, ...)."),
        ("CablePart", "P_SINGLEVALUE", "IfcIdentifier", "The BIM part <maker>/<model> of the cable that makes the link."),
        ("CableStatus", "P_SINGLEVALUE", "IfcLabel", "The cable's own status word (planned, made, tested, ...)."),
        ("CableColour", "P_SINGLEVALUE", "IfcLabel", "The cable's jacket colour."),
    ]),
    "APK_Bench": ("IfcProject", [
        ("Schema", "P_SINGLEVALUE", "IfcIdentifier", "apk.bim.bench/1: the native document this model projects."),
        ("SeededFrom", "P_SINGLEVALUE", "IfcText", "Where the bench was first seeded from."),
        ("Units", "P_SINGLEVALUE", "IfcLabel", "The bench document's length unit (mm)."),
    ]),
    "APK_Rigging": ("IfcElement,IfcElementType", [
        ("SafeWorkingLoad", "P_SINGLEVALUE", "IfcMassMeasure", "Rated safe working load, kg (rigging frames, fly bars, shackles, hoists)."),
        ("WindLoadCoefficient", "P_SINGLEVALUE", "IfcReal", "Drag coefficient Cd for wind-load checks on flown or outdoor elements."),
    ]),
}

QTO = {
    # IFC has no weight quantity set for these types (contracts/ifc/mapping.json weight_fallback).
    "APK_BaseQuantities": ("IfcElementAssemblyType,IfcFurnitureType,IfcDiscreteAccessoryType,IfcMechanicalFastenerType,"
                           "IfcBuildingElementProxyType,IfcDistributionBoardType,IfcMobileTelecommunicationsApplianceType", [
        ("GrossWeight", "Q_WEIGHT", "IfcMassMeasure", "Gross weight, kg, for types whose IFC has no Qto_ weight set."),
    ]),
}

# contracts/ifc/units.json: Vrms is the project volt; these are declared once and referenced through
# IfcPropertySingleValue.Unit. Dimension order L, M, T, I, Theta, N, J.
UNITS = {
    "Vpp": ("ELECTRICVOLTAGEUNIT", (2, 1, -3, -1, 0, 0, 0)),
    "Vpk": ("ELECTRICVOLTAGEUNIT", (2, 1, -3, -1, 0, 0, 0)),
    "dBm": ("USERDEFINED", (0, 0, 0, 0, 0, 0, 0)),
    "dBu": ("USERDEFINED", (0, 0, 0, 0, 0, 0, 0)),
    "dBV": ("USERDEFINED", (0, 0, 0, 0, 0, 0, 0)),
}

STAMP = "2026-11-06T00:00:00"   # fixed, so a rebuild is byte-identical (no timestamps)


def _gid(*key):
    return G.compress(uuid.uuid5(uuid.NAMESPACE_URL, "apk.audio/ifc/apk-psets/" + "/".join(key)).hex)


def build(path):
    f = A.run("project.create_file", version="IFC4X3_ADD2")
    f.header.file_name.time_stamp = STAMP
    proj = A.run("root.create_entity", f, ifc_class="IfcProject", name="APK.audio")
    A.run("unit.assign_unit", f)
    lib = A.run("root.create_entity", f, ifc_class="IfcProjectLibrary", name="APK.audio property sets")
    A.run("project.assign_declaration", f, definitions=[lib], relating_context=proj)
    proj.GlobalId, lib.GlobalId = _gid("project"), _gid("library")
    for rel in f.by_type("IfcRelDeclares"):
        rel.GlobalId = _gid("library", "declared")
    for name, (utype, dims) in UNITS.items():
        f.createIfcContextDependentUnit(f.createIfcDimensionalExponents(*dims), utype, name)
    for kind, table in (("PSET_TYPEDRIVENOVERRIDE", APK), ("QTO_TYPEDRIVENOVERRIDE", QTO)):
        for name, (applies, props) in table.items():
            t = A.run("pset_template.add_pset_template", f, name=name)
            t.ApplicableEntity = applies; t.TemplateType = kind; t.GlobalId = _gid(name)
            t.Description = "APK.audio: properties ISO 16739-1:2024 has no name for."
            for pn, tt, measure, desc in props:
                p = A.run("pset_template.add_prop_template", f, pset_template=t, name=pn, description=desc,
                          template_type=tt, primary_measure_type=measure)
                p.GlobalId = _gid(name, pn)
            f.create_entity("IfcRelDeclares", GlobalId=_gid(name, "declared"), RelatingContext=lib, RelatedDefinitions=[t])
    f.write(path)
    log = V.json_logger(); V.validate(f, log, express_rules=True)
    return len(log.statements)

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "apk-psets.ifc"
    print(out, "validation errors:", build(out))
