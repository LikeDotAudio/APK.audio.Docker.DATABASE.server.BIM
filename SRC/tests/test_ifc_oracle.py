# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The IFC oracle over a fixed corpus (ROAD-3579 / bim-core-1).

  cd SRC && python3 -m unittest tests.test_ifc_oracle -v

Needs IfcOpenShell + ifctester + pytest (pip install -r tests/requirements-test.txt; pytest because
IfcOpenShell's EXPRESS-rule executor imports it). Without them every test here skips, so the
standard-library server tests still run bare. The whole-library run is tools/ifc/census.py.

Each corpus part, built by bim/ifc.py, must have: 0 statements from ifcopenshell.validate with EXPRESS
rules; every Pset_/Qto_ in the IFC4X3 templates and applicable to its entity, each property of the
template's IfcProperty class and measure; every other set named APK_*; every IDS specification in
tools/ifc/apk-av.ids passing (the ones that need a later delta are skipped by name, see IDS_LATER);
and two builds byte-identical.
"""
import copy
import json
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import ifc, part as P  # noqa: E402

try:
    import oracle  # noqa: E402  (tools/ifc/oracle.py; imports ifcopenshell)
    import ifctester  # noqa: E402,F401
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    MISSING = None
except ImportError as e:  # stdlib-only environment: skip, never fail
    oracle, MISSING = None, str(e)

LIBRARY = SRC / "library"

# The audit's DSP fixture (tests/test_bim.py CORE), with a width so the body solid is written too.
CORE = {
    "maker": "qsc", "manufacturer": "QSC", "model": "Core 110f", "id": "qsc/core-110f",
    "category": "Audio", "physical": {"rack_units": 1, "depth_mm": 350, "width_mm": 482.6},
    "power": {"watts": 40},
    "ports": [{"group": "Mic/Line In", "side": "input", "connector": "Phoenix 3-pin", "domain": "audio", "count": 8},
              {"group": "LAN A", "side": "connection", "connector": "RJ45", "domain": "network", "count": 1}],
}

# library id -> why it is in the corpus. Pinned (not searched) so the run is fast and the same every
# time; test_corpus_is_what_it_says fails if a pinned part moves category or disappears.
CORPUS = {
    "keithley/2400": ("Test & Measurement", "audit part: terminals all on one side; ext.ifc IfcFlowInstrument"),
    "ward-beck-systems/l2042": ("Audio", "declared console, 17 port rows / 183 terminals; ext.ifc IfcAudioVisualAppliance"),
    "keysight/3235": ("Infrastructure", "ext.ifc IfcElementAssembly"),
    "keysight/66102a": ("Test & Measurement", "ext.ifc IfcElectricGenerator"),
    "gator-cases/g-tour-shk12-ca": ("Accessories", "first declared Accessories part (IfcBuildingElementProxy)"),
    "apk-audio/ai-8-dante": ("Audio", "first declared Audio part"),
    "apple/a1625": ("Computing", "first declared Computing part"),
    "allen-and-heath-usa/ahm-64": ("Control", "first declared Control part"),
    "ac-infinity/ai-cp2h": ("Infrastructure", "first declared Infrastructure part"),
    "12-gauge-microphones/green12": ("Microphones", "first declared Microphones part (predefined MICROPHONE)"),
    "apc/srtl5krm2ut": ("Network", "first declared Network part"),
    "apc/smt1500rm1uc": ("Power", "first declared Power part"),
    "audio-precision/portable-one-dual-domain": ("Test & Measurement", "first declared Test & Measurement part"),
    "amx/pr-0808": ("Video", "first declared Video part"),
}
OTHER = "Other"  # no declared part exists in Other; its first part (any stage) stands in

# apk-av.ids specifications that cannot pass on today's occurrence-only export. Each is skipped by
# name with the delta that makes it pass; everything else must pass now.
IDS_LATER = {
    "Every AV / comms / instrument type names its maker":
        "ROAD-3580: applies to *Type entities; parts are not written as IFC types yet (bim-core-4)",
    "Powered AV types carry their electrical ratings and heat":
        "ROAD-3580: applies to *Type entities, and RatedVoltage/HeatDissipation are written by bim-core-2/4",
    "Mains power ports name their connector":
        "ROAD-3579 bim-core-5: needs the closed connector vocabulary -> ElectricalConnectionType + ConnectionGender",
    "Audio, control and data terminals name their connector":
        "ROAD-3579 bim-core-5: needs the closed connector vocabulary -> ElectricalConnectionType",
    "Network ports list their protocols":
        "ROAD-3580: per-port Protocols (Pset_DistributionPortTypeCable) need the ports nested on the type",
}


def _load(pid):
    return json.loads((LIBRARY / (pid + ".bim.json")).read_text("utf-8"))


def _other_part():
    for maker in sorted(p for p in LIBRARY.iterdir() if p.is_dir() and not p.name.startswith(".")):
        for f in sorted(maker.glob("*.bim.json")):
            try:
                part = json.loads(f.read_text("utf-8"))
            except ValueError:
                continue
            if part.get("category") == OTHER:
                return part
    return None


def corpus():
    """[(label, part)] — the fixture first, then the pinned library parts."""
    out = [("CORE fixture", P.normalise(copy.deepcopy(CORE)))]
    out += [(pid, _load(pid)) for pid in CORPUS if (LIBRARY / (pid + ".bim.json")).is_file()]
    other = _other_part() if LIBRARY.is_dir() else None
    if other:
        out.append((other["id"] + " (Other)", other))
    return out


@unittest.skipIf(MISSING, "IfcOpenShell/ifctester/pytest not importable: %s" % MISSING)
class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = corpus()
        cls.text = {label: ifc.build(part) for label, part in cls.parts}
        cls.model = {label: oracle.open_text(t) for label, t in cls.text.items()}

    def test_corpus_is_what_it_says(self):
        self.assertTrue(LIBRARY.is_dir(), "SRC/library (nested repo) is not checked out")
        for pid, (category, why) in CORPUS.items():
            with self.subTest(pid=pid):
                self.assertTrue((LIBRARY / (pid + ".bim.json")).is_file(), "%s missing (%s)" % (pid, why))
                self.assertEqual(_load(pid).get("category"), category, why)
        cats = {p.get("category") for _, p in self.parts}
        library_cats = {"Accessories", "Audio", "Computing", "Control", "Infrastructure", "Microphones",
                        "Network", "Power", "Test & Measurement", "Video", OTHER}
        self.assertLessEqual(library_cats, cats, "one part per category")
        self.assertGreaterEqual(len(self.parts), len(CORPUS) + 2)

    def test_schema_is_ifc4x3_add2(self):
        for label, f in self.model.items():
            with self.subTest(part=label):
                self.assertEqual(f.schema_identifier, "IFC4X3_ADD2")
                self.assertIn("FILE_SCHEMA(('IFC4X3_ADD2'));", self.text[label])

    def test_zero_schema_and_express_rule_statements(self):
        for label, f in self.model.items():
            with self.subTest(part=label):
                got = oracle.statements(f, express_rules=True)
                self.assertEqual([], [s.get("message") for s in got][:10])

    def test_every_pset_is_iso_and_every_other_set_is_apk(self):
        for label, f in self.model.items():
            with self.subTest(part=label):
                self.assertEqual([], oracle.pset_problems(f))
                names = {p.Name for p in f.by_type("IfcPropertySet")}
                self.assertIn("Pset_ManufacturerTypeInformation", names)
                self.assertFalse([n for n in names if n.startswith("Pset_APK")], "Pset_ is reserved for ISO")

    def test_template_check_catches_what_it_should(self):
        """The oracle itself: a reserved-prefix set, a wrong measure and a wrong-entity Pset are each caught."""
        text = ifc.build(P.normalise(copy.deepcopy(CORE)))
        bad = (text.replace("'APK_Part'", "'Pset_APK_Part'")
                   .replace("IFCPROPERTYSINGLEVALUE('ModelReference',$,IFCLABEL(", "IFCPROPERTYSINGLEVALUE('ModelReference',$,IFCTEXT(")
                   .replace("'APK_Terminal'", "'MyTerminal'"))
        got = "\n".join(oracle.pset_problems(oracle.open_text(bad)))
        self.assertIn("Pset_APK_Part", got)
        self.assertIn("ModelReference: IfcText, template says IfcLabel", got)
        self.assertIn("MyTerminal: a set outside ISO must be named APK_*", got)
        wrong_entity = text.replace("'APK_Terminal'", "'Pset_ManufacturerTypeInformation'")
        self.assertIn("does not apply to IfcDistributionPort",
                      "\n".join(oracle.pset_problems(oracle.open_text(wrong_entity))))

    def test_ids(self):
        failed, later = [], {name: 0 for name in IDS_LATER}
        for label, f in self.model.items():
            for name, passed, applicable, reasons in oracle.ids_results(f):
                if name in IDS_LATER:
                    later[name] += passed
                elif not passed:
                    failed.append("%s / %s: %d applicable; %s" % (label, name, applicable, reasons))
        self.assertEqual([], failed)
        for name, reason in IDS_LATER.items():
            with self.subTest(spec=name):
                self.skipTest("%s (passes on %d of %d corpus files today)" % (reason, later[name], len(self.model)))

    def test_maker_on_every_occurrence_until_types(self):
        """Interim form of the IDS maker rule while parts are occurrences (ROAD-3580 moves it to the type)."""
        from ifctester import ids
        spec = ids.Ids(title="maker on the occurrence")
        sp = ids.Specification(name="maker", ifcVersion=["IFC4X3_ADD2"], minOccurs=1)
        sp.applicability.append(ids.Entity(name=ids.Restriction(options={"enumeration": [
            "IFCAUDIOVISUALAPPLIANCE", "IFCCOMMUNICATIONSAPPLIANCE", "IFCFLOWINSTRUMENT",
            "IFCELECTRICAPPLIANCE", "IFCBUILDINGELEMENTPROXY"]})))
        sp.requirements.append(ids.Property(propertySet="Pset_ManufacturerTypeInformation", baseName="Manufacturer",
                                            dataType="IFCLABEL", cardinality="required"))
        spec.specifications.append(sp)
        for label, f in self.model.items():
            with self.subTest(part=label):
                sp.reset_status()
                sp.validate(f)
                self.assertTrue(sp.status, [x for r in sp.requirements for x in r.failures][:3])

    def test_ids_later_names_are_real(self):
        """A renamed IDS specification must not silently drop out of IDS_LATER."""
        names = {row[0] for row in oracle.ids_results(next(iter(self.model.values())))}
        self.assertLessEqual(set(IDS_LATER), names)

    def test_two_builds_are_byte_identical(self):
        for label, part in self.parts:
            with self.subTest(part=label):
                again = ifc.build(json.loads(json.dumps(part)))
                self.assertEqual(self.text[label].encode("utf-8"), again.encode("utf-8"))

    def test_every_occurrence_is_typed(self):
        self.skipTest("ROAD-3580: the part is written as an occurrence only; IfcRelDefinesByType comes with the type rewrite")


if __name__ == "__main__":
    unittest.main()
