# Development ideas: DATABASE.server.BIM

Directions that the code shows. Roadmap items live only in the APK.audio root `roadmap.htm`.

- **BIM is the source.** The bench document is one model; the Simulation, Library Equipment and the CAD interpret it (`bim/bench.py`).
- **IFC is the interchange.** Parts, bench, site, BOM and projects all have IFC forms (ROAD-3577, ROAD-3579, ROAD-3582).
- **Project data stays outside the library.** A part carries no price; a BOM block holds `prices` (`bim/part.py`).
- **The library everywhere.** Each editor that adds a device calls the same picker (ROAD-3575, ROAD-3576 for stored refs).
- **Slots for later.** The lens bar shows 2D, 3D, 4D and Analyzer as inactive slots (`bim/ui/apk-bim-lenses.js`, ROAD-3573). The `ref` keeps room for the IFC GlobalId (ROAD-3579).
- **Proposed, not assumed, cabling.** `bim/unconnected.py` scores a far end from words and asks for a margin before it proposes one (`config.ini [propose]`).
