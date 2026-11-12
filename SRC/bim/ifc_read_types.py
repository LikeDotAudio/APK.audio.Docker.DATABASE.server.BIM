# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""IFC IN, the type (bim/ifc_read.py, layer 2): every IfcTypeProduct with a maker becomes an
apk.bim.part/1 — parts_from_ifc(text) / part_from_ifc(text), its kit, its rack frame, its body box.
"""
from . import ifc as W
from . import ifc_block
from . import part as P
from .data import ifc_vocab as V
from .ifc_step import Enum, Ref, _arg, _refs_in, deref, entities_by_type, is_type_object, ports, referrers
from .ifc_read_file import _File, _json_value, _minimal_block_type, _template, reverse_mapping
from .ifc_read_ports import _rows


# ---- the type

def _body_box(F, t):
    """(width, depth, height) mm of the type's swept rectangle (IfcRepresentationMap), else None."""
    for mid in _refs_in(_arg(t, 6)):
        rmap = F.f.by_id.get(mid)
        shape = deref(F.f, _arg(rmap, 1)) if rmap else None
        for item in _refs_in(_arg(shape, 3)) if shape else ():
            solid = F.f.by_id.get(item)
            if not solid or solid.type != "IFCEXTRUDEDAREASOLID":
                continue
            prof = deref(F.f, _arg(solid, 0))
            if prof and prof.type == "IFCRECTANGLEPROFILEDEF":
                return F.mm(_arg(prof, 3)), F.mm(_arg(prof, 4)), F.mm(_arg(solid, 3))
    return None


def _attr(t, name):
    sch = ifc_block.schema()["entities"]
    ent = next((k for k in sch if k.upper() == t.type), None)
    order = sch[ent]["attributes"] if ent else ["GlobalId", "OwnerHistory", "Name", "Description",
                                                  "ApplicableOccurrence", "HasPropertySets", "RepresentationMaps",
                                                  "Tag", "ElementType", "PredefinedType"]
    if name not in order:
        return None
    return _arg(t, order.index(name))


def _entity_name(t):
    sch = ifc_block.schema()["entities"]
    return next((k for k in sch if k.upper() == t.type), None)


