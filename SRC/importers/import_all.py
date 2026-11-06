#!/usr/bin/env python3
# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""Fold every device list the tree used to keep into ONE library of parts.

    python3 SRC/importers/import_all.py                       # the tree's own sources
    python3 SRC/importers/import_all.py --symbols <Seeds dir> # + the Symbols seed corpus
    python3 SRC/importers/import_all.py --dry-run             # count, write nothing
    python3 SRC/importers/import_all.py --fresh               # rebuild from live sources only (see PRECEDENCE)

THE SOURCES, highest precedence first. A part two sources describe is ONE part:
the higher source wins every field it has, the lower only fills holes, and
`sources` lists both.

    edited          a part saved through the server (sources has "edited") — never overwritten
    os-bim          OS/BIM/parts.json — declared off the manual (RETIRED: deleted, lives in the library)
    device-editor   EDITORS.Device DEFAULT_DEVICE_LIBRARY (RETIRED)
    blockbuddy      EDITORS.BlockBuddy BUILTIN_DEVICES (RETIRED)
    symbols         the Symbols seed corpus, enriched records
    patch-panels    EDITORS.PanelBuddy data/vendors (RETIRED, with PatchPanel's identical copy)
    microphones     DATABASE.Microphones.Like.audio brand files
    symbols-stub    the Symbols seed corpus, records never enriched (make/model/description)

THE SYMBOLS SEEDS ARE READ THROUGH AN ALLOWLIST, never a denylist. Only the
fields named in `symbols_part()` are copied: make, model, description, notes,
dimensions, weight, voltage/current, I/O blocks and maker/retailer links. No
internal id (divId), no mnemonic, no block-symbol codes, no project/location
data, no pipeline or AI fields, no pricing, no vendor ids, no link to an
internal host. `audit()` then scans every written part for any of those and
fails the run if one got through.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve()
SRC = HERE.parents[1]
sys.path.insert(0, str(SRC))
from bim import connectors  # noqa: E402  (the canonical connector pass every writer runs)
from bim import part as P  # noqa: E402
from bim import twin  # noqa: E402  (the part and its IFC twin, both or neither)

REPO = HERE.parents[5]
THIN = REPO / "PODS" / "POD.THIN"
OS_BIM_PARTS = THIN / "OS" / "BIM" / "parts.json"
MAKERS_WORLD = THIN / "OS" / "system" / "makers.world.json"
EDITORS = THIN / "Softapps" / "EDITORS"
PANEL_VENDORS = EDITORS / "EDITORS.PanelBuddy" / "data" / "vendors"
MIC_BRANDS = THIN / "Softapps" / "DATABASE" / "DATABASE.Microphones.Like.audio" / "docs" / "data" / "brands"
LIBRARY = SRC / "library"

PRECEDENCE = ["edited", "os-bim", "device-editor", "blockbuddy", "symbols", "patch-panels", "microphones", "symbols-stub", "library"]
# THE LIBRARY IS ITS OWN LAST SOURCE. Device lists that moved here were deleted
# from where they lived (PanelBuddy/PatchPanel data/vendors, the Device
# editor's five), so the library is now the only copy of them: a re-run reads
# the existing library as the lowest layer and never drops a part no live
# source mentions. `--fresh` skips that layer (only saved edits survive).

# ---------------------------------------------------------------- makers ----
def _key(name):
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


class Makers:
    """Resolves every spelling of a maker onto one slug. makers.world.json's
    `aka` lists seed it; the rest are folded by a punctuation/case-free key and
    a short list of corporate suffixes."""
    SUFFIX = re.compile(r"\b(inc|llc|ltd|corp|corporation|co|gmbh|ag|sa|plc|limited|technologies|technology|manufacturing|associates|microphones|electronics|company)\b\.?", re.I)
    SPLIT = re.compile(r"\s*(?:/|\|)\s*")

    def __init__(self):
        self.by_key = {}
        self.records = {}
        if MAKERS_WORLD.is_file():
            for m in json.loads(MAKERS_WORLD.read_text("utf-8")).get("makers", []):
                slug = P.slug(m["name"])
                rec = {k: m[k] for k in ("name", "icon", "sector", "aka", "portal", "speaks", "oui") if m.get(k)}
                rec["id"] = slug
                self.records[slug] = rec
                for alias in [m["name"], m.get("id")] + list(m.get("aka") or []):
                    self._learn(alias, slug)
        # the house spellings the editors use for makers the census never met
        for alias, canon in {"Keysight": "Agilent Technologies", "Agilent": "Agilent Technologies",
                             "HP": "Hewlett-Packard", "Q-SYS": "QSC", "QSC Audio": "QSC",
                             "Netgear AV": "Netgear", "Crown Audio": "Crown"}.items():
            slug = self.by_key.get(_key(canon)) or P.slug(canon)
            self.records.setdefault(slug, {"id": slug, "name": canon})
            self._learn(alias, slug)
            self._learn(canon, slug)

    def _learn(self, alias, slug):
        if alias:
            self.by_key.setdefault(_key(alias), slug)
            self.by_key.setdefault(_key(self.SUFFIX.sub("", alias)), slug)

    def resolve(self, name):
        """(slug, display name) for a maker as a source spells it. "Keysight /
        Agilent" is one maker named twice: the first known half wins."""
        name = re.sub(r"\s+", " ", str(name or "").strip()) or "Unknown"
        candidates = [name] + self.SPLIT.split(name)
        for cand in candidates:
            for k in (_key(cand), _key(self.SUFFIX.sub("", cand))):
                if k and k in self.by_key:
                    slug = self.by_key[k]
                    return slug, self.records[slug]["name"]
        first = self.SPLIT.split(name)[0] or name
        slug = P.slug(first)
        rec = self.records.setdefault(slug, {"id": slug, "name": first})
        if self.score(first) > self.score(rec["name"]):
            rec["name"] = first  # a better spelling of a maker no census record names
        self._learn(name, slug)
        self._learn(first, slug)
        return slug, rec["name"]

    def score(self, name):
        """How well a spelling reads on a shop shelf: mixed case, no Inc./LLC."""
        return (not name.isupper()) * 2 + (not self.SUFFIX.search(name)) + (name[:1].isupper())

    def better(self, slug, name):
        rec = self.records.get(slug)
        if rec and "oui" not in rec and self.score(name) > self.score(rec["name"]):
            rec["name"] = name


# ------------------------------------------------------ classification ----
CLASS_RULES = [  # (regex over class/description words, category, class) — first hit wins
    (r"\bcatalyst\b|\bnexus\b|\bmeraki\b|\bfirepower\b|\bfirewall|\bmgig\b|\b\d+\s?-?\s?p(or)?t\b.*\b(ge|poe|gigabit|switch)|\bpoe\+?\b.*\bport|\bnetwork module|\bline card|wireless controller|access point|\bsfp(28|\+)?\b|\bqsfp|\b(10|25|40|100|400)g(be)?\b|\bgateway\b|\brouter\b", "Network", "Network"),
    (r"\bled\b.*\b(wall|cabinet|tile|panel|display)|\buhd\b|\b\d{3,4}\s?nits?\b|\bdiagonal\b|\bbrightness\b|\blandscape\b|\bportrait\b|\bvideo wall", "Video", "Display"),
    (r"\bheadset|\bspeakers?\b|\bearpiece|\bin-?ear|\bxlr\b|\baes(3|67|/ebu)?\b|\banalog audio|\baudio (interface|card|module|i/o)|\bmic(rophone)? (preamp|input)", "Audio", "Audio"),
    (r"\bsync\b|\bsmpte\b|\bgenlock|\btri-?level|\bblack ?burst|\btest ?signal generator|\bmaster clock|\btimecode", "Video", "Sync & Timing"),
    (r"\bpoe\b|\bethernet\b|\bwi-?fi\b|\bwireless lan|\bmesh\b|\bnetwork (switch|adapter|card)", "Network", "Network"),
    (r"\busb\b|\bdock(ing)?\b|\blaptop|\bdesktop\b|\bworkstation|\bmonitor arm|\bwebcam", "Computing", "Peripheral"),
    (r"\btouch ?(screen|panel)|\bremote control|\bcontrol (surface|panel|module|system)|\bbutton panel|\bkeypad", "Control", "Control"),
    (r"\bbodypack|\btransmitter|\breceiver|\bin-?ear\b|\biem\b|\bpsm\d|\bearphone|\bcartridge|\bwireless (mic|system|kit)|\bbeltpack", "Audio", "Wireless"),
    (r"\bmaster station|\bdoor station|\bintercom\b|\bpaging\b|\bhelp point", "Audio", "Communications"),
    (r"\bhandheld instrument|\banaly[sz]er\b|\bwaveform monitor|\btest set\b|\bmeter\b", "Test & Measurement", "Instrument"),
    (r"\bh\.?26[45]\b|\bdecode\b|\bsignage player|\bbrightsign\b|\bmedia player", "Video", "Player / Recorder"),
    (r"\bups\b|\boutlets?\b|\bpower (reboot|distribution|strip|module)|\bsurge\b", "Power", "Power"),
    (r"\bpatch cord|\bpatch cable|\bcable\b|\bcord\b|\bfiber\b|\bfibre\b|\bkeystone\b|\braceway|\bjumper\b|\bpigtail", "Accessories", "Cable"),
    (r"\bdesignation panel|\bconnector panel|\b\d+\s?ru\b.*\b(bnc|mtp|lc|sc|xlr|rj45|cat6)|\bsplitter\b|\bturret\b|\bwall ?plate|\bfloor ?box|\btrim plate", "Infrastructure", "Panel & Plate"),
    (r"\bcaster|\brods?\b|\badaptor|\bhandgrip|\bcart\b|\bmount(ing)? (kit|plate|arm)|\bmenu board|\bassembly\b", "Accessories", "Mount & Hardware"),
    (r"\bucs\b|\bserver\b|\briser\b|\bnvme\b|\bssd\b|\bsata\b|\bm\.2\b|\btpm\b|\bappliance\b|\bmlom\b|\bvic\b|\bcpu\b|\bdimm\b|\bram\b", "Computing", "Server & Parts"),
    (r"\b\d{2,5}\s?w\b.*\b(ac|dc|power)\b|\bpower (supply|module|cord|cable)|\bstack power|\bpsu\b|\bcharg(er|ing)\b|\bbatter(y|ies)\b", "Power", "Power"),
    (r"\bcabinet\b|\bdoor\b|\bracks?\b|\bshelf\b|\bblank(ing)? (panel|filler|module)|\bfiller\b", "Infrastructure", "Rack & Enclosure"),
    (r"\bpatch ?(panel|bay)\b|\bjackfield\b", "Infrastructure", "Patch Panel"),
    (r"\bmicrophone|\blavalier|\bmic\b|\bheadset mic", "Microphones", "Microphone"),
    (r"wireless (mic|receiver|system)|\breceiver\b.*wireless|\bantenna", "Audio", "Wireless"),
    (r"\boscilloscope|\bmultimeter|\bdmm\b|signal generator|function generator|spectrum analy|audio analy|power supply \(bench|\blcr\b|\bscope\b", "Test & Measurement", "Instrument"),
    (r"\bamplifier\b|\bamp\b", "Audio", "Amplifier"),
    (r"\bloudspeaker|\bspeaker\b|\bsubwoofer|\bmonitor speaker|line array", "Audio", "Loudspeaker"),
    (r"\bdsp\b|audio processor|\bmixer\b|mixing console|\bconsole\b", "Audio", "DSP / Mixer"),
    (r"stage ?box|\bi/o (box|frame)|audio interface|dante interface|\bdante\b", "Audio", "Audio I/O"),
    (r"network switch|\bswitch\b.*(gigabit|poe|managed|port)|\bethernet switch|\brouter\b.*network|\bwireless access point|\bfirewall", "Network", "Switch"),
    (r"\bsfp\b|transceiver|media converter", "Network", "Transceiver"),
    (r"\bdisplay\b|\bmonitor\b|\btv\b|\blcd\b|\boled\b|\bled wall|\bvideo wall|\bprojector|\bscreen\b", "Video", "Display"),
    (r"\bcamera|\bcamcorder|\blens\b|\bptz\b", "Video", "Camera"),
    (r"\bswitcher|\bmatrix\b|\bscaler|\bextender|\bencoder|\bdecoder|\bhdbaset|\bhdmi\b|\bsdi\b|video router|multiviewer|\bkvm\b", "Video", "Video Processing"),
    (r"touch ?panel|\bkeypad|control processor|\bcontroller\b|\bgpio\b|\brelay\b|\bsensor", "Control", "Control"),
    (r"\bpdu\b|power distribution|\bups\b|power supply|\bpsu\b|\bbattery|power conditioner|\bsurge", "Power", "Power"),
    (r"\bcomputer\b|\bpc\b|\bserver\b|\blaptop|\bmac mini|\bnuc\b|workstation|media player|streaming player|apple tv|chromecast", "Computing", "Computer"),
    (r"\brack\b|\bshelf\b|\bdrawer\b|\bblank panel|\bvent panel|\bfan\b|enclosure|wall ?box|floor ?box|\bbackbox|\bplate\b|\bconnector panel|\binsert\b", "Infrastructure", "Rack & Enclosure"),
    (r"video ?conferenc|collaboration|presentation system|teams rooms|zoom rooms|\bcodec\b", "Video", "Conferencing"),
    (r"blu-?ray|\bdvd\b|\bcd player|media player|\bplayer\b|\brecorder\b", "Video", "Player / Recorder"),
    (r"\blighting|\blight\b|\bfixture|\bsoftbox|\bfresnel|\bdmx\b|\bluminaire", "Video", "Lighting"),
    (r"\bmadi\b|\baes3\b|\bconverter|\binterface card|\bi/o card|\bnetworking card", "Audio", "Audio I/O"),
    (r"neckloop|assistive listening|infrared radiator|\bintercom|\bbeltpack|\binterpret", "Audio", "Communications"),
    (r"\blicen[cs]e\b|\bsoftware\b|\bsubscription", "Computing", "Software"),
    (r"\bkeyboard|\bmouse\b|\busb hub|\bhub\b|thunderbolt|\bpcie|\bprinter|\bstorage\b|\bnas\b|\bssd\b", "Computing", "Peripheral"),
    (r"\bfurniture|\bdesk\b|\btable\b|\bcredenza|\bpodium|\blectern", "Infrastructure", "Furniture"),
    (r"\bchassis|\bframe\b|\bcard cage", "Infrastructure", "Frame / Chassis"),
    (r"\btripod|\bpedestal|\bfluid head|\bdolly|\bjib\b", "Accessories", "Camera Support"),
    (r"\bmount\b|\bbracket|\bcable\b|\badapter\b|\bcase\b|\bkit\b|\bcover\b|\bclamp|\bpole\b|\bpipe\b|\bplate\b|\bbar\b", "Accessories", "Accessory"),
    # ROAD-3524: the words the last 442 "Other" parts use. Appended, so no part an
    # earlier rule classified moves; first hit still wins.
    (r"\bptp\b.*\bgrandmaster|\bgrandmaster|\buniversal clock|\bword ?clock", "Video", "Sync & Timing"),
    (r"\bequali[sz]er|\battenuator|\bcompressor\b|\blimiter\b", "Audio", "DSP / Mixer"),
    (r"\b(analog|digital|audio|mic|line) (input|output) card|\bi/o (expansion )?card|\bexpansion card|\binput card|\boutput card", "Audio", "Audio I/O"),
    (r"windowing processor|videowall processor|video ?wall processor|\bvideo processor|audio and video processor|\bndi\b|\bcapture system|\bvideo/audio processing", "Video", "Video Processing"),
    (r"\btally\b|\bir ports?\b|\bcontrol card|\bsiren|\bstrobe|\bcard reader|\bcredential|\biclass\b|\bseos\b|\bosdp\b|\baccess control", "Control", "Control"),
    (r"\billuminator|\bsoft panel|\bcanopy\b|\bcolorimeter|\bpattern generator", "Video", "Lighting"),
    (r"\bcrimp|\bextraction tool|\bremoval tool|\bhand tool|\b(tech |electronic )?level\b|\bpunch ?down tool|\btool\b", "Accessories", "Tool"),
    (r"\bwasher\b|\bscrew\b|\bstandoff|\bresistor|\bcontacts?\b|\bterminal\b.*\bhousing|\bfaceplate|\bdecorator", "Accessories", "Hardware & Components"),
    (r"\bconsole furniture|\bcountertop|\bcounter infill|\boverbridge|\bturret|\bstage (deck|skirt)|\bcurtain|\bdrape|\bdiffuser|\babsorber|\bacoustic (treatment|panel)", "Infrastructure", "Furniture"),
    (r"\bfilter\b|\breader\b|\bmemory card|\bflash card", "Accessories", "Accessory"),
    (r"\bservice\b|\bsupport\b.*\b(plan|contract)|\bexpenses?\b|\bimplementation|\btravel\b", "Computing", "Software"),
    (r"\bvoip\b|\btelephone|\bphone (interface|hybrid)|\bhybrid\b.*\bphone|\bpots\b", "Audio", "Communications"),
    (r"\bproj\b|\bprojectors?\b|\bdisplays\b|\bsignage\b", "Video", "Display"),
    (r"\bpan[ -]?tilt|\bmotion control|\bmoco\b|\brobotic (camera|head)|\bteleprompter", "Video", "Camera Support"),
    (r"\bchromebook|\bthinksmart|\bcompute\b|\bstream deck|\btablet\b|\bipad\b", "Computing", "Computer"),
    (r"\bexpan(der|sion) (box|device|module|frame|chassis)|\bmodular expander|\b\d+-port expansion", "Audio", "Audio I/O"),
    (r"\b(optics?|dante|madi|waves|processor|2110|i/o) (card|module|upgrade)|\bopengear|\bcolor transform", "Video", "Video Processing"),
    (r"\bacoustic(al)?\b.*\bpanel|\bacoustical absorption|\bbass trap|\bsound absorb", "Infrastructure", "Acoustic Treatment"),
    (r"\bomni\b|\bdbi\b|\bghz\b.*\b(antenna|omni|housing|bdc)", "Network", "Wireless"),
    (r"\bpersonnel lift|\bscissor lift|\belectric lift\b|\bscissor|\bcrate\b|\bpalleti[sz]e|\btrim\b|\bside panel|\bped(estal)? end|\bmillwork", "Infrastructure", "Furniture"),
    (r"\bsurface\b.*\b(console|optic|loop|io)|\bconsole surface|\bfader (pack|module)", "Audio", "DSP / Mixer"),
    (r"\breclocking|\bdistribution amp|\b\d?g? ?da\b|\brear module|\bsub-?module|\bm/e panel|\bme s series panel|\bswitcher panel|\bjoystick panel", "Video", "Video Processing"),
    (r"\bdetector|\bpir\b|\bmotion sensor|\brelease button|\btoggle switch|\bcontrol (box|interface)|\bdiscussion device|\bbase device|\bautomation system", "Control", "Control"),
    (r"\bhard drive|\bdisk\b|\bsolid state drive|\bsas\b.*\bdrive|\bhot-?plug", "Computing", "Server & Parts"),
    (r"\bstage platform|\bstair|\bstaging|\btruss\b|\badjustable leg|\bstage deck|\briser\b", "Infrastructure", "Staging & Truss"),
    (r"\b8p8c\b|\brj-?45\b.*\b(plug|connector|boot)|\bstrain relief|\blocking pins?\b|\bhex bolt|\bbolt\b|\blabel\b", "Accessories", "Hardware & Components"),
    (r"cable_|\bhdtv cable|\bsimplex\b|\bduplex\b.*\b(fiber|patch)|\bsc/ap", "Accessories", "Cable"),
    (r"\btxrx\b|\b10gbase|\b1310 ?nm|\b850 ?nm", "Network", "Transceiver"),
    (r"\btransformer\b|\bhum eliminator|\bisolation\b.*\baudio|\bmusic streamer|\bpreamp|\bimmersive mix", "Audio", "Audio"),
    (r"\bpixel driver|\bspot\b.*\b(jr|light)|\bhoneycomb|\bcolorsource", "Video", "Lighting"),
    (r"\bmultiswitch|\bpower inserter|\bbias-?t\b|\bsatellite", "Video", "RF & Satellite"),
    (r"\besim\b|\bdata overage|\bwarranty|\bapplication\b(?! process)|\bsoftware\b", "Computing", "Software"),
    (r"\bvent (system|panel)|\bcooling system|\baircleaner|\bair cleaner|\bpower drop", "Infrastructure", "Rack & Enclosure"),
    (r"\btime ?code|\btime zone clock|\bclock\b.*\bstyle|\btiming and reference|\breference generator", "Video", "Sync & Timing"),
    (r"\bdali\b|\bdimmer|\bdimming|\bbutton (inspire )?station|\bwall station|\bzone (mini )?panel|\bplug-?in station|\bmulti(verse)? node\b|\bhi-intensity leds", "Video", "Lighting"),
    (r"\bhydraport|\bmodero|\bwall panel\b|\bconnection port|\bcard interface|\bcresnet|\bir emitter|\bemitter probe|\bicon chips|\bzone expander|\bextension module|\binterface box", "Control", "Control"),
    (r"\bgraphics engine|\bgraphics card|\bmedia server|\bdisguise\b|\bvisual presenter|\bairmedia|\bdistribution unit|\bjpeg-?xs|\bst ?2110|\b\d+gbps analysis|\bdxl-tx|\btx-4k", "Video", "Video Processing"),
    (r"\bsourcecon|\bvenue\b|\bengine\b.*\b(e6l|venue)|\bremote i/o|\blivemix|\bcinema processor|\bmessaging processor|\baudio powering|\bdmi\b|\binterface\b.*\b(dante|madi|orange box)|\borange box", "Audio", "Audio I/O"),
    (r"\bhoist\b|\bgimbal|\bstabili[sz]er|\bpropeller|\bsafety tether|\btie down|\blegend overlays?|\bdummy module|\bblank\b.*\bmodule|\bmisc\b|\bparts\b", "Accessories", "Mount & Hardware"),
    (r"\b\d{2,3}a, ?120/208|\b\d+ ?a disconnect|\bpower pack|\bdisconnect\b|\bcompany switch|\bfeeder cable|\bdistro\b", "Power", "Power"),
    (r"\b\d+ ?tb\b|\bavpro\b|\bmemory\b", "Computing", "Server & Parts"),
    (r"\bgooseneck|\braklite|\bspotlight\b|\bled (strip|on-air|tape)|\bon-air sign|\bluminode", "Video", "Lighting"),
    (r"\bkeyboar|\bmx keys|\bmouse\b|\bcombo mk|\bstreaming device|\bmpi4\b|\b3d print|\bworkflow tools core|\bdevice servicer", "Computing", "Peripheral"),
    (r"\bsoundbar|\baudio streamer|\bheadphone", "Audio", "Audio"),
    (r"\bconferenc(e|ing) (unit|system)|\bdigital hybrid|\btwo-way radio|\bbase ?station|\bradio pack|\bscribe\b|\brally board|\btap (scheduler|ip|v2)|\broommate", "Audio", "Communications"),
    (r"\bgigacore|\b\d+t ?-?\d*g?\b.*\bswitch\b", "Network", "Switch"),
    (r"\baccessor(y|ies)\b|\bhardware\b|\brigging|\bchain\b|\bcupholder|\bbag\b|\bcarton|\bmud ring|\bsplice block|\bbarrel\b|\bconnector\b|\breceptacl|\bdry erase|\bprinted media|\bshelving|\bleg\b|\btrac(k|wall)?\b|\bwedge\b|\bdouble arm|\btransition\b.*\bbase", "Accessories", "Mount & Hardware"),
    (r"\bmanlift|\bfilmscreen|\bfideledy|\bmag screens", "Infrastructure", "Staging & Truss"),
    (r"\bps adpt|\bpower adapter", "Power", "Power"),
]
DEVICE_KIND = {  # the editors' own category words
    "audio dsp": ("Audio", "DSP / Mixer"), "network switch": ("Network", "Switch"), "video matrix": ("Video", "Video Processing"),
    "stage box": ("Audio", "Audio I/O"), "power amplifier": ("Audio", "Amplifier"), "wireless mic rx": ("Audio", "Wireless"),
    "audio interface": ("Audio", "Audio I/O"), "test instrument": ("Test & Measurement", "Instrument"),
    "source / player": ("Computing", "Media Player"), "studio monitor": ("Audio", "Loudspeaker"), "audio": ("Audio", None),
    "network": ("Network", None), "video": ("Video", None), "control": ("Control", None), "power": ("Power", None),
}


def classify(*texts):
    hay = " ".join(str(t or "") for t in texts).lower()
    for rx, cat, cls in CLASS_RULES:
        if re.search(rx, hay):
            return cat, cls
    return "Other", None


# --------------------------------------------------------------- ports ----
def domain_of(*texts):
    t = " ".join(str(x or "") for x in texts).lower()
    for rx, dom in [
        (r"\bpower|\bmains|\bac\b|iec|c1[34]|c20|nema|5-1[05]|powercon|\bdc\b|\bpsu|\bpwr", "power"),
        (r"\brf\b|antenna|\bsma\b|\bf-type", "rf"),
        (r"\bsync|word ?clock|\bptp\b|\bgenlock|\bref\b|\btri-level", "clock"),
        (r"\bmidi", "midi"),
        (r"\busb", "usb"),
        (r"rj45|ethernet|\blan\b|network|dante|aes67|q-lan|\bsfp|ethercon|\bpoe|fiber|\blc\b|\bsc\b|\bavb\b", "network"),
        (r"hdmi|\bsdi\b|12g|\bvideo|displayport|\bdp\b|\bdvi|\bvga|hd-?15|hd-?bnc|\bhdbaset|composite|component", "video"),
        (r"gpio|\bgpi|\bgpo|rs-?232|rs-?4[28][25]|serial|\bir\b|relay|tally|contact|\bdb-?9|\bd9|control|gpib|ieee-488", "control"),
        (r"audio|\bmic|\bline\b|xlr|\btrs\b|\bts\b|phoenix|euroblock|speakon|speaker|aes3|aes\/ebu|\bmadi|spdif|toslink|\brca\b|bantam|\btt\b|\bjack", "audio"),
    ]:
        if re.search(rx, t):
            return dom
    return "signal"


SIDE = {"in": "input", "input": "input", "i": "input", "out": "output", "output": "output", "o": "output",
        "bidi": "connection", "bidirectional": "connection", "bi-directional": "connection", "io": "connection",
        "connection": "connection", "conn": "connection", "supply": "supply", "pwr": "supply"}

# The seeds' connector short codes, spelled out. A code not listed passes through as written.
CONNECTOR = {
    "X3S": "XLR-3 F", "X3P": "XLR-3 M", "X3P/S": "XLR-3", "X4S": "XLR-4 F", "X4P": "XLR-4 M", "X5S": "XLR-5 F", "X5P": "XLR-5 M",
    "TB2": "Terminal Block 2-pin", "TB3": "Terminal Block 3-pin", "TB5": "Terminal Block 5-pin",
    "C14": "IEC C14", "IEC C14": "IEC C14", "C13": "IEC C13", "C20": "IEC C20", "C19": "IEC C19",
    "5-15P": "NEMA 5-15P", "5-15S": "NEMA 5-15R", "5-20S": "NEMA 5-20R", "5-20P": "NEMA 5-20P",
    "BNC12": "BNC (12G)", "BNC50": "BNC (50 Ω)", "HDBNC": "HD-BNC", "HDB12": "HD-BNC (12G)",
    "USBA": "USB-A", "USBB": "USB-B", "USBC": "USB-C", "USBA/B/C": "USB", "U3A": "USB 3 A", "U3A/B": "USB 3",
    "M-UB": "Micro USB-B", "MI-UB": "Mini USB-B", "M-UA/UB": "Micro USB",
    "M-TRS": "3.5 mm TRS", "M-TS": "3.5 mm TS", "TRS": "1/4\" TRS", "TRSP": "1/4\" TRS M", "TSS": "1/4\" TS",
    "DP": "DisplayPort", "DVI-D": "DVI-D", "HD15S": "HD-15 F (VGA)", "D9S": "DB-9 F", "D9P": "DB-9 M", "D25S": "DB-25 F",
    "LCS-D": "LC Duplex", "LCS-S": "LC Simplex", "SFPI": "SFP", "ECON": "etherCON", "SRJ45": "RJ45 (shielded)",
    "SPK4S": "speakON NL4 F", "SPK4P/S": "speakON NL4", "PC1S": "powerCON", "PC20GS": "powerCON 20 A (out)", "PC20BS": "powerCON 20 A (in)",
    "TOSS": "TOSLINK", "F": "F-type", "BAN2": "Banana (pair)", "PN110": "110 Punch-down", "CIR2S": "Circular 2-pin F",
    "CIR2P": "Circular 2-pin M", "CIR2P/S": "Circular 2-pin", "CIR1S": "Circular 1-pin F", "SPADE +": "Spade",
}


def connector_name(code):
    code = str(code or "").strip()
    if not code or code.upper() == "UNKNOWN":
        return None
    m = re.fullmatch(r"MPB(\d+)", code)
    if m:
        return f"Phoenix {int(m.group(1))}-pin"
    m = re.fullmatch(r"TB0?(\d+)", code)
    if m:
        return f"Terminal Block {int(m.group(1))}-pin"
    return CONNECTOR.get(code, code)


# --------------------------------------------------------------- links ----
INTERNAL_HOST = re.compile(r"diversified|azurewebsites|sharepoint|onedrive|\.local\b|localhost|127\.0\.0\.1|192\.168\.|\b10\.\d+\.|file:", re.I)
IMAGE_URL = re.compile(r"\.(jpe?g|png|webp|gif|svg)(\?|$)", re.I)


def public_url(url):
    url = str(url or "").strip()
    return url if url.startswith(("http://", "https://")) and not INTERNAL_HOST.search(url) else None


# ------------------------------------------------------------- sources ----
def os_bim(makers):
    if not OS_BIM_PARTS.is_file():
        return
    for p in json.loads(OS_BIM_PARTS.read_text("utf-8")).get("parts", []):
        slug, name = makers.resolve(p.get("manufacturer"))
        cat, cls = classify(p.get("class"), p.get("what"))
        if cat == "Other":
            cat = "Test & Measurement"
        yield {
            "maker": slug, "manufacturer": name, "model": p["model"], "name": p.get("name"),
            "description": p.get("what"), "category": cat, "class": p.get("class") or cls, "symbol": p.get("symbol"),
            "physical": {"rack_units": P.num(p.get("rack_units")), "depth_mm": P.num(p.get("depth_mm")),
                         "mount": "rack" if p.get("rack_units") else None},
            "ports": [prune_port({"group": x.get("terminal"), "terminal": x.get("terminal"), "side": x.get("side"),
                                  "domain": x.get("domain"), "connector": x.get("connector"), "signal": x.get("signal"),
                                  "count": x.get("count", 1), "face": x.get("face")}) for x in p.get("ports") or []],
            "media": {"product_page": public_url(p.get("shop_url")), "images": [{"view": "front", "url": u} for u in [public_url(p.get("image"))] if u],
                      "manuals": [{"type": t, "url": public_url(p.get(k))} for k, t in (("manual_url", "User Guide"), ("programming_guide_url", "Programming Guide")) if public_url(p.get(k))]},
            "ext": {"ifc": p.get("ifc")} if isinstance(p.get("ifc"), dict) else None,
            "aka": p.get("manufacturer_aka"), "note": p.get("source") or p.get("depth_source"),
        }


def prune_port(port):
    port["side"] = SIDE.get(str(port.get("side") or "").lower(), "input")
    if port.get("domain") not in P.DOMAINS:
        port["domain"] = domain_of(port.get("signal"), port.get("connector"), port.get("group"))
    try:
        port["count"] = max(1, int(port.get("count") or 1))
    except (TypeError, ValueError):
        port["count"] = 1
    return P.prune(port)


def node_export(module, name):
    """An editor's built-in list, read by importing its own ES module — so the
    importer can never drift from what the editor actually shipped."""
    script = f"import({json.dumps(module.as_uri())}).then(m=>process.stdout.write(JSON.stringify(m[{json.dumps(name)}])))"
    try:
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60, check=True).stdout
        return json.loads(out)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        print(f"  ! could not read {name} from {module}: {exc}", file=sys.stderr)
        return []


