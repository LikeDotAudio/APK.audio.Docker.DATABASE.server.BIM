# Architecture — DATABASE.server.BIM

```
browser ── /api/bim/* ──▶ Portal-Gateway (Caddy, guard_writes) ──▶ bim:8150  Storage-BIM
                                                                     │  bim.server (stdlib)
                                                                     ▼
                                              SRC/library  (bind mount, its own git repo)
```

- **Readers**: BIM Store softapp, Device editor, PanelBuddy / PatchPanel (`patchPanelVendorCatalog.js`,
  class "Patch Panel", geometry in `ext.patch_panel`), OS BIM window (`.oca`), any BIM tool (`.ifc`).
- **Writers**: `PUT`/`DELETE` through the gateway (bench credential), and `importers/import_all.py`.
- **Index**: built from disk at start, patched on each write, rebuilt when a maker folder's mtime moves.
- **Facets**: each facet is counted with every other filter applied (~50 ms over 18k parts).
