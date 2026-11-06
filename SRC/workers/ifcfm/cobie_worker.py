# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE FM HANDOVER WORKER — COBie 2.4 from a rig / bench IFC (bom-fm-6), and IDS reports.

This is the ONE place IfcOpenShell runs as a service. The BIM server (bim/) stays Python standard library
and never imports this; the worker is its own image (Docker/ifcfm-worker/Dockerfile) because ifcfm is
LGPL-3.0-or-later (IfcOpenShell src/ifcfm) and must stay out of the MIT images, with its notice and the
offer of its source (NOTICE.md beside this file). Nothing here is stored: COBie is a REPORT made from the
IFC, never a file the model is read back from.

    cobie(ifc_text, fmt='csv')   -> (bytes, report)   csv = a zip of one CSV per sheet; 'ods' / 'xlsx'
                                                       when odfpy / openpyxl are installed
    ids(ifc_text, ids_path)      -> report            ifctester against an IDS (tools/ifc/apk-av.ids)
    serve(host, port)            POST /cobie?format=csv|ods|xlsx   body: the .ifc   -> the workbook
                                 POST /ids                         body: the .ifc   -> JSON report
                                 GET  /health                                       -> JSON versions

COBie sheets from IFC (ifcfm preset cobie24): Facility <- IfcBuilding; Floor <- IfcBuildingStorey; Space
<- IfcSpace; Type <- the type objects; Component <- their occurrences (Space column only when contained
in an IfcSpace); System <- IfcDistributionSystem; Connection <- IfcRelConnectsPorts; Job <- IfcTask (the
Readiness plan); Contact <- IfcActor (makers, suppliers, RACI roles); Document <- IfcRelAssociatesDocument.

A sheet whose ifcfm extractor fails on this IfcOpenShell (the cobie24 Coordinate sheet raises TypeError
with ifcfm 0.9.0 on ifcopenshell 0.9.0.post1: a list + tuple in get_coordinate_elements) is left empty and
named in report['skipped'] with the error — never a silent hole, never a crash of the whole handover. The
image pins the matched 0.8.5 pair (requirements.txt), on which that list is empty.

