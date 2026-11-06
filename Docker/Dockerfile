# DATABASE.server.BIM — the BIM library server: one part per device model.
#   docker compose -f 'PODS/POD.database/DATABASE.server.BIM/Docker/docker-compose.yml' up -d --build
#
# THE CONTEXT IS THIS STACK (`..`), not the repo root: everything the image
# needs is in SRC/, so the stack's own .dockerignore is the ignore list and no
# other repo's file decides what ships.
#
# STANDARD LIBRARY, plus paho-mqtt for the bus (panels.py). The server, the
# IFC4 writer and the panel renderer are plain Python.
#
# THE LIBRARY IS BAKED *AND* MOUNTED. The baked copy is what a node with no
# checkout serves (saves then live only as long as the container). The compose
# file bind-mounts the checkout's SRC/library over it, so on the bench a save
# from the Device editor or the BIM Store is a git diff in the library repo.

FROM python:3.12-slim

# paho is the one import outside the standard library: panels.py reads each
# device's default GUI (its retained panel) off the bus. Same pin as os-api.
RUN pip install --no-cache-dir "paho-mqtt>=2,<3"

WORKDIR /srv/bim
COPY SRC/bim ./bim
COPY SRC/library ./library
# The bench's seed (apk.bim.bench/1) — what a node with no state starts from; bench.py.
COPY SRC/bench ./bench
# The bench's instance memory (instances.py) — a volume, owned by the runtime user.
RUN mkdir -p /srv/bim/state && chown 1000:1000 /srv/bim/state

ENV APK_BIM_LIBRARY=/srv/bim/library \
    APK_BIM_STATE=/srv/bim/state \
    APK_BIM_PORT=8150 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

EXPOSE 8150 8160
HEALTHCHECK --interval=60s --start-period=10s --timeout=5s --retries=3 \
  CMD python3 -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8150/api/bim/health',timeout=4).status==200 else 1)"

CMD ["python3", "-m", "bim.server"]
