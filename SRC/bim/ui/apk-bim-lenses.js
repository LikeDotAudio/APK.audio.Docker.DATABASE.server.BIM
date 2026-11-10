// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* THE LIBRARY'S LENSES (ROAD-3573) — other ways to look at the same filtered result.

   The owner (2026-11-06): "I would like a few different ways to view the library… lenses".
   Every lens draws ONE result: the search, the filter drawer, the stage and the page are
   the browser's (apk-bim-library.js mount), shared, and the lens is in the URL (?lens=).
   A lens asks BIM for its shape with ?view= and draws what comes back; its aggregates
   are counted in BIM over the whole result (lenses.py), never here — offline, the
   snapshot path in apk-bim-library.js counts them by the same rules.

     📄 Part         the rail, a list and one part's ports and panel (ROAD-3570's view)
     📖 Catalog      the engineering catalogue (apk-bim-catalog.js, ROAD-3603)
     🧱 Blocks       the page as BIM blocks — on the CAD sheet where the CAD is this page's
                     origin (host@1 is same-origin), drawn here as SVG anywhere else
     📋 Table        sortable rows: ports in / out / control / power, RU, W, connectors,
                     panel, protocols; 📥 CSV of the whole result
     🗂 Cards        media, key specs, a seeded badge
     🔌 Connectors   the page's parts × the result's connector types; a cell filters
     🗄 Rack         the page's racked parts as elevations by RU
     ↔ Compare      2–4 pinned parts, their ports aligned by side · domain · connector
     🧪 Data quality declared / seeded / missing per field, a heat strip per maker
     🃏 Collection   what the bench owns: 🛠 Engineering (the catalogue, owned / missing marked)
                     and 📖 Storybook (a binder, a chapter per category, 3×3 pockets); chips, a HUD,
                     +1 / −1 spares on the shelf — a write on BIM's 8150 (apk-bim-collection.js, ROAD-3574)
     🌐 2D · 🧊 3D · 🪐 4D · 🔬 Analyzer   the VISUALIZER.Like.audio viewer pages, framed and
                     sent the search's parts as records over viz.like.audio/host@1.

   A classic script: sets globalThis.APKBimLenses. */
