# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BENCH'S DEVICES, EACH TIED TO ITS PART — and remembered after it goes dark.

The Discovery Engine knows what is on the bench NOW. When a device stops
answering it is buried: its live rows are erased and the graveyard keeps only
a label. Anything bound to that device (a touch-panel control, a wire) then
has nothing to point at. This registry is the memory the engine deliberately
does not keep: every identified device it has ever seen, linked to its BIM
part, in one of three states —

    online      in the engine's roster, online, and seen within TRUST_SECS
    graveyard   gone from the roster within RECENT_SECS — recently dead
    remembered  gone longer than that; still here, so its associations hold

A device that comes back is the same record (same key), so whatever was bound
to it is bound again. IDENTITY IS THE SERIAL / USB ID / MAC, NEVER THE IP or
the port path: an address is where a device was, not who it is.

A model the library has no part for gets a STUB part (sources: discovered),
so every instance always has a part to point at.

A device the engine sees but cannot name (a Cast speaker, a DNS-SD host, a
Dante box — no make and model) is remembered too, by its engine id (MAC),
never its IP: `unidentified: true`, no part, with the device ids it announces
(a Cast id's 32 hex digits, as a UUID) so the bench can join on them. Such
rows stay out of /api/bim/instances (every item there has a part) and are read
by bench.py through listing(unidentified=True). The NMOS registry's live
devices are read too (APK_BIM_NMOS_QUERY), so a bench instance known by its
NMOS id can say whether it is registered now (ROAD-3533).

The roster is read through os-api's /discovery relay (APK_BIM_DISCOVERY);
state lives in APK_BIM_STATE (a volume), never in the library repo — it is
this bench's history, not the world's catalogue.
"""
import json
import os
import re
import threading
import time
import urllib.request
from pathlib import Path

from . import part as P
from .panels import visa as P_visa

TRUST_SECS = int(os.environ.get("APK_BIM_TRUST_SECS", "300"))           # nothing unverified for 5 min is trusted
RECENT_SECS = int(os.environ.get("APK_BIM_RECENT_SECS", str(7 * 86400)))  # "recently graveyarded"
INTERVAL = int(os.environ.get("APK_BIM_POLL_SECS", "30"))
NMOS_QUERY = os.environ.get("APK_BIM_NMOS_QUERY", "").rstrip("/")   # IS-04 Query API; empty = off
HEX_ID = re.compile(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])")
ANY_IP = re.compile(r"\d{1,3}(\.\d{1,3}){3}")
UNNAMED = {"unknown", "none", "null", "na", "", "generic", "device"}
IP_LIKE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
FIRMWARE_WORD = re.compile(r"^[vV]?\d+(?:[._-]\w+)*$")   # "3.02.03", "v1.2", "20231101": a version, not a word
VISA_FAMILY = {"dmm", "oscilloscope", "generator", "lcr", "load", "power", "spectrum", "router", "testset",
               "counter", "analyzer", "distortion", "source", "meter"}


# A make that is a bare signed integer is an instrument's error-queue code ("+0",
# "-113", "-410") from an exchange that crossed another — never a maker (ROAD-3539).
SCPI_CODE = re.compile(r"^\s*[+-]?\d+\s*$")


def scpi_error_make(make):
    return bool(SCPI_CODE.match(str(make or "")))


def _key(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def identity_key(row):
    """Who a roster row IS: serial / engine id / MAC — never an address."""
    ident = row.get("identity") or {}
    make, model = ident.get("make"), ident.get("model")
    serial = str(ident.get("serial") or "").strip()
    if serial and serial not in ("0", "N/A") and make and model:
        return f"serial:{P.slug(make)}:{P.slug(model)}:{serial}"
    iid = str(ident.get("id") or "")
    if iid and not IP_LIKE.match(iid.split(":", 1)[-1]):
        return iid
    mac = (row.get("mac") or ident.get("mac") or "").lower()
    if mac:
        return f"mac:{mac}"
    return None


def announced_ids(row):
    """The device ids a roster row announces in its service names — a Cast device's
    32-hex id, written as a UUID. An id the device states, never a friendly name."""
    names = [row.get("name")] + [s.get("name") for s in row.get("services") or [] if isinstance(s, dict)]
    out = []
    for name in names:
        for h in HEX_ID.findall(str(name or "").lower()):
            u = f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"
            if u not in out:
                out.append(u)
    return out


def engine_key(row):
    """Who an unnamed roster row IS: its identity key, else the engine's own key —
    and never one that carries an address."""
    key = identity_key(row) or str(row.get("key") or "")
    return None if not key or ANY_IP.search(key) else key


def first_key(rec):
    """The key a record was first filed under: its oldest alias, else its key. A device first known by
    its MAC keeps that first key's IFC GlobalId once it reads its serial (bench_ifc, ROAD-3581)."""
    aliases = [a for a in (rec or {}).get("aliases") or [] if a and not ANY_IP.search(str(a))]
    return aliases[0] if aliases else (rec or {}).get("key")


class Instances:
    def __init__(self, library, state_dir, source=None, panels=None):
        self.library = library
        self.panels = panels   # panels.BusPanels: each device's default GUI, from the bus
        self.source = (source or "").rstrip("/")
        self.path = Path(state_dir) / "instances.json"
        self.lock = threading.RLock()
        self.records = {}
        self.polled_at = None
        self.source_ok = None
        self.error = None
        self.nmos_live = set()   # NMOS device/node ids registered now
        self.nmos_ok = None
        try:
            self.records = json.loads(self.path.read_text("utf-8")).get("instances", {})
        except (OSError, ValueError):
            pass

    # ---- the part a make/model is --------------------------------------------
    def _maker_index(self):
        idx = {}
        for slug, rec in self.library.makers.items():
            for alias in [rec.get("name"), slug] + list(rec.get("aka") or []):
                idx.setdefault(_key(alias), slug)
        for part in self.library.parts.values():
            for alias in [part.get("manufacturer")] + list(part.get("aka") or []):
                idx.setdefault(_key(alias), part.get("maker"))
        return idx

    def resolve(self, make, model, family=None, protocol=None, create=True):
        if scpi_error_make(make):
            return None   # an error-queue reply read as an identity: no part, ever
        idx = self._maker_index()
        maker = idx.get(_key(make)) or idx.get(_key(str(make).split()[0] if make else "")) or P.slug(make)
        pid = P.part_id(maker, model)
        if self.library.get(pid):
            return pid
        # "HP 34401A" vs "34401A": a model written with the maker's name in front
        folded = re.sub(r"[^a-z0-9]", "", str(model).lower())   # a spelling folded into another part
        for part in self.library.parts.values():
            if part.get("maker") == maker and folded in {re.sub(r"[^a-z0-9]", "", str(m).lower()) for m in [part.get("model")] + list(part.get("model_aka") or [])}:
                return part["id"]
        bare = re.sub(r"^" + re.escape(str(make or "")) + r"[\s_-]*", "", str(model), flags=re.I)
        if bare != model and self.library.get(P.part_id(maker, bare)):
            return P.part_id(maker, bare)
        if not create:
            return None
        fam = str(family or "").lower()
        category = "Test & Measurement" if (protocol == "visa" or fam in VISA_FAMILY) else "Other"
        known = self.library.maker(maker) or {}
        self.library.save({
            "id": pid, "maker": maker, "manufacturer": known.get("name") or make, "model": model,
            "category": category, "class": family or None, "sources": ["discovered"],
            "note": "seen on the bench by the Discovery Engine; no catalogue entry yet — a stub to fill in",
        })
        return pid

    # ---- one sweep -----------------------------------------------------------
    def _fetch(self, path):
        with urllib.request.urlopen(f"{self.source}{path}", timeout=8) as r:
            return json.loads(r.read())

    def poll(self):
        if not self.source:
            return
        now = int(time.time())
        try:
            roster = self._fetch("/api/bench")
        except Exception as exc:  # noqa: BLE001 — any failure is "the engine did not answer"
            with self.lock:
                self.source_ok, self.error, self.polled_at = False, str(exc)[:200], now
            return
        seen = set()
        with self.lock:
            rows = roster if isinstance(roster, list) else []
            live_keys = {k for r in rows for k in (identity_key(r), engine_key(r)) if k}
            for row in rows:
                ident = row.get("identity") or {}
                make, model = ident.get("make"), ident.get("model")
                key = identity_key(row)
                if scpi_error_make(make):
                    continue  # an error-queue reply, not a device (ROAD-3539)
                if not (key and make and model) or _key(make) in UNNAMED or _key(model) in UNNAMED:
                    self._remember_unnamed(row, now, seen)
                    continue  # unidentified: nothing to tie to a part
                seen.add(key)
                rec = self.records.get(key) or self._upgrade(key, row, live_keys) \
                    or {"key": key, "first_seen": ident.get("first_seen") or now}
                if not rec.get("part") or not self.library.get(rec["part"]):   # new, or its part was folded/renamed
                    rec["part"] = self.resolve(make, model, ident.get("family"), ident.get("protocol"))
                last = int(ident.get("last_seen") or row.get("last_seen") or now)
                online = bool(ident.get("is_online", True)) and now - last <= TRUST_SECS
                rec.update({
                    "make": make, "model": model, "name": row.get("name") or f"{make} {model}",
                    "family": ident.get("family"), "protocol": ident.get("protocol"),
                    "serial": ident.get("serial") or None, "firmware": ident.get("firmware") or None,
                    "mac": (row.get("mac") or ident.get("mac") or None),
                    "address": row.get("address") or ident.get("ip"),   # where it was last — not who it is
                    "resource": ident.get("resource"),
                    "services": sorted({(s.get("wire"), s.get("kind"), s.get("name")) for s in row.get("services") or []
                                        if isinstance(s, dict) and s.get("wire") not in ("ping", "ptp") and s.get("name")}) or None,
                    "last_seen": max(last, rec.get("last_seen") or 0),
                })
                if online:
                    rec["died_at"] = None
                elif not rec.get("died_at"):
                    rec["died_at"] = now
                self.records[key] = rec
            for key in [k for k, r in self.records.items() if scpi_error_make(r.get("make"))]:
                del self.records[key]   # rows filed from an error-queue reply before ROAD-3539
            self._sight_panels(now, seen, roster if isinstance(roster, list) else [])
            for key, rec in self.records.items():
                if key not in seen and not rec.get("died_at"):
                    rec["died_at"] = now   # buried by the engine: remember when we noticed
            self.source_ok, self.error, self.polled_at = True, None, now
            self._save()

    def _upgrade(self, key, row, live_keys):
        """A serial: key for a device the registry filed earlier by its MAC (or the engine's own key) — the
        same box, now read: that record moves to the new key, the old key kept in `aliases` (first first),
        so whatever was bound to it, its first_seen and its IFC GlobalId (first_key) hold. Never when the
        old key is still a row of its own in this sweep (a GPIB gateway's MAC its instruments share)."""
        if not key.startswith("serial:"):
            return None
        ident = row.get("identity") or {}
        mac = str(row.get("mac") or ident.get("mac") or "").lower()
        for old in dict.fromkeys(k for k in (f"mac:{mac}" if mac else None, str(ident.get("id") or ""),
                                              str(row.get("key") or "")) if k):
            if old == key or old in live_keys or old not in self.records or ANY_IP.search(old):
                continue
            if str(self.records[old].get("key", old)).startswith("serial:"):
                continue   # another device's serial record: never merged
            rec = self.records.pop(old)
            rec.pop("unidentified", None)
            rec["aliases"] = [a for a in rec.get("aliases") or [] if a != key] + [old]
            rec["key"] = key
            return rec
        return None

    @staticmethod
    def _physical(part):
        """A part that is a box: never one the library itself says has no hardware (a Cast speaker
        group, ext.virtual.hardware false) — a hosted group never names a roster row (ROAD-3726)."""
        return ((part.get("ext") or {}).get("virtual") or {}).get("hardware") is not False

    def _parts_of_model(self, model):
        want = _key(model)
        if not want:
            return []
        return [p for p in self.library.parts.values() if self._physical(p)
                and want in {_key(m) for m in [p.get("model")] + list(p.get("model_aka") or [])}]

    def part_of_presented(self, row):
        """The library part an unnamed roster row's own model string is (ROAD-3737) — and the firmware
        that string carries. The engine files a box it cannot *IDN? (an SNMP sysDescr, an mDNS md) with
        `identity: null` and `models: ["TEG-240WS 3.02.03"]`: the model is the first word, the rest its
        firmware. Tried in turn on each string: the whole string; the string with its maker's name in
        front taken off ("Brother HL-L2405W"); the first word, only when every word after it is a
        version ("3.02.03" — never "Chromecast Audio" to "Chromecast"). The maker the row's vendor (its
        OUI) names narrows the hits; with no such maker, only a model one part alone has is taken.
        Matches existing parts only — a free-form string never makes a stub."""
        idx = self._maker_index()
        vendor = str(row.get("vendor") or "")
        vmaker = (idx.get(_key(vendor)) or idx.get(_key(vendor.split()[0]))) if vendor.split() else None
        for text in row.get("models") or []:
            words = str(text or "").split()
            if not words or _key(" ".join(words)) in UNNAMED:
                continue
            tries = [(" ".join(words), None, vmaker)]
            lead = idx.get(_key(words[0]))
            if lead and len(words) > 1:
                tries.append((" ".join(words[1:]), None, lead))
            if len(words) > 1 and all(FIRMWARE_WORD.match(w) for w in words[1:]):
                tries.append((words[0], " ".join(words[1:]), vmaker))
            for model, firmware, maker in tries:
                hits = self._parts_of_model(model)
                mine = [p for p in hits if maker and p.get("maker") == maker]
                pick = mine or (hits if not maker and len(hits) == 1 else [])
                if pick:
                    return sorted(pick, key=lambda p: (p.get("stage") != "declared", p["id"]))[0], firmware
        return None, None

    def _remember_unnamed(self, row, now, seen):
        key = engine_key(row)
        if not key:
            return
        seen.add(key)
        rec = self.records.get(key) or {"key": key, "first_seen": row.get("first_seen") or now}
        last = int(row.get("last_seen") or now)
        online = bool(row.get("is_online", True)) and now - last <= TRUST_SECS
        rec.update({
            "unidentified": True, "name": row.get("name") or None,
            "mac": row.get("mac") or None, "vendor": row.get("vendor") or None,
            "ids": announced_ids(row) or None,
            "protocols": sorted({s.get("wire") for s in row.get("services") or [] if isinstance(s, dict) and s.get("wire")}) or None,
            # what it announces, as the engine heard it: (wire, service type, instance name) —
            # a DNS-SD instance + type or a SAP session names a service, never an address
            "services": sorted({(s.get("wire"), s.get("kind"), s.get("name")) for s in row.get("services") or []
                                if isinstance(s, dict) and s.get("wire") not in ("ping", "ptp") and s.get("name")}) or None,
            "address": row.get("address"),   # where it was last — not who it is
            "last_seen": max(last, rec.get("last_seen") or 0),
        })
        part, firmware = self.part_of_presented(row)
        if part:   # named by its own model string: an instance of that part, still keyed by its MAC
            rec.pop("unidentified", None)
            name = rec.get("name")
            rec.update({"part": part["id"], "make": part.get("manufacturer"), "model": part.get("model"),
                        "firmware": firmware, "matched_by": "model",
                        "name": name if name and not IP_LIKE.match(name) else f"{part.get('manufacturer')} {part.get('model')}"})
        elif rec.get("matched_by") == "model":   # its part left the library: unnamed again
            for k in ("part", "make", "model", "firmware", "matched_by"):
                rec.pop(k, None)
        if online:
            rec["died_at"] = None
        elif not rec.get("died_at"):
            rec["died_at"] = now
        self.records[key] = rec

    def _part_by_model(self, model, family=None):
        """The library part a presented model is: its model or an alias, a part of the
        panel's family first, then any Test & Measurement part."""
        want = _key(model)
        hits = [p for p in self.library.parts.values()
                if want and want in {_key(m) for m in [p.get("model")] + list(p.get("model_aka") or [])}]
        for ok in (lambda p: _key(p.get("class")) == _key(family), lambda p: p.get("category") == "Test & Measurement", lambda p: True):
            pick = [p for p in hits if ok(p)]
            if pick:
                return sorted(pick, key=lambda p: (p.get("stage") != "declared", p["id"]))[0]
        return None

    def _sight_panels(self, now, seen, roster):
        """A box presenting an Instruments panel is on the bench now (ROAD-3549).

        The engine's roster stopped carrying VISA identities (its rows for the GPIB
        gateway are a MAC and a ping), so a registry fed by the roster alone buried
        every instrument while their panels were on the bus. A presented panel is a
        sighting: it refreshes the record it is (same VISA resource, else same serial
        and model); a box no record knows is filed by its serial, else by the MAC of the
        gateway it sits behind plus its bus address — never by an IP alone."""
        if not self.panels:
            return
        macs = {str(r.get("address") or ""): str(r.get("mac") or "").lower() for r in roster if r.get("mac")}
        by_res = {P_visa(r.get("resource")): k for k, r in self.records.items() if r.get("resource")}
        for pan in self.panels.presented():
            model, serial, res = pan.get("model"), str(pan.get("serial") or "").strip(), pan.get("resource")
            if not model or _key(model) in UNNAMED:
                continue
            key = by_res.get(P_visa(res)) if res else None
            if not key and serial:
                key = next((k for k, r in self.records.items()
                            if str(r.get("serial") or "") == serial and _key(r.get("model")) == _key(model)), None)
            if not key:
                part = self._part_by_model(model, pan.get("type"))
                if not part:
                    continue   # a model the library does not know: no part is made from a panel
                make = part.get("manufacturer") or ""
                if serial and serial not in ("0", "N/A") and make:
                    key = f"serial:{P.slug(make)}:{P.slug(model)}:{serial}"
                else:
                    m = re.match(r"^TCPIP0?::([\d.]+)::(gpib\d+,[\d,]+)", str(res or ""), re.I)
                    mac = macs.get(m.group(1)) if m else None
                    if not mac:
                        continue   # nothing but an address to know it by: not filed
                    key = f"mac:{mac}/{m.group(2).lower()}"
                rec = self.records.get(key) or {"key": key, "first_seen": now, "make": make, "model": model,
                                                "part": part["id"]}
                wire = re.search(r"/Protocols/([^/]+)/", str(pan.get("write_topic") or res or "") + "/")
                rec.update({"family": pan.get("type"), "protocol": wire.group(1) if wire else "visa",
                            "resource": res, "serial": serial or None,
                            "name": rec.get("name") or f"{make} {model}".strip()})
                self.records[key] = rec
            rec = self.records[key]
            wire = re.search(r"/Protocols/([^/]+)/", str(pan.get("write_topic") or "") + "/")
            if wire and rec.get("sighted_by") == "panel":
                rec["protocol"] = wire.group(1)   # a Cast box is not VISA (the first pass said so)
            seen.add(key)
            rec["last_seen"] = max(now, rec.get("last_seen") or 0)
            rec["died_at"] = None
            rec["sighted_by"] = "panel"

    def poll_nmos(self):
        """The IS-04 registry's devices and nodes, all pages. Registered = alive: the
        registry drops a node whose heartbeats stop."""
        if not NMOS_QUERY:
            return
        live = set()
        try:
            for kind in ("nodes", "devices"):
                url, seen_pages = f"{NMOS_QUERY}/{kind}?paging.limit=100", 0
                while url and seen_pages < 200:
                    with urllib.request.urlopen(url, timeout=8) as r:
                        body, link = json.loads(r.read()), r.headers.get("Link") or ""
                    seen_pages += 1
                    new = {x.get("id") for x in body if isinstance(x, dict) and x.get("id")} - live
                    if not new:
                        break
                    live |= new
                    prev = [p.split(";")[0].strip(" <>") for p in link.split(",") if 'rel="prev"' in p]
                    # follow older pages on the host we were given, not the one the registry names
                    url = (NMOS_QUERY + prev[0][prev[0].index(f"/{kind}"):]) if prev else None
        except Exception:  # noqa: BLE001 — the registry did not answer: nothing is known registered
            with self.lock:
                self.nmos_live, self.nmos_ok = set(), False
            return
        with self.lock:
            self.nmos_live, self.nmos_ok = live, True

    def _save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"instances": self.records}, indent=1, ensure_ascii=False), "utf-8")
            os.replace(tmp, self.path)
        except OSError as exc:
            self.error = f"state not saved: {exc}"

    def run_forever(self):
        while True:
            self.poll()
            self.poll_nmos()
            time.sleep(INTERVAL)

    # ---- reading -------------------------------------------------------------
    @staticmethod
    def state_of(rec, now):
        if not rec.get("died_at"):
            return "online"
        return "graveyard" if now - rec["died_at"] <= RECENT_SECS else "remembered"

    def view(self, rec, now):
        part = self.library.get(rec.get("part") or "") or {}
        return {
            **{k: v for k, v in rec.items() if v not in (None, "")},
            "state": self.state_of(rec, now),
            "part": {k: part.get(k) for k in ("id", "manufacturer", "model", "name", "category", "class", "symbol", "stage")
                     if part.get(k) is not None} if part else {"id": rec.get("part")},
            "icon": part.get("symbol") or (self.library.maker(part.get("maker") or "") or {}).get("icon"),
            # connected, discovered, known — and presenting its own panel: that panel is its default GUI
            "panel": self.panels.for_instance(rec) if self.panels and not rec.get("unidentified") else None,
        }

    def listing(self, states=("online", "graveyard"), unidentified=False):
        now = int(time.time())
        with self.lock:
            rows = [self.view(r, now) for r in self.records.values() if unidentified or not r.get("unidentified")]
        rows = [r for r in rows if r["state"] in states]
        order = {"online": 0, "graveyard": 1, "remembered": 2}
        rows.sort(key=lambda r: (order[r["state"]], (r.get("make") or "").lower(), (r.get("model") or "").lower(), r["key"]))
        return {"source": self.source or None, "source_ok": self.source_ok, "error": self.error,
                "polled_at": self.polled_at, "trust_secs": TRUST_SECS, "recent_secs": RECENT_SECS,
                "total": len(rows), "items": rows}

    def of_part(self, pid):
        """The bench's devices of one part — online first — each with its default GUI."""
        now = int(time.time())
        with self.lock:
            rows = [self.view(r, now) for r in self.records.values() if r.get("part") == pid and not r.get("unidentified")]
        order = {"online": 0, "graveyard": 1, "remembered": 2}
        return sorted(rows, key=lambda r: (order[r["state"]], r["key"]))

    def get(self, key):
        with self.lock:
            rec = self.records.get(key) or next((r for r in self.records.values() if key in (r.get("aliases") or [])), None)
        return self.view(rec, int(time.time())) if rec else None

    def forget(self, key):
        with self.lock:
            if self.records.pop(key, None) is None:
                return False
            self._save()
            return True
