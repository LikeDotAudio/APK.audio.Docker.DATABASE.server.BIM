# BIM and IFC in APK.audio — what they are here, and where electrical naming falls short

Audit, 2026-11-06, against `SRC/bim/part.py`, `SRC/bim/ifc.py` and the 18,678 parts in `SRC/library/`.

← [Audits](INDEX.md)

> **Target schema: ISO 16739-1:2024 — *Industry Foundation Classes (IFC) for data sharing in the
> construction and facility management industries — Part 1: Data schema* = IFC4.3, schema id
> `IFC4X3_ADD2`** (owner, 2026-11-06). The body below was first checked against IFC4 ADD2 TC1
> (ISO 16739-1:2018). Where the 2024 schema differs, the table below wins. All of it was checked with
> IfcOpenShell's `IFC4X3_ADD2` schema and Pset templates.
>
> | Item | IFC4 (2018) | **IFC4X3_ADD2 (2024)** |
> |---|---|---|
> | `Pset_ElectricalDeviceCommon` | occurrences only, no power | applies to **types too**, and adds **`NominalPowerConsumption`, `Power`, `HeatDissipation`, `NumberOfPowerSupplyPorts`, `EarthingStyle`**. Device watts and heat now have ISO names, so the "no power property" and "heat has no word" notes below are void |
> | `Pset_DistributionPortTypeCable` | `ConnectionType` | renamed **`ElectricalConnectionType`**, adds `HasConnector`, `IsWelded` |
> | `Pset_DistributionPortCommon` | `ColorCode` | **`ColourCode`** (+ `PortNumber`) |
> | `Pset_ManufacturerTypeInformation` | IfcElement | applies to **IfcElementType** too (the part = type), adds `OperationalDocument`, `SafetyDocument`, `PerformanceCertificate` |
> | `Pset_ManufacturerOccurrence` | | adds `ManufacturingDate` |
> | `Qto_AudioVisualApplianceBaseQuantities` · `GrossWeight` | occurrence | type too |
> | `IfcAudioVisualApplianceTypeEnum` | | adds `RECORDINGEQUIPMENT`, `COMMUNICATIONTERMINAL` |
> | `IfcCommunicationsApplianceTypeEnum` | | adds `IPNETWORKEQUIPMENT`, `TRANSITIONCOMPONENT`, `OPTICALNETWORKUNIT`, … |
> | `IfcDistributionPortTypeEnum` | CABLE … | adds **`WIRELESS`** (RF links, Wi-Fi, wireless mics) |
> | `IfcDiscreteAccessoryTypeEnum` | BRACKET … | adds **`SOUNDABSORPTION`**, `CABLEARRANGER`, `LOCK` |
> | `IfcDistributionSystemEnum` | | adds `MONITORINGSYSTEM`, `FIXEDTRANSMISSIONNETWORK`, `MOBILENETWORK` |
> | `IfcFlowDirectionEnum`, `IfcDistributionPort`, `IfcElementAssembly`, `IfcRelConnectsPorts` attributes | | unchanged |
>
> `ifc.py` writes `FILE_SCHEMA(('IFC4'))` today. The target is `FILE_SCHEMA(('IFC4X3_ADD2'))`.

## What BIM means in this project

**BIM (Building Information Modeling)** usually means a 3D building model whose objects carry data. Here
the word is narrower and more central: **the BIM part is the root data type** (owner, 2026-11-05). A
part (`apk.bim.part/1`, one file per model at `library/<maker>/<model>.bim.json`) is what a device *is*:
identity, physical size in mm, power, ports/terminals, media, and since ROAD-3565 its touch panel,
protocols and roles. Everything else interprets parts: the CAD, Library Equipment, the Simulation bench,
the BOM, the picker (:8160), the instance registry (`/api/bim/instances`) and the bench graph
(`/api/bim/bench`).

So "BIM" here means *a device library plus the bench's instances and connections*. It is not a building
model. The building-side tools (CAD, Acoustic) place these parts in a space.

## What IFC is, and its role here

**IFC (Industry Foundation Classes)** is the open, vendor-neutral schema for BIM data. buildingSMART
International maintains it, and it is published as **ISO 16739-1** (IFC4 ADD2 TC1 = ISO 16739-1:2018; IFC4.3 =
ISO 16739-1:2024). Because the class names, attributes, relationships and standard property sets
(`Pset_*`) are fixed by ISO, an `IfcDistributionPort` or a `Pset_ManufacturerTypeInformation` means the
same thing to every parser. That is also why clients write "ISO 16739 compliance" into their contracts.

In APK.audio, **IFC is a view, not storage**. `GET /api/bim/parts/<maker>/<model>.ifc` builds an IFC4
file on request (`ifc.py`, ReferenceView, deterministic GlobalIds) and never commits one. The part JSON
stays the source of truth. IFC is how a part leaves the project for Revit, BlenderBIM/Bonsai, Solibri,
an owner's FM system or NetBox-adjacent tooling.

