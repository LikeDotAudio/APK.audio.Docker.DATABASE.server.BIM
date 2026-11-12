# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""APK's property sets for the CAD's Flow schematic as IFC (EDITORS.CAD.Like.audio src/io/ifc/schematicIfc.ts,
IFC-CORE-DELTAS cad-6), merged into apk_psets.APK. Same row shape: (name, TemplateType, measure, description).

The schematic itself is ISO 16739: each connector an IfcRelConnectsPorts between IfcDistributionPorts nested on
the occurrences (RelatingPort the SOURCE side), a wire that is a real cable an IfcCableSegment as its
RealizingElement, each symbol an IfcAnnotation SYMBOL assigned to its occurrence by IfcRelAssignsToProduct
(APK_SheetSeat.Sheet 'Schematic'), a rack or kit an IfcElementAssembly, any other group an IfcGroup. Only what
the drawing needs to come back whole and IFC has no word for is here, each name and measure exactly as
schematicIfc.ts writes it.
"""

L, ID, TX, B, R, I = "IfcLabel", "IfcIdentifier", "IfcText", "IfcBoolean", "IfcReal", "IfcInteger"
S = "P_SINGLEVALUE"

APK_SCHEMATIC = {
    "APK_SchematicPort": ("IfcDistributionPort", [
        ("PortId", S, ID, "The CAD port id the schematic names this port by (bimPart portId)."),
    ]),
    # the drawn route of a connector: an IfcAnnotation 'WIRE' (Curve2D, GRAPH_VIEW)
    "APK_SchematicWire": ("IfcAnnotation", [
        ("ConnectorId", S, I, "The CAD connector id."),
        ("Connection", S, ID, "GlobalId of the IfcRelConnectsPorts the wire draws (absent when an end is not on the sheet)."),
        ("Label", S, L, "The wire's caption (also the relationship's Name)."),
        ("Layer", S, ID, "The CAD layer id."),
        ("Reversed", S, B, "Drawn sink to source: RelatingPort is the connector's `to` end."),
        ("RoutePoints", S, I, "How many of the polyline's points are the drawn route (0: drawn direct)."),
        ("HostKey", S, ID, "Drawn by a host softapp under this key."),
        ("FromPlacement", S, I, "An unjoined wire's from end: its placement id."),
        ("FromPort", S, ID, "An unjoined wire's from end: its port id."),
        ("ToPlacement", S, I, "An unjoined wire's to end: its placement id."),
        ("ToPort", S, ID, "An unjoined wire's to end: its port id."),
        ("Cable", S, TX, "An unjoined wire's cable, as JSON (a joined one is the IfcCableSegment realizing it)."),
        ("Net", S, L, "The net the wire is on (flow/wires.ts): every pin joined by wires, named by its oldest wire."),
    ]),
    "APK_SchematicGroup": ("IfcGroup,IfcElementAssembly", [
        ("GroupId", S, I, "The CAD group id."),
        ("Layer", S, ID, "The CAD layer id."),
        ("SourceKind", S, L, "What the group stands for outside the drawing (rack, kit, room, host ...)."),
        ("SourceId", S, ID, "That thing's own id."),
        ("HostKey", S, ID, "Made by a host softapp under this key."),
    ]),
    # layout only, never a physical position
    "APK_SchematicLayout": ("IfcGroup,IfcElementAssembly", [
        ("Pad", S, R, "Drawing units of clearance between the contents and the drawn box."),
        ("Collapsed", S, B, "Folded shut on the sheet."),
        ("LabelWidth", S, R, "Drawing units kept clear to the right of the frame for the name."),
    ]),
}

# sets declared in apk_psets.py that the schematic adds to
APK_SCHEMATIC_EXTEND = {
    "APK_Placement": ("IfcElement", [
        ("DefinitionId", S, ID, "A catalogue block's Flow definition id (also its ObjectType); a BIM block's is its part."),
        ("Extra", S, TX, "Placement fields the drawing has no property for, as JSON."),
        ("Ports", S, TX, "The ports THIS device gained beyond its type's (a connector dropped on it), as JSON: the CAD's Port shape. The instance's, never the part type's (ROAD-3688)."),
        ("PortConnectors", S, TX, "The connector this device has at a port its type left unknown or guessed, by port id, as JSON (ROAD-3688)."),
    ]),
}
