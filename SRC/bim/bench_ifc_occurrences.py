# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BENCH MODEL, occurrences (bim/bench_ifc.py): each bench instance as an occurrence of its type, the
shelf's spares, a kit's members, and the site model's registry records (identity keys and aliases).
"""
from . import ifc
from . import part as P
from .bench_ifc_common import (
    IDENTITY_KEYS, PLACEHOLDER_SERIAL, SHELF_KIND, _json_or_none, _mac, is_ip, s, untyped_object_type,
)


class _Occurrences:
    """_Model's occurrences: instances, the shelf, kits, registry records (bim/bench_ifc.py)."""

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

    @staticmethod
    def aliases(rec):
        """A registry record's earlier identity keys, oldest first (instances.py `aliases`); never an address."""
        out = [str(a) for a in (rec or {}).get("aliases") or [] if a and not is_ip(a)]
        return out or None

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
