#!/usr/bin/env python3
# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Synchronise the library with the Symbols seed corpus — every seed a part, seeded data marked unverified.

    python3 SRC/importers/sync_symbols_seeds.py <Seeds dir> [--dry-run]
    python3 SRC/importers/sync_symbols_seeds.py --relabel-symbols [--dry-run]   # ROAD-3564
    APK_SYMBOLS_SEEDS=<Seeds dir> python3 SRC/importers/sync_symbols_seeds.py
    (or [symbols] seeds = <dir> in SRC/importers/sync_symbols_seeds.ini, git-ignored)

The owner's rule (2026-11-05): "all the library should be synchronized with the seeds".
The seeds are one JSON record per Symbols item, one folder per maker. Their enrichment
(`pr_argo`: blocks of connectors, physical properties, power, resources) is AI-GENERATED,
not the maker's word. So:

  * every seed with a model becomes a part — matched to an existing one by maker + model
    (folded the way import_all folds spellings, aliases included), created when missing;
  * a field is FILLED only where the part has none: ports from the blocks, dimensions /
    weight / rack units / power, links, and the department from the seed's mnemonic
    (symbols_mnemonics.json) or, failing that, from the part's own words;
  * what was filled is listed in part["seeded"] = {"from": "symbols-seed (AI-enriched
    2026-01)", "fields": [...]}, the part gains source "symbols-seed", and a part described
    only by such fields has stage "seeded" — distinct from "declared" (bim/part.py), so the
    Store and the BOM can show it as unverified;
  * a part a person edited (edited / device-editor) or one declared off a maker's page or
    manual (maker-page / manual / os-bim) is never touched; enrich_from_pages.py may later
    replace seeded values with the maker's;
  * a record whose enrichment failed (pr_argo.device.error) gives only its make, model and
    description;
  * nothing leaves a seed except through import_all.symbols_part()'s allowlist (no divId,
    no mnemonic, no prices, no internal hosts), and import_all.audit() fails the run if
    anything of that kind got into a written part;
  * a re-run changes nothing: a part is written only when its bytes would change.
