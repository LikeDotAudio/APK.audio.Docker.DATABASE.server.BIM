# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE PART — what a device IS, as a matter of the metal. One shape for all of them.

Every tool that used to keep its own device list (PanelBuddy's vendors, the
Device editor's five, BlockBuddy's catalogue, OS/BIM/parts.json, the mic
brands, the Symbols seeds) now reads parts of this one shape from one place.

A part is a plain JSON document, `apk.bim.part/1`, stored one file per model at
`library/<maker>/<model>.bim.json`. Its id is `<maker>/<model>`, both slugs, so
the path IS the id and no index can disagree with the disk.

    {
      "schema": "apk.bim.part/1",
      "id": "q-sys/core-110f-dsp",
      "manufacturer": "Q-SYS", "maker": "q-sys",
      "model": "Core 110f DSP", "part_number": "CORE-110F",
      "name": "Q-SYS Core 110f DSP", "description": "...",
      "category": "Audio", "class": "DSP", "symbol": "🎛️",
      "stage": "declared" | "seeded" | "stub",
      "seeded": {"from": "...", "fields": [...]},   # what an unverified seed corpus filled
      "physical": {"rack_units", "width_mm", "height_mm", "depth_mm", "weight_kg", "mount",
                   "diameter_mm", "length_mm"},   # a fastener's nominal size (IfcMechanicalFastenerType)
      "power": {"watts", "btu_hr", "voltage_v", "current_a"},
      "ifc": {"entity", "predefined_type", "element_type", "psets": {...}, "qto": {"GrossWeight"}},
                                                    # the ISO-named facts (bim/ifc_block.py), kept equal to
                                                    # power / physical.weight_kg by normalise()
      "ports": [{"group", "side", "terminal", "domain", "connector", "signal", "count", "labels", "face",
                 "block", "card", "pinout", "protocols", "source_impedance_ohm", "input_impedance_ohm",
                 "nominal_level", "maximum_level"}],   # block: the panel section a port sits in; card: the
                                                       # option card carrying it; a level is {"value", "unit": dBu|dBV|dBm}
      "slots": [...],
      "assembly": [{"part": "<maker>/<model>", "qty": 4, "role": "mount|fastener|accessory|supply",
                    "place": "factory|site"}],   # the kit a unit of this part comes with / needs (bom-fm-1):
                                                 # counted per occurrence by bim/bom.py; place absent = unknown
      "media": {"images": [{"view", "url"}], "manuals": [{"type", "url"}], "product_page"},
      "ext": {"patch_panel": {...}, "microphone": {...}, "ifc": {...}},
      "aka": [...], "sources": [...], "note": "...",
      "panel": {"template", "frames": {file: frames}, "descriptor", "origin", "hash"},
      "protocols": {"scpi": {"set", "do", "rig", "nab", "hash"}, "verbs": [...], "bus": {"reads", "writes"},
                    "speaks": [{"kind": "protocol", "part": "protocol/<type>"}]},   # a protocol part holds the shared panel
      "roles": ["inputs" | "metering" | "monitoring" | "source"]
    }

