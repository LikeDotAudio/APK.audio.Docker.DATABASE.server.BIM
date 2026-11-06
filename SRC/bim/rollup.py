# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""ONE ROLL-UP OF LOAD (W), HEAT (W) AND WEIGHT (kg) over a rig or a rack (IFC-CORE-DELTAS power-3, ROAD-3582).

The TypeScript twin is contracts/src/ifc/rollup.ts (vendored into the editors as apk-ifc.js); both are held to
contracts/vectors/ifc/rollup.json (tests/test_rollup.py) — add cases THERE. The rules are tools/ifc/kit_report.py's:

  - A DECLARED total wins. A node that states a figure (its own, else its part type's) is that figure; its parts
    are not added again. Only a node that states nothing is the sum of its DIRECT parts.
  - Unknown stays unknown, never 0. A sum over parts some of which are unknown is the known sum, marked partial,
    with the unknown count; a sum over parts all unknown is None. A node with no parts and no figure is None.
    Partial carries up: a sum over a part that is itself partial is partial.
  - Heat: declared (own, else type); else, when the node's power is its own or its type's, that power, marked
    assumed (all of it ends up as heat); else the sum of its parts' heat (assumed when any part's is).
  - Apparent power is W / PowerFactor; no power factor stated is PF 1, assumed.
  - passThrough (a PDU, a strip: what is plugged into it is counted on its own) and role 'frame' (a rack's
    empty frame): an undeclared draw is 0, not unknown. Its weight is still its own.
  - capacityKg (a rack's APK_Rack.StaticLoadRating): payload = the weight of its parts other than role 'frame';
    overload True when the known payload already exceeds it, False when the whole payload is known and does
    not, None when unknown weight could still tip it.

A node is {id, role, watts, heatW, weightKg, powerFactor, type: {same figures}, passThrough, capacityKg, parts}
(the camelCase keys the vectors use). Sums are rounded to 0.001 as JavaScript's Math.round does. Nothing is
stored: roll-ups are computed on read and written to IFC only as derived values. Standard library only.
"""
import math

DECLARED = "declared"
FROM_PART = "part"
SUM = "sum of parts"
PARTIAL = "partial: known parts only"
UNKNOWN = "unknown"
PASS_THROUGH = "pass-through"
ASSUMED_HEAT = "assumed: all power becomes heat"


def num(v):
    """A finite number, else None (a bool is not a number)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return v


def r3(x):
    """Math.round(x * 1000) / 1000, bit for bit."""
    return math.floor(x * 1000 + 0.5) / 1000


def total(values):
    """A sum over values (None = unknown): {value, known, unknown, partial}; empty is 0, all-unknown is None."""
    s, known, unknown = 0, 0, 0
    for v in values:
        if v is None:
            unknown += 1
        else:
            s += v
            known += 1
    return {"value": None if known == 0 and unknown > 0 else r3(s), "known": known, "unknown": unknown,
            "partial": unknown > 0 and known > 0}


def _from(t):
    return UNKNOWN if t["value"] is None else (PARTIAL if t["partial"] else SUM)


def _sum_over(parts, key):
    """The sum of one figure over the parts, partial when a part is unknown or is itself partial."""
    t = total([p[key] for p in parts])
    t["partial"] = t["partial"] or (t["value"] is not None and any(p[key] is not None and p["partial"][key] for p in parts))
    return t


def rollup(node):
    """The roll-up of one node (a device, a kit, a rack, a rig) and, recursively, of its parts."""
    node = node or {}
    kids = node.get("parts") or []
    parts = [rollup(k) for k in kids]
    typ = node.get("type") or {}
    unknown = {"watts": 0, "heatW": 0, "weightKg": 0}
    partial = {"watts": False, "heatW": False, "weightKg": False}

    def pick(key, sum_parts):
        own = num(node.get(key))
        if own is not None:
            return own, DECLARED
        typed = num(typ.get(key))
        if typed is not None:
            return typed, FROM_PART
        if sum_parts and parts:
            t = _sum_over(parts, key)
            unknown[key], partial[key] = t["unknown"], t["partial"]
            return t["value"], _from(t)
        return None, UNKNOWN

    watts, watts_from = pick("watts", True)
    weight, weight_from = pick("weightKg", True)
    heat, heat_from = pick("heatW", False)
    heat_assumed = False
    if heat is None and watts is not None and watts_from in (DECLARED, FROM_PART):
        heat, heat_from, heat_assumed = watts, ASSUMED_HEAT, True
    elif heat is None and parts:
        t = _sum_over(parts, "heatW")
        unknown["heatW"], partial["heatW"] = t["unknown"], t["partial"]
        heat, heat_from = t["value"], _from(t)
        heat_assumed = any(p["heatAssumed"] for p in parts)
    if (node.get("passThrough") or node.get("role") == "frame") and watts is None:
        watts, watts_from = 0, PASS_THROUGH
        unknown["watts"], partial["watts"] = 0, False
        if heat is None:
            heat, heat_from = 0, PASS_THROUGH
            unknown["heatW"], partial["heatW"] = 0, False
    pf = num(node.get("powerFactor"))
    if pf is None:
        pf = num(typ.get("powerFactor"))
    pf_assumed = not (pf is not None and pf > 0)
    pf = 1 if pf_assumed else pf
    out = {
        "id": node.get("id"), "watts": watts, "wattsFrom": watts_from, "heatW": heat, "heatFrom": heat_from,
        "heatAssumed": heat_assumed, "weightKg": weight, "weightFrom": weight_from, "powerFactor": pf,
        "pfAssumed": pf_assumed, "va": None if watts is None else r3(watts / pf),
        "unknown": unknown, "partial": partial, "parts": parts,
    }
    cap = num(node.get("capacityKg"))
    if cap is not None:
        pay = _sum_over([p for k, p in zip(kids, parts) if (k or {}).get("role") != "frame"], "weightKg")
        out["payloadKg"], out["payloadPartial"], out["capacityKg"] = pay["value"], pay["partial"], cap
        if pay["value"] is not None and pay["value"] > cap:
            out["overload"] = True
        else:
            out["overload"] = None if pay["value"] is None or pay["partial"] else False
    return out
