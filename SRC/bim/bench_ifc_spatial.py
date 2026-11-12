# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BENCH MODEL, the spatial tree (bim/bench_ifc.py): racks placed in the space and what they
aggregate (frame, mounted units at their U), an occurrence's position, the derived roll-ups, and the
sheet / drawing seats (IfcAnnotation 'SheetSeat').
"""
import re

from . import ifc
from . import part as P
from . import rollup as R
from .bench_ifc_common import SHEET, _number, s
from .bench_ifc_racks import rack_facts, rig_node, rollup_props


class _Spatial:
    """_Model's spatial tree: racks, positions, roll-ups and seats (bim/bench_ifc.py)."""

    # ---- racks ----------------------------------------------------------------------------------------
    def rack_of(self, inst):
        """The rack ref an instance's mount names, when that is a rack on the bench (else None, and lost)."""
        mount = inst.get("mount")
        if mount is None:
            return None
        where = mount.get("in") if isinstance(mount, dict) else None
        if where not in self.racks or where == inst.get("ref"):
            self.lost.append(("%s.mount" % inst.get("ref"), "mounted in %r, which is no rack on the bench" % (where,)))
            return None
        return where

    def rack_place(self, ref):
        if ref not in self.rack_places:   # the rack stands at the room's origin until the bench says where
            self.rack_places[ref] = self.add("IFCLOCALPLACEMENT(%s,%s)" % (self.space_place, self.W.axis))
        return self.rack_places[ref]

    def mounted_place(self, inst, rack):
        """Relative to the rack: up FirstUnitHeight + (ru - 1) U; a rear device at the far rail, turned 180 degrees."""
        mount = inst["mount"]
        facts = rack_facts(self.racks[rack])
        ru = mount.get("ru")
        z = (facts["first_unit_mm"] or 0) + ((ru - 1) * P.RU_MM if _number(ru) is not None else 0)
        if str(mount.get("face") or "front").lower() == "rear":
            at = "IFCAXIS2PLACEMENT3D(%s,%s,%s)" % (
                self.add("IFCCARTESIANPOINT((%s,%s,%s))" % (ifc.f(facts["width_mm"] or 0), ifc.f(facts["depth_mm"] or 0), ifc.f(z))),
                self.add("IFCDIRECTION((0.,0.,1.))"), self.add("IFCDIRECTION((-1.,0.,0.))"))
        else:
            at = "IFCAXIS2PLACEMENT3D(%s,$,$)" % self.add("IFCCARTESIANPOINT((0.,0.,%s))" % ifc.f(z))
        return self.add("IFCLOCALPLACEMENT(%s,%s)" % (self.rack_place(rack), self.add(at)))

    def frame(self, ref, inst):
        """The rack's empty frame: an IfcFurniture typed by the part's frame type, at the rack's origin."""
        pid = inst.get("part")
        part = self.racks[ref]
        frame_type = self.frame_types.get(pid)
        gid = lambda *r: self.g("inst", ref, "frame", *r)  # noqa: E731
        place = self.add("IFCLOCALPLACEMENT(%s,%s)" % (self.rack_place(ref), self.W.axis))
        occ = self.element("IfcFurniture", gid(), "%s frame" % (inst.get("name") or ref), None, None, None,
                           placement=place, contained=False)
        if frame_type:
            self.typed.setdefault(frame_type, (pid + "/frame", []))[1].append(occ)
        facts = rack_facts(part)
        self.pset("APK_Rack", [("RackUnits", facts["capacity_u"]), ("StaticLoadRating", facts["load_rating_kg"]),
                               ("FirstUnitHeight", facts["first_unit_mm"]), ("UsableDepth", facts["usable_depth_mm"]),
                               ("RailStandard", facts["rail_standard"])], [occ], lambda *r: gid("APK_Rack", *r))
        self.held.setdefault(ref, []).insert(0, occ)

    def position(self, occ, ref, inst, gid):
        mount = inst.get("mount") or {}
        part = self.library.get(inst.get("part")) if inst.get("part") and self.library else None
        face = mount.get("face")
        if face is not None and face not in ("front", "rear"):
            self.lost.append(("%s.mount.face" % ref, "a rail face is 'front' or 'rear': %r" % (face,)))
            face = None
        self.pset("APK_RackPosition", [
            ("Rack", mount.get("in")), ("StartUnit", mount.get("ru")),
            ("RackUnits", ((part or {}).get("physical") or {}).get("rack_units")),
            ("Face", face.upper() if isinstance(face, str) else face)], [occ], lambda *r: gid("APK_RackPosition", *r))

    def rollups(self):
        """The derived roll-ups (bim/rollup.py): per rack, and the bench's heat on its space."""
        rig = R.rollup(rig_node(self.doc, self.library, self.racks))
        for res in rig["parts"]:
            ref = res["id"]
            if ref in self.racks and ref in self.occ:
                gid = lambda *r, ref=ref: self.g("inst", ref, "rollup", *r)  # noqa: E731
                self.pset("APK_PowerRollup", rollup_props(res), [self.occ[ref]], lambda *r: gid("APK_PowerRollup", *r))
                self.pset("APK_RackQuantities", [("LoadedGrossWeight", res["weightKg"])], [self.occ[ref]],
                          lambda *r: gid("APK_RackQuantities", *r))
        if rig["heatW"] is not None:
            self.pset("Pset_SpaceThermalLoad", [("EquipmentSensible", rig["heatW"])], [self.space],
                      lambda *r: self.g("space", "Pset_SpaceThermalLoad", *r))
        self.pset("APK_PowerRollup", rollup_props(rig), [self.space], lambda *r: self.g("space", "APK_PowerRollup", *r))

    def seat(self, occ, ref, sheet):
        """The instance's seat on the bench sheet: a placed, outlined IfcAnnotation assigned to its occurrence."""
        if not sheet:
            return
        x, y = _number(sheet.get("x")), _number(sheet.get("y"))
        if x is None or y is None:
            self.lost.append(("%s.sheet" % ref, "a seat is placed at x, y mm: %r" % (sheet,)))
            return
        gid = lambda *r: self.g("inst", ref, "seat", SHEET, *r)  # noqa: E731
        at = self.add("IFCAXIS2PLACEMENT3D(%s,$,$)" % self.add("IFCCARTESIANPOINT((%s,%s,0.))" % (ifc.f(x), ifc.f(y))))
        place = self.add("IFCLOCALPLACEMENT(%s,%s)" % (self.space_place, at))
        w, h = _number(sheet.get("w")), _number(sheet.get("h"))
        shape = "$"
        if w and h and w > 0 and h > 0:
            corners = [self.add("IFCCARTESIANPOINT((%s,%s))" % (ifc.f(px), ifc.f(py)))
                       for px, py in ((0, 0), (w, 0), (w, h), (0, h))]
            line = self.add("IFCPOLYLINE((%s))" % ",".join(corners + corners[:1]))
            rep = self.add("IFCSHAPEREPRESENTATION(%s,'Annotation','Curve2D',(%s))" % (self.seat_ctx, line))
            shape = self.add("IFCPRODUCTDEFINITIONSHAPE($,$,(%s))" % rep)
        ann = self.add("IFCANNOTATION('%s',%s,%s,%s,'SheetSeat',%s,%s,.USERDEFINED.)" % (
            gid(), self.oh, s(ref), s("Its seat on the bench sheet: a schematic place, not its room position"), place, shape))
        # placed in the space but not contained in it: what the space contains is its devices and cables
        self.add("IFCRELASSIGNSTOPRODUCT('%s',%s,'Sheet seat',$,(%s),$,%s)" % (gid("assigned"), self.oh, ann, occ))
        self.pset("APK_SheetSeat", [("Sheet", SHEET), ("Width", sheet.get("w")), ("Height", sheet.get("h"))], [ann],
                  lambda *r: gid("APK_SheetSeat", *r))

    def drawing_seat(self, occ, ref, seat):
        """The occurrence's seat on one CAD drawing sheet (ROAD-3690): an IfcAnnotation 'SheetSeat' assigned to
        its occurrence, as the bench seat is, naming the drawing and the sheet. Not placed and not outlined:
        BIM keeps only the index (projects.json); the drawing's IFC carries the occurrence where it is drawn."""
        drawing = str((seat or {}).get("drawing") or "").strip() if isinstance(seat, dict) else ""
        if not drawing:
            self.lost.append(("%s.seats" % ref, "a drawing seat names its drawing: %r" % (seat,)))
            return
        sheet = str(seat.get("sheet") or "").strip() or "Model"
        at = seat.get("at")
        if isinstance(at, str):   # 2026-11-11T18:00:00-0500 → IfcDateTime's 2026-11-11T18:00:00-05:00
            at = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", at.strip())
        gid = lambda *r: self.g("inst", ref, "seat", drawing, sheet, *r)  # noqa: E731
        ann = self.add("IFCANNOTATION('%s',%s,%s,%s,'SheetSeat',$,$,.USERDEFINED.)" % (
            gid(), self.oh, s(ref), s("Its seat on %s, sheet %s: where the project places it" % (drawing, sheet))))
        self.add("IFCRELASSIGNSTOPRODUCT('%s',%s,'Sheet seat',$,(%s),$,%s)" % (gid("assigned"), self.oh, ann, occ))
        placement = seat.get("placement")
        self.pset("APK_SheetSeat", [("Sheet", sheet), ("Drawing", drawing),
                                    ("Placement", str(placement) if placement not in (None, "") else None),
                                    ("AssignedAt", at or None)], [ann],
                  lambda *r: gid("APK_SheetSeat", *r))
