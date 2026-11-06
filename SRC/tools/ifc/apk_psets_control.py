# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""APK's property sets for the control editors' models saved as IFC (ROAD-3583: every page that saves a model
writes its .ifc twin through APKSoftapp.saveModel), merged into apk_psets.APK. Same row shape as
apk_psets.APK: (name, TemplateType, measure, description).

  EDITORS.Crosspoint  js/crosspointIfc.js: the router is an IfcAudioVisualAppliance SWITCHER, each source an
      IfcDistributionPort SINK, each destination one SOURCE (APK_Terminal TerminalId I<n> / O<n>). A crosspoint
      is a state inside the switcher, not a physical link, so it is never an IfcRelConnectsPorts: the matrix
      the editor saved (a planned salvo; the editor routes no real router) is APK_CrosspointRoute on the
      destination port. A live router's state is the bus's, never the file's.
  EDITORS.DSPmockUp  js/dspIfc.js: the DSP frame is an IfcAudioVisualAppliance USERDEFINED (ObjectType DSP) with
      its inputs SINK and outputs SOURCE; the processing stages are software inside it, so the chain is
      APK_DspChain on the frame: one list entry per stage, each stage's parameters a table keyed by its id.
  EDITORS.TouchPanelBuilder  js/touchPanelIfc.js: the panel is an IfcUnitaryControlElement CONTROLPANEL in its
      room (IFC-CORE-DELTAS instruments-7, as the SurfaceDesigner's wall station); what its glass presents
      stays the builder's JSON (instruments-2), carried here by count and content hash only, beside an
      IfcDocumentReference to that JSON.
"""
L, ID, R, I, B = "IfcLabel", "IfcIdentifier", "IfcReal", "IfcInteger", "IfcBoolean"
TIME, FREQ = "IfcTimeMeasure", "IfcFrequencyMeasure"
S, LIST, TABLE = "P_SINGLEVALUE", "P_LISTVALUE", "P_TABLEVALUE"

APK_CONTROL = {
    "APK_CrosspointRoute": ("IfcDistributionPort", [
        ("RoutedFrom", LIST, ID, "On a switcher's output port: the TerminalIds (I<n>) of the inputs the saved matrix routes to it, "
                                 "in input order. A planned salvo as the editor saved it, never the router's live state; no entry, no route."),
    ]),
    "APK_DspChain": ("IfcAudioVisualAppliance", [
        ("ModelId", S, ID, "The DSP mock-up editor's id for the frame's chain."),
        ("StageIds", LIST, ID, "The processing stages in signal order; the Stage* lists and tables below are keyed by these."),
        ("StageTypes", LIST, L, "PREAMP | HPF | AEC | AUTOMIXER | PEQ | DYNAMICS | MATRIX | DELAY | OUTPUT_GAIN, one per StageIds entry."),
        ("StageLabels", LIST, L, "Each stage's label, one per StageIds entry."),
        ("StageBypassed", LIST, B, "Each stage is bypassed, one per StageIds entry."),
        ("StageMuted", LIST, B, "Each stage is muted, one per StageIds entry."),
        ("StageGain", TABLE, ID, "Stage id -> its gain trim, dB."),
        ("StageFrequency", TABLE, ID, "Stage id -> its corner / centre frequency, Hz."),
        ("StageDelay", TABLE, ID, "Stage id -> its alignment delay, s (the project's time unit)."),
        ("StageThreshold", TABLE, ID, "Stage id -> its dynamics threshold, dBFS."),
        ("StageEchoReturnLoss", TABLE, ID, "Stage id -> an echo canceller's echo return loss, dB."),
        ("StageBands", TABLE, ID, "Stage id -> an equaliser's band count."),
        ("StageRoutes", TABLE, ID, "Stage id -> a matrix stage's route count."),
        ("StagePriority", TABLE, ID, "Stage id -> an automixer channel's priority word."),
        ("ProgrammingLabour", S, TIME, "The stages' programming labour estimate, s (DspModel.calculateLabourHours; derived, written for readers)."),
        ("TotalLabour", S, TIME, "Engineering + programming + room tuning labour estimate, s (derived, written for readers)."),
    ]),
    "APK_TouchPanelLayout": ("IfcUnitaryControlElement", [
        ("PanelId", S, ID, "The Touch Panel Builder's panel id."),
        ("ScreenPreset", S, L, "The screen preset the glass is drawn on (10in, 7in, 15in, 22in); the type's ElementType too."),
        ("ResolutionWidth", S, I, "The glass's width, px."),
        ("ResolutionHeight", S, I, "The glass's height, px."),
        ("Pages", S, I, "Pages (tabs) of the layout."),
        ("Controls", S, I, "Controls (faders, knobs, buttons, meters ...) on all its pages."),
        ("Theme", S, L, "The device theme preset the glass wears."),
        ("LayoutHash", S, ID, "Content hash of the layout (touchPanelIfc.js layoutHash: pages, controls with their bindings and looks, theme): "
                               "the native layout the panel presents, kept in the IfcDocumentReference's JSON."),
        ("DeviceId", S, ID, "The panel's hardware identity (MAC or serial). Never an IP."),
    ]),
}

# P_TABLEVALUE: the measure of the DEFINED values (IfcSimplePropertyTemplate.SecondaryMeasureType); the
# row's measure is the defining one (the stage's id).
SECONDARY = {
    ("APK_DspChain", "StageGain"): R,
    ("APK_DspChain", "StageFrequency"): FREQ,
    ("APK_DspChain", "StageDelay"): TIME,
    ("APK_DspChain", "StageThreshold"): R,
    ("APK_DspChain", "StageEchoReturnLoss"): R,
    ("APK_DspChain", "StageBands"): I,
    ("APK_DspChain", "StageRoutes"): I,
    ("APK_DspChain", "StagePriority"): L,
}
