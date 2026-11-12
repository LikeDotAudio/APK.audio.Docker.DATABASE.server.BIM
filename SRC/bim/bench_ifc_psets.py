# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BENCH MODEL, property sets and types (bim/bench_ifc.py): how _Model writes a property set on its
objects (pset / sets) and the one TYPE per part used (type_of, ifc.write_type).
"""
from . import ifc
from .data import ifc_vocab as V
from .bench_ifc_common import PROXY, _number, _rows, s, typed


class _PropertySets:
    """_Model's property sets and types (bim/bench_ifc.py)."""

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
