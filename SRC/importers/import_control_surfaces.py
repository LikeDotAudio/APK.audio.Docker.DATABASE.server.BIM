# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""WALL STATIONS, CONTROL SURFACES AND TOUCH PANELS ARE BIM PARTS (ROAD-3598 answer 7, owner 2026-11-06).

A wall station is a physical plate on a wall; a control surface a plate of keys, encoders and faders on a
desk or a rack face; a touch panel a screen in a bezel. Each is a PART TYPE now, so a placed one is an
occurrence typed by the library part (GlobalId part/<id>), as a speaker or a meter is. What each PRESENTS
(the SurfaceDesigner layout, the Touch Panel Builder pages) stays APK-native, carried by hash.

    EDITORS.SurfaceDesigner js/surfaceModel.js FORM_FACTORS       -> generic/wall-station-<key>, control-surface-<key>
        GANG_1 / GANG_2 / GANG_3   class "Wall Station"      physical width_mm, height_mm (the plate)
        TABLETOP_8                 class "Control Surface"   physical width_mm, height_mm
        RACK_1U                    class "Control Surface"   + rack_units 1, mount rack (EIA-310 19 in)
    EDITORS.TouchPanelBuilder js/touchPanel/screens.js SCREEN_PRESETS  -> generic/touch-panel-<id>
                                   class "Touch Panel"       its glass in px in the description (no mm known)

contracts ifc/mapping.json types all three classes IfcUnitaryControlElementType CONTROLPANEL (verified in
IFC4X3_ADD2 IfcUnitaryControlElementTypeEnum). Each editor's constant names its part (`part`); this
importer writes the part with its twin (bim/twin.py write_part) and fails when an editor names another id.
The maker is "generic" (not a maker: the house's generic classes). A part this importer made (sources
only its own) is rewritten from the editor; any other part is only filled (part.merge). A re-run changes
nothing.

    python3 SRC/importers/import_control_surfaces.py [--library SRC/library] [--check] [--dry-run]

--check exits 1 when a part or its twin is not what this would write. Standard library + node.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
from bim import part as P  # noqa: E402
from bim import twin  # noqa: E402

LIBRARY = SRC / "library"
EDITORS = SRC.parents[2] / "POD.THIN" / "Softapps" / "EDITORS"
SURFACE = EDITORS / "EDITORS.SurfaceDesigner" / "js" / "surfaceModel.js"
TOUCH = EDITORS / "EDITORS.TouchPanelBuilder" / "js" / "touchPanel" / "screens.js"
MAKER, MANUFACTURER = "generic", "Generic"
OWN = {"surface-designer", "touch-panel-builder"}

# node reads the two constants by importing both modules whole: surfaceModel.js and
# js/touchPanel/screens.js (ROAD-3766) are plain modules with no imports. Cutting the
# SCREEN_PRESETS literal out of the text and evaluating it alone broke the day it named
# FIT_SCREEN, a constant of the same module (ROAD-3782).
READ = r"""
const [surface, touch] = process.argv.slice(1);
const { pathToFileURL } = require('node:url');
(async () => {
  const { FORM_FACTORS } = await import(pathToFileURL(surface).href);
  const { SCREEN_PRESETS } = await import(pathToFileURL(touch).href);
  if (!Array.isArray(SCREEN_PRESETS)) throw new Error('SCREEN_PRESETS not exported by ' + touch);
  process.stdout.write(JSON.stringify({ FORM_FACTORS, SCREEN_PRESETS }));
})().catch((e) => { console.error(e.message); process.exit(1); });
"""