DEVICE_APP = EDITORS / "EDITORS.Device" / "js" / "deviceApp.js"
DEVICE_LIST = None   # retired: the editor's five now live only in the library (--device-list re-reads a copy)


def device_editor(makers):
    if not DEVICE_LIST or not Path(DEVICE_LIST).is_file():
        return
    cards = {c["id"]: c for c in node_export(DEVICE_APP, "EXPANSION_CARDS")}
    for d in node_export(Path(DEVICE_LIST), "DEFAULT_DEVICE_LIBRARY"):
        slug, name = makers.resolve(d.get("manufacturer"))
        cat, cls = DEVICE_KIND.get(str(d.get("category") or "").lower(), (None, None))
        c2, cls2 = classify(d.get("model"), d.get("category"))
        yield {
            # keyed by the part number — "Core 110f DSP" and "Core 110f" are one Core
            "maker": slug, "manufacturer": name, "model": d.get("partNumber") or d["model"], "part_number": d.get("partNumber"),
            "name": f"{name} {d['model']}", "category": cat or c2, "class": cls or cls2,
            "physical": {"rack_units": P.num(d.get("ru")), "depth_mm": P.num(d.get("depthMm")), "mount": "rack" if d.get("ru") else None},
            "power": {"watts": P.num(d.get("basePowerW")), "btu_hr": P.num(d.get("btuHr"))},
            "ports": [prune_port({"group": x.get("name"), "side": x.get("dir"), "connector": (x.get("type") or "").replace("-", " / ") if x.get("type") == "Phoenix-Euroblock" else x.get("type"),
                                  "signal": x.get("signal"), "count": x.get("count")}) for x in d.get("ports") or []],
            "slots": [P.prune({"slot": s.get("slotNumber"), "card": (cards.get(s.get("cardId")) or {}).get("name")}) for s in d.get("slots") or []],
        }


