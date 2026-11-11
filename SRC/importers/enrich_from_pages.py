#!/usr/bin/env python3
# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Enrich stub parts from their OWN MAKER'S page — never a guess, never a reseller.

    python3 SRC/importers/enrich_from_pages.py --dry-run          # fetch, report, write nothing
    python3 SRC/importers/enrich_from_pages.py --limit 200        # the first 200 in priority order
    python3 SRC/importers/enrich_from_pages.py --used <url|file>  # bench/BOM ids first (repeatable)

A stub is a part with a make, a model and a description and nothing else
(`stage: stub`, see bim/part.py). This reads each stub's linked pages
(`media.product_page`, then `media.manuals[].url`) and keeps ONLY those served
from the maker's own host: the host must carry one of the maker's own words
(its slug, its name, its aka, or a host of its `_maker.json` portal links). A
reseller (B&H, Full Compass, a KVM shop) is never read: its spec table is not
the maker's word.

From a maker page it takes only what the page STATES, labelled:

    physical   width/height/depth (labelled W/H/D, or a "W x H x D" line that
               names its own order), weight, rack units ("1RU", "2 U")
    power      watts from a "power consumption" / "power draw" line
    ports      "<n> x <connector>" in a line labelled inputs/outputs/connectors/I/O

Before the page's own lines it reads the two places makers keep a spec table out of
plain sight, both turned into the same `key: value` lines the readers above know:

    JSON-LD    a schema.org Product's `additionalProperty` (PropertyValue name /
               value / unitCode / unitText) and its width/height/depth/weight
               QuantitativeValues, UN/CEFACT unit codes spelt as units (MMT mm,
               INH in, KGM kg, LBR lb, WTT W …)
    panels     spec tabs and panes (role="tabpanel", an id/class naming spec /
               specification / tech-data): their 2-column table rows, <dl> pairs
               and label/value element pairs ("<span class=label>" + "value")

A stub with no link of its own can still be found on its maker's site, never by
guessing a URL: `--sitemaps` reads the maker's robots.txt `Sitemap:` lines (and the
protocol's own /sitemap.xml) on the hosts its other parts link to, and takes a
sitemap URL only when a path segment IS the model ("…/products/rx-100"). A
spec-sheet PDF on the maker's host is read too (pdftotext), the same way.

An unlabelled "100 x 200 x 300" is skipped: the order is a guess. Each part it
changes gets `sources += ["maker-page"]` and a `note` naming the page and the
day, so a reader can check every number against its source.

NEVER OVERWRITTEN: a part a person saved (sources has "edited" or
"device-editor") or that is already declared is not touched; and on a stub only
ABSENT fields are filled (part.merge — the stub wins every field it has).

