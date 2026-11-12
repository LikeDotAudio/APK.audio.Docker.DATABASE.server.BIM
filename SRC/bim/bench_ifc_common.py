# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BENCH AS ONE IFC4X3 MODEL, its words (bim/bench_ifc.py): the schema id, the spine names, the
standard sets, where each bench field lives (the *_KEYS tables unmapped() checks), and the small helpers
every part of the model writes with — s() (a STEP string), typed(), is_ip(), _end_key(), is_cabled().
"""
import configparser
import json
import os
import re
from pathlib import Path

from . import ifc, network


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
