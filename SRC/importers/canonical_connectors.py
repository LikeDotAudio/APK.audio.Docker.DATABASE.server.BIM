#!/usr/bin/env python3
# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Every port's connector as its canonical contracts/ifc/connectors.json id (ROAD-3580 step 1,
bim-core-5 + cabling-1).

    python3 SRC/importers/canonical_connectors.py --dry-run   # count, write nothing
    python3 SRC/importers/canonical_connectors.py             # rewrite the parts that change
    python3 SRC/importers/canonical_connectors.py --json      # the report as JSON

A port's `connector` becomes the id (' / ' between a combo's ids) the vendored vocabulary resolves
its spelling to (bim/data/ifc_vocab.resolve_connectors), and the spelling it had is kept in
`connector_as_declared` when it differs, so nothing the source said is lost: the .ifc twin carries
it as APK_Terminal.ConnectorAsDeclared beside Pset_DistributionPortTypeCable's words. A spelling the
vocabulary cannot resolve is left exactly as it is and listed (part.warnings() reports it too); the
fix for one that clearly names a connector is an alias in contracts/ifc/connectors.json, never a
guess here. Idempotent: a second run changes nothing, and an earlier connector_as_declared is kept.

The part JSON is the store, so this only rewrites .bim.json files; run tools/ifc/write_twins.py
afterwards to rebuild their twins (write_twins.py --check says when one is stale). Standard library.
"""
import argparse
import glob
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from bim import part as P  # noqa: E402
from bim.data import ifc_vocab as V  # noqa: E402

LIBRARY = os.environ.get("APK_BIM_LIBRARY") or os.path.join(HERE, "..", "library")


def canonical(text):
    """The canonical id text for a connector spelling, or None when the vocabulary cannot resolve it
    (or when the ids would not resolve back to the same entries)."""
    if not isinstance(text, str) or not text.strip():
        return None
    hits = V.resolve_connectors(text)
    if not hits:
        return None
    ids = list(dict.fromkeys(h["id"] for h in hits))
    out = " / ".join(ids)
    if list(dict.fromkeys(h["id"] for h in V.resolve_connectors(out))) != ids:
        return None
    return out


def canonicalise(part):
    """(part, [(row index, before, after)], [(row index, unresolved spelling)]). The part is a copy."""
    part = dict(part)
    changed, unresolved = [], []
    ports = []
    for i, row in enumerate(part.get("ports") or []):
        row = dict(row)
        text = row.get("connector")
        if isinstance(text, str) and text.strip():
            new = canonical(text)
            if new is None:
                unresolved.append((i, text))
            elif new != text:
                row["connector"] = new
                if not row.get("connector_as_declared"):
                    row["connector_as_declared"] = text
                changed.append((i, text, new))
        ports.append(row)
    if "ports" in part:
        part["ports"] = ports
    return part, changed, unresolved


def run(library=LIBRARY, write=True):
    """{'parts', 'changed_parts', 'changed_rows', 'rewrites': Counter, 'unresolved': {part id: [...]}}"""
    report = {"parts": 0, "changed_parts": 0, "changed_rows": 0, "rewrites": Counter(), "unresolved": {}}
    for fn in sorted(glob.glob(os.path.join(library, "*", "*.bim.json"))):
        with open(fn, encoding="utf-8") as fh:
            text = fh.read()
        part = json.loads(text)
        report["parts"] += 1
        new, changed, unresolved = canonicalise(part)
        if unresolved:
            report["unresolved"][part.get("id") or fn] = [s for _, s in unresolved]
        if not changed:
            continue
        report["changed_parts"] += 1
        report["changed_rows"] += len(changed)
        for _, before, after in changed:
            report["rewrites"][(before, after)] += 1
        if write:
            # only the ports changed: written in the store's own form, the rest untouched
            out = P.dumps(new)
            if out != text:
                tmp = fn + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    fh.write(out)
                os.replace(tmp, fn)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--library", default=LIBRARY)
    ap.add_argument("--dry-run", action="store_true", help="count, write nothing")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    r = run(a.library, write=not a.dry_run)
    if a.json:
        print(json.dumps({**r, "rewrites": [[b, n, c] for (b, n), c in r["rewrites"].most_common()]},
                         indent=1, ensure_ascii=False))
        return 0
    print("%s: %d parts, %d rewritten (%d port rows, %d spellings); %d parts keep a spelling the "
          "vocabulary does not know" % ("dry run" if a.dry_run else "wrote", r["parts"], r["changed_parts"],
                                         r["changed_rows"], len(r["rewrites"]), len(r["unresolved"])))
    for pid, spellings in sorted(r["unresolved"].items()):
        for s in spellings:
            print("  unresolved  %s: %r" % (pid, s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