THE WIRING (ROAD-3598): the `ifcfm` service of Docker/docker-compose.yml, :8170 on the stack network, never
published; the BIM server's GET /api/bim/cobie (bim/cobie.py) is the only door to it.
"""
import io
import json
import os
import sys
import tempfile
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import ifcopenshell

try:   # in the image ifcfm is pip-installed; on a dev box APK_IFCFM_SRC may point at an IfcOpenShell src/ifcfm checkout
    import ifcfm
except ImportError:
    _src = os.environ.get("APK_IFCFM_SRC")
    if not _src:
        raise
    sys.path.insert(0, _src)
    import ifcfm

FORMATS = ("csv", "ods", "xlsx")
PRESET = "cobie24"
MAX_BODY = 256 * 1024 * 1024
IDS_DEFAULT = os.environ.get("APK_IDS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "apk-av.ids"))


def _open(ifc_text):
    if isinstance(ifc_text, bytes):
        ifc_text = ifc_text.decode("utf-8")
    if not ifc_text.lstrip().startswith("ISO-10303-21;"):
        raise ValueError("not an ISO 10303-21 (.ifc) file")
    return ifcopenshell.file.from_string(ifc_text)


def _preset():
    """A private copy of the cobie24 preset: each sheet's extractor wrapped, so one failing sheet is
    reported, not fatal (ifcfm's own exclude_categories would edit the shared preset)."""
    base = ifcfm.get_presets_configs()[PRESET]
    config = dict(base)
    config["categories"] = {}
    skipped = {}
    for name, cat in base["categories"].items():
        cat = dict(cat)
        get = cat["get_category_elements"]

        def safe(f, _get=get, _name=name):
            try:
                return list(_get(f))
            except Exception as e:   # noqa: BLE001 — named in the report, the rest of the handover goes on
                skipped[_name] = "%s: %s" % (type(e).__name__, e)
                return []

        cat["get_category_elements"] = safe
        config["categories"][name] = cat
    return config, skipped


def parse(ifc_text):
    f = _open(ifc_text)
    config, skipped = _preset()
    parser = ifcfm.Parser(preset=PRESET)   # the Writer reads headers from the named preset
    parser.config = config                  # the Parser walks the wrapped copy
    parser.parse(f)
    return f, parser, skipped


def cobie(ifc_text, fmt="csv"):
    """The COBie 2.4 workbook of a model, and a report {schema, sheets: {name: rows}, skipped, versions}."""
    if fmt not in FORMATS:
        raise ValueError("format is one of %s" % ", ".join(FORMATS))
    f, parser, skipped = parse(ifc_text)
    writer = ifcfm.Writer(parser)
    writer.write()
    report = {"schema": f.schema_identifier if hasattr(f, "schema_identifier") else f.schema,
              "preset": PRESET, "sheets": {k: len(v["rows"]) for k, v in writer.categories.items()},
              "skipped": skipped, "versions": versions()}
    with tempfile.TemporaryDirectory() as tmp:
        if fmt == "csv":
            writer.write_csv(tmp)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for name in sorted(os.listdir(tmp)):
                    z.write(os.path.join(tmp, name), name)
                z.writestr("report.json", json.dumps(report, indent=2, sort_keys=True))
            return buf.getvalue(), report
        out = os.path.join(tmp, "cobie." + fmt)
        try:
            (writer.write_ods if fmt == "ods" else writer.write_xlsx)(out)
        except NameError as e:   # ifcfm imports odfpy / openpyxl optionally
            raise RuntimeError("this worker has no %s writer (%s)" % (fmt, e)) from e
        with open(out, "rb") as fh:
            return fh.read(), report


def ids(ifc_text, ids_path=None):
    """ifctester against an IDS: {ids, specifications: [{name, status, applicable, passed}]}."""
    from ifctester import ids as I
    f = _open(ifc_text)
    spec = I.open(ids_path or IDS_DEFAULT)
    spec.validate(f)
    rows = []
    for s in spec.specifications:
        applicable = len(s.applicable_entities)
        failed = len(getattr(s, "failed_entities", []) or [])
        rows.append({"name": s.name, "status": bool(s.status), "applicable": applicable, "passed": applicable - failed})
    return {"ids": os.path.basename(ids_path or IDS_DEFAULT), "specifications": rows, "ok": all(r["status"] for r in rows)}


def versions():
    return {"ifcopenshell": getattr(ifcopenshell, "version", "?"), "ifcfm": getattr(ifcfm, "__version__", "?"),
            "python": sys.version.split()[0]}


CONTENT = {"csv": "application/zip", "ods": "application/vnd.oasis.opendocument.spreadsheet",
           "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


class Handler(BaseHTTPRequestHandler):
    server_version = "apk-ifcfm-worker/1"

    def _send(self, code, body, ctype="application/json", extra=None):
        data = body if isinstance(body, bytes) else json.dumps(body, sort_keys=True).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            raise ValueError("send the .ifc as the request body (at most %d bytes)" % MAX_BODY)
        return self.rfile.read(n)

    def do_GET(self):
        if urlparse(self.path).path == "/health":
            return self._send(200, {"ok": True, "versions": versions(), "formats": list(FORMATS)})
        return self._send(404, {"ok": False, "error": "GET /health, POST /cobie, POST /ids"})

    def do_POST(self):
        url = urlparse(self.path)
        try:
            body = self._body()
            if url.path == "/cobie":
                fmt = (parse_qs(url.query).get("format") or ["csv"])[0]
                data, report = cobie(body, fmt)
                name = "cobie.zip" if fmt == "csv" else "cobie." + fmt
                return self._send(200, data, CONTENT[fmt], {"Content-Disposition": 'attachment; filename="%s"' % name,
                                                            "X-APK-COBie-Skipped": ",".join(sorted(report["skipped"]))})
            if url.path == "/ids":
                return self._send(200, ids(body))
            return self._send(404, {"ok": False, "error": "POST /cobie or /ids"})
        except ValueError as e:
            return self._send(400, {"ok": False, "error": str(e)})
        except Exception as e:   # noqa: BLE001
            return self._send(500, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})

    def log_message(self, fmt, *args):
        sys.stderr.write("ifcfm-worker %s\n" % (fmt % args))


def serve(host="0.0.0.0", port=8170):   # the stack network only: never published (no-port rule); bim/cobie.py is its one caller
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    serve(os.environ.get("APK_IFCFM_HOST", "0.0.0.0"), int(os.environ.get("APK_IFCFM_PORT", "8170")))
