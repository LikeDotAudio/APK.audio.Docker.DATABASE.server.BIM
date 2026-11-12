# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE WHOLE SUITE, IFC INCLUDED (ROAD-3735) — run by tests/run.sh inside the pinned test venv.

  python3 tests/run.py [-k pattern] [module ...]      (cwd SRC/; run.sh makes the venv and calls this)

`python3 -m unittest discover -s tests` on a bare python skips every IfcOpenShell test, and a skip
reads as a pass: bim/data/ifc_schema.json went stale unseen that way (d068e3b). This runner fails
the run when a test SKIPS FOR WANT OF THE TOOLCHAIN (a skip reason naming IfcOpenShell / ifctester /
ifcfm / pytest / openpyxl) — inside the venv those are installed, so such a skip is a broken
environment, not a pass. Skips for a sibling repo that is not checked out (contracts/, Softapps)
are listed and allowed. Exits 0 only when nothing failed and nothing skipped for the toolchain.
"""
import argparse
import re
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
TOOLCHAIN = re.compile(r"ifcopenshell|ifctester|ifcfm|pytest|openpyxl", re.I)


def _flat(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from _flat(t)
        else:
            yield t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modules", nargs="*", help="test modules (test_instances …) — default: all of tests/")
    ap.add_argument("-k", dest="pattern", action="append", help="only tests matching this substring")
    ap.add_argument("--except", dest="leave", action="append", default=[],
                    help="leave out a module (run.sh runs the COBie worker's own tests in its own venv)")
    ap.add_argument("-v", dest="verbosity", action="store_const", const=2, default=1)
    a = ap.parse_args()
    sys.path[:0] = [str(SRC / "tests"), str(SRC)]   # as `unittest discover -s tests` loads them
    loader = unittest.TestLoader()
    if a.pattern:
        loader.testNamePatterns = [f"*{p}*" for p in a.pattern]
    suite = (loader.loadTestsFromNames(a.modules) if a.modules
             else loader.discover(str(SRC / "tests")))
    if a.leave:
        suite = unittest.TestSuite(t for t in _flat(suite) if t.id().split(".")[0] not in a.leave)
    result = unittest.TextTestRunner(verbosity=a.verbosity).run(suite)
    toolchain = [(t, why) for t, why in result.skipped if TOOLCHAIN.search(str(why))]
    for t, why in result.skipped:
        print(("TOOLCHAIN SKIP " if (t, why) in toolchain else "skip ") + f"{t.id()}: {why}")
    if toolchain:
        print(f"\n{len(toolchain)} test(s) skipped for want of the IFC toolchain — run tests/run.sh "
              "(it builds the pinned venv from tests/requirements-test.txt)", file=sys.stderr)
    return 0 if result.wasSuccessful() and not toolchain else 1


if __name__ == "__main__":
    sys.exit(main())
