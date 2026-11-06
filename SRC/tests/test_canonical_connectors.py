# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""importers/canonical_connectors.py + part.warnings() + APK_Terminal.ConnectorAsDeclared (ROAD-3580 step 1).

  cd SRC && python3 -m unittest tests.test_canonical_connectors -v

1. The pass rewrites a resolvable spelling to its canonical id, keeps the spelling in
   connector_as_declared, leaves an unknown one as it is (and lists it), and a second pass changes nothing.
2. part.warnings() names an unmapped connector; problems() (the save gate) does not.
3. The twin is lossless: ConnectorAsDeclared rides in APK_Terminal and comes back, so the part is carried
   with no connector_spelling gap; the library itself has none left.
4. With IfcOpenShell: a built part with ConnectorAsDeclared validates (schema + EXPRESS rules) and every
   set passes the oracle's template check.
Standard library only (the IfcOpenShell checks skip without it).
"""
import copy
import glob
import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "importers"))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import ifc, ifc_read as R, part as P  # noqa: E402
import canonical_connectors as C  # noqa: E402

try:
    import ifcopenshell  # noqa: E402
    import ifcopenshell.validate  # noqa: E402
    import oracle  # noqa: E402
except ImportError:
    ifcopenshell = None

LIBRARY = SRC / "library"


def part(*connectors):
    return P.normalise({
        "maker": "acme", "manufacturer": "ACME", "model": "Box 1", "id": "acme/box-1",
        "category": "Audio", "class": "Mixer",
        "ports": [{"group": "PORT %d" % i, "side": "input", "domain": "audio", "connector": c, "count": 2}
                  for i, c in enumerate(connectors, 1)],
    })


class Pass(unittest.TestCase):
    def test_rewrites_keeps_the_spelling_and_lists_the_unknown(self):
        p = part("3-pin XLR male", "XLR3-M", "BNC female / RJ45", "a connector nobody knows")
        new, changed, unresolved = C.canonicalise(p)
        rows = new["ports"]
        self.assertEqual((rows[0]["connector"], rows[0]["connector_as_declared"]), ("XLR3-M", "3-pin XLR male"))
        self.assertNotIn("connector_as_declared", rows[1])           # already the id
        self.assertEqual(rows[2]["connector"], "COAX-BNC-F / RJ45")
        self.assertEqual(rows[2]["connector_as_declared"], "BNC female / RJ45")
        self.assertEqual(rows[3]["connector"], "a connector nobody knows")
        self.assertNotIn("connector_as_declared", rows[3])
        self.assertEqual([i for i, *_ in changed], [0, 2])
        self.assertEqual(unresolved, [(3, "a connector nobody knows")])
        self.assertEqual(p["ports"][0]["connector"], "3-pin XLR male")   # the input is not touched

    def test_second_pass_changes_nothing_and_keeps_the_first_spelling(self):
        once, _, _ = C.canonicalise(part("3-pin XLR male"))
        twice, changed, _ = C.canonicalise(once)
        self.assertEqual((twice, changed), (once, []))
        relabelled = copy.deepcopy(once)
        relabelled["ports"][0]["connector"] = "XLR-3 M"   # a later edit spells the same id another way
        again, _, _ = C.canonicalise(relabelled)
        self.assertEqual(again["ports"][0]["connector_as_declared"], "3-pin XLR male")

    def test_run_over_a_library_folder(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "acme").mkdir()
            fn = Path(d) / "acme" / "box-1.bim.json"
            fn.write_text(P.dumps(part("IEC C14", "Weird Thing")), "utf-8")
            r = C.run(d, write=False)
            self.assertEqual((r["changed_parts"], r["changed_rows"]), (1, 1))
            self.assertIn("IEC C14", fn.read_text("utf-8"))           # a dry run writes nothing
            r = C.run(d)
            self.assertEqual(r["unresolved"], {"acme/box-1": ["Weird Thing"]})
            row = json.loads(fn.read_text("utf-8"))["ports"][0]
            self.assertEqual((row["connector"], row["connector_as_declared"]), ("IEC-C14", "IEC C14"))
            self.assertEqual(C.run(d)["changed_parts"], 0)


class Warnings(unittest.TestCase):
    def test_an_unmapped_connector_is_a_warning_not_a_save_blocker(self):
        p = part("XLR3-M", "Weird Thing")
        self.assertEqual(P.problems(p), [])
        w = P.warnings(p)
        self.assertEqual(len(w), 1)
        self.assertIn("ports[1].connector 'Weird Thing'", w[0])
        self.assertEqual(P.warnings(part("XLR3-M", "BNC female / RJ45")), [])


class Twin(unittest.TestCase):
    def test_connector_as_declared_rides_in_apk_terminal_and_comes_back(self):
        p = P.normalise(C.canonicalise(part("3-pin XLR male", "BNC female / RJ45"))[0])
        text = ifc.build(p)
        self.assertIn("'ConnectorAsDeclared',$,IFCLABEL('3-pin XLR male')", text)
        self.assertNotIn("connector_spelling", R.gaps(p))
        got = P.normalise(R.part_from_ifc(text))
        self.assertEqual(got, R.carried(p))
        self.assertEqual([r.get("connector_as_declared") for r in got["ports"]], ["3-pin XLR male", "BNC female / RJ45"])

    @unittest.skipUnless(LIBRARY.is_dir(), "no library checkout")
    def test_the_library_has_no_connector_spelling_gap(self):
        n = sum("connector_spelling" in R.gaps(json.loads(open(f, encoding="utf-8").read()))
                for f in glob.glob(str(LIBRARY / "*" / "*.bim.json")))
        self.assertEqual(n, 0)


@unittest.skipUnless(ifcopenshell, "IfcOpenShell not importable")
class Valid(unittest.TestCase):
    def test_a_part_with_connector_as_declared_validates(self):
        p = P.normalise(C.canonicalise(part("3-pin XLR male", "BNC female / RJ45"))[0])
        f = ifcopenshell.file.from_string(ifc.build(p))
        log = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(f, log, express_rules=True)
        self.assertEqual(log.statements, [])
        self.assertEqual(oracle.pset_problems(f), [])


if __name__ == "__main__":
    unittest.main()
