# 🏗️ DATABASE.server.BIM — the device library

**Documentation:** [Manual](Documentation/%F0%9F%A7%A9Manual%20and%20Artifacts/MANUAL.md) · [Contracts](Documentation/%F0%9F%A4%9DStandards%20and%20Protocols/CONTRACTS.md) · [Character](Documentation/%F0%9F%8F%9BPhilosophy/CHARACTER.md) · [Ideas](Documentation/%F0%9F%92%A1Notes%20and%20Ideas/DEVELOPMENT-IDEAS.md)

**One place a device type lives.** Every tool that used to keep its own device list — PanelBuddy's and
PatchPanel's patch-panel vendors (two identical copies), the Device editor's built-in five, BlockBuddy's
catalogue, `OS/BIM/parts.json` (and Acoustic's copy of it), the microphone brands, the Symbols seed corpus —
now reads one library of **parts**, one file per model, from this container.

| | |
|---|---|
| Parts | 18,765 from 1,200 makers — 4,634 declared, 2,870 seeded (unverified), 11,261 stubs (counted 2026-12-24; `GET /api/bim/stats`) |
| Format | `apk.bim.part/1` JSON, one file per model, `SRC/library/<maker>/<model>.bim.json` |
| Views built on request | IFC4X3_ADD2 (`.ifc`, schema + EXPRESS-rule valid, `tests/test_ifc_oracle.py`), front panel in mm (`.svg`), OcaBin for the OS BIM window (`.oca`) |
| Served at | `/api/bim/*` through the gateway (WEB.Traffic-Router) → `bim:8150`; no host port |
| Browsed with | the **BIM Store** softapp (`Softapps/DATABASE/DATABASE.BIM.Store`) — departments, catalogue, product pages |
| Edited with | the **Device editor** (`Save to Library`) or the store's JSON editor — `PUT /api/bim/parts/<id>` |
| Added from | 📚 **Library** in every editor that adds a device: `/library/picker.js`, `APKLibrary.pick` → `[{bim, ref}]` (ROAD-3572) |
| Bench | `/api/bim/instances` — every discovered device tied to its part, its default GUI, kept after it dies; `/api/bim/bench` — every device, terminal and connection on the bench |

## The bench's devices — kept after they die

`GET /api/bim/instances?state=online,graveyard,remembered` lists every device the Discovery Engine has
identified (read through os-api's `/discovery` relay), each tied to its part — make, model, icon, category.
The engine erases a device's live rows when it buries it; this registry does not, so a touch-panel control,
a wire or a binding that points at a device still has something to point at, and the same record comes
back live when the device answers again (identity = serial / USB id / MAC, never the IP). `online` = in the
roster and seen within 5 min; `graveyard` = gone within 7 days; `remembered` = gone longer. A model with no
part gets a stub part (`sources: discovered`). State lives in the `apkaudio_bim-state` volume, not the
library repo. `DELETE /api/bim/instance?key=` forgets one (gateway credential).

## The bench — every device, terminal and connection (`/api/bim/bench`)

`GET /api/bim/bench` is the bench as BIM holds it (`apk.bim.bench/1`, `SRC/bim/bench.py`): every device on it
as an **instance** tied to a part (`ref`, `name`, `part`, `group`, `identity` — serial / MAC / NMOS id, never an
IP — its seat on the bench sheet in mm, and its **terminals**, each with its patch-bay landing `bay` and the
capture-point `topic` that measures it), and every **connection** between two terminals (`assumed` from the
seed, `patched` when the Simulation closes a route). Each instance carries `live` { key, state } when the
registry above knows a device with the same serial or MAC; `?parts=1` adds every part it names.

A device type no catalogue names is still a part: `import_bench.py` filed each one under its brand where the
bench knows one (`google/cast-speaker`, `apple/apple-tv`), else under `unidentified/` — one part per protocol
type (`unidentified/nmos-node`, `…/dns-sd-host`, `…/avb-endpoint`), `sources: ["bench"]`, `stage: stub`, its
ports only what every instance of it showed. The seed (`SRC/bench/seed.bench.json`) was written once from the
retired `OS/Simulation/Bench.json`; after the first patch the document lives in the state volume.
`PUT|DELETE /api/bim/bench/connections/<id>` saves or removes a patch (gateway credential). A connection end is a terminal { ref, pin, terminal }, or — for a socket the device never showed,
such as an instrument's declared LAN port on the switch — its part's port { ref, port }
(`import_bench.py --fold-family`, from the Simulation's family sheets).

## The library app — its own port, :8160 (ROAD-3570)

`http://<host>:8160/library` is the BIM library browser, served by this container on its own port
(`SRC/bim/libraryapp.py`, the page and its script in `SRC/bim/ui/`). It is the owner's exception to the
no-port rule (2026-11-06): **read-only by construction** — its handler has no write route at all
(PUT/POST/DELETE answer 405); every write stays on 8150, unpublished, behind the gateway's credential.

| | |
|---|---|
| `GET /library/` | the app: category › maker rail, search as you type, the ⚡ parametric filter drawer, a part's ports and front panel |
| `GET /library/ws` | the socket (RFC 6455): `{type:'search', id, q, filters, sort, page, per}` up, `results` down; a newer query supersedes one still waiting; `changed {ids}` is pushed when a part is added, edited, re-staged or removed |
| `GET /api/bim/search` | one page `{total, page, pages, parts, facets}` — the filter drawer's facets counted server-side (each with every other filter applied); `f_<facet>=a,b`, `sort=model|maker|ports|recent` |
| `GET /api/bim/search.csv` | the whole filtered result as CSV (the drawer's 📥 Download Table) |
| `GET /api/bim/tree`, `/api/bim/parts/<id>[.svg]`, `/api/bim/health` | read-only views |

The same app is **part of the site**: the OS's 🏗 BIM Library display, Library Equipment and the CAD's
📚 Library › 🏗 BIM Library tab embed this URL in an iframe (`?mode=browse|sheet|pick`); embedded it talks
to its host over postMessage, protocol `apk.bim.library@1` (`ready`, `results` with the page as a host@1
schematic, `part`). And it **stands alone** where there is no 8160: `build_os_manifests.py` publishes the
page with the library snapshot (`OS/system/bim/library/`), where it finds no API and reads the snapshot
files beside it. `APK_BIM_LIBRARY_PORT` moves the port (0 switches it off); pages find it as this host on
8160 unless told otherwise (OS: `?bimLibrary=` or localStorage `apkos.bimLibraryUrl`; CAD:
`#…?bimLibrary=` or `cad.bimLibraryUrl`).

## Calling up the library — `/library/picker.js` (ROAD-3575)

"Anytime there is a drawing or placing or adding … we should be able to call up the library." A page
does not wire its own iframe; it loads the picker loader and asks:

```html
<script src="http://<host>:8160/library/picker.js"
        onerror="this.remove(); var s=document.createElement('script');
                 s.src='https://apk.audio/APK%3AOS/system/bim/library/picker.js'; document.head.append(s)"></script>
<script>
  const [{ bim, ref }] = await APKLibrary.pick({ filter: { q: '34401', category: 'Test & Measurement' } });
  const many = await APKLibrary.pick({ multiple: true });                     // Done returns them all
  APKLibrary.dragSource(row, { bim, ref });                                   // a drag onto a drawing
  canvas.addEventListener('drop', (e) => { const item = APKLibrary.readDrop(e); /* {bim, ref} | null */ });
</script>
```

| | |
|---|---|
| `APKLibrary.pick({filter?, multiple?, title?})` | the library app over the page (iframe, `mode=pick`) → `Promise<[{bim, ref}]>`; ✕ / Esc / outside **rejects** (`AbortError`, `code: 'cancelled'`). `filter` is the app's query: `q`, `category`, `maker`, `sort`, any facet (`f_<facet>`). Picking a project's unplaced devices waits for the IFC occurrence model (ROAD-3581) |
| `APKLibrary.dragSource(el, item \| () => item)` | `el` drags `application/x-apk-bim` (JSON `{bim, ref}`) and `text/plain` = the part id; every row of the app itself is one too |
| `APKLibrary.readDrop(e)`, `.carries(e)` | the drop side: the item, or null |

`bim` is the part as the CAD draws it (`part.block`: id, names, ports); `ref` is its **BIM reference**
`{part, url, rev, source}` — every search row, socket result, block view and part answer carries one
(`part.ref`); `url` resolves to `/api/bim/parts/<id>`, absolute in a pick; `rev` is the first 16 hex of the
part's canonical sha-256 and moves when the part does. The IFC GlobalId joins the ref with ROAD-3579 (a
TODO slot in the contract); storing refs on placed elements is ROAD-3576.

**Fallback.** The loader opens the app beside it: `/library/` on 8160, or `library.html` when it was loaded
from the published snapshot (`OS/system/bim/library/picker.js`, written by `build_os_manifests.py`) — and
the published copy when 8160 does not answer its health probe. **Contract:** `SRC/bim/ui/contract/library@1/`
(schema + one sample of every message, `validate.mjs` vendored from the CAD's contract), served at
`/library/contract/…`; `node --test SRC/tests/ui/library-contract.test.mjs` checks the samples and what the
loader builds.

## The FM handover — COBie 2.4 (`/api/bim/cobie`, ROAD-3598)

`GET /api/bim/cobie?rig=bench` answers the bench's COBie 2.4 workbook (`&format=xlsx` default, `ods`, or
`csv` = a zip of one CSV per sheet); `?rig=<drawing>[&project=]` does the same for a CAD drawing's stored
`.ifc` twin. COBie is a **report** of the IFC, never a model: the server builds `bom.ifc` (every kit
expanded) and POSTs it to the **FM handover worker** (`SRC/workers/ifcfm/cobie_worker.py`), the `ifcfm`
service of this stack (`Storage-BIM-ifcfm`, `:8170` on the stack network, **never published**). The worker
is its own image (`Docker/ifcfm-worker/`) because ifcfm / IfcOpenShell are LGPL-3.0-or-later
(`SRC/workers/ifcfm/NOTICE.md`); the BIM server image stays MIT and standard library. Pins: the matched
ifcopenshell 0.8.5 / ifcfm 0.8.5 pair, on which every cobie24 sheet extracts (Coordinate included);
`X-APK-COBie-Skipped` names any sheet a worker had to leave empty. 503 when the worker is off
(`APK_BIM_IFCFM=` / `config.ini [cobie]`) or unreachable.

## Each device's default GUI

The node binds every discovered device to its family's template and publishes the panel retained at
`APK.audio/System/Gui/Panels/<key>` ("the item itself presents the interface"). `panels.py` listens and keeps
only each panel's identity (key, topic, model, VISA resource, serial, write topic, placements). So:

- every instance in `/api/bim/instances` carries `panel` — its default GUI — matched by VISA resource
  (`TCPIP0::` = `TCPIP::`), else serial + model;
- every part in `/api/bim/parts` carries `gui: true` when a live device of that model presents a panel
  (the picker shows `▶ GUI`);
- `GET /api/bim/parts/<maker>/<model>/live` lists that part's bench devices, each with its panel.

Connected + discovered + known + a panel ⇒ an editor goes straight to that panel. `APK_BIM_BROKER` (default
`broker`) switches it on; `/api/bim/health` reports the connection and the panel count.

## Errors

Every error reply is `{"error", "code", "status"}`; `code` is a `contracts/problems` code (`http_not_found`,
`bad_input`, `http_server_error`), so a page shows the bench's problem card. The picker does.

## Layout

```
Docker/            Dockerfile + docker-compose.yml (service `bim`, container Storage-BIM)
SRC/bim/           the server — standard library only
    part.py        the part shape, slugs, normalise/validate/merge
    store.py       the library on disk + the in-memory index (search, facets, save, delete)
    ifc.py         IFC4X3_ADD2 writer (deterministic GlobalIds)
    render.py      front-panel SVG, OcaBin view
    instances.py   the bench's devices, tied to parts, remembered after they die
    panels.py      each device's default GUI: its retained panel on the bus
    ui/library-picker.js   the one picker, served as /library/picker.js (APKLibrary)
    server.py      HTTP routes
SRC/importers/     import_all.py — folds every source into the library (allowlist + audit)
                   enrich_from_pages.py — fills a stub from its maker's own page (never a reseller, never an edited part)
                   sync_symbols_seeds.py <Seeds> — every Symbols seed a part; fills only gaps, marked stage 'seeded' (AI-enriched, unverified)
                   reclassify_other.py — files 'Other' parts from their own words, ports or maker
                   fold_panels.py — moves each model's panel frames, .gui, .komand and roles INTO its part
                   generate_panels.py [--check] — writes the family repos' .gui/.komand/templates FROM the parts
SRC/library/       THE DATA — its own git repository (one part per file)
SRC/tests/         SRC/tests/run.sh — the whole suite in its own pinned venvs (tests/requirements-test.txt +
                   workers/ifcfm/requirements.txt), IFC tests included; a toolchain skip fails the run (ROAD-3735).
                   python3 -m unittest discover -s SRC/tests still runs bare, IFC tests skipped
```

## Run it

```bash
# with the portal (the gateway routes /api/bim/* here)
docker compose -f 'PODS/POD.databus/DATABUS.Broker.MQTT/Docker/docker-compose.portal-broker.yml' up -d bim gateway
# alone
docker compose -f 'PODS/POD.database/DATABASE.server.BIM/Docker/docker-compose.yml' up -d --build
# by hand
cd PODS/POD.database/DATABASE.server.BIM/SRC && python3 -m bim.server --library library --port 8150
```

## The API

| Route | |
|---|---|
| `GET /api/bim/parts?q=&maker=&category=&class=&stage=&connector=&ru=&has_image=1&has_ports=1&sort=&offset=&limit=` | search (summaries; `full=1` for whole parts) |
| `GET /api/bim/facets?<same filters>[&facet_limit=0]` | left-rail counts; each facet ignores its own filter |
| `GET /api/bim/parts/<maker>/<model>` · `.ifc` · `.svg` · `.oca` | one part, and its derived views |
| `GET /api/bim/makers[?q=&sort=parts&limit=]` · `/makers/<maker>` | makers |
| `GET /api/bim/stats` · `/schema` · `/health` | census, vocabularies, liveness |
| `PUT` / `DELETE /api/bim/parts/<maker>/<model>` | save / remove — the gateway asks for the bench credential |

## The rules

- **The path is the id.** `qsc/core-110f` is `SRC/library/qsc/core-110f.bim.json`; a PUT whose body id
  is not its path is a 409.
- **Unknown is absent.** No field is ever 0 or null for "nobody knows". Millimetres, kilograms, watts.
- **Derived things are never stored**: stage, height from RU, BTU from watts, IFC, SVG, OcaBin.
- **Saved edits win.** A part saved through the server carries `edited` in `sources`; the importer
  never overwrites it.
- **The library is its own last source.** Lists that moved here were deleted where they lived, so a
  re-import reads the existing library as its lowest layer and never drops a part (`--fresh` is the
  exception, and says so).
- **No prices, no internal or vendor ids, no project/customer/location data, no internal hosts.** The
  Symbols seeds are read through an allowlist; project builds, quote lines and charges are skipped;
  `audit()` fails the import if anything of that kind is found in any part.

MIT Licence. Free, for everyone, for ever.

<!-- wiki:smoke -->
**Smoke test** — ✅ PASS 3/3 since 2026-11-12 00:15 EST — [results](Documentation/%F0%9F%A7%A9Manual%20and%20Artifacts/SMOKE.md)
<!-- /wiki:smoke -->
