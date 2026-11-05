// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* THE LIBRARY BUTTON — one picker for every place that needs a device.

   Served by DATABASE.server.BIM itself, so no softapp carries a copy:

     const { libraryButton, pickPart } = await import('/api/bim/ui/picker.js');
     toolbar.append(libraryButton({ title: 'Add to BOM' }, part => addRow(part)));
     // or: const part = await pickPart({ filter: { rack: 1 } });   // null when cancelled

   pickPart opens the BIM library as a modal — search, departments, makers,
   cards drawn from each part's own front panel — and resolves with the FULL
   part (apk.bim.part/1). `filter` takes the server's filters (category,
   maker, connector, ru, stage, rack, has_ports, has_image, q). `multi: true`
   keeps the modal open and calls onPick for each part added.

   A page that cannot reach /api/bim (a published static site) gets a failed
   import: wrap the import in try/catch and keep the page's own fallback. */

// The library is wherever this file was served from (…/api/bim/ui/picker.js → …/api/bim).
const API = (globalThis.APK_BIM_API || new URL('..', import.meta.url).href).replace(/\/$/, '');
const CATEGORIES = ['Audio', 'Microphones', 'Video', 'Network', 'Control', 'Power',
  'Infrastructure', 'Test & Measurement', 'Computing', 'Accessories', 'Other'];

const CSS = `
:host{all:initial}
*{box-sizing:border-box}
button{all:unset;box-sizing:border-box;cursor:pointer}
.bimpk-back{position:fixed;inset:0;background:rgba(0,0,0,.62);z-index:2147483000;display:flex;align-items:center;justify-content:center;font:13px/1.35 Inter,system-ui,sans-serif}
.bimpk{width:min(1100px,96vw);height:min(760px,92vh);background:#16181d;color:#e5e7eb;border:1px solid #2c3038;border-radius:10px;display:flex;flex-direction:column;box-shadow:0 20px 60px rgba(0,0,0,.6)}
.bimpk header{display:flex;gap:10px;align-items:center;padding:12px 14px;border-bottom:1px solid #2c3038}
.bimpk header b{color:#F4902C;white-space:nowrap}
.bimpk input,.bimpk select{background:#0f1115;color:#e5e7eb;border:1px solid #2c3038;border-radius:6px;padding:7px 9px;font:inherit}
.bimpk input[type=search]{flex:1;min-width:0}
.bimpk .x{background:none;border:0;color:#9ca3af;font-size:18px;cursor:pointer;padding:2px 6px}
.bimpk .cats{display:flex;gap:6px;flex-wrap:wrap;padding:8px 14px;border-bottom:1px solid #2c3038}
.bimpk .chip{border:1px solid #2c3038;background:#1d2027;color:#cbd5e1;border-radius:999px;padding:3px 10px;cursor:pointer;font-size:12px}
.bimpk .chip[aria-pressed=true]{border-color:#F4902C;color:#F4902C}
.bimpk .chip small{color:#6b7280;margin-left:4px}
.bimpk .grid{flex:1;overflow:auto;padding:12px 14px;display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));grid-auto-rows:max-content;gap:10px;align-content:start}
.bimpk .card{background:#1d2027;border:1px solid #2c3038;border-radius:8px;cursor:pointer;display:flex;flex-direction:column;overflow:hidden;text-align:left;color:inherit;font:inherit;padding:0}
.bimpk .card:hover,.bimpk .card:focus{border-color:#F4902C;outline:none}
.bimpk .card .pic{flex:none;height:88px;background:#0f1115;display:flex;align-items:center;justify-content:center}
.bimpk .card .pic img{max-width:94%;max-height:80px}
.bimpk .card .t{padding:7px 9px 9px}
.bimpk .card .mk{color:#F4902C;font-size:11px;text-transform:uppercase;letter-spacing:.04em}
.bimpk .card .md{font-weight:600;margin:1px 0 3px;word-break:break-word}
.bimpk .card .meta{color:#9ca3af;font-size:11px}
.bimpk .card .stub{color:#fbbf24}
.bimpk .card .gui{color:#34d399;font-weight:600}
.bimpk footer{display:flex;justify-content:space-between;align-items:center;padding:9px 14px;border-top:1px solid #2c3038;color:#9ca3af;font-size:12px}
.bimpk footer button{background:#F4902C;color:#111;border:0;border-radius:6px;padding:6px 12px;font-weight:600;cursor:pointer}
.bimpk footer button[disabled]{opacity:.4;cursor:default}
.bimpk .msg{grid-column:1/-1;color:#9ca3af;padding:30px;text-align:center}
`;

// Only the button lives in the page's DOM, so only its rule enters the page's CSS.
const BUTTON_CSS = `
.bimpk-btn{display:inline-flex;align-items:center;gap:6px;background:#1d2027;color:#e5e7eb;border:1px solid #F4902C;border-radius:6px;padding:5px 11px;font:600 12px Inter,system-ui,sans-serif;cursor:pointer}
.bimpk-btn:hover{background:#F4902C;color:#111}
`;