BLOCKBUDDY_LIST = None   # retired: Block Buddy's thirteen now live only in the library (--blockbuddy-list re-reads a copy)


def blockbuddy(makers):
    if not BLOCKBUDDY_LIST or not Path(BLOCKBUDDY_LIST).is_file():
        return
    for d in node_export(Path(BLOCKBUDDY_LIST), "BUILTIN_DEVICES"):
        slug, name = makers.resolve(d.get("make"))
        cat, cls = DEVICE_KIND.get(str(d.get("kind") or "").lower(), classify(d.get("kind"), d.get("displayName")))
        ru = re.match(r"\s*(\d+)\s*U", str(d.get("ru") or ""))
        yield {
            "maker": slug, "manufacturer": name, "model": d["model"], "name": d.get("displayName"),
            "category": cat, "class": cls,
            "physical": {"rack_units": int(ru.group(1)) if ru else None,
                         "mount": "half-rack" if "half" in str(d.get("ru") or "").lower() else ("rack" if ru else None)},
            "ports": [prune_port({"group": x.get("label"), "terminal": x.get("id"), "side": x.get("dir"),
                                  "connector": x.get("connector"), "signal": x.get("format"), "count": 1}) for x in d.get("ports") or []],
        }


def patch_panels(makers):
    if not PANEL_VENDORS.is_dir():
        return   # retired: the panels live only in the library now (--panel-vendors re-reads a copy)
    for f in sorted(PANEL_VENDORS.glob("*.json")):
        if f.name == "index.json":
            continue
        for row in json.loads(f.read_text("utf-8")):
            slug, name = makers.resolve(row.get("make"))
            ru = P.num(row.get("rackUnits"))
            makers.better(slug, row.get("make") or name)
            ext = {k: row[k] for k in ("make", "type", "portCount", "portPitchMm", "labelWindowHeightMm", "stripWidthMm", "datumMm", "retaining", "index") if k in row}
            yield {
                "maker": slug, "manufacturer": name, "model": row["model"],
                "description": f"{row.get('portCount')}-point {str(row.get('type') or '').lower()} patch panel, {row.get('rackUnits')}".strip(", "),
                "category": "Infrastructure", "class": "Patch Panel",
                "physical": {"rack_units": ru, "width_mm": P.num(row.get("widthMm")), "height_mm": P.num(row.get("heightMm")), "mount": "rack"},
                "ports": [prune_port({"group": f"{row.get('type') or 'Jack'} field", "side": "connection",
                                      "connector": row.get("type") or "Jack", "domain": "audio" if str(row.get("type")).lower() in ("jack", "tt", "bantam", "xlr") else None,
                                      "count": row.get("portCount") or 1})],
                "ext": {"patch_panel": ext},
            }