"""
import argparse
import configparser
import copy
import glob
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
import import_all as A  # noqa: E402
from bim import part as P  # noqa: E402

LIBRARY = os.environ.get("APK_BIM_LIBRARY") or os.path.join(HERE, "..", "library")
SOURCE = "symbols-seed"
FROM = "symbols-seed (AI-enriched 2026-01)"
PROTECTED = {"edited", "device-editor", "maker-page", "manual", "os-bim"}
MNEMONICS = os.path.join(HERE, "symbols_mnemonics.json")


def seeds_dir(arg):
    if arg:
        return arg
    if os.environ.get("APK_SYMBOLS_SEEDS"):
        return os.environ["APK_SYMBOLS_SEEDS"]
    ini = configparser.ConfigParser()
    ini.read(os.path.join(HERE, "sync_symbols_seeds.ini"))
    return ini.get("symbols", "seeds", fallback=None)


def fold(model):
    return re.sub(r"[^a-z0-9]", "", str(model or "").lower())


def load_library(root):
    parts, paths, index = {}, {}, {}
    for path in glob.glob(os.path.join(root, "*", "*.bim.json")):
        with open(path, encoding="utf-8") as fh:
            p = json.load(fh)
        parts[p["id"]], paths[p["id"]] = p, path
        for m in [p.get("model")] + list(p.get("model_aka") or []):
            index.setdefault((p.get("maker"), fold(m)), p["id"])
    return parts, paths, index


def makers_from_library(root):
    """import_all's resolver, taught the library's own makers first (as import_all.build does)."""
    makers = A.Makers()
    for f in glob.glob(os.path.join(root, "*", "_maker.json")):
        with open(f, encoding="utf-8") as fh:
            rec = json.load(fh)
        slug = os.path.basename(os.path.dirname(f))
        makers.records.setdefault(slug, {**rec, "id": slug})
        for alias in [rec.get("name")] + list(rec.get("aka") or []):
            makers._learn(alias, slug)
    return makers


def seed_power(argo):
    pw = argo.get("power") or {}
    return P.prune({"voltage_v": P.num((pw.get("voltage") or {}).get("value")),
                    "current_a": P.num((pw.get("current") or {}).get("value")),
                    "watts": P.num((pw.get("power") or {}).get("value"))}) if isinstance(pw, dict) else {}


def from_seed(d, makers, mnemonics):
    """(raw part, why skipped) for one seed record."""
    model = str(d.get("modelNumber") or "").strip()
    if not model:
        return None, "no model"
    argo = d.get("pr_argo") if isinstance(d.get("pr_argo"), dict) else {}
    dev = argo.get("device") if isinstance(argo.get("device"), dict) else {}
    failed = bool(dev.get("error"))
    rec = {k: d[k] for k in ("manufacturer", "modelNumber", "description") if k in d}
    if argo and not failed:
        rec["pr_argo"] = argo   # symbols_part reads only its allowlisted fields
        if isinstance(d.get("SUNK"), dict):
            rec["SUNK"] = d["SUNK"]
    raw = A.symbols_part(rec, makers)
    if A.INTERNAL_MAKER.search(raw.get("manufacturer") or ""):
        return None, "internal maker"
    if A.CHARGE.search(raw["model"]):
        return None, "charge line"
    text = f"{raw['model']} {raw.get('description') or ''}".replace(raw.get("manufacturer") or "\0", "")
    if A.PROJECT_ITEM.search(text):
        return None, "project/quote item"
    raw["description"] = A.scrub(raw.get("description"))
    if argo and not failed and not P.prune(raw.get("power") or {}):
        raw["power"] = seed_power(argo)
    code = str(dev.get("Diversified_mneumonic") or dev.get("Diversified_mnemonic") or "").strip().upper()
    if not failed and code in mnemonics:
        raw["category"], raw["class"] = mnemonics[code]
    if failed:
        for k in ("ports", "physical", "power", "media"):
            raw.pop(k, None)
    raw = P.prune(raw)
    raw["id"] = P.part_id(raw["maker"], raw["model"])
    return raw, None


def fill(part, raw):
    """The fields of `raw` the part does not have, filled; returns the names filled."""
    filled = []
    for key in ("physical", "power"):
        have = dict(part.get(key) or {})
        add = {k: v for k, v in (raw.get(key) or {}).items() if k not in have}
        if add:
            have.update(add)
            part[key] = have
            filled.append(key)
    if raw.get("ports") and not part.get("ports"):
        part["ports"] = raw["ports"]
        filled.append("ports")
    if raw.get("category") and raw["category"] != "Other" and part.get("category") in (None, "", "Other"):
        part["category"], part["class"] = raw["category"], raw.get("class")
        filled += ["category", "class"]
    media, seed_media = dict(part.get("media") or {}), raw.get("media") or {}
    before = json.dumps(media, sort_keys=True)
    if seed_media.get("product_page") and not media.get("product_page"):
        media["product_page"] = seed_media["product_page"]
    for key in ("manuals", "images"):
        have = list(media.get(key) or [])
        urls = {m.get("url") for m in have}
        have += [m for m in seed_media.get(key) or [] if m.get("url") not in urls]
        if have:
            media[key] = have
    if json.dumps(media, sort_keys=True) != before:
        part["media"] = media
        filled.append("media")
    if not part.get("description") and raw.get("description"):
        part["description"] = raw["description"]
    return filled


def sync(seeds, library, dry_run=False):
    with open(MNEMONICS, encoding="utf-8") as fh:
        mnemonics = {k.upper(): tuple(v) for k, v in json.load(fh)["map"].items()}
    parts, paths, index = load_library(library)
    makers = makers_from_library(library)
    tally, written = Counter(), {}
    for f in sorted(glob.glob(os.path.join(seeds, "*", "*.json"))):
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            tally["unreadable"] += 1
            continue
        raw, why = from_seed(d, makers, mnemonics)
        if not raw:
            tally[f"skipped: {why}"] += 1
            continue
        pid = index.get((raw["maker"], fold(raw["model"]))) or raw["id"]
        part = copy.deepcopy(written.get(pid) or parts.get(pid))
        if part and PROTECTED & set(part.get("sources") or []):
            tally["protected (edited or maker-declared)"] += 1
            continue
        created = part is None
        if created:
            part = {k: raw[k] for k in ("id", "maker", "manufacturer", "model", "description") if raw.get(k)}
            part["category"] = "Other"
        filled = fill(part, raw)
        if not filled and not created:
            tally["nothing to fill"] += 1
            continue
        seeded = set((part.get("seeded") or {}).get("fields") or []) | set(filled)
        if seeded:
            part["seeded"] = {"from": FROM, "fields": sorted(seeded)}
        part["sources"] = sorted(set(part.get("sources") or []) | {SOURCE},
                                 key=lambda s: (A.PRECEDENCE.index(s) if s in A.PRECEDENCE else len(A.PRECEDENCE), s))
        part = P.normalise(part)
        old = parts.get(pid)
        if old is not None and P.dumps(old) == P.dumps(part) and pid not in written:
            tally["unchanged"] += 1
            continue
        written[pid] = part
        tally["created" if created else ("filled" if filled else "marked")] += 1
    bad = A.audit(list(written.values()))
    if bad:
        raise SystemExit(f"audit failed: {len(bad)} parts carry what the allowlist keeps out, e.g. {bad[:3]}")
    if not dry_run:
        for pid, part in written.items():
            path = paths.get(pid) or os.path.join(library, part["maker"], P.slug(part["model"]) + ".bim.json")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            maker_file = os.path.join(os.path.dirname(path), "_maker.json")
            if not os.path.exists(maker_file):
                rec = makers.records.get(part["maker"]) or {"id": part["maker"], "name": part["manufacturer"]}
                with open(maker_file, "w", encoding="utf-8") as fh:
                    fh.write(json.dumps({"id": part["maker"], "name": rec.get("name") or part["manufacturer"]}, indent=1) + "\n")
            tmp = path + ".tmp"   # write-then-rename: the server's reload sees it
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(P.dumps(part))
            os.replace(tmp, path)
    stages = Counter(p.get("stage") for p in written.values())
    return tally, stages


CORPUS = {"symbols", "symbols-stub", SOURCE}   # every source that is this AI-enriched corpus
CORPUS_FIELDS = ("physical", "power", "ports", "media")


def relabel(library, dry_run=False):
    """ROAD-3564 (owner, 2026-11-05: relabel). A part import_all.py took from the same corpus
    (source "symbols": pr_argo / SUNK blocks, AI-generated) whose sources are ONLY that corpus
    has its describing fields listed as seeded, so it reads stage "seeded", not "declared".
    A part any person, maker or other list described (any other source) is left as it is."""
    parts, paths, _index = load_library(library)
    tally = Counter()
    for pid, part in parts.items():
        src = set(part.get("sources") or [])
        if "symbols" not in src or not src <= CORPUS:
            continue
        fields = sorted(set((part.get("seeded") or {}).get("fields") or []) | {k for k in CORPUS_FIELDS if part.get(k)})
        if not fields:
            continue   # a stub: nothing the corpus described to mark
        new = dict(part, sources=sorted(src | {SOURCE}, key=lambda s: (A.PRECEDENCE.index(s) if s in A.PRECEDENCE else len(A.PRECEDENCE), s)))
        if fields:
            new["seeded"] = {"from": FROM, "fields": fields}
        new = P.normalise(new)
        if P.dumps(new) == P.dumps(part):
            tally["unchanged"] += 1
            continue
        tally[f"{part.get('stage')} -> {new.get('stage')}"] += 1
        if not dry_run:
            tmp = paths[pid] + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(P.dumps(new))
            os.replace(tmp, paths[pid])
    return tally


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("seeds", nargs="?", help="the Seeds folder (one folder per maker of JSON records)")
    ap.add_argument("--library", default=LIBRARY)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--relabel-symbols", action="store_true",
                    help="mark parts described only by the symbols corpus as seeded (ROAD-3564); no seeds needed")
    a = ap.parse_args(argv)
    if a.relabel_symbols:
        tally = relabel(a.library, a.dry_run)
        print(("would relabel" if a.dry_run else "relabelled") + ": " + ", ".join(f"{k} {v}" for k, v in sorted(tally.items())))
        return 0
    seeds = seeds_dir(a.seeds)
    if not seeds or not os.path.isdir(seeds):
        ap.error("name the Seeds folder: an argument, APK_SYMBOLS_SEEDS, or sync_symbols_seeds.ini [symbols] seeds")
    tally, stages = sync(seeds, a.library, a.dry_run)
    print(("would write" if a.dry_run else "wrote") + ": " + ", ".join(f"{k} {v}" for k, v in sorted(tally.items()))
          + " | written parts by stage: " + ", ".join(f"{k} {v}" for k, v in sorted(stages.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
