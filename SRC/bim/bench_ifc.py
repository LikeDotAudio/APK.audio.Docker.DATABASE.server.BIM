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
from . import ifc, network

# The model's parts live in their own modules (ROAD-3771); every name stays importable from bim.bench_ifc.
from .bench_ifc_common import (  # noqa: F401
    CABLE_KEYS, CONFIG, CONNECTION_KEYS, DOC_KEYS, ELEMENT_ATTRS, IDENTITY_KEYS, INSTANCE_KEYS, IPV4, IPV6,
    MAC, MOUNT_KEYS, OCCURRENCE_ATTRS, PLACEHOLDER_SERIAL, PROXY, SCHEMA, SEAT_KEYS, SHEET, SHELF_KIND,
    SPINE, STANDARD, TERMINAL_KEYS, _end_key, _json_back, _json_or_none, _mac, _number, _rows, is_cabled,
    is_ip, s, spine_names, typed, unmapped, untyped_object_type,
)
from .bench_ifc_psets import _PropertySets  # noqa: F401
from .bench_ifc_ports import _Ports  # noqa: F401
from .bench_ifc_occurrences import _Occurrences  # noqa: F401
from .bench_ifc_spatial import _Spatial  # noqa: F401
from .bench_ifc_racks import (  # noqa: F401
    _psets, part_figures, rack_facts, rack_problems, racks_of, rig_node, rollup_props, rollups,
)
from .bench_ifc_step import (  # noqa: F401
    Entity, Enum, Ref, Typed, _ENTITY, _ESC, _TOK, _list, _string, parse_minimal,
)


class _Model(_PropertySets, _Ports, _Occurrences, _Spatial):
    """One bench model being written. Its parts are mixins by what they write: property sets and types
    (bench_ifc_psets), ports and connections (bench_ifc_ports), occurrences (bench_ifc_occurrences), the
    spatial tree (bench_ifc_spatial); the spine, the elements and the STEP text are here."""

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

    def text(self):
        return "\n".join([
            "ISO-10303-21;", "HEADER;",
            "FILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');",
            "FILE_NAME(%s,'1970-01-01T00:00:00',('APK.audio'),('APK.audio'),'DATABASE.server.BIM','APK.audio BIM bench','');" % (
                s(self.name + ".ifc")),
            "FILE_SCHEMA(('IFC4X3_ADD2'));", "ENDSEC;", "DATA;", self.W.w.body(), "ENDSEC;", "END-ISO-10303-21;", "",
        ])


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
