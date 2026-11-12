# Delivery — DATABASE.server.BIM

- Image `database-bim:local`, context = this stack (`Docker/Dockerfile`), python:3.12-slim + `paho-mqtt>=2,<3`
  (same pin as os-api; the only dependency, for `panels.py`).
- Container `Storage-BIM`, service `bim`, port 8150 **not published** — the gateway's `handle /api/bim/*`
  (WEB.Traffic-Router `SRC/Caddyfile`, rows in `SRC/tests/routes.tsv`) is the only door; writes need the bench
  credential there.
- Included by the portal compose (`DATABUS.Broker.MQTT/Docker/docker-compose.portal-broker.yml`);
  `up-stack.sh DATABASE.server.BIM` (or `docker compose … up -d --build bim`).
- Volumes: `SRC/library` bind-mounted read-write (a save is a git diff in the library repo; the container runs as
  `APK_UID:APK_GID`); `apkaudio_bim-state` for the instance registry.
- Environment: `APK_BIM_DISCOVERY` (default `http://os-api:8080/discovery`), `APK_BIM_BROKER` (default `broker`),
  `APK_MQTT_USERNAME` / `APK_MQTT_PASSWORD`, `APK_BIM_TRUST_SECS` (300), `APK_BIM_RECENT_SECS` (7 days),
  `APK_BIM_POLL_SECS` (30). Empty discovery/broker switches that half off.
- Repositories: `LikeDotAudio/APK.audio.Docker.DATABASE.server.BIM` (private) with
  `LikeDotAudio/APK.audio.DATA.BIM.Library` (private) as the nested `SRC/library` submodule.
- Verified: `python3 -m unittest discover -s SRC/tests` (20/20); IFC validated with ifcopenshell (82 parts, 0
  schema errors); gateway route contract 79/79; live: 19/19 bench instruments linked to parts and to their panels;
  the picker driven in Chrome (BOM, Block Buddy); re-import byte-stable with and without the seeds.
- After a library change the static Acoustic site's catalogue is regenerated:
  `python3 SRC/importers/export_rack.py > …/EDITORS.Acoustic.Like.audio/vendor/bim/parts.json`.

## Delivered 2026-11-11 – 2026-11-12

From this repository's own commits (the commit message is the record):

- ROAD-3618, ROAD-3619: APK_BenchInstance.Kind names shelf; APK_Placement.Occurrence declared (`8a96f73`)
- bump SRC/library: ROAD-3664 parts (Metro16-DANTE2AVB, WBS-32me, HL-L2405W declared, PlayStation 5, Raspberry Pi, E5810, AppleTV5,3 alias) (`de82aae`)
- ROAD-3524: enricher reads JSON-LD additionalProperty and spec tab panels (`380785d`)
- ROAD-3667: the 3235's bench terminals and capture points carry the frame's slots (`d4f0f82`)
- ROAD-3622: the BIM library's tile lenses get the icon-size fader and the tile menu (`0cfdb3a`)
- bump SRC/library: 9 instrument parts' scpi = their fixed .komand tables (scpi_paths.py audit) (`1e85da8`)
- ROAD-3691: the 3235's EDAC 2 (slot 7) terminals on the bench (`bde5715`)
- bump library: 33220A Get_Secure_State spelling (`5a7ce6c`)
- bump SRC/library: Agilent's 00:30:D3 OUI on keysight/_maker.json (ROAD-3680) (`d13a0d4`)
- ROAD-3687, ROAD-3690: a part's OPEN / EDIT TOUCH PANEL; a project's IFC seats each placed occurrence on its drawing sheet (`45fc635`)
- ROAD-3688: one instance's own ports — GET/PUT/DELETE /api/bim/projects/<id>/instances/<i>/ports (`9c77973`)
- bump SRC/library: 4263A part's SCPI table + LCR panel in step with INSTRUMENT.LCR (`a042e3b`)
- bump SRC/library: selector individuals in 13 instrument parts' protocols.scpi (`0e1a22e`)
- ROAD-3706: the three BIM suites green — 6610xA twins, the Catalog lens test, validate.mjs 'pattern' (`26b88c2`)
- ROAD-3705: an unmatched project device's proxy carries ObjectType = make + model (`d068e3b`)
- ROAD-3717: a seed change to an existing device reaches the saved bench, three-way (`5f26f97`)
- ROAD-3704: EDIT TOUCH PANEL works on :8160 alone — the builder's read-only routes pass through (`00c90ba`)
- ROAD-3708: an occurrence's own ports in projects/<id>.ifc and the palette's project rows (`98937cf`)
- bump SRC/library: 54641D + Porta_one selector options (`8d44279`)
- bump SRC/library: trendnet/teg-240ws (ROAD-3719); 6 powered parts' RatedVoltage from their own inlet labels (ROAD-3707) (`9afccd9`)
- ROAD-3704: the pass-through serves .jsx as JavaScript (the frame host's comMQTT/topicMaker.jsx came as octet-stream; :8080 says text/javascript) (`b13c466`)
- chore: bump submodules (`b77ac7b`)
- wiki: lanes, README and smoke result refreshed (wiki.py + smoke.py) (`7befd2a`)
- ROAD-3737: an unnamed roster row is named by its own model string (`0058794`)
- ROAD-3735: the suite's own pinned test environment — IFC tests run by default (`cf97bfe`)
- ROAD-3738: the library page on :8160 says its toasts as LogLines (`a7a400d`)
- import_control_surfaces: SCREEN_PRESETS now live in TouchPanelBuilder js/touchPanel/screens.js (ROAD-3766) (`c3b2074`)
- ROAD-3771: ifc_read.py split along its two layers (`19e09c8`)
- ROAD-3771: bench_ifc.py split; _Model cut by what it writes (`49e6994`)
- ROAD-3782: the control-surface importer imports screens.js whole; a fit-the-window preset makes no part (`ce247a2`)

## Releases
- **Released `2.0.0`, tag `v2.0.0`** (2026-11-05, ROAD-3452, the owner's V2) — no SDK pin; every manifest says 2.0.0; GitHub release `v2.0.0`.
