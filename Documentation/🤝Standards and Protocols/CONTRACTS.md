# Contracts: DATABASE.server.BIM

Line numbers point into `SRC/`. The generated list of containers and variables is [INTERFACES.md](../%F0%9F%A7%A9Manual%20and%20Artifacts/INTERFACES.md).

## Ports

| Port | Service | Published | Kept at |
|---|---|---|---|
| 8150 | BIM API, reads and writes, no auth | no; `bim:8150` behind the gateway | `bim/server.py:570`, `Docker/docker-compose.yml` |
| 8160 | library app, read-only, WebSocket | yes, the owner's exception | `bim/server.py:587`, `bim/libraryapp.py` |
| 8170 | COBie worker | no | `workers/ifcfm/cobie_worker.py:199` |

## HTTP API on 8150 (prefix `/api/bim`, also without it)

The full route list with comments is the module docstring of `bim/server.py`. `do_GET` is at `:226`, `do_PUT` at `:408`, `do_DELETE` at `:534`.

| Method and route | Result |
|---|---|
| GET `/health` | `{ok, parts, library, panels, invalid}` (`:236`) |
| GET `/stats`, `/schema` | census; `apk.bim.part/1` vocabularies (`:242`, `:244`) |
| GET `/facets`, `/parts`, `/search`, `/tree`, `/connectors` | search and browse (`:326`-`:343`) |
| GET `/makers[/<maker>]` | makers (`:367`) |
| GET `/parts/<maker>/<model>[.ifc\|.svg\|.oca\|.json]` | part and views (`:131`, `:381`) |
| GET `/parts/<maker>/<model>/live` | bench devices of the part |
| GET `/instances`, `/instance?key=` | discovered devices (`:247`, `:323`) |
| GET `/bench`, `/bench.ifc`, `/bench/systems`, `/bench/unconnected`, `/bench/frame` | the bench |
| GET `/bom`, `/bom.ifc`, `/cobie`, `/rollup` | bill of materials, COBie 2.4, load/heat/weight |
| GET `/site.ifc`, `/site.json` | the site model |
| GET `/collection` | what the bench owns (`:258`) |
| GET `/projects[/<id>[.ifc]]` | IfcProjects and their occurrences (`bim/projects.py`) |
| PUT `/parts/<maker>/<model>` | save a validated part; body id must agree with the path |
| PUT `/parts/<maker>/<model>.ifc[?dry_run=1]` | IFC import |
| DELETE `/parts/<maker>/<model>` | remove |
| PUT `/collection/<maker>/<model>` `{shelf: n}` | 0 to 999 spares (`:410`) |
| PUT `/bench/systems/<id>`, `/bench/connections/<id>`, `/bench/mounts/<ref>`; DELETE for the first two | patch, plan, rack mount (`:426`-`:458`) |
| PUT/DELETE `/projects/...` | import, place, free, per-instance ports |
| DELETE `/instance?key=` | forget a device (`:540`) |

Rules: a path and id that disagree give 409. A mount that breaks a rack rule gives 422 with `problems[]` (`bim/racks.py`). A terminal in use gives 409 `bench_terminal_in_use`. The body limit is 4 MiB (`bim/server.py` `MAX_BODY`).

Every error body is `{error, code, status}`. The `code` is in `contracts/problems/problems.json` (`bim/server.py:202`). Replies carry `Access-Control-Allow-Origin: *`.

## Library app on 8160 (`bim/libraryapp.py`)

| Route | Result |
|---|---|
| GET `/library/` and `/library/<file>` | the app |
| GET `/library/ws` | RFC 6455 socket; `search` up, `results` and `changed` down |
| GET `/api/bim/search`, `/search.csv`, `/tree`, `/connectors`, `/parts/<id>[.svg\|.json]`, `/health` | read-only views |
| GET `/library/picker.js` | `APKLibrary` loader |
| GET `/library/contract/...` | `apk.bim.library@1` schema and samples |
| GET pass-through `APK_BIM_CAD` prefixes and `APK_BIM_OSAPI` `instrument/{api,families,panel}` | read-only proxy (`:129`-`:134`) |
| PUT, POST, DELETE, PATCH | 405 (`:446`) |

## Browser contract, `APKLibrary` (`bim/ui/library-picker.js`)

- `pick({filter?, multiple?, title?})` returns `Promise<[{bim, ref}]>`. A cancel rejects with `AbortError`.
- `dragSource(element, item)` and `readDrop(event)` use MIME `application/x-apk-bim` (`:111`, `:121`).
- `liveDevices`, `defaultGuiFor`, `openDefaultGui` (`:269`-`:284`).
- The postMessage protocol is `apk.bim.library@1`, schema in `bim/ui/contract/library@1/`.

## Document schemas

