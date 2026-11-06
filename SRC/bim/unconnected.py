# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""DECLARED BUT UNCONNECTED — what on the bench still needs a cable, and where it probably goes.

A bench instance declares its terminals (bench.py); a connection ends two of them. Until one does, the
terminal is declared and nothing is behind it, and every page that draws the device should be able to say
so. Two reads:

    GET /api/bim/bench/unconnected                      every instance: {ref, name, declared, connected, unconnected}
    GET /api/bim/bench/unconnected?ref=U19              one instance: its declared terminals with no connection
                                                        (`items`), the connected ones with their far end, the counts
    GET /api/bim/bench/frame?path=<frame path>|ref=U19|device=<panel key / VISA resource / instance key>
                            &el=<kind>:<slot>:<n>:<label>  (repeatable)[&free=1]
                                                        A DEVICE PANEL'S FRAME ON THE BENCH: the instance the
                                                        panel's device is (by identity, never an IP alone), each
                                                        frame element mapped to the bench terminal it names, what is
                                                        at the far end or "needs_connecting", and a proposed far end
                                                        from the element's words. free=1 adds every free terminal on
                                                        the bench, for a picker.

WHICH INSTANCE. A panel names its device by key, VISA resource and (sometimes) serial — APK.audio/System/Gui/
Panels/<key>, held by panels.BusPanels. That resource finds the registry record (instances.py) as the
registry itself does, and the record finds the bench instance: by the bench's own live join (Bench.view),
else the same serial, else the GPIB address behind the same gateway MAC (a terminal of the instance names
the resource; the address only finds the gateway, the key is its MAC — Bench.derived_keys' rule). An
instance naming more than one GPIB address is several boxes merged on the sheet and joins nothing.

WHICH TERMINAL. A frame element is (kind, slot, n): a crosspoint row or column, or a relay channel. config.ini
[frame] says how each kind spells the code a bench terminal's name begins with (`X{slot}-R{n}` is row 10
of card 0, "X0-R10 Scope Channel 1"). An element whose code no terminal carries is "not_declared".

