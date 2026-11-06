# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""A model's panel, KOMAND set and roles fold into its part, and come back out byte-identical (ROAD-3565)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "importers"))
import fold_panels as F  # noqa: E402
import generate_panels as G  # noqa: E402
from bim import part as P  # noqa: E402


def write(path, obj, newline=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + ("\n" if newline else ""), encoding="utf-8")


class FoldAndGenerate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.inst, self.lib = root / "INSTRUMENTS", root / "library"
        fam = self.inst / "INSTRUMENT.Generator"
        write(fam / "thing.json", {"family": "Generator", "roles": ["source", "monitoring"], "no_box": {"Z1": "an emulator"}})
        write(fam / "gui" / "Generator.json", {"output": {"type": "OcaBin", "label": "", "blocks": {}}})
        write(fam / "gui" / "Generator_N.json", {"ch": {"type": "OcaBlock"}}, newline=False)
        for m in ("33220A", "33220B", "Z1"):
            write(fam / m / f"{m}.gui", {"model": m, "manufacturer": "HP / Agilent / Keysight", "domains": {}})
        write(fam / "33220A" / "33220A.komand", {"model": "33220A", "family": "Generator", "set": {"Set_X": {"scpi": "X <v>"}},
                                                  "do": {}, "nab": {}, "rig": {}})
        for model, aka in (("33220A", ["33220B"]),):
            write(self.lib / "keysight" / f"{model.lower()}.bim.json", P.normalise(
                {"id": f"keysight/{model.lower()}", "maker": "keysight", "manufacturer": "Keysight", "model": model,
                 "model_aka": aka, "category": "Test & Measurement", "class": "Generator", "sources": ["manual"]}))

    def tearDown(self):
        self.tmp.cleanup()

    def test_folds_verbatim_and_generates_byte_identical(self):
        before = {p: p.read_bytes() for p in self.inst.rglob("*") if p.is_file()}
        tally, report, written = F.fold(str(self.inst), str(self.lib))
        part = json.loads((self.lib / "keysight" / "33220a.bim.json").read_text())
        self.assertEqual(P.problems(part), [])
        self.assertEqual(part["panel"]["frames"]["Generator.json"], {"output": {"type": "OcaBin", "label": "", "blocks": {}}})
        self.assertIn("33220B", part["panel"]["variants"])          # the alias folder rides along
        self.assertEqual(list(part["protocols"]["scpi"])[:4], ["set", "do", "nab", "rig"])  # the file's own order
        self.assertEqual(part["roles"], ["source", "monitoring"])
        self.assertEqual(tally["no box (thing.json no_box)"], 1)
        # a second fold changes nothing
        self.assertEqual(F.fold(str(self.inst), str(self.lib))[0]["unchanged"], 1)
        # the files come back out of BIM exactly as they were
        for p in before:
            p.write_text("{}", encoding="utf-8") if p.name != "thing.json" else None
        G.main(["--instruments", str(self.inst), "--library", str(self.lib)])
        self.assertEqual({p: p.read_bytes() for p in before if p.name != "thing.json" and "Z1" not in str(p)},
                         {p: b for p, b in before.items() if p.name != "thing.json" and "Z1" not in str(p)})
        # a no-box model's files are authored (no part holds them); everything else is BIM's
        self.assertEqual(G.main(["--instruments", str(self.inst), "--library", str(self.lib), "--check"]), 0)
        write(self.inst / "INSTRUMENT.Generator" / "33220A" / "33220A.gui", {"model": "hand-edited"})
        self.assertEqual(G.main(["--instruments", str(self.inst), "--library", str(self.lib), "--check"]), 1)

    def test_two_parts_that_disagree_on_a_family_template_write_nothing_for_it(self):
        F.fold(str(self.inst), str(self.lib))
        other = json.loads((self.lib / "keysight" / "33220a.bim.json").read_text())
        other.update(id="keysight/33250a", model="33250A", model_aka=[])
        other["panel"] = dict(other["panel"], frames={"Generator.json": {"output": {"type": "Edited"}}})
        other["panel"]["hash"] = P.panel_hash(other["panel"])
        (self.lib / "keysight" / "33250a.bim.json").write_text(P.dumps(other))
        out, conflicts = G.wanted(str(self.lib))
        self.assertTrue(any("Generator.json" in c for c in conflicts))
        self.assertNotIn("INSTRUMENTS/INSTRUMENT.Generator/gui/Generator.json", out)


    def test_one_part_per_protocol_and_the_manifest_names_parts(self):
        plugins = Path(self.tmp.name) / "PLUGINS"
        gui = plugins / "PLUGIN.SAP" / "SRC" / "gui"
        write(gui / "manifest.json", {"sap": {"tree": "7_Device_Consoles"}})
        write(gui / "sap" / "sap.json", {"Console": {"blocks": {"I": {"fields": {
            "name": {"device_state": "name"}, "mute": {"device_control": "Mute"}}}}}})
        seed = Path(self.tmp.name) / "seed.json"
        seed.write_text(json.dumps({"instances": [{"part": "keysight/33220a", "terminals": [
            {"point": "sap/APK.audio_System_Protocols_sap_Device_x_Desk/239.1.1.1_5004"}]}]}))
        F.fold_protocols(str(plugins), str(self.lib), seed=str(seed))
        proto = json.loads((self.lib / "protocol" / "sap.bim.json").read_text())
        self.assertEqual(P.problems(proto), [])
        self.assertEqual(proto["protocols"], {"verbs": ["Mute"], "bus": {"reads": ["name"], "writes": ["Control/Mute"]}})
        speaker = json.loads((self.lib / "keysight" / "33220a.bim.json").read_text())
        self.assertEqual(speaker["protocols"]["speaks"], [{"kind": "protocol", "part": "protocol/sap"}])
        again = F.fold_protocols(str(plugins), str(self.lib), seed=str(seed))[0]
        self.assertEqual((again.get("folded", 0), again.get("created", 0)), (0, 0))   # idempotent
        G.MANIFESTS.clear()
        G.main(["--instruments", str(self.inst), "--library", str(self.lib)])
        bim = json.loads((gui / "manifest.json").read_text())["sap"]["bim"]
        self.assertEqual(bim, {"part": "protocol/sap", "models": {"33220a": "keysight/33220a", "33220b": "keysight/33220a"}})
        self.assertEqual(json.loads((gui / "sap" / "sap.json").read_text())["Console"]["blocks"]["I"]["fields"]["mute"],
                         {"device_control": "Mute"})


if __name__ == "__main__":
    unittest.main()