def _mm(value, unit):
    v = P.num(value)
    if v is None:
        return None
    unit = str(unit or "mm").lower()
    factor = {"mm": 1, "cm": 10, "m": 1000, "in": 25.4, "inch": 25.4, "inches": 25.4, "ft": 304.8}.get(unit)
    return round(v * factor, 2) if factor else None


def _kg(value, unit):
    v = P.num(value)
    if v is None:
        return None
    factor = {"kg": 1, "g": 0.001, "lb": 0.45359237, "lbs": 0.45359237, "oz": 0.0283495}.get(str(unit or "kg").lower())
    return round(v * factor, 3) if factor else None


def symbols_part(d, makers):
    """THE ALLOWLIST. Nothing reaches a part from a seed except through here."""
    t = (d.get("SUNK") or {}).get("transmuted_data") or {}
    pa = d.get("pr_argo") or {}
    dev = pa.get("device") or {}
    pp = t.get("physical_properties") or dev.get("physical_properties") or pa.get("physical_properties") or {}
    dims = pp.get("dimensions") or {}
    phys, ru = {}, None
    for axis in ("width", "height", "depth"):
        box = dims.get(axis) or {}
        if str(box.get("unit") or "").upper() == "RU":
            ru = P.num(box.get("value"))
            continue
        phys[axis + "_mm"] = _mm(box.get("value"), box.get("unit"))
    if not phys.get("depth_mm"):
        box = dims.get("tickness") or pp.get("tickness") or {}
        phys["depth_mm"] = _mm(box.get("value"), box.get("unit"))
    rack = (pp.get("rack_units") or {}).get("value") if isinstance(pp.get("rack_units"), dict) else None
    ru = ru or P.num(rack)
    text = " ".join(str(x or "") for x in (d.get("description"), t.get("notes"), dev.get("description")))
    if not ru:
        m = re.search(r"\b(\d{1,2})\s?(?:RU|U)\b(?!SB)", text)
        if m and re.search(r"rack", text, re.I):
            ru = int(m.group(1))
    if ru:
        phys["rack_units"] = int(ru)
        phys["mount"] = "rack"
    w = pp.get("weight") or {}
    phys["weight_kg"] = _kg(w.get("value"), w.get("unit"))
    pw = pp.get("power") or {}
    power = {"voltage_v": P.num((pw.get("voltage") or {}).get("value")),
             "current_a": P.num((pw.get("current") or {}).get("value")),
             "watts": P.num((pw.get("power") or {}).get("value"))}

    ports = []
    for block in pa.get("blocks") or []:
        bclass = str(block.get("block_class") or "").strip()
        for m in block.get("members") or []:
            conn = connector_name((m.get("connector") or {}).get("type"))
            labels = [str(x) for x in (m.get("ports") or []) if isinstance(x, (str, int))][:64]
            ports.append(prune_port({
                "group": str(m.get("label") or bclass or "PORT").strip(), "block": bclass.title() if bclass else None,
                "card": block.get("card_name"), "side": m.get("direction"), "connector": conn,
                # the port's own label and connector decide; the block class only breaks a tie
                "domain": (lambda d: d if d != "signal" else domain_of(bclass))(domain_of(m.get("label"), conn)), "count": (m.get("connector") or {}).get("count") or len(labels) or 1,
                "labels": labels if 1 < len(labels) <= 64 else None,
                "face": "front" if "FRONT" in bclass.upper() else ("rear" if "BACK" in bclass.upper() or "REAR" in bclass.upper() else None),
            }))

    res = t.get("resources") or dev.get("resources") or pa.get("resources") or {}
    images, links = [], []
    for view, url in (res.get("images") or {}).items() if isinstance(res.get("images"), dict) else []:
        url = public_url(url)
        if url:
            (images if IMAGE_URL.search(url) else links).append({"view": view.replace("_view", ""), "url": url})
    manuals = [{"type": str(m.get("type") or "Document")[:60], "url": public_url(m.get("url"))}
               for m in res.get("manuals") or [] if isinstance(m, dict) and public_url(m.get("url"))]
    product_page = public_url(res.get("product_page")) or next((l["url"] for l in links), None)

    slug, name = makers.resolve(d.get("manufacturer") or dev.get("manufacturer"))
    description = str(d.get("description") or "").strip()
    notes = str(t.get("notes") or dev.get("description") or "").strip()
    cat, cls = classify(description, notes, " ".join(p.get("block", "") for p in ports))
    return {
        "maker": slug, "manufacturer": name, "model": str(d.get("modelNumber") or dev.get("model") or "").strip(),
        "description": notes if len(notes) > len(description) else description,
        "category": cat, "class": cls, "physical": phys, "power": power, "ports": ports,
        "media": {"images": images, "manuals": manuals, "product_page": product_page},
    }


