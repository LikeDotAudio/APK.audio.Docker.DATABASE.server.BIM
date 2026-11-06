# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell + ifctester + pytest, node (and npx for the CAD). Never imported by the server.
"""The oracle over what the EDITORS write (ROAD-3582 r3): one exported fixture per editor, made by the
editor's own tests, held to oracle.py.

  python -I editors_census.py [--keep DIR] [--ids] [EDITORS.Name ...]

Each editor's IFC test already writes its files somewhere: the CAD and FloorPlan / DrawingSheet to
CAD_IFC_OUT / IFC_OUT, the others to the python they spawn as APK_IFC_PYTHON (a stand-in here copies
every .ifc it is handed, then runs the real interpreter). SurfaceDesigner and Wirelist are written by a
node one-liner over their own writer; IPAM, Switch, MoipBuddy and Device have no writer of their own (the
BIM server writes their bench / site / part .ifc), so the bench with the network plan and a part stand for
them. Every file must have 0 schema + EXPRESS statements, no set problem (every APK_ set and property
declared in apk_psets.py, on an entity it applies to) and every IfcRelConnectsPorts SOURCE -> SINK
(oracle.connection_problems, when the oracle has it); the STRUCTURAL apk-av.ids specifications must pass
(the others are the library's data gaps, tests/test_ifc_oracle.py DATA_GAPS, printed with --ids only).
Exit 1 on any failure. An editor whose checkout is missing is skipped, said so.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1]
EDITORS = SRC.parents[2] / "POD.THIN" / "Softapps" / "EDITORS"
sys.path.insert(0, str(HERE))

# apk-av.ids specifications every produced file must pass (no library data behind them)
STRUCTURAL = ("Every port a schematic joins says which way the signal runs",
              "Planned subnets carry their prefix",
              "Every space is part of a storey")

# editor -> (test command, how the files come out: "CAD_IFC_OUT" | "IFC_OUT" | "APK_IFC_PYTHON")
BY_TEST = {
    "EDITORS.CAD.Like.audio": (["npx", "vitest", "run", "src/io/ifc"], "CAD_IFC_OUT"),
    "EDITORS.FloorPlan": (["node", "--test", "test/floorPlanIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.DrawingSheet": (["node", "--test", "test/sheetIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.BOM": (["node", "--test", "tests/bomIfc.test.mjs"], "APK_IFC_PYTHON"),
    "EDITORS.Readiness": (["node", "--test", "tests/readinessIfc.test.mjs"], "APK_IFC_PYTHON"),
    "EDITORS.RACI": (["node", "--test", "tests/raciIfc.test.mjs"], "APK_IFC_PYTHON"),
    "EDITORS.PowerChain": (["node", "--test", "test/powerIfc.test.mjs"], "APK_IFC_PYTHON"),
    "EDITORS.Acoustic.Like.audio": (["node", "--test", "tests/ifc.test.mjs"], "APK_IFC_PYTHON"),
    "EDITORS.Crosspoint": (["node", "--test", "tests/crosspointIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.DSPmockUp": (["node", "--test", "test/dspIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.TouchPanelBuilder": (["node", "--test", "tests/touchPanelIfc.test.mjs"], "IFC_OUT"),
}

# editor -> an ES module run in the editor's folder that prints one .ifc (its writer, its test's model)
BY_SCRIPT = {
    "EDITORS.SurfaceDesigner": """
import { SurfaceModel } from './js/surfaceModel.js';
import { surfaceToIfc } from './js/surfaceIfc.js';
const s = new SurfaceModel({ id: 'surf_lobby_1', name: 'Lobby Station', formFactor: 'GANG_2', deviceId: '00:1d:c1:12:34:56' });
process.stdout.write(surfaceToIfc(s, { room: { name: 'Lobby', heightMm: 2700 }, wall: { name: 'North wall', lengthMm: 4200, thicknessMm: 150 },
  at: { alongMm: 600, heightMm: 1200, depthMm: 8, weightKg: 0.25 } }));
""",
    "EDITORS.Wirelist": """
