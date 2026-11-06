# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""APK's property sets for the network and RF pages' models saved as IFC (ROAD-3583: every page that saves a
model writes its .ifc twin through APKSoftapp.saveModel), merged into apk_psets.APK. Same row shape as
apk_psets.APK: (name, TemplateType, measure, description). The pages share one spine, js/netIfc.js.

  EDITORS.WirelessBuddy  js/rfIfc.js: the RF plan is an IfcDistributionSystem AUDIOVISUAL 'RF PLAN' (APK_RfPlan);
      each carrier a transmitter and a receiver IfcAudioVisualAppliance joined port to port over the air
      (WIRELESS ports, one IfcRelConnectsPorts); the carrier's frequency, power and coordination on the
      transmitter's port (APK_RfCarrier). Frequencies in Hz, power in W. IFC4X3_ADD2 has no carrier frequency
      on a port (Pset_AudioVisualApplianceTypeTuner is a tuner's own, on its type).
  DATATYPE.NetBox  js/netboxIfc.js: each device row an occurrence (APK_NetworkDevice: the row's words), in its
      site (IfcSite) and rack (IfcElementAssembly 'EquipmentRack', APK_RackPosition); each cable an
      IfcCableSegment between DATA ports, APK_Connection on it; the cable's termination kind on the port.
  DATATYPE.TopologyManifest  js/topologyIfc.js: each entity an occurrence in its room (IfcSpace), one DATA
      port carrying the address the manifest lists (APK_NetworkPort.IpAddress: a value it states, never
      identity); each link an IfcRelConnectsPorts; all of it one IfcDistributionSystem 'SITE NETWORK'.
  EDITORS.Device  js/deviceIfc.js: the device is its type (the BIM part's GlobalId when it is one) and one
      occurrence; what only the editor holds (category, depth, slots) is APK_DeviceEditor on the type.
"""
L, ID = "IfcLabel", "IfcIdentifier"
POS, FREQ = "IfcPositiveLengthMeasure", "IfcFrequencyMeasure"
S = "P_SINGLEVALUE"

APK_NETWORK = {
    "APK_RfPlan": ("IfcDistributionSystem", [
        ("MinFrequency", S, FREQ, "The low edge of the band the plan coordinates in, Hz."),
        ("MaxFrequency", S, FREQ, "The high edge of the band the plan coordinates in, Hz."),
    ]),
    "APK_RfCarrier": ("IfcDistributionPort", [
        ("CarrierId", S, ID, "The editor's id for the carrier (one transmitter -> receiver RF link)."),
        ("Frequency", S, FREQ, "The carrier's centre frequency, Hz (a plan value; what is on the air is discovery's)."),
        ("TransmitPower", S, "IfcPowerMeasure", "The transmitter's RF output power, W (10 mW = 0.01)."),
        ("Group", S, L, "The frequency group the carrier is coordinated in (G1, G2 ...)."),
        ("Channel", S, L, "The channel word the hardware shows for the carrier (Ch01 ...)."),
        ("AntennaZone", S, L, "The antenna zone the carrier is received in (Stage Left, Broadcast IEM ...)."),
        ("Coordination", S, L, "Clear | Conflict: the editor's guard-band and third-order intermod check when it was saved (derived)."),
    ]),
    "APK_NetworkDevice": ("IfcElement", [
        ("EntityId", S, ID, "The list's own id for the row (a topology entity id): a key of the file, never identity."),
        ("DeviceType", S, L, "The device type word the list gives (Cisco CBS350, DSP_CORE ...); the IFC type is named by it."),
        ("Role", S, L, "The device role the list gives (Switch, Processor ...)."),
        ("Status", S, L, "The status word the list gives (Active, Planned, Offline ...)."),
        ("ParentId", S, ID, "The list's id of what holds the device (a rack or room id)."),
        ("DeviceId", S, ID, "The bus identity the row was added by (MAC, else serial, else agent). Never an IP."),
    ]),
    "APK_Topology": ("IfcProject", [
        ("TopologyId", S, ID, "The topology manifest's id."),
        ("ConnectionCount", S, "IfcInteger", "The connection count the manifest states (its own figure, beside the links it lists)."),
    ]),
    "APK_DeviceEditor": ("IfcElementType", [
        ("EditorId", S, ID, "The Device editor's id for the device."),
        ("Category", S, L, "The store department the editor files it under (Audio, Network, Video ...)."),
        ("Depth", S, POS, "The chassis depth, mm."),
        ("SlotCount", S, "IfcInteger", "Expansion card slots in the chassis."),
        ("Slots", S, "IfcText", "The slots and the cards in them, as the editor holds them (JSON): the cards are no IFC elements yet."),
    ]),
}

# Sets declared elsewhere that these pages add to: their applicability and properties are ADDED to.
APK_NETWORK_EXTEND = {
    "APK_NetworkPort": ("IfcDistributionPort", [
        ("IpAddress", S, L, "The address a list shows for the interface (a value it states, never the device's identity)."),
        ("TerminationType", S, L, "interface | front-port | rear-port | console-port | power-port ...: the termination a DCIM cable lands on."),
    ]),
}
