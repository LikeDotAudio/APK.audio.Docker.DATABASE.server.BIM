# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell + ifctester + pytest (pip install -r SRC/tests/requirements-test.txt).
# Never imported by the server.
"""The IFC oracle (ROAD-3579 / bim-core-1): what every .ifc the BIM server writes must pass.

  statements(f, express_rules)  IfcOpenShell schema validation (+ EXPRESS where-rules), as a list
  pset_problems(f)              every Pset_/Qto_ against the ISO 16739-1:2024 templates (name, the entity it
                                applies to, each property's name, IfcProperty class, measure and enum value);
                                every other set must be APK_* (Pset_ is reserved) and declared, property by
                                property, in apk_psets.py (ROAD-3580), on an entity its ApplicableEntity names;
                                an APK_ set no relationship attaches is held to its declaration too
  ids_results(f, path)          the buildingSMART IDS (apk-av.ids) through ifctester, one row per specification
  connection_problems(f)        every IfcRelConnectsPorts runs SOURCE -> SINK: RelatingPort SOURCE (or
                                SOURCEANDSINK), RelatedPort SINK (or SOURCEANDSINK), never a port to itself, and
                                a RealizingElement, when there is one, is a cable (IFC-CORE-DELTAS cad-6; IDS 1.0
                                cannot reach a relationship's ports, so this half of the rule is the oracle's)

Used by SRC/tests/test_ifc_oracle.py (the fixture corpus) and census.py (the whole library).
"""
from functools import lru_cache
from pathlib import Path

import ifcopenshell
import ifcopenshell.util.element
import ifcopenshell.util.pset
import ifcopenshell.validate

SCHEMA = "IFC4X3_ADD2"
TEMPLATE_SCHEMA = "IFC4X3"  # ifcopenshell.util.pset names the IFC4X3_ADD2 templates this way
IDS_PATH = Path(__file__).resolve().parent / "apk-av.ids"

# property template TemplateType -> the IfcProperty subclass a property of that template must be
PROPERTY_CLASS = {
    "P_SINGLEVALUE": "IfcPropertySingleValue",
    "P_ENUMERATEDVALUE": "IfcPropertyEnumeratedValue",
    "P_BOUNDEDVALUE": "IfcPropertyBoundedValue",
    "P_LISTVALUE": "IfcPropertyListValue",
    "P_TABLEVALUE": "IfcPropertyTableValue",
    "P_REFERENCEVALUE": "IfcPropertyReferenceValue",
}
QUANTITY_CLASS = {
    "Q_LENGTH": "IfcQuantityLength", "Q_AREA": "IfcQuantityArea", "Q_VOLUME": "IfcQuantityVolume",
    "Q_COUNT": "IfcQuantityCount", "Q_WEIGHT": "IfcQuantityWeight", "Q_TIME": "IfcQuantityTime",
    "Q_NUMBER": "IfcQuantityNumber",
}


def open_text(text):
    return ifcopenshell.file.from_string(text)


def statements(f, express_rules=True):
    """Every schema (and, with express_rules, EXPRESS where-rule) statement IfcOpenShell raises."""
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, log, express_rules=express_rules)
    return list(log.statements)


@lru_cache(maxsize=1)
def _templates():
    return ifcopenshell.util.pset.get_template(TEMPLATE_SCHEMA)


@lru_cache(maxsize=1)
def _psetqto():
    return ifcopenshell.util.pset.PsetQto(TEMPLATE_SCHEMA)


@lru_cache(maxsize=None)
def _applicable(ifc_class, predefined):
    return frozenset(_psetqto().get_applicable_names(ifc_class, predefined_type=predefined or "",
                                                     schema=TEMPLATE_SCHEMA))


def _values(prop):
    kind = prop.is_a()
    if kind == "IfcPropertySingleValue":
        return [prop.NominalValue]
    if kind == "IfcPropertyEnumeratedValue":
        return list(prop.EnumerationValues or [])
    if kind == "IfcPropertyBoundedValue":
        return [prop.UpperBoundValue, prop.LowerBoundValue, prop.SetPointValue]
    if kind == "IfcPropertyListValue":
        return list(prop.ListValues or [])
    return []


