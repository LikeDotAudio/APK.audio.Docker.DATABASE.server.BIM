# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Where data lives (owner, 2026-11-06, ROAD-3598 answers 4, 5 and 6).

  4  COST IS PROJECT DATA. A part is price-free: no library part, no part key, no part twin carries a price.
     The BOM block (EDITORS.BOM apk.bom/2 `prices`) holds them and writes them out as its IfcCostSchedule;
     the server's BOM (bim/bom.py) is quantities only.
  5  NETBOX NAMES A MODEL DEVICE BY ITS BIM INSTANCE: site.json's device `name` is the bench instance's.
  6  A PLANNED MEDIA STREAM IS STORED NATIVELY, WITH AN IFC PROJECTION. The bench's `systems` rows live in
     bench.json; bench.ifc is built from them on every write (an IfcDistributionCircuit AUDIOVISUAL per
     stream) and is never read back as the store: a twin edited or lost changes no plan.

Run: python -I -m unittest discover -s SRC/tests -p test_data_policy.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "tools" / "ifc"))
from bim import bench_ifc as B, bom, part as P, site_json  # noqa: E402
from bim.bench import Bench  # noqa: E402
from bim.store import Library  # noqa: E402
from importers import import_all  # noqa: E402

try:
    import ifcopenshell  # noqa: E402
    import ifcopenshell.util.element  # noqa: E402
    import oracle  # noqa: E402
    import pytest  # noqa: E402,F401  (EXPRESS rules need it)
    HAVE_IFC = True
except ImportError:
    HAVE_IFC = False

SEED = SRC / "bench" / "seed.bench.json"
LIBRARY = SRC / "library"
COST_ENTITIES = ("IFCCOSTVALUE(", "IFCCOSTITEM(", "IFCCOSTSCHEDULE(", "IFCMONETARYMEASURE(")
LIB = None


def library():
    global LIB
    if LIB is None:
        LIB = Library(LIBRARY)
        LIB.get("")
    return LIB


def minimal():
    return {"schema": P.SCHEMA, "id": "acme/box-1", "maker": "acme", "manufacturer": "Acme", "model": "Box 1"}


def money_keys(o, out=None):
    out = [] if out is None else out
    if isinstance(o, dict):
        for k, v in o.items():
            if P.PRICE_KEY.search(str(k)):
                out.append(k)
            money_keys(v, out)
    elif isinstance(o, list):
        for v in o:
            money_keys(v, out)
    return out


class PartsArePriceFree(unittest.TestCase):
    def test_a_price_anywhere_in_a_part_is_refused(self):
        self.assertEqual(P.problems(minimal()), [])
        for where, part in (
            ("price", dict(minimal(), price=199.0)),
            ("unit_cost", dict(minimal(), unit_cost=12)),
            ("ext.microphone.msrp", dict(minimal(), ext={"microphone": {"msrp": "$99"}})),
            ("sources.0.Pricing", dict(minimal(), sources=[{"Pricing": "on request"}])),
            ("ifc.psets.APK_Thing.Currency", dict(minimal(), ifc={"psets": {"APK_Thing": {"Currency": "CAD"}}})),
        ):
            hits = [p for p in P.problems(part) if "price-free" in p]
            self.assertEqual(hits, [f"a part is price-free (cost lives in the BOM block): {where}"], where)
        monetary = dict(minimal(), ext={"ifc": {"value": {"type": "IfcMonetaryMeasure", "value": 5}}})
        self.assertTrue(any("IfcMonetaryMeasure" in p for p in P.price_problems(monetary)))

    def test_the_importers_refuse_the_same_keys(self):
        for key in ("price", "unit_price", "msrp", "unitCost", "Pricing"):
            self.assertTrue(P.PRICE_KEY.search(key) and import_all.FORBIDDEN_KEY.search(key), key)
        self.assertEqual(import_all.audit([dict(minimal(), price=1)]), [("acme/box-1", ["key:price"])])
        self.assertEqual(import_all.scrub("A dynamic mic. It sells for $99. Cardioid."), "A dynamic mic. Cardioid.")

    def test_no_library_part_carries_a_price(self):
        bad, n = [], 0
        for path in sorted(LIBRARY.rglob("*.bim.json")):
            n += 1
            found = P.price_problems(json.loads(path.read_text("utf-8")))
            if found:
                bad.append((str(path.relative_to(LIBRARY)), found))
        self.assertGreater(n, 0)
        self.assertEqual(bad, [])

    def test_no_part_twin_carries_a_cost(self):
        bad = []
        for path in sorted(LIBRARY.rglob("*.ifc")):
            text = path.read_text("utf-8")
            if any(word in text for word in COST_ENTITIES):
                bad.append(str(path.relative_to(LIBRARY)))
        self.assertEqual(bad, [])

    def test_the_servers_bom_is_quantities_only(self):
        doc = json.loads(SEED.read_text("utf-8"))
        body = bom.body(doc, library())
        self.assertTrue(body["lines"])
        self.assertEqual(money_keys(body), [])
        self.assertFalse(any(word in bom.ifc_text(doc, library()) for word in COST_ENTITIES))


