# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE COLLECTION: what this bench owns of the library (ROAD-3574).

The owner, 2026-11-06, after his trading-card site: "this collection view displays it
as an engineering and as a story book of various categories". A card is a BIM part,
and what you HAVE of it is counted two ways:

    bench   the bench's instances of the part (bench.py's sheet: one per box on the
            bench, a box drawn twice — same_box_as — counted once). In use.
    shelf   spares the owner counted in by hand (+1 / −1): owned, not on the bench.

    owned   = bench + shelf
    doubles = owned ≥ 2                       ("My Doubles")
    trade   = shelf > 0 — spares not in use   ("For Trade")
    missing = owned 0                         ("Missing")

THE SHELF IS A WRITE, and only through BIM's own 8150 (PUT /api/bim/collection/<maker>/<model>
{"shelf": n}), which the gateway guards with the bench credential; the library app's 8160 has no
write route at all. The shelf is the BENCH's: bench.json's `shelf` {part: n}, written by
Bench.set_shelf through the same _save as a patch, so every spare is an OCCURRENCE of its part's
type in bench.ifc (in the IfcGroup 'Shelf', outside the room: bench_ifc.py). `stamp()` moves on
every shelf write and every bench edit, so the library socket's watch (libraryapp.Hub) pushes
`changed {collection}` to every open page.
"""
import threading
from collections import Counter

SCHEMA = "apk.bim.collection/1"
CHIPS = ("all", "owned", "missing", "doubles", "trade")


class Collection:
    """What this bench owns of the library: its boxes (bench instances) and its shelf (spares)."""

    def __init__(self, library, bench):
        self.library = library
        self.bench = bench

    def bench_counts(self):
        """The bench's boxes per part: in use. A box drawn twice (same_box_as) is one box."""
        out = {}
        doc = getattr(self.bench, "doc", None) or {}
        lock = getattr(self.bench, "lock", None) or threading.RLock()
        with lock:
            for inst in doc.get("instances") or []:
                pid = str(inst.get("part") or "")
                if not pid or pid.startswith("unidentified/") or inst.get("same_box_as") or inst.get("kind") == "assumed":
                    continue
                out[pid] = out.get(pid, 0) + 1
        return out

    def counts(self):
        """{part id: {bench, shelf, owned}} for every part this bench owns any of."""
        bench = self.bench_counts()
        shelf = self.bench.shelf() if self.bench else {}
        return {pid: {"bench": bench.get(pid, 0), "shelf": shelf.get(pid, 0),
                      "owned": bench.get(pid, 0) + shelf.get(pid, 0)}
                for pid in set(bench) | set(shelf)}

    def stamp(self):
        """What the socket's watch compares: moves on a shelf write and on a bench edit."""
        shelf = self.bench.shelf() if self.bench else {}
        return tuple(sorted(self.bench_counts().items())), tuple(sorted(shelf.items()))

    def set_shelf(self, pid, shelf):
        """The shelf's count of `pid` (KeyError: no such part; ValueError: not 0…MAX_SHELF) → its counts."""
        self.bench.set_shelf(pid, shelf)
        return dict(self.counts().get(pid) or {"bench": 0, "shelf": 0, "owned": 0}, id=pid)

    def body(self):
        """GET /api/bim/collection: every part owned, with its counts (what a host reads)."""
        counts = self.counts()
        return {"schema": SCHEMA, "parts": len(counts), "units": sum(c["owned"] for c in counts.values()),
                "items": [dict(c, id=pid) for pid, c in sorted(counts.items())]}


# ---- the 🃏 Collection lens's aggregate (lenses.py view=collection) ----
def _owned_of(counts, pid):
    return counts.get(pid) or {"bench": 0, "shelf": 0, "owned": 0}


def own_keep(chip, c):
    return {"all": True, "owned": c["owned"] > 0, "missing": c["owned"] == 0,
            "doubles": c["owned"] >= 2, "trade": c["shelf"] > 0}.get(chip, True)


def collection_body(lib, hits, counts):
    """Completion over the result BEFORE a chip narrows it, so the bars stay the whole story."""
    tally = Counter()
    cats = {}
    names = {k: (v.get("name") or k) for k, v in lib.makers.items()}
    heat = {}
    for p in hits:
        c = _owned_of(counts, p["id"])
        tally["parts"] += 1
        tally["owned"] += c["owned"] > 0
        tally["units"] += c["owned"]
        tally["bench"] += c["bench"]
        tally["shelf"] += c["shelf"]
        tally["doubles"] += c["owned"] >= 2
        tally["trade"] += c["shelf"] > 0
        cat = cats.setdefault(p.get("category") or "Other", {"total": 0, "owned": 0, "seeded": 0, "makers": {}, "classes": {}})
        cat["total"] += 1
        cat["owned"] += c["owned"] > 0
        cat["seeded"] += p.get("stage") == "seeded"
        for key, bucket in (("makers", p.get("maker") or ""), ("classes", p.get("class") or "(none)")):
            row = cat[key].setdefault(bucket, [0, 0])
            row[0] += 1
            row[1] += c["owned"] > 0
        h = heat.setdefault(p.get("maker") or "", Counter())
        h["declared" if p.get("stage") == "declared" else "seeded"] += 1
        h["owned"] += c["owned"] > 0
    out_cats = []
    for name in sorted(cats, key=lambda k: (-cats[k]["total"], k)):
        cat = cats[name]
        rank = lambda rows: sorted(rows.items(), key=lambda kv: (-kv[1][1], -kv[1][0], kv[0]))
        out_cats.append({"category": name, "total": cat["total"], "owned": cat["owned"], "seeded": cat["seeded"],
                         "makers": [{"maker": m, "label": names.get(m, m), "total": t, "owned": o} for m, (t, o) in rank(cat["makers"])[:12]],
                         "makers_total": len(cat["makers"]),
                         "classes": [{"class": k, "total": t, "owned": o} for k, (t, o) in rank(cat["classes"])[:24]],
                         "classes_total": len(cat["classes"])})
    heat_rows = sorted(heat.items(), key=lambda kv: (-kv[1]["owned"], -(kv[1]["declared"] + kv[1]["seeded"]), kv[0]))[:48]
    return {"parts": tally["parts"], "owned": tally["owned"], "units": tally["units"], "bench": tally["bench"],
            "shelf": tally["shelf"],
            "chips": {"all": tally["parts"], "owned": tally["owned"], "missing": tally["parts"] - tally["owned"],
                      "doubles": tally["doubles"], "trade": tally["trade"]},
            "team_needs": "hidden: BIM knows one collector, this bench — Team Needs waits for other collectors",
            "categories": out_cats,
            "heat": [{"maker": k, "label": names.get(k, k), "declared": v["declared"], "seeded": v["seeded"], "owned": v["owned"]}
                     for k, v in heat_rows]}


