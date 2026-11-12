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
        ("ConnectorAsDeclared", "P_SINGLEVALUE", "IfcLabel", "The connector as the source spelled it, when the part's connector was rewritten to its canonical contracts/ifc/connectors.json id (Pset_DistributionPortTypeCable carries the id's words)."),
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
    # On the type; for a part that is no physical element (software, protocol, concept: bim/ifc.py writes no
    # type) on the part file's IfcProjectLibrary instead, which ifc_read.py reads back.
    "APK_Part": ("IfcElementType,IfcProjectLibrary", [
        ("PartId", "P_SINGLEVALUE", "IfcIdentifier", "The BIM part id <maker>/<model> (also the uuid5 key of the type's GlobalId)."),
        ("Stage", "P_SINGLEVALUE", "IfcLabel", "declared | seeded | stub."),
        ("Category", "P_SINGLEVALUE", "IfcLabel", "The store department (one of the 11 categories)."),
        ("Class", "P_SINGLEVALUE", "IfcLabel", "The part's finer class word."),
        ("Symbol", "P_SINGLEVALUE", "IfcLabel", "The part's symbol glyph."),
        ("Mount", "P_SINGLEVALUE", "IfcLabel", "How the part mounts (rack, desk, wall, ...)."),
    ]),
    # The kit (ROAD-3582 bom-fm-1): each element aggregated under an ACCESSORY_ASSEMBLY of a type (its
    # placeholders, bim/ifc.py write_kit) or of an occurrence (the rig, bim/bom.py) names the part kit line it is.
    "APK_KitComponent": ("IfcElement", [
        ("PartId", "P_SINGLEVALUE", "IfcIdentifier", "The BIM part <maker>/<model> this kit unit is (the kit line's part)."),
        ("Role", "P_SINGLEVALUE", "IfcLabel", "mount | fastener | accessory | supply: what the unit is to the device it comes with."),
        ("Line", "P_SINGLEVALUE", "IfcInteger", "The kit line's index in the part's assembly list (0 first); every unit of a line shares it."),
        ("Of", "P_SINGLEVALUE", "IfcIdentifier", "In a rig: the Tag (bench ref) of the occurrence whose kit this unit is."),
    ]),
    "APK_Signal": ("IfcDistributionPort", [
        ("Codec", "P_LISTVALUE", "IfcIdentifier", "Audio/video coding the port's stream uses (contracts ifc/signal-formats.json, slot Codec), e.g. H.265, AAC."),
        ("Container", "P_LISTVALUE", "IfcIdentifier", "Stream/file wrapper (slot Container), e.g. MPEG-TS, MXF. Transports go in Pset_DistributionPortTypeCable.Protocols."),
        ("MediaFormat", "P_LISTVALUE", "IfcIdentifier", "Media file format (slot MediaFormat), e.g. PNG, PDF."),
        ("Logic", "P_LISTVALUE", "IfcIdentifier", "Dataflow node word (slot Logic). A port typed only by Logic is a CAD dataflow node, not an IFC port."),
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
        ("IdentityAliases", "P_LISTVALUE", "IfcIdentifier", "Earlier identity keys of the same device, oldest first (the mac: it was filed by before it read its serial:). The occurrence's GlobalId is the oldest one's, so it never changes on an upgrade."),
    ]),
    "APK_BenchInstance": ("IfcElement", [
        ("Part", "P_SINGLEVALUE", "IfcIdentifier", "The BIM part <maker>/<model> the bench instance is (its type's APK_Part.PartId)."),
        ("Kind", "P_SINGLEVALUE", "IfcLabel", "device | assumed | shelf: discovered, drawn from what the bench implies, or a spare owned but not on the bench (IfcGroup 'Shelf', not in the room)."),
        ("Make", "P_SINGLEVALUE", "IfcLabel", "The maker word the bench sheet used."),
        ("Model", "P_SINGLEVALUE", "IfcLabel", "The model word the bench sheet or a project's import row used (with Make, an unmatched device's ObjectType)."),
        ("Brand", "P_SINGLEVALUE", "IfcLabel", "The brand the bench sheet shows."),
        ("Icon", "P_SINGLEVALUE", "IfcLabel", "The glyph the bench sheet draws."),
        ("NoLive", "P_SINGLEVALUE", "IfcText", "Why the instance has no live state to join."),
        ("SameBoxAs", "P_SINGLEVALUE", "IfcIdentifier", "The ref of the instance that is the same physical box, drawn twice."),
        ("Declared", "P_SINGLEVALUE", "IfcLabel", "Who declared the instance, and when."),
    ]),
    # The seat on the bench sheet (simulation-bench-5): an IfcAnnotation in the 'Annotation' / Plan / GRAPH_VIEW
    # subcontext, placed at (x, y) mm, assigned to its occurrence by IfcRelAssignsToProduct. A schematic seat,
    # never the device's room position (the occurrence's own ObjectPlacement is kept for that).
    # A project's occurrence placed on a CAD drawing (ROAD-3690) is a seat too, one per drawing sheet: Drawing
    # names the drawing, Sheet its sheet; no ObjectPlacement (the drawing's own IFC holds where it is drawn).
    "APK_SheetSeat": ("IfcAnnotation", [
        ("Sheet", "P_SINGLEVALUE", "IfcLabel", "The sheet the seat is on ('Bench': the bench sheet; else the drawing sheet's name)."),
        ("Width", "P_SINGLEVALUE", "IfcLengthMeasure", "The seat's width on the sheet, mm (also its outline)."),
        ("Height", "P_SINGLEVALUE", "IfcLengthMeasure", "The seat's height on the sheet, mm (also its outline)."),
        ("Drawing", "P_SINGLEVALUE", "IfcLabel", "The CAD drawing the occurrence is placed on (a project's assignment); empty for the bench sheet."),
        ("Placement", "P_SINGLEVALUE", "IfcIdentifier", "The placement on that drawing, as the drawing names it."),
        ("AssignedAt", "P_SINGLEVALUE", "IfcDateTime", "When the occurrence was assigned to the drawing sheet."),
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
    # The CAD document as IFC (EDITORS.CAD.Like.audio src/io/ifc, IFC-CORE-DELTAS cad-3/4/5/10): what a
    # drawing session holds that IFC has no word for. Geometry itself is IFC (curves, placements in mm).
    "APK_CadSession": ("IfcProject", [
        ("Schema", "P_SINGLEVALUE", "IfcIdentifier", "cad.like.audio/session-ifc@1: the native session this model is a lossless twin of."),
        ("DocKey", "P_SINGLEVALUE", "IfcIdentifier", "The drawing's persistent key: every GlobalId is uuid5 of cad/<DocKey>/<role>."),
        ("Units", "P_SINGLEVALUE", "IfcLabel", "The drawing's display unit (mm, cm, m, in, ft). The file itself is always mm."),
        ("GridSize", "P_SINGLEVALUE", "IfcReal", "Grid spacing, in the display unit."),
        ("GridMode", "P_SINGLEVALUE", "IfcLabel", "lines | dots | off."),
        ("SnapToGrid", "P_SINGLEVALUE", "IfcBoolean", "Snap to grid on."),
        ("ShapeMode", "P_SINGLEVALUE", "IfcBoolean", "Shape (closed-outline) mode on."),
        ("ActiveLayer", "P_SINGLEVALUE", "IfcIdentifier", "The layer new drawing goes on."),
        ("FileName", "P_SINGLEVALUE", "IfcLabel", "The drawing's file name."),
        ("NextVertexId", "P_SINGLEVALUE", "IfcInteger", "Id counter of the welded vertex graph."),
        ("NextEdgeId", "P_SINGLEVALUE", "IfcInteger", "Id counter of the edges."),
        ("NextGroupId", "P_SINGLEVALUE", "IfcInteger", "Id counter of the drawing operations."),
        ("NextTextId", "P_SINGLEVALUE", "IfcInteger", "Id counter of the texts."),
        ("NextFillId", "P_SINGLEVALUE", "IfcInteger", "Id counter of the fills."),
        ("NextBlockInstanceId", "P_SINGLEVALUE", "IfcInteger", "Id counter of the symbol placements."),
        ("MirrorEnabled", "P_SINGLEVALUE", "IfcBoolean", "Virtual Mirror (symmetrical drawing) on."),
        ("MirrorX", "P_SINGLEVALUE", "IfcLengthMeasure", "The active mirror axis, x, mm."),
        ("MirrorSelected", "P_SINGLEVALUE", "IfcBoolean", "A mirror is selected."),
        ("Layers", "P_SINGLEVALUE", "IfcText", "The layer table as the session's JSON (DXF colour, linetype, lineweight, finish, IFC classification)."),
        ("Native", "P_SINGLEVALUE", "IfcText", "What IFC has no home for yet, as the session's JSON: vertex order, block symbols, the Flow schematic's wiring and groups (cad-6)."),
    ]),
    "APK_CadEdge": ("IfcAnnotation,IfcWall", [
        ("EdgeId", "P_SINGLEVALUE", "IfcInteger", "The CAD edge this curve is: shared vertex ids re-weld on import."),
        ("GroupId", "P_SINGLEVALUE", "IfcInteger", "The drawing operation that made it."),
        ("V1", "P_SINGLEVALUE", "IfcInteger", "Start vertex id (an arc runs counter-clockwise from V1 to V2)."),
        ("V2", "P_SINGLEVALUE", "IfcInteger", "End vertex id."),
        ("Layer", "P_SINGLEVALUE", "IfcIdentifier", "The CAD layer id."),
        ("Protected", "P_SINGLEVALUE", "IfcBoolean", "Locked and read-only."),
    ]),
    "APK_CadText": ("IfcAnnotation", [
        ("TextId", "P_SINGLEVALUE", "IfcInteger", "The CAD text id."),
        ("Layer", "P_SINGLEVALUE", "IfcIdentifier", "The CAD layer id."),
        ("Height", "P_SINGLEVALUE", "IfcLengthMeasure", "Text height, mm."),
        ("Rotation", "P_SINGLEVALUE", "IfcReal", "Degrees counter-clockwise."),
        ("Color", "P_SINGLEVALUE", "IfcLabel", "Its own colour, #rrggbb."),
        ("Align", "P_SINGLEVALUE", "IfcLabel", "left | center | right."),
        ("VAlign", "P_SINGLEVALUE", "IfcLabel", "top | middle | baseline | bottom."),
        ("Protected", "P_SINGLEVALUE", "IfcBoolean", "Locked and read-only."),
        ("HostKey", "P_SINGLEVALUE", "IfcIdentifier", "Drawn by a host softapp under this key."),
        ("HostHash", "P_SINGLEVALUE", "IfcIdentifier", "Which send of the host's it is."),
    ]),
    "APK_CadFill": ("IfcAnnotation", [
        ("FillId", "P_SINGLEVALUE", "IfcInteger", "The CAD fill id."),
        ("FillType", "P_SINGLEVALUE", "IfcLabel", "solid | hatch."),
        ("Layer", "P_SINGLEVALUE", "IfcIdentifier", "The CAD layer id."),
        ("PointCount", "P_SINGLEVALUE", "IfcInteger", "Boundary points before the closing repeat."),
        ("Color", "P_SINGLEVALUE", "IfcLabel", "Its own colour, #rrggbb."),
        ("Opacity", "P_SINGLEVALUE", "IfcReal", "0..1."),
        ("HatchPattern", "P_SINGLEVALUE", "IfcLabel", "SOLID | ANSI31 | ANSI37 | GRID."),
        ("PaletteId", "P_SINGLEVALUE", "IfcIdentifier", "The host palette material it was painted with."),
        ("Protected", "P_SINGLEVALUE", "IfcBoolean", "Locked and read-only."),
        ("HostKey", "P_SINGLEVALUE", "IfcIdentifier", "Drawn by a host softapp under this key."),
        ("HostHash", "P_SINGLEVALUE", "IfcIdentifier", "Which send of the host's it is."),
    ]),
    "APK_CadBlock": ("IfcAnnotation", [
        ("InstanceId", "P_SINGLEVALUE", "IfcInteger", "The CAD symbol placement id."),
        ("Uuid", "P_SINGLEVALUE", "IfcIdentifier", "Its persistent uuid (the GlobalId's key)."),
        ("BlockName", "P_SINGLEVALUE", "IfcLabel", "The symbol (DXF BLOCK) it places."),
        ("Scale", "P_SINGLEVALUE", "IfcReal", "Uniform scale, positive."),
        ("Rotation", "P_SINGLEVALUE", "IfcReal", "Degrees counter-clockwise."),
        ("Layer", "P_SINGLEVALUE", "IfcIdentifier", "The CAD layer id."),
        ("Protected", "P_SINGLEVALUE", "IfcBoolean", "Locked and read-only."),
        ("Attributes", "P_SINGLEVALUE", "IfcText", "Its attribute values, as JSON."),
        ("MirrorOf", "P_SINGLEVALUE", "IfcIdentifier", "Uuid of the placement it was reflected from."),
    ]),
    "APK_CadMirror": ("IfcAnnotation", [
        ("MirrorId", "P_SINGLEVALUE", "IfcIdentifier", "The Virtual Mirror's persistent id."),
        ("AxisX", "P_SINGLEVALUE", "IfcLengthMeasure", "x of the vertical reflection axis, mm."),
        ("Selected", "P_SINGLEVALUE", "IfcBoolean", "Selected (glowing) in the editor."),
        ("Name", "P_SINGLEVALUE", "IfcLabel", "Its name."),
        ("ReflectedFrom", "P_SINGLEVALUE", "IfcIdentifier", "The mirror that reflected this one into existence."),
        ("GlowColor", "P_SINGLEVALUE", "IfcLabel", "Its glow colour, #rrggbb."),
    ]),
    "APK_CadSpace": ("IfcSpace", [
        ("SpaceKey", "P_SINGLEVALUE", "IfcIdentifier", "Persistent key of the room (the GlobalId's key): the user's, or walls:<edge ids> for a room the walls enclose."),
        ("Name", "P_SINGLEVALUE", "IfcLabel", "The name the user gave it."),
        ("Kind", "P_SINGLEVALUE", "IfcLabel", "declared (the user said so) | walls (the walls enclose it)."),
        ("Layer", "P_SINGLEVALUE", "IfcIdentifier", "The CAD layer id."),
        ("Declared", "P_SINGLEVALUE", "IfcBoolean", "Kept in the session (true) or derived from the walls on every export (false)."),
        ("RoomType", "P_SINGLEVALUE", "IfcLabel", "What kind of room (also the IfcSpace ObjectType)."),
        ("Height", "P_SINGLEVALUE", "IfcPositiveLengthMeasure", "Floor to ceiling, mm."),
        ("Points", "P_SINGLEVALUE", "IfcText", "A declared room's outline in the drawing's own unit, as JSON (the FootPrint is mm)."),
    ]),
    "APK_Symmetry": ("IfcElement,IfcAnnotation", [
        ("AxisX", "P_SINGLEVALUE", "IfcLengthMeasure", "x of the mirror axis the pair is symmetric about, mm."),
        ("PartnerGlobalId", "P_SINGLEVALUE", "IfcIdentifier", "GlobalId of the other of the pair. IFC forbids a negative scale (ScaleGreaterZero), so a mirror image is a second placement."),
        ("ReflectedFrom", "P_SINGLEVALUE", "IfcIdentifier", "On the copy only: GlobalId of the one it was reflected from."),
    ]),
    "APK_Placement": ("IfcElement", [
        ("PlacementId", "P_SINGLEVALUE", "IfcInteger", "The CAD placement id."),
        ("Layer", "P_SINGLEVALUE", "IfcIdentifier", "The CAD layer id."),
        ("Rotation", "P_SINGLEVALUE", "IfcReal", "Degrees counter-clockwise (the placement's RefDirection, exactly)."),
        ("Scale", "P_SINGLEVALUE", "IfcReal", "Symbol scale on the sheet."),
        ("Refdes", "P_SINGLEVALUE", "IfcLabel", "Its name on the sheet (also Name and Tag)."),
        ("MountingHeight", "P_SINGLEVALUE", "IfcLengthMeasure", "Above the storey floor, mm (also the placement's z)."),
        ("Resource", "P_SINGLEVALUE", "IfcIdentifier", "Its fixed GPIB address as a VISA resource. Never an IP."),
        ("Mac", "P_SINGLEVALUE", "IfcIdentifier", "The MAC as the drawing spelled it, when not lower-case (APK_Identity.MacAddress is canonical)."),
        ("HostKey", "P_SINGLEVALUE", "IfcIdentifier", "Placed by a host softapp under this key."),
        ("HostHash", "P_SINGLEVALUE", "IfcIdentifier", "Which send of the host's it is."),
        ("HostRef", "P_SINGLEVALUE", "IfcIdentifier", "The host's own name for it."),
        ("PortLabels", "P_SINGLEVALUE", "IfcText", "Per-port caption overrides, as JSON."),
        ("Portals", "P_SINGLEVALUE", "IfcText", "What is on the far end of each port, as JSON."),
        ("MountedOnEdge", "P_SINGLEVALUE", "IfcInteger", "The CAD edge (an IfcWall) it hangs on (also IfcRelConnectsElements wall -> device)."),
        ("MirrorOf", "P_SINGLEVALUE", "IfcInteger", "The placement it is the mirror image of."),
        ("BimRef", "P_SINGLEVALUE", "IfcText", "The BIM reference it was placed from (apk.bim.library@1 ref: part, url, rev), as JSON."),
        ("Occurrence", "P_SINGLEVALUE", "IfcText", "The BIM project instance it stands for (project, instance, globalId, sheet), as JSON: dragged from the Blocks palette's Project tab, so removing it frees that instance."),
    ]),
    # The network plan (IFC-CORE-DELTAS network-discovery-3/4, bim/network.py): a VLAN and a subnet are
    # IfcDistributionSystem DATA (ObjectType VLAN / SUBNET), a planned media stream an IfcDistributionCircuit.
    # A nested SUBNET system is APK's convention; IFC has no IP vocabulary. Design values, never identity.
    "APK_Vlan": ("IfcDistributionSystem", [
        ("VlanId", "P_SINGLEVALUE", "IfcInteger", "IEEE 802.1Q VLAN id, 1..4094."),
        ("Dscp", "P_SINGLEVALUE", "IfcInteger", "The DSCP (0..63) the VLAN's AV profile marks its traffic with."),
        ("AvProfile", "P_SINGLEVALUE", "IfcLabel", "The switch AV profile the VLAN carries (Dante, AES67, ST 2110, control ...)."),
    ]),
    "APK_Subnet": ("IfcDistributionSystem", [
        ("Cidr", "P_SINGLEVALUE", "IfcLabel", "The planned prefix, CIDR notation (10.10.10.0/24). A plan, not an address of a device."),
        ("Gateway", "P_SINGLEVALUE", "IfcLabel", "The planned gateway address of the prefix."),
        ("DnsServers", "P_LISTVALUE", "IfcLabel", "The planned DNS servers of the prefix."),
        ("DhcpPoolStart", "P_SINGLEVALUE", "IfcLabel", "First address of the planned DHCP pool."),
        ("DhcpPoolEnd", "P_SINGLEVALUE", "IfcLabel", "Last address of the planned DHCP pool."),
    ]),
    "APK_MediaStream": ("IfcDistributionSystem", [
        ("MulticastGroup", "P_SINGLEVALUE", "IfcLabel", "The planned multicast destination group of the flow. Live routing stays AMWA IS-05."),
        ("UdpPort", "P_SINGLEVALUE", "IfcInteger", "The planned UDP destination port, 1..65535."),
        ("Format", "P_SINGLEVALUE", "IfcLabel", "The essence format (L24/48k, 1080p59.94 4:2:2 10-bit ...)."),
        ("Channels", "P_SINGLEVALUE", "IfcInteger", "Audio channels in the flow."),
        ("BandwidthMbps", "P_SINGLEVALUE", "IfcReal", "Planned bandwidth, Mbit/s."),
        ("Redundancy", "P_SINGLEVALUE", "IfcLabel", "Single flow, or SMPTE ST 2022-7 hitless pair."),
        ("Transport", "P_SINGLEVALUE", "IfcLabel", "ST2110-30, ST2110-20, AES67, Dante ... (also the circuit's ObjectType)."),
    ]),
    "APK_NetworkPort": ("IfcDistributionPort", [
        ("TaggedVlans", "P_LISTVALUE", "IfcInteger", "The VLAN ids this port carries 802.1Q-tagged (a trunk); it is in each by IfcRelAssignsToGroup."),
    ]),
    # A wall station / control surface (IFC-CORE-DELTAS instruments-7): an IfcUnitaryControlElement (CONTROLPANEL)
    # on the wall; its button/fader layout stays the SurfaceDesigner's JSON, carried here only by hash.
    "APK_SurfaceLayout": ("IfcUnitaryControlElement,IfcUnitaryControlElementType", [
        ("SurfaceId", "P_SINGLEVALUE", "IfcIdentifier", "The SurfaceDesigner surface id."),
        ("FormFactor", "P_SINGLEVALUE", "IfcLabel", "GANG_1 | GANG_2 | GANG_3 | TABLETOP_8 | RACK_1U."),
        ("LayoutHash", "P_SINGLEVALUE", "IfcIdentifier", "Content hash of the surface's elements[] (surfaceModel.js layoutHash): the native layout it presents."),
        ("DeviceId", "P_SINGLEVALUE", "IfcIdentifier", "The station's hardware identity (MAC or serial). Never an IP."),
        ("Columns", "P_SINGLEVALUE", "IfcInteger", "Layout grid columns."),
        ("Rows", "P_SINGLEVALUE", "IfcInteger", "Layout grid rows."),
        ("PlateColour", "P_SINGLEVALUE", "IfcLabel", "Face plate colour."),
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

# The power chain's sets live in their own module (apk_psets_power.py), the room's in apk_psets_acoustic.py,
# each loaded by path so this file runs under python -I as well as imported by the oracle.
def _module(name):
    import importlib.util, os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _power_sets():
    mod = _module("apk_psets_power")
    return mod.APK_POWER, mod.QTO_POWER


_p, _q = _power_sets()
APK.update(_p)
QTO.update(_q)

_editors = _module("apk_psets_editors")  # what the editors write and no other module declares (ROAD-3582 r3)
APK.update(_editors.APK_EDITORS)
for _name, (_applies, _props) in _editors.APK_EDITORS_EXTEND.items():  # sets the editors add to
    _was_applies, _was_props = APK[_name]
    _have = {row[0] for row in _was_props}
    APK[_name] = (",".join(dict.fromkeys(_was_applies.split(",") + _applies.split(","))),
                  _was_props + [row for row in _props if row[0] not in _have])

_plans = _module("apk_psets_plans")  # the CAD's walls and views, DrawingSheet, FloorPlan, BOM, Readiness
APK.update(_plans.APK_PLANS)
for _name, (_applies, _props) in _plans.APK_PLANS_EXTEND.items():
    _was_applies, _was_props = APK[_name]
    _have = {row[0] for row in _was_props}
    APK[_name] = (",".join(dict.fromkeys(_was_applies.split(",") + _applies.split(","))),
                  _was_props + [row for row in _props if row[0] not in _have])

_acoustic = _module("apk_psets_acoustic")
APK.update(_acoustic.APK_ACOUSTIC)
for _name, (_applies, _props) in _acoustic.APK_ACOUSTIC_EXTEND.items():  # sets the room adds to
    _was_applies, _was_props = APK[_name]
    _have = {row[0] for row in _was_props}
    APK[_name] = (",".join(dict.fromkeys(_was_applies.split(",") + _applies.split(","))),
                  _was_props + [row for row in _props if row[0] not in _have])
SECONDARY = dict(_acoustic.SECONDARY)  # (set, property) -> a P_TABLEVALUE's SecondaryMeasureType
SECONDARY.update(getattr(_editors, "SECONDARY", {}))  # the editors' tables (apk_psets_editors.py)
_control = _module("apk_psets_control")  # Crosspoint, DSPmockUp, TouchPanelBuilder (ROAD-3583)
APK.update(_control.APK_CONTROL)
SECONDARY.update(_control.SECONDARY)

_network = _module("apk_psets_network")  # WirelessBuddy, NetBox, TopologyManifest, Device (ROAD-3583)
APK.update(_network.APK_NETWORK)
for _name, (_applies, _props) in _network.APK_NETWORK_EXTEND.items():
    _was_applies, _was_props = APK[_name]
    _have = {row[0] for row in _was_props}
    APK[_name] = (",".join(dict.fromkeys(_was_applies.split(",") + _applies.split(","))),
                  _was_props + [row for row in _props if row[0] not in _have])

_schematic = _module("apk_psets_schematic")  # the CAD's Flow schematic (cad-6)
APK.update(_schematic.APK_SCHEMATIC)
for _name, (_applies, _props) in _schematic.APK_SCHEMATIC_EXTEND.items():
    _was_applies, _was_props = APK[_name]
    _have = {row[0] for row in _was_props}
    APK[_name] = (",".join(dict.fromkeys(_was_applies.split(",") + _applies.split(","))),
                  _was_props + [row for row in _props if row[0] not in _have])
PROPERTY_UNITS = dict(_acoustic.PROPERTY_UNITS)  # (set, property) -> the conversion-based unit on the property
CONVERSION_UNITS = dict(_acoustic.CONVERSION_UNITS)  # name -> (UnitType, dims, factor measure, factor, (prefix, SI name))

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
    conversion = {}
    for name, (utype, dims, measure, factor, (prefix, si)) in CONVERSION_UNITS.items():
        base = f.createIfcSIUnit(None, utype, prefix, si)
        conversion[name] = f.createIfcConversionBasedUnit(
            f.createIfcDimensionalExponents(*dims), utype, name,
            f.createIfcMeasureWithUnit(f.create_entity(measure, factor), base))
    for kind, table in (("PSET_TYPEDRIVENOVERRIDE", APK), ("QTO_TYPEDRIVENOVERRIDE", QTO)):
        for name, (applies, props) in table.items():
            t = A.run("pset_template.add_pset_template", f, name=name)
            t.ApplicableEntity = applies; t.TemplateType = kind; t.GlobalId = _gid(name)
            t.Description = "APK.audio: properties ISO 16739-1:2024 has no name for."
            for pn, tt, measure, desc in props:
                p = A.run("pset_template.add_prop_template", f, pset_template=t, name=pn, description=desc,
                          template_type=tt, primary_measure_type=measure)
                p.GlobalId = _gid(name, pn)
                if (name, pn) in SECONDARY:
                    p.SecondaryMeasureType = SECONDARY[(name, pn)]
                if (name, pn) in PROPERTY_UNITS:
                    p.PrimaryUnit = conversion[PROPERTY_UNITS[(name, pn)]]
            f.create_entity("IfcRelDeclares", GlobalId=_gid(name, "declared"), RelatingContext=lib, RelatedDefinitions=[t])
    f.write(path)
    log = V.json_logger(); V.validate(f, log, express_rules=True)
    return len(log.statements)

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "apk-psets.ifc"
    print(out, "validation errors:", build(out))
