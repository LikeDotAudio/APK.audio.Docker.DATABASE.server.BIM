#!/usr/bin/env python3
# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""File the library's "Other" parts in a department, from what each part itself states.

    python3 SRC/importers/reclassify_other.py --dry-run   # count, write nothing
    python3 SRC/importers/reclassify_other.py             # write the parts that move

The same three steps import_all.py runs, in its order, on the parts already in the
library — so a part moves out of "Other" only on its own words or its own ports:

    1. words      import_all.classify() over class, description and name (CLASS_RULES)
    2. ports      a declared part whose ports are mostly one domain goes to that
                  domain's department, labelled "<Department> (by ports)"
    3. maker      import_all.by_maker_fallback(): the maker's clear lead department,
                  labelled "<Department> (by maker)"

A part whose sources include "edited" or "device-editor" is never touched, and a part
none of the three places stays "Other": that is the honest answer.
"""
import argparse
import glob
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
import import_all as A  # noqa: E402
from bim.part import dumps, normalise  # noqa: E402

LIBRARY = os.environ.get("APK_BIM_LIBRARY") or os.path.join(HERE, "..", "library")
PROTECTED = ("edited", "device-editor")
# A port domain names a department only where the department is that domain's.
DOMAIN_DEPT = {"audio": "Audio", "midi": "Audio", "video": "Video", "network": "Network",
               "control": "Control", "power": "Power", "rf": "Audio", "usb": "Computing"}


def by_ports(part, share=0.6):
    """The department most of a declared part's (non-mains) ports belong to, if one clearly leads."""
    doms = Counter()
    for p in part.get("ports") or []:
        if p.get("domain") == "power" and p.get("side") in ("input", "supply"):
            continue   # its own mains says nothing about what it is
        doms[p.get("domain")] += p.get("count", 1)
    if not doms:
        return None
    dom, n = doms.most_common(1)[0]
    return DOMAIN_DEPT.get(dom) if n / sum(doms.values()) >= share else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--library", default=LIBRARY)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    parts, paths = [], {}
    for path in glob.glob(os.path.join(a.library, "*", "*.bim.json")):
        with open(path, encoding="utf-8") as fh:
            p = json.load(fh)
        parts.append(p)
        paths[p["id"]] = path
    before = {p["id"]: (p.get("category"), p.get("class")) for p in parts}
    tally = Counter()
    for p in parts:
        if p.get("category") != "Other" or any(s in PROTECTED for s in p.get("sources") or []):
            continue
        cat, cls = A.classify(p.get("class"), p.get("description"), p.get("name"))
        if cat != "Other":
            p["category"], p["class"] = cat, cls
            tally["by words"] += 1
            continue
        dept = by_ports(p)
        if dept:
            p["category"], p["class"] = dept, f"{dept} (by ports)"
            tally["by ports"] += 1
    counts = Counter()
    A.by_maker_fallback(parts, counts)
    tally["by maker"] += counts["classified by maker"]
    moved = [p for p in parts if (p.get("category"), p.get("class")) != before[p["id"]]]
    if not a.dry_run:
        for p in moved:
            # write-then-rename: the server reloads when a maker folder's mtime moves (store._newest),
            # which an in-place write never does
            tmp = paths[p["id"]] + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(dumps(normalise(p)))
            os.replace(tmp, paths[p["id"]])
    left = sum(p.get("category") == "Other" for p in parts)
    print(f"{'would move' if a.dry_run else 'moved'} {len(moved)}: "
          + ", ".join(f"{k} {v}" for k, v in tally.items()) + f"; Other left {left}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
