# SRC/tools/ifc — IFC dev tools (IFC4X3_ADD2, ISO 16739-1:2024)

These need IfcOpenShell (`pip install ifcopenshell ifctester pytest`; pytest is needed for EXPRESS-rule
validation). The BIM server stays standard-library-only and never imports them.

| File | What it is |
|---|---|
| `apk_psets.py` → `apk-psets.ifc` | APK's own property sets (`APK_AVDevice`, `APK_Terminal`, `APK_Rigging`) declared the IFC way: `IfcPropertySetTemplate` in an `IfcProjectLibrary`. Holds only what ISO 16739-1:2024 has no name for. `STANDARD` in the script maps every other old name to its ISO home |
| `apk_ids.py` → `apk-av.ids` | the requirements as a buildingSMART **IDS** file: maker on every type, connector on every port, protocols on data ports, ratings + heat on powered types, boards, breakers, sized fasteners, SWL on rigging. `python apk_ids.py apk-av.ids model.ifc` checks a model |
| `trace.py` | signal-path tracer over `IfcRelConnectsPorts` (owner via `IfcRelNests`); flags output→output, mismatched systems, signal arriving at an output |
| `kit_report.py` | assembly weight + hardware counts without double counting; unknown weight is unknown, never 0 |
| `prototypes/` | the area agents' validating prototypes (spine + types, CAD spine, cable, rack, bench) and `stadium_sample.py`, the owner's stadium JSON rebuilt as one IFC4X3 model (0 validation errors with EXPRESS rules; all 9 IDS rules pass) |

The audit and the site-wide plan: `Documentation/🔍Audits/BIM-AND-IFC.md` here and
`Documentation/🔍Audits/IFC-CORE-DELTAS.md` at the root.
