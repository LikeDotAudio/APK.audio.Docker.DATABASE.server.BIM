# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE CANONICAL CONNECTOR PASS — one function, run by every writer of a .bim.json (ROAD-3580 step 1).

A port's `connector` is stored as the id (' / ' between a combo's ids) the closed vocabulary
(contracts/ifc/connectors.json, vendored in bim/data/) resolves its spelling to, and the spelling it
had is kept in `connector_as_declared` when it differs, so nothing the source said is lost. A
spelling the vocabulary cannot resolve is left exactly as it is and reported (part.warnings()).

The port's `domain` takes part: '3.5 mm male' is the TRS jack on an audio port and the APC-3.5
precision coaxial on an rf port (connectors.json `domain_aliases`). A row an earlier, domain-blind
pass already rewrote is re-read from its `connector_as_declared` on its domain, so that fix lands too.

part.normalise() runs `canonicalise()`, and every importer and Library.save (the PUT) normalise
before they write, so no writer can store a spelling the vocabulary knows. importers/canonical_connectors.py
is the same pass over a whole library on disk. Idempotent. Standard library only.
"""
from .data import ifc_vocab as V


def _ids(text, domain=None):
    return list(dict.fromkeys(h["id"] for h in V.resolve_connectors(text, domain)))


def canonical(text, domain=None):
    """The canonical id text for a connector spelling on a port of `domain`, or None when the
    vocabulary cannot resolve it (or when the ids would not resolve back to the same entries)."""
    if not isinstance(text, str) or not text.strip():
        return None
    ids = _ids(text, domain)
    if not ids:
        return None
    out = " / ".join(ids)
    # the stored ids must name the same entries whoever reads them, with or without the domain
    if _ids(out) != ids or _ids(out, domain) != ids:
        return None
    return out


def row_canonical(row):
    """The canonical connector text for one port row, or None when its spelling is unknown."""
    text = row.get("connector")
    dom = row.get("domain") if isinstance(row.get("domain"), str) else None
    new = canonical(text, dom)
    declared = row.get("connector_as_declared")
    if new is not None and dom and isinstance(declared, str) and declared.strip():
        blind, aware = canonical(declared), canonical(declared, dom)
        if aware and blind and aware != blind and new == blind:
            new = aware   # what a domain-blind pass made of the declared spelling, read on this port's domain
    return new


def canonicalise(part):
    """(part, [(row index, before, after)], [(row index, unresolved spelling)]). The part is a copy;
    only port rows whose connector changes are touched."""
    part = dict(part)
    changed, unresolved = [], []
    rows = part.get("ports")
    if not isinstance(rows, list):
        return part, changed, unresolved
    ports = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            ports.append(row)
            continue
        text = row.get("connector")
        if isinstance(text, str) and text.strip():
            new = row_canonical(row)
            if new is None:
                unresolved.append((i, text))
            elif new != text:
                row = dict(row, connector=new)
                if not row.get("connector_as_declared"):
                    row["connector_as_declared"] = text
                changed.append((i, text, new))
        ports.append(row)
    part["ports"] = ports
    return part, changed, unresolved


def report(part):
    """(not canonical: [(row index, spelling, canonical id text)], unknown: [(row index, spelling)])
    — what part.warnings() says about a part as given."""
    _, changed, unresolved = canonicalise(part) if isinstance(part, dict) else (None, [], [])
    return [(i, before, after) for i, before, after in changed], unresolved
