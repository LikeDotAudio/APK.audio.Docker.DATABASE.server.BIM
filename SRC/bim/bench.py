# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BENCH AS BIM HOLDS IT — every device on it, every terminal, every connection.

`apk.bim.bench/1` is the one model of this bench that the drawings interpret
(ONE DEVICE LIBRARY, rule 8: BIM is the source, everything else reads it).
The Simulation, Library Equipment and the CAD hold nothing of their own about
which devices exist, what their pins are or what is cabled to what.

    {
      "schema": "apk.bim.bench/1", "name": "Bench",
      "instances": [{
          "ref": "U1", "name": "…", "part": "<maker>/<model>",   # always a part
          "group": "Audio Over IP", "kind": "device" | "assumed",
          "identity": {"serial"?, "mac"?, "uuid"?},               # who it IS — never an IP
          "make"?, "brand"?, "icon"?, "about"?,
          "sheet": {"x", "y", "w", "h"},                           # its seat on the bench sheet, mm
          "terminals": [{"pin": "U1:I1", "id": "I1", "side", "index", "terminal",
                         "domain", "signal", "bay"?, "node", "point", "topic",
                         "status", "link"?, "sheet": {"dx", "dy"}}]
      }],
      "connections": [{"id": "L1", "kind": "assumed" | "patched", "medium", "domain", "why",
                       "a": {"ref", "pin", "terminal"}, "b": {"ref", "pin", "terminal"}}]
    }

A terminal's `bay` is where it is permanently cabled in on the patch field
(`card 1 · E12 pin 9`); its `topic` is the capture point that measures it.
Terminals are the instance's own: a type's part carries the ports every
instance of it showed, and an instance carries what IT showed (25 DNS-SD hosts
showed 25 different sets).

THE SEED AND THE STATE. `SRC/bench/seed.bench.json` (written once by
importers/import_bench.py from the retired OS/Simulation/Bench.json) is what a
fresh node starts from. Once anything is written — a patch from the Simulation
— the whole document lives in APK_BIM_STATE/bench.json, the bench's own
history, never the library repo.