ORDER: the parts something uses come first — the ids found at each `--used`
(the bench's /api/bim/instances, or a file of ids / any JSON holding part ids),
then the rest by the size of their maker (most parts first).

Pages are cached under --cache (default: a folder in the system temp dir), so a
second run is offline for every page the first one read. Standard library only.
"""
import argparse
import concurrent.futures
import gzip
import shutil
import subprocess
import datetime
import glob
import html
import html.parser
import json
import os
import re
import sys
import tempfile
import urllib.request
from collections import Counter
from hashlib import sha1
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from bim.part import merge, normalise, num  # noqa: E402
from bim import twin  # noqa: E402  (the part and its IFC twin, both or neither)

LIBRARY = os.environ.get("APK_BIM_LIBRARY") or os.path.join(HERE, "..", "library")
PROTECTED = ("edited", "device-editor")
SOURCE = "maker-page"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36 APK.audio-BIM-enricher"

# Words a host carries that say nothing about who owns it.
HOST_NOISE = {"www", "com", "net", "org", "co", "uk", "de", "fr", "jp", "us", "eu", "io", "audio", "pro",
              "shop", "store", "support", "docs", "media", "cdn", "global", "en", "inc", "the"}
# Words a maker name carries that say nothing about which maker it is.
NAME_NOISE = {"audio", "video", "pro", "systems", "system", "technologies", "technology", "inc", "ltd", "llc",
              "gmbh", "corp", "corporation", "company", "group", "international", "electronics", "labs", "the",
              "and", "usa", "sound", "media", "design", "products", "solutions"}

MM = {"mm": 1.0, "cm": 10.0, "in": 25.4, "inch": 25.4, "inches": 25.4, '"': 25.4, "″": 25.4, "”": 25.4}
KG = {"kg": 1.0, "kgs": 1.0, "g": 0.001, "lb": 0.45359237, "lbs": 0.45359237, "pounds": 0.45359237, "oz": 0.0283495}

# The connectors a port line may name, as the store writes them (bim/part.py domains).
CONNECTORS = (
    (r"xlr", "XLR", "audio"), (r"trs|1/4\"|6\.35", "TRS", "audio"), (r"rca|phono", "RCA", "audio"),
    (r"speakon|nl4|nl8", "speakON", "audio"), (r"euroblock|phoenix|terminal block", "Euroblock", "audio"),
    (r"bnc", "BNC", "video"), (r"hdmi", "HDMI", "video"), (r"displayport|\bdp\b", "DisplayPort", "video"),
    (r"dvi", "DVI", "video"), (r"sdi", "BNC", "video"), (r"vga|hd-?15", "VGA", "video"),
    (r"rj-?45|ethernet|etherCON", "RJ45", "network"), (r"sfp\+?", "SFP", "network"),
    (r"usb-?c", "USB-C", "usb"), (r"usb", "USB", "usb"), (r"midi|din-?5", "DIN-5", "midi"),
    (r"d-?sub|db-?9|db-?25|de-?9", "D-sub", "control"), (r"optical|toslink", "Toslink", "audio"),
)
SIDE_OF = (("input", re.compile(r"\binputs?\b|\bins?\b", re.I)), ("output", re.compile(r"\boutputs?\b|\bouts?\b", re.I)))
PORT_KEY = re.compile(r"input|output|connector|connection|interface|\bi/?o\b|ports?\b", re.I)
PORT_ITEM = re.compile(r"(\d{1,3})\s*[x×]\s*([^,;/\n]{2,60})", re.I)


# ------------------------------------------------------------------ the library

def load_library(root):
    parts, makers = {}, {}
    for path in glob.glob(os.path.join(root, "*", "*.bim.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                p = json.load(fh)
        except (OSError, ValueError):
            continue
        parts[p.get("id") or ""] = (path, p)
    for path in glob.glob(os.path.join(root, "*", "_maker.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                m = json.load(fh)
        except (OSError, ValueError):
            continue
        makers[m.get("id") or os.path.basename(os.path.dirname(path))] = m
    return parts, makers


def words(text, noise):
    return {w for w in re.split(r"[^a-z0-9]+", str(text or "").lower()) if len(w) >= 3 and w not in noise}


def maker_marks(part, maker):
    """What a host must carry to be this maker's own: its slug squeezed, its name's words, its portal hosts."""
    marks, hosts = set(), set()
    for text in [part.get("maker"), part.get("manufacturer"), (maker or {}).get("name")] + list((maker or {}).get("aka") or []):
        squeezed = re.sub(r"[^a-z0-9]", "", str(text or "").lower())
        if len(squeezed) >= 3:
            marks.add(squeezed)
        marks |= {w for w in words(text, NAME_NOISE) if len(w) >= 4}
    for url in ((maker or {}).get("portal") or {}).values():
        h = urlparse(str(url)).hostname
        if h:
            hosts.add(h.lower())
    return marks, hosts


def own_host(url, marks, hosts):
    host = (urlparse(str(url or "")).hostname or "").lower()
    if not host:
        return False
    if host in hosts or any(host.endswith("." + h) for h in hosts):
        return True
    labels = [l for l in host.split(".") if l not in HOST_NOISE]
    squeezed = "".join(labels)
    return any(m in squeezed or (len(lab) >= 4 and lab in m) for m in marks for lab in labels)


FOUND = {}   # part id -> URLs its maker's own sitemap lists for its model (--sitemaps)


def candidate_pages(part, maker):
    media = part.get("media") or {}
    urls = [media.get("product_page")] + [m.get("url") for m in media.get("manuals") or []]
    marks, hosts = maker_marks(part, maker)
    seen, out = set(), []
    for u in urls:
        if u and u not in seen and str(u).startswith(("http://", "https://")) and own_host(u, marks, hosts) \
                and not re.search(r"\.(zip|jpg|png)(\?|$)", u, re.I) \
                and (not is_pdf(u) or shutil.which("pdftotext")):
            seen.add(u)
            out.append(u)
    for u in FOUND.get(part.get("id"), []):   # already held to the maker's own sitemap
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def is_pdf(url):
    return bool(re.search(r"\.pdf(\?|#|$)", str(url), re.I))


def is_candidate(part):
    """A stub, or a part only an unverified seed described (stage "seeded"): the maker's page may say better."""
    return part.get("stage") in ("stub", "seeded") and not any(s in PROTECTED for s in part.get("sources") or [])


# ------------------------------------------------------------------ fetching

def pdf_text(data):
    """A PDF's text as lines (pdftotext -layout), wrapped so the page reader's line rules hold."""
    try:
        out = subprocess.run(["pdftotext", "-layout", "-l", "6", "-", "-"], input=data, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = [html.escape(spec_line(line)) for line in out.stdout.decode("utf-8", "replace").splitlines()]
    return "<html><head><title>PDF</title></head><body>" + "<br>".join(lines) + "</body></html>"


def spec_line(line):
    """A spec table's "Weight      2.5 kg" column gap as the "key: value" the reader knows."""
    return re.sub(r"^\s*([A-Za-z][^:]{1,58}?)\s{3,}(\S.*)$", r"\1: \2", line).strip()


def fetch(url, cache, timeout=12, accept="text/html"):
    key = os.path.join(cache, sha1(url.encode()).hexdigest() + ".html")
    if os.path.isfile(key):
        with open(key, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ctype = r.headers.get("Content-Type") or ""
            if "pdf" in ctype or is_pdf(url):
                text = pdf_text(r.read(20_000_000))
            elif "xml" in ctype or "gzip" in ctype or url.endswith((".xml", ".gz")) or "sitemap" in url:
                data = r.read(50_000_000)
                text = (gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data).decode("utf-8", "replace")
            elif "html" not in (ctype or "html") and "text/plain" not in ctype:   # robots.txt is text/plain
                text = ""
            else:
                text = r.read(3_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception as exc:  # noqa: BLE001 — a page that will not answer is just not read
        text = ""
        print(f"  ! {url}: {exc.__class__.__name__}", file=sys.stderr)
    with open(key, "w", encoding="utf-8") as fh:
        fh.write(text)
    return text


# ------------------------------------------------------------------ reading a page

def page_lines(raw):
    """The page as `key: value` lines: table rows and dt/dd pairs joined, every other block on its own line."""
    raw = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)</t[hd]>\s*<t[hd][^>]*>", ": ", raw)
    raw = re.sub(r"(?i)</dt>\s*<dd[^>]*>", ": ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</(p|li|tr|dd|dt|div|h[1-6]|section|table)>", "\n", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    out = []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if 3 <= len(line) <= 300:
            out.append(line)
    return out


def split_kv(line):
    m = re.match(r"^([^:]{2,60}):\s*(.+)$", line)
    return (m.group(1).strip(), m.group(2).strip()) if m else (None, line)


def length_mm(value, unit):
    unit = (unit or "").lower().strip(". ")
    n = num(value)
    return round(n * MM[unit], 1) if n and unit in MM else None


NUM = r"(\d+(?:[.,]\d+)?)"
# One dimension of a triple: a decimal, or a whole number with a fraction ("18 1/4"),
# never the tail of a fraction ("1/4 x 20" is not 4 x 20).
DIM = r"(?<![\d/.,])(\d+(?:[.,]\d+)?(?:(?:\s+|-)\d+/\d+)?)"
QUOTE = r"mm|cm|in|inches|\"|″|”"
TRIPLE = re.compile(DIM + rf"\s*({QUOTE})?\s*[x×]\s*" + DIM + rf"\s*({QUOTE})?\s*[x×]\s*" + DIM + rf"\s*({QUOTE})", re.I)


def dim_number(text):
    m = re.fullmatch(r"(\d+)(?:\s+|-)(\d+)/(\d+)", text.strip())
    if m and int(m.group(3)):
        return int(m.group(1)) + int(m.group(2)) / int(m.group(3))
    return num(text.replace(",", "."))
ORDER = re.compile(r"\(?\s*([WHDL])\s*[x×]\s*([WHDL])\s*[x×]\s*([WHDL])\s*\)?", re.I)
AXIS = {"w": "width_mm", "h": "height_mm", "d": "depth_mm", "l": "depth_mm"}


FRACTION = re.compile(r"(\d+)(?:\s+|-)(\d+)/(\d+)\s*(\"|″|”|in\b|inch)", re.I)


def agrees(value, metric, kind):
    """A maker that prints both units must agree with itself: "45 kg (1.0 lb)" is a typo on
    the page, and neither number is taken (within 10 %)."""
    if kind == "length":
        other = inches_mm(value)
    else:
        m = re.search(NUM + r"\s*(lb|lbs|pounds|oz)\b", value, re.I)
        other = num(m.group(1).replace(",", ".")) * KG[m.group(2).lower()] if m and num(m.group(1).replace(",", ".")) else None
    return other is None or abs(other - metric) <= 0.1 * max(other, metric)


def inches_mm(value):
    """The first inch length a value states, fractions read whole ("10 1/2"" is 10.5 in)."""
    f = FRACTION.search(value)
    if f and int(f.group(3)):
        return round((int(f.group(1)) + int(f.group(2)) / int(f.group(3))) * 25.4, 1)
    m = re.search(r"(?<![\d/])" + NUM + r"\s*(inches|inch|in\b|\"|″|”)", value, re.I)
    return length_mm(m.group(1).replace(",", "."), m.group(2)) if m else None


def one_length(value):
    """The first length a value states: millimetres or centimetres if it gives them
    (makers often print both), else inches — "10 1/2"" is 10.5 in, never 2 in."""
    m = re.search(NUM + r"\s*(mm|cm)\b", value, re.I)
    if m:
        v = length_mm(m.group(1).replace(",", "."), m.group(2))
        return v if v and agrees(value, v, "length") else None
    return inches_mm(value)


# A weight or a size that is not the unit's own: the box it ships in, or what it can carry.
NOT_THE_UNIT = re.compile(r"ship|packag|gross|box|carton|capacit|load|max(imum)? (device|weight|equipment)", re.I)
KEY_UNIT = {**{u: u for u in ("mm", "cm", "in", "inch", "inches", "kg", "kgs", "g", "lb", "lbs", "oz")},
            "w": "W", "watts": "W", "pounds": "lb"}


def unit_in_key(line):
    """A spec table that puts the unit in the label: "Unit Weight (kg): 1.20" is "Unit Weight: 1.20 kg",
    and "Unit Dimensions (hwd / cm): 6.53 x 17.78 x 21.79" names its own order (H x W x D) and unit."""
    key, value = split_kv(line)
    m = re.search(r"\(([^)]{1,24})\)\s*$", key or "")
    if not m or re.search(r"[a-z]{2,}", value.replace("x", " "), re.I):
        return line   # no unit in the label, or the value already states its own words
    unit, axes = None, None
    for tok in re.split(r"[/,;]", m.group(1)):
        tok = tok.strip().lower().rstrip(".")
        if tok in KEY_UNIT:
            unit = KEY_UNIT[tok]
        elif re.fullmatch(r"[whdl](\s*x\s*)?[whdl](\s*x\s*)?[whdl]", tok) and len(set(re.sub(r"[^whdl]", "", tok))) == 3:
            axes = " x ".join(re.sub(r"[^whdl]", "", tok).upper())
    if not unit:
        return line
    label = key[:m.start()].strip() + (f" ({axes})" if axes else "")
    return f"{label}: {value} {unit}"


def read_physical(lines):
    phys = {}
    for line in lines:
        key, value = split_kv(line)
        k = (key or "").lower()
        # A labelled triple: "Dimensions (W x H x D): 483 x 44 x 300 mm".
        t = TRIPLE.search(value)
        order = ORDER.search(key or "") or ORDER.search(value)
        if t and order and ("dimension" in k or "size" in k or "dimension" in value.lower()) and not NOT_THE_UNIT.search(k):
            unit = t.group(6)
            axes = [AXIS[order.group(i).lower()] for i in (1, 2, 3)]
            if len(set(axes)) == 3:
                for axis, idx in zip(axes, (1, 3, 5)):
                    n = dim_number(t.group(idx))
                    v = length_mm(n, t.group(idx + 1) or unit) if n else None
                    if v:
                        phys.setdefault(axis, v)
            continue
        # One labelled axis: "Height: 44 mm".
        for word, axis in (("width", "width_mm"), ("height", "height_mm"), ("depth", "depth_mm")):
            if key and re.fullmatch(rf"(overall |unit |product )?{word}( \(.*\))?", k):
                v = one_length(value)
                if v:
                    phys.setdefault(axis, v)
        if key and re.search(r"\bweight\b", k) and not NOT_THE_UNIT.search(k):
            m = re.search(NUM + r"\s*(kg|kgs|g|lb|lbs|pounds|oz)\b", value, re.I)
            if m:
                w = num(m.group(1).replace(",", "."))
                kg = round(w * KG[m.group(2).lower()], 3) if w else None
                if kg and (m.group(2).lower() not in ("kg", "kgs", "g") or agrees(value, kg, "weight")):
                    phys.setdefault("weight_kg", kg)
        if key and re.search(r"rack|form factor|size|height|mount", k):
            m = re.search(r"\b([1-9])\s?(RU|U)\b", value)
            if m:
                phys.setdefault("rack_units", int(m.group(1)))
    if phys.get("rack_units"):
        phys.setdefault("mount", "rack")
    return phys


def read_power(lines):
    for line in lines:
        key, value = split_kv(line)
        if key and re.search(r"power (consumption|draw|usage)|consumption|max(imum)? power", key, re.I):
            m = re.search(NUM + r"\s*W\b", value)
            if m and num(m.group(1)):
                return {"watts": num(m.group(1).replace(",", "."))}
    return {}


def read_ports(lines):
    ports = []
    for line in lines:
        key, value = split_kv(line)
        if not key or not PORT_KEY.search(key):
            continue
        side = next((s for s, rx in SIDE_OF if rx.search(key)), "connection")
        for count, what in PORT_ITEM.findall(value):
            for rx, connector, domain in CONNECTORS:
                if re.search(rx, what, re.I):
                    n = int(count)
                    if 1 <= n <= 256:
                        ports.append({"group": key[:40], "terminal": what.strip()[:60], "side": side,
                                      "domain": domain, "connector": connector, "count": n,
                                      "signal": f"{key}: {what.strip()}"[:120]})
                    break
    return ports


def squeeze(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def names_the_model(raw, url, model):
    """Is this page about THIS model? Its URL path, <title> or <h1> must carry the model —
    a family page (a KS28 page linked from a KS28 rigging bump) states another part's numbers.
    A PDF has no title worth the name: its URL or its first lines must carry the model."""
    want = squeeze(model)
    if len(want) < 3:
        return False
    if is_pdf(url):
        return want in squeeze(urlparse(url).path) or want in squeeze(" ".join(page_lines(raw)[:15]))
    heads = " ".join(re.findall(r"(?is)<(?:title|h1)\b[^>]*>(.*?)</(?:title|h1)>", raw)[:4])
    return any(want in squeeze(t) for t in (urlparse(url).path, re.sub(r"<[^>]+>", " ", html.unescape(heads))))


# ------------------------------------------------------------------ structured specs

# UN/CEFACT Rec 20 codes (schema.org unitCode) -> (the unit word the readers know, factor into it).
UNIT_CODE = {"MMT": ("mm", 1), "CMT": ("cm", 1), "MTR": ("mm", 1000), "INH": ("in", 1), "FOT": ("in", 12),
             "KGM": ("kg", 1), "GRM": ("g", 1), "LBR": ("lb", 1), "ONZ": ("oz", 1), "WTT": ("W", 1), "KWT": ("W", 1000)}


def _jsonld_blocks(raw):
    for body in re.findall(r"(?is)<script[^>]+type=[\"']?application/ld\+json[\"']?[^>]*>(.*?)</script>", raw):
        try:
            yield json.loads(body.strip(), strict=False)   # strict=False: makers leave raw newlines in strings
        except ValueError:
            continue


def _products(node):
    """Every schema.org Product (or a Product subtype: IndividualProduct, ProductModel) in a JSON-LD tree."""
    if isinstance(node, list):
        for n in node:
            yield from _products(n)
    elif isinstance(node, dict):
        kinds = node.get("@type")
        kinds = kinds if isinstance(kinds, list) else [kinds]
        if any(str(k or "").split("/")[-1] in ("Product", "IndividualProduct", "ProductModel") for k in kinds):
            yield node
        for k in ("@graph", "mainEntity", "itemListElement", "item"):
            if k in node:
                yield from _products(node[k])


def _quantity(q):
    """A PropertyValue / QuantitativeValue's value with its unit as text: "483 mm", "45 W", "2 x XLR"."""
    if not isinstance(q, dict):
        return str(q).strip() if isinstance(q, (int, float, str)) and not isinstance(q, bool) else ""
    value = q.get("value")
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value if v is not None)
    if value is None or isinstance(value, (bool, dict)):
        return ""
    code = str(q.get("unitCode") or "").upper()
    unit, factor = UNIT_CODE.get(code, (q.get("unitText") or "", 1))
    if factor != 1 and num(value) is not None:
        value = round(num(value) * factor, 3)
    return f"{value} {unit}".strip()


def jsonld_lines(raw):
    """A Product's JSON-LD specs as `key: value` lines: its additionalProperty list, then its own sizes."""
    out = []
    for block in _jsonld_blocks(raw):
        for prod in _products(block):
            props = prod.get("additionalProperty") or []
            for pv in props if isinstance(props, list) else [props]:
                if isinstance(pv, dict) and pv.get("name"):
                    value = _quantity(pv)
                    if value:
                        out.append(f"{re.sub(r'[:]+', ' ', str(pv['name'])).strip()}: {value}")
            for key in ("width", "height", "depth", "weight"):
                value = _quantity(prod.get(key)) if prod.get(key) is not None else ""
                if value:
                    out.append(f"{key.capitalize()}: {value}")
    return [re.sub(r"\s+", " ", l).strip() for l in out]


SPEC_BOX = re.compile(r"spec|tech[-_ ]?(data|detail|info)|technical", re.I)
LABEL_CLASS = re.compile(r"(^|[-_ ])(label|name|key|term|title|attr(ibute)?[-_]?name|spec[-_]?name)([-_ ]|$)", re.I)
VALUE_CLASS = re.compile(r"(^|[-_ ])(value|val|data|detail|desc|attr(ibute)?[-_]?value|spec[-_]?value)([-_ ]|$)", re.I)
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _SpecPanels(html.parser.HTMLParser):
    """Rows inside spec panes: a tab pane (role="tabpanel") or a box whose id/class names its specs."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []        # (tag, opens_a_panel, role) for every open element
        self.panels = 0        # how many spec panels enclose the cursor
        self.lines = []
        self.row = None        # the cells of the open <tr>
        self.cell = None       # the text of the open <td>/<th>
        self.term = None       # a <dt> or label element's text, waiting for its value
        self.grab = None       # ("dt"|"dd"|"label"|"value", [text]) being collected
        self.skip = 0          # inside script/style

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript", "template"):
            self.skip += 1
        if tag in VOID:
            return
        opens = a.get("role") == "tabpanel" or bool(SPEC_BOX.search(f"{a.get('id') or ''} {a.get('class') or ''}"))
        role = None
        if self.panels or opens:
            cls = a.get("class") or ""
            if tag == "tr":
                self.row = []
            elif tag in ("td", "th") and self.row is not None:
                self.cell, role = [], "cell"
            elif tag in ("dt", "dd"):
                self.grab, role = (tag, []), tag
            elif self.grab is None and self.row is None and LABEL_CLASS.search(cls) and not VALUE_CLASS.search(cls):
                self.grab, role = ("label", []), "label"
            elif self.grab is None and self.row is None and self.term and VALUE_CLASS.search(cls):
                self.grab, role = ("value", []), "value"
        self.stack.append((tag, opens, role))
        self.panels += opens

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "template"):
            self.skip = max(0, self.skip - 1)
        if tag in VOID or not any(t == tag for t, _o, _r in self.stack):
            return
        while self.stack:
            t, opens, role = self.stack.pop()
            self.panels -= opens
            self._close(t, role)
            if t == tag:
                break

    def _close(self, tag, role):
        if role == "cell" and self.cell is not None:
            self.row.append(" ".join(self.cell))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            cells = [c for c in (re.sub(r"\s+", " ", c).strip() for c in self.row) if c]
            if len(cells) == 2:   # a 2-column row is a label and its value; wider tables state a grid, not a spec
                self._pair(cells[0], cells[1])
            self.row = None
        elif role in ("dt", "label") and self.grab:
            self.term = re.sub(r"\s+", " ", " ".join(self.grab[1])).strip().rstrip(":") or None
            self.grab = None
        elif role in ("dd", "value") and self.grab:
            if self.term:
                self._pair(self.term, " ".join(self.grab[1]))
            self.term, self.grab = None, None

    def _pair(self, key, value):
        key, value = re.sub(r"\s+", " ", key).strip().rstrip(":"), re.sub(r"\s+", " ", value).strip()
        if key and value and ":" not in key and len(key) <= 60:
            self.lines.append(f"{key}: {value}")

    def handle_data(self, data):
        if self.skip or not self.panels:
            return
        if self.cell is not None:
            self.cell.append(data)
        elif self.grab is not None:
            self.grab[1].append(data)


def panel_lines(raw):
    """The spec tabs' rows as `key: value` lines (see _SpecPanels)."""
    p = _SpecPanels()
    try:
        p.feed(raw)
        p.close()
    except Exception:  # noqa: BLE001 — a page the parser cannot walk still has its plain lines
        pass
    return p.lines


def read_page(raw):
    # structured specs first (setdefault keeps the first value a reader meets), then the page's own lines;
    # a line stated twice (a pane and the page, a desktop and a mobile table) counts once
    seen, lines = set(), []
    for line in jsonld_lines(raw) + panel_lines(raw) + page_lines(raw):
        line = unit_in_key(line)
        if squeeze(line) not in seen:
            seen.add(squeeze(line))
            lines.append(line)
    return {"physical": read_physical(lines), "power": read_power(lines), "ports": read_ports(lines)}


# ------------------------------------------------------------------ ordering

def used_ids(sources, known):
    """Every known part id that appears in any --used source (a URL or a file)."""
    found = []
    for src in sources or []:
        try:
            if src.startswith(("http://", "https://")):
                import ssl
                ctx = ssl.create_default_context()
                ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE  # the bench's own gateway
                with urllib.request.urlopen(src, timeout=20, context=ctx) as r:
                    text = r.read().decode("utf-8", "replace")
            else:
                with open(src, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
        except Exception as exc:  # noqa: BLE001
            print(f"  ! --used {src}: {exc}", file=sys.stderr)
            continue
        for m in re.finditer(r"[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*", text):
            if m.group() in known and m.group() not in found:
                found.append(m.group())
    return found


# ------------------------------------------------------------------ the maker's own sitemap

def maker_hosts(parts, makers):
    """maker -> the hosts its parts' own-host links use (most used first) and its portal hosts."""
    hosts = {}
    for _path, p in parts.values():
        marks, portal = maker_marks(p, makers.get(p.get("maker")))
        media = p.get("media") or {}
        c = hosts.setdefault(p.get("maker"), Counter())
        for h in portal:
            c[h] += 1
        for u in [media.get("product_page")] + [m.get("url") for m in media.get("manuals") or []]:
            if u and own_host(u, marks, portal):
                c[(urlparse(u).hostname or "").lower()] += 1
    return {m: [h for h, _n in c.most_common(3)] for m, c in hosts.items() if c}


def sitemap_urls(host, cache, cap=80):
    """Every <loc> in a host's sitemaps: robots.txt's Sitemap: lines, else the protocol's /sitemap.xml."""
    robots = fetch(f"https://{host}/robots.txt", cache, accept="text/plain")
    todo = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", robots) or [f"https://{host}/sitemap.xml"]
    seen, locs = set(), []
    while todo and len(seen) < cap:
        sm = todo.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        body = fetch(sm, cache, accept="application/xml")
        for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", body):
            loc = html.unescape(loc)
            (todo if "<sitemapindex" in body else locs).append(loc)   # an index lists sitemaps, not pages
    return locs


def find_in_sitemaps(parts, makers, cache, want_makers=None, jobs=8):
    """Fill FOUND: a stub's model as a whole path segment of a URL in its maker's own sitemap."""
    need = {}
    for pid, (_path, p) in parts.items():
        if is_candidate(p) and not candidate_pages(p, makers.get(p.get("maker"))):
            key = squeeze(p.get("model"))
            if len(key) >= 4 and (not want_makers or p.get("maker") in want_makers):
                need.setdefault(p.get("maker"), {}).setdefault(key, []).append(pid)
    hosts = maker_hosts(parts, makers)
    tally = Counter()

    def one(maker):
        return maker, [loc for host in hosts.get(maker, [])[:2] for loc in sitemap_urls(host, cache)]

    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:   # one maker per worker
        for maker, locs in pool.map(one, [m for m in need if hosts.get(m)]):
            models = need[maker]
            for loc in locs:
                for seg in urlparse(loc).path.split("/"):
                    for pid in models.get(squeeze(re.sub(r"\.(html?|aspx?|php)$", "", seg)), []):
                        if loc not in FOUND.setdefault(pid, []):
                            FOUND[pid].append(loc)
                            tally[maker] += 1
    return tally


def order(parts, makers, used):
    size = Counter(p["maker"] for _path, p in parts.values() if p.get("maker"))
    first = [i for i in used if i in parts and is_candidate(parts[i][1])]
    rest = sorted((i for i, (_path, p) in parts.items() if is_candidate(p) and i not in first),
                  key=lambda i: (-size[parts[i][1].get("maker")], i))
    return [i for i in first + rest if candidate_pages(parts[i][1], makers.get(parts[i][1].get("maker")))]


# ------------------------------------------------------------------ main

def enrich(part, found, url, day):
    extra = {k: v for k, v in found.items() if v}
    if not extra:
        return None
    extra["sources"] = [SOURCE]
    # a value an unverified seed filled gives way to the maker's own (sync_symbols_seeds.py)
    seeded = set((part.get("seeded") or {}).get("fields") or [])
    base = {k: v for k, v in part.items() if not (k in seeded and k in extra)}
    left = sorted(seeded - set(extra))
    if left:
        base["seeded"] = dict(part["seeded"], fields=left)
    else:
        base.pop("seeded", None)
    out = merge(base, extra)  # the part wins every field it already has
    if all(out.get(k) == part.get(k) for k in ("physical", "power", "ports")) and SOURCE in (part.get("sources") or []):
        return None  # read before, nothing new: the part and its note stay as they are
    out["note"] = (f"{out['note']} · " if out.get("note") else "") + \
        f"{', '.join(k for k in found if found[k])} from the maker's page {url} (read {day} by enrich_from_pages.py) — declared, not measured"
    return normalise(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--library", default=LIBRARY)
    ap.add_argument("--used", action="append", help="a URL or file whose part ids go first (repeatable)")
    ap.add_argument("--limit", type=int, default=0, help="at most this many parts (0 = all)")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "apk-bim-enrich-cache"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sitemaps", action="store_true", help="find link-less stubs in their maker's own sitemaps")
    ap.add_argument("--maker", action="append", help="only these makers (slugs) for --sitemaps")
    a = ap.parse_args(argv)
    os.makedirs(a.cache, exist_ok=True)
    parts, makers = load_library(a.library)
    if a.sitemaps:
        found = find_in_sitemaps(parts, makers, a.cache, set(a.maker or []), a.jobs)
        print(f"sitemaps: {sum(found.values())} model URLs for {len(FOUND)} stubs — " +
              ", ".join(f"{m} {n}" for m, n in found.most_common(12)))
    stubs = sum(is_candidate(p) for _path, p in parts.values())
    queue = order(parts, makers, used_ids(a.used, parts))
    if a.limit:
        queue = queue[:a.limit]
    print(f"{stubs} stubs; {len(queue)} with a page on their maker's own host")
    day = datetime.date.today().isoformat()
    tally = Counter()

    def work(pid):
        path, part = parts[pid]
        for url in candidate_pages(part, makers.get(part.get("maker"))):
            raw = fetch(url, a.cache)
            if not raw or not names_the_model(raw, url, part.get("model")):
                continue
            new = enrich(part, read_page(raw), url, day)
            if new:
                return pid, path, new
        return pid, path, None

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, a.jobs)) as pool:
        for pid, path, new in pool.map(work, queue):
            tally["read"] += 1
            if not new:
                tally["nothing stated"] += 1
                continue
            tally[new["stage"]] += 1
            print(f"  {new['stage']:8} {pid}: " + ", ".join(k for k in ("physical", "power", "ports") if new.get(k)))
            if not a.dry_run:
                # the part and its IFC twin, both or neither, each written then renamed (bim/twin.py): the
                # server reloads when a maker folder's mtime moves (store._newest)
                twin.write_part(new, path)
    print(f"{'would write' if a.dry_run else 'wrote'}: " + ", ".join(f"{k} {v}" for k, v in sorted(tally.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
