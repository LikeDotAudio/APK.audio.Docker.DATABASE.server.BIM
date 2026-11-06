# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""bim/connectors.py (the one pass), importers/canonical_connectors.py + part.warnings() +
APK_Terminal.ConnectorAsDeclared (ROAD-3580 step 1).

  cd SRC && python3 -m unittest tests.test_canonical_connectors -v

1. The pass rewrites a resolvable spelling to its canonical id, keeps the spelling in
   connector_as_declared, leaves an unknown one as it is (and lists it), and a second pass changes nothing.
2. part.warnings() names an unmapped connector and a spelling that is not the canonical id; problems()
   (the save gate) does not. normalise() — so every importer and Library.save — runs the pass, on the
   port's domain ('3.5 mm male' on an rf port is the APC-3.5 coaxial), and a combo spelling ('3-pin
   WE/XLR Adapter') becomes its two ids.
   A USERDEFINED ifc block gets the word it needs (element_type) from class / category, so a re-save passes.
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


def raw(*connectors, domain="audio"):
    """A part as a source spells it (not normalised: normalise() would canonicalise it)."""
    return {
        "schema": P.SCHEMA, "maker": "acme", "manufacturer": "ACME", "model": "Box 1", "id": "acme/box-1",
        "category": "Audio", "class": "Mixer",
        "ports": [{"group": "PORT %d" % i, "side": "input", "domain": domain, "connector": c, "count": 2}
                  for i, c in enumerate(connectors, 1)],
    }


def part(*connectors, domain="audio"):
    return P.normalise(raw(*connectors, domain=domain))


class Pass(unittest.TestCase):
    def test_rewrites_keeps_the_spelling_and_lists_the_unknown(self):
        p = raw("3-pin XLR male", "XLR3-M", "BNC female / RJ45", "a connector nobody knows")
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
        once, _, _ = C.canonicalise(raw("3-pin XLR male"))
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
            fn.write_text(P.dumps(raw("IEC C14", "Weird Thing")), "utf-8")
            r = C.run(d, write=False)
            self.assertEqual((r["changed_parts"], r["changed_rows"]), (1, 1))
            self.assertIn("IEC C14", fn.read_text("utf-8"))           # a dry run writes nothing
            r = C.run(d)
            self.assertEqual(r["unresolved"], {"acme/box-1": ["Weird Thing"]})
            row = json.loads(fn.read_text("utf-8"))["ports"][0]
            self.assertEqual((row["connector"], row["connector_as_declared"]), ("IEC-C14", "IEC C14"))
            self.assertEqual(C.run(d)["changed_parts"], 0)


class OnePass(unittest.TestCase):
    """The pass every writer runs: normalise() (importers) and Library.save (the PUT)."""

    def test_normalise_runs_the_pass(self):
        rows = part("3-pin XLR male", "Weird Thing")["ports"]
        self.assertEqual((rows[0]["connector"], rows[0]["connector_as_declared"]), ("XLR3-M", "3-pin XLR male"))
        self.assertEqual(rows[1]["connector"], "Weird Thing")
        self.assertIs(C.canonicalise, __import__("bim.connectors").connectors.canonicalise)   # one function

    def test_the_port_domain_decides_a_3_5_mm_male(self):
        self.assertEqual(part("3.5 mm male")["ports"][0]["connector"], "TRS-3.5-M")
        self.assertEqual(part("3.5 mm male", domain="rf")["ports"][0]["connector"], "COAX-APC-3.5-M")
        self.assertEqual(part("3.5 mm female", domain="rf")["ports"][0]["connector"], "COAX-APC-3.5-F")
        combo = "N-type female (FSV3004/3007/3013); 3.5 mm male (FSV3030); 2.92 mm male (FSV3044)"
        self.assertEqual(part(combo, domain="rf")["ports"][0]["connector"], "COAX-N-F / COAX-APC-3.5-M / COAX-APC-2.92-M")

    def test_a_row_a_domain_blind_pass_rewrote_is_read_again_on_its_domain(self):
        p = raw("TRS-3.5-M", domain="rf")
        p["ports"][0]["connector_as_declared"] = "3.5 mm male"
        row = P.normalise(p)["ports"][0]
        self.assertEqual((row["connector"], row["connector_as_declared"]), ("COAX-APC-3.5-M", "3.5 mm male"))
        p["ports"][0]["domain"] = "audio"   # on an audio port the TRS jack stays
        self.assertEqual(P.normalise(p)["ports"][0]["connector"], "TRS-3.5-M")
        q = raw("COAX-SMA-F", domain="rf")   # an id someone chose over the declared words is theirs
        q["ports"][0]["connector_as_declared"] = "3.5 mm male"
        self.assertEqual(P.normalise(q)["ports"][0]["connector"], "COAX-SMA-F")

    def test_an_adapter_is_two_connectors_in_a_combo(self):
        self.assertEqual(part("3-pin WE/XLR Adapter")["ports"][0]["connector"], "WE-4069 / XLR3")
        self.assertEqual(part("RCA terminal block / XLR adapter")["ports"][0]["connector"], "SCREW-TERMINAL / XLR3")
        self.assertEqual(part("XLR pigtail / RCA screw terminal")["ports"][0]["connector"], "XLR3 / SCREW-TERMINAL")

    def test_library_save_stores_the_canonical_id(self):
        from bim.store import Library
        with tempfile.TemporaryDirectory() as d:
            lib = Library(Path(d))
            saved = lib.save(raw("3-pin XLR male", "3.5 mm male"))
            on_disk = json.loads((Path(d) / "acme" / "box-1.bim.json").read_text("utf-8"))
            for p in (saved, on_disk):
                self.assertEqual([r["connector"] for r in p["ports"]], ["XLR3-M", "TRS-3.5-M"])
                self.assertEqual(p["ports"][0]["connector_as_declared"], "3-pin XLR male")


