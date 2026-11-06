# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell + ifctester + pytest, node (and npx for the CAD). Never imported by the server.
"""The oracle over what the EDITORS write (ROAD-3582 r3): one exported fixture per editor, made by the
editor's own tests, held to oracle.py.

  python -I editors_census.py [--keep DIR] [--ids] [EDITORS.Name ...]
  python -I editors_census.py --pages        the model-page census (no IfcOpenShell needed)

Each editor's IFC test already writes its files somewhere: the CAD and FloorPlan / DrawingSheet to
CAD_IFC_OUT / IFC_OUT, the others to the python they spawn as APK_IFC_PYTHON (a stand-in here copies
every .ifc it is handed, then runs the real interpreter). SurfaceDesigner and Wirelist are written by a
node one-liner over their own writer; IPAM, Switch and MoipBuddy save the bench's site.ifc as their twin
and Device exports the part's .ifc (the BIM server writes both), so the bench with the network plan and a part
stand for them (Device's own twin of an unsaved device, js/deviceIfc.js, is its test's). Every file must
have 0 schema + EXPRESS statements, no set problem (every APK_ set and property
declared in apk_psets.py, on an entity it applies to) and every IfcRelConnectsPorts SOURCE -> SINK
(oracle.connection_problems, when the oracle has it); the STRUCTURAL apk-av.ids specifications must pass
(the others are the library's data gaps, tests/test_ifc_oracle.py DATA_GAPS, printed with --ids only).
Exit 1 on any failure. An editor whose checkout is missing is skipped, said so.

THE MODEL-PAGE CENSUS (--pages, ROAD-3583): every page that saves a MODEL offers its .ifc twin. Each app
folder under POD.THIN/Softapps/<GROUP>/<APP> is scanned (its own source; vendor/, node_modules/, dist/,
tests and built bundles are not its code) for a save: a CAD block save (host.save / connectHost().save /
APKSoftapp.save), showSaveFilePicker, or a download whose file is JSON / .ifc. An app with a save must call
APKSoftapp.saveModel somewhere, or be in NATIVE_BY_DESIGN below with why IFC does not model what it
saves; an allowlisted app must say so in its own Documentation (a section 'IFC and this app'). Exit 1 when an
app saves without saveModel and is not allowlisted, when an allowlisted app is gone or has started calling
saveModel (drop it from the list), or when its Documentation does not carry the section.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1]
SOFTAPPS = SRC.parents[2] / "POD.THIN" / "Softapps"
EDITORS = SOFTAPPS / "EDITORS"
# a page outside EDITORS/ that saves a model too: its group folder under Softapps/ (DATATYPE.KiCad)
GROUPS = ("EDITORS.", "DATATYPE.", "TIME.")
sys.path.insert(0, str(HERE))

# apk-av.ids specifications every produced file must pass (no library data behind them)
STRUCTURAL = ("Every port a schematic joins says which way the signal runs",
              "Planned subnets carry their prefix",
              "Every space is part of a storey",
              "Planned VLANs carry their 802.1Q id",
              "Planned media streams name their multicast destination")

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
    "EDITORS.AdapterBuddy": (["node", "--test", "tests/adapterIfc.test.mjs"], "APK_IFC_PYTHON"),
    "EDITORS.PortBuddy": (["node", "--test", "tests/portIfc.test.mjs"], "APK_IFC_PYTHON"),
    "EDITORS.PortalBuddy": (["node", "--test", "tests/portalIfc.test.mjs"], "APK_IFC_PYTHON"),
    "EDITORS.ElevationBuilder": (["node", "--test", "tests/rackIfc.test.mjs"], "APK_IFC_PYTHON"),
    "EDITORS.Crosspoint": (["node", "--test", "tests/crosspointIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.DSPmockUp": (["node", "--test", "test/dspIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.TouchPanelBuilder": (["node", "--test", "tests/touchPanelIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.KiCad": (["node", "--test", "test/netlistIfc.test.mjs"], "APK_IFC_PYTHON"),
    "DATATYPE.KiCad": (["node", "--test", "tests/netlistIfc.test.mjs"], "APK_IFC_PYTHON"),
    "EDITORS.WirelessBuddy": (["node", "--test", "tests/rfIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.Device": (["node", "--test", "tests/deviceIfc.test.mjs"], "IFC_OUT"),
    "DATATYPE.NetBox": (["node", "--test", "tests/netboxIfc.test.mjs"], "IFC_OUT"),
    "DATATYPE.TopologyManifest": (["node", "--test", "test/topologyIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.SnpWrangler": (["node", "--test", "test/snpIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.BlockBuddy": (["node", "--test", "tests/blockIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.GroupBuddy": (["node", "--test", "tests/groupIfc.test.mjs"], "IFC_OUT"),
    "EDITORS.ComputerBuddy": (["node", "--test", "tests/computerIfc.test.mjs"], "IFC_OUT"),
    "DATATYPE.CableLabels": (["node", "--test", "tests/cableIfc.test.mjs"], "IFC_OUT"),
    "TIME.gantt": (["node", "--test", "tests/projectIfc.test.js"], "IFC_OUT"),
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

# ---- the model-page census (--pages) ------------------------------------------------------------------
SOFTAPPS = SRC.parents[2] / "POD.THIN" / "Softapps"

# app (Softapps-relative) -> "native by design: <why>". Classified with evidence (ROAD-3583 r4): each saves
# data ISO 16739 does not model, and its Documentation carries the same reasoning under 'IFC and this app'.
NATIVE_BY_DESIGN = {
    "EDITORS/EDITORS.Video": "native by design: it saves an edit decision list (CMX 3600 .edl, the edit in a "
        "versioned comment block) plus titles.json, a timeline of media clips in time; IFC models built things "
        "and systems, not a cut of picture and sound",
    "SCANALYZER_SUITE/SCANALYZER.Like.audio": "native by design: it saves analyses of audio samples (.PEAK "
        "sidecars, song-assay .json, metrics/stat .csv, lyrics, renamed or converted audio, crawler .md/.zip); "
        "measurements of sound files, no element, port or system for IFC to carry",
    "DATATYPE/DATATYPE.PDFSchematic": "native by design: it saves a sheet's title block (six text fields, "
        "block schematic_titleblock, back into the CAD drawing) and prints a vector PDF; document metadata and "
        "a rendering, not a model. The model is the CAD drawing, which writes its own .ifc",
    "AUDIO/AUDIO.Sampler": "native by design: it saves music and measurements of sound (the song file: "
        "patterns, arrangement, the kit's sample names, mixer and synth settings; a scan's .PEAK sidecar and "
        ".PERF.json cues); IFC has no element, port or system for a pattern, a step or a peak",
    "CAPTURE/CAPTURE.Scan": "native by design: Export Scans saves the capture log (each decoded barcode / QR "
        "symbol, its text, format and time); a record of what was read, not a model of the things the labels "
        "sit on, whose models live in the BIM library",
    "TIME/TIME.TuneOfDayMidi": "native by design: its one download is the generator's settings at a moment "
        "(the seeded music state and the MIDI port status), a composition, not anything built",
}

_SKIP_DIRS = {"node_modules", "vendor", "dist", "build", "target", "pkg", "test", "tests", "_tests", "__tests__",
              "coverage", "public", "Documentation", "__pycache__", "venv", "reference",
              "_next", ".next"}  # Next.js export output (the Crawler's Thin/out/_next): bundles, not the app's source
_SOURCE = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".html", ".vue", ".svelte"}
_BUNDLE = re.compile(r"(\.min\.|\.test\.|\.spec\.|\.d\.ts$|-[A-Za-z0-9_-]{8}\.(js|css)$)")
_HOST_SAVE = re.compile(r"\bhost\w*\??\.save\(|connectHost\([^;]*?\)\.save\(|APKSoftapp\??\.save\(")
_PICKER = re.compile(r"showSaveFilePicker")
_DOWNLOAD = re.compile(r"\.download\s*=|\bdownload=[{\"']")
_MODELISH = re.compile(r"\.json\b|\.ifc\b|JSON\.stringify|application/json", re.I)
_SAVE_MODEL = re.compile(r"\bsaveModel\b")
IFC_SECTION = "IFC and this app"


def apps(root=None):
    """Every app folder <GROUP>/<APP> under Softapps (dot folders and non-app folders left out)."""
    root = Path(root or SOFTAPPS)
    for group in sorted(root.iterdir()) if root.is_dir() else []:
        if not group.is_dir() or group.name.startswith(".") or group.name in _SKIP_DIRS:
            continue
        for app in sorted(group.iterdir()):
            if app.is_dir() and not app.name.startswith(".") and app.name not in _SKIP_DIRS:
                yield app


def scan_app(app):
    """(saves, calls_save_model): saves = [(kind, file, line)] where the app's own source saves a model."""
    saves, calls = [], False
    for dirpath, dirnames, filenames in os.walk(app):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS and not d.startswith("."))
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            if p.suffix not in _SOURCE or _BUNDLE.search(fn):
                continue
            try:
                if p.stat().st_size > 2_000_000:
                    continue
                lines = p.read_text("utf-8", "replace").splitlines()
            except OSError:
                continue
            for i, line in enumerate(lines):
                calls = calls or bool(_SAVE_MODEL.search(line))
                kind = "cad-block" if _HOST_SAVE.search(line) else "save-picker" if _PICKER.search(line) else None
                if not kind and _DOWNLOAD.search(line) and _MODELISH.search("\n".join(lines[max(0, i - 8):i + 3])):
                    kind = "json-download"
                if kind:
                    saves.append((kind, str(p.relative_to(app)), i + 1))
    return saves, calls


