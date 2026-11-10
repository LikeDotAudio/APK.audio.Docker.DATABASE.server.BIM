// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* THE ENGINEERING CATALOGUE FACE — 📖 Catalog and 🃏 Collection's Engineering face (ROAD-3603).

   The owner (2026-11-06): "and there should also be 'Catalog'". The McMaster-Carr-style
   "by job" face first drawn for Collection mode (Cards.kuzub.com collection.php's Visual
   Catalog + Engineering Specs Table), here on its own: categories down the left with their
   counts, the result grouped category › sub-category (class), drawn as
     🖼 VISUAL CATALOG          a grid of part cards under each category › class heading
     📊 ENGINEERING SPECS TABLE  one row per part: part number, model, maker, ports in / out /
                                control / power, RU, W, connectors, stage
   A category in the side list narrows the search to it (a page per category, the shared
   pager walks it). A part clicked is the library's own pick: its card when browsing, placed
   by the host ({bim, ref}) when the app is embedded to pick.

   No ownership here: Catalog is every part. 🃏 Collection (apk-bim-collection.js, ROAD-3574)
   calls the same render with a `face` that adds owned / missing marks and its +1 / −1.

     APKBimCatalog.render(el, r, ctx, face?)
       r     a search answer shaped by view=table (rich rows) and sort=catalog
       ctx   { state(), chooseCategory(cat), catalogMode, … } — the lens page's
       face  optional hooks: title, categories(r) → [{category, label}], status(p) → {cls, text},
             extra(p) → html (in a card and a row), headExtra / cellExtra(p) (table), banner(r)

   THE MAIN PAGE AND THE DIG-IN (owner, 2026-11-07: "a main page where people can pick by
   mnemonic", "then it should dig in deeper with sub filters on the side … and a list of the
   available sub settings"). Two more views, before the two above:
     🗂 HOME          every category a section, every kind (class) in it a tile: its MNEMONIC
                      (a short letter code from the kind's name, unique across the library —
                      Cardioid Condenser Microphone → CCM), its category's glyph, its count. Type a mnemonic to jump; click a tile to dig in. Read
                      from the tree (GET /tree: each category's `classes`, largest first).
     📑 PRODUCTS      the dig-in: "Filter by" down the side — every facet of the result and its
                      values with counts (only the ones that still narrow it), a click toggles a
                      sub filter; the result as one section per kind: its description, its best
                      panel drawings, and a spec table grouped by maker.
   With nothing chosen the catalogue opens on Home; with a category, kind or words, on Products.

   A classic script: sets globalThis.APKBimCatalog. */
(function (root) {
    'use strict';

    const esc = (t) => String(t == null ? '' : t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const nameOf = (p) => p.name || `${p.manufacturer || p.maker || ''} ${p.model || ''}`.trim() || p.id;
    const SYMBOLS = { Audio: '🎚', Microphones: '🎤', Video: '🎥', Network: '🔀', Control: '🎛', Power: '🔌',
                      Infrastructure: '🗄', 'Test & Measurement': '📟', Computing: '💻', Accessories: '🧰' };
    const symbol = (p) => p.symbol || SYMBOLS[p.category] || '▭';
    const count = (rows, value) => ((rows || []).find((x) => String(x.value) === String(value)) || {}).count;

    /* the catalogue's own defaults: every part, its stage as its status, the result's counts */
    const CATALOG = {
        title: 'Catalog',
        status: (p) => (p.stage === 'seeded' ? { cls: 'is-seeded-status', text: '⚠ seeded' } : { cls: '', text: p.stage === 'declared' ? 'declared' : (p.stage || '') }),
        categories: (r) => ((r.facets || {}).category || []).map((x) => ({ category: x.value, label: `${x.count}` })),
        allLabel: (r) => `${(((r.facets || {}).category) || []).reduce((a, x) => a + x.count, 0)}`,
        groupLabel: (r, g) => { const n = count((r.facets || {}).class, g.cls); return n != null ? `${n} in this category` : `${g.parts.length} on this page`; },
        banner: (r) => `${r.total} parts · showing ${r.parts.length} (page ${r.page} of ${r.pages}) · by category › class`,
        extra: () => '',
        headExtra: '',
        cellExtra: () => ''
    };

    /* ------------------------------------------------------- mnemonics */
    const SKIP = new Set(['and', 'with', 'of', 'the', 'by', 'for', 'a']);
    function baseMnemonic(name) {
        const words = String(name || '').replace(/\(.*?\)/g, ' ').split(/[^A-Za-z0-9]+/).filter((w) => w && !SKIP.has(w.toLowerCase()));
        if (!words.length) return '?';
        if (words.length === 1) return /^[A-Z0-9]{2,5}$/.test(words[0]) ? words[0] : words[0].slice(0, 3).toUpperCase();
        return words.map((w) => (/^\d/.test(w) ? w : w[0].toUpperCase())).join('').slice(0, 5);
    }
    /* one code per kind across the whole library: a collision grows from the last word's letters, then a number */
    function mnemonics(tree) {
        const taken = new Map(), out = new Map();
        for (const c of (tree && tree.categories) || []) {
            for (const k of c.classes || []) {
                const key = `${c.category}\u0000${k.class}`;
                const last = String(k.class || '').split(/[^A-Za-z0-9]+/).filter(Boolean).pop() || 'X';
                let code = baseMnemonic(k.class || c.category), i = 1;
                while (taken.has(code) && i < last.length) code = baseMnemonic(k.class) + last.slice(1, ++i).toUpperCase();
                let n = 2; const stem = code;
                while (taken.has(code)) code = `${stem}${n++}`;
                taken.set(code, key);
                out.set(key, code);
            }
        }
        return out;
    }
    const svgUrl = (ctx, id) => (ctx.api && id ? `${String(ctx.api).replace(/\/$/, '')}/parts/${id}.svg` : '');
    const HOME_TILES = 24;
    const modeBar = (mode, f) => `<div class="abl-mode-group">
        <button type="button" class="abl-mode${mode === 'home' ? ' is-on' : ''}" data-mc="home">🗂 Home</button>
        <button type="button" class="abl-mode${mode === 'page' ? ' is-on' : ''}" data-mc="page">📑 Products</button>
        <button type="button" class="abl-mode${mode === 'visual' ? ' is-on' : ''}" data-mc="visual">🖼 Visual Catalog</button>
        <button type="button" class="abl-mode${mode === 'table' ? ' is-on' : ''}" data-mc="table">📊 Engineering Specs Table</button></div>`;

    /* The breadcrumb's first two steps are links (the owner, 2026-11-07): BIM Library → the
       whole library, the lens's name → its own start; both shake the filters off (lens page
       ctx.home / ctx.lensHome). */
    const crumbs = (f) => `<button type="button" class="abl-crumb-link" data-crumb="home" title="The whole BIM library — every filter off">BIM Library</button> <span>›</span> `
        + `<button type="button" class="abl-crumb-link" data-crumb="lens" title="${esc(f.title)} from the start — every filter off">${esc(f.title)}</button> <span>›</span>`;
    const wireCrumbs = (el, ctx) => {
        el.querySelectorAll('[data-crumb]').forEach((b) => {
            b.onclick = () => {
                const go = b.dataset.crumb === 'home' ? ctx.home : ctx.lensHome;
                if (go) go(); else if (ctx.clearFilters) ctx.clearFilters();
            };
        });
    };

    /* 🗂 HOME: the whole library as categories of kinds, picked by mnemonic */
    function home(el, r, ctx, face, f) {
        el.innerHTML = '<p class="abl-empty">Reading the library…</p>';
        Promise.resolve(ctx.tree ? ctx.tree() : null).then((tree) => {
            if (!el.isConnected && el.parentNode === null) return;
            const cats = ((tree && tree.categories) || []).filter((c) => (c.classes || []).length);
            if (!cats.length) { el.innerHTML = '<p class="abl-empty">This library has no kinds to show (its tree carries no classes — an old snapshot?).</p>'; return; }
            const codes = mnemonics(tree);
            const tile = (c, k) => {
                const code = codes.get(`${c.category}\u0000${k.class}`) || '?';
                /* the glyph, not the sample's panel drawing: at tile size a panel reads as a smudge */
                const pic = `<span class="abl-cat-glyph">${SYMBOLS[c.category] || '▭'}</span>`;
                return `<button type="button" class="abl-cat-tile" data-kcat="${esc(c.category)}" data-kcls="${esc(k.class)}" data-code="${esc(code)}" title="${esc(`${code} — ${k.class || c.category} · ${k.count} part${k.count === 1 ? '' : 's'}${k.seeded ? ` (${k.seeded} seeded)` : ''}`)}">
                    <span class="abl-cat-thumb">${pic}<span class="abl-cat-code">${esc(code)}</span></span>
                    <span class="abl-cat-name">${esc(k.class || '(no kind)')}</span><span class="abl-cat-n">${k.count}</span></button>`;
            };
            el.innerHTML = `<div class="abl-mc abl-cat-home">
                <div class="abl-mc-accent"></div>
                <div class="abl-mc-head"><div class="abl-crumbs">${crumbs(f)} <strong>All categories</strong></div>
                  <label class="abl-cat-jump">Mnemonic <input type="text" spellcheck="false" autocomplete="off" placeholder="e.g. CCM" aria-label="Type a mnemonic"></label>
                  ${modeBar('home', f)}</div>
                <div class="abl-mc-body"><aside class="abl-mc-side"><div class="abl-mc-side-title">Choose a category</div>
                    ${cats.map((c) => `<button type="button" class="abl-mc-side-btn" data-goto="${esc(c.category)}"><span>${esc(c.category)}</span><span class="abl-mc-badge">${c.count}</span></button>`).join('')}</aside>
                  <main class="abl-mc-main">${cats.map((c) => {
                      const shown = c.classes.slice(0, HOME_TILES), more = c.classes.length - shown.length;
                      return `<section class="abl-cat-sec" data-sec="${esc(c.category)}"><h2 class="abl-cat-h2">${SYMBOLS[c.category] || ''} ${esc(c.category)} <small>${c.count} parts · ${c.classes.length} kind${c.classes.length === 1 ? '' : 's'}</small></h2>
                        <div class="abl-cat-grid">${shown.map((k) => tile(c, k)).join('')}${more > 0 ? `<button type="button" class="abl-cat-tile is-more" data-kcat="${esc(c.category)}" data-kcls=""><span class="abl-cat-thumb"><span class="abl-cat-glyph">⋯</span></span><span class="abl-cat-name">${more} more kinds</span></button>` : ''}</div></section>`;
                  }).join('')}</main></div></div>`;
            wireCrumbs(el, ctx);
            el.querySelectorAll('[data-mc]').forEach((b) => { b.onclick = () => { ctx.catalogMode = b.dataset.mc; render(el, r, ctx, face); }; });
            el.querySelectorAll('[data-goto]').forEach((b) => { b.onclick = () => { const s = el.querySelector(`[data-sec="${CSS.escape(b.dataset.goto)}"]`); if (s) s.scrollIntoView({ behavior: 'smooth', block: 'start' }); }; });
            const dig = (cat, cls) => { ctx.catalogMode = 'page'; return ctx.chooseKind ? ctx.chooseKind(cat, cls) : ctx.chooseCategory(cat); };
            el.querySelectorAll('[data-kcat]').forEach((b) => { b.onclick = () => dig(b.dataset.kcat, b.dataset.kcls); });
            const jump = el.querySelector('.abl-cat-jump input');
            jump.oninput = () => {
                const v = jump.value.trim().toUpperCase();
                el.querySelectorAll('.abl-cat-tile[data-code]').forEach((t) => { t.classList.toggle('is-dim', !!v && t.dataset.code.indexOf(v) !== 0); t.classList.toggle('is-hit', !!v && t.dataset.code === v); });
            };
            jump.onkeydown = (e) => {
                if (e.key !== 'Enter') return;
                const v = jump.value.trim().toUpperCase();
                const hits = Array.from(el.querySelectorAll('.abl-cat-tile[data-code]')).filter((t) => t.dataset.code.indexOf(v) === 0);
                const exact = hits.find((t) => t.dataset.code === v) || (hits.length === 1 ? hits[0] : null);
                if (exact) dig(exact.dataset.kcat, exact.dataset.kcls);
            };
            if (f.after) f.after(el, ctx);
        });
    }

    /* 📑 PRODUCTS: the dig-in — sub filters down the side, a section per kind */
    const FACET_TITLES = { class: 'Kind', maker: 'Maker', connector: 'Connector', domain: 'Signal domain', side: 'Port side',
                           port_count: 'Ports', rack_units: 'Rack units', power: 'Power', stage: 'Stage', panel: 'Panel', protocols: 'Protocols', protocol: 'Protocol' };
    const FACET_SHOW = 12;
    function filterSide(r, ctx) {
        const filters = ctx.filters ? ctx.filters() : {};
        const on = Object.keys(filters).filter((k) => (filters[k] || []).length);
        let html = '<div class="abl-mc-side-title">Filter by</div>';
        if (on.length) {
            html += `<div class="abl-fb-on">${on.map((k) => filters[k].map((v) => `<button type="button" class="abl-fb-chip" data-fb="${esc(k)}" data-fv="${esc(v)}" title="Remove this filter">${esc(FACET_TITLES[k] || k)}: ${esc(v)} ✕</button>`).join('')).join('')}
                <button type="button" class="abl-fb-clear">Clear all</button></div>`;
        }
        for (const [facet, rows] of Object.entries(r.facets || {})) {
            if (facet === 'category') continue;
            const selected = new Set(filters[facet] || []);
            /* a sub setting worth listing still narrows the result: more than one value, or one already chosen */
            const useful = (rows || []).filter((x) => x.count > 0 && (selected.has(String(x.value)) || x.count < r.total));
            if (!useful.length && !selected.size) continue;
            const list = (useful.length ? useful : rows).slice(0, FACET_SHOW);
            html += `<div class="abl-fb"><div class="abl-fb-title">${esc(FACET_TITLES[facet] || facet)} <small>${(rows || []).length}</small></div>
                <div class="abl-fb-vals">${list.map((x) => `<button type="button" class="abl-fb-val${selected.has(String(x.value)) ? ' is-on' : ''}" data-fb="${esc(facet)}" data-fv="${esc(x.value)}"><span>${esc(x.label || x.value)}</span><small>${x.count}</small></button>`).join('')}</div>
                ${(useful.length || rows.length) > FACET_SHOW ? `<div class="abl-fb-more">+${(useful.length || rows.length) - FACET_SHOW} more in ⚡ Filters</div>` : ''}</div>`;
        }
        return html;
    }
    function productsBody(groups, r, ctx, f) {
        let body = '';
        for (const g of groups.values()) {
            const makers = new Map();
            for (const p of g.parts) { const m = p.manufacturer || p.maker || '—'; if (!makers.has(m)) makers.set(m, []); makers.get(m).push(p); }
            const pics = g.parts.filter((p) => (p.ports_total || 0) >= 4).sort((a, b) => (b.ports_total || 0) - (a.ports_total || 0)).slice(0, 3);
            const desc = (g.parts.find((p) => p.description && p.stage !== 'seeded') || g.parts.find((p) => p.description) || {}).description || '';
            /* a column nothing in this kind fills is left out (a microphone has no RU and no W) */
            const COLS = [['In', (p) => (p.sides || {}).in || 0], ['Out', (p) => (p.sides || {}).out || 0], ['Ctl', (p) => (p.sides || {}).control || 0],
                          ['Pwr', (p) => (p.sides || {}).power || 0], ['RU', (p) => p.rack_units || ''], ['W', (p) => p.watts || ''],
                          ['Connectors', (p) => Object.keys(p.connectors || {}).join(', ')]].filter(([, v]) => g.parts.some((p) => v(p)));
            const span = 3 + COLS.length + (f.headExtra.match(/<th/g) || []).length;
            body += `<section class="abl-pp"><h2 class="abl-pp-h2">${esc(g.cls === '(none)' ? g.category : g.cls)} <small>${esc(g.category)} · ${esc(f.groupLabel(r, g))} · ${makers.size} maker${makers.size === 1 ? '' : 's'}</small></h2>
                <div class="abl-pp-row">${pics.length ? `<div class="abl-pp-pics">${pics.map((p) => `<figure data-part="${esc(p.id)}"><img loading="lazy" alt="" onerror="this.remove()" src="${esc(svgUrl(ctx, p.id))}"><figcaption>${esc(p.model)}</figcaption></figure>`).join('')}</div>`
                    : `<div class="abl-pp-pics is-glyph"><span>${symbol(g.parts[0] || {})}</span><b>${esc(baseMnemonic(g.cls === '(none)' ? g.category : g.cls))}</b></div>`}
                  <div class="abl-pp-spec">${desc ? `<p class="abl-pp-desc">${esc(desc)}</p>` : ''}
                    <table class="abl-table abl-pp-table"><thead><tr><th>Part number</th><th>Model</th>${COLS.map(([h]) => `<th>${h}</th>`).join('')}<th>Stage</th>${f.headExtra}</tr></thead><tbody>
                    ${Array.from(makers.entries()).map(([m, ps]) => `<tr class="abl-pp-maker"><th colspan="${span}">${esc(m)}</th></tr>${ps.map((p) => {
                        const s = f.status(p);
                        return `<tr class="${s.cls}${p.stage === 'seeded' ? ' is-seeded' : ''}" data-part="${esc(p.id)}"><td class="abl-mono">${esc(p.id)}</td><td>${esc(p.model)}</td>${COLS.map(([, v]) => `<td>${esc(v(p))}</td>`).join('')}<td>${p.stage === 'seeded' ? '⚠ seeded' : esc(p.stage)}</td>${f.cellExtra(p, ctx)}</tr>`;
                    }).join('')}`).join('')}</tbody></table></div></div></section>`;
        }
        return body;
    }

    function render(el, r, ctx, face) {
        const f = Object.assign({}, CATALOG, face || {});
        const st = ctx.state();
        const chosen = !!(st.category || st.q || Object.values(st.filters || {}).some((v) => (v || []).length));
        /* 🃏 Collection passes a face: what the bench owns, never the whole library's Home */
        let mode = ctx.catalogMode || (face ? 'visual' : chosen ? 'page' : 'home');
        if (face && mode === 'home') mode = 'visual';
        if (mode === 'home') return home(el, r, ctx, face, f);
        const groups = new Map();
        for (const p of r.parts || []) {
            const k = `${p.category || 'Other'}\u0000${p.class || '(none)'}`;
            if (!groups.has(k)) groups.set(k, { category: p.category || 'Other', cls: p.class || '(none)', parts: [] });
            groups.get(k).parts.push(p);
        }
        let body = '';
        if (mode === 'page') {
            body = productsBody(groups, r, ctx, f);
        } else if (mode === 'visual') {
            for (const g of groups.values()) {
                body += `<section class="abl-mc-group"><h2 class="abl-mc-h2"><span>${esc(g.category)} › ${esc(g.cls)}</span>
                    <span class="abl-mc-counts">${esc(f.groupLabel(r, g))}</span></h2>
                    <div class="abl-mc-grid">${g.parts.map((p) => {
                        const s = f.status(p);
                        return `<div class="abl-mc-card ${s.cls}${p.stage === 'seeded' ? ' is-seeded' : ''}" data-part="${esc(p.id)}" title="${esc(p.id)}">
                            <div class="abl-mc-thumb"><span class="abl-mc-id">${esc(p.model)}</span><span class="abl-mc-sym">${symbol(p)}</span><span class="abl-mc-status">${esc(s.text)}</span></div>
                            <div class="abl-mc-caption"><div class="abl-mc-name">${esc(nameOf(p))}</div>
                              <div class="abl-mc-sub">${esc(p.manufacturer || p.maker)} · ${p.ports_total || 0} ports${p.rack_units ? ` · ${esc(p.rack_units)} RU` : ''}</div>
                              ${f.extra(p, ctx)}</div></div>`;
                    }).join('')}</div></section>`;
            }
        } else {
            body = `<div class="abl-table-wrap"><table class="abl-table abl-mc-spec"><thead><tr><th></th><th>Part number</th><th>Model</th><th>Maker</th><th>Category › class</th>
                <th>In</th><th>Out</th><th>Ctl</th><th>Pwr</th><th>RU</th><th>W</th><th>Connectors</th><th>Stage</th>${f.headExtra}</tr></thead><tbody>
                ${Array.from(groups.values()).map((g) => `<tr class="abl-mc-group-row"><th colspan="${13 + (f.headExtra.match(/<th/g) || []).length}">${esc(g.category)} › ${esc(g.cls)} <small>${esc(f.groupLabel(r, g))}</small></th></tr>${g.parts.map((p) => {
                    const s = f.status(p), sd = p.sides || {};
                    return `<tr class="${s.cls}${p.stage === 'seeded' ? ' is-seeded' : ''}" data-part="${esc(p.id)}"><td>${symbol(p)}</td><td class="abl-mono">${esc(p.id)}</td><td>${esc(p.model)}</td>
                        <td>${esc(p.manufacturer || p.maker)}</td><td>${esc(p.category)} › ${esc(p.class || '')}</td><td>${sd.in || 0}</td><td>${sd.out || 0}</td><td>${sd.control || 0}</td><td>${sd.power || 0}</td>
                        <td>${esc(p.rack_units || '')}</td><td>${esc(p.watts || '')}</td><td>${esc(Object.keys(p.connectors || {}).join(', '))}</td><td>${p.stage === 'seeded' ? '⚠ seeded' : esc(p.stage)}</td>${f.cellExtra(p, ctx)}</tr>`;
                }).join('')}`).join('')}</tbody></table></div>`;
        }
        el.innerHTML = `<div class="abl-mc">
            <div class="abl-mc-accent"></div>
            <div class="abl-mc-head"><div class="abl-crumbs">${crumbs(f)} <strong>${esc(st.category || 'By category › class')}</strong></div>
              ${modeBar(mode, f)}</div>
            <div class="abl-mc-body"><aside class="abl-mc-side">${mode === 'page' ? filterSide(r, ctx) : `${f.tiers ? f.tiers(r) : ''}<div class="abl-mc-side-title">Choose a category</div>
                <button type="button" class="abl-mc-side-btn${st.category ? '' : ' is-on'}" data-cat=""><span>All categories</span><span class="abl-mc-badge">${esc(f.allLabel(r))}</span></button>
                ${f.categories(r).map((x) => `<button type="button" class="abl-mc-side-btn${st.category === x.category ? ' is-on' : ''}" data-cat="${esc(x.category)}">
                    <span>${esc(x.category)}</span><span class="abl-mc-badge">${esc(x.label)}</span>${x.bar || ''}</button>`).join('')}`}</aside>
              <main class="abl-mc-main"><div class="abl-mc-banner"><div class="abl-mc-title">${esc([st.category || 'All categories'].concat((st.filters || {}).class || []).join(' › '))}</div>
                  <div class="abl-mc-stats">${esc(f.banner(r))}</div></div>
                ${body || '<p class="abl-empty">Nothing matches this search and filter.</p>'}</main></div></div>`;
        wireCrumbs(el, ctx);
        el.querySelectorAll('[data-mc]').forEach((b) => { b.onclick = () => { ctx.catalogMode = b.dataset.mc; render(el, r, ctx, face); if (f.after) f.after(el, ctx); }; });
        el.querySelectorAll('[data-cat]').forEach((b) => { b.onclick = () => ctx.chooseCategory(b.dataset.cat); });
        el.querySelectorAll('[data-fb]').forEach((b) => { b.onclick = () => ctx.filterBy(b.dataset.fb, b.dataset.fv); });
        const clear = el.querySelector('.abl-fb-clear');
        if (clear) clear.onclick = () => (ctx.clearFilters ? ctx.clearFilters() : null);
        if (f.after) f.after(el, ctx);
    }

    root.APKBimCatalog = { render, symbol, CATALOG, mnemonics, baseMnemonic };
})(typeof globalThis !== 'undefined' ? globalThis : this);
