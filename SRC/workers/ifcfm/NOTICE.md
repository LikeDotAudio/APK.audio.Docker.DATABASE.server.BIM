# FM handover worker — third-party notice

`cobie_worker.py` is APK.audio code (MIT). The image built from `Docker/ifcfm-worker/Dockerfile` also
carries, installed from pip and never vendored into this repository:

| Package | Licence | Source |
|---|---|---|
| ifcfm (IfcOpenShell `src/ifcfm`) | LGPL-3.0-or-later | https://github.com/IfcOpenShell/IfcOpenShell/tree/3026407abc89e7af761328f26568db3035e051e1/src/ifcfm (the revision `requirements.txt` pins) |
| ifcopenshell | LGPL-3.0-or-later | https://github.com/IfcOpenShell/IfcOpenShell |
| ifctester | LGPL-3.0-or-later | https://github.com/IfcOpenShell/IfcOpenShell (src/ifctester) |
| odfpy | see its LICENSE (multi-licensed) | https://github.com/eea/odfpy |
| openpyxl | MIT | https://foss.heptapod.net/openpyxl/openpyxl |

The LGPL libraries are used unmodified, as installed Python packages the worker imports. Their source is
available at the links above, at the revisions `requirements.txt` pins; on request we provide the exact
source of every LGPL component shipped in the image. This image is kept apart from the MIT images (the
BIM server, the portal, the softapps) so that no MIT image carries LGPL code.
