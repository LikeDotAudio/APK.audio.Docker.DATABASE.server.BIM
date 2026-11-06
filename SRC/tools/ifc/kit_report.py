# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
# Dev tool: needs IfcOpenShell (pip install ifcopenshell). Never imported by the stdlib-only server.
"""Assembly report: weight and hardware counts, without double counting."""
import sys, collections, ifcopenshell
import ifcopenshell.util.element as E

WEIGHT_QTOS = ("GrossWeight", "NetWeight")          # ISO 16739 Qto names
WEIGHT_PROPS = ("UnitWeight",)                       # our private APK_ set only

def own_weight(el):
    """The weight an element (or its type) DECLARES, Qto first. None = unknown, not 0."""
    for qname, q in E.get_psets(el, qtos_only=True).items():
        for k in WEIGHT_QTOS:
            if isinstance(q.get(k), (int, float)): return float(q[k]), f"{qname}.{k}"
    for pname, p in E.get_psets(el, psets_only=True).items():
        if pname.startswith("APK_"):
            for k in WEIGHT_PROPS:
                if isinstance(p.get(k), (int, float)): return float(p[k]), f"{pname}.{k}"
    return None, None

def walk(el, depth=0, tally=None, unknown=None):
    """Weight of el: its declared total if it has one, else the sum of its DIRECT parts."""
    tally = tally if tally is not None else collections.Counter()
    unknown = unknown if unknown is not None else []
    parts = E.get_parts(el) or []
    w, src = own_weight(el)
    if el.is_a("IfcMechanicalFastener") or el.is_a("IfcDiscreteAccessory"):
        t = E.get_type(el)
        pt = el.PredefinedType if el.PredefinedType not in (None, "NOTDEFINED") else (t.PredefinedType if t else None)
        tally[(el.is_a(), pt, (t.Name if t else el.Name))] += 1
    child = [walk(p, depth + 1, tally, unknown)[0] for p in parts]
    if w is None:
        if parts and all(c is not None for c in child): w, src = sum(child), "sum of parts"
        elif parts: w, src = sum(c for c in child if c is not None), "PARTIAL: known parts only"
        else: unknown.append(el)
    return w, src, tally, unknown

def report(path):
    m = ifcopenshell.open(path)
    tops = [a for a in m.by_type("IfcElementAssembly") if not (E.get_aggregate(a) and E.get_aggregate(a).is_a("IfcElementAssembly"))]
    for a in tops:
        w, src, tally, unknown = walk(a)
        print(f"{a.Name} [{a.PredefinedType}]  weight: {('%.2f kg (%s)' % (w, src)) if w is not None else 'UNKNOWN'}")
        for (cls, pt, name), n in sorted(tally.items(), key=str): print(f"   {n:>3} × {cls}.{pt}  {name}")
        miss = collections.Counter((u.is_a(), (E.get_type(u).Name if E.get_type(u) else u.Name)) for u in unknown)
        for (cls, name), n in sorted(miss.items(), key=str): print(f"   ? no weight declared: {n} × {cls} {name}")

if __name__ == "__main__":
    report(sys.argv[1])
