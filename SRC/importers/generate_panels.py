#!/usr/bin/env python3
# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Write every instrument .gui / .komand / family panel template FROM the BIM library (ROAD-3565).

    python3 SRC/importers/generate_panels.py [--instruments <INSTRUMENTS dir>]   # write
    python3 SRC/importers/generate_panels.py --check                             # change nothing; exit 1 if stale

The BIM part is the top level (owner, 2026-11-05): a model's panel, KOMAND set and roles live
in its .bim.json (fold_panels.py moved them there). The files the node's binder and the SDK
generators read in the family repos — INSTRUMENT.<F>/gui/<F>.json and <F>_N.json, each
model's <Model>.gui and <Model>.komand — are GENERATED OUTPUT of the parts from now on, the
node's build-time local copy, so a box still presents with BIM down. Never edit them: edit
the part (the Device editor or the Store), then run this.

A family template is held by every part of the family, verbatim; the copies must agree. If
two parts disagree on a family's frames, nothing is written for that family and --check
names the parts — one of them was edited, and a person decides which is right.

Each file is written as the family repos have always written JSON (2-space indent, UTF-8,
a trailing newline unless the part's origin says the file had none).
"""
import argparse
import glob
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
from bim import part as P  # noqa: E402
from fold_panels import INSTRUMENTS, LIBRARY  # noqa: E402


def text(obj, newline=True):
    return json.dumps(obj, indent=2, ensure_ascii=False) + ("\n" if newline else "")


def fold(model):
    return "".join(ch for ch in str(model or "").lower() if ch.isalnum())


MANIFESTS = {}   # rel path -> parsed manifest, filled by main() from the tree


def manifests(parts):
    """Each manifest family entry's `bim` key — the part a presented panel names in its device
    section (owner ruling 2026-11-05): {"part": "protocol/<f>"} for a plugin family, and
    {"models": {folded model: part id}} for the models whose parts hold or speak it. Only that
    key is BIM's; the rest of the manifest stays authored."""
    by_template, by_protocol = {}, {}
    for p in parts:
        panel = p.get("panel") or {}
        if panel.get("template") and not p["id"].startswith("protocol/"):
            models = by_template.setdefault(panel["template"], {})
            for m in [p.get("model")] + list(p.get("model_aka") or []) + list((panel.get("variants") or {}).keys()):
                models.setdefault(fold(m), p["id"])
        for sp in (p.get("protocols") or {}).get("speaks") or []:
            models = by_protocol.setdefault(sp["part"], {})
            for m in [p.get("model")] + list(p.get("model_aka") or []):
                models.setdefault(fold(m), p["id"])
    protocol_parts = {p["id"]: p for p in parts if p["id"].startswith("protocol/")}
    out = {}
    for rel, doc in MANIFESTS.items():
        new = json.loads(json.dumps(doc))
        for family, entry in new.items():
            if family.startswith("_") or not isinstance(entry, dict):
                continue
            bim = {}
            pid = "protocol/" + "".join(ch if ch.isalnum() else "-" for ch in family.lower()).strip("-")
            if rel.startswith("PLUGINS/") and pid in protocol_parts:
                bim["part"] = pid
                models = by_protocol.get(pid) or {}
            else:
                models = by_template.get(family) or {}
            if models:
                bim["models"] = dict(sorted(models.items()))
            if bim:
                entry["bim"] = bim
            else:
                entry.pop("bim", None)
        out[rel] = text(new)
    return out


THINGS = {}   # rel path -> parsed thing.json, filled by main()


def things(parts):
    """Each family's thing.json `roles`, from the parts that hold its panel (fold_panels put
    them there). The parts of one family must agree; the rest of thing.json stays authored."""
    by_family, out, conflicts = {}, {}, []
    for p in parts:
        fam = (p.get("panel") or {}).get("template")
        if fam and p.get("roles") is not None and not p["id"].startswith("protocol/"):
            by_family.setdefault(fam, {})[p["id"]] = tuple(p["roles"])
    for rel, doc in THINGS.items():
        fam = rel.split("/")[1].split(".", 1)[1]
        seen = by_family.get(fam) or {}
        if len(set(seen.values())) > 1:
            conflicts.append(f"{rel}: the {fam} parts disagree on its roles ({', '.join(sorted(seen))})")
            continue
        if seen:
            new = dict(doc, roles=list(next(iter(seen.values()))))
            out[rel] = text(new)
    return out, conflicts


def wanted(library):
    """{relative path: text} for every file the parts hold, and [conflicts]."""
    parts = []
    for path in sorted(glob.glob(os.path.join(library, "*", "*.bim.json"))):
        with open(path, encoding="utf-8") as fh:
            p = json.load(fh)
        if p.get("panel") or (p.get("protocols") or {}).get("scpi") or (p.get("protocols") or {}).get("speaks"):
            parts.append(p)
    out, frames_of, conflicts = {}, defaultdict(dict), []
    for p in parts:
        panel = p.get("panel") or {}
        origin = panel.get("origin") or {}
        bare = set(filter(None, str(origin.get("no_trailing_newline") or "").split(",")))
        for name, frames in (panel.get("frames") or {}).items():
            rel = origin.get(name)
            if not rel:
                continue
            frames_of[rel][p["id"]] = P.canonical_hash(frames)
            out.setdefault(rel, text(frames, name not in bare))
        if panel.get("descriptor") is not None and origin.get("descriptor"):
            out[origin["descriptor"]] = text(panel["descriptor"], "descriptor" not in bare)
        for model, var in (panel.get("variants") or {}).items():
            if var.get("descriptor") is not None and var.get("origin"):
                out[var["origin"]] = text(var["descriptor"])
            if var.get("scpi") and var.get("scpi_origin"):
                family = (panel.get("template") or "")
                out[var["scpi_origin"]] = text({"model": model, "family": family, **var["scpi"]})
        scpi = (p.get("protocols") or {}).get("scpi")
        if scpi and scpi.get("origin"):
            rel, _, flag = scpi["origin"].partition("#")
            model = os.path.basename(os.path.dirname(rel))
            family = os.path.basename(os.path.dirname(os.path.dirname(rel))).split(".", 1)[-1]
            body = {"model": model, "family": family, **{v: t for v, t in scpi.items() if v in P.SCPI_VERBS}}
            out[rel] = text(body, flag != "no_trailing_newline")
    out.update(manifests(parts))
    roles_out, role_conflicts = things(parts)
    out.update(roles_out)
    conflicts += role_conflicts
    for rel, by_part in frames_of.items():
        if len(set(by_part.values())) > 1:
            conflicts.append(f"{rel}: the parts disagree on its frames ({', '.join(sorted(by_part))})")
            out.pop(rel, None)
    return out, conflicts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--instruments", default=INSTRUMENTS)
    ap.add_argument("--library", default=LIBRARY)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    base = os.path.dirname(os.path.abspath(a.instruments))   # origins read "INSTRUMENTS/…" and "PLUGINS/…"
    plugins = os.path.join(base, "PLUGINS")
    for path in [os.path.join(a.instruments, "manifest.json")] + sorted(
            glob.glob(os.path.join(plugins, "PLUGIN.*", "SRC", "**", "gui", "manifest.json"), recursive=True)):
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                MANIFESTS[os.path.relpath(path, base).replace(os.sep, "/")] = json.load(fh)
    for path in sorted(glob.glob(os.path.join(a.instruments, "INSTRUMENT.*", "thing.json"))):
        with open(path, encoding="utf-8") as fh:
            THINGS[os.path.relpath(path, base).replace(os.sep, "/")] = json.load(fh)
    out, conflicts = wanted(a.library)
    stale, written = [], 0
    for rel, body in sorted(out.items()):
        path = os.path.join(base, rel)
        have = open(path, encoding="utf-8").read() if os.path.isfile(path) else None
        if have == body:
            continue
        stale.append(rel)
        if not a.check:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
            written += 1
    # every .gui / .komand / family template in the tree must be one of the parts' files
    present = {os.path.relpath(f, base).replace(os.sep, "/") for pat in
               ("INSTRUMENT.*/*/*.gui", "INSTRUMENT.*/*/*.komand", "INSTRUMENT.*/gui/*.json")
               for f in glob.glob(os.path.join(a.instruments, pat))}
    # each plugin family's template, gui/<family>/<family>.json
    for manifest in glob.glob(os.path.join(plugins, "PLUGIN.*", "SRC", "**", "gui", "manifest.json"), recursive=True):
        with open(manifest, encoding="utf-8") as fh:
            for family in json.load(fh):
                f = os.path.join(os.path.dirname(manifest), family, f"{family}.json")
                if not family.startswith("_") and os.path.isfile(f):
                    present.add(os.path.relpath(f, base).replace(os.sep, "/"))
    def is_panel_file(r):
        if r.startswith("PLUGINS/"):
            return True
        family = r.split("/")[1].split(".", 1)[1]
        return r.endswith((".gui", ".komand")) or r.endswith((f"/gui/{family}.json", f"/gui/{family}_N.json"))
    no_box = set()   # a model its family says has no box (thing.json no_box) has no part: its files stay authored
    for thing in glob.glob(os.path.join(a.instruments, "INSTRUMENT.*", "thing.json")):
        fam = os.path.basename(os.path.dirname(thing))
        with open(thing, encoding="utf-8") as fh:
            no_box |= {f"INSTRUMENTS/{fam}/{m}/" for m in (json.load(fh).get("no_box") or {})}
    unowned = sorted(r for r in present - set(out) if is_panel_file(r) and not any(r.startswith(n) for n in no_box))
    for c in conflicts:
        print(f"conflict: {c}")
    for r in unowned:
        print(f"not from BIM: {r}")
    if a.check:
        for r in stale:
            print(f"stale: {r}")
        ok = not (stale or conflicts or unowned)
        print(f"{'ok' if ok else 'FAIL'}   panels from BIM: {len(out)} files, {len(stale)} stale, "
              f"{len(conflicts)} conflicts, {len(unowned)} not from BIM")
        return 0 if ok else 1
    print(f"wrote {written} of {len(out)} files from BIM; {len(conflicts)} conflicts, {len(unowned)} not from BIM")
    return 0


if __name__ == "__main__":
    sys.exit(main())
