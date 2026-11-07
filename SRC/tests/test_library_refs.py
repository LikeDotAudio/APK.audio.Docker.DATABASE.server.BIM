# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""ROAD-3575: every library answer carries its BIM reference {part, url, rev, globalId}, whichever
door answered, and the app port serves the picker loader with its contract. ROAD-3576: the
globalId is the part's IFC type GlobalId — the one rule, the id its .ifc twin is written with."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import ifc  # noqa: E402
from bim import libraryapp as A  # noqa: E402
from bim import part as P  # noqa: E402
from bim import server as S  # noqa: E402
from bim.store import Library  # noqa: E402
from test_library_app import write  # noqa: E402


class Refs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "lib"
        root.mkdir()
        write(root, "acme", "Mixer 8", "Audio", ports=[{"group": "OUT", "side": "output"}])
        self.lib = Library(root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ref_resolves_and_moves_with_the_part(self):
        p = self.lib.get("acme/mixer-8")
        r = P.ref(p)
        self.assertEqual(set(r), set(P.REF_KEYS), "minimal: part, url, rev and the IFC GlobalId")
        self.assertEqual((r["part"], r["url"]), ("acme/mixer-8", "/api/bim/parts/acme/mixer-8"))
        self.assertRegex(r["rev"], r"^[0-9a-f]{16}$")
        self.assertEqual(P.ref(p)["rev"], r["rev"], "the same part, the same rev")
        saved = self.lib.save(dict(p, description="edited", ref=r))
        self.assertNotIn("ref", saved, "an answer's ref is never stored in the part")
        self.assertNotEqual(P.ref(saved)["rev"], r["rev"], "an edit moves the rev")

    def test_the_global_id_is_the_parts_ifc_type_global_id(self):
        p = self.lib.get("acme/mixer-8")
        gid = P.ref(p)["globalId"]
        self.assertEqual(gid, ifc.guid("part", "acme/mixer-8"), "the one GlobalId rule, role part/<id>")
        self.assertRegex(gid, r"^[0-3][0-9A-Za-z_$]{21}$")
        self.assertIn("TYPE('%s'" % gid, ifc.build(p), "the part's own .ifc names its type by that id")
        self.assertEqual(P.ref(dict(p, description="edited"))["globalId"], gid, "an edit moves the rev, never the GlobalId")

    def test_every_search_row_carries_a_ref(self):
        body = A.search_body(self.lib, {"q": "mixer"})
        self.assertEqual([r["ref"]["part"] for r in body["parts"]], ["acme/mixer-8"])


class BothDoors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        write(root, "acme", "Mixer 8", "Audio", ports=[{"group": "OUT", "side": "output"}])
        self.lib = Library(root)
        handler = type("H", (S.Handler,), {"library": self.lib, "bench": None, "instances": None, "panels": None})
        self.api = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.api.serve_forever, daemon=True).start()
        self.app, _ = A.serve(self.lib, 0, "127.0.0.1", every=0.2)
        self.w = f"http://127.0.0.1:{self.api.server_address[1]}/api/bim"
        self.r = f"http://127.0.0.1:{self.app.server_address[1]}"

    def tearDown(self):
        for s in (self.api, self.app):
            s.shutdown()
            s.server_close()
        self.tmp.cleanup()

    def get(self, url):
        with urllib.request.urlopen(url, timeout=5) as r:
            return json.load(r)

    def test_the_picker_and_its_contract_are_served_and_answers_carry_refs(self):
        with urllib.request.urlopen(self.r + "/library/picker.js", timeout=5) as r:
            self.assertIn("javascript", r.headers["Content-Type"])
            self.assertIn("root.APKLibrary = API", r.read().decode())
        for f in ("contract/validate.mjs", "contract/library@1/library.schema.json", "contract/library@1/samples.json"):
            self.assertEqual(urllib.request.urlopen(f"{self.r}/library/{f}", timeout=5).status, 200, f)
        page = self.get(self.r + "/api/bim/search?q=mixer")
        self.assertEqual(page["parts"][0]["ref"]["url"], "/api/bim/parts/acme/mixer-8")
        revs = {page["parts"][0]["ref"]["rev"], self.get(self.r + "/api/bim/parts/acme/mixer-8")["ref"]["rev"],
                self.get(self.w + "/parts?view=ports&q=mixer")["items"][0]["ref"]["rev"],
                self.get(self.w + "/parts/acme/mixer-8")["ref"]["rev"]}
        self.assertEqual(len(revs), 1, "one rev, whichever door answered")
        gids = {page["parts"][0]["ref"]["globalId"], self.get(self.r + "/api/bim/parts/acme/mixer-8")["ref"]["globalId"],
                self.get(self.w + "/parts?view=ports&q=mixer")["items"][0]["ref"]["globalId"],
                self.get(self.w + "/parts/acme/mixer-8")["ref"]["globalId"]}
        self.assertEqual(gids, {ifc.guid("part", "acme/mixer-8")}, "one GlobalId, whichever door answered")


if __name__ == "__main__":
    unittest.main()
