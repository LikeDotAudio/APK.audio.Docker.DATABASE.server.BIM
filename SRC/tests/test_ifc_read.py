# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""IFC IN (bim-core-7): the stdlib STEP reader and part_from_ifc.

  cd SRC && python3 -m unittest tests.test_ifc_read -v

1. The STEP reader is the Python twin of contracts/src/ifc/step.ts, held to the SAME vectors
   (contracts/vectors/ifc/): every part file round-trips byte-identically, and entity counts, ports
   per element, psets and IfcRelConnectsPorts agree with IfcOpenShell's reading (expected.json).
2. The round trip: normalise(part_from_ifc(ifc.build(p))) == ifc_read.carried(p) for the oracle
   corpus and a fixed 500-part library sample (every part when APK_IFC_READ_ALL=1). carried() takes
   away only what ifc.py does not write (ifc_read.CARRIED_GAPS); the fixtures CORE / FULL lose nothing
   but their connector spellings.
3. Foreign files: the IfcOpenShell prototypes (stadium, console) import as stub / declared parts into
   a temporary library (never the real one), and the PUT route saves one with its twin.
Standard library only (the IfcOpenShell cross-check skips without it).
"""
import copy
import json
import os
import random
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bim import ifc, ifc_read as R, part as P  # noqa: E402
from bim.server import Handler  # noqa: E402
from bim.store import Library  # noqa: E402
import test_ifc_oracle as O  # noqa: E402  (CORE, FULL, the pinned corpus; its IfcOpenShell imports are optional)

try:
    import ifcopenshell  # noqa: E402
    import ifcopenshell.util.element  # noqa: E402
except ImportError:
    ifcopenshell = None


def _find_vectors():
    for up in Path(__file__).resolve().parents:
        v = up / "contracts" / "vectors" / "ifc"
        if (v / "expected.json").is_file():
            return v
    return None


VECTORS = _find_vectors()
LIBRARY = SRC / "library"
SAMPLE = 500
SEED = 3579


def roundtrip(part):
    """(normalise(part_from_ifc(build(part))), carried(part)) for a normalised part."""
    return P.normalise(R.part_from_ifc(ifc.build(part))), R.carried(part)


@unittest.skipUnless(VECTORS, "contracts/vectors/ifc not found above this checkout")
class StepVectors(unittest.TestCase):
    """The same vectors contracts/src/ifc/ifc.test.ts reads."""

    @classmethod
    def setUpClass(cls):
        cls.expected = json.loads((VECTORS / "expected.json").read_text("utf-8"))

    def test_part_files_round_trip_byte_identically(self):
        files = sorted((VECTORS / "parts").glob("*.ifc"))
        self.assertGreaterEqual(len(files), 10)
        for fn in files:
            text = fn.read_text("utf-8")
            f = R.parse_step(text)
            self.assertEqual(R.write_step(f), text, fn.name)
            o = self.expected["parts/" + fn.name]
            self.assertEqual(len(f.entities), o["entities"], fn.name)
            self.assertEqual(R.schema_of(f), o["schema"])

    def test_reader_agrees_with_ifcopenshell(self):
        for name, o in self.expected.items():
            with self.subTest(name):
                f = R.parse_step((VECTORS / name).read_text("utf-8"))
                self.assertEqual(len(f.entities), o["entities"])
                counts = {}
                for e in f.entities:
                    counts[e.type] = counts.get(e.type, 0) + 1
                self.assertEqual(counts, o["counts"])
                total = 0
                for eid, el in o["elements"].items():
                    e = f.by_id[int(eid)]
                    self.assertEqual(e.type, el["type"])
                    self.assertEqual(sorted(p.id for p in R.ports(f, e)), el["ports"])
                    total += len(el["ports"])
                    mine = R.get_psets(f, e)
                    want = copy.deepcopy(el["psets"])
                    for ps, props in want.items():   # bounded values: IfcOpenShell gives a ref dict; presence only
                        for k, v in props.items():
                            if isinstance(v, dict) and v.get("type") == "IfcPropertyBoundedValue":
                                self.assertIsInstance(mine.get(ps, {}).get(k), dict, f"{ps}.{k}")
                                props[k] = mine[ps][k]
                    self.assertEqual(mine, want, f"psets of #{eid}")
                self.assertEqual(sum(len(R.ports(f, e)) for e in f.entities), total)
                conns = sorted([c["relating"].id, c["related"].id, c["realizing"].id if c["realizing"] else None]
                               for c in R.connections(f))
                self.assertEqual(conns, o["connections"])
                self.assertEqual(R.parse_step(R.write_step(f)).entities, f.entities)

    def test_detail_mode_carries_the_unit(self):
        f = R.parse_step((VECTORS / "stadium.ifc").read_text("utf-8"))
        measured = [p for e in f.entities if R.ports(f, e)
                    for ps in R.get_psets(f, e, detail=True).values() for p in ps.values() if p.get("measure")]
        self.assertTrue(measured)


class StepReader(unittest.TestCase):
    def test_values(self):
        text = ("ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4X3_ADD2'));\nENDSEC;\nDATA;\n"
                "#1=IFCX('it''s \\X2\\00E9\\X0\\ \\X4\\0001F39B\\X0\\ \\\\ \\S\\i',12,-3,1.,0.5,1.E-05,.SINK.,#1,$,*,"
                "(1,(2)),IFCLABEL('x'),\"0FF\") /* a comment */;\n"
                "#2=(IFCA()IFCB(.T.));\nENDSEC;\nEND-ISO-10303-21;\n")
        f = R.parse_step(text)
        a = f.by_id[1].args
        self.assertEqual(a[0], "it's é \U0001F39B \\ é")
        self.assertEqual(a[1:3], [12, -3])
        self.assertEqual([x.raw for x in a[3:6]], ["1.", "0.5", "1.E-05"])
        self.assertEqual(a[6], R.Enum("SINK"))
        self.assertEqual(a[7], R.Ref(1))
        self.assertIsNone(a[8])
        self.assertIs(a[9], R.DERIVED)
        self.assertEqual(a[10], [1, [2]])
        self.assertEqual(a[11], R.Typed("IFCLABEL", "x"))
        self.assertEqual(a[12], R.Binary("0FF"))
        self.assertEqual([p.type for p in f.by_id[2].complex], ["IFCA", "IFCB"])
        self.assertEqual(R.schema_of(f), "IFC4X3_ADD2")
        self.assertEqual(R.parse_step(R.write_step(f)).entities, f.entities)

    def test_malformed_files_name_the_line(self):
        with self.assertRaisesRegex(R.StepError, "line 5"):
            R.parse_step("ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n#1=IFCX(;\nENDSEC;\nEND-ISO-10303-21;")
        with self.assertRaisesRegex(R.StepError, "duplicate"):
            R.parse_step("ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n#1=A();#1=B();\nENDSEC;\nEND-ISO-10303-21;")
        with self.assertRaises(R.StepError):
            R.parse_step("not a step file")
        with self.assertRaises(R.StepError):
            R.parse_step("ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n#1=IFCX('open);\nENDSEC;\nEND-ISO-10303-21;")

    def test_encode_string_is_the_writers(self):
        for text in ("plain", "it's", "back\\slash", "café — Ω", "\U0001F39B️", "tab\there"):
            self.assertEqual(R.encode_string(text), ifc.s(text), text)
            self.assertEqual(R.parse_step("ISO-10303-21;HEADER;ENDSEC;DATA;#1=X(%s);ENDSEC;END-ISO-10303-21;"
                                          % ifc.s(text)).by_id[1].args[0], text)


class RoundTrip(unittest.TestCase):
    """Everything ifc.py writes comes back. (The fixtures' single-terminal GPIO pinout comes back as its labels:
    ifc.py writes both as the one Pinout.)"""

    def check(self, label, part):
        got, want = roundtrip(part)
        if got != want:
            diff = {k: (want.get(k), got.get(k)) for k in set(want) | set(got) if want.get(k) != got.get(k)}
            self.fail("%s: %s" % (label, json.dumps(diff, ensure_ascii=False, default=str)[:3000]))

    def test_fixtures_lose_nothing_but_spellings(self):
        for label, part, spelt in (("CORE", O.CORE, set()), ("FULL", O.FULL, {"pinout"})):
            n = P.normalise(copy.deepcopy(part))
            self.check(label, n)
            self.assertLessEqual(set(R.gaps(n)), {"native", "connector_spelling"} | spelt, label)
        got = P.normalise(R.part_from_ifc(ifc.build(P.normalise(copy.deepcopy(O.FULL)))))
        rows = {r["group"]: r for r in got["ports"]}
        self.assertEqual(got["power"], {"watts": 60, "btu_hr": 205, "voltage_v": "100-240", "current_a": 1.5})
        self.assertEqual(got["physical"]["weight_kg"], 4.2)
        self.assertEqual(rows["MIC/LINE IN"]["count"], 8)
        self.assertEqual(rows["MIC/LINE IN"]["nominal_level"], {"value": 4, "unit": "dBu"})
        self.assertEqual(rows["LINE OUT"]["labels"], ["L", "R"])
        self.assertEqual(rows["LINE OUT"]["nominal_level"], {"value": -10, "unit": "dBV"})
        self.assertEqual(rows["LAN"]["protocols"], ["Dante", "AES67", "PTPv2"])
        self.assertEqual(rows["GPIO"]["labels"], ["1", "2", "3", "4", "Gnd"])   # one terminal: its contacts
        self.assertEqual(rows["AC IN"]["connector"], "IEC-C14")

    def test_the_oracle_corpus(self):
        corpus = O.corpus()
        self.assertGreater(len(corpus), 2)
        for label, part in corpus:
            self.check(label, P.normalise(part))

    def test_symbols_past_the_bmp_come_back(self):
        n = P.normalise({**copy.deepcopy(O.CORE), "symbol": "\U0001F39B️", "description": "A — é ' \\"})
        got = P.normalise(R.part_from_ifc(ifc.build(n)))
        self.assertEqual((got["symbol"], got["description"]), (n["symbol"], n["description"]))

    def test_the_ifc_block_comes_back(self):
        part = P.normalise({**copy.deepcopy(O.CORE), "class": "DMM", "category": "Test & Measurement",
                            "ifc": {"entity": "IfcFlowInstrumentType", "predefined_type": "AMMETER",
                                    "psets": {"Pset_ElectricalDeviceCommon": {"RatedVoltage": {"value": 2, "unit": "Vpp"}}}}})
        got = P.normalise(R.part_from_ifc(ifc.build(part)))
        self.assertEqual((got["ifc"]["entity"], got["ifc"]["predefined_type"]), ("IfcFlowInstrumentType", "AMMETER"))
        self.check("AMMETER", part)

    @unittest.skipUnless(LIBRARY.is_dir(), "no library checkout")
    def test_library_sample(self):
        files = sorted(LIBRARY.glob("*/*.bim.json"))
        if os.environ.get("APK_IFC_READ_ALL") != "1" and len(files) > SAMPLE:
            files = random.Random(SEED).sample(files, SAMPLE)
        passed, fails, exact = 0, [], 0
        for fn in files:
            n = P.normalise(json.loads(fn.read_text("utf-8")))
            got, want = roundtrip(n)
            if got == want:
                passed += 1
                exact += set(R.gaps(n)) <= {"native"}
            else:
                fails.append(n["id"])
        sys.stderr.write("\n  ifc_read round trip: %d of %d library parts (%d with nothing but native-only keys "
                         "outside the IFC)\n" % (passed, len(files), exact))
        self.assertEqual(fails, [])

    def test_not_a_physical_element(self):
        part = P.normalise({"maker": "protocol", "manufacturer": "Protocol", "model": "AppleTV", "id": "protocol/appletv",
                            "category": "Network", "class": "protocol", "symbol": "x"})
        got = P.normalise(R.part_from_ifc(ifc.build(part)))
        self.assertEqual(got, R.carried(part))
        self.assertIn("not_physical", R.gaps(part))
        self.assertEqual((got["id"], got["class"]), ("protocol/appletv", "protocol"))


@unittest.skipUnless(ifcopenshell, "IfcOpenShell not importable")
class AgainstIfcOpenShell(unittest.TestCase):
    def test_psets_and_ports_of_a_built_type(self):
        for part in (O.CORE, O.FULL):
            text = ifc.build(P.normalise(copy.deepcopy(part)))
            f = R.parse_step(text)
            g = ifcopenshell.file.from_string(text)
            for t in [e for e in f.entities if R.is_type_object(e.type)]:
                theirs = ifcopenshell.util.element.get_psets(g.by_id(t.id))
                mine = R.get_psets(f, t)
                for ps, props in theirs.items():
                    for k, v in props.items():
                        if k == "id":
                            continue
                        if isinstance(v, dict):   # bounded: compare the bounds
                            self.assertEqual(mine[ps][k]["UpperBoundValue"], v.get("UpperBoundValue"))
                            continue
                        self.assertEqual(mine[ps][k], v, f"{ps}.{k}")
                nested = [p.id for p in R.ports(f, t)]
                theirs_ports = [p.id() for rel in g.by_id(t.id).IsNestedBy for p in rel.RelatedObjects]
                self.assertEqual(nested, theirs_ports)


@unittest.skipUnless(VECTORS, "contracts/vectors/ifc not found above this checkout")
class ForeignFiles(unittest.TestCase):
    """The IfcOpenShell prototypes' output (tools/ifc/prototypes: stadium_sample.py, console_sample.py)."""

    def test_prototypes_import_into_a_temp_library(self):
        with tempfile.TemporaryDirectory() as root:
            lib = Library(root)
            saved = {}
            for name in ("stadium.ifc", "console.ifc"):
                for part, report in R.parts_from_ifc((VECTORS / name).read_text("utf-8"), maker="Example"):
                    part = {**part, "sources": ["ifc-import"]}
                    self.assertEqual(P.problems(P.normalise(part)), [], (name, part.get("id"), report))
                    s = lib.save(part)
                    saved[s["id"]] = s
            self.assertIn("ward-beck-systems/l2042", saved)
            self.assertIn("example/dsp-2u", saved)
            self.assertEqual({s["stage"] for s in saved.values()}, {"stub", "declared"})
            dsp = saved["example/dsp-2u"]
            self.assertEqual(dsp["stage"], "declared")
            self.assertEqual(dsp["physical"]["rack_units"], 2)
            self.assertEqual(dsp["physical"]["weight_kg"], 8.5)
            self.assertEqual(dsp["power"]["voltage_v"], "100-240")
            self.assertTrue(any(r.get("protocols") for r in dsp["ports"]))
            self.assertTrue(any(r.get("connector") == "IEC-C14" for r in dsp["ports"]))
            jf = saved["ward-beck-systems/jf-tt"]
            self.assertEqual(jf["class"], "Patch Panel")   # the mapping read backwards gives the type again
            self.assertEqual((ifc.type_for(jf)["entity"], ifc.type_for(jf)["predefined"]),
                             ("IfcDistributionBoardType", "DISTRIBUTIONFRAME"))
            frame = saved["ward-beck-systems/l2042"]   # USERDEFINED: the block says its type and its word
            self.assertEqual((frame["ifc"]["entity"], frame["ifc"]["element_type"]), ("IfcElementAssemblyType", "Console frame"))
            # nothing but the temp library was written
            self.assertTrue(all((Path(root) / (pid + ".bim.json")).is_file() for pid in saved))

    def test_a_type_without_a_maker_names_none_unless_told(self):
        found = R.parts_from_ifc((VECTORS / "stadium.ifc").read_text("utf-8"))
        nameless = [p for p, _ in found if "id" not in p]
        self.assertTrue(nameless)   # the board and the bolt have no Pset_ManufacturerTypeInformation
        with self.assertRaises(LookupError):
            R.part_from_ifc((VECTORS / "stadium.ifc").read_text("utf-8"))


