# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""A part as IFC4X3_ADD2 (ISO 16739-1:2024, ISO-10303-21), built on request — never committed.

Same shape OS/BIM/library's hand-built .ifc files had (their builder,
build_bim_parts.py, no longer exists — this replaces it): one element per
part, Pset_ManufacturerTypeInformation, APK_Part, one IfcDistributionPort
per port row (APK_Terminal) nested under the element. Custom sets are APK_*
(Pset_ is reserved for ISO). Checked by tests/test_ifc_oracle.py: 0 schema +
EXPRESS-rule statements, every Pset_ against the IFC4X3 templates, the IDS
tools/ifc/apk-av.ids. The part as an IFC type object is ROAD-3580. New: when the part
knows its width/height/depth, a bounding-box body (an extruded rectangle, mm),
so any BIM tool shows a box of the right size where the device goes.

GlobalIds are uuid5 of the part id + a role, so the same part always produces
the same file — diffable, and a re-export does not look like a new object.
"""
import uuid

_B64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
_NS = uuid.UUID("6f1d3a52-7c0b-4b8e-9a51-6b8f0a7d3e11")

# category -> (entity, predefined type). Every entity listed takes the same
# nine attributes (IfcFlowTerminal / IfcDistributionControlElement / proxy).
ENTITY = {
    "Audio": ("IFCAUDIOVISUALAPPLIANCE", "USERDEFINED"),
    "Microphones": ("IFCAUDIOVISUALAPPLIANCE", "MICROPHONE"),
    "Video": ("IFCAUDIOVISUALAPPLIANCE", "USERDEFINED"),
    "Network": ("IFCCOMMUNICATIONSAPPLIANCE", "NETWORKAPPLIANCE"),
    "Computing": ("IFCCOMMUNICATIONSAPPLIANCE", "COMPUTER"),
    "Control": ("IFCCOMMUNICATIONSAPPLIANCE", "USERDEFINED"),
    "Infrastructure": ("IFCCOMMUNICATIONSAPPLIANCE", "USERDEFINED"),
    "Test & Measurement": ("IFCFLOWINSTRUMENT", "USERDEFINED"),
    "Power": ("IFCELECTRICAPPLIANCE", "USERDEFINED"),
}
DEFAULT_ENTITY = ("IFCBUILDINGELEMENTPROXY", "USERDEFINED")

FLOW = {"input": ".SINK.", "output": ".SOURCE.", "connection": ".SOURCEANDSINK.", "supply": ".SINK."}
SYSTEM = {"power": ".ELECTRICAL.", "network": ".DATA.", "control": ".CONTROL.", "audio": ".AUDIOVISUAL.",
          "video": ".AUDIOVISUAL.", "rf": ".COMMUNICATION.", "clock": ".SIGNAL."}


def guid(*parts):
    n = uuid.uuid5(_NS, "/".join(parts)).int
    chars = []
    for _ in range(22):
        chars.append(_B64[n % 64])
        n //= 64
    return "".join(reversed(chars))


def s(text):
    """A STEP string literal: '' for a quote, \\X2\\ for anything past ASCII."""
    if text is None or text == "":
        return "$"
    out = []
    for ch in str(text):
        if ch == "'":
            out.append("''")
        elif ch == "\\":
            out.append("\\\\")
        elif 32 <= ord(ch) < 127:
            out.append(ch)
        elif ord(ch) <= 0xFFFF:
            out.append("\\X2\\%04X\\X0\\" % ord(ch))
    return "'" + "".join(out) + "'"


def f(x):
    x = float(x)
    return (repr(x) if not x.is_integer() else "%d." % x)


class _W:
    def __init__(self):
        self.lines = []

    def add(self, text):
        self.lines.append(text)
        return "#%d" % len(self.lines)

    def body(self):
        return "\n".join("#%d=%s;" % (i + 1, t) for i, t in enumerate(self.lines))


def label(name, value, measure="IFCLABEL"):
    return "IFCPROPERTYSINGLEVALUE(%s,$,%s(%s),$)" % (s(name), measure, s(value))


def build(part):
    pid = part["id"]
    w = _W()
    person = w.add("IFCPERSON($,'APK.audio',$,$,$,$,$,$)")
    org = w.add("IFCORGANIZATION($,'APK.audio','BIM library',$,$)")
    po = w.add("IFCPERSONANDORGANIZATION(%s,%s,$)" % (person, org))
    app = w.add("IFCAPPLICATION(%s,'1','APK.audio BIM library','DATABASE.server.BIM')" % org)
    # ChangeAction $: .ADDED. without LastModifiedDate breaks IfcOwnerHistory.CorrectChangeAction, and
    # a LastModifiedDate would make two builds differ. CreationDate 0 keeps the file deterministic.
    oh = w.add("IFCOWNERHISTORY(%s,%s,$,$,$,$,$,0)" % (po, app))
    unit = w.add("IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.)")
    units = w.add("IFCUNITASSIGNMENT((%s))" % unit)
    origin = w.add("IFCCARTESIANPOINT((0.,0.,0.))")
    axis = w.add("IFCAXIS2PLACEMENT3D(%s,$,$)" % origin)
    ctx = w.add("IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,%s,$)" % axis)
    project = w.add("IFCPROJECT('%s',%s,'APK.audio BIM library',%s,$,$,$,(%s),%s)" % (
        guid(pid, "project"), oh, s("One part per model"), ctx, units))
    place = w.add("IFCLOCALPLACEMENT($,%s)" % axis)
    site = w.add("IFCSITE('%s',%s,'Library',$,$,%s,$,$,.ELEMENT.,$,$,$,$,$)" % (guid(pid, "site"), oh, place))
    w.add("IFCRELAGGREGATES('%s',%s,$,$,%s,(%s))" % (guid(pid, "agg"), oh, project, site))

    phys = part.get("physical") or {}
    rep = "$"
    if phys.get("width_mm") and phys.get("height_mm") and phys.get("depth_mm"):
        wd, ht, dp = phys["width_mm"], phys["height_mm"], phys["depth_mm"]
        centre = w.add("IFCCARTESIANPOINT((%s,%s))" % (f(wd / 2), f(dp / 2)))
        a2 = w.add("IFCAXIS2PLACEMENT2D(%s,$)" % centre)
        prof = w.add("IFCRECTANGLEPROFILEDEF(.AREA.,'Envelope',%s,%s,%s)" % (a2, f(wd), f(dp)))
        up = w.add("IFCDIRECTION((0.,0.,1.))")
        solid = w.add("IFCEXTRUDEDAREASOLID(%s,%s,%s,%s)" % (prof, axis, up, f(ht)))
        shape = w.add("IFCSHAPEREPRESENTATION(%s,'Body','SweptSolid',(%s))" % (ctx, solid))
        rep = w.add("IFCPRODUCTDEFINITIONSHAPE($,$,(%s))" % shape)

    entity, ptype = ENTITY.get(part.get("category"), DEFAULT_ENTITY)
    # ObjectType names the USERDEFINED kind (EXPRESS rule CorrectPredefinedType), so it is never $
    object_type = part.get("class") or part.get("category") or "APK part"
    el = w.add("%s('%s',%s,%s,%s,%s,%s,%s,%s,.%s.)" % (
        entity, guid(pid, "element"), oh, s(part.get("name")), s((part.get("description") or "")[:500]),
        s(object_type), place, rep, s(part.get("model")), ptype))
    w.add("IFCRELCONTAINEDINSPATIALSTRUCTURE('%s',%s,$,$,(%s),%s)" % (guid(pid, "contained"), oh, el, site))

    def pset(name, props, on, role):
        ids = [w.add(label(*kv)) for kv in props if kv[1] not in (None, "")]
        if not ids:
            return
        ps = w.add("IFCPROPERTYSET('%s',%s,%s,$,(%s))" % (guid(pid, role, "pset"), oh, s(name), ",".join(ids)))
        w.add("IFCRELDEFINESBYPROPERTIES('%s',%s,$,$,(%s),%s)" % (guid(pid, role, "rel"), oh, on, ps))

    pset("Pset_ManufacturerTypeInformation", [
        ("Manufacturer", part.get("manufacturer")), ("ModelReference", part.get("model")),
        ("ModelLabel", part.get("name")), ("ArticleNumber", part.get("part_number"), "IFCIDENTIFIER"),
    ], el, "mti")
    power = part.get("power") or {}
    pset("APK_Part", [
        ("ApkId", pid), ("ApkCategory", part.get("category")), ("ApkClass", part.get("class")),
        ("Stage", part.get("stage")), ("RackUnits", phys.get("rack_units")),
        ("WidthMm", phys.get("width_mm")), ("HeightMm", phys.get("height_mm")), ("DepthMm", phys.get("depth_mm")),
        ("WeightKg", phys.get("weight_kg")), ("PowerW", power.get("watts")), ("ThermalBtuHr", power.get("btu_hr")),
        ("DeclaredFrom", part.get("note")),
    ], el, "apk")

    ports = []
    for i, port in enumerate(part.get("ports") or []):
        side = port.get("side", "input")
        dom = port.get("domain", "signal")
        name = port.get("group") or port.get("terminal") or "PORT %d" % (i + 1)
        pr = w.add("IFCDISTRIBUTIONPORT('%s',%s,%s,%s,%s,$,$,%s,.CABLE.,%s)" % (
            guid(pid, "port", str(i)), oh, s(name), s(port.get("signal")), s(dom),
            FLOW.get(side, ".NOTDEFINED."), SYSTEM.get(dom, ".SIGNAL.")))
        pset("APK_Terminal", [
            ("Connector", port.get("connector")), ("ApkDomain", dom), ("ApkSide", side),
            ("Count", port.get("count", 1)), ("Face", port.get("face")),
        ], pr, "port%d" % i)
        ports.append(pr)
    if ports:
        w.add("IFCRELNESTS('%s',%s,'Terminals',$,%s,(%s))" % (guid(pid, "nests"), oh, el, ",".join(ports)))

    fname = pid.replace("/", "--") + ".ifc"
    stamp = (part.get("updated_at") or "1970-01-01T00:00:00")[:19]  # unknown, but deterministic
    return "\n".join([
        "ISO-10303-21;", "HEADER;",
        "FILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');",
        "FILE_NAME(%s,%s,('APK.audio'),('APK.audio'),'DATABASE.server.BIM','APK.audio BIM library','');" % (s(fname), s(stamp)),
        "FILE_SCHEMA(('IFC4X3_ADD2'));", "ENDSEC;", "DATA;", w.body(), "ENDSEC;", "END-ISO-10303-21;", "",
    ])
