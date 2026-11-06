# SRC/tools/ifc — IFC dev tools (IFC4X3_ADD2, ISO 16739-1:2024)

These need IfcOpenShell (`pip install ifcopenshell ifctester pytest`; pytest is needed for EXPRESS-rule
validation). The BIM server stays standard-library-only and never imports them.

| File | What it is |
|---|---|
| `apk_psets.py` → `apk-psets.ifc` | APK's own property sets (`APK_AVDevice`, `APK_Terminal` incl. impedances, levels and `PinCount`, `APK_Part`, `APK_Identity`, `APK_Rigging`, the `APK_BaseQuantities` weight set) and the Vpp / Vpk / dBm / dBu / dBV `IfcContextDependentUnit`s, declared the IFC way: `IfcPropertySetTemplate` in an `IfcProjectLibrary`, byte-deterministic (uuid5 GlobalIds, fixed stamp). Holds only what ISO 16739-1:2024 has no name for. `STANDARD` in the script maps every other old name to its ISO home. `tests/test_apk_psets.py` holds it fresh, valid and equal to every `APK_` name in `contracts/ifc/mapping.json` |
| `apk_ids.py` → `apk-av.ids` | the requirements as a buildingSMART **IDS** file: maker on every type, connector on every port, protocols on data ports, ratings + heat on powered types, boards, breakers, sized fasteners, SWL on rigging. `python apk_ids.py apk-av.ids model.ifc` checks a model |
| `trace.py` | signal-path tracer over `IfcRelConnectsPorts` (owner via `IfcRelNests`); flags output→output, mismatched systems, signal arriving at an output |
| `kit_report.py` | assembly weight + hardware counts without double counting; unknown weight is unknown, never 0 |
| `vendor_ifc_data.py` | vendors the IFC vocabulary into `bim/data/` so the container stays standalone: byte copies of `contracts/ifc/{mapping,connectors,units}.json` and `apkaudio_contracts/ifc_vocab.py`, and (`--schema`, needs IfcOpenShell) `bim/data/ifc_schema.json`, the IFC4X3_ADD2 slice the stdlib writer and `part.problems()` read: each mapped type entity's attribute order and PredefinedType enumeration, every applicable Pset_/Qto_ template, and the `APK_` sets of `apk_psets.py`. `--check` exits 1 when a copy is stale; `tests/test_ifc_vendored.py` holds all of it fresh |
| `oracle.py` | the IFC oracle (ROAD-3579): schema + EXPRESS-rule statements, every `Pset_`/`Qto_` against the IFC4X3 templates (name, applicable entity, property class, measure, enum value), every other set `APK_*`, declared property by property in `apk_psets.py` (and its `apk_psets_*.py` modules: power, acoustic, schematic, editors, plans) on an entity its `ApplicableEntity` names, attached or not, the SOURCE → SINK rule of every `IfcRelConnectsPorts`, and the IDS through ifctester |
| `write_twins.py` | writes the stored `<model>.ifc` twin beside every `<model>.bim.json` (owner decision 1, `bim/twin.py`); idempotent, removes orphans; `--check` exits 1 on a missing, stale or orphan twin (run by `tests/test_ifc_oracle.py`). Standard library only, about 1 s for the whole library |
| `editors_census.py` | the oracle over what the **editors** write (ROAD-3582 r3): each editor's own IFC test makes its fixtures (`CAD_IFC_OUT`, `IFC_OUT`, or a stand-in `APK_IFC_PYTHON` that copies the files it is handed), SurfaceDesigner and Wirelist by a node one-liner over their writer, IPAM / Switch / MoipBuddy / Device by the BIM bench + network plan and a part. 0 statements, 0 set problems, 0 connection problems and the structural IDS specifications (subnets carry `APK_Subnet`, every space aggregated under a storey, schematic ports say their flow) on every file, else exit 1; `--ids` prints the library data gaps too |
| `census.py` | exports **every** library part with `bim/ifc.py` and prints counts. `--express` adds EXPRESS rules (about 0.3 s a part on 12 cores), `--psets --ids` the template and IDS checks. A census, not a gate (`--strict` makes it one) |
| `prototypes/` | the area agents' validating prototypes (spine + types, CAD spine, cable, rack, bench) and `stadium_sample.py`, the owner's stadium JSON rebuilt as one IFC4X3 model (0 validation errors with EXPRESS rules; all 9 IDS rules pass) |

The audit and the site-wide plan: `Documentation/🔍Audits/BIM-AND-IFC.md` here and
`Documentation/🔍Audits/IFC-CORE-DELTAS.md` at the root.

## Running the oracle

```sh
python3 -m venv /tmp/ifc-venv && /tmp/ifc-venv/bin/pip install -r SRC/tests/requirements-test.txt
cd SRC && /tmp/ifc-venv/bin/python -m unittest tests.test_ifc_oracle -v   # the fixture corpus, ~30 s
/tmp/ifc-venv/bin/python SRC/tools/ifc/census.py                           # every part, schema only, seconds
/tmp/ifc-venv/bin/python SRC/tools/ifc/census.py --express --psets --ids   # the nightly census, about 1.5 h
```

The corpus (`CORE` and `FULL` fixtures, `keithley/2400`, `ward-beck-systems/l2042`, one part per category,
one per `ext.ifc` entity, a patch panel, furniture, a cable) must give 0 validate statements with EXPRESS
rules, 0 template problems (every `APK_` set and property declared in `apk_psets.py`), each part written
as ONE type declared in an `IfcProjectLibrary` with one port per terminal nested on it, and two
byte-identical builds. Every IDS specification must pass, except the ones in `DATA_GAPS`: those ask for
a fact a part may not state (a port's connector, a network port's protocols, a powered type's voltage
and heat), and must pass exactly when the part's JSON states it — `FULL` states everything and passes all. With plain `python3` (no IfcOpenShell) the oracle
tests skip and the rest of the suite runs as before.
