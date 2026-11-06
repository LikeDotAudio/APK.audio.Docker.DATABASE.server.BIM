# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BILL OF MATERIALS IS A QUERY OVER OCCURRENCES (ROAD-3582 bom-fm-1).

    GET /api/bim/bom?rig=bench        apk.bim.bom/1: one line per TYPE (BIM part), qty = its occurrences
    GET /api/bim/bom.ifc?rig=bench    the rig as IFC4X3_ADD2 with every kit expanded (bench_ifc kits=True)
    GET /api/bim/bom?rig=<drawing>[&project=<p>]
                                      the same lines over a CAD drawing's placements (ROAD-3582 r4): the drawing's
                                      .ifc twin as the model archive holds it (Storage-Portal /api/files/ifc/<p>/,
                                      <p> = the drawing id unless named; the newest <drawing>[-<UTC>].ifc there,
                                      APKSoftapp.storeModel's naming), 404 bom_drawing_not_stored when there is none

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

A DRAWING's occurrences are what its .ifc says (drawing_occurrences): every occurrence an IfcRelDefinesByType
types, its part the type's APK_Part.PartId, else the type's Tag (the CAD writes both). Its GlobalId is the
file's own; its ref its Tag, else that GlobalId. An occurrence the file already decomposes (IfcRelAggregates)
carries its own kit: its members are counted as they are (`of` = the device's ref) and the library kit is not
added to it. Any other occurrence's kit is expanded from the library as for the bench; those units are not in
the file, so their GlobalIds are derived, uuid5 of drawing/<id>/occ/<device GlobalId>/kit/<line>/<n>.

GlobalIds are the bench model's role grammar (contracts src/ifc/guid.ts): a device bench/<name>/inst/<ref>,
its kit assembly .../kit/<site|factory|any>, a unit .../kit/<line>/<n>, a unit's own kit below it. A unit's
ref is <ref>/kit/<line>/<n>. Screws are square-drive (Robertson), the house rule: a screw line says so in
`drive`, and part.problems() refuses a screw type naming another drive. Standard library only.
"""
import configparser
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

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
    occs = [{"ref": ref, "part": pid, "name": oname, "globalId": ifc.guid("bench", name, *roles), "roles": roles}
            for ref, pid, oname, roles in occurrences(doc)]
    return _lines(name, rig, occs, library, lambda roles: ifc.guid("bench", name, *roles))


def _lines(name, rig, occs, library, guid_of):
    """The BOM over occurrences [{ref, part, name, globalId, roles, of?, own_kit?}]: a device's kit is expanded
    from the library unless it carries its own (own_kit); `of` marks a member of another occurrence's kit."""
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
                add(u["part"], {"ref": u["ref"], "globalId": guid_of(u["roles"]), "of": u["of"],
                                "role": u["role"], **({"place": u["place"]} if u["place"] else {})})
                walk(u["kit"])

    devices = 0
    for o in occs:
        devices += "of" not in o
        add(o.get("part"), {k: v for k, v in (("ref", o.get("ref")), ("globalId", o.get("globalId")), ("name", o.get("name")),
                                              ("of", o.get("of"))) if v})
        if not o.get("own_kit") and "of" not in o:
            walk(kit_tree(library, o.get("part"), o["roles"], o.get("ref"), warnings=warnings))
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


# ---------------------------------------------------------------- a CAD drawing's placements (ROAD-3582 r4)

NOT_STORED = "bom_drawing_not_stored"   # contracts/problems/problems.json
SEGMENT_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}$")   # the file store's segment rule (nginx.conf)
STAMP = r"(?:-\d{8}T\d{6}Z)?"                                       # APKSoftapp.storeModel's -<UTC> suffix
CONFIG = Path(__file__).resolve().with_name("config.ini")
DEFAULT_STORE = "http://Storage-Portal/api/files/ifc/"


class NotStored(LookupError):
    """The model archive holds no .ifc twin of that drawing (or cannot be reached)."""
    code = NOT_STORED


def store_base(path=None):
    """The model archive's base URL: APK_BIM_MODEL_STORE, else config.ini [files] ifc_store, else Storage-Portal's."""
    env = os.environ.get("APK_BIM_MODEL_STORE")
    if env:
        return env.rstrip("/") + "/"
    cp = configparser.ConfigParser()
    cp.read(path or os.environ.get("APK_BIM_CONFIG") or CONFIG, encoding="utf-8")
    return (cp.get("files", "ifc_store", fallback=DEFAULT_STORE) or DEFAULT_STORE).rstrip("/") + "/"


def _get(url, opener, accept):
    req = urllib.request.Request(url, headers={"Accept": accept})
    with opener(req, timeout=8) as r:
        return r.read()


def fetch_drawing(rig, project=None, base=None, opener=None):
    """(the newest stored .ifc of drawing `rig` in archive project `project` (default: the drawing id), its URL).
    Raises ValueError for a bad id, NotStored when the archive has none of it (or does not answer)."""
    project = project or rig
    if not SEGMENT_RE.match(rig or "") or not SEGMENT_RE.match(project):
        raise ValueError("a drawing id and a project are [A-Za-z0-9._-] (the model archive's segment rule)")
    base = base or store_base()
    opener = opener or urllib.request.urlopen
    folder = base + urllib.parse.quote(project) + "/"
    try:
        listing = json.loads(_get(folder, opener, "application/json").decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise NotStored("the model archive has no project %r (%s answered %d): store the drawing's .ifc there first"
                        % (project, folder, exc.code)) from None
    except (OSError, ValueError) as exc:
        raise NotStored("the model archive at %s did not answer: %s" % (folder, exc)) from None
    named = re.compile(r"^%s%s\.ifc$" % (re.escape(rig), STAMP), re.I)
    files = [x for x in listing if isinstance(x, dict) and x.get("type") == "file" and named.match(str(x.get("name", "")))]
    if not files:
        raise NotStored("project %r in the model archive holds no %s.ifc (nor %s-<UTC>.ifc)" % (project, rig, rig))
    newest = max(files, key=lambda x: (str(x.get("mtime", "")), str(x["name"])))
    url = folder + urllib.parse.quote(newest["name"])
    try:
        text = _get(url, opener, "model/step, application/x-step").decode("utf-8")
    except (OSError, ValueError) as exc:
        raise NotStored("the model archive listed %s but did not give it: %s" % (url, exc)) from None
    if not text.startswith("ISO-10303-21"):
        raise NotStored("%s is not an ISO 10303-21 file" % url)
    return text, url


def drawing_occurrences(text):
    """Every typed occurrence of a drawing's .ifc: [{ref, part, name, globalId, type, of?, own_kit?}] in file order."""
    from . import ifc_read as R
    f = R.parse_step(text)
    part_of = {}
    for t in f.entities:
        if R.is_type_object(t.type):
            pid = (R.get_psets(f, t).get("APK_Part") or {}).get("PartId")
            tag = t.args[7] if len(t.args) > 7 and isinstance(t.args[7], str) else None
            part_of[t.id] = str(pid) if pid else tag
    typed = {}
    for rel in R.entities_by_type(f, "IFCRELDEFINESBYTYPE"):
        t = R.deref(f, rel.args[5])
        for r in rel.args[4] or []:
            if isinstance(r, R.Ref) and t is not None:
                typed[r.id] = t
    parent = {}
    for rel in R.entities_by_type(f, "IFCRELAGGREGATES"):
        whole = R.deref(f, rel.args[4])
        if whole is None:
            continue
        for r in rel.args[5] or []:
            if isinstance(r, R.Ref):
                parent[r.id] = whole.id
    def in_type(oid):   # a unit of a TYPE's own kit (Type Element Aggregation, an embedded part twin): not placed
        up, seen = parent.get(oid), set()
        while up is not None and up not in seen:
            seen.add(up)
            e = f.by_id.get(up)
            if e is not None and R.is_type_object(e.type):
                return True
            up = parent.get(up)
        return False

    occ = {}
    for oid in sorted(typed):
        e = f.by_id.get(oid)
        if e is None or in_type(oid):
            continue
        t = typed[oid]
        tag = e.args[7] if len(e.args) > 7 and isinstance(e.args[7], str) else None
        occ[oid] = {"ref": tag or e.args[0], "part": part_of.get(t.id), "name": e.args[2] if isinstance(e.args[2], str) else None,
                    "globalId": e.args[0], "type": t.type, "roles": ("occ", e.args[0])}
    # a kit unit (APK_KitComponent, bim/ifc.py write_kit) is a member of the occurrence above it, through the
    # kit's IfcElementAssembly; a device in a rack is not a kit unit, so a rack's aggregation is not followed
    for oid, o in occ.items():
        if "APK_KitComponent" not in R.get_psets(f, f.by_id[oid]):
            continue
        up, seen = parent.get(oid), set()
        while up is not None and up not in occ and up not in seen:
            seen.add(up)
            up = parent.get(up)
        if up in occ:
            o["of"] = occ[up]["ref"]
            occ[up]["own_kit"] = True
    return list(occ.values())


def drawing_body(text, library, rig, source=None):
    """apk.bim.bom/1 over a drawing's .ifc (its placements)."""
    from . import ifc_read as R
    f = R.parse_step(text)
    project = (R.entities_by_type(f, "IFCPROJECT") or [None])[0]
    name = (project.args[2] if project is not None and isinstance(project.args[2], str) else None) or rig
    occs = [{k: v for k, v in o.items() if k != "type"} for o in drawing_occurrences(text)]
    out = _lines(name, rig, occs, library, lambda roles: ifc.guid("drawing", rig, *roles))
    if source:
        out["source"] = source
    return out
