# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The stub enricher reads only what a maker's own page states — python3 -m unittest discover -s SRC/tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from importers import enrich_from_pages as E  # noqa: E402

STUB = {"schema": "apk.bim.part/1", "id": "acme/rx-100", "maker": "acme", "manufacturer": "Acme Pro",
        "model": "RX-100", "description": "a box", "stage": "stub", "sources": ["symbols-stub"],
        "media": {"product_page": "https://www.acmepro.com/products/rx-100",
                  "manuals": [{"type": "Retail", "url": "https://www.bhphotovideo.com/c/product/rx-100"}]}}

PAGE = """<html><head><title>RX-100 Receiver | Acme Pro</title></head><body>
<table><tr><td>Dimensions (W x H x D)</td><td>483 x 44 x 300 mm</td></tr>
<tr><td>Weight</td><td>2.5 lbs</td></tr><tr><td>Shipping weight</td><td>9 lbs</td></tr>
<tr><td>Rack height</td><td>1RU</td></tr><tr><td>Power consumption</td><td>45 W max</td></tr>
<tr><td>Audio inputs</td><td>2 x XLR, 2 x RCA</td></tr></table></body></html>"""


class Enrich(unittest.TestCase):
    def test_only_the_makers_own_host(self):
        self.assertEqual(E.candidate_pages(STUB, {"name": "Acme Pro"}), ["https://www.acmepro.com/products/rx-100"])

    def test_reads_what_the_page_states(self):
        got = E.read_page(PAGE)
        self.assertEqual(got["physical"], {"width_mm": 483.0, "height_mm": 44.0, "depth_mm": 300.0,
                                           "weight_kg": 1.134, "rack_units": 1, "mount": "rack"})
        self.assertEqual(got["power"], {"watts": 45})
        self.assertEqual([(p["side"], p["connector"], p["count"]) for p in got["ports"]],
                         [("input", "XLR", 2), ("input", "RCA", 2)])

    def test_never_guesses_an_order_or_a_fraction(self):
        self.assertEqual(E.read_physical(["Dimensions: 100 x 200 x 300 mm"]), {})
        self.assertEqual(E.read_physical(["Dimensions: Overall: 18 1/4 x 20 x 30\" (W x D x H)"])["width_mm"], 463.5)
        self.assertEqual(E.one_length('10 1/2" (26.67 cm)'), 266.7)

    def test_a_page_that_disagrees_with_itself_is_not_believed(self):
        self.assertEqual(E.read_physical(["Net Weight: 45 kg (1.0 lb)"]), {})
        self.assertEqual(E.read_physical(["Net Weight: 0.45 kg (1.0 lb)"]), {"weight_kg": 0.45})
        self.assertIsNone(E.one_length("308 mm (21.1 in)"))
        self.assertEqual(E.one_length("308 mm (12.1 in)"), 308.0)

    def test_a_second_read_with_nothing_new_writes_nothing(self):
        once = E.enrich(STUB, E.read_page(PAGE), "https://www.acmepro.com/p", "2026-11-05")
        self.assertIsNone(E.enrich(once, E.read_page(PAGE), "https://www.acmepro.com/p", "2026-11-06"))

    def test_a_makers_page_replaces_what_a_seed_filled(self):
        seeded = dict(STUB, physical={"weight_kg": 9.9, "height_mm": 1.0},
                      seeded={"from": "symbols-seed (AI-enriched 2026-01)", "fields": ["physical"]})
        self.assertTrue(E.is_candidate(dict(seeded, stage="seeded")))
        new = E.enrich(seeded, E.read_page(PAGE), "https://www.acmepro.com/p", "2026-11-05")
        self.assertEqual(new["physical"]["weight_kg"], 1.134)
        self.assertNotIn("seeded", new)
        self.assertEqual(new["stage"], "declared")

    def test_a_family_page_is_not_this_part(self):
        self.assertTrue(E.names_the_model(PAGE, "https://www.acmepro.com/x", "RX-100"))
        self.assertFalse(E.names_the_model("<title>KS28 subwoofer</title>", "https://l-acoustics.com/ks28/", "KS28-BUMP"))

    def test_the_stub_keeps_its_fields_and_an_edited_part_is_never_a_candidate(self):
        new = E.enrich(STUB, E.read_page(PAGE), STUB["media"]["product_page"], "2026-11-05")
        self.assertEqual(new["stage"], "declared")
        self.assertEqual(new["description"], "a box")
        self.assertIn("maker-page", new["sources"])
        self.assertIn("acmepro.com", new["note"])
        self.assertFalse(E.is_candidate(dict(STUB, sources=["edited"])))
        self.assertFalse(E.is_candidate(dict(STUB, stage="declared")))

    def test_a_sitemap_url_counts_only_when_a_segment_is_the_model(self):
        import tempfile, os
        from bim.part import dumps
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as cache:
            lib = os.path.join(root, "acme"); os.makedirs(lib)
            linked = dict(STUB, id="acme/rx-50", model="RX-50")
            bare = {k: v for k, v in STUB.items() if k != "media"}
            for p in (linked, bare):
                open(os.path.join(lib, p["id"].split("/")[1] + ".bim.json"), "w").write(dumps(p))
            def fake(url, cache, timeout=20, accept=""):
                return {"https://www.acmepro.com/robots.txt": "Sitemap: https://www.acmepro.com/sm.xml",
                        "https://www.acmepro.com/sm.xml": "<urlset><loc>https://www.acmepro.com/products/rx-100</loc>"
                                                          "<loc>https://www.acmepro.com/products/rx-1000</loc></urlset>"}.get(url, "")
            real, E.fetch = E.fetch, fake
            try:
                E.FOUND.clear()
                parts, makers = E.load_library(root)
                E.find_in_sitemaps(parts, makers, cache)
            finally:
                E.fetch = real
            self.assertEqual(E.FOUND, {"acme/rx-100": ["https://www.acmepro.com/products/rx-100"]})

    def test_a_spec_sheet_column_gap_reads_as_key_and_value(self):
        self.assertEqual(E.spec_line("  Weight        2.5 kg"), "Weight: 2.5 kg")
        self.assertEqual(E.read_physical([E.spec_line("Net weight      1.2 kg")]), {"weight_kg": 1.2})
        self.assertEqual(E.spec_line("A sentence with one space"), "A sentence with one space")

    def test_reads_json_ld_additional_property(self):
        page = """<html><head><title>RX-100 | Acme Pro</title><script type="application/ld+json">
        {"@context": "https://schema.org", "@graph": [{"@type": "Organization", "name": "Acme Pro"},
         {"@type": "Product", "name": "RX-100", "weight": {"@type": "QuantitativeValue", "value": 2.5, "unitCode": "KGM"},
          "additionalProperty": [
            {"@type": "PropertyValue", "name": "Width", "value": 48.3, "unitCode": "CMT"},
            {"@type": "PropertyValue", "name": "Height", "value": "1.75", "unitText": "in"},
            {"@type": "PropertyValue", "name": "Depth", "value": 0.3, "unitCode": "MTR"},
            {"@type": "PropertyValue", "name": "Power consumption", "value": 45, "unitCode": "WTT"},
            {"@type": "PropertyValue", "name": "Analog outputs", "value": "4 x XLR"},
            {"@type": "PropertyValue", "name": "Rack size", "value": "1RU"}]}]}
        </script></head><body><p>Nothing in the body.</p></body></html>"""
        got = E.read_page(page)
        self.assertEqual(got["physical"], {"width_mm": 483.0, "height_mm": 44.4, "depth_mm": 300.0,
                                           "weight_kg": 2.5, "rack_units": 1, "mount": "rack"})
        self.assertEqual(got["power"], {"watts": 45})
        self.assertEqual([(p["side"], p["connector"], p["count"]) for p in got["ports"]], [("output", "XLR", 4)])

    def test_json_ld_that_is_not_a_product_or_not_json_is_ignored(self):
        page = """<script type="application/ld+json">{"@type": "BreadcrumbList", "additionalProperty":
        [{"name": "Weight", "value": 9, "unitCode": "KGM"}]}</script><script type="application/ld+json">{oops</script>"""
        self.assertEqual(E.jsonld_lines(page), [])

    def test_reads_a_spec_tab_of_label_value_pairs(self):
        page = """<html><head><title>RX-100</title></head><body>
        <ul role="tablist"><li>Overview</li><li>Specifications</li></ul>
        <div role="tabpanel" id="tab-overview"><p>The best receiver.</p></div>
        <div role="tabpanel" id="tab-specs" hidden>
          <div class="spec-row"><span class="spec-label">Weight</span><span class="spec-value">2.5 kg</span></div>
          <div class="spec-row"><div class="label">Height</div><div class="value">44 mm</div></div>
          <dl><dt>Power consumption</dt><dd><p>45 W</p></dd><dt>Audio inputs</dt><dd>2 x XLR</dd></dl>
        </div></body></html>"""
        self.assertEqual(E.panel_lines(page), ["Weight: 2.5 kg", "Height: 44 mm",
                                               "Power consumption: 45 W", "Audio inputs: 2 x XLR"])
        got = E.read_page(page)
        self.assertEqual(got["physical"], {"weight_kg": 2.5, "height_mm": 44.0})
        self.assertEqual(got["power"], {"watts": 45})
        self.assertEqual([(p["side"], p["connector"], p["count"]) for p in got["ports"]], [("input", "XLR", 2)])

    def test_reads_two_column_rows_in_a_specs_box_and_counts_a_row_once(self):
        page = """<section id="specifications"><table>
        <tr><th>Dimensions (W x H x D)</th><td><b>483</b> x 44 x 300 mm</td></tr>
        <tr><td>Audio outputs</td><td>2 x XLR</td></tr>
        <tr><td>Model</td><td>RX-100</td><td>RX-200</td></tr></table></section>"""
        self.assertEqual(E.panel_lines(page), ["Dimensions (W x H x D): 483 x 44 x 300 mm", "Audio outputs: 2 x XLR"])
        got = E.read_page(page)
        self.assertEqual(got["physical"], {"width_mm": 483.0, "height_mm": 44.0, "depth_mm": 300.0})
        self.assertEqual([p["count"] for p in got["ports"]], [2])   # the pane and the page say it once

    def test_a_makers_json_ld_replaces_what_a_seed_filled(self):
        page = """<script type="application/ld+json">{"@type": "Product", "name": "RX-100",
        "additionalProperty": [{"@type": "PropertyValue", "name": "Weight", "value": 1.2, "unitCode": "KGM"}]}</script>"""
        seeded = dict(STUB, physical={"weight_kg": 9.9}, seeded={"from": "symbols-seed", "fields": ["physical"]})
        new = E.enrich(seeded, E.read_page(page), "https://www.acmepro.com/p", "2026-11-11")
        self.assertEqual(new["physical"]["weight_kg"], 1.2)
        self.assertNotIn("seeded", new)

    def test_a_spec_line_outside_a_panel_is_not_a_panel_line(self):
        self.assertEqual(E.panel_lines("<div class='label'>Weight</div><div class='value'>2 kg</div>"), [])

    def test_a_unit_in_the_label_and_the_shipping_box_is_not_the_unit(self):
        page = """<div class="tab-pane" id="specifications"><table>
        <tr><td>Maximum Weight Capacity (kg)</td><td>5</td></tr>
        <tr><td>Shipping Dimensions (hwd / cm)</td><td>11.94 x 19.30 x 23.88</td></tr>
        <tr><td>Shipping Weight (kg)</td><td>1.09</td></tr>
        <tr><td>Unit Dimensions (hwd / cm)</td><td>6.53 x 17.78 x 21.79</td></tr>
        <tr><td>Unit Weight (lbs.)</td><td>2.65</td></tr>
        <tr><td>Power Consumption (W)</td><td>45</td></tr></table></div>"""
        self.assertEqual(E.unit_in_key("Unit Weight (kg): 1.20"), "Unit Weight: 1.20 kg")
        self.assertEqual(E.unit_in_key("Weight (kg): 1.2 kg net"), "Weight (kg): 1.2 kg net")
        got = E.read_page(page)
        self.assertEqual(got["physical"], {"height_mm": 65.3, "width_mm": 177.8, "depth_mm": 217.9, "weight_kg": 1.202})
        self.assertEqual(got["power"], {"watts": 45})


if __name__ == "__main__":
    unittest.main()
