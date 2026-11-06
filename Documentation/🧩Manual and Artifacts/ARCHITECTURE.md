# Architecture — DATABASE.server.BIM

```
 softapps ── /api/bim/* ──▶ Portal-Gateway (Caddy, guard_writes) ──▶ bim:8150  Storage-BIM
 (Store, Device, BOM,          /library/picker.js (APKLibrary)       │  bim.server (stdlib + paho)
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
| `ifc.py` | IFC4 writer, deterministic GlobalIds, a bounding-box body when the part has W×H×D |
| `render.py` | front-panel SVG in mm; OcaBin for the OS BIM window and the simulation |
| `instances.py` | the bench's devices tied to parts and remembered after they die; stub parts for new models |
| `panels.py` | each device's default GUI: its retained panel on the bus, matched by VISA resource (TCPIP0:: = TCPIP::) else serial + model |
| `ui/library-picker.js` | the one picker, served as `/library/picker.js`: `APKLibrary.pick` → `[{bim, ref}]`, the `application/x-apk-bim` drag source, and `liveDevices`, `defaultGuiFor`, `openDefaultGui` (the bench's boxes of a part) — in a shadow root so no page CSS reaches it |
| `server.py` | the routes (README), every error with its `contracts/problems` code |
| `importers/import_all.py` | folds every source into the library (allowlist, audit, spelling folds, classification, maker faces) |
| `importers/export_rack.py` | the rack catalogue a static site ships (Acoustic's published site) |

**Readers.** BIM Store (catalogue, product pages, "On the bench"), Device editor (catalogue + Save to Library +
Open its panel), PanelBuddy / PatchPanel (patch panels, `ext.patch_panel`), BOM / Block Buddy / Acoustic racks
(the picker), OS BIM lane (the bench's parts), Touch Panel Designer and SPOG (instances, meters), any BIM tool (`.ifc`).

**Writers.** `PUT`/`DELETE` through the gateway (bench credential); the importer; the instance registry (stub
parts, `sources: discovered`).
