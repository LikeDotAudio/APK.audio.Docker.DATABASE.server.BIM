// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* 🃏 COLLECTION MODE (ROAD-3574) — what the bench owns of the library, two faces.

   The owner (2026-11-06), after his trading-card site (Cards.kuzub.com collection.php):
   "this collection view displays it as an engineering and as a story book of various
   categories". A card is a BIM part. What you HAVE of it is the bench's boxes of it plus
   the spares counted onto the shelf (collection.py); doubles are owned ≥ 2, For Trade
   is the shelf (spares not in use).

     ENGINEERING  the McMaster-Carr "by job" catalogue: categories down the left with
                  owned / total, the result grouped category › class, as a 🖼 Visual
                  Catalog (cards) or a 📊 Engineering Specs Table; owned and missing marked
     STORYBOOK    the binder: a chapter per category — a title page with its completion,
                  its makers' and classes' bars — then sheets of 3×3 pockets, owned
                  filled, missing an empty pocket, seeded marked; page-turn ‹ › (and ← →)

   Chips: All · Missing · My Doubles · For Trade · Team Needs (hidden, and it says why: BIM
   knows one collector). 📊 HUD: owned counts, completion, a seeded-vs-declared heat map.

   +1 / −1 on the shelf is a WRITE: PUT /api/bim/collection/<id> through the gateway to
   BIM's 8150, with the bench credential — never :8160, which refuses every write. The
   socket's `changed {collection}` push redraws every open page.

   Left out of the reference, as having no BIM meaning: the trade market simulation, sign
   in and collector accounts, teams and teammates (Team Needs stays a hidden chip), card
   numbers and series checklists, the Wikipedia player lookup, the rotating stats widget
   and the broadcast ticker footer.

   A classic script: sets globalThis.APKBimCollection. */
