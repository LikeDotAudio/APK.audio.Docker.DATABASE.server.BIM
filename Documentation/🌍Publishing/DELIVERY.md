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

## Releases
- **Released `2.0.0`, tag `v2.0.0`** (2026-11-05, ROAD-3452, the owner's V2) — no SDK pin; every manifest says 2.0.0; GitHub release `v2.0.0`.
