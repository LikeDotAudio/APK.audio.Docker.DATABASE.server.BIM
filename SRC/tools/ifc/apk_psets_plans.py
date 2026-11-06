# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""APK's property sets for the drawings, plans, sheets and schedules the editors write as IFC that no other
apk_psets_*.py module declares (ROAD-3582 r3), merged into apk_psets.APK. Same row shape as apk_psets.APK:
(name, TemplateType, measure, description). Each name, entity and measure is exactly what the writer puts in
the file:

  EDITORS.CAD.Like.audio  src/io/ifc/exportIfc.ts   APK_CadWall (a wall welded from several edges),
                                                    APK_CadSpace.EdgeIds
                          src/io/ifc/viewsIfc.ts    APK_View (a viewport's 'DRAWING' annotation, cad-9)
  EDITORS.DrawingSheet    js/ifc/sheetIfc.js        APK_DrawingSheet (the 'DRAWING_SHEET' annotation)
  EDITORS.FloorPlan       js/ifc/floorPlanIfc.js    APK_FloorPlan, APK_FloorPlanStorey, APK_FloorPlanRoom,
                                                    APK_RoomAcoustics, APK_FloorPlanDrop (cad-8)
  EDITORS.BOM             js/bomIfc.js              APK_Procurement (each IfcCostItem line)
  EDITORS.Readiness       js/readinessIfc.js        APK_Readiness (each device's IfcTask, bom-fm-4)
  bim/bench_ifc.py (read)                           APK_BenchInstance.SheetX / SheetY / SheetWidth / SheetHeight

The schematic's sets are apk_psets_schematic.py's, the panel and speaker editors' apk_psets_editors.py's, the
room's apk_psets_acoustic.py's, the power chain's apk_psets_power.py's; the CAD's other sets, the bench's,
the network plan's and SurfaceDesigner's are apk_psets.py's own.
"""

L, ID, TX, B, R, I = "IfcLabel", "IfcIdentifier", "IfcText", "IfcBoolean", "IfcReal", "IfcInteger"
LEN, POS = "IfcLengthMeasure", "IfcPositiveLengthMeasure"
S, LIST = "P_SINGLEVALUE", "P_LISTVALUE"

APK_PLANS = {
    # A wall the CAD welds from several edges: one IfcWall whose Axis polyline's i-th point is Vertices[i]
    # (a wall of one edge carries APK_CadEdge instead).
    "APK_CadWall": ("IfcWall", [
        ("EdgeIds", LIST, I, "The CAD edges the wall is made of, in run order."),
        ("Vertices", LIST, I, "The welded vertex ids along the run: the Axis polyline's i-th point is Vertices[i]."),
        ("Layer", S, ID, "The CAD layer id."),
        ("Edges", S, TX, "Each edge's id, v1, v2, groupId (and protected), as JSON, so the run re-welds on import."),
    ]),
    # A viewport of the drawing (cad-9): an IfcAnnotation ObjectType 'DRAWING' whose 'Annotation' frame is in
    # its own IfcGeometricRepresentationSubContext (TargetView, TargetScale).
    "APK_View": ("IfcAnnotation", [
        ("ViewId", S, ID, "The viewport id (also the subcontext's ContextIdentifier)."),
        ("Name", S, L, "The viewport's name."),
        ("Subtitle", S, L, "Its subtitle (also the annotation's Description)."),
        ("Bounds", LIST, LEN, "x1, y1, x2, y2 of the frame, mm."),
        ("Host", S, B, "Named by a host softapp, not found in the drawing."),
        ("Projection", S, L, "The IfcGeometricProjectionEnum word it was given (PLAN_VIEW, ELEVATION_VIEW ...)."),
        ("Scale", S, R, "The 1:n it prints at (also the subcontext's TargetScale)."),
    ]),
    # The paper (EDITORS.DrawingSheet): an IfcAnnotation ObjectType 'DRAWING_SHEET'; the title block is
    # IfcDocumentInformation, the revisions a chain of IfcDocumentInformationRelationship 'REVISION'.
    "APK_DrawingSheet": ("IfcAnnotation", [
        ("Schema", S, ID, "apk.drawingsheet/ifc@1: the native sheet this model is the twin of."),
        ("SheetId", S, ID, "The sheet's persistent id (the GlobalId's key)."),
        ("SheetSize", S, L, "The paper size word (A1, A3, ANSI D ...)."),
        ("Width", S, POS, "Paper width, mm."),
        ("Height", S, POS, "Paper height, mm."),
        ("SheetNumber", S, I, "This sheet's number in its set."),
        ("SheetTotal", S, I, "How many sheets the set has."),
        ("ScaleText", S, L, "The scale as the title block prints it (1:50, NTS ...)."),
        ("CurrentInRevisions", S, B, "False when the current revision is not listed in the revision table yet."),
    ]),
    # The floor plan (EDITORS.FloorPlan, cad-8): IfcProject ─ IfcSite ─ IfcBuilding ─ IfcBuildingStorey per
    # floor ─ IfcSpace per room, a drop an occurrence of its category's entity. Lengths in mm.
    "APK_FloorPlan": ("IfcProject", [
        ("Schema", S, ID, "apk.floorplan/ifc@1: the native plan this model is the twin of."),
        ("PlanId", S, ID, "The plan's persistent id (the GlobalId's key)."),
        ("ScaleRatio", S, R, "The print scale 1:n."),
        ("PixelsPerMetre", S, R, "The screen scale, px per metre."),
        ("Width", S, LEN, "The plan's drawn width, mm."),
        ("Height", S, LEN, "The plan's drawn height, mm."),
        ("ActiveFloorId", S, ID, "The floor the editor shows."),
        ("Extra", S, TX, "Plan fields with no IFC word or property here, as JSON."),
    ]),
    "APK_FloorPlanStorey": ("IfcBuildingStorey", [
        ("FloorId", S, ID, "The floor's persistent id."),
        ("Level", S, I, "The floor's level number."),
        ("ElevationAssumed", S, B, "The storey Elevation is (level - 1) x 4000 mm, not a stated elevation."),
        ("Extra", S, TX, "Floor fields with no IFC word or property here, as JSON."),
    ]),
    "APK_FloorPlanRoom": ("IfcSpace", [
        ("RoomId", S, ID, "The room's persistent id (also Pset_SpaceCommon.Reference)."),
        ("Name", S, L, "The room's name as the plan spells it."),
        ("Color", S, L, "The colour the room is drawn in, #rrggbb."),
        ("Extra", S, TX, "Room fields with no IFC word or property here, as JSON."),
    ]),
    # FloorPlan's design targets of a room (the Acoustic overlay's own are APK_RoomAcoustic): IFC has no
    # acoustic target for a space.
    "APK_RoomAcoustics": ("IfcSpace", [
        ("MeanAbsorption", S, "IfcNormalisedRatioMeasure", "The room's mean absorption coefficient, 0..1."),
        ("TargetRT60", S, "IfcTimeMeasure", "Target reverberation time RT60, s."),
        ("NCRating", S, R, "Target noise criterion (NC) rating."),
    ]),
    "APK_FloorPlanDrop": ("IfcElement", [
        ("DropId", S, ID, "The drop's persistent id (the GlobalId's key)."),
        ("Category", S, L, "The drop category (SPEAKER, MIC, VIDEO, AUDIO, DATA, POWER ...) that chose the entity."),
        ("Room", S, L, "The room the drop names, as the plan spells it."),
        ("Circuit", S, L, "The circuit it names, when that is not an IfcDistributionCircuit of the plan."),
        ("BimId", S, ID, "The BIM part id it was placed from (its type's APK_Part.PartId)."),
        ("BimRef", S, TX, "The BIM reference it was placed from (apk.bim.library@1 ref), as JSON."),
        ("Stage", S, L, "stub: placed without a BIM part."),
        ("Extra", S, TX, "Drop fields with no IFC word or property here, as JSON."),
    ]),
    # The BOM's cost lines (EDITORS.BOM): what procurement knows of a line that IfcCostItem has no word for.
    "APK_Procurement": ("IfcCostItem", [
        ("Status", S, L, "Specified | Quoted | Ordered."),
        ("LeadTime", S, "IfcDuration", "The supplier's lead time, an ISO 8601 duration (P3W)."),
        ("QuoteReference", S, ID, "The supplier quote the price came from."),
    ]),
    # The readiness plan (EDITORS.Readiness): each device's IfcTask (INSTALLATION), Status '<code> <stage>'.
    "APK_Readiness": ("IfcTask", [
        ("StageCode", S, ID, "The device's readiness stage code d0..d8 (Completion is stage/8)."),
    ]),
}

# sets declared elsewhere that these add to
APK_PLANS_EXTEND = {
    "APK_CadSpace": ("IfcSpace", [
        ("EdgeIds", LIST, I, "A declared room's own CAD edges, when it was drawn from them."),
    ]),
    # A bench twin written before the seat became an IfcAnnotation (APK_SheetSeat, simulation-bench-5) put the
    # seat here; bench_ifc.bench_from_ifc still reads it, and the twins BOM / Readiness keep whole carry it.
    "APK_BenchInstance": ("IfcElement", [
        ("SheetX", S, LEN, "Older twins: the seat on the bench sheet, x, mm (now APK_SheetSeat)."),
        ("SheetY", S, LEN, "Older twins: the seat on the bench sheet, y, mm."),
        ("SheetWidth", S, LEN, "Older twins: the seat's width on the sheet, mm."),
        ("SheetHeight", S, LEN, "Older twins: the seat's height on the sheet, mm."),
    ]),
}
