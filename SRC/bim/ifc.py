# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""A part as an IFC4X3_ADD2 TYPE object (ISO 16739-1:2024, ISO 10303-21) (ROAD-3580).

STORED, not only a view (owner decision 1): every save writes the part's JSON and this file's output
beside it as library/<maker>/<model>.ifc, both or neither (bim/twin.py); the twins are committed in the
library repo and held byte-equal to build(<the JSON>) by tools/ifc/write_twins.py --check.

The file is a library of one type:

    IfcProject ─IfcRelDeclares─▶ IfcProjectLibrary ─IfcRelDeclares─▶ If<X>Type
    If<X>Type.HasPropertySets   Pset_ManufacturerTypeInformation, Pset_ElectricalDeviceCommon
                                (bounded RatedVoltage / RatedCurrent / NominalFrequencyRange, single
                                NominalPowerConsumption / HeatDissipation), the class Pset the part fills,
                                Qto_<X>BaseQuantities.GrossWeight (or APK_BaseQuantities where IFC has none),
                                APK_AVDevice (RackUnits ...), APK_Part
    If<X>Type.RepresentationMaps  the Body box (width x depth x height, mm) when all three are known
    If<X>Type ─IfcRelNests─▶ IfcDistributionPort × one per TERMINAL (a count-8 row is 8 ports, named from
                                its labels, else '<group> <n>'), each with Pset_DistributionPortCommon.PortNumber,
                                Pset_DistributionPortTypeCable (ElectricalConnectionType / ConnectionSubtype /
                                ConnectionGender / ConductorFunction from the closed connector vocabulary,
                                Protocols: the port's own list, else the contracts signal-formats ids its
                                signal / group words are exactly — bim/port_signal.py), APK_Signal (Codec,
                                Container, MediaFormat words) and APK_Terminal (Group, Domain, Side,
                                Face, Block, Card, Pinout, PinCount, impedances, levels with their unit)

    If<X>Type ─IfcRelAggregates 'Kit'─▶ IfcElementAssembly ACCESSORY_ASSEMBLY × one per AssemblyPlace (SITE,
                                FACTORY, NOTDEFINED) ─IfcRelAggregates─▶ one placeholder occurrence per unit of each
                                `assembly` line (qty 4 screws = 4 IfcMechanicalFastener), Name = the member part id,
                                APK_KitComponent (PartId, Role, Line). This is IFC4X3's "Type Element Aggregation"
                                concept template (IfcElementType IsDecomposedBy IfcRelAggregates -> IfcElement): an
                                occurrence of the type must carry equivalent aggregated elements of the same names,
                                which the rig model (bim/bom.py, bench_ifc kits=True) writes, typed by each member's
                                own type (a rig's types carry no placeholders). The placeholders are untyped (the twin is a library of ONE type, built
                                from its JSON alone): their class is the line's role (KIT_ROLE_ENTITY).
    IfcActor (TheActor IfcOrganization Identification = maker slug, Roles MANUFACTURER) ─IfcRelAssignsToActor
                                (ActingRole MANUFACTURER)─▶ the maker's types (bom-fm-3; write_makers)

The type entity and predefined type come from the hub mapping table (contracts/ifc/mapping.json, vendored
in bim/data/ with the connector vocabulary and the units): the part's own ifc block > the first matching
class rule > its category. A part that is not a physical element (software, a protocol, a concept) is an
empty library carrying APK_Part. Units: mm, kg, W, V (rms), A, Hz, ohm as IfcSIUnit; Vpp, Vpk, dBm, dBu,
dBV as IfcContextDependentUnit, referenced by the properties that carry them (contracts/ifc/units.json).

IFC4X3 has no port TYPE, so an occurrence writer instantiates its own ports (GlobalIds from the
instance key + the port role), as IfcOpenShell's assign_type does not copy them.