What the export writes today:

| Part field | IFC4 output | Standard? |
|---|---|---|
| `category` | element entity: `IfcAudioVisualAppliance`, `IfcCommunicationsAppliance`, `IfcFlowInstrument`, `IfcElectricAppliance`, else `IfcBuildingElementProxy` | ✅ ISO names |
| manufacturer / model / name / part_number | `Pset_ManufacturerTypeInformation` (Manufacturer, ModelReference, ModelLabel, ArticleNumber) | ✅ standard Pset |
| physical w/h/d | extruded bounding box, mm | ✅ |
| each port | `IfcDistributionPort` (FlowDirection SOURCE/SINK, PredefinedType CABLE, SystemType ELECTRICAL/DATA/CONTROL/AUDIOVISUAL/COMMUNICATION/SIGNAL), nested by `IfcRelNests` | ✅ |
| everything else (RU, mm, kg, W, BTU/hr, stage, class) | `Pset_APK_Part`, all as `IfcLabel` | ❌ project-private |
| connector, domain, side, count, face | `Pset_APK_Terminal`, all as `IfcLabel` | ❌ project-private |

## Findings: electrical properties need standard names

You were right that the electrical properties need names. Today they have only private ones, or none.

1. **Voltage and current are dropped.** `part.power` carries `voltage_v` (76 parts) and `current_a` (51),
   but `ifc.py` exports only `PowerW` and `ThermalBtuHr`. The two most important electrical ratings never
   reach the IFC file.
2. **Every value is a string.** `label()` writes `IFCLABEL('120')`, so a receiving tool cannot add up a
   rack's load or compare a rating. IFC has typed measures for this (`IfcElectricVoltageMeasure`,
   `IfcElectricCurrentMeasure`, `IfcPowerMeasure`, `IfcMassMeasure`, `IfcLengthMeasure`). The
   `IfcUnitAssignment` also declares only length (mm). Volt, ampere, watt and kilogram must be declared too.
3. **The standard Psets exist and go unused.** The electrical ratings should go out under
   `Pset_ElectricalDeviceCommon` (RatedVoltage, RatedCurrent, NominalFrequencyRange, NumberOfPoles,
   HasProtectiveEarth, IP_Code, InsulationStandardClass). The power ports should go out under the port Pset
   for cables, `Pset_DistributionPortTypeCable` (ConnectionType, ConnectionGender, ConductorFunction,
   Voltage, Current, Power, Protocols). The private `Pset_APK_*` sets should keep only what IFC has no word
   for: stage, ApkId, rack units, face, count. Verified against IfcOpenShell's IFC4 Pset templates on
   2026-11-06. `Pset_ElectricalDeviceCommon` applies to every `IfcDistributionElement`, so it covers all of our entities.
4. **The connector vocabulary is open, so ConnectionType can't be filled.** 1,787 power-domain ports
   use spellings like `IEC C14`, `AC inlet`, `AC power inlet`, `NEMA 5-15P`, `powerCON`, and 545 have no
   connector at all. A closed connector list in `contracts` (IEC 60320 Cxx, NEMA x-yyP/R, powerCON,
   terminal block, binding post, …), with gender and conductor function, would map one-to-one onto
   `Pset_DistributionPortTypeCable`. Importers would then normalise to it, as they already do for
   `CATEGORIES`.
5. **The per-part entity override is ignored.** 179 parts carry `ext.ifc {entity, predefined_type}`, but
   `ifc.py` picks the entity from `category` only and never reads it. Either honour the override or delete it.
6. **Bench connections never become IFC.** `/api/bim/bench` holds instances and terminal-to-terminal
   connections, which is exactly IFC's `IfcRelConnectsPorts`. A bench (or rig) export of a whole rig as one IFC
   file, with each patch as `IfcRelConnectsPorts` and the circuits grouped under `IfcDistributionSystem`
   (ELECTRICAL / AUDIOVISUAL / DATA), would let any IFC viewer trace a signal or power path. No
   proprietary logic would be needed.

## Proposal: the part's electrical fields take their ISO 16739 names

Exporting under standard names (findings 1–3) isn't enough. The part should *store* its electrical data
under the ISO 16739 property names, so no translation layer is needed and nobody invents a private word.
Units stay SI per the CAD rule: the value is a bare number, and the unit belongs to the IFC measure type.

