# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE LIBRARY ON DISK, AND THE INDEX OVER IT.

    library/<maker>/_maker.json          who the maker is (name, aka, icon, sector, portal)
    library/<maker>/<model>.bim.json     one part (see part.py)

The disk is the truth. The index is rebuilt from it at start and patched on
every write this process makes, so a save is visible to the next request. A
file edited by hand (or by `git pull`) is picked up by `reload()` — the server
calls it when the library's SIGNATURE moves: the count, newest mtime and total size
of the files inside every maker folder (ROAD-3562). A folder's own mtime is not
enough: an in-place edit never moves it. The signature is taken at most once every
APK_BIM_RELOAD_SECS (default 2) so a burst of requests costs one scan.
"""
import json
import os
import threading
import time
from collections import Counter
from pathlib import Path

from . import part as P
from . import twin
from .data import ifc_vocab


def non_physical_categories():
    """The categories whose IFC mapping writes no type (contracts/ifc/mapping.json, vendored
    as bim/data/ifc/mapping.json: `entity: null` — Concepts today). `physical=1` on a search
    leaves these out (ROAD-3604); a category the mapping does not name is physical (Other's rule)."""
    return {name for name, rule in (ifc_vocab.mapping().get("categories") or {}).items()
            if isinstance(rule, dict) and not rule.get("entity")}


def is_physical_category(category):
    return (category or "Other") not in non_physical_categories()

MAKER_FILE = "_maker.json"
SUFFIX = ".bim.json"


class Library:
    def __init__(self, root):
        self.root = Path(root)
        self.lock = threading.RLock()
        self.parts = {}
        self.makers = {}
        self.hay = {}
        self.sig = None
        self.checked = 0.0
        self.every = float(os.environ.get("APK_BIM_RELOAD_SECS", "2"))
        self.reload()

    # ---- loading ---------------------------------------------------------
    def _signature(self):
        """(files, newest mtime_ns, total bytes) over every maker folder's JSON files —
        moved by an in-place edit, an added or removed file, and a git pull alike."""
        count = newest = size = 0
        try:
            for maker in os.scandir(self.root):
                if not maker.is_dir() or maker.name.startswith("."):
                    continue
                for f in os.scandir(maker.path):
                    if f.name.endswith(".json"):
                        st = f.stat()
                        count, newest, size = count + 1, max(newest, st.st_mtime_ns), size + st.st_size
        except FileNotFoundError:
            pass
        return count, newest, size

    def maybe_reload(self):
        now = time.monotonic()
        if now - self.checked < self.every:
            return
        self.checked = now
        if self._signature() != self.sig:
            self.reload()

    def reload(self):
        parts, makers = {}, {}
        if self.root.is_dir():
            for maker_dir in sorted(p for p in self.root.iterdir() if p.is_dir() and not p.name.startswith(".")):
                maker_file = maker_dir / MAKER_FILE
                if maker_file.is_file():
                    try:
                        makers[maker_dir.name] = json.loads(maker_file.read_text("utf-8"))
                    except ValueError:
                        pass
                for f in maker_dir.glob("*" + SUFFIX):
                    try:
                        part = json.loads(f.read_text("utf-8"))
                    except ValueError:
                        continue
                    parts[part.get("id") or f"{maker_dir.name}/{f.name[:-len(SUFFIX)]}"] = part
        # what a part holds of its panel / protocols / roles is checked on load (ROAD-3565):
        # a part that fails keeps loading — the library is the truth — and is counted and named
        invalid = {pid: P.problems(p) for pid, p in parts.items() if p.get("panel") or p.get("protocols") or p.get("roles")}
        invalid = {pid: errs for pid, errs in invalid.items() if errs}
        with self.lock:
            self.invalid = invalid
            self.parts, self.makers = parts, makers
            self.hay = {pid: self._haystack(p) for pid, p in parts.items()}
            P.set_connector_guesses(P.connector_guesses(parts.values()))   # a port's best-guess plug (part.block)
            self.sig = self._signature()

    @staticmethod
    def _haystack(part):
        bits = [part.get(k) or "" for k in ("id", "manufacturer", "model", "part_number", "name", "description", "class", "category")]
        bits += part.get("aka") or []
        bits += part.get("model_aka") or []
        bits += [f"{p.get('connector', '')} {p.get('signal', '')} {p.get('group', '')}" for p in part.get("ports") or []]
        return " ".join(str(b) for b in bits).lower()

    # ---- reading ---------------------------------------------------------
    def get(self, pid):
        return self.parts.get(pid)

    def maker(self, slug):
        return self.makers.get(slug)

    def _match(self, pid, part, f):
        if f.get("q"):
            hay = self.hay.get(pid, "")
            if not all(word in hay for word in f["q"].lower().split()):
                return False
        if f.get("id") and pid not in f["id"]:
            return False
        if f.get("source") and not set(f["source"]) & set(part.get("sources") or []):
            return False
        for key in ("maker", "category", "class", "stage"):
            if f.get(key) and (part.get(key) or "") not in f[key]:
                return False
        # ROAD-3604: what a host leaves out — exclude_category=… and physical=1
        if f.get("exclude_category") and (part.get("category") or "Other") in f["exclude_category"]:
            return False
        if f.get("physical") and not is_physical_category(part.get("category")):
            return False
        if f.get("connector"):
            have = {p.get("connector") for p in part.get("ports") or []}
            if not set(f["connector"]) & have:
                return False
        if f.get("ru"):
            ru = (part.get("physical") or {}).get("rack_units")
            if str(ru) not in f["ru"]:
                return False
        if f.get("has_image") and not (part.get("media") or {}).get("images"):
            return False
        if f.get("has_ports") and not part.get("ports"):
            return False
        if f.get("rack") and not (part.get("physical") or {}).get("rack_units"):
            return False
        return True

    SORTS = {
        "name": lambda p: ((p.get("manufacturer") or "").lower(), (p.get("model") or "").lower()),
        "model": lambda p: (p.get("model") or "").lower(),
        "ports": lambda p: -sum(x.get("count", 1) for x in p.get("ports") or []),
        "ru": lambda p: (p.get("physical") or {}).get("rack_units") or 99,
        "updated": lambda p: p.get("updated_at") or "",
        # "featured": declared parts with a picture first — a shop window, not an index
        "featured": lambda p: (
            0 if (p.get("media") or {}).get("images") else 1,
            0 if p.get("stage") == "declared" else 1,
            -len(p.get("ports") or []),
            (p.get("manufacturer") or "").lower(),
        ),
    }

    def search(self, f, offset=0, limit=60, sort="featured", full=False):
        with self.lock:
            hits = [(pid, p) for pid, p in self.parts.items() if self._match(pid, p, f)]
        key = self.SORTS.get(sort, self.SORTS["featured"])
        hits.sort(key=lambda hp: key(hp[1]))
        if sort == "updated":
            hits.reverse()
        page = hits[offset: offset + limit]
        return {
            "total": len(hits), "offset": offset, "limit": limit,
            "items": [p if full else P.summary(p) for _, p in page],
        }

    def facets(self, f, limit=None):
        """Counts for the left rail. Each facet is counted with every OTHER
        filter applied, so picking one maker still shows the other makers."""
        out = {}
        for facet in ("maker", "category", "class", "stage", "connector", "ru"):
            rest = {k: v for k, v in f.items() if k != facet}
            c = Counter()
            with self.lock:
                for pid, p in self.parts.items():
                    if not self._match(pid, p, rest):
                        continue
                    if facet == "connector":
                        c.update({x.get("connector") for x in p.get("ports") or [] if x.get("connector")})
                    elif facet == "ru":
                        ru = (p.get("physical") or {}).get("rack_units")
                        if ru:
                            c[str(ru)] += 1
                    else:
                        c[p.get(facet) or ""] += 1
            c.pop("", None)
            cap = limit if limit is not None else (400 if facet == "maker" else 60)
            out[facet] = [{"value": k, "count": n} for k, n in c.most_common(cap or None)]
        names = {k: (v.get("name") or k) for k, v in self.makers.items()}
        for row in out["maker"]:
            row["label"] = names.get(row["value"], row["value"])
        return out

    # ---- the library browser's query: facets and counts, server-side (ROAD-3570) ----
    # The filter drawer's columns. Each part's values are worked out once per part
    # object (a save or a reload makes a new object, so the cache cannot go stale).
    FACETS = ("category", "maker", "stage", "class", "connector", "domain", "side",
              "port_count", "rack_units", "power", "panel", "protocols", "protocol")
    SORTS_LIBRARY = {
        "model": lambda p: ((p.get("model") or "").lower(), (p.get("manufacturer") or "").lower()),
        "maker": lambda p: ((p.get("manufacturer") or "").lower(), (p.get("model") or "").lower()),
        "ports": lambda p: (-sum(max(1, int(x.get("count") or 1)) for x in p.get("ports") or []), (p.get("model") or "").lower()),
        "recent": lambda p: tuple(-ord(c) for c in (p.get("updated_at") or "")[:19]),
    }

    @staticmethod
    def _bucket(n, edges, unit=""):
        for lo, hi in edges:
            if lo <= n <= hi:
                return f"{lo}–{hi}{unit}" if hi < 10 ** 9 else f"{lo}+{unit}"
        return None

    def facet_values(self, part):
        cache = self.__dict__.setdefault("_facet_cache", {})
        hit = cache.get(part.get("id"))
        if hit and hit[0] is part:
            return hit[1]
        ports = part.get("ports") or []
        n = sum(max(1, int(x.get("count") or 1)) for x in ports)
        side = lambda x: ("power" if x.get("domain") == "power" or x.get("side") == "supply" else
                          "control" if x.get("domain") == "control" else
                          "in" if x.get("side") == "input" else "out")
        ru = (part.get("physical") or {}).get("rack_units")
        watts = (part.get("power") or {}).get("watts")
        speaks = [s.get("part") for s in ((part.get("protocols") or {}).get("speaks") or []) if isinstance(s, dict) and s.get("part")]
        v = {
            "category": {part.get("category") or "Other"},
            "maker": {part.get("maker") or ""},
            "stage": {part.get("stage") or "stub"},
            "class": {part.get("class")} if part.get("class") else {"(none)"},
            "connector": {x.get("connector") for x in ports if x.get("connector")} or {"(none)"},
            "domain": {x.get("domain") for x in ports if x.get("domain")} or {"(none)"},
            "side": {side(x) for x in ports} or {"(no ports)"},
            "port_count": {self._bucket(n, ((0, 0), (1, 4), (5, 16), (17, 64), (65, 10 ** 9)), " ports")},
            "rack_units": {f"{ru} RU"} if ru else {"not rack"},
            "power": {self._bucket(float(watts), ((0, 9.99), (10, 99.99), (100, 499.99), (500, 10 ** 9)), " W")
                      .replace(".99", "") if watts else "unknown"},
            "panel": {"has panel" if part.get("panel") else "no panel"},
            "protocols": {"has protocols" if speaks else "no protocols"},
            "protocol": set(speaks) or {"(none)"},
        }
        cache[part.get("id")] = (part, v)
        return v

    def library_query(self, q="", filters=None, stages=None, page=1, per=60, sort="model", exclude=None):
        """THE LIBRARY BROWSER'S ONE QUERY (ROAD-3570), all server-side: the words of `q`
        (every one in a part's haystack), the filter drawer's `filters` {facet: {values}}
        (any value within a facet, every facet), the stages (declared + seeded unless
        asked), one page sorted, and every facet's counts — each counted with every OTHER
        facet's filter applied, so a column keeps showing what else it could be.
        `exclude` {facet: {values}} (ROAD-3604) leaves a part out when it has any of them —
        before anything is counted, so an excluded value is in no column either."""
        stages = set(stages or P.LIBRARY_STAGES)
        filters = {k: set(v) for k, v in (filters or {}).items() if k in self.FACETS and v}
        exclude = {k: set(v) for k, v in (exclude or {}).items() if k in self.FACETS and v}
        want = [w for w in str(q or "").lower().split() if w]
        with self.lock:
            pool = [(pid, p) for pid, p in self.parts.items()
                    if p.get("stage") in stages and all(w in self.hay.get(pid, "") for w in want)]
        vals = [(pid, p, self.facet_values(p)) for pid, p in pool]
        if exclude:
            vals = [row for row in vals if not any(row[2][f] & sel for f, sel in exclude.items())]
        keep = lambda v, skip=None: all(v[f] & sel for f, sel in filters.items() if f != skip)
        hits = [p for _, p, v in vals if keep(v)]
        facets = {}
        for f in self.FACETS:
            c = Counter()
            for _, _, v in vals:
                if keep(v, f):
                    c.update(v[f])
            c.pop(None, None)
            names = {k: (m.get("name") or k) for k, m in self.makers.items()} if f == "maker" else {}
            rows = [{"value": k, "label": names.get(k, k), "count": n, "selected": k in filters.get(f, ())}
                    for k, n in c.items()]
            rows.sort(key=lambda r: (-r["count"], str(r["label"]).lower()) if f not in ("port_count", "power", "rack_units")
                      else (str(r["value"]),))
            facets[f] = rows
        hits.sort(key=self.SORTS_LIBRARY.get(sort, self.SORTS_LIBRARY["model"]))
        per = max(1, min(int(per), 500))
        page = max(1, int(page))
        total = len(hits)
        return {"query": {"q": q or "", "filters": {k: sorted(v) for k, v in filters.items()},
                          "exclude": {k: sorted(v) for k, v in exclude.items()}, "stages": sorted(stages), "sort": sort},
                "total": total, "page": page, "per": per, "pages": max(1, -(-total // per)),
                "parts": [P.block(p) for p in hits[(page - 1) * per: page * per]], "facets": facets,
                "_all": hits}

    def library_search(self, q="", category=None, maker=None, stages=None, page=1, per=60, sort="model", filters=None,
                       exclude=None):
        """GET /api/bim/search: library_query with category / maker as filters, without the
        whole hit list (`_all`, kept for the CSV)."""
        f = {k: set(v) for k, v in (filters or {}).items()}
        if category:
            f.setdefault("category", set()).add(category)
        if maker:
            f.setdefault("maker", set()).add(maker)
        r = self.library_query(q, f, stages, page, per, sort, exclude)
        r.pop("_all", None)
        return r

    def library_csv(self, q="", filters=None, stages=None, sort="model", exclude=None):
        """The whole filtered result as CSV — the drawer's 📥 Download Table."""
        import csv
        import io
        r = self.library_query(q, filters, stages, 1, 1, sort, exclude)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "manufacturer", "model", "category", "class", "stage", "ports", "inputs", "outputs",
                    "control", "power ports", "connectors", "rack_units", "watts", "panel", "protocols"])
        for p in r["_all"]:
            v = self.facet_values(p)
            per = Counter()
            for x in p.get("ports") or []:
                per[("power" if x.get("domain") == "power" or x.get("side") == "supply" else "control" if x.get("domain") == "control"
                     else "in" if x.get("side") == "input" else "out")] += max(1, int(x.get("count") or 1))
            w.writerow([p.get("id"), p.get("manufacturer"), p.get("model"), p.get("category"), p.get("class") or "", p.get("stage"),
                        sum(per.values()), per["in"], per["out"], per["control"], per["power"],
                        "; ".join(sorted(v["connector"] - {"(none)"})), (p.get("physical") or {}).get("rack_units") or "",
                        (p.get("power") or {}).get("watts") or "", "yes" if p.get("panel") else "",
                        "; ".join(sorted(v["protocol"] - {"(none)"}))])
        return buf.getvalue(), r["total"]

    def tree(self, stages):
        """The library as a tree: category › maker, with counts and how many are seeded —
        Library Equipment's left rail (ROAD-3568)."""
        with self.lock:
            parts = [p for p in self.parts.values() if p.get("stage") in stages]
        cats = {}
        for p in parts:
            c = cats.setdefault(p.get("category") or "Other", {"count": 0, "seeded": 0, "makers": {}, "classes": {}})
            m = c["makers"].setdefault(p.get("maker") or "", {"count": 0, "seeded": 0})
            k = c["classes"].setdefault(p.get("class") or "", {"count": 0, "seeded": 0, "sample": None, "rank": None, "ports": 0})
            for row in (c, m, k):
                row["count"] += 1
                row["seeded"] += p.get("stage") == "seeded"
            # the kind's picture on 📖 Catalog › Home: its best-described part — declared before
            # seeded, then the most ports, then the id (stable)
            ports = sum(max(1, int(x.get("count") or 1)) for x in (p.get("ports") or []) if isinstance(x, dict))
            rank = (p.get("stage") == "seeded", -ports, p.get("id") or "")
            if k["rank"] is None or rank < k["rank"]:
                k["rank"], k["sample"], k["ports"] = rank, p.get("id"), ports
        names = {k: (v.get("name") or k) for k, v in self.makers.items()}
        out = []
        for cat in sorted(cats, key=lambda c: (-cats[c]["count"], c)):
            c = cats[cat]
            makers = [{"maker": m, "label": names.get(m, m), "count": r["count"], "seeded": r["seeded"]}
                      for m, r in c["makers"].items()]
            makers.sort(key=lambda r: (r["label"] or "").lower())
            # physical: false where the IFC mapping writes no type (Concepts) — what a host's
            # physical=1 leaves out, and what the published snapshot's search reads (ROAD-3604)
            # the category's kinds (class), largest first — 📖 Catalog › Home's tiles, each
            # with the part its picture is drawn from (ROAD: the catalogue's main page)
            classes = [{"class": k, "count": r["count"], "seeded": r["seeded"], "sample": r["sample"],
                        "sample_ports": r["ports"]}
                       for k, r in c["classes"].items()]
            classes.sort(key=lambda r: (-r["count"], r["class"].lower()))
            out.append({"category": cat, "count": c["count"], "seeded": c["seeded"],
                        "physical": is_physical_category(cat), "makers": makers, "classes": classes})
        return {"stages": list(stages), "total": len(parts), "seeded": sum(c["seeded"] for c in out), "categories": out}

    def stats(self):
        with self.lock:
            parts = list(self.parts.values())
        return {
            "parts": len(parts),
            "makers": len({p.get("maker") for p in parts}),
            "declared": sum(p.get("stage") == "declared" for p in parts),
            "stub": sum(p.get("stage") == "stub" for p in parts),
            "seeded": sum(p.get("stage") == "seeded" for p in parts),
            "with_panel": sum(bool(p.get("panel")) for p in parts),
            "with_protocols": sum(bool(p.get("protocols")) for p in parts),
            "with_roles": sum(bool(p.get("roles")) for p in parts),
            "invalid": len(getattr(self, "invalid", {}) or {}),
            "with_images": sum(bool((p.get("media") or {}).get("images")) for p in parts),
            "ports": sum(sum(x.get("count", 1) for x in p.get("ports") or []) for p in parts),
            "by_category": dict(Counter(p.get("category") or "Other" for p in parts).most_common()),
            "by_source": dict(Counter(s for p in parts for s in p.get("sources") or []).most_common()),
        }

    def makers_list(self, q="", sort="name", limit=0):
        counts = Counter(p.get("maker") for p in self.parts.values())
        rows = []
        for slug, n in counts.items():
            m = self.makers.get(slug) or {}
            name = m.get("name") or slug
            if q and q.lower() not in (name + " " + " ".join(m.get("aka") or [])).lower():
                continue
            rows.append({"id": slug, "name": name, "icon": m.get("icon"), "sector": m.get("sector"), "parts": n})
        rows.sort(key=(lambda r: (-r["parts"], r["name"].lower())) if sort == "parts" else (lambda r: r["name"].lower()))
        return rows[:limit] if limit else rows

    # ---- writing ---------------------------------------------------------
    def path_of(self, pid):
        maker, model = pid.split("/", 1)
        return self.root / maker / (model + SUFFIX)

    def save(self, part):
        part = {k: v for k, v in part.items() if k != "ref"}   # an answer's BIM reference, never stored (ROAD-3575)
        part = P.normalise(part)
        part["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        errors = P.problems(part)
        if errors:
            raise ValueError("; ".join(errors))
        path = self.path_of(part["id"])
        twin.write_part(part, path)   # <model>.bim.json and its <model>.ifc twin, both or neither
        maker_file = path.parent / MAKER_FILE
        if not maker_file.exists():
            maker_file.write_text(json.dumps({"id": part["maker"], "name": part["manufacturer"]}, indent=1) + "\n", "utf-8")
            self.makers[part["maker"]] = {"id": part["maker"], "name": part["manufacturer"]}
        with self.lock:
            self.parts[part["id"]] = part
            self.hay[part["id"]] = self._haystack(part)
            self.sig = self._signature()   # this process's own write is already in the index
        return part

    def delete(self, pid):
        path = self.path_of(pid)
        if not twin.remove_part(path):   # the part and its .ifc twin
            return False
        with self.lock:
            self.parts.pop(pid, None)
            self.hay.pop(pid, None)
            self.sig = self._signature()   # this process's own write is already in the index
        return True
