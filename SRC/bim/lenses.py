# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE LIBRARY'S LENSES, ANSWERED HERE (ROAD-3573).

The owner, 2026-11-06: "I would like a few different ways to view the library… lenses".
Every lens is another view of THE SAME FILTERED RESULT — the words, the filter drawer's
facets, the stage, one page — so this file never searches: it takes store.library_query's
whole hit list and shapes it for a lens. Aggregates are counted over the whole result
here, never in the page.

    GET /api/bim/search?…&view=<lens>[&ids=a,b]

    view=blocks       (default) the page as the CAD draws it (part.block) — unchanged
    view=table        the page as rows: ports in / out / control / power, RU, watts,
                      connectors, panel, protocols                   (rich rows)
    view=cards        the same rows; a card shows media, key specs, a seeded badge
    view=connectors   + matrix: the result's connector types (columns, with parts and
                      ports over the whole result); each row its count per type
    view=rack         + rack: racked / not, RU in all, count per height
    view=compare      ids=a,b[,c,d]: those 2–4 parts, ports as rows aligned by
                      side · domain · connector (the search is not used)
    view=quality      + quality: per field declared / seeded / missing over the result,
                      and a heat strip per maker (how much of each field it fills)

    sort=catalog|ru                        besides store's model|maker|ports|recent

    view=collection   🃏 (ROAD-3574) + collection: what the bench owns (collection.py) — owned /
                      units / bench / shelf, the chips' counts, each category's completion with its
                      makers and classes, a seeded-vs-declared heat row per maker — over the result
                      BEFORE own= narrows it; rows rich + bench / shelf / owned, owned first
                      own=all|owned|discovered|library|missing|doubles|trade   the chip (Team Needs is no chip: one collector)
