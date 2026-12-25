# Architecture — DATABASE.server.BIM

```
 softapps ── /api/bim/* ──▶ Portal-Gateway (Caddy, guard_writes) ──▶ bim:8150  Storage-BIM
 (Store, Device, BOM,          /library/picker.js (APKLibrary)       │  bim.server (stdlib + paho) :8160 library app
  BlockBuddy, Acoustic,                                              ├─ store.py     ◀── SRC/library (bind mount, own repo)
  Touch Panel, SPOG, OS BIM)                                         ├─ instances.py ◀── os-api:8080/discovery/api/bench
                                                                     │                    (Discovery Engine roster, every 30 s)
                                                                     │                ──▶ apkaudio_bim-state volume
                                                                     └─ panels.py    ◀── broker: APK.audio/System/Gui/Panels/+
```

| Module | Does |
|---|---|
| `part.py` | the `apk.bim.part/1` shape, slugs (with letter folding), normalise / validate / merge / summary |
| `store.py` | the library on disk + the index: search, facets (each ignores its own filter), makers, save, delete; filters incl. `id=`, `source=`, `rack=1` |
| `ifc.py` | IFC4X3_ADD2 writer, deterministic GlobalIds, a bounding-box body when the part has W×H×D |
| `render.py` | front-panel SVG in mm; OcaBin for the OS BIM window and the simulation |
| `instances.py` | the bench's devices tied to parts and remembered after they die; stub parts for new models |
| `panels.py` | each device's default GUI: its retained panel on the bus, matched by VISA resource (TCPIP0:: = TCPIP::) else serial + model |
| `libraryapp.py` | the read-only library app, socket and CSV on 8160 |
| `lenses.py`, `collection.py` | the lens views; what the bench owns and its shelf |
| `twin.py` | writes `<model>.bim.json` and `<model>.ifc` together, or neither |
| `bench.py`, `bench_ifc*.py` | the bench document and its IFC4X3_ADD2 twin |
| `projects.py`, `instance_ports.py` | projects, placements and per-instance ports |
| `bom.py`, `cobie.py`, `rollup.py`, `racks.py` | bill of materials, COBie (asks the `ifcfm` worker), load/heat/weight, rack mounts |
| `ifc_read*.py`, `site_json.py` | IFC import; the site model as JSON |
| `unconnected.py`, `network.py` | terminals with no connection; the VLAN, subnet and stream plan |
| `ui/library-picker.js` | the one picker, served as `/library/picker.js`: `APKLibrary.pick` → `[{bim, ref}]`, the `application/x-apk-bim` drag source, and `liveDevices`, `defaultGuiFor`, `openDefaultGui` (the bench's boxes of a part) — in a shadow root so no page CSS reaches it |
| `server.py` | the routes (README), every error with its `contracts/problems` code |
| `importers/import_all.py` | folds every source into the library (allowlist, audit, spelling folds, classification, maker faces) |
| `importers/export_rack.py` | the rack catalogue a static site ships (Acoustic's published site) |

**Readers.** BIM Store (catalogue, product pages, "On the bench"), Device editor (catalogue + Save to Library +
Open its panel), PanelBuddy / PatchPanel (patch panels, `ext.patch_panel`), BOM / Block Buddy / Acoustic racks
(the picker), OS BIM lane (the bench's parts), Touch Panel Designer and SPOG (instances, meters), any BIM tool (`.ifc`).

**Writers.** `PUT`/`DELETE` through the gateway (bench credential); the importer; the instance registry (stub
parts, `sources: discovered`).

## Two processes

`Storage-BIM` (MIT, standard library plus paho-mqtt) and `Storage-BIM-ifcfm` (IfcOpenShell and ifcfm, LGPL, its own image). The server asks the worker on the stack network only.
