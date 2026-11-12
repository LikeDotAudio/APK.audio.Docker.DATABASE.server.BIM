# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BENCH'S RACKS AND ROLL-UPS (bim/bench_ifc.py): which instances are racks and their facts, the rig
node bim/rollup.py rolls up, its properties, and rack_problems (rack_overload).
"""
from . import ifc, ifc_block
from . import rollup as R
from .bench_ifc_common import _number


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
