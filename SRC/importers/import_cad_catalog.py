# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE CAD'S CONCEPTS AS BIM ENTRIES (ROAD-3587 step 2).

The owner, 2026-11-06, on the CAD's "Universal Part & Concept Library": "this should be
melded into the library front end — the BIM library". The CAD keeps its own catalogue of
placeable symbols (EDITORS.CAD.Like.audio src/flow/catalog.ts: the flow set, shop parts,
schematic symbols, math & logic, adapters). Each becomes one NON-PHYSICAL BIM entry, the
way protocol/<type> parts already are, so the BIM library finds it and the picker returns
it with a ref:

    library/concept/<definition id, slugged>.bim.json
        maker "concept", category "Concepts", class "Concept · <set>", stage "declared"
        (the CAD's own definition is the source), sources ["cad-catalog"]
        ports  the definition's ports in BIM's sides and domains (control → connection +
               control, power → supply + power; a domain BIM does not have — numeric,
               logic_bool, universal, container, ancillary — becomes "signal" and is kept
               in the port's `signal`)
        ext.cad {definition, name, size, glyph, ports}  everything the CAD needs to draw the
               SAME symbol again, so placing it from the library loses nothing

Run with the catalogue dumped to JSON (esbuild bundles catalog.ts; see --help):

    python3 SRC/importers/import_cad_catalog.py --catalog catalog.json --library SRC/library
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bim import part as P  # noqa: E402
from bim import twin  # noqa: E402  (the part and its IFC twin, both or neither)

SETS = {"flow": "Flow", "shop": "Shop", "schematic": "Schematic symbol", "math": "Math & Logic", "adapter": "Adapter"}
SIDE = {"input": "input", "output": "output", "control": "connection", "power": "supply"}


def port_of(p):
    side = SIDE.get(p.get("side"), "connection")
    domain = {"control": "control", "supply": "power"}.get(side)
    raw = p.get("domain")
    if raw in P.DOMAINS:
        domain = raw
    out = {"group": p.get("id"), "terminal": p.get("label") or p.get("id"), "side": side,
           "domain": domain or "signal", "count": 1}
    if raw and raw not in P.DOMAINS:
        out["signal"] = raw
    return out


def entry(set_name, b):
    model = P.slug(b["id"])
    words = str(b.get("name") or b["id"]).replace("_", " ").title()
    part = {"schema": P.SCHEMA, "id": f"concept/{model}", "maker": "concept", "manufacturer": "Concept", "model": model,
            "name": f"{words} ({SETS[set_name]})", "description": b.get("description") or "",
            "category": "Concepts", "class": f"Concept · {SETS[set_name]}", "stage": "declared", "sources": ["cad-catalog"],
            "ports": [port_of(p) for p in b.get("ports") or []],
            "ext": {"cad": {"definition": b["id"], "name": b.get("name"), "size": b.get("size"), "glyph": b.get("glyph"),
                            "ports": b.get("ports")}}}
    return P.normalise(part)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--catalog", required=True, help="catalog.ts dumped as JSON: {flow, shop, schematic, math, adapter}")
    ap.add_argument("--library", default=str(Path(__file__).resolve().parents[1] / "library"))
    args = ap.parse_args(argv)
    sets = json.loads(Path(args.catalog).read_text("utf-8"))
    root = Path(args.library) / "concept"
    root.mkdir(parents=True, exist_ok=True)
    (root / "_maker.json").write_text(json.dumps({"id": "concept", "name": "Concept", "sector": "concepts",
                                                  "note": "not a maker: the CAD's placeable concepts (import_cad_catalog.py)"},
                                                 indent=1) + "\n", "utf-8")
    n = 0
    for set_name, blocks in sets.items():
        for b in blocks:
            part = entry(set_name, b)
            errs = P.problems(part)
            if errs:
                raise SystemExit(f"{part['id']}: {'; '.join(errs)}")
            twin.write_part(part, root / f"{part['model']}.bim.json")   # and its IFC twin
            n += 1
    print(f"{n} concept entries in {root}")


if __name__ == "__main__":
    main()
