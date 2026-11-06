# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""bim/data/ — the IFC vocabulary vendored so the BIM container stays standalone (ROAD-3580).

  cd SRC && python3 -m unittest tests.test_ifc_vendored -v

The copies of contracts/ifc/{mapping,connectors,units}.json and apkaudio_contracts/ifc_vocab.py must be
byte-identical to contracts (when the monorepo is beside this repo; refresh with
tools/ifc/vendor_ifc_data.py), and bim/data/ifc_schema.json must be what IfcOpenShell's IFC4X3_ADD2
schema + templates and tools/ifc/apk_psets.py give today (skipped without IfcOpenShell; refresh with
vendor_ifc_data.py --schema). The vendored reader must read the vendored data, never contracts.
"""
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
import vendor_ifc_data  # noqa: E402  (standard library unless --schema)
from bim.data import ifc_vocab  # noqa: E402

try:
    import ifcopenshell  # noqa: E402,F401
    MISSING = None
except ImportError as e:
    MISSING = str(e)


class Vendored(unittest.TestCase):
    def test_reader_reads_the_vendored_copy(self):
        self.assertEqual(ifc_vocab.mapping()["schema"], "apk.ifc.mapping/1")
        self.assertTrue((SRC / "bim" / "data" / "ifc" / "mapping.json").is_file())
        self.assertEqual(ifc_vocab._HERE, SRC / "bim" / "data")
        self.assertEqual(ifc_vocab.resolve_connector("XLR-3 F")["id"], "XLR3-F")

    @unittest.skipUnless((vendor_ifc_data.CONTRACTS / "ifc" / "mapping.json").is_file(), "contracts/ not beside this repo")
    def test_copies_equal_contracts(self):
        self.assertEqual([], vendor_ifc_data.stale(), "run SRC/tools/ifc/vendor_ifc_data.py")

    @unittest.skipIf(MISSING, "IfcOpenShell not importable: %s" % MISSING)
    def test_schema_slice_is_fresh(self):
        self.assertEqual((SRC / "bim" / "data" / "ifc_schema.json").read_text("utf-8"), vendor_ifc_data.schema_text(),
                         "run SRC/tools/ifc/vendor_ifc_data.py --schema")


if __name__ == "__main__":
    unittest.main()