def symbols(makers, seeds):
    """(source, part) for every seed file. Two files describing one model
    (the corpus has 631 such pairs) fold into one part by id like any other overlap."""
    for f in sorted(glob.glob(os.path.join(seeds, "*", "*.json"))):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or not (d.get("modelNumber") or "").strip():
            continue
        enriched = bool(d.get("SUNK") or d.get("pr_argo"))
        yield ("symbols" if enriched else "symbols-stub"), symbols_part(d, makers)


def microphones(makers):
    for f in sorted(MIC_BRANDS.glob("*.json")):
        for key, m in json.loads(f.read_text("utf-8")).items():
            ident = m.get("identity") or {}
            if not ident.get("model"):
                continue
            cl = m.get("classification") or {}
            spec = m.get("specifications") or {}
            slug, name = makers.resolve(ident.get("manufacturer"))
            phys_s = spec.get("physical") or {}
            dw = spec.get("dimensions_weight") or {}
            ifaces = spec.get("interfaces") or [{"connector": c, "count": 1} for c in (spec.get("interface") or {}).get("connectors") or []]
            media = m.get("media") or {}
            photo = (media.get("primary_photo") or {})
            img = public_url(photo.get("full_url") or photo.get("thumb_url"))
            src = m.get("source") or {}
            cat, cls = ("Microphones", "Microphone") if cl.get("product_type", "microphone") == "microphone" else classify(cl.get("subtitle"), cl.get("kind"))
            content = m.get("content") or {}
            yield {
                "maker": slug, "manufacturer": name, "model": ident["model"], "name": ident.get("full_name"),
                "description": content.get("description_text") or cl.get("subtitle"), "category": cat,
                "class": cl.get("subtitle") or cls,
                "physical": {"weight_kg": _kg((phys_s.get("weight") or {}).get("grams") or dw.get("weight_g"), "g"),
                             "depth_mm": P.num((phys_s.get("length") or {}).get("mm") or dw.get("length_mm")),
                             "width_mm": P.num((phys_s.get("max_diameter") or {}).get("mm") or dw.get("max_diameter_mm"))},
                "ports": [prune_port({"group": "Output", "side": "output", "connector": i.get("connector"), "domain": "audio", "count": i.get("count") or 1})
                          for i in ifaces if isinstance(i, dict) and i.get("connector")],
                "media": {"images": [{"view": "front", "url": img}] if img else [], "product_page": public_url(src.get("permalink") or src.get("url"))},
                "ext": {"microphone": P.prune({
                    "transducer": cl.get("transducer_type"), "patterns": cl.get("pattern_icons"), "tags": cl.get("tags"),
                    "form_factor": cl.get("form_factor"), "tube": cl.get("is_tube"), "multipattern": cl.get("is_multipattern"),
                    "stereo": cl.get("is_stereo"), "release_year": content.get("release_year"),
                    "impedance_ohm": (spec.get("impedance") or {}).get("impedance_ohm"),
                    "max_spl_db": (spec.get("spl_noise") or {}).get("max_spl_db"),
                    "self_noise_db": (spec.get("spl_noise") or {}).get("self_noise_db"),
                    "phantom": (spec.get("power") or {}).get("requires_phantom_power"),
                })},
            }


