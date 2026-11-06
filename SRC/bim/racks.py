# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""A MOUNT IN A RACK, CHECKED ON THE SERVER, and the bench's roll-ups served (IFC-CORE-DELTAS racks-2 / power-3,
ROAD-3582).

    PUT /api/bim/bench/mounts/<ref>    {in: <rack ref>, ru: <lowest U>, face: front|rear}  mount the instance
                                       {in: null} (or {})                                   take it out
    GET /api/bim/rollup[?rig=bench]    the rig's load / heat / weight by the one roll-up, per rack and device

The rule is the Elevation Builder's nextFreeRu() (js/rackBlock.js), moved server-side: a mount names a rack on
the bench (an instance whose part's type rule has a frame, bench_ifc.racks_of), its ru is a whole number >= 1,
the device's rack units (its part's physical.rack_units, else 1) fit under the rack's capacity (APK_Rack.RackUnits,
else the rack part's rack_units), and no other instance mounted on the same face of the same rack holds any of
those units. A refused mount writes nothing (MountRefused, 422). A payload over the rack's static load rating is
NOT refused: the mount lands and the answer carries the rack_overload warning (bench_ifc.rack_problems), because
the rating may be the part's error and the rack may be about to be emptied.

The roll-ups are bench_ifc.rollups (bim/rollup.py over rig_node, the twin of contracts src/ifc/rollup.ts):
computed on read, never stored. Standard library only.
"""
import json

from . import bench_ifc

FACES = ("front", "rear")
RIGS = ("bench",)


class MountRefused(ValueError):
    """A mount the rule refuses (422): problems [{code, ...}] says why, each with a sentence."""

    def __init__(self, problems):
        self.problems = problems
        super().__init__("; ".join(p["why"] for p in problems))


def _int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return None


def height_u(part):
    """How many U a device occupies: its part's rack units, else 1."""
    ru = _int(((part or {}).get("physical") or {}).get("rack_units"))
    return ru if ru and ru > 0 else 1


def capacity_u(rack_part):
    """How many U a rack holds: APK_Rack.RackUnits, else its part's rack_units; None when it says neither."""
    cap = bench_ifc.rack_facts(rack_part)["capacity_u"]
    cap = _int(cap) if cap is not None else _int(((rack_part or {}).get("physical") or {}).get("rack_units"))
    return cap if cap and cap > 0 else None


def _part(library, inst):
    pid = (inst or {}).get("part")
    return library.get(pid) if pid and library else None


def occupied(doc, library, rack, face, skip=None):
    """{u: ref} of every unit on `face` of `rack` an instance (other than `skip`) is mounted over."""
    out = {}
    for inst in doc.get("instances") or []:
        m = inst.get("mount")
        if inst.get("ref") == skip or not isinstance(m, dict) or m.get("in") != rack:
            continue
        if str(m.get("face") or "front").lower() != face:
            continue
        ru = _int(m.get("ru"))
        if ru is None:
            continue
        for u in range(ru, ru + height_u(_part(library, inst))):
            out.setdefault(u, inst.get("ref"))
    return out


