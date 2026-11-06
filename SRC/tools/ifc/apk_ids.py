# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell + ifctester (pip install ifcopenshell ifctester). Never imported by the server.
"""APK.audio's information requirements as a buildingSMART IDS file (IFC4X3_ADD2).

This replaces the private JSON "schemas" (pset-av-device, port-topology, electrical-distribution,
mechanical-assembly): IDS is the standard way to say what an IFC model must carry.
Usage: python apk_ids.py out.ids [model.ifc ...]   writes the IDS, then checks each model against it.
"""
import sys
from ifctester import ids, reporter

S = ["IFC4X3_ADD2"]

def spec(name, desc, applies, requires, minOccurs=0):
    sp = ids.Specification(name=name, description=desc, ifcVersion=S, minOccurs=minOccurs)
    sp.applicability += applies
    sp.requirements += requires
    return sp

def P(pset, prop, dt=None, value=None, card="required"):
    return ids.Property(propertySet=pset, baseName=prop, dataType=dt, value=value, cardinality=card)

def build():
    i = ids.Ids(title="APK.audio AV, power and rigging requirements", version="1",
                description="ISO 16739-1:2024. Standard Pset names first; APK_* only for what IFC has no word for.")
    i.specifications += [
        spec("Every AV / comms / instrument type names its maker",
             "Pset_ManufacturerTypeInformation on the type (the BIM part).",
             [ids.Entity(name=ids.Restriction(options={"enumeration": ["IFCAUDIOVISUALAPPLIANCETYPE", "IFCCOMMUNICATIONSAPPLIANCETYPE",
                                                        "IFCFLOWINSTRUMENTTYPE", "IFCELECTRICAPPLIANCETYPE"]}))],
             [P("Pset_ManufacturerTypeInformation", "Manufacturer", "IFCLABEL"),
              P("Pset_ManufacturerTypeInformation", "ModelReference", "IFCLABEL")]),
        # "every occurrence is typed by a part" is NOT expressible in IDS 1.0 (partOf has no
        # IfcRelDefinesByType relation), so the test oracle checks it (bim-core-1).
        spec("Mains power ports name their connector",
             "ELECTRICAL ports: ElectricalConnectionType (IEC C14, powerCON TRUE1, …) and gender.",
             [ids.Entity(name="IFCDISTRIBUTIONPORT"), ids.Attribute(name="SystemType", value="ELECTRICAL")],
             [P("Pset_DistributionPortTypeCable", "ElectricalConnectionType", "IFCLABEL"),
              P("Pset_DistributionPortTypeCable", "ConnectionGender", "IFCLABEL")]),
        spec("Audio, control and data terminals name their connector",
             "Euroblock / Phoenix, XLR, RJ45/etherCON … as ElectricalConnectionType + ConnectionSubtype.",
             [ids.Entity(name="IFCDISTRIBUTIONPORT"),
              ids.Attribute(name="SystemType", value=ids.Restriction(options={"enumeration": ["AUDIOVISUAL", "CONTROL", "DATA"]}))],
             [P("Pset_DistributionPortTypeCable", "ElectricalConnectionType", "IFCLABEL")]),
        spec("Network ports list their protocols",
             "Dante, AES67, SMPTE ST 2110, PTPv2 … in Protocols (a list of IfcIdentifier).",
             [ids.Entity(name="IFCDISTRIBUTIONPORT"), ids.Attribute(name="SystemType", value="DATA")],
             [P("Pset_DistributionPortTypeCable", "Protocols", "IFCIDENTIFIER")]),
        spec("Powered AV types carry their electrical ratings and heat",
             "RatedVoltage (bounded, V) and HeatDissipation (W) — standard names since ISO 16739-1:2024.",
             [ids.Entity(name=ids.Restriction(options={"enumeration": ["IFCAUDIOVISUALAPPLIANCETYPE", "IFCCOMMUNICATIONSAPPLIANCETYPE"]}))],
             [P("Pset_ElectricalDeviceCommon", "RatedVoltage", "IFCELECTRICVOLTAGEMEASURE"),
              P("Pset_ElectricalDeviceCommon", "HeatDissipation", "IFCPOWERMEASURE")]),
        spec("Distribution boards carry their rating",
             "Board RatedCurrent and poles.",
             [ids.Entity(name=ids.Restriction(options={"enumeration": ["IFCELECTRICDISTRIBUTIONBOARD", "IFCELECTRICDISTRIBUTIONBOARDTYPE"]}))],
             [P("Pset_ElectricalDeviceCommon", "RatedCurrent", "IFCELECTRICCURRENTMEASURE"),
              P("Pset_ElectricalDeviceCommon", "NumberOfPoles", "IFCCOUNTMEASURE")]),  # the template measure (IfcCountMeasure)
        spec("Circuit breakers carry breaking capacity",
             "ICU60947 in A (25 kA = 25000).",
             [ids.Entity(name=ids.Restriction(options={"enumeration": ["IFCPROTECTIVEDEVICE", "IFCPROTECTIVEDEVICETYPE"]}),
                         predefinedType="CIRCUITBREAKER")],
             [P("Pset_ProtectiveDeviceTypeCircuitBreaker", "ICU60947", "IFCELECTRICCURRENTMEASURE")]),
        spec("Fasteners are sized occurrences, never a quantity string",
             "One IfcMechanicalFastener per bolt/screw with NominalDiameter (mm).",
             [ids.Entity(name="IFCMECHANICALFASTENER")],
             [ids.Attribute(name="NominalDiameter")]),
        # the other half of the schematic rule (every IfcRelConnectsPorts SOURCE -> SINK) is oracle.connection_problems:
        # IDS 1.0 cannot reach a relationship's ports
        spec("Every port a schematic joins says which way the signal runs",
             "SOURCE, SINK or SOURCEANDSINK on each port the CAD schematic names (APK_SchematicPort), never NOTDEFINED.",
             [ids.Entity(name="IFCDISTRIBUTIONPORT"), P("APK_SchematicPort", "PortId", "IFCIDENTIFIER")],
             [ids.Attribute(name="FlowDirection", value=ids.Restriction(options={"enumeration": ["SOURCE", "SINK", "SOURCEANDSINK"]}))]),
        spec("Flown or rigging elements carry a safe working load",
             "APK_Rigging.SafeWorkingLoad (kg): IFC4.3 has no SWL property.",
             [ids.Entity(name=ids.Restriction(options={"enumeration": ["IFCDISCRETEACCESSORY", "IFCTRANSPORTELEMENT"]}))],
             [P("APK_Rigging", "SafeWorkingLoad", "IFCMASSMEASURE")]),
        # the network plan (bim/network.py): a subnet is an IfcDistributionSystem DATA, ObjectType 'SUBNET'
        spec("Planned subnets carry their prefix",
             "Each DATA system with ObjectType SUBNET carries APK_Subnet.Cidr (IFC has no IP vocabulary).",
             [ids.Entity(name="IFCDISTRIBUTIONSYSTEM", predefinedType="DATA"), ids.Attribute(name="ObjectType", value="SUBNET")],
             [P("APK_Subnet", "Cidr", "IFCLABEL")]),
        # a VLAN is an IfcDistributionSystem DATA, ObjectType 'VLAN' (bim/network.py; the IPAM and Switch editors
        # plan it on the bench): its 802.1Q id in APK_Vlan, its Reference 'vlan/<id>'
        spec("Planned VLANs carry their 802.1Q id",
             "Each DATA system with ObjectType VLAN carries APK_Vlan.VlanId (1..4094) and Pset_DistributionSystemCommon.Reference vlan/<id>.",
             [ids.Entity(name="IFCDISTRIBUTIONSYSTEM", predefinedType="DATA"), ids.Attribute(name="ObjectType", value="VLAN")],
             [P("APK_Vlan", "VlanId", "IFCINTEGER",
                value=ids.Restriction(options={"minInclusive": 1, "maxInclusive": 4094}, base="integer")),
              P("Pset_DistributionSystemCommon", "Reference", "IFCIDENTIFIER",
                value=ids.Restriction(options={"pattern": "vlan/[0-9]+"}))]),
        # a planned media stream is an IfcDistributionCircuit carrying APK_MediaStream (bim/network.py, the MoIP
        # editor; SNP sender legs): AUDIOVISUAL, a multicast destination group and a UDP port. Live routing stays IS-05.
        spec("Planned media streams name their multicast destination",
             "Each IfcDistributionCircuit with APK_MediaStream is AUDIOVISUAL and carries MulticastGroup (an IPv4 224/4 "
             "or IPv6 ff00::/8 group) and UdpPort (1..65535).",
             [ids.Entity(name="IFCDISTRIBUTIONCIRCUIT"),
              ids.Property(propertySet="APK_MediaStream", baseName=ids.Restriction(options={"pattern": "[A-Za-z]+"}))],
             [ids.Attribute(name="PredefinedType", value="AUDIOVISUAL"),
              P("APK_MediaStream", "MulticastGroup", "IFCLABEL",
                value=ids.Restriction(options={"pattern": "(22[4-9]|23[0-9])(\\.[0-9]{1,3}){3}|[fF][fF][0-9a-fA-F:.]+"})),
              P("APK_MediaStream", "UdpPort", "IFCINTEGER",
                value=ids.Restriction(options={"minInclusive": 1, "maxInclusive": 65535}, base="integer"))]),
        # a space inside a space is fine: ifctester walks the aggregation up to the storey
        spec("Every space is part of a storey",
             "Each IfcSpace is aggregated (IfcRelAggregates, directly or through a parent space) under an IfcBuildingStorey.",
             [ids.Entity(name="IFCSPACE")],
             [ids.PartOf(name="IFCBUILDINGSTOREY", relation="IFCRELAGGREGATES")]),
    ]
    return i

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "apk-av.ids"
    spec_ = build(); spec_.to_xml(out); print("wrote", out, len(spec_.specifications), "specifications")
    import ifcopenshell
    for path in sys.argv[2:]:
        spec_ = ids.open(out); spec_.validate(ifcopenshell.open(path))
        r = reporter.Console(spec_); r.report()
