# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""ACOUSTIC'S SPEAKERS ARE BIM PARTS (IFC-CORE-DELTAS acoustics-3, ROAD-3582 step 1, ROAD-3598 answer 8).

EDITORS.Acoustic.Like.audio's speaker presets are only the IMPORT SOURCE now (js/acoustics/speakerPresets.js:
two Tannoy monitors, the generic classes — studio monitor, projection horns, subwoofer, mix cube — and the
Acoustic X studio-monitor database: Genelec, Dynaudio, Meyer). Each box becomes ONE library part, carrying
its whole acoustic definition with its units, and the page reads speakers from the library only (owner
2026-11-06: "extend BIM to include these speaker parts ... the definitions are BIM capable ... add the
speakers and units associated, liters for speakers"):

    library/<maker>/<model>.bim.json + .ifc    (bim/twin.py write_part: both or neither)
        category Audio, class Loudspeaker (the mapping's IfcAudioVisualApplianceType SPEAKER rule)
        ifc.psets.Pset_AudioVisualApplianceTypeSpeaker.SpeakerType   COAXIAL / WOOFER / FULLRANGE
        ifc.psets.APK_LoudspeakerType       (declared, apk_psets_acoustic.py) sensitivity dB SPL 1 W 1 m,
                                            max SPL, range Hz, crossover, coverage H / V in DEGREES and
                                            the enclosure in LITRES (each a conversion-based unit on the
                                            property), nominal impedance ohm, pattern, driver, centre heights
        physical.width/height/depth_mm      the cabinet, mm; physical.weight_kg its weight, kg (when stated)
        Acoustic X rows     sources ["acoustx"], seeded {from, fields ["physical", "ifc"]} -> stage seeded:
                            a third-party table, not the maker's datasheet
        the preset boxes    sources ["acoustic-presets"], FiguresTypical: a class's typical figures, the
                            definition Acoustic declares -> stage declared (bim/part.py DEFINITION_SETS)
        the generic classes maker "generic" (not a maker: a _maker.json note says so)

A maker word resolves to the library's own maker (its folder, or the one maker whose name starts with the
word: 'Meyer' -> meyer-sound); a maker the library lacks gets a _maker.json. A part this importer made
(its sources are only this importer's) is rewritten from the source; any other part already in the
library is never overwritten: the importer only fills what it lacks (part.merge). A re-run changes nothing.

It also writes Acoustic's js/acoustics/speakerParts.js FROM THE LIBRARY: SPEAKER_PARTS (preset key ->
{part, manufacturer, model, name, group}), SPEAKER_LIBRARY (each part as the library holds it: identity,
physical, its two speaker sets) and SPEAKER_LOOK (the page's own colour and starting amplifier watts per
part: how it is drawn and driven, not what it is), so the page places the library's speakers offline too.
Only figures a source states are written: Acoustic X's own defaults (88 dB, 112 dB, 90 x 60 deg, cardioid)
were the page's fill-ins, not data, and are left out (the page fills them from the generic studio monitor,
a library part too).

    node <acoustic>/scripts/dump-speaker-presets.mjs > presets.json        (or let --acoustic run it)
    python3 SRC/importers/import_acoustic_speakers.py [--presets presets.json | --acoustic DIR]
            [--library SRC/library] [--write-map] [--check] [--dry-run]

--check exits 1 when a part, its twin or the map is not what this would write. Standard library + node.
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
ACOUSTIC = SRC.parents[2] / "POD.THIN" / "Softapps" / "EDITORS" / "EDITORS.Acoustic.Like.audio"
MAP_PATH = Path("js") / "acoustics" / "speakerParts.js"
PRESETS_SCHEMA = "acoustic.like.audio/speaker-presets@1"
GENERIC = {"id": "generic", "name": "Generic", "icon": "🔊", "sector": "generic",
           "note": "not a maker: the house's generic classes, typical figures — Acoustic's loudspeaker classes "
                   "(import_acoustic_speakers.py), the wall-station plates and touch-panel screens "
                   "(import_control_surfaces.py)"}
