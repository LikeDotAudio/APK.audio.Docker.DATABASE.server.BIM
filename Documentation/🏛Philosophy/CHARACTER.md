# Character: DATABASE.server.BIM

This server is a librarian with firm rules. It keeps one record for each device model and remembers devices after they go silent. It will not invent what it does not know.

## What it cares about

- **One list.** `bim/part.py` opens: "Every tool that used to keep its own device list ... now reads parts of this one shape from one place."
- **Memory with honesty.** `bim/instances.py`: "THE BENCH'S DEVICES, EACH TIED TO ITS PART — and remembered after it goes dark."
- **Identity over address.** "IDENTITY IS THE SERIAL / USB ID / MAC, NEVER THE IP or the port path: an address is where a device was, not who it is." (`bim/instances.py`)
- **Loss is reported.** The IFC writer collects every value with no IFC home in `lost` (`bim/bench_ifc.py:121`, `:167`).

## Voice

Long docstrings in capitals for the key idea, dated owner decisions, and plain comments that say why:

- "WRITES HAVE NO AUTH HERE, on purpose and like every service behind it" (`bim/server.py`)
- "paho-mqtt is the one dependency outside the standard library; without it, or with APK_BIM_BROKER empty, there are simply no panels." (`bim/panels.py`)
- "a line not said is never an error of the page that said it" (`bim/panels.py`, `publish`)
- "AI-enriched, unverified" marks every seeded field (`importers/sync_symbols_seeds.py`, README).

## Odd choices and scars

- **The part is stored twice** (JSON and IFC) by owner decision 1 of 2026-11-06. The save builds the IFC first, so a failure changes nothing.
- **A second, published port.** The owner asked for "a url with its own socket", so 8160 exists against the no-port rule. It has no write route at all.
- **The graveyard.** The Discovery Engine erases a buried device. This registry keeps it, so a wire or a panel control still has a target.
- **Folder mtime lies.** `bim/store.py` counts files, newest mtime and total size, because "an in-place edit never moves it" (ROAD-3562).
- **Two images for licence reasons.** The LGPL libraries live only in the worker (`workers/ifcfm/NOTICE.md`).