(function (root) {
    'use strict';

    const esc = (t) => String(t == null ? '' : t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const nameOf = (p) => p.name || `${p.manufacturer || p.maker || ''} ${p.model || ''}`.trim() || p.id;
    const pct = (o, t) => (t ? Math.round((1000 * o) / t) / 10 : 0);
    const bar = (o, t, cls) => `<span class="abl-prog ${cls || ''}" title="${o} of ${t} owned (${pct(o, t)}%)"><i style="width:${Math.max(o ? 1.5 : 0, pct(o, t))}%"></i></span>`;
    /* THREE TIERS (the owner, 2026-11-10): ✓ Owned — declared on the bench or the shelf;
       📡 Discovered — found by the Discovery Engine, not declared; 📚 Library — the rest. */
    const TIERS = [['owned', '✓ Owned', 'declared by you: on the bench sheet or counted onto the shelf'],
        ['discovered', '📡 Discovered', 'found on the network by the Discovery Engine, not declared'],
        ['library', '📚 Library', 'the rest of the library: neither declared nor found']];
    const CHIPS = [['all', 'All'], ['owned', 'Owned'], ['discovered', 'Discovered'], ['library', 'Library'], ['doubles', 'My Doubles'], ['trade', 'For Trade']];
    const tierOf = (p) => p.tier || (p.owned ? 'owned' : p.found ? 'discovered' : 'library');
    const status = (p) => (p.owned >= 2 ? { cls: 'is-doubles', text: `×${p.owned} · ${p.shelf ? `${p.shelf} spare` : 'doubles'}` }
        : p.owned ? { cls: 'is-owned', text: '✓ owned' }
            : tierOf(p) === 'discovered' ? { cls: 'is-discovered', text: `📡 discovered${p.found > 1 ? ` ×${p.found}` : ''}` }
                : { cls: 'is-missing', text: '📚 library' });
    const tierCount = (c, k) => ((c.tiers || {})[k] != null ? c.tiers[k] : (c.chips || {})[k] || 0);
    function tierSide(c, ctx) {
        const own = ctx.state().own || 'all';
        return `<div class="abl-mc-side-title">Collection</div>${TIERS.map(([k, label, hint]) =>
            `<button type="button" class="abl-mc-side-btn abl-tier-btn is-${k}${own === k ? ' is-on' : ''}" data-chip="${k}" title="${esc(hint)}"><span>${esc(label)}</span><span class="abl-mc-badge">${tierCount(c, k)}</span></button>`).join('')}
            <button type="button" class="abl-mc-side-btn abl-tier-btn${own === 'all' ? ' is-on' : ''}" data-chip="all"><span>All three</span><span class="abl-mc-badge">${c.parts}</span></button>`;
    }
    const symbol = (p) => p.symbol || ({ Audio: '🎚', Microphones: '🎤', Video: '🎥', Network: '🔀', Control: '🎛', Power: '🔌',
        Infrastructure: '🗄', 'Test & Measurement': '📟', Computing: '💻', Accessories: '🧰' })[p.category] || '▭';

    function counter(p, ctx) {
        if (!ctx.canWrite) return '';
        return `<span class="abl-count-btns" title="the shelf: spares counted in by hand (the bench's ${p.bench || 0} count themselves)">
            <button type="button" class="abl-own" data-own="${esc(p.id)}" data-shelf="${Math.max(0, (p.shelf || 0) - 1)}" ${p.shelf ? '' : 'disabled'}>−1</button>
            <button type="button" class="abl-own" data-own="${esc(p.id)}" data-shelf="${(p.shelf || 0) + 1}">+1</button></span>`;
    }

    function chips(c, ctx) {
        const own = ctx.state().own || 'all';
        return `<div class="abl-chips" role="group" aria-label="Collection filter">${CHIPS.map(([k, label]) =>
            `<button type="button" class="abl-chip${own === k ? ' is-on' : ''}" data-chip="${k}">${esc(label)} <small>${c.chips[k] == null ? '' : c.chips[k]}</small></button>`).join('')}
            <button type="button" class="abl-chip" disabled title="${esc(c.team_needs || 'hidden')}">Team Needs <small>hidden</small></button></div>`;
    }

    function hud(c) {
        const max = Math.max(1, ...c.heat.map((h) => h.declared + h.seeded));
        return `<div class="abl-hud"><div class="abl-hud-stats">
              <div><b>${c.owned}</b><span>parts owned</span></div><div><b>${c.units}</b><span>units (${c.bench} bench · ${c.shelf} shelf)</span></div>
              <div><b>${pct(c.owned, c.parts)}%</b><span>of ${c.parts} complete</span></div><div><b>${c.chips.doubles}</b><span>doubles</span></div>
              <div><b>${c.chips.trade}</b><span>for trade</span></div></div>
            <div class="abl-hud-heat" title="seeded vs declared per maker — each cell a maker: hue = the share seeded, a ring = owned">${c.heat.map((h) => {
                const n = h.declared + h.seeded;
                return `<span class="abl-heat-cell${h.owned ? ' is-owned' : ''}" style="--abl-seeded:${(h.seeded / Math.max(1, n)).toFixed(2)};--abl-size:${(0.45 + 0.55 * Math.sqrt(n / max)).toFixed(2)}" title="${esc(h.label)}: ${h.declared} declared · ${h.seeded} seeded · ${h.owned} owned"></span>`;
            }).join('')}</div>
            <div class="abl-q-legend"><span><i class="is-declared"></i> declared</span><span><i class="is-seeded"></i> seeded</span><span><i class="is-ring"></i> owned</span>${c.offline ? `<span>· ${esc(c.offline)}</span>` : ''}</div></div>`;
    }

    /* ---------------------------------------------------------- ENGINEERING
       The shared catalogue face (apk-bim-catalog.js, ROAD-3603) with ownership on top. */
    function engineering(el, r, ctx, c) {
        ctx.catalogMode = ctx.collectionMode || ctx.catalogMode;
        const catRow = (cat) => c.categories.find((x) => x.category === cat) || { classes: [] };
        root.APKBimCatalog.render(el, r, ctx, {
            title: 'Collection',
            status,
            tiers: () => tierSide(c, ctx),
            categories: () => c.categories.map((x) => ({ category: x.category, label: `${x.owned}/${x.total}`, bar: bar(x.owned, x.total) })),
            allLabel: () => `${c.owned}/${c.parts}`,
            groupLabel: (res, g) => { const cc = catRow(g.category).classes.find((x) => x.class === g.cls); return cc ? `${cc.owned}/${cc.total} owned` : `${g.parts.filter((p) => p.owned).length}/${g.parts.length} on this page`; },
            banner: () => `${tierCount(c, 'owned')} owned · ${tierCount(c, 'discovered')} discovered · ${tierCount(c, 'library')} library · showing ${r.parts.length} of ${r.total} · owned, then discovered, then the library`,
            extra: (p) => counter(p, ctx),
            headExtra: '<th>Inventory</th><th>Action</th>',
            cellExtra: (p) => { const s = status(p); return `<td><span class="abl-status ${s.cls}">${esc(s.text)}</span>${p.owned ? ` <small>bench ${p.bench || 0} · shelf ${p.shelf || 0}</small>` : ''}</td><td>${counter(p, ctx)}</td>`; },
            after: (e) => { ctx.collectionMode = ctx.catalogMode; wire(e, ctx); e.querySelectorAll('[data-chip]').forEach((b) => { b.onclick = () => ctx.setOwn(b.dataset.chip); }); }
        });
    }

    /* ------------------------------------------------------------ STORYBOOK */
    function pocket(p, ctx) {
        const s = status(p);
        if (!p.owned && tierOf(p) === 'discovered') {
            return `<div class="abl-pocket is-discovered${p.stage === 'seeded' ? ' is-seeded' : ''}" data-part="${esc(p.id)}" title="${esc(nameOf(p))} — discovered on the network, not declared">
                <div class="abl-pocket-head"><span class="abl-mono">${esc(p.model)}</span></div>
                <div class="abl-pocket-sym">${symbol(p)}</div><div class="abl-pocket-title">${esc(nameOf(p))}</div>
                <div class="abl-pocket-foot"><span class="abl-status ${s.cls}">${esc(s.text)}</span>${counter(p, ctx)}</div></div>`;
        }
        if (!p.owned) {
            return `<div class="abl-pocket is-empty${p.stage === 'seeded' ? ' is-seeded' : ''}" data-part="${esc(p.id)}" title="${esc(nameOf(p))} — missing">
                <span class="abl-pocket-ghost">${symbol(p)}</span><span class="abl-pocket-name">${esc(p.model)}</span><span class="abl-pocket-sub">${esc(p.manufacturer || p.maker)}</span>
                <span class="abl-status is-missing">📚 library</span>${counter(p, ctx)}</div>`;
        }
        return `<div class="abl-pocket ${s.cls}${p.stage === 'seeded' ? ' is-seeded' : ''}" data-part="${esc(p.id)}" title="${esc(nameOf(p))} · bench ${p.bench || 0} · shelf ${p.shelf || 0}">
            <div class="abl-pocket-head"><span class="abl-mono">${esc(p.model)}</span>${p.stage === 'seeded' ? '<span title="seeded — unverified">⚠</span>' : ''}</div>
            <div class="abl-pocket-sym">${symbol(p)}</div><div class="abl-pocket-title">${esc(nameOf(p))}</div>
            <div class="abl-pocket-sub">${esc(p.class || p.category || '')} · ${p.ports_total || 0} ports</div>
            <div class="abl-pocket-foot"><span class="abl-status ${s.cls}">${esc(s.text)}</span>${counter(p, ctx)}</div></div>`;
    }

    function storybook(el, r, ctx, c) {
        const st = ctx.state();
        const book = ctx.book || (ctx.book = { sheet: 0 });
        const chapters = ctx.chapters || c.categories;
        const ix = Math.max(0, chapters.findIndex((x) => x.category === st.category));
        const chapter = chapters[ix] || { category: st.category || 'All', total: c.parts, owned: c.owned };
        const here = c.categories.find((x) => x.category === chapter.category) || c.categories[0] || { makers: [], classes: [], total: 0, owned: 0, seeded: 0 };
        let page;
        if (!st.category || book.sheet === 0) {
            page = `<div class="abl-book-page is-title"><div class="abl-book-rings"><i></i><i></i><i></i></div>
                <div class="abl-book-chapter">Chapter ${ix + 1} of ${chapters.length}</div><h2>${esc(chapter.category)}</h2>
                <div class="abl-book-complete"><b>${here.owned}</b> of ${here.total} owned · ${pct(here.owned, here.total)}% ${bar(here.owned, here.total, 'is-big')}</div>
                <div class="abl-book-cols"><div><h4>Makers <small>${here.makers_total || here.makers.length}</small></h4>${here.makers.map((m) => `<div class="abl-book-row"><span>${esc(m.label)}</span><span>${m.owned}/${m.total}</span>${bar(m.owned, m.total)}</div>`).join('')}</div>
                  <div><h4>Classes <small>${here.classes_total || here.classes.length}</small></h4>${here.classes.slice(0, 12).map((k) => `<div class="abl-book-row"><span>${esc(k.class)}</span><span>${k.owned}/${k.total}</span>${bar(k.owned, k.total)}</div>`).join('')}</div></div>
                <p class="abl-book-hint">${here.seeded ? `${here.seeded} of its parts are seeded — unverified. ` : ''}Turn the page › for the pockets: owned filled, discovered marked 📡, the library empty.</p></div>`;
        } else {
            const owned = r.parts.filter((p) => p.owned).length;
            page = `<div class="abl-book-page"><div class="abl-book-head"><div class="abl-book-rings"><i></i><i></i><i></i></div>
                  <span class="abl-book-sheet">${esc(chapter.category)} · sheet ${r.page} of ${r.pages}</span><span class="abl-badge">${owned}/${r.parts.length} on this sheet</span></div>
                <div class="abl-pockets">${r.parts.map((p) => pocket(p, ctx)).join('')}${'<div class="abl-pocket is-blank"></div>'.repeat(Math.max(0, 9 - r.parts.length))}</div></div>`;
        }
        el.innerHTML = `<div class="abl-book${ctx.turning ? ` is-turning-${ctx.turning}` : ''}">
            <nav class="abl-book-toc">${chapters.map((x, i) => `<button type="button" class="abl-book-tab${i === ix && st.category ? ' is-on' : ''}" data-chapter="${i}" title="${x.owned}/${x.total} owned">${esc(x.category)} ${bar(x.owned, x.total)}</button>`).join('')}</nav>
            <div class="abl-book-spread"><button type="button" class="abl-book-turn" data-turn="-1" title="previous page (←)">‹</button>${page}
              <button type="button" class="abl-book-turn" data-turn="1" title="next page (→)">›</button></div></div>`;
        ctx.turning = '';
        el.querySelectorAll('[data-chapter]').forEach((b) => { b.onclick = () => ctx.openChapter(Number(b.dataset.chapter), 0); });
        el.querySelectorAll('[data-turn]').forEach((b) => { b.onclick = () => ctx.turn(Number(b.dataset.turn)); });
    }

    function wire(el, ctx) {
        el.querySelectorAll('[data-own]').forEach((b) => {
            b.onclick = (e) => { e.stopPropagation(); ctx.setShelf(b.dataset.own, Number(b.dataset.shelf)); };
        });
    }

    function render(el, r, ctx) {
        const c = r && r.collection;
        if (!c) { el.innerHTML = '<p class="abl-empty">…</p>'; return; }
        if (!ctx.state().category) ctx.chapters = c.categories;   // the binder's chapters: every category of the search
        const face = ctx.face || 'engineering';
        const host = el.ownerDocument.createElement('div');
        el.innerHTML = `<div class="abl-col-bar"><div class="abl-mode-group" role="group" aria-label="Collection face">
              <button type="button" class="abl-mode${face === 'engineering' ? ' is-on' : ''}" data-face="engineering">🛠 Engineering</button>
              <button type="button" class="abl-mode${face === 'storybook' ? ' is-on' : ''}" data-face="storybook">📖 Storybook</button></div>
            ${chips(c, ctx)}<button type="button" class="abl-btn abl-hud-btn${ctx.hud ? ' is-on' : ''}">📊 HUD</button>
            <span class="abl-col-write">${ctx.canWrite ? '+1 / −1 counts spares onto the shelf (a write through the gateway)' : esc(ctx.writeNote || '')}</span></div>
            ${ctx.hud ? hud(c) : ''}`;
        host.className = 'abl-col-face';
        el.appendChild(host);
        if (face === 'storybook') storybook(host, r, ctx, c); else engineering(host, r, ctx, c);
        wire(el, ctx);
        el.querySelectorAll('[data-face]').forEach((b) => { b.onclick = () => ctx.setFace(b.dataset.face); });
        el.querySelectorAll('[data-chip]').forEach((b) => { b.onclick = () => ctx.setOwn(b.dataset.chip); });
        el.querySelector('.abl-hud-btn').onclick = () => { ctx.hud = !ctx.hud; render(el, r, ctx); };
    }

    root.APKBimCollection = { render, status, CHIPS, TIERS, tierOf };
})(typeof globalThis !== 'undefined' ? globalThis : this);
