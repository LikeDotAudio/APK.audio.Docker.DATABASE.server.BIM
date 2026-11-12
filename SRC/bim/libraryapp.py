# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BIM LIBRARY APP, ON ITS OWN PORT (ROAD-3570).

The owner, 2026-11-06: "the library browser should be a url with its own socket",
"it should be all contained inside the docker", "it should be part of the site,
but also completely stand alone". So the container serves, on APK_BIM_LIBRARY_PORT
(8160, published — an owner-approved exception to the no-port rule, like AES67's
8130 and Chromecast's 8140), ONE read-only app:

    GET  /library                       the app (ui/library.html) — a whole page, no shell behind it
    GET  /library/<file>                its script, style and tokens (ui/, a fixed list)
    GET  /library/ws                    THE SOCKET (RFC 6455): queries up, pages back, and
                                        pushes when a part changes in the library
    GET  /api/bim/search?q=&category=&maker=&stage=&page=&per=&sort=&f_<facet>=a,b
                        &exclude_<facet>=a,b (repeatable) &physical=1
                                        one page and every facet's counts, searched here; exclude_
                                        and physical=1 (no Concepts: every category whose IFC mapping
                                        is no physical type) leave parts out first (ROAD-3604)
    GET  /api/bim/search.csv?…          the whole filtered result as CSV (the drawer's download)
    GET  /api/bim/tree                  category › maker with counts
    GET  /api/bim/connectors            THE CLOSED CONNECTOR VOCABULARY (contracts/ifc/connectors.json,
                                        vendored as bim/data/ifc/connectors.json; APK_BIM_CONNECTORS moves
                                        it) — the library's 🔌 Connectors lens, Vocabulary face (ROAD-3587)
    GET  /api/bim/search?…&view=<lens>&ids=a,b   the same search shaped for a lens — table,
                                        cards, connectors, rack, compare, quality — with its
                                        aggregates over the whole result (lenses.py, ROAD-3573);
                                        view=collection&own=… is 🃏 Collection (ROAD-3574): what the
                                        bench owns, read here — the +1 / −1 is a write on 8150 only
    GET  /api/bim/parts/<maker>/<model>[.svg|.json]   a part's views
    GET  /api/bim/health
    GET  /library/picker.js             THE PICKER LOADER (ROAD-3575): APKLibrary.pick() → [{bim, ref}],
                                        and the application/x-apk-bim drag source (ui/library-picker.js)
    GET  /library/contract/…            its contract, apk.bim.library@1 (schema, samples, validate.mjs)
    GET  /APK:Softapps/EDITORS/EDITORS.CAD.Like.audio/…
                                        THE CAD AS THE LIBRARY'S PLUGIN (owner, 2026-11-07: "when the
                                        library is called the cad should be a plugin to the library … when
                                        the cad calls the library it should be inside — yin and yang"). The
                                        CAD's files, fetched read-only from APK_BIM_CAD (the static web
                                        container) so the CAD is this page's own origin and host@1 answers:
                                        🧱 Blocks draws on the CAD sheet here too, not only behind the
                                        gateway. GET/HEAD only; empty APK_BIM_CAD switches it off (SVG).
    GET  /FrontEnd/…                    the widget library's frame host and looks (tree.json), the same
                                        way: the builder's engine glass and 📚 Looks frame them (ROAD-3704);
                                        with the two OS script folders it loads (/APK:OS/vendor/apk-contracts/,
                                        /APK:OS/Midi/), nothing else of the OS
    GET  /api[/os]/instrument/{api,families,panel}
                                        the OS API's read-only instrument library, from APK_BIM_OSAPI
                                        (WEB.OsApi), so EDIT TOUCH PANEL works on :8160 alone (ROAD-3704);
                                        no device list, no status, nothing that sends. Empty switches it off.
    GET  /APK:Softapps/EDITORS/EDITORS.TouchPanelBuilder/…
                                        THE TOUCH PANEL BUILDER, the same way and from the same upstream
                                        (ROAD-3687): a part's ▶ OPEN / ✏️ EDIT TOUCH PANEL opens its run.html /
                                        index.html ?bim=<part> here, which reads the part's panel template from
                                        this app's /api/bim/parts/<id> — the same renderer as everywhere, no copy.

Every part a search, a block or a pick returns carries `ref` {part, url, rev} — the BIM
reference whatever is placed from it keeps (ROAD-3575, part.ref; GlobalId joins it with ROAD-3579).

NOTHING ELSE, and no write of any kind: PUT, POST and DELETE answer 405 here (a log line over
the socket is said on the bus, never stored). The
library is edited through BIM's own 8150, which stays unpublished behind the gateway
and its bench credential.

THE SOCKET speaks JSON text frames:

    up    {"type": "search", "id": n, "q", "category", "maker", "stage", "page", "per",
           "filters": {facet: [..]}, "exclude": {facet: [..]}, "physical": bool}
          {"type": "tree"}
          {"type": "log", "level", "message", "code"?, "subject"?, "detail"?}   THE PAGE'S VOICE (ROAD-3738):
          a toast it shows, said as one contracts LogLine on APK.audio/System/Log/bim-library/<level>
          through the BIM server's own bus client — no /mqtt, no port of its own, and the page names
          neither the topic nor the source (this server does). Not retained, at most LOG_BURST lines
          in LOG_WINDOW seconds a socket; answered {"type": "logged", "id", "said"} when it carries an id.
          It writes nothing to the library: the app stays read-only.
    down  {"type": "results", "id": n, ...the same body as GET /search}
          {"type": "tree", ...the same body as GET /tree}
          {"type": "changed", "ids": [...]}      a part was added, edited, re-staged or removed
          {"type": "projects", "event", "project", "instance"?, "globalId"?, "assignment"?}   a project
                                                 imported, an occurrence placed or freed (ROAD-3577)
          {"type": "changed", "ids": [], "collection": true}   what the bench owns moved (🃏, ROAD-3574)

A connection answers only its newest query: one sent while an older one waits replaces
it (the browser debounces as the user types and drops superseded ids itself too).
Standard library only, like the rest of the server.
"""
import base64
import hashlib
import json
import os
import re
import socket
import struct
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import lenses
from . import instance_ports as IP
from . import projects as PR
from . import part as P
from . import render
from .store import non_physical_categories

UI_DIR = Path(__file__).resolve().parent / "ui"
APP_FILES = {"apk-bim-library.js": "text/javascript; charset=utf-8",
             "apk-bim-library.css": "text/css; charset=utf-8",
             "apk-bim-lenses.js": "text/javascript; charset=utf-8",          # the lenses (ROAD-3573)
             "apk-bim-catalog.js": "text/javascript; charset=utf-8",         # 📖 Catalog's face (ROAD-3603)
             "apk-bim-lens-page.js": "text/javascript; charset=utf-8",       # lens bar, URL state, theme
             "apk-bim-collection.js": "text/javascript; charset=utf-8",      # 🃏 Collection's faces (ROAD-3574)
             "apk-bim-collection.css": "text/css; charset=utf-8",
             "apk-bim-sash.js": "text/javascript; charset=utf-8",            # sash bars on the side menus
             "library.html": "text/html; charset=utf-8",
             "picker.js": "text/javascript; charset=utf-8",
             "apk-icon-size.js": "text/javascript; charset=utf-8"}         # the one icon-size fader (ROAD-3622)
APP_SOURCE = {"picker.js": "library-picker.js",     # served name → file in ui/
              "apk-icon-size.js": "vendor/apk-icon-size/apk-icon-size.js"}   # vendored: .apk.scripts/vendor_shared_web.py
CONTRACT_FILES = {"contract/validate.mjs": "text/javascript; charset=utf-8",
                  "contract/library@1/library.schema.json": "application/json; charset=utf-8",
                  "contract/library@1/samples.json": "application/json; charset=utf-8"}
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
CAD_PREFIX = "/APK:Softapps/EDITORS/EDITORS.CAD.Like.audio/"
# the softapps passed through from APK_BIM_CAD, each one prefix (ROAD-3687 adds the builder; ROAD-3704
# the widget library's frame host and looks, /FrontEnd/, which the builder's glass and 📚 Looks frame)
PASS_PREFIXES = (CAD_PREFIX, "/APK:Softapps/EDITORS/EDITORS.TouchPanelBuilder/", "/FrontEnd/",
                 # the two OS script folders the frame host loads: the contracts SDK, the heartbeat score's MIDI
                 "/APK:OS/vendor/apk-contracts/", "/APK:OS/Midi/")
# the OS API's read-only instrument library the builder reads (ROAD-3704), from APK_BIM_OSAPI: the
# model tree, the families, one model's panel — never a live device, status or anything that sends
OSAPI_ROUTES = frozenset(f"{p}/instrument/{r}" for p in ("/api", "/api/os") for r in ("api", "families", "panel"))
CAD_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
             ".mjs": "text/javascript; charset=utf-8", ".jsx": "text/javascript; charset=utf-8",
             ".css": "text/css; charset=utf-8",
             ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
             ".wasm": "application/wasm", ".woff2": "font/woff2", ".ico": "image/x-icon", ".map": "application/json"}
PART_RE = re.compile(r"^/api/bim/parts/([a-z0-9-]+)/([a-z0-9-]+)(\.svg|\.json)?$")


def filters_of(q):
    """The filter drawer's selection: f_<facet>=a,b (HTTP) or "filters": {facet: [..]} (socket)."""
    out = {}
    raw = q.get("filters")
    if isinstance(raw, dict):
        out = {k: {str(x) for x in (v if isinstance(v, list) else [v]) if str(x)} for k, v in raw.items()}
    for k, v in q.items():
        if k.startswith("f_") and v:
            out.setdefault(k[2:], set()).update(x for x in str(v).split(",") if x)
    return {k: v for k, v in out.items() if v}


def excludes_of(q):
    """What a host leaves out (ROAD-3604): exclude_<facet>=a,b (HTTP; repeatable — the
    values of every copy are joined with commas before they get here) or "exclude":
    {facet: [..]} (socket), and physical=1 / "physical": true — every category whose IFC
    mapping is no physical type (contracts/ifc/mapping.json; Concepts today)."""
    out = {}
    raw = q.get("exclude")
    if isinstance(raw, dict):
        out = {k: {str(x) for x in (v if isinstance(v, list) else [v]) if str(x)} for k, v in raw.items()}
    for k, v in q.items():
        if k.startswith("exclude_") and v:
            out.setdefault(k[8:], set()).update(x for x in str(v).split(",") if x)
    if q.get("physical") in (True, 1, "1", "true", "yes"):
        out.setdefault("category", set()).update(non_physical_categories())
    return {k: v for k, v in out.items() if v}


def flat_query(qs):
    """parse_qs → one value per key, the exclude_<facet> copies joined (they repeat)."""
    return {k: (",".join(v) if k.startswith("exclude_") else v[0]) for k, v in qs.items()}


def search_body(lib, q, collection=None):
    """One page, with every facet's counts, shaped for a lens (lenses.py: view=, ids=)
    — the one search GET /api/bim/search (8150 and 8160) and the socket share."""
    stages = tuple(v for v in str(q.get("stage") or ",".join(P.LIBRARY_STAGES)).split(",") if v)
    f = filters_of(q)
    for key in ("category", "maker"):
        if q.get(key):
            f.setdefault(key, set()).add(q[key])
    ids = q.get("ids")
    ids = [x for x in (ids if isinstance(ids, list) else str(ids or "").split(",")) if x]
    body = lenses.search(lib, str(q.get("q") or ""), f, stages, int(q.get("page") or 1), int(q.get("per") or 60),
                         str(q.get("sort") or "model"), str(q.get("view") or "blocks"), ids, excludes_of(q),
                         collection=collection, own=str(q.get("own") or "all"))
    return with_refs(lib, body)


def with_refs(lib, body):
    """Each row of an answer with its BIM reference (ROAD-3575): what a drawing places keeps it."""
    for row in body.get("parts") or []:
        part = lib.get(row.get("id"))
        if part and "ref" not in row:
            row["ref"] = P.ref(part)
    return body


def csv_body(lib, q):
    stages = tuple(v for v in str(q.get("stage") or ",".join(P.LIBRARY_STAGES)).split(",") if v)
    f = filters_of(q)
    if q.get("category"):
        f.setdefault("category", set()).add(q["category"])
    if q.get("maker"):
        f.setdefault("maker", set()).add(q["maker"])
    return lib.library_csv(str(q.get("q") or ""), f, stages, str(q.get("sort") or "model"), excludes_of(q))


CONNECTORS = Path(os.environ.get("APK_BIM_CONNECTORS") or (Path(__file__).resolve().parent / "data" / "ifc" / "connectors.json"))


def connectors_body():
    """The closed connector vocabulary as BIM carries it (the IFC session's contract), or why not."""
    try:
        return json.loads(CONNECTORS.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def tree_body(lib):
    return lib.tree(P.LIBRARY_STAGES)


# ---------------------------------------------------------------- the socket


# THE PAGE'S VOICE (ROAD-3738): contracts/src/report.ts logLine, mirrored — the same LogLine the
# OS shell and apk-softapp.js publish, from a fixed source so UTILITY.Log files it under the library.
LOG_SOURCE = "bim-library"
LOG_LEVELS = ("trace", "debug", "info", "warn", "error")   # contracts topics/grammar.ts LOG_LEVELS
LOG_MESSAGE_MAX, LOG_DETAIL_MAX = 500, 2000                # report.ts LOG_MESSAGE_MAX / REPORT_DETAIL_MAX
LOG_BURST, LOG_WINDOW = 20, 60.0                           # a socket says at most 20 lines a minute


def _clip(text, most):
    text = str(text)
    return text if len(text) <= most else text[:most - 1] + "…"


def log_line(level, message, code=None, subject=None, detail=None, now=None):
    """(topic, payload) of one LogLine (schemaVersion 1) the library page says — None for a level the
    contracts do not have. The source is this app's, whatever the page sent."""
    if level not in LOG_LEVELS:
        return None
    stamp = datetime.fromtimestamp(time.time() if now is None else now, timezone.utc)
    ts = stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")   # report.ts isoNow: ISO-8601 UTC, Z
    line = {"schemaVersion": 1, "ts": ts, "source": LOG_SOURCE, "level": level,
            "message": _clip(message or code or "(empty)", LOG_MESSAGE_MAX)}
    for key, value, most in (("code", code, 120), ("subject", subject, 200), ("detail", detail, LOG_DETAIL_MAX)):
        if isinstance(value, str) and value.strip():
            line[key] = _clip(value.strip(), most)
    return f"APK.audio/System/Log/{LOG_SOURCE}/{level}", json.dumps(line, ensure_ascii=False)


def ws_accept(key):
    return base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()


def ws_frame(text, opcode=0x1):
    data = text.encode("utf-8") if isinstance(text, str) else text
    n = len(data)
    head = bytes([0x80 | opcode])
    if n < 126:
        head += bytes([n])
    elif n < 65536:
        head += bytes([126]) + struct.pack("!H", n)
    else:
        head += bytes([127]) + struct.pack("!Q", n)
    return head + data


def ws_read(rfile):
    """→ (opcode, payload bytes), or (None, b"") when the peer has gone."""
    head = rfile.read(2)
    if len(head) < 2:
        return None, b""
    opcode = head[0] & 0x0F
    masked = head[1] & 0x80
    n = head[1] & 0x7F
    if n == 126:
        n = struct.unpack("!H", rfile.read(2))[0]
    elif n == 127:
        n = struct.unpack("!Q", rfile.read(8))[0]
    if n > 1 << 20:
        return None, b""          # a query is never a megabyte
    mask = rfile.read(4) if masked else b"\0\0\0\0"
    data = bytearray(rfile.read(n))
    for i in range(len(data)):
        data[i] ^= mask[i % 4]
    return opcode, bytes(data)


class Connection:
    """One socket: answers only the newest waiting query, and takes pushes."""

    def __init__(self, handler, lib):
        self.handler, self.lib = handler, lib
        self.lock = threading.Lock()
        self.wait = threading.Condition()
        self.pending = None
        self.alive = True

    def send(self, obj):
        try:
            with self.lock:
                self.handler.wfile.write(ws_frame(json.dumps(obj, ensure_ascii=False)))
                self.handler.wfile.flush()
            return True
        except OSError:
            self.alive = False
            return False

    def log(self, msg, say):
        """A {"type": "log"} from the page: said at once (never queued behind a search, never replacing
        one), within the socket's burst; → whether the bus took it."""
        now = time.time()
        self.said = [t for t in getattr(self, "said", []) if now - t < LOG_WINDOW]
        made = log_line(msg.get("level"), msg.get("message"), msg.get("code"), msg.get("subject"), msg.get("detail"), now)
        ok = bool(made and say and len(self.said) < LOG_BURST)
        if ok:
            self.said.append(now)
            ok = bool(say(*made))
        if msg.get("id") is not None:
            self.send({"type": "logged", "id": msg.get("id"), "said": ok,
                       **({} if made else {"error": f"level is one of {', '.join(LOG_LEVELS)}"})})
        return ok

    def offer(self, msg):
        with self.wait:
            self.pending = msg          # a newer query replaces one still waiting
            self.wait.notify()

    def work(self):
        while self.alive:
            with self.wait:
                while self.alive and self.pending is None:
                    self.wait.wait(1.0)
                msg, self.pending = self.pending, None
            if not msg:
                continue
            try:
                if msg.get("type") == "tree":
                    self.send(dict(tree_body(self.lib), type="tree"))
                elif msg.get("type") == "search":
                    self.send(dict(search_body(self.lib, msg, getattr(self.handler, "collection", None)),
                                   type="results", id=msg.get("id")))
                else:
                    self.send({"type": "error", "id": msg.get("id"), "error": "read-only: search and tree only"})
            except (ValueError, TypeError) as exc:
                self.send({"type": "error", "id": msg.get("id"), "error": str(exc)})


class Hub:
    """Every open socket, and the watch that tells them a part changed."""

    def __init__(self, lib, every=2.0, collection=None):
        self.lib, self.every, self.collection = lib, every, collection
        self.conns = set()
        self.lock = threading.Lock()
        self.seen = self._fingerprint()
        self.owned = collection.stamp() if collection else None   # 🃏 the bench's boxes + shelf (ROAD-3574)

    def _fingerprint(self):
        with self.lib.lock:
            return {pid: (p.get("updated_at"), p.get("stage"), id(p)) for pid, p in self.lib.parts.items()}

    def add(self, conn):
        with self.lock:
            self.conns.add(conn)

    def drop(self, conn):
        with self.lock:
            self.conns.discard(conn)

    def broadcast(self, obj):
        with self.lock:
            conns = list(self.conns)
        for c in conns:
            if not c.send(obj):
                self.drop(c)

    def check(self):
        """Pick up what changed — a save through 8150 in this process, or a git pull on disk."""
        self.lib.maybe_reload()
        now = self._fingerprint()
        changed = sorted({k for k in now if self.seen.get(k) != now[k]} | (set(self.seen) - set(now)))
        self.seen = now
        if changed:
            self.broadcast({"type": "changed", "ids": changed[:500], "count": len(changed), "at": int(time.time())})
        owned = self.collection.stamp() if self.collection else None
        if owned != self.owned:   # a spare counted in through 8150, or a bench edit: what is owned moved
            self.owned = owned
            self.broadcast({"type": "changed", "ids": [], "count": 0, "collection": True, "at": int(time.time())})
        return changed

    def run_forever(self):
        while True:
            time.sleep(self.every)
            try:
                self.check()
            except Exception:  # noqa: BLE001 — a bad read must not stop the watch
                pass


# ---------------------------------------------------------------- the app


class LibraryHandler(BaseHTTPRequestHandler):
    library = None
    hub = None
    projects = None        # bim/projects.py (ROAD-3577): its reads here, its writes on 8150
    collection = None      # 🃏 what the bench owns (collection.py, ROAD-3574): read here, written only on 8150
    say = None             # the BIM server's bus client: the page's LogLines (ROAD-3738); None = no bus
    server_version = "APK-BIM-Library/1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if os.environ.get("APK_BIM_LOG"):
            super().log_message(fmt, *args)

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

    def _error(self, code, message):
        self._send(code, {"error": message, "status": code,
                          "code": {400: "bad_input", 404: "http_not_found", 405: "bad_input"}.get(code, "http_server_error")})

    def do_HEAD(self):
        self.do_GET()

    def _refuse(self):
        self._error(405, "the library app is read-only; the library is edited through BIM itself (8150, behind the gateway)")

    do_PUT = do_POST = do_DELETE = do_PATCH = _refuse

    def _cad(self, raw, env="APK_BIM_CAD", query=""):
        """A softapp's own files (the CAD, the Touch Panel Builder, the widget library's frame host),
        passed through from APK_BIM_CAD — read-only, one prefix each (PASS_PREFIXES); with
        env=APK_BIM_OSAPI one of the OS API's read-only instrument-library routes (OSAPI_ROUTES)."""
        upstream = os.environ.get(env, "").rstrip("/")
        if not upstream or ".." in raw:
            return self._error(404, f"nothing passed through beside this library ({env} is empty)")
        import urllib.error
        import urllib.request
        target = upstream + raw.replace(":", "%3A") + (raw.endswith("/") and "index.html" or "") \
            + (f"?{query}" if query else "")
        try:
            with urllib.request.urlopen(urllib.request.Request(target, method="GET"), timeout=10) as res:
                body = res.read()
        except urllib.error.HTTPError as err:
            return self._error(err.code if err.code in (403, 404) else 502, f"the softapps upstream answered {err.code}")
        except OSError as err:
            return self._error(502, f"the softapps upstream did not answer ({err})")
        if env == "APK_BIM_OSAPI":
            return self._send(200, body, "application/json; charset=utf-8")
        ext = os.path.splitext(raw)[1].lower() or ".html"
        return self._send(200, body, CAD_TYPES.get(ext, "application/octet-stream"), "max-age=60")

    def do_GET(self):
        url = urlsplit(self.path)
        path = unquote(url.path).rstrip("/") or "/"
        qs = flat_query(parse_qs(url.query))
        lib = self.library
        raw = unquote(url.path)
        if raw.startswith(PASS_PREFIXES):
            return self._cad(raw)
        if raw.rstrip("/") in OSAPI_ROUTES:
            return self._cad(raw.rstrip("/"), "APK_BIM_OSAPI", url.query)
        if raw in ("/", "/library"):
            # the page's files are relative to /library/ — so the page is there
            self.send_response(301)
            self.send_header("Location", "/library/" + (f"?{url.query}" if url.query else ""))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        if raw == "/library/":
            return self._send(200, (UI_DIR / "library.html").read_bytes(), APP_FILES["library.html"])
        if path == "/library/ws":
            return self._socket()
        if path.startswith("/library/"):
            name = path[len("/library/"):]
            if name in APP_FILES:
                return self._send(200, (UI_DIR / APP_SOURCE.get(name, name)).read_bytes(), APP_FILES[name], "max-age=60")
            if name in CONTRACT_FILES:
                return self._send(200, (UI_DIR / name).read_bytes(), CONTRACT_FILES[name], "max-age=60")
            return self._error(404, "no such app file")
        lib.maybe_reload()
        if path == "/api/bim/health":
            return self._send(200, {"ok": True, "parts": len(lib.parts), "app": "library", "socket": "/library/ws",
                                    "log": f"APK.audio/System/Log/{LOG_SOURCE}/<level>" if self.say else None})
        if path == "/api/bim/tree":
            return self._send(200, tree_body(lib))
        if path == "/api/bim/connectors":
            doc = connectors_body()
            return self._send(200, doc, cache="max-age=300") if doc else \
                self._error(404, "the connector vocabulary is not vendored into this BIM (tools/ifc/vendor_ifc_data.py)")
        if path == "/api/bim/search.csv":
            text, total = csv_body(lib, qs)
            self.send_response(200)
            body = text.encode("utf-8")
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="bim-library.csv"')
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
            return None
        hit = IP.read(self.projects, path[len("/api/bim"):]) if path.startswith("/api/bim/projects") else None
        if hit:   # one instance's own ports (bim/instance_ports.py, ROAD-3688)
            return self._send(*hit)
        hit = PR.read(self.projects, path[len("/api/bim"):], parse_qs(url.query)) if path.startswith("/api/bim/projects") else None
        if hit:   # a project's occurrences and where each is placed (ROAD-3577)
            return self._send(hit[0], hit[1], *([hit[2]] if hit[2] else []))
        if path == "/api/bim/search":
            try:
                return self._send(200, search_body(lib, qs, self.collection))
            except (ValueError, TypeError):
                return self._error(400, "page and per are whole numbers")
        m = PART_RE.match(path)
        if m:
            p = lib.get(f"{m.group(1)}/{m.group(2)}")
            if not p:
                return self._error(404, "no such part")
            if m.group(3) == ".svg":
                return self._send(200, render.panel_svg(p), "image/svg+xml; charset=utf-8", "max-age=300")
            return self._send(200, dict(P.block(p) if qs.get("view") == "ports" else p, ref=P.ref(p)))
        return self._error(404, "the library app answers /library, /library/picker.js, /library/ws and the read-only /api/bim views")

    def _socket(self):
        key = self.headers.get("Sec-WebSocket-Key")
        if not key or "websocket" not in (self.headers.get("Upgrade") or "").lower():
            return self._error(400, "a WebSocket upgrade is expected here")
        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", ws_accept(key))
        self.end_headers()
        self.wfile.flush()
        self.close_connection = True
        conn = Connection(self, self.library)
        if self.hub:
            self.hub.add(conn)
        worker = threading.Thread(target=conn.work, daemon=True)
        worker.start()
        conn.send({"type": "hello", "parts": len(self.library.parts), "read_only": True, "log": bool(self.say)})
        try:
            while conn.alive:
                op, data = ws_read(self.rfile)
                if op is None or op == 0x8:          # gone, or close
                    break
                if op == 0x9:                        # ping → pong
                    with conn.lock:
                        self.wfile.write(ws_frame(data, 0xA))
                    continue
                if op != 0x1:
                    continue
                try:
                    msg = json.loads(data.decode("utf-8"))
                except ValueError:
                    conn.send({"type": "error", "error": "a message is one JSON object"})
                    continue
                if isinstance(msg, dict) and msg.get("type") == "log":
                    conn.log(msg, self.say)
                elif isinstance(msg, dict):
                    conn.offer(msg)
        except (OSError, socket.timeout):
            pass
        finally:
            conn.alive = False
            with conn.wait:
                conn.wait.notify()
            if self.hub:
                self.hub.drop(conn)


def serve(library, port, host="0.0.0.0", every=2.0, collection=None, projects=None, say=None):
    """Start the app on its own port; → (server, hub). Threads are daemons. `say(topic, payload)` is the
    BIM server's bus client (panels.BusPanels.publish): the page's LogLines go out through it."""
    hub = Hub(library, every, collection)
    handler = type("BoundLibraryHandler", (LibraryHandler,), {"library": library, "hub": hub, "collection": collection,
                                                               "projects": projects, "say": staticmethod(say) if say else None})
    if projects:   # every placement / import is pushed to open sockets as {"type": "projects", ...}
        projects.listeners.append(hub.broadcast)
    httpd = ThreadingHTTPServer((host, port), handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, name="library-app", daemon=True).start()
    threading.Thread(target=hub.run_forever, name="library-watch", daemon=True).start()
    return httpd, hub