class UserDefined(unittest.TestCase):
    """A USERDEFINED type needs its word (ifc_block.problems): normalise derives it as ifc.type_for does."""

    def test_normalise_fills_element_type_and_a_resave_passes(self):
        p = {"maker": "acme", "manufacturer": "ACME", "model": "Analyser", "id": "acme/analyser",
             "category": "Test & Measurement", "class": "Audio Analyzer",
             "ext": {"ifc": {"entity": "IfcFlowInstrument", "predefined_type": "USERDEFINED"}}}
        n = P.normalise(p)
        self.assertEqual(n["ifc"]["element_type"], "Audio Analyzer")
        self.assertEqual(list(n["ifc"])[:3], ["entity", "predefined_type", "element_type"])
        self.assertEqual(P.problems(n), [])
        self.assertEqual(ifc.type_for(n)["element_type"], ifc.type_for(p)["element_type"])   # the twin's word
        bare = copy.deepcopy(n)
        bare["ifc"].pop("element_type")
        self.assertEqual(ifc.build(n), ifc.build(bare))   # the derived word is the twin's own: no twin moves
        self.assertEqual(P.normalise(n), n)
        no_class = dict(p, **{"class": ""})
        self.assertEqual(P.normalise(no_class)["ifc"]["element_type"], "Test & Measurement")
        own = dict(p, ext={"ifc": {"entity": "IfcFlowInstrument", "predefined_type": "USERDEFINED", "element_type": "APx"}})
        self.assertEqual(P.normalise(own)["ifc"]["element_type"], "APx")   # a part's own word stays

    @unittest.skipUnless(LIBRARY.is_dir(), "no library checkout")
    def test_every_library_part_normalises_to_a_savable_part(self):
        bad = []
        for f in glob.glob(str(LIBRARY / "*" / "*.bim.json")):
            n = P.normalise(json.loads(Path(f).read_text("utf-8")))
            if any("element_type" in x for x in P.problems(n)):
                bad.append(n["id"])
        self.assertEqual(bad, [])


class Warnings(unittest.TestCase):
    def test_an_unmapped_connector_is_a_warning_not_a_save_blocker(self):
        p = part("XLR3-M", "Weird Thing")
        self.assertEqual(P.problems(p), [])
        w = P.warnings(p)
        self.assertEqual(len(w), 1)
        self.assertIn("ports[1].connector 'Weird Thing'", w[0])
        self.assertEqual(P.warnings(part("XLR3-M", "BNC female / RJ45")), [])

    def test_a_spelling_that_resolves_but_is_not_the_id_is_a_warning(self):
        w = P.warnings(raw("3-pin XLR male", "Weird Thing", "XLR3-M"))
        self.assertEqual(len(w), 2)
        self.assertIn("ports[0].connector '3-pin XLR male' is not the canonical id: it is 'XLR3-M'", w[0])
        self.assertIn("ports[1].connector 'Weird Thing'", w[1])
        self.assertIn("'COAX-APC-3.5-M'", P.warnings(raw("3.5 mm male", domain="rf"))[0])
        self.assertEqual(P.warnings(P.normalise(raw("3-pin XLR male"))), [])


class Twin(unittest.TestCase):
    def test_connector_as_declared_rides_in_apk_terminal_and_comes_back(self):
        p = part("3-pin XLR male", "BNC female / RJ45")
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
        p = part("3-pin XLR male", "BNC female / RJ45")
        f = ifcopenshell.file.from_string(ifc.build(p))
        log = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(f, log, express_rules=True)
        self.assertEqual(log.statements, [])
        self.assertEqual(oracle.pset_problems(f), [])


if __name__ == "__main__":
    unittest.main()