def read_editors(surface=SURFACE, touch=TOUCH):
    out = subprocess.run(["node", "-e", READ, str(surface), str(touch)], check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def station_part(key, ff):
    rack = ff.get("rackUnits")
    cls = "Wall Station" if key.startswith("GANG_") else "Control Surface"
    where = "a 19 in rack face" if rack else "a desk" if cls == "Control Surface" else "a wall"
    model = f"{cls.capitalize()} {key}"
    return {
        "id": P.part_id(MAKER, model), "manufacturer": MANUFACTURER, "maker": MAKER,
        "model": model, "name": ff["label"],
        "description": f"{ff['label']}: a {cls.lower()} on {where}, a {ff['cols']} x {ff['rows']} grid of buttons, "
                       f"encoders, faders, displays and tallies (EDITORS.SurfaceDesigner form factor {key}); "
                       "the layout it presents stays APK-native (APK_SurfaceLayout.LayoutHash)",
        "category": "Control", "class": cls,
        "physical": {"width_mm": ff.get("width_mm"), "height_mm": ff.get("height_mm"),
                     **({"rack_units": rack, "mount": "rack"} if rack else {})},
        "sources": ["surface-designer"],
    }


def panel_part(preset):
    return {
        "id": P.part_id(MAKER, f"Touch panel {preset['id']}"), "manufacturer": MANUFACTURER, "maker": MAKER,
        "model": f"Touch panel {preset['id']}", "name": preset["name"],
        "description": f"{preset['name']}: a touch panel, its glass {preset['w']} x {preset['h']} px "
                       f"(EDITORS.TouchPanelBuilder screen preset {preset['id']}); the pages it presents stay "
                       "APK-native (APK_TouchPanelLayout.LayoutHash)",
        "category": "Control", "class": "Touch Panel",
        "sources": ["touch-panel-builder"],
    }


def plan(data, library):
    """[(part, path, editor's own part id)] for every form factor and screen preset."""
    rows = [(station_part(k, ff), ff.get("part"), f"FORM_FACTORS.{k}") for k, ff in data["FORM_FACTORS"].items()]
    # A preset that only fits the window (`fit`, 0 x 0) is a way to lay out, not a glass:
    # no part is made for it (ROAD-3782).
    rows += [(panel_part(p), p.get("part"), f"SCREEN_PRESETS {p['id']}")
             for p in data["SCREEN_PRESETS"] if not p.get("fit")]
    out = []
    for part, named, where in rows:
        part = P.normalise(part)
        if named != part["id"]:
            raise SystemExit(f"{where} names part {named!r}; the library's is {part['id']!r}")
        errs = P.problems(part)
        if errs:
            raise SystemExit(f"{part['id']}: {'; '.join(errs)}")
        path = Path(library) / MAKER / (part["id"].split("/", 1)[1] + twin.SUFFIX)
        if path.is_file():
            have = json.loads(path.read_text("utf-8"))
            if set(have.get("sources") or []) <= OWN:   # this importer's own part: the editor is the part
                kept = {k: v for k, v in have.items() if k not in part and k not in ("seeded", "stage")}
                part = P.normalise({**part, **kept})
            else:
                part = P.normalise(P.merge(have, part))
        out.append((part, path))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--library", default=str(LIBRARY))
    ap.add_argument("--surface", default=str(SURFACE), help="EDITORS.SurfaceDesigner js/surfaceModel.js")
    ap.add_argument("--touch", default=str(TOUCH), help="EDITORS.TouchPanelBuilder js/touchPanel/screens.js")
    ap.add_argument("--check", action="store_true", help="exit 1 when a part or its twin differs")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    parts = plan(read_editors(args.surface, args.touch), args.library)
    stale = []
    for part, path in parts:
        text, ifc_text = twin.render(part)
        if path.is_file() and path.read_text("utf-8") == text and twin.ifc_path(path).is_file() \
                and twin.ifc_path(path).read_text("utf-8") == ifc_text:
            continue
        stale.append(part["id"])
        if not (args.check or args.dry_run):
            twin.write_part(part, path)
    stages = {}
    for p, _ in parts:
        stages[p["stage"]] = stages.get(p["stage"], 0) + 1
    verb = "stale" if args.check else "would write" if args.dry_run else "wrote"
    print(f"{len(parts)} control parts ({', '.join(f'{v} {k}' for k, v in sorted(stages.items()))}); "
          f"{verb} {len(stale)}: {', '.join(stale) if stale else 'nothing'}")
    return 1 if args.check and stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
