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
                       "a": {"ref", "pin", "terminal"} | {"ref", "port"}, "b": {...},
                       "cable"?: {"part", "tag", "length_mm", "status", "colour"}}],  # the cable that makes it
      "shelf"?: {"<maker>/<model>": n}                              # spares owned, not on the bench
    }

THE SHELF (ROAD-3574, the library's 🃏 Collection). Spares the owner counts in by hand (+1 / −1):
owned, not in use, so not instances — nothing draws, cables or discovers them. Each spare is still an
OCCURRENCE in the twin: n occurrences of the part's type, outside the room, in the IfcGroup 'Shelf'
(bench_ifc.py). `set_shelf` is the one writer; it lands through _save like a patch.

THE IFC TWIN. Every write lands as bench.json AND bench.ifc beside it (owner decision 1), the IFC
being bench_ifc.build(<the JSON as stored>), one IFC4X3_ADD2 model: spine, a typed occurrence per
instance with its own ports, an IfcRelConnectsPorts per connection (through an IfcCableSegment when a
real cable makes it). GET /api/bim/bench.ifc serves the same projection; bench_ifc.bench_from_ifc
reads it back to this document, held equal by tests/test_bench_ifc.py.

A terminal's `bay` is where it is permanently cabled in on the patch field
(`card 1 · E12 pin 9`); its `topic` is the capture point that measures it.
Terminals are the instance's own: a type's part carries the ports every
instance of it showed, and an instance carries what IT showed (25 DNS-SD hosts
showed 25 different sets).

THE SEED AND THE STATE. `SRC/bench/seed.bench.json` (written once by
importers/import_bench.py from the retired OS/Simulation/Bench.json) is what a
fresh node starts from. Once anything is written — a patch from the Simulation
— the whole document lives in APK_BIM_STATE/bench.json, the bench's own
history, never the library repo. A later seed still reaches it on load: a
device it newly declares joins whole, an identity fills one the state lacks,
and a device the state has takes the seed's new terminals and geometry
(`sheet`, `mount`) three-way against APK_BIM_STATE/bench.seed-base.json — the
seed as the state last took it in — so a value a person changed (it differs
from the base) and a terminal a person removed stay as they are (ROAD-3717).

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

from . import bench_ifc, ifc, network
from . import part as P

SCHEMA = "apk.bim.bench/1"
KINDS = ("assumed", "patched")
PART_FIELDS = ("id", "manufacturer", "model", "name", "category", "class", "symbol", "stage")
ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")


class TerminalInUse(PermissionError):
    """A patch on a terminal another connection already ends (contracts/problems: bench_terminal_in_use).

    One cable per terminal: IfcPort.ConnectedTo / ConnectedFrom are each SET [0:1], so a port joins one
    IfcRelConnectsPorts per role. It holds everywhere, the assumed fabric too: the switch (U106) and the
    access point (U107) have one port per attached link (split_shared_terminals, ROAD-3598 answer 10)."""
    code = "bench_terminal_in_use"

    def __init__(self, end, other):
        self.end, self.other = end, other
        name = end.get("pin") or "port %s" % end.get("port")
        super().__init__(f"{end.get('ref')} {name} already ends connection {other}: one cable per terminal")


BACKUP = "bench.pre-one-cable.json"
SEED_BASE = "bench.seed-base.json"   # the seed as the state last took it in (ROAD-3717's merge base)
GEOMETRY = ("sheet", "mount")        # an instance's box on the sheet and its place in a rack


def _same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def merge_fields(have, base, seed):
    """Three-way, one level of keys: a key the seed has and the state lacks arrives unless the base had
    it too (then a person removed it); a key whose state value is still the base's takes the seed's.
    With no base (a state written before ROAD-3717) only missing keys arrive. → [changed keys]"""
    changed = []
    for k, v in seed.items():
        if k not in have:
            if base is None or k not in base:
                have[k] = json.loads(json.dumps(v))
                changed.append(k)
        elif base is not None and k in base and _same(have[k], base[k]) and not _same(v, base[k]):
            have[k] = json.loads(json.dumps(v))
            changed.append(k)
    return changed


def merge_seed_device(inst, base, seed):
    """A seed change to a device the state already has (ROAD-3717): its new terminals and its geometry
    (`sheet`, `mount`), never over what a person changed. Terminals are matched by pin: one the seed
    added (not in the base) joins unless the state already has its pin or id (a split C<n>); one the
    person removed (in the base, gone from the state) stays gone; a terminal both have takes the seed's
    field changes the state never made. `base` is the device as the state last took the seed in, None
    when unknown. → ['<ref>.<what>', …] of what arrived."""
    ref, out = inst.get("ref"), []
    for key in GEOMETRY:
        if isinstance(seed.get(key), dict):
            b = (base or {}).get(key) if base is not None else None
            if key not in inst:
                if base is None or key not in base:
                    inst[key] = json.loads(json.dumps(seed[key]))
                    out.append("%s.%s" % (ref, key))
            elif isinstance(inst[key], dict):
                out += ["%s.%s.%s" % (ref, key, k) for k in merge_fields(inst[key], b if isinstance(b, dict) else None, seed[key])]
    seed_terms = [x for x in seed.get("terminals") or [] if isinstance(x, dict) and x.get("pin")]
    if not seed_terms:
        return out
    terms = inst.setdefault("terminals", [])
    by_pin = {x.get("pin"): x for x in terms if isinstance(x, dict)}
    ids = {x.get("id") for x in terms if isinstance(x, dict)}
    base_pins = None if base is None else {x.get("pin"): x for x in base.get("terminals") or [] if isinstance(x, dict)}
    for st in seed_terms:
        pin = st["pin"]
        if pin in by_pin:
            bt = None if base_pins is None else base_pins.get(pin)
            if base_pins is not None and bt is None:
                bt = {}   # the state made this pin itself; the seed's values arrive only where it has none
            got = merge_fields(by_pin[pin], bt if base_pins is not None else None, st)
            out += ["%s.%s" % (pin, k) for k in got]
        elif (base_pins is None or pin not in base_pins) and st.get("id") not in ids:
            terms.append(json.loads(json.dumps(st)))
            by_pin[pin] = terms[-1]
            ids.add(st.get("id"))
            out.append(pin)
    return out
MAX_SHELF = 999   # spares of one part on the shelf (each is an occurrence in the twin)
TERMINAL_ORDER = ("pin", "id", "side", "index", "terminal", "group", "domain", "signal", "bay", "node", "point",
                  "topic", "status", "link", "sheet")


def split_shared_terminals(doc):
    """One cable per terminal on the ASSUMED fabric: a terminal (or a declared port) of an assumed
    instance that N > 1 connections end becomes N terminals, one per link, in connection order.

    The first keeps its pin, id and GlobalId (bench_ifc: inst/<ref>/port/<id>); the others take the next
    free C<n>. All N are named `<name> 1..N` (the part's group-of-N naming, bench_ifc.port_names) and
    carry `group` = the old name, so the part's port row still types them. Each connection end that
    named the shared terminal names its own. Ids follow connection order, so the seed and a state
    copied from it split alike. A real device's shared terminal is never split (that would invent
    ports it has not shown): Bench.shared_terminals still lists it. → [(ref, old pin | port:<name>,
    [pins])] of what changed; [] when nothing was shared."""
    insts = {i.get("ref"): i for i in doc.get("instances") or []}
    uses = {}
    for c in doc.get("connections") or []:
        for e in ("a", "b"):
            end = c.get(e) or {}
            if (insts.get(end.get("ref")) or {}).get("kind") == "assumed":
                uses.setdefault(bench_ifc._end_key(end), []).append(end)
    changed = []
    for (kind, ref, name), ends in uses.items():
        if len(ends) < 2:
            continue
        inst = insts[ref]
        terms = inst.setdefault("terminals", [])
        old = next((t for t in terms if t.get("pin") == name), None) if kind == "pin" else None
        label = (old or {}).get("terminal") or name
        taken = {t.get("id") for t in terms}
        side = (old or {}).get("side") or "connection"
        domain = (old or {}).get("domain") or "network"
        head = str((old or {}).get("signal") or "assumed %s" % label).split(" — ")[0]
        pins = []
        for k, end in enumerate(ends, 1):
            if k == 1 and old:
                t = old
            else:
                n = 1
                while "C%d" % n in taken:
                    n += 1
                taken.add("C%d" % n)
                t = json.loads(json.dumps({key: old[key] for key in ("side", "domain", "link", "status", "sheet")
                                           if old and key in old}))
                t.update({"pin": "%s:C%d" % (ref, n), "id": "C%d" % n, "side": side, "index": n, "domain": domain})
                t.setdefault("status", "declared")
                terms.append(t)
            t["terminal"] = "%s %d" % (label, k)
            t["group"] = label
            t["signal"] = "%s — port %d of %d, for %s" % (head, k, len(ends), next(
                c.get("id") for c in doc["connections"] if end is c.get("a") or end is c.get("b")))
            t["node"] = re.sub(r"\W+", "_", "%s_%s_%s" % (ref, t["id"], t["terminal"]))
            ordered = {k: t[k] for k in TERMINAL_ORDER if k in t}
            ordered.update(t)
            t.clear()
            t.update(ordered)
            end.clear()
            end.update({"ref": ref, "pin": t["pin"], "terminal": t["terminal"]})
            pins.append(t["pin"])
        changed.append((ref, name if kind == "pin" else "port:%s" % name, pins))
    return changed


def squeeze(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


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
        self.seed_arrived = []
        self.doc = self._load()
        if not self._one_cable_per_terminal() and self.doc.get("source") == "state":
            if self.seed_arrived:
                self._save()   # what arrived from the seed is the state's now (and the base moves on)
                print("bench: from the seed — %s" % ", ".join(self.seed_arrived), flush=True)
            elif not self.seed_base.is_file():
                self._save_seed_base()

    def _one_cable_per_terminal(self):
        """A stored bench written before one-cable-per-terminal held everywhere (its assumed fabric
        shared: U106:C1 x102, U107:C1 x11) is migrated once on load: the document as it was is kept
        beside it as bench.pre-one-cable.json, then the split one is saved with its twin."""
        changed = split_shared_terminals(self.doc)
        if not changed or self.doc.get("source") != "state":
            return changed
        backup = self.state.with_name(BACKUP)
        if not backup.exists():
            backup.write_bytes(self.state.read_bytes())
        self._save()
        print("bench: one cable per terminal — split %s (the document before: %s)" % (
            ", ".join("%s %s -> %d" % (ref, old, len(pins)) for ref, old, pins in changed), backup), flush=True)
        return changed

    def _load(self):
        for path in (self.state, self.seed):
            if path and path.is_file():
                try:
                    doc = json.loads(path.read_text("utf-8"))
                except ValueError:
                    continue
                if doc.get("schema") == SCHEMA:
                    doc["source"] = "state" if path == self.state else "seed"
                    if path == self.state:
                        self._adopt_seed_identities(doc)
                    return doc
        return {"schema": SCHEMA, "name": "Bench", "instances": [], "connections": [], "source": None}

    def _adopt_seed_identities(self, doc):
        """An identity (or a stated reason there is none) fixed in the seed after the state
        was first written reaches the state's instance of the same ref — never over one it has."""
        try:
            seed = json.loads(self.seed.read_text("utf-8")) if self.seed and self.seed.is_file() else {}
        except ValueError:
            return
        by_ref = {i.get("ref"): i for i in seed.get("instances") or []}
        self._seed_doc = seed
        try:
            base_doc = json.loads(self.seed_base.read_text("utf-8")) if self.seed_base.is_file() else None
        except ValueError:
            base_doc = None
        base_by_ref = None if base_doc is None else {i.get("ref"): i for i in base_doc.get("instances") or []}
        # a seed change to a device the state has — new terminals, its box — reaches it (ROAD-3717)
        arrived = []
        for inst in doc.get("instances") or []:
            src = by_ref.get(inst.get("ref"))
            if src:
                base = None if base_by_ref is None else base_by_ref.get(inst.get("ref"), {})
                arrived += merge_seed_device(inst, base, src)
        self.seed_arrived = arrived
        # A device DECLARED in the seed after the state was first written (the L2042
        # console, 2026-11-06) joins the bench: appended, never over a ref the state has.
        have = {i.get("ref") for i in doc.get("instances") or []}
        doc.setdefault("instances", []).extend(
            json.loads(json.dumps(i)) for ref, i in by_ref.items() if ref and ref not in have)
        for inst in doc.get("instances") or []:
            src = by_ref.get(inst.get("ref")) or {}
            for key in ("identity", "no_live", "same_box_as"):
                if src.get(key) and not inst.get(key):
                    inst[key] = src[key]
            # a placeholder part the seed has since decided (U35 is a 4263A by its *IDN?)
            if str(inst.get("part") or "").startswith("unidentified/") and src.get("part") \
                    and not str(src["part"]).startswith("unidentified/"):
                inst["part"] = src["part"]

    @property
    def seed_base(self):
        """APK_BIM_STATE/bench.seed-base.json: the seed as the state last took it in — what tells a
        seed change (state still has the base's value) from a person's (ROAD-3717)."""
        return self.state.with_name(SEED_BASE)

    def _save_seed_base(self):
        seed = getattr(self, "_seed_doc", None)
        if seed is None and self.seed and self.seed.is_file():
            try:
                seed = json.loads(self.seed.read_text("utf-8"))
            except ValueError:
                seed = None
        if seed is None:
            return
        tmp = self.seed_base.with_suffix(".tmp")
        tmp.write_text(json.dumps(seed, indent=1, ensure_ascii=False) + "\n", "utf-8")
        os.replace(tmp, self.seed_base)

    @property
    def twin(self):
        """APK_BIM_STATE/bench.ifc: the stored document's IFC4X3 twin (bench_ifc.build of bench.json)."""
        return self.state.with_suffix(".ifc")

    def ifc(self, registry=None):
        """The bench as one IFC4X3 model, from the STORED document (never the live view); with the
        registry's records it is the site model (bench_ifc.build)."""
        with self.lock:
            body = json.loads(json.dumps({k: v for k, v in self.doc.items() if k != "source"}))
        return bench_ifc.build(body, self.library, registry)

    def _save(self):
        """bench.json and its bench.ifc twin, both or neither: the IFC is built from the JSON exactly as
        it reads back BEFORE anything touches the disk, both land as temp files, then are renamed."""
        self.state.parent.mkdir(parents=True, exist_ok=True)
        body = {k: v for k, v in self.doc.items() if k != "source"}
        text = json.dumps(body, indent=1, ensure_ascii=False) + "\n"
        twin = bench_ifc.build(json.loads(text), self.library)
        tmp, tmp_ifc = self.state.with_suffix(".tmp"), self.twin.with_suffix(".ifc.tmp")
        old_ifc = self.twin.read_bytes() if self.twin.is_file() else None
        try:
            tmp.write_text(text, "utf-8")
            tmp_ifc.write_text(twin, "utf-8")
            os.replace(tmp_ifc, self.twin)
            try:
                os.replace(tmp, self.state)
            except OSError:
                if old_ifc is None:
                    self.twin.unlink(missing_ok=True)
                else:
                    self.twin.write_bytes(old_ifc)
                raise
        finally:
            for p in (tmp, tmp_ifc):
                p.unlink(missing_ok=True)
        self._save_seed_base()   # the state now holds this seed: the next merge's base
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
        # a DNS-SD service type + instance name, a SAP/RAVENNA session name, an AirPlay
        # name, a MIDI client, a GPIB address behind a gateway, as the pins' points spell them
        for t in inst.get("terminals") or []:
            seg = str(t.get("point") or "").split("/")
            if len(seg) < 2:
                continue
            wire, root = seg[0], seg[1]
            m = re.match(r"APK\.audio_System_Protocols_dnssd_Device__([A-Za-z0-9-]+)__(tcp|udp)_(.+)$", root)
            if m:
                out.append(("service", f"_{m.group(1)}._{m.group(2)}", squeeze(m.group(3))))
            if wire in ("sap", "ravenna"):
                name = re.sub(r"^APK\.audio_System_Protocols_(sap|ravenna)_Device_((\d+[._]){3}\d+_)?", "", root)
                name = re.sub(r"^[A-Za-z0-9-]+_local_", "", name)   # the announcing host's .local name
                for w in ("sap", "ravenna"):
                    out.append(("service", w, squeeze(name)))
            m = re.match(r"APK\.audio_System_Protocols_appletv_Device_(.+?)_local$", root)
            if m:
                out.append(("service", "_airplay._tcp", squeeze(m.group(1))))
            for leaf in seg[1:]:
                g = re.search(r"TCPIP_((?:\d+\.){3}\d+)_(gpib\d+)_(\d+(?:_\d+)*)_INSTR", leaf)
                if g:
                    out.append(("gpib-at", g.group(1), f"{g.group(2)},{g.group(3).replace('_', ',')}"))
        if str(inst.get("name") or "").count(":") and any(str(t.get("point") or "").startswith("midi/") for t in inst.get("terminals") or []):
            out.append(("service", "midi", squeeze(str(inst["name"]).split(":", 1)[0])))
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
        mac_at = {str(r.get("address")): _mac(r.get("mac")) for r in rows if r.get("address") and r.get("mac")}
        for row in rows:
            hit = {"key": row["key"], "state": row["state"]}
            for wire, kind, name in row.get("services") or []:
                kind = str(kind or "")
                stype = kind if kind.startswith("_") else str(wire or "").lower()
                idx.setdefault(("service", stype, squeeze(name)), hit)
            if str(row["key"]).startswith("usb:"):
                idx.setdefault(("usb", row["key"][4:]), hit)
            g = re.match(r"^TCPIP0?::((?:\d+\.){3}\d+)::(gpib\d+,[\d,]+)", str(row.get("resource") or ""), re.I)
            if g and mac_at.get(g.group(1)):   # the address only finds the gateway; the key is its MAC
                idx.setdefault(("gpib", mac_at[g.group(1)], g.group(2).lower()), hit)
        self._mac_at = mac_at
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
            if part and with_parts:   # with its BIM reference, so a drawing placed from the bench resolves back (ROAD-3576)
                parts[part["id"]] = dict(part, ref=P.ref(part))
            ident = inst.get("identity") or {}
            hit = live.get(("serial", str(ident.get("serial") or "").upper())) if ident.get("serial") else None
            hit = hit or (live.get(("mac", _mac(ident.get("mac")))) if ident.get("mac") else None)
            hit = hit or (live.get(("uuid", str(ident["uuid"]).lower())) if ident.get("uuid") else None)
            if inst.get("same_box_as"):   # one box drawn twice: its live state is the other node's
                continue
            if inst.get("kind") == "assumed":
                inst["no_live"] = "assumed: drawn from the network the bench implies, not discovered, so it has no live state"
                continue
            if ident.get("usb"):
                hit = hit or live.get(("usb", ident["usb"]))
            if not ident:
                keys = []
                for key in self.derived_keys(inst):
                    if key[0] == "gpib-at":   # behind which gateway: its MAC, found once from its address
                        mac = getattr(self, "_mac_at", {}).get(key[1])
                        key = ("gpib", mac, key[2]) if mac else None
                    if key:
                        keys.append(key)
                gpibs = [k for k in dict.fromkeys(keys) if k[0] == "gpib"]
                if len(gpibs) > 1:   # one node naming several addresses is several boxes merged on the sheet
                    keys = [k for k in keys if k[0] != "gpib"]
                    inst["no_live"] = inst.get("no_live") or (f"names {len(gpibs)} GPIB addresses ({', '.join(k[2] for k in gpibs)}): "
                                       "the sheet merged several boxes into one node, so no single box is it")
                if keys:   # what names it, shown, so a reader can check the join (ROAD-3560) — never an address
                    inst["derived_identity"] = [":".join(str(x) for x in k) for k in dict.fromkeys(keys)]
                for key in keys:
                    hit = live.get(key)
                    if hit:
                        hit = dict(hit, by=key[0])   # say what joined it: an announced id or the bus root
                        break
            if hit:
                inst["live"] = hit
        doc["total"] = len(doc.get("instances", []))
        self._guids(doc)
        if with_parts:
            doc["parts"] = parts
        return doc

    @staticmethod
    def _guids(doc):
        """Every row the pages show carries the IfcGlobalId its bench.ifc twin gives it (network-discovery-7),
        so a selection in an IFC viewer maps back: instance, terminal, connection (its cable segment when a
        real cable makes it) and planned system — the same uuid5 roles bench_ifc.py writes."""
        name = doc.get("name") or "Bench"
        g = lambda *r: ifc.guid("bench", name, *[str(x) for x in r])  # noqa: E731
        for inst in doc.get("instances") or []:
            inst["guid"] = g("inst", inst.get("ref"))
            for t in inst.get("terminals") or []:
                t["guid"] = g("inst", inst.get("ref"), "port", t.get("id"))
        for c in doc.get("connections") or []:
            c["guid"] = g("conn", c.get("id"), "cable") if bench_ifc.is_cabled(c) else g("conn", c.get("id"))
        for s in doc.get("systems") or []:
            s["guid"] = g(*network.guid_roles(s.get("id")))

    # ---- the shelf: spares owned, not on the bench (ROAD-3574) --------------------
    def shelf(self):
        with self.lock:
            return dict(self.doc.get("shelf") or {})

    def set_shelf(self, pid, n):
        """The shelf's count of part `pid` set to n (0 takes it off); its twin is rewritten with it,
        both or neither. KeyError for a part the library does not hold, ValueError off 0…MAX_SHELF."""
        if not self.library.get(pid):
            raise KeyError(pid)
        if isinstance(n, bool) or not isinstance(n, (int, float, str)):
            raise ValueError("shelf is a whole number of spares")
        try:
            n = int(n)
        except (TypeError, ValueError):
            raise ValueError("shelf is a whole number of spares") from None
        if n < 0 or n > MAX_SHELF:
            raise ValueError(f"shelf is 0…{MAX_SHELF} spares")
        with self.lock:
            before = self.doc.get("shelf")
            shelf = dict(before or {})
            if n:
                shelf[pid] = n
            else:
                shelf.pop(pid, None)
            if shelf:
                self.doc["shelf"] = dict(sorted(shelf.items()))
            else:
                self.doc.pop("shelf", None)
            try:
                self._save()
            except Exception:
                if before is None:
                    self.doc.pop("shelf", None)
                else:
                    self.doc["shelf"] = before
                raise
        return n

    # ---- the network plan (bim/network.py) ----------------------------------------
    def systems(self):
        with self.lock:
            doc = {"name": self.doc.get("name"), "systems": json.loads(json.dumps(self.doc.get("systems") or []))}
        self._guids(doc)
        return {"total": len(doc["systems"]), "items": doc["systems"]}

    def put_system(self, sid, body):
        """Save one planned VLAN / subnet / stream; its twin is rewritten with it, both or neither."""
        with self.lock:
            row = network.clean(sid, body, self.doc, self._terminal)
            rows = self.doc.setdefault("systems", [])
            before = list(rows)
            old = next((s for s in rows if s.get("id") == sid), None)
            if old and old.get("kind") == "vlan" and row["kind"] != "vlan" and network.children(self.doc, sid):
                raise PermissionError(f"{sid} has {', '.join(network.children(self.doc, sid))} under it")
            if old:
                rows[rows.index(old)] = row
            else:
                rows.append(row)
            try:
                self._save()
            except Exception:
                rows[:] = before
                raise
        return row

    def delete_system(self, sid):
        with self.lock:
            rows = self.doc.get("systems") or []
            old = next((s for s in rows if s.get("id") == sid), None)
            if not old:
                return False
            kids = network.children(self.doc, sid)
            if kids:
                raise PermissionError(f"{sid} has {', '.join(kids)} under it: delete or move them first")
            before = list(rows)
            rows.remove(old)
            if not rows:
                self.doc.pop("systems", None)
            try:
                self._save()
            except Exception:
                self.doc["systems"] = before
                raise
        return True

    # ---- a patch, written back -----------------------------------------------
    def _terminal(self, end):
        """{ref, pin, terminal} for a terminal of a bench instance, or {ref, port} for a port its part
        declares that the instance never showed (the seed's Lab_Instruments LAN ends); else None."""
        if not isinstance(end, dict):
            return None
        ref, pin = str(end.get("ref") or ""), str(end.get("pin") or "")
        for inst in self.doc.get("instances", []):
            if inst.get("ref") != ref:
                continue
            for t in inst.get("terminals", []):
                if t.get("pin") == pin or (not pin and t.get("terminal") == end.get("terminal")):
                    return {"ref": ref, "pin": t["pin"], "terminal": t.get("terminal")}
            port = str(end.get("port") or "")
            part = self.library.get(inst.get("part") or "") if port and not pin else None
            for i, row in enumerate((part or {}).get("ports") or []):
                if any(name == port for name, _ in ifc.terminals(row, i)):
                    return {"ref": ref, "port": port}
        return None

    @staticmethod
    def _cable(raw):
        """The cable that makes a patch {part?, tag?, length_mm?, status?, colour?}, or None."""
        if raw in (None, {}):
            return None
        if not isinstance(raw, dict) or set(raw) - set(bench_ifc.CABLE_KEYS):
            raise ValueError("cable is {part, tag, length_mm, status, colour}")
        out = {}
        for k in ("part", "tag", "status", "colour"):
            if raw.get(k) not in (None, ""):
                if not isinstance(raw[k], str):
                    raise ValueError(f"cable.{k} is text")
                out[k] = raw[k]
        if raw.get("length_mm") is not None:
            n = raw["length_mm"]
            if isinstance(n, bool) or not isinstance(n, (int, float)) or not n > 0:
                raise ValueError("cable.length_mm is a positive number of mm")
            out["length_mm"] = n
        return out or None

    def _ends_in_use(self, skip=None):
        """(ref, pin) / (ref, port) end -> [ids of the connections that end there], skip's own aside."""
        out = {}
        for c in self.doc.get("connections") or []:
            if c.get("id") == skip:
                continue
            for e in ("a", "b"):
                ids = out.setdefault(bench_ifc._end_key(c.get(e)), [])
                if c.get("id") not in ids:
                    ids.append(c.get("id"))
        return out

    def shared_terminals(self):
        """[{ref, pin | port, connections}] for every terminal more than one connection ends. Empty: the
        assumed fabric has one port per link (split_shared_terminals) and a PUT on a used terminal is
        refused, so a row here is a document written by hand around the rule."""
        out = []
        for (kind, ref, name), ids in self._ends_in_use().items():
            if len(ids) > 1:
                out.append({"ref": ref, kind: name, "connections": ids})
        return out

    def put_connection(self, cid, body):
        """Save one PATCHED connection (the Simulation closing a route). An assumed
        one is the seed's — what the bench was taken to be — and is not this call's."""
        if not ID_RE.match(cid or ""):
            raise ValueError("a connection id is 1-64 of A-Z a-z 0-9 _ . : -")
        a, b = self._terminal(body.get("a")), self._terminal(body.get("b"))
        if not a or not b:
            raise ValueError("a and b must each name a terminal of an instance on the bench: {ref, pin} "
                             "(or {ref, port}, a port its part declares)")
        if a == b:
            raise ValueError("a connection joins two different terminals")
        cable = self._cable(body.get("cable"))
        with self.lock:
            conns = self.doc.setdefault("connections", [])
            old = next((c for c in conns if c.get("id") == cid), None)
            if old and old.get("kind") != "patched":
                raise PermissionError(f"{cid} is {old.get('kind')}, not a patch")
            used = self._ends_in_use(skip=cid)
            for end in (a, b):
                if used.get(bench_ifc._end_key(end)):
                    raise TerminalInUse(end, used[bench_ifc._end_key(end)][0])
            row = {"id": cid, "kind": "patched", "medium": str(body.get("medium") or "wired"),
                   "domain": str(body.get("domain") or ""), "why": str(body.get("why") or ""), "a": a, "b": b,
                   "cable": cable}
            row = {k: v for k, v in row.items() if v not in ("", None)}
            before = list(conns)
            if old:
                conns[conns.index(old)] = row
            else:
                conns.append(row)
            try:
                self._save()
            except Exception:
                conns[:] = before   # nothing landed on disk: neither does it in memory
                raise
        return row

    def delete_connection(self, cid):
        with self.lock:
            conns = self.doc.get("connections", [])
            old = next((c for c in conns if c.get("id") == cid), None)
            if not old:
                return False
            if old.get("kind") != "patched":
                raise PermissionError(f"{cid} is {old.get('kind')}, not a patch")
            before = list(conns)
            conns.remove(old)
            try:
                self._save()
            except Exception:
                conns[:] = before
                raise
        return True
