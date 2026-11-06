# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""What a port CARRIES, read off its own words (ROAD-3580 step 2). Standard library only.

contracts/ifc/signal-formats.json (vendored in bim/data/ifc/) is the closed list of stream words: each
format has an id, a slot and the SystemType of the port that carries it. A port row names one when

  * an item of its `protocols` list, or
  * one list item of its `signal` text (split on / , ; | + &), or
  * its whole `group`

is EXACTLY a format's id or one of its `aliases` — case and white space aside, nothing else. Free prose
("64 ch Network Audio Dante (2x 2 RJ45)", "LXI-C, sockets and VXI-11") is never searched for words:
a guess would put a protocol on a port that the maker did not say carries it.

Where the word goes (the file's own rule):
  slot Protocols                    -> Pset_DistributionPortTypeCable.Protocols (IfcIdentifier list), and only
                                       on a port whose SystemType is the format's (a DATA port for Dante,
                                       AUDIOVISUAL for ST 337) — 'SAP' on a video port is not the protocol;
  slots Codec / Container / MediaFormat -> APK_Signal.<slot> (IFC4X3 has no word for them);
  slot Logic                        -> nothing: a Logic word types a CAD dataflow node, not a physical port.

A port's explicit `protocols` list is its own statement and is written as it is (ifc.py); these words are
DERIVED, so ifc_read.py does not read them back into the part.
"""
import re
from functools import lru_cache

from .data import ifc_vocab as V

SIGNAL_SLOTS = ("Codec", "Container", "MediaFormat")   # APK_Signal properties filled from a port's words
_ITEMS = re.compile(r"\s*[/,;|+&]\s*")
_WS = re.compile(r"\s+")


def _key(text):
    return _WS.sub("", str(text)).upper()


@lru_cache(maxsize=1)
def _index():
    """{normalised id or alias: format}; a word two formats claim names neither."""
    out, clash = {}, set()
    for f in V.signal_formats()["formats"]:
        for word in [f["id"]] + [a for a in (f.get("aliases") or []) if isinstance(a, str)]:
            k = _key(word)
            if not k:
                continue
            if k in out and out[k]["id"] != f["id"]:
                clash.add(k)
            out.setdefault(k, f)
    for k in clash:
        out.pop(k)
    return out


def resolve(word):
    """The format a word is exactly (id or alias, case and spaces aside), else None."""
    if not isinstance(word, str) or not word.strip():
        return None
    return _index().get(_key(word))


def _words(row):
    out = []
    if isinstance(row.get("protocols"), list):
        out += [p for p in row["protocols"] if isinstance(p, str)]
    if isinstance(row.get("signal"), str):
        out += [x for x in _ITEMS.split(row["signal"].strip()) if x]
    if isinstance(row.get("group"), str):
        out.append(row["group"].strip())
    return out


def port_system(row):
    """The SystemType ifc.py writes for a row's (non-earthing) ports."""
    m = V.mapping()["port"]["system"]
    dom = row.get("domain", "signal")
    return m.get(dom, "SIGNAL") if dom in m else "SIGNAL"


def formats(row, system=None):
    """{"Protocols": [ids], "Codec": [...], "Container": [...], "MediaFormat": [...]} a row names, each list
    in the order its words come (only the slots with a word). `system` is the port's SystemType
    (default: the row's domain's)."""
    system = system or port_system(row)
    out = {}
    if system in ("ELECTRICAL", "EARTHING"):
        return out
    for word in _words(row):
        f = resolve(word)
        if not f:
            continue
        slot = f["slot"]
        if slot == "Protocols":
            if f.get("SystemType") != system:
                continue
        elif slot not in SIGNAL_SLOTS:
            continue
        ids = out.setdefault(slot, [])
        if f["id"] not in ids:
            ids.append(f["id"])
    return out


def protocols(row, system=None):
    """Pset_DistributionPortTypeCable.Protocols for a row: its explicit list as said, else the format ids
    its words name (None when neither)."""
    if isinstance(row.get("protocols"), list):
        said = [p for p in row["protocols"] if isinstance(p, str) and p.strip()]
        return said or None
    return formats(row, system).get("Protocols") or None


def derived_protocols(row, system=None):
    """The Protocols ifc.py would write for the row WITHOUT its explicit list (what the reader drops)."""
    return formats({k: v for k, v in row.items() if k != "protocols"}, system).get("Protocols") or None


def signal_props(row, system=None):
    """APK_Signal (name, value) pairs for a row (empty when it names no codec, container or media format)."""
    f = formats({k: v for k, v in row.items() if k != "protocols"}, system)
    return [(slot, f[slot]) for slot in SIGNAL_SLOTS if f.get(slot)]
