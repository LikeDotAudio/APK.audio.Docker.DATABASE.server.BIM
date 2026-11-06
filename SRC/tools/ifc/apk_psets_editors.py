# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""APK's property sets for the editors' own models saved as IFC (ROAD-3583: every page that saves a model
writes its .ifc twin through APKSoftapp.saveModel), merged into apk_psets.APK. Same row shape as
apk_psets.APK: (name, TemplateType, measure, description).

  EDITORS.PanelBuddy / EDITORS.PatchPanel  js/panelIfc.js: a patch panel is an IfcDistributionBoard
      DISTRIBUTIONFRAME (a wall plate an IfcOutlet AUDIOVISUALOUTLET), its jacks IfcDistributionPort,
      each endpoint an IfcRelConnectsPorts. APK_Panel holds the editor's layout words; a jack's normalling
      is added to APK_Terminal.
  EDITORS.Speaker.Like.audio  js/model/speakerIfc.js: the box is one IfcAudioVisualApplianceType SPEAKER
      shaped like a BIM loudspeaker part (Pset_ManufacturerTypeInformation, Pset_AudioVisualApplianceTypeSpeaker,
      APK_LoudspeakerType, the Body box); APK_SpeakerBuild is how it was built on the baffle. A driver is
      not an appliance of its own, so its figures are tables keyed by the driver's id (only what a driver
      states is written: a reflex port has no sensitivity).
  EDITORS.SnpWrangler  js/snpIfc.js: one SNP unit is an IfcCommunicationsAppliance NETWORKAPPLIANCE with two
      media ports (red / blue); each ST 2110 sender leg is an IfcDistributionCircuit with APK_MediaStream (the
      network plan's set), aggregated under its ST 2022-7 network. APK_SnpUnit is the unit's binding and
      personalities, APK_SnpStream ties a leg back to the editor's stream row.
  EDITORS.KiCad / DATATYPE.KiCad  js/netlistIfc.js: a KiCad netlist. Each component is an occurrence typed by
      its BIM part when it names one, else an IfcElectricAppliance USERDEFINED (ObjectType = the KiCad symbol);
      each pin an IfcDistributionPort nested on it; each net an IfcDistributionCircuit with its pins' ports
      assigned (IfcRelAssignsToGroup), aggregated in one IfcDistributionSystem 'Netlist'. APK_KiCadComponent
      holds the KiCad words IFC has none for, APK_KiCadPin the pin's electrical type, APK_KiCadNet the net code.
  EDITORS.AdapterBuddy  js/adapterIfc.js: one adapter is a TYPE (a part, not a placed unit): a passive one an
      IfcCableFittingType TRANSITION, a powered media converter an IfcCommunicationsApplianceType
      TRANSITIONCOMPONENT (contracts ifc/mapping.json's two rules); its two ends IfcDistributionPort nested on
      it, connectors by the closed vocabulary. APK_Adapter holds the editor's words and its pin map's status /
      signal columns (the From / To pins are each end's APK_Terminal.Pinout).
  EDITORS.PortBuddy  js/portIfc.js: one port is an IfcDistributionPort nested on an IfcDistributionElementType
      'Port terminal'; connector by the closed vocabulary, level and impedance as APK_Terminal measures when the
      text reads as one. APK_PortTerminal keeps the editor's own words as typed and the pin table's columns.
  EDITORS.PortalBuddy  js/portalIfc.js: a portal is a drawing device: each end an IfcAnnotation SYMBOL on its
      sheet (APK_SheetSeat.Sheet), its bundled channels IfcDistributionPort (SystemType SIGNAL, no jack
      claimed) joined end to end by IfcRelConnectsPorts once paired. APK_Portal holds the portal's words.
  DATATYPE.CableLabels  js/cableIfc.js: the cables the labels are for (a label sheet is a view, not the model):
      each run an IfcCableSegment (Name = Tag = the cable number) typed by its cable type, two end ports joined
      to the device ports by IfcRelConnectsPorts. APK_CableLabel holds what a label prints that IFC has no
      word for (the rooms each end is in, as text), the run id and the bus identity a run was started from.
  TIME.gantt  js/file/projectIfc.js: the project as an IfcWorkSchedule of IfcTask (IfcTaskTime, IfcRelNests,
      IfcRelSequence); places IfcSpace, tools IfcDistributionElement, crew IfcLaborResource, assigned to the
      tasks that use them (IfcRelAssignsToProcess). APK_GanttProject / APK_GanttTask / APK_GanttItem hold the
      project file's own words so Open Model gives the same file back.
  EDITORS.BlockBuddy  js/blockIfc.js: one schematic block is one occurrence (the entity its kind is: an AV or
      communications appliance, a flow instrument, else an IfcDistributionElement) typed by its BIM part
      (GlobalId part/<id>) or its own type; each pin an IfcDistributionPort nested on it. APK_Block holds the
      editor's words and the symbol's size; a pin's side and colour on the symbol are added to APK_Terminal.
  EDITORS.GroupBuddy  js/groupIfc.js: nested boundaries. Campus / Building / Room are IfcSite / IfcBuilding
      (with one storey) / IfcSpace where IFC's spatial order allows it, Rack / Bay an IfcElementAssembly,
      the rest an IfcGroup; nesting is IfcRelAggregates / ContainedInSpatialStructure / AssignsToGroup /
      AssignsToProduct. APK_Group is each group's row in the editor, APK_GroupContainment the block's own.
  EDITORS.ComputerBuddy  js/computerIfc.js: a computer is an IfcCommunicationsAppliance COMPUTER typed by an
      IfcCommunicationsApplianceType COMPUTER; each NIC an IfcDistributionPort DATA. APK_Computer holds the
      build as the editor words it (IFC has no CPU / RAM / OS words); a NIC's addressing is added to
      APK_NetworkPort (configured or reported values, never identity).
"""
L, ID, R = "IfcLabel", "IfcIdentifier", "IfcReal"
LEN, POS, FREQ = "IfcLengthMeasure", "IfcPositiveLengthMeasure", "IfcFrequencyMeasure"
S, LIST, TABLE = "P_SINGLEVALUE", "P_LISTVALUE", "P_TABLEVALUE"

APK_EDITORS = {
    "APK_Panel": ("IfcDistributionBoard,IfcOutlet", [
        ("FormFactor", S, L, "rack | wallplate: the panel the editor draws (a rack panel is a DISTRIBUTIONFRAME, a wall plate an outlet)."),
        ("Layout", S, L, "paired | linear: a patchbay's ports are pairs, port n over port n + PortsPerRow; else one list."),
        ("PortsPerRow", S, "IfcInteger", "Jacks in one row (a paired panel's pair count)."),
        ("HardwareType", S, L, "The editor's hardware word for the panel (the BIM part, when one was picked, is the type)."),
    ]),
    "APK_SpeakerBuild": ("IfcAudioVisualApplianceType", [
        ("Kind", S, L, "monitor | main | sub ...: the class of box the editor built."),
        ("TemplateId", S, ID, "The editor's id for the box (the template it started from)."),
        ("WallThickness", S, POS, "Cabinet wall thickness, mm (the internal volume is the outer box less two walls each way)."),
        ("BaffleColour", S, L, "The baffle colour it is drawn in, #rrggbb."),
        ("DriverIds", LIST, ID, "The drivers and vents on the baffle, in order; the Driver* lists and tables below are keyed by these."),
        ("DriverRoles", LIST, L, "woofer | mid | tweeter | horn | coax | port, one per DriverIds entry."),
        ("DriverNames", LIST, L, "Each driver's name, one per DriverIds entry."),
        ("DriverX", LIST, LEN, "Each driver's centre on the baffle from the centre line, mm, one per DriverIds entry."),
        ("DriverY", LIST, LEN, "Each driver's centre on the baffle above the cabinet's base, mm, one per DriverIds entry."),
        ("DriverDiameter", TABLE, ID, "Driver id -> its diameter, mm."),
        ("DriverMouthWidth", TABLE, ID, "Driver id -> a horn's mouth width, mm."),
        ("DriverMouthHeight", TABLE, ID, "Driver id -> a horn's mouth height, mm."),
        ("DriverFrequencyLow", TABLE, ID, "Driver id -> its low corner, Hz."),
        ("DriverFrequencyHigh", TABLE, ID, "Driver id -> its high corner, Hz."),
        ("DriverSensitivity", TABLE, ID, "Driver id -> its sensitivity, dB SPL at 1 m for 1 W."),
        ("DriverPowerHandling", TABLE, ID, "Driver id -> its power handling, W."),
        ("DriverImpedance", TABLE, ID, "Driver id -> its nominal impedance, ohm."),
        ("CrossoverFrequencies", LIST, FREQ, "The crossover points, low to high, Hz (APK_LoudspeakerType.CrossoverFrequency is the first)."),
        ("CrossoverSlopes", LIST, R, "Each crossover's slope, dB per octave, one per CrossoverFrequencies entry."),
        ("CrossoverTypes", LIST, L, "Each crossover's alignment (Linkwitz-Riley, Butterworth ...), one per CrossoverFrequencies entry."),
    ]),
    "APK_SnpUnit": ("IfcCommunicationsAppliance", [
        ("DeviceId", S, ID, "The discovered unit the block is bound to: its MAC or serial as the bus gave it. Never an IP."),
        ("ManagementIp", S, L, "The planned management address of the unit: a design value, never its identity."),
        ("Personalities", LIST, L, "The SNP personalities (application images) the unit runs, in slot order."),
    ]),
    "APK_SnpStream": ("IfcDistributionCircuit", [
        ("StreamId", S, ID, "The editor's stream row id; both legs of one ST 2022-7 pair share it."),
        ("Leg", S, L, "primary (red) | secondary (blue): which ST 2022-7 path this leg is."),
        ("Enabled", S, "IfcBoolean", "The sender is enabled on the unit."),
        ("SignalType", S, L, "VIDEO | AUDIO | ANC as the editor stores it (ObjectType is the ST 2110 essence)."),
    ]),
    "APK_KiCadNetlist": ("IfcProject", [
        ("Schema", S, ID, "The native block schema the netlist was saved from (apk.kicad/1)."),
        ("NetlistId", S, ID, "The block's own id (the uuid5 key of every GlobalId in the file)."),
        ("BlockType", S, L, "kicad (EDITORS.KiCad) | kicad_netlist (DATATYPE.KiCad): the block the page saves."),
    ]),
    "APK_KiCadComponent": ("IfcElement", [
        ("Value", S, L, "The component's KiCad value (10k, OPA1612 ...)."),
        ("Footprint", S, L, "The KiCad footprint, <library>:<footprint>."),
        ("Library", S, L, "The KiCad symbol library (libsource lib)."),
        ("Symbol", S, L, "The KiCad symbol in that library (libsource part)."),
        ("BimPart", S, ID, "The BIM part id <maker>/<model> the component names (its type, when the part's .ifc was read)."),
        ("Listed", S, "IfcBoolean", "false: the component is named only by a net node, not in the netlist's component list."),
    ]),
    "APK_KiCadPin": ("IfcDistributionPort", [
        ("ElectricalType", S, L, "The KiCad pin electrical type (input, output, passive, power_in ...); FlowDirection is derived from it."),
    ]),
    "APK_KiCadNet": ("IfcDistributionCircuit", [
        ("Code", S, "IfcInteger", "The KiCad net code (net (code N))."),
    ]),
    "APK_Adapter": ("IfcCableFittingType,IfcCommunicationsApplianceType", [
        ("Category", S, L, "The editor's category: Media Converter | Audio Balun | Barrel Turnaround | Gender Changer | Pin Translation | Attenuator / Pad."),
        ("Architecture", S, L, "active | passive: powered (re-clocking, a TRANSITIONCOMPONENT) or not (a cable fitting TRANSITION)."),
        ("Attenuation", S, R, "The pad the adapter puts in the signal path, dB (0: none)."),
        ("PinStatus", LIST, L, "The pin map's translation status per row (Mapped, Inverted, Resistor-Drop, Ignored, Ground); row i joins end A's APK_Terminal.Pinout[i] to end B's."),
        ("PinSignal", LIST, L, "The pin map's signal type per row, one per PinStatus entry."),
    ]),
    "APK_PortTerminal": ("IfcDistributionPort", [
        ("SignalFormat", S, L, "The signal format as the editor names it (SystemType is its ISO word)."),
        ("Level", S, L, "The level as typed (+4 dBu); APK_Terminal.NominalLevel carries it as a number with its unit when it reads as one."),
        ("Impedance", S, L, "The impedance as typed (2.4 kOhm (Bridging)); APK_Terminal.InputImpedance / SourceImpedance carry it in ohm when it reads as one."),
        ("PhantomPower", S, "IfcBoolean", "48 V phantom power on the port."),
        ("PoEClass", S, L, "The Power over Ethernet class the port supplies or draws (None, Class 4 ...)."),
        ("OpticalWavelength", S, L, "An optical port's wavelength as typed (1310 nm, N/A)."),
        ("PinIds", LIST, ID, "The pin table's pin / terminal number per row, beside APK_Terminal.Pinout (each pin's function)."),
        ("PinColours", LIST, L, "The pin table's conductor colour per row, one per PinIds entry."),
    ]),
    "APK_Portal": ("IfcAnnotation", [
        ("Role", S, L, "source | target: which end of the portal this symbol is."),
        ("Zone", S, L, "The drawing zone of the sheet the symbol sits in (C-4)."),
        ("Shape", S, L, "Chevron Arrow | Hexagon | Flag: the symbol drawn (on the source end)."),
        ("Direction", S, L, "Source | Destination | Bidirectional: which way the signal runs through the source end."),
        ("Signal", S, L, "The signal the portal carries, as the editor names it (on the source end)."),
    ]),
    "APK_CableLabel": ("IfcCableSegment", [
        ("RunId", S, ID, "The run's id in the label wizard (the cable number is the segment's Name and Tag)."),
        ("SourceRoom", S, L, "The room code the source end is in, as printed on the label ({sourceRoom})."),
        ("DestinationRoom", S, L, "The room code the destination end is in ({destinationRoom})."),
        ("SourceRoomPath", LIST, L, "The source room's full path, outermost first ({sourceRoomPath}: Building > Floor > Room)."),
        ("DestinationRoomPath", LIST, L, "The destination room's full path, outermost first ({destinationRoomPath})."),
        ("SourceDeviceId", S, ID, "The discovered device a run was started from: its MAC, serial or agent id as the bus gave it. Never an IP."),
        ("Extra", S, "IfcText", "The run's other columns (a CSV's own headers) as JSON, so the twin reads back to the same runs."),
    ]),
    "APK_GanttProject": ("IfcWorkSchedule", [
        ("FormatVersion", S, "IfcInteger", "The GANTT project file's formatVersion (project.schema.json)."),
        ("BaseDate", S, L, "The project's baseDate as written (the waterfall's first start; CreationDate is it as IfcDateTime)."),
        ("Narrative", S, ID, "The TIME.Narratives id the project names (never a path)."),
        ("Extra", S, "IfcText", "The project file's other top-level keys (generated stamps ...) as JSON."),
    ]),
    "APK_GanttTask": ("IfcTask", [
        ("List", S, L, "sessions | milestones: the project list the task is from (none: the roots)."),
        ("LocalId", S, ID, "The task's own id as written (RootID / ParentID / CHILDID / siblingID); Identification is the full WBS id."),
        ("IdKey", S, L, "Which key held LocalId (RootID, ParentID, CHILDID, siblingID or id)."),
        ("ChildKey", S, L, "Which key holds its children (parents, children or siblings); the children are its IfcRelNests."),
        ("Kind", S, L, "The task's type word (summary, event, session, milestone ...); PredefinedType is IFC's for it."),
        ("Colour", S, L, "The bar colour, #rrggbb."),
        ("Progress", S, R, "Progress as written, percent (IfcTaskTime.Completion is the ratio, and is absent at 0)."),
        ("Start", S, L, "The explicit start as written (ScheduleStart is the laid-out start, every task has one)."),
        ("Duration", S, R, "The duration as written, days (ScheduleDuration is the laid-out one: a summary spans its children)."),
        ("DependsOn", S, ID, "The WBS id of the task this one depends on, as written (the IfcRelSequence says the same)."),
        ("Extra", S, "IfcText", "The task's other keys (a session's repeat with its skip dates, a cue's ms ...) as JSON."),
    ]),
    "APK_GanttItem": ("IfcSpace,IfcElement,IfcConstructionResource", [
        ("Colour", S, L, "A crew member's colour, #rrggbb."),
        ("Quantity", S, "IfcCountMeasure", "How many of the tool the project has (qty)."),
        ("Extra", S, "IfcText", "The place's / tool's / crew member's other keys as JSON."),
    ]),
    "APK_Block": ("IfcDistributionElement", [
        ("Kind", S, L, "The editor's device kind word (Audio DSP, Stage Box ...); the entity and PredefinedType are IFC's for it."),
        ("Mount", S, L, "The rack / mount text as the editor holds it (1U Rackmount); APK_AVDevice.RackUnits is its number."),
        ("SymbolWidth", S, R, "The block symbol's width on the schematic sheet, in the sheet's drawing units (not a length of the device)."),
        ("SymbolHeight", S, R, "The block symbol's height on the schematic sheet, in the sheet's drawing units (not a length of the device)."),
        ("Source", S, L, "custom | library | discovered: where the block came from."),
        ("ThingId", S, ID, "A discovered device's bus thing id (MAC, else serial, else agent). Never an IP."),
        ("BimRef", S, "IfcText", "The BIM reference it was picked with (apk.bim.library@1 ref: part, url, rev), as JSON."),
    ]),
    "APK_Group": ("IfcSite,IfcBuilding,IfcSpace,IfcElementAssembly,IfcGroup", [
        ("GroupId", S, "IfcInteger", "The group's id in the containment block."),
        ("ParentId", S, "IfcInteger", "The id of the group it sits in (none: a root). The IFC relationships say the same."),
        ("Classification", S, L, "The editor's word for it (Campus, Building, Room, Zone, Rack, Bay, Sub-System, Boundary ...)."),
        ("Colour", S, L, "The tint it is drawn in, #rrggbb."),
        ("LineStyle", S, L, "solid | dashed | dotted: its outline on the containment diagram."),
        ("Padding", S, "IfcInteger", "Inset of its children on the containment diagram, in the diagram's units (not a length)."),
    ]),
    "APK_GroupContainment": ("IfcProject", [
        ("BlockId", S, ID, "The containment block's id (the uuid5 key of every GlobalId in the file)."),
        ("NextId", S, "IfcInteger", "The id the editor gives the next group."),
    ]),
    "APK_Computer": ("IfcCommunicationsAppliance", [
        ("FormFactor", S, L, "Chassis as the editor words it (1U Rackmount, Laptop, Single-Board Computer ...); the type is named for it."),
        ("OperatingSystem", S, L, "The operating system it runs."),
        ("Processor", S, L, "The CPU, as worded (AMD EPYC 7302P 16-Core)."),
        ("Memory", S, L, "The RAM, as worded (64 GB ECC DDR4)."),
        ("Graphics", S, L, "The GPU, as worded (None (Headless))."),
        ("Storage", S, L, "The storage, as worded (2x 1TB NVMe RAID-1); Pset_CommunicationsApplianceTypeComputer.StorageCapacity is bytes and is not guessed from it."),
        ("Services", LIST, L, "The services it runs (dante-daemon, nmos-node, ptp4l ...)."),
        ("Source", S, L, "Who said so: 'network' for a machine taken live from the bus, else none (drawn by hand)."),
    ]),
}

# Sets declared elsewhere that an editor adds to: their applicability and properties are ADDED to.
APK_EDITORS_EXTEND = {
    "APK_Terminal": ("IfcDistributionPort", [
        ("Normalling", S, L, "A patch-bay jack: half | full | none | parallel ..., how it is normalled to its pair's other jack."),
        ("SymbolSide", S, L, "left | right | top | bottom: the side of the block symbol the pin is drawn on (EDITORS.BlockBuddy)."),
        ("SymbolColour", S, L, "The colour the pin is drawn in on the block symbol, #rrggbb."),
    ]),
    "APK_NetworkPort": ("IfcDistributionPort", [
        ("IpAddress", S, L, "The interface's address as configured or reported (EDITORS.ComputerBuddy): addressing, never identity."),
        ("SubnetMask", S, L, "Its subnet mask (255.255.255.0) or prefix."),
        ("MacAddress", S, ID, "The interface's MAC, as given."),
        ("LinkSpeed", S, L, "Its link speed as worded (1 Gbps, 10 Gbps)."),
        ("Role", S, L, "What the interface is for (Management, Dante Primary ...)."),
        ("Vlan", S, L, "The access VLAN it sits in, as the editor holds it (TaggedVlans is the trunk list)."),
    ]),
}

# P_TABLEVALUE: the measure of the DEFINED values (IfcSimplePropertyTemplate.SecondaryMeasureType); the
# row's measure is the defining one (the driver's id).
SECONDARY = {
    ("APK_SpeakerBuild", "DriverDiameter"): POS,
    ("APK_SpeakerBuild", "DriverMouthWidth"): POS,
    ("APK_SpeakerBuild", "DriverMouthHeight"): POS,
    ("APK_SpeakerBuild", "DriverFrequencyLow"): FREQ,
    ("APK_SpeakerBuild", "DriverFrequencyHigh"): FREQ,
    ("APK_SpeakerBuild", "DriverSensitivity"): "IfcSoundPressureLevelMeasure",
    ("APK_SpeakerBuild", "DriverPowerHandling"): "IfcPowerMeasure",
    ("APK_SpeakerBuild", "DriverImpedance"): "IfcElectricResistanceMeasure",
}

# ROAD-3598 (every table offers IFC beside CSV; every DXF beside an .ifc): what the Data Logger's snapshot
# table (TIME.DataLogger js/model.js snapshotIfc: each row an IfcPerformanceHistory) and the SPICE deck
# (EDITOR.simulator.SPICE ifc_io.py: each card an IfcElectricAppliance USERDEFINED) write.
APK_EDITORS.update({
    "APK_CaptureValue": ("IfcPerformanceHistory", [
        ("Device", S, ID, "The device the capture recorder read: its bus deviceId (serial- or MAC-based, never an IP)."),
        ("Leaf", S, ID, "The value's leaf under the device (MEAS/VOLT, CONF/RANGE ...)."),
        ("Reads", S, "IfcText", "The value as the device answered it, verbatim (a number, a word, OVLD)."),
        ("Unit", S, L, "The unit the device states for the value (V, Hz, dBu ...); absent when it states none."),
        ("Kind", S, L, "reading | setting: a measured value, or a setting of the unit."),
        ("CapturedAt", S, "IfcDateTime", "When the snapshot (the timeline tick) was taken, ISO 8601."),
    ]),
    "APK_SpiceCard": ("IfcElement", [
        ("Card", S, "IfcText", "The component's SPICE card as the deck writes it (R1 in out 10k)."),
        ("Letter", S, ID, "The SPICE element letter (R, C, L, D, V, I, S, T ...); ObjectType is its kind word."),
        ("Value", S, L, "The card's value field (10k, DC 5, PULSE(0 5 1u ...))."),
    ]),
})
