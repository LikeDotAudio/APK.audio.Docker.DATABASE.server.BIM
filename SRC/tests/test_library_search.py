# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The library browser's one query, server-side (ROAD-3570): GET /api/bim/search."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import part as P  # noqa: E402
from bim import server as S  # noqa: E402
from bim.store import Library  # noqa: E402


def write(root, maker, model, category, **extra):
    (root / maker).mkdir(exist_ok=True)
    (root / maker / "_maker.json").write_text(json.dumps({"id": maker, "name": maker.title()}))
    part = {"id": f"{maker}/{P.slug(model)}", "maker": maker, "manufacturer": maker.title(), "model": model,
            "category": category, **extra}
    (root / maker / f"{P.slug(model)}.bim.json").write_text(json.dumps(P.normalise(part)))


class LibrarySearch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        port = {"ports": [{"group": "IN", "side": "input", "count": 2}]}
        for i in range(24):
            write(root, "keysight", f"K-{i:02d}", "Test & Measurement", **port)
        write(root, "keysight", "34401A", "Test & Measurement", **port)
        write(root, "rigol", "DS1104Z", "Test & Measurement", **port)
        write(root, "acme", "Mixer 8", "Audio", ports=[{"group": "OUT", "side": "output"}],
              seeded={"fields": ["ports"]}, sources=["symbols-seed"])
        write(root, "acme", "Stub Thing", "Audio")          # a stub: never in the library view
        self.lib = Library(root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_query_matches_every_word_server_side(self):
        r = self.lib.library_search("keysight 34401", per=60)
        self.assertEqual([p["model"] for p in r["parts"]], ["34401A"])
        self.assertEqual(r["total"], 1)
        self.assertEqual(r["parts"][0]["ports"], [{"group": "IN", "side": "input", "count": 2}])

    def test_filters_by_category_and_maker(self):
        self.assertEqual(self.lib.library_search(category="Audio")["total"], 1)
        self.assertEqual(self.lib.library_search(maker="rigol")["parts"][0]["model"], "DS1104Z")
        self.assertEqual(self.lib.library_search(category="Test & Measurement", maker="keysight")["total"], 25)

    def test_pages_are_whole_and_ordered(self):
        p1 = self.lib.library_search(maker="keysight", page=1, per=10)
        p3 = self.lib.library_search(maker="keysight", page=3, per=10)
        self.assertEqual((p1["total"], p1["pages"], len(p1["parts"]), len(p3["parts"])), (25, 3, 10, 5))
        self.assertFalse({p["id"] for p in p1["parts"]} & {p["id"] for p in p3["parts"]})

    def test_a_seeded_part_says_so_and_a_stub_is_not_listed(self):
        audio = self.lib.library_search(category="Audio")["parts"]
        self.assertEqual([(p["model"], p["stage"]) for p in audio], [("Mixer 8", "seeded")])
        self.assertEqual(self.lib.library_search(stages=("stub",))["parts"][0]["model"], "Stub Thing")

    def test_nothing_found_is_an_empty_page_not_an_error(self):
        r = self.lib.library_search("no-such-thing-anywhere")
        self.assertEqual((r["total"], r["pages"], r["parts"]), (0, 1, []))

    def test_the_route_answers_with_the_same_page(self):
        S.Handler.library = self.lib
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{httpd.server_address[1]}/api/bim"
            r = json.load(urllib.request.urlopen(f"{base}/search?q=34401&per=5"))
            self.assertEqual((r["total"], r["parts"][0]["model"]), (1, "34401A"))
            t = json.load(urllib.request.urlopen(f"{base}/tree"))
            self.assertEqual(t["total"], 27)
            bad = urllib.request.Request(f"{base}/search?page=x")
            with self.assertRaises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(bad)
            self.assertEqual(err.exception.code, 400)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
