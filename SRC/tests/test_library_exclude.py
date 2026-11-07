# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""ROAD-3604: a host can leave categories out of the library — exclude_category=… (repeatable)
and physical=1 (every category whose IFC mapping is a physical type; Concepts maps to none) —
in the search (8150 and 8160), its facets, the CSV, the socket, the left rail's /facets, and
the tree says which categories are physical so the published snapshot can do the same."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import libraryapp as A  # noqa: E402
from bim import part as P  # noqa: E402
from bim import server as S  # noqa: E402
from bim import store  # noqa: E402
from bim.store import Library  # noqa: E402
from test_library_app import WS  # noqa: E402


def write(root, maker, model, category, **extra):
    (root / maker).mkdir(exist_ok=True)
    (root / maker / "_maker.json").write_text(json.dumps({"id": maker, "name": maker.title()}))
    part = {"id": f"{maker}/{P.slug(model)}", "maker": maker, "manufacturer": maker.title(), "model": model,
            "category": category, "ports": [{"group": "IN", "side": "input"}], **extra}
    (root / maker / f"{P.slug(model)}.bim.json").write_text(json.dumps(P.normalise(part)))


class LibraryExclude(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        write(root, "acme", "Mixer 8", "Audio")
        write(root, "acme", "Rack Shelf", "Infrastructure")
        write(root, "concept", "Adapter Mux", "Concepts")
        write(root, "concept", "ST 2022-7 Merge", "Concepts")
        self.lib = Library(root)

    def tearDown(self):
        self.tmp.cleanup()

    def cats(self, r):
        return sorted({p["category"] for p in r["parts"]})

    def test_the_mapping_names_concepts_and_nothing_physical(self):
        non = store.non_physical_categories()
        self.assertIn("Concepts", non)
        self.assertFalse(non & {"Audio", "Infrastructure", "Other", "Test & Measurement"})
        self.assertTrue(store.is_physical_category("A category the mapping has never heard of"))

    def test_exclude_leaves_a_category_out_of_the_page_and_every_column(self):
        r = self.lib.library_search(exclude={"category": {"Concepts"}})
        self.assertEqual((r["total"], self.cats(r)), (2, ["Audio", "Infrastructure"]))
        self.assertNotIn("Concepts", [row["value"] for row in r["facets"]["category"]])
        self.assertNotIn("concept", [row["value"] for row in r["facets"]["maker"]])
        self.assertEqual(r["query"]["exclude"], {"category": ["Concepts"]})
        both = self.lib.library_search(exclude={"category": {"Concepts", "Infrastructure"}})
        self.assertEqual(self.cats(both), ["Audio"])

    def test_physical_is_the_mappings_exclusion(self):
        q = A.excludes_of({"physical": "1"})
        self.assertEqual(q["category"], store.non_physical_categories())
        r = A.search_body(self.lib, {"physical": "1"})
        self.assertEqual(self.cats(r), ["Audio", "Infrastructure"])
        self.assertEqual(self.cats(A.search_body(self.lib, {})), ["Audio", "Concepts", "Infrastructure"])

    def test_the_tree_says_which_categories_are_physical(self):
        t = {c["category"]: c["physical"] for c in self.lib.tree(P.LIBRARY_STAGES)["categories"]}
        self.assertEqual(t, {"Audio": True, "Infrastructure": True, "Concepts": False})

    def test_8160_search_csv_and_socket(self):
        httpd, _hub = A.serve(self.lib, 0, "127.0.0.1", every=0.2)
        port = httpd.server_address[1]
        base = f"http://127.0.0.1:{port}"
        try:
            r = json.load(urllib.request.urlopen(f"{base}/api/bim/search?exclude_category=Concepts", timeout=5))
            self.assertEqual(self.cats(r), ["Audio", "Infrastructure"])
            r = json.load(urllib.request.urlopen(
                f"{base}/api/bim/search?exclude_category=Concepts&exclude_category=Infrastructure", timeout=5))
            self.assertEqual(self.cats(r), ["Audio"], "exclude_category repeats")
            r = json.load(urllib.request.urlopen(f"{base}/api/bim/search?physical=1&view=table", timeout=5))
            self.assertEqual(r["total"], 2)
            rows = urllib.request.urlopen(f"{base}/api/bim/search.csv?physical=1", timeout=5).read().decode().strip().splitlines()
            self.assertEqual(len(rows), 1 + 2)
            self.assertNotIn("Concepts", "\n".join(rows))
            ws = WS(port)
            ws.recv("hello")
            ws.send({"type": "search", "id": 1, "physical": True, "per": 50})
            self.assertEqual(self.cats(ws.recv("results")), ["Audio", "Infrastructure"])
            ws.send({"type": "search", "id": 2, "exclude": {"category": ["Audio"]}, "per": 50})
            self.assertEqual(self.cats(ws.recv("results")), ["Concepts", "Infrastructure"])
            ws.close()
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_8150_search_and_the_left_rail_facets(self):
        S.Handler.library = self.lib
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{httpd.server_address[1]}/api/bim"
            r = json.load(urllib.request.urlopen(f"{base}/search?physical=1", timeout=5))
            self.assertEqual(self.cats(r), ["Audio", "Infrastructure"])
            f = json.load(urllib.request.urlopen(f"{base}/facets?physical=1", timeout=5))
            self.assertEqual(sorted(row["value"] for row in f["category"]), ["Audio", "Infrastructure"])
            f = json.load(urllib.request.urlopen(f"{base}/facets?exclude_category=Audio,Concepts", timeout=5))
            self.assertEqual([row["value"] for row in f["category"]], ["Infrastructure"])
            p = json.load(urllib.request.urlopen(f"{base}/parts?exclude_category=Concepts", timeout=5))
            self.assertEqual(p["total"], 2)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