@lru_cache(maxsize=1)
def _apk():
    """APK's own declarations (apk_psets.py): set -> {property: (TemplateType, measure)}."""
    import apk_psets
    out = {}
    for table in (apk_psets.APK, apk_psets.QTO):
        for name, (_, props) in table.items():
            out[name] = {pn: (tt, measure) for pn, tt, measure, _ in props}
    return out


@lru_cache(maxsize=1)
def _apk_applies():
    """set -> the IFC entities apk_psets.py declares it for (its ApplicableEntity, comma-separated)."""
    import apk_psets
    return {name: tuple(e.strip() for e in applies.split(",") if e.strip())
            for table in (apk_psets.APK, apk_psets.QTO) for name, (applies, _) in table.items()}


def _check_apk_owner(pdef, owner, where):
    """An APK_ set on an entity its declaration does not apply to (an IfcElement set on an IfcTask ...)."""
    applies = _apk_applies().get(pdef.Name)
    if not applies or any(owner.is_a(e) for e in applies):
        return []
    return ["%s: apk_psets.py declares it for %s only" % (where, ",".join(applies))]


def _attached(pdef):
    return bool(getattr(pdef, "DefinesOccurrence", None) or getattr(pdef, "DefinesType", None))


def _check_apk(pdef, where):
    decl = _apk().get(pdef.Name)
    if decl is None:
        return ["%s: not declared in apk_psets.py" % where]
    out = []
    members = pdef.HasProperties if pdef.is_a("IfcPropertySet") else (pdef.Quantities if pdef.is_a("IfcElementQuantity") else [])
    for prop in members or []:
        row = decl.get(prop.Name)
        if row is None:
            out.append("%s.%s: not a property apk_psets.py declares" % (where, prop.Name))
            continue
        want = (PROPERTY_CLASS if pdef.is_a("IfcPropertySet") else QUANTITY_CLASS).get(row[0])
        if want and prop.is_a() != want:
            out.append("%s.%s: %s, apk_psets.py says %s" % (where, prop.Name, prop.is_a(), want))
            continue
        if pdef.is_a("IfcPropertySet"):
            for v in _values(prop):
                if v is not None and v.is_a().upper() != row[1].upper():
                    out.append("%s.%s: %s, apk_psets.py says %s" % (where, prop.Name, v.is_a(), row[1]))
            out += _check_unit(pdef.Name, prop, where)
    return out


def _check_unit(set_name, prop, where):
    """A property apk_psets.py gives a conversion-based unit (PROPERTY_UNITS: degree, litre) carries it on
    itself (IfcPropertySingleValue.Unit): the number is the part JSON's, whatever the file's project units."""
    import apk_psets
    want = apk_psets.PROPERTY_UNITS.get((set_name, prop.Name))
    if not want or not prop.is_a("IfcPropertySingleValue") or prop.NominalValue is None:
        return []
    unit = prop.Unit
    if unit is not None and unit.is_a("IfcConversionBasedUnit") and (unit.Name or "").lower() == want \
            and unit.UnitType == apk_psets.CONVERSION_UNITS[want][0]:
        return []
    return ["%s.%s: its value is in %s, but the property names no such unit (apk_psets.py PROPERTY_UNITS)" % (where, prop.Name, want)]