# ------------------------------------------------------------ assembly ----
# A KEY with any of these names never belongs in a part, whatever its value.
FORBIDDEN_KEY = re.compile(r"div_?id|mne?u?monic|eq_blk|^io_|pr_argo|transmuted|project_category|item_?count|^_ai_|"
                           r"msrp|price|pricing|cost|vendor_?id|card_maker|api_url|location|sunk|blob|gather", re.I)
# A VALUE carrying any of these is an internal id, an internal host, or a price.
PRICE = r"\bmsrp\b|\bprice[sd]?\b|\bpricing\b|[$€£]\s?\d|\b\d+(?:\.\d\d)?\s?(?:usd|eur|gbp)\b|(?<!low[- ])\bcosts?\b(?![- ]effective)"
FORBIDDEN_VALUE = re.compile(r"\bDIV-[A-Z]?\d{5,}|diversified|azurewebsites|" + PRICE, re.I)
PRICE_RE = re.compile(PRICE, re.I)
# A line item that is a charge, not a device ("PIPE GRID ADDITIONAL COST").
CHARGE = re.compile(r"\b(additional cost|cost|price|fee|surcharge|labou?r|freight|shipping|service charge)\b", re.I)
INTERNAL_MAKER = re.compile(r"diversified", re.I)
# A seed that is a project's build or a quote's line item, not a product a
# catalogue sells: custom assemblies, quote packages, build tags (ONE005-…),
# DSI-numbered kits. They name projects and customers, so they never enter.
PROJECT_ITEM = re.compile(r"\bcustom\b|\bproject\b|\bquote[ds]?\b|\bDSI\b|\bONE\d{3}-|build tag|\btags?:", re.I)


