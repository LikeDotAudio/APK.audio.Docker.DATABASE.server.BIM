# Delivery — DATABASE.server.BIM

- Image `database-bim:local`, context = this stack (`Docker/Dockerfile`), python:3.12-slim, no pip.
- Included by the portal compose (`DATABUS.Broker.MQTT/Docker/docker-compose.portal-broker.yml`).
- No host port: the gateway route `handle /api/bim/*` (WEB.Traffic-Router `SRC/Caddyfile`, rows in
  `SRC/tests/routes.tsv`) is the only door.
- The library is bind-mounted read-write from `SRC/library`; the container runs as `APK_UID:APK_GID`.
- Verified: `python3 -m unittest discover -s SRC/tests`; IFC output validated with ifcopenshell
  (82 sampled parts, 0 schema errors); gateway route contract 79/79.
