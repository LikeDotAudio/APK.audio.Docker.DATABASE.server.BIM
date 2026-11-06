# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BILL OF MATERIALS IS A QUERY OVER OCCURRENCES (ROAD-3582 bom-fm-1).

    GET /api/bim/bom?rig=bench        apk.bim.bom/1: one line per TYPE (BIM part), qty = its occurrences
    GET /api/bim/bom.ifc?rig=bench    the rig as IFC4X3_ADD2 with every kit expanded (bench_ifc kits=True)

Nobody types a quantity. Each bench instance is one occurrence of its part; each of its part's `assembly`
lines (part.py: {part, qty, role, place}) adds `qty` occurrences of the line's part, one per unit (4 screws =
4 fastener occurrences), and a kit member's own kit is expanded under it in turn (a cycle is cut and named in
`warnings`). Grouped by part id, so a line's qty is exactly the count of its occurrences, which is what the
IFC says too: in bom.ifc each line is a type object and qty == the occurrences IfcRelDefinesByType relates to
it (tests/test_bom.py: ifcopenshell.util.element.get_types).

In IFC a kit is the device occurrence's decomposition (the IFC4X3 "Type Element Aggregation" its type
declares, bim/ifc.py write_kit): the device IfcRelAggregates one IfcElementAssembly ACCESSORY_ASSEMBLY per
AssemblyPlace (SITE / FACTORY / NOTDEFINED), which aggregates the units, each typed by its member's own
type and carrying APK_KitComponent (PartId, Role, Line, Of). Kit units are parts of their device, so they
are not contained in the space themselves.

GlobalIds are the bench model's role grammar (contracts src/ifc/guid.ts): a device bench/<name>/inst/<ref>,
its kit assembly .../kit/<site|factory|any>, a unit .../kit/<line>/<n>, a unit's own kit below it. A unit's
ref is <ref>/kit/<line>/<n>. Screws are square-drive (Robertson), the house rule: a screw line says so in
`drive`, and part.problems() refuses a screw type naming another drive. Standard library only.
"""
from . import ifc
from . import part as P

SCHEMA = "apk.bim.bom/1"
RIGS = ("bench",)
MAX_DEPTH = 8
ROBERTSON = "Robertson (square-drive)"


def kit_tree(library, pid, roles, ref, path=(), warnings=None):
    """The expanded kit of ONE occurrence of part `pid`, whose GlobalId roles are `roles` and ref `ref`:
    [{"place", "enum", "roles", "units": [{"line", "n", "part", "role", "place", "ref", "roles", "member",
    "kit"}]}] by place (ifc.kit_groups order). `path` is the chain of part ids above (the cycle guard)."""
    warnings = warnings if warnings is not None else []
    part = library.get(pid) if pid and library else None
    if not part:
        return []
    path = path + (pid,)
    out = []
    for word, enum_, lines in ifc.kit_groups(part):
        key = word or "any"
        group = {"place": word, "enum": enum_, "roles": roles + ("kit", key), "units": []}
        for i, line in lines:
            member = library.get(line["part"])
            if member is None:
                warnings.append("%s: kit line %d names %s, which the library does not have" % (pid, i, line["part"]))
            nested = line["part"] in path or len(path) >= MAX_DEPTH
            if nested and member is not None:
                warnings.append("%s: kit line %d (%s) %s; its own kit is not expanded" % (
                    pid, i, line["part"], "is a cycle" if line["part"] in path else "is %d deep" % MAX_DEPTH))
            for n in range(1, line["qty"] + 1):
                uroles = roles + ("kit", str(i), str(n))
                uref = "%s/kit/%d/%d" % (ref, i, n)
                unit = {"line": i, "n": n, "part": line["part"], "role": line["role"], "place": word,
                        "ref": uref, "roles": uroles, "member": member, "of": ref,
                        "kit": [] if nested else kit_tree(library, line["part"], uroles, uref, path, warnings)}
                group["units"].append(unit)
        out.append(group)
    return out


def occurrences(doc):
    """The rig's own occurrences: (ref, part id, name, GlobalId roles) of every bench instance."""
    for inst in doc.get("instances") or []:
        ref = inst.get("ref")
        yield ref, inst.get("part"), inst.get("name"), ("inst", ref)


def _line(part, pid):
    if not part:
        return {"type": pid, "missing": True, "qty": 0, "occurrences": []}
    t = ifc.type_for(part)
    out = {"type": pid, "manufacturer": part.get("manufacturer"), "maker": part.get("maker"),
           "model": part.get("model"), "part_number": part.get("part_number"), "name": part.get("name"),
           "category": part.get("category"), "class": part.get("class"), "stage": part.get("stage"),
           "ifc": {k: v for k, v in (("entity", t.get("entity")), ("predefined_type", t.get("predefined")),
                                     ("element_type", t.get("element_type"))) if v},
           "ref": P.ref(part), "qty": 0, "occurrences": []}
    if t.get("entity") == "IfcMechanicalFastenerType" and t.get("predefined") == "SCREW":
        out["drive"] = ROBERTSON
    return {k: v for k, v in out.items() if v not in (None, "", {})}


def body(doc, library, rig="bench"):
    """apk.bim.bom/1 for a rig's stored document."""
    name = doc.get("name") or "Bench"
    lines, warnings = {}, []

    def add(pid, occ):
        key = pid or "unidentified/none"
        if key not in lines:
            lines[key] = _line(library.get(pid) if pid and library else None, key)
        lines[key]["occurrences"].append(occ)
        lines[key]["qty"] += 1

    def walk(groups):
        for group in groups:
            for u in group["units"]:
                add(u["part"], {"ref": u["ref"], "globalId": ifc.guid("bench", name, *u["roles"]), "of": u["of"],
                                "role": u["role"], **({"place": u["place"]} if u["place"] else {})})
                walk(u["kit"])

    devices = 0
    for ref, pid, oname, roles in occurrences(doc):
        devices += 1
        add(pid, {k: v for k, v in (("ref", ref), ("globalId", ifc.guid("bench", name, *roles)), ("name", oname)) if v})
        walk(kit_tree(library, pid, roles, ref, warnings=warnings))
    items = sorted(lines.values(), key=lambda l: (all("of" in o for o in l["occurrences"]), l["type"]))
    for line in items:
        line["kit"] = all("of" in o for o in line["occurrences"])
    return {"schema": SCHEMA, "rig": rig, "name": name, "lines": items,
            "totals": {"types": len(items), "occurrences": sum(l["qty"] for l in items), "devices": devices,
                       "kit_units": sum(l["qty"] for l in items) - devices},
            "warnings": list(dict.fromkeys(warnings))}


def ifc_text(doc, library):
    """bom.ifc: the rig model with every kit expanded."""
    from . import bench_ifc
    return bench_ifc.build(doc, library, kits=True)