def _type_part(F, t, library_sets=(), maker=None):
    """(part, report) for one IfcTypeProduct."""
    report = {"type": "#%d=%s" % (t.id, t.type), "dropped": []}
    sets = F.sets(F.defs_of(t)) + list(library_sets)
    by = {}
    for name, _, props in sets:
        by.setdefault(name, {}).update(props)
    mti = by.pop("Pset_ManufacturerTypeInformation", {})
    apk = by.pop("APK_Part", {})
    entity = _entity_name(t)
    pre = _attr(t, "PredefinedType")
    pre = pre.value if isinstance(pre, Enum) else "NOTDEFINED"
    et = _attr(t, "ElementType")
    et = et if isinstance(et, str) and et else None
    tname = _arg(t, 2) if isinstance(_arg(t, 2), str) else None
    part = {}
    manufacturer = mti.get("Manufacturer")
    model = mti.get("ModelReference") or mti.get("ModelLabel") or tname
    pid = apk.get("PartId")
    if pid and "/" in str(pid):
        part["id"] = pid
        part["maker"] = pid.split("/", 1)[0]
    if manufacturer:
        part["manufacturer"] = manufacturer
    if model:
        part["model"] = model
    part["name"] = mti.get("ModelLabel") or tname
    if mti.get("ArticleNumber"):
        part["part_number"] = mti["ArticleNumber"]
    desc = _arg(t, 3)
    if isinstance(desc, str) and desc:
        part["description"] = desc
    for key, prop in (("category", "Category"), ("class", "Class"), ("symbol", "Symbol")):
        if apk.get(prop):
            part[key] = apk[prop]
    if entity and "category" not in part:   # a foreign type: the mapping read backwards
        cat, cls = reverse_mapping(entity, pre, et)
        part["category"] = cat
        if cls:
            part["class"] = cls
    if "id" not in part and (part.get("manufacturer") or maker) and part.get("model"):
        mk = P.slug(part.get("manufacturer") or maker)
        part["maker"] = mk
        part["id"] = P.part_id(mk, part["model"])
    if not part.get("manufacturer") and maker:
        part["manufacturer"] = maker
    phys = {}
    if apk.get("Mount"):
        phys["mount"] = apk["Mount"]
    for attr, key in W.FASTENER_SIZE:   # IfcMechanicalFastenerType.NominalDiameter / NominalLength
        size = F.mm(_attr(t, attr)) if entity == "IfcMechanicalFastenerType" else None
        if isinstance(size, (int, float)) and size > 0:
            phys[key] = size
    box = _body_box(F, t)
    if box and all(isinstance(x, (int, float)) and x > 0 for x in box):
        phys["width_mm"], phys["depth_mm"], phys["height_mm"] = box
    block = {"psets": {}, "qto": {}}
    for name in sorted(by):
        props = by[name]
        if name.startswith("Qto_") or name == V.mapping()["weight_fallback"]["set"]:
            for k, v in props.items():
                if k == "GrossWeight":
                    w = F.kg(v.get("value") if isinstance(v, dict) else v)
                    if w is not None:
                        block["qto"]["GrossWeight"] = w
                else:
                    report["dropped"].append("%s.%s: only GrossWeight is kept in the part" % (name, k))
            continue
        if not _template(name):
            report["dropped"].append("%s: not an IFC4X3 property set nor an APK_ one" % name)
            continue
        vals = {}
        for k, v in props.items():
            jv = _json_value(name, k, v, report["dropped"])
            if jv is None:
                continue
            if name == "APK_AVDevice" and k == "RackUnits":
                phys["rack_units"] = jv
                continue
            vals[k] = jv
        if vals:
            block["psets"][name] = vals
    if mti:   # the identity is the part's own; anything else the maker said stays in the block
        rest = {k: v for k, v in mti.items() if k not in ("Manufacturer", "ModelReference", "ModelLabel", "ArticleNumber")}
        rest = {k: jv for k, jv in ((k, _json_value("Pset_ManufacturerTypeInformation", k, v, report["dropped"]))
                                   for k, v in rest.items()) if jv is not None}
        if rest:
            block["psets"]["Pset_ManufacturerTypeInformation"] = rest
    block = {k: v for k, v in block.items() if v}
    part["physical"] = phys
    if block:
        part["ifc"] = block
    rows = _rows(F, t, report)
    if not rows:   # a foreign file may nest the ports on an occurrence only: the first typed one's
        for rel in referrers(F.f, t.id, "IFCRELDEFINESBYTYPE", 5):
            occ = next((o for o in (F.f.by_id.get(i) for i in _refs_in(_arg(rel, 4))) if o and ports(F.f, o)), None)
            if occ:
                rows = _rows(F, occ, report)
                report["ports_from"] = "#%d=%s" % (occ.id, occ.type)
                break
    if rows:
        part["ports"] = rows
    kit = _kit(F, t)
    if kit:
        part["assembly"] = kit
    if entity and pre == "USERDEFINED" and not et:   # CorrectPredefinedType wants the word: the class, else the name
        et = part.get("class") or part.get("name") or part.get("model")
    if entity:
        written = {"entity": entity, "predefined": pre, "element_type": et}
        part["ifc"] = dict(part.get("ifc") or {})
        mini = _minimal_block_type(part, written)
        if mini is None:
            report["dropped"].append("%s %s: the hub mapping table cannot say this type" % (entity, pre))
            mini = {k: v for k, v in part["ifc"].items() if k not in ("entity", "predefined_type", "element_type")}
        if mini:
            part["ifc"] = mini
        else:
            part.pop("ifc")
    else:
        report["dropped"].append("%s: not a type entity of the hub mapping table" % t.type)
    if F.unhandled:
        report["unhandled"] = dict(F.unhandled)
    return part, report


_PLACE = {"SITE": "site", "FACTORY": "factory"}


def _kit(F, t):
    """The part's `assembly` from its type's Type Element Aggregation (ifc.write_kit): the type aggregates
    ACCESSORY_ASSEMBLY occurrences (AssemblyPlace = place), each aggregating one element per unit whose
    APK_KitComponent names the line (PartId, Role, Line); qty = the units of a line. [] when none."""
    lines = {}
    for rel in referrers(F.f, t.id, "IFCRELAGGREGATES", 4):
        for asm in (F.f.by_id.get(i) for i in _refs_in(_arg(rel, 5))):
            if asm is None or asm.type != "IFCELEMENTASSEMBLY":
                continue
            place = _arg(asm, 8)
            place = _PLACE.get(place.value) if isinstance(place, Enum) else None
            for sub in referrers(F.f, asm.id, "IFCRELAGGREGATES", 4):
                for unit in (F.f.by_id.get(i) for i in _refs_in(_arg(sub, 5))):
                    if unit is None:
                        continue
                    kc = next((props for name, _, props in F.sets(F.defs_of(unit)) if name == "APK_KitComponent"), None)
                    if not kc or not kc.get("PartId") or not isinstance(kc.get("Line"), int):
                        continue
                    line = lines.setdefault(kc["Line"], {"part": kc["PartId"], "qty": 0, "role": kc.get("Role"),
                                                          "place": place})
                    line["qty"] += 1
    return [{k: v for k, v in lines[i].items() if v is not None} for i in sorted(lines)]