`GET /api/bim/bench` merges each instance with the live registry
(instances.py): `live` { key, state } when the Discovery Engine knows a device
with the same serial or MAC, or the same NMOS / announced id (`uuid`: an
IS-04 registration, or a Cast id a roster row announces). An instance nothing live matches has no `live`,
which is the truth: it is drawn, not seen.
"""
import json
import os
import re
import threading
from pathlib import Path

SCHEMA = "apk.bim.bench/1"
KINDS = ("assumed", "patched")
PART_FIELDS = ("id", "manufacturer", "model", "name", "category", "class", "symbol", "stage")
ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")


def _mac(text):
    hexes = re.sub(r"[^0-9a-f]", "", str(text or "").lower())
    return ":".join(hexes[i:i + 2] for i in range(0, len(hexes), 2)) if len(hexes) in (12, 16) else None


class Bench:
    def __init__(self, library, state_dir, seed=None, instances=None):
        self.library = library
        self.instances = instances
        self.state = Path(state_dir) / "bench.json"
        self.seed = Path(seed) if seed else None
        self.lock = threading.RLock()
        self.doc = self._load()

    def _load(self):
        for path in (self.state, self.seed):
            if path and path.is_file():
                try:
                    doc = json.loads(path.read_text("utf-8"))
                except ValueError:
                    continue
                if doc.get("schema") == SCHEMA:
                    doc["source"] = "state" if path == self.state else "seed"
                    return doc
        return {"schema": SCHEMA, "name": "Bench", "instances": [], "connections": [], "source": None}

    def _save(self):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state.with_suffix(".tmp")
        body = {k: v for k, v in self.doc.items() if k != "source"}
        tmp.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", "utf-8")
        os.replace(tmp, self.state)
        self.doc["source"] = "state"

    # ---- reading -------------------------------------------------------------
    @staticmethod
    def as_uuid(text):
        """A 32-hex device id (a Cast id), with or without dashes, in UUID form; else None."""
        h = re.sub(r"-", "", str(text or "").lower())
        return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}" if re.fullmatch(r"[0-9a-f]{32}", h) else None

    @staticmethod
    def derived_keys(inst):
        """For an instance the sheet gave no identity (ROAD-3551): the ids it carries anyway —
        a 32-hex device id in its name (DNS-SD announces a Cast box as Chromecast-<id>), and
        the bus device root its pins' capture points name (the presenter's own key for the box,
        whose panel states the box's serial). Never an address."""
        out = []
        for h in re.findall(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", str(inst.get("name") or "").lower()):
            out.append(("uuid", Bench.as_uuid(h)))
        for t in inst.get("terminals") or []:
            seg = str(t.get("point") or "").split("/")
            if len(seg) >= 3 and seg[1].startswith("APK.audio_"):
                out.append(("topic", seg[1]))
        return out

    def _live_index(self):
        """serial / MAC → the live record's key and state (instances.py)."""
        if not self.instances:
            return {}
        idx = {}
        rows = self.instances.listing(("online", "graveyard", "remembered"), unidentified=True)["items"]
        for row in rows:   # online first, so the live record wins a shared MAC
            hit = {"key": row["key"], "state": row["state"]}
            if row.get("serial"):
                idx.setdefault(("serial", str(row["serial"]).upper()), hit)
            mac = _mac(row.get("mac"))
            if mac:
                idx.setdefault(("mac", mac), hit)
            for uid in row.get("ids") or []:   # an id the device announces (a Cast id)
                idx.setdefault(("uuid", uid.lower()), hit)
            if self.as_uuid(row.get("serial")):   # a Cast box's panel states its id as its serial
                idx.setdefault(("uuid", self.as_uuid(row["serial"])), hit)
            res = str(row.get("resource") or "")
            if res.startswith("APK.audio/"):     # a bus device root, flattened as capture points spell it
                idx.setdefault(("topic", res.replace("/", "_")), hit)
        for uid in getattr(self.instances, "nmos_live", ()) or ():   # registered in IS-04 now
            idx.setdefault(("uuid", uid.lower()), {"key": f"nmos:{uid}", "state": "online"})
        return idx

    def view(self, with_parts=False):
        with self.lock:
            doc = json.loads(json.dumps(self.doc))
        live = self._live_index()
        parts = {}
        for inst in doc.get("instances", []):
            part = self.library.get(inst.get("part") or "")
            inst["part"] = {k: part.get(k) for k in PART_FIELDS if part.get(k) is not None} if part else None
            if part and with_parts:
                parts[part["id"]] = part
            ident = inst.get("identity") or {}
            hit = live.get(("serial", str(ident.get("serial") or "").upper())) if ident.get("serial") else None
            hit = hit or (live.get(("mac", _mac(ident.get("mac")))) if ident.get("mac") else None)
            hit = hit or (live.get(("uuid", str(ident["uuid"]).lower())) if ident.get("uuid") else None)
            if not ident:
                for key in self.derived_keys(inst):
                    hit = live.get(key)
                    if hit:
                        hit = dict(hit, by=key[0])   # say what joined it: an announced id or the bus root
                        break
            if hit:
                inst["live"] = hit
        doc["total"] = len(doc.get("instances", []))
        if with_parts:
            doc["parts"] = parts
        return doc

    # ---- a patch, written back -----------------------------------------------
    def _terminal(self, end):
        if not isinstance(end, dict):
            return None
        ref, pin = str(end.get("ref") or ""), str(end.get("pin") or "")
        for inst in self.doc.get("instances", []):
            if inst.get("ref") != ref:
                continue
            for t in inst.get("terminals", []):
                if t.get("pin") == pin or (not pin and t.get("terminal") == end.get("terminal")):
                    return {"ref": ref, "pin": t["pin"], "terminal": t.get("terminal")}
        return None

    def put_connection(self, cid, body):
        """Save one PATCHED connection (the Simulation closing a route). An assumed
        one is the seed's — what the bench was taken to be — and is not this call's."""
        if not ID_RE.match(cid or ""):
            raise ValueError("a connection id is 1-64 of A-Z a-z 0-9 _ . : -")
        a, b = self._terminal(body.get("a")), self._terminal(body.get("b"))
        if not a or not b:
            raise ValueError("a and b must each name a terminal of an instance on the bench: {ref, pin}")
        if a == b:
            raise ValueError("a connection joins two different terminals")
        with self.lock:
            conns = self.doc.setdefault("connections", [])
            old = next((c for c in conns if c.get("id") == cid), None)
            if old and old.get("kind") != "patched":
                raise PermissionError(f"{cid} is {old.get('kind')}, not a patch")
            row = {"id": cid, "kind": "patched", "medium": str(body.get("medium") or "wired"),
                   "domain": str(body.get("domain") or ""), "why": str(body.get("why") or ""), "a": a, "b": b}
            row = {k: v for k, v in row.items() if v != ""}
            if old:
                conns[conns.index(old)] = row
            else:
                conns.append(row)
            self._save()
        return row

    def delete_connection(self, cid):
        with self.lock:
            conns = self.doc.get("connections", [])
            old = next((c for c in conns if c.get("id") == cid), None)
            if not old:
                return False
            if old.get("kind") != "patched":
                raise PermissionError(f"{cid} is {old.get('kind')}, not a patch")
            conns.remove(old)
            self._save()
        return True
