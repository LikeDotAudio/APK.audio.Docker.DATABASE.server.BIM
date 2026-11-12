# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""DATABASE.server.BIM — the one place a device type lives.

    python3 -m bim.server --library ../library --port 8150

Standard library only. Every route sits under /api/bim/ (the gateway forwards
the path whole); the same routes answer without the prefix for a hand run.

  GET    /api/bim/health                         liveness + part count
  GET    /api/bim/stats                          the census
  GET    /api/bim/facets?<filters>[&facet_limit=N] left-rail counts (0 = every value)
                                                 <filters> also takes exclude_category=… (repeatable) and
                                                 physical=1 (no category whose IFC mapping is no type: Concepts)
  GET    /api/bim/parts?<filters>&sort&offset&limit[&full=1[&panel=1]]   (panel/protocols only with panel=1)
  GET    /api/bim/makers[?q=&sort=name|parts&limit=N] every maker with its part count
  GET    /api/bim/makers/<maker>                 one maker record
  GET    /api/bim/parts/<maker>/<model>          the part (apk.bim.part/1)
  GET    /api/bim/parts/<maker>/<model>.ifc      IFC4X3_ADD2, equal to the stored <model>.ifc twin (bim/twin.py)
  GET    /api/bim/parts/<maker>/<model>.svg      the front panel, mm
  GET    /api/bim/parts/<maker>/<model>.oca      the OcaBin the OS BIM window reads
  GET    /api/bim/schema                         categories, sides, domains
  GET    /api/bim/connectors                     the closed connector vocabulary (contracts/ifc/connectors.json, vendored)
  GET    /api/bim/tree[?stage=declared,seeded]   the library as category › maker with counts (Library Equipment)
  GET    /api/bim/search?q=&category=&maker=&stage=&page=&per=[&exclude_<facet>=…][&physical=1]
                                                 THE LIBRARY BROWSER'S QUERY: one page {total, page, pages, parts}
                                                 of parts as the CAD draws them, searched here (ROAD-3570)
  GET    /api/bim/parts?view=ports&<filters>     each part as the CAD draws it: id, names, stage, ports (limit ≤ 5000)
  GET    /api/bim/instances[?state=online,graveyard,remembered]
                                                 the bench's devices, each tied to its part, kept after they die
  GET    /api/bim/instance?key=<key>             one of them (each instance carries `panel`: its default GUI on the bus)
  GET    /api/bim/parts/<maker>/<model>/live     the bench's devices of that part, each with its default GUI
  DELETE /api/bim/instance?key=<key>             forget one (its part stays)
  GET    /api/bim/bench[?parts=1]                the bench (apk.bim.bench/1): every instance tied to its part, its
                                                 terminals (bay + capture-point topic) and every connection, each
                                                 instance merged with its live state; parts=1 adds the parts it names
  GET    /api/bim/bench.ifc                      the stored bench as one IFC4X3_ADD2 model (bim/bench_ifc.py), equal
                                                 to its APK_BIM_STATE/bench.ifc twin once a patch has been written
  GET    /api/bim/bom[?rig=bench]               the bill of materials as a query over the rig's occurrences (bim/bom.py,
                                                 apk.bim.bom/1): one line per type, qty = its occurrences, kits expanded
  GET    /api/bim/bom.ifc[?rig=bench]           the rig as IFC4X3_ADD2 with every kit expanded (bench_ifc kits=True)
  GET    /api/bim/bom?rig=<drawing>[&project=]  the same over a CAD drawing's placements: its newest .ifc twin in the
                                                 model archive /api/files/ifc/<project = drawing>/ (config.ini [files]),
                                                 404 bom_drawing_not_stored when the archive has none
  GET    /api/bim/cobie[?rig=bench|<drawing>][&project=][&format=xlsx|ods|csv]
                                                 THE FM HANDOVER: COBie 2.4 of that rig's .ifc (bom.ifc, or the drawing's
                                                 stored twin), made by the ifcfm worker (bim/cobie.py; its own LGPL
                                                 image, :8170 on the stack network); X-APK-COBie-Skipped names any
                                                 sheet the worker left empty; 503 when the worker is off / unreachable
  GET    /api/bim/site.ifc                       the same model plus every identified registry device (instances.py)
  GET    /api/bim/site.json                      site.ifc rendered as JSON keyed by GlobalId (bim/site_json.py): spine,
                                                 types, devices + DATA interfaces, cables, vlans, prefixes, streams —
                                                 what netbox-sync --from-model and the pages read (no STEP parser)
  GET    /api/bim/bench/systems                  the network plan (bim/network.py): VLANs, subnets, media streams
  PUT    /api/bim/bench/systems/<id>             save one {kind: vlan|subnet|stream, ...}; 422 when not a plan, 409
  DELETE /api/bim/bench/systems/<id>             when it would orphan a subnet / stream under a VLAN
  PUT    /api/bim/bench/connections/<id>         save a patch {a: {ref, pin}, b: {ref, pin}, domain?, why?}; 409
                                                 bench_terminal_in_use when another connection ends a or b
  DELETE /api/bim/bench/connections/<id>         remove a patch (an assumed connection is the seed's, not a patch)
  GET    /api/bim/bench/unconnected[?ref=<ref>]  DECLARED BUT UNCONNECTED (bim/unconnected.py): per instance its counts,
                                                 or one instance's terminals with no connection + the connected ones'
                                                 far ends ("12 of 137 terminals connected · 125 need connecting")
  GET    /api/bim/bench/frame?path=|ref=|device=&el=<kind>:<slot>:<n>:<label>...[&free=1]
                                                 a device panel's frame on the bench: the instance its device is (by
                                                 identity), each element's terminal, far end or proposed far end
  PUT    /api/bim/bench/mounts/<ref>             mount an instance in a rack {in: <rack ref>, ru, face: front|rear}
                                                 ({in: null} takes it out); 422 off the rack's units or over another
                                                 device on that face; a payload over the rating lands with the
                                                 rack_overload warning (bim/racks.py)
  GET    /api/bim/rollup[?rig=bench]             load / heat / weight of the rig, each rack and device (bim/racks.py
                                                 over bim/rollup.py), computed on read, + rack_overload problems
  GET    /api/bim/collection                     🃏 what the bench owns (bim/collection.py, ROAD-3574): per part its
                                                 bench boxes, shelf spares and owned; the lens is search?view=collection
  PUT    /api/bim/collection/<maker>/<model>     the shelf's spares of that part {shelf: n} (0…999; 0 takes it off):
                                                 bench.json's `shelf`, each spare an occurrence in bench.ifc (IfcGroup
                                                 'Shelf'); 404 no such part, 422 not a count. The socket pushes it
  PUT    /api/bim/parts/<maker>/<model>          save (validated; id must match the path)
  PUT    /api/bim/parts/<maker>/<model>.ifc      IFC IN (bim/ifc_read.py): the body is an IFC file; its type (the one
                                                 that is this part, or its only one) becomes the part, merged onto the
                                                 stored one, sources += ifc-import, saved with its twin. ?dry_run=1
                                                 answers {part, report} without saving
  DELETE /api/bim/parts/<maker>/<model>          remove

  filters: q, maker, category, class, stage, connector, ru, id, source (each repeatable or
  comma-separated), has_image=1, has_ports=1, rack=1 (has a rack height).

  Every part, block and search row carries `ref` {part, url, rev} — the BIM reference
  whatever is placed from it keeps (ROAD-3575; GlobalId joins it with ROAD-3579).

  GET    /api/bim/projects[/<id>[.ifc]][?drawing=]   PROJECTS (bim/projects.py, ROAD-3577): IfcProjects (the bench
                                                 is #1) whose instances are occurrences, each with where it is placed
  PUT    /api/bim/projects/<id>                  import a device list {name, devices: [{make, model, name, location}]} | {name, csv}
  PUT    /api/bim/projects/<id>/assignments/<i>  {drawing, sheet, placement?}: placed (409 when on another drawing)
  DELETE /api/bim/projects/<id>/assignments/<i>[?drawing=]   freed; each change pushed over the 8160 socket
  GET|PUT|DELETE /api/bim/projects/<id>/instances/<i>/ports   ONE instance's own ports {ports, port_connectors}
                                                 — a connector dropped on it in the CAD, never its part type
                                                 (bim/instance_ports.py, ROAD-3688; writes on 8150)

  GET    /api/bim/ui/<file>                      the library app's own files (ui/); the picker every page loads is
                                                 /library/picker.js (APKLibrary.pick → [{bim, ref}], liveDevices …)
                                                 — the old /api/bim/ui/picker.js modal is retired (ROAD-3596)

WRITES HAVE NO AUTH HERE, on purpose and like every service behind it: the
gateway (WEB.Traffic-Router) refuses any non-GET without the bench credential.
This port is never published to the host.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import threading

from . import ifc, part as P, render
from .bench import Bench
from .collection import Collection
from . import instance_ports, libraryapp, projects
from .instances import Instances
from .panels import BusPanels, _key as fold
from .store import Library
from .twin import TwinError

PREFIX = "/api/bim"
HEAVY = ("panel", "protocols")
UI_DIR = Path(__file__).resolve().parent / "ui"
MAX_BODY = 4 * 1024 * 1024
PART_RE = re.compile(r"^/parts/([a-z0-9-]+)/([a-z0-9-]+)(\.ifc|\.svg|\.oca|\.json)?$")
BENCH_CONN_RE = re.compile(r"^/bench/connections/([A-Za-z0-9_.:-]{1,64})$")
BENCH_MOUNT_RE = re.compile(r"^/bench/mounts/([A-Za-z0-9_.:-]{1,64})$")   # a mount in a rack (bim/racks.py)
COLLECTION_RE = re.compile(r"^/collection/([a-z0-9-]+/[a-z0-9-]+)$")   # 🃏 the shelf (bim/collection.py)
BENCH_SYSTEM_RE = re.compile(r"^/bench/systems/([A-Za-z0-9_.:-]{1,64})$")   # the network plan (bim/network.py)
SEED = Path(__file__).resolve().parent.parent / "bench" / "seed.bench.json"
MULTI = ("maker", "category", "class", "stage", "connector", "ru", "id", "source")


def filters(qs):
    f = {}
    if qs.get("q"):
        f["q"] = qs["q"][0].strip()
    for key in MULTI:
        values = [v for raw in qs.get(key, []) for v in raw.split(",") if v]
        if values:
            f[key] = set(values)
    for key in ("has_image", "has_ports", "rack", "physical"):
        if qs.get(key, ["0"])[0] in ("1", "true", "yes"):
            f[key] = True
    # ROAD-3604: what a host leaves out (repeatable, or comma-separated)
    values = [v for raw in qs.get("exclude_category", []) for v in raw.split(",") if v]
    if values:
        f["exclude_category"] = set(values)
    return f


class Handler(BaseHTTPRequestHandler):
    library = None
    instances = None
    panels = None
    bench = None
    projects = None    # bim/projects.py (ROAD-3577): IfcProjects, their occurrences, which drawing each is on
    collection = None  # bim/collection.py (ROAD-3574): what the bench owns, its shelf written here
    server_version = "APK-BIM/1"

    def log_message(self, fmt, *args):
        if os.environ.get("APK_BIM_LOG"):
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    # ---- plumbing --------------------------------------------------------
    def _send(self, code, body, ctype="application/json; charset=utf-8", cache="no-cache"):
        if not isinstance(body, (bytes, str)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_file(self, body, ctype, name, extra=None):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", 'attachment; filename="%s"' % name)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Expose-Headers", "Content-Disposition, X-APK-COBie-Skipped")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    # Every error names its code in contracts/problems/problems.json, so a page
    # shows the same title, cause and fix every other part of the bench does.
    PROBLEM = {400: "bad_input", 404: "http_not_found", 409: "bad_input", 413: "bad_input",
               422: "bad_input", 500: "http_server_error"}

    def _error(self, code, message, problem=None):
        self._send(code, {"error": message, "code": problem or self.PROBLEM.get(code, "http_server_error"), "status": code})

    def _route(self):
        url = urlsplit(self.path)
        path = unquote(url.path)
        if path.startswith(PREFIX):
            path = path[len(PREFIX):]
        return (path.rstrip("/") or "/"), parse_qs(url.query)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    # ---- reads -----------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        lib = self.library
        lib.maybe_reload()
        path, qs = self._route()
        if path.startswith("/ui/"):
            name = path[len("/ui/"):]
            target = UI_DIR / name
            if "/" in name or not target.is_file():
                return self._error(404, "no such ui file")
            ctype = ("text/javascript; charset=utf-8" if name.endswith(".js")
                     else "text/html; charset=utf-8" if name.endswith(".html") else "text/css; charset=utf-8")
            return self._send(200, target.read_bytes(), ctype, "max-age=60")
        if path in ("/", "/health"):
            return self._send(200, {"ok": True, "parts": len(lib.parts), "library": str(lib.root),
                                    "panels": self.panels.status() if self.panels else None,
                                    "invalid": dict(list((getattr(lib, "invalid", {}) or {}).items())[:20])})
        if path == "/stats":
            return self._send(200, lib.stats())
        if path == "/schema":
            return self._send(200, {"schema": P.SCHEMA, "categories": P.CATEGORIES, "sides": P.SIDES,
                                    "domains": P.DOMAINS, "stages": P.STAGES})
        if path == "/instances":
            if not self.instances:
                return self._send(200, {"source": None, "source_ok": None, "total": 0, "items": []})
            states = tuple(v for raw in qs.get("state", ["online,graveyard"]) for v in raw.split(",") if v)
            return self._send(200, self.instances.listing(states))
        hit = instance_ports.read(self.projects, path)
        if hit:   # one instance's own ports (bim/instance_ports.py, ROAD-3688)
            return self._send(*hit)
        hit = projects.read(self.projects, path, qs)
        if hit:   # /projects… (bim/projects.py, ROAD-3577)
            return self._send(hit[0], hit[1], *([hit[2]] if hit[2] else []))
        if path == "/collection" and self.collection:   # 🃏 what the bench owns (ROAD-3574)
            return self._send(200, self.collection.body())
        if path == "/bench":
            return self._send(200, self.bench.view(qs.get("parts", ["0"])[0] in ("1", "true")))
        if path in ("/bench/unconnected", "/bench/frame"):   # declared but unconnected (bim/unconnected.py)
            from . import unconnected
            return unconnected.route(self, path, qs)
        if path == "/bench/systems":
            return self._send(200, self.bench.systems())
        if path == "/rollup":
            from . import racks
            try:
                return self._send(200, racks.rollup_body(self.bench, qs.get("rig", ["bench"])[0] or "bench"))
            except KeyError as exc:
                return self._error(404, exc.args[0])
        if path in ("/bom", "/bom.ifc"):
            from . import bom
            rig = qs.get("rig", ["bench"])[0] or "bench"
            if rig not in bom.RIGS:   # a CAD drawing's placements: its .ifc twin in the model archive
                if path == "/bom.ifc":
                    return self._error(404, "bom.ifc is the bench's; a drawing's model is its own .ifc in the model "
                                       "archive (/api/files/ifc/<project>/)", bom.NOT_STORED)
                try:
                    text, url = bom.fetch_drawing(rig, (qs.get("project", [""])[0] or None))
                except ValueError as exc:
                    return self._error(400, str(exc))
                except bom.NotStored as exc:
                    return self._error(404, str(exc), bom.NOT_STORED)
                return self._send(200, bom.drawing_body(text, lib, rig, url))
            with self.bench.lock:
                doc = json.loads(json.dumps({k: v for k, v in self.bench.doc.items() if k != "source"}))
            if path == "/bom":
                return self._send(200, bom.body(doc, lib, rig))
            return self._send(200, bom.ifc_text(doc, lib), "application/x-step; charset=utf-8")
        if path == "/cobie":
            from . import bom, cobie
            rig = qs.get("rig", ["bench"])[0] or "bench"
            fmt = qs.get("format", ["xlsx"])[0] or "xlsx"
            if fmt not in cobie.FORMATS:
                return self._error(400, "format is one of %s" % ", ".join(cobie.FORMATS))
            if rig in bom.RIGS:
                with self.bench.lock:
                    doc = json.loads(json.dumps({k: v for k, v in self.bench.doc.items() if k != "source"}))
                text = bom.ifc_text(doc, lib)
            else:
                try:
                    text, _url = bom.fetch_drawing(rig, (qs.get("project", [""])[0] or None))
                except ValueError as exc:
                    return self._error(400, str(exc))
                except bom.NotStored as exc:
                    return self._error(404, str(exc), bom.NOT_STORED)
            try:
                data, ctype, skipped = cobie.handover(text, fmt)
            except cobie.WorkerError as exc:
                return self._error(exc.status, str(exc), "http_server_error")
            return self._send_file(data, ctype, cobie.filename(rig, fmt), {"X-APK-COBie-Skipped": ",".join(skipped)})
        if path in ("/bench.ifc", "/site.ifc", "/site.json"):
            registry = None
            if path != "/bench.ifc" and self.instances:
                with self.instances.lock:
                    registry = json.loads(json.dumps(list(self.instances.records.values())))
            if path == "/site.json":   # the site model as JSON, keyed by GlobalId (bim/site_json.py)
                from . import site_json
                return self._send(200, site_json.project(self.bench.ifc(registry)))
            return self._send(200, self.bench.ifc(registry), "application/x-step; charset=utf-8")
        if path == "/instance":
            rec = self.instances.get(qs.get("key", [""])[0]) if self.instances else None
            return self._send(200, rec) if rec else self._error(404, "no such instance")
        if path == "/facets":
            raw = qs.get("facet_limit", [""])[0]
            return self._send(200, lib.facets(filters(qs), int(raw) if raw.isdigit() else None))
        if path == "/search":
            # the library app's search (libraryapp.py) — one body for 8150 and 8160
            try:
                return self._send(200, libraryapp.search_body(lib, libraryapp.flat_query(qs), self.collection))
            except ValueError:
                return self._error(400, "page and per are whole numbers")
        if path == "/connectors":
            # the closed connector vocabulary (ROAD-3587) — one body for 8150 and 8160
            doc = libraryapp.connectors_body()
            return self._send(200, doc, cache="max-age=300") if doc else \
                self._error(404, "the connector vocabulary is not vendored into this BIM (tools/ifc/vendor_ifc_data.py)")
        if path == "/tree":
            stages = tuple(v for raw in qs.get("stage", [",".join(P.LIBRARY_STAGES)]) for v in raw.split(",") if v)
            return self._send(200, lib.tree(stages))
        if path == "/parts":
            # view=ports: each part as the CAD draws it (P.block) — a category at a time (ROAD-3568)
            blocks = qs.get("view", [""])[0] == "ports"
            try:
                offset = max(0, int(qs.get("offset", ["0"])[0]))
                limit = max(1, min(int(qs.get("limit", ["60"])[0]), 5000 if blocks else 1000))
            except ValueError:
                return self._error(400, "offset and limit are whole numbers")
            if blocks:
                page = lib.search(filters(qs), offset, limit, qs.get("sort", ["name"])[0], True)
                page["items"] = [dict(P.block(p), ref=P.ref(p)) for p in page["items"]]
                return self._send(200, page)
            full = qs.get("full", ["0"])[0] in ("1", "true")
            page = lib.search(filters(qs), offset, limit, qs.get("sort", ["featured"])[0], full)
            if full and qs.get("panel", ["0"])[0] not in ("1", "true"):
                # a part's panel and protocols run to hundreds of KB: a page of 60 carries them
                # only when asked (?panel=1); /parts/<id> always does (ROAD-3565)
                page["items"] = [{k: v for k, v in item.items() if k not in HEAVY} for item in page["items"]]
            if self.panels:   # a model some live device presents its own panel for
                live = self.panels.models()
                # a copy: with full=1 the items ARE the library's parts, and a flag
                # written into them leaked into every later read (/bench included)
                page["items"] = [dict(item, gui=fold(item.get("model")) in live) for item in page["items"]]
            return self._send(200, page)
        if path == "/makers":
            raw = qs.get("limit", ["0"])[0]
            return self._send(200, lib.makers_list(qs.get("q", [""])[0], qs.get("sort", ["name"])[0], int(raw) if raw.isdigit() else 0))
        m = re.match(r"^/makers/([a-z0-9-]+)$", path)
        if m:
            maker = lib.maker(m.group(1))
            return self._send(200, maker) if maker else self._error(404, "no such maker")
        m = re.match(r"^/parts/([a-z0-9-]+)/([a-z0-9-]+)/live$", path)
        if m:
            pid = f"{m.group(1)}/{m.group(2)}"
            if not lib.get(pid):
                return self._error(404, f"no part {pid}")
            rows = self.instances.of_part(pid) if self.instances else []
            return self._send(200, {"part": pid, "total": len(rows), "items": rows})
        m = PART_RE.match(path)
        if m:
            pid = f"{m.group(1)}/{m.group(2)}"
            part = lib.get(pid)
            if not part:
                return self._error(404, f"no part {pid}")
            kind = m.group(3) or ".json"
            if kind == ".ifc":
                return self._send(200, ifc.build(part), "application/x-step; charset=utf-8")
            if kind == ".svg":
                return self._send(200, render.panel_svg(part), "image/svg+xml; charset=utf-8", "max-age=300")
            if kind == ".oca":
                return self._send(200, render.oca_bin(part))
            return self._send(200, dict(part, ref=P.ref(part)))
        return self._error(404, "no such route")

    # ---- writes ----------------------------------------------------------
    def _json_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return None
        try:
            body = json.loads(self.rfile.read(length))
        except ValueError:
            return None
        return body if isinstance(body, dict) else None

    def do_PUT(self):
        path, _ = self._route()
        m = COLLECTION_RE.match(path) if self.collection else None
        if m:   # 🃏 the shelf's spares of one part (bim/collection.py, ROAD-3574)
            body = self._json_body()
            if body is None or "shelf" not in body:
                return self._error(400, "a shelf count is a JSON object {shelf: n}")
            try:
                return self._send(200, self.collection.set_shelf(m.group(1), body["shelf"]))
            except KeyError:
                return self._error(404, f"no part {m.group(1)}")
            except ValueError as exc:
                return self._error(422, str(exc))
        if path.startswith("/projects"):   # a project's import, an occurrence placed (bim/projects.py, ROAD-3577)
            body = self._json_body()
            hit = instance_ports.write(self.projects, "PUT", path, body) or projects.write(self.projects, "PUT", path, body)
            if hit:
                return self._send(*hit)
        m = BENCH_SYSTEM_RE.match(path)
        if m:
            body = self._json_body()
            if body is None:
                return self._error(400, "a system is a JSON object {kind: vlan|subnet|stream, ...}")
            try:
                return self._send(200, self.bench.put_system(m.group(1), body))
            except PermissionError as exc:
                return self._error(409, str(exc))
            except ValueError as exc:
                return self._error(422, str(exc))
        m = BENCH_MOUNT_RE.match(path)
        if m:
            from . import racks
            body = self._json_body()
            if body is None:
                return self._error(400, "a mount is a JSON object {in: <rack ref>, ru, face}")
            try:
                return self._send(200, racks.put_mount(self.bench, m.group(1), body))
            except KeyError as exc:
                return self._error(404, exc.args[0])
            except racks.MountRefused as exc:
                return self._send(422, {"error": str(exc), "code": "bad_input", "status": 422, "problems": exc.problems})
        m = BENCH_CONN_RE.match(path)
        if m:
            body = self._json_body()
            if body is None:
                return self._error(400, "a patch is a JSON object {a: {ref, pin}, b: {ref, pin}}")
            try:
                return self._send(200, self.bench.put_connection(m.group(1), body))
            except PermissionError as exc:   # an assumed row, or a terminal already used (bench.TerminalInUse)
                return self._error(409, str(exc), getattr(exc, "code", None))
            except ValueError as exc:
                return self._error(422, str(exc))
        m = PART_RE.match(path)
        if m and m.group(3) == ".ifc":
            return self._put_ifc(m.group(1), m.group(2))
        if not m or m.group(3):
            return self._error(404, "PUT /api/bim/parts/<maker>/<model>")
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self._error(413 if length else 400, "a part is a JSON body of at most 4 MB")
        try:
            body = json.loads(self.rfile.read(length))
        except ValueError:
            return self._error(400, "the body is not JSON")
        if not isinstance(body, dict):
            return self._error(400, "a part is a JSON object")
        maker, model_slug = m.group(1), m.group(2)
        body.setdefault("maker", maker)
        body.setdefault("id", f"{maker}/{model_slug}")
        if body["id"] != f"{maker}/{model_slug}":
            return self._error(409, f"the body's id {body['id']!r} is not the path's {maker}/{model_slug}")
        sources = list(body.get("sources") or [])
        if "edited" not in sources:
            body["sources"] = sources + ["edited"]
        try:
            saved = self.library.save(body)
        except TwinError as exc:   # the IFC twin could not be built or placed: nothing was written
            return self._error(500, str(exc), exc.code)
        except ValueError as exc:
            return self._error(422, str(exc))
        return self._send(200, saved)

    def _put_ifc(self, maker, model_slug):
        """PUT /parts/<maker>/<model>.ifc: an IFC type in, the part (and its twin) out (bim-core-7)."""
        from . import ifc_read   # loaded on the first import, not at start
        _, qs = self._route()
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self._error(413 if length else 400, "an IFC file is a body of at most 4 MB")
        raw = self.rfile.read(length)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")   # ISO 10303-21 is 7-bit; an 8-bit writer's bytes are kept as said
        pid = f"{maker}/{model_slug}"
        try:
            found = ifc_read.parts_from_ifc(text, maker=maker)
        except ifc_read.StepError as exc:
            return self._error(400, str(exc))
        hit = [(p, r) for p, r in found if p.get("id") == pid] or (found if len(found) == 1 else [])
        if not hit:
            return self._error(422, f"no type in the file is {pid} (it has: "
                                    f"{', '.join(str(p.get('id')) for p, _ in found) or 'none'})")
        body, report = hit[0]
        # the old power / weight keys derived from the file's block first, so a stale stored one cannot win
        body = P.normalise({**body, "maker": maker, "id": pid})
        old = self.library.get(pid)
        if old:   # the file's facts win; what an IFC never carries (panel, protocols, media ...) stays
            body = P.merge(body, {k: v for k, v in old.items() if k not in ("ref", "stage", "updated_at")})
        if P.slug(body.get("model") or "") != model_slug:
            return self._error(409, f"the file's model {body.get('model')!r} is not the path's {model_slug}")
        sources = list(body.get("sources") or [])
        if "ifc-import" not in sources:
            body["sources"] = sources + ["ifc-import"]
        if qs.get("dry_run", ["0"])[0] in ("1", "true", "yes"):
            part = P.normalise(body)
            return self._send(200, {"part": part, "problems": P.problems(part), "warnings": P.warnings(part),
                                    "report": report})
        try:
            saved = self.library.save(body)   # the part and its .ifc twin, both or neither (bim/twin.py)
        except TwinError as exc:
            return self._error(500, str(exc), exc.code)
        except ValueError as exc:
            return self._error(422, str(exc))
        return self._send(200, {"part": saved, "report": report})

    def do_DELETE(self):
        path, qs = self._route()
        hit = (instance_ports.write(self.projects, "DELETE", path, None)
               or projects.write(self.projects, "DELETE", path, None, qs)) if path.startswith("/projects") else None
        if hit:   # an occurrence freed (bim/projects.py, ROAD-3577)
            return self._send(*hit)
        if path == "/instance":
            key = qs.get("key", [""])[0]
            if self.instances and self.instances.forget(key):
                return self._send(200, {"forgotten": key})
            return self._error(404, "no such instance")
        m = BENCH_SYSTEM_RE.match(path)
        if m:
            try:
                gone = self.bench.delete_system(m.group(1))
            except PermissionError as exc:
                return self._error(409, str(exc))
            return self._send(200, {"deleted": m.group(1)}) if gone else self._error(404, "no such system")
        m = BENCH_CONN_RE.match(path)
        if m:
            try:
                gone = self.bench.delete_connection(m.group(1))
            except PermissionError as exc:
                return self._error(409, str(exc))
            return self._send(200, {"deleted": m.group(1)}) if gone else self._error(404, "no such connection")
        m = PART_RE.match(path)
        if not m or m.group(3):
            return self._error(404, "DELETE /api/bim/parts/<maker>/<model>")
        pid = f"{m.group(1)}/{m.group(2)}"
        return self._send(200, {"deleted": pid}) if self.library.delete(pid) else self._error(404, f"no part {pid}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--library", default=os.environ.get("APK_BIM_LIBRARY", "library"))
    ap.add_argument("--host", default=os.environ.get("APK_BIM_HOST", "0.0.0.0"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("APK_BIM_PORT", "8150")))
    args = ap.parse_args(argv)
    Handler.library = Library(args.library)
    broker = os.environ.get("APK_BIM_BROKER", "")
    if broker:
        Handler.panels = BusPanels(broker, os.environ.get("APK_BIM_BROKER_PORT", "1883"),
                                   os.environ.get("APK_MQTT_USERNAME"), os.environ.get("APK_MQTT_PASSWORD"))
        Handler.panels.start()
    source = os.environ.get("APK_BIM_DISCOVERY", "")
    if source:
        Handler.instances = Instances(Handler.library, os.environ.get("APK_BIM_STATE", "state"), source, Handler.panels)
        threading.Thread(target=Handler.instances.run_forever, name="instances", daemon=True).start()
    Handler.bench = Bench(Handler.library, os.environ.get("APK_BIM_STATE", "state"),
                          os.environ.get("APK_BIM_BENCH_SEED", str(SEED)), Handler.instances)
    Handler.projects = projects.Projects(Handler.library, os.environ.get("APK_BIM_STATE", "state"), Handler.bench)
    Handler.collection = Collection(Handler.library, Handler.bench)   # 🃏 what the bench owns (ROAD-3574)
    # THE LIBRARY APP on its own port (ROAD-3570): read-only page + API + socket. 0 switches it off.
    app_port = int(os.environ.get("APK_BIM_LIBRARY_PORT", "8160") or 0)
    if app_port:
        libraryapp.serve(Handler.library, app_port, args.host, projects=Handler.projects, collection=Handler.collection,
                         say=Handler.panels.publish if Handler.panels else None)   # the page's LogLines (ROAD-3738)
        print(f"BIM library app on :{app_port}/library (read-only)", flush=True)
    print(f"BIM library: {len(Handler.library.parts)} parts from {args.library} on :{args.port}", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