class NetboxNamesByInstance(unittest.TestCase):
    """5: netbox-sync --from-model (PLUGIN.NETBOX src/model.rs) names a device by site.json's `name`; that
    name is the BIM instance's own, so the instance name is what NetBox shows."""

    def test_site_json_names_every_device_by_its_bench_instance(self):
        doc = json.loads(SEED.read_text("utf-8"))
        site = site_json.project(B.build(doc, library()))
        by_ref = {i["ref"]: i for i in doc["instances"]}
        self.assertTrue(site["devices"])
        for d in site["devices"]:
            inst = by_ref[d["tag"]]
            self.assertEqual(d.get("name"), inst.get("name"), d["tag"])


def stream(doc):
    pins = []
    for inst in doc["instances"]:
        t = next((t for t in inst["terminals"] if t.get("domain") == "network"), None)
        if t:
            pins.append({"ref": inst["ref"], "pin": t["pin"]})
        if len(pins) == 2:
            break
    a, b = pins
    return {"kind": "stream", "name": "ST2110-30-MAIN", "group": "239.69.10.1", "port": 5004,
            "transport": "ST2110-30", "format": "L24/48k", "channels": 8,
            "members": [dict(a, role="sender"), dict(b, role="receiver")]}


class StreamPlanIsNative(unittest.TestCase):
    def test_the_plan_is_stored_as_json_and_projected_to_a_circuit(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = Bench(library(), tmp, SEED)
            bench.put_system("F1", stream(bench.doc))
            state = json.loads(Path(tmp, "bench.json").read_text("utf-8"))
            row = next(s for s in state["systems"] if s["id"] == "F1")
            self.assertEqual((row["kind"], row["group"], row["port"]), ("stream", "239.69.10.1", 5004))
            self.assertNotIn("guid", row)   # the projection's GlobalId is derived, never stored
            twin = Path(tmp, "bench.ifc").read_text("utf-8")
            self.assertEqual(twin, B.build(state, library()))   # the twin IS the projection of the JSON
            circuits = [e for e in B.parse_minimal(twin).values() if e.type == "IFCDISTRIBUTIONCIRCUIT"]
            self.assertEqual([(c.args[2], c.args[4], c.args[6].value) for c in circuits],
                             [("F1", "ST2110-30", "AUDIOVISUAL")])

    def test_the_twin_is_never_read_as_the_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = Bench(library(), tmp, SEED)
            bench.put_system("F1", stream(bench.doc))
            planned = bench.systems()["items"]
            twin = Path(tmp, "bench.ifc")
            # a twin edited behind the server's back (the stream's group rewritten) changes no plan ...
            twin.write_text(twin.read_text("utf-8").replace("239.69.10.1", "239.1.1.1"), "utf-8")
            self.assertEqual(Bench(library(), tmp, SEED).systems()["items"], planned)
            # ... nor does a lost one; the next write projects the JSON again
            twin.unlink()
            again = Bench(library(), tmp, SEED)
            self.assertEqual(again.systems()["items"], planned)
            self.assertFalse(twin.exists())
            again.put_system("F2", dict(stream(again.doc), group="239.69.10.2", name="F2"))
            state = json.loads(Path(tmp, "bench.json").read_text("utf-8"))
            self.assertEqual(twin.read_text("utf-8"), B.build(state, library()))
            self.assertIn("'239.69.10.1'", twin.read_text("utf-8"))
            self.assertNotIn("'239.1.1.1'", twin.read_text("utf-8"))

    @unittest.skipUnless(HAVE_IFC, "IfcOpenShell + pytest not importable (pip install -r SRC/tests/requirements-test.txt)")
    def test_the_projection_validates(self):
        doc = json.loads(SEED.read_text("utf-8"))
        doc["systems"] = [dict(stream(doc), id="F1")]
        f = ifcopenshell.file.from_string(B.build(doc, library()))
        self.assertEqual(oracle.statements(f, express_rules=True), [])
        self.assertEqual(oracle.pset_problems(f), [])
        (c,) = f.by_type("IfcDistributionCircuit")
        self.assertEqual((c.PredefinedType, c.ObjectType), ("AUDIOVISUAL", "ST2110-30"))
        self.assertEqual(ifcopenshell.util.element.get_psets(c)["APK_MediaStream"]["MulticastGroup"], "239.69.10.1")


if __name__ == "__main__":
    unittest.main()
