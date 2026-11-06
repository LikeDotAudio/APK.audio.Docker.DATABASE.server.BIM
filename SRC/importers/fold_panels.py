#!/usr/bin/env python3
# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Fold each instrument model's panel, KOMAND set and roles INTO its BIM part (ROAD-3565).

    python3 SRC/importers/fold_panels.py [--instruments <INSTRUMENTS dir>] [--dry-run]

The owner (2026-11-05): "the bim really should be the only data type… a bim should have a
touch panel… and maybe some protocols… all within the bim file". Until now a model's panel
lived in its family repo (INSTRUMENTS/INSTRUMENT.<F>/gui/<F>.json and <F>_N.json — the frames
the node stamps once per device — plus the model's own <Model>/<Model>.gui descriptor), its
command set in <Model>/<Model>.komand, and its roles in the family's thing.json. This moves
each, VERBATIM, into the part the model is:

    part.panel      {template: <F>, frames: {"<F>.json": …, "<F>_N.json": …},
                     descriptor: <Model>.gui, origin: {file: path}, hash}
    part.protocols  {scpi: {set, do, rig, nab, hash}}      (from <Model>.komand)
    part.roles      thing.json's roles

A family template serves every model of the family, so it lands on each of them (a series
template on every model it serves). `hash` is bim.part.panel_hash: a GUI certificate keyed
by the panel stays valid while the frames are unchanged, and folding changes no frame —
the node still stamps the same bytes (generate_panels.py writes them back from BIM).

MATCHING is the SDK pages' (family_sdk_docs.bim_part): the folder name, or the name without
a maker prefix, against each part's model and model_aka; a part of this family first, then
any Test & Measurement part. A model with no part is reported, never invented; a model the
family's thing.json says has no box (no_box) has no part to hold a panel. A part a person
edited is never touched. A re-run changes nothing.
"""
import argparse
import glob
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from bim import part as P  # noqa: E402

LIBRARY = os.environ.get("APK_BIM_LIBRARY") or os.path.join(HERE, "..", "library")
# The family repos sit beside this pod in the tree (PODS/POD.THICK/INSTRUMENTS).
INSTRUMENTS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "POD.THICK", "INSTRUMENTS"))
PROTECTED = ("edited", "device-editor")
VERBS = P.SCPI_VERBS


def norm(text):
    return re.sub(r"[^A-Z0-9]", "", str(text or "").upper())


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        raw = fh.read()
    return json.loads(raw), raw


def library_index(root):
    parts, paths, idx = {}, {}, {}
    for path in glob.glob(os.path.join(root, "*", "*.bim.json")):
        with open(path, encoding="utf-8") as fh:
            p = json.load(fh)
        parts[p["id"]], paths[p["id"]] = p, path
        for rank, key in enumerate([p.get("model")] + list(p.get("model_aka") or [])):
            if key:
                idx.setdefault(norm(key), []).append((min(rank, 1), p["id"]))
    return parts, paths, idx


def match(idx, parts, family, model, maker_text=""):
    keys = [norm(model)] + ([norm(model.split("_", 1)[1])] if "_" in model else [])
    for key in keys:
        cands = [parts[pid] for _r, pid in sorted(idx.get(key) or [])]
        # never "any part with that model number": a 2000 is not a Spectrum 2000
        words = set(re.split(r"[^a-z0-9]+", str(maker_text or "").lower()))
        for ok in (lambda p: str(p.get("class", "")).lower() == family.lower(),
                   lambda p: p.get("category") == "Test & Measurement",
                   # the maker the model's own descriptor names ("HP / Agilent / Keysight")
                   lambda p: bool(words) and str(p.get("maker") or "") in words):
            hit = [p for p in cands if ok(p)]
            if hit:
                return hit[0]["id"]
    return None


def rel(path, base):
    return os.path.relpath(path, os.path.dirname(base)).replace(os.sep, "/")


def family_bundle(fdir, base):
    family = os.path.basename(fdir).split(".", 1)[1]
    frames, origin, nonl = {}, {}, []
    for name in (f"{family}.json", f"{family}_N.json"):
        path = os.path.join(fdir, "gui", name)
        if os.path.isfile(path):
            frames[name], raw = read_json(path)
            origin[name] = rel(path, base)
            if not raw.endswith("\n"):
                nonl.append(name)
    thing = {}
    if os.path.isfile(os.path.join(fdir, "thing.json")):
        thing, _raw = read_json(os.path.join(fdir, "thing.json"))
    return family, frames, origin, nonl, thing


def fold(instruments, library, dry_run=False):
    parts, paths, idx = library_index(library)
    tally, report, written = Counter(), [], {}
    for fdir in sorted(glob.glob(os.path.join(instruments, "INSTRUMENT.*"))):
        if not os.path.isdir(fdir):
            continue
        family, frames, origin, nonl, thing = family_bundle(fdir, instruments)
        no_box = set((thing.get("no_box") or {}).keys())
        roles = [r for r in thing.get("roles") or [] if r in P.ROLES]
        for mdir in sorted(glob.glob(os.path.join(fdir, "*"))):
            model = os.path.basename(mdir)
            gui = os.path.join(mdir, f"{model}.gui")
            komand = os.path.join(mdir, f"{model}.komand")
            if not os.path.isdir(mdir) or not (os.path.isfile(gui) or os.path.isfile(komand)):
                continue
            if model in no_box:
                tally["no box (thing.json no_box)"] += 1
                continue
            maker_text = ""
            if os.path.isfile(gui):
                maker_text = (read_json(gui)[0] or {}).get("manufacturer") or ""
            pid = match(idx, parts, family, model, maker_text)
            if not pid:
                tally["no part"] += 1
                report.append(f"{family}/{model}: no BIM part")
                continue
            part = dict(written.get(pid) or parts[pid])
            # a person's edit is never overwritten: an edited part only gains what it lacks
            keep = {k for k in ("panel", "protocols", "roles") if part.get(k)} \
                if any(s in PROTECTED for s in part.get("sources") or []) else set()
            before = {k: part.get(k) for k in keep}
            if pid in written and norm(model) != norm(written[pid].get("model")):
                # a second folder for the same part (3235A beside 3235): its own descriptor and
                # KOMAND set ride along as a variant, so nothing is lost and each can be written back
                var = {}
                if os.path.isfile(gui):
                    var["descriptor"], _raw = read_json(gui)
                    var["origin"] = rel(gui, instruments)
                if os.path.isfile(komand):
                    k, _raw = read_json(komand)
                    var["scpi"] = {v: k[v] for v in k if v in VERBS}
                    var["scpi_origin"] = rel(komand, instruments)
                if var and part.get("panel"):
                    part["panel"] = dict(part["panel"], variants=dict(part["panel"].get("variants") or {}, **{model: var}))
                    written[pid] = part
                    tally["variant folded"] += 1
                continue
            prior = (written.get(pid) or {}).get("panel")   # an alias folder walked first: it becomes a variant
            if frames or os.path.isfile(gui):
                panel = {"template": family, "frames": frames}
                if prior and prior.get("descriptor") is not None:
                    alias = os.path.basename(os.path.dirname(prior["origin"].get("descriptor", "x/x")))
                    panel["variants"] = dict(prior.get("variants") or {}, **{alias: {"descriptor": prior["descriptor"],
                                                                                    "origin": prior["origin"]["descriptor"]}})
                org, nl = dict(origin), list(nonl)
                if os.path.isfile(gui):
                    panel["descriptor"], raw = read_json(gui)
                    org["descriptor"] = rel(gui, instruments)
                    if not raw.endswith("\n"):
                        nl.append("descriptor")
                if nl:
                    org["no_trailing_newline"] = ",".join(sorted(set(nl)))
                panel["origin"] = org
                panel["hash"] = P.panel_hash(panel)
                part["panel"] = panel
            if os.path.isfile(komand):
                k, raw = read_json(komand)
                scpi = {v: k[v] for v in k if v in VERBS}   # the file's own verb order
                scpi["hash"] = P.scpi_hash(scpi)
                scpi["origin"] = rel(komand, instruments) + ("" if raw.endswith("\n") else "#no_trailing_newline")
                part["protocols"] = dict(part.get("protocols") or {}, scpi=scpi)
            if roles:
                part["roles"] = roles
            part.update(before)
            written[pid] = part
    changed = 0
    for pid, part in written.items():
        new = P.normalise(part)
        errs = P.problems(new)
        if errs:
            raise SystemExit(f"{pid}: {errs}")
        if P.dumps(new) == P.dumps(parts[pid]):
            tally["unchanged"] += 1
            continue
        changed += 1
        tally["folded"] += 1
        if not dry_run:
            tmp = paths[pid] + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(P.dumps(new))
            os.replace(tmp, paths[pid])
    return tally, report, written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--instruments", default=INSTRUMENTS)
    ap.add_argument("--library", default=LIBRARY)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.instruments):
        ap.error(f"no INSTRUMENTS tree at {a.instruments}")
    tally, report, written = fold(a.instruments, a.library, a.dry_run)
    for line in report:
        print("  " + line)
    print(("would fold" if a.dry_run else "folded") + ": " + ", ".join(f"{k} {v}" for k, v in sorted(tally.items()))
          + f" | parts with a panel {sum(1 for p in written.values() if p.get('panel'))},"
          f" with a KOMAND set {sum(1 for p in written.values() if (p.get('protocols') or {}).get('scpi'))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