def _documents_ifc(app):
    doc = app / "Documentation"
    return any(IFC_SECTION in p.read_text("utf-8", "replace") for p in doc.rglob("*.md")) if doc.is_dir() else False


def page_census(root=None):
    """{'ifc': [app], 'native': [(app, why)], 'missing': [(app, saves)], 'problems': [str]}."""
    root = Path(root or SOFTAPPS)
    out = {"ifc": [], "native": [], "missing": [], "problems": []}
    seen = set()
    for app in apps(root):
        rel = app.relative_to(root).as_posix()
        seen.add(rel)
        saves, calls = scan_app(app)
        if rel in NATIVE_BY_DESIGN:
            out["native"].append((rel, NATIVE_BY_DESIGN[rel]))
            if calls:
                out["problems"].append("%s calls saveModel now: drop it from NATIVE_BY_DESIGN" % rel)
            if not _documents_ifc(app):
                out["problems"].append("%s is native by design but its Documentation has no '%s' section" % (rel, IFC_SECTION))
        elif calls:
            out["ifc"].append(rel)
        elif saves:
            out["missing"].append((rel, saves))
    for rel in NATIVE_BY_DESIGN:
        if rel not in seen and root == SOFTAPPS and SOFTAPPS.is_dir():
            out["problems"].append("%s is in NATIVE_BY_DESIGN but not under Softapps" % rel)
    return out