| Today (`apk.bim.part/1`) | ISO 16739 name (Pset · property) | IFC measure |
|---|---|---|
| `power.voltage_v` | `Pset_ElectricalDeviceCommon` · `RatedVoltage` | IfcElectricVoltageMeasure |
| `power.current_a` | `Pset_ElectricalDeviceCommon` · `RatedCurrent` | IfcElectricCurrentMeasure |
| `power.watts` | `Pset_DistributionPortTypeCable` · `Power` **on the supply port** ‡ | IfcPowerMeasure |
| (absent) power factor | `Pset_ElectricalDeviceCommon` · `PowerFactor` | IfcNormalisedRatioMeasure |
| (absent) mains Hz | `Pset_ElectricalDeviceCommon` · `NominalFrequencyRange` | IfcFrequencyMeasure |
| (absent) earth / class I | `Pset_ElectricalDeviceCommon` · `HasProtectiveEarth`, `InsulationStandardClass` | IfcBoolean / enum |
| (absent) IP rating | `Pset_ElectricalDeviceCommon` · `IP_Code` | IfcLabel |
| `physical.weight_kg` | `Qto_AudioVisualApplianceBaseQuantities` (also `Qto_Communications…`, `Qto_ElectricAppliance…`) · `GrossWeight` | IfcQuantityWeight |
| instance serial | `Pset_ManufacturerOccurrence` · `SerialNumber` (+ `BarCode`, `AcquisitionDate`) | IfcIdentifier |
| port `connector` | `Pset_DistributionPortTypeCable` · `ConnectionType` (+ `ConnectionGender`) | enum |
| port per-terminal V / A / W | `Pset_DistributionPortTypeCable` · `Voltage`, `Current`, `Power` | measures |
| port signal protocols | `Pset_DistributionPortTypeCable` · `Protocols` | IfcLabel list |

Every name above was verified against IfcOpenShell's IFC4 Pset templates on 2026-11-06.
‡ IFC4 has **no device-level power-consumption property**. `Pset_ElectricalDeviceCommon` stops at
`PowerFactor`, and the appliance `…PHistory` sets hold only a `PowerState` time series. Watts belong on the
`supply` port, which is where the part's model already puts power. Heat dissipation has no IFC4 word at
all, so it goes in `APK_AVDevice` (below). Serial numbers belong to the **instance**
(`/api/bim/instances`), not the part, so they go out only in a bench/rig export (finding 6). `Pset_Asset`
holds accounting and tax types, not serials.

One possible shape: a part gains `ifc: { "Pset_ElectricalDeviceCommon": { "RatedVoltage": 120, … } }` keyed
exactly by Pset and property name. `ifc.py` would copy it out verbatim with the right measure type, and the
old `power.*` keys would be migrated into it by one importer pass. `ext.ifc` (finding 5) would move to
`ifc.entity` / `ifc.predefined_type` there too.

## The proposed `Pset_AVDeviceExtended`: what to keep and what to change

A custom AV property set is the right instinct: IFC has no standard words for rack units, inrush current,
idle vs peak heat, or PTP. As drafted, though, it would fail validation and duplicate what the part already
models better.

**Breaks the standard:**
- The **`Pset_` prefix is reserved for buildingSMART's own sets**. ISO 16739 says custom sets must not use it.
  Ours is already `Pset_APK_*`, which should also become `APK_*` (for example `APK_AVDevice`). This is
  finding 7.
- `IfcProxy` is for objects with no meaning at all. A physical device with no better class is an
  `IfcBuildingElementProxy`. `IfcFlowTerminal` can be instantiated in IFC4, but IFC4 expects the typed
  subtypes. The set should therefore apply to the concrete entities `ifc.py` already emits
  (`IfcAudioVisualAppliance`, `IfcCommunicationsAppliance`, …), which a viewer can classify.
- The STEP sample uses value types that don't exist. `IFCVALUEMASS`, `IFCVALUEINTEGER`, `IFCVALUEMPOWER`
  and `IFCVALUETEXT` should be `IFCMASSMEASURE`, `IFCINTEGER`, `IFCPOWERMEASURE` and `IFCTEXT`. The GlobalIds
  `'a1b2…'` and `'rel_device_props'` aren't valid either. A GlobalId is 22 characters of IFC base64, as
  `ifc.guid()` makes.

**Duplicates a standard name, so use that name instead:** `UnitWeight` → `GrossWeight` (Qto).
`MaxCurrentDraw` → `RatedCurrent`. `NominalVoltageRange` (free text) → `RatedVoltage` +
`NominalFrequencyRange` (typed). `PowerInletType` → the power port's `ConnectionType`.

**Worse than what the part already has:** `AudioInputTypes`, `AudioOutputTypes`, `ControlPorts` and
`VideoSignalStandard` as text blobs ("8x Balanced via 3.5mm Phoenix"). The part already models every
terminal as its own `IfcDistributionPort` with connector, side and count. That is countable, wireable and
traceable, and it's where Euroblock/Phoenix belongs (connector `Phoenix 3.5mm 3-pin` from the closed list
in finding 4). A tally of connectors is a query over ports, not a property.

