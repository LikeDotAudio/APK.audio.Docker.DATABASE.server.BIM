# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""IFC IN, the importer's view of one file (bim/ifc_read.py, layer 2): the parsed file with its units
(_File), template-typed values in the part's JSON spelling, and the reverse of the hub mapping (an IFC
entity / PredefinedType / ElementType back to a category and class).
"""
import re

from . import ifc as W
from . import ifc_block
from .data import ifc_vocab as V
from .ifc_step import (
    Enum, _arg, _refs_in, deref, entities_by_type, is_type_object, parse_step, referrers, unwrap,
)


# ================================================================ the importer

NATIVE_ONLY = ("panel", "protocols", "media", "seeded", "sources", "updated_at", "aka", "model_aka", "note",
               "roles", "slots", "ext", "stage")   # what an IFC never carries (stage is derived from sources)

_PREFIX = {"EXA": 18, "PETA": 15, "TERA": 12, "GIGA": 9, "MEGA": 6, "KILO": 3, "HECTO": 2, "DECA": 1,
           "DECI": -1, "CENTI": -2, "MILLI": -3, "MICRO": -6, "NANO": -9, "PICO": -12, "FEMTO": -15, "ATTO": -18}


def _plain(v):
    """A JSON number from a STEP number: whole reals become ints (the library's own spelling)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return v
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return int(v)
    return v


def _num(v):
    v = unwrap(v) if not isinstance(v, (int, float)) else v
    return _plain(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


class _File:
    """One parsed file with what the importer asks of it, memoised."""

    def __init__(self, text):
        self.f = parse_step(text)
        self.units = self._units()
        self.unhandled = {}

    # ---- units: a foreign file may be in metres or grams
    def _unit_scale(self, u, base_exp):
        """10^x factor of an IfcSIUnit / IfcConversionBasedUnit to the project unit (mm: base_exp 3)."""
        if u is None:
            return None
        if u.type == "IFCSIUNIT":
            pre = _arg(u, 2)
            return 10.0 ** (_PREFIX.get(pre.value, 0) if isinstance(pre, Enum) else 0) * 10.0 ** base_exp
        if u.type in ("IFCCONVERSIONBASEDUNIT", "IFCCONVERSIONBASEDUNITWITHOFFSET"):
            mwu = deref(self.f, _arg(u, 3))
            if mwu and mwu.type == "IFCMEASUREWITHUNIT":
                k = _num(_arg(mwu, 0))
                inner = self._unit_scale(deref(self.f, _arg(mwu, 1)), base_exp)
                return k * inner if k is not None and inner is not None else None
        return None

    def _units(self):
        out = {"LENGTHUNIT": 1.0, "MASSUNIT": 1.0}
        for proj in entities_by_type(self.f, "IFCPROJECT") + entities_by_type(self.f, "IFCPROJECTLIBRARY"):
            ua = deref(self.f, _arg(proj, 8))
            if not ua:
                continue
            for i in _refs_in(_arg(ua, 0)):
                u = self.f.by_id.get(i)
                ut = _arg(u, 1) if u else None
                if not isinstance(ut, Enum) or ut.value not in out:
                    continue
                # length -> mm (metre * 10^3), mass -> kg (gram * 10^-3)
                k = self._unit_scale(u, 3 if ut.value == "LENGTHUNIT" else -3)
                if k:
                    out[ut.value] = k
            break
        return out

    def mm(self, v):
        n = _num(v)
        return None if n is None else _plain(round(n * self.units["LENGTHUNIT"], 6))

    def kg(self, v):
        n = _num(v)
        return None if n is None else _plain(round(n * self.units["MASSUNIT"], 6))

    # ---- property sets as the template reads them
    def sets(self, defs):
        """[(set name, set entity, {prop: plain value})] of property set definitions."""
        out = []
        for d in defs:
            if not d or d.type not in ("IFCPROPERTYSET", "IFCELEMENTQUANTITY") or not isinstance(_arg(d, 2), str):
                continue
            out.append((d.args[2], d, self.props(d)))
        return out

    def props(self, d):
        lst = _arg(d, 5) if d.type == "IFCELEMENTQUANTITY" else _arg(d, 4)
        out = {}
        for i in _refs_in(lst):
            p = self.f.by_id.get(i)
            if p is None or not isinstance(_arg(p, 0), str):
                continue
            v = self.prop(p)
            if v is not None:
                out[p.args[0]] = v
        return out

    def _with_unit(self, v, unit_ref):
        u = deref(self.f, unit_ref)
        if u is not None and u.type == "IFCCONTEXTDEPENDENTUNIT" and isinstance(_arg(u, 2), str) and v is not None:
            return {"value": v, "unit": u.args[2]}
        return v

    def prop(self, p):
        t = p.type
        if t == "IFCPROPERTYSINGLEVALUE":
            return self._with_unit(_plain(unwrap(_arg(p, 2))), _arg(p, 3))
        if t == "IFCPROPERTYBOUNDEDVALUE":
            b = {k: _plain(unwrap(_arg(p, i))) for k, i in (("upper", 2), ("lower", 3), ("set_point", 5))}
            b = {k: v for k, v in b.items() if v is not None}
            if not b:
                return None
            return self._with_unit(b, _arg(p, 4))
        if t == "IFCPROPERTYENUMERATEDVALUE":
            vals = [_plain(unwrap(x)) for x in (_arg(p, 2) or [])]
            return {"__enum__": vals}
        if t == "IFCPROPERTYLISTVALUE":
            vals = [_plain(unwrap(x)) for x in (_arg(p, 2) or [])]
            return {"__list__": vals}
        if t.startswith("IFCQUANTITY"):
            return {"__qty__": t, "value": _plain(unwrap(_arg(p, 3)))}
        self.unhandled[t] = self.unhandled.get(t, 0) + 1
        return None

    def defs_of(self, entity):
        """Property set definitions of an object: a type's HasPropertySets, an occurrence's
        IfcRelDefinesByProperties."""
        if is_type_object(entity.type):
            return [self.f.by_id.get(i) for i in _refs_in(_arg(entity, 5))]
        out = []
        for rel in referrers(self.f, entity.id, "IFCRELDEFINESBYPROPERTIES", 4):
            out += [self.f.by_id.get(i) for i in _refs_in(_arg(rel, 5))]
        return out


# ---- template-typed values -> the part's JSON spelling

def _template(set_name):
    return W.template(set_name)


def _json_value(set_name, name, v, dropped):
    """A property's value in the ifc block's spelling, per its template; None (and a report) otherwise."""
    row = _template(set_name).get(name)
    if not row:
        dropped.append("%s.%s: not a property of the IFC4X3 template" % (set_name, name))
        return None
    kind = row[0]
    if isinstance(v, dict) and "__qty__" in v:
        return v["value"] if kind.startswith("Q_") else None
    if kind == "P_BOUNDEDVALUE":
        if isinstance(v, dict) and "unit" in v and "value" in v:
            dropped.append("%s.%s: a bounded value in %s is not kept (never converted)" % (set_name, name, v["unit"]))
            return None
        return ifc_block._compact(v) if isinstance(v, dict) else v
    if kind == "P_ENUMERATEDVALUE":
        vals = v.get("__enum__") if isinstance(v, dict) else [v]
        vals = [x for x in vals or [] if x is not None]
        return (vals[0] if len(vals) == 1 else vals) or None
    if kind == "P_LISTVALUE":
        vals = v.get("__list__") if isinstance(v, dict) and "__list__" in v else [v]
        return [x for x in vals if x is not None] or None
    if kind == "P_SINGLEVALUE":
        if isinstance(v, dict) and ("__enum__" in v or "__list__" in v):
            vals = v.get("__enum__") or v.get("__list__") or []
            return vals[0] if len(vals) == 1 else None
        return v
    dropped.append("%s.%s: %s values are not kept in a part" % (set_name, name, kind))
    return None


# ---- the reverse of the hub mapping (foreign types)

def _rule_word(rx):
    """The literal class word of an anchored rule like ^(loudspeaker|smart speaker)$, else None."""
    m = re.fullmatch(r"\^\(?([a-z0-9 /&+-]+?)(?:\|[^)]*)?\)?\$", rx or "")
    return m.group(1).title() if m else None


def reverse_mapping(entity, predefined, element_type):
    """(category, class) a foreign IFC type reads as: the first class rule giving exactly this type,
    else the category whose fallback does, else the first category on this entity; class is the
    ElementType where the type has one."""
    m = V.mapping()
    category, cls = None, element_type or None
    for r in m["classes"]:
        if r.get("entity") == entity and (r.get("predefined") or "NOTDEFINED") == predefined:
            if not cls:
                cls = r.get("element_type") or _rule_word(r.get("class"))
            category = category or r.get("category")
            if category:
                break
    if category is None:
        exact = [c for c, r in m["categories"].items() if r.get("entity") == entity and r.get("predefined") == predefined]
        loose = [c for c, r in m["categories"].items() if r.get("entity") == entity]
        category = (exact or loose or ["Other"])[0]
    return category, cls


def _same_type(got, written):
    """Does type_for's answer give back the written type? A written type without an ElementType that is
    not USERDEFINED (a foreign file's) takes whatever word the mapping adds."""
    if (got.get("entity"), got.get("predefined")) != (written.get("entity"), written.get("predefined")):
        return False
    if not written.get("element_type") and written.get("predefined") != "USERDEFINED":
        return True
    return (got.get("element_type") or None) == (written.get("element_type") or None)


def _minimal_block_type(part, written):
    """The fewest of entity / predefined_type / element_type the block must state so that
    ifc.type_for gives back the type that was written (the mapping states the rest)."""
    base = {k: v for k, v in part.items() if k != "ifc"}
    block = dict(part.get("ifc") or {})
    for keys in ((), ("entity", "predefined_type"), ("entity", "predefined_type", "element_type")):
        if keys == ("entity", "predefined_type") and written["predefined"] == "USERDEFINED":
            continue   # ifc_block.problems: a USERDEFINED block states its element_type
        trial = {k: v for k, v in block.items() if k not in ("entity", "predefined_type", "element_type")}
        vals = {"entity": written["entity"], "predefined_type": written["predefined"],
                "element_type": written.get("element_type")}
        for k in keys:
            if vals[k]:
                trial[k] = vals[k]
        if _same_type(W.type_for({**base, "ifc": trial} if trial else base), written):
            return trial
    return None   # the vendored table cannot say this type (a foreign entity): the caller reports it