def pages_main():
    c = page_census()
    for rel in c["ifc"]:
        print("ifc     %s" % rel)
    for rel, why in c["native"]:
        print("native  %s — %s" % (rel, why))
    for rel, saves in c["missing"]:
        kinds = sorted({k for k, _f, _l in saves})
        print("MISSING %s saves (%s, first at %s:%d) without saveModel" % (rel, ", ".join(kinds), saves[0][1], saves[0][2]))
    for line in c["problems"]:
        print("FAIL    " + line)
    print("%d pages offer .ifc, %d native by design, %d save a model with no .ifc, %d problems"
          % (len(c["ifc"]), len(c["native"]), len(c["missing"]), len(c["problems"])))
    return 1 if c["missing"] or c["problems"] else 0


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


def folder(editor):
    """The app's checkout: Softapps/<group>/<group>.<name> (EDITORS.KiCad, DATATYPE.KiCad)."""
    return SOFTAPPS / editor.split(".", 1)[0] / editor


def produce(editor, out):
    """Write the editor's fixtures into out; [why it could not] or []."""
    app = folder(editor)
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
    if "--pages" in argv:
        return pages_main()
    keep = argv[argv.index("--keep") + 1] if "--keep" in argv else None
    names = [a for a in argv if a.startswith(GROUPS)] or [*BY_TEST, *BY_SCRIPT, "BIM"]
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
            bad += bool(why and folder(editor).is_dir())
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
