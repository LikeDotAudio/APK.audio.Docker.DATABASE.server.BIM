# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""PROJECTS: A PROJECT'S DEVICES, AND WHICH DRAWING EACH ONE IS ON (ROAD-3577).

The owner, 2026-11-06, after AutoCAD's DesignCenter: "Import all blocks for a project.
They have make/model/name/location defined but aren't placed on drawings yet. Then drag
and drop them into drawings to place them in the signal flow. It could track what is
assigned to a drawing and what devices are available to be placed."

IN IFC TERMS (ROAD-3581's occurrence model, bim/bench_ifc.py), not a scheme of its own:

    a PROJECT     an IfcProject. THE BENCH IS PROJECT #1 (`bench`): its model is bench.ifc itself, its
                  devices bench.py's, read live, never copied — so a bench device added there is a palette
                  row here. Any other project is IMPORTED: a device list (JSON rows or CSV: make, model,
                  name, location[, part, id]) whose rows are resolved to library parts; a row no part
                  matches is kept, `part: null`, and says why, so an import never silently drops a device.
    an INSTANCE   an OCCURRENCE of its part's type (part = type, instance = occurrence). Its GlobalId is
                  the bench rule's, uuid5 of bench/<model name>/inst/<id> (ifc.guid), so the bench's
                  palette rows ARE bench.ifc's occurrences, and an imported project's are the occurrences
                  of GET /api/bim/projects/<id>.ifc — the same projection (bench_ifc.build) over
                  {name: <project id>, instances: [{ref: id, name, part, make, group: location}]}.
    a PLACEMENT   the occurrence drawn on a CAD drawing's sheet. The drawing's own IFC carries that
                  occurrence under the same GlobalId (the CAD's exportIfc uses `occurrence.globalId`), so
                  what BIM keeps is only the index: GlobalId → {drawing, sheet, placement?, at}. One
                  occurrence is on one drawing sheet at a time — assigning it elsewhere is refused (409)
                  until it is freed.

    APK_BIM_STATE/projects.json   {"schema": "apk.bim.projects/1",
                                   "projects": {id: {id, name, imported_at, source?, instances: [...]}},
                                   "assignments": {<occurrence GlobalId>: {project, instance, drawing, sheet,
                                                                          placement?, at}}}

This bench's state, like instances.json and bench.json — never the library repo. Every write is
through BIM's own 8150, behind the gateway's bench credential; the library app on 8160 answers the
same reads and pushes each change to open sockets ({"type": "projects", ...}, `listeners`).

    GET    /api/bim/projects                               every project with its placed / available counts
    GET    /api/bim/projects/<id>[?drawing=<name>]         its instances: part block, ref, occurrence, assignment;
                                                           counts per category (+ `here` on that drawing)
    GET    /api/bim/projects/<id>.ifc                      the project as one IFC4X3_ADD2 model (bench: bench.ifc), each
                                                           placed occurrence's drawing an IfcAnnotation 'SheetSeat' assigned
                                                           to it (APK_SheetSeat Drawing / Sheet / Placement / AssignedAt)
    PUT    /api/bim/projects/<id>                          import {name, devices: [...]} or {name, csv}   (8150)
    PUT    /api/bim/projects/<id>/assignments/<instance>   {drawing, sheet, placement?}: placed            (8150)
    DELETE /api/bim/projects/<id>/assignments/<instance>   freed                                           (8150)
"""
import csv
import io
import json
import re
import threading
import time
from pathlib import Path

from . import bench_ifc, ifc
from . import part as P

SCHEMA = "apk.bim.projects/1"
BENCH = "bench"
ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
ROUTE = re.compile(r"^/projects(?:/([A-Za-z0-9_.-]{1,64}?)(\.ifc)?(?:/assignments/([A-Za-z0-9_.:-]{1,64}))?)?$")


def _fold(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


class Projects:
    def __init__(self, library, state_dir, bench=None):
        self.library, self.bench = library, bench
        self.path = Path(state_dir) / "projects.json"
        self.lock = threading.RLock()
        self.doc = {"schema": SCHEMA, "projects": {}, "assignments": {}}
        try:
            loaded = json.loads(self.path.read_text("utf-8"))
            if loaded.get("schema") == SCHEMA:
                self.doc = loaded
        except (OSError, ValueError):
            pass
        self.listeners = []   # callables(message): the 8160 hub's broadcast

    # ---- state -----------------------------------------------------------
    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.doc, indent=1, ensure_ascii=False) + "\n", "utf-8")
        tmp.replace(self.path)

    def _event(self, msg):
        msg = dict(msg, type="projects", at=int(time.time()))
        for fn in list(self.listeners):
            try:
                fn(msg)
            except Exception:  # noqa: BLE001 — a dead socket must not fail a write
                pass

    # ---- IFC identity -------------------------------------------------------
    def model_name(self, pid):
        """The name its IFC model is written under — the GlobalId namespace bench/<name>/…"""
        if pid == BENCH:
            return ((self.bench.doc.get("name") if self.bench else None) or "Bench")
        return pid

    def occurrence(self, pid, iid):
        name = self.model_name(pid)
        return {"project": pid, "instance": iid, "globalId": ifc.guid("bench", name, "inst", str(iid)),
                "projectGlobalId": ifc.guid("bench", name, "project")}

    # ---- what a project holds ---------------------------------------------
    def _bench_rows(self):
        if not self.bench:
            return []
        with self.bench.lock:
            insts = json.loads(json.dumps(self.bench.doc.get("instances") or []))
        rows = []
        for inst in insts:
            if inst.get("kind") == "assumed" or inst.get("same_box_as") or not inst.get("ref"):
                continue
            part = self.library.get(inst.get("part") or "")
            rows.append({"id": inst["ref"], "name": inst.get("name") or inst["ref"], "part": inst.get("part") if part else None,
                         "make": (part or {}).get("manufacturer") or inst.get("make") or "", "model": (part or {}).get("model") or "",
                         "location": inst.get("group") or "", "category": (part or {}).get("category") or "Other"})
        return rows

    def rows(self, pid):
        if pid == BENCH:
            return self._bench_rows()
        with self.lock:
            proj = self.doc["projects"].get(pid)
            return json.loads(json.dumps(proj["instances"])) if proj else None

    def _name(self, pid):
        if pid == BENCH:
            return "Bench"
        return (self.doc["projects"].get(pid) or {}).get("name") or pid

    def ids(self):
        with self.lock:
            return [BENCH] + sorted(k for k in self.doc["projects"] if k != BENCH)

    def listing(self):
        out = []
        for pid in self.ids():
            v = self.view(pid, rows_too=False)
            out.append({k: v[k] for k in ("id", "name", "total", "placed", "available", "unresolved", "builtin", "globalId")})
        return {"schema": SCHEMA, "total": len(out), "items": out}

    def _assigned(self, pid):
        with self.lock:
            return {v["instance"]: v for v in self.doc["assignments"].values() if v.get("project") == pid}

    def own_ports(self, pid):
        """{instance: {ports?, port_connectors?}} — each occurrence's own ports (instance_ports.json,
        ROAD-3688), for the project's IFC and the palette's rows (ROAD-3708). Only the non-empty ones."""
        from . import instance_ports   # kept beside projects.json, keyed by the occurrence's GlobalId
        ip = instance_ports.of(self)
        with ip.lock:
            recs = [r for r in (ip.doc.get("instances") or {}).values() if r.get("project") == pid]
            return {r["instance"]: json.loads(json.dumps({k: r[k] for k in ("ports", "port_connectors") if r.get(k)}))
                    for r in recs if r.get("instance") and (r.get("ports") or r.get("port_connectors"))}

    def view(self, pid, drawing=None, rows_too=True, base="/api/bim"):
        """A project as the palette shows it: every instance with its part's block, its BIM
        reference, its occurrence and where it is placed, and placed / available per category."""
        rows = self.rows(pid)
        if rows is None:
            return None
        assigned = self._assigned(pid)
        own = self.own_ports(pid) if rows_too else {}
        by_cat, items = {}, []
        for row in rows:
            part = self.library.get(row.get("part") or "") if row.get("part") else None
            where = assigned.get(row["id"])
            cat = by_cat.setdefault(row.get("category") or (part or {}).get("category") or "Other",
                                    {"placed": 0, "available": 0, "here": 0})
            cat["placed" if where else "available"] += 1
            if where and drawing and where.get("drawing") == drawing:
                cat["here"] += 1
            if rows_too:
                item = dict(row, assigned={k: where[k] for k in where if k not in ("project", "instance")} if where else None,
                            occurrence=self.occurrence(pid, row["id"]), **(own.get(row["id"]) or {}))
                if part:
                    item["bim"] = P.block(part)
                    item["ref"] = P.ref(part, base)
                else:
                    item["unresolved"] = row.get("unresolved") or f"no part in the library for {row.get('make') or '?'} {row.get('model') or '?'}"
                items.append(item)
        placed = sum(c["placed"] for c in by_cat.values())
        out = {"schema": SCHEMA, "id": pid, "name": self._name(pid), "builtin": pid == BENCH, "total": len(rows),
               "globalId": self.occurrence(pid, "")["projectGlobalId"],
               "placed": placed, "available": len(rows) - placed,
               "unresolved": sum(1 for r in rows if not r.get("part")), "by_category": by_cat}
        if drawing:
            out["drawing"] = drawing
            out["here"] = sum(c["here"] for c in by_cat.values())
        if rows_too:
            out["instances"] = items
        return out

    def ifc_doc(self, pid):
        """The apk.bim.bench/1 document bench_ifc.build projects this project from (bench: the stored bench).
        Each placed instance carries `seats`: its assignment as a drawing-sheet seat (ROAD-3690), so the
        project's IFC says which drawing and sheet each occurrence is on, not only projects.json."""
        if pid == BENCH:
            if not self.bench:
                return None
            with self.bench.lock:
                doc = json.loads(json.dumps({k: v for k, v in self.bench.doc.items() if k != "source"}))
        else:
            rows = self.rows(pid)
            if rows is None:
                return None
            insts = []
            for r in rows:
                inst = {"ref": r["id"], "name": r.get("name") or r["id"], "part": r.get("part"), "make": r.get("make") or None,
                        "model": r.get("model") or None}
                if r.get("location"):
                    inst["group"] = r["location"]
                insts.append({k: v for k, v in inst.items() if v is not None})
            doc = {"schema": bench_ifc.SCHEMA, "name": self.model_name(pid), "instances": insts, "connections": []}
        assigned = self._assigned(pid)
        own = self.own_ports(pid)
        for inst in doc.get("instances") or []:
            inst.update(own.get(inst.get("ref")) or {})   # what a connector dropped on it gave it (ROAD-3708)
            where = assigned.get(inst.get("ref"))
            if where:
                inst["seats"] = [{k: where[k] for k in ("drawing", "sheet", "placement", "at") if where.get(k) not in (None, "")}]
        return doc

    def ifc(self, pid):
        doc = self.ifc_doc(pid)
        return None if doc is None else bench_ifc.build(doc, self.library)

    # ---- import ------------------------------------------------------------
    def resolve(self, make, model):
        """A device row's part: maker/model as the library spells them, else a model (or one
        of its aliases) folded, from a maker whose name or alias folds the same."""
        if not model:
            return None
        pid = P.part_id(P.slug(make or ""), model) if make else None
        if pid and self.library.get(pid):
            return pid
        fm, fmod = _fold(make), _fold(model)
        hits = []
        with self.library.lock:
            parts = list(self.library.parts.values())
        for p in parts:
            models = {_fold(p.get("model"))} | {_fold(a) for a in p.get("model_aka") or []}
            if fmod not in models:
                continue
            rec = self.library.makers.get(p.get("maker")) or {}
            makers = ({_fold(p.get("manufacturer")), _fold(p.get("maker")), _fold(rec.get("name"))}
                      | {_fold(a) for a in (p.get("aka") or []) + list(rec.get("aka") or [])})
            if not fm or fm in makers:
                hits.append(p["id"])
        return sorted(hits)[0] if len(hits) == 1 or (hits and fm) else None

    @staticmethod
    def parse_devices(body):
        if isinstance(body.get("csv"), str):
            reader = csv.DictReader(io.StringIO(body["csv"].strip()))
            return [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items()} for row in reader]
        devices = body.get("devices")
        if not isinstance(devices, list):
            raise ValueError("a project import is {name, devices: [{make, model, name, location}]} or {name, csv}")
        return [d for d in devices if isinstance(d, dict)]

    def import_devices(self, pid, body):
        """PUT /api/bim/projects/<id>: the project's device list, replacing the last import.
        Assignments of instances that are still in the list are kept."""
        if pid == BENCH:
            raise PermissionError("the bench is project #1: its devices are BIM's bench (bench.py), not an import")
        if not ID_RE.match(pid or "") or pid.casefold() == self.model_name(BENCH).casefold():
            raise ValueError("a project id is 1-64 of A-Z a-z 0-9 _ . -, and not the bench's name")
        rows, used = [], set()
        for n, d in enumerate(self.parse_devices(body), 1):
            iid = str(d.get("id") or "").strip() or f"D{n}"
            if not ID_RE.match(iid) or iid in used:
                raise ValueError(f"device {n}: id {iid!r} is not 1-64 of A-Z a-z 0-9 _ . - or is used twice")
            used.add(iid)
            part = d.get("part") if d.get("part") and self.library.get(d.get("part")) else self.resolve(d.get("make"), d.get("model"))
            p = self.library.get(part) if part else None
            row = {"id": iid, "make": str(d.get("make") or (p or {}).get("manufacturer") or ""),
                   "model": str(d.get("model") or (p or {}).get("model") or ""),
                   "name": str(d.get("name") or iid), "location": str(d.get("location") or ""),
                   "part": part, "category": (p or {}).get("category") or str(d.get("category") or "Other")}
            if not part:
                row["unresolved"] = f"no part in the library for {row['make'] or '?'} {row['model'] or '?'}"
            rows.append(row)
        with self.lock:
            self.doc["projects"][pid] = {"id": pid, "name": str(body.get("name") or pid), "source": str(body.get("source") or ""),
                                         "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "instances": rows}
            self.doc["assignments"] = {k: v for k, v in self.doc["assignments"].items()
                                       if v.get("project") != pid or v.get("instance") in used}
            self._save()
        self._event({"event": "imported", "project": pid})
        return self.view(pid)

    # ---- placing ------------------------------------------------------------
    def assign(self, pid, iid, body):
        """PUT /api/bim/projects/<p>/assignments/<i> {drawing, sheet, placement?}: placed."""
        rows = self.rows(pid)
        if rows is None:
            raise LookupError(f"no project {pid}")
        if not any(r["id"] == iid for r in rows):
            raise LookupError(f"project {pid} has no instance {iid}")
        drawing, sheet = str(body.get("drawing") or "").strip(), str(body.get("sheet") or "").strip()
        if not drawing:
            raise ValueError("an assignment names its drawing: {drawing, sheet, placement?}")
        occ = self.occurrence(pid, iid)
        row = {"project": pid, "instance": iid, "drawing": drawing[:200], "sheet": sheet[:120] or "Model",
               "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        if body.get("placement") not in (None, ""):
            row["placement"] = str(body["placement"])[:64]
        with self.lock:
            old = self.doc["assignments"].get(occ["globalId"])
            if old and (old.get("drawing"), old.get("sheet")) != (row["drawing"], row["sheet"]):
                raise PermissionError(f"{iid} is already placed on {old.get('drawing')} · {old.get('sheet')}: remove it there first")
            self.doc["assignments"][occ["globalId"]] = row
            self._save()
        self._event({"event": "assigned", "project": pid, "instance": iid, "globalId": occ["globalId"], "assignment": row})
        return dict(row, globalId=occ["globalId"])

    def unassign(self, pid, iid, drawing=None):
        """Freed. With `drawing`, only when it is placed THERE (a stale drawing cannot free it elsewhere)."""
        gid = self.occurrence(pid, iid)["globalId"]
        with self.lock:
            old = self.doc["assignments"].get(gid)
            if not old or (drawing and old.get("drawing") != drawing):
                return False
            del self.doc["assignments"][gid]
            self._save()
        self._event({"event": "assigned", "project": pid, "instance": iid, "globalId": gid, "assignment": None})
        return True


# ---------------------------------------------------------------- the routes (both doors share the reads)

def read(projects, path, qs):
    """GET under /api/bim (path without the prefix): (code, body, content type) or None if not ours."""
    m = ROUTE.match(path)
    if not m:
        return None
    if not projects:
        return 404, {"error": "projects are not served here", "code": "http_not_found", "status": 404}, None
    pid, dot_ifc, inst = m.groups()
    if not pid:
        return 200, projects.listing(), None
    if inst:
        return 405, {"error": "an assignment is read as part of its project", "code": "bad_input", "status": 405}, None
    if dot_ifc:
        text = projects.ifc(pid)
        if text is None:
            return 404, {"error": f"no project {pid}", "code": "http_not_found", "status": 404}, None
        return 200, text, "application/x-step; charset=utf-8"
    drawing = (qs.get("drawing") or [""])[0] if isinstance(qs.get("drawing"), list) else qs.get("drawing")
    v = projects.view(pid, drawing=drawing or None)
    if v is None:
        return 404, {"error": f"no project {pid}", "code": "http_not_found", "status": 404}, None
    return 200, v, None


def write(projects, method, path, body, qs=None):
    """PUT / DELETE under /api/bim (8150 only): (code, body) or None if not ours."""
    m = ROUTE.match(path)
    if not m or not projects:
        return None
    pid, dot_ifc, inst = m.groups()
    bad = lambda code, msg: (code, {"error": msg, "status": code,   # noqa: E731
                                    "code": {404: "http_not_found", 409: "bad_input"}.get(code, "bad_input")})
    if not pid or dot_ifc:
        return bad(405, "PUT /api/bim/projects/<id> or /api/bim/projects/<id>/assignments/<instance>")
    try:
        if method == "DELETE":
            if not inst:
                return bad(405, "a project is replaced by its next import, not deleted here")
            drawing = ((qs or {}).get("drawing") or [""])[0]
            return (200, {"freed": inst, "project": pid}) if projects.unassign(pid, inst, drawing or None) \
                else bad(404, f"{inst} is not placed{' on ' + drawing if drawing else ''}")
        if body is None:
            return bad(400, "a JSON object body")
        if inst:
            return 200, projects.assign(pid, inst, body)
        return 200, projects.import_devices(pid, body)
    except LookupError as exc:
        return bad(404, str(exc.args[0]))
    except PermissionError as exc:
        return bad(409, str(exc))
    except ValueError as exc:
        return bad(422, str(exc))