WHERE IT PROBABLY GOES. The element's label, the terminal's own name and its signal text are split into
words and scored against every other instance's names, alias, part (model, name, class, maker), `about`
(a bare number or a domain's name never names a device) and its free terminals (config.ini [propose]: weights, stopwords, thresholds — no device list or label map
here). One clear winner is a proposal the person confirms (the page PUTs it as a patch); a tie or nothing
leaves the element "needs_connecting" with its candidates. Standard library only.
"""
import configparser
import json
import os
import re
from pathlib import Path

from .bench_ifc import _end_key
from .panels import visa

CONFIG = Path(__file__).resolve().with_name("config.ini")
STATES = ("online", "graveyard", "remembered")
EL_RE = re.compile(r"^([a-z]+):([^:]*):([^:]+):(.*)$", re.S)
GPIB_RES = re.compile(r"TCPIP\d*::((?:\d+\.){3}\d+)::(gpib\d+,[\d,]+)", re.I)
GPIB_POINT = re.compile(r"TCPIP\d*_((?:\d+\.){3}\d+)_(gpib\d+)_(\d+(?:_\d+)*)_INSTR", re.I)

DEFAULTS = {
    "frame": {"row": "X{slot}-R{n}", "column": "X{slot}-C{n:02d}", "channel": "{n}"},
    "propose": {"stopwords": "", "skip_domains": "", "min_word": "3", "min_device": "2", "min_margin": "2",
                "candidates": "6", "w_model": "4", "w_alias": "3", "w_name": "2", "w_class": "2", "w_part": "1",
                "w_maker": "1", "w_about": "1", "w_terminal": "1", "w_domain": "1", "w_side": "0.5"},
}


def config(path=None):
    """config.ini [frame] + [propose] (APK_BIM_CONFIG names another file), over the defaults."""
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(path or os.environ.get("APK_BIM_CONFIG") or CONFIG, encoding="utf-8")
    except (OSError, configparser.Error):
        pass
    out = {}
    for sec, keys in DEFAULTS.items():
        have = cp[sec] if cp.has_section(sec) else {}
        out[sec] = {k: str(have.get(k, d)).strip() for k, d in keys.items()}
        for k in have:   # a [frame] kind the defaults do not name is still a kind
            out[sec].setdefault(k, str(have[k]).strip())
    p = out["propose"]
    p["stop"] = {w for w in re.split(r"[,\s]+", p["stopwords"].lower()) if w}
    p["skip"] = {w for w in re.split(r"[,\s]+", p["skip_domains"].lower()) if w}
    return out


def words(text):
    return [w for w in re.split(r"[^a-z0-9]+", str(text or "").lower()) if w]


def _hit(w, tokens, min_word):
    if w in tokens:
        return True
    return len(w) >= min_word and any(len(t) >= min_word and (w in t or t in w) for t in tokens)


# ---- the bench as stored ------------------------------------------------------------
def _doc(bench):
    with bench.lock:
        return json.loads(json.dumps({k: v for k, v in bench.doc.items() if k != "source"}))


def _ends(doc):
    """(pin|port, ref, name) -> [connection] for every connection end."""
    out = {}
    for c in doc.get("connections") or []:
        for e in ("a", "b"):
            out.setdefault(_end_key(c.get(e)), []).append(c)
    return out


def _alias(inst):
    return str(inst.get("alias") or inst.get("name") or inst.get("ref") or "")


def _far(doc, conn, here):
    """The other end of `conn` seen from terminal key `here`: {ref, pin|port, terminal, alias, label}."""
    a, b = conn.get("a") or {}, conn.get("b") or {}
    end = b if _end_key(a) == here else a
    inst = next((i for i in doc.get("instances") or [] if i.get("ref") == end.get("ref")), {})
    term = end.get("terminal") or end.get("port")
    if not term and end.get("pin"):
        term = next((t.get("terminal") for t in inst.get("terminals") or [] if t.get("pin") == end["pin"]), None)
    far = {k: end[k] for k in ("ref", "pin", "port") if end.get(k)}
    far.update(terminal=term, alias=_alias(inst) or end.get("ref"))
    far["label"] = f"{far['alias']} · {term or end.get('pin') or end.get('port')}"
    return {"connection": conn.get("id"), "kind": conn.get("kind"), "why": conn.get("why"), "far": far}


def _row(t):
    return {k: t.get(k) for k in ("pin", "id", "terminal", "side", "domain", "signal", "bay") if t.get(k) is not None}


def instance_body(doc, ref):
    inst = next((i for i in doc.get("instances") or [] if i.get("ref") == ref), None)
    if not inst:
        return None
    ends = _ends(doc)
    free, used = [], []
    for t in inst.get("terminals") or []:
        conns = ends.get(("pin", ref, t.get("pin")))
        if conns:
            used.append(dict(_row(t), **_far(doc, conns[0], ("pin", ref, t.get("pin")))))
        else:
            free.append(_row(t))
    n = len(free) + len(used)
    return {"ref": ref, "name": inst.get("name"), "alias": _alias(inst), "part": inst.get("part"),
            "declared": n, "connected": len(used), "unconnected": len(free),
            "summary": f"{len(used)} of {n} terminals connected · {len(free)} need connecting",
            "items": free, "connected_terminals": used}


def summary_body(doc):
    ends = _ends(doc)
    rows = []
    for inst in doc.get("instances") or []:
        ts = inst.get("terminals") or []
        if not ts:
            continue
        c = sum(1 for t in ts if ends.get(("pin", inst.get("ref"), t.get("pin"))))
        rows.append({"ref": inst.get("ref"), "name": inst.get("name"), "declared": len(ts), "connected": c,
                     "unconnected": len(ts) - c})
    return {"total": len(rows), "unconnected": sum(r["unconnected"] for r in rows), "items": rows}


# ---- which instance a panel's device is ---------------------------------------------
def _gpib(text, mac_at):
    """(gateway MAC, gpibN,M) a resource or capture point names — None without a known gateway MAC."""
    s = str(text or "")
    m = GPIB_RES.search(s)
    if m:
        ip, addr = m.group(1), m.group(2).lower()
    else:
        m = GPIB_POINT.search(s)
        if not m:
            return None
        ip, addr = m.group(1), f"{m.group(2)},{m.group(3).replace('_', ',')}".lower()
    mac = mac_at.get(ip)
    return (mac, addr) if mac else None


def resolve(bench, instances=None, panels=None, ref=None, wants=()):
    """(ref, how) for the bench instance a panel / device names, or (None, why not)."""
    refs = {i.get("ref") for i in bench.doc.get("instances") or []}
    if ref:
        return (ref, "ref") if ref in refs else (None, f"no instance {ref} on the bench")
    wants = [w for w in wants if w]
    if not wants:
        return None, "name the instance (ref=) or the device (path= / device=)"
    panel = None
    if panels is not None:
        with panels.lock:
            by_key = dict(panels.by_key)
        panel = next((by_key[w] for w in wants if w in by_key), None)
        panel = panel or next((p for p in by_key.values() if p.get("resource")
                               and any(visa(w) == visa(p["resource"]) for w in wants)), None)
    resource = (panel or {}).get("resource") or next((w for w in wants if "::" in w), None)
    serial = (panel or {}).get("serial")
    rows = instances.listing(STATES, unidentified=True)["items"] if instances else []
    rec = next((r for r in rows if resource and r.get("resource") and visa(r["resource"]) == visa(resource)), None)
    rec = rec or next((r for r in rows if r.get("key") in wants), None)
    if not rec and not panel:
        return None, "no panel and no registry device by that name"
    view = bench.view()
    if rec:
        hit = next((i for i in view["instances"] if (i.get("live") or {}).get("key") == rec["key"]), None)
        if hit:
            return hit["ref"], "live:" + str(hit["live"].get("by") or "identity")
    serial = serial or (rec or {}).get("serial")
    if serial:
        hit = next((i for i in view["instances"] if str((i.get("identity") or {}).get("serial") or "") == str(serial)), None)
        if hit:
            return hit["ref"], "serial"
    mac_at = {str(r["address"]): r["mac"].lower() for r in rows if r.get("address") and r.get("mac")}
    key = _gpib((rec or {}).get("resource") or resource, mac_at)
    if key:
        for inst in view["instances"]:
            have = {_gpib(x, mac_at) for t in inst.get("terminals") or [] for x in (t.get("terminal"), t.get("point"))}
            have.discard(None)
            if have == {key}:   # one address: several would be boxes merged on the sheet
                return inst["ref"], "gpib"
    return None, "the device is on the bus but no bench instance is it (no serial / MAC / GPIB join)"


# ---- frame elements -> bench terminals -> far ends ----------------------------------
def code(kind, slot, n, cfg):
    pattern = cfg["frame"].get(kind)
    if not pattern:
        return None
    try:
        num = int(n)
    except ValueError:
        num = n
    try:
        return pattern.format(slot=slot, n=num)
    except (ValueError, KeyError, IndexError):
        return pattern.format(slot=slot, n=n)


def _device_fields(inst, library):
    part = (library.get(inst.get("part") or "") if library and isinstance(inst.get("part"), str) else None) or {}
    aliases = inst.get("aliases") or []
    return {
        "model": words(part.get("model")) + words(str(inst.get("name") or "").split("·")[0]),
        "alias": words(inst.get("alias")) + [w for a in aliases for w in words(a)],
        "name": words(inst.get("name")),
        "class": words(part.get("class")) + words(part.get("category")),
        "part": words(part.get("name")),
        "maker": words(part.get("manufacturer")) + words(inst.get("brand")) + words(inst.get("make")),
        "about": words(inst.get("about")),
    }


def propose(doc, ref, term, label, cfg, library=None):
    """{proposal, candidates, words} for the far end of `term` (a terminal of `ref`) from its words."""
    p = cfg["propose"]
    w = {k: float(p[k]) for k in p if k.startswith("w_")}
    min_word, n_out = int(p["min_word"]), int(p["candidates"])
    text = " ".join(str(x or "") for x in (label, re.sub(r"^\S+\s*", "", str(term.get("terminal") or "")), term.get("signal")))
    query = list(dict.fromkeys(x for x in words(text) if x not in p["stop"]))
    # a bare number (a channel) or a domain's own name ("audio") says nothing about WHICH device
    domains = {str(t.get("domain") or "").lower() for i in doc.get("instances") or [] for t in i.get("terminals") or []}
    naming = [q for q in query if not q.isdigit() and q not in domains]
    used = set(_ends(doc))
    side, domain = term.get("side"), term.get("domain")
    out = []
    for inst in doc.get("instances") or []:
        if inst.get("ref") == ref or not inst.get("terminals"):
            continue
        fields = _device_fields(inst, library)
        dev = 0.0
        for q in naming:
            dev += max((w["w_" + f] for f, toks in fields.items() if toks and _hit(q, toks, min_word)), default=0.0)
        if dev < float(p["min_device"]):
            continue
        for t in inst["terminals"]:
            if ("pin", inst["ref"], t.get("pin")) in used:
                continue
            if str(t.get("domain") or "").lower() in p["skip"] and str(domain or "").lower() not in p["skip"]:
                continue
            toks = words(t.get("terminal")) + words(t.get("signal"))
            score = dev + w["w_terminal"] * sum(1 for q in query if _hit(q, toks, min_word))
            if domain and t.get("domain") == domain:
                score += w["w_domain"]
            if {side, t.get("side")} == {"input", "output"}:
                score += w["w_side"]
            out.append({"ref": inst["ref"], "pin": t.get("pin"), "terminal": t.get("terminal"), "alias": _alias(inst),
                        "label": f"{_alias(inst)} · {t.get('terminal')}", "domain": t.get("domain"),
                        "side": t.get("side"), "score": round(score, 2)})
    out.sort(key=lambda c: (-c["score"], c["ref"], c["pin"] or ""))
    top = out[0] if out else None
    clear = bool(top) and (len(out) == 1 or top["score"] - out[1]["score"] >= float(p["min_margin"]))
    return {"proposal": top if clear else None, "candidates": out[:n_out], "words": query}


def parse_el(raw):
    m = EL_RE.match(str(raw or ""))
    if not m:
        return None
    return {"kind": m.group(1), "slot": m.group(2), "n": m.group(3), "label": m.group(4).strip()}


def frame_body(doc, ref, elements, cfg, library=None, free=False):
    inst = next((i for i in doc.get("instances") or [] if i.get("ref") == ref), None)
    if not inst:
        return None
    body = instance_body(doc, ref)
    by_code = {}
    for t in inst.get("terminals") or []:
        head = str(t.get("terminal") or "").split(None, 1)
        if head:
            by_code.setdefault(head[0].upper(), t)
    ends = _ends(doc)
    rows, counts = [], {"connected": 0, "needs_connecting": 0, "not_declared": 0, "proposed": 0}
    for i, el in enumerate(elements):
        if el is None:
            continue
        c = code(el["kind"], el["slot"], el["n"], cfg)
        row = dict(el, index=i, code=c)
        t = by_code.get(str(c).upper()) if c else None
        if not t:
            row["state"] = "not_declared"
            row["why"] = (f"the bench declares no terminal {c} on {ref}" if c
                          else f"config.ini [frame] has no pattern for {el['kind']}")
        else:
            row.update(pin=t.get("pin"), terminal=t.get("terminal"), side=t.get("side"), domain=t.get("domain"))
            conns = ends.get(("pin", ref, t.get("pin")))
            if conns:
                row["state"] = "connected"
                row.update(_far(doc, conns[0], ("pin", ref, t.get("pin"))))
            else:
                row["state"] = "needs_connecting"
                row.update(propose(doc, ref, t, el["label"], cfg, library))
                if row.get("proposal"):
                    counts["proposed"] += 1
        counts[row["state"]] += 1
        rows.append(row)
    out = {k: body[k] for k in ("ref", "name", "alias", "part", "declared", "connected", "unconnected", "summary")}
    out.update(elements=rows, frame=counts)
    if free:
        used = set(ends)
        out["free"] = [{"ref": i.get("ref"), "alias": _alias(i), "pin": t.get("pin"), "terminal": t.get("terminal"),
                        "domain": t.get("domain"), "side": t.get("side")}
                       for i in doc.get("instances") or [] if i.get("ref") != ref
                       for t in i.get("terminals") or [] if ("pin", i.get("ref"), t.get("pin")) not in used]
    return out


# ---- the routes (server.py hands them here) -----------------------------------------
def route(handler, path, qs):
    """Answer /bench/unconnected and /bench/frame; False for any other path."""
    if path not in ("/bench/unconnected", "/bench/frame"):
        return False
    one = lambda k: (qs.get(k) or [""])[0].strip()  # noqa: E731
    ref = one("ref") or None
    wants = [seg for raw in qs.get("path", []) for seg in raw.split("/") if seg] + [v for v in qs.get("device", []) if v]
    doc = _doc(handler.bench)
    if path == "/bench/unconnected" and not ref and not wants:
        handler._send(200, summary_body(doc))
        return True
    found, how = resolve(handler.bench, handler.instances, handler.panels, ref, wants)
    if not found:
        handler._error(404, how)
        return True
    if path == "/bench/unconnected":
        handler._send(200, dict(instance_body(doc, found), joined_by=how))
        return True
    els = [parse_el(e) for e in qs.get("el", [])]
    body = frame_body(doc, found, els, config(), handler.library, one("free") in ("1", "true"))
    handler._send(200, dict(body, joined_by=how))
    return True
