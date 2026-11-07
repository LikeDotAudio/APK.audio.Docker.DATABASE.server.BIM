// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* CALLING UP THE LIBRARY — the picker loader (ROAD-3575), served as /library/picker.js.

   The owner, 2026-11-06: "anytime there is a drawing or placing or adding … we should be
   able to call up the library", and "when the library is called it should return the BIM
   and the BIM reference". Any page, any origin, one script:

     <script src="http://<host>:8160/library/picker.js"></script>
     const [{ bim, ref }] = await APKLibrary.pick({ filter: { q: '34401' } });
     const items = await APKLibrary.pick({ multiple: true });
     APKLibrary.dragSource(rowEl, { bim, ref });          // drag it onto a drawing
     el.addEventListener('drop', (e) => { const it = APKLibrary.readDrop(e); … });

   pick() lays the BIM library app (this same folder: /library/ on 8160, or library.html
   in the published snapshot) over the page in an iframe with mode=pick. Each part the
   user chooses comes back as the app's apk.bim.library@1 `part` message and is turned
   into an item {bim, ref}: bim is the part as the CAD draws it, ref is its BIM reference
   with an absolute url. Single: the first choice resolves. multiple: each is added to a
   tray and Done resolves them all. ✕, Esc or a click outside REJECTS (AbortError, code
   'cancelled') — a caller that does not care catches it. Picking a project's INSTANCES
   (unplaced devices) waits for the IFC occurrence model (ROAD-3581): parts only, today.

   filter: { q, category, maker, <facet>: [values] } — the app's own query, f_<facet>.
   What a host never wants (ROAD-3604), never listed and never counted:
     filter.exclude: ['Concepts']  (categories)  or  { <facet>: [values] }  → exclude_<facet>=…
     filter.physical: true  (or pick({ physical: true }))  → physical=1: only the categories whose
                            IFC mapping is a physical type (contracts/ifc/mapping.json; Concepts is none)

   THE FALLBACK. This script is published with the snapshot (OS/system/bim/library/,
   build_os_manifests.py). Loaded from there, or when 8160 does not answer its health
   probe, it opens that copy, which reads the snapshot files beside it; set
   APKLibrary.base (or window.APK_LIBRARY_BASE before loading) to point elsewhere.
   The bench's boxes of a part and their own panels (what the retired /api/bim/ui/picker.js
   carried): APKLibrary.liveDevices(partId) / defaultGuiFor(partId) / openDefaultGui(device).
   The contract is ./contract/library@1/ (schema + samples, validated by its test).
   No dependencies; a classic script (works as a module import too: it sets the global). */
