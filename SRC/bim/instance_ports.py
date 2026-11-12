# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""ONE INSTANCE'S OWN PORTS — what a connector dropped on it in the CAD gave it (ROAD-3688).

A part is the TYPE: the ports every instance of it has. A connector dropped on a placed device in
the CAD (EDITORS.CAD.Like.audio flow/dropConnector.ts) changes that ONE device, never its type:

    ports            the ports THIS instance gained beyond its type's — the CAD's own Port shape
                     {id, side, label?, connector?, domain?, group?, member?, offset?}
    port_connectors  the connector this instance has at a port its type left unknown or guessed
                     (`RJ45?`), by port id

The CAD keeps them on the placement (placement.ports / portConnectors) and in the drawing's IFC
(APK_Placement.Ports / PortConnectors); this is BIM's record of the same, keyed by the occurrence's
GlobalId (projects.occurrence), so the instance in BIM no longer keeps its old ports.

    APK_BIM_STATE/instance_ports.json  {"schema": "apk.bim.instance-ports/1",
                                        "instances": {<GlobalId>: {project, instance, part?, ports,
                                                                   port_connectors, at}}}

    GET    /api/bim/projects/<id>/instances/<instance>/ports   its own ports (empty when it has none)
    PUT    /api/bim/projects/<id>/instances/<instance>/ports   {ports, port_connectors}: replaced  (8150)
    DELETE /api/bim/projects/<id>/instances/<instance>/ports   back to its type's ports             (8150)

Every write is pushed to the 8160 socket as {"type": "projects", "event": "ports", ...} through the
projects' listeners. The part type is never touched.
"""
import json
import re
import threading
import time
from pathlib import Path

SCHEMA = "apk.bim.instance-ports/1"
ROUTE = re.compile(r"^/projects/([A-Za-z0-9_.-]{1,64})/instances/([A-Za-z0-9_.:-]{1,64})/ports$")
SIDES = ("input", "output", "control", "power")
PORT_ID = re.compile(r"^[^\x00-\x1f]{1,64}$")
MAX_PORTS = 256
TEXT = {"label": 120, "connector": 64, "domain": 32, "group": 64, "member": 64}


def _text(v, n):
    return v.strip()[:n] if isinstance(v, str) and v.strip() else None


def clean_port(raw, n):
    """One port in the CAD's Port shape, or ValueError naming what is wrong with port `n`."""
    if not isinstance(raw, dict):
        raise ValueError(f"port {n}: an object {{id, side, label?, connector?, domain?}}")
    pid = raw.get("id")
    if not isinstance(pid, str) or not PORT_ID.match(pid):
        raise ValueError(f"port {n}: id is 1-64 printable characters")
    if raw.get("side") not in SIDES:
        raise ValueError(f"port {pid}: side is one of {', '.join(SIDES)}")
    port = {"id": pid, "side": raw["side"]}
    for k, lim in TEXT.items():
        t = _text(raw.get(k), lim)
        if t:
            port[k] = t
    off = raw.get("offset")
    if isinstance(off, (int, float)) and not isinstance(off, bool) and 0 <= off <= 1:
        port["offset"] = off
    if raw.get("connectorGuess") is True and port.get("connector"):
        port["connectorGuess"] = True
    return port


def clean(body):
    """{ports, port_connectors} as stored, or ValueError."""
    ports = body.get("ports", [])
    conns = body.get("port_connectors", body.get("portConnectors", {}))
    if not isinstance(ports, list) or len(ports) > MAX_PORTS:
        raise ValueError(f"ports is a list of at most {MAX_PORTS} ports")
    if not isinstance(conns, dict) or len(conns) > MAX_PORTS:
        raise ValueError(f"port_connectors is an object {{port id: connector}} of at most {MAX_PORTS}")
    out, seen = [], set()
    for n, raw in enumerate(ports, 1):
        p = clean_port(raw, n)
        if p["id"] in seen:
            raise ValueError(f"port {p['id']} is listed twice")
        seen.add(p["id"])
        out.append(p)
    pc = {}
    for k, v in conns.items():
        t = _text(v, TEXT["connector"])
        if not PORT_ID.match(str(k)) or not t:
            raise ValueError(f"port_connectors[{k!r}]: a port id and a connector name")
        pc[str(k)] = t
    return out, pc


