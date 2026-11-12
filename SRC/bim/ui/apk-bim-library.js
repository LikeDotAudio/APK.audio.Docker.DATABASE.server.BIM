// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* THE BIM LIBRARY BROWSER — one component, three homes (ROAD-3570).

   The owner (2026-11-06): "the library browser should be both inside the app
   and inside the docker library", and "the app should be an API that searches
   the DB and returns the data". So this is a THIN CLIENT of BIM's search:

     GET {api}/tree     the library as category › maker, with counts (the rail)
     GET {api}/search?q=&category=&maker=&page=&per=
                        one page { total, page, pages, parts } searched in BIM

   It sends the query and draws what comes back; it never loads the library.

   ONE SOURCE. This file lives in DATABASE.server.BIM (SRC/bim/ui/), is served
   by the container at /api/bim/ui/apk-bim-library.js (its own page, library.html,
   uses it), and is vendored byte-identical by .apk.scripts/vendor_shared_web.py
   (--check holds the copies) into:
     PODS/POD.THIN/OS/vendor/apk-bim-library/                      Library Equipment
     EDITORS.CAD.Like.audio/public/vendor/apk-bim-library/         the CAD's 📚 Library

   THE STATIC FALLBACK. A page with no reachable BIM API (apk.audio,
   cad.like.audio) passes `snapshot`: the folder build_os_manifests.py writes
   (OS/system/bim/library/: tree.json and one file per category; the CAD
   carries a vendored copy). Only then does this file filter in the page — a
   category file for a category, every file for a search — and it says so
   (`source: 'snapshot'`).

   A classic script: it sets globalThis.APKBimLibrary, so a page can load it
   with a <script> tag or `await import(url)` alike.

     const browser = APKBimLibrary.mount(el, {
       api: '/api/bim', snapshot: './system/bim/library/', per: 60, list: true,
       onResults(r) {},   // { title, query, parts, page, pages, total, source }
       onPart(part) {},   // a row clicked (list: true)
       start: true,       // open on: true the whole library, 'first' the largest category, or a query
       exclude: { category: ['Concepts'] },   // what this host never wants (ROAD-3604) — and/or
       physical: true,    // every category whose IFC mapping is a physical type (Concepts is none)
     });
     APKBimLibrary.schematic(parts, k)  // a page of parts as one host@1 schematic */

