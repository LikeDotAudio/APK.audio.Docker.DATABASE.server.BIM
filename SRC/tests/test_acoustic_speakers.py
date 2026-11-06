# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""importers/import_acoustic_speakers.py: Acoustic's speaker presets as library parts (acoustics-3).

  cd SRC && python3 -m unittest tests.test_acoustic_speakers -v

Stdlib: a two-preset dump into a scratch library (a part written with its twin, a generic class under the
'generic' maker, a maker word resolved to the library's own maker, an existing part only filled, a re-run
writing nothing, the Acoustic map). With the Acoustic app beside this repo and node on the PATH: the
committed library holds every preset as a part, exactly as the importer writes it (--check). With
IfcOpenShell: each twin validates with 0 schema + EXPRESS statements and 0 pset problems, its type is
IfcAudioVisualApplianceType SPEAKER with GlobalId part/<id>, and APK_LoudspeakerType is declared.
"""
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "importers"))
from bim import ifc, part as P, twin  # noqa: E402
import import_acoustic_speakers as I  # noqa: E402

LIBRARY = SRC / "library"
DUMP = {"schema": I.PRESETS_SCHEMA, "presets": [
    {"keys": ["dmt12"], "acoustx": None, "preset": {
        "label": 'Tannoy DMT 12 · 12" coaxial · 44 L', "maker": "Tannoy", "driver": 'coaxial 12"', "litres": 44,
        "typical": True, "pattern": "horn", "hCov": 90, "vCov": 90, "sensitivity": 93, "watts": 4, "maxSpl": 116,
        "fLow": 45, "fHigh": 20000, "omniBelow": 300, "lowpass": 0, "impedance": 8, "color": "#e0b04a"}},
    {"keys": ["sub"], "acoustx": None, "preset": {
        "label": "Subwoofer", "litres": 60, "pattern": "omni", "hCov": 360, "vCov": 360, "sensitivity": 100,
        "watts": 1, "maxSpl": 128, "fLow": 30, "fHigh": 0, "omniBelow": 0, "lowpass": 100}},
    {"keys": ["30", "acx-spk-30", "meyer-hd-1"], "preset": {"label": "Meyer HD-1 · Mid field · 32–22k Hz"},
     "acoustx": {"name": "Meyer HD-1", "maker": "Meyer", "w": 0.3048, "d": 0.3556, "h": 0.4064,
                 "centerHeight": 0.254, "wooferHeight": 0.1524, "sensitivity": 0, "fLow": 32, "fHigh": 22000,
                 "fCross": 0, "nearField": True, "midField": True, "mainMonitor": False}},
]}

try:
    import ifcopenshell  # noqa: F401
    sys.path.insert(0, str(SRC / "tools" / "ifc"))
    import oracle  # noqa: E402
    MISSING = None
except ImportError as e:
    MISSING = str(e)


def run(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = I.main(list(args))
    return rc, out.getvalue()


class Importer(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.lib = self.dir / "library"
        (self.lib / "meyer-sound").mkdir(parents=True)
        (self.lib / "meyer-sound" / "_maker.json").write_text(json.dumps({"id": "meyer-sound", "name": "Meyer Sound"}))
        (self.lib / "tannoy").mkdir()
        (self.lib / "tannoy" / "_maker.json").write_text(json.dumps({"id": "tannoy", "name": "Tannoy"}))
        self.app = self.dir / "acoustic"
        (self.app / "js" / "acoustics").mkdir(parents=True)
        self.dump = self.dir / "presets.json"
        self.dump.write_text(json.dumps(DUMP))
        self.args = ["--presets", str(self.dump), "--library", str(self.lib), "--acoustic", str(self.app)]

    def tearDown(self):
        shutil.rmtree(self.dir)

    def part(self, pid):
        return json.loads((self.lib / (pid + ".bim.json")).read_text("utf-8"))

    def test_presets_become_parts_with_twins_and_the_map(self):
        rc, said = run(*self.args, "--write-map")
        self.assertEqual(rc, 0, said)
        dmt = self.part("tannoy/dmt-12")
        self.assertEqual([dmt["manufacturer"], dmt["model"], dmt["category"], dmt["class"], dmt["stage"]],
                         ["Tannoy", "DMT 12", "Audio", "Loudspeaker", "declared"])
        self.assertNotIn("seeded", dmt, "Acoustic's own definition, not a seed corpus")
        self.assertEqual(dmt["ifc"]["psets"]["Pset_AudioVisualApplianceTypeSpeaker"], {"SpeakerType": "COAXIAL"})
        spec = dmt["ifc"]["psets"]["APK_LoudspeakerType"]
        self.assertEqual([spec["Sensitivity"], spec["MaxSpl"], spec["EnclosureVolume"], spec["NominalImpedance"], spec["FiguresTypical"]],
                         [93, 116, 44, 8, True])
        self.assertNotIn("LowPass", spec, "0 is 'none', never written as a figure")
        self.assertEqual(P.problems(dmt), [])
        sub = self.part("generic/sub")
        self.assertEqual(sub["ifc"]["psets"]["Pset_AudioVisualApplianceTypeSpeaker"]["SpeakerType"], "WOOFER")
        self.assertEqual(sub["name"], "Subwoofer")
        self.assertIn("not a maker", json.loads((self.lib / "generic" / "_maker.json").read_text())["note"])
        hd1 = self.part("meyer-sound/hd-1")   # 'Meyer' is the library's Meyer Sound
        self.assertEqual([hd1["manufacturer"], hd1["stage"], hd1["physical"]], ["Meyer Sound", "seeded",
                         {"width_mm": 304.8, "height_mm": 406.4, "depth_mm": 355.6}])
        self.assertNotIn("Sensitivity", hd1["ifc"]["psets"]["APK_LoudspeakerType"], "Acoustic X's 0 dB is 'not given'")
        for pid in ("tannoy/dmt-12", "generic/sub", "meyer-sound/hd-1"):
            path = self.lib / (pid + ".bim.json")
            self.assertIsNone(twin.twin_problem(path), pid)
            self.assertIn("'%s'" % ifc.guid("part", pid), twin.ifc_path(path).read_text("utf-8"))
        text = (self.app / I.MAP_PATH).read_text("utf-8")
        self.assertIn('"meyer-hd-1": {"part": "meyer-sound/hd-1"', text)
        self.assertIn('"dmt12": {"part": "tannoy/dmt-12"', text)
        # the page's offline speakers are the LIBRARY's parts (identity, cabinet, the two speaker sets) and its look
        self.assertIn('"tannoy/dmt-12": {"id": "tannoy/dmt-12"', text)
        self.assertIn('"NominalImpedance": 8', text)
        self.assertIn('"tannoy/dmt-12": {"color": "#e0b04a", "watts": 4}', text)
        self.assertIn('"meyer-sound/hd-1": {"id": "meyer-sound/hd-1"', text)
        self.assertIn('"group": "acoustx"', text)

    def test_a_rerun_writes_nothing_and_check_agrees(self):
        run(*self.args, "--write-map")
        rc, said = run(*self.args, "--write-map", "--check")
        self.assertEqual(rc, 0, said)
        self.assertIn("stale 0", said)

    def test_an_existing_part_is_only_filled_never_overwritten(self):
        (self.lib / "tannoy" / "dmt-12.bim.json").write_text(P.dumps(P.normalise({
            "id": "tannoy/dmt-12", "maker": "tannoy", "manufacturer": "Tannoy", "model": "DMT 12",
            "name": "Tannoy DMT 12 (curated)", "category": "Audio", "class": "Loudspeaker", "sources": ["curated"],
            "physical": {"weight_kg": 21}})))
        run(*self.args)
        dmt = self.part("tannoy/dmt-12")
        self.assertEqual(dmt["name"], "Tannoy DMT 12 (curated)")
        self.assertEqual(dmt["physical"]["weight_kg"], 21)
        self.assertEqual(dmt["sources"], ["curated", "acoustic-presets"])
        self.assertIn("APK_LoudspeakerType", dmt["ifc"]["psets"])

    def test_its_own_part_is_rewritten_from_the_source(self):
        run(*self.args)
        path = self.lib / "tannoy" / "dmt-12.bim.json"
        old = self.part("tannoy/dmt-12")
        old["ifc"]["psets"]["APK_LoudspeakerType"]["Sensitivity"] = 80
        old["seeded"] = {"from": "an earlier run", "fields": ["ifc"]}
        old["note"] = "kept: the source does not say"
        path.write_text(P.dumps(old))
        run(*self.args)
        dmt = self.part("tannoy/dmt-12")
        self.assertEqual(dmt["ifc"]["psets"]["APK_LoudspeakerType"]["Sensitivity"], 93)
        self.assertNotIn("seeded", dmt)
        self.assertEqual(dmt["note"], "kept: the source does not say")

    @unittest.skipIf(MISSING, f"IfcOpenShell not importable: {MISSING}")
    def test_twins_validate_and_their_sets_are_declared(self):
        run(*self.args)
        for pid in ("tannoy/dmt-12", "generic/sub", "meyer-sound/hd-1"):
            f = oracle.open_text(twin.ifc_path(self.lib / (pid + ".bim.json")).read_text("utf-8"))
            self.assertEqual(oracle.statements(f), [], pid)
            self.assertEqual(oracle.pset_problems(f), [], pid)
            (t,) = f.by_type("IfcTypeObject")
            self.assertEqual([t.is_a(), t.PredefinedType, t.GlobalId], ["IfcAudioVisualApplianceType", "SPEAKER", ifc.guid("part", pid)])


ACOUSTIC_DUMP = I.ACOUSTIC / "scripts" / "dump-speaker-presets.mjs"


@unittest.skipUnless(ACOUSTIC_DUMP.is_file() and shutil.which("node") and (LIBRARY / "tannoy").is_dir(),
                     "EDITORS.Acoustic.Like.audio, node or the library is not beside this repo")
class Committed(unittest.TestCase):
    def test_the_library_holds_every_preset_as_the_importer_writes_it(self):
        rc, said = run("--library", str(LIBRARY), "--check")
        self.assertEqual(rc, 0, said)


if __name__ == "__main__":
    unittest.main()
