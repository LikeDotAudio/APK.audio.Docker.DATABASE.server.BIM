# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""APK's property sets for the room as IFC (EDITORS.Acoustic.Like.audio js/ifc/roomToIfc.js + props.js,
IFC-CORE-DELTAS acoustics-1/2/3/6/7, ROAD-3582 step 1) and for a loudspeaker part (acoustics-3/4), merged
into apk_psets.APK. Same row shape as apk_psets.APK: (name, TemplateType, measure, description).

The room itself is ISO 16739 (IfcSpace + Qto_SpaceBaseQuantities, IfcWall, IfcSlab, IfcCovering,
IfcRelSpaceBoundary, IfcAudioVisualAppliance SPEAKER / MICROPHONE, IfcDistributionSystem ELECTROACOUSTIC,
Pset_AudioVisualApplianceTypeSpeaker, Pset_SoundGeneration ...). Only what IFC has no word for is here, each
name and measure exactly as the Acoustic export writes it (the room's own file carries the 'dB'
IfcContextDependentUnit and DEGREE for its plane angles). A speaker occurrence keeps every field of the
overlay: the ones IFC has a measure for are named below; a field the app adds later is written under its own
name and is then flagged by the oracle until it is declared here.

A loudspeaker PART file (bim/ifc.py) assigns no plane-angle or volume unit (mm, kg, W, V, A, Hz, ohm only:
adding them to IfcUnitAssignment would rewrite every part's twin). So APK_LoudspeakerType gives coverage as
IfcPlaneAngleMeasure and the enclosure as IfcVolumeMeasure, each with its unit ON THE PROPERTY
(IfcPropertySingleValue.Unit, PROPERTY_UNITS below): an IfcConversionBasedUnit 'degree' / 'litre' (as
IfcOpenShell's unit.add_conversion_based_unit names them), written only into a file whose values use it. The
value is the number the part's JSON holds (90 degrees, 44 litres); a reader converts by the unit's factor.
"""

FREQ = "IfcFrequencyMeasure"
SPL = "IfcSoundPressureLevelMeasure"
ANGLE = "IfcPlaneAngleMeasure"
T = "IfcTimeMeasure"
LEN = "IfcLengthMeasure"
POS = "IfcPositiveLengthMeasure"
L, ID, TX, B, R = "IfcLabel", "IfcIdentifier", "IfcText", "IfcBoolean", "IfcReal"
S, LIST, TABLE = "P_SINGLEVALUE", "P_LISTVALUE", "P_TABLEVALUE"

APK_ACOUSTIC = {
    "APK_AcousticSession": ("IfcProject", [
        ("Format", S, L, "acoustic.like.audio@1: the Acoustic overlay this model is the twin of."),
        ("DrawingFile", S, L, "The CAD drawing the room was designed on."),
        ("Settings", S, TX, "The overlay's settings (layouts, speaker sets A/B/C, view, method), as JSON."),
        ("Layers", S, TX, "The CAD layer table the room was read from, as JSON."),
        ("Elevations", S, TX, "The elevation sheets (which layer is which wall face), as JSON."),
        ("Locked", S, TX, "Ids of the locked speakers and mics, as JSON."),
        ("KeptIds", S, TX, "GlobalIds an imported file brought, by semantic key, as JSON: re-saving keeps them."),
    ]),
    "APK_AcousticMaterial": ("IfcMaterial", [
        ("MaterialId", S, ID, "The Acoustic catalogue material id."),
        ("SoundAbsorption", TABLE, FREQ, "Absorption coefficient alpha per octave band 125 Hz .. 4 kHz (IfcNormalisedRatioMeasure 0..1; a datasheet quoting Sabine figures above 1 keeps them as IfcRatioMeasure)."),
        ("SoundAbsorptionExtended", TABLE, FREQ, "alpha per octave band 31.5 Hz .. 8 kHz, when the datasheet gives nine bands."),
        ("Scattering", TABLE, FREQ, "Scattering coefficient per octave band (IfcNormalisedRatioMeasure 0..1)."),
        ("SoundTransmissionLoss", S, R, "Sound transmission loss, with the 'dB' unit on the property."),
        ("Colour", S, L, "The colour the material is drawn in, #rrggbb."),
        ("Source", S, L, "Where the figures come from (maker datasheet, measurement, reference table)."),
    ]),
    "APK_Space": ("IfcSpace", [
        ("RoomId", S, R, "The CAD room-loop id the space was read from."),
        ("LayerId", S, ID, "The CAD layer the room is drawn on."),
        ("Height", S, POS, "Floor to ceiling, mm (also Qto_SpaceBaseQuantities.Height)."),
        ("IsMain", S, B, "The room the acoustics are designed for (the others are neighbours)."),
        ("IsVirtual", S, B, "A room typed in (w x l x h), not drawn."),
        ("IsOpenPlan", S, B, "A room whose walls do not close: an open-plan area."),
    ]),
    "APK_RoomAcoustic": ("IfcSpace", [
        ("FrontDirection", S, ANGLE, "Plan bearing the listener faces (the front wall), degrees."),
        ("FloorMaterial", S, ID, "Catalogue material of the floor finish."),
        ("CeilingMaterial", S, ID, "Catalogue material of the ceiling."),
        ("FrontMaterial", S, ID, "Catalogue material of the front wall."),
        ("BackMaterial", S, ID, "Catalogue material of the back wall."),
        ("LeftMaterial", S, ID, "Catalogue material of the left wall."),
        ("RightMaterial", S, ID, "Catalogue material of the right wall."),
    ]),
    "APK_Surface": ("IfcWall", [
        ("WallKey", S, ID, "The wall's key in the overlay (its midpoint on the plan): settings.walls is keyed by it."),
        ("Face", S, L, "front | back | left | right: which face of the room the wall is."),
        ("Material", S, ID, "Catalogue material of this wall, when it differs from its face's."),
        ("Note", S, L, "The designer's note on the wall."),
    ]),
    "APK_Patch": ("IfcElement", [
        ("PatchId", S, ID, "The CAD fill / block the patch is."),
        ("PaletteId", S, ID, "The palette product or material it was painted with."),
        ("LayerId", S, ID, "The CAD layer (a plan, an elevation, the ceiling) it is on."),
        ("OutlineX", LIST, LEN, "Its outline on that sheet, x of each point, mm."),
        ("OutlineY", LIST, LEN, "Its outline on that sheet, y of each point, mm."),
        ("AtX", S, LEN, "Where the product is placed on the sheet, x, mm."),
        ("AtY", S, LEN, "Where the product is placed on the sheet, y, mm."),
        ("Rotation", S, ANGLE, "Its rotation on the sheet, degrees."),
        ("Host", S, TX, "The softapp block that drew it (e.g. the console), as JSON."),
    ]),
    "APK_SpeakerOccurrence": ("IfcAudioVisualAppliance", [
        ("Kind", S, ID, "The Acoustic preset key the box was placed from."),
        ("Part", S, ID, "The BIM part <maker>/<model> the box is (its type's GlobalId is part/<id>)."),
        ("SpeakerSet", S, L, "The speaker set A / B / C it belongs to (also IfcDistributionSystem 'Set <x>')."),
        ("Role", S, L, "Its channel role: L, R, C, Ls, Rs, LFE, Ltf ..."),
        ("Side", S, L, "L | R | C: its side of the mirror axis."),
        ("PairId", S, ID, "The mirror pair it is one of."),
        ("MirrorPair", S, ID, "GlobalId of its mirror twin."),
        ("Mount", S, L, "free | flush | corner | trihedral: the solid angle it radiates into."),
        ("DelayTime", S, T, "Its delay, s."),
        ("Gain", S, R, "Its gain, with the 'dB' unit on the property."),
        ("Trim", S, R, "The monitor controller's trim, with the 'dB' unit."),
        ("Drive", S, L, "power | spl: driven by amplifier power, or set by on-axis SPL at 1 m."),
        ("Level", S, SPL, "On-axis SPL at 1 m it is set to (SPL drive)."),
        ("DrivePower", S, "IfcPowerMeasure", "Amplifier power driving it, W (power drive)."),
        ("Sensitivity", S, SPL, "dB SPL on axis at 1 m for 1 W."),
        ("MaxSpl", S, SPL, "The most it makes before it limits, dB SPL at 1 m."),
        ("FrequencyLow", S, FREQ, "Low -10 dB point, Hz."),
        ("FrequencyHigh", S, FREQ, "High -10 dB point, Hz."),
        ("CrossoverFrequency", S, FREQ, "Its LF crossover, Hz."),
        ("LowPass", S, FREQ, "A sub's low-pass corner, Hz."),
        ("OmniBelow", S, FREQ, "Below this it radiates omni, Hz."),
        ("CoverageHorizontal", S, ANGLE, "Horizontal coverage, degrees."),
        ("CoverageVertical", S, ANGLE, "Vertical coverage, degrees."),
        ("Pattern", S, L, "omni | cardioid | horn ...: its directivity model."),
        ("Driver", S, L, "How it is built (coaxial 12\", full-range 4.5\" ...)."),
        ("EnclosureVolume", S, "IfcVolumeMeasure", "Cabinet internal volume, m3."),
        ("Width", S, POS, "Cabinet width, mm."),
        ("Height", S, POS, "Cabinet height, mm."),
        ("Depth", S, POS, "Cabinet depth, mm."),
        ("CentreHeight", S, LEN, "Acoustic centre above the cabinet's base, mm."),
        ("WooferHeight", S, LEN, "Woofer centre above the cabinet's base, mm."),
        ("Maker", S, L, "The maker the preset names."),
        ("Colour", S, L, "The colour it is drawn in, #rrggbb."),
        ("Mute", S, B, "Muted at the monitor controller."),
        ("Solo", S, B, "Soloed at the monitor controller."),
        ("PolarityInverted", S, B, "Its polarity is inverted."),
        ("NearField", S, B, "Acoustic X: a near-field monitor."),
        ("MidField", S, B, "Acoustic X: a mid-field monitor."),
        ("MainMonitor", S, B, "Acoustic X: a main (soffit / far-field) monitor."),
        ("MetricDatasheet", S, B, "Acoustic X: its datasheet figures were metric."),
        ("CatalogueTag", S, L, "Acoustic X: the database's own tag word for it."),
    ]),
    "APK_MicOccurrence": ("IfcAudioVisualAppliance", [
        ("Kind", S, ID, "The Acoustic mic preset key."),
        ("Pattern", S, L, "omni | cardioid | supercardioid | figure8."),
        ("IsMixPosition", S, B, "The mix position (the seat the room is tuned for)."),
        ("PairId", S, ID, "The mirror pair it is one of."),
        ("Side", S, L, "L | R | C: its side of the mirror axis."),
    ]),
    "APK_Listener": ("IfcVirtualElement", [
        ("Kind", S, ID, "The listener tier preset (mixer, producer, client, entourage)."),
        ("Pattern", S, L, "The ear's pattern (omni)."),
        ("IsMixPosition", S, B, "The mix position (the seat the room is tuned for)."),
        ("Tier", S, R, "1 mixer .. 4 entourage: who sits there."),
        ("Weight", S, R, "How much the seat counts when the room is judged across seats."),
        ("PairId", S, ID, "The mirror pair it is one of."),
        ("Side", S, L, "L | R | C: its side of the mirror axis."),
    ]),
    "APK_Furniture": ("IfcFurniture", [
        ("PaletteId", S, ID, "The palette product it was placed from."),
        ("Rotation", S, ANGLE, "Its rotation on the plan, degrees."),
    ]),
    "APK_AcousticResult": ("IfcSpace,IfcAudioVisualAppliance,IfcVirtualElement", [
        ("Method", S, L, "The engine that computed it (statistical, modal, image-source, ray)."),
        ("Band", S, FREQ, "The band shown when it was saved, Hz."),
        ("Bands", LIST, FREQ, "The octave bands the tables are given at, Hz."),
        ("ReverberationTimeSabine", TABLE, FREQ, "RT60 per band by Sabine, s (IfcTimeMeasure)."),
        ("ReverberationTimeEyring", TABLE, FREQ, "RT60 per band by Eyring, s (IfcTimeMeasure)."),
        ("ModelHash", S, ID, "Hash of the room model it was computed on: a result for another model is stale."),
        ("EarlyDecayTime", S, T, "ISO 3382-1 EDT at this seat, s."),
        ("T20", S, T, "ISO 3382-1 T20 at this seat, s."),
        ("T30", S, T, "ISO 3382-1 T30 at this seat, s."),
        ("C50", S, R, "Clarity C50 at this seat, with the 'dB' unit."),
        ("C80", S, R, "Clarity C80 at this seat, with the 'dB' unit."),
        ("D50", S, R, "Definition D50 at this seat, 0..1."),
        ("CentreTime", S, T, "Centre time Ts at this seat, s."),
        ("SoundPressureLevel", S, SPL, "SPL at this seat, dB."),
        ("STI", S, "IfcNormalisedRatioMeasure", "Speech transmission index at this seat, 0..1."),
    ]),
    # a loudspeaker as a BIM part (acoustics-3/4): on the IfcAudioVisualApplianceType SPEAKER, beside
    # Pset_ManufacturerTypeInformation and Pset_AudioVisualApplianceTypeSpeaker (SpeakerType, SpeakerMounting)
    "APK_LoudspeakerType": ("IfcAudioVisualApplianceType", [
        ("Sensitivity", S, SPL, "dB SPL on axis at 1 m for 1 W."),
        ("MaxSpl", S, SPL, "Maximum SPL before it limits, dB at 1 m."),
        ("PowerHandling", S, "IfcPowerMeasure", "Continuous power handling, W."),
        ("NominalImpedance", S, "IfcElectricResistanceMeasure", "Nominal impedance, ohm (Pset_AudioVisualApplianceTypeSpeaker.Impedence is misspelt and typed as a frequency, so it is not used)."),
        ("FrequencyLow", S, FREQ, "Low -10 dB point, Hz."),
        ("FrequencyHigh", S, FREQ, "High -10 dB point, Hz."),
        ("CrossoverFrequency", S, FREQ, "LF crossover, Hz."),
        ("LowPass", S, FREQ, "A sub's low-pass corner, Hz."),
        ("OmniBelow", S, FREQ, "Below this it radiates omni, Hz."),
        ("CoverageHorizontal", S, ANGLE, "Horizontal coverage, degrees (the unit on the property: PROPERTY_UNITS)."),
        ("CoverageVertical", S, ANGLE, "Vertical coverage, degrees (the unit on the property)."),
        ("Pattern", S, L, "omni | cardioid | horn ...: the directivity model."),
        ("Driver", S, L, "How it is built (coaxial 12\", full-range 4.5\" ...)."),
        ("EnclosureVolume", S, "IfcVolumeMeasure", "Cabinet internal volume, litres (the unit on the property: PROPERTY_UNITS)."),
        ("EnclosureType", S, L, "sealed | ported | horn-loaded ..."),
        ("CentreHeight", S, POS, "Acoustic centre above the cabinet's base, mm."),
        ("WooferHeight", S, POS, "Woofer centre above the cabinet's base, mm."),
        ("NearField", S, B, "A near-field monitor."),
        ("MidField", S, B, "A mid-field monitor."),
        ("MainMonitor", S, B, "A main (soffit / far-field) monitor."),
        ("FiguresTypical", S, B, "The figures are the class's typical ones, not read off this model's datasheet."),
    ]),
}

# Sets declared elsewhere that the room also writes: their applicability and properties are ADDED to.
# APK_Symmetry is the CAD's Virtual Mirror on an element pair; the room carries the mirror itself.
APK_ACOUSTIC_EXTEND = {
    "APK_Symmetry": ("IfcSpace", [
        ("Enabled", S, B, "On the room: the Virtual Mirror is on."),
        ("MirrorAxisX", S, LEN, "On the room: x of the active mirror axis, mm."),
        ("MirrorAxes", LIST, LEN, "On the room: x of every mirror axis, mm."),
        ("Sides", S, L, "On the room: how the side walls are treated (mirror | off)."),
        ("Front", S, L, "On the room: how the front wall is treated."),
        ("Back", S, L, "On the room: how the back wall is treated."),
    ]),
}

# (set, property) -> the IfcConversionBasedUnit its value is in, written as IfcPropertySingleValue.Unit
# (and as the template's PrimaryUnit in apk-psets.ifc): a part file assigns no project unit for these.
PROPERTY_UNITS = {
    ("APK_LoudspeakerType", "CoverageHorizontal"): "degree",
    ("APK_LoudspeakerType", "CoverageVertical"): "degree",
    ("APK_LoudspeakerType", "EnclosureVolume"): "litre",
}

# The conversion-based units PROPERTY_UNITS names: UnitType, dimensional exponents (L, M, T, I, Theta, N, J),
# the measure of the conversion factor, the factor, and the SI unit it is a multiple of (prefix, name).
CONVERSION_UNITS = {
    "degree": ("PLANEANGLEUNIT", (0, 0, 0, 0, 0, 0, 0), "IfcPlaneAngleMeasure", 0.017453292519943295, (None, "RADIAN")),
    "litre": ("VOLUMEUNIT", (3, 0, 0, 0, 0, 0, 0), "IfcVolumeMeasure", 0.001, (None, "CUBIC_METRE")),
}

# P_TABLEVALUE: the measure of the DEFINED values (IfcSimplePropertyTemplate.SecondaryMeasureType); the
# row's measure is the defining one (the band, Hz).
SECONDARY = {
    ("APK_AcousticMaterial", "SoundAbsorption"): "IfcNormalisedRatioMeasure",
    ("APK_AcousticMaterial", "SoundAbsorptionExtended"): "IfcNormalisedRatioMeasure",
    ("APK_AcousticMaterial", "Scattering"): "IfcNormalisedRatioMeasure",
    ("APK_AcousticResult", "ReverberationTimeSabine"): "IfcTimeMeasure",
    ("APK_AcousticResult", "ReverberationTimeEyring"): "IfcTimeMeasure",
}
