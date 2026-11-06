# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The stored twins (owner decision 1, bim/twin.py): a save writes <model>.bim.json AND <model>.ifc,
both or neither; a delete removes both; tools/ifc/write_twins.py writes and checks a whole library.
Standard library only.

  cd SRC && python3 -m unittest tests.test_twin -v
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import ifc, twin  # noqa: E402
from bim.store import Library  # noqa: E402
import write_twins  # noqa: E402

PART = {
    "maker": "qsc", "manufacturer": "QSC", "model": "Core 110f", "id": "qsc/core-110f",
    "category": "Audio", "physical": {"rack_units": 1, "depth_mm": 350, "width_mm": 482.6, "height_mm": 44},
    "power": {"watts": 40},
    "ports": [{"group": "Mic/Line In", "side": "input", "connector": "Phoenix 3-pin", "domain": "audio", "count": 8},
              {"group": "LAN A", "side": "connection", "connector": "RJ45", "domain": "network", "count": 1}],
}


def listing(root):
    return sorted(str(p.relative_to(root)) for p in Path(root).rglob("*") if p.is_file())


class TestTwinSave(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lib = Library(self.root)
        self.json = self.root / "qsc" / "core-110f.bim.json"
        self.ifc = self.root / "qsc" / "core-110f.ifc"

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_writes_both_and_the_ifc_is_the_json_built(self):
        self.lib.save(dict(PART))
        self.assertTrue(self.json.is_file())
        self.assertTrue(self.ifc.is_file())
        stored = json.loads(self.json.read_text("utf-8"))
        self.assertEqual(self.ifc.read_bytes(), ifc.build(stored).encode("utf-8"))
        self.assertIsNone(twin.twin_problem(self.json))
        self.assertTrue(self.ifc.read_text("utf-8").startswith("ISO-10303-21;"))
        self.assertIn("FILE_SCHEMA(('IFC4X3_ADD2'));", self.ifc.read_text("utf-8"))
        # no temp files left beside them; the maker file is written once the part landed
        self.assertEqual(listing(self.root), ["qsc/_maker.json", "qsc/core-110f.bim.json", "qsc/core-110f.ifc"])

    def test_resave_rewrites_the_twin(self):
        self.lib.save(dict(PART))
        self.lib.save({**PART, "name": "Core 110f (renamed)"})
        self.assertIn("Core 110f (renamed)", self.ifc.read_text("utf-8"))
        self.assertIsNone(twin.twin_problem(self.json))

    def test_delete_removes_both(self):
        self.lib.save(dict(PART))
        self.assertTrue(self.lib.delete("qsc/core-110f"))
        self.assertFalse(self.json.exists())
        self.assertFalse(self.ifc.exists())
        self.assertFalse(self.lib.delete("qsc/core-110f"))

    def test_ifc_build_failure_leaves_neither(self):
        with mock.patch.object(ifc, "build", side_effect=RuntimeError("writer broke")):
            with self.assertRaises(twin.TwinError) as cm:
                self.lib.save(dict(PART))
        self.assertEqual(cm.exception.code, "save_failed")
        self.assertIsInstance(cm.exception, ValueError)   # existing callers still see a refused save
        self.assertEqual(listing(self.root), [])           # no part, no twin, no temp, no maker file
        self.assertIsNone(self.lib.get("qsc/core-110f"))

    def test_ifc_build_failure_keeps_the_old_pair(self):
        self.lib.save(dict(PART))
        before = (self.json.read_bytes(), self.ifc.read_bytes())
        with mock.patch.object(ifc, "build", side_effect=RuntimeError("writer broke")):
            with self.assertRaises(twin.TwinError):
                self.lib.save({**PART, "name": "never lands"})
        self.assertEqual((self.json.read_bytes(), self.ifc.read_bytes()), before)
        self.assertEqual(len(listing(self.root)), 3)

    def test_json_rename_failure_leaves_neither(self):
        real = os.replace
        calls = []

        def flaky(src, dst):
            calls.append(dst)
            if str(dst).endswith(".bim.json"):
                raise OSError("disk said no")
            return real(src, dst)

        with mock.patch.object(twin.os, "replace", flaky):
            with self.assertRaises(twin.TwinError):
                self.lib.save(dict(PART))
        self.assertEqual(listing(self.root), [])
        # and over an existing pair: the old twin is put back
        self.lib.save(dict(PART))
        before = (self.json.read_bytes(), self.ifc.read_bytes())
        with mock.patch.object(twin.os, "replace", flaky):
            with self.assertRaises(twin.TwinError):
                self.lib.save({**PART, "name": "never lands"})
        self.assertEqual((self.json.read_bytes(), self.ifc.read_bytes()), before)
        self.assertEqual(len(listing(self.root)), 3)

    def test_twin_problem_names_missing_and_differs(self):
        self.lib.save(dict(PART))
        self.ifc.write_text(self.ifc.read_text("utf-8") + "\n", "utf-8")
        self.assertEqual(twin.twin_problem(self.json), "differs")
        self.ifc.unlink()
        self.assertEqual(twin.twin_problem(self.json), "missing")

    def test_reload_ignores_the_twins(self):
        self.lib.save(dict(PART))
        self.lib.reload()
        self.assertEqual(list(self.lib.parts), ["qsc/core-110f"])


class TestWriteTwins(unittest.TestCase):
    """The migration script: writes every twin, is idempotent, --check exits 1 on any gap."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for i in range(3):
            p = {**PART, "model": f"Core {i}", "id": f"qsc/core-{i}"}
            path = self.root / "qsc" / f"core-{i}.bim.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(p, indent=1) + "\n", "utf-8")   # written by hand: no twin yet

    def tearDown(self):
        self.tmp.cleanup()

    def check(self):
        with mock.patch("sys.stdout"):
            return write_twins.main(["--library", str(self.root), "--check", "--jobs", "1"])

    def test_write_check_idempotent(self):
        self.assertEqual(self.check(), 1)
        r = write_twins.run(self.root, jobs=1)
        self.assertEqual(len(r["changed"]), 3)
        self.assertEqual(r["twins"], 3)
        self.assertEqual(self.check(), 0)
        again = write_twins.run(self.root, jobs=1)
        self.assertEqual(again["changed"], {})
        for i in range(3):
            j = self.root / "qsc" / f"core-{i}.bim.json"
            self.assertEqual(twin.ifc_path(j).read_text("utf-8"), ifc.build(json.loads(j.read_text("utf-8"))))

    def test_check_catches_stale_and_orphan(self):
        write_twins.run(self.root, jobs=1)
        j = self.root / "qsc" / "core-0.bim.json"
        p = json.loads(j.read_text("utf-8"))
        j.write_text(json.dumps({**p, "name": "edited by hand"}, indent=1) + "\n", "utf-8")
        self.assertEqual(self.check(), 1)
        self.assertEqual(write_twins.run(self.root, check=True, jobs=1)["problems"], {str(j): "differs"})
        write_twins.run(self.root, jobs=1)
        self.assertEqual(self.check(), 0)
        (self.root / "qsc" / "core-1.bim.json").unlink()
        self.assertEqual(self.check(), 1)   # orphan twin
        r = write_twins.run(self.root, jobs=1)
        self.assertIn("orphan removed", r["changed"].values())
        self.assertEqual(self.check(), 0)
        self.assertFalse((self.root / "qsc" / "core-1.ifc").exists())


if __name__ == "__main__":
    unittest.main()
