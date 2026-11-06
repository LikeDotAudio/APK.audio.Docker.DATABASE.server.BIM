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


if __name__ == "__main__":
    unittest.main()