def _check_set(pdef, owner):
    """Problems of one property set / quantity set as it is attached to `owner`."""
    name = pdef.Name or ""
    where = "%s on %s" % (name, owner.is_a())
    if name.startswith("APK_"):
        return _check_apk(pdef, where) + _check_apk_owner(pdef, owner, where)
    if not name.startswith(("Pset_", "Qto_")):
        return []  # the APK_ naming rule is checked once per set in pset_problems
    tmpl = _templates().get_by_name(name)
    if tmpl is None:
        return ["%s: no such set in the %s templates" % (where, TEMPLATE_SCHEMA)]
    out = []
    pt = ifcopenshell.util.element.get_predefined_type(owner)
    if name not in _applicable(owner.is_a(), pt):
        out.append("%s: does not apply to %s/%s (ApplicableEntity %s)" % (where, owner.is_a(), pt, tmpl.ApplicableEntity))
    by_name = {h.Name: h for h in tmpl.HasPropertyTemplates or []}
    members = pdef.HasProperties if pdef.is_a("IfcPropertySet") else (pdef.Quantities if pdef.is_a("IfcElementQuantity") else [])
    for prop in members or []:
        h = by_name.get(prop.Name)
        if h is None:
            out.append("%s.%s: not a property of the template" % (where, prop.Name))
            continue
        want = (PROPERTY_CLASS if pdef.is_a("IfcPropertySet") else QUANTITY_CLASS).get(h.TemplateType)
        if want and prop.is_a() != want:
            out.append("%s.%s: %s, template says %s (%s)" % (where, prop.Name, prop.is_a(), want, h.TemplateType))
            continue
        if not pdef.is_a("IfcPropertySet"):
            continue
        measure = (h.PrimaryMeasureType or "").upper()
        allowed = None
        if h.TemplateType == "P_ENUMERATEDVALUE" and h.Enumerators:
            allowed = {v.wrappedValue for v in h.Enumerators.EnumerationValues}
        for v in _values(prop):
            if v is None:
                continue
            if measure and v.is_a().upper() != measure:
                out.append("%s.%s: %s, template says %s" % (where, prop.Name, v.is_a(), h.PrimaryMeasureType))
            if allowed is not None and v.wrappedValue not in allowed:
                out.append("%s.%s: %r is not one of the template's enumerators" % (where, prop.Name, v.wrappedValue))
    return out


def pset_problems(f):
    out = []
    for rel in f.by_type("IfcRelDefinesByProperties"):
        pdefs = rel.RelatingPropertyDefinition
        pdefs = list(pdefs) if isinstance(pdefs, (list, tuple)) else [pdefs]
        for pdef in pdefs:
            for owner in rel.RelatedObjects:
                out += _check_set(pdef, owner)
    for t in f.by_type("IfcTypeObject"):
        for pdef in t.HasPropertySets or []:
            out += _check_set(pdef, t)
    for pdef in f.by_type("IfcPropertySetDefinition"):  # attached or not
        if not (pdef.Name or "").startswith(("Pset_", "Qto_", "APK_")):
            out.append("%s: a set outside ISO must be named APK_*" % pdef.Name)
        elif pdef.Name.startswith("APK_") and not _attached(pdef):
            out += _check_apk(pdef, "%s (attached to nothing)" % pdef.Name)
    return out


def ids_results(f, path=IDS_PATH):
    """[(specification name, passed, applicable count, first failure reasons)] for one model."""
    from ifctester import ids
    spec = ids.open(str(path))
    spec.validate(f)
    rows = []
    for sp in spec.specifications:
        reasons = []
        for req in sp.requirements:
            for x in (getattr(req, "failures", None) or [])[:3]:  # FacetFailure is a dict in ifctester 0.8+
                reasons.append(str(x.get("reason") if isinstance(x, dict) else getattr(x, "reason", x)))
        rows.append((sp.name, bool(sp.status), len(sp.applicable_entities), reasons))
    return rows


RELATING_FLOW = ("SOURCE", "SOURCEANDSINK")
RELATED_FLOW = ("SINK", "SOURCEANDSINK")


def connection_problems(f):
    """Each IfcRelConnectsPorts that does not run SOURCE -> SINK (the schematic rule, cad-6)."""
    out = []
    for rel in f.by_type("IfcRelConnectsPorts"):
        a, z = rel.RelatingPort, rel.RelatedPort
        where = "IfcRelConnectsPorts %s (%s)" % (rel.GlobalId, rel.Name or "")
        if a == z:
            out.append("%s: joins a port to itself" % where)
            continue
        if a.is_a("IfcDistributionPort") and a.FlowDirection not in RELATING_FLOW:
            out.append("%s: RelatingPort %r is %s, not a SOURCE" % (where, a.Name, a.FlowDirection))
        if z.is_a("IfcDistributionPort") and z.FlowDirection not in RELATED_FLOW:
            out.append("%s: RelatedPort %r is %s, not a SINK" % (where, z.Name, z.FlowDirection))
        r = rel.RealizingElement
        if r is not None and not r.is_a("IfcCableSegment") and not r.is_a("IfcCableFitting"):
            out.append("%s: realized by %s, not a cable" % (where, r.is_a()))
    return out