**Keep as `APK_AVDevice` (typed), because IFC has no word for these:**

| Property | Type | Part field (new unless noted) |
|---|---|---|
| `RackUnits` | IfcInteger | `physical.rack_units` (exists) |
| `DepthWithCabling` | IfcPositiveLengthMeasure (mm) | `physical.depth_service_mm` |
| `ThermalDissipationPeak` / `ThermalDissipationIdle` | IfcPowerMeasure (W; BTU/hr is derived, never stored) | `power.heat_peak_w`, `power.heat_idle_w` |
| `InrushCurrent` | IfcElectricCurrentMeasure | `power.inrush_a` |
| `RedundantPower` | IfcBoolean | derived: ≥ 2 power `supply` ports |
| `TransportProtocols` | IfcLabel list | derived from `protocols.speaks` + port `domain: network` |
| `ClockingSupport` | IfcLabel | derived from `clock` ports + PTP in `protocols` |

`NetworkBandwidthRequirement` should go on the network port (`Pset_DistributionPortTypeCable`), not on the device.

## Corrections to the pasted IFC notes

These came up while checking the notes against the schema:

- Port-to-port connectivity is **`IfcRelConnectsPorts`**. There is no `IfcRelConnectsPortToPort`.
  `IfcRelFlowControlElements` links a sensor or controller to the element it controls. It does not wire ports.
- In IFC4, `IfcFlowTerminal` / `IfcFlowController` / `IfcFlowSegment` are generic supertypes. They are not
  abstract (checked in the schema; an earlier draft of this page said they were), but IFC4 files are meant to
  use the concrete subtypes (`IfcLightFixture`, `IfcOutlet`, `IfcSwitchingDevice`, `IfcProtectiveDevice`,
  `IfcCableCarrierSegment`, `IfcCableSegment`, `IfcTransformer`, `IfcElectricGenerator`), as `ifc.py` already does.
- `Pset_ElectricalCircuit` and `Pset_CableCarrierSegmentOccurrence` **do not exist in IFC4** (verified).
  The cable-carrier sets are `Pset_CableCarrierSegmentTypeCommon`, `…TypeCableTraySegment`,
  `…TypeCableLadderSegment`, `…TypeCableTrunkingSegment`, `…TypeConduitSegment` and
  `Pset_CableCarrierFittingTypeCommon`, plus `Qto_CableCarrierSegmentBaseQuantities`.
- `Pset_Asset` (IfcAsset) holds AssetAccountingType, AssetTaxType and AssetInsuranceType. The serial
  number lives in `Pset_ManufacturerOccurrence.SerialNumber`.
- `IfcPropertySingleValue` is right: it's the container `ifc.py` already writes (Name, Description,
  NominalValue, Unit). The fix is only the NominalValue type (`IFCLABEL` → the measure). bSDD
  (bsdd.buildingsmart.org) has an API that can check names automatically. The standards site refuses
  automated fetches, so IfcOpenShell's bundled templates are the practical oracle for a test.
- BCF (BIM Collaboration Format) is for issues and clashes between tools. It doesn't apply to a device
  library yet. It would matter once CAD rooms are exchanged with outside MEP or structural models.

## Worked example: every input and output of an AV device as IFC4 ports

The pasted DSP example has the right idea: one `IfcDistributionPort` per terminal, `FlowDirection` for
in/out, and `IfcRelConnectsPorts` for the cable. That is already the model `ifc.py` writes. Its STEP has
errors, though. Each one below was checked against IfcOpenShell's IFC4 schema:

| In the example | IFC4 says |
|---|---|
| `SINKANDSOURCE` | the enum value is **`SOURCEANDSINK`** (`IfcFlowDirectionEnum`: SOURCE, SINK, SOURCEANDSINK, NOTDEFINED) |
| SystemType `.AUDIO.`, `.POWER.` | not values. Use **`AUDIOVISUAL`** (or `ELECTROACOUSTIC` for PA/voice alarm), **`ELECTRICAL`**, `DATA`, `CONTROL`, `COMMUNICATION`, `SIGNAL`, and **`EARTHING`** for a ground terminal |
| PredefinedType left `$` | `IfcDistributionPortTypeEnum` is CABLE / CABLECARRIER / DUCT / PIPE. A wired AV terminal is **`CABLE`** |
| ports joined to the device by `IFCRELCONNECTSPORTTOELEMENT` | IFC4 **nests** a device's ports with `IfcRelNests`, which is what `ifc.py` does. `IfcRelConnectsPortToElement` is the IFC2x3 way |
| GlobalIds `'port_audio_in_01'`, `'8f4e2b10-…'` | must be 22-character IFC base64 (`ifc.guid()`, deterministic per part + role) |
| a hand-placed `#300` placement on every port | optional. Leave it `$` unless the port is drawn |

