# Principles — DATABASE.server.BIM

1. **A device type is declared once.** Nine tools kept nine lists; every one now reads a part from here
   (`SRC/bim/store.py`). A copy anywhere else is a bug — the one sanctioned copy is a *generated* export for a
   static site with nothing behind it (`importers/export_rack.py`), stamped GENERATED.
2. **The path is the id** (`part.part_id`, `server.PART_RE`): no index can disagree with the disk.
3. **Unknown is absent, never 0** (`part.prune`, `part.normalise`).
4. **Derived is never stored** — stage, height from RU, BTU from watts, IFC, SVG, OcaBin
   (`part.normalise`, `ifc.build`, `render`). A maker's *derived* face (icon, "N of its M parts" sector) is
   recomputed every import; a curated one (`makers.world.json`) is never touched.
5. **Edits win, and nothing is dropped.** `edited` parts are never overwritten; the existing library is the
   importer's own layer, ranked as the best source each part was built from, so a retired source (the Device
   editor's list, OS/BIM) is not outranked by a live seed (`import_all.py` `PRECEDENCE`, `lib_rank`).
6. **One model, one part.** Spellings that differ only by punctuation fold into the best-described part and stay
   searchable as `model_aka` (`fold_spellings`).
7. **Allowlist in, audit out.** Sources are read field by field; `audit()` fails the run on any price, internal
   or vendor id, project / customer / location reference or internal host. Project builds, quote lines and
   charges never enter.
8. **Re-import is byte-stable** with or without any source present (sources written in precedence order).
9. **A device is its identity, not its address.** The bench registry keys by serial / USB id / MAC
   (`instances.identity_key`); the address is where it was last seen. A device that goes dark is *remembered*
   (online → graveyard → remembered), so whatever is bound to it re-attaches when it answers again.
10. **The item presents its own interface.** A device's default GUI is the panel it publishes on the bus; this
    server only links to it (`panels.py`, identity only — never the frames). Connected + discovered + known +
    a panel ⇒ an editor goes straight to it (`openDefaultGui`).
11. **One picker, served from here.** Every page loads `/library/picker.js` (its published copy beside the OS)
    and calls `APKLibrary.pick` → `[{bim, ref}]` — no editor keeps its own copy of the picker or of the parts.
12. **Errors the bench's way.** Every error reply names its `contracts/problems` code; the picker shows the
    shared problem card with Retry.
13. **Every part is also an IFC type, and every bench an IFC model.** Saving a part writes `<model>.bim.json`
    and its byte-deterministic ISO 16739-1:2024 (`IFC4X3_ADD2`) twin `<model>.ifc` together, or neither
    (`bim/twin.py`); the bench writes `bench.json` and `bench.ifc` the same way. Standard property names first,
    declared `APK_*` sets for the rest, validated by `tools/ifc/oracle.py`, the IDS and the census. The why and
    the how for the whole site: root `Documentation/🏛Philosophy/IFC IS THE MODEL.md`.