def scrub(text):
    """Drop every sentence or bracket of a description that talks money."""
    if not isinstance(text, str) or not PRICE_RE.search(text):
        return text
    text = re.sub(r"\s*[\(\[][^\)\]]*(?:" + PRICE + r")[^\)\]]*[\)\]]", "", text, flags=re.I)
    kept = [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if not PRICE_RE.search(s)]
    return " ".join(kept).strip()


def audit(parts):
    """Fail loud if anything the allowlist was meant to keep out got in."""
    bad = []

    def walk(o, pid, hits):
        if isinstance(o, dict):
            for k, v in o.items():
                if FORBIDDEN_KEY.search(k):
                    hits.add("key:" + k)
                walk(v, pid, hits)
        elif isinstance(o, list):
            for v in o:
                walk(v, pid, hits)
        elif isinstance(o, str):
            hits.update("value:" + h if isinstance(h, str) else "value" for h in FORBIDDEN_VALUE.findall(o))

    for p in parts:
        hits = set()
        walk(p, p["id"], hits)
        if hits:
            bad.append((p["id"], sorted(hits)))
    return bad


def build(seeds=None, fresh=False):
    makers = Makers()
    found = defaultdict(dict)  # id -> source -> part
    counts = Counter()

    def take(source, raw):
        if not raw.get("model"):
            return
        if INTERNAL_MAKER.search(raw.get("manufacturer") or ""):
            counts["skipped: internal maker"] += 1
            return
        if CHARGE.search(raw["model"]) or CHARGE.search(raw.get("name") or ""):
            counts["skipped: charge line"] += 1
            return
        if source.startswith("symbols"):
            text = f"{raw['model']} {raw.get('description') or ''}".replace(raw.get("manufacturer") or "\0", "")
            if PROJECT_ITEM.search(text):
                counts["skipped: project/quote item"] += 1
                return
        for key in ("description", "name", "note"):
            if raw.get(key):
                raw[key] = scrub(raw[key])
        raw = P.prune(raw)
        raw["id"] = P.part_id(raw["maker"], raw["model"])
        raw["sources"] = [source]
        counts[source] += 1
        prev = found[raw["id"]].get(source)
        found[raw["id"]][source] = P.merge(prev, raw) if prev else raw

    if LIBRARY.is_dir():
        # the library's own makers first, so a run without some source spells them the same way
        for f in LIBRARY.glob("*/_maker.json"):
            rec = json.loads(f.read_text("utf-8"))
            makers.records.setdefault(f.parent.name, {**rec, "id": f.parent.name})
            for alias in [rec.get("name")] + list(rec.get("aka") or []):
                makers._learn(alias, f.parent.name)
        for f in LIBRARY.glob("*/*.bim.json"):
            p = json.loads(f.read_text("utf-8"))
            makers._learn(p.get("manufacturer"), p.get("maker"))
            for alias in p.get("aka") or []:
                makers._learn(alias, p.get("maker"))
            if "edited" in (p.get("sources") or []):
                found[p["id"]]["edited"] = p
                counts["edited"] += 1
            elif not fresh:
                found[p["id"]]["library"] = p
                counts["library"] += 1
    for raw in os_bim(makers):
        take("os-bim", raw)
    for raw in device_editor(makers):
        take("device-editor", raw)
    for raw in blockbuddy(makers):
        take("blockbuddy", raw)
    if seeds:
        for source, raw in symbols(makers, seeds):
            take(source, raw)
    for raw in patch_panels(makers):
        take("patch-panels", raw)
    for raw in microphones(makers):
        take("microphones", raw)

    parts = []
    names = {slug: rec["name"] for slug, rec in makers.records.items()}
    for pid, by_source in found.items():
        # The library layer ranks as the BEST source it was built from (a part the
        # retired Device editor declared keeps that rank over a live seed); on a
        # tie a live source goes first, so an improved mapping still lands.
        lib_rank = min((PRECEDENCE.index(x) for x in by_source.get("library", {}).get("sources", []) if x in PRECEDENCE),
                       default=PRECEDENCE.index("library"))
        order = sorted(by_source, key=lambda src: (lib_rank, 1) if src == "library" else (PRECEDENCE.index(src), 0))
        merged = by_source[order[0]]
        for source in order[1:]:
            merged = P.merge(merged, by_source[source])
        kept = [x for x in by_source.get("library", {}).get("sources", []) if x not in order]
        # canonical order (precedence), so a run with or without a source writes the same file
        rank = lambda x: PRECEDENCE.index(x) if x in PRECEDENCE else len(PRECEDENCE)
        merged["sources"] = sorted({x for x in order if x != "library"} | set(kept), key=lambda x: (rank(x), x))
        if "edited" not in order and merged.get("maker") in names:
            old_name = merged.get("manufacturer")
            merged["manufacturer"] = names[merged["maker"]]
            if merged.get("name", "").startswith(old_name or "\0"):
                merged["name"] = merged["manufacturer"] + merged["name"][len(old_name):]
        if "aka" in merged:
            merged["aka"] = sorted(set(merged["aka"]))
        parts.append(P.normalise(merged))
    parts = fold_spellings(parts, counts)
    by_maker_fallback(parts, counts)
    return parts, makers, counts


