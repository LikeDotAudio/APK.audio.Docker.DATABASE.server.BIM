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

    def tree(self, stages):
        """The library as a tree: category › maker, with counts and how many are seeded —
        Library Equipment's left rail (ROAD-3568)."""
        with self.lock:
            parts = [p for p in self.parts.values() if p.get("stage") in stages]
        cats = {}
        for p in parts:
            c = cats.setdefault(p.get("category") or "Other", {"count": 0, "seeded": 0, "makers": {}})
            m = c["makers"].setdefault(p.get("maker") or "", {"count": 0, "seeded": 0})
            for row in (c, m):
                row["count"] += 1
                row["seeded"] += p.get("stage") == "seeded"
        names = {k: (v.get("name") or k) for k, v in self.makers.items()}
        out = []
        for cat in sorted(cats, key=lambda c: (-cats[c]["count"], c)):
            c = cats[cat]
            makers = [{"maker": m, "label": names.get(m, m), "count": r["count"], "seeded": r["seeded"]}
                      for m, r in c["makers"].items()]
            makers.sort(key=lambda r: (r["label"] or "").lower())
            out.append({"category": cat, "count": c["count"], "seeded": c["seeded"], "makers": makers})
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
        part = P.normalise(part)
        part["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        errors = P.problems(part)
        if errors:
            raise ValueError("; ".join(errors))
        path = self.path_of(part["id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        maker_file = path.parent / MAKER_FILE
        if not maker_file.exists():
            maker_file.write_text(json.dumps({"id": part["maker"], "name": part["manufacturer"]}, indent=1) + "\n", "utf-8")
            self.makers[part["maker"]] = {"id": part["maker"], "name": part["manufacturer"]}
        tmp = path.with_suffix(".tmp")
        tmp.write_text(P.dumps(part), "utf-8")
        os.replace(tmp, path)
        with self.lock:
            self.parts[part["id"]] = part
            self.hay[part["id"]] = self._haystack(part)
            self.sig = self._signature()   # this process's own write is already in the index
        return part

    def delete(self, pid):
        path = self.path_of(pid)
        if not path.is_file():
            return False
        path.unlink()
        with self.lock:
            self.parts.pop(pid, None)
            self.hay.pop(pid, None)
            self.sig = self._signature()   # this process's own write is already in the index
        return True
