#!/usr/bin/env python3
# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Seed BIM's bench (`apk.bim.bench/1`) ONCE from the Simulation's frozen Bench.json.

    python3 SRC/importers/import_bench.py --bench PODS/POD.THIN/OS/Simulation/Bench.json
    python3 SRC/importers/import_bench.py --bench … --dry-run    # count, write nothing
    python3 SRC/importers/import_bench.py --fold-family PODS/POD.THIN/OS/Simulation/Families/*.json
                                                  # once: links only a family sheet drew
    python3 SRC/importers/import_bench.py --one-cable    # the seed in place: one fabric port per link

Bench.json (Devices, Pins, Links) was the last place the bench's devices and
cables were written down outside BIM; its builder was retired in 2240c51e5 and
nothing regenerates it. This reads it once and writes:

  SRC/bench/seed.bench.json      every device as an instance tied to a part, every
                                 pin as a terminal (bay + capture-point topic), every
                                 link as a connection
  SRC/library/<maker>/<model>    a stub part for each device TYPE the library had none for

WHICH PART A DEVICE IS. An identified device (a lab instrument, a printer)
resolves to its model's part by maker and model, the way instances.py does.
Everything else is a TYPE, read off the capture point's protocol: under its
brand where the bench knows one (Google's Cast speakers, Apple's TV), else
under `unidentified` — one part per protocol type (NMOS node, DNS-SD host, AVB
endpoint …). Stub parts carry `sources: ["bench"]` and, as ports, only the
terminals EVERY instance of the type showed whose names are not addresses;
each instance keeps the rest as its own terminals.

ONE CABLE PER TERMINAL (ROAD-3598 answer 10). The sheet drew the assumed
fabric as one shared terminal each (the switch's `fabric`, the access point's
`cell`) that every endpoint's link ended. Every write here splits them
(bench.split_shared_terminals): one port per attached link, `fabric 1..N`, the
first keeping its pin and GlobalId — so IfcPort.ConnectedTo / ConnectedFrom
(SET [0:1]) hold for the fabric too.

Rules, not lists: the type comes from the protocol prefix of each pin's
capture point, the brand from the sheet's own `brand` column.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from bim import part as P  # noqa: E402
from bim.bench import SCHEMA, split_shared_terminals  # noqa: E402
from bim.instances import Instances  # noqa: E402
from bim.store import Library  # noqa: E402

UNIDENTIFIED = "unidentified"
ADDRESS = re.compile(r"\d{1,3}(\.\d{1,3}){3}|([0-9a-f]{2}[:-]){5}[0-9a-f]{2}|^en[a-z0-9]+$|^wl[a-z0-9]+$", re.I)
SERIALISH = re.compile(r"^[A-Z0-9]{6,}$")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)

# The protocol prefix of a capture point → what that type is called and where it files.
# A wire constant of the capture-point corpus, not a device list.
TYPES = {
    "avb": ("AVB endpoint", "Audio"),
    "midi": ("MIDI port", "Audio"),
    "sap": ("SAP stream source", "Audio"),
    "ravenna": ("RAVENNA stream source", "Audio"),
    "dnssd": ("DNS-SD host", "Network"),
    "NMOS": ("NMOS node", "Network"),
    "cast_Speaker": ("Cast speaker", "Audio"),
    "cast_Speaker_Group": ("Cast speaker group", "Audio"),
    "cast_Video_Cast": ("Cast video device", "Video"),
    "appletv": ("Apple TV", "Video"),
    "printers": ("Network printer", "Computing"),
    "Serial_Port": ("Serial port", "Control"),
    "Unknown_Instrument": ("VISA instrument", "Test & Measurement"),
}
# The order a device with pins in two protocols takes its type from: the more specific wins.
PRECEDENCE = ["appletv", "printers", "cast_Speaker_Group", "cast_Speaker", "cast_Video_Cast",
              "Unknown_Instrument", "Serial_Port", "NMOS", "avb", "ravenna", "sap", "midi", "dnssd"]


def rows(doc, name):
    for node in doc.values():
        block = (node.get("blocks") or {}).get(name)
        if block:
            return block.get("data") or []
    return []


def protocols(pins):
    return {str(p.get("point") or "").split("/", 1)[0] for p in pins if p.get("point")}


def identity(dev, pins):
    """Who the device IS, from what the sheet recorded — serial, MAC or NMOS id, never an IP."""
    out = {}
    if " · " in dev["name"]:
        out["serial"] = dev["name"].split(" · ", 1)[1].strip()
    elif dev.get("family") == "Lab Instruments":   # an instrument's capture point carries its serial
        for p in pins:
            seg = str(p.get("point") or "").split("/")
            if len(seg) > 2 and SERIALISH.match(seg[1]) and not seg[1].isdigit():
                out["serial"] = seg[1]
                break
    mac = re.sub(r"[^0-9A-Fa-f]", "", dev["name"])
    if not out and len(mac) in (12, 16) and re.fullmatch(r"([0-9A-Fa-f]{2}[:-]){5,7}[0-9A-Fa-f]{2}", dev["name"]):
        out["mac"] = dev["name"].lower()
    if not out:
        for p in pins:
            m = UUID.search(str(p.get("point") or ""))
            if m:
                out["uuid"] = m.group(0).lower()
                break
    return out


class Resolver:
    def __init__(self, library):
        self.library = library
        self.instances = Instances(library, "/nonexistent-state")   # only its resolve()

    def model_part(self, make, model):
        """An identified device's part: by maker and model, else by model alone when one part has it."""
        if make:
            pid = self.instances.resolve(make, model, create=False)
            if pid:
                return pid
        folded = re.sub(r"[^a-z0-9]", "", model.lower())
        hits = [pid for pid, p in self.library.parts.items()
                if folded and folded in {re.sub(r"[^a-z0-9]", "", str(m).lower()) for m in [p.get("model")] + list(p.get("model_aka") or [])}]
        return hits[0] if len(hits) == 1 else None

    def maker_slug(self, brand):
        key = re.sub(r"[^a-z0-9]", "", str(brand or "").lower())
        hit = self.instances._maker_index().get(key)
        if hit:
            return hit
        # "Brother" is "Brother Intl": a maker whose name starts with the brand, when only one does
        starts = [slug for slug, rec in self.library.makers.items()
                  if re.sub(r"[^a-z0-9]", "", str(rec.get("name") or "").split(" ")[0].lower()) == key]
        return starts[0] if len(starts) == 1 else P.slug(brand)


def classify(dev, pins, resolver):
    """→ (part id, stub spec or None). A stub spec is what to create when the library lacks it."""
    protos = protocols(pins)
    brand = dev.get("brand") or ""
    if dev.get("kind") == "assumed":
        model = re.sub(r"^[^\w]+", "", dev["name"]).strip()
        return P.part_id(UNIDENTIFIED, model), {"maker": UNIDENTIFIED, "model": model, "category": "Network",
                                                 "class": "assumed fabric"}
    if dev.get("family") == "Lab Instruments" or "printers" in protos:
        model = dev["name"].split(" · ", 1)[0].strip()
        if brand and model.lower().startswith(brand.lower()):
            model = model[len(brand):].strip()
        pid = resolver.model_part(dev.get("make") or brand, model) if model and model != "Unknown" and not model.startswith("tty") else None
        if pid:
            return pid, None
    kind = next((t for t in PRECEDENCE if t in protos), None)
    if dev.get("family") == "Lab Instruments" and kind is None:
        kind = "Unknown_Instrument"
    if kind is None:
        kind = sorted(protos)[0] if protos else "dnssd"
    name, category = TYPES.get(kind, (kind.replace("_", " "), "Other"))
    if "printers" in protos and dev["name"]:
        # a printer that names its model is that model — a stub under its maker
        model = dev["name"][len(brand):].strip() if brand and dev["name"].lower().startswith(brand.lower()) else dev["name"]
        maker = resolver.maker_slug(brand) if brand else UNIDENTIFIED
        return P.part_id(maker, model), {"maker": maker, "model": model, "category": category, "class": "printer",
                                         "manufacturer": brand or None}
    maker = resolver.maker_slug(brand) if brand else UNIDENTIFIED
    return P.part_id(maker, name), {"maker": maker, "model": name, "category": category, "class": kind,
                                    "manufacturer": brand or None}


def terminal(pin):
    out = {
        "pin": pin["pin"], "id": pin["pin"].split(":", 1)[1], "side": pin["side"], "index": pin["index"],
        "terminal": pin["terminal"], "domain": pin["domain"], "signal": pin.get("signal") or None,
        "bay": pin.get("connector") or None, "node": pin["node"], "point": pin.get("point") or None,
        "topic": pin.get("topic") or None, "status": pin.get("status") or None, "link": pin.get("link") or None,
        "sheet": {"dx": pin["dx"], "dy": pin["dy"]},
    }
    return {k: v for k, v in out.items() if v is not None}


def shared_ports(instances_pins):
    """The terminals every instance of a type showed, minus address-named ones — the type's ports."""
    sets = [{(p["side"], p["terminal"], p["domain"]) for p in pins} for pins in instances_pins]
    common = set.intersection(*sets) if sets else set()
    first = instances_pins[0] if instances_pins else []
    seen, ports = set(), []
    for p in first:   # keep the sheet's order
        key = (p["side"], p["terminal"], p["domain"])
        if key in common and key not in seen and not ADDRESS.search(p["terminal"]):
            seen.add(key)
            port = {"group": p["terminal"], "side": p["side"],
                    "domain": p["domain"] if p["domain"] in P.DOMAINS else "signal", "signal": p.get("signal") or None}
            ports.append({k: v for k, v in port.items() if v})
    return ports


def build(bench_doc, library):
    resolver = Resolver(library)
    devices = rows(bench_doc, "Devices")
    pins_by_ref = defaultdict(list)
    for p in rows(bench_doc, "Pins"):
        pins_by_ref[p["ref"]].append(p)
    instances, stubs, members = [], {}, defaultdict(list)
    for dev in devices:
        pins = pins_by_ref[dev["ref"]]
        pid, stub = classify(dev, pins, resolver)
        if stub and not library.get(pid):
            stubs[pid] = stub
            members[pid].append(pins)
        inst = {
            "ref": dev["ref"], "name": dev["name"], "part": pid, "group": dev.get("family") or None,
            "kind": dev.get("kind") or "device", "identity": identity(dev, pins) or None,
            "make": dev.get("make") or None, "brand": dev.get("brand") or None, "icon": dev.get("icon") or None,
            "about": dev.get("about") or None,
            "sheet": {k: dev[k] for k in ("x", "y", "w", "h")},
            "terminals": [terminal(p) for p in pins],
        }
        instances.append({k: v for k, v in inst.items() if v is not None})
    parts = []
    for pid, stub in stubs.items():
        maker = stub["maker"]
        known = library.maker(maker) or {}
        parts.append({
            "id": pid, "maker": maker,
            "manufacturer": known.get("name") or stub.get("manufacturer") or ("Unidentified" if maker == UNIDENTIFIED else maker),
            "model": stub["model"], "category": stub["category"], "class": stub["class"],
            "ports": shared_ports(members[pid]), "sources": ["bench"],
            "note": "a device type the bench showed and no catalogue names — a stub; each instance on the bench keeps the terminals it showed",
        })
    connections = []
    for link in rows(bench_doc, "Links"):
        end = lambda side: {"ref": link[f"{side}_ref"], "pin": link[f"{side}_pin"],
                            "terminal": next((p["terminal"] for p in pins_by_ref[link[f"{side}_ref"]] if p["pin"] == link[f"{side}_pin"]), None)}
        connections.append({"id": link["link"], "kind": link["kind"], "medium": link["medium"], "domain": link["domain"],
                            "why": link.get("why") or "", "a": end("a"), "b": end("b")})
    doc = {"schema": SCHEMA, "name": "Bench",
           "seeded_from": "PODS/POD.THIN/OS/Simulation/Bench.json (Devices, Pins, Links)",
           "units": "mm", "instances": instances, "connections": connections}
    split_shared_terminals(doc)
    return doc, parts


def port_names(part):
    """Every single port a part declares, by the name a sheet gives it: a group of one is its
    group; a group of N is `<group> <label>` or `<group> <1..N>`. → [(side, name, port)]."""
    out = []
    for port in part.get("ports") or []:
        n = max(1, int(port.get("count") or 1))
        labels = port.get("labels") or []
        for i in range(n):
            name = port["group"] if n == 1 else f"{port['group']} {labels[i] if i < len(labels) else i + 1}"
            out.append((port.get("side"), name, port))
    return out


def land(family_doc, seed, library):
    """Where each pin of a family sheet (OS/Simulation/Families/*.json) lands on the BIM bench.

    → ({family ref: bench ref}, {family pin: {"ref", "terminal"} | {"ref", "port"}}). A pin is
    the instance's own terminal when one of the same side and name is left (in order — a
    device may show two terminals of one name), else its part's declared port of that name."""
    by_name = defaultdict(list)
    for inst in seed["instances"]:
        by_name[inst["name"]].append(inst)
    refs = {}
    for dev in rows(family_doc, "Devices"):
        hits = by_name.get(dev["name"]) or []
        if len(hits) != 1:
            raise ValueError(f"{dev['ref']} {dev['name']!r}: {len(hits)} bench instances of that name")
        refs[dev["ref"]] = hits[0]
    left = {ref: list(inst.get("terminals", [])) for ref, inst in refs.items()}
    pins = {}
    for pin in rows(family_doc, "Pins"):
        inst = refs[pin["ref"]]
        mine = left[pin["ref"]]
        t = next((t for t in mine if t["side"] == pin["side"] and t["terminal"] == pin["terminal"]), None)
        if t:
            mine.remove(t)
            pins[pin["pin"]] = {"ref": inst["ref"], "terminal": t["id"]}
            continue
        part = library.get(inst["part"]) or {}
        if pin["terminal"] not in {name for side, name, _ in port_names(part) if side == pin["side"]}:
            raise ValueError(f"{pin['pin']} {pin['terminal']!r}: neither a terminal of {inst['ref']} nor a port of {inst['part']}")
        pins[pin["pin"]] = {"ref": inst["ref"], "port": pin["terminal"]}
    return {r: i["ref"] for r, i in refs.items()}, pins


def fold_family_links(seed, families, library):
    """The assumed links a family sheet drew that the bench sheet did not — the declared LAN
    socket of an instrument on the switch — become bench connections. An end on a declared
    port is {ref, port}: the part's port, since the instance never showed it."""
    have = {frozenset((json.dumps(c["a"], sort_keys=True), json.dumps(c["b"], sort_keys=True))) for c in seed["connections"]}
    added = []
    for path in families:
        doc = json.loads(Path(path).read_text("utf-8"))
        _, pins = land(doc, seed, library)
        stem = Path(path).stem
        for link in rows(doc, "Links"):
            a, b = pins[link["a_pin"]], pins[link["b_pin"]]
            ends = []
            for e in (a, b):
                inst = next(i for i in seed["instances"] if i["ref"] == e["ref"])
                if "terminal" in e:
                    t = next(t for t in inst["terminals"] if t["id"] == e["terminal"])
                    ends.append({"ref": e["ref"], "pin": t["pin"], "terminal": t["terminal"]})
                else:
                    ends.append({"ref": e["ref"], "port": e["port"]})
            key = frozenset(json.dumps(x, sort_keys=True) for x in ends)
            if key in have:
                continue
            have.add(key)
            added.append({"id": f"{stem}:{link['link']}", "kind": link["kind"], "medium": link["medium"],
                          "domain": link["domain"], "why": link.get("why") or "", "a": ends[0], "b": ends[1]})
    seed["connections"].extend(added)
    split_shared_terminals(seed)
    return added


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fold-family", nargs="+", metavar="FAMILY.json",
                    help="once: add to the seed the assumed links these family sheets drew and the bench sheet did not")
    ap.add_argument("--one-cable", action="store_true",
                    help="the seed in place: split the assumed fabric's shared terminals, one port per link")
    ap.add_argument("--bench")
    ap.add_argument("--library", default=str(HERE.parent / "library"))
    ap.add_argument("--out", default=str(HERE.parent / "bench" / "seed.bench.json"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    library = Library(args.library)
    if args.one_cable:
        out = Path(args.out)
        seed = json.loads(out.read_text("utf-8"))
        changed = split_shared_terminals(seed)
        for ref, old, pins in changed:
            print(f"  {ref} {old} -> {len(pins)} terminals ({pins[0]} .. {pins[-1]})")
        print(f"{len(changed)} shared terminal(s) split")
        if changed and not args.dry_run:
            out.write_text(json.dumps(seed, indent=1, ensure_ascii=False) + "\n", "utf-8")
        return 0
    if args.fold_family:
        out = Path(args.out)
        seed = json.loads(out.read_text("utf-8"))
        added = fold_family_links(seed, args.fold_family, library)
        print(f"{len(added)} connections added from {len(args.fold_family)} family sheet(s)")
        for c in added:
            print(f"  + {c['id']}  {c['a']} — {c['b']}")
        if not args.dry_run:
            out.write_text(json.dumps(seed, indent=1, ensure_ascii=False) + "\n", "utf-8")
        return 0
    if not args.bench:
        ap.error("--bench is required unless --fold-family or --one-cable")
    doc, parts = build(json.loads(Path(args.bench).read_text("utf-8")), library)
    unresolved = [i["ref"] for i in doc["instances"] if not (library.get(i["part"]) or any(p["id"] == i["part"] for p in parts))]
    print(f"{len(doc['instances'])} instances, {sum(len(i['terminals']) for i in doc['instances'])} terminals, "
          f"{len(doc['connections'])} connections, {len(parts)} new stub parts, unresolved {unresolved or 0}")
    for p in parts:
        print(f"  + {p['id']}  ({len(p['ports'])} ports)")
    if args.dry_run:
        return 0
    for p in parts:
        library.save(p)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
