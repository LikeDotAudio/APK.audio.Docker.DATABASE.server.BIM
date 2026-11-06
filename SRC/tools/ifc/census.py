# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell (+ pytest for --express, ifctester for --ids). Never imported by the server.
"""The IFC census (ROAD-3579 / bim-core-1): export EVERY library part with bim/ifc.py and count.

  python census.py                      schema validation of every part (minutes)
  python census.py --express            + EXPRESS where-rules (slow: ~1 s a part; a nightly job)
  python census.py --psets --ids        + the Pset template check and the IDS apk-av.ids
  python census.py --limit 200 --jobs 8 --library /path/to/SRC/library

A census, not a gate: it prints counts (parts, built, failed to build, files with statements, the
commonest messages, by category) and exits 0; --strict exits 1 when anything failed.
"""
import argparse
import json
import os
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(HERE))

OPTS = {}


def _init(opts):
    OPTS.update(opts)


def one(path):
    from bim import ifc
    import oracle
    row = {"path": path, "category": None, "built": False, "statements": [], "psets": [], "ids_failed": []}
    try:
        part = json.loads(Path(path).read_text("utf-8"))
        row["category"] = part.get("category")
        text = ifc.build(part)
        f = oracle.open_text(text)
        row["built"] = True
    except Exception as e:  # noqa: BLE001 — a census counts every way a part can fail
        row["error"] = "%s: %s" % (type(e).__name__, str(e)[:160])
        return row
    try:
        row["statements"] = [(s.get("message") or "")[:200] for s in oracle.statements(f, OPTS.get("express", False))]
    except Exception as e:  # noqa: BLE001
        row["statements"] = ["validator raised %s: %s" % (type(e).__name__, str(e)[:160])]
    if OPTS.get("psets"):
        row["psets"] = oracle.pset_problems(f)
    if OPTS.get("ids"):
        row["ids_failed"] = [name for name, ok, _, _ in oracle.ids_results(f) if not ok]
    return row


def parts(library):
    for maker in sorted(p for p in Path(library).iterdir() if p.is_dir() and not p.name.startswith(".")):
        yield from (str(f) for f in sorted(maker.glob("*.bim.json")))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--library", default=str(SRC / "library"))
    ap.add_argument("--express", action="store_true", help="also run EXPRESS where-rules (needs pytest; slow)")
    ap.add_argument("--psets", action="store_true", help="also check every Pset_/Qto_ against the IFC4X3 templates")
    ap.add_argument("--ids", action="store_true", help="also check every file against tools/ifc/apk-av.ids")
    ap.add_argument("--limit", type=int, default=0, help="only the first N parts (sorted by id)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--json", help="write every row to this file")
    ap.add_argument("--strict", action="store_true", help="exit 1 when any part fails")
    a = ap.parse_args(argv)

    paths = list(parts(a.library))
    if a.limit:
        paths = paths[:a.limit]
    opts = {"express": a.express, "psets": a.psets, "ids": a.ids}
    if a.jobs > 1:
        with Pool(a.jobs, initializer=_init, initargs=(opts,)) as pool:
            rows = list(pool.imap(one, paths, chunksize=32))
    else:
        _init(opts)
        rows = [one(p) for p in paths]

    built = [r for r in rows if r["built"]]
    bad = [r for r in built if r["statements"]]
    messages = Counter(m for r in bad for m in set(r["statements"]))
    by_cat = Counter(r["category"] for r in rows)
    bad_cat = Counter(r["category"] for r in bad)
    print("IFC census — %s, %s" % ("schema + EXPRESS rules" if a.express else "schema only", a.library))
    print("parts            %d" % len(rows))
    print("built            %d" % len(built))
    print("failed to build  %d" % (len(rows) - len(built)))
    for r in [r for r in rows if not r["built"]][:10]:
        print("    %s  %s" % (Path(r["path"]).relative_to(a.library), r.get("error")))
    print("with statements  %d (%d statements)" % (len(bad), sum(len(r["statements"]) for r in bad)))
    for m, n in messages.most_common(10):
        print("    %6d  %s" % (n, m))
    print("by category      (parts / with statements)")
    for cat, n in sorted(by_cat.items(), key=lambda kv: str(kv[0])):
        print("    %-20s %6d / %d" % (cat, n, bad_cat.get(cat, 0)))
    failed = len(rows) - len(built) + len(bad)
    if a.psets:
        pb = [r for r in built if r["psets"]]
        failed += len(pb)
        print("pset problems    %d parts" % len(pb))
        for m, n in Counter(m for r in pb for m in set(r["psets"])).most_common(10):
            print("    %6d  %s" % (n, m))
    if a.ids:
        print("IDS failures     (parts failing each specification; see test_ifc_oracle.DATA_GAPS: a part that does not state the fact)")
        for m, n in Counter(m for r in built for m in r["ids_failed"]).most_common():
            print("    %6d  %s" % (n, m))
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1) + "\n", "utf-8")
    return 1 if (a.strict and failed) else 0


if __name__ == "__main__":
    sys.exit(main())
