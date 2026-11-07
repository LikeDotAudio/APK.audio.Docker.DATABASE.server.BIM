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

    function render(el, r, ctx, face) {
        const f = Object.assign({}, CATALOG, face || {});
        const st = ctx.state();
        const mode = ctx.catalogMode || 'visual';
        const groups = new Map();
        for (const p of r.parts || []) {
            const k = `${p.category || 'Other'}\u0000${p.class || '(none)'}`;
            if (!groups.has(k)) groups.set(k, { category: p.category || 'Other', cls: p.class || '(none)', parts: [] });
            groups.get(k).parts.push(p);
        }
        let body = '';
        if (mode === 'visual') {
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
            <div class="abl-mc-head"><div class="abl-crumbs">BIM Library <span>›</span> ${esc(f.title)} <span>›</span> <strong>${esc(st.category || 'By category › class')}</strong></div>
              <div class="abl-mode-group"><button type="button" class="abl-mode${mode === 'visual' ? ' is-on' : ''}" data-mc="visual">🖼 Visual Catalog</button>
                <button type="button" class="abl-mode${mode === 'table' ? ' is-on' : ''}" data-mc="table">📊 Engineering Specs Table</button></div></div>
            <div class="abl-mc-body"><aside class="abl-mc-side"><div class="abl-mc-side-title">Choose a category</div>
                <button type="button" class="abl-mc-side-btn${st.category ? '' : ' is-on'}" data-cat=""><span>All categories</span><span class="abl-mc-badge">${esc(f.allLabel(r))}</span></button>
                ${f.categories(r).map((x) => `<button type="button" class="abl-mc-side-btn${st.category === x.category ? ' is-on' : ''}" data-cat="${esc(x.category)}">
                    <span>${esc(x.category)}</span><span class="abl-mc-badge">${esc(x.label)}</span>${x.bar || ''}</button>`).join('')}</aside>
              <main class="abl-mc-main"><div class="abl-mc-banner"><div class="abl-mc-title">${esc(st.category || 'All categories')}</div>
                  <div class="abl-mc-stats">${esc(f.banner(r))}</div></div>
                ${body || '<p class="abl-empty">Nothing matches this search and filter.</p>'}</main></div></div>`;
        el.querySelectorAll('[data-mc]').forEach((b) => { b.onclick = () => { ctx.catalogMode = b.dataset.mc; render(el, r, ctx, face); if (f.after) f.after(el, ctx); }; });
        el.querySelectorAll('[data-cat]').forEach((b) => { b.onclick = () => ctx.chooseCategory(b.dataset.cat); });
        if (f.after) f.after(el, ctx);
    }

    root.APKBimCatalog = { render, symbol, CATALOG };
})(typeof globalThis !== 'undefined' ? globalThis : this);
