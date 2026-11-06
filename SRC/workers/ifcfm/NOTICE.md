# FM handover worker — third-party notice

`cobie_worker.py` is APK.audio code (MIT). The image built from `Docker/ifcfm-worker/Dockerfile` also
carries, installed from pip and never vendored into this repository:

| Package | Licence | Source |
|---|---|---|
| ifcfm 0.8.5 (IfcOpenShell `src/ifcfm`) | LGPL-3.0-or-later | https://pypi.org/project/ifcfm/0.8.5/ — pure Python, the installed package is its source; upstream https://github.com/IfcOpenShell/IfcOpenShell/tree/v0.8.5/src/ifcfm |
| ifcopenshell 0.8.5 | LGPL-3.0-or-later | https://pypi.org/project/ifcopenshell/0.8.5/ — upstream https://github.com/IfcOpenShell/IfcOpenShell/tree/v0.8.5 |
| ifctester 0.8.5 | LGPL-3.0-or-later | https://pypi.org/project/ifctester/0.8.5/ — upstream https://github.com/IfcOpenShell/IfcOpenShell/tree/v0.8.5/src/ifctester |
| pandas, numpy (ifcfm's dependencies) | BSD-3-Clause | https://pypi.org/project/pandas/ , https://pypi.org/project/numpy/ |
| odfpy | see its LICENSE (multi-licensed) | https://github.com/eea/odfpy |
| openpyxl | MIT | https://foss.heptapod.net/openpyxl/openpyxl |

The LGPL libraries are used unmodified, as installed Python packages the worker imports. Their source is
available at the links above, at the versions `requirements.txt` pins; on request we provide the exact
source of every LGPL component shipped in the image. This image is kept apart from the MIT images (the
BIM server, the portal, the softapps) so that no MIT image carries LGPL code.