(function (root) {
    'use strict';

    const PROTOCOL = 'apk.bim.library@1';
    const MIME = 'application/x-apk-bim';
    const PUBLIC = 'https://apk.audio/APK%3AOS/system/bim/library/library.html';
    const doc = root.document;
    const script = doc && doc.currentScript ? doc.currentScript.src : '';

    /* Where the app is: this script's own folder. /library/picker.js → /library/ (the live
       app); …/bim/library/picker.js → …/library.html (a published copy). */
    function baseOf(src) {
        if (!src) return PUBLIC;
        const u = new URL(src);
        u.search = '';
        u.hash = '';
        if (/\/library\/picker\.js$/.test(u.pathname) && !/\/bim\/library\/picker\.js$/.test(u.pathname)) {
            u.pathname = u.pathname.replace(/picker\.js$/, '');
            return u.href;
        }
        u.pathname = u.pathname.replace(/[^/]*$/, 'library.html');
        return u.href;
    }
    const isCopy = (base) => /\.html?(?:$|[?#])/.test(base);

    /* The iframe's address for one pick: mode=pick, the filter as the app's query. */
    function frameUrl(base, opts) {
        const o = opts || {};
        const u = new URL(base, root.location ? root.location.href : undefined);
        u.searchParams.set('mode', 'pick');
        if (o.multiple) u.searchParams.set('multiple', '1');
        const f = o.filter || {};
        for (const [k, v] of Object.entries(f)) {
            if (v === undefined || v === null || v === '') continue;
            if (k === 'exclude' || k === 'physical') continue;
            if (k === 'q' || k === 'category' || k === 'maker' || k === 'sort') u.searchParams.set(k, String(v));
            else u.searchParams.set(`f_${k}`, (Array.isArray(v) ? v : [v]).join(','));
        }
        /* the host's scope (ROAD-3604): an array is categories, an object is {facet: values} */
        const ex = f.exclude;
        const byFacet = Array.isArray(ex) || typeof ex === 'string' ? { category: [].concat(ex) } : (ex || {});
        for (const [k, v] of Object.entries(byFacet)) {
            for (const x of [].concat(v == null ? [] : v)) if (String(x)) u.searchParams.append(`exclude_${k}`, String(x));
        }
        if (f.physical || o.physical) u.searchParams.set('physical', '1');
        return u.href;
    }

    /* A root-relative ref url made absolute against where the answer came from. */
    function absolute(ref, origin) {
        if (!ref || !ref.url || !origin || !/^\//.test(ref.url)) return ref;
        return Object.assign({}, ref, { url: new URL(ref.url, origin).href });
    }

    /* One app message (toHost.part) → an item {bim, ref}; null when it is not one. */
    function toItem(msg, origin) {
        if (!msg || msg.protocol !== PROTOCOL || msg.type !== 'part') return null;
        const bim = msg.bim || msg.part;
        if (!bim || !bim.id) return null;
        const ref = msg.ref || bim.ref || { part: bim.id, url: `/api/bim/parts/${bim.id}`, rev: '' };
        return { bim, ref: absolute(ref, origin) };
    }

    /* The application/x-apk-bim payload, and reading it back off a drop. */
    function dragPayload(item) {
        return JSON.stringify({ bim: item.bim, ref: item.ref });
    }
    function parseDrop(text) {
        try {
            const v = JSON.parse(text);
            return v && v.bim && v.bim.id && v.ref && v.ref.part ? v : null;
        } catch (_) { return null; }
    }
    function readDrop(event) {
        const dt = event && event.dataTransfer;
        if (!dt) return null;
        return parseDrop(dt.getData(MIME));
    }
    function carries(event) {
        const types = event && event.dataTransfer && event.dataTransfer.types;
        return !!types && Array.prototype.indexOf.call(types, MIME) >= 0;
    }
    /* Make `el` a drag source of `item` (or of what `item()` returns at drag time). → undo. */
    function dragSource(el, item) {
        const start = (e) => {
            const it = typeof item === 'function' ? item(e) : item;
            if (!it) return;
            e.dataTransfer.effectAllowed = 'copy';
            e.dataTransfer.setData(MIME, dragPayload(it));
            e.dataTransfer.setData('text/plain', it.ref.part);
        };
        el.draggable = true;
        el.addEventListener('dragstart', start);
        return () => { el.draggable = false; el.removeEventListener('dragstart', start); };
    }

    function cancelled() {
        const e = new Error('the library was closed without a pick');
        e.name = 'AbortError';
        e.code = 'cancelled';
        return e;
    }

    /* Where THIS page's own host keeps the live app (ROAD-3572): on an https page (the
       gateway, apk.local) this origin's /library/, on an http page this host on 8160 —
       the rule OS.bimLibraryAppUrl follows. '' where there is none to try: no http page,
       or the public site, whose copy reads the snapshot beside it. Lets one script tag —
       the published copy, reachable by a relative path from every softapp — call up the
       live library on the bench and the snapshot on apk.audio. */
    function liveBaseFor(loc) {
        if (!loc || !/^https?:$/.test(loc.protocol || '') || !loc.hostname) return '';
        if (loc.origin === new URL(PUBLIC).origin) return '';
        return loc.protocol === 'https:' ? `${loc.origin}/library/` : `http://${loc.hostname}:8160/library/`;
    }

    /* Does the live app answer? Two and a half seconds, then the published copy. */
    async function live(base) {
        if (isCopy(base)) return false;
        try {
            const ctl = new AbortController();
            const t = setTimeout(() => ctl.abort(), 2500);
            const r = await fetch(new URL('/api/bim/health', base).href, { cache: 'no-store', signal: ctl.signal });
            clearTimeout(t);
            return r.ok;
        } catch (_) { return false; }
    }

    const CSS = `
:host{all:initial}
*{box-sizing:border-box}
.back{position:fixed;inset:0;background:rgba(0,0,0,.62);z-index:2147483000;display:flex;align-items:center;justify-content:center;font:13px/1.35 Inter,system-ui,sans-serif;color:#e5e7eb}
.box{width:min(1180px,96vw);height:min(800px,92vh);background:#16181d;border:1px solid #2c3038;border-radius:10px;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 20px 60px rgba(0,0,0,.6)}
header{display:flex;gap:8px;align-items:center;padding:9px 12px;border-bottom:1px solid #2c3038}
header b{color:#F4902C;margin-right:auto;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
button{font:inherit;cursor:pointer;border-radius:6px;border:1px solid #2c3038;background:#1d2027;color:#e5e7eb;padding:4px 10px}
button.on{border-color:#F4902C;color:#F4902C}
button.done{background:#F4902C;color:#111;border-color:#F4902C;font-weight:600}
button.done[disabled]{opacity:.4;cursor:default}
.x{border:0;background:none;font-size:18px;color:#9ca3af}
.via{color:#9ca3af;font-size:11px}
.body{flex:1;min-height:0;display:flex}
iframe{flex:1;border:0;background:#111}
.tray{flex:none;padding:6px 12px;border-top:1px solid #2c3038;color:#9ca3af;font-size:12px;min-height:30px;white-space:nowrap;overflow:auto}
.tray span{display:inline-block;background:#1d2027;border:1px solid #2c3038;border-radius:999px;padding:1px 8px;margin-right:4px;color:#e5e7eb}
`;

    /** Open the library over the page. → Promise<[{bim, ref}]>; cancel rejects. */
    function pick(opts) {
        const o = Object.assign({ title: 'Pick from the BIM library', multiple: false }, opts || {});
        if (!doc) return Promise.reject(new Error('APKLibrary.pick needs a page'));
        return (async () => {
            let base = API.base;
            let up = await live(base);
            /* loaded as a published copy and not pointed anywhere: the live app on this host
               when it answers, else the copy */
            if (!up && isCopy(base) && !root.APK_LIBRARY_BASE) {
                const near = liveBaseFor(root.location);
                if (near && await live(near)) { base = near; up = true; }
            }
            if (!up && !isCopy(base)) base = API.fallback;
            const origin = isCopy(base) ? null : new URL(base).origin;
            return new Promise((resolve, reject) => {
                const host = doc.createElement('div');
                host.setAttribute('data-apk-library-picker', '');
                const sh = host.attachShadow({ mode: 'open' });
                const el = (tag, cls, text) => { const e = doc.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
                const back = el('div', 'back');
                const box = el('div', 'box');
                box.setAttribute('role', 'dialog');
                box.setAttribute('aria-label', o.title);
                const head = el('header');
                const title = el('b', null, `📚 ${o.title}`);
                const via = el('span', 'via', up ? 'live library' : 'published snapshot');
                const done = o.multiple ? el('button', 'done', 'Done') : null;
                const x = el('button', 'x', '✕');
                x.title = 'Close (Esc)';
                head.append(title, via);
                if (done) { done.disabled = true; head.append(done); }
                head.append(x);
                const body = el('div', 'body');
                const frame = el('iframe');
                frame.title = 'BIM Library';
                frame.src = frameUrl(base, o);
                body.append(frame);
                const tray = el('div', 'tray', o.multiple ? 'Choose parts; each is added here. Done returns them all.' : '');
                tray.hidden = !o.multiple;
                box.append(head, body, tray);
                back.append(box);
                sh.append(el('style', null, CSS), back);
                doc.body.append(host);

                const picked = [];
                const finish = (ok) => {
                    root.removeEventListener('message', onMessage);
                    doc.removeEventListener('keydown', onKey, true);
                    host.remove();
                    if (ok) resolve(picked.slice()); else reject(cancelled());
                };
                const add = (item) => {
                    if (!item) return;
                    if (!o.multiple) { picked.push(item); finish(true); return; }
                    picked.push(item);
                    tray.replaceChildren(...picked.map((it) => el('span', null, it.bim.name || it.bim.model || it.bim.id)));
                    done.disabled = false;
                    done.textContent = `Done · ${picked.length}`;
                };
                const onMessage = (e) => {
                    if (e.source !== frame.contentWindow) return;
                    add(toItem(e.data, origin));
                };
                const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); finish(false); } };
                root.addEventListener('message', onMessage);
                doc.addEventListener('keydown', onKey, true);
                back.addEventListener('click', (e) => { if (e.target === back) finish(false); });
                x.onclick = () => finish(false);
                if (done) done.onclick = () => finish(true);

            });
        })();
    }

    /* THE BENCH'S BOXES OF A PART (ROAD-3596, from the retired /api/bim/ui/picker.js).
       Connected + discovered + known + presenting a panel: go for it. Live boxes are the
       bench's, not the library's: they come from BIM's /api/bim on THIS page's origin (the
       gateway, :8080's proxy) — APK_BIM_API or API.api moves it. No API (a static site): []. */
    function apiBase() {
        if (root.APK_BIM_API) return String(root.APK_BIM_API).replace(/\/$/, '');
        const loc = root.location;
        return loc && /^https?:$/.test(loc.protocol || '') ? `${loc.origin}/api/bim` : '';
    }
    /** The bench's devices of a part, online first, each with `panel` (its default GUI) or null. */
    async function liveDevices(partId, api) {
        const base = (api || API.api || '').replace(/\/$/, '');
        if (!base || !partId) return [];
        try {
            const r = await fetch(`${base}/parts/${partId}/live`, { cache: 'no-store' });
            if (!r.ok) return [];
            const body = await r.json();
            return Array.isArray(body.items) ? body.items : [];
        } catch (_) { return []; }
    }
    /** The first ONLINE device of a part that presents a panel, or null. */
    async function defaultGuiFor(partId, api) {
        return (await liveDevices(partId, api)).find((d) => d && d.state === 'online' && d.panel && d.panel.prefix) || null;
    }
    /** Open a device's own panel in the OS shell (OS/Apps/Frames/go-to-device). False outside the shell. */
    function openDefaultGui(device, label) {
        const panel = (device && device.panel) || device;
        if (!panel || !panel.prefix) return false;
        const shell = root.top && root.top !== root ? root.top : (root.opener || null);
        if (!shell) return false;
        shell.postMessage({ apkos: 'device', action: 'open-console', prefix: panel.prefix,
                            label: label || (device && device.name) || panel.model }, '*');
        return true;
    }

    const API = {
        PROTOCOL, MIME, PUBLIC,
        api: apiBase(),
        liveDevices, defaultGuiFor, openDefaultGui,
        base: root.APK_LIBRARY_BASE || baseOf(script),
        fallback: PUBLIC,
        pick, dragSource, readDrop, carries,
        // pure, for hosts and tests
        baseOf, liveBaseFor, frameUrl, toItem, absolute, dragPayload, parseDrop, live
    };
    root.APKLibrary = API;
    if (typeof module !== 'undefined' && module.exports) module.exports = API;
})(typeof globalThis !== 'undefined' ? globalThis : this);