(function (root) {
    'use strict';

    const LENSES = [
        { id: 'part', icon: '📄', name: 'Part', view: 'blocks', per: 50, hint: 'The list and one part: its ports and front panel' },
        { id: 'catalog', icon: '📖', name: 'Catalog', view: 'table', per: 60, sort: 'catalog', hint: 'The engineering catalogue: category › class, a Visual Catalog or an Engineering Specs Table' },
        { id: 'collection', icon: '🃏', name: 'Collection', view: 'collection', per: 9, hint: 'What the bench owns: an engineering catalogue and a storybook binder, owned / missing / doubles / for trade' },
        { id: 'blocks', icon: '🧱', name: 'Blocks', view: 'blocks', per: 60, hint: 'The page as BIM blocks on a CAD sheet' },
        { id: 'table', icon: '📋', name: 'Table', view: 'table', per: 100, hint: 'Sortable rows; download the whole result as CSV' },
        { id: 'cards', icon: '🗂', name: 'Cards', view: 'cards', per: 48, hint: 'Media, key specs, seeded badge' },
        { id: 'connectors', icon: '🔌', name: 'Connectors', view: 'connectors', per: 60, hint: 'Parts × connector types (a cell filters), and the closed connector vocabulary' },
        { id: 'rack', icon: '🗄', name: 'Rack', view: 'rack', per: 60, sort: 'ru', hint: 'Racked parts as an elevation, by RU' },
        { id: 'compare', icon: '↔', name: 'Compare', view: 'compare', per: 4, hint: 'Pin 2–4 parts (📌 in any lens); ports aligned' },
        { id: 'quality', icon: '🧪', name: 'Data quality', view: 'quality', per: 60, hint: 'Declared / seeded / missing per field; a heat strip per maker' },
        { id: '2d', icon: '🌐', name: '2D', slot: true, per: 500, hint: 'The search in the 2D viewer (VISUALIZER.Like.audio)' },
        { id: '3d', icon: '🧊', name: '3D', slot: true, per: 500, hint: 'The search in the 3D viewer (VISUALIZER.Like.audio)' },
        { id: '4d', icon: '🪐', name: '4D', slot: true, per: 500, hint: 'The search in the 4D viewer (VISUALIZER.Like.audio)' },
        { id: 'analyzer', icon: '🔬', name: 'Analyzer', slot: true, per: 500, hint: 'Every field\'s distribution, outliers and correlations (VISUALIZER.Like.audio)' }
    ];
    const byId = Object.fromEntries(LENSES.map((l) => [l.id, l]));

    const esc = (t) => String(t == null ? '' : t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const nameOf = (p) => p.name || `${p.manufacturer || p.maker || ''} ${p.model || ''}`.trim() || p.id;
    const seededBadge = (p) => (p.stage === 'seeded' ? '<span class="abl-badge is-seeded" title="filled from a seed corpus, not the maker\'s word">⚠ seeded</span>' : '');
    const sides = (p) => p.sides || { in: 0, out: 0, control: 0, power: 0 };
    const pinBtn = (p, ctx) => `<button type="button" class="abl-pin${ctx.pinned.includes(p.id) ? ' is-on' : ''}" data-pin="${esc(p.id)}" title="Pin to ↔ Compare (2–4)">📌</button>`;
    const empty = (text) => `<p class="abl-empty abl-lens-empty">${esc(text)}</p>`;

    /* ------------------------------------------------------------ 📋 Table */
    const COLUMNS = [
        ['name', 'Part', (p) => nameOf(p)], ['maker', 'Maker', (p) => p.manufacturer || p.maker], ['model', 'Model', (p) => p.model],
        ['class', 'Class', (p) => p.class || ''], ['in', 'In', (p) => sides(p).in], ['out', 'Out', (p) => sides(p).out],
        ['control', 'Ctl', (p) => sides(p).control], ['power', 'Pwr', (p) => sides(p).power],
        ['ru', 'RU', (p) => p.rack_units || ''], ['watts', 'W', (p) => p.watts || ''],
        ['connectors', 'Connectors', (p) => Object.keys(p.connectors || {}).join(', ')],
        ['panel', 'Panel', (p) => (p.panel ? '✓' : '')], ['protocols', 'Protocols', (p) => (p.protocols || []).join(', ')],
        ['stage', 'Stage', (p) => (p.stage === 'seeded' ? 'seeded — unverified' : p.stage || '')]
    ];
    function table(el, r, ctx) {
        const key = ctx.tableSort || 'name';
        const dir = ctx.tableDir || 1;
        const col = COLUMNS.find((c) => c[0] === key) || COLUMNS[0];
        const rows = r.parts.slice().sort((a, b) => {
            const x = col[2](a), y = col[2](b);
            return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true })) * dir;
        });
        el.innerHTML = `<div class="abl-lens-tools"><span>${r.total} parts · this page sorted by <b>${esc(col[1])}</b> (click a heading) — the whole result's order is the drawer's Sort By</span>
              <button type="button" class="abl-btn abl-csv">📥 CSV (whole result)</button></div>
            <div class="abl-table-wrap"><table class="abl-table"><thead><tr><th></th>${COLUMNS.map(([k, h]) => `<th data-sort="${k}" class="${k === key ? (dir > 0 ? 'is-asc' : 'is-desc') : ''}">${esc(h)}</th>`).join('')}</tr></thead>
            <tbody>${rows.map((p) => `<tr data-part="${esc(p.id)}" class="${p.stage === 'seeded' ? 'is-seeded' : ''}"><td>${pinBtn(p, ctx)}</td>${COLUMNS.map(([k, , f]) => `<td class="c-${k}">${esc(f(p))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
        el.querySelectorAll('th[data-sort]').forEach((th) => {
            th.onclick = () => { ctx.tableDir = ctx.tableSort === th.dataset.sort ? -dir : 1; ctx.tableSort = th.dataset.sort; table(el, r, ctx); };
        });
        el.querySelector('.abl-csv').onclick = () => ctx.csv();
    }

    /* ------------------------------------------------------------ 🗂 Cards */
    function cards(el, r, ctx) {
        el.innerHTML = `<div class="abl-cards">${r.parts.map((p) => {
            const s = sides(p);
            const media = p.image ? `<img loading="lazy" alt="" src="${esc(p.image)}">`
                : ctx.api ? `<img loading="lazy" alt="" class="is-panel" src="${esc(ctx.api)}/parts/${esc(p.id)}.svg">` : `<span class="abl-card-sym">${esc(p.symbol || '▭')}</span>`;
            return `<article class="abl-card${p.stage === 'seeded' ? ' is-seeded' : ''}" data-part="${esc(p.id)}">
                <div class="abl-card-media">${media}</div>
                <div class="abl-card-body"><div class="abl-card-name">${esc(nameOf(p))}</div>
                  <div class="abl-card-sub">${esc(p.manufacturer || p.maker)} · ${esc(p.model)} · ${esc(p.class || p.category || '')}</div>
                  <div class="abl-card-specs"><span title="inputs">⇥ ${s.in}</span><span title="outputs">↦ ${s.out}</span><span title="control">⌁ ${s.control}</span><span title="power">⏻ ${s.power}</span>
                    ${p.rack_units ? `<span>${esc(p.rack_units)} RU</span>` : ''}${p.watts ? `<span>${esc(p.watts)} W</span>` : ''}</div>
                  <div class="abl-card-foot">${seededBadge(p)}${pinBtn(p, ctx)}</div></div></article>`;
        }).join('') || empty('Nothing on this page.')}</div>`;
    }

    /* ------------------------------------------------------- 🔌 Connectors
       Two faces. MATRIX: the page's parts × the result's connector names. VOCABULARY: the
       closed connector vocabulary (contracts/ifc/connectors.json — the IFC session's: id, family,
       IFC ElectricalConnectionType, gender, pins, default pinout, aliases), by family, each
       entry with how many parts of this result name it (their connector words resolved through
       its aliases, connectors.json's own `normalise` rules); a row filters to those words. */
    function normaliseConnector(text) {
        let t = String(text || '').normalize('NFKC').toLowerCase();
        t = t.replace(/[\u201c\u201d\u2033]/g, '"').replace(/[\u2013\u2014\u2212]/g, '-');
        t = t.replace(/(\d)\s*mm\b/g, '$1 mm').replace(/(\d)\s*inch(es)?\b/g, '$1"');
        return t.replace(/\s+/g, ' ').trim().replace(/[-,;:.\s]+$/, '');
    }
    function vocabIndex(doc) {
        const by = new Map();
        for (const e of doc.connectors || []) for (const a of [e.id, e.subtype, ...(e.aliases || [])]) if (a) by.set(normaliseConnector(a), e.id);
        const resolve = (text) => {
            const t = normaliseConnector(text);
            return by.get(t) || by.get(t.replace(/\s*\([^)]*\)\s*$/, '')) || null;
        };
        return { resolve };
    }
    function vocabulary(el, r, ctx, doc) {
        const idx = vocabIndex(doc);
        const words = new Map();      // connector id → the result's facet words that name it, with their part counts
        for (const row of ((r.facets || {}).connector || [])) {
            const id = idx.resolve(row.value);
            if (!id) continue;
            const w = words.get(id) || { parts: 0, values: [] };
            w.parts += row.count;
            w.values.push(row.value);
            words.set(id, w);
        }
        const fams = new Map();
        for (const e of doc.connectors || []) {
            if (!fams.has(e.family || 'Other')) fams.set(e.family || 'Other', []);
            fams.get(e.family || 'Other').push(e);
        }
        const q = (ctx.vocabQ || '').toLowerCase();
        const hit = (e) => !q || `${e.id} ${e.subtype || ''} ${e.family || ''} ${(e.aliases || []).join(' ')}`.toLowerCase().includes(q);
        const named = Array.from(words.values()).reduce((a, w) => a + w.parts, 0);
        el.querySelector('.abl-vocab').innerHTML = `<div class="abl-lens-tools"><span>${(doc.connectors || []).length} connectors in ${fams.size} families
              (contracts/ifc/connectors.json, ${esc(doc.schema || '')}) · ${words.size} named by this result's parts — a row filters to the words that name it</span>
              <input type="search" class="abl-vocab-q" placeholder="find a connector…" value="${esc(ctx.vocabQ || '')}"></div>
            <div class="abl-table-wrap"><table class="abl-table abl-vocab-table"><thead><tr><th>Connector</th><th>Subtype</th><th>IFC type</th><th>Gender</th><th>Pins</th><th>Default pinout</th><th>Aliases</th><th>Parts here</th></tr></thead><tbody>
            ${Array.from(fams).map(([fam, list]) => {
                const rows = list.filter(hit);
                if (!rows.length) return '';
                return `<tr class="abl-mc-group-row"><th colspan="8">${esc(fam)} <small>${rows.length}</small></th></tr>${rows.map((e) => {
                    const w = words.get(e.id);
                    return `<tr class="${w ? 'is-named' : ''}${e.placeholder ? ' is-placeholder' : ''}" data-vocab="${esc(e.id)}" title="${esc((e.aliases || []).join(' · '))}">
                        <td class="abl-mono">${esc(e.id)}</td><td>${esc(e.subtype || '')}</td><td>${esc(e.ElectricalConnectionType || '')}</td><td>${esc(e.ConnectionGender || '')}</td>
                        <td>${esc(e.pins == null ? '' : e.pins)}</td><td>${esc((e.pinout || []).join(', '))}</td><td>${(e.aliases || []).length}</td><td>${w ? w.parts : ''}</td></tr>`;
                }).join('')}`;
            }).join('')}</tbody></table></div>`;
        const input = el.querySelector('.abl-vocab-q');
        input.oninput = () => { ctx.vocabQ = input.value; vocabulary(el, r, ctx, doc); const i = el.querySelector('.abl-vocab-q'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); };
        el.querySelectorAll('[data-vocab]').forEach((row) => {
            row.onclick = () => { const w = words.get(row.dataset.vocab); if (w) ctx.filterTo('connector', w.values); };
        });
        return named;
    }
    function connectors(el, r, ctx) {
        if (ctx.connFace === 'vocabulary') {
            el.innerHTML = `<div class="abl-mode-group abl-conn-face"><button type="button" class="abl-mode" data-face="matrix">▦ Matrix</button><button type="button" class="abl-mode is-on" data-face="vocabulary">📖 Vocabulary</button></div><div class="abl-vocab">${empty('reading the connector vocabulary…')}</div>`;
            el.querySelectorAll('[data-face]').forEach((b) => { b.onclick = () => { ctx.connFace = b.dataset.face; connectors(el, r, ctx); }; });
            Promise.resolve(ctx.vocab ? ctx.vocab() : null).then((doc) => {
                if (!el.isConnected || ctx.connFace !== 'vocabulary') return;
                if (!doc || !doc.connectors) { el.querySelector('.abl-vocab').innerHTML = empty('The connector vocabulary is not here (contracts/ifc/connectors.json).'); return; }
                vocabulary(el, r, ctx, doc);
            }).catch((err) => { el.querySelector('.abl-vocab').innerHTML = empty(`The connector vocabulary did not answer (${err.message}).`); });
            return;
        }
        connectorsMatrix(el, r, ctx);
        const tools = el.querySelector('.abl-lens-tools');
        if (tools && tools.prepend) {
            const g = el.ownerDocument.createElement('div');
            g.className = 'abl-mode-group abl-conn-face';
            g.innerHTML = '<button type="button" class="abl-mode is-on" data-face="matrix">▦ Matrix</button><button type="button" class="abl-mode" data-face="vocabulary">📖 Vocabulary</button>';
            tools.prepend(g);
            g.querySelectorAll('[data-face]').forEach((b) => { b.onclick = () => { ctx.connFace = b.dataset.face; connectors(el, r, ctx); }; });
        }
    }
    function connectorsMatrix(el, r, ctx) {
        const m = r.matrix || { columns: [] };
        const cols = m.columns.slice(0, 24);
        const picked = (ctx.filters().connector || []);
        if (!cols.length) { el.innerHTML = empty('No connector is named on any part of this result.'); return; }
        const max = Math.max(1, ...r.parts.flatMap((p) => Object.values(p.connectors || {})));
        el.innerHTML = `<div class="abl-lens-tools"><span>${r.total} parts · ${m.types} connector types${m.without ? ` · ${m.without} parts name none` : ''} — columns and their totals are the whole result; rows are this page. A cell or a heading filters to it.</span></div>
            <div class="abl-table-wrap"><table class="abl-matrix"><thead><tr><th class="abl-matrix-corner">part \\ connector</th>${cols.map((c) =>
                `<th data-connector="${esc(c.connector)}" class="${picked.includes(c.connector) ? 'is-picked' : ''}" title="${c.parts} parts · ${c.ports} ports in the result"><span>${esc(c.connector)}</span><small>${c.parts}</small></th>`).join('')}</tr></thead>
            <tbody>${r.parts.map((p) => `<tr><th data-part="${esc(p.id)}" title="${esc(p.id)}">${esc(nameOf(p))}</th>${cols.map((c) => {
                const n = (p.connectors || {})[c.connector] || 0;
                return `<td data-connector="${esc(c.connector)}" style="--abl-heat:${n ? (0.18 + 0.82 * n / max).toFixed(2) : 0}">${n || ''}</td>`;
            }).join('')}</tr>`).join('')}</tbody></table></div>`;
        el.querySelectorAll('[data-connector]').forEach((cell) => {
            cell.onclick = () => ctx.filterBy('connector', cell.dataset.connector);
        });
    }

    /* ------------------------------------------------------------- 🗄 Rack */
    const RACK_U = 42;
    function rack(el, r, ctx) {
        const agg = r.rack || { racked: 0, unracked: 0, ru_total: 0, by_ru: [] };
        const racked = r.parts.filter((p) => Number(p.rack_units) > 0);
        const loose = r.parts.filter((p) => !(Number(p.rack_units) > 0));
        const racks = [[]];
        let used = 0;
        for (const p of racked) {
            const u = Math.max(1, Math.ceil(Number(p.rack_units)));
            if (used + u > RACK_U) { racks.push([]); used = 0; }
            racks[racks.length - 1].push(p);
            used += u;
        }
        const px = 14;   // one RU on screen
        el.innerHTML = `<div class="abl-lens-tools"><span>${agg.racked} racked (${agg.ru_total} RU in all) · ${agg.unracked} not rack-mounted, in the whole result —
              heights: ${agg.by_ru.map((b) => `${b.ru} RU × ${b.count}`).join(' · ') || 'none'}. This page in ${RACK_U} U racks:</span></div>
            <div class="abl-racks">${racked.length ? racks.map((list, i) => {
                let u = RACK_U;
                return `<figure class="abl-rack"><figcaption>Rack ${i + 1}</figcaption><div class="abl-rack-frame" style="height:${RACK_U * px}px">${list.map((p) => {
                    const h = Math.max(1, Math.ceil(Number(p.rack_units)));
                    const top = (RACK_U - u) * px;
                    u -= h;
                    return `<div class="abl-rack-unit${p.stage === 'seeded' ? ' is-seeded' : ''}" data-part="${esc(p.id)}" style="top:${top}px;height:${h * px - 1}px" title="${esc(nameOf(p))} · ${esc(p.rack_units)} RU">
                        <span class="abl-rack-u">U${RACK_U - (top / px)}</span><span class="abl-rack-name">${esc(nameOf(p))}</span><span class="abl-rack-h">${esc(p.rack_units)}U</span></div>`;
                }).join('')}</div></figure>`;
            }).join('') : empty('No part on this page has a rack height. Sort By rack units, or filter Rack units in the drawer.')}</div>
            ${loose.length ? `<details class="abl-loose"><summary>${loose.length} on this page not rack-mounted</summary>${loose.map((p) => `<span data-part="${esc(p.id)}">${esc(nameOf(p))}</span>`).join('')}</details>` : ''}`;
    }

    /* ---------------------------------------------------------- ↔ Compare */
    function compare(el, r, ctx) {
        if (ctx.pinned.length < 2) {
            el.innerHTML = empty(`Pin 2–4 parts with 📌 in any lens to compare them (${ctx.pinned.length} pinned).`)
                + (ctx.pinned.length ? `<p class="abl-empty">Pinned: ${ctx.pinned.map(esc).join(', ')} <button type="button" class="abl-btn abl-unpin-all">clear</button></p>` : '');
            const b = el.querySelector('.abl-unpin-all');
            if (b) b.onclick = () => ctx.unpinAll();
            return;
        }
        const parts = r.parts;
        const key = (x) => `${x.side || 'out'} · ${x.domain || '—'} · ${x.connector || '—'}`;
        const rows = new Map();
        for (const p of parts) for (const x of p.ports || []) {
            const k = key(x);
            if (!rows.has(k)) rows.set(k, { k, side: x.side || '', per: {} });
            const row = rows.get(k);
            row.per[p.id] = row.per[p.id] || { n: 0, groups: [] };
            row.per[p.id].n += Math.max(1, Number(x.count) || 1);
            row.per[p.id].groups.push(x.group || x.terminal || '');
        }
        const order = { input: 0, output: 1, bidirectional: 2, supply: 3 };
        const list = Array.from(rows.values()).sort((a, b) => (order[a.side] ?? 9) - (order[b.side] ?? 9) || a.k.localeCompare(b.k));
        const spec = [['Maker', (p) => p.manufacturer || p.maker], ['Model', (p) => p.model], ['Category', (p) => p.category], ['Class', (p) => p.class],
            ['Stage', (p) => p.stage], ['Ports', (p) => p.ports_total], ['RU', (p) => p.rack_units], ['W', (p) => p.watts],
            ['Size (mm)', (p) => (p.width_mm ? `${p.width_mm} × ${p.height_mm || '?'} × ${p.depth_mm || '?'}` : '')]];
        el.innerHTML = `<div class="abl-lens-tools"><span>${parts.length} pinned · ports aligned by side · domain · connector</span><button type="button" class="abl-btn abl-unpin-all">clear pins</button></div>
            <div class="abl-table-wrap"><table class="abl-compare"><thead><tr><th></th>${parts.map((p) => `<th data-part="${esc(p.id)}">${esc(nameOf(p))} ${seededBadge(p)} <button type="button" class="abl-pin is-on" data-pin="${esc(p.id)}" title="unpin">✕</button></th>`).join('')}</tr></thead>
            <tbody>${spec.map(([h, f]) => `<tr class="is-spec"><th>${esc(h)}</th>${parts.map((p) => `<td>${esc(f(p) == null ? '' : f(p))}</td>`).join('')}</tr>`).join('')}
            ${list.map((row) => {
                const ns = parts.map((p) => (row.per[p.id] || {}).n || 0);
                const same = ns.every((n) => n === ns[0]);
                return `<tr class="${same ? '' : 'is-diff'}"><th>${esc(row.k)}</th>${parts.map((p, i) => {
                    const c = row.per[p.id];
                    return `<td title="${esc(c ? c.groups.join(', ') : '')}">${c ? `<b>${ns[i]}</b> <small>${esc(c.groups.slice(0, 3).join(', '))}${c.groups.length > 3 ? '…' : ''}</small>` : '—'}</td>`;
                }).join('')}</tr>`;
            }).join('')}</tbody></table></div>`;
        el.querySelector('.abl-unpin-all').onclick = () => ctx.unpinAll();
    }

    /* ------------------------------------------------------ 🧪 Data quality */
    function quality(el, r, ctx) {
        const q = r.quality;
        if (!q) { el.innerHTML = empty('No quality figures came back.'); return; }
        const pct = (n) => (q.total ? (100 * n / q.total) : 0).toFixed(1);
        el.innerHTML = `<div class="abl-lens-tools"><span>${q.total} parts in the result · ${q.makers_total} makers — what each field is: declared (the maker's word), seeded (unverified), missing</span></div>
            <div class="abl-quality">${q.fields.map((f) => `<div class="abl-q-row"><span class="abl-q-label">${esc(f.label)}</span>
                <span class="abl-q-bar" title="declared ${f.declared} · seeded ${f.seeded} · missing ${f.missing}">
                  <i class="is-declared" style="width:${pct(f.declared)}%"></i><i class="is-seeded" style="width:${pct(f.seeded)}%"></i><i class="is-missing" style="width:${pct(f.missing)}%"></i></span>
                <span class="abl-q-n">${f.declared} · <em>${f.seeded}</em> · <s>${f.missing}</s></span></div>`).join('')}
              <div class="abl-q-legend"><span><i class="is-declared"></i> declared</span><span><i class="is-seeded"></i> seeded — unverified</span><span><i class="is-missing"></i> missing</span></div></div>
            <h3 class="abl-lens-h">Heat strip per maker <small>— how much of each field a maker fills (largest ${q.makers.length} makers in the result; click one to filter)</small></h3>
            <div class="abl-table-wrap"><table class="abl-heat"><thead><tr><th>maker</th><th>parts</th>${q.fields.map((f) => `<th title="${esc(f.label)}"><span>${esc(f.label)}</span></th>`).join('')}</tr></thead>
            <tbody>${q.makers.map((m) => `<tr><th data-maker="${esc(m.maker)}">${esc(m.label)}</th><td>${m.total}${m.seeded ? ` <small>· ${m.seeded}⚠</small>` : ''}</td>${q.fields.map((f) => {
                const v = m.fill[f.field] || 0;
                return `<td style="--abl-heat:${v.toFixed(2)}" title="${esc(m.label)} · ${esc(f.label)}: ${Math.round(v * 100)}%"></td>`;
            }).join('')}</tr>`).join('')}</tbody></table></div>`;
        el.querySelectorAll('[data-maker]').forEach((th) => { th.onclick = () => ctx.filterBy('maker', th.dataset.maker); });
    }

    /* ------------------------------------------------------------- 🧱 Blocks
       On the CAD sheet when the CAD is this page's own origin: the gateway, apk.audio, and
       :8160 too — the library app passes the CAD's files through (libraryapp.py APK_BIM_CAD),
       so the CAD is the library's plugin wherever the library opens (owner, 2026-11-07).
       host@1 refuses another origin, so where no CAD answers the blocks are drawn here as
       SVG from the same schematic the CAD would get (APKBimLibrary.schematic). */
    const CAD_PROTOCOL = 'cad.like.audio/host@1';
    const CAD_PATH = '/APK:Softapps/EDITORS/EDITORS.CAD.Like.audio/dist/index.html';
    let cadProbe = null;
    function cadAvailable(ctx) {
        if (ctx.cad === '' || ctx.cad === 'off') return Promise.resolve(null);
        if (!cadProbe) {
            const url = new URL(ctx.cad || CAD_PATH, location.href);
            cadProbe = url.origin !== location.origin || typeof fetch !== 'function' ? Promise.resolve(null)
                : fetch(url.href, { method: 'HEAD', cache: 'no-store' }).then((res) => (res.ok ? url.href : null)).catch(() => null);
        }
        return cadProbe;
    }
    /* THE SCHEMATIC SYMBOL of one part (the owner, 2026-11-10: "it should also display the
       schematic symbol in the bim browser"): its ports as named pins, KiCad's way — inputs
       on the left, outputs on the right, control on top, power below — maker over the body,
       model under it, each pin's connector beside its name. Drawn from the part's ports
       alone, so the offline snapshot draws it too. A port of count n is n pins (≤ 16 drawn,
       the rest said). → an <svg> string. */
    function symbolSvg(p) {
        const PITCH = 20, LEAD = 22, CH = 6.6, MAX = 16;
        const sides = { left: [], right: [], top: [], bottom: [] };
        let hidden = 0;
        for (const port of (p && p.ports) || []) {
            const side = port.domain === 'power' || port.side === 'supply' ? 'bottom'
                : port.domain === 'control' || port.side === 'bidirectional' ? 'top'
                    : port.side === 'input' ? 'left' : 'right';
            const n = Math.max(1, Number(port.count) || 1);
            const name = String(port.group || port.terminal || port.name || port.domain || '?');
            for (let i = 0; i < n; i += 1) {
                if (sides[side].length >= MAX) { hidden += 1; continue; }
                sides[side].push({ name: n > 1 ? `${name} ${i + 1}` : name, conn: port.connector || '',
                                   domain: String(port.domain || 'other').toLowerCase().replace(/[^a-z0-9]+/g, '-') });
            }
        }
        const label = (pin) => pin.name + (pin.conn ? ` [${pin.conn}]` : '');
        const widest = (list) => list.reduce((m, pin) => Math.max(m, label(pin).length), 0) * CH;
        const across = Math.max(sides.top.length, sides.bottom.length);
        const vert = (list) => list.reduce((m, pin) => Math.max(m, label(pin).length), 0) * CH;
        const W = Math.max(140, widest(sides.left) + widest(sides.right) + 40, (across + 1) * PITCH);
        const H = Math.max(80, (Math.max(sides.left.length, sides.right.length) + 1) * PITCH,
                           vert(sides.top) + vert(sides.bottom) + 40);
        const padX = LEAD + 4, padTop = (sides.top.length ? LEAD : 0) + 22, padBottom = (sides.bottom.length ? LEAD : 0) + 26;
        const x0 = padX, y0 = padTop;
        let pins = '';
        const pin = (x1, y1, x2, y2, tx, ty, anchor, rot, d) => {
            pins += `<g class="abl-sym-pin is-${d.domain}"><line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/><circle cx="${x1}" cy="${y1}" r="2"/>`
                + `<text x="${tx}" y="${ty}" text-anchor="${anchor}"${rot ? ` transform="rotate(-90 ${tx} ${ty})"` : ''}>${esc(d.name)}${d.conn ? `<tspan class="abl-sym-conn"> ${esc(d.conn)}</tspan>` : ''}</text></g>`;
        };
        const step = (count, span) => span / (count + 1);
        sides.left.forEach((d, i) => { const y = y0 + (i + 1) * step(sides.left.length, H); pin(x0 - LEAD, y, x0, y, x0 + 5, y, 'start', false, d); });
        sides.right.forEach((d, i) => { const y = y0 + (i + 1) * step(sides.right.length, H); pin(x0 + W + LEAD, y, x0 + W, y, x0 + W - 5, y, 'end', false, d); });
        sides.top.forEach((d, i) => { const x = x0 + (i + 1) * step(sides.top.length, W); pin(x, y0 - LEAD, x, y0, x, y0 + 5, 'end', true, d); });
        sides.bottom.forEach((d, i) => { const x = x0 + (i + 1) * step(sides.bottom.length, W); pin(x, y0 + H + LEAD, x, y0 + H, x, y0 + H - 5, 'start', true, d); });
        const VW = W + 2 * padX, VH = H + padTop + padBottom;
        const maker = p.manufacturer || p.maker || '';
        const model = p.model || p.name || p.id || '';
        return `<svg class="abl-symbol${p.stage === 'seeded' ? ' is-seeded' : ''}" viewBox="0 0 ${VW} ${VH}" width="${VW}" height="${VH}" role="img" aria-label="Schematic symbol of ${esc(maker)} ${esc(model)}">`
            + `<text class="abl-sym-ref" x="${x0}" y="${padTop - (sides.top.length ? LEAD : 0) - 8}">${esc(maker)}</text>`
            + `<rect class="abl-sym-body" x="${x0}" y="${y0}" width="${W}" height="${H}"/>${pins}`
            + `<text class="abl-sym-value" x="${x0}" y="${y0 + H + (sides.bottom.length ? LEAD : 0) + 18}">${esc(model)}${hidden ? `<tspan class="abl-sym-conn"> · ${hidden} more pin${hidden === 1 ? '' : 's'} not drawn</tspan>` : ''}</text>`
            + (sides.left.length + sides.right.length + sides.top.length + sides.bottom.length ? ''
                : `<text class="abl-sym-conn" x="${x0 + W / 2}" y="${y0 + H / 2}" text-anchor="middle">no ports declared</text>`)
            + '</svg>';
    }

    function blocksSvg(r) {
        const s = root.APKBimLibrary.schematic(r.parts, 1, { page: 'lens' });
        const box = s.box;
        if (!box) return empty('Nothing on this page.');
        const W = box.x2 - box.x1, H = box.y2 - box.y1;
        const groups = new Map(s.message.groups.map((g) => [g.id, g]));
        const parts = new Map(r.parts.map((p) => [p.id, p]));
        const seenGroup = new Set();
        let out = '';
        for (const pl of s.message.placements) {
            const [cx, cy] = pl.at, [w, h] = pl.size;
            const x = cx - w / 2 - box.x1, y = box.y2 - (cy + h / 2);
            if (!seenGroup.has(pl.group)) {
                seenGroup.add(pl.group);
                out += `<text class="abl-svg-group" x="${x}" y="${y - 10}">${esc(groups.get(pl.group).name)}</text>`;
            }
            const p = parts.get(pl.part) || {};
            const per = { input: [], output: [], control: [], power: [] };
            for (const port of p.ports || []) {
                const side = port.domain === 'power' || port.side === 'supply' ? 'power' : port.domain === 'control' ? 'control' : port.side === 'input' ? 'input' : 'output';
                for (let i = 0; i < Math.min(Math.max(1, Number(port.count) || 1), 16); i += 1) per[side].push(port);
            }
            let ticks = '';
            per.input.forEach((_, i) => { const ty = y + (i + 1) * h / (per.input.length + 1); ticks += `<line x1="${x - 6}" y1="${ty}" x2="${x}" y2="${ty}"/>`; });
            per.output.forEach((_, i) => { const ty = y + (i + 1) * h / (per.output.length + 1); ticks += `<line x1="${x + w}" y1="${ty}" x2="${x + w + 6}" y2="${ty}"/>`; });
            per.control.forEach((_, i) => { const tx = x + (i + 1) * w / (per.control.length + 1); ticks += `<line x1="${tx}" y1="${y - 6}" x2="${tx}" y2="${y}"/>`; });
            per.power.forEach((_, i) => { const tx = x + (i + 1) * w / (per.power.length + 1); ticks += `<line x1="${tx}" y1="${y + h}" x2="${tx}" y2="${y + h + 6}"/>`; });
            out += `<g class="abl-svg-block${p.stage === 'seeded' ? ' is-seeded' : ''}" data-part="${esc(pl.part)}"><title>${esc(pl.name)}</title>
                <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="3"/><g class="abl-svg-ticks">${ticks}</g>
                <text x="${x + w / 2}" y="${y + h / 2}" font-size="${Math.min(14, Math.max(8, w / 6))}">${esc((p.model || pl.name).slice(0, 22))}</text></g>`;
        }
        return `<svg class="abl-blocks-svg" viewBox="-20 -30 ${W + 40} ${H + 50}" preserveAspectRatio="xMidYMin meet">${out}</svg>`;
    }
    function blocks(el, r, ctx) {
        el.innerHTML = `<div class="abl-lens-tools"><span>${r.parts.length} of ${r.total} parts on this page as their BIM blocks — makers as groups, a maker's seeded parts a group of their own</span><span class="abl-blocks-where"></span></div>
            <div class="abl-blocks-stage">${blocksSvg(r)}</div>`;
        const where = el.querySelector('.abl-blocks-where');
        where.textContent = 'drawn here (SVG)';
        cadAvailable(ctx).then((url) => {
            if (!url || !el.isConnected) return;
            const stage = el.querySelector('.abl-blocks-stage');
            const frame = document.createElement('iframe');
            frame.className = 'abl-cad';
            frame.title = 'The page on a CAD sheet';
            const s = root.APKBimLibrary.schematic(r.parts, 1, { page: `${r.page}` });
            let ready = false;
            const send = (type, msg) => frame.contentWindow && frame.contentWindow.postMessage(Object.assign({ protocol: CAD_PROTOCOL, type }, msg || {}), location.origin);
            const place = () => {
                send('layer', { name: 'Library · BIM blocks', color: '#d8dee9' });
                send('schematic', Object.assign({}, s.message, { key: 'library-lens', layer: 'Library · BIM blocks' }));
                if (s.box) setTimeout(() => send('fit', { box: s.box }), 150);
            };
            const onMessage = (event) => {
                if (!frame.isConnected) { window.removeEventListener('message', onMessage); return; }
                const msg = event.data;
                if (event.source !== frame.contentWindow || event.origin !== location.origin || !msg || msg.protocol !== CAD_PROTOCOL) return;
                if (msg.type === 'ready') { send('session'); send('tool', { id: 'select' }); setTimeout(() => { if (!ready) { ready = true; place(); } }, 1500); }
                else if (msg.type === 'session') {
                    const session = msg.session;
                    if (!ready && session && session.units !== 'mm' && session.docSnapshot) {
                        Object.assign(session, { units: 'mm', gridSize: 10, currentFileName: 'BIM library' });
                        send('open', { session });
                    }
                    if (!ready) { ready = true; place(); }
                } else if (msg.type === 'pick' && msg.host && msg.host.key === 'library-lens' && msg.host.ref) ctx.openPart(msg.host.ref);
            };
            window.addEventListener('message', onMessage);
            frame.src = `${url}#/drawing?host=library`;
            stage.innerHTML = '';
            stage.appendChild(frame);
            where.textContent = 'on the CAD sheet (same origin)';
        });
    }

    /* ----------------------------------------- 🌐 🧊 🪐 🔬 the viewers (VISUALIZER.Like.audio)
       Four viewer pages from one bundle, framed and driven over viz.like.audio/host@1 (its
       README): the viewer says `ready` to '*'; this page sends `data` {title, records, schema}
       — the parts of the current search — and again whenever the search changes; the viewer
       answers `fields`, then `pick` {id} (→ that part's card), `select` {ids} and `view` {view}
       (remembered, sent back as schema.view). A part opened here is sent as `select` {ids}.

       WHERE THE VIEWERS ARE, as for the library itself: ?viewer_<id>=<url> for one page, or
       ?viewers=<dir>, else the Softapps tree beside this page — this origin when it serves
       one (the gateway, :8080, the static site), and on the app's own :8160 the same host's
       :8080 — and when that does not answer, the published copy on apk.audio. */
    const VIZ = 'viz.like.audio/host@1';
    const VIZ_PATH = '/APK:Softapps/VISUALIZER/VISUALIZER.Like.audio/dist/';
    const VIZ_PUBLIC = 'https://apk.audio/APK%3ASoftapps/VISUALIZER/VISUALIZER.Like.audio/dist/';
    const VIZ_RECORDS = 2000;
    let vizBase = null;
    function viewerBase(ctx) {
        if (ctx.viewerDir) return Promise.resolve(ctx.viewerDir.replace(/\/?$/, '/'));
        if (!vizBase) {
            const own = location.protocol === 'http:' && /\/library\/?$/.test(location.pathname)
                ? `http://${location.hostname}:8080${VIZ_PATH}` : new URL(VIZ_PATH, location.href).href;
            vizBase = typeof fetch !== 'function' ? Promise.resolve(own)
                : fetch(`${own}analyzer.html`, { method: 'HEAD', mode: new URL(own).origin === location.origin ? 'same-origin' : 'no-cors', cache: 'no-store' })
                    .then((res) => (res.type === 'opaque' || res.ok ? own : VIZ_PUBLIC)).catch(() => VIZ_PUBLIC);
        }
        return vizBase;
    }
    function slot(el, r, ctx, lens) {
        const v = ctx.viz || (ctx.viz = {});
        let live = v[lens.id];
        const send = (msg) => live && live.frame.contentWindow && live.frame.contentWindow.postMessage(Object.assign({ protocol: VIZ }, msg), live.origin);
        const sendData = async () => {
            if (!live || !live.ready) return;
            const records = ctx.allParts ? await ctx.allParts(r, VIZ_RECORDS) : r.parts;
            const st = ctx.state();
            const what = st.q ? `“${st.q}”` : st.category || 'all parts';
            live.tools.textContent = `${records.length} of ${r.total} parts of this search, sent to the ${lens.name} viewer (${live.where})`;
            send({ type: 'data', title: `BIM library — ${what}`, records,
                   schema: Object.assign({ id: 'id', label: 'name' }, live.view ? { view: live.view } : {}) });
        };
        if (live && live.frame.isConnected && el.contains(live.frame)) { live.r = r; sendData(); return; }
        el.innerHTML = `<div class="abl-lens-tools"><span class="abl-viz-tools">finding the ${esc(lens.name)} viewer…</span><span class="abl-viz-sel"></span></div>
            <div class="abl-viz-stage"></div>`;
        live = v[lens.id] = { ready: false, view: live && live.view, tools: el.querySelector('.abl-viz-tools'), sel: el.querySelector('.abl-viz-sel'), r };
        viewerBase(ctx).then((base) => {
            if (!el.isConnected || typeof document === 'undefined') return;
            const url = (ctx.viewers && ctx.viewers[lens.id]) || `${base}${lens.id}.html`;
            const frame = document.createElement('iframe');
            frame.className = 'abl-viewer';
            frame.title = `${lens.name} viewer`;
            live.frame = frame;
            live.origin = new URL(url, location.href).origin;
            live.where = url.indexOf(VIZ_PUBLIC) === 0 ? 'the published copy on apk.audio' : new URL(url, location.href).host;
            const onMessage = (e) => {
                if (!frame.isConnected) { window.removeEventListener('message', onMessage); return; }
                const m = e.data;
                if (e.source !== frame.contentWindow || !m || m.protocol !== VIZ) return;
                if (m.type === 'ready') { live.ready = true; sendData(); }
                else if (m.type === 'pick' && m.id != null) ctx.openPart(String(m.id));
                else if (m.type === 'select') live.sel.textContent = `${(m.ids || []).length} selected in the viewer${m.reason ? ` (${m.reason})` : ''}`;
                else if (m.type === 'view' && m.view) live.view = m.view;
            };
            window.addEventListener('message', onMessage);
            live.select = (ids) => send({ type: 'select', ids });
            frame.src = url;
            el.querySelector('.abl-viz-stage').appendChild(frame);
            live.tools.textContent = `the ${lens.name} viewer (${live.where}) is loading…`;
        });
    }

    const RENDER = { table, cards, connectors, rack, compare, quality, blocks };

    /* Draw lens `id` for result `r` into `el`. ctx: { api, pinned, filters(), filterBy(f, v),
       csv(), openPart(id), unpinAll(), viewers, cad } — the page (library.html) gives it. */
    function render(el, id, r, ctx) {
        const lens = byId[id] || byId.part;
        el.dataset.lens = lens.id;
        if (lens.slot) return slot(el, r, ctx, lens);
        if (lens.id === 'catalog') { if (r && r.parts) root.APKBimCatalog.render(el, r, ctx); return null; }
        if (lens.id === 'collection') {
            if (r && r.parts && !r.collection) { el.innerHTML = empty(r.source === 'snapshot' ? 'This snapshot carries no collection.json: publish it again for what the bench owns.' : '…'); return null; }
            if (r && r.parts) root.APKBimCollection.render(el, r, ctx);
            return null;
        }
        const f = RENDER[lens.id];
        if (!f) return null;
        if (!r || !r.parts) { el.innerHTML = empty('…'); return null; }
        f(el, r, ctx);
        return null;
    }

    root.APKBimLenses = { LENSES, byId, render, blocksSvg, symbolSvg, esc, nameOf, normaliseConnector, vocabIndex };
})(typeof globalThis !== 'undefined' ? globalThis : this);