The same DSP run through `ifc.build()` today validates with **0 schema errors** (IfcOpenShell `validate`, IFC4). **With EXPRESS rules on (`express_rules=True`), every export fails one rule, `IfcOwnerHistory.CorrectChangeAction`** (`.ADDED.` without a LastModifiedDate). `bim-core-1` / ROAD-3579 fixes it.
So does `keithley/2400`, with 16 ports:

```text
#15=IFCAUDIOVISUALAPPLIANCE('1_HmrJZbrLqOP3ECUNxzDV',#5,'Example DSP 8x4',$,'DSP',#12,$,'DSP 8x4',.USERDEFINED.);
#27=IFCDISTRIBUTIONPORT('2xP774EHPTQv1p62p$k85Q',#5,'MIC/LINE IN','balanced mic/line','audio',$,$,.SINK.,.CABLE.,.AUDIOVISUAL.);
#34=IFCDISTRIBUTIONPORT('3arZmNet1JhBWoh4qhFQ0o',#5,'AMP OUT',$,'audio',$,$,.SOURCE.,.CABLE.,.AUDIOVISUAL.);
#41=IFCDISTRIBUTIONPORT('3kXRwRlZTI4vwWMODGyGmY',#5,'DANTE PRI',$,'network',$,$,.SOURCEANDSINK.,.CABLE.,.DATA.);
#48=IFCDISTRIBUTIONPORT('2LZL6$LDXPcAnrKKb_mYpk',#5,'RS-232',$,'control',$,$,.SOURCEANDSINK.,.CABLE.,.CONTROL.);
#55=IFCDISTRIBUTIONPORT('3nlmpZTnTTaxQUcG8xo9KI',#5,'AC IN',$,'power',$,$,.SINK.,.CABLE.,.ELECTRICAL.);
#62=IFCRELNESTS('3c2MaMN8DJWgOETbUQayvL',#5,'Terminals',$,#15,(#27,#34,#41,#48,#55));
```

The example does expose two real gaps in our export:

8. **`count` collapses terminals.** "MIC/LINE IN ×8" becomes *one* port with `Count = 8` in
   `Pset_APK_Terminal`, so a cable can't land on input 3. Across the library, 4,139 ports carry
   `count > 1` and hide **113,950 terminals** (audio 43,838, signal 42,871, video 22,901, network 2,224).
   The export should expand them into `IN 1 … IN 8`, each with its own port and GlobalId (role
   `port/<i>/<n>`), using the part's `labels` where it has them. That is what lets `IfcRelConnectsPorts`
   (finding 6) trace a signal from source to speaker.
9. **Direction and system come from data that is sometimes wrong.** In `keithley/2400` every terminal,
   including the sense inputs and `CHASSIS GND`, is `side: output`. Chassis ground also exports as an
   ELECTRICAL source. Ground terminals should map to `EARTHING` (and `SOURCEANDSINK`). A check in
   `problems()` should flag parts whose terminals are all one side. The per-port `ConnectionType` /
   `ConnectionGender` (finding 4) should also be filled, so a tool can flag a male-to-male or an
   output-into-output patch before site.

## Assemblies: a device as a kit (chassis + mount + fasteners + accessories)

The pasted assembly example has the right structure: an `IfcElementAssembly` whose parts hang off it by
`IfcRelAggregates`. Its STEP does not follow IFC4:

| In the example | IFC4 says (checked in the schema) |
|---|---|
| `.ACCESSORY ASSEMBLY.` | **`.ACCESSORY_ASSEMBLY.`**. The attribute before it, **`AssemblyPlace`** (`.SITE.` / `.FACTORY.`), is missing, so the line has the wrong attribute count |
| `IFCELEMENTCOMPONENT(…)` for the VESA arm | `IfcElementComponent` is **abstract** and cannot be written. A bracket is **`IfcDiscreteAccessory(.BRACKET.)`** |
| `IFCFLOWTERMINAL` for the display | valid, but the typed entity is **`IfcAudioVisualAppliance(.DISPLAY.)`** |
| `IFCMECHANICALFASTENER(…,.BOLT.)` | valid. Write `NominalDiameter` / `NominalLength` (6 / 25 mm) as attributes, not in the name. **House rule: every drawn screw is square-drive (Robertson).** A VESA screw is `.SCREW.` with the drive in `ObjectType` |
| `#220` defined twice, `#504` shared by two products | an id is defined once. Geometry shared between products is a **`IfcRepresentationMap` on the type + `IfcMappedItem`** per occurrence |
| `'Box'` | correct as a RepresentationIdentifier, but its RepresentationType is **`'BoundingBox'`**. The others are `'SweptSolid'`, `'Brep'` and `'MappedRepresentation'`. Clearance (cable bend radius) has its own identifier, `'Clearance'` |