ACOUSTX_FROM = "Acoustic X studio-monitor database (EDITORS.Acoustic.Like.audio js/acoustx/data.json)"
OWN = {"acoustx", "acoustic-presets"}   # a part whose sources are only these is this importer's to rewrite
LOOK_KEYS = ("color", "watts")          # the page's own, per box: SPEAKER_LOOK
LIBRARY_KEYS = ("id", "manufacturer", "model", "name", "description", "stage", "physical")
SPEAKER_SETS = ("Pset_AudioVisualApplianceTypeSpeaker", "APK_LoudspeakerType")


def pos(v):
    """A stated positive figure, else None (0 is how both sources say 'none' / 'not given')."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def mm(metres):
    return round(metres * 1000, 1) if pos(metres) else None


def cabinet(src):
    """physical from a source's cabinet (w, h, d in metres) and weight (kg), only what it states."""
    return {"width_mm": mm(src.get("w")), "height_mm": mm(src.get("h")), "depth_mm": mm(src.get("d")),
            "weight_kg": pos(src.get("weightKg"))}


def speaker_type(preset, key):
    if "coax" in str(preset.get("driver") or "").lower():
        return "COAXIAL"
    if key == "sub" or pos(preset.get("lowpass")):
        return "WOOFER"
    return "FULLRANGE"


class Makers:
    """The library's makers: folder slug -> name, and the resolution of a maker word."""

    def __init__(self, library):
        self.library = Path(library)
        self.names = {}
        for f in sorted(self.library.glob("*/_maker.json")):
            try:
                self.names[f.parent.name] = json.loads(f.read_text("utf-8")).get("name") or f.parent.name
            except ValueError:
                self.names[f.parent.name] = f.parent.name
        self.new = {}

    def resolve(self, word):
        """(slug, manufacturer name) for a maker word."""
        s = P.slug(word)
        if s in self.names:
            return s, self.names[s]
        hits = [k for k, n in self.names.items() if str(n).lower().startswith(word.lower() + " ")]
        if len(hits) == 1:
            return hits[0], self.names[hits[0]]
        self.new.setdefault(s, word)
        return s, word


def part_of(entry, makers):
    """(preset keys, the part) for one dumped preset."""
    preset, acx, keys = entry["preset"], entry.get("acoustx"), entry["keys"]
    label = str(preset.get("label") or keys[0])
    head = label.split(" · ")[0].strip()
    if acx:
        word = acx["maker"]
        maker, manufacturer = makers.resolve(word)
        model = acx["name"][len(word):].strip() if acx["name"].startswith(word) else acx["name"]
        spec = {"Sensitivity": pos(acx.get("sensitivity")), "FrequencyLow": pos(acx.get("fLow")),
                "FrequencyHigh": pos(acx.get("fHigh")), "CrossoverFrequency": pos(acx.get("fCross")),
                "CentreHeight": mm(acx.get("centerHeight")), "WooferHeight": mm(acx.get("wooferHeight")),
                "NearField": bool(acx.get("nearField")), "MidField": bool(acx.get("midField")),
                "MainMonitor": bool(acx.get("mainMonitor"))}
        physical = cabinet(acx)
        seeded, sources = {"from": ACOUSTX_FROM, "fields": ["physical", "ifc"]}, ["acoustx"]
    else:
        word = preset.get("maker")
        if word:
            maker, manufacturer = makers.resolve(word)
            model = head[len(word):].strip() if head.startswith(word) else head
        else:
            maker, manufacturer, model = GENERIC["id"], GENERIC["name"], keys[0]
        spec = {"Sensitivity": pos(preset.get("sensitivity")), "MaxSpl": pos(preset.get("maxSpl")),
                "FrequencyLow": pos(preset.get("fLow")), "FrequencyHigh": pos(preset.get("fHigh")),
                "LowPass": pos(preset.get("lowpass")), "OmniBelow": pos(preset.get("omniBelow")),
                "CoverageHorizontal": pos(preset.get("hCov")), "CoverageVertical": pos(preset.get("vCov")),
                "Pattern": preset.get("pattern"), "Driver": preset.get("driver"),
                "EnclosureVolume": pos(preset.get("litres")), "NominalImpedance": pos(preset.get("impedance")),
                "FiguresTypical": True}
        physical = cabinet(preset)
        seeded, sources = None, ["acoustic-presets"]
    name = f"{manufacturer} {model}" if maker != GENERIC["id"] else head
    part = {
        "schema": P.SCHEMA, "id": P.part_id(maker, model), "manufacturer": manufacturer, "maker": maker,
        "model": model, "name": name, "description": label, "category": "Audio", "class": "Loudspeaker",
        "physical": physical,
        "ifc": {"psets": {"Pset_AudioVisualApplianceTypeSpeaker": {"SpeakerType": speaker_type(preset, keys[0])},
                          "APK_LoudspeakerType": {k: v for k, v in spec.items() if v is not None and v != ""}}},
        "sources": sources, **({"seeded": seeded} if seeded else {}),
    }
    look = {k: preset[k] for k in LOOK_KEYS if preset.get(k) not in (None, "")}
    return keys, P.normalise(part), look


