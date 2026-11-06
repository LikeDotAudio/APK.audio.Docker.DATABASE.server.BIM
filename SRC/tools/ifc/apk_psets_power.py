# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""APK's property sets for the power chain as IFC (EDITORS.PowerChain js/ifc/powerToIfc.js,
IFC-CORE-DELTAS power-2/3), merged into apk_psets.APK / QTO.

The board, breakers, circuits and feeds are all ISO 16739 words (IfcElectricDistributionBoard,
IfcProtectiveDevice CIRCUITBREAKER, IfcDistributionCircuit, IfcRelConnectsPorts, Pset_ElectricalDeviceCommon,
Pset_ProtectiveDeviceTypeCircuitBreaker ...). Only what IFC has no word for is here: the editor's own ids, a
planned VA before any device is chosen (IFC4 has no apparent-power measure), and the export-time roll-ups,
which are derived values, never read back as truth; and the rack words (APK_Rack on the frame, APK_RackPosition
on what is mounted in it). Same row shape as apk_psets.APK:
(name, TemplateType, measure, description).
"""

APK_POWER = {
    "APK_PowerChain": ("IfcProject", [
        ("Schema", "P_SINGLEVALUE", "IfcIdentifier", "apk.powerchain/1: the Power Chain block this model is the twin of."),
        ("ChainId", "P_SINGLEVALUE", "IfcIdentifier", "The block's id: every GlobalId is uuid5 of powerchain/<ChainId>/<role>."),
    ]),
    "APK_PowerCircuit": ("IfcDistributionCircuit", [
        ("CircuitId", "P_SINGLEVALUE", "IfcIdentifier", "The circuit's id in the block (its number is the circuit's Name)."),
        ("PlannedApparentPowerVA", "P_SINGLEVALUE", "IfcReal", "The designer's planned load in VA (volt ampere), used only while no load is on the circuit. VA has no IFC4 measure."),
    ]),
    "APK_PowerLoad": ("IfcElement", [
        ("LoadId", "P_SINGLEVALUE", "IfcIdentifier", "The load's id in the block."),
        ("Part", "P_SINGLEVALUE", "IfcIdentifier", "The BIM part <maker>/<model> the load is (its type's APK_Part.PartId)."),
        ("DeclaredPower", "P_SINGLEVALUE", "IfcPowerMeasure", "W the occurrence declares, on an element Pset_ElectricalDeviceCommon does not apply to."),
        ("DeclaredHeatDissipation", "P_SINGLEVALUE", "IfcPowerMeasure", "Heat, W, the occurrence declares, likewise."),
        ("DeclaredPowerFactor", "P_SINGLEVALUE", "IfcNormalisedRatioMeasure", "Power factor the occurrence declares, likewise."),
    ]),
    "APK_PowerRollup": ("IfcDistributionSystem,IfcElement,IfcSpatialElement", [
        ("Load", "P_SINGLEVALUE", "IfcPowerMeasure", "Sum of the known loads' power, W (a PDU passes its loads through)."),
        ("Heat", "P_SINGLEVALUE", "IfcPowerMeasure", "Sum of the known heat, W: HeatDissipation, else the power (HeatAssumed)."),
        ("Weight", "P_SINGLEVALUE", "IfcMassMeasure", "Sum of the known weights, kg: a declared total wins over its parts (tools/ifc/kit_report.py)."),
        ("ApparentPowerVA", "P_SINGLEVALUE", "IfcReal", "W / PowerFactor in VA, or the planned VA of a circuit with no loads (Planned)."),
        ("LoadPartial", "P_SINGLEVALUE", "IfcBoolean", "Some load states no power: Load is the known part only."),
        ("HeatPartial", "P_SINGLEVALUE", "IfcBoolean", "Some heat is unknown: Heat is the known part only."),
        ("WeightPartial", "P_SINGLEVALUE", "IfcBoolean", "Some weight is unknown: Weight is the known part only."),
        ("UnknownLoadCount", "P_SINGLEVALUE", "IfcInteger", "How many loads state no power (unknown, never 0)."),
        ("UnknownWeightCount", "P_SINGLEVALUE", "IfcInteger", "How many loads state no weight."),
        ("HeatAssumed", "P_SINGLEVALUE", "IfcBoolean", "Some heat was taken as the power (no HeatDissipation stated)."),
        ("PowerFactorAssumed", "P_SINGLEVALUE", "IfcBoolean", "Some power factor was taken as 1 (none stated)."),
        ("Planned", "P_SINGLEVALUE", "IfcBoolean", "A circuit with no loads yet: ApparentPowerVA is its planned figure."),
        ("Payload", "P_SINGLEVALUE", "IfcMassMeasure", "A rack: the weight of what it holds, kg, its frame aside (bim/rollup.py), checked against StaticLoadRating."),
        ("PayloadPartial", "P_SINGLEVALUE", "IfcBoolean", "Some held weight is unknown: Payload is the known part only."),
        ("StaticLoadRating", "P_SINGLEVALUE", "IfcMassMeasure", "The rating the payload was checked against, kg (the frame's APK_Rack.StaticLoadRating)."),
        ("Overloaded", "P_SINGLEVALUE", "IfcBoolean", "Payload exceeds StaticLoadRating (contracts/problems rack_overload); absent while unknown weight could still tip it."),
        ("Method", "P_SINGLEVALUE", "IfcLabel", "'APK no-double-count'."),
        ("Derived", "P_SINGLEVALUE", "IfcBoolean", "Always true: computed on export, never read back as truth."),
    ]),
    # Racks (IFC-CORE-DELTAS racks-1/2, ROAD-3582). The rack is an IfcElementAssembly (USERDEFINED
    # 'EquipmentRack') whose frame is an IfcFurniture TECHNICALCABINET; IFC4X3_ADD2 has no template for a
    # technical cabinet's capacity or load (checked: Pset_FurnitureTypeCommon has only Nominal sizes, and no
    # Pset_FurnitureType* applies to TECHNICALCABINET), and no word for a rack unit or a rail face.
    "APK_Rack": ("IfcFurniture,IfcFurnitureType", [
        ("RackUnits", "P_SINGLEVALUE", "IfcInteger", "Capacity in rack units (1 U = 44.45 mm): how many U the frame holds."),
        ("StaticLoadRating", "P_SINGLEVALUE", "IfcMassMeasure", "The maker's static load rating, kg: what the frame may carry standing, its own weight aside."),
        ("FirstUnitHeight", "P_SINGLEVALUE", "IfcLengthMeasure", "Floor to the bottom of U1, mm: a device at StartUnit n sits at FirstUnitHeight + (n - 1) x 44.45 mm."),
        ("UsableDepth", "P_SINGLEVALUE", "IfcPositiveLengthMeasure", "Front rail to rear rail, mm: where a rear-face device is placed."),
        ("RailStandard", "P_SINGLEVALUE", "IfcLabel", "The rail standard, e.g. EIA-310."),
    ]),
    "APK_RackPosition": ("IfcElement", [
        ("Rack", "P_SINGLEVALUE", "IfcIdentifier", "The Tag (bench ref) of the rack occurrence the device is mounted in; that rack aggregates it."),
        ("StartUnit", "P_SINGLEVALUE", "IfcInteger", "The lowest U the device occupies (1 = the bottom unit)."),
        ("RackUnits", "P_SINGLEVALUE", "IfcInteger", "How many U it occupies (its part's rack units; derived, not read back)."),
        ("Face", "P_SINGLEVALUE", "IfcLabel", "FRONT | REAR: the rail face it is mounted on (a REAR device is turned 180 degrees about z)."),
    ]),
    # The Elevation Builder's Save Model (EDITORS.ElevationBuilder js/ifc/rackToIfc.js): the rack is the same
    # shape bench_ifc.py writes; these are the editor's own words a row carries that IFC has none for.
    "APK_RackElevation": ("IfcProject", [
        ("Schema", "P_SINGLEVALUE", "IfcIdentifier", "apk.rack_elevation/1: the rack_elevation block this model is the twin of."),
        ("RackId", "P_SINGLEVALUE", "IfcIdentifier", "The block's id: every GlobalId is uuid5 of elevation/<RackId>/<role>."),
        ("RackRef", "P_SINGLEVALUE", "IfcIdentifier", "The bench instance the rack is (racks-2 reference block): the rack assembly's Tag and every APK_RackPosition.Rack."),
        ("Rig", "P_SINGLEVALUE", "IfcIdentifier", "The rig that instance is on (bench)."),
    ]),
    "APK_RackDevice": ("IfcElement", [
        ("Category", "P_SINGLEVALUE", "IfcLabel", "The editor's rack category (Audio, Video, Network, Control, Test & Measurement, Power, Compute, Infrastructure, Filler, Discovered)."),
        ("Part", "P_SINGLEVALUE", "IfcIdentifier", "The BIM part <maker>/<model> the device was installed from (its type's APK_Part.PartId)."),
        ("PartRef", "P_SINGLEVALUE", "IfcIdentifier", "The part the BIM reference names, when it is not Part."),
        ("PartUrl", "P_SINGLEVALUE", "IfcLabel", "The BIM reference's url (where the part was read)."),
        ("PartRevision", "P_SINGLEVALUE", "IfcLabel", "The BIM reference's revision of the part."),
        ("Filler", "P_SINGLEVALUE", "IfcBoolean", "A blank panel the editor filled a gap with."),
        ("Identity", "P_SINGLEVALUE", "IfcIdentifier", "The discovered thing it is: its MAC, else serial, else agent. Never an IP."),
        ("DeclaredPower", "P_SINGLEVALUE", "IfcPowerMeasure", "W the row states, on an element Pset_ElectricalDeviceCommon does not apply to."),
        ("DeclaredHeatDissipation", "P_SINGLEVALUE", "IfcPowerMeasure", "Heat, W, the row states (BTU/hr / 3.412), likewise."),
    ]),
}

QTO_POWER = {
    "APK_RackQuantities": ("IfcElementAssembly,IfcFurniture", [
        ("GrossWeight", "Q_WEIGHT", "IfcMassMeasure", "The empty frame's own weight, kg (on the IfcFurniture frame; IFC4X3 has no Qto for IfcFurniture). It is in the rack's weight, not in its payload."),
        ("LoadedGrossWeight", "Q_WEIGHT", "IfcMassMeasure", "The rack and what it holds, kg, by the no-double-count rule (derived on export). kit_report.py reads GrossWeight only, so it sums the same parts."),
    ]),
}