GlobalIds are uuid5 (contracts src/ifc/guid.ts role grammar: the type is part/<id>, a port on it
part/<id>/port/<row>/<n>), and nothing in the file is a clock, so the same part always produces the
same bytes. Checked by tests/test_ifc_oracle.py: 0 schema + EXPRESS-rule statements, every Pset_ against
the IFC4X3 templates and every APK_ set against tools/ifc/apk_psets.py, the IDS tools/ifc/apk-av.ids.
Standard library only.
"""
import re
import uuid
from functools import lru_cache

from . import ifc_block
from . import port_signal
from .data import ifc_vocab as V

_B64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
_NS = uuid.UUID("6f1d3a52-7c0b-4b8e-9a51-6b8f0a7d3e11")

SI_UNITS = (  # UnitType, prefix, name — the project's units (units.json "Project units")
    ("LENGTHUNIT", "MILLI", "METRE"), ("MASSUNIT", "KILO", "GRAM"), ("POWERUNIT", None, "WATT"),
    ("ELECTRICVOLTAGEUNIT", None, "VOLT"), ("ELECTRICCURRENTUNIT", None, "AMPERE"),
    ("FREQUENCYUNIT", None, "HERTZ"), ("ELECTRICRESISTANCEUNIT", None, "OHM"),
)
STRINGS = {"IFCLABEL", "IFCIDENTIFIER", "IFCTEXT"}
INTEGERS = {"IFCINTEGER", "IFCCOUNTMEASURE"}
LEVEL_UNITS = ("dBu", "dBV", "dBm")


def guid(*parts):
    n = uuid.uuid5(_NS, "/".join(parts)).int
    chars = []
    for _ in range(22):
        chars.append(_B64[n % 64])
        n //= 64
    return "".join(reversed(chars))


def s(text):
    """A STEP string literal: '' for a quote, \\X2\\ for anything past ASCII."""
    if text is None or text == "":
        return "$"
    out = []
    for ch in str(text):
        if ch == "'":
            out.append("''")
        elif ch == "\\":
            out.append("\\\\")
        elif 32 <= ord(ch) < 127:
            out.append(ch)
        elif ord(ch) <= 0xFFFF:
            out.append("\\X2\\%04X\\X0\\" % ord(ch))
        else:   # past the BMP (an emoji symbol): \X4\, never dropped
            out.append("\\X4\\%08X\\X0\\" % ord(ch))
    return "'" + "".join(out) + "'"


def f(x):
    """A STEP real: always a point, an upper-case exponent."""
    x = float(x)
    if x.is_integer() and abs(x) < 1e15:
        return "%d." % x
    r = repr(x)
    if "e" in r:
        mant, exp = r.split("e")
        return (mant if "." in mant else mant + ".") + "E" + exp
    return r


def label(name, value, measure="IFCLABEL"):
    return "IFCPROPERTYSINGLEVALUE(%s,$,%s(%s),$)" % (s(name), measure, s(value))


def enum(v):
    return "." + v + "." if v else "$"


class _W:
    def __init__(self):
        self.lines = []

    def add(self, text):
        self.lines.append(text)
        return "#%d" % len(self.lines)

    def body(self):
        return "\n".join("#%d=%s;" % (i + 1, t) for i, t in enumerate(self.lines))


# ---------------------------------------------------------------- the vocabulary, as data

@lru_cache(maxsize=None)
def _noise():
    return re.compile(V.mapping()["noise_classes"], re.I)


@lru_cache(maxsize=None)
def _earth():
    return re.compile(V.mapping()["port"]["earthing"]["match"], re.I)


def applies(entity, predefined, set_name):
    """Does a set apply to this entity + predefined type (IFC4X3 templates, or APK's own declaration)?"""
    sch = ifc_block.schema()
    if set_name.startswith("APK_"):
        apk = sch["apk"].get(set_name)
        if not apk:
            return False
        allowed = set(apk["applicable"].split(","))
        info = sch["entities"].get(entity) or {}
        if entity in allowed or entity == "IfcDistributionPort" and "IfcDistributionPort" in allowed:
            return True
        if entity.endswith("Type"):
            return "IfcElementType" in allowed or ("IfcDistributionElementType" in allowed and info.get("distribution"))
        return "IfcElement" in allowed or ("IfcDistributionElement" in allowed and info.get("distribution"))
    table = sch["applicable"].get(entity) or {}
    return set_name in table.get("*", ()) or set_name in table.get(predefined or "", ())


def template(set_name):
    sch = ifc_block.schema()
    return (sch["psets"].get(set_name) or sch["apk"].get(set_name) or {}).get("props") or {}


def type_for(part):
    """The IFC type a part is written as (contracts ifc_vocab.ifc_type_for), held to the vendored schema:
    a part's own entity outside the table falls back to the class / category rule, and a predefined type
    outside the entity's enumeration becomes USERDEFINED with the part's word in ElementType."""
    t = V.ifc_type_for(part)
    sch = ifc_block.schema()
    if t["entity"] is not None and t["entity"] not in sch["entities"]:
        t = V.ifc_type_for({k: v for k, v in part.items() if k not in ("ifc", "ext")})
    if t["entity"] is None:
        return t
    items = sch["entities"][t["entity"]].get("predefined") or []
    if t["predefined"] not in items:
        t = {**t, "predefined": "USERDEFINED", "element_type": t.get("element_type") or t["predefined"]}
    cls = str(part.get("class") or "").strip()
    if not t.get("element_type") and cls and not _noise().search(cls):
        t = {**t, "element_type": cls}
    if t["predefined"] == "USERDEFINED" and not t.get("element_type"):
        t = {**t, "element_type": part.get("category") or "APK part"}
    return t


# ---------------------------------------------------------------- values and properties

def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return None
    return v


def value(measure, v):
    """A typed STEP value for a template measure, or None when v cannot be one."""
    m = (measure or "IfcLabel").upper()
    if m in STRINGS:
        return "%s(%s)" % (m, s(v)) if v not in (None, "") else None
    if m == "IFCBOOLEAN":
        return "IFCBOOLEAN(%s)" % (".T." if v else ".F.") if isinstance(v, bool) else None
    n = _num(v)
    if n is None:
        return None
    if m in INTEGERS:
        return "%s(%d)" % (m, n) if float(n).is_integer() else None
    if m == "IFCPOSITIVELENGTHMEASURE" and n <= 0:
        return None
    return "%s(%s)" % (m, f(n))


class Writer:
    """One file's entities, with the shared header, units and contexts."""

    def __init__(self, pid):
        self.pid = pid
        self.w = _W()
        w = self.w
        person = w.add("IFCPERSON($,'APK.audio',$,$,$,$,$,$)")
        org = w.add("IFCORGANIZATION($,'APK.audio','BIM library',$,$)")
        po = w.add("IFCPERSONANDORGANIZATION(%s,%s,$)" % (person, org))
        app = w.add("IFCAPPLICATION(%s,'1','APK.audio BIM library','DATABASE.server.BIM')" % org)
        # ChangeAction $: .ADDED. without LastModifiedDate breaks IfcOwnerHistory.CorrectChangeAction, and
        # a LastModifiedDate would make two builds differ. CreationDate 0 keeps the file deterministic.
        self.oh = w.add("IFCOWNERHISTORY(%s,%s,$,$,$,$,$,0)" % (po, app))
        si = [w.add("IFCSIUNIT(*,.%s.,%s,.%s.)" % (t, enum(p), n)) for t, p, n in SI_UNITS]
        self.units = w.add("IFCUNITASSIGNMENT((%s))" % ",".join(si))
        self.context_units = {}
        self.conversion = {}   # conversion-based units written so far (conversion_unit)
        self.dims = dims = {}  # IfcDimensionalExponents by exponents, shared by every unit that needs one
        for name, u in V.units()["units"].items():
            if u.get("ifc") != "IfcContextDependentUnit":
                continue
            key = tuple(u["dimensions"])
            if key not in dims:
                dims[key] = w.add("IFCDIMENSIONALEXPONENTS(%s)" % ",".join(str(d) for d in key))
            self.context_units[name] = w.add("IFCCONTEXTDEPENDENTUNIT(%s,.%s.,%s)" % (dims[key], u["UnitType"], s(name)))
        origin = w.add("IFCCARTESIANPOINT((0.,0.,0.))")
        self.axis = w.add("IFCAXIS2PLACEMENT3D(%s,$,$)" % origin)
        self.ctx = w.add("IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,%s,$)" % self.axis)
        self.body_ctx = w.add("IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,%s,$,.MODEL_VIEW.,$)" % self.ctx)

    def add(self, text):
        return self.w.add(text)

    def conversion_unit(self, name):
        """The IfcConversionBasedUnit `name` (ifc_schema.json apk_conversion_units: 'degree', 'litre'), written
        once, the first time a property needs it: a part file assigns no plane-angle or volume unit, so a value
        in one carries its unit on the property (apk_psets_acoustic.py PROPERTY_UNITS). None when unknown."""
        cache = self.conversion
        if name not in cache:
            u = ifc_block.schema().get("apk_conversion_units", {}).get(name)
            if not u:
                return None
            prefix, si_name = u["si"]
            key = tuple(u["dimensions"])
            if key not in self.dims:
                self.dims[key] = self.add("IFCDIMENSIONALEXPONENTS(%s)" % ",".join(str(x) for x in key))
            dims = self.dims[key]
            base = self.add("IFCSIUNIT(*,.%s.,%s,.%s.)" % (u["UnitType"], enum(prefix), si_name))
            mwu = self.add("IFCMEASUREWITHUNIT(%s,%s)" % (value(u["measure"], u["factor"]), base))
            cache[name] = self.add("IFCCONVERSIONBASEDUNIT(%s,.%s.,%s,%s)" % (dims, u["UnitType"], s(name), mwu))
        return cache[name]

    def unit_of(self, v):
        """The context-dependent unit a {"value", "unit"} carries ($ for the project's own, None when unknown)."""
        unit = v.get("unit") if isinstance(v, dict) else None
        if unit in (None, "", "Vrms"):
            return "$"
        return self.context_units.get(unit)

    def prop(self, set_name, name, v):
        """One property / quantity of a set, typed from the template; None when v does not fit it."""
        row = template(set_name).get(name)
        if not row or v in (None, "", [], {}):
            return None
        kind, measure = row[0], row[1]
        unit = self.unit_of(v)
        if unit is None:
            return None
        if kind == "Q_WEIGHT":
            n = _num(v)
            return "IFCQUANTITYWEIGHT(%s,$,$,%s,$)" % (s(name), f(n)) if n is not None and n >= 0 else None
        if kind == "P_SINGLEVALUE":
            x = value(measure, v.get("value") if isinstance(v, dict) else v)
            if not x:
                return None
            own = (ifc_block.schema()["apk"].get(set_name) or {}).get("units", {}).get(name)
            if own and unit == "$":   # the unit the file does not assign, on the property (degree, litre)
                unit = self.conversion_unit(own) or "$"
            return "IFCPROPERTYSINGLEVALUE(%s,$,%s,%s)" % (s(name), x, unit)
        if kind == "P_BOUNDEDVALUE":
            b = ifc_block.bounded(v)
            if not b:
                return None
            vals = [value(measure, b.get(k)) or "$" for k in ("upper", "lower", "set_point")]
            if vals == ["$", "$", "$"]:
                return None
            return "IFCPROPERTYBOUNDEDVALUE(%s,$,%s,%s,%s,%s)" % (s(name), vals[0], vals[1], unit, vals[2])
        if kind == "P_ENUMERATEDVALUE":
            allowed = row[2] if len(row) > 2 else None
            items = v if isinstance(v, list) else [v]
            items = [x for x in dict.fromkeys(items) if isinstance(x, str) and (allowed is None or x in allowed)]
            if not items:
                return None
            return "IFCPROPERTYENUMERATEDVALUE(%s,$,(%s),$)" % (s(name), ",".join(value(measure, x) for x in items))
        if kind == "P_LISTVALUE":
            items = [value(measure, x) for x in (v if isinstance(v, list) else [v])]
            items = [x for x in items if x]
            return "IFCPROPERTYLISTVALUE(%s,$,(%s),$)" % (s(name), ",".join(items)) if items else None
        return None  # table and reference values: not written from a part

    def pset(self, set_name, props, role):
        """An IfcPropertySet / IfcElementQuantity of the given (name, value) pairs, or None when empty."""
        ids = [self.add(p) for p in (self.prop(set_name, k, v) for k, v in props) if p]
        if not ids:
            return None
        is_qto = set_name.startswith("Qto_") or set_name == V.mapping()["weight_fallback"]["set"]
        if is_qto:
            return self.add("IFCELEMENTQUANTITY('%s',%s,%s,$,$,(%s))" % (
                guid(self.pid, role, "qto"), self.oh, s(set_name), ",".join(ids)))
        return self.add("IFCPROPERTYSET('%s',%s,%s,$,(%s))" % (guid(self.pid, role, "pset"), self.oh, s(set_name), ",".join(ids)))

    def defines(self, pdef, objects, role):
        if pdef and objects:
            self.add("IFCRELDEFINESBYPROPERTIES('%s',%s,$,$,(%s),%s)" % (
                guid(self.pid, role, "rel"), self.oh, ",".join(objects), pdef))

    def text(self, part):
        fname = self.pid.replace("/", "--") + ".ifc"
        stamp = (part.get("updated_at") or "1970-01-01T00:00:00")[:19]  # unknown, but deterministic
        return "\n".join([
            "ISO-10303-21;", "HEADER;",
            "FILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');",
            "FILE_NAME(%s,%s,('APK.audio'),('APK.audio'),'DATABASE.server.BIM','APK.audio BIM library','');" % (
                s(fname), s(stamp)),
            "FILE_SCHEMA(('IFC4X3_ADD2'));", "ENDSEC;", "DATA;", self.w.body(), "ENDSEC;", "END-ISO-10303-21;", "",
        ])


# ---------------------------------------------------------------- ports

def terminals(row, i):
    """[(name, n)] for one port row: one per terminal. labels[n-1] names terminal n, else '<group> <n>'."""
    count = row.get("count", 1)
    count = count if isinstance(count, int) and not isinstance(count, bool) and count >= 1 else 1
    group = row.get("group") or row.get("terminal") or "PORT %d" % (i + 1)
    if count == 1:
        return [(row.get("terminal") or group, 1)]
    labels = row.get("labels") or []
    return [((labels[n - 1] if n - 1 < len(labels) and labels[n - 1] else "%s %d" % (group, n)), n)
            for n in range(1, count + 1)]


def connector_words(row):
    """Pset_DistributionPortTypeCable + APK_Terminal words for a row's connector text."""
    text = row.get("connector")
    hits = V.resolve_connectors(text)
    cable, term = {}, {}
    if hits:
        cable["ElectricalConnectionType"] = [h["ElectricalConnectionType"] for h in hits]
        cable["ConnectionSubtype"] = " / ".join(dict.fromkeys(h["subtype"] for h in hits))
        cable["ConnectionGender"] = [h["ConnectionGender"] for h in hits]
        cf = [h["ConductorFunction"] for h in hits if h.get("ConductorFunction")]
        if cf:
            cable["ConductorFunction"] = cf
        if len(hits) == 1:
            if hits[0].get("pinout"):
                term["Pinout"] = hits[0]["pinout"]
            if hits[0].get("pins"):
                term["PinCount"] = hits[0]["pins"]
    elif isinstance(text, str) and text.strip():
        cable["ConnectionSubtype"] = text.strip()  # a spelling the vocabulary does not know: kept as said
    return cable, term


def write_ports(W, part, type_ref):
    m = V.mapping()["port"]
    ports, by_number = [], {}
    for i, row in enumerate(part.get("ports") or []):
        side = row.get("side", "input")
        dom = row.get("domain", "signal")
        system = m["system"].get(dom, "SIGNAL") if dom in m["system"] else "SIGNAL"
        cable, term = connector_words(row)
        said = port_signal.protocols(row, system)   # its own list, else the stream ids its words name
        if said:
            cable["Protocols"] = said
        labels = row.get("labels") or []
        if isinstance(row.get("pinout"), list) and row["pinout"]:
            term["Pinout"] = row["pinout"]          # the part's own pinout wins
        elif row.get("count", 1) == 1 and len(labels) > 1:
            term["Pinout"] = labels                 # one terminal, its contacts named
        term_props = [
            ("Group", row.get("group")), ("Domain", dom), ("Side", side), ("Face", row.get("face")),
            ("Block", row.get("block")), ("Card", row.get("card")),
            ("ConnectorAsDeclared", row.get("connector_as_declared")), ("Pinout", term.get("Pinout")),
            ("PinCount", term.get("PinCount")),
            ("SourceImpedance", row.get("source_impedance_ohm")), ("InputImpedance", row.get("input_impedance_ohm")),
            ("NominalLevel", _level(row.get("nominal_level"))), ("MaximumLevel", _level(row.get("maximum_level"))),
        ]
        row_ports, earthed = [], []
        for name, n in terminals(row, i):
            earth = bool(_earth().search(name or "") or _earth().search(row.get("group") or ""))
            earthed.append(earth)
            sys_t = m["earthing"]["system"] if earth else system
            flow = m["earthing"]["flow"] if earth else m["flow"].get(side, "NOTDEFINED")
            ref = W.add("IFCDISTRIBUTIONPORT('%s',%s,%s,%s,$,$,$,%s,.%s.,%s)" % (
                guid("part", W.pid, "port", str(i), str(n)), W.oh, s(name), s(row.get("signal")),
                enum(flow), m["predefined_type"], enum(sys_t)))
            row_ports.append(ref)
            by_number.setdefault(n, []).append(ref)
        role = "port/%d" % i
        W.defines(W.pset("Pset_DistributionPortTypeCable", list(cable.items()), role + "/cable"), row_ports, role + "/cable")
        W.defines(W.pset("APK_Terminal", term_props, role + "/apk"), row_ports, role + "/apk")
        carries = port_signal.signal_props(row, system)
        live = [r for r, e in zip(row_ports, earthed) if not e]
        if carries and live:   # codec / container / media format words: APK_Signal (IFC4X3 has none)
            W.defines(W.pset("APK_Signal", carries, role + "/signal"), live, role + "/signal")
        ports += row_ports
    for n in sorted(by_number):  # PortNumber n is one set, shared by every port numbered n
        role = "portnumber/%d" % n
        W.defines(W.pset("Pset_DistributionPortCommon", [("PortNumber", n)], role), by_number[n], role)
    if ports:
        W.add("IFCRELNESTS('%s',%s,'Terminals',$,%s,(%s))" % (guid(W.pid, "nests"), W.oh, type_ref, ",".join(ports)))
    return ports


def _level(v):
    """A level is {"value", "unit"} with a dB unit; a bare number has no unit and is not written."""
    if isinstance(v, dict) and v.get("unit") in LEVEL_UNITS and _num(v.get("value")) is not None:
        return v
    return None


# ---------------------------------------------------------------- the type

def build(part):
    pid = part["id"]
    W = Writer(pid)
    project = W.add("IFCPROJECT('%s',%s,'APK.audio BIM library',%s,$,$,$,(%s),%s)" % (
        guid(pid, "project"), W.oh, s("One part per file, as an IFC type"), W.ctx, W.units))
    library = W.add("IFCPROJECTLIBRARY('%s',%s,%s,%s,$,$,$,$,$)" % (
        guid(pid, "library"), W.oh, s(part.get("name") or pid), s("APK.audio BIM part %s" % pid)))
    W.add("IFCRELDECLARES('%s',%s,$,$,%s,(%s))" % (guid(pid, "library", "declared"), W.oh, project, library))
    type_ref, t, apk_part = write_type(W, part, library)
    if type_ref is not None:
        write_makers(W, [(part, type_ref)])
    if type_ref is None:  # not a physical element: no type, the library still says which part it is
        W.defines(W.pset("APK_Part", apk_part, "apk"), [library], "apk")
    return W.text(part)


def write_type(W, part, library, kit=True):
    """Write one part's type object (its sets, body map and nested ports) into W, declared in `library`.

    Returns (type ref or None, type_for(part), the APK_Part pairs). None writes nothing: the part is not a
    physical element. kit=False leaves out the type's kit placeholders (write_kit): a rig model writes
    each occurrence's kit itself, typed. Every GlobalId is the part's own (part/<id>, part/<id>/port/<row>/<n>, <id>/<role>/pset),
    so a model holding many types (bim/bench_ifc.py) carries each exactly as its part file does."""
    pid = part["id"]
    blk, power, phys = ifc_block.derive(part)
    part = {**part, "power": power, "physical": phys, "ifc": blk}
    t = type_for(part)
    apk_part = [("PartId", pid), ("Stage", part.get("stage")), ("Category", part.get("category")),
                ("Class", part.get("class")), ("Symbol", part.get("symbol")), ("Mount", phys.get("mount"))]
    if t["entity"] is None:
        return None, t, apk_part
    scope, W.pid = W.pid, pid   # the type's sets are keyed by its part, whatever file holds it
    try:
        return _write_type(W, part, library, t, blk, phys, apk_part, kit), t, apk_part
    finally:
        W.pid = scope


def _write_type(W, part, library, t, blk, phys, apk_part, kit=True):
    pid = part["id"]
    entity, pre = t["entity"], t["predefined"]
    psets = []

    def type_set(name, props, role):
        if applies(entity, pre, name):
            ref = W.pset(name, props, role)
            if ref:
                psets.append(ref)

    type_set("Pset_ManufacturerTypeInformation", [
        ("Manufacturer", part.get("manufacturer")), ("ModelReference", part.get("model")),
        ("ModelLabel", part.get("name")), ("ArticleNumber", part.get("part_number")),
    ], "mti")
    own = blk.get("psets") or {}
    for name in sorted(own):
        if name == "Pset_ManufacturerTypeInformation" or not isinstance(own[name], dict):
            continue
        props = list(own[name].items())
        if name == "APK_AVDevice":
            props = [("RackUnits", phys.get("rack_units"))] + [kv for kv in props if kv[0] != "RackUnits"]
        type_set(name, props, "pset/" + name)
    if "APK_AVDevice" not in own:
        type_set("APK_AVDevice", [("RackUnits", phys.get("rack_units"))], "pset/APK_AVDevice")
    weight = (blk.get("qto") or {}).get("GrossWeight")
    qto = t.get("qto")
    if not (qto and applies(entity, pre, qto) and "GrossWeight" in template(qto)):
        qto = V.mapping()["weight_fallback"]["set"]
    type_set(qto, [("GrossWeight", weight)], "qto")
    type_set("APK_Part", apk_part, "apk")

    maps = "$"
    wd, ht, dp = phys.get("width_mm"), phys.get("height_mm"), phys.get("depth_mm")
    if all(_num(x) and x > 0 for x in (wd, ht, dp)):
        centre = W.add("IFCCARTESIANPOINT((%s,%s))" % (f(wd / 2), f(dp / 2)))
        a2 = W.add("IFCAXIS2PLACEMENT2D(%s,$)" % centre)
        prof = W.add("IFCRECTANGLEPROFILEDEF(.AREA.,'Envelope',%s,%s,%s)" % (a2, f(wd), f(dp)))
        up = W.add("IFCDIRECTION((0.,0.,1.))")
        solid = W.add("IFCEXTRUDEDAREASOLID(%s,%s,%s,%s)" % (prof, W.axis, up, f(ht)))
        shape = W.add("IFCSHAPEREPRESENTATION(%s,'Body','SweptSolid',(%s))" % (W.body_ctx, solid))
        maps = "(%s)" % W.add("IFCREPRESENTATIONMAP(%s,%s)" % (W.axis, shape))

    attrs = {
        "GlobalId": "'%s'" % guid("part", pid), "OwnerHistory": W.oh, "Name": s(part.get("name") or pid),
        "Description": s(part.get("description")), "HasPropertySets": "(%s)" % ",".join(psets) if psets else "$",
        "RepresentationMaps": maps, "Tag": s(pid), "ElementType": s(t.get("element_type")), "PredefinedType": enum(pre),
        "AssemblyPlace": ".NOTDEFINED.",  # mandatory on IfcFurnitureType; a part does not say where it is assembled
    }
    attrs.update(fastener_size(phys))   # IfcMechanicalFastenerType's own attributes (only it has them)
    order = ifc_block.schema()["entities"][entity]["attributes"]
    type_ref = W.add("%s(%s)" % (entity.upper(), ",".join(attrs.get(a, "$") for a in order)))
    W.add("IFCRELDECLARES('%s',%s,$,$,%s,(%s))" % (guid(pid, "declared"), W.oh, library, type_ref))
    write_ports(W, part, type_ref)
    if kit:   # a rig model (bench_ifc) writes the kit on each occurrence instead, typed (bim/bom.py)
        write_kit(W, part, type_ref)
    if t.get("frame"):
        write_frame(W, part, library, type_ref, t, phys)
    return type_ref


def write_frame(W, part, library, assembly_ref, t, phys):
    """An equipment rack's empty FRAME (contracts mapping.json class rule 'frame'): the rack part is an
    IfcElementAssemblyType (what is mounted in it aggregates into the occurrence), and the cabinet itself is
    the rule's IfcFurnitureType TECHNICALCABINET, aggregated into the assembly type and declared in the same
    library. It carries the maker's identity and the nominal size (mm, Pset_FurnitureTypeCommon); the body
    box, weight and APK_Part stay on the assembly, so the part reads back from it alone (ifc_read skips the
    frame). GlobalId part/<id>/frame. Returns the frame's ref, or None when the rule's entity is not one."""
    frame = t["frame"]
    entity = frame.get("entity")
    sch = ifc_block.schema()["entities"]
    if entity not in sch:
        return None
    pre = frame.get("predefined") or "NOTDEFINED"
    element_type = frame.get("element_type")
    if pre not in (sch[entity].get("predefined") or []):
        pre, element_type = "USERDEFINED", element_type or pre
    if pre == "USERDEFINED" and not element_type:
        element_type = t.get("element_type") or "EquipmentRack"
    pid = part["id"]
    psets = []
    for name, props, role in (
            ("Pset_ManufacturerTypeInformation", [
                ("Manufacturer", part.get("manufacturer")), ("ModelReference", part.get("model")),
                ("ModelLabel", part.get("name")), ("ArticleNumber", part.get("part_number"))], "frame/mti"),
            ("Pset_FurnitureTypeCommon", [
                ("NominalLength", phys.get("width_mm")), ("NominalDepth", phys.get("depth_mm")),
                ("NominalHeight", phys.get("height_mm"))], "frame/common")):
        if applies(entity, pre, name):
            ref = W.pset(name, props, role)
            if ref:
                psets.append(ref)
    attrs = {
        "GlobalId": "'%s'" % guid("part", pid, "frame"), "OwnerHistory": W.oh,
        "Name": s("%s frame" % (part.get("name") or pid)),
        "Description": s("The empty frame of the rack %s" % pid),
        "HasPropertySets": "(%s)" % ",".join(psets) if psets else "$", "Tag": s(pid),
        "ElementType": s(element_type), "PredefinedType": enum(pre), "AssemblyPlace": ".NOTDEFINED.",
    }
    ref = W.add("%s(%s)" % (entity.upper(), ",".join(attrs.get(a, "$") for a in sch[entity]["attributes"])))
    W.add("IFCRELDECLARES('%s',%s,$,$,%s,(%s))" % (guid(pid, "frame", "declared"), W.oh, library, ref))
    W.add("IFCRELAGGREGATES('%s',%s,'Frame',$,%s,(%s))" % (guid(pid, "frame", "aggregates"), W.oh, assembly_ref, ref))
    return ref


# ---------------------------------------------------------------- the kit (bom-fm-1)

# A kit line's placeholder class in the type's own file, by its role (the member's real class is its own
# part's, written where the member's type is in the file: the rig model). (entity, PredefinedType or None)
KIT_ROLE_ENTITY = {
    "fastener": ("IfcMechanicalFastener", None),
    "mount": ("IfcDiscreteAccessory", None),
    "accessory": ("IfcDiscreteAccessory", None),
    "supply": ("IfcBuildingElementProxy", None),
}
KIT_PLACES = (("site", "SITE"), ("factory", "FACTORY"), (None, "NOTDEFINED"))
# occurrence attribute order, where it is not GlobalId .. Tag, PredefinedType (IFC4X3_ADD2, checked by
# tests/test_bom.py against the schema)
_ELEMENT = ("GlobalId", "OwnerHistory", "Name", "Description", "ObjectType", "ObjectPlacement", "Representation", "Tag")
OCCURRENCE_ORDER = {
    "IfcElementAssembly": _ELEMENT + ("AssemblyPlace", "PredefinedType"),
    "IfcMechanicalFastener": _ELEMENT + ("NominalDiameter", "NominalLength", "PredefinedType"),
}


def occurrence(entity, attrs):
    """One occurrence's STEP record: attrs by name, $ for the rest, in the entity's own order."""
    order = OCCURRENCE_ORDER.get(entity, _ELEMENT + ("PredefinedType",))
    return "%s(%s)" % (entity.upper(), ",".join(attrs.get(a, "$") for a in order))


FASTENER_SIZE = (("NominalDiameter", "diameter_mm"), ("NominalLength", "length_mm"))


def fastener_size(phys):
    """{NominalDiameter, NominalLength} (IfcPositiveLengthMeasure, mm) from physical.diameter_mm / length_mm:
    attributes of IfcMechanicalFastenerType and of each fastener occurrence (Pset_MechanicalFastenerCommon
    is gone in 4.3). Absent when unknown."""
    out = {}
    for attr, key in FASTENER_SIZE:
        n = _num((phys or {}).get(key))
        if n is not None and n > 0:
            out[attr] = f(n)
    return out


def kit_groups(part):
    """[(place word or None, AssemblyPlace, [(line index, line)])] — the part's valid kit lines by place,
    SITE first, then FACTORY, then unknown; lines in their own order."""
    lines = [(i, ln) for i, ln in enumerate(part.get("assembly") or [])
             if isinstance(ln, dict) and isinstance(ln.get("qty"), int) and not isinstance(ln.get("qty"), bool)
             and ln["qty"] >= 1 and ln.get("part") and ln.get("role") in KIT_ROLE_ENTITY]
    out = []
    for word, enum_ in KIT_PLACES:
        group = [(i, ln) for i, ln in lines if ln.get("place") == word or
                 (word is None and ln.get("place") not in ("site", "factory"))]
        if group:
            out.append((word, enum_, group))
    return out


def kit_set(line, i):
    return [("PartId", line["part"]), ("Role", line["role"]), ("Line", i)]


def write_kit(W, part, type_ref):
    """The type's kit as IFC4X3 Type Element Aggregation (see the module doc). Returns the assembly refs."""
    pid = part["id"]
    groups = kit_groups(part)
    if not groups:
        return []
    assemblies = []
    for word, place, lines in groups:
        key = word or "any"
        asm = W.add(occurrence("IfcElementAssembly", {
            "GlobalId": "'%s'" % guid("part", pid, "kit", key), "OwnerHistory": W.oh,
            "Name": s("%s kit" % (word or "unplaced").capitalize()),
            "Description": s("What each %s comes with or needs" % (part.get("name") or pid)),
            "AssemblyPlace": "." + place + ".", "PredefinedType": ".ACCESSORY_ASSEMBLY."}))
        assemblies.append(asm)
        members = []
        for i, line in lines:
            entity, pre = KIT_ROLE_ENTITY[line["role"]]
            units = [W.add(occurrence(entity, {
                "GlobalId": "'%s'" % guid("part", pid, "kit", str(i), str(n)), "OwnerHistory": W.oh,
                "Name": s(line["part"]), "Description": s(line["role"]), "PredefinedType": enum(pre)}))
                for n in range(1, line["qty"] + 1)]
            W.defines(W.pset("APK_KitComponent", kit_set(line, i), "kit/%d" % i), units, "kit/%d" % i)
            members += units
        W.add("IFCRELAGGREGATES('%s',%s,'Kit',$,%s,(%s))" % (
            guid(pid, "kit", key, "aggregates"), W.oh, asm, ",".join(members)))
    W.add("IFCRELAGGREGATES('%s',%s,'Kit',$,%s,(%s))" % (guid(pid, "kit", "aggregates"), W.oh, type_ref, ",".join(assemblies)))
    return assemblies


# ---------------------------------------------------------------- the makers (bom-fm-3)

def write_makers(W, typed):
    """One IfcActor per maker, its IfcOrganization (Identification = the maker slug, Roles MANUFACTURER),
    assigned to that maker's types by one IfcRelAssignsToActor (ActingRole MANUFACTURER). `typed` is
    [(part, type ref)]; the actor's GlobalId is maker/<slug> in every file, the assignment's <file>/maker/<slug>."""
    by = {}
    for part, ref in typed:
        slug_ = str(part.get("maker") or "").strip()
        if ref and slug_:
            by.setdefault(slug_, [part.get("manufacturer") or slug_, []])[1].append(ref)
    for slug_ in sorted(by):
        name, refs = by[slug_]
        role = W.add("IFCACTORROLE(.MANUFACTURER.,$,$)")
        org = W.add("IFCORGANIZATION(%s,%s,$,(%s),$)" % (s(slug_), s(name), role))
        actor = W.add("IFCACTOR('%s',%s,%s,%s,$,%s)" % (guid("maker", slug_), W.oh, s(name), s("Manufacturer"), org))
        W.add("IFCRELASSIGNSTOACTOR('%s',%s,'Manufacturer',$,(%s),$,%s,%s)" % (
            guid(W.pid, "maker", slug_, "assigns"), W.oh, ",".join(dict.fromkeys(refs)), actor, role))
