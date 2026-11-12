// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* THE LIBRARY PAGE'S LENS BAR, URL AND THEME (ROAD-3573) — library.html's half
   that is not the browser.

   THE LENS BAR. One row over the page: 📄 Part · 🧱 Blocks · 📋 Table · 🗂 Cards ·
   🔌 Connectors · 🗄 Rack · ↔ Compare · 🧪 Data quality, then the slots
   🌐 2D · 🧊 3D · 🪐 4D · 🔬 Analyzer (apk-bim-lenses.js). A lens re-asks the SAME query
   (browser.lens: view, per) and draws the answer in the right pane; a part clicked in a
   lens opens in the part pane over it.

   THE URL IS THE STATE. Every query asked is written back with history.replaceState:
   ?lens= ?q= ?category= ?maker= ?sort= ?f_<facet>=a,b ?page= ?pins=a,b — so
   a lens can be bookmarked, reloaded and sent, and library.html opens where it says.

   THE THEME (the owner, 2026-11-06: embedded on apk.audio it rendered WHITE inside the
   dark OS). The app is DARK by default, whatever the viewer's system prefers. A host
   makes it follow its own theme two ways: ?theme=dark|light&tokens=<JSON> on the URL
   (no flash), and live with postMessage {protocol: 'apk.bim.library@1', type: 'theme',
   theme, tokens} — tokens {bg, panel, raise, line, text, dim, accent, accentInk}.

   A classic script: sets globalThis.APKBimLensPage. */