import { WirelistModel } from './js/wirelistModel.js';
import { wirelistToIfc } from './js/wirelistToIfc.js';
const m = new WirelistModel();
const t = m.addFromThing({ mac: 'b8:27:eb:00:00:01', serial: 'SN-123', name: 'Stagebox', ips: ['10.1.1.1'] });
Object.assign(t, { to: 'DSP-01 / OUT-1', lenFt: 12.25, type: 'Cat6A STP', signal: 'Network', color: 'Blue' });
m.addWire({ id: 'W-010', type: 'Mogami 2534', lenFt: 0, from: 'DESK / OUT L', to: 'AMP-01 / IN-1', signal: '', color: '' });
process.stdout.write(wirelistToIfc(m));
""",
}

BIM_STANDS_FOR = ("EDITORS.IPAM", "EDITORS.Switch", "EDITORS.MoipBuddy", "EDITORS.Device")


def capture(argv):
    """--capture DIR -- args...: the APK_IFC_PYTHON stand-in. Copy each .ifc argument (and the .ifc files of
    each directory argument) into DIR, then run the real interpreter on the same arguments."""
    i = argv.index("--")
    out, args = Path(argv[argv.index("--capture") + 1]), argv[i + 1:]
    out.mkdir(parents=True, exist_ok=True)
    for a in args:
        p = Path(a)
        for f in ([p] if p.is_file() and p.suffix == ".ifc" else sorted(p.glob("*.ifc")) if p.is_dir() else []):
            shutil.copyfile(f, out / f.name)
    os.execv(sys.executable, [sys.executable] + args)


def _run(cmd, cwd, env, log):
    r = subprocess.run(cmd, cwd=str(cwd), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=900)
    log.write_text(r.stdout, "utf-8")
    return r.returncode


def produce(editor, out):
    """Write the editor's fixtures into out; [why it could not] or []."""
    app = EDITORS / editor
    if not app.is_dir():
        return ["no checkout at %s" % app]
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    if editor in BY_TEST:
        cmd, how = BY_TEST[editor]
        if how == "APK_IFC_PYTHON":
            stand_in = out / "python-stand-in.sh"
            stand_in.write_text('#!/bin/sh\nexec "%s" -I "%s" --capture "%s" -- "$@"\n' % (sys.executable, __file__, out), "utf-8")
            stand_in.chmod(0o755)
            env[how] = str(stand_in)
        else:
            env[how] = str(out)
        code = _run(cmd, app, env, out / "test.log")
        return [] if code == 0 else ["%s exited %d (see %s)" % (" ".join(cmd), code, out / "test.log")]
    if editor in BY_SCRIPT:
        r = subprocess.run(["node", "--input-type=module", "-e", BY_SCRIPT[editor]], cwd=str(app),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300)
        if r.returncode:
            return ["writer failed: %s" % r.stderr.strip()[:300]]
        (out / (editor.split(".", 1)[1].lower() + ".ifc")).write_text(r.stdout, "utf-8")
        return []
    return ["no way to make its fixture"]


def produce_bim(out):
    """The bench with a network plan (IPAM / Switch / MoipBuddy) and a part (Device): BIM's own writers."""
    sys.path.insert(0, str(SRC))
    sys.path.insert(0, str(SRC / "tests"))
    import test_network_ifc as N
    from bim import bench_ifc as B, ifc
    out.mkdir(parents=True, exist_ok=True)
    (out / "bench-network.ifc").write_text(B.build(N.with_plan(), N.library()), "utf-8")
    part = SRC / "library" / "keysight" / "34401a.bim.json"
    if part.is_file():
        (out / "part-keysight--34401a.ifc").write_text(ifc.build(json.loads(part.read_text("utf-8"))), "utf-8")


def check(path, show_ids):
    import ifcopenshell
    import oracle
    f = ifcopenshell.open(str(path))
    found = ["schema: %s" % (s.get("message") if isinstance(s, dict) else s) for s in oracle.statements(f)]
    found += oracle.pset_problems(f)
    found += getattr(oracle, "connection_problems", lambda _f: [])(f)
    info = []
    for name, ok, n, why in oracle.ids_results(f):
        if ok:
            continue
        line = "IDS %s (%d applicable): %s" % (name, n, "; ".join(why[:1]))
        (found if name in STRUCTURAL else info).append(line)
    return found, (info if show_ids else [])


def main(argv):
    if "--capture" in argv:
        return capture(argv)
    keep = argv[argv.index("--keep") + 1] if "--keep" in argv else None
    names = [a for a in argv if a.startswith("EDITORS.")] or [*BY_TEST, *BY_SCRIPT, "BIM"]
    root = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="editors-census-"))
    bad = 0
    for editor in names:
        out = root / editor
        if editor == "BIM":
            produce_bim(out)
            why = []
        else:
            why = produce(editor, out)
        files = sorted(out.glob("*.ifc"))
        if why or not files:
            print("SKIP %s: %s" % (editor, "; ".join(why) or "it wrote no .ifc"))
            bad += bool(why and EDITORS.joinpath(editor).is_dir())
            continue
        for p in files:
            found, info = check(p, "--ids" in argv)
            print("%s %-28s %s" % ("FAIL" if found else "ok  ", editor if editor != "BIM" else "BIM (%s)" % ", ".join(BIM_STANDS_FOR), p.name))
            for line in found[:20] + info[:10]:
                print("       " + line)
            bad += bool(found)
    if not keep:
        shutil.rmtree(root, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
