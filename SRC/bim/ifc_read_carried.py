# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""What ifc.py carries (bim/ifc_read.py): `carried(part)` is a normalised part as an IFC written by ifc.py
carries it — the round trip's expectation — and `gaps(part)` names the CARRIED_GAPS rules that change it.
"""
import json

from . import ifc as W
from . import ifc_block
from . import part as P
from . import port_signal
from .data import ifc_vocab as V
from .ifc_read_file import NATIVE_ONLY, _minimal_block_type, _plain
from .ifc_read_ports import _fallback_name, connector_from_words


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