function ensureCss() {
  if (document.getElementById('bimpk-css')) return;
  const st = document.createElement('style');
  st.id = 'bimpk-css';
  st.textContent = BUTTON_CSS;
  document.head.append(st);
}

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'text') e.textContent = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...kids.filter(k => k != null));
  return e;
}

/* A failure is a PROBLEM CARD (APKSoftapp.showProblem, the catalogue in
   contracts/problems/problems.json): what happened, why, what to do, Retry.
   A page without apk-softapp still gets one plain line. */
class LibraryError extends Error {
  constructor(code, detail) { super(detail); this.code = code; this.detail = detail; }
}

async function getJson(path) {
  let r;
  try {
    r = await fetch(API + path);
  } catch (e) {
    throw new LibraryError('fetch_failed', `${API}${path} — ${e.message}`);
  }
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    const code = body.code || (r.status === 404 ? 'http_not_found' : r.status === 401 || r.status === 403 ? 'permission_denied' : 'http_server_error');
    throw new LibraryError(code, `${API}${path} answered ${r.status}${body.error ? ` — ${body.error}` : ''}`);
  }
  try {
    return await r.json();
  } catch (_) {
    throw new LibraryError('bad_json', `${API}${path} did not answer JSON (an error page?)`);
  }
}

/** Show a library failure the bench's way: into `slot` when given, else the corner stack. */
export function reportProblem(err, { slot = null, onRetry = null, subject = '📚 BIM library' } = {}) {
  const S = globalThis.APKSoftapp;
  const code = err?.code || 'fetch_failed';
  const detail = err?.detail || err?.message || String(err);
  if (S?.showProblem) return S.showProblem(code, { detail, subject, into: slot || undefined, onRetry: onRetry || undefined });
  const line = `${subject}: ${detail}`;
  if (slot) slot.textContent = line;
  else console.error(line);
  return null;
}

function query(filter, q, category, offset, limit) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(filter || {})) if (v !== undefined && v !== null && v !== '') qs.set(k, v === true ? '1' : String(v));
  if (q) qs.set('q', q);
  if (category) qs.set('category', category);
  qs.set('offset', String(offset));
  qs.set('limit', String(limit));
  qs.set('sort', 'featured');
  return qs;
}