def by_maker_fallback(parts, counts, min_known=5, min_share=0.4):
    """A part no word classifies goes in the department most of its MAKER's
    classified parts sit in — when the maker has enough of them and one
    department clearly leads. Its class says so ("… (by maker)"): a guess from
    the maker, labelled as one, never a word the part itself said."""
    by = defaultdict(Counter)
    for p in parts:
        if p.get("category") and p["category"] != "Other":
            by[p["maker"]][p["category"]] += 1
    for p in parts:
        if p.get("category") != "Other" or "edited" in (p.get("sources") or []):
            continue
        c = by.get(p["maker"])
        if not c or sum(c.values()) < min_known:
            continue
        top, n = c.most_common(1)[0]
        if n / sum(c.values()) >= min_share:
            p["category"] = top
            p["class"] = f"{top} (by maker)"
            counts["classified by maker"] += 1


def _fold(model):
    return re.sub(r"[^a-z0-9]", "", str(model or "").lower())


def fold_spellings(parts, counts):
    """ONE MODEL, ONE PART. Within a maker, models that differ only by
    punctuation or spacing ('Core 110f' / 'CORE110F', Cisco's ordering
    suffixes 'CS-CAM-PTZ4K' / 'CS-CAM-PTZ4K=' / '++') are one product: they
    fold into the best-described part, and the other spellings are kept as
    `model_aka` so a search on any of them still finds it."""
    groups = defaultdict(list)
    for p in parts:
        groups[(p["maker"], _fold(p["model"]))].append(p)
    out = []
    for group in groups.values():
        if len(group) == 1:
            out.append(group[0])
            continue
        group.sort(key=lambda p: (
            "edited" not in (p.get("sources") or []),
            p.get("stage") != "declared",
            -sum(x.get("count", 1) for x in p.get("ports") or []),
            -len(p.get("sources") or []),
            len(re.sub(r"[A-Za-z0-9 ]", "", p["model"])),   # fewest stray symbols
            len(p["model"]),
            p["id"],
        ))
        best = group[0]
        for other in group[1:]:
            best = P.merge(best, {k: v for k, v in other.items() if k not in ("id", "model", "name", "schema", "stage")})
            counts["folded spellings"] += 1
        best["model_aka"] = sorted({o["model"] for o in group[1:] if o["model"] != best["model"]} | set(best.get("model_aka") or []))
        out.append(P.normalise(best))
    return out


DERIVED_SECTOR = re.compile(r"^.+ — \d+ of its \d+ parts? in the library$")
DEPARTMENT_ICON = {
    "Audio": "🎚️", "Microphones": "🎙️", "Video": "🎬", "Network": "🌐", "Control": "🕹️", "Power": "🔌",
    "Infrastructure": "🗄️", "Test & Measurement": "📈", "Computing": "💻", "Accessories": "🧰", "Concepts": "💡", "Other": "📦",
}


def write(parts, makers):
    keep = {p["maker"] for p in parts}
    tmp = LIBRARY.with_name("library.new")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    # A maker the census never described still gets a face on the shelf: the
    # department most of its parts sit in, as its sector and that department's icon.
    by_maker = defaultdict(Counter)
    for p in parts:
        by_maker[p["maker"]][p.get("category") or "Other"] += 1
    for slug in keep:
        (tmp / slug).mkdir()
        rec = dict(makers.records.get(slug) or {"id": slug, "name": slug})
        top, n = by_maker[slug].most_common(1)[0]
        total = sum(by_maker[slug].values())
        # A derived face is recomputed every run (its sector says "… in the library");
        # a curated one (makers.world) is never touched.
        if DERIVED_SECTOR.match(rec.get("sector") or "") or not rec.get("sector"):
            if not rec.get("sector") or rec.get("icon") in DEPARTMENT_ICON.values() or not rec.get("icon"):
                rec["icon"] = DEPARTMENT_ICON.get(top, "📦")
            rec["sector"] = f"{top} — {n} of its {total} part{'s' if total != 1 else ''} in the library"
        (tmp / slug / "_maker.json").write_text(json.dumps(P.prune(rec), indent=1, ensure_ascii=False) + "\n", "utf-8")
    for p in parts:   # every port connector as its canonical vocabulary id, the source's spelling kept beside it
        p = connectors.canonicalise(p)[0]   # (normalise ran it too; idempotent) written with its IFC twin (bim/twin.py), both or neither
        twin.write_part(p, tmp / p["maker"] / (p["id"].split("/", 1)[1] + ".bim.json"))
    # swap the folders' CONTENTS, keeping library/ itself (it is a git repo: .git and README stay)
    LIBRARY.mkdir(exist_ok=True)
    for child in LIBRARY.iterdir():
        if child.is_dir() and not child.name.startswith("."):
            shutil.rmtree(child)
    for child in tmp.iterdir():
        shutil.move(str(child), LIBRARY / child.name)
    tmp.rmdir()


def main():
    ap = argparse.ArgumentParser(description="Build the BIM library from every source in the tree.")
    ap.add_argument("--symbols", help="the Symbols seed corpus (a folder of <maker>/<file>.json)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="ignore the existing library (keeps only saved edits) — drops parts of retired sources")
    ap.add_argument("--panel-vendors", help="re-read a copy of the retired PanelBuddy data/vendors folder")
    ap.add_argument("--device-list", help="re-read a copy of the retired Device editor list (an ES module exporting DEFAULT_DEVICE_LIBRARY)")
    ap.add_argument("--blockbuddy-list", help="re-read a copy of Block Buddy's retired BUILTIN_DEVICES module")
    args = ap.parse_args()
    global PANEL_VENDORS, DEVICE_LIST, BLOCKBUDDY_LIST
    if args.blockbuddy_list:
        BLOCKBUDDY_LIST = str(Path(args.blockbuddy_list).resolve())
    if args.panel_vendors:
        PANEL_VENDORS = Path(args.panel_vendors).resolve()
    if args.device_list:
        DEVICE_LIST = str(Path(args.device_list).resolve())
    parts, makers, counts = build(args.symbols, args.fresh)
    bad = audit(parts)
    print("read:", dict(counts))
    print(f"parts: {len(parts)}  makers: {len({p['maker'] for p in parts})}  "
          f"declared: {sum(p['stage'] == 'declared' for p in parts)}  stub: {sum(p['stage'] == 'stub' for p in parts)}")
    print("by category:", dict(Counter(p.get("category") for p in parts).most_common()))
    print("merged from >1 source:", sum(len(p["sources"]) > 1 for p in parts))
    if bad:
        print(f"AUDIT FAILED — {len(bad)} part(s) carry internal fields:", file=sys.stderr)
        for pid, hits in bad[:20]:
            print(f"  {pid}: {hits}", file=sys.stderr)
        sys.exit(2)
    print("audit: clean — no internal ids, mnemonics, pricing, vendor ids or internal hosts")
    if not args.dry_run:
        write(parts, makers)
        print(f"wrote {LIBRARY}")


if __name__ == "__main__":
    main()
