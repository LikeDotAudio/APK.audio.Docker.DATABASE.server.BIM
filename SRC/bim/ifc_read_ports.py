# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""IFC IN, ports (bim/ifc_read.py, layer 2): the nested IfcDistributionPorts ifc.py expanded fold back
into the part's port rows — one APK_Terminal set per row, count = terminals, labels from the names that
are not '<group> <n>', connector = the closed vocabulary's id for (ConnectionSubtype,
ElectricalConnectionType, ConnectionGender).
"""
import re

from . import part as P
from . import port_signal
from .data import ifc_vocab as V
from .ifc_step import Enum, _arg, ports
from .ifc_read_file import _json_value, _template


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