(function (root) {
    'use strict';

    const doc = root.document;
    const TOKENS = { bg: '--abl-bg', panel: '--abl-panel', raise: '--abl-raise', line: '--abl-line', text: '--abl-text',
                     dim: '--abl-dim', accent: '--abl-accent', accentInk: '--abl-accent-ink' };
    const KEEP = /^(api|socket|snapshot|mode|theme|tokens|k|cad|tpb|multiple|viewers|viewer_.+)$/;

    /* --------------------------------------------------------------- theme */
    function theme(name, tokens) {
        if (!doc) return;
        const el = doc.documentElement;
        el.dataset.theme = name === 'light' ? 'light' : 'dark';
        let t = tokens;
        if (typeof t === 'string') { try { t = JSON.parse(t); } catch (err) { t = null; } }
        for (const [k, css] of Object.entries(TOKENS)) {
            const v = t && t[k];
            if (v && /^[#a-z0-9(),.%\s-]{1,64}$/i.test(String(v))) el.style.setProperty(css, String(v)); else el.style.removeProperty(css);
        }
    }
    if (doc && root.location) {
        const p = new URLSearchParams(root.location.search);
        theme(p.get('theme') || 'dark', p.get('tokens'));
        root.addEventListener('message', (e) => {
            const m = e.data;
            if (m && m.protocol === 'apk.bim.library@1' && m.type === 'theme' && e.source === root.parent) theme(m.theme, m.tokens);
        });
    }

    /* --------------------------------------------------------------- attach */
    function attach(browser, opts) {
        const L = root.APKBimLenses;
        const params = new URLSearchParams(root.location.search);
        const page = doc.querySelector('.abl-page');
        const partPane = doc.querySelector('.abl-part');
        const lensPane = doc.createElement('div');
        lensPane.className = 'abl-lens';
        lensPane.hidden = true;
        page.appendChild(lensPane);
        const bar = doc.createElement('nav');
        bar.className = 'abl-lensbar';
        bar.setAttribute('aria-label', 'Lenses');
        bar.innerHTML = L.LENSES.map((l) => `<button type="button" class="abl-lens-btn${l.slot ? ' is-slot' : ''}" data-lens="${l.id}" title="${L.esc(l.hint)}">${l.icon} <span>${L.esc(l.name)}</span></button>`).join('')
            + '<span class="abl-lens-pins" hidden></span>'
            + '<button type="button" class="abl-lens-btn abl-popout" title="Pop out: this library, full window, with the same query, filters and lens">⤢</button>';
        page.parentNode.insertBefore(bar, page);
        doc.body.classList.add('has-lenses');

        let lens = L.byId[params.get('lens')] ? params.get('lens') : 'part';
        let lensSort = L.byId[lens].sort && params.get('sort') === L.byId[lens].sort ? L.byId[lens].sort : '';
        let last = null;
        const viewers = {};
        params.forEach((v, k) => { if (k.indexOf('viewer_') === 0 && v) viewers[k.slice(7)] = v; });
        let vocabDoc = null;
        const pinsFrom = (params.get('pins') || '').split(',').filter(Boolean).slice(0, 4);

        const ctx = {
            api: opts.api, viewers, viewerDir: params.get('viewers') || '', cad: params.has('cad') ? params.get('cad') : undefined,
            /* a viewer gets the search's parts, not one page: the rest fetched as the same query, up to `cap` */
            allParts: async (r, cap) => {
                let parts = r.parts.slice();
                const st = browser.state();
                for (let p = (r.page || 1) + 1; parts.length < Math.min(cap, r.total) && p <= r.pages; p += 1) {
                    const more = await browser.data.search({ q: st.q, category: st.category, maker: st.maker, filters: st.filters,
                                                            sort: st.sort, view: 'blocks', per: r.per, page: p });
                    if (!more || !more.parts.length) break;
                    parts = parts.concat(more.parts);
                }
                return parts.slice(0, cap);
            },
            pinned: pinsFrom,
            state: () => browser.state(),
            filters: () => browser.state().filters || {},
            /* the closed connector vocabulary, read once (🔌 Connectors › Vocabulary) */
            vocab: () => (vocabDoc = vocabDoc || browser.data.connectors()),
            connFace: params.get('connectors') === 'vocabulary' ? 'vocabulary' : 'matrix',
            filterTo: (facet, values) => {
                const f = JSON.parse(JSON.stringify(browser.state().filters || {}));
                f[facet] = Array.from(new Set(values));
                browser.lens({ filters: f, page: 1 });
            },
            filterBy: (facet, value) => {
                const f = JSON.parse(JSON.stringify(browser.state().filters || {}));
                const set = new Set(f[facet] || []);
                if (set.has(value)) set.delete(value); else set.add(value);
                if (set.size) f[facet] = Array.from(set); else delete f[facet];
                browser.lens({ filters: f, page: 1 });
            },
            csv: async () => {
                const st = browser.state();
                const text = await browser.data.csv({ q: st.q, category: st.category, maker: st.maker, filters: st.filters, sort: st.sort });
                const a = doc.createElement('a');
                a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv' }));
                a.download = 'bim-library.csv';
                doc.body.append(a);
                a.click();
                a.remove();
            },
            openPart: (id) => openPart(id),
            /* 📖 Catalog's side list: the same words and maker, one category (a page per category) */
            chooseCategory: (cat) => { const st = browser.state(); return browser.choose({ q: st.q, maker: st.maker, category: cat || '', title: cat || st.title || 'BIM library' }); },
            /* 📖 Catalog › Home: the library's tree (each category's kinds), and a kind picked from it —
               its category, that one class, no words; '' for the class is the whole category */
            tree: () => browser.data.tree(),
            chooseKind: (cat, cls) => browser.choose({ q: '', maker: '', category: cat || '', title: cls || cat || 'BIM library', filters: cls ? { class: [cls] } : {} }),
            clearFilters: () => browser.lens({ filters: {}, page: 1 }),
            /* THE BREADCRUMB GOES WHERE IT SAYS, AND SHAKES THE FILTERS OFF (the owner, 2026-11-07:
               "the user shall be able to click bim library and catalog to go there … and shake the
               filters"): words, category, maker and every filter cleared. `home` is BIM Library —
               the Part lens, the whole library; `lensHome` is the lens's own start (Catalog's All
               categories). */
            shake: () => browser.choose({ q: '', maker: '', category: '', title: 'BIM library', filters: {} }),
            lensHome: () => { delete ctx.catalogMode; return ctx.shake(); },
            home: () => { delete ctx.catalogMode; setLens('part', false); return ctx.shake(); },
            unpinAll: () => { ctx.pinned = []; pinsChanged(); },
            /* 🃏 COLLECTION (ROAD-3574): its face, chip, binder and the shelf's +1 / −1 */
            face: params.get('face') === 'storybook' ? 'storybook' : 'engineering',
            book: { sheet: Number(params.get('sheet')) > 0 ? 1 : 0 },
            canWrite: false,
            writeNote: 'reading what the bench owns…',
            setFace: (face) => { ctx.face = face === 'storybook' ? 'storybook' : 'engineering'; ctx.book.sheet = 0; lensQuery({ page: 1 }); },
            setOwn: (own) => browser.lens({ own: own === 'all' ? '' : own, page: 1 }),
            openChapter: (i, sheet) => {
                const ch = (ctx.chapters || [])[i];
                if (!ch) return null;
                ctx.turning = 'next';
                ctx.book.sheet = sheet || 0;
                const st = browser.state();
                return browser.choose({ q: st.q, maker: st.maker, category: ch.category, title: ch.category, page: Math.max(1, sheet || 1) });
            },
            turn: (d) => {
                const r = last, st = browser.state();
                const chapters = ctx.chapters || [];
                const ix = chapters.findIndex((x) => x.category === st.category);
                if (!r || ix < 0) return ctx.openChapter(d > 0 ? 0 : chapters.length - 1, 0);
                ctx.turning = d > 0 ? 'next' : 'prev';
                if (d > 0) {
                    if (ctx.book.sheet === 0 && r.total) { ctx.book.sheet = 1; return draw(); }
                    if (r.page < r.pages) { ctx.book.sheet = r.page + 1; return browser.goto(r.page + 1); }
                    return ix + 1 < chapters.length ? ctx.openChapter(ix + 1, 0) : null;
                }
                if (ctx.book.sheet > 1) { ctx.book.sheet = r.page - 1; return browser.goto(r.page - 1); }
                if (ctx.book.sheet === 1) { ctx.book.sheet = 0; return draw(); }
                return ix > 0 ? ctx.openChapter(ix - 1, 0) : null;
            },
            /* the shelf is a WRITE: PUT <api>/collection/<id> — through the gateway to BIM's 8150 (the
               bench credential); the app's own 8160 refuses every write, so there the buttons are off */
            setShelf: async (id, n) => {
                try {
                    const res = await fetch(`${opts.api}/collection/${id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
                                                                            body: JSON.stringify({ shelf: n }), credentials: 'same-origin' });
                    const body = await res.json().catch(() => ({}));
                    if (!res.ok) { note(res.status === 401 || res.status === 403 ? 'counting a spare is a write: it wants the bench credential' : `not counted: ${body.error || `HTTP ${res.status}`}`, 'warn'); return; }
                    note(`${id}: ${body.owned} owned (bench ${body.bench} · shelf ${body.shelf})`);
                    if (browser.source !== 'socket') browser.lens({});   // the socket's push redraws it otherwise
                } catch (err) { note(`not counted (${err.message})`, 'warn'); }
            },
        };
        /* may this page write the shelf? BIM's 8150 answers /health as itself; the app's 8160 as `app: library` */
        if (opts.api && typeof fetch === 'function') {
            fetch(`${opts.api}/health`, { cache: 'no-store' }).then((res) => res.json()).then((h) => {
                ctx.canWrite = !!h && h.app !== 'library';
                ctx.writeNote = ctx.canWrite ? '' : 'read only here (the app\'s own port): open the library through the gateway to count spares';
                if (lens === 'collection') draw();
            }).catch(() => { ctx.writeNote = 'read only: BIM did not answer'; });
        } else ctx.writeNote = 'read only: the published snapshot — what the bench owned when it was published';

        const toast = doc.createElement('div');
        toast.className = 'abl-toast';
        doc.body.appendChild(toast);
        let toastTimer = 0;
        /* a toast is also a LogLine (ROAD-3738): UTILITY.Log hears what this page told its user */
        function note(text, level) {
            if (browser.data && typeof browser.data.log === 'function') {
                try { browser.data.log(level || 'info', text, { subject: lens ? `lens:${lens}` : undefined }); } catch (err) { /* the toast stands */ }
            }
            toast.textContent = text;
            toast.classList.add('is-on');
            clearTimeout(toastTimer);
            toastTimer = setTimeout(() => toast.classList.remove('is-on'), 3500);
        }

        function pinsChanged() {
            const pins = bar.querySelector('.abl-lens-pins');
            pins.hidden = !ctx.pinned.length;
            pins.textContent = `📌 ${ctx.pinned.length} pinned`;
            if (lens === 'compare') lensQuery(); else draw();
            writeUrl(browser.state());
        }

        async function openPart(id) {
            try {
                const r = await browser.data.search({ view: 'compare', ids: [id] });
                const part = r && r.parts && r.parts[0];
                if (!part) return;
                opts.show(part);
                if (opts.mode && opts.mode !== 'browse') return;     // embedded to pick: the host has it
                for (const v of Object.values(ctx.viz || {})) if (v && v.select) v.select([id]);
                partPane.classList.add('is-over');
                partPane.hidden = false;
            } catch (err) { note(`could not open ${id} (${err.message})`, 'warn'); }
        }
        const closer = doc.createElement('button');
        closer.type = 'button';
        closer.className = 'abl-btn abl-part-close';
        closer.textContent = '✕';
        closer.title = 'Back to the lens';
        closer.onclick = () => { partPane.classList.remove('is-over'); if (lens !== 'part') partPane.hidden = true; };

        /* a lens's view of the shared query */
        function lensQuery(extra) {
            const l = L.byId[lens];
            if (lens === 'collection') extra = Object.assign({ per: ctx.face === 'storybook' ? 9 : 60 }, extra);
            if (l.slot || lens === 'part') {
                const st = browser.state();
                const back = lensSort && st.sort === lensSort ? { sort: 'model' } : {};
                lensSort = '';
                return browser.lens(Object.assign({ view: 'blocks', per: l.per || 50 }, back, extra));
            }
            const patch = Object.assign({ view: l.view, per: l.per }, extra);
            if (lens === 'compare') patch.ids = ctx.pinned.slice(0, 4);
            /* a lens's own order (Rack by RU) is applied over the plain
               default only, and handed back when the lens is left */
            const st = browser.state();
            if (lensSort && st.sort === lensSort && l.sort !== lensSort) patch.sort = 'model';
            lensSort = '';
            if (l.sort && (!st.sort || st.sort === 'model' || st.sort === patch.sort)) { patch.sort = l.sort; lensSort = l.sort; }
            return browser.lens(patch);
        }
        function setLens(id, ask) {
            lens = L.byId[id] ? id : 'part';
            bar.querySelectorAll('.abl-lens-btn').forEach((b) => b.classList.toggle('is-on', b.dataset.lens === lens));
            const isPart = lens === 'part';
            lensPane.hidden = isPart;
            partPane.hidden = !isPart;
            partPane.classList.remove('is-over');
            if (!isPart && !partPane.contains(closer)) partPane.prepend(closer);
            if (isPart && closer.parentNode) closer.remove();
            doc.body.dataset.lens = lens;
            if (ask !== false) lensQuery();
        }
        bar.addEventListener('click', (e) => {
            const b = e.target.closest('.abl-lens-btn');
            if (!b) return;
            if (b.classList.contains('abl-popout')) { popOut(); return; }
            setLens(b.dataset.lens);
        });
        /* ⤢ THE POP-OUT (ROAD-3603): the same app full-window — its own address (8160, the gateway,
           or the published copy) with the query, filters and lens this page already keeps in its URL */
        function popOut() {
            writeUrl(browser.state());
            const u = new URL(root.location.href);
            for (const k of ['mode', 'k', 'multiple']) u.searchParams.delete(k);
            root.open(u.href, '_blank', 'noopener');
        }
        /* a host asks for a lens (apk.bim.library@1 toLibrary `lens`): 📚 Library → part, 📖 Catalog → catalog */
        root.addEventListener('message', (e) => {
            const m = e.data;
            if (e.source !== root.parent || !m || m.protocol !== 'apk.bim.library@1' || m.type !== 'lens') return;
            if (typeof m.lens === 'string' && L.byId[m.lens]) setLens(m.lens);
        });
        lensPane.addEventListener('click', (e) => {
            const pin = e.target.closest('[data-pin]');
            if (pin) {
                e.stopPropagation();
                const id = pin.dataset.pin;
                ctx.pinned = ctx.pinned.includes(id) ? ctx.pinned.filter((x) => x !== id) : ctx.pinned.concat(id).slice(-4);
                pinsChanged();
                return;
            }
            if (e.target.closest('button, a, input, [data-connector], [data-maker]')) return;
            const row = e.target.closest('[data-part]');
            if (row) openPart(row.dataset.part);
        });

        /* 🔲 THE ICON SIZE + THE TILE MENU (ROAD-3622, the owner's rule for "any place that
           groups things with icons", as on the Discovery Engine): one fader (the shared
           apk-icon-size.js — the share of the row one tile takes, ½ = two across, ⤢ Auto =
           every tile on screen) on the lens bar, shown while the lens draws tiles; left click
           is the card (the part view, above); right click is the menu, each line only when
           this part has it. Shift + right click is the browser's own. */
        const TILE_GRIDS = '.abl-cards, .abl-mc-grid';
        const TILES = '.abl-card[data-part], .abl-mc-card[data-part]';
        let sizer = null;
        if (root.APKIconSize) {
            sizer = root.APKIconSize.mount(null, { key: 'apk-bim-icon-size', value: 0.2,
                fit: () => (lensPane.querySelector(TILE_GRIDS) ? lensPane : null) });
            sizer.hidden = true;
            bar.insertBefore(sizer, bar.querySelector('.abl-lens-pins'));
            doc.documentElement.classList.add('abl-sized');
            let refitAt = 0;
            new root.MutationObserver(() => {
                const tiled = !!lensPane.querySelector(TILE_GRIDS);
                sizer.hidden = !tiled;
                if (tiled) { clearTimeout(refitAt); refitAt = setTimeout(() => root.APKIconSize.refit(), 30); }
            }).observe(lensPane, { childList: true, subtree: true });
        }
        let tileMenu = null;
        const closeTileMenu = () => { if (tileMenu) { tileMenu.remove(); tileMenu = null; } };
        /* ▶ OPEN / ✏️ EDIT TOUCH PANEL (ROAD-3687), first, as on the Discovery tile menu. The
           Touch Panel Builder draws them — its run.html / index.html ?bim=<part>, the renderer
           every device window's panel goes through, never a second copy here. Same origin, as
           the CAD: the gateway and apk.audio serve it, and :8160 passes it through
           (libraryapp.py PASS_PREFIXES); ?tpb= moves it. OPEN goes to the bench's own unit of
           the part when one is online and presenting its panel and this page sits in the OS
           shell (APKLibrary.openDefaultGui); otherwise the part's template, drawn with no unit
           — nothing it shows is sent anywhere. */
        const TPB_PATH = '/APK:Softapps/EDITORS/EDITORS.TouchPanelBuilder/';
        const tpbUrl = (file, id) => {
            const u = new URL(file, new URL(params.get('tpb') || TPB_PATH, root.location.href));
            u.searchParams.set('bim', id);
            return u.href;
        };
        const inShell = () => { try { return root.top !== root; } catch (_) { return true; } };
        lensPane.addEventListener('contextmenu', async (e) => {
            if (e.shiftKey) return;
            const tile = e.target.closest(TILES);
            if (!tile) return;
            e.preventDefault();
            closeTileMenu();
            const id = tile.dataset.part;
            const shown = (last && last.parts || []).find((p) => p.id === id) || { id };
            const items = [];
            const api = opts.api;
            if (api && shown.panel !== false) {
                const lib = root.APKLibrary;
                let unit = null;
                if (lib && lib.defaultGuiFor && inShell()) lib.defaultGuiFor(id).then((d) => { unit = d; }).catch(() => {});
                items.push(['▶', 'OPEN TOUCH PANEL', 'Its touch panel — the bench\'s unit when one is online, else the part\'s own template, drawn with no unit (nothing is sent)', () => {
                    if (unit && lib.openDefaultGui(unit, shown.name || id)) return;
                    root.open(tpbUrl('run.html', id), '_blank', 'noopener');
                }]);
                items.push(['✏️', 'EDIT TOUCH PANEL', 'The Touch Panel Builder, on this part\'s panel template', () => root.open(tpbUrl('index.html', id), '_blank', 'noopener')]);
            }
            items.push(['🗂', 'PROPERTIES', 'Its card: ports, schematic symbol, front panel', () => openPart(id)]);
            if (api && (shown.protocols === undefined || (shown.protocols && (shown.protocols.length || Object.keys(shown.protocols).length)))) {
                items.push(['📘', 'API SPECIFICATIONS', 'The part as BIM keeps it — its protocols and commands, JSON',
                    () => root.open(`${api}/parts/${encodeURIComponent(id).replace(/%2F/g, '/')}`, '_blank', 'noopener')]);
            }
            if (api) items.push(['🖼', 'FRONT PANEL', 'Its front panel, as drawn', () => root.open(`${api}/parts/${encodeURIComponent(id).replace(/%2F/g, '/')}.svg`, '_blank', 'noopener')]);
            const pinned = ctx.pinned.includes(id);
            items.push(['📌', pinned ? 'UNPIN' : 'PIN TO COMPARE', pinned ? 'Take it off the ⚖ Compare lens' : 'Up to four, side by side on ⚖ Compare', () => {
                ctx.pinned = pinned ? ctx.pinned.filter((x) => x !== id) : ctx.pinned.concat(id).slice(-4);
                pinsChanged();
            }]);
            tileMenu = doc.createElement('div');
            tileMenu.className = 'abl-tile-menu';
            tileMenu.setAttribute('role', 'menu');
            tileMenu.innerHTML = items.map(([g, name, tip], i) =>
                `<button type="button" role="menuitem" data-i="${i}" title="${L.esc(tip)}"><span>${g}</span>${L.esc(name)}</button>`).join('');
            doc.body.appendChild(tileMenu);
            const r = tileMenu.getBoundingClientRect();
            tileMenu.style.left = `${Math.max(4, Math.min(e.clientX, root.innerWidth - r.width - 4))}px`;
            tileMenu.style.top = `${Math.max(4, Math.min(e.clientY, root.innerHeight - r.height - 4))}px`;
            tileMenu.addEventListener('click', (ev) => {
                const b = ev.target.closest('[data-i]');
                if (!b) return;
                const run = items[Number(b.dataset.i)][3];
                closeTileMenu();
                run();
            });
            tileMenu.querySelector('button').focus();
        });
        doc.addEventListener('pointerdown', (e) => { if (tileMenu && !tileMenu.contains(e.target)) closeTileMenu(); }, true);
        doc.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeTileMenu(); });

        async function draw() {
            if (!last || lens === 'part') return;
            L.render(lensPane, lens, last, ctx);
        }

        function writeUrl(st) {
            if (!root.history || !root.history.replaceState) return;
            const p = new URLSearchParams();
            params.forEach((v, k) => { if (KEEP.test(k)) p.set(k, v); });
            if (lens !== 'part') p.set('lens', lens);
            for (const k of ['q', 'category', 'maker']) if (st[k]) p.set(k, st[k]);
            if (st.sort && st.sort !== 'model') p.set('sort', st.sort);
            for (const [f, vals] of Object.entries(st.filters || {})) if (vals && vals.length) p.set(`f_${f}`, vals.join(','));
            /* the host's scope (ROAD-3604), as it is now: a chip ✕'d away leaves the address too */
            for (const [f, vals] of Object.entries(st.exclude || {})) if (vals && vals.length) p.set(`exclude_${f}`, vals.join(','));
            if (st.physical) p.set('physical', '1');
            if (st.page > 1) p.set('page', String(st.page));
            if (ctx.pinned.length) p.set('pins', ctx.pinned.join(','));
            if (lens === 'connectors' && ctx.connFace === 'vocabulary') p.set('connectors', 'vocabulary');
            if (lens === 'collection') {
                if (st.own) p.set('own', st.own);
                if (ctx.face === 'storybook') p.set('face', 'storybook');
                if (ctx.face === 'storybook' && ctx.book.sheet) p.set('sheet', '1');
            }
            const qs = p.toString();
            root.history.replaceState(null, '', `${root.location.pathname}${qs ? `?${qs}` : ''}`);
        }

        browser.on('results', (r) => {
            last = r;
            draw();
        });
        browser.on('state', writeUrl);

        /* the binder turns with ← → (not while typing) */
        doc.addEventListener('keydown', (e) => {
            if (lens !== 'collection' || ctx.face !== 'storybook' || e.altKey || e.ctrlKey || e.metaKey) return;
            if (e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
            if (e.key === 'ArrowRight') { e.preventDefault(); ctx.turn(1); } else if (e.key === 'ArrowLeft') { e.preventDefault(); ctx.turn(-1); }
        });

        setLens(lens, false);
        if (ctx.pinned.length) pinsChanged();
        browser.ready.then(() => {
            const patch = {};
            if (params.get('own')) patch.own = params.get('own');
            if (Number(params.get('page')) > 1) patch.page = Number(params.get('page'));
            lensQuery(patch);
        }).catch(() => {});
        return { setLens, ctx, get lens() { return lens; } };
    }

    root.APKBimLensPage = { attach, theme };
})(typeof globalThis !== 'undefined' ? globalThis : this);