A corrected kit, built with IfcOpenShell's own API, validates with **0 errors**: a display *type*
(`IfcAudioVisualApplianceType` DISPLAY, with `Pset_ManufacturerTypeInformation` and its body geometry), a
display *occurrence* typed by it (geometry arrives as `IfcMappedItem`), an `IfcDiscreteAccessory`
BRACKET, and an `IfcMechanicalFastener` SCREW Ø6 × 25. All three are aggregated into an
`IfcElementAssembly` ACCESSORY_ASSEMBLY at SITE.

The example exposes three structural gaps in our export:

10. **No type/occurrence split. This is the most important finding on this page.** In IFC a
    catalogue entry is a *type object* (`IfcAudioVisualApplianceType`, `IfcCommunicationsApplianceType`, …),
    and each placed device is an *occurrence* linked by `IfcRelDefinesByType`. That is exactly our split:
    **a BIM part is the type, and a bench instance (`/api/bim/instances`) or a CAD placement is the occurrence.**
    `ifc.py` writes each part as a lone occurrence. It should write the part as a type that carries the
    Psets, the ports and a `RepresentationMap`. A rig export then places occurrences that reuse it, which is
    the `IfcMappedItem` "define once, place 24 times" from the example.
11. **The predefined type is almost always USERDEFINED.** IFC4 has `IfcAudioVisualApplianceTypeEnum` =
    AMPLIFIER, CAMERA, DISPLAY, MICROPHONE, PLAYER, PROJECTOR, RECEIVER, SPEAKER, SWITCHER, TELEPHONE,
    TUNER. The part's `class` should map onto these (Amplifier → AMPLIFIER, Matrix → SWITCHER, …). Today
    only Microphones get a real value.
12. **A part can't say what kit it comes in.** The library has 1,947 Accessories parts (433 "Mount &
    Hardware", 916 cables) and 2,808 rack-mount parts, but nothing links a display to its arm or a 1U box
    to its ears and screws. Proposed field: `assembly: [{ "part": "<maker>/<model>", "qty": 4, "role":
    "mount" | "fastener" | "accessory" | "supply", "place": "factory" | "site" }]`. It exports as an
    `IfcElementAssembly` ACCESSORY_ASSEMBLY aggregating one occurrence per entry. That gives the
    BOM its hardware counts and a total `GrossWeight` (display 38.5 kg + arm 12 kg) for the structural
    check, straight from the IFC.

## IfcOpenShell: what it gives this project

[IfcOpenShell](https://github.com/IfcOpenShell/IfcOpenShell) is the open-source IFC toolkit (C++ core,
Python API, LGPL-3.0-or-later for the libraries; the Bonsai Blender add-on is GPL-3). Every schema check on
this page was made with it (pip `ifcopenshell`, IFC4 schema + bundled Pset templates). A shallow clone
(`3026407`, 2026-11-05, 442 MB) was surveyed outside the tree. The parts that matter here:

| Package | What it is | Use here |
|---|---|---|
| `ifcopenshell.validate` | schema validation (attribute count, enum values, abstract entities, where-rules) | **the test oracle**: run every `ifc.build()` output through it in `SRC/tests` |
| `util/schema/*` + `ifcopenshell.util.pset` | the official Pset/Qto templates for IFC2x3, IFC4 and IFC4x3 as data | check that every property name `ifc.py` writes exists and applies to its entity, so nothing is recalled from memory |
| `ifctester` | **IDS** (buildingSMART Information Delivery Specification) checker | encode our rules as an `.ids` file, e.g. "every Audio part has `Pset_ElectricalDeviceCommon.RatedVoltage`" or "every power port has `ConnectionType`". This is the standard form of the "electrical properties need names" requirement, and it's what a client's BIM mandate would hand us |
| `ifcopenshell.api.type` (`assign_type`, `map_type_representations`) | type objects + mapped geometry | finding 10 (part = type, instance = occurrence) |
| `ifcopenshell.api.system` (`add_port`, `connect_port`, `assign_system`, `assign_flow_control`) | ports, `IfcRelConnectsPorts`, distribution systems | finding 6 (the bench/rig as one IFC with every patch) |
| `bsdd` | standalone bSDD API client | look up a property's URI and data type, and classify parts against a bSDD dictionary |
| `ifcfm` | facility-management (COBie successor) extraction | owner handover: serials, makers and manuals per installed device |
| `ifcdiff`, `ifcclash`, `ifcpatch` | diff, clash detection, scripted fixes | our GlobalIds are deterministic, so `ifcdiff` shows only real changes between two exports |
| `pyodide`, `ifcviewer-web` | IfcOpenShell compiled for the browser | could let the CAD or BIM Store read and write IFC client-side with no server |
| `ifcmcp` | an MCP server over `ifcquery`/`ifcedit` | lets an assistant query an exported rig directly |