def load_presets(args):
    if args.presets:
        data = json.loads(Path(args.presets).read_text("utf-8"))
    else:
        script = Path(args.acoustic) / "scripts" / "dump-speaker-presets.mjs"
        data = json.loads(subprocess.run(["node", str(script)], check=True, capture_output=True, text=True).stdout)
    if data.get("schema") != PRESETS_SCHEMA:
        raise SystemExit(f"not a {PRESETS_SCHEMA} dump")
    return data["presets"]


def plan(presets, library):
    """[(keys, part to write or None when the file is already that, path)], the map, new makers."""
    makers = Makers(library)
    out, mapping, looks = [], {}, {}
    for entry in presets:
        keys, part, look = part_of(entry, makers)
        errs = P.problems(part)
        if errs:
            raise SystemExit(f"{part['id']}: {'; '.join(errs)}")
        path = Path(library) / part["maker"] / (part["id"].split("/", 1)[1] + twin.SUFFIX)
        if path.is_file():
            have = json.loads(path.read_text("utf-8"))
            if set(have.get("sources") or []) <= OWN:   # this importer's own part: the source is the part
                kept = {k: v for k, v in have.items() if k not in part and k not in ("seeded", "stage")}
                part = P.normalise({**part, **kept})
            else:   # never overwrite: fill only what the library's part lacks
                part = P.normalise(P.merge(have, part))
        out.append((keys, part, path))
        looks[part["id"]] = look
        group = "acoustx" if entry.get("acoustx") else "house"
        for k in keys:
            mapping[k] = {"part": part["id"], "manufacturer": part["manufacturer"], "model": part["model"],
                          "name": part["name"], "group": group}
    return out, mapping, makers, looks


def library_entry(part):
    """What the page holds of a part: its identity, its cabinet and its two speaker sets, as the library has them."""
    out = {k: part[k] for k in LIBRARY_KEYS if part.get(k) not in (None, "", {}, [])}
    psets = (part.get("ifc") or {}).get("psets") or {}
    sets = {k: psets[k] for k in SPEAKER_SETS if psets.get(k)}
    if sets:
        out["ifc"] = {"psets": sets}
    return out


