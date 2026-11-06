# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""APK's property sets for the power chain as IFC (EDITORS.PowerChain js/ifc/powerToIfc.js,
IFC-CORE-DELTAS power-2/3), merged into apk_psets.APK / QTO.

The board, breakers, circuits and feeds are all ISO 16739 words (IfcElectricDistributionBoard,
IfcProtectiveDevice CIRCUITBREAKER, IfcDistributionCircuit, IfcRelConnectsPorts, Pset_ElectricalDeviceCommon,
Pset_ProtectiveDeviceTypeCircuitBreaker ...). Only what IFC has no word for is here: the editor's own ids, a
planned VA before any device is chosen (IFC4 has no apparent-power measure), and the export-time roll-ups,
which are derived values, never read back as truth. Same row shape as apk_psets.APK:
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
    "APK_PowerRollup": ("IfcDistributionSystem,IfcElement", [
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
        ("Method", "P_SINGLEVALUE", "IfcLabel", "'APK no-double-count'."),
        ("Derived", "P_SINGLEVALUE", "IfcBoolean", "Always true: computed on export, never read back as truth."),
    ]),
}

QTO_POWER = {
    "APK_RackQuantities": ("IfcElementAssembly", [
        ("LoadedGrossWeight", "Q_WEIGHT", "IfcMassMeasure", "The rack and what it holds, kg, by the no-double-count rule (derived on export). kit_report.py reads GrossWeight only, so it sums the same parts."),
    ]),
}