**How to bring it in (not decided).** The BIM server is standard-library-only by design, so `ifc.py`
stays a small stdlib writer, and IfcOpenShell becomes a **test/dev dependency**: `ifcopenshell` and
`ifctester` from pip in the test stage, with the clone kept outside the tree. A vendored copy or submodule
would add 442 MB and an LGPL obligation to every image for code only the tests need. If the export
later needs geometry IfcOpenShell builds better (mapped types, Breps), it can move to an IfcOpenShell-based
exporter in its own worker image.

## IFC4.3 for electrical, communications and control: claims checked

Each claim in the pasted IFC4.3 ECC notes was checked against the `IFC4X3_ADD2` schema and Pset templates:

| Claim | Schema says |
|---|---|
| `IfcDistributionFrame` for patch panels / ODFs | **no such entity.** IFC4.3 adds **`IfcDistributionBoard`** (an IfcFlowController) with PredefinedType **`DISTRIBUTIONFRAME`** / `DISPATCHINGBOARD`. That is the patch-panel / cross-connect class |
| UPS, distribution boards, protective devices, `IfcMotorConnection`, `IfcDistributionCircuit` are new | all **already in IFC4 (2018)**. 4.3 only extends their enums: protective `VOLTAGELIMITER`, `SPARKGAP`, `ANTI_ARCING_DEVICE`; switching `RELAY`; storage `RECHARGER`, … |
| Copper / fibre structured cabling | real and new in 4.3. `IfcCableSegment` adds **`WIREPAIRSEGMENT`, `OPTICALCABLESEGMENT`, `FIBERSEGMENT`, `FIBERTUBE`**. `IfcCableFitting` adds `FANOUT`. Carriers add `CABLEBRACKET`. New Psets: **`Pset_CableSegmentConnector`** (ConnectorA/BType, A/BGender, A/BColour, which is exactly a patch cable's two ends), `Pset_PatchCordCable` (JacketColour), `Pset_SymmetricPairCable` (pair counts), `Pset_CoaxialCable` (CharacteristicImpedance, attenuation, …), `Pset_TelecomCableGeneral` |
| Network gear | `IfcCommunicationsAppliance` **`IPNETWORKEQUIPMENT`** + `Pset_CommunicationsApplianceTypeIpNetworkEquipment` (NumberOfSlots, NumberOfInterfaces, SupportedProtocol, ManagingSoftware, …) |
| Euroblock, SDI/HDMI, RS-485, DMX, Dante/AES67 as "signal classes" | **not in the schema.** These are values: connector → `ElectricalConnectionType` / `ConnectionSubtype` / `Pset_CableSegmentConnector.ConnectorAType`; transport → `Protocols` / `SupportedProtocol`. The closed connector list (finding 4) supplies them, ideally published as a bSDD dictionary |
| Circuits as logical loops | `IfcDistributionCircuit` is an `IfcDistributionSystem` (attributes …, `LongName`, `PredefinedType`). Elements join it by `IfcRelAssignsToGroup`. An amp → cable → speaker circuit is one |
| Linear referencing for campus runs | real and new in 4.3: **`IfcAlignment`, `IfcLinearPlacement`, `IfcReferent`**. Also new: `IfcFacility`/`IfcFacilityPart`, `IfcRelPositions`, `IfcRelAdheresToElement` |
| Acoustics | 4.3 adds **`IfcDiscreteAccessory` `SOUNDABSORPTION`** + `Pset_DiscreteAccessoryTypeSoundAbsorption` (SoundAbsorptionLimit), `Pset_SoundGeneration` (SoundCurve, on any flow element, so a speaker), `Pset_SoundAttenuation`, `Pset_SensorTypeSoundSensor` |

## The stadium deck (pasted 2026-11-06): names checked against IFC4X3_ADD2

| In the deck | Schema says → use |
|---|---|
| `IfcProxy` for sending cards / scalers | **not in IFC4X3 at all** (removed). Use `IfcCommunicationsAppliance` / `IfcAudioVisualAppliance` typed by the part, or `IfcBuildingElementProxy` as a last resort |
| `IfcGrid` for the LED tile matrix | exists, but as an `IfcPositioningElement` (setting-out axes). The wall itself is an `IfcElementAssembly` (4.3 adds PredefinedType **`GRID`**) aggregating tile *occurrences* of one tile type, which gives `IfcMappedItem` geometry once per tile. An `IfcGrid` is optional, for axes |
| `Pset_AVDeviceExtended`, `Pset_CommunicationChannel`, `Pset_ElectricalCircuit`, `Qset_Quantity` | **none exist.** Use `Pset_ElectricalDeviceCommon` (`RatedVoltage`, `RatedCurrent`, `NominalPowerConsumption`, `HeatDissipation`, `NumberOfPowerSupplyPorts`, `NumberOfPoles`, `ConductorFunction` for 3-phase), `Qto_*BaseQuantities.GrossWeight`, `Pset_ProtectiveDeviceTypeCircuitBreaker` for breakers, and `Protocols` / `SupportedProtocol` for Dante, Art-Net and DMX. Anything else goes in `APK_*` (the `Pset_` prefix is reserved) |
| `'400/230 VAC 3-Phase'` as `IFCVALUETEXT`, `680 BTU/hr` | `IFCVALUETEXT` isn't a type. Voltage is `IfcElectricVoltageMeasure(400.)` with poles and conductor function as their own properties. Heat is `HeatDissipation` in **W**, and BTU/hr is derived, never stored |
| `IFCDISTRIBUTIONPORT(…, #device, $, .SINK., $, .POWER.)` | the 6th attribute is `ObjectPlacement`, not the owning device (ownership is `IfcRelNests`). `.POWER.` / `.AUDIO.` aren't `IfcDistributionSystemEnum` values: use `ELECTRICAL` / `AUDIOVISUAL`, with PredefinedType `CABLE`. `#device` placeholders and GlobalIds like `'pwr_led_in'` aren't valid STEP |
| hoists as `IfcElementAssembly` of winch + rope + shackles + load cells as `IfcMechanicalFastener` | the hoist is **`IfcTransportElement` `LIFTINGGEAR`**. Rope and chain are `IfcMechanicalFastener` **`ROPE` / `CHAIN`** (new in 4.3). A load cell is **not a fastener**: it's an `IfcSensor` (no load-cell value in 4.3's `IfcSensorTypeEnum`, so `USERDEFINED`). No SWL property was found in the 4.3 templates, so `APK_Rigging.SafeWorkingLoad` (kg) |
| `IfcLightFixture` + DMX/Art-Net | correct. `Pset_LightFixtureTypeCommon` applies. DMX/Art-Net are `Protocols` values on the control port |
| `IfcDistributionCircuit` + `IfcRelConnectsPorts` for Dante paths | correct shape. A Dante flow is a logical route over the DATA network, so keep the physical patch (`IfcRelConnectsPorts`) apart from the subscription (live, on the bus). A fixed broadcast path can be an `IfcDistributionCircuit` grouping |

