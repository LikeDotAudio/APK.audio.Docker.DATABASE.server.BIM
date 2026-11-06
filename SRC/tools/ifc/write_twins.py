# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Write (or check) the stored IFC twin of EVERY library part (owner decision 1, bim/twin.py).

  python write_twins.py                     write <model>.ifc beside every <model>.bim.json that lacks it
                                            or differs, and remove a twin whose part is gone (idempotent:
                                            a second run changes nothing)
  python write_twins.py --check             change nothing; exit 1 if any twin is missing, differs from
                                            ifc.build(<the JSON>), cannot be built, or is an orphan
  python write_twins.py --library DIR --jobs 8 --json

The part JSON is never rewritten: the twin is built from the file exactly as it is on disk. Standard
library only, like the server.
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

from bim import twin  # noqa: E402


def parts(library):
    """(part files, orphan twins) — the twins whose <model>.bim.json is gone."""
    files, orphans = [], []
    for maker in sorted(p for p in Path(library).iterdir() if p.is_dir() and not p.name.startswith(".")):
        names = {f.name for f in maker.iterdir()}
        files += [str(maker / n) for n in sorted(names) if n.endswith(twin.SUFFIX)]
        orphans += [str(maker / n) for n in sorted(names)
                    if n.endswith(twin.IFC_SUFFIX) and n[:-len(twin.IFC_SUFFIX)] + twin.SUFFIX not in names]
    return files, orphans


def _check(path):
    return path, twin.twin_problem(path)


def _write(path):
    try:
        return path, "written" if twin.write_twin(path) else None
    except Exception as e:  # noqa: BLE001 — every part is reported, the run goes on
        return path, "unbuildable: %s: %s" % (type(e).__name__, str(e)[:160])


def run(library, check=False, jobs=None, limit=0):
    """{'parts', 'twins', 'bytes', 'problems': {path: why}, 'counts': Counter, 'orphans': [...]}"""
    files, orphans = parts(library)
    if limit:
        files = files[:limit]
    fn = _check if check else _write
    jobs = jobs or os.cpu_count() or 1
    if jobs > 1 and len(files) > 50:
        with Pool(jobs) as pool:
            rows = pool.map(fn, files, chunksize=64)
    else:
        rows = [fn(f) for f in files]
    found = {p: why for p, why in rows if why}
    if not check:
        for o in orphans:
            os.unlink(o)
            found[o] = "orphan removed"
        orphans = []
    bad = {p: w for p, w in found.items() if w != "written" and w != "orphan removed"}
    for o in orphans:
        bad[o] = "orphan (no .bim.json)"
    twins = [twin.ifc_path(f) for f in files]
    size = sum(t.stat().st_size for t in twins if t.is_file())
    return {"parts": len(files), "twins": sum(t.is_file() for t in twins), "bytes": size,
            "changed": {p: w for p, w in found.items() if w in ("written", "orphan removed")},
            "problems": bad, "counts": Counter(w.split(":")[0] for w in found.values())}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--library", default=str(SRC / "library"))
    ap.add_argument("--check", action="store_true", help="change nothing; exit 1 on any missing/stale/orphan twin")
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    r = run(a.library, a.check, a.jobs or None, a.limit)
    if a.json:
        print(json.dumps({k: (dict(v) if isinstance(v, Counter) else v) for k, v in r.items()}, indent=1))
    else:
        print("%s: %d parts, %d twins, %.1f MB; %s" % (
            "check" if a.check else "write", r["parts"], r["twins"], r["bytes"] / 1e6,
            ", ".join("%s %d" % kv for kv in sorted(r["counts"].items())) or "all twins current"))
        for p, why in sorted(r["problems"].items())[:40]:
            print("  %s: %s" % (os.path.relpath(p, a.library), why))
        if len(r["problems"]) > 40:
            print("  ... %d more" % (len(r["problems"]) - 40))
    return 1 if r["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