def _frame_pairs():
    """{(ASSEMBLY ENTITY, FRAME ENTITY)} of the mapping's class rules that give a rack its frame."""
    out = set()
    for r in V.mapping()["classes"]:
        fr = r.get("frame") or {}
        if r.get("entity") and fr.get("entity"):
            out.add((r["entity"].upper(), fr["entity"].upper()))
    return out


def _is_frame(F, t):
    """A rack's frame type (ifc.write_frame): aggregated into the assembly type it is the frame of. It is
    part of that part's file, not a part of its own."""
    pairs = _frame_pairs()
    if not any(t.type == fe for _, fe in pairs):
        return False
    for rel in referrers(F.f, t.id, "IFCRELAGGREGATES", 5):
        whole = F.f.by_id.get(_arg(rel, 4).id) if isinstance(_arg(rel, 4), Ref) else None
        if whole is not None and (whole.type, t.type) in pairs:
            return True
    return False


def _types(F):
    """The type objects a file offers: declared in a library, typing an occurrence, or just there
    (not a rack's frame: it belongs to the rack's type)."""
    seen, out = set(), []
    for e in F.f.entities:
        if e.type and e.type not in ("IFCRELDEFINESBYTYPE",) and is_type_object(e.type) and e.id not in seen:
            if e.type in ("IFCTYPEOBJECT", "IFCPROPERTYSETTEMPLATE") or _is_frame(F, e):
                continue
            seen.add(e.id)
            out.append(e)
    return out


def _library_apk_part(F):
    """APK_Part on an IfcProjectLibrary: what a non-physical part's file carries (ifc.py writes no type)."""
    out = []
    for lib in entities_by_type(F.f, "IFCPROJECTLIBRARY"):
        for name, d, props in F.sets(F.defs_of(lib)):
            if name == "APK_Part":
                out.append((lib, props))
    return out


def parts_from_ifc(text, maker=None):
    """[(part, report)] for every type in an IFC file. A part here is the importer's raw dict:
    run part.normalise() on it (Library.save does) before comparing or storing.
    `maker` names the manufacturer of types that do not say (a PUT's path)."""
    F = _File(text)
    out = []
    types = _types(F)
    for t in types:
        out.append(_type_part(F, t, maker=maker))
    if not types:
        for lib, apk in _library_apk_part(F):
            part, report = {}, {"type": "#%d=IFCPROJECTLIBRARY" % lib.id, "dropped": []}
            pid = apk.get("PartId")
            if pid and "/" in str(pid):
                part["id"], part["maker"] = pid, pid.split("/", 1)[0]
            if isinstance(_arg(lib, 2), str):
                part["name"] = lib.args[2]
            for key, prop in (("category", "Category"), ("class", "Class"), ("symbol", "Symbol")):
                if apk.get(prop):
                    part[key] = apk[prop]
            if apk.get("Mount"):
                part["physical"] = {"mount": apk["Mount"]}
            report["dropped"].append("not a physical element: ifc.py writes no type, so no maker / model")
            out.append((part, report))
    return out


def part_from_ifc(text, pid=None, maker=None):
    """The one part an IFC file is (or, of several types, the one whose id is `pid`), not normalised.
    Raises StepError on a malformed file and LookupError when there is no such type."""
    found = parts_from_ifc(text, maker=maker)
    if pid:
        hit = [p for p, _ in found if p.get("id") == pid]
        if hit:
            return hit[0]
        if len(found) == 1:
            return found[0][0]
        raise LookupError("no type in the file is %s (it has %s)" % (pid, ", ".join(str(p.get("id")) for p, _ in found) or "none"))
    if len(found) != 1:
        raise LookupError("the file has %d types; name the one to import" % len(found))
    return found[0][0]