class InstancePorts:
    def __init__(self, projects, state_dir):
        self.projects = projects
        self.path = Path(state_dir) / "instance_ports.json"
        self.lock = threading.RLock()
        self.doc = {"schema": SCHEMA, "instances": {}}
        try:
            loaded = json.loads(self.path.read_text("utf-8"))
            if loaded.get("schema") == SCHEMA:
                self.doc = loaded
        except (OSError, ValueError):
            pass

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.doc, indent=1, ensure_ascii=False) + "\n", "utf-8")
        tmp.replace(self.path)

    def _row(self, pid, iid):
        rows = self.projects.rows(pid)
        if rows is None:
            raise LookupError(f"no project {pid}")
        row = next((r for r in rows if r["id"] == iid), None)
        if row is None:
            raise LookupError(f"project {pid} has no instance {iid}")
        return row

    def get(self, pid, iid):
        row = self._row(pid, iid)
        gid = self.projects.occurrence(pid, iid)["globalId"]
        with self.lock:
            rec = self.doc["instances"].get(gid)
        base = {"project": pid, "instance": iid, "globalId": gid, "part": row.get("part"),
                "ports": [], "port_connectors": {}}
        return dict(base, **{k: rec[k] for k in ("ports", "port_connectors", "at") if k in rec}) if rec else base

    def put(self, pid, iid, body):
        row = self._row(pid, iid)
        ports, pc = clean(body)
        gid = self.projects.occurrence(pid, iid)["globalId"]
        rec = {"project": pid, "instance": iid, "part": row.get("part"), "ports": ports, "port_connectors": pc,
               "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        with self.lock:
            if ports or pc:
                self.doc["instances"][gid] = rec
            else:
                self.doc["instances"].pop(gid, None)
            self._save()
        self._event(pid, iid, gid)
        return self.get(pid, iid)

    def delete(self, pid, iid):
        self._row(pid, iid)
        gid = self.projects.occurrence(pid, iid)["globalId"]
        with self.lock:
            gone = self.doc["instances"].pop(gid, None) is not None
            if gone:
                self._save()
        if gone:
            self._event(pid, iid, gid)
        return gone

    def _event(self, pid, iid, gid):
        self.projects._event({"event": "ports", "project": pid, "instance": iid, "globalId": gid})


def of(projects):
    """The instance-ports record that rides with a Projects (one per Projects, its state beside projects.json)."""
    if not projects:
        return None
    ip = getattr(projects, "instance_ports", None)
    if ip is None:
        ip = projects.instance_ports = InstancePorts(projects, projects.path.parent)
    return ip


def _bad(code, msg):
    return code, {"error": msg, "status": code, "code": {404: "http_not_found"}.get(code, "bad_input")}


def read(projects, path):
    """GET under /api/bim (path without the prefix): (code, body) or None if not ours."""
    m = ROUTE.match(path)
    if not m:
        return None
    ip = of(projects)
    if not ip:
        return _bad(404, "projects are not served here")
    try:
        return 200, ip.get(*m.groups())
    except LookupError as exc:
        return _bad(404, str(exc.args[0]))


def write(projects, method, path, body):
    """PUT / DELETE under /api/bim (8150 only): (code, body) or None if not ours."""
    m = ROUTE.match(path)
    if not m:
        return None
    ip = of(projects)
    if not ip:
        return _bad(404, "projects are not served here")
    pid, iid = m.groups()
    try:
        if method == "DELETE":
            ip.delete(pid, iid)
            return 200, ip.get(pid, iid)
        if body is None:
            return _bad(400, "a JSON object body {ports, port_connectors}")
        return 200, ip.put(pid, iid, body)
    except LookupError as exc:
        return _bad(404, str(exc.args[0]))
    except ValueError as exc:
        return _bad(422, str(exc))
