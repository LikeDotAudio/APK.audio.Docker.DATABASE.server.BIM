# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool. The copy step is standard library; --schema needs IfcOpenShell. Never imported by the server.
"""Vendor the IFC vocabulary into SRC/bim/data/ so the BIM container stays standalone (ROAD-3580).

  python vendor_ifc_data.py            copy contracts/ifc/{mapping,connectors,units}.json and
                                       contracts/python/apkaudio_contracts/ifc_vocab.py, byte for byte
  python vendor_ifc_data.py --schema   also regenerate bim/data/ifc_schema.json from IfcOpenShell
  python vendor_ifc_data.py --check    exit 1 when a copy differs from contracts (no writes)

bim/data/ifc_schema.json is the slice of IFC4X3_ADD2 the stdlib writer and part.problems() need, as data:
each mapped type entity's attribute order and PredefinedType enumeration, every Pset_/Qto_ template that
applies to those entities (each property's TemplateType, measure and enumerators), which of them apply to
each entity + predefined type, and APK's own sets (tools/ifc/apk_psets.py) with the conversion-based
unit a property carries on itself (apk_conversion_units). tests/test_ifc_vendored.py holds
both fresh.
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1]
DATA = SRC / "bim" / "data"
CONTRACTS = SRC.parents[3] / "contracts"

# vendored path (under bim/data) -> contracts source
COPIES = {
    "ifc/mapping.json": "ifc/mapping.json",
    "ifc/connectors.json": "ifc/connectors.json",
    "ifc/units.json": "ifc/units.json",
    "ifc/signal-formats.json": "ifc/signal-formats.json",
    "ifc_vocab.py": "python/apkaudio_contracts/ifc_vocab.py",
}
SCHEMA = "IFC4X3_ADD2"
TEMPLATE_SCHEMA = "IFC4X3"
PORT = "IfcDistributionPort"
ALWAYS = ("IfcProject", "IfcProjectLibrary", PORT)


def stale():
    """[vendored path] whose bytes differ from contracts (or are missing)."""
    out = []
    for dst, src in COPIES.items():
        a, b = DATA / dst, CONTRACTS / src
        if not a.is_file() or not b.is_file() or a.read_bytes() != b.read_bytes():
            out.append(dst)
    return out


def copy():
    for dst, src in COPIES.items():
        (DATA / dst).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CONTRACTS / src, DATA / dst)


def mapped_entities(mapping):
    names = set(mapping["entities"])
    for rule in [*mapping["classes"], *mapping["categories"].values()]:
        if rule.get("entity"):
            names.add(rule["entity"])
        if (rule.get("frame") or {}).get("entity"):
            names.add(rule["frame"]["entity"])
    return sorted(names)


def schema_data():
    import ifcopenshell
    import ifcopenshell.util.pset as U
    sys.path.insert(0, str(HERE))
    import apk_psets

    S = ifcopenshell.ifcopenshell_wrapper.schema_by_name(SCHEMA)
    mapping = json.loads((DATA / "ifc" / "mapping.json").read_text("utf-8"))
    tmpl = U.get_template(TEMPLATE_SCHEMA)
    pq = U.PsetQto(TEMPLATE_SCHEMA)

    def enum_of(decl):
        for a in decl.all_attributes():
            if a.name() == "PredefinedType":
                return list(a.type_of_attribute().declared_type().enumeration_items())
        return []

    def is_sub(decl, name):
        while decl is not None:
            if decl.name() == name:
                return True
            decl = decl.supertype()
        return False

    entities, applicable, used = {}, {}, set()
    for name in [*mapped_entities(mapping), PORT]:
        d = S.declaration_by_name(name)
        items = enum_of(d)
        entities[name] = {"attributes": [a.name() for a in d.all_attributes()], "predefined": items,
                          "distribution": is_sub(d, "IfcDistributionElementType") or is_sub(d, "IfcDistributionElement")}
        per = {pt: set(pq.get_applicable_names(name, predefined_type=pt, schema=TEMPLATE_SCHEMA)) for pt in items or [""]}
        common = set.intersection(*per.values())
        # "*": the sets that apply whatever the predefined type; each predefined type lists only its extras
        applicable[name] = {"*": sorted(common), **{pt: sorted(v - common) for pt, v in per.items() if v - common}}
        for v in per.values():
            used.update(v)
    for name in ALWAYS:
        entities.setdefault(name, {"attributes": [a.name() for a in S.declaration_by_name(name).all_attributes()]})

    psets = {}
    for name in sorted(used):
        t = tmpl.get_by_name(name)
        props = {}
        for h in t.HasPropertyTemplates or []:
            row = [h.TemplateType, h.PrimaryMeasureType] if hasattr(h, "PrimaryMeasureType") else [h.TemplateType, None]
            enum = getattr(h, "Enumerators", None)
            if enum:
                row.append([v.wrappedValue for v in enum.EnumerationValues])
            props[h.Name] = row
        psets[name] = {"applicable": t.ApplicableEntity, "template": t.TemplateType, "props": props}

    apk = {}
    for table, kind in ((apk_psets.APK, "PSET_TYPEDRIVENOVERRIDE"), (apk_psets.QTO, "QTO_TYPEDRIVENOVERRIDE")):
        for name, (applies, props) in table.items():
            apk[name] = {"applicable": applies, "template": kind,
                         "props": {pn: [tt, measure] for pn, tt, measure, _ in props}}
            units = {pn: apk_psets.PROPERTY_UNITS[(name, pn)] for pn, *_ in props if (name, pn) in apk_psets.PROPERTY_UNITS}
            if units:   # the conversion-based unit each of these carries on the property (apk_conversion_units)
                apk[name]["units"] = units
    return {
        "schema": "apk.bim.ifc-schema/1", "ifc_schema": SCHEMA,
        "rule": "Generated by SRC/tools/ifc/vendor_ifc_data.py --schema from IfcOpenShell's IFC4X3_ADD2 schema and "
                "templates and tools/ifc/apk_psets.py. Data, not a dependency: the stdlib writer and part.problems() "
                "read it; tests/test_ifc_vendored.py holds it fresh.",
        "entities": entities, "applicable": applicable, "psets": psets, "apk": apk,
        "apk_units": {k: {"UnitType": v[0], "dimensions": list(v[1])} for k, v in apk_psets.UNITS.items()},
        "apk_conversion_units": {k: {"UnitType": v[0], "dimensions": list(v[1]), "measure": v[2], "factor": v[3],
                                     "si": list(v[4])} for k, v in apk_psets.CONVERSION_UNITS.items()},
    }


def schema_text():
    return json.dumps(schema_data(), indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv):
    if "--check" in argv:
        bad = stale()
        for p in bad:
            print("stale: bim/data/%s (run tools/ifc/vendor_ifc_data.py)" % p)
        return 1 if bad else 0
    copy()
    print("copied", ", ".join(COPIES))
    if "--schema" in argv:
        (DATA / "ifc_schema.json").write_text(schema_text(), encoding="utf-8")
        print("wrote bim/data/ifc_schema.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
