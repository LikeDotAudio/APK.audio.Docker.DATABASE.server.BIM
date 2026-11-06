# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""python3 -m unittest discover -s SRC/tests   (from the stack root)"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import ifc, part as P, render  # noqa: E402
from bim.server import Handler  # noqa: E402
from bim.store import Library  # noqa: E402

CORE = {
    "maker": "qsc", "manufacturer": "QSC", "model": "Core 110f", "id": "qsc/core-110f",
    "category": "Audio", "physical": {"rack_units": 1, "depth_mm": 350},
    "power": {"watts": 40},
    "ports": [{"group": "Mic/Line In", "side": "input", "connector": "Phoenix 3-pin", "domain": "audio", "count": 8},
              {"group": "LAN A", "side": "connection", "connector": "RJ45", "domain": "network", "count": 1}],
}


class PartRules(unittest.TestCase):
    def test_slug_is_portable(self):
        self.assertEqual(P.slug("Core 110f DSP"), "core-110f-dsp")
        self.assertEqual(P.slug("Bowers & Wilkins"), "bowers-and-wilkins")
        self.assertEqual(P.slug("Ünïcødé: a|b"), "unicode-a-b")

    def test_normalise_derives_and_drops_unknowns(self):
        p = P.normalise({**CORE, "description": "", "media": {"images": []}})
        self.assertEqual(p["physical"]["height_mm"], 44.45)
        self.assertEqual(p["power"]["btu_hr"], 136)
        self.assertNotIn("description", p)
        self.assertNotIn("media", p)
        self.assertEqual(p["stage"], "declared")
        self.assertEqual(P.problems(p), [])

    def test_stub_and_problems(self):
        self.assertEqual(P.normalise({"maker": "x", "manufacturer": "X", "model": "Y", "id": "x/y"})["stage"], "stub")
        bad = P.problems({"maker": "x", "manufacturer": "X", "model": "Y", "id": "x/z",
                          "ports": [{"side": "sideways", "count": 0}]})
        self.assertTrue(any("id must be" in b for b in bad))
        self.assertTrue(any("side" in b for b in bad))
        self.assertTrue(any("count" in b for b in bad))

    def test_merge_prefers_base_fills_holes(self):
        m = P.merge({"model": "A", "physical": {"rack_units": 1}, "sources": ["a"]},
                    {"model": "B", "physical": {"rack_units": 2, "depth_mm": 9}, "sources": ["b"], "note": "n"})
        self.assertEqual(m["model"], "A")
        self.assertEqual(m["physical"], {"rack_units": 1, "depth_mm": 9})
        self.assertEqual(m["sources"], ["a", "b"])
        self.assertEqual(m["note"], "n")


