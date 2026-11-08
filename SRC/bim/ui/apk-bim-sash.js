// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* SASH BARS ON EVERY SIDE MENU (owner, 2026-11-07: "sash bars on all the menues").
   Each side panel of the library — the search rail (.abl-browser) and the catalog's
   category / filter column (.abl-mc-side) — gets a thin bar beside its right edge: drag
   it to widen or narrow the panel, double-click it to put the panel back. The width
   is a CSS variable on :root, so a panel the catalog re-renders comes back at the
   width it was dragged to; remembered per viewer in localStorage (a convenience —
   the page is right without it). A panel laid out in a column (narrow window,
   embedded with the search across the top) has no right edge to drag: no bar. */
(function () {
    const SASHES = [
        { panel: '.abl-browser', prop: '--abl-sash-browser', min: 220, max: 0.7 },
        { panel: '.abl-mc-side', prop: '--abl-sash-side', min: 140, max: 0.5 }
    ];
    const KEY = 'apk.bim.library.sash';
    const root = document.documentElement;

    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { saved = {}; }
    SASHES.forEach((s) => { if (saved[s.prop] > 0) root.style.setProperty(s.prop, saved[s.prop] + 'px'); });
    const remember = () => { try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch (e) { /* private window */ } };

    const sideways = (panel) => {
        const parent = panel.parentElement;
        return !!parent && getComputedStyle(parent).flexDirection.indexOf('column') !== 0;
    };

    function arm(panel, s) {
        const next = panel.nextElementSibling;
        if (next && next.classList.contains('abl-sash')) return;
        const bar = document.createElement('div');
        bar.className = 'abl-sash';
        bar.title = 'Drag to resize · double-click to reset';
        bar.setAttribute('role', 'separator');
        bar.setAttribute('aria-orientation', 'vertical');
        panel.after(bar);   // a flex sibling on the panel's edge, not inside a panel that scrolls
        bar.addEventListener('pointerdown', (e) => {
            if (e.button !== 0 || !sideways(panel)) return;
            e.preventDefault(); e.stopPropagation();
            bar.setPointerCapture(e.pointerId);
            const left = panel.getBoundingClientRect().left;
            const room = (panel.parentElement || root).getBoundingClientRect().width;
            document.body.classList.add('is-sashing');
            bar.classList.add('is-dragging');
            const move = (ev) => {
                const w = Math.round(Math.max(s.min, Math.min(room * s.max, ev.clientX - left)));
                root.style.setProperty(s.prop, w + 'px');
                saved[s.prop] = w;
            };
            const up = () => {
                bar.removeEventListener('pointermove', move);
                bar.removeEventListener('pointerup', up);
                bar.removeEventListener('pointercancel', up);
                document.body.classList.remove('is-sashing');
                bar.classList.remove('is-dragging');
                remember();
                window.dispatchEvent(new Event('resize'));   // the lenses lay out to the new width
            };
            bar.addEventListener('pointermove', move);
            bar.addEventListener('pointerup', up);
            bar.addEventListener('pointercancel', up);
        });
        bar.addEventListener('dblclick', () => {
            root.style.removeProperty(s.prop);
            delete saved[s.prop];
            remember();
            window.dispatchEvent(new Event('resize'));
        });
    }

    const scan = () => SASHES.forEach((s) => document.querySelectorAll(s.panel).forEach((p) => arm(p, s)));
    let queued = false;
    const soon = () => { if (queued) return; queued = true; requestAnimationFrame(() => { queued = false; scan(); }); };
    const start = () => { scan(); new MutationObserver(soon).observe(document.body, { childList: true, subtree: true }); };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
