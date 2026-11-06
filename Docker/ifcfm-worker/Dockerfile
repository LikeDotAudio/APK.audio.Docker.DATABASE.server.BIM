# DATABASE.server.BIM — the FM HANDOVER WORKER (bom-fm-6, ROAD-3598): COBie 2.4 + IDS reports from a rig IFC.
#   Built and started by Docker/docker-compose.yml as the `ifcfm` service (Storage-BIM-ifcfm) on the stack
#   network at :8170 — NEVER PUBLISHED; the BIM server asks it (GET /api/bim/cobie, bim/cobie.py).
#   By hand:
#     docker build -f PODS/POD.database/DATABASE.server.BIM/Docker/ifcfm-worker/Dockerfile PODS/POD.database/DATABASE.server.BIM
#
# Its own image on purpose: ifcfm / ifcopenshell / ifctester are LGPL-3.0-or-later (SRC/workers/ifcfm/NOTICE.md),
# the BIM server image is MIT and standard library only. The worker never stores anything: COBie is a
# report made from the IFC the BIM server hands it, POST /cobie → the workbook.

FROM python:3.12-slim

# Every pin is a PyPI release (requirements.txt: the matched ifcopenshell / ifcfm pair)
COPY SRC/workers/ifcfm/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /srv/ifcfm
COPY SRC/workers/ifcfm/cobie_worker.py SRC/workers/ifcfm/NOTICE.md ./
# the IDS the reports check against (written by SRC/tools/ifc/apk_ids.py)
COPY SRC/tools/ifc/apk-av.ids ./apk-av.ids

EXPOSE 8170
ENV APK_IFCFM_PORT=8170 \
    APK_IDS=/srv/ifcfm/apk-av.ids \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER 1000:1000
HEALTHCHECK --interval=60s --start-period=10s --timeout=5s --retries=3 \
  CMD python3 -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8170/health',timeout=4).status==200 else 1)"
CMD ["python3", "cobie_worker.py"]