class Views(unittest.TestCase):
    def test_ifc_is_deterministic_and_complete(self):
        p = P.normalise({**CORE, "physical": {**CORE["physical"], "width_mm": 482.6}})
        text = ifc.build(p)
        self.assertEqual(text, ifc.build(p))
        self.assertTrue(text.startswith("ISO-10303-21;"))
        self.assertEqual(text.count("IFCDISTRIBUTIONPORT("), 9)  # one per terminal: 8 Mic/Line In + LAN A
        self.assertIn("IFCEXTRUDEDAREASOLID", text)
        self.assertIn("IFCREPRESENTATIONMAP(", text)
        self.assertEqual(text.count("IFCAUDIOVISUALAPPLIANCETYPE("), 1)  # the part is a TYPE (ROAD-3580)
        self.assertNotIn("IFCAUDIOVISUALAPPLIANCE(", text)  # never a lone occurrence
        self.assertIn("IFCPROJECTLIBRARY(", text)
        self.assertIn("'Mic/Line In 8'", text)

    def test_ifc_block_and_old_keys_are_derived_from_each_other(self):
        """Owner decision 2: power / weight and the ISO-named ifc block stay equal, one derived from the other."""
        p = P.normalise({**CORE, "power": {"watts": 40, "voltage_v": "100-240", "current_a": 2},
                         "physical": {**CORE["physical"], "weight_kg": 3.5}})
        elec = p["ifc"]["psets"]["Pset_ElectricalDeviceCommon"]
        self.assertEqual(elec, {"RatedVoltage": {"lower": 100, "upper": 240}, "RatedCurrent": {"upper": 2},
                                "NominalPowerConsumption": 40, "HeatDissipation": 40})
        self.assertEqual(p["ifc"]["qto"], {"GrossWeight": 3.5})
        back = P.normalise({k: v for k, v in CORE.items() if k != "power"} | {"ifc": p["ifc"]})
        self.assertEqual(back["power"], {"voltage_v": "100-240", "current_a": 2, "watts": 40, "btu_hr": 136})
        self.assertEqual(back["physical"]["weight_kg"], 3.5)
        self.assertEqual(P.normalise(p), p)  # idempotent

    def test_ext_ifc_folds_into_the_block_and_voltmeter_is_retired(self):
        p = P.normalise({**CORE, "category": "Test & Measurement",
                         "ext": {"ifc": {"entity": "IfcFlowInstrument", "predefined_type": "VOLTMETER"}, "x": {"a": 1}}})
        self.assertEqual({k: p["ifc"][k] for k in ("entity", "predefined_type")},
                         {"entity": "IfcFlowInstrumentType", "predefined_type": "VOLTMETER_RMS"})
        self.assertEqual(p["ext"], {"x": {"a": 1}})
        self.assertEqual(P.problems(p), [])
        bad = {**p, "ifc": {"entity": "IfcFlowInstrumentType", "predefined_type": "VOLTMETER",
                            "psets": {"Pset_ElectricalDeviceCommon": {"Voltage": 1}, "Pset_Nope": {}}}}
        got = "\n".join(P.problems(bad))
        self.assertIn("retired", got)
        self.assertIn("Pset_ElectricalDeviceCommon.Voltage is not a property", got)
        self.assertIn("Pset_Nope is not an IFC4X3 property set", got)
        self.assertIn("not in IfcAudioVisualApplianceTypeEnum",
                      "\n".join(P.problems({**p, "ifc": {"entity": "IfcAudioVisualApplianceType", "predefined_type": "DMM"}})))

    def test_levels_carry_their_unit(self):
        port = {"group": "OUT", "side": "output", "domain": "audio", "nominal_level": 4}
        self.assertTrue([x for x in P.problems({**CORE, "ports": [port]}) if "nominal_level" in x])
        port["nominal_level"] = {"value": 4, "unit": "dBu"}
        self.assertEqual([], P.problems({**CORE, "ports": [port]}))
        text = ifc.build(P.normalise({**CORE, "ports": [port]}))
        self.assertIn("IFCPROPERTYSINGLEVALUE('NominalLevel',$,IFCREAL(4.),#", text)

    def test_panel_svg_draws_every_port(self):
        svg = render.panel_svg(P.normalise(CORE))
        self.assertTrue(svg.startswith("<svg"))
        self.assertEqual(svg.count("<title>"), 9)

    def test_oca_ports_text(self):
        oca = render.oca_bin(P.normalise(CORE))
        row = next(iter(oca.values()))["blocks"]["BIMS"]["data"][0]
        self.assertEqual(row["ports"], "in:Mic/Line In:audio:8; conn:LAN A:network:1")


class StoreAndServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Library(self.tmp.name)
        self.lib.save(dict(CORE))
        self.lib.save({"maker": "shure", "manufacturer": "Shure", "model": "SM58", "id": "shure/sm58",
                       "category": "Microphones",
                       "ports": [{"group": "Out", "side": "output", "connector": "XLR-3 M", "count": 1}]})
        Handler.library = self.lib
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}/api/bim"

    def tearDown(self):
        self.httpd.shutdown()
        self.tmp.cleanup()

    def call(self, path, method="GET", body=None):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_files_on_disk(self):
        root = Path(self.tmp.name)
        self.assertTrue((root / "qsc" / "core-110f.bim.json").is_file())
        self.assertTrue((root / "qsc" / "_maker.json").is_file())

    def test_search_filters_and_facets(self):
        self.assertEqual(self.lib.search({"q": "xlr"})["total"], 1)
        self.assertEqual(self.lib.search({"id": {"shure/sm58", "nope/nope"}})["total"], 1)
        self.assertEqual(self.lib.search({"source": {"edited"}})["total"], 0)
        self.assertEqual(self.lib.search({"category": {"Audio"}})["items"][0]["id"], "qsc/core-110f")
        cats = {r["value"] for r in self.lib.facets({"category": {"Audio"}})["category"]}
        self.assertEqual(cats, {"Audio", "Microphones"})   # a facet ignores its own filter

    def test_http_round_trip(self):
        code, body = self.call("/parts?q=core")
        self.assertEqual((code, json.loads(body)["total"]), (200, 1))
        self.assertEqual(self.call("/parts/qsc/core-110f.ifc")[0], 200)
        self.assertEqual(self.call("/parts/qsc/core-110f.svg")[0], 200)
        self.assertEqual(self.call("/parts/nope/nope")[0], 404)
        part = json.loads(self.call("/parts/qsc/core-110f")[1])
        part["power"]["watts"] = 60
        code, body = self.call("/parts/qsc/core-110f", "PUT", part)
        saved = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual(saved["power"]["btu_hr"], 136)        # an explicit value is kept, not re-derived
        self.assertIn("edited", saved["sources"])
        self.assertEqual(self.call("/parts/qsc/other", "PUT", part)[0], 409)
        self.assertEqual(self.call("/parts/qsc/core-110f", "PUT", {**part, "ports": [{"side": "x"}]})[0], 422)
        self.assertEqual(self.call("/parts/shure/sm58", "DELETE")[0], 200)
        self.assertEqual(self.call("/parts/shure/sm58")[0], 404)



class HandEdit(unittest.TestCase):
    def test_a_part_edited_in_place_shows_on_the_next_request(self):
        import os
        with tempfile.TemporaryDirectory() as root:
            lib = Library(root)
            lib.save(dict(CORE))
            lib.every = 0   # no throttle in a test
            path = lib.path_of(CORE["id"])
            folder = os.stat(path.parent)
            doc = json.loads(path.read_text("utf-8"))
            doc["description"] = "edited by hand, in place"
            with open(path, "w", encoding="utf-8") as fh:   # in place: the folder's mtime does not move
                fh.write(json.dumps(doc))
            os.utime(path.parent, ns=(folder.st_atime_ns, folder.st_mtime_ns))
            lib.maybe_reload()
            self.assertEqual(lib.get(CORE["id"])["description"], "edited by hand, in place")



class PanelProtocolsRoles(unittest.TestCase):
    """ROAD-3565: a part holds its panel, protocols and roles, each checked."""
    def part(self):
        panel = {"template": "Generator", "frames": {"Generator.json": {"output": {"type": "OcaBin"}}},
                 "descriptor": {"model": "Core 110f"}}
        panel["hash"] = P.panel_hash(panel)
        scpi = {"set": {"Set_Ese": {"scpi": "*ESE <value>"}}}
        scpi["hash"] = P.scpi_hash(scpi)
        return dict(CORE, panel=panel, protocols={"scpi": scpi, "verbs": ["Write"]}, roles=["source"])

    def test_a_part_with_all_three_is_valid_and_keeps_them(self):
        p = P.normalise(self.part())
        self.assertEqual(P.problems(p), [])
        self.assertEqual(list(p)[-1:], list(p)[-1:])   # normalise keeps them
        for k in ("panel", "protocols", "roles"):
            self.assertIn(k, p)

    def test_a_changed_frame_or_table_no_longer_matches_its_hash(self):
        p = self.part()
        p["panel"]["frames"]["Generator.json"]["output"]["type"] = "OcaBlock"
        p["protocols"]["scpi"]["set"]["Set_Ese"]["scpi"] = "*ESE?"
        p["roles"] = ["juggling"]
        errs = " ".join(P.problems(p))
        self.assertIn("panel.hash", errs)
        self.assertIn("scpi.hash", errs)
        self.assertIn("roles", errs)

    def test_stats_count_them_and_a_listing_leaves_them_out(self):
        with tempfile.TemporaryDirectory() as root:
            lib = Library(root)
            lib.save(self.part())
            st = lib.stats()
            self.assertEqual((st["with_panel"], st["with_protocols"], st["with_roles"], st["invalid"]), (1, 1, 1, 0))
            self.assertNotIn("panel", lib.search({}, full=False)["items"][0])


if __name__ == "__main__":
    unittest.main()