def map_text(mapping, parts, looks):
    def rows(d):
        return ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in d.items())
    lib = {p["id"]: library_entry(p) for _, p, _ in sorted(parts, key=lambda r: r[1]["id"])}
    look = {pid: looks[pid] for pid in sorted(looks) if looks[pid]}
    return ("// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub\n"
            "// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.\n"
            "// GENERATED by DATABASE.server.BIM SRC/importers/import_acoustic_speakers.py — do not edit.\n"
            "/**\n"
            " * THE SPEAKERS ARE THE BIM LIBRARY'S (acoustics-3, ROAD-3598 answer 8). The page reads speakers\n"
            " * from the library only: live from GET <BIM API>/parts/<id> (acoustics/speakerLibrary.js), and\n"
            " * offline from SPEAKER_LIBRARY below, the same parts as the library held them when this was\n"
            " * written. js/acoustics/speakerPresets.js is only the importer's source.\n"
            " *   SPEAKER_PARTS    preset key → the part the box is (group house | acoustx: which menu)\n"
            " *   SPEAKER_LIBRARY  part id → the part: identity, physical (mm, kg), Pset_AudioVisualAppliance-\n"
            " *                    TypeSpeaker and APK_LoudspeakerType (coverage degrees, enclosure litres, ohm)\n"
            " *   SPEAKER_LOOK     part id → the page's own colour and starting amplifier watts (not the device)\n"
            " * The room's IFC types each box by the part's own GlobalId (ifcGuid('part', id)). Regenerate:\n"
            " *   python3 SRC/importers/import_acoustic_speakers.py --write-map   (in DATABASE.server.BIM)\n"
            " */\n"
            "export const SPEAKER_PARTS = Object.freeze({\n" + rows(mapping) + ",\n});\n\n"
            "export const SPEAKER_LIBRARY = Object.freeze({\n" + rows(lib) + ",\n});\n\n"
            "export const SPEAKER_LOOK = Object.freeze({\n" + rows(look) + ",\n});\n")


def maker_record(slug, word, parts):
    n = sum(1 for _, p, _ in parts if p["maker"] == slug)
    return {"id": slug, "name": word, "icon": "🎚️", "sector": f"Audio — {n} of its {n} part{'s' if n != 1 else ''} in the library"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--presets", help="the dump of node <acoustic>/scripts/dump-speaker-presets.mjs")
    ap.add_argument("--acoustic", default=str(ACOUSTIC), help="EDITORS.Acoustic.Like.audio (node runs its dump script)")
    ap.add_argument("--library", default=str(LIBRARY))
    ap.add_argument("--write-map", action="store_true", help="also write <acoustic>/js/acoustics/speakerParts.js")
    ap.add_argument("--check", action="store_true", help="exit 1 when a part, its twin or the map differs")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    parts, mapping, makers, looks = plan(load_presets(args), args.library)
    map_file = Path(args.acoustic) / MAP_PATH
    stale = []
    for keys, part, path in parts:
        text, ifc_text = twin.render(part)
        same = path.is_file() and path.read_text("utf-8") == text and twin.ifc_path(path).is_file() \
            and twin.ifc_path(path).read_text("utf-8") == ifc_text
        if same:
            continue
        stale.append(part["id"])
        if not (args.check or args.dry_run):
            twin.write_part(part, path)
    new_makers = {}
    for slug, word in sorted(makers.new.items()):
        f = Path(args.library) / slug / "_maker.json"
        if not f.is_file():
            new_makers[slug] = GENERIC if slug == GENERIC["id"] else maker_record(slug, word, parts)
    if GENERIC["id"] in {p["maker"] for _, p, _ in parts} and not (Path(args.library) / "generic" / "_maker.json").is_file():
        new_makers["generic"] = GENERIC
    for slug, rec in new_makers.items():
        stale.append(f"{slug}/_maker.json")
        if not (args.check or args.dry_run):
            (Path(args.library) / slug).mkdir(parents=True, exist_ok=True)
            (Path(args.library) / slug / "_maker.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", "utf-8")
    want_map = map_text(mapping, parts, looks)
    if args.write_map or args.check:
        if not (map_file.is_file() and map_file.read_text("utf-8") == want_map):
            stale.append(str(MAP_PATH))
            if args.write_map and not (args.check or args.dry_run):
                map_file.write_text(want_map, "utf-8")
    stages = {}
    for _, p, _ in parts:
        stages[p["stage"]] = stages.get(p["stage"], 0) + 1
    verb = "stale" if args.check else "would write" if args.dry_run else "wrote"
    print(f"{len(parts)} speaker parts ({', '.join(f'{v} {k}' for k, v in sorted(stages.items()))}); "
          f"{len(mapping)} preset keys; {verb} {len(stale)}: {', '.join(stale) if stale else 'nothing'}")
    return 1 if args.check and stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
