# Principles — DATABASE.server.BIM

1. **A device type is declared once.** Nine tools kept nine lists; now every one reads a part from here
   (`SRC/bim/store.py`). A copy anywhere else is a bug.
2. **The path is the id** (`part.part_id`, `server.PART_RE`): no index can disagree with the disk.
3. **Unknown is absent, never 0** (`part.prune`, `part.normalise`).
4. **Derived is never stored** — stage, height from RU, BTU from watts, IFC, SVG, OcaBin
   (`part.normalise`, `ifc.build`, `render`).
5. **Edits win, and nothing is dropped** — `edited` parts are never overwritten; the existing library
   is the importer's last layer (`importers/import_all.py` `PRECEDENCE`).
6. **Allowlist in, audit out.** Sources are read field by field; `audit()` fails the run on any price,
   internal id, vendor id, project/customer reference or internal host.