(function (root) {
    'use strict';

    /* ---------------------------------------------------------- the data */

    const join = (base, path) => `${String(base || '').replace(/\/$/, '')}/${path}`;
    const words = (q) => String(q || '').toLowerCase().split(/\s+/).filter(Boolean);
    /* the snapshot's haystack: the block's names, plus `hay` — the words the live index also
       searches (aliases, part number, description, each port's connector, signal and group),
       written by build_os_manifests.py to <category>.hay.json and read for a search, so an
       offline search finds what a live one does (ROAD-3578) */
    const hay = (p) => `${p.id} ${p.manufacturer || ''} ${p.model || ''} ${p.name || ''} ${p.class || ''} ${p.category || ''} ${p.hay || ''}`.toLowerCase();

    /* THE SOCKET (ROAD-3570): queries go up as the user types, pages come back, and
       BIM pushes `changed` when a part is added, edited, re-staged or removed. A query
       answered after a newer one was sent is dropped here (the server drops it too).
       Reconnects with a back-off; until it is up, the plain GETs answer. */
    function socket(url, onChanged) {
        if (!url || typeof WebSocket === 'undefined') return null;
        let ws = null;
        let open = false;
        let seq = 0;
        let delay = 500;
        const waiting = new Map();
        const connect = () => {
            try { ws = new WebSocket(url); } catch (err) { return; }
            ws.onopen = () => { open = true; delay = 500; };
            ws.onmessage = (ev) => {
                let msg;
                try { msg = JSON.parse(ev.data); } catch (err) { return; }
                if (msg.type === 'changed') { if (onChanged) onChanged(msg); return; }
                if (msg.type === 'tree' && waiting.has('tree')) { waiting.get('tree').resolve(msg); waiting.delete('tree'); return; }
                const w = waiting.get(msg.id);
                if (!w) return;
                waiting.delete(msg.id);
                if (msg.type === 'error') w.reject(new Error(msg.error)); else w.resolve(msg);
            };
            ws.onclose = () => {
                open = false;
                for (const [, w] of waiting) w.reject(new Error('the library socket closed'));
                waiting.clear();
                setTimeout(connect, delay);
                delay = Math.min(delay * 2, 15000);
            };
        };
        connect();
        return {
            get open() { return open; },
            /* THE PAGE'S VOICE (ROAD-3738): one LogLine, said by BIM on System/Log/bim-library/<level> */
            log(line) {
                if (!open) return false;
                try { ws.send(JSON.stringify(Object.assign({ type: 'log' }, line))); return true; } catch (err) { return false; }
            },
            tree() {
                return new Promise((resolve, reject) => { waiting.set('tree', { resolve, reject }); ws.send(JSON.stringify({ type: 'tree' })); });
            },
            search(q) {
                const id = ++seq;
                /* every older query is superseded: it resolves to null and is not drawn */
                for (const [k, w] of waiting) if (k !== 'tree') { w.resolve(null); waiting.delete(k); }
                return new Promise((resolve, reject) => {
                    waiting.set(id, { resolve, reject });
                    ws.send(JSON.stringify(Object.assign({ type: 'search', id }, q)));
                });
            }
        };
    }

    /* the facets a block view can answer — the static fallback's columns */
    const SNAPSHOT_FACETS = ['category', 'maker', 'stage', 'class', 'connector', 'domain', 'side', 'port_count', 'rack_units', 'power', 'panel', 'protocols'];
    const portSide = (x) => (x.domain === 'power' || x.side === 'supply' ? 'power' : x.domain === 'control' ? 'control'
        : x.side === 'input' ? 'in' : 'out');
    const portTotal = (p) => (p.ports || []).reduce((n, x) => n + Math.max(1, Number(x.count) || 1), 0);
    function facetValues(p) {
        const ports = p.ports || [];
        const n = portTotal(p);
        const bucket = n === 0 ? '0–0 ports' : n <= 4 ? '1–4 ports' : n <= 16 ? '5–16 ports' : n <= 64 ? '17–64 ports' : '65+ ports';
        const set = (a, none) => { const u = Array.from(new Set(a.filter(Boolean))); return u.length ? u : [none]; };
        const w = Number(p.w) || 0;
        return { category: [p.category || 'Other'], maker: [p.maker || ''], stage: [p.stage || 'stub'],
                 class: [p.class || '(none)'], connector: set(ports.map((x) => x.connector), '(none)'),
                 domain: set(ports.map((x) => x.domain), '(none)'),
                 side: set(ports.map(portSide), '(no ports)'), port_count: [bucket],
                 rack_units: [p.ru ? `${p.ru} RU` : 'not rack'],
                 power: [!w ? 'unknown' : w < 10 ? '0–9 W' : w < 100 ? '10–99 W' : w < 500 ? '100–499 W' : '500+ W'],
                 panel: [hasField(p, 'panel') ? 'has panel' : 'no panel'],
                 protocols: [hasField(p, 'protocols') ? 'has protocols' : 'no protocols'] };
    }
    const byText = (f) => (a, b) => f(a).localeCompare(f(b));
    const SNAPSHOT_RU = (p) => Number(p.ru) || 0;
    const SNAPSHOT_SORTS = {
        model: byText((p) => `${p.model || ''}\u0000${p.manufacturer || ''}`.toLowerCase()),
        maker: byText((p) => `${p.manufacturer || ''}\u0000${p.model || ''}`.toLowerCase()),
        ports: (a, b) => portTotal(b) - portTotal(a),
        recent: byText((p) => `${p.model || ''}`.toLowerCase()),
        catalog: byText((p) => `${p.category || 'Other'}\u0000${(p.class || '~').toLowerCase()}\u0000${(p.model || '').toLowerCase()}`),
        ru: (a, b) => SNAPSHOT_RU(b) - SNAPSHOT_RU(a)
    };

    /* ------------------------------------------- the lenses, offline (ROAD-3573)
       BIM answers a lens's aggregates itself (lenses.py: ?view=…). Only the snapshot — the
       public site, no BIM — is shaped here, with the same rules over the snapshot's fields:
       each record is part.block plus `ru`, `w` (watts), `image`, each port's `connector`, and
       `has`, one letter per field it fills (lenses.QUALITY's codes). */
    const QUALITY = [['ports', 'Ports', 'p'], ['connectors', 'Connector on every port', 'c'], ['signal', 'Signal named', 's'],
        ['rack_units', 'Rack units', 'r'], ['size', 'Width × height', 'z'], ['depth', 'Depth', 'd'], ['weight', 'Weight', 'g'],
        ['power', 'Power (W)', 'w'], ['image', 'Image', 'i'], ['panel', 'Front panel', 'n'], ['protocols', 'Protocols', 'o'],
        ['description', 'Description', 't'], ['class', 'Class', 'k']];
    const CODE = Object.fromEntries(QUALITY.map(([k, , c]) => [k, c]));
    function hasField(p, key) { return String(p.has || '').includes(CODE[key]); }
    function richOf(p, withPorts) {
        const sides = { in: 0, out: 0, control: 0, power: 0 };
        const conn = {};
        for (const x of p.ports || []) {
            const n = Math.max(1, Number(x.count) || 1);
            sides[portSide(x)] += n;
            if (x.connector) conn[x.connector] = (conn[x.connector] || 0) + n;
        }
        const out = Object.assign({}, p, { ports_total: portTotal(p), sides, connectors: conn, rack_units: p.ru || undefined,
                                            watts: p.w || undefined, panel: hasField(p, 'panel'), protocols: hasField(p, 'protocols') ? ['yes'] : [] });
        for (const k of ['hay', 'has', 'ru', 'w']) delete out[k];
        if (!withPorts) delete out.ports;
        return out;
    }
    const bare = (p) => { const o = Object.assign({}, p); for (const k of ['hay', 'has', 'ru', 'w', 'image']) delete o[k]; return o; };
    function snapshotAggregates(view, all) {
        if (view === 'connectors') {
            const parts = new Map(); const ports = new Map(); let without = 0;
            for (const p of all) {
                const seen = new Set();
                for (const x of p.ports || []) if (x.connector) { ports.set(x.connector, (ports.get(x.connector) || 0) + Math.max(1, Number(x.count) || 1)); seen.add(x.connector); }
                if (!seen.size) without += 1;
                for (const c of seen) parts.set(c, (parts.get(c) || 0) + 1);
            }
            const top = Array.from(parts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 40);
            return { matrix: { columns: top.map(([c, n]) => ({ connector: c, parts: n, ports: ports.get(c) })), types: parts.size, without } };
        }
        if (view === 'rack') {
            const by = new Map();
            for (const p of all) if (p.ru) by.set(p.ru, (by.get(p.ru) || 0) + 1);
            const racked = Array.from(by.values()).reduce((a, b) => a + b, 0);
            return { rack: { racked, unracked: all.length - racked, ru_total: Array.from(by).reduce((a, [k, n]) => a + k * n, 0),
                             by_ru: Array.from(by).sort((a, b) => b[0] - a[0]).map(([ru, count]) => ({ ru, count })) } };
        }
        if (view === 'quality') {
            const fields = QUALITY.map(([field, label]) => {
                let d = 0, s = 0;
                for (const p of all) if (hasField(p, field)) { if (p.stage === 'seeded') s += 1; else d += 1; }
                return { field, label, declared: d, seeded: s, missing: all.length - d - s };
            });
            const makers = new Map();
            for (const p of all) {
                const m = makers.get(p.maker) || { maker: p.maker, label: p.manufacturer || p.maker, total: 0, seeded: 0, fill: {} };
                m.total += 1; m.seeded += p.stage === 'seeded' ? 1 : 0;
                for (const [field] of QUALITY) if (hasField(p, field)) m.fill[field] = (m.fill[field] || 0) + 1;
                makers.set(p.maker, m);
            }
            const strip = Array.from(makers.values()).sort((a, b) => b.total - a.total || String(a.maker).localeCompare(String(b.maker))).slice(0, 60);
            for (const m of strip) for (const [field] of QUALITY) m.fill[field] = Math.round(((m.fill[field] || 0) / m.total) * 1000) / 1000;
            return { quality: { fields, total: all.length, makers_total: makers.size, makers: strip } };
        }
        return {};
    }
    /* 🃏 Collection offline (ROAD-3574): collection.py's collection_body and own_keep over the
       snapshot's collection.json (what the bench owned when the site was published). */
    const TIERS = ['owned', 'discovered', 'library'];
    const tierOf = (c) => c.tier || (c.owned > 0 ? 'owned' : c.found > 0 ? 'discovered' : 'library');
    const OWN_KEEP = { all: () => true, owned: (c) => c.owned > 0, discovered: (c) => tierOf(c) === 'discovered',
                       library: (c) => tierOf(c) === 'library', missing: (c) => c.owned === 0,
                       doubles: (c) => c.owned >= 2, trade: (c) => c.shelf > 0 };
    const NONE = { bench: 0, shelf: 0, owned: 0, found: 0, tier: 'library' };
    function snapshotCollection(all, counts) {
        const t = { parts: 0, owned: 0, discovered: 0, found: 0, units: 0, bench: 0, shelf: 0, doubles: 0, trade: 0 };
        const cats = new Map(); const heat = new Map(); const label = new Map();
        for (const p of all) {
            const c = counts.get(p.id) || NONE;
            const has = c.owned > 0 ? 1 : 0;
            const disc = tierOf(c) === 'discovered' ? 1 : 0;
            t.parts += 1; t.owned += has; t.discovered += disc; t.found += c.found || 0; t.units += c.owned; t.bench += c.bench; t.shelf += c.shelf;
            t.doubles += c.owned >= 2 ? 1 : 0; t.trade += c.shelf > 0 ? 1 : 0;
            const name = p.category || 'Other';
            const cat = cats.get(name) || { total: 0, owned: 0, discovered: 0, seeded: 0, makers: new Map(), classes: new Map() };
            cats.set(name, cat);
            cat.total += 1; cat.owned += has; cat.discovered += disc; cat.seeded += p.stage === 'seeded' ? 1 : 0;
            for (const [key, bucket] of [['makers', p.maker || ''], ['classes', p.class || '(none)']]) {
                const row = cat[key].get(bucket) || [0, 0];
                row[0] += 1; row[1] += has;
                cat[key].set(bucket, row);
            }
            if (p.maker && p.manufacturer && !label.has(p.maker)) label.set(p.maker, p.manufacturer);
            const h = heat.get(p.maker || '') || { declared: 0, seeded: 0, owned: 0 };
            h[p.stage === 'declared' ? 'declared' : 'seeded'] += 1; h.owned += has;
            heat.set(p.maker || '', h);
        }
        const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
        const rank = (m) => Array.from(m).sort((a, b) => b[1][1] - a[1][1] || b[1][0] - a[1][0] || cmp(a[0], b[0]));
        const nameOf = (m) => label.get(m) || m;
        const categories = Array.from(cats).sort((a, b) => b[1].total - a[1].total || cmp(a[0], b[0])).map(([category, c]) => ({
            category, total: c.total, owned: c.owned, discovered: c.discovered, seeded: c.seeded,
            makers: rank(c.makers).slice(0, 12).map(([maker, [total, owned]]) => ({ maker, label: nameOf(maker), total, owned })),
            makers_total: c.makers.size,
            classes: rank(c.classes).slice(0, 24).map(([k, [total, owned]]) => ({ class: k, total, owned })),
            classes_total: c.classes.size }));
        const heatRows = Array.from(heat).sort((a, b) => b[1].owned - a[1].owned
            || (b[1].declared + b[1].seeded) - (a[1].declared + a[1].seeded) || cmp(a[0], b[0])).slice(0, 48)
            .map(([maker, v]) => ({ maker, label: nameOf(maker), declared: v.declared, seeded: v.seeded, owned: v.owned }));
        const library = t.parts - t.owned - t.discovered;
        return { parts: t.parts, owned: t.owned, units: t.units, bench: t.bench, shelf: t.shelf, discovered: t.discovered, found: t.found,
                 tiers: { owned: t.owned, discovered: t.discovered, library },
                 chips: { all: t.parts, owned: t.owned, discovered: t.discovered, library, missing: t.parts - t.owned, doubles: t.doubles, trade: t.trade },
                 team_needs: 'hidden: BIM knows one collector, this bench — Team Needs waits for other collectors',
                 categories, heat: heatRows };
    }
    async function snapshotLens(q, all, facets, page, per, lookup, owned) {
        const view = q.view || 'blocks';
        if (view === 'collection') {
            let doc = null;
            try { doc = owned ? await owned() : null; } catch (err) { /* an older snapshot: no collection.json */ }
            const counts = new Map(((doc && doc.items) || []).map((c) => [c.id, c]));
            const collection = snapshotCollection(all, counts);
            collection.offline = doc ? 'the published snapshot: what the bench owned then; the shelf is counted on the bench'
                                     : 'no bench here: nothing is owned';
            const own = OWN_KEEP[q.own] ? q.own : 'all';
            collection.own = own;
            const hits = all.filter((p) => OWN_KEEP[own](counts.get(p.id) || NONE)).sort(SNAPSHOT_SORTS.catalog);
            const ranked = [].concat(...TIERS.map((k) => hits.filter((p) => tierOf(counts.get(p.id) || NONE) === k)));   // owned, discovered, library
            const total = ranked.length;
            const parts = ranked.slice((page - 1) * per, page * per).map((p) => { const c = counts.get(p.id) || NONE; return Object.assign(richOf(p, false), c, { id: p.id, tier: tierOf(c) }); });
            return { query: q, view, total, page, per, pages: Math.max(1, Math.ceil(total / per)), facets, all: ranked,
                     parts, collection, source: 'snapshot' };
        }
        if (view === 'compare') {
            const picked = [];
            for (const id of (q.ids || []).slice(0, 4)) { const p = await lookup(id); if (p) picked.push(p); }
            return { query: q, view, total: picked.length, page: 1, per: Math.max(1, picked.length), pages: 1, facets: {},
                     parts: picked.map((p) => richOf(p, true)), source: 'snapshot' };
        }
        const agg = snapshotAggregates(view, all);
        const hits = all.slice().sort(SNAPSHOT_SORTS[q.sort] || SNAPSHOT_SORTS.model);
        const total = hits.length;
        const slice = hits.slice((page - 1) * per, page * per);
        return Object.assign({ query: q, view, total, page, per, pages: Math.max(1, Math.ceil(total / per)), facets, all: hits,
                               parts: view === 'blocks' ? slice.map(bare) : slice.map((p) => richOf(p, false)), source: 'snapshot' }, agg);
    }

    /* WHAT A HOST LEAVES OUT (ROAD-3604): { exclude: {facet: [values]}, physical } on a query.
       BIM resolves physical itself (contracts/ifc/mapping.json); the snapshot reads it off its
       tree (each category's `physical`, written from the same mapping). */
    function scopeParams(qs, q) {
        for (const [f, vals] of Object.entries(q.exclude || {})) for (const v of vals || []) qs.append(`exclude_${f}`, v);
        if (q.physical) qs.set('physical', '1');
    }
    function excludedOf(q, t) {
        const out = {};
        for (const [f, vals] of Object.entries(q.exclude || {})) if (vals && vals.length) out[f] = new Set(vals);
        if (q.physical && t) {
            const non = (t.categories || []).filter((c) => c.physical === false).map((c) => c.category);
            if (non.length) out.category = new Set([...(out.category || []), ...non]);
        }
        return out;
    }

    function source(opts) {
        const api = opts.api === undefined ? '/api/bim' : opts.api;
        const snap = opts.snapshot || null;
        const files = new Map();
        let tree = null;
        const getJson = async (url) => {
            const res = await fetch(url, { cache: 'no-store' });
            if (!res.ok) throw new Error(`${url} — HTTP ${res.status}`);
            return res.json();
        };
        let viaApi = !!api;
        const sock = viaApi ? socket(opts.socket, opts.onChanged) : null;
        const snapFile = async (name) => {
            if (!files.has(name)) files.set(name, getJson(join(snap, name)));
            return files.get(name);
        };
        const snapPart = async (t, id) => {
            for (const c of t.categories) {
                const doc = await snapFile(c.file);
                const hit = (doc.items || []).find((p) => p.id === id);
                if (hit) return hit;
            }
            return null;
        };
        return {
            /* the whole filtered result as CSV: BIM writes it (search.csv); the snapshot is written here */
            async csv(q) {
                if (viaApi) {
                    const qs = new URLSearchParams({ q: q.q || '', sort: q.sort || 'model' });
                    if (q.category) qs.set('category', q.category);
                    if (q.maker) qs.set('maker', q.maker);
                    for (const [f, vals] of Object.entries(q.filters || {})) if (vals.length) qs.set(`f_${f}`, vals.join(','));
                    scopeParams(qs, q);
                    const res = await fetch(`${join(api, 'search.csv')}?${qs}`);
                    if (res.ok) return res.text();
                }
                const r = await this.search(Object.assign({}, q, { page: 1, per: 1 }));
                const cell = (v) => `"${String(v == null ? '' : v).replace(/"/g, '""')}"`;
                const rows = [['id', 'manufacturer', 'model', 'category', 'class', 'stage', 'ports']]
                    .concat((r.all || r.parts).map((p) => [p.id, p.manufacturer, p.model, p.category, p.class, p.stage, portTotal(p)]));
                return rows.map((row) => row.map(cell).join(',')).join('\n') + '\n';
            },
            get kind() { return viaApi ? (sock && sock.open ? 'socket' : 'api') : 'snapshot'; },
            /* say a line where the system log hears it (ROAD-3738): over this app's own socket (the BIM
               server says it on the bus — :8160 has no /mqtt), else through the OS's bus when the page
               runs inside it (apk-softapp.js), else nowhere — the toast still shows. → where it went */
            log(level, message, o) {
                const line = Object.assign({ level, message: String(message || '') }, o || {});
                if (sock && sock.log(line)) return 'socket';
                const S = typeof window !== 'undefined' && window.APKSoftapp;
                if (S && typeof S.log === 'function' && S.log(level, line.message, Object.assign({ source: 'bim-library' }, o || {}))) return 'bus';
                return null;
            },
            /* the closed connector vocabulary (contracts/ifc/connectors.json): BIM's /connectors,
               or the snapshot's copy (ROAD-3587) */
            async connectors() {
                if (viaApi) { try { return await getJson(join(api, 'connectors')); } catch (err) { if (!snap) throw err; } }
                return snapFile('connectors.json');
            },
            async tree() {
                if (viaApi) {
                    try { tree = sock && sock.open ? await sock.tree() : await getJson(join(api, 'tree')); return tree; } catch (err) {
                        if (!snap) throw err;
                        viaApi = false;
                    }
                }
                tree = await snapFile('tree.json');
                return tree;
            },
            async search(q) {
                const per = Math.max(1, Number(q.per) || 60);
                const page = Math.max(1, Number(q.page) || 1);
                if (viaApi) {
                    if (sock && sock.open) {
                        const r = await sock.search({ q: q.q || '', category: q.category || '', maker: q.maker || '', page, per,
                                                       sort: q.sort || 'model', filters: q.filters || {},
                                                       exclude: q.exclude || {}, physical: !!q.physical,
                                                       view: q.view || 'blocks', ids: q.ids || [], own: q.own || '' });
                        return r && Object.assign(r, { source: 'socket' });
                    }
                    const qs = new URLSearchParams({ q: q.q || '', page: String(page), per: String(per) });
                    if (q.category) qs.set('category', q.category);
                    if (q.maker) qs.set('maker', q.maker);
                    if (q.sort) qs.set('sort', q.sort);
                    if (q.view && q.view !== 'blocks') qs.set('view', q.view);
                    if (q.ids && q.ids.length) qs.set('ids', q.ids.join(','));
                    if (q.own) qs.set('own', q.own);     // 🃏 Collection's chip (ROAD-3574)
                    for (const [f, vals] of Object.entries(q.filters || {})) if (vals.length) qs.set(`f_${f}`, vals.join(','));
                    scopeParams(qs, q);
                    try { return Object.assign(await getJson(`${join(api, 'search')}?${qs}`), { source: 'api' }); } catch (err) {
                        if (!snap) throw err;
                        viaApi = false;
                    }
                }
                /* the static site: the snapshot, filtered and faceted here — the only place this
                   file filters; the snapshot carries the block view, so its facets are the ones
                   a block can answer (no connector, rack, power or protocol columns) */
                const t = tree || await snapFile('tree.json');
                const out = excludedOf(q, t);
                const cats = t.categories.filter((c) => (!q.category || c.category === q.category)
                    && !(out.category && out.category.has(c.category)));
                const want = words(q.q);
                let pool = [];
                for (const c of cats) {
                    const doc = await snapFile(c.file);
                    /* a search reads the category's words too (<category>.hay.json), once */
                    if (want.length && c.hay && !doc.hayed) {
                        try { const h = await snapFile(c.hay); for (const p of doc.items || []) if (h[p.id]) p.hay = h[p.id]; } catch (err) { /* an older snapshot: names only */ }
                        doc.hayed = true;
                    }
                    pool = pool.concat((doc.items || []).filter((p) => (!q.maker || p.maker === q.maker)
                        && want.every((w) => hay(p).includes(w))));
                }
                const filters = q.filters || {};
                const vals = pool.map((p) => [p, facetValues(p)])
                    .filter(([, v]) => !Object.entries(out).some(([f, sel]) => (v[f] || []).some((x) => sel.has(x))));
                const keep = (v, skip) => Object.entries(filters).every(([f, sel]) => f === skip || !sel.length || sel.some((x) => (v[f] || []).includes(x)));
                const all = vals.filter(([, v]) => keep(v)).map(([p]) => p);
                const facets = {};
                for (const f of SNAPSHOT_FACETS) {
                    const c = new Map();
                    for (const [, v] of vals) if (keep(v, f)) for (const x of v[f]) c.set(x, (c.get(x) || 0) + 1);
                    facets[f] = Array.from(c, ([value, count]) => ({ value, label: value, count, selected: (filters[f] || []).includes(value) }))
                        .sort((a, b) => b.count - a.count || String(a.value).localeCompare(String(b.value)));
                }
                return snapshotLens(q, all, facets, page, per, (id) => snapPart(t, id), () => snapFile('collection.json'));
            }
        };
    }

    /* --------------------------------------------- a page as BIM blocks */

    /* gap: room each side for the connector words and, above, the top hat (CAD drawConnectors / drawHat) */
    const LAYOUT = { rowWidth: 2400, gap: 60, bandGap: 200, groupPad: 24 };

    /* The size the CAD's partToDefinition gives a part (EDITORS.CAD.Like.audio
       src/flow/bimPart.ts BLOCK — the same numbers): the header inside the box at the
       top, then each side's ports on a 10 mm pitch, a 5 mm gap where a group of more than
       one starts or ends; a group of N as min(N, 16) ports; power and control both out
       the bottom (the owner, 2026-11-07), 14 mm a port. */
    const BLOCK = { minW: 120, perBottomPort: 20, pitch: 10, groupGap: 10, pad: 6, header: 24, footer: 14, minBody: 20, step: 20 };
    const up = (v) => Math.ceil(v / BLOCK.step - 1e-9) * BLOCK.step;   // whole grid double-steps: every edge and port on the 10 mm grid
    function blockSize(part) {
        /* bands, as the CAD lays them: a functional block's ports (`block`) share one band, its
           inputs and outputs side by side; a group of more than one is a band; loose ports in a
           row share one; a gap between bands where either is a block or a group */
        const bands = [], byKey = new Map();
        let bottom = 0;
        (part && part.ports || []).forEach((p, ix) => {
            const n = Math.max(1, Number(p.count) || 1), shown = Math.min(n, 16);
            const side = p.domain === 'power' || p.side === 'supply' || p.domain === 'control' ? 'power'
                : p.side === 'input' ? 'input' : 'output';
            if (side === 'power') { bottom += shown; return; }
            const key = p.block ? `b:${p.block}` : n > 1 ? `g:${p.group}:${ix}` : '';
            let band = key ? byKey.get(key) : (bands.length && bands[bands.length - 1].key === '' ? bands[bands.length - 1] : null);
            // a group with no block pairs with an earlier group of its domain whose band has nothing on this side
            if (!band && !p.block && n > 1) band = bands.find((b) => b.group && b.domain === (p.domain || '') && !b[side]);
            if (!band) { band = { key, input: 0, output: 0, domain: p.domain || '', group: !p.block && n > 1 }; bands.push(band); if (key) byKey.set(key, band); }
            band[side] += shown;
        });
        let y = 0, rows = 0, prev = null;
        for (const b of bands) {
            if (prev && (prev.key || b.key)) y += BLOCK.groupGap;
            const tall = Math.max(b.input, b.output);
            y += tall * BLOCK.pitch;
            rows += tall;
            prev = b;
        }
        const body = rows ? Math.max(BLOCK.minBody, y - BLOCK.pitch + BLOCK.pad * 2) : BLOCK.minBody;
        return { w: up(Math.max(BLOCK.minW, (bottom + 1) * BLOCK.perBottomPort)),
                 h: up(BLOCK.header + body + BLOCK.footer) };   // the footer band: the same depth on every block
    }

    function label(part) {
        const name = part.name || `${part.manufacturer || ''} ${part.model || ''}`.trim() || part.id;
        return part.stage === 'seeded' ? `⚠ seeded — unverified · ${name}` : name;
    }

    const hash = (text) => {
        let h = 0x811c9dc5;
        for (let i = 0; i < text.length; i += 1) { h ^= text.charCodeAt(i); h = Math.imul(h, 0x01000193); }
        return (h >>> 0).toString(16);
    };

    /* A page of parts as one host@1 `schematic`: makers as groups (a maker's seeded
       parts a group of their own), blocks in rows; the CAD builds each block from
       the part. → { message, box } with box the page's extent in mm. */
    function schematic(parts, k, opts) {
        const scale = k || 1;
        const key = (opts && opts.key) || 'library-parts';
        const placements = [];
        const groups = [];
        const used = new Map();
        const bands = new Map();
        for (const part of parts) {
            const id = `${part.maker || ''}${part.stage === 'seeded' ? '|seeded' : ''}`;
            if (!bands.has(id)) bands.set(id, []);
            bands.get(id).push(part);
        }
        let y = 0;
        let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity;
        for (const [id, list] of bands) {
            const seeded = id.endsWith('|seeded');
            groups.push({ id, name: `${list[0].manufacturer || list[0].maker}${seeded ? ' · seeded — unverified' : ''} · ${list.length}`,
                          labelWidth: LAYOUT.rowWidth * scale });
            let x = 0;
            let rowH = 0;
            for (const part of list) {
                const s = blockSize(part);
                if (x > 0 && x + s.w > LAYOUT.rowWidth) { x = 0; y -= rowH + LAYOUT.gap * 2; rowH = 0; }
                used.set(part.id, part);
                placements.push({ ref: part.id, part: part.id, at: [(x + s.w / 2) * scale, (y - s.h / 2) * scale],
                                  group: id, name: label(part), size: [s.w * scale, s.h * scale] });
                x1 = Math.min(x1, x); x2 = Math.max(x2, x + s.w);
                y1 = Math.min(y1, y - s.h); y2 = Math.max(y2, y);
                x += s.w + LAYOUT.gap * 2;
                rowH = Math.max(rowH, s.h);
            }
            y -= rowH + LAYOUT.bandGap;
        }
        const message = { key, hash: hash(JSON.stringify([scale, (opts && opts.page) || '', placements.map((p) => [p.ref, p.name]), groups])),
                          layer: (opts && opts.layer) || 'Library · BIM blocks', parts: Array.from(used.values()),
                          placements, connections: [], groups };
        const air = LAYOUT.groupPad * 2;
        return { message, box: placements.length ? { x1: x1 - air, y1: y1 - air, x2: x2 + air, y2: y2 + air } : null };
    }

    /* ----------------------------------------------------------- the UI */

    /* ------------------------------------------- the parametric filter drawer
       A Digi-Key-style drawer (the owner's reference, ROAD-3570): flies in from the
       right over a backdrop, Esc or ✕ closes it. Header: breadcrumb and title. Top:
       Search Within, the live Results count, Stacked / Scrolling columns. A column per
       facet — its head, its own Search Filter, a checkbox list with counts that narrow
       as boxes are ticked (BIM counts them: each column with every OTHER filter
       applied). Bottom: Apply All, Clear / Reset, Showing N of M, Sort By, 📥 Download
       Table (CSV of the whole filtered result). */
    const FACET_HEADS = {
        category: 'Category', maker: 'Maker', stage: 'Stage', class: 'Class', connector: 'Connector type',
        domain: 'Signal domain', side: 'Port side', port_count: 'Port count', rack_units: 'Rack units',
        power: 'Power', panel: 'Has panel', protocols: 'Has protocols', protocol: 'Protocol'
    };
    const valueLabel = (f, row) => (f === 'stage' && row.value === 'seeded' ? 'seeded — unverified' : String(row.label || row.value));

    function filterDrawer(doc, hooks) {
        const make = (tag, cls, text) => {
            const e = doc.createElement(tag);
            if (cls) e.className = cls;
            if (text !== undefined) e.textContent = text;
            return e;
        };
        const backdrop = make('div', 'abl-drawer-backdrop');
        const aside = make('aside', 'abl-drawer');
        aside.setAttribute('aria-label', 'Parametric part filter');
        aside.innerHTML = `
            <div class="abl-drawer-head">
              <div><div class="abl-crumbs">BIM Library <span>›</span> Parts <span>›</span> <strong class="abl-crumb-last"></strong></div>
                   <h2 class="abl-drawer-title">Parametric Part Filter</h2></div>
              <button type="button" class="abl-drawer-close" title="Close (Esc)">✕ Close</button>
            </div>
            <div class="abl-drawer-top">
              <div class="abl-within"><input type="search" class="abl-within-input" placeholder="Search Within (model, maker, class…)" autocomplete="off"><span>🔍</span></div>
              <div class="abl-count">Results: <strong class="abl-count-top">…</strong></div>
              <div class="abl-modes"><span>Filters</span><div class="abl-mode-group">
                <button type="button" class="abl-mode" data-mode="stacked">Stacked</button>
                <button type="button" class="abl-mode is-on" data-mode="scrolling">Scrolling</button></div></div>
            </div>
            <div class="abl-cols mode-scrolling"></div>
            <div class="abl-drawer-actions">
              <div class="abl-actions-left">
                <button type="button" class="abl-apply">Apply All</button>
                <button type="button" class="abl-reset">Clear / Reset</button>
                <span class="abl-count"><strong class="abl-count-bottom">…</strong> Results</span>
              </div>
              <div class="abl-actions-right">
                <span class="abl-showing"></span>
                <label class="abl-sort">Sort By: <select class="abl-sort-select">
                  <option value="model">Model (A → Z)</option><option value="maker">Maker (A → Z)</option>
                  <option value="ports">Port count (most first)</option><option value="recent">Recently changed</option></select></label>
                <button type="button" class="abl-download" title="Download the whole filtered result as CSV">📥 Download Table</button>
              </div>
            </div>`;
        doc.body.append(backdrop, aside);
        const $ = (sel) => aside.querySelector(sel);
        const cols = $('.abl-cols');
        let picked = {};
        let within = '';
        let timer = 0;
        let seq = 0;

        const drawColumns = (r) => {
            $('.abl-count-top').textContent = r.total;
            $('.abl-count-bottom').textContent = r.total;
            const cur = hooks.current();
            $('.abl-showing').innerHTML = `Showing <strong>${cur.last ? cur.last.parts.length : 0}</strong> of ${r.total} Parts`;
            const scroll = {};
            cols.querySelectorAll('.abl-col-list').forEach((l) => { scroll[l.dataset.facet] = l.scrollTop; });
            const filterText = {};
            cols.querySelectorAll('.abl-col-search').forEach((i) => { filterText[i.dataset.facet] = i.value; });
            cols.innerHTML = '';
            for (const f of Object.keys(FACET_HEADS)) {
                const rows = (r.facets || {})[f];
                if (!rows || !rows.length) continue;
                const col = make('div', 'abl-col');
                col.dataset.col = f;
                const head = make('div', 'abl-col-head', FACET_HEADS[f]);
                const n = (picked[f] || []).length;
                if (n) head.append(make('span', 'abl-col-n', String(n)));
                const sb = make('div', 'abl-col-search-box');
                const si = make('input', 'abl-col-search');
                si.placeholder = 'Search Filter';
                si.dataset.facet = f;
                si.value = filterText[f] || '';
                sb.append(si);
                const listEl = make('div', 'abl-col-list');
                listEl.dataset.facet = f;
                for (const row of rows) {
                    const item = make('label', 'abl-col-item');
                    const on = (picked[f] || []).includes(String(row.value));
                    item.classList.toggle('is-selected', on);
                    const box = make('input');
                    box.type = 'checkbox';
                    box.checked = on;
                    box.dataset.facet = f;
                    box.dataset.value = String(row.value);
                    item.append(box, make('span', 'abl-item-text', valueLabel(f, row)), make('span', 'abl-item-count', String(row.count)));
                    item.title = valueLabel(f, row);
                    listEl.append(item);
                }
                const narrow = () => {
                    const t = si.value.toLowerCase();
                    listEl.querySelectorAll('.abl-col-item').forEach((it) => { it.hidden = !!t && !it.textContent.toLowerCase().includes(t); });
                };
                si.addEventListener('input', narrow);
                narrow();
                col.append(head, sb, listEl);
                cols.append(col);
                listEl.scrollTop = scroll[f] || 0;
            }
        };
        const preview = () => {
            const mine = ++seq;
            clearTimeout(timer);
            timer = setTimeout(async () => {
                try {
                    const r = await hooks.preview(picked, within);
                    if (r && mine === seq) drawColumns(r);
                } catch (err) { $('.abl-count-top').textContent = '—'; }
            }, 150);
        };
        cols.addEventListener('change', (e) => {
            const box = e.target;
            if (!box.dataset || !box.dataset.facet) return;
            const f = box.dataset.facet;
            const set = new Set(picked[f] || []);
            if (box.checked) set.add(box.dataset.value); else set.delete(box.dataset.value);
            picked = Object.assign({}, picked, { [f]: Array.from(set) });
            if (!picked[f].length) delete picked[f];
            preview();
        });
        $('.abl-within-input').addEventListener('input', (e) => { within = e.target.value.trim(); preview(); });
        aside.querySelectorAll('.abl-mode').forEach((b) => {
            b.onclick = () => {
                aside.querySelectorAll('.abl-mode').forEach((x) => x.classList.toggle('is-on', x === b));
                cols.classList.toggle('mode-stacked', b.dataset.mode === 'stacked');
                cols.classList.toggle('mode-scrolling', b.dataset.mode !== 'stacked');
            };
        });
        const close = () => {
            const was = aside.classList.contains('open');
            aside.classList.remove('open');
            backdrop.classList.remove('open');
            if (was && hooks.wide) hooks.wide(false);
        };
        $('.abl-drawer-close').onclick = close;
        backdrop.onclick = close;
        doc.addEventListener('keydown', (e) => { if (e.key === 'Escape' && aside.classList.contains('open')) close(); });
        $('.abl-apply').onclick = async () => { await hooks.apply(picked, within, $('.abl-sort-select').value); close(); };
        $('.abl-reset').onclick = () => { picked = {}; within = ''; $('.abl-within-input').value = ''; preview(); };
        $('.abl-sort-select').onchange = () => hooks.apply(picked, within, $('.abl-sort-select').value);
        $('.abl-download').onclick = async () => {
            const text = await hooks.csv(picked, within, $('.abl-sort-select').value);
            const a = doc.createElement('a');
            a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv' }));
            a.download = 'bim-library.csv';
            doc.body.append(a);
            a.click();
            a.remove();
        };
        return {
            open() {
                const cur = hooks.current();
                picked = JSON.parse(JSON.stringify(cur.filters || {}));
                within = cur.q || '';
                $('.abl-within-input').value = within;
                $('.abl-sort-select').value = cur.sort || 'model';
                $('.abl-crumb-last').textContent = hooks.title();
                if (!aside.classList.contains('open') && hooks.wide) hooks.wide(true);
                aside.classList.add('open');
                backdrop.classList.add('open');
                preview();
            },
            close,
            get element() { return aside; }
        };
    }

    function mount(el, opts) {
        const o = Object.assign({ per: 60, list: true }, opts || {});
        let rerun = () => {};
        /* BIM pushed a change: the page on screen is asked again, so an edited part shows as edited */
        const src = source(Object.assign({}, o, { onChanged: (msg) => { rerun(msg); if (o.onChanged) o.onChanged(msg); } }));
        const doc = el.ownerDocument;
        const make = (tag, cls, text) => {
            const e = doc.createElement(tag);
            if (cls) e.className = cls;
            if (text !== undefined) e.textContent = text;
            return e;
        };
        el.classList.add('abl');
        el.innerHTML = '';
        const search = make('input', 'abl-search');
        search.type = 'search';
        search.placeholder = 'search the BIM library: model, maker, name…';
        const pager = make('div', 'abl-pager');
        const prev = make('button', 'abl-btn abl-prev', '‹');
        const where = make('span', 'abl-where', '');
        const next = make('button', 'abl-btn abl-next', '›');
        pager.append(prev, where, next);
        const total = make('div', 'abl-total', 'loading the library…');
        const tree = make('div', 'abl-tree');
        const list = make('div', 'abl-list');
        const filterBtn = make('button', 'abl-btn abl-filter-open', '⚡ Filters');
        filterBtn.title = 'The parametric filter drawer: every facet, with counts that narrow as you pick';
        const searchRow = make('div', 'abl-search-row');
        searchRow.append(search, filterBtn);
        el.append(searchRow, pager, total, tree);
        if (o.list) el.append(list);

        /* the lens (ROAD-3573) is part of the query: its view and the ids pinned for Compare —
           so every lens shows the same filtered result */
        let query = { q: '', category: '', maker: '', title: '', filters: {}, sort: o.sort || 'model',
                      view: o.view || 'blocks', ids: o.ids || [] };
        /* what the host leaves out (ROAD-3604): on every query, the rail and a removable chip */
        let scope = { exclude: Object.assign({}, o.exclude || {}), physical: !!o.physical };
        const scoped = (q) => Object.assign(q, { exclude: scope.exclude, physical: scope.physical });
        let page = 1;
        let last = null;
        /* the lens page (apk-bim-lens-page.js) listens here: each page drawn, each query asked */
        const listeners = { results: [], state: [], drawer: [] };

        const draw = (r) => {
            last = r;
            where.textContent = r.total
                ? `${(r.page - 1) * r.per + 1}–${(r.page - 1) * r.per + r.parts.length} of ${r.total}` : 'nothing found';
            prev.disabled = r.page <= 1;
            next.disabled = r.page >= r.pages;
            if (o.list) {
                list.innerHTML = '';
                for (const part of r.parts) {
                    const row = make('div', `abl-row${part.stage === 'seeded' ? ' is-seeded' : ''}`);
                    const ports = part.ports_total != null ? part.ports_total : (part.ports || []).reduce((n, p) => n + Math.max(1, Number(p.count) || 1), 0);
                    row.append(make('div', 'abl-row-name', label(part)),
                               make('div', 'abl-row-sub', `${part.manufacturer || part.maker} · ${part.model || ''} · ${ports} port${ports === 1 ? '' : 's'}`));
                    row.title = part.id;
                    row.onclick = () => { if (o.onPart) o.onPart(part); };
                    list.append(row);
                }
            }
            if (o.onResults) o.onResults(Object.assign({ title: query.title }, r));
            for (const fn of listeners.results) fn(Object.assign({ title: query.title }, r));
        };
        /* only the newest query is drawn: over plain GETs (no socket yet) an older answer can
           arrive after a newer one — the start page after a lens's first page */
        let asked = 0;
        const run = async () => {
            const mine = ++asked;
            where.textContent = '…';
            try {
                const r = await src.search(scoped({ q: query.q, category: query.category, maker: query.maker, page, per: o.per,
                                                    filters: query.filters, sort: query.sort, view: query.view, ids: query.ids, own: query.own }));
                if (!r || mine !== asked) return;   // null or stale: superseded by a newer query
                draw(r);
                for (const fn of listeners.state) fn(state());
            } catch (err) {
                where.textContent = `the library did not answer (${err.message})`;
            }
        };
        rerun = () => { if (last) run(); };
        const state = () => ({ q: query.q, category: query.category, maker: query.maker, title: query.title, filters: query.filters,
                               sort: query.sort, view: query.view, ids: query.ids, own: query.own, page, per: o.per,
                               exclude: scope.exclude, physical: scope.physical });
        const choose = (q) => {
            query = Object.assign({ q: '', category: '', maker: '', title: '', filters: query.filters || {}, sort: query.sort || 'model',
                                    view: query.view, ids: query.ids, own: query.own }, q);
            delete query.page;
            delete query.per;
            page = Math.max(1, Number(q && q.page) || 1);
            if (q && q.per) o.per = Number(q.per) || o.per;
            search.value = query.q || '';
            badge();
            return run();
        };
        /* a lens changed: the same query, shown another way (page kept unless given) */
        const lens = (patch) => {
            const p = Object.assign({}, patch || {});
            if (p.per) { o.per = Number(p.per) || o.per; delete p.per; }
            if (p.page) { page = Math.max(1, Number(p.page) || 1); delete p.page; } else if (p.view || p.sort) page = 1;
            query = Object.assign({}, query, p);
            return run();
        };
        const drawer = filterDrawer(doc, {
            /* the drawer opened / closed: a host that docks this app narrow widens it (ROAD-3603) */
            wide: (on) => { for (const fn of listeners.drawer) fn(on); },
            title: () => query.title || 'BIM library',
            /* counts for a selection not applied yet: one row of the same query */
            preview: (filters, q) => src.search(scoped({ q, category: query.category, maker: query.maker, page: 1, per: 1, filters, sort: query.sort })),
            apply: (filters, q, sort) => {
                query = Object.assign({}, query, { filters, q, sort, title: query.title || 'BIM library' });
                search.value = q;
                page = 1;
                badge();
                return run();
            },
            csv: (filters, q, sort) => src.csv(scoped({ q, category: query.category, maker: query.maker, filters, sort })),
            current: () => ({ filters: query.filters, q: query.q, sort: query.sort, last })
        });
        const badge = () => {
            const n = Object.values(query.filters || {}).reduce((a, v) => a + v.length, 0);
            filterBtn.textContent = n ? `⚡ Filters · ${n}` : '⚡ Filters';
            filterBtn.classList.toggle('has-active', n > 0);
        };
        filterBtn.onclick = () => drawer.open();

        /* as the user types: debounced; over the socket each keystroke's query supersedes the last */
        let typing = 0;
        const typed = () => {
            const q = search.value.trim();
            choose({ q, title: q ? `search “${q}”` : 'BIM library' });
        };
        search.addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(typed, o.debounce || 250); });
        search.addEventListener('keydown', (e) => { if (e.key === 'Enter') { clearTimeout(typing); typed(); } });
        prev.onclick = () => { if (last && page > 1) { page -= 1; run(); } };
        next.onclick = () => { if (last && page < last.pages) { page += 1; run(); } };

        const count = (row) => `${row.count}${row.seeded ? ` · ${row.seeded} seeded` : ''}`;
        /* the scope as a chip: what is hidden, and ✕ to show it after all */
        const chip = make('button', 'abl-btn abl-scope');
        chip.hidden = true;
        searchRow.append(chip);
        let railTree = null;
        const drawScope = () => {
            const hidden = railTree ? Array.from(excludedOf(scope, railTree).category || []) : [];
            const other = Object.entries(scope.exclude).filter(([f, v]) => f !== 'category' && v && v.length)
                .map(([f, v]) => `${f}: ${v.join(', ')}`);
            const words = [scope.physical && !hidden.length ? 'non-physical parts' : '', ...hidden, ...other].filter(Boolean);
            chip.hidden = !words.length;
            chip.textContent = `hiding ${words.join(', ')} ✕`;
            chip.title = scope.physical ? 'This host places physical parts only (categories with an IFC type). ✕ shows every part.'
                : 'This host leaves these out. ✕ shows every part.';
        };
        chip.onclick = () => {
            scope = { exclude: {}, physical: false };
            if (railTree) drawRail(railTree);
            run();
        };
        const drawRail = (t) => {
            railTree = t;
            tree.innerHTML = '';
            const out = excludedOf(scope, t);
            drawScope();
            /* ALL is always a choice (owner 2026-11-07): the whole library — no
               category, no maker, no filter, no words — at the top; and under each
               category, every maker of it. */
            const all = make('div', 'abl-all');
            all.append(make('span', 'abl-name', 'All'), make('span', 'abl-count', count({ count: t.total, seeded: t.seeded })));
            all.title = 'Every part in the library: clears the category, maker, filters and search';
            all.onclick = () => choose({ title: 'BIM library', filters: {} });
            tree.append(all);
            for (const cat of t.categories) {
                if (out.category && out.category.has(cat.category)) continue;
                const det = make('details', 'abl-cat');
                const sum = make('summary');
                sum.append(make('span', 'abl-name', cat.category), make('span', 'abl-count', count(cat)));
                sum.onclick = () => choose({ category: cat.category, title: cat.category });
                det.append(sum);
                const every = make('div', 'abl-maker abl-all-makers');
                every.append(make('span', 'abl-name', `All ${cat.category}`), make('span', 'abl-count', count(cat)));
                every.onclick = () => choose({ category: cat.category, title: cat.category });
                det.append(every);
                for (const m of cat.makers) {
                    const row = make('div', 'abl-maker');
                    row.append(make('span', 'abl-name', m.label || m.maker), make('span', 'abl-count', count(m)));
                    row.onclick = () => choose({ category: cat.category, maker: m.maker, title: `${cat.category} › ${m.label || m.maker}` });
                    det.append(row);
                }
                tree.append(det);
            }
        };
        const ready = src.tree().then((t) => {
            total.textContent = `${t.total} parts · ${t.seeded} seeded — unverified${src.kind === 'snapshot' ? ' · offline snapshot' : ''}`;
            drawRail(t);
            /* where to open: `start` true = the whole library, 'first' = the largest category,
               an object = that query */
            const first = t.categories.find((c) => !((excludedOf(scope, t).category || new Set()).has(c.category)));
            if (o.start === 'first' && first) choose({ category: first.category, title: first.category });
            else if (o.start && typeof o.start === 'object') choose(o.start);
            else if (o.start) choose({ title: 'BIM library' });
            return t;
        }).catch((err) => {
            total.textContent = `The BIM library did not answer${o.snapshot ? ', and there is no snapshot of it here' : ''} (${err.message}).`;
            throw err;
        });

        return { ready, choose, lens, state, drawer, data: src, on: (type, fn) => { listeners[type].push(fn); }, search: (q) => { search.value = q; typed(); },
                 goto: (n) => { if (last) { page = Math.max(1, Math.min(n, last.pages)); return run(); } return null; },
                 get source() { return src.kind; }, get last() { return last; } };
    }

    root.APKBimLibrary = { mount, source, schematic, blockSize, label, LAYOUT, excludedOf };
})(typeof globalThis !== 'undefined' ? globalThis : this);
