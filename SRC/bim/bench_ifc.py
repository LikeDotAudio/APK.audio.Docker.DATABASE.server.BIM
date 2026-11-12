# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BENCH AS ONE IFC4X3_ADD2 MODEL (ISO 16739-1:2024, ISO 10303-21) — ROAD-3581.

`build(doc, library)` projects the stored apk.bim.bench/1 document (bench.py; never its live view) into
one model, and `bench_from_ifc(text)` reads it back. The projection is lossless: every bench field has
an IFC home, and tests/test_bench_ifc.py holds bench_from_ifc(build(doc)) == doc.

    IfcProject 'Bench' (+APK_Bench) ─IfcRelAggregates─▶ IfcSite ▶ IfcBuilding ▶ IfcBuildingStorey ▶ IfcSpace
                                        names from config.ini [site]: Site / Building / Level 0 / The Lab
    IfcProject ─IfcRelDeclares─▶ IfcProjectLibrary 'Bench parts' ─IfcRelDeclares─▶ one TYPE per part used,
                                        written by ifc.write_type, so it is the part file's own type (less
                                        its kit placeholders: kits=True writes each occurrence's kit, bim/bom.py)
    each instance   an OCCURRENCE of its type's occurrence class (IfcRelDefinesByType), contained in the
                    space; Tag = ref, Name = name, Description = about; Pset_ManufacturerOccurrence.SerialNumber;
                    APK_Identity (IdentityKey, MacAddress, AnnouncedIds = its NMOS / Cast uuid, UsbSerial,
                    UsbById, IdentityRead, IdentityAliases) — never an IP; APK_BenchInstance (Part, Kind, Make, Model,
                    Brand, Icon, NoLive, SameBoxAs, Declared). Its ObjectPlacement stays the room's (none yet)
    its sheet seat  an IfcAnnotation 'SheetSeat' (simulation-bench-5) in the 'Annotation' / 'Plan' / GRAPH_VIEW
                    subcontext: placed at (x, y, 0) mm relative to the space (not contained: the space holds
                    devices and cables), outlined w x h (Curve2D), APK_SheetSeat
                    (Sheet 'Bench', Width, Height), assigned to its occurrence by IfcRelAssignsToProduct
    its drawing     `seats`: [{drawing, sheet, placement?, at?}] — a project's occurrence assigned to a CAD drawing
     seats          sheet (projects.py, ROAD-3690): one IfcAnnotation 'SheetSeat' per drawing sheet, assigned to its
                    occurrence the same way, APK_SheetSeat (Sheet = the sheet's name, Drawing, Placement, AssignedAt);
                    no ObjectPlacement and no outline — where it is drawn is the drawing's own IFC
    each terminal   its own IfcDistributionPort nested on the occurrence (IfcRelNests, in order). IFC4X3 has
                    no port type and assign_type copies none, so the occurrence's ports are written here:
                    Name = terminal, Description = signal, FlowDirection from side, SystemType from domain
                    (the hub mapping; a ground terminal is EARTHING), Pset_DistributionPortCommon.PortNumber =
                    index, Pset_DistributionPortTypeCable from its connector (or the matching port row of its
                    type), APK_Terminal (Pin, TerminalId, Group, Domain, Side, Card, PatchBay = bay, Node,
                    Status, Link, CapturePoint = topic, CapturePointPath = point, SheetDx/Dy, Connector)
    a {ref, port}   end (a declared part port the instance never showed) is a port with Status 'declared'
    fan-out         IfcPort.ConnectedTo / ConnectedFrom are SET [0:1], so a terminal ending N > 1 connections
                    is written once with its data plus N ports '<terminal> / <connection id>', each
                    APK_Terminal.FansOutOf = its pin (or port:<name>), one per connection. A stored bench never
                    needs it (one cable per terminal holds everywhere, the assumed fabric has a port per link:
                    bench.split_shared_terminals); it stays so a document written around the rule still exports valid
    a connection    IfcRelConnectsPorts Name = id, Description = why. A real cable (a `cable` block, or
                    patched + wired) is an IfcCableSegment occurrence (Tag = cable tag, typed by the cable
                    part, Qto_CableSegmentBaseQuantities.Length mm) with two end ports A and B and two
                    IfcRelConnectsPorts, device a ↔ A and B ↔ device b; APK_Connection (ConnectionId, Kind,
                    Medium, Domain, Cable*) on the cable. Assumed and wireless links are bare: one
                    IfcRelConnectsPorts, APK_Connection on the a-end port (a relationship takes no Pset)
    instance.group  IfcGroup, one per family, by IfcRelAssignsToGroup
    the shelf       doc.shelf {part: n} (ROAD-3574, the library's Collection): spares owned, not on the bench.
                    Each is one occurrence of its part's type (IfcRelDefinesByType), GlobalId
                    bench/<name>/shelf/<part>/<k>, Tag 'shelf:<part>#<k>', APK_BenchInstance (Part, Kind 'shelf'),
                    in the IfcGroup 'Shelf' and NOT contained in the space: stock, not installed, so nothing
                    that reads the room (site.json, systems, roll-ups) counts it. Left out of a kits=True model
                    (bom.ifc is the rig's bill of materials; a spare is not in the rig)
    a rack          an instance whose part's type rule has a frame (contracts mapping.json 'Rack & Enclosure'):
                    its IfcElementAssembly occurrence is placed in the space (IfcLocalPlacement) and aggregates
                    (IfcRelAggregates 'Rack') an IfcFurniture frame occurrence typed by the part's frame type
                    (IfcFurnitureType TECHNICALCABINET, ifc.write_frame; APK_Rack from the part's ifc block) and
                    every instance whose `mount` {in: <rack ref>, ru, face} names it. Those are aggregated, not
                    contained; each is placed relative to the rack at z = FirstUnitHeight + (ru - 1) x 44.45 mm
                    (APK_Rack.FirstUnitHeight, else 0), a rear one at the far rail turned 180 degrees about z,
                    and carries APK_RackPosition (Rack, StartUnit, RackUnits, Face)
    roll-ups        DERIVED on export by bim/rollup.py (contracts src/ifc/rollup.ts, the same vectors), never
                    stored: each rack's load / heat / weight / payload in APK_PowerRollup and its loaded weight in
                    APK_RackQuantities.LoadedGrossWeight; the bench's heat on the space as
                    Pset_SpaceThermalLoad.EquipmentSensible (SetPointValue, W) beside APK_PowerRollup. A rack
                    whose payload exceeds its StaticLoadRating is a problem (rack_problems: rack_overload)
    plan            the STORED network plan (doc.systems: VLANs, subnets, media streams) is bim/network.py's:
                    IfcDistributionSystem DATA / IfcDistributionCircuit under one 'Network' system
    systems         DERIVED, never stored: each connected component of one domain (wireless apart) is an
                    IfcDistributionSystem (DATA, AUDIOVISUAL, ...; wireless = COMMUNICATION) holding its
                    devices and cables, Pset_DistributionSystemCommon.Reference = <domain>/<medium>/<hub>,
                    serving the building (IfcRelServicesBuildings)

`build(doc, library, registry=records)` is the SITE model (network-discovery-1): every identified registry
record (instances.py) no bench instance already is becomes an occurrence too (GlobalId inst/<first key>: its
oldest alias, so a mac: record that reads its serial: keeps its GlobalId; IdentityAliases lists them),
its ports instantiated from its type's port rows, its identity in the same sets; a record that IS a bench
instance lends that occurrence its IdentityKey, Firmware and Protocol. Live fields (address, last_seen,
state, services, panel) are never written. bench_from_ifc reads only the bench occurrences back.

GlobalIds are uuid5 of roles (contracts src/ifc/guid.ts): bench/<name>/inst/<ref>,
bench/<name>/inst/<ref>/port/<terminal id>, bench/<name>/inst/<ref>/seat/Bench, bench/<name>/conn/<id>[/cable|/A|/B],
inst/<first identity key>;
types keep part/<id>. Nothing is a clock: the same document gives the same bytes. Standard library only.
"""
import configparser
import json
import os
import re
from pathlib import Path

from . import ifc, ifc_block, network, port_signal
from . import part as P
from . import rollup as R
from .data import ifc_vocab as V

SCHEMA = "apk.bim.bench/1"
CONFIG = Path(__file__).resolve().with_name("config.ini")
SPINE = (("site", "Site"), ("building", "Building"), ("storey", "Level 0"), ("space", "The Lab"))
IPV4 = re.compile(r"(?<![\d.])\d{1,3}(\.\d{1,3}){3}(?![\d.])")
IPV6 = re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![0-9A-Fa-f:])")
MAC = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5,7}$")
PLACEHOLDER_SERIAL = {"", "0", "none", "n/a", "na", "unknown"}

# Standard sets the occurrences carry, as IFC4X3 declares them (tests/test_bench_ifc.py checks each against
# ifcopenshell.util.pset.get_template('IFC4X3')).
STANDARD = {
    "Pset_ManufacturerOccurrence": {"SerialNumber": ("P_SINGLEVALUE", "IfcIdentifier")},
    "Pset_DistributionPortCommon": {"PortNumber": ("P_SINGLEVALUE", "IfcInteger")},
    "Pset_DistributionSystemCommon": {"Reference": ("P_SINGLEVALUE", "IfcIdentifier")},
    "Qto_CableSegmentBaseQuantities": {"Length": ("Q_LENGTH", None)},
    "Pset_SpaceThermalLoad": {"EquipmentSensible": ("P_BOUNDEDVALUE", "IfcPowerMeasure")},
}
# occurrence attribute order where it is not the IfcElement one (checked against the schema by the test)
ELEMENT_ATTRS = ("GlobalId", "OwnerHistory", "Name", "Description", "ObjectType", "ObjectPlacement",
                 "Representation", "Tag", "PredefinedType")
OCCURRENCE_ATTRS = {
    "IfcElementAssembly": ELEMENT_ATTRS[:8] + ("AssemblyPlace", "PredefinedType"),
    "IfcMechanicalFastener": ELEMENT_ATTRS[:8] + ("NominalDiameter", "NominalLength", "PredefinedType"),
}
PROXY = "IfcBuildingElementProxy"
SHEET = "Bench"   # the sheet an instance's `sheet` seats it on (APK_SheetSeat.Sheet)

# where each bench field lives (anything else is reported by unmapped() and fails the round-trip test)
INSTANCE_KEYS = {"ref", "name", "part", "group", "kind", "identity", "make", "model", "brand", "icon", "about",
                 "no_live", "same_box_as", "declared", "sheet", "terminals", "mount", "seats",
                 "ports", "port_connectors"}   # the instance's own ports (instance_ports.json, ROAD-3708)
SEAT_KEYS = {"drawing", "sheet", "placement", "at"}   # instance.seats[]: its drawing sheets (ROAD-3690)
MOUNT_KEYS = {"in", "ru", "face"}   # instance.mount: the rack it is in, its lowest U, its rail face
IDENTITY_KEYS = {"serial", "mac", "uuid", "usb", "by_id", "read"}
TERMINAL_KEYS = {"pin", "id", "side", "index", "terminal", "domain", "signal", "node", "status", "sheet",
                 "point", "topic", "group", "connector", "bay", "card", "link"}
CONNECTION_KEYS = {"id", "kind", "medium", "domain", "why", "a", "b", "cable"}
CABLE_KEYS = {"part", "tag", "length_mm", "status", "colour"}
DOC_KEYS = {"schema", "name", "seeded_from", "units", "instances", "connections", "systems", "shelf", "source"}
SHELF_KIND = "shelf"   # APK_BenchInstance.Kind of a spare on the shelf (ROAD-3574): owned, not on the bench


def spine_names(path=None):
    """The spatial spine's names: config.ini [site] (APK_BIM_CONFIG names another file), else the defaults."""
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(path or os.environ.get("APK_BIM_CONFIG") or CONFIG, encoding="utf-8")
    except (OSError, configparser.Error):
        pass
    sec = cp["site"] if cp.has_section("site") else {}
    return {k: (str(sec.get(k) or "").strip() or d) for k, d in SPINE}


def s(text):
    """A STEP string: '' for a quote, \\\\ for a backslash, \\X2\\ / \\X4\\ past ASCII. Unlike ifc.s(), an
    empty string stays '' (None is $), so a bench field that is '' reads back as '' — the projection is lossless."""
    if text is None:
        return "$"
    out = []
    for ch in str(text):
        o = ord(ch)
        if ch == "'":
            out.append("''")
        elif ch == "\\":
            out.append("\\\\")
        elif 32 <= o < 127:
            out.append(ch)
        elif o <= 0xFFFF:
            out.append("\\X2\\%04X\\X0\\" % o)
        else:
            out.append("\\X4\\%08X\\X0\\" % o)
    return "'" + "".join(out) + "'"


def _number(v):
    return None if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v else v


def typed(measure, v):
    """IFCLABEL('x'), IFCINTEGER(3), IFCLENGTHMEASURE(1.5) ... for a template measure; None when v is not one."""
    m = measure.upper()
    if m in ("IFCLABEL", "IFCIDENTIFIER", "IFCTEXT", "IFCDATETIME"):
        return "%s(%s)" % (m, s(v)) if isinstance(v, str) else None
    if m == "IFCBOOLEAN":
        return "IFCBOOLEAN(%s)" % (".T." if v else ".F.") if isinstance(v, bool) else None
    n = _number(v)
    if n is None:
        return None
    if m in ("IFCINTEGER", "IFCCOUNTMEASURE"):
        return "%s(%d)" % (m, n) if float(n).is_integer() else None
    return "%s(%s)" % (m, ifc.f(n))


def _rows(set_name):
    return STANDARD.get(set_name) or ifc.template(set_name)


def is_ip(text):
    """An IPv4 or IPv6 literal anywhere in the text (a MAC's two-digit groups are not one)."""
    text = str(text or "")
    if IPV4.search(text):
        return True
    for m in IPV6.finditer(text):
        groups = m.group(0).split(":")
        if "::" in m.group(0) or any(len(g) > 2 for g in groups):
            return True
    return False


def _mac(text):
    hexes = re.sub(r"[^0-9a-f]", "", str(text or "").lower())
    return ":".join(hexes[i:i + 2] for i in range(0, len(hexes), 2)) if len(hexes) in (12, 16) else None


def _json_or_none(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":")) if v else None


def _json_back(text):
    try:
        return json.loads(text) if text else None
    except ValueError:
        return None


def untyped_object_type(inst):
    """The ObjectType of an occurrence with no type (USERDEFINED needs one, IFC rule): the part id it
    names, else the make + model the bench / import row gave (an unmatched device, ROAD-3705), else its name."""
    if inst.get("part"):
        return str(inst["part"])
    words = " ".join(str(inst[k]).strip() for k in ("make", "model") if str(inst.get(k) or "").strip())
    return words or str(inst.get("name") or inst.get("ref") or "Unmatched device")


def unmapped(doc):
    """[where] for every bench field the projection has no IFC home for (empty = lossless)."""
    out = ["doc.%s" % k for k in doc if k not in DOC_KEYS]
    for inst in doc.get("instances") or []:
        ref = inst.get("ref")
        out += ["%s.%s" % (ref, k) for k in inst if k not in INSTANCE_KEYS]
        out += ["%s.identity.%s" % (ref, k) for k in (inst.get("identity") or {}) if k not in IDENTITY_KEYS]
        out += ["%s.sheet.%s" % (ref, k) for k in (inst.get("sheet") or {}) if k not in ("x", "y", "w", "h")]
        out += ["%s.mount.%s" % (ref, k) for k in (inst.get("mount") or {}) if k not in MOUNT_KEYS]
        for seat in inst.get("seats") or []:
            out += ["%s.seats.%s" % (ref, k) for k in (seat if isinstance(seat, dict) else {"?": 0}) if k not in SEAT_KEYS]
        for t in inst.get("terminals") or []:
            out += ["%s.%s" % (t.get("pin"), k) for k in t if k not in TERMINAL_KEYS]
            out += ["%s.sheet.%s" % (t.get("pin"), k) for k in (t.get("sheet") or {}) if k not in ("dx", "dy")]
    shelf = doc.get("shelf")
    if shelf is not None and not isinstance(shelf, dict):
        out.append("doc.shelf")
    for pid, n in (shelf if isinstance(shelf, dict) else {}).items():
        if isinstance(n, bool) or not isinstance(n, int) or n < 1:
            out.append("shelf.%s" % pid)   # a count is a whole number of spares, at least one
    for c in doc.get("connections") or []:
        out += ["%s.%s" % (c.get("id"), k) for k in c if k not in CONNECTION_KEYS]
        out += ["%s.cable.%s" % (c.get("id"), k) for k in (c.get("cable") or {}) if k not in CABLE_KEYS]
        for e in ("a", "b"):
            out += ["%s.%s.%s" % (c.get("id"), e, k) for k in (c.get(e) or {}) if k not in ("ref", "pin", "terminal", "port")]
    return out + network.unmapped(doc)


def _end_key(end):
    end = end or {}
    if end.get("pin"):
        return ("pin", end.get("ref"), end["pin"])
    return ("port", end.get("ref"), end.get("port"))


def is_cabled(conn):
    """A real cable makes this link: it names one, or it was patched by hand on a wire."""
    return bool(conn.get("cable")) or (conn.get("kind") == "patched" and conn.get("medium", "wired") == "wired")


class _Model:
    def __init__(self, doc, library, registry, names, kits=False):
        self.doc = doc
        self.kits = kits        # bom.ifc: expand each occurrence's kit (bim/bom.py)
        self.makers = []        # (part, type ref) of every type written: one IfcActor per maker
        self.library = library
        self.registry = list(registry or [])
        self.names = names or spine_names()
        self.name = doc.get("name") or "Bench"
        self.W = ifc.Writer("bench/" + self.name)
        self.oh = self.W.oh
        self.lost = []          # (where, why) a value that did not fit its IFC home
        self.types = {}         # part id -> (type ref or None, type_for, occurrence entity)
        self.typed = {}         # type ref -> [occurrence refs], in order
        self.contained = []     # every element in the space
        self.occ = {}           # ref -> occurrence
        self.end_port = {}      # (connection index, 'a'|'b') -> port ref
        self.port_info = {}     # port ref -> (flow, system)
        self.groups = {}        # family name -> [occurrence refs]
        self.kit_warnings = []  # bim/bom.py kit_tree's (a cycle, a missing member)
        self.pin_port = {}      # (ref, pin) -> its terminal's main port (the network plan's members)
        self.racks = racks_of(doc, library)   # rack ref -> its part (the instances that are racks)
        self.rack_places = {}   # rack ref -> its IfcLocalPlacement
        self.held = {}          # rack ref -> [frame occurrence, mounted occurrences...] it aggregates
        self.frame_types = {}   # rack part id -> its IfcFurnitureType (ifc.write_frame)

    def add(self, text):
        return self.W.add(text)

    def g(self, *roles):
        return ifc.guid("bench", self.name, *[str(r) for r in roles])

    # ---- property sets ------------------------------------------------------------------------------
    def pset(self, set_name, pairs, objects, gid):
        """One IfcPropertySet / IfcElementQuantity of (name, value) pairs on objects; None when empty."""
        rows = _rows(set_name)
        props = []
        quantities = False
        for k, v in pairs:
            if v is None:
                continue
            kind, measure = rows[k][0], rows[k][1]
            if kind == "Q_WEIGHT":
                quantities = True
                n = _number(v)
                if n is None or n < 0:
                    self.lost.append(("%s.%s" % (set_name, k), "not a weight: %r" % (v,)))
                    continue
                props.append(self.add("IFCQUANTITYWEIGHT(%s,$,$,%s,$)" % (s(k), ifc.f(n))))
            elif kind == "P_BOUNDEDVALUE":   # a derived figure: the SetPointValue only
                x = typed(measure, v)
                if x is None:
                    self.lost.append(("%s.%s" % (set_name, k), "not a %s: %r" % (measure, v)))
                    continue
                props.append(self.add("IFCPROPERTYBOUNDEDVALUE(%s,$,$,$,$,%s)" % (s(k), x)))
            elif kind == "Q_LENGTH":
                n = _number(v)
                if n is None or n < 0:
                    self.lost.append(("%s.%s" % (set_name, k), "not a length: %r" % (v,)))
                    continue
                props.append(self.add("IFCQUANTITYLENGTH(%s,$,$,%s,$)" % (s(k), ifc.f(n))))
            elif kind == "P_LISTVALUE":
                items = [typed(measure, x) for x in (v if isinstance(v, list) else [v])]
                if not items or None in items:
                    self.lost.append(("%s.%s" % (set_name, k), "not a list of %s: %r" % (measure, v)))
                    continue
                props.append(self.add("IFCPROPERTYLISTVALUE(%s,$,(%s),$)" % (s(k), ",".join(items))))
            else:
                x = typed(measure, v)
                if x is None:
                    self.lost.append(("%s.%s" % (set_name, k), "not a %s: %r" % (measure, v)))
                    continue
                props.append(self.add("IFCPROPERTYSINGLEVALUE(%s,$,%s,$)" % (s(k), x)))
        if not props or not objects:
            return None
        if set_name.startswith("Qto_") or quantities:
            ref = self.add("IFCELEMENTQUANTITY('%s',%s,%s,$,$,(%s))" % (gid("qto"), self.oh, s(set_name), ",".join(props)))
        else:
            ref = self.add("IFCPROPERTYSET('%s',%s,%s,$,(%s))" % (gid("pset"), self.oh, s(set_name), ",".join(props)))
        self.add("IFCRELDEFINESBYPROPERTIES('%s',%s,$,$,(%s),%s)" % (gid("rel"), self.oh, ",".join(objects), ref))
        return ref

    def sets(self, obj, gid, table):
        for set_name, pairs in table:
            self.pset(set_name, pairs, [obj], lambda *r, n=set_name: gid(n, *r))

    # ---- types --------------------------------------------------------------------------------------
    def type_of(self, pid, library_ref):
        if pid in self.types:
            return self.types[pid]
        part = self.library.get(pid) if pid and self.library else None
        if not part:
            self.types[pid] = (None, None, PROXY)
            return self.types[pid]
        t = ifc.type_for(part)
        if t["entity"] is None:
            # a protocol / software / assumed-fabric part: the PART is no element, but the box on the bench is.
            # Its type is the category's (the class rule set aside), the class word kept as ElementType.
            m = V.mapping()
            rule = m["categories"].get(part.get("category")) or m["categories"]["Other"]
            part = {**part, "ifc": {"entity": rule["entity"], "predefined_type": "USERDEFINED",
                                    "element_type": str(part.get("class") or part.get("category") or "APK part")}}
        start = len(self.W.w.lines)
        ref, t, _ = ifc.write_type(self.W, part, library_ref, kit=False)
        if (t or {}).get("frame"):   # the rack's frame type, written by ifc.write_frame with the assembly type
            head = "IFCFURNITURETYPE('%s'," % ifc.guid("part", pid, "frame")
            for i in range(start, len(self.W.w.lines)):
                if self.W.w.lines[i].startswith(head):
                    self.frame_types[pid] = "#%d" % (i + 1)
        if ref:
            self.makers.append((part, ref))
        occ = (t or {}).get("occurrence") or PROXY
        self.types[pid] = (ref, t, occ)
        if ref:
            self.typed.setdefault(ref, (pid, []))
        return self.types[pid]

    def element(self, entity, gid, name, desc, tag, type_ref, predefined=None, object_type=None, placement=None,
                contained=True, attrs=None):
        attrs = {"GlobalId": "'%s'" % gid, "OwnerHistory": self.oh, "Name": s(name), "Description": s(desc),
                 "Tag": s(tag), "ObjectType": s(object_type), "ObjectPlacement": placement or "$",
                 **(attrs or {})}
        if predefined:
            attrs["PredefinedType"] = "." + predefined + "."
        if entity == "IfcElementAssembly":
            attrs["AssemblyPlace"] = ".NOTDEFINED."
        order = OCCURRENCE_ATTRS.get(entity, ELEMENT_ATTRS)
        ref = self.add("%s(%s)" % (entity.upper(), ",".join(attrs.get(a, "$") for a in order)))
        if type_ref:
            self.typed[type_ref][1].append(ref)
        if contained:
            self.contained.append(ref)
        return ref

    # ---- ports --------------------------------------------------------------------------------------
    def port(self, gid, name, desc, flow, system):
        ref = self.add("IFCDISTRIBUTIONPORT('%s',%s,%s,%s,$,$,$,%s,.%s.,%s)" % (
            gid, self.oh, s(name), s(desc), "." + flow + "." if flow else "$",
            V.mapping()["port"]["predefined_type"], "." + system + "." if system else "$"))
        self.port_info[ref] = (flow, system)
        return ref

    @staticmethod
    def flow_system(name, side, domain, group=None):
        m = V.mapping()["port"]
        earth = re.compile(m["earthing"]["match"], re.I)
        if earth.search(str(name or "")) or earth.search(str(group or "")):
            return m["earthing"]["flow"], m["earthing"]["system"]
        system = m["system"].get(domain, "SIGNAL") if domain in m["system"] else ("SIGNAL" if domain else None)
        return m["flow"].get(side or "", "NOTDEFINED"), system

    @staticmethod
    def type_rows(part):
        """{casefolded port name: row} and {group: row} of a part's port rows, as ifc.terminals names them."""
        by_name, by_group = {}, {}
        for i, row in enumerate((part or {}).get("ports") or []):
            for name, _ in ifc.terminals(row, i):
                by_name.setdefault(str(name).casefold(), row)
            if row.get("group"):
                by_group.setdefault(row["group"], row)
        return by_name, by_group

    def cable_words(self, port, connector, row, gid):
        """Pset_DistributionPortTypeCable from the terminal's own connector, else its type port row's."""
        src = {"connector": connector} if connector else row
        cable = ifc.connector_words(src)[0] if src and src.get("connector") else {}
        said = port_signal.protocols(row, self.port_info.get(port[0], (None, None))[1]) if row else None
        if said:   # the type row's own list, else the stream ids its words name (bim/port_signal.py)
            cable["Protocols"] = said
        if not cable:
            return
        ref = self.W.pset("Pset_DistributionPortTypeCable", list(cable.items()), "ports/" + port[1])
        if ref:
            self.add("IFCRELDEFINESBYPROPERTIES('%s',%s,$,$,(%s),%s)" % (gid("Pset_DistributionPortTypeCable", "rel"), self.oh, port[0], ref))

    def nest(self, owner, ports, gid):
        if ports:
            self.add("IFCRELNESTS('%s',%s,'Terminals',$,%s,(%s))" % (gid, self.oh, owner, ",".join(ports)))

    # ---- the model ----------------------------------------------------------------------------------
    def build(self):
        W, doc = self.W, self.doc
        for where in unmapped(doc):
            self.lost.append((where, "no IFC home"))
        # the sheet seats' context: a 2D 'Plan' context, its 'Annotation' subcontext a GRAPH_VIEW (a schematic)
        plan = self.add("IFCGEOMETRICREPRESENTATIONCONTEXT($,'Plan',2,1.E-05,%s,$)" % self.add(
            "IFCAXIS2PLACEMENT2D(%s,$)" % self.add("IFCCARTESIANPOINT((0.,0.))")))
        self.seat_ctx = self.add("IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Annotation','Plan',*,*,*,*,%s,$,.GRAPH_VIEW.,$)" % plan)
        project = self.add("IFCPROJECT('%s',%s,%s,%s,$,$,$,(%s,%s),%s)" % (
            self.g("project"), self.oh, s(self.name), s("The bench as one IFC model (apk.bim.bench/1, projected)"),
            W.ctx, plan, W.units))
        self.pset("APK_Bench", [("Schema", doc.get("schema")), ("SeededFrom", doc.get("seeded_from")),
                                ("Units", doc.get("units"))], [project], lambda *r: self.g("APK_Bench", *r))
        spine, parent, place = [], project, None
        for (key, _), entity, extra in zip(SPINE, ("IFCSITE", "IFCBUILDING", "IFCBUILDINGSTOREY", "IFCSPACE"),
                                           ("$,$,$,$,$", "$,$,$", "$", ".SPACE.,$")):
            place = self.add("IFCLOCALPLACEMENT(%s,%s)" % (place or "$", W.axis))
            ref = self.add("%s('%s',%s,%s,$,$,%s,$,$,.ELEMENT.,%s)" % (
                entity, self.g(key), self.oh, s(self.names[key]), place, extra))
            self.add("IFCRELAGGREGATES('%s',%s,$,$,%s,(%s))" % (self.g(key, "aggregates"), self.oh, parent, ref))
            spine.append(ref)
            parent = ref
        self.building, self.space, self.space_place = spine[1], spine[3], place
        library = self.add("IFCPROJECTLIBRARY('%s',%s,'Bench parts',%s,$,$,$,$,$)" % (
            self.g("library"), self.oh, s("One type per BIM part the bench uses, as each part's own file writes it")))
        self.add("IFCRELDECLARES('%s',%s,$,$,%s,(%s))" % (self.g("library", "declared"), self.oh, project, library))

        instances = doc.get("instances") or []
        conns = doc.get("connections") or []
        uses = {}
        for ci, c in enumerate(conns):
            for e in ("a", "b"):
                uses.setdefault(_end_key(c.get(e)), []).append((ci, e))
        live = self._registry_matches(instances)
        for inst in instances:
            self.instance(inst, library, uses, conns, live.get(inst.get("ref")))
        self.registry_occurrences(library, live)
        cable_parts = [str((c.get("cable") or {}).get("part") or "") for c in conns]
        for pid in cable_parts:
            if pid:
                self.type_of(pid, library)
        self.cables = {}
        for ci, c in enumerate(conns):
            self.connection(ci, c, library)
        if not self.kits:
            self.shelf(library)
        for name, refs in self.groups.items():
            grp = self.add("IFCGROUP('%s',%s,%s,%s,$)" % (self.g("group", name), self.oh, s(name), s("A bench family")))
            self.add("IFCRELASSIGNSTOGROUP('%s',%s,$,$,(%s),$,%s)" % (self.g("group", name, "members"), self.oh, ",".join(refs), grp))
        self.systems(conns)
        network.emit(self)   # the planned VLANs, subnets and streams (bim/network.py)
        for rack in [r for r in self.racks if r in self.held]:
            self.add("IFCRELAGGREGATES('%s',%s,'Rack',$,%s,(%s))" % (
                self.g("inst", rack, "aggregates"), self.oh, self.occ[rack], ",".join(self.held[rack])))
        self.rollups()
        ifc.write_makers(W, self.makers)
        for type_ref, (pid, occs) in self.typed.items():
            if occs:
                self.add("IFCRELDEFINESBYTYPE('%s',%s,$,$,(%s),%s)" % (
                    self.g("typed", pid), self.oh, ",".join(occs), type_ref))
        if self.contained:
            self.add("IFCRELCONTAINEDINSPATIALSTRUCTURE('%s',%s,'The bench',$,(%s),%s)" % (
                self.g("contained"), self.oh, ",".join(self.contained), self.space))
        return self.text()

    def shelf(self, library):
        """The shelf's spares (ROAD-3574): one occurrence each, typed, in the group 'Shelf', not in the room."""
        spares = []
        for pid, n in sorted((self.doc.get("shelf") or {}).items()):
            if isinstance(n, bool) or not isinstance(n, int) or n < 1:
                continue
            type_ref, _, entity = self.type_of(pid, library)
            part = self.library.get(pid) if self.library else None
            label = (part or {}).get("name") or pid
            for k in range(1, n + 1):
                gid = lambda *r, k=k: self.g("shelf", pid, k, *r)  # noqa: E731
                occ = self.element(entity, gid(), "%s (spare %d)" % (label, k), "On the shelf: owned, not on the bench",
                                   "shelf:%s#%d" % (pid, k), type_ref, predefined="USERDEFINED" if not type_ref else None,
                                   object_type=pid if not type_ref else None, contained=False)
                self.sets(occ, gid, [("APK_BenchInstance", [("Part", pid), ("Kind", SHELF_KIND)])])
                spares.append(occ)
        if spares:
            grp = self.add("IFCGROUP('%s',%s,'Shelf',%s,$)" % (self.g("shelf"), self.oh,
                                                               s("Spares owned, not on the bench (the library's Collection)")))
            self.add("IFCRELASSIGNSTOGROUP('%s',%s,$,$,(%s),$,%s)" % (self.g("shelf", "members"), self.oh, ",".join(spares), grp))

    def _registry_matches(self, instances):
        """bench ref -> the registry record that is the same device (serial, MAC or announced uuid)."""
        if not self.registry:
            return {}
        idx = {}
        for rec in self.registry:
            if rec.get("serial"):
                idx.setdefault(("serial", str(rec["serial"]).upper()), rec)
            if _mac(rec.get("mac")):
                idx.setdefault(("mac", _mac(rec["mac"])), rec)
            for uid in rec.get("ids") or []:
                idx.setdefault(("uuid", str(uid).lower()), rec)
        out = {}
        for inst in instances:
            ident = inst.get("identity") or {}
            hit = (idx.get(("serial", str(ident.get("serial")).upper())) if ident.get("serial") else None) \
                or (idx.get(("mac", _mac(ident.get("mac")))) if ident.get("mac") else None) \
                or (idx.get(("uuid", str(ident.get("uuid")).lower())) if ident.get("uuid") else None)
            if hit:
                out[inst.get("ref")] = hit
        return out

    def identity_key(self, inst, part):
        ident = inst.get("identity") or {}
        serial = str(ident.get("serial") or "").strip()
        if serial and serial.lower() not in PLACEHOLDER_SERIAL and part and not str(part.get("id", "")).startswith("unidentified/"):
            return "serial:%s:%s:%s" % (P.slug(part.get("manufacturer") or part.get("maker")), P.slug(part.get("model")), serial)
        if _mac(ident.get("mac")):
            return "mac:" + _mac(ident["mac"])
        if ident.get("usb"):
            return "usb:" + str(ident["usb"])
        return None

    def instance(self, inst, library, uses, conns, rec):
        ref = inst.get("ref")
        pid = inst.get("part")
        type_ref, t, entity = self.type_of(pid, library)
        gid = lambda *r: self.g("inst", ref, *r)  # noqa: E731
        rack = self.rack_of(inst)
        placement = self.rack_place(ref) if ref in self.racks else self.mounted_place(inst, rack) if rack else None
        occ = self.element(entity, gid(), inst.get("name"), inst.get("about"), ref, type_ref,
                           predefined="USERDEFINED" if not type_ref else None,
                           object_type=untyped_object_type(inst) if not type_ref else None,
                           placement=placement, contained=not rack)
        self.occ[ref] = occ
        if ref in self.racks:
            self.frame(ref, inst)
        if rack:
            self.held.setdefault(rack, []).append(occ)
        if inst.get("mount") is not None:
            self.position(occ, ref, inst, gid)
        if inst.get("group") is not None:
            self.groups.setdefault(inst["group"], []).append(occ)
        part = self.library.get(pid) if pid and self.library else None
        ident = inst.get("identity") or {}
        for k, v in ident.items():
            if k in IDENTITY_KEYS and k != "read" and is_ip(v):
                self.lost.append(("%s.identity.%s" % (ref, k), "an address is never identity"))
        clean = {k: v for k, v in ident.items() if k == "read" or not is_ip(v)}
        key = (rec or {}).get("key") if rec and not is_ip((rec or {}).get("key")) else self.identity_key(inst, part)
        sheet = inst.get("sheet") or {}
        self.sets(occ, gid, [
            ("Pset_ManufacturerOccurrence", [("SerialNumber", clean.get("serial"))]),
            ("APK_Identity", [("IdentityKey", key), ("MacAddress", clean.get("mac")),
                              ("AnnouncedIds", [clean["uuid"]] if clean.get("uuid") is not None else None),
                              ("UsbSerial", clean.get("usb")), ("UsbById", clean.get("by_id")),
                              ("IdentityRead", clean.get("read")),
                              ("IdentityAliases", self.aliases(rec)),
                              ("Protocol", (rec or {}).get("protocol")), ("Firmware", (rec or {}).get("firmware"))]),
            ("APK_BenchInstance", [("Part", pid), ("Kind", inst.get("kind")), ("Make", inst.get("make")),
                                   ("Model", inst.get("model")), ("Brand", inst.get("brand")), ("Icon", inst.get("icon")), ("NoLive", inst.get("no_live")),
                                   ("SameBoxAs", inst.get("same_box_as")), ("Declared", inst.get("declared"))]),
            # what a connector dropped on THIS device gave it (instance_ports.json, ROAD-3688/3708): the CAD's
            # own APK_Placement.Ports / PortConnectors, as JSON — the occurrence's, never its type's
            ("APK_Placement", [("Ports", _json_or_none(inst.get("ports"))),
                               ("PortConnectors", _json_or_none(inst.get("port_connectors")))]),
        ])
        self.seat(occ, ref, sheet)
        for seat in inst.get("seats") or []:
            self.drawing_seat(occ, ref, seat)
        by_name, by_group = self.type_rows(part)
        ports = []
        for term in inst.get("terminals") or []:
            ports += self.terminal(ref, term, uses, conns, by_name, by_group)
        declared = []
        for key2 in uses:
            if key2[0] == "port" and key2[1] == ref and key2 not in declared:
                declared.append(key2)
        for key2 in declared:
            ports += self.declared_port(ref, key2[2], uses, conns, by_name)
        self.nest(occ, ports, self.g("inst", ref, "nests"))
        if self.kits:
            from . import bom
            self.kit(occ, bom.kit_tree(self.library, pid, ("inst", ref), ref, warnings=self.kit_warnings), library)

    def kit(self, whole, groups, library):
        """An occurrence's expanded kit (bim/bom.py kit_tree): one ACCESSORY_ASSEMBLY per place aggregated
        by the occurrence, each aggregating its units, typed by their member's type; recursively."""
        assemblies = []
        for group in groups:
            asm = self.add(ifc.occurrence("IfcElementAssembly", {
                "GlobalId": "'%s'" % self.g(*group["roles"]), "OwnerHistory": self.oh,
                "Name": s("%s kit" % (group["place"] or "unplaced").capitalize()),
                "AssemblyPlace": "." + group["enum"] + ".", "PredefinedType": ".ACCESSORY_ASSEMBLY."}))
            assemblies.append(asm)
            units, by_line = [], {}
            for u in group["units"]:
                type_ref, t, entity = self.type_of(u["part"], library)
                size = ifc.fastener_size((u["member"] or {}).get("physical")) if entity == "IfcMechanicalFastener" else {}
                occ = self.element(entity, self.g(*u["roles"]), u["part"], u["role"], u["ref"], type_ref,
                                   predefined="USERDEFINED" if not type_ref else None,
                                   object_type=u["part"] if not type_ref else None, contained=False, attrs=size)
                units.append(occ)
                by_line.setdefault(u["line"], (u, []))[1].append(occ)
                if u["kit"]:
                    self.kit(occ, u["kit"], library)
            for i, (u, occs) in by_line.items():
                self.pset("APK_KitComponent", [("PartId", u["part"]), ("Role", u["role"]), ("Line", i), ("Of", u["of"])],
                          occs, lambda *r, roles=group["roles"], i=i: self.g(*roles, "line", i, *r))
            self.add("IFCRELAGGREGATES('%s',%s,'Kit',$,%s,(%s))" % (
                self.g(*group["roles"], "aggregates"), self.oh, asm, ",".join(units)))
        if assemblies:
            self.add("IFCRELAGGREGATES('%s',%s,'Kit',$,%s,(%s))" % (
                self.g(*groups[0]["roles"][:-2], "kit", "aggregates"), self.oh, whole, ",".join(assemblies)))

    # ---- racks ----------------------------------------------------------------------------------------
    def rack_of(self, inst):
        """The rack ref an instance's mount names, when that is a rack on the bench (else None, and lost)."""
        mount = inst.get("mount")
        if mount is None:
            return None
        where = mount.get("in") if isinstance(mount, dict) else None
        if where not in self.racks or where == inst.get("ref"):
            self.lost.append(("%s.mount" % inst.get("ref"), "mounted in %r, which is no rack on the bench" % (where,)))
            return None
        return where

    def rack_place(self, ref):
        if ref not in self.rack_places:   # the rack stands at the room's origin until the bench says where
            self.rack_places[ref] = self.add("IFCLOCALPLACEMENT(%s,%s)" % (self.space_place, self.W.axis))
        return self.rack_places[ref]

    def mounted_place(self, inst, rack):
        """Relative to the rack: up FirstUnitHeight + (ru - 1) U; a rear device at the far rail, turned 180 degrees."""
        mount = inst["mount"]
        facts = rack_facts(self.racks[rack])
        ru = mount.get("ru")
        z = (facts["first_unit_mm"] or 0) + ((ru - 1) * P.RU_MM if _number(ru) is not None else 0)
        if str(mount.get("face") or "front").lower() == "rear":
            at = "IFCAXIS2PLACEMENT3D(%s,%s,%s)" % (
                self.add("IFCCARTESIANPOINT((%s,%s,%s))" % (ifc.f(facts["width_mm"] or 0), ifc.f(facts["depth_mm"] or 0), ifc.f(z))),
                self.add("IFCDIRECTION((0.,0.,1.))"), self.add("IFCDIRECTION((-1.,0.,0.))"))
        else:
            at = "IFCAXIS2PLACEMENT3D(%s,$,$)" % self.add("IFCCARTESIANPOINT((0.,0.,%s))" % ifc.f(z))
        return self.add("IFCLOCALPLACEMENT(%s,%s)" % (self.rack_place(rack), self.add(at)))

    def frame(self, ref, inst):
        """The rack's empty frame: an IfcFurniture typed by the part's frame type, at the rack's origin."""
        pid = inst.get("part")
        part = self.racks[ref]
        frame_type = self.frame_types.get(pid)
        gid = lambda *r: self.g("inst", ref, "frame", *r)  # noqa: E731
        place = self.add("IFCLOCALPLACEMENT(%s,%s)" % (self.rack_place(ref), self.W.axis))
        occ = self.element("IfcFurniture", gid(), "%s frame" % (inst.get("name") or ref), None, None, None,
                           placement=place, contained=False)
        if frame_type:
            self.typed.setdefault(frame_type, (pid + "/frame", []))[1].append(occ)
        facts = rack_facts(part)
        self.pset("APK_Rack", [("RackUnits", facts["capacity_u"]), ("StaticLoadRating", facts["load_rating_kg"]),
                               ("FirstUnitHeight", facts["first_unit_mm"]), ("UsableDepth", facts["usable_depth_mm"]),
                               ("RailStandard", facts["rail_standard"])], [occ], lambda *r: gid("APK_Rack", *r))
        self.held.setdefault(ref, []).insert(0, occ)

    def position(self, occ, ref, inst, gid):
        mount = inst.get("mount") or {}
        part = self.library.get(inst.get("part")) if inst.get("part") and self.library else None
        face = mount.get("face")
        if face is not None and face not in ("front", "rear"):
            self.lost.append(("%s.mount.face" % ref, "a rail face is 'front' or 'rear': %r" % (face,)))
            face = None
        self.pset("APK_RackPosition", [
            ("Rack", mount.get("in")), ("StartUnit", mount.get("ru")),
            ("RackUnits", ((part or {}).get("physical") or {}).get("rack_units")),
            ("Face", face.upper() if isinstance(face, str) else face)], [occ], lambda *r: gid("APK_RackPosition", *r))

    def rollups(self):
        """The derived roll-ups (bim/rollup.py): per rack, and the bench's heat on its space."""
        rig = R.rollup(rig_node(self.doc, self.library, self.racks))
        for res in rig["parts"]:
            ref = res["id"]
            if ref in self.racks and ref in self.occ:
                gid = lambda *r, ref=ref: self.g("inst", ref, "rollup", *r)  # noqa: E731
                self.pset("APK_PowerRollup", rollup_props(res), [self.occ[ref]], lambda *r: gid("APK_PowerRollup", *r))
                self.pset("APK_RackQuantities", [("LoadedGrossWeight", res["weightKg"])], [self.occ[ref]],
                          lambda *r: gid("APK_RackQuantities", *r))
        if rig["heatW"] is not None:
            self.pset("Pset_SpaceThermalLoad", [("EquipmentSensible", rig["heatW"])], [self.space],
                      lambda *r: self.g("space", "Pset_SpaceThermalLoad", *r))
        self.pset("APK_PowerRollup", rollup_props(rig), [self.space], lambda *r: self.g("space", "APK_PowerRollup", *r))

    @staticmethod
    def aliases(rec):
        """A registry record's earlier identity keys, oldest first (instances.py `aliases`); never an address."""
        out = [str(a) for a in (rec or {}).get("aliases") or [] if a and not is_ip(a)]
        return out or None

    def seat(self, occ, ref, sheet):
        """The instance's seat on the bench sheet: a placed, outlined IfcAnnotation assigned to its occurrence."""
        if not sheet:
            return
        x, y = _number(sheet.get("x")), _number(sheet.get("y"))
        if x is None or y is None:
            self.lost.append(("%s.sheet" % ref, "a seat is placed at x, y mm: %r" % (sheet,)))
            return
        gid = lambda *r: self.g("inst", ref, "seat", SHEET, *r)  # noqa: E731
        at = self.add("IFCAXIS2PLACEMENT3D(%s,$,$)" % self.add("IFCCARTESIANPOINT((%s,%s,0.))" % (ifc.f(x), ifc.f(y))))
        place = self.add("IFCLOCALPLACEMENT(%s,%s)" % (self.space_place, at))
        w, h = _number(sheet.get("w")), _number(sheet.get("h"))
        shape = "$"
        if w and h and w > 0 and h > 0:
            corners = [self.add("IFCCARTESIANPOINT((%s,%s))" % (ifc.f(px), ifc.f(py)))
                       for px, py in ((0, 0), (w, 0), (w, h), (0, h))]
            line = self.add("IFCPOLYLINE((%s))" % ",".join(corners + corners[:1]))
            rep = self.add("IFCSHAPEREPRESENTATION(%s,'Annotation','Curve2D',(%s))" % (self.seat_ctx, line))
            shape = self.add("IFCPRODUCTDEFINITIONSHAPE($,$,(%s))" % rep)
        ann = self.add("IFCANNOTATION('%s',%s,%s,%s,'SheetSeat',%s,%s,.USERDEFINED.)" % (
            gid(), self.oh, s(ref), s("Its seat on the bench sheet: a schematic place, not its room position"), place, shape))
        # placed in the space but not contained in it: what the space contains is its devices and cables
        self.add("IFCRELASSIGNSTOPRODUCT('%s',%s,'Sheet seat',$,(%s),$,%s)" % (gid("assigned"), self.oh, ann, occ))
        self.pset("APK_SheetSeat", [("Sheet", SHEET), ("Width", sheet.get("w")), ("Height", sheet.get("h"))], [ann],
                  lambda *r: gid("APK_SheetSeat", *r))

    def drawing_seat(self, occ, ref, seat):
        """The occurrence's seat on one CAD drawing sheet (ROAD-3690): an IfcAnnotation 'SheetSeat' assigned to
        its occurrence, as the bench seat is, naming the drawing and the sheet. Not placed and not outlined:
        BIM keeps only the index (projects.json); the drawing's IFC carries the occurrence where it is drawn."""
        drawing = str((seat or {}).get("drawing") or "").strip() if isinstance(seat, dict) else ""
        if not drawing:
            self.lost.append(("%s.seats" % ref, "a drawing seat names its drawing: %r" % (seat,)))
            return
        sheet = str(seat.get("sheet") or "").strip() or "Model"
        at = seat.get("at")
        if isinstance(at, str):   # 2026-11-11T18:00:00-0500 → IfcDateTime's 2026-11-11T18:00:00-05:00
            at = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", at.strip())
        gid = lambda *r: self.g("inst", ref, "seat", drawing, sheet, *r)  # noqa: E731
        ann = self.add("IFCANNOTATION('%s',%s,%s,%s,'SheetSeat',$,$,.USERDEFINED.)" % (
            gid(), self.oh, s(ref), s("Its seat on %s, sheet %s: where the project places it" % (drawing, sheet))))
        self.add("IFCRELASSIGNSTOPRODUCT('%s',%s,'Sheet seat',$,(%s),$,%s)" % (gid("assigned"), self.oh, ann, occ))
        placement = seat.get("placement")
        self.pset("APK_SheetSeat", [("Sheet", sheet), ("Drawing", drawing),
                                    ("Placement", str(placement) if placement not in (None, "") else None),
                                    ("AssignedAt", at or None)], [ann],
                  lambda *r: gid("APK_SheetSeat", *r))

    def terminal(self, ref, term, uses, conns, by_name, by_group):
        tid = term.get("id")
        gid = lambda *r: self.g("inst", ref, "port", tid, *r)  # noqa: E731
        row = by_name.get(str(term.get("terminal") or "").casefold()) or by_group.get(term.get("group"))
        flow, system = self.flow_system(term.get("terminal"), term.get("side"), term.get("domain"), term.get("group"))
        main = self.port(gid(), term.get("terminal"), term.get("signal"), flow, system)
        self.pin_port[(ref, term.get("pin"))] = main
        sheet = term.get("sheet") or {}
        self.sets(main, gid, [
            ("Pset_DistributionPortCommon", [("PortNumber", term.get("index"))]),
            ("APK_Terminal", [("Pin", term.get("pin")), ("TerminalId", tid), ("Group", term.get("group")),
                              ("Domain", term.get("domain")), ("Side", term.get("side")), ("Card", term.get("card")),
                              ("PatchBay", term.get("bay")), ("Node", term.get("node")), ("Status", term.get("status")),
                              ("Link", term.get("link")), ("CapturePoint", term.get("topic")),
                              ("CapturePointPath", term.get("point")), ("SheetDx", sheet.get("dx")),
                              ("SheetDy", sheet.get("dy")), ("Connector", term.get("connector"))]),
        ])
        self.cable_words((main, "%s/%s" % (ref, tid)), term.get("connector"), row, gid)
        return [main] + self.fan_out(("pin", ref, term.get("pin")), main, term.get("terminal"), term.get("pin"),
                                     term.get("domain"), term.get("side"), uses, conns, gid)

    def fan_out(self, key, main, name, marker, domain, side, uses, conns, gid):
        ends = uses.get(key) or []
        if len(ends) == 1:
            self.end_port[ends[0]] = main
            return []
        out = []
        flow, system = self.port_info[main]
        for ci, e in ends:
            cid = conns[ci].get("id")
            p = self.port(gid("fan", cid, e), "%s / %s" % (name, cid), None, flow, system)
            self.pset("APK_Terminal", [("FansOutOf", marker), ("Domain", domain), ("Side", side)], [p],
                      lambda *r, c=cid, e=e: gid("fan", c, e, "APK_Terminal", *r))
            self.end_port[(ci, e)] = p
            out.append(p)
        return out

    def declared_port(self, ref, name, uses, conns, by_name):
        gid = lambda *r: self.g("inst", ref, "port", "decl:%s" % name, *r)  # noqa: E731
        row = by_name.get(str(name or "").casefold()) or {}
        domain = row.get("domain") or conns[uses[("port", ref, name)][0][0]].get("domain")
        flow, system = self.flow_system(name, row.get("side"), domain, row.get("group"))
        main = self.port(gid(), name, row.get("signal"), flow, system)
        self.pset("APK_Terminal", [("Status", "declared"), ("Group", row.get("group")), ("Domain", domain),
                                   ("Side", row.get("side"))], [main], lambda *r: gid("APK_Terminal", *r))
        self.cable_words((main, "%s/decl:%s" % (ref, name)), None, row or None, gid)
        return [main] + self.fan_out(("port", ref, name), main, name, "port:%s" % name, domain, row.get("side"),
                                     uses, conns, gid)

    def registry_occurrences(self, library, matched):
        """The site model: every identified registry record no bench instance already is."""
        taken = {id(r) for r in matched.values()}
        for rec in sorted(self.registry, key=lambda r: str(r.get("key"))):
            key = str(rec.get("key") or "")
            if id(rec) in taken or rec.get("unidentified") or not rec.get("part") or not key or is_ip(key):
                continue
            type_ref, t, entity = self.type_of(rec["part"], library)
            first = (self.aliases(rec) or [key])[0]   # an upgraded mac: -> serial: record keeps its first GlobalId
            gid = lambda *r, k=first: ifc.guid("inst", k, *[str(x) for x in r])  # noqa: E731
            occ = self.element(entity, gid(), rec.get("name"), None, None, type_ref,
                               predefined="USERDEFINED" if not type_ref else None,
                               object_type=rec["part"] if not type_ref else None)
            serial = str(rec.get("serial") or "").strip()
            self.sets(occ, gid, [
                ("Pset_ManufacturerOccurrence", [("SerialNumber", serial if serial.lower() not in PLACEHOLDER_SERIAL else None)]),
                ("APK_Identity", [("IdentityKey", key), ("MacAddress", _mac(rec.get("mac"))),
                                  ("AnnouncedIds", [str(x) for x in rec.get("ids") or []] or None),
                                  ("IdentityAliases", self.aliases(rec)),
                                  ("Protocol", rec.get("protocol")), ("Firmware", rec.get("firmware"))]),
            ])
            part = self.library.get(rec["part"]) if self.library else None
            ports = []
            for i, row in enumerate((part or {}).get("ports") or []):
                for name, n in ifc.terminals(row, i):
                    pg = lambda *r, i=i, n=n: gid("port", i, n, *r)  # noqa: E731
                    flow, system = self.flow_system(name, row.get("side", "input"), row.get("domain", "signal"), row.get("group"))
                    p = self.port(pg(), name, row.get("signal"), flow, system)
                    self.sets(p, pg, [("Pset_DistributionPortCommon", [("PortNumber", n)]),
                                      ("APK_Terminal", [("Group", row.get("group")), ("Domain", row.get("domain")),
                                                        ("Side", row.get("side"))])])
                    ports.append(p)
            self.nest(occ, ports, gid("nests"))

    def connection(self, ci, c, library):
        cid = c.get("id")
        pa, pb = self.end_port.get((ci, "a")), self.end_port.get((ci, "b"))
        if not pa or not pb:
            self.lost.append(("%s" % cid, "an end names no terminal of an instance on the bench"))
            return
        why = c.get("why")
        conn_props = [("ConnectionId", cid), ("Kind", c.get("kind")), ("Medium", c.get("medium")), ("Domain", c.get("domain"))]
        if not is_cabled(c):
            self.add("IFCRELCONNECTSPORTS('%s',%s,%s,%s,%s,%s,$)" % (self.g("conn", cid), self.oh, s(cid), s(why), pa, pb))
            self.pset("APK_Connection", conn_props, [pa], lambda *r: self.g("conn", cid, "APK_Connection", *r))
            return
        cable = c.get("cable") or {}
        gid = lambda *r: self.g("conn", cid, "cable", *r)  # noqa: E731
        type_ref = None
        if cable.get("part"):
            type_ref, t, entity = self.type_of(str(cable["part"]), library)
            if entity != "IfcCableSegment":
                type_ref = None   # a cable part whose type is not a cable segment: the segment stays untyped
        seg = self.element("IfcCableSegment", gid(), cid, None, cable.get("tag"), type_ref,
                           predefined=None if type_ref else "CABLESEGMENT")
        self.cables[ci] = seg
        _, system = self.flow_system(None, None, c.get("domain"))
        ends = []
        for end, dev in (("A", pa), ("B", pb)):
            dflow = self.port_info[dev][0]
            flow = {"SOURCE": "SINK", "SINK": "SOURCE"}.get(dflow, "SOURCEANDSINK")
            ends.append(self.port(gid("end", end), end, None, flow, self.port_info[dev][1] or system))
        self.nest(seg, ends, gid("nests"))
        self.add("IFCRELCONNECTSPORTS('%s',%s,%s,%s,%s,%s,$)" % (self.g("conn", cid, "A"), self.oh, s(cid), s(why), pa, ends[0]))
        self.add("IFCRELCONNECTSPORTS('%s',%s,%s,%s,%s,%s,$)" % (self.g("conn", cid, "B"), self.oh, s(cid), s(why), ends[1], pb))
        self.sets(seg, gid, [
            ("APK_Connection", conn_props + [("CablePart", cable.get("part")), ("CableStatus", cable.get("status")),
                                             ("CableColour", cable.get("colour"))]),
            ("Qto_CableSegmentBaseQuantities", [("Length", cable.get("length_mm"))]),
        ])

    def systems(self, conns):
        """Each connected component of one domain (wireless apart) — derived here, never stored."""
        order = {i.get("ref"): n for n, i in enumerate(self.doc.get("instances") or [])}
        comps = {}
        for ci, c in enumerate(conns):
            a, b = (c.get("a") or {}).get("ref"), (c.get("b") or {}).get("ref")
            if a not in self.occ or b not in self.occ or (ci, "a") not in self.end_port or (ci, "b") not in self.end_port:
                continue
            key = (str(c.get("domain") or ""), "wireless" if c.get("medium") == "wireless" else "wired")
            comps.setdefault(key, []).append((ci, a, b))
        out = []
        for (domain, medium), edges in comps.items():
            parent = {}

            def find(x):
                while parent.setdefault(x, x) != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x
            for _, a, b in edges:
                parent[find(a)] = find(b)
            members = {}
            for ci, a, b in edges:
                members.setdefault(find(a), []).append((ci, a, b))
            for group in members.values():
                out.append((min(ci for ci, _, _ in group), domain, medium, group))
        for _, domain, medium, group in sorted(out, key=lambda x: x[0]):
            degree = {}
            for _, a, b in group:
                degree[a] = degree.get(a, 0) + 1
                degree[b] = degree.get(b, 0) + 1
            hub = sorted(degree, key=lambda r: (-degree[r], order.get(r, 1 << 30)))[0]
            refs = sorted(degree, key=lambda r: order.get(r, 1 << 30))
            objs = [self.occ[r] for r in refs] + [self.cables[ci] for ci, _, _ in group if ci in self.cables]
            if medium == "wireless":
                pre = "COMMUNICATION"
            else:
                pre = self.flow_system(None, None, domain)[1] or "NOTDEFINED"
            ref_key = "%s/%s/%s" % (domain or "-", medium, hub)
            gid = lambda *r, k=ref_key: self.g("system", k, *r)  # noqa: E731
            sysref = self.add("IFCDISTRIBUTIONSYSTEM('%s',%s,%s,%s,$,$,.%s.)" % (
                gid(), self.oh, s("%s %s via %s" % (domain or "unnamed", medium, hub)),
                s("Derived on export from the bench's %s connections; never stored" % (domain or "unnamed")), pre))
            self.add("IFCRELASSIGNSTOGROUP('%s',%s,$,$,(%s),$,%s)" % (gid("members"), self.oh, ",".join(objs), sysref))
            self.pset("Pset_DistributionSystemCommon", [("Reference", ref_key)], [sysref], lambda *r: gid("common", *r))
            self.add("IFCRELSERVICESBUILDINGS('%s',%s,$,$,%s,(%s))" % (gid("serves"), self.oh, sysref, self.building))

    def text(self):
        return "\n".join([
            "ISO-10303-21;", "HEADER;",
            "FILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');",
            "FILE_NAME(%s,'1970-01-01T00:00:00',('APK.audio'),('APK.audio'),'DATABASE.server.BIM','APK.audio BIM bench','');" % (
                s(self.name + ".ifc")),
            "FILE_SCHEMA(('IFC4X3_ADD2'));", "ENDSEC;", "DATA;", self.W.w.body(), "ENDSEC;", "END-ISO-10303-21;", "",
        ])


# ==================================================================================== racks and roll-ups

def _psets(part):
    return (ifc_block.derive(part)[0].get("psets") or {}) if part else {}


def racks_of(doc, library):
    """{ref: part} of the bench instances that are racks: their part's type rule has a frame."""
    out = {}
    for inst in doc.get("instances") or []:
        part = library.get(inst.get("part")) if inst.get("part") and library else None
        if part and ifc.type_for(part).get("frame"):
            out[inst.get("ref")] = part
    return out


def rack_facts(part):
    """What a rack part states about its frame: its APK_Rack (the ifc block) and its envelope, mm."""
    rack = _psets(part).get("APK_Rack") or {}
    phys = (part or {}).get("physical") or {}
    return {"capacity_u": _number(rack.get("RackUnits")), "load_rating_kg": _number(rack.get("StaticLoadRating")),
            "first_unit_mm": _number(rack.get("FirstUnitHeight")), "usable_depth_mm": _number(rack.get("UsableDepth")),
            "rail_standard": rack.get("RailStandard") if isinstance(rack.get("RailStandard"), str) else None,
            "width_mm": _number(phys.get("width_mm")),
            "depth_mm": _number(rack.get("UsableDepth")) or _number(phys.get("depth_mm"))}


def part_figures(part):
    """{watts, heatW, weightKg, powerFactor} a part states (its ifc block, the old keys folded in); None unknown."""
    if not part:
        return {}
    blk, power, phys = ifc_block.derive(part)
    elec = (blk.get("psets") or {}).get(ifc_block.ELEC) or {}
    power_b = ifc_block.bounded(elec.get("Power")) or {}
    return {"watts": _number(elec.get("NominalPowerConsumption")) if _number(elec.get("NominalPowerConsumption")) is not None
            else power_b.get("set_point", power_b.get("upper")),
            "heatW": _number(elec.get("HeatDissipation")), "weightKg": _number((blk.get("qto") or {}).get("GrossWeight")),
            "powerFactor": _number(elec.get("PowerFactor"))}


def rig_node(doc, library, racks=None):
    """The bench as one roll-up tree (bim/rollup.py): each rack holds its frame (role 'frame', the rack part's
    own figures) and what is mounted in it; every other instance stands loose. A distribution board (a PDU)
    passes its loads through."""
    racks = racks_of(doc, library) if racks is None else racks
    nodes, held = [], {r: [] for r in racks}
    for inst in doc.get("instances") or []:
        ref = inst.get("ref")
        part = library.get(inst.get("part")) if inst.get("part") and library else None
        if ref in racks:
            facts = rack_facts(part)
            node = {"id": ref, "parts": held[ref]}
            node["parts"].insert(0, {"id": ref + "/frame", "role": "frame", "type": part_figures(part)})
            if facts["load_rating_kg"] is not None:
                node["capacityKg"] = facts["load_rating_kg"]
            nodes.append(node)
            continue
        node = {"id": ref, "type": part_figures(part)}
        if part and ifc.type_for(part).get("entity") == "IfcElectricDistributionBoardType":
            node["passThrough"] = True
        where = (inst.get("mount") or {}).get("in") if isinstance(inst.get("mount"), dict) else None
        if where in held and where != ref:
            held[where].append(node)
        else:
            nodes.append(node)
    return {"id": doc.get("name") or "Bench", "parts": nodes}


def rollup_props(res):
    """APK_PowerRollup's (name, value) pairs for one roll-up result."""
    return [("Load", res["watts"]), ("Heat", res["heatW"]), ("Weight", res["weightKg"]),
            ("ApparentPowerVA", res["va"]),
            ("LoadPartial", res["partial"]["watts"]), ("HeatPartial", res["partial"]["heatW"]),
            ("WeightPartial", res["partial"]["weightKg"]),
            ("UnknownLoadCount", res["unknown"]["watts"]), ("UnknownWeightCount", res["unknown"]["weightKg"]),
            ("HeatAssumed", res["heatAssumed"]), ("PowerFactorAssumed", res["pfAssumed"]),
            ("Payload", res.get("payloadKg")), ("PayloadPartial", res.get("payloadPartial")),
            ("StaticLoadRating", res.get("capacityKg")), ("Overloaded", res.get("overload")),
            ("Method", "APK no-double-count"), ("Derived", True)]


def rollups(doc, library):
    """The bench's roll-up (bim/rollup.py over rig_node): the rig, each rack and each device in it."""
    return R.rollup(rig_node(doc, library))


def rack_problems(doc, library):
    """[{code, rack, payload_kg, capacity_kg}] for each rack whose payload exceeds its static load rating
    (contracts/problems rack_overload)."""
    out = []
    for res in rollups(doc, library)["parts"]:
        if res.get("overload") is True:
            out.append({"code": "rack_overload", "rack": res["id"], "payload_kg": res["payloadKg"],
                        "capacity_kg": res["capacityKg"]})
    return out


def build(doc, library, registry=None, names=None, kits=False):
    """The bench (+ the registry's records, for the site model) as one IFC4X3_ADD2 STEP text; kits=True
    expands every occurrence's kit (bom.ifc, bim/bom.py)."""
    return _Model(doc, library, registry, names, kits).build()


def report(doc, library, registry=None, names=None):
    """(text, lost): the model and every value that found no IFC home (empty = lossless)."""
    m = _Model(doc, library, registry, names)
    text = m.build()
    return text, m.lost


# ==================================================================================== reading it back

class Ref:
    __slots__ = ("id",)

    def __init__(self, i):
        self.id = i


class Enum:
    __slots__ = ("value",)

    def __init__(self, v):
        self.value = v


class Typed:
    __slots__ = ("type", "value")

    def __init__(self, t, v):
        self.type, self.value = t, v


class Entity:
    __slots__ = ("id", "type", "args")

    def __init__(self, i, t, a):
        self.id, self.type, self.args = i, t, a


_TOK = re.compile(r"""\s*(?:(\#\d+)|('(?:[^']|'')*')|(\.[A-Za-z0-9_]+\.)|([-+]?\d+\.\d*(?:[eE][-+]?\d+)?|[-+]?\d+(?:[eE][-+]?\d+)?)"""
                  r"""|([A-Za-z][A-Za-z0-9_]*)|(\$)|(\*)|(\()|(\))|(,))""")
_ENTITY = re.compile(r"#(\d+)\s*=\s*([A-Za-z][A-Za-z0-9_]*)\s*\(")
_ESC = re.compile(r"\\X2\\((?:[0-9A-F]{4})+)\\X0\\|\\X4\\((?:[0-9A-F]{8})+)\\X0\\|\\\\")


def _string(raw):
    body = raw[1:-1].replace("''", "'")

    def sub(m):
        if m.group(1):
            return "".join(chr(int(m.group(1)[i:i + 4], 16)) for i in range(0, len(m.group(1)), 4))
        if m.group(2):
            return "".join(chr(int(m.group(2)[i:i + 8], 16)) for i in range(0, len(m.group(2)), 8))
        return "\\"
    return _ESC.sub(sub, body)


def parse_minimal(text):
    """{id: Entity} for the simple instances of a STEP DATA section (what build() writes). Standard library."""
    data = text[text.index("DATA;") + 5:]
    out = {}
    pos = 0
    while True:
        m = _ENTITY.search(data, pos)
        if not m:
            break
        args, pos = _list(data, m.end())
        out[int(m.group(1))] = Entity(int(m.group(1)), m.group(2).upper(), args)
    return out


def _list(text, pos):
    """Values up to the ')' that closes a '(' just consumed; returns (values, position after it)."""
    vals = []
    while True:
        m = _TOK.match(text, pos)
        if not m:
            raise ValueError("STEP: cannot read at %d" % pos)
        pos = m.end()
        ref, st, en, num, word, dollar, star, op, cl, comma = m.groups()
        if cl:
            return vals, pos
        if comma:
            continue
        if ref:
            vals.append(Ref(int(ref[1:])))
        elif st is not None:
            vals.append(_string(st))
        elif en:
            vals.append(Enum(en[1:-1]))
        elif num:
            vals.append(float(num) if ("." in num or "e" in num.lower()) else int(num))
        elif dollar:
            vals.append(None)
        elif star:
            vals.append("*")
        elif op:
            sub, pos = _list(text, pos)
            vals.append(sub)
        elif word:
            m2 = re.compile(r"\s*\(").match(text, pos)
            if not m2:
                raise ValueError("STEP: %s without arguments" % word)
            sub, pos = _list(text, m2.end())
            vals.append(Typed(word.upper(), sub[0] if sub else None))


def _parse(text):
    """{id: entity} — through the IFC importer's reader (bim/ifc_read.py) when this build has it."""
    try:
        from . import ifc_read
    except ImportError:
        return parse_minimal(text)
    return ifc_read.parse_step(text).by_id


def _plain(v):
    """A typed / real / enum value as plain Python (str, int, float, bool), lists element-wise."""
    k = type(v).__name__
    if k == "Typed":
        return _plain(v.value)
    if k == "Real":
        return v.value
    if k == "Enum":
        return {"T": True, "F": False}.get(v.value, v.value)
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


def _rid(v):
    return v.id if type(v).__name__ == "Ref" else None


def bench_from_ifc(text):
    """The apk.bim.bench/1 document a bench model projects (bench occurrences only; registry ones are skipped)."""
    E = _parse(text)
    ty = {i: e.type.upper() for i, e in E.items()}

    def arg(i, n):
        a = E[i].args
        return a[n] if n < len(a) else None

    def props_of(pdef):
        e = E[pdef]
        out = {}
        if ty[pdef] == "IFCPROPERTYSET":
            members = e.args[4]
        elif ty[pdef] == "IFCELEMENTQUANTITY":
            members = e.args[5]
        else:
            return out
        for r in members or []:
            p = E[_rid(r)]
            t = ty[p.id]
            if t == "IFCPROPERTYSINGLEVALUE":
                out[p.args[0]] = _plain(p.args[2])
            elif t in ("IFCPROPERTYLISTVALUE", "IFCPROPERTYENUMERATEDVALUE"):
                out[p.args[0]] = _plain(p.args[2] or [])
            elif t.startswith("IFCQUANTITY"):
                out[p.args[0]] = _plain(p.args[3])
        return out

    sets, owner, nested, group_of, rels, seats = {}, {}, {}, {}, [], {}
    for i in sorted(E):
        t = ty[i]
        if t == "IFCRELDEFINESBYPROPERTIES":
            pdef = _rid(arg(i, 5))
            name = E[pdef].args[2]
            p = props_of(pdef)
            for o in arg(i, 4) or []:
                sets.setdefault(_rid(o), {}).setdefault(name, {}).update(p)
        elif t == "IFCRELNESTS":
            o = _rid(arg(i, 4))
            kids = [_rid(x) for x in arg(i, 5) or []]
            nested.setdefault(o, []).extend(kids)
            for k in kids:
                owner[k] = o
        elif t == "IFCRELASSIGNSTOGROUP":
            g = _rid(arg(i, 6))
            if ty.get(g) == "IFCGROUP":
                for o in arg(i, 4) or []:
                    group_of[_rid(o)] = E[g].args[2]
        elif t == "IFCRELCONNECTSPORTS":
            rels.append(i)
        elif t == "IFCRELASSIGNSTOPRODUCT":
            for o in arg(i, 4) or []:
                if ty.get(_rid(o)) == "IFCANNOTATION":
                    seats.setdefault(_rid(arg(i, 6)), []).append(_rid(o))

    def seat_of(occ):
        """{x, y, w, h} of the occurrence's bench-sheet seat annotation, or None."""
        for a in seats.get(occ, []):
            S = sets.get(a, {}).get("APK_SheetSeat", {})
            if S.get("Sheet") != SHEET or S.get("Drawing"):
                continue
            at = E[_rid(E[_rid(E[a].args[5])].args[1])]
            xyz = _plain(E[_rid(at.args[0])].args[0])
            return drop_none({"x": xyz[0], "y": xyz[1], "w": S.get("Width"), "h": S.get("Height")})
        return None

    def drop_none(d):
        return {k: v for k, v in d.items() if v is not None}

    def drawing_seats_of(occ):
        """[{drawing, sheet, placement?, at?}] of the occurrence's drawing-sheet seats (ROAD-3690), or None."""
        out = []
        for a in seats.get(occ, []):
            S = sets.get(a, {}).get("APK_SheetSeat", {})
            if S.get("Drawing"):
                out.append(drop_none({"drawing": S["Drawing"], "sheet": S.get("Sheet"), "placement": S.get("Placement"),
                                      "at": S.get("AssignedAt")}))
        return out or None

    project = next(i for i in sorted(E) if ty[i] == "IFCPROJECT")
    meta = sets.get(project, {}).get("APK_Bench", {})
    doc = drop_none({"schema": meta.get("Schema"), "name": E[project].args[2], "seeded_from": meta.get("SeededFrom"),
                     "units": meta.get("Units")})
    instances, ref_of, pin_name, shelf = [], {}, {}, {}
    for i in sorted(E):
        bi = sets.get(i, {}).get("APK_BenchInstance")
        if bi is None:
            continue
        if bi.get("Kind") == SHELF_KIND:   # a spare on the shelf: counted, never an instance
            shelf[bi.get("Part")] = shelf.get(bi.get("Part"), 0) + 1
            continue
        e = E[i]
        ref = e.args[7]
        ref_of[i] = ref
        ident_set = sets[i].get("APK_Identity", {})
        ids = ident_set.get("AnnouncedIds") or []
        identity = drop_none({"serial": sets[i].get("Pset_ManufacturerOccurrence", {}).get("SerialNumber"),
                              "mac": ident_set.get("MacAddress"), "uuid": ids[0] if ids else None,
                              "usb": ident_set.get("UsbSerial"), "by_id": ident_set.get("UsbById"),
                              "read": ident_set.get("IdentityRead")})
        # the seat annotation; a twin written before simulation-bench-5 kept it as APK_BenchInstance Sheet*
        sheet = seat_of(i) or drop_none({"x": bi.get("SheetX"), "y": bi.get("SheetY"), "w": bi.get("SheetWidth"),
                                         "h": bi.get("SheetHeight")})
        inst = drop_none({"ref": ref, "name": e.args[2], "part": bi.get("Part"), "group": group_of.get(i),
                          "kind": bi.get("Kind"), "identity": identity or None, "make": bi.get("Make"),
                          "model": bi.get("Model"), "brand": bi.get("Brand"), "icon": bi.get("Icon"), "about": e.args[3],
                          "no_live": bi.get("NoLive"), "same_box_as": bi.get("SameBoxAs"), "declared": bi.get("Declared"),
                          "sheet": sheet or None, "seats": drawing_seats_of(i),
                          "ports": _json_back(sets[i].get("APK_Placement", {}).get("Ports")),
                          "port_connectors": _json_back(sets[i].get("APK_Placement", {}).get("PortConnectors"))})
        terms = []
        for p in nested.get(i, []):
            T = sets.get(p, {}).get("APK_Terminal", {})
            if not T.get("Pin"):
                continue
            pin_name[T["Pin"]] = E[p].args[2]
            tsheet = drop_none({"dx": T.get("SheetDx"), "dy": T.get("SheetDy")})
            terms.append(drop_none({
                "pin": T["Pin"], "id": T.get("TerminalId"), "side": T.get("Side"),
                "index": sets[p].get("Pset_DistributionPortCommon", {}).get("PortNumber"), "terminal": E[p].args[2],
                "domain": T.get("Domain"), "signal": E[p].args[3], "node": T.get("Node"), "status": T.get("Status"),
                "sheet": tsheet or None, "point": T.get("CapturePointPath"), "topic": T.get("CapturePoint"),
                "group": T.get("Group"), "connector": T.get("Connector"), "bay": T.get("PatchBay"),
                "card": T.get("Card"), "link": T.get("Link")}))
        pos = sets[i].get("APK_RackPosition")
        if pos is not None:
            face = pos.get("Face")
            inst["mount"] = drop_none({"in": pos.get("Rack"), "ru": pos.get("StartUnit"),
                                       "face": face.lower() if isinstance(face, str) else None})
        inst["terminals"] = terms
        instances.append(inst)
    doc["instances"] = instances

    def end(port):
        dev = owner.get(port)
        ref = ref_of.get(dev)
        T = sets.get(port, {}).get("APK_Terminal", {})
        fan = T.get("FansOutOf")
        if T.get("Pin"):
            return {"ref": ref, "pin": T["Pin"], "terminal": E[port].args[2]}
        if fan and fan.startswith("port:"):
            return {"ref": ref, "port": fan[5:]}
        if fan:
            return {"ref": ref, "pin": fan, "terminal": pin_name.get(fan)}
        return {"ref": ref, "port": E[port].args[2]}

    conns, seen = [], {}
    for i in rels:
        cid, why = E[i].args[2], E[i].args[3]
        pa, pb = _rid(E[i].args[4]), _rid(E[i].args[5])
        cab_a, cab_b = owner.get(pa), owner.get(pb)
        cable = next((c for c in (cab_a, cab_b) if ty.get(c) == "IFCCABLESEGMENT" and c not in ref_of), None)
        if cable is None:
            C = sets.get(pa, {}).get("APK_Connection", {})
            conns.append(drop_none({"id": cid, "kind": C.get("Kind"), "medium": C.get("Medium"), "domain": C.get("Domain"),
                                    "why": why, "a": end(pa), "b": end(pb)}))
            continue
        row = seen.get(cable)
        if row is None:
            C = sets.get(cable, {}).get("APK_Connection", {})
            Q = sets.get(cable, {}).get("Qto_CableSegmentBaseQuantities", {})
            cab = drop_none({"part": C.get("CablePart"), "tag": E[cable].args[7], "length_mm": Q.get("Length"),
                             "status": C.get("CableStatus"), "colour": C.get("CableColour")})
            row = seen[cable] = drop_none({"id": cid, "kind": C.get("Kind"), "medium": C.get("Medium"),
                                           "domain": C.get("Domain"), "why": why, "cable": cab or None})
            conns.append(row)
        if cab_b == cable:    # device a -> cable A
            row["a"] = end(pa)
        else:                 # cable B -> device b
            row["b"] = end(pb)
    doc["connections"] = conns
    systems = network.read(E, ty, sets, owner, ref_of)
    if systems:
        doc["systems"] = systems
    if shelf:
        doc["shelf"] = dict(sorted(shelf.items()))
    return doc