"""
from collections import Counter

from . import part as P

VIEWS = ("blocks", "table", "cards", "connectors", "rack", "compare", "quality", "collection")

# what a part can say about itself — the Data quality lens's rows (ROAD-3573): key, the letter the
# snapshot's `has` carries for it (apk-bim-library.js QUALITY), label, test
QUALITY = (
    ("ports", "p", "Ports", lambda p: bool(p.get("ports"))),
    ("connectors", "c", "Connector on every port", lambda p: bool(p.get("ports")) and all(x.get("connector") for x in p["ports"])),
    ("signal", "s", "Signal named", lambda p: any(x.get("signal") for x in p.get("ports") or [])),
    ("rack_units", "r", "Rack units", lambda p: bool((p.get("physical") or {}).get("rack_units"))),
    ("size", "z", "Width × height", lambda p: bool((p.get("physical") or {}).get("width_mm") and (p.get("physical") or {}).get("height_mm"))),
    ("depth", "d", "Depth", lambda p: bool((p.get("physical") or {}).get("depth_mm"))),
    ("weight", "g", "Weight", lambda p: bool((p.get("physical") or {}).get("weight_kg"))),
    ("power", "w", "Power (W)", lambda p: bool((p.get("power") or {}).get("watts"))),
    ("image", "i", "Image", lambda p: bool((p.get("media") or {}).get("images"))),
    ("panel", "n", "Front panel", lambda p: bool(p.get("panel"))),
    ("protocols", "o", "Protocols", lambda p: bool((p.get("protocols") or {}).get("speaks"))),
    ("description", "t", "Description", lambda p: bool(p.get("description"))),
    ("class", "k", "Class", lambda p: bool(p.get("class"))),
)


def side_of(x):
    return ("power" if x.get("domain") == "power" or x.get("side") == "supply" else
            "control" if x.get("domain") == "control" else
            "in" if x.get("side") == "input" else "out")


def rich(lib, p, ports=False):
    """A part as the Table, Cards, Connectors, Rack and Compare lenses show it."""
    out = P.block(p)
    if not ports:
        out.pop("ports", None)
    sides, conn = Counter(), Counter()
    for x in p.get("ports") or []:
        n = max(1, int(x.get("count") or 1))
        sides[side_of(x)] += n
        if x.get("connector"):
            conn[x["connector"]] += n
    phys = p.get("physical") or {}
    images = (p.get("media") or {}).get("images") or []
    speaks = [s.get("part") for s in ((p.get("protocols") or {}).get("speaks") or []) if isinstance(s, dict) and s.get("part")]
    out.update(
        ports_total=sum(sides.values()), sides={k: sides.get(k, 0) for k in ("in", "out", "control", "power")},
        connectors=dict(conn.most_common()), rack_units=phys.get("rack_units"),
        width_mm=phys.get("width_mm"), height_mm=phys.get("height_mm"), depth_mm=phys.get("depth_mm"),
        watts=(p.get("power") or {}).get("watts"), panel=bool(p.get("panel")), protocols=speaks,
        image=(images[0].get("url") if images and isinstance(images[0], dict) else None),
        description=(p.get("description") or "")[:240])
    if ports:
        out["ports"] = [{k: x[k] for k in ("group", "terminal", "side", "domain", "count", "connector", "signal")
                         if x.get(k) not in (None, "", [])} for x in p.get("ports") or []]
    return {k: v for k, v in out.items() if v not in (None, "", [], {})}


def sort_hits(lib, hits, sort):
    if sort == "catalog":
        hits.sort(key=lambda p: ((p.get("category") or "Other"), (p.get("class") or "~").lower(), (p.get("model") or "").lower()))
    elif sort == "ru":
        hits.sort(key=lambda p: (-((p.get("physical") or {}).get("rack_units") or 0), (p.get("model") or "").lower()))
    return hits


def connectors_body(lib, hits, page_parts):
    parts, ports = Counter(), Counter()
    for p in hits:
        seen = set()
        for x in p.get("ports") or []:
            c = x.get("connector")
            if c:
                ports[c] += max(1, int(x.get("count") or 1))
                seen.add(c)
        parts.update(seen)
    top = [c for c, _ in parts.most_common(40)]
    return {"columns": [{"connector": c, "parts": parts[c], "ports": ports[c]} for c in top],
            "types": len(parts), "without": sum(1 for p in hits if not any(x.get("connector") for x in p.get("ports") or []))}


def rack_body(lib, hits):
    by = Counter()
    for p in hits:
        ru = (p.get("physical") or {}).get("rack_units")
        if ru:
            by[ru] += 1
    return {"racked": sum(by.values()), "unracked": len(hits) - sum(by.values()),
            "ru_total": round(sum(k * n for k, n in by.items()), 1),
            "by_ru": [{"ru": k, "count": n} for k, n in sorted(by.items(), key=lambda kv: -kv[0])]}


def quality_body(lib, hits):
    rows = []
    for key, _, label, has in QUALITY:
        d = s = 0
        for p in hits:
            if has(p):
                if p.get("stage") == "seeded":
                    s += 1
                else:
                    d += 1
        rows.append({"field": key, "label": label, "declared": d, "seeded": s, "missing": len(hits) - d - s})
    makers = {}
    for p in hits:
        m = makers.setdefault(p.get("maker") or "", {"total": 0, "seeded": 0, "fill": Counter()})
        m["total"] += 1
        m["seeded"] += p.get("stage") == "seeded"
        for key, _, _, has in QUALITY:
            if has(p):
                m["fill"][key] += 1
    names = {k: (v.get("name") or k) for k, v in lib.makers.items()}
    strip = sorted(makers.items(), key=lambda kv: (-kv[1]["total"], kv[0]))[:60]
    return {"fields": rows, "total": len(hits), "makers_total": len(makers),
            "makers": [{"maker": k, "label": names.get(k, k), "total": v["total"], "seeded": v["seeded"],
                        "fill": {key: round(v["fill"][key] / v["total"], 3) for key, _, _, _ in QUALITY}}
                       for k, v in strip]}


def search(lib, q="", filters=None, stages=None, page=1, per=60, sort="model", view="blocks", ids=None, exclude=None,
           collection=None, own="all"):
    """THE ONE QUERY, shaped for a lens. → the body of GET /api/bim/search."""
    view = view if view in VIEWS else "blocks"
    per = max(1, min(int(per), 500))
    page = max(1, int(page))
    if view == "compare":
        picked = [lib.get(i) for i in (ids or [])[:4]]
        picked = [p for p in picked if p]
        return {"query": {"view": view, "ids": [p["id"] for p in picked]}, "view": view, "total": len(picked), "page": 1,
                "per": max(1, len(picked)), "pages": 1, "facets": {},
                "parts": [rich(lib, p, ports=True) for p in picked]}
    store_sort = sort if sort in lib.SORTS_LIBRARY else "model"
    r = lib.library_query(q, filters, stages, 1, 1, store_sort, exclude)
    hits = r.pop("_all")
    agg = {}
    if view == "connectors":
        agg["matrix"] = connectors_body(lib, hits, None)
    elif view == "rack":
        agg["rack"] = rack_body(lib, hits)
    elif view == "quality":
        agg["quality"] = quality_body(lib, hits)
    counts = None
    if view == "collection":
        from . import collection as C
        counts = collection.counts() if collection else {}
        agg["collection"] = C.collection_body(lib, hits, counts)
        if not collection:
            agg["collection"]["offline"] = "no bench here: nothing is owned"
        own = own if own in C.CHIPS else "all"
        agg["collection"]["own"] = own
        hits = [p for p in hits if C.own_keep(own, C._owned_of(counts, p["id"]))]
        sort_hits(lib, hits, "catalog")
        hits.sort(key=lambda p: C.TIERS.index(C._owned_of(counts, p["id"])["tier"]))   # owned, discovered, library; catalogue order kept
    else:
        sort_hits(lib, hits, sort)
    total = len(hits)
    page_parts = hits[(page - 1) * per: page * per]
    parts = [P.block(p) for p in page_parts] if view == "blocks" else [rich(lib, p) for p in page_parts]
    if counts is not None:
        for row in parts:
            row.update({k: v for k, v in (counts.get(row["id"]) or {}).items()})
    r["query"].update(view=view, sort=sort)
    r.update(view=view, total=total, page=page, per=per, pages=max(1, -(-total // per)), parts=parts, **agg)
    return r


def snapshot_record(lib, p, hay=None):
    """A part as the published snapshot carries it (build_os_manifests.py → OS/system/bim/library/):
    part.block, plus what the offline lenses and search need — each port's connector, `ru`, `w`
    (watts), `image`, `has` (one QUALITY letter per field it fills) and `hay`: the words the live
    index searches (aliases, part number, description, ports' connector · signal · group) that
    the block's own names do not already hold, so an offline search finds what a live one does
    (ROAD-3578: 'keysight 344' found 9 offline against 15 live)."""
    out = P.block(p)
    if out.get("ports"):
        src = [x for x in p.get("ports") or []]
        for row, x in zip(out["ports"], src):
            if x.get("connector"):
                row["connector"] = x["connector"]
    phys = p.get("physical") or {}
    if phys.get("rack_units"):
        out["ru"] = phys["rack_units"]
    if (p.get("power") or {}).get("watts"):
        out["w"] = p["power"]["watts"]
    images = (p.get("media") or {}).get("images") or []
    if images and isinstance(images[0], dict) and images[0].get("url"):
        out["image"] = images[0]["url"]
    has = "".join(code for _, code, _, test in QUALITY if test(p))
    if has:
        out["has"] = has
    names = " ".join(str(p.get(k) or "") for k in ("id", "manufacturer", "model", "name", "class", "category")).lower()
    extra = [w for w in dict.fromkeys(lib.hay.get(p["id"], "").split()) if w not in names]
    if extra:
        if hay is None:
            out["hay"] = " ".join(extra)
        else:                       # kept apart: <category>.hay.json, read only for a search
            hay[p["id"]] = " ".join(extra)
    return out
