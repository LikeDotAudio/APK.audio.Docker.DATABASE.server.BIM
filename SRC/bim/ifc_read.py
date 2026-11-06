# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""IFC IN: read an ISO 10303-21 file and turn its IFC type(s) into apk.bim.part/1 (bim-core-7).

Two layers, standard library only:

1. A STEP reader / writer — the Python twin of contracts/src/ifc/step.ts (same value kinds, same
   string escapes, same layout), held to the same vectors (contracts/vectors/ifc/: the part files
   round-trip byte-identically, and the reader agrees with IfcOpenShell's expected.json):

       'text'          -> str ('' quotes and \\X2\\ \\X4\\ \\X\\ \\S\\ escapes decoded)
       12, -3          -> int (STEP INTEGER)
       1.  0.5  1.E-05 -> Real(value, raw)   (raw keeps the exact lexeme)
       .SINK.          -> Enum('SINK')
       #12             -> Ref(12)
       $               -> None
       *               -> DERIVED
       (a,b)           -> list
       IFCLABEL('x')   -> Typed('IFCLABEL', 'x')
       "0FF"           -> Binary('0FF')

   parse_step(text) -> StepFile(header, entities, by_id); write_step(file); get_psets(file, entity);
   ports(file, element); connections(file). Geometry is not interpreted, except the one box below.

2. The importer — `parts_from_ifc(text)` / `part_from_ifc(text)`: every IfcTypeProduct with a maker
   becomes a part (a foreign file with only occurrences gives their IfcRelDefinesByType types):

       Pset_ManufacturerTypeInformation   manufacturer / model / name / part_number
       APK_Part                           id, category, class, symbol, physical.mount (ours)
       the type entity + PredefinedType   category / class by the REVERSE of the vendored hub mapping
       + ElementType                      (foreign), and the ifc block's entity / predefined_type /
                                          element_type only where the mapping would not give them back
       Pset_ElectricalDeviceCommon, class Psets, APK_ sets, Qto_*.GrossWeight
                                          the ISO-named ifc block; the old power.* / weight_kg are
                                          derived from it (owner decision 2, bim/ifc_block.py)
       APK_AVDevice.RackUnits             physical.rack_units
       RepresentationMaps box             physical width / depth / height (mm, from the file's units)
       nested IfcDistributionPort         ports: the terminals ifc.py expanded fold back into rows
                                          (one APK_Terminal set per row), count = terminals, labels
                                          from the names that are not '<group> <n>', connector =
                                          the closed vocabulary's id for (ConnectionSubtype,
                                          ElectricalConnectionType, ConnectionGender)

   Round trip (tests/test_ifc_read.py): normalise(part_from_ifc(ifc.build(p))) == carried(normalise(p))
   for every part, where `carried()` is the part minus what ifc.py does not write (CARRIED_GAPS below:
   native-only keys, a partial box, a connector's own spelling, ...). Everything ifc.py writes comes back.

A foreign file's Psets are kept where the IFC4X3 template knows the set and the property (the
vendored bim/data/ifc_schema.json); anything else is dropped and named in the import report.
"""
import json
import math
import re
from dataclasses import dataclass, field

from . import ifc as W
from . import ifc_block
from . import part as P
from . import port_signal
from .data import ifc_vocab as V


class StepError(ValueError):
    """A malformed STEP file (contracts/problems/problems.json code bad_input)."""
    code = "bad_input"


# ---------------------------------------------------------------- values

@dataclass(frozen=True)
class Real:
    value: float
    raw: str = None


@dataclass(frozen=True)
class Enum:
    value: str


@dataclass(frozen=True)
class Ref:
    id: int


@dataclass(frozen=True)
class Typed:
    type: str
    value: object


@dataclass(frozen=True)
class Binary:
    value: str


class _Derived:
    __slots__ = ()

    def __repr__(self):
        return "DERIVED"


DERIVED = _Derived()


@dataclass
class Record:
    type: str
    args: list


@dataclass
class Entity:
    id: int
    type: str
    args: list
    complex: list = None   # a complex instance #1=(A()B()); has type '' and its parts here


@dataclass
class StepFile:
    header: list
    entities: list
    by_id: dict
    _inverse: dict = field(default=None, repr=False)


# ---------------------------------------------------------------- reading

_WS = re.compile(r"(?:\s+|/\*.*?\*/)*", re.S)
_KEYWORD = re.compile(r"!?[A-Za-z_][A-Za-z0-9_-]*")
_REF = re.compile(r"#(\d+)")
_ENUM = re.compile(r"\.([A-Za-z_][A-Za-z0-9_]*)\.")
_NUM = re.compile(r"[-+]?\d+(\.\d*)?([eE][-+]?\d+)?")
_PLAIN = re.compile(r"[^'\\]+")


class _Reader:
    def __init__(self, s):
        self.s = s
        self.i = 0

    def fail(self, msg):
        line = self.s.count("\n", 0, self.i) + 1
        raise StepError("STEP: %s at line %d" % (msg, line))

    def ws(self):
        m = _WS.match(self.s, self.i)
        self.i = m.end()
        if self.s.startswith("/*", self.i):
            self.fail("unterminated comment")

    def peek(self):
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ""

    def eat(self, ch):
        if self.peek() != ch:
            self.fail("expected '%s'" % ch)
        self.i += 1

    def keyword(self):
        self.ws()
        m = _KEYWORD.match(self.s, self.i)
        if not m:
            self.fail("expected a keyword")
        self.i = m.end()
        return m.group().upper()

    def record(self):
        t = self.keyword()
        return Record(t, self.list())

    def list(self):
        self.eat("(")
        out = []
        if self.peek() == ")":
            self.i += 1
            return out
        while True:
            out.append(self.value())
            c = self.peek()
            self.i += 1
            if c == ")":
                return out
            if c != ",":
                self.i -= 1
                self.fail("expected ',' or ')'")

    def value(self):
        c = self.peek()
        if c == "'":
            return self.string()
        if c == "(":
            return self.list()
        if c == "$":
            self.i += 1
            return None
        if c == "*":
            self.i += 1
            return DERIVED
        if c == "#":
            m = _REF.match(self.s, self.i)
            if not m:
                self.fail("bad reference")
            self.i = m.end()
            return Ref(int(m.group(1)))
        if c == ".":
            m = _ENUM.match(self.s, self.i)
            if not m:
                self.fail("bad enumeration")
            self.i = m.end()
            return Enum(m.group(1).upper())
        if c == '"':
            end = self.s.find('"', self.i + 1)
            if end < 0:
                self.fail("unterminated binary")
            v = self.s[self.i + 1:end]
            self.i = end + 1
            return Binary(v)
        if c and c in "-+0123456789":
            m = _NUM.match(self.s, self.i)
            if not m:
                self.fail("bad number")
            self.i = m.end()
            if m.group(1) is None and m.group(2) is None:
                return int(m.group())
            return Real(float(m.group()), m.group())
        if c and (c.isalpha() or c in "_!"):
            t = self.keyword()
            args = self.list()
            return Typed(t, args[0] if len(args) == 1 else args)
        self.fail("unexpected %r" % c if c else "unexpected end of file")

    def string(self):
        s = self.s
        i = self.i + 1
        out = []
        n = len(s)
        while True:
            if i >= n:
                self.fail("unterminated string")
            m = _PLAIN.match(s, i)
            if m:
                out.append(m.group())
                i = m.end()
                continue
            c = s[i]
            if c == "'":
                if s.startswith("'", i + 1):
                    out.append("'")
                    i += 2
                    continue
                self.i = i + 1
                return "".join(out)
            rest = s[i:i + 4]   # c is a backslash
            if rest.startswith("\\\\"):
                out.append("\\")
                i += 2
            elif rest in ("\\X2\\", "\\X4\\"):
                width = 4 if rest == "\\X2\\" else 8
                end = s.find("\\X0\\", i + 4)
                if end < 0:
                    self.i = i
                    self.fail("unterminated \\X2\\ or \\X4\\")
                hexs = s[i + 4:end]
                if len(hexs) % width or re.search(r"[^0-9A-Fa-f]", hexs):
                    self.i = i
                    self.fail("bad \\X2\\ or \\X4\\ hex")
                for k in range(0, len(hexs), width):
                    out.append(chr(int(hexs[k:k + width], 16)))
                i = end + 4
            elif rest.startswith("\\X\\"):
                try:
                    out.append(chr(int(s[i + 3:i + 5], 16)))
                except ValueError:
                    self.i = i
                    self.fail("bad \\X\\ hex")
                i += 5
            elif rest.startswith("\\S\\"):
                out.append(chr(ord(s[i + 3]) + 128))
                i += 4
            elif re.match(r"\\P[A-I]\\", rest):
                i += 4   # a code page switch: \S\ is read as ISO 8859-1 regardless
            else:
                out.append("\\")
                i += 1


def parse_step(text):
    """Parse a whole ISO 10303-21 file. Raises StepError (with a line number) on malformed input."""
    if not isinstance(text, str):
        raise StepError("STEP: the file is text")
    r = _Reader(text)

    def word(w):
        if r.keyword() != w:
            r.fail("expected " + w)

    word("ISO-10303-21")
    r.eat(";")
    word("HEADER")
    r.eat(";")
    header = []
    while True:
        r.ws()
        if re.match(r"ENDSEC\b", text[r.i:r.i + 7], re.I):
            break
        header.append(r.record())
        r.eat(";")
    word("ENDSEC")
    r.eat(";")
    word("DATA")
    if r.peek() == "(":
        r.list()   # DATA(name, schemas): not retained
    r.eat(";")
    entities, by_id = [], {}
    while r.peek() == "#":
        m = _REF.match(text, r.i)
        if not m:
            r.fail("bad instance name")
        r.i = m.end()
        r.eat("=")
        eid = int(m.group(1))
        if r.peek() == "(":
            r.i += 1
            parts = []
            while r.peek() != ")":
                parts.append(r.record())
            r.i += 1
            e = Entity(eid, "", [], parts)
        else:
            rec = r.record()
            e = Entity(eid, rec.type, rec.args)
        r.eat(";")
        if eid in by_id:
            r.fail("duplicate #%d" % eid)
        entities.append(e)
        by_id[eid] = e
    word("ENDSEC")
    r.eat(";")
    word("END-ISO-10303-21")
    r.eat(";")
    return StepFile(header, entities, by_id)


# ---------------------------------------------------------------- writing

def encode_string(text):
    """A STEP string literal, as bim/ifc.py s() writes it ('' and \\\\ and per-char \\X2\\ / \\X4\\)."""
    out = ["'"]
    for ch in text:
        cp = ord(ch)
        if ch == "'":
            out.append("''")
        elif ch == "\\":
            out.append("\\\\")
        elif 32 <= cp < 127:
            out.append(ch)
        elif cp <= 0xFFFF:
            out.append("\\X2\\%04X\\X0\\" % cp)
        else:
            out.append("\\X4\\%08X\\X0\\" % cp)
    out.append("'")
    return "".join(out)


def format_real(x):
    """A REAL with no source lexeme: '3.' for whole numbers, else the shortest form with '.' and 'E'."""
    return W.f(x)


def write_value(v):
    if v is None:
        return "$"
    if isinstance(v, bool):
        raise StepError("STEP has no bare boolean (use Enum('T') / Enum('F'))")
    if isinstance(v, str):
        return encode_string(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        raise StepError("STEP INTEGER expected, got %r (use Real)" % v)
    if isinstance(v, (list, tuple)):
        return "(" + ",".join(write_value(x) for x in v) + ")"
    if isinstance(v, Real):
        return v.raw if v.raw is not None and float(v.raw) == v.value else format_real(v.value)
    if isinstance(v, Enum):
        return "." + v.value + "."
    if isinstance(v, Ref):
        return "#%d" % v.id
    if isinstance(v, Typed):
        return "%s(%s)" % (v.type, write_value(v.value))
    if isinstance(v, Binary):
        return '"%s"' % v.value
    if v is DERIVED:
        return "*"
    raise StepError("not a STEP value: %r" % (v,))


def _write_record(r):
    return "%s(%s)" % (r.type, ",".join(write_value(a) for a in r.args))


def write_entity(e):
    body = "(%s)" % "".join(_write_record(p) for p in e.complex) if e.complex else _write_record(e)
    return "#%d=%s;" % (e.id, body)


def write_step(file):
    """The layout bim/ifc.py uses: one record per line, no spaces, a trailing newline."""
    return "\n".join(["ISO-10303-21;", "HEADER;", *(_write_record(h) + ";" for h in file.header), "ENDSEC;", "DATA;",
                      *(write_entity(e) for e in file.entities), "ENDSEC;", "END-ISO-10303-21;", ""])


# ---------------------------------------------------------------- helpers (step.ts twins)

def schema_of(file):
    """The schema id from FILE_SCHEMA, e.g. 'IFC4X3_ADD2'."""
    for h in file.header:
        if h.type == "FILE_SCHEMA" and h.args and isinstance(h.args[0], list) and h.args[0] \
                and isinstance(h.args[0][0], str):
            return h.args[0][0]
    return None


def entities_by_type(file, type_):
    t = type_.upper()
    return [e for e in file.entities if e.type == t]


def _refs_in(v):
    if isinstance(v, list):
        return [i for x in v for i in _refs_in(x)]
    if isinstance(v, Ref):
        return [v.id]
    return []


def inverse_index(file):
    """id -> the entities whose arguments reference it (each referrer once, file order). Cached."""
    if file._inverse is not None:
        return file._inverse
    inv = {}

    def walk(v, frm, seen):
        if isinstance(v, list):
            for x in v:
                walk(x, frm, seen)
        elif isinstance(v, Ref):
            if v.id not in seen:
                seen.add(v.id)
                inv.setdefault(v.id, []).append(frm)
        elif isinstance(v, Typed):
            walk(v.value, frm, seen)

    for e in file.entities:
        seen = set()
        for a in e.args:
            walk(a, e, seen)
        for p in e.complex or ():
            for a in p.args:
                walk(a, e, seen)
    file._inverse = inv
    return inv


def deref(file, v):
    return file.by_id.get(v.id) if isinstance(v, Ref) else None


def _arg(e, i):
    return e.args[i] if 0 <= i < len(e.args) else None


def referrers(file, eid, type_, index):
    """Referrers of `eid` of one type whose argument `index` points at it."""
    return [r for r in inverse_index(file).get(eid, ()) if r.type == type_ and eid in _refs_in(_arg(r, index))]


def unwrap(v):
    """A plain value: typed values unwrapped, reals as numbers, enums as strings (.T./.F. booleans)."""
    if v is None or v is DERIVED:
        return None
    if isinstance(v, (str, int)):
        return v
    if isinstance(v, list):
        return [unwrap(x) for x in v]
    if isinstance(v, Real):
        return v.value
    if isinstance(v, Enum):
        return {"T": True, "F": False, "U": "UNKNOWN"}.get(v.value, v.value)
    if isinstance(v, Typed):
        return unwrap(v.value)
    if isinstance(v, Ref):
        return {"ref": v.id}
    if isinstance(v, Binary):
        return v.value
    return None


_TYPE_OBJECT = re.compile(r"TYPE$|^IFCTYPE")


def is_type_object(type_):
    """IfcTypeObject and its subtypes, recognised by name (IFC2X3 / IFC4 / IFC4X3_ADD2)."""
    return type_ != "IFCRELDEFINESBYTYPE" and bool(_TYPE_OBJECT.search(type_) or re.match(r"^IFC(DOOR|WINDOW)STYLE$", type_))


def _property_value(file, p):
    """{value, measure?, unit?} of one IfcProperty* / IfcQuantity* (as step.ts propertyValue)."""
    a = p.args

    def measured(v, unit_at):
        out = {"value": unwrap(v)}
        if isinstance(v, Typed):
            out["measure"] = v.type
        unit = deref(file, _arg(p, unit_at)) if unit_at >= 0 else None
        if unit:
            out["unit"] = unit
        return out

    if p.type == "IFCPROPERTYSINGLEVALUE":
        return measured(_arg(p, 2), 3)
    if p.type in ("IFCPROPERTYLISTVALUE", "IFCPROPERTYENUMERATEDVALUE"):
        return measured(_arg(p, 2), 3 if p.type == "IFCPROPERTYLISTVALUE" else -1)
    if p.type == "IFCPROPERTYBOUNDEDVALUE":
        out = {"value": {"UpperBoundValue": unwrap(_arg(p, 2)), "LowerBoundValue": unwrap(_arg(p, 3)),
                         "SetPointValue": unwrap(_arg(p, 5))}}
        unit = deref(file, _arg(p, 4))
        if unit:
            out["unit"] = unit
        return out
    if p.type == "IFCPROPERTYREFERENCEVALUE":
        return {"value": unwrap(_arg(p, 3))}
    if p.type.startswith("IFCQUANTITY"):
        return measured(_arg(p, 3), 2)
    return {"value": unwrap(a[2] if len(a) > 2 else None)}


def _definition_props(file, d, detail):
    out = {}
    lst = _arg(d, 5) if d.type == "IFCELEMENTQUANTITY" else _arg(d, 4)
    for pid in _refs_in(lst):
        p = file.by_id.get(pid)
        if not p or not isinstance(_arg(p, 0), str):
            continue
        if p.type == "IFCCOMPLEXPROPERTY":
            out[p.args[0]] = _definition_props(file, Entity(p.id, p.type, [None, None, None, None, _arg(p, 3)]), detail)
            continue
        v = _property_value(file, p)
        out[p.args[0]] = v if detail else v["value"]
    return out


def get_psets(file, entity, detail=False):
    """Property and quantity sets, merged the way IfcOpenShell's util.element.get_psets does: the
    type's HasPropertySets first, then the occurrence's IfcRelDefinesByProperties on top."""
    out = {}

    def add(d):
        if d and isinstance(_arg(d, 2), str):
            out.setdefault(d.args[2], {}).update(_definition_props(file, d, detail))

    if is_type_object(entity.type):
        for i in _refs_in(_arg(entity, 5)):
            add(file.by_id.get(i))
        return out
    for rel in referrers(file, entity.id, "IFCRELDEFINESBYTYPE", 4):
        t = deref(file, _arg(rel, 5))
        if t:
            out.update(get_psets(file, t, detail))
    for rel in referrers(file, entity.id, "IFCRELDEFINESBYPROPERTIES", 4):
        for i in _refs_in(_arg(rel, 5)):
            add(file.by_id.get(i))
    return out


def ports(file, element):
    """The IfcDistributionPorts nested under an element (IfcRelNests, in order), plus IFC2X3's
    IfcRelConnectsPortToElement."""
    out = []
    for rel in referrers(file, element.id, "IFCRELNESTS", 4):
        for i in _refs_in(_arg(rel, 5)):
            p = file.by_id.get(i)
            if p and p.type == "IFCDISTRIBUTIONPORT":
                out.append(p)
    for rel in referrers(file, element.id, "IFCRELCONNECTSPORTTOELEMENT", 5):
        p = deref(file, _arg(rel, 4))
        if p:
            out.append(p)
    return out


def connections(file):
    """Every IfcRelConnectsPorts as {rel, relating, related, realizing}."""
    return [{"rel": r, "relating": deref(file, _arg(r, 4)), "related": deref(file, _arg(r, 5)),
             "realizing": deref(file, _arg(r, 6))} for r in entities_by_type(file, "IfcRelConnectsPorts")]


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


# ---- ports

def _reverse_system():
    m = V.mapping()["port"]["system"]
    out = {}
    for dom, sysv in m.items():
        if sysv and (sysv not in out or dom == sysv.lower()):
            out[sysv] = dom
    return out


def _reverse_flow():
    out = {}
    for side, flow in V.mapping()["port"]["flow"].items():
        out.setdefault(flow, side)
    return out


def _split_subtypes(sub):
    """ConnectionSubtype back into the vocabulary's subtypes: ifc.py joins a combo's with ' / ', and a
    subtype may hold ' / ' itself ('VGA (DE-15 / HD-15)'), so the pieces are re-joined greedily."""
    known = {e["subtype"] for e in V.connectors()["connectors"]}
    bits = [b.strip() for b in sub.split(" / ")]
    out, i = [], 0
    while i < len(bits):
        for j in range(len(bits), i, -1):
            word = " / ".join(bits[i:j])
            if word in known:
                out.append(word)
                i = j
                break
        else:
            return None
    return out


def connector_from_words(cable):
    """The port's connector text from Pset_DistributionPortTypeCable: the closed vocabulary's ids
    (' / ' between a combo's) for the entries (ConnectionSubtype x ElectricalConnectionType x
    ConnectionGender) name, else the ConnectionSubtype as the file said it. ifc.py writes a combo's
    enumerations de-duplicated, so the entries are every subtype's with a written type and gender."""
    sub = cable.get("ConnectionSubtype")
    ect = cable.get("ElectricalConnectionType")
    gen = cable.get("ConnectionGender")
    ects = ect if isinstance(ect, list) else [ect] if ect else []
    gens = gen if isinstance(gen, list) else [gen] if gen else []
    subs = _split_subtypes(sub) if ects and isinstance(sub, str) and sub.strip() else None
    if subs:
        entries = V.connectors()["connectors"]
        ids = []
        for st in subs:
            for g in gens or ["NOTKNOWN"]:
                for e in entries:
                    if e["subtype"] == st and e["ConnectionGender"] == g and e["ElectricalConnectionType"] in ects \
                            and e["id"] not in ids:
                        ids.append(e["id"])
        text = " / ".join(ids)
        if ids and [h["id"] for h in V.resolve_connectors(text)] == ids:
            return text
    # a foreign file: a spelling the vocabulary knows, wherever it was put (some writers put free
    # text in ElectricalConnectionType), else the subtype or that text as the file said it
    allowed = set((_template("Pset_DistributionPortTypeCable").get("ElectricalConnectionType") or [None, None, []])[2] or [])
    texts = [sub] + [t for t in ects if t not in allowed]
    for t in texts:
        hits = V.resolve_connectors(t) if isinstance(t, str) else []
        if hits:
            return " / ".join(dict.fromkeys(h["id"] for h in hits))
    for t in texts:
        if isinstance(t, str) and t.strip():
            return t.strip()
    return None


def _fallback_name(group, n):
    return "%s %d" % (group, n)


def _fold_row(i, members):
    """One port row from the terminals ifc.py expanded it into: [(port entity, sets)]."""
    first = members[0][1]
    term = first.get("APK_Terminal", {})
    cable = first.get("Pset_DistributionPortTypeCable", {})
    port0 = members[0][0]
    names = [_arg(p, 2) if isinstance(_arg(p, 2), str) else "" for p, _ in members]
    count = len(members)
    row = {}
    group = term.get("Group")
    if not group and "Side" not in term and names[0]:   # ifc.py always writes Side: this is not its file
        group = names[0] if count == 1 else None   # a foreign port: its name is the row's
    if group:
        row["group"] = group
    side = term.get("Side")
    if not side:
        flow = _arg(port0, 7)
        side = _reverse_flow().get(flow.value) if isinstance(flow, Enum) else None
    row["side"] = side or "connection"
    dom = term.get("Domain")
    if not dom:
        st = _arg(port0, 9)
        dom = _reverse_system().get(st.value) if isinstance(st, Enum) else None
    if dom:
        row["domain"] = dom
    connector = connector_from_words(cable)
    if connector:
        row["connector"] = connector
    sig = _arg(port0, 3)
    if isinstance(sig, str) and sig:
        row["signal"] = sig
    for key, prop in (("face", "Face"), ("block", "Block"), ("card", "Card"),
                      ("connector_as_declared", "ConnectorAsDeclared")):
        if term.get(prop) not in (None, ""):
            row[key] = term[prop]
    row["count"] = count
    hits = V.resolve_connectors(connector) if connector else []
    default_pinout = hits[0].get("pinout") if len(hits) == 1 else None
    pinout = term.get("Pinout")
    pinout = [str(x) for x in pinout] if isinstance(pinout, list) else None
    # names: one terminal is the row's terminal (unless it is just the group's name); a row of n is
    # its labels, minus the trailing '<group> <n>' the writer filled in
    if count == 1:
        name = names[0]
        if name and name != group and not (group is None and name == "PORT %d" % (i + 1)):
            row["terminal"] = name
        if pinout and pinout != default_pinout:
            row["labels"] = pinout          # ifc.py writes a one-terminal row's contact names as its Pinout
    else:
        base = group
        if base is None:   # no group: the writer named them '<terminal> <n>' or 'PORT <i+1> <n>'
            m = re.fullmatch(r"(.*) 1", names[0] or "")
            base = m.group(1) if m else None
            if base and base != "PORT %d" % (i + 1):
                row["terminal"] = base
        labels = list(names)
        while labels and base is not None and labels[-1] == _fallback_name(base, len(labels)):
            labels.pop()
        if labels:
            row["labels"] = labels
        if pinout and pinout != default_pinout:
            row["pinout"] = pinout
    if isinstance(cable.get("Protocols"), list):
        said = [str(x) for x in cable["Protocols"]]
        if said != port_signal.derived_protocols(row):   # what the row's own words name is the writer's, not the part's
            row["protocols"] = said
    for key, prop in (("source_impedance_ohm", "SourceImpedance"), ("input_impedance_ohm", "InputImpedance")):
        if isinstance(term.get(prop), (int, float)):
            row[key] = term[prop]
    for key, prop in (("nominal_level", "NominalLevel"), ("maximum_level", "MaximumLevel")):
        v = term.get(prop)
        if isinstance(v, dict) and v.get("unit") in P.LEVEL_UNITS:
            row[key] = {"value": v["value"], "unit": v["unit"]}
    return row


def _port_sets(F, port, report):
    out, ids = {}, {}
    for name, d, props in F.sets(F.defs_of(port)):
        vals = {}
        for k, v in props.items():
            jv = _json_value(name, k, v, report["dropped"]) if _template(name) else v
            if jv is not None:
                vals[k] = jv
        out.setdefault(name, {}).update(vals)
        ids.setdefault(name, d.id)
    return out, ids


def _rows(F, element, report):
    rows, run, key = [], [], None
    for p in ports(F.f, element):
        sets, ids = _port_sets(F, p, report)
        k = ids.get("APK_Terminal") or ids.get("Pset_DistributionPortTypeCable") or ("port", p.id)
        if run and k != key:
            rows.append(run)
            run = []
        run.append((p, sets))
        key = k
    if run:
        rows.append(run)
    return [_fold_row(i, members) for i, members in enumerate(rows)]


# ---- the type

def _body_box(F, t):
    """(width, depth, height) mm of the type's swept rectangle (IfcRepresentationMap), else None."""
    for mid in _refs_in(_arg(t, 6)):
        rmap = F.f.by_id.get(mid)
        shape = deref(F.f, _arg(rmap, 1)) if rmap else None
        for item in _refs_in(_arg(shape, 3)) if shape else ():
            solid = F.f.by_id.get(item)
            if not solid or solid.type != "IFCEXTRUDEDAREASOLID":
                continue
            prof = deref(F.f, _arg(solid, 0))
            if prof and prof.type == "IFCRECTANGLEPROFILEDEF":
                return F.mm(_arg(prof, 3)), F.mm(_arg(prof, 4)), F.mm(_arg(solid, 3))
    return None


def _attr(t, name):
    sch = ifc_block.schema()["entities"]
    ent = next((k for k in sch if k.upper() == t.type), None)
    order = sch[ent]["attributes"] if ent else ["GlobalId", "OwnerHistory", "Name", "Description",
                                                  "ApplicableOccurrence", "HasPropertySets", "RepresentationMaps",
                                                  "Tag", "ElementType", "PredefinedType"]
    if name not in order:
        return None
    return _arg(t, order.index(name))


def _entity_name(t):
    sch = ifc_block.schema()["entities"]
    return next((k for k in sch if k.upper() == t.type), None)


def _type_part(F, t, library_sets=(), maker=None):
    """(part, report) for one IfcTypeProduct."""
    report = {"type": "#%d=%s" % (t.id, t.type), "dropped": []}
    sets = F.sets(F.defs_of(t)) + list(library_sets)
    by = {}
    for name, _, props in sets:
        by.setdefault(name, {}).update(props)
    mti = by.pop("Pset_ManufacturerTypeInformation", {})
    apk = by.pop("APK_Part", {})
    entity = _entity_name(t)
    pre = _attr(t, "PredefinedType")
    pre = pre.value if isinstance(pre, Enum) else "NOTDEFINED"
    et = _attr(t, "ElementType")
    et = et if isinstance(et, str) and et else None
    tname = _arg(t, 2) if isinstance(_arg(t, 2), str) else None
    part = {}
    manufacturer = mti.get("Manufacturer")
    model = mti.get("ModelReference") or mti.get("ModelLabel") or tname
    pid = apk.get("PartId")
    if pid and "/" in str(pid):
        part["id"] = pid
        part["maker"] = pid.split("/", 1)[0]
    if manufacturer:
        part["manufacturer"] = manufacturer
    if model:
        part["model"] = model
    part["name"] = mti.get("ModelLabel") or tname
    if mti.get("ArticleNumber"):
        part["part_number"] = mti["ArticleNumber"]
    desc = _arg(t, 3)
    if isinstance(desc, str) and desc:
        part["description"] = desc
    for key, prop in (("category", "Category"), ("class", "Class"), ("symbol", "Symbol")):
        if apk.get(prop):
            part[key] = apk[prop]
    if entity and "category" not in part:   # a foreign type: the mapping read backwards
        cat, cls = reverse_mapping(entity, pre, et)
        part["category"] = cat
        if cls:
            part["class"] = cls
    if "id" not in part and (part.get("manufacturer") or maker) and part.get("model"):
        mk = P.slug(part.get("manufacturer") or maker)
        part["maker"] = mk
        part["id"] = P.part_id(mk, part["model"])
    if not part.get("manufacturer") and maker:
        part["manufacturer"] = maker
    phys = {}
    if apk.get("Mount"):
        phys["mount"] = apk["Mount"]
    for attr, key in W.FASTENER_SIZE:   # IfcMechanicalFastenerType.NominalDiameter / NominalLength
        size = F.mm(_attr(t, attr)) if entity == "IfcMechanicalFastenerType" else None
        if isinstance(size, (int, float)) and size > 0:
            phys[key] = size
    box = _body_box(F, t)
    if box and all(isinstance(x, (int, float)) and x > 0 for x in box):
        phys["width_mm"], phys["depth_mm"], phys["height_mm"] = box
    block = {"psets": {}, "qto": {}}
    for name in sorted(by):
        props = by[name]
        if name.startswith("Qto_") or name == V.mapping()["weight_fallback"]["set"]:
            for k, v in props.items():
                if k == "GrossWeight":
                    w = F.kg(v.get("value") if isinstance(v, dict) else v)
                    if w is not None:
                        block["qto"]["GrossWeight"] = w
                else:
                    report["dropped"].append("%s.%s: only GrossWeight is kept in the part" % (name, k))
            continue
        if not _template(name):
            report["dropped"].append("%s: not an IFC4X3 property set nor an APK_ one" % name)
            continue
        vals = {}
        for k, v in props.items():
            jv = _json_value(name, k, v, report["dropped"])
            if jv is None:
                continue
            if name == "APK_AVDevice" and k == "RackUnits":
                phys["rack_units"] = jv
                continue
            vals[k] = jv
        if vals:
            block["psets"][name] = vals
    if mti:   # the identity is the part's own; anything else the maker said stays in the block
        rest = {k: v for k, v in mti.items() if k not in ("Manufacturer", "ModelReference", "ModelLabel", "ArticleNumber")}
        rest = {k: jv for k, jv in ((k, _json_value("Pset_ManufacturerTypeInformation", k, v, report["dropped"]))
                                   for k, v in rest.items()) if jv is not None}
        if rest:
            block["psets"]["Pset_ManufacturerTypeInformation"] = rest
    block = {k: v for k, v in block.items() if v}
    part["physical"] = phys
    if block:
        part["ifc"] = block
    rows = _rows(F, t, report)
    if not rows:   # a foreign file may nest the ports on an occurrence only: the first typed one's
        for rel in referrers(F.f, t.id, "IFCRELDEFINESBYTYPE", 5):
            occ = next((o for o in (F.f.by_id.get(i) for i in _refs_in(_arg(rel, 4))) if o and ports(F.f, o)), None)
            if occ:
                rows = _rows(F, occ, report)
                report["ports_from"] = "#%d=%s" % (occ.id, occ.type)
                break
    if rows:
        part["ports"] = rows
    kit = _kit(F, t)
    if kit:
        part["assembly"] = kit
    if entity and pre == "USERDEFINED" and not et:   # CorrectPredefinedType wants the word: the class, else the name
        et = part.get("class") or part.get("name") or part.get("model")
    if entity:
        written = {"entity": entity, "predefined": pre, "element_type": et}
        part["ifc"] = dict(part.get("ifc") or {})
        mini = _minimal_block_type(part, written)
        if mini is None:
            report["dropped"].append("%s %s: the hub mapping table cannot say this type" % (entity, pre))
            mini = {k: v for k, v in part["ifc"].items() if k not in ("entity", "predefined_type", "element_type")}
        if mini:
            part["ifc"] = mini
        else:
            part.pop("ifc")
    else:
        report["dropped"].append("%s: not a type entity of the hub mapping table" % t.type)
    if F.unhandled:
        report["unhandled"] = dict(F.unhandled)
    return part, report


_PLACE = {"SITE": "site", "FACTORY": "factory"}


def _kit(F, t):
    """The part's `assembly` from its type's Type Element Aggregation (ifc.write_kit): the type aggregates
    ACCESSORY_ASSEMBLY occurrences (AssemblyPlace = place), each aggregating one element per unit whose
    APK_KitComponent names the line (PartId, Role, Line); qty = the units of a line. [] when none."""
    lines = {}
    for rel in referrers(F.f, t.id, "IFCRELAGGREGATES", 4):
        for asm in (F.f.by_id.get(i) for i in _refs_in(_arg(rel, 5))):
            if asm is None or asm.type != "IFCELEMENTASSEMBLY":
                continue
            place = _arg(asm, 8)
            place = _PLACE.get(place.value) if isinstance(place, Enum) else None
            for sub in referrers(F.f, asm.id, "IFCRELAGGREGATES", 4):
                for unit in (F.f.by_id.get(i) for i in _refs_in(_arg(sub, 5))):
                    if unit is None:
                        continue
                    kc = next((props for name, _, props in F.sets(F.defs_of(unit)) if name == "APK_KitComponent"), None)
                    if not kc or not kc.get("PartId") or not isinstance(kc.get("Line"), int):
                        continue
                    line = lines.setdefault(kc["Line"], {"part": kc["PartId"], "qty": 0, "role": kc.get("Role"),
                                                          "place": place})
                    line["qty"] += 1
    return [{k: v for k, v in lines[i].items() if v is not None} for i in sorted(lines)]


def _frame_pairs():
    """{(ASSEMBLY ENTITY, FRAME ENTITY)} of the mapping's class rules that give a rack its frame."""
    out = set()
    for r in V.mapping()["classes"]:
        fr = r.get("frame") or {}
        if r.get("entity") and fr.get("entity"):
            out.add((r["entity"].upper(), fr["entity"].upper()))
    return out


def _is_frame(F, t):
    """A rack's frame type (ifc.write_frame): aggregated into the assembly type it is the frame of. It is
    part of that part's file, not a part of its own."""
    pairs = _frame_pairs()
    if not any(t.type == fe for _, fe in pairs):
        return False
    for rel in referrers(F.f, t.id, "IFCRELAGGREGATES", 5):
        whole = F.f.by_id.get(_arg(rel, 4).id) if isinstance(_arg(rel, 4), Ref) else None
        if whole is not None and (whole.type, t.type) in pairs:
            return True
    return False


def _types(F):
    """The type objects a file offers: declared in a library, typing an occurrence, or just there
    (not a rack's frame: it belongs to the rack's type)."""
    seen, out = set(), []
    for e in F.f.entities:
        if e.type and e.type not in ("IFCRELDEFINESBYTYPE",) and is_type_object(e.type) and e.id not in seen:
            if e.type in ("IFCTYPEOBJECT", "IFCPROPERTYSETTEMPLATE") or _is_frame(F, e):
                continue
            seen.add(e.id)
            out.append(e)
    return out


def _library_apk_part(F):
    """APK_Part on an IfcProjectLibrary: what a non-physical part's file carries (ifc.py writes no type)."""
    out = []
    for lib in entities_by_type(F.f, "IFCPROJECTLIBRARY"):
        for name, d, props in F.sets(F.defs_of(lib)):
            if name == "APK_Part":
                out.append((lib, props))
    return out


def parts_from_ifc(text, maker=None):
    """[(part, report)] for every type in an IFC file. A part here is the importer's raw dict:
    run part.normalise() on it (Library.save does) before comparing or storing.
    `maker` names the manufacturer of types that do not say (a PUT's path)."""
    F = _File(text)
    out = []
    types = _types(F)
    for t in types:
        out.append(_type_part(F, t, maker=maker))
    if not types:
        for lib, apk in _library_apk_part(F):
            part, report = {}, {"type": "#%d=IFCPROJECTLIBRARY" % lib.id, "dropped": []}
            pid = apk.get("PartId")
            if pid and "/" in str(pid):
                part["id"], part["maker"] = pid, pid.split("/", 1)[0]
            if isinstance(_arg(lib, 2), str):
                part["name"] = lib.args[2]
            for key, prop in (("category", "Category"), ("class", "Class"), ("symbol", "Symbol")):
                if apk.get(prop):
                    part[key] = apk[prop]
            if apk.get("Mount"):
                part["physical"] = {"mount": apk["Mount"]}
            report["dropped"].append("not a physical element: ifc.py writes no type, so no maker / model")
            out.append((part, report))
    return out


def part_from_ifc(text, pid=None, maker=None):
    """The one part an IFC file is (or, of several types, the one whose id is `pid`), not normalised.
    Raises StepError on a malformed file and LookupError when there is no such type."""
    found = parts_from_ifc(text, maker=maker)
    if pid:
        hit = [p for p, _ in found if p.get("id") == pid]
        if hit:
            return hit[0]
        if len(found) == 1:
            return found[0][0]
        raise LookupError("no type in the file is %s (it has %s)" % (pid, ", ".join(str(p.get("id")) for p, _ in found) or "none"))
    if len(found) != 1:
        raise LookupError("the file has %d types; name the one to import" % len(found))
    return found[0][0]


# ================================================================ what ifc.py carries

def carried(part):
    """A normalised part as an IFC written by ifc.py carries it — the round trip's expectation.
    Every rule here is something the writer does not (yet) write; `gaps(part)` names which apply."""
    return _carried(part)[0]


def gaps(part):
    """The CARRIED_GAPS rules that change this (normalised) part."""
    return _carried(part)[1]


CARRIED_GAPS = {
    "native": "panel / protocols / media / sources / seeded / aka / note / roles / slots / ext / stage are native-only",
    "partial_box": "width / depth / height are written only as the body box, so only when all three are known",
    "not_physical": "a part that is not a physical element is an empty library: no maker, model, ports, physical",
    "set_not_applicable": "a set the IFC4X3 template does not apply to the entity is not written",
    "value_not_typed": "a value that does not fit its template's measure is not written",
    "power_spelling": "power.voltage_v / current_a come back in the block's spelling (a number or 'lo-hi')",
    "weight_rounding": "GrossWeight is kept to 3 decimals",
    "connector_spelling": "a connector the vocabulary resolves comes back as its canonical id(s)",
    "connector_combo": "a combo's enumerations are written de-duplicated, so it comes back as every entry they name",
    "redundant_terminal": "a one-terminal row's terminal equal to its group is one name",
    "terminal_of_many": "a many-terminal row's terminal is not written when it has a group",
    "labels": "labels past count are not written; trailing labels equal to '<group> <n>' are the writer's own",
    "pinout": "a pinout equal to the connector's default is the default; a one-terminal row's pinout and its contact "
              "labels are one Pinout, read back as labels (the library's spelling)",
    "derived_protocols": "a port's protocols list equal to the signal-formats ids its own words name is not told apart from them",
    "redundant_type": "an ifc entity / predefined_type / element_type the mapping gives anyway is not restated",
    "fastener_size": "physical.diameter_mm / length_mm are IfcMechanicalFastenerType attributes: written on a fastener only",
    "port_defaults": "a row without side / domain is written as input / signal; a count that is not a whole number >= 1 is 1",
}


def _carried(part):
    hit = set()
    p = json.loads(json.dumps(part))
    for k in NATIVE_ONLY:
        if k in p:
            p.pop(k)
            hit.add("native")
    t = W.type_for(p)
    phys = dict(p.get("physical") or {})
    if t["entity"] is None:
        out = {k: p[k] for k in ("id", "maker", "name", "category", "class", "symbol") if k in p}
        if phys.get("mount"):
            out["physical"] = {"mount": phys["mount"]}
        hit.add("not_physical")
        return P.normalise(out), sorted(hit)
    entity, pre = t["entity"], t["predefined"]
    if "rack_units" in phys and not (W.applies(entity, pre, "APK_AVDevice") and W.value("IfcInteger", phys["rack_units"])):
        phys.pop("rack_units")
        hit.add("set_not_applicable")
    dims = ("width_mm", "height_mm", "depth_mm")
    if any(k in phys for k in dims) and not all(isinstance(phys.get(k), (int, float)) and phys[k] > 0 for k in dims):
        before = dict(phys)
        for k in dims:
            phys.pop(k, None)
        if phys.get("rack_units"):   # normalise derives the height again from the rack units
            phys["height_mm"] = round(phys["rack_units"] * P.RU_MM, 2)
        if phys != before:
            hit.add("partial_box")
    if entity != "IfcMechanicalFastenerType" and any(k in phys for _, k in W.FASTENER_SIZE):
        for _, k in W.FASTENER_SIZE:
            phys.pop(k, None)
        hit.add("fastener_size")
    p["physical"] = phys
    if not W.applies(entity, pre, "Pset_ManufacturerTypeInformation"):
        hit.add("set_not_applicable")
    # the block: only what was written, in the spelling it reads back as
    block, _, _ = ifc_block.derive(p)
    wr = W.Writer(p["id"])
    psets = {}
    for name, props in (block.get("psets") or {}).items():
        if name == "Pset_ManufacturerTypeInformation" or not isinstance(props, dict):
            continue
        if not W.applies(entity, pre, name):
            hit.add("set_not_applicable")
            continue
        kept = {}
        for k, v in props.items():
            if name == "APK_AVDevice" and k == "RackUnits":
                continue
            if wr.prop(name, k, v) is None:
                hit.add("value_not_typed")
                continue
            kept[k] = _readback(name, k, v)
        if kept:
            psets[name] = kept
    qto = {}
    w = (block.get("qto") or {}).get("GrossWeight")
    if w is not None:
        qset = t.get("qto")
        if not (qset and W.applies(entity, pre, qset) and "GrossWeight" in W.template(qset)):
            qset = V.mapping()["weight_fallback"]["set"]
        if W.applies(entity, pre, qset) and wr.prop(qset, "GrossWeight", w) is not None:
            qto["GrossWeight"] = w
        else:
            hit.add("set_not_applicable")
    new_block = {k: v for k, v in (("psets", psets), ("qto", qto)) if v}
    # the old keys as the block gives them back
    power = p.get("power") or {}
    phys2 = dict(phys)
    phys2.pop("weight_kg", None)
    q = {"ifc": new_block, "power": {}, "physical": phys2}
    _, new_power, new_phys = ifc_block.derive(q)
    if new_power != {k: v for k, v in power.items()}:
        hit.add("power_spelling" if set(new_power) == set(power) else "set_not_applicable")
    if phys.get("weight_kg") is not None and new_phys.get("weight_kg") != phys.get("weight_kg"):
        hit.add("weight_rounding" if new_phys.get("weight_kg") is not None else "set_not_applicable")
    p["power"], p["physical"] = new_power, new_phys
    # the type, minimally stated
    written = {"entity": entity, "predefined": pre, "element_type": t.get("element_type")}
    p["ifc"] = new_block
    mini = _minimal_block_type(p, written)
    type_keys = ("entity", "predefined_type", "element_type")
    if {k: v for k, v in block.items() if k in type_keys} != {k: v for k, v in (mini or {}).items() if k in type_keys}:
        hit.add("redundant_type")
    p["ifc"] = mini if mini is not None else new_block
    if not p["ifc"]:
        p.pop("ifc")
    p["ports"] = [_carried_row(i, r, hit) for i, r in enumerate(p.get("ports") or [])]
    if not W.applies(entity, pre, "Pset_ManufacturerTypeInformation"):
        for k in ("manufacturer", "model", "part_number"):
            p.pop(k, None)
    return P.normalise(p), sorted(hit)


def _readback(set_name, name, v):
    """A block value as the file gives it back (lists of one enumerator are one value, reals plain)."""
    row = W.template(set_name).get(name) or ["", ""]
    if row[0] == "P_ENUMERATEDVALUE":
        items = list(dict.fromkeys(v if isinstance(v, list) else [v]))
        allowed = row[2] if len(row) > 2 else None
        items = [x for x in items if isinstance(x, str) and (allowed is None or x in allowed)]
        return items[0] if len(items) == 1 else items
    if row[0] == "P_LISTVALUE":
        return v if isinstance(v, list) else [v]
    if row[0] == "P_BOUNDEDVALUE":
        return ifc_block._compact(ifc_block.bounded(v))
    if isinstance(v, dict) and v.get("unit") in (None, "", "Vrms"):
        v = v.get("value")
    if isinstance(v, dict) and "value" in v:
        return {**v, "value": _plain(float(v["value"])) if isinstance(v["value"], (int, float)) and not isinstance(v["value"], bool) else v["value"]}
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return _plain(float(v)) if row[1].upper() not in W.INTEGERS else v
    return v


def _carried_row(i, row, hit):
    r = dict(row)
    count = r.get("count", 1)
    count = count if isinstance(count, int) and not isinstance(count, bool) and count >= 1 else 1
    if "count" in r and r["count"] != count:
        hit.add("port_defaults")   # an absent count is 1, and comes back said
    r["count"] = count
    if "side" not in r or "domain" not in r:
        r.setdefault("side", "input")
        r.setdefault("domain", "signal")
        hit.add("port_defaults")
    conn = r.get("connector")
    if isinstance(conn, str) and conn.strip():
        hits = V.resolve_connectors(conn)
        ids = list(dict.fromkeys(h["id"] for h in hits))
        text = " / ".join(ids) if hits else conn.strip()
        if text != conn:
            hit.add("connector_spelling")
        if len(hits) > 1:   # a combo: what its de-duplicated words name
            cable, _ = W.connector_words(r)
            said = connector_from_words({k: (v[0] if isinstance(v, list) and len(set(v)) == 1 else
                                             list(dict.fromkeys(v)) if isinstance(v, list) else v)
                                         for k, v in cable.items()})
            if said != text:
                hit.add("connector_combo")
                text = said
        r["connector"] = text
    hits = V.resolve_connectors(r.get("connector")) if r.get("connector") else []
    default = hits[0].get("pinout") if len(hits) == 1 else None
    labels = [x for x in (r.get("labels") or []) if x not in (None, "")]
    group = r.get("group")
    if count == 1:
        if r.get("terminal") and r["terminal"] == group:
            r.pop("terminal")
            hit.add("redundant_terminal")
        own = r.pop("pinout", None)
        contacts = own if isinstance(own, list) and own else (labels if len(labels) > 1 else None)
        if (own or labels) and contacts != (labels or None):
            hit.add("pinout")
        r.pop("labels", None)
        if labels and len(labels) == 1:
            hit.add("labels")
        if contacts and contacts != default:
            r["labels"] = contacts
        elif contacts:
            hit.add("pinout")
    else:
        base = group or r.get("terminal") or "PORT %d" % (i + 1)
        if group and r.get("terminal"):
            r.pop("terminal")
            hit.add("terminal_of_many")
        names = [labels[n - 1] if n - 1 < len(labels) else _fallback_name(base, n) for n in range(1, count + 1)]
        while names and names[-1] == _fallback_name(base, len(names)):
            names.pop()
        if names != labels:
            hit.add("labels")
        r.pop("labels", None)
        if names:
            r["labels"] = names
        if r.get("pinout") and r["pinout"] == default:
            r.pop("pinout")
            hit.add("pinout")
    if r.get("terminal") and r.get("terminal") == "PORT %d" % (i + 1) and not group:
        r.pop("terminal")
    for key in ("nominal_level", "maximum_level"):
        if key in r and W._level(r[key]) is None:
            r.pop(key)
            hit.add("value_not_typed")
    for key in ("source_impedance_ohm", "input_impedance_ohm"):
        if key in r and W.value("IfcElectricResistanceMeasure", r[key]) is None:
            r.pop(key)
            hit.add("value_not_typed")
        elif key in r:
            r[key] = _plain(float(r[key]))
    if "protocols" in r:
        r["protocols"] = [x for x in r["protocols"] if isinstance(x, str) and x.strip()] if isinstance(r["protocols"], list) else []
        if r["protocols"] and r["protocols"] == port_signal.derived_protocols(r):
            r.pop("protocols")   # the writer would say them anyway, so the reader cannot tell them apart
            hit.add("derived_protocols")
    for k in [k for k in r if k not in ("group", "side", "terminal", "domain", "connector", "signal", "count", "labels",
                                         "face", "block", "card", "connector_as_declared", "pinout", "protocols",
                                         "source_impedance_ohm",
                                         "input_impedance_ohm", "nominal_level", "maximum_level")]:
        r.pop(k)
        hit.add("native")
    return r