/** Open the library; resolve with the chosen FULL part, or null when closed. */
export function pickPart({ title = 'Add from the device library', filter = {}, multi = false, onPick = null } = {}) {
  return new Promise((resolve) => {
    let q = filter.q || '';
    let category = filter.category || '';
    const fixed = { ...filter };
    delete fixed.q;
    delete fixed.category;
    let offset = 0;
    const PAGE = 60;
    let total = 0;
    let added = 0;
    let timer = null;

    const search = el('input', { type: 'search', placeholder: 'Search maker, model, connector…  (Enter picks the first)', value: q });
    const grid = el('div', { class: 'grid', role: 'listbox' });
    const cats = el('div', { class: 'cats' });
    const count = el('span', { text: 'Loading…' });
    const more = el('button', { type: 'button', text: 'More', disabled: true });
    const close = (part = null) => {
      back.getRootNode().host?.remove();
      document.removeEventListener('keydown', onKey, true);
      resolve(part);
    };
    const back = el('div', { class: 'bimpk-back', onclick: (e) => { if (e.target === back) close(); } },
      el('div', { class: 'bimpk', role: 'dialog', 'aria-label': title },
        el('header', {}, el('b', { text: `📚 ${title}` }), search, el('button', { class: 'x', title: 'Close (Esc)', text: '✕', onclick: () => close() })),
        cats, grid,
        el('footer', {}, count, more)));
    // A shadow root: the page's own CSS (every softapp styles <button>) cannot reach the picker.
    const host = el('div', { 'data-bim-picker': '' });
    const root = host.attachShadow({ mode: 'open' });
    root.append(el('style', { text: CSS }), back);
    document.body.append(host);
    setTimeout(() => search.focus(), 0);

    async function choose(summary) {
      try {
        const part = await getJson(`/parts/${summary.id}`);
        if (multi) {
          added += 1;
          count.textContent = `${total.toLocaleString()} parts · ${added} added`;
          onPick?.(part);
        } else {
          onPick?.(part);
          close(part);
        }
      } catch (e) {
        count.textContent = '';
        const slot = el('div', { class: 'msg' });
        grid.prepend(slot);
        reportProblem(e, { slot, onRetry: () => choose(summary), subject: `📚 ${summary.manufacturer || ''} ${summary.model}`.trim() });
      }
    }

    function card(p) {
      const img = el('img', { loading: 'lazy', alt: '', src: p.image || `${API}/parts/${p.id}.svg` });
      img.addEventListener('error', () => { if (!img.src.endsWith('.svg')) img.src = `${API}/parts/${p.id}.svg`; }, { once: true });
      const meta = [p.rack_units ? `${p.rack_units}U` : null, p.port_count ? `${p.port_count} ports` : null, p.class || p.category].filter(Boolean).join(' · ');
      return el('button', { type: 'button', class: 'card', role: 'option', title: p.description || p.name, onclick: () => choose(p) },
        el('div', { class: 'pic' }, img),
        el('div', { class: 't' },
          el('div', { class: 'mk', text: `${p.symbol ? p.symbol + ' ' : ''}${p.manufacturer || ''}` }),
          el('div', { class: 'md', text: p.model }),
          el('div', { class: 'meta' }, meta, p.stage === 'stub' ? el('span', { class: 'stub', text: ' · stub' }) : null,
            p.gui ? el('span', { class: 'gui', title: 'A device of this model is on the bench and presents its own panel (its default GUI)', text: ' · ▶ GUI' }) : null)));
    }

    async function load(reset) {
      if (reset) { offset = 0; grid.replaceChildren(); }
      try {
        const page = await getJson(`/parts?${query(fixed, q, category, offset, PAGE)}`);
        total = page.total;
        if (!page.items.length && !offset) grid.append(el('div', { class: 'msg', text: 'Nothing in the library matches. Try fewer words, or another department.' }));
        page.items.forEach(p => grid.append(card(p)));
        offset += page.items.length;
        count.textContent = `${total.toLocaleString()} part${total === 1 ? '' : 's'}${added ? ` · ${added} added` : ''}`;
        more.disabled = offset >= total;
      } catch (e) {
        const slot = el('div', { class: 'msg' });
        grid.replaceChildren(slot);
        count.textContent = '';
        reportProblem(e, { slot, onRetry: () => refresh() });
      }
    }

    async function loadCats() {
      try {
        const qs = query(fixed, q, '', 0, 1);
        const f = await getJson(`/facets?${qs}`);
        const counts = Object.fromEntries((f.category || []).map(c => [c.value, c.count]));
        cats.replaceChildren(
          el('button', { type: 'button', class: 'chip', 'aria-pressed': String(!category), onclick: () => { category = ''; refresh(); } }, 'All'),
          ...CATEGORIES.filter(c => counts[c]).map(c => el('button', { type: 'button', class: 'chip', 'aria-pressed': String(category === c), onclick: () => { category = c; refresh(); } }, c, el('small', { text: counts[c].toLocaleString() }))));
      } catch (_) { /* the grid says why */ }
    }

    function refresh() { loadCats(); load(true); }

    search.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => { q = search.value.trim(); refresh(); }, 220); });
    more.addEventListener('click', () => load(false));
    grid.addEventListener('scroll', () => { if (!more.disabled && grid.scrollTop + grid.clientHeight > grid.scrollHeight - 200) { more.disabled = true; load(false); } });
    function onKey(e) {
      if (e.key === 'Escape') { e.stopPropagation(); close(); }
      if (e.key === 'Enter' && back.getRootNode().activeElement === search) {
        e.preventDefault();
        grid.querySelector('.card')?.click();
      }
    }
    document.addEventListener('keydown', onKey, true);
    refresh();
  });
}

/** A "📚 Library" button that opens the picker and hands each chosen part to onPick. */
export function libraryButton({ label = '📚 Library', title = 'Add from the device library', filter = {}, multi = false } = {}, onPick) {
  ensureCss();
  return el('button', { type: 'button', class: 'bimpk-btn', title, onclick: () => pickPart({ title, filter, multi, onPick }) }, label);
}

/** Port totals of a part, for the callers that list I/O (BOM rows, schematic symbols). */
export function portSummary(part) {
  const by = { input: 0, output: 0, connection: 0, supply: 0 };
  for (const p of part.ports || []) by[p.side] = (by[p.side] || 0) + (p.count || 1);
  return by;
}

/* ---------------------------------------------------------------- default GUI
   Connected + discovered + known + presenting a panel: GO FOR IT. A device's
   default GUI is the panel it publishes on the bus; the OS shell opens it on
   {apkos:'device', action:'open-console', prefix} (OS/Apps/Frames/go-to-device). */

/** The bench's devices of a part, online first, each with `panel` (its default GUI) or null. */
export async function liveDevices(partId) {
  try {
    return (await getJson(`/parts/${partId}/live`)).items || [];
  } catch (_) {
    return [];
  }
}

/** The first ONLINE device of a part that presents a panel, or null. */
export async function defaultGuiFor(partId) {
  return (await liveDevices(partId)).find(d => d.state === 'online' && d.panel?.prefix) || null;
}

/** Open a device's own panel in the OS shell. False when this page is not inside the shell. */
export function openDefaultGui(device, label) {
  const panel = device?.panel || device;
  if (!panel?.prefix) return false;
  const shell = window.top !== window ? window.top : (window.opener || null);
  if (!shell) return false;
  shell.postMessage({ apkos: 'device', action: 'open-console', prefix: panel.prefix, label: label || device?.name || panel.model }, '*');
  return true;
}
