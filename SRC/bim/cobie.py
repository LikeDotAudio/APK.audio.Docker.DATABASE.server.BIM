# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE FM HANDOVER, ASKED OF ITS WORKER — GET /api/bim/cobie?rig=bench[&format=xlsx|ods|csv] (ROAD-3598).

COBie 2.4 is a REPORT of the rig's IFC, never a model: this server builds the rig's .ifc (the BOM's model,
every kit expanded — bom.ifc_text — or a CAD drawing's stored twin, bom.fetch_drawing) and POSTs it to the
FM handover worker (SRC/workers/ifcfm/cobie_worker.py, its own LGPL image, the `ifcfm` service on the
stack network at :8170, never published). This module is standard library: no IfcOpenShell is imported
here, the MIT image stays MIT.

The worker's address: APK_BIM_IFCFM, else config.ini [cobie] worker; empty switches the route off (503).
"""
import configparser
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

FORMATS = ("xlsx", "ods", "csv")
CONFIG = Path(__file__).resolve().with_name("config.ini")
DEFAULT_WORKER = "http://ifcfm:8170"
TIMEOUT = 180
FILENAME = {"csv": "zip", "ods": "ods", "xlsx": "xlsx"}


class WorkerError(RuntimeError):
    """The worker is off, unreachable or refused the model. `status` is what the BIM server answers."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def worker_url(path=None):
    env = os.environ.get("APK_BIM_IFCFM")
    if env is not None:
        return env.strip().rstrip("/")
    cp = configparser.ConfigParser()
    cp.read(path or os.environ.get("APK_BIM_CONFIG") or CONFIG, encoding="utf-8")
    return (cp.get("cobie", "worker", fallback=DEFAULT_WORKER) or "").strip().rstrip("/")


def filename(rig, fmt):
    return "%s.cobie.%s" % (rig, FILENAME[fmt])


def handover(ifc_text, fmt="xlsx", base=None, opener=None):
    """(the workbook bytes, its content type, the sheets the worker had to leave empty) for one .ifc."""
    if fmt not in FORMATS:
        raise ValueError("format is one of %s" % ", ".join(FORMATS))
    base = worker_url() if base is None else base.rstrip("/")
    if not base:
        raise WorkerError("the FM handover worker is switched off (APK_BIM_IFCFM / config.ini [cobie] worker)", 503)
    data = ifc_text.encode("utf-8") if isinstance(ifc_text, str) else ifc_text
    req = urllib.request.Request(base + "/cobie?format=" + fmt, data=data, method="POST",
                                 headers={"Content-Type": "model/step"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT) as r:
            body = r.read()
            skipped = [s for s in (r.headers.get("X-APK-COBie-Skipped") or "").split(",") if s]
            return body, r.headers.get("Content-Type") or "application/octet-stream", skipped
    except urllib.error.HTTPError as exc:
        try:
            why = json.loads(exc.read().decode("utf-8")).get("error")
        except (ValueError, AttributeError):
            why = None
        raise WorkerError("the FM handover worker refused the model (%d): %s" % (exc.code, why or exc.reason)) from None
    except (OSError, ValueError) as exc:
        raise WorkerError("the FM handover worker at %s did not answer: %s" % (base, exc), 503) from None