class PutIfc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Library(self.tmp.name)
        self.lib.save({**copy.deepcopy(O.CORE), "media": {"product_page": "https://example.com/core"}, "aka": ["Core"]})
        Handler.library = self.lib
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}/api/bim"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def put(self, path, text):
        req = urllib.request.Request(self.base + path, method="PUT", data=text.encode("utf-8"),
                                     headers={"Content-Type": "application/x-step"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_put_ifc_saves_the_part_and_keeps_native_keys(self):
        stored = self.lib.get("qsc/core-110f")
        changed = {**stored, "power": {"watts": 55}}
        changed.pop("ifc", None)
        text = ifc.build(P.normalise(changed))
        code, dry = self.put("/parts/qsc/core-110f.ifc?dry_run=1", text)
        self.assertEqual(code, 200, dry)
        self.assertEqual(dry["part"]["power"]["watts"], 55)
        self.assertEqual(self.lib.get("qsc/core-110f")["power"]["watts"], 40)   # a dry run saves nothing
        code, out = self.put("/parts/qsc/core-110f.ifc", text)
        self.assertEqual(code, 200, out)
        part = out["part"]
        self.assertEqual(part["power"]["watts"], 55)
        self.assertEqual(part["media"], {"product_page": "https://example.com/core"})   # never in an IFC: kept
        self.assertEqual(part["aka"], ["Core"])
        self.assertIn("ifc-import", part["sources"])
        self.assertEqual(sum(r["count"] for r in part["ports"]), 9)
        self.assertEqual(self.lib.get("qsc/core-110f")["power"]["watts"], 55)
        twin = Path(self.tmp.name) / "qsc" / "core-110f.ifc"
        if twin.is_file():   # bim/twin.py: the twin is the build of the JSON as stored
            self.assertEqual(twin.read_text("utf-8"), ifc.build(json.loads(P.dumps(self.lib.get("qsc/core-110f")))))

    def test_put_ifc_refuses_what_it_cannot_read(self):
        code, out = self.put("/parts/qsc/core-110f.ifc", "ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n#1=X(;\n")
        self.assertEqual((code, out["code"]), (400, "bad_input"))
        code, out = self.put("/parts/qsc/other-model.ifc", ifc.build(self.lib.get("qsc/core-110f")))
        self.assertEqual(code, 409, out)

    @unittest.skipUnless(VECTORS, "contracts/vectors/ifc not found above this checkout")
    def test_put_a_foreign_type(self):
        text = (VECTORS / "stadium.ifc").read_text("utf-8")
        code, out = self.put("/parts/example/dsp-2u.ifc", text)
        self.assertEqual(code, 200, out)
        self.assertEqual(out["part"]["stage"], "declared")
        self.assertEqual(out["part"]["manufacturer"], "Example")
        code, out = self.put("/parts/example/nothing-here.ifc", text)
        self.assertEqual(code, 422, out)


if __name__ == "__main__":
    unittest.main()