THE BIM IS THE TOP LEVEL (owner 2026-11-05, ROAD-3565): a part also holds the touch panel
the device presents (its family template's frames, verbatim), the protocols it speaks
(the model's KOMAND set, a plugin's verbs, its bus topics) and its roles. contracts
src/bim-part.ts is the schema; `problems()` below is the server's own check of it.

A PART IS PRICE-FREE (owner 2026-11-06, ROAD-3598 answer 4): cost is project data. A unit price, a
quote, a currency live in the BOM block (EDITORS.BOM apk.bom/2 `prices`, written out as the IfcCostSchedule
of its .ifc twin), never in the library. `problems()` refuses a part with a price key anywhere in it
(PRICE_KEY) or an IfcMonetaryMeasure in its IFC block; the importers already drop them
(importers/import_all.py FORBIDDEN_KEY / scrub).

Every dimension is millimetres (the CAD rule), weight kilograms, power watts.
A field nobody knows is ABSENT, never null and never 0 — "unknown" and "zero"
are different answers and the store must not blur them.
"""
import hashlib
import json
import re
import unicodedata

from . import connectors
from . import ifc
from . import ifc_block
from .data import ifc_vocab as V

SCHEMA = "apk.bim.part/1"

LEVEL_UNITS = ("dBu", "dBV", "dBm")  # contracts/ifc/units.json: levels, never converted
SIDES = ("input", "output", "connection", "supply")
DOMAINS = ("audio", "video", "midi", "signal", "network", "control", "clock", "power", "rf", "usb", "mechanical")
STAGES = ("declared", "seeded", "stub")

# The store's departments — what the catalogue's left rail lists. A source's
# own category words map onto these in the importers; `class` keeps the finer word.
CATEGORIES = (
    "Audio", "Microphones", "Video", "Network", "Control", "Power",
    "Infrastructure", "Test & Measurement", "Computing", "Accessories", "Concepts", "Other",
)

RU_MM = 44.45
RACK_WIDTH_MM = 482.6

TOP_KEYS = (
    "schema", "id", "manufacturer", "maker", "model", "part_number", "name",
    "description", "category", "class", "symbol", "stage", "physical", "power", "ifc",
    "ports", "slots", "assembly", "media", "ext", "roles", "protocols", "panel",
    "aka", "model_aka", "sources", "seeded", "note", "updated_at",
)


_FOLD = str.maketrans({"ø": "o", "Ø": "O", "æ": "ae", "Æ": "AE", "ß": "ss", "ł": "l", "Ł": "L",
                       "đ": "d", "Đ": "D", "œ": "oe", "Œ": "OE", "þ": "th", "Þ": "TH"})


def slug(text):
    """A portable, case-free path segment: a-z, 0-9 and single dashes."""
    text = str(text or "").translate(_FOLD)  # letters NFKD does not decompose
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = text.replace("&", " and ").replace("+", " plus ")
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return re.sub(r"-{2,}", "-", text)[:80].strip("-") or "unnamed"


def part_id(maker_slug, model):
    return f"{maker_slug}/{slug(model)}"


def _num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if value == value else None  # NaN is unknown
    if isinstance(value, str):
        match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", ""))
        return float(match.group()) if match else None
    return None


def num(value, positive=True):
    n = _num(value)
    if n is None or (positive and n <= 0):
        return None
    return int(n) if float(n).is_integer() else round(float(n), 3)


def prune(obj):
    """Drop unknowns: None, "", [] and {} vanish, recursively."""
    if isinstance(obj, dict):
        out = {k: prune(v) for k, v in obj.items()}
        return {k: v for k, v in out.items() if v not in (None, "", [], {})}
    if isinstance(obj, list):
        out = [prune(v) for v in obj]
        return [v for v in out if v not in (None, "", [], {})]
    return obj


# What a device SHOWED on the bench is not a declaration: a part known only from
# there stays a stub however many terminals it showed (import_bench.py).
SEEN_ONLY = {"bench", "discovered"}


ROLES = ("inputs", "metering", "monitoring", "source")

# THE KIT (ROAD-3582 bom-fm-1): what each unit of a part comes with or needs, counted per occurrence.
# In IFC it is the type's "Type Element Aggregation" (IFC4X3 concept template: IfcElementType
# IsDecomposedBy IfcRelAggregates -> IfcElement): bim/ifc.py write_kit.
ASSEMBLY_ROLES = ("mount", "fastener", "accessory", "supply")
ASSEMBLY_PLACES = ("factory", "site")   # IfcAssemblyPlaceEnum FACTORY / SITE
ASSEMBLY_KEYS = ("part", "qty", "role", "place")
PART_ID = re.compile(r"^[a-z0-9-]+/[a-z0-9-]+$")
# House rule: every screw is square-drive (Robertson). Any other drive word on a screw is refused.
SCREW_DRIVE = re.compile(r"robertson|square", re.I)
NOT_SQUARE = re.compile(r"phillips|pozi|slot|flat[- ]?blade|torx|hex|allen|tri[- ]?wing|spanner", re.I)
# A key naming money never belongs in a part (the module header: cost is the BOM block's).
PRICE_KEY = re.compile(r"msrp|price|pricing|cost|currency", re.I)
MONETARY = "IfcMonetaryMeasure"


def normalise_assembly(lines):
    """The kit in its canonical form: each line's keys in order, and a line naming the same
    (part, role, place) as an earlier one folded into it (the quantities add)."""
    out, at = [], {}
    for line in lines if isinstance(lines, list) else []:
        if not isinstance(line, dict):
            out.append(line)
            continue
        line = {k: line[k] for k in ASSEMBLY_KEYS if line.get(k) not in (None, "")} | \
            {k: v for k, v in line.items() if k not in ASSEMBLY_KEYS}
        key = (line.get("part"), line.get("role"), line.get("place"))
        q = line.get("qty")
        if key in at and isinstance(q, int) and not isinstance(q, bool) and isinstance(out[at[key]].get("qty"), int):
            out[at[key]] = dict(out[at[key]], qty=out[at[key]]["qty"] + q)
            continue
        at[key] = len(out)
        out.append(line)
    return out


def assembly_problems(part):
    out = []
    lines = part.get("assembly")
    if lines is None:
        return out
    if not isinstance(lines, list):
        return ["assembly is a list of {part, qty, role, place}"]
    for i, line in enumerate(lines):
        if not isinstance(line, dict):
            out.append(f"assembly[{i}] is {{part, qty, role, place}}")
            continue
        extra = sorted(set(line) - set(ASSEMBLY_KEYS))
        if extra:
            out.append(f"assembly[{i}] has unknown keys {', '.join(extra)} (part, qty, role, place)")
        if not PART_ID.match(str(line.get("part") or "")):
            out.append(f"assembly[{i}].part is a BIM part id <maker>/<model>")
        elif line["part"] == part.get("id"):
            out.append(f"assembly[{i}].part is the part itself: a kit cannot hold its own part")
        q = line.get("qty")
        if not isinstance(q, int) or isinstance(q, bool) or q < 1:
            out.append(f"assembly[{i}].qty must be a positive whole number")
        if line.get("role") not in ASSEMBLY_ROLES:
            out.append(f"assembly[{i}].role must be one of {', '.join(ASSEMBLY_ROLES)}")
        if "place" in line and line["place"] not in ASSEMBLY_PLACES:
            out.append(f"assembly[{i}].place must be one of {', '.join(ASSEMBLY_PLACES)}")
    return out


def price_problems(part):
    """Where a part carries money — a PRICE_KEY anywhere in it, or an IfcMonetaryMeasure value."""
    found = []

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                if PRICE_KEY.search(str(k)):
                    found.append(f"{path}{k}")
                walk(v, f"{path}{k}.")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}{i}.")
        elif o == MONETARY:
            found.append(f"{path.rstrip('.')} = {MONETARY}")

    walk(part, "")
    return [f"a part is price-free (cost lives in the BOM block): {where}" for where in found]


def screw_problems(part):
    """A screw is square-drive (Robertson): its IFC ElementType may not name another drive."""
    from . import ifc   # ifc does not import part; imported here so part stays light
    try:
        t = ifc.type_for(part)
    except Exception:   # noqa: BLE001 — a malformed ifc block is ifc_block.problems()' to say
        return []
    if t.get("entity") != "IfcMechanicalFastenerType" or t.get("predefined") != "SCREW":
        return []
    word = str(t.get("element_type") or "")
    if NOT_SQUARE.search(word) or (word and not SCREW_DRIVE.search(word)):
        return [f"a screw is square-drive (Robertson): element_type {word!r} names another drive "
                f"(say 'Robertson (square-drive) screw')"]
    return []
SCPI_VERBS = ("set", "do", "rig", "nab")


def canonical_hash(obj):
    """sha-256 of a value's canonical JSON (sorted keys, no spaces, UTF-8)."""
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def panel_hash(panel):
    """What a GUI certificate keys on: the frames and the descriptor, not where they came from."""
    return canonical_hash({k: panel.get(k) for k in ("template", "frames", "descriptor")})


def scpi_hash(scpi):
    return canonical_hash({k: scpi.get(k) for k in SCPI_VERBS})


# A type defined by its own APK definition set is described by it (owner 2026-11-06, ROAD-3598: a
# loudspeaker's acoustic figures, with their units, ARE its definition, even with no cabinet size known).
DEFINITION_SETS = ("APK_LoudspeakerType",)


def _defined(part):
    psets = (part.get("ifc") or {}).get("psets") or {}
    return any(len(psets.get(name) or {}) >= 2 for name in DEFINITION_SETS)


def _described(part):
    return bool(part.get("ports") or (part.get("physical") or {}).get("rack_units") or
                len(part.get("physical") or {}) >= 2 or part.get("ext") or _defined(part))


def stage_of(part):
    """declared: described by a source that states it. seeded: described ONLY by what an
    unverified seed corpus filled (part["seeded"]["fields"]: AI-enriched, not the maker's
    word), so the Store and the BOM can say so. stub: make, model, description."""
    if set(part.get("sources") or []) and set(part.get("sources") or []) <= SEEN_ONLY:
        return "stub"
    if not _described(part):
        return "stub"
    filled = set((part.get("seeded") or {}).get("fields") or [])
    if filled and not _described({k: v for k, v in part.items() if k not in filled}):
        return "seeded"
    return "declared"


def normalise(part):
    """Order the keys, fill the derived ones, drop the unknowns. Every port connector the vocabulary
    knows becomes its canonical id (bim/connectors.py, the one pass every writer runs)."""
    part = connectors.canonicalise(dict(part))[0]
    part["schema"] = SCHEMA
    phys = part.get("physical") or {}
    ru = phys.get("rack_units")
    if ru and not phys.get("height_mm"):
        phys["height_mm"] = round(ru * RU_MM, 2)
    part["physical"] = phys
    power = part.get("power") or {}
    if power.get("watts") and not power.get("btu_hr"):
        power["btu_hr"] = round(power["watts"] * 3.412)
    part["power"] = power
    # the ISO-named ifc block and the old power / weight keys, each derived from the other (owner
    # decision 2); ext.ifc folds into the block (ROAD-3580 / bim-core-2)
    block, part["power"], part["physical"] = ifc_block.derive(part)
    part.pop("ifc", None)
    if block.get("predefined_type") == "USERDEFINED" and block.get("entity") and not block.get("element_type"):
        # the word a USERDEFINED type needs, as the IFC writer derives it (class, else category)
        word = V.ifc_type_for({**part, "ifc": block}).get("element_type")
        if word:
            block = {**block, "element_type": word}
            block = {k: block[k] for k in ifc_block.TOP if k in block} | {k: v for k, v in block.items() if k not in ifc_block.TOP}
    if block:
        part["ifc"] = block
    if isinstance(part.get("ext"), dict) and "ifc" in part["ext"]:
        part["ext"] = {k: v for k, v in part["ext"].items() if k != "ifc"}
    if not part.get("name"):
        part["name"] = f"{part.get('manufacturer', '')} {part.get('model', '')}".strip()
    if isinstance(part.get("assembly"), list):
        part["assembly"] = normalise_assembly(part["assembly"])
    # a panel's frames and a KOMAND set are carried VERBATIM: an empty field in them is the
    # template's own (a blank label, an empty list) and pruning it would change the panel
    verbatim = {k: part.pop(k) for k in ("panel", "protocols") if part.get(k)}
    part = prune(part)
    part.update(verbatim)
    part["stage"] = stage_of(part)  # derived, never trusted from the input
    ordered = {k: part[k] for k in TOP_KEYS if k in part}
    ordered.update({k: v for k, v in part.items() if k not in ordered})
    return ordered


def problems(part):
    """Why a part may not be saved — empty when it may."""
    out = []
    if not isinstance(part, dict):
        return ["a part is a JSON object"]
    for key in ("manufacturer", "model", "maker", "id"):
        if not str(part.get(key) or "").strip():
            out.append(f"{key} is required")
    if part.get("maker") and part.get("model") and part.get("id") != part_id(part["maker"], part["model"]):
        out.append(f"id must be {part_id(part.get('maker'), part.get('model'))!r}")
    if part.get("category") and part["category"] not in CATEGORIES:
        out.append(f"category must be one of {', '.join(CATEGORIES)}")
    panel = part.get("panel")
    if panel is not None:
        if not isinstance(panel, dict) or not panel.get("template") or not isinstance(panel.get("frames"), dict) \
                or not panel["frames"]:
            out.append("panel needs a template and its frames")
        elif panel.get("hash") != panel_hash(panel):
            out.append("panel.hash is not the hash of its frames and descriptor")
    protocols = part.get("protocols")
    if protocols is not None:
        scpi = (protocols or {}).get("scpi") if isinstance(protocols, dict) else None
        if not isinstance(protocols, dict):
            out.append("protocols is an object")
        elif scpi is not None and scpi.get("hash") != scpi_hash(scpi):
            out.append("protocols.scpi.hash is not the hash of its verb tables")
        elif any(not isinstance(v, str) or not v for v in protocols.get("verbs") or []):
            out.append("protocols.verbs are verb names")
        elif any(not isinstance(x, dict) or x.get("kind") != "protocol" or not re.fullmatch(r"protocol/[a-z0-9-]+", str(x.get("part") or ""))
                 for x in protocols.get("speaks") or []):
            out.append('protocols.speaks names protocol parts: {"kind": "protocol", "part": "protocol/<type>"}')
    if part.get("ifc") is not None:
        out += ifc_block.problems(part["ifc"])
    out += assembly_problems(part)
    out += price_problems(part)
    if not out:
        out += screw_problems(part)
    for role in part.get("roles") or []:
        if role not in ROLES:
            out.append(f"roles must be among {', '.join(ROLES)}")
    for i, port in enumerate(part.get("ports") or []):
        if port.get("side") not in SIDES:
            out.append(f"ports[{i}].side must be one of {', '.join(SIDES)}")
        if port.get("domain") and port["domain"] not in DOMAINS:
            out.append(f"ports[{i}].domain must be one of {', '.join(DOMAINS)}")
        if not isinstance(port.get("count", 1), int) or port.get("count", 1) < 1:
            out.append(f"ports[{i}].count must be a positive whole number")
        for key in ("nominal_level", "maximum_level"):
            lv = port.get(key)
            if lv is not None and not (isinstance(lv, dict) and lv.get("unit") in LEVEL_UNITS
                                       and isinstance(lv.get("value"), (int, float))):
                out.append(f"ports[{i}].{key} is {{\"value\": n, \"unit\": \"dBu\" | \"dBV\" | \"dBm\"}}, never a bare number")
        for key in ("source_impedance_ohm", "input_impedance_ohm"):
            if key in port and not (isinstance(port[key], (int, float)) and port[key] > 0):
                out.append(f"ports[{i}].{key} is a positive number of ohms")
        for key in ("pinout", "protocols"):
            if key in port and not (isinstance(port[key], list) and all(isinstance(x, str) and x for x in port[key])):
                out.append(f"ports[{i}].{key} is a list of names")
    return out


def warnings(part):
    """What a part may be saved with but should not keep (problems() is what blocks a save): a port
    connector the closed vocabulary (contracts/ifc/connectors.json) cannot resolve — its twin keeps the
    spelling as ConnectionSubtype with no ElectricalConnectionType; the fix is an alias in the
    vocabulary — and a spelling that resolves but is not the canonical id (normalise() rewrites it, on
    the port's domain: bim/connectors.py)."""
    out = []
    if not isinstance(part, dict):
        return out
    spelled, unknown = connectors.report(part)
    for i, text, ids in spelled:
        out.append(f"ports[{i}].connector {text!r} is not the canonical id: it is {ids!r} "
                   f"(contracts/ifc/connectors.json); a save stores {ids!r} and keeps {text!r} as connector_as_declared")
    for i, text in unknown:
        out.append(f"ports[{i}].connector {text!r} is not in the connector vocabulary "
                   f"(contracts/ifc/connectors.json): add an alias, or name a canonical id")
    return sorted(out, key=lambda s: int(s[6:s.index("]")]))


def merge(base, extra):
    """Fold a lower-precedence description into a higher one: base wins every
    field it has; extra only fills holes. Lists of sources/aka are unioned."""
    out = dict(base)
    for key, value in extra.items():
        if key in ("sources", "aka"):
            seen = list(out.get(key) or [])
            out[key] = seen + [v for v in value if v not in seen]
        elif key not in out or out[key] in (None, "", [], {}):
            out[key] = value
        elif isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = merge(out[key], value)
    return out


def dumps(part):
    return json.dumps(part, indent=1, ensure_ascii=False) + "\n"


# `connector`: the CAD draws each port's plug outside the block, named (the owner, 2026-11-07:
# "i would like to see the connectors") — a block without it drew bare stubs. `block`: the
# part's functional block (Audio Digital…) — its ports share a band, inputs and outputs aligned
# and bracketed (the owner: "Digital in and digital thru aligned vertically and bracketed").
BLOCK_PORT_KEYS = ("group", "terminal", "side", "domain", "connector", "count", "labels", "block")
BLOCK_BLURB = 140
LIBRARY_STAGES = ("declared", "seeded")


# THE BIM REFERENCE (ROAD-3575). Every library answer carries one beside the part, and
# whatever is placed from it keeps it, so a drawing element resolves back to BIM:
#     {"part": "<maker>/<model>", "url": "/api/bim/parts/<maker>/<model>", "rev": "<16 hex>"}
# `url` is root-relative to whichever BIM answered (8150 behind the gateway, or 8160); a
# page that carries it to another origin makes it absolute (the picker does). `rev` is
# the first 16 hex of the part's canonical sha-256: it moves when the part does, so a
# placement can tell it is stale. `globalId` (ROAD-3576) is the IFC GlobalId the part is
# known by as an IFC type — the one rule, ifc.guid("part", <id>), the same id ifc.py writes
# on the part's IfcTypeObject and a drawing's IFC types its occurrences by — so a placed
# element resolves back to BIM by url and by IFC alike. An occurrence's own GlobalId is
# its writer's (inst/… or the drawing's role), never stored in the ref.
REF_KEYS = ("part", "url", "rev", "globalId")
_REV = {}


def rev(part):
    pid = part.get("id")
    hit = _REV.get(pid)
    if hit and hit[0] is part:          # the index replaces a part's dict on every save / reload
        return hit[1]
    value = canonical_hash({k: v for k, v in part.items() if k != "ref"})[:16]
    _REV[pid] = (part, value)
    return value


def ref(part, base="/api/bim"):
    return {"part": part["id"], "url": f"{base}/parts/{part['id']}", "rev": rev(part), "globalId": global_id(part["id"])}


def global_id(pid):
    """The IFC GlobalId of part `pid` as an IFC type (ifc.py's own rule: guid("part", id))."""
    return ifc.guid("part", pid)


def block(part):
    """What the CAD needs to draw a part as its BIM block (partToDefinition) and a library
    tree to name it — and nothing more: a whole category of these stays a few MB (ROAD-3568)."""
    out = {k: part.get(k) for k in ("id", "maker", "manufacturer", "model", "name", "category", "class", "stage", "symbol")
           if part.get(k) not in (None, "")}
    ports = []
    for p in part.get("ports") or []:
        b = {k: p[k] for k in BLOCK_PORT_KEYS if p.get(k) not in (None, "", [])}
        if not b.get("connector") or str(b["connector"]).startswith("UNSPECIFIED"):
            guess = guess_connector(p)
            if guess:
                b["connector"], b["connector_guess"] = guess, True
        ports.append(b)
    if ports:
        out["ports"] = ports
    # the block's header says what it is: the description's first sentence, kept short
    blurb = _first_sentence(part.get("description"))
    if blurb:
        out["description"] = blurb
    return out


# THE BEST GUESS AT A PORT'S CONNECTOR (the owner, 2026-11-07: "look for the best guess in the
# library"). A port its part names no connector for is drawn with the connector the library
# most often gives the same port — by its group's words in the same domain (AC IN · power →
# IEC-C14), else by its domain and side (video input → BNC) — marked `connector_guess`, so
# the CAD draws it as a guess and nothing reads it as declared. The store rebuilds the
# index on every load (store.reload → set_connector_guesses); a block built before that,
# or a port with nothing to go on, simply has no connector.
_GUESS = {"by_name": {}, "by_domain": {}}
GUESS_MIN = 3


def _name_key(group, domain):
    words = re.sub(r"[^a-z]+", " ", str(group or "").lower()).split()
    return f"{' '.join(words)}|{domain or ''}" if words else ""


def connector_guesses(parts):
    """{by_name: {"ac in|power": "IEC-C14"}, by_domain: {"video|input": "COAX-BNC"}}: the most common
    declared connector per key, where at least GUESS_MIN ports agree on it."""
    from collections import Counter
    by_name, by_domain = {}, {}
    for part in parts:
        for p in part.get("ports") or []:
            c = p.get("connector")
            if not c or c.startswith("UNSPECIFIED"):
                continue
            k = _name_key(p.get("group") or p.get("terminal"), p.get("domain"))
            if k:
                by_name.setdefault(k, Counter())[c] += 1
            by_domain.setdefault(f"{p.get('domain') or ''}|{p.get('side') or ''}", Counter())[c] += 1
    def best(table):
        return {k: cnt.most_common(1)[0][0] for k, cnt in table.items() if cnt.most_common(1)[0][1] >= GUESS_MIN}
    return {"by_name": best(by_name), "by_domain": best(by_domain)}


def set_connector_guesses(index):
    _GUESS.update(index or {"by_name": {}, "by_domain": {}})


def guess_connector(port):
    """The library's best guess at `port`'s connector, or None."""
    k = _name_key(port.get("group") or port.get("terminal"), port.get("domain"))
    return (_GUESS["by_name"].get(k) if k else None) or _GUESS["by_domain"].get(f"{port.get('domain') or ''}|{port.get('side') or ''}")


def _first_sentence(text):
    t = " ".join(str(text or "").split())
    if not t:
        return ""
    m = re.match(r"^.*?[.!?](\s|$)", t)
    t = (m.group(0) if m else t).strip()
    return t if len(t) <= BLOCK_BLURB else t[:BLOCK_BLURB - 1].rstrip() + "…"


def summary(part):
    """What a catalogue card needs — and nothing more, so a page of 60 stays small."""
    phys = part.get("physical") or {}
    images = (part.get("media") or {}).get("images") or []
    ports = part.get("ports") or []
    return {
        "id": part["id"],
        "manufacturer": part.get("manufacturer"),
        "maker": part.get("maker"),
        "model": part.get("model"),
        "name": part.get("name"),
        "description": (part.get("description") or "")[:240],
        "category": part.get("category"),
        "class": part.get("class"),
        "symbol": part.get("symbol"),
        "stage": part.get("stage"),
        "rack_units": phys.get("rack_units"),
        "image": images[0]["url"] if images else None,
        "port_count": sum(p.get("count", 1) for p in ports),
        "connectors": sorted({p["connector"] for p in ports if p.get("connector")}),
    }