## The pasted scripts, run against real files

Both were run on IFC files built with IfcOpenShell's own API (validates with 0 errors, IFC4X3_ADD2). The
corrected versions are in the tree at `SRC/tools/ifc/` (dev tools; they need IfcOpenShell and the server
never imports them).

- **Assembly report** (`kit_report.py`). The pasted version gave 56.5 kg for a kit that weighs 53.5 kg,
  because `get_decomposition` is recursive and added a sub-kit's declared total on top of its parts. It
  also counted 5 fasteners where there were 8, because one entity named "×4" counts as 1. The corrected
  version walks direct parts, uses a declared total over the sum, counts one typed occurrence per screw,
  reads weight from the Qto `GrossWeight` (or our `APK_` set only), and reports a missing weight as unknown,
  never 0.
- **Signal tracer** (`trace.py`). The pasted version stopped after one hop with "Unknown Device":
  - It found a port's owner through `IfcRelConnectsPortToElement`, but IFC4/4.3 nests ports with
    **`IfcRelNests`** (both `ifc.py` and IfcOpenShell's `add_port` do). `rel.RelatingElement` isn't an
    attribute of that relation either.
  - It never passed through a device.
  - It rescanned every connection for each port.

  The corrected version uses `ifcopenshell.util.system` (`get_port_element`, `get_ports`,
  `get_connected_port`). It passes SINK → SOURCE inside a device, either from a supplied routing map (a
  matrix's real crosspoints, from the bus) or "may reach" by SystemType. It flags SOURCE→SOURCE /
  SINK→SINK patches, mismatched SystemTypes, and a signal that arrives at an output. Tested:
  `Mic 1 · OUT → DSP · IN 1 → DSP · OUT 1 → Amp · IN A → Amp · OUT A → Speaker L · IN`.
- A device's internal routing has **no IFC word**. A matrix's crosspoints are live state (the bus), not
  model. Store a fixed internal route only where it is hard-wired (`APK_Routing` on the type).

## Suggested next step

File one roadmap item: *"IFC export speaks the ISO names for electrical data"*. Scope it to findings 1–5
and 7–9 in `ifc.py` plus the connector list in `contracts`, with a test that runs the export through
IfcOpenShell validation. Make finding 6 (rig/bench IFC export with `IfcRelConnectsPorts`) its own item.