def mount_problems(doc, library, ref, mount):
    """[{code, why, ...}] that refuse mounting instance `ref` as `mount` ({in, ru, face}); [] = it fits."""
    insts = {i.get("ref"): i for i in doc.get("instances") or []}
    if ref not in insts:
        return [{"code": "http_not_found", "why": "no instance %r on the bench" % (ref,)}]
    if not isinstance(mount, dict):
        return [{"code": "bad_input", "why": "a mount is {in: <rack ref>, ru: <lowest U>, face: front|rear}"}]
    extra = sorted(set(mount) - set(bench_ifc.MOUNT_KEYS))
    out = []
    if extra:
        out.append({"code": "bad_input", "why": "a mount holds only in, ru and face, not %s" % ", ".join(extra)})
    racks = bench_ifc.racks_of(doc, library)
    where = mount.get("in")
    if where == ref:
        return out + [{"code": "bad_input", "why": "%s cannot be mounted in itself" % ref}]
    if where not in racks:
        return out + [{"code": "bad_input", "why": "%r is no rack on the bench (a rack is an instance whose part is "
                                                   "a rack frame)" % (where,)}]
    face = str(mount.get("face") or "front").lower()
    if face not in FACES:
        out.append({"code": "bad_input", "why": "a rail face is 'front' or 'rear', not %r" % (mount.get("face"),)})
    ru = _int(mount.get("ru"))
    if ru is None or ru < 1:
        return out + [{"code": "bad_input", "why": "ru is the lowest unit the device occupies, a whole number >= 1, "
                                                   "not %r" % (mount.get("ru"),)}]
    h = height_u(_part(library, insts[ref]))
    cap = capacity_u(racks[where])
    top = ru + h - 1
    if cap is not None and top > cap:
        out.append({"code": "bad_input", "rack": where, "ru": ru, "units": h, "capacity_u": cap,
                    "why": "%s is %d U: at U%d it reaches U%d, over the top of %s (%d U)" % (ref, h, ru, top, where, cap)})
    if face in FACES:
        taken = occupied(doc, library, where, face, skip=ref)
        clash = sorted({taken[u] for u in range(ru, ru + h) if u in taken})
        if clash:
            units = [u for u in range(ru, ru + h) if u in taken]
            span = "U%d" % units[0] if len(units) == 1 else "U%d-U%d" % (units[0], units[-1])
            out.append({"code": "bad_input", "rack": where, "face": face, "with": clash, "units": units,
                        "why": "%s on the %s of %s is already held by %s" % (span, face, where, ", ".join(clash))})
    return out


def put_mount(bench, ref, body):
    """Mount (or, with {in: null} / {}, unmount) instance `ref`, both files written or neither.
    -> {ref, mount, warnings: [rack_overload ...]}; MountRefused (422) / KeyError (404) when it does not fit."""
    body = body or {}
    with bench.lock:
        doc = bench.doc
        inst = next((i for i in doc.get("instances") or [] if i.get("ref") == ref), None)
        if inst is None:
            raise KeyError("no instance %r on the bench" % (ref,))
        old = inst.get("mount", KeyError)
        if body.get("in") in (None, ""):
            inst.pop("mount", None)
            mount = None
        else:
            mount = {"in": body.get("in"), "ru": body.get("ru"), "face": str(body.get("face") or "front").lower()}
            mount.update({k: v for k, v in body.items() if k not in bench_ifc.MOUNT_KEYS})   # refused below
            problems = mount_problems(doc, bench.library, ref, mount)
            if problems:
                raise MountRefused(problems)
            inst["mount"] = mount
        try:
            bench._save()
        except Exception:
            if old is KeyError:
                inst.pop("mount", None)
            else:
                inst["mount"] = old
            raise
        warnings = bench_ifc.rack_problems(_stored(doc), bench.library)
    return {"ref": ref, "mount": mount, "warnings": warnings}


def _stored(doc):
    return json.loads(json.dumps({k: v for k, v in doc.items() if k != "source"}))


def rollup_body(bench, rig="bench"):
    """GET /api/bim/rollup: {rig, rollup (the tree: rig -> racks -> devices), racks {ref: summary}, problems}."""
    if rig not in RIGS:
        raise KeyError("no rig %r: a roll-up is asked of %s" % (rig, ", ".join(RIGS)))
    with bench.lock:
        doc = _stored(bench.doc)
    tree = bench_ifc.rollups(doc, bench.library)
    racks = bench_ifc.racks_of(doc, bench.library)
    summary = {}
    for res in tree["parts"]:
        if res["id"] in racks:
            summary[res["id"]] = {k: res.get(k) for k in ("watts", "heatW", "heatAssumed", "weightKg", "va", "payloadKg",
                                                          "payloadPartial", "capacityKg", "overload", "partial", "unknown")}
            summary[res["id"]]["capacity_u"] = capacity_u(racks[res["id"]])
    return {"rig": rig, "method": "APK no-double-count", "derived": True, "rollup": tree, "racks": summary,
            "problems": bench_ifc.rack_problems(doc, bench.library)}
