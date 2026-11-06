# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The IFC oracle over a fixed corpus (ROAD-3579 / bim-core-1; the part as an IFC type: ROAD-3580).

  cd SRC && python3 -m unittest tests.test_ifc_oracle -v

Needs IfcOpenShell + ifctester + pytest (pip install -r tests/requirements-test.txt; pytest because
IfcOpenShell's EXPRESS-rule executor imports it). Without them every test here skips, so the
standard-library server tests still run bare. The whole-library run is tools/ifc/census.py.

Each corpus part, built by bim/ifc.py, must have: 0 statements from ifcopenshell.validate with EXPRESS
rules; every Pset_/Qto_ in the IFC4X3 templates and applicable to its entity, each property of the
template's IfcProperty class and measure; every other set named APK_* and declared in apk_psets.py;
the part written as ONE type object declared in an IfcProjectLibrary, with one port per terminal nested
on it; every IDS specification in tools/ifc/apk-av.ids passing, except where the part itself does not
state the fact a specification asks for (DATA_GAPS: there the IDS must fail exactly when the JSON lacks
it, so a writer that drops a fact it was given still fails); and two builds byte-identical.
"""
import copy
import json
import re
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import ifc, ifc_block, part as P, port_signal  # noqa: E402
from bim.data import ifc_vocab as V  # noqa: E402

try:
    import oracle  # noqa: E402  (tools/ifc/oracle.py; imports ifcopenshell)
    import ifctester  # noqa: E402,F401
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    import ifcopenshell.util.element  # noqa: E402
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

# A part that states every fact apk-av.ids asks for (and levels / impedances with their units), so each
# specification is seen to PASS on a type, not only to fail where the library has gaps.
FULL = {
    "maker": "apk-audio", "manufacturer": "APK.audio", "model": "Oracle Fixture DSP", "id": "apk-audio/oracle-fixture-dsp",
    "category": "Audio", "class": "DSP", "part_number": "OF-1",
    "physical": {"rack_units": 1, "width_mm": 482.6, "depth_mm": 300, "weight_kg": 4.2},
    "power": {"watts": 60, "voltage_v": "100-240", "current_a": 1.5},
    "ports": [
        {"group": "MIC/LINE IN", "side": "input", "domain": "audio", "connector": "XLR3-F", "count": 8,
         "input_impedance_ohm": 2000, "nominal_level": {"value": 4, "unit": "dBu"}, "maximum_level": {"value": 24, "unit": "dBu"}},
        {"group": "LINE OUT", "side": "output", "domain": "audio", "connector": "XLR3-M", "count": 2, "labels": ["L", "R"],
         "source_impedance_ohm": 50, "nominal_level": {"value": -10, "unit": "dBV"}},
        {"group": "LAN", "side": "connection", "domain": "network", "connector": "etherCON", "protocols": ["Dante", "AES67", "PTPv2"]},
        {"group": "AC IN", "side": "supply", "domain": "power", "connector": "IEC C14"},
        {"group": "GPIO", "side": "connection", "domain": "control", "connector": "Phoenix 5-pin", "pinout": ["1", "2", "3", "4", "Gnd"]},
        {"group": "CHASSIS GND", "side": "connection", "domain": "power", "connector": "screw"},
    ],
}

# library id -> why it is in the corpus. Pinned (not searched) so the run is fast and the same every
# time; test_corpus_is_what_it_says fails if a pinned part moves category or disappears.
CORPUS = {
    "keithley/2400": ("Test & Measurement", "audit part: terminals all on one side; ext.ifc IfcFlowInstrument"),
    "ward-beck-systems/l2042": ("Audio", "declared console, 17 port rows / 183 terminals; ext.ifc IfcAudioVisualAppliance"),
    "keysight/3235": ("Infrastructure", "ext.ifc IfcElementAssembly"),
    "keysight/66102a": ("Test & Measurement", "ext.ifc IfcElectricGenerator"),
    "keysight/34401a": ("Test & Measurement", "ext.ifc VOLTMETER, retired to VOLTMETER_RMS (owner decision 3)"),
    "adc/adc-0014": ("Infrastructure", "patch panel: IfcDistributionBoardType DISTRIBUTIONFRAME, 48 terminals expanded"),
    "acoustical-fulfillment/perf-panel-2-125": ("Infrastructure", "IfcFurnitureType (mandatory AssemblyPlace)"),
    "panduit/fce1u": ("Accessories", "IfcCableSegmentType"),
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
NOT_PHYSICAL = "protocol/appletv"  # mapping.json entity null: no IFC type is written
OTHER = "Other"  # no declared part exists in Other; its first part (any stage) stands in

# apk-av.ids specifications the writer satisfies wherever the PART states the fact, and that fail only
# where it does not (a port row with no connector, a network port that lists no protocols, a powered type
# whose voltage or heat is not stated). For these the test asserts IDS pass == "the JSON states it",
# computed from the part, not from the file. Every other specification must simply pass.
def _type(part):
    return ifc.type_for({**part, "ifc": ifc_block.derive(part)[0]})


def _rows(part, systems):
    """(row, terminal name) for every terminal whose IfcDistributionPort SystemType is in `systems`
    (none for a part that is not a physical element: no type, so no ports, are written for it)."""
    if _type(part)["entity"] is None:
        return
    m = V.mapping()["port"]
    earth = re.compile(m["earthing"]["match"], re.I)
    for i, row in enumerate(part.get("ports") or []):
        for name, _ in ifc.terminals(row, i):
            is_earth = earth.search(name or "") or earth.search(row.get("group") or "")
            system = m["earthing"]["system"] if is_earth else m["system"].get(row.get("domain", "signal"), "SIGNAL")
            if system in systems:
                yield row, name


def _states_ratings(part):
    if _type(part)["entity"] not in ("IfcAudioVisualApplianceType", "IfcCommunicationsApplianceType"):
        return True
    elec = (ifc_block.derive(part)[0].get("psets") or {}).get("Pset_ElectricalDeviceCommon") or {}
    return "RatedVoltage" in elec and "HeatDissipation" in elec


def _names_connectors(systems):
    return lambda part: all(V.resolve_connectors(row.get("connector")) for row, _ in _rows(part, systems))


def _states_board_rating(part):
    if _type(part)["entity"] != "IfcElectricDistributionBoardType":
        return True
    elec = (ifc_block.derive(part)[0].get("psets") or {}).get("Pset_ElectricalDeviceCommon") or {}
    return "RatedCurrent" in elec and "NumberOfPoles" in elec


def _states_breaking_capacity(part):
    t = _type(part)
    if (t["entity"], t["predefined"]) != ("IfcProtectiveDeviceType", "CIRCUITBREAKER"):
        return True
    return "ICU60947" in ((ifc_block.derive(part)[0].get("psets") or {}).get("Pset_ProtectiveDeviceTypeCircuitBreaker") or {})


DATA_GAPS = {
    "Distribution boards carry their rating": _states_board_rating,
    "Circuit breakers carry breaking capacity": _states_breaking_capacity,
    "Powered AV types carry their electrical ratings and heat": _states_ratings,
    "Mains power ports name their connector": _names_connectors({"ELECTRICAL"}),
    "Audio, control and data terminals name their connector": _names_connectors({"AUDIOVISUAL", "CONTROL", "DATA"}),
    "Network ports list their protocols":   # its own list, or a signal-formats id its words are exactly
        lambda part: all(port_signal.protocols(row, "DATA") for row, _ in _rows(part, {"DATA"})),
}

# the DATA_GAPS specifications FULL is written to pass (it is a DSP: no board, no breaker)
FULL_STATES = ("Powered AV types carry their electrical ratings and heat", "Mains power ports name their connector",
               "Audio, control and data terminals name their connector", "Network ports list their protocols")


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
    out = [("CORE fixture", P.normalise(copy.deepcopy(CORE))), ("FULL fixture", P.normalise(copy.deepcopy(FULL)))]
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
        self.assertGreaterEqual(len(self.parts), len(CORPUS) + 3)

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
        failed, gaps = [], {name: [0, 0] for name in DATA_GAPS}
        parts = dict(self.parts)
        for label, f in self.model.items():
            for name, passed, applicable, reasons in oracle.ids_results(f):
                if name in DATA_GAPS:
                    states = DATA_GAPS[name](parts[label])
                    gaps[name][0 if passed else 1] += 1
                    if passed != states:
                        failed.append("%s / %s: IDS %s but the part %s the fact; %s" % (
                            label, name, "passes" if passed else "fails", "states" if states else "does not state", reasons))
                elif not passed:
                    failed.append("%s / %s: %d applicable; %s" % (label, name, applicable, reasons))
        self.assertEqual([], failed)
        for name, (ok, gap) in gaps.items():
            with self.subTest(spec=name):
                if name in FULL_STATES:
                    self.assertGreater(ok, 0, "%s passes on no corpus file: the FULL fixture should" % name)

    def test_full_fixture_passes_every_ids_specification(self):
        bad = [(n, r) for n, ok, _, r in oracle.ids_results(self.model["FULL fixture"]) if not ok]
        self.assertEqual([], bad)

    def test_part_is_one_type_declared_in_a_library(self):
        for label, part in self.parts:
            with self.subTest(part=label):
                f = self.model[label]
                frames = [r.RelatedObjects for r in f.by_type("IfcRelAggregates") if r.RelatingObject.is_a("IfcTypeObject")]
                frames = {x.id() for objs in frames for x in objs}
                types = [x for x in f.by_type("IfcTypeObject") if x.id() not in frames]   # a rack's frame is its own
                self.assertEqual(1, len(types))
                t = types[0]
                self.assertEqual(t.GlobalId, ifc.guid("part", part["id"]))
                self.assertEqual(t.Tag, part["id"])
                want = _type(part)
                self.assertEqual((t.is_a(), t.PredefinedType), (want["entity"], want["predefined"]))
                if t.PredefinedType == "USERDEFINED":
                    self.assertTrue(t.ElementType)
                lib = [r.RelatingContext for r in f.by_type("IfcRelDeclares") if t in r.RelatedDefinitions]
                self.assertEqual(["IfcProjectLibrary"], [x.is_a() for x in lib])
                self.assertTrue(any(lib[0] in r.RelatedDefinitions and r.RelatingContext.is_a("IfcProject")
                                    for r in f.by_type("IfcRelDeclares")))
                # no occurrence: the only products are the ports, every one nested on the type
                self.assertEqual(0, len(f.by_type("IfcElement")))
                ports = f.by_type("IfcDistributionPort")
                terminals = sum(len(ifc.terminals(r, i)) for i, r in enumerate(part.get("ports") or []))
                self.assertEqual(terminals, len(ports))
                nested = {p for r in f.by_type("IfcRelNests") if r.RelatingObject == t for p in r.RelatedObjects}
                self.assertEqual(set(ports), nested)
                self.assertEqual(len(ports), len({p.GlobalId for p in ports}))
                for p in ports:
                    pn = ifcopenshell.util.element.get_pset(p, "Pset_DistributionPortCommon", "PortNumber")
                    self.assertIsInstance(pn, int)

    def test_acceptance_parts(self):
        """ROAD-3580: the console is one Mixing Console type with 183 ports; the SMU is an instrument type;
        a retired VOLTMETER is VOLTMETER_RMS."""
        console = self.model["ward-beck-systems/l2042"]
        (t,) = console.by_type("IfcTypeObject")
        self.assertEqual((t.is_a(), t.PredefinedType, t.ElementType), ("IfcAudioVisualApplianceType", "USERDEFINED", "Mixing Console"))
        self.assertEqual(183, len(console.by_type("IfcDistributionPort")))
        mic = [p for p in console.by_type("IfcDistributionPort") if p.Name == "CH7 MIC A"]
        self.assertEqual(1, len(mic))
        self.assertEqual(7, ifcopenshell.util.element.get_pset(mic[0], "Pset_DistributionPortCommon", "PortNumber"))
        self.assertEqual("MIC A", ifcopenshell.util.element.get_pset(mic[0], "APK_Terminal", "Group"))
        elec = ifcopenshell.util.element.get_pset(t, "Pset_ElectricalDeviceCommon")
        self.assertEqual((105.0, 125.0), (elec["RatedVoltage"]["LowerBoundValue"], elec["RatedVoltage"]["UpperBoundValue"]))
        self.assertEqual(300.0, ifcopenshell.util.element.get_pset(t, "APK_AVDevice", "ApparentPower"))
        tally = [p for p in console.by_type("IfcDistributionPort") if p.Name == "LINE TALLY"]
        self.assertEqual(["M1", "OFF", "M2", "COMMON"], ifcopenshell.util.element.get_pset(tally[0], "APK_Terminal", "Pinout"))
        (smu,) = self.model["keithley/2400"].by_type("IfcTypeObject")
        self.assertEqual(smu.is_a(), "IfcFlowInstrumentType")
        (dmm,) = self.model["keysight/34401a"].by_type("IfcTypeObject")
        self.assertEqual((dmm.is_a(), dmm.PredefinedType), ("IfcFlowInstrumentType", "VOLTMETER_RMS"))

    def test_units_and_levels(self):
        f = self.model["FULL fixture"]
        (ua,) = f.by_type("IfcUnitAssignment")
        si = {(u.UnitType, u.Prefix, u.Name) for u in ua.Units}
        self.assertEqual(si, {("LENGTHUNIT", "MILLI", "METRE"), ("MASSUNIT", "KILO", "GRAM"), ("POWERUNIT", None, "WATT"),
                              ("ELECTRICVOLTAGEUNIT", None, "VOLT"), ("ELECTRICCURRENTUNIT", None, "AMPERE"),
                              ("FREQUENCYUNIT", None, "HERTZ"), ("ELECTRICRESISTANCEUNIT", None, "OHM")})
        cdu = {u.Name: u.UnitType for u in f.by_type("IfcContextDependentUnit")}
        self.assertEqual(cdu, {"Vpp": "ELECTRICVOLTAGEUNIT", "Vpk": "ELECTRICVOLTAGEUNIT", "dBm": "USERDEFINED",
                               "dBu": "USERDEFINED", "dBV": "USERDEFINED"})
        lv = [p for p in f.by_type("IfcPropertySingleValue") if p.Name == "NominalLevel"]
        self.assertEqual(sorted((p.NominalValue.wrappedValue, p.Unit.Name) for p in lv), [(-10.0, "dBV"), (4.0, "dBu")])
        (t,) = f.by_type("IfcTypeObject")
        q = ifcopenshell.util.element.get_pset(t, "Qto_AudioVisualApplianceBaseQuantities", "GrossWeight")
        self.assertEqual(4.2, q)
        self.assertTrue(t.RepresentationMaps)
        ac = [p for p in f.by_type("IfcDistributionPort") if p.Name == "AC IN"][0]
        cab = ifcopenshell.util.element.get_pset(ac, "Pset_DistributionPortTypeCable")
        self.assertEqual((cab["ElectricalConnectionType"], cab["ConnectionGender"]), (["ACPLUG"], ["MALE"]))
        gnd = [p for p in f.by_type("IfcDistributionPort") if p.Name == "CHASSIS GND"][0]
        self.assertEqual((gnd.SystemType, gnd.FlowDirection), ("EARTHING", "SOURCEANDSINK"))

    def test_not_a_physical_element_is_an_empty_library(self):
        """A protocol / software part (mapping entity null) declares no type, and is still a valid file."""
        part = _load(NOT_PHYSICAL)
        self.assertIsNone(_type(part)["entity"])
        f = oracle.open_text(ifc.build(part))
        self.assertEqual([], [x.get("message") for x in oracle.statements(f, express_rules=True)])
        self.assertEqual(0, len(f.by_type("IfcTypeObject")))
        self.assertEqual(part["id"], ifcopenshell.util.element.get_pset(f.by_type("IfcProjectLibrary")[0], "APK_Part", "PartId"))

    def test_data_gap_names_are_real(self):
        """A renamed IDS specification must not silently drop out of DATA_GAPS."""
        names = {row[0] for row in oracle.ids_results(next(iter(self.model.values())))}
        self.assertLessEqual(set(DATA_GAPS), names)

    def test_two_builds_are_byte_identical(self):
        for label, part in self.parts:
            with self.subTest(part=label):
                again = ifc.build(json.loads(json.dumps(part)))
                self.assertEqual(self.text[label].encode("utf-8"), again.encode("utf-8"))


@unittest.skipUnless(LIBRARY.is_dir() and any(LIBRARY.glob("*/*.bim.json")), "SRC/library (nested repo) is not checked out")
class StoredTwins(unittest.TestCase):
    """Owner decision 1: every committed part has its <model>.ifc twin, byte-equal to ifc.build(<the JSON>)
    (tools/ifc/write_twins.py --check). Standard library only, so it runs without IfcOpenShell too."""

    def test_every_twin_is_current(self):
        import io
        from contextlib import redirect_stdout
        import write_twins
        out = io.StringIO()
        with redirect_stdout(out):
            code = write_twins.main(["--library", str(LIBRARY), "--check"])
        self.assertEqual(0, code, "stale IFC twins — run SRC/tools/ifc/write_twins.py and commit the library:\n"
                         + out.getvalue()[:3000])


if __name__ == "__main__":
    unittest.main()