| Schema | Meaning | Kept at |
|---|---|---|
| `apk.bim.part/1` | a part | `bim/part.py:70` |
| `apk.bim.bench/1` | instances, terminals, connections, shelf | `bim/bench.py:71` |
| `apk.bim.bom/1` | bill of materials | `bim/bom.py:50` |
| `apk.bim.projects/1` | projects | `bim/projects.py:28` |
| `apk.bim.collection/1` | owned parts | `bim/collection.py:37` |

The TypeScript side of the part and bench shapes is in `contracts/src/bim-part.ts` and `bim-bench.ts`.

## State files (volume `apkaudio_bim-state`)

`instances.json` (`bim/instances.py:121`), `bench.json` with its twin `bench.ifc` (`bim/bench.py:232`, `:332`), `projects.json` (`bim/projects.py:71`). The seed is `bench/seed.bench.json`.

## MQTT

| Topic | Direction | Content | Kept at |
|---|---|---|---|
| `APK.audio/System/Gui/Panels/+` | subscribe | retained device panels; only the identity is kept | `bim/panels.py:25`, `:64` |
| `APK.audio/System/Log/bim-library/<level>` | publish | contracts LogLine, `schemaVersion 1`, at most 20 lines a minute for each socket | `bim/libraryapp.py:232`-`:255` |

## Environment variables

| Name | Default | Kept at |
|---|---|---|
| `APK_BIM_LIBRARY`, `APK_BIM_HOST`, `APK_BIM_PORT` | `library`, `0.0.0.0`, `8150` | `bim/server.py:568` |
| `APK_BIM_LIBRARY_PORT` | `8160`; `0` is off | `bim/server.py:587` |
| `APK_BIM_BROKER`, `APK_BIM_BROKER_PORT`, `APK_MQTT_USERNAME`, `APK_MQTT_PASSWORD` | empty (compose: `broker`), `1883` | `bim/server.py:573` |
| `APK_BIM_DISCOVERY` | empty (compose: `http://os-api:8080/discovery`) | `bim/server.py:578` |
| `APK_BIM_STATE`, `APK_BIM_BENCH_SEED` | `state`, the seed file | `bim/server.py:580` |
| `APK_BIM_TRUST_SECS`, `APK_BIM_RECENT_SECS`, `APK_BIM_POLL_SECS` | 300, 604800, 30 | `bim/instances.py:47` |
| `APK_BIM_NMOS_QUERY` | empty is off | `bim/instances.py:50` |
| `APK_BIM_RELOAD_SECS` | 2 | `bim/store.py:52` |
| `APK_BIM_CONFIG` | `bim/config.ini` | `bim/cobie.py:40` |
| `APK_BIM_IFCFM` | `config.ini [cobie]`; empty is off | `bim/cobie.py:36` |
| `APK_BIM_MODEL_STORE` | `config.ini [files] ifc_store` | `bim/bom.py:175` |
| `APK_BIM_CAD`, `APK_BIM_OSAPI` | empty is off | `bim/libraryapp.py:454` |
| `APK_BIM_CONNECTORS` | vendored `connectors.json` | `bim/libraryapp.py:212` |
| `APK_BIM_LOG` | off | `bim/server.py:168` |
| `APK_IFCFM_HOST`, `APK_IFCFM_PORT`, `APK_IFCFM_SRC`, `APK_IDS` | `0.0.0.0`, 8170 | `workers/ifcfm/cobie_worker.py:45`-`:199` |

`bim/config.ini` sections: `[site]` (IFC spatial spine), `[files]`, `[frame]`, `[propose]`, `[cobie]`.

## Command line

- `python3 -m bim.server [--library] [--host] [--port]`
- `python3 importers/import_all.py [--symbols DIR] [--dry-run] [--fresh]`
- `python3 tools/ifc/write_twins.py [--check]`
- `python3 importers/generate_panels.py [--check]`

## COBie worker HTTP (inside the stack only)

`POST /cobie?format=csv|ods|xlsx` (body: IFC), `POST /ids`, `GET /health` (`workers/ifcfm/cobie_worker.py:167`-`:184`).

## External standards

ISO 16739-1:2024 (IFC4X3_ADD2), COBie 2.4, IDS (`tools/ifc/apk-av.ids`), RFC 6455. LGPL packages are isolated in the worker image (`workers/ifcfm/NOTICE.md`).

## Additions: the `.oca` view, seed sync, part files and importer arguments

| Contract | Detail | Kept at |
|---|---|---|
| `.oca` view of a part | an `OcaBin` document; its `BIMS` block is an `OcaTable` with `topic` `APK.audio/Gui/Simulation/BIMS`, headers `bim, ref, name, family, symbol, ports, inputs, outputs, connections, note, saved at`, and `refresh.source` `DATABASE.server.BIM` | `SRC/bim/render.py:95-121` |
| Port text in the `.oca` view | `side:terminal:domain:count`, joined with `; `; `side` is `in`, `out`, `conn` or `pwr` | `SRC/bim/render.py:88-93` |
| Part files | `library/<maker>/<model>.bim.json` with an IFC twin; a part and its twin are written together | `SRC/importers/sync_symbols_seeds.py:47`, `:72` |
| `APK_SYMBOLS_SEEDS` | the seed folder for `sync_symbols_seeds.py`; the argument wins, then this, then `[symbols] seeds` in `importers/sync_symbols_seeds.ini` (git-ignored) | `SRC/importers/sync_symbols_seeds.py:58-67` |
| `APK_BIM_LIBRARY` | also read by the importers | `SRC/importers/sync_symbols_seeds.py:52` |

| Command | Arguments |
|---|---|
| `importers/sync_symbols_seeds.py` | `[seeds] --library --dry-run --relabel-symbols` |
| `importers/enrich_from_pages.py` | `--library --used --limit --jobs --cache --dry-run --sitemaps --maker` |
| `importers/fold_panels.py` | `--instruments --library --plugins --instances --dry-run` |
| `importers/import_bench.py` | `--fold-family --one-cable --bench --library --out --dry-run` |
| `importers/import_acoustic_speakers.py` | `--presets --acoustic --library --write-map --check --dry-run` |
| `importers/import_control_surfaces.py` | `--library --surface --touch --check --dry-run` |
| `importers/import_cad_catalog.py` | `--catalog` (required) `--library` |
| `importers/canonical_connectors.py`, `reclassify_other.py` | `--library --dry-run` (the first also `--json`) |
| `tools/ifc/census.py` | `--library --express --psets --ids --limit --jobs --json --strict` |
| `tools/ifc/write_twins.py` | `--library --check --jobs --limit --json` |
| `tests/run.py` | `[modules] -k --except -v` |

## Messages between frames, and browser state

| Protocol or key | Direction and messages | Kept at |
|---|---|---|
| `apk.bim.library@1` | library page to host: `ready {source}`, `results {title, page, pages, total, parts, schematic?}`, `part {part, bim, ref}`, `wide {on}`; host to page: `theme {theme, tokens{bg, panel, raise, line, text, dim, accent, accentInk}}` | `SRC/bim/ui/library.html:12-35`, `:78`; `apk-bim-lens-page.js:19-48` |
| `cad.like.audio/host@1` | the block lens drives the CAD frame: `session`, `tool`, `layer`, `schematic`, `fit`, `open`; reads `ready`, `session`, `pick` | `SRC/bim/ui/apk-bim-lenses.js:297`, `:408-426` |
| `viz.like.audio/host@1` | to the viewer: `data`, `select`; from it: `ready`, `pick`, `select`, `view` | `SRC/bim/ui/apk-bim-lenses.js:447-499` |
| `{apkos: 'device', action: 'open-console', prefix, …}` | the picker asks the shell to open a device panel | `SRC/bim/ui/library-picker.js:289` |
| `localStorage` `apk.bim.library.sash` | the dragged width of the library sash | `SRC/bim/ui/apk-bim-sash.js:16-22` |

Query parameters of the library page: `api`, `socket`, `snapshot`, `mode` (`browse`, `pick`, `sheet`), `k`, `lens`, `page`, `pins` (at most 4), `theme`, `tokens`, `multiple`, `physical`, `q`, `category`, `maker`, `sort`, `connectors`, `face`, `sheet`, `own`, `cad`, `viewers`, `tpb` (`SRC/bim/ui/library.html:40-140`, `apk-bim-lens-page.js:44-435`).

## Other routes and compose contracts

- `GET /api/bim/ui/<file>` serves one file of `bim/ui/` (`SRC/bim/server.py:230-237`).
- Containers: `Storage-BIM` (publishes `APK_BIM_LIBRARY_PORT`, default 8160) and `Storage-BIM-ifcfm` (8170, inside only). Compose project `apk-audio`. `APK_UID` and `APK_GID` (default 1000) set the user (`Docker/docker-compose.yml`).
- Volume `apkaudio_bim-state` at `/srv/bim/state`; `SRC/library` is bound at `/srv/bim/library`.

## Audit coverage

Line-by-line audit, 2026-12-24.

Files read: `Docker/docker-compose.yml` (comments filtered), route lines of `SRC/bim/server.py` (`do_GET`, `do_PUT` to the part route), and, by search only, the message, storage and query names in `SRC/bim/ui/`.

First-party files not read: this audit did not read the source line by line. Not read in full: every `.py` in `SRC/bim/`, `SRC/importers/`, `SRC/tools/`, `SRC/tests/`, `SRC/workers/`; every `.js`, `.html`, `.css` in `SRC/bim/ui/`; `SRC/bim/config.ini`; the Dockerfiles; `README.md`; the data files in `SRC/bim/data/` and `SRC/bench/`. Entries of this page that come from those files were not checked again.
