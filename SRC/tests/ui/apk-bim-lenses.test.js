// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* The lenses (ROAD-3573) in the page, and the snapshot's offline lenses and search words
   (ROAD-3578): each lens draws the result it is given, and offline the snapshot is shaped by
   the same rules BIM's lenses.py applies.

       node --test PODS/POD.database/DATABASE.server.BIM/SRC/tests/ui/apk-bim-lenses.test.js
*/
'use strict';

const test = require('node:test');
const assert = require('node:assert');
require('../../bim/ui/apk-bim-library.js');
require('../../bim/ui/apk-bim-catalog.js');
require('../../bim/ui/apk-bim-lenses.js');
const L = globalThis.APKBimLibrary;
const Z = globalThis.APKBimLenses;

/* ---------------------------------------------------------------- the snapshot */
const rec = (maker, model, stage, extra) => Object.assign({ id: `${maker}/${model.toLowerCase()}`, maker, manufacturer: maker.toUpperCase(), model,
    name: `${maker.toUpperCase()} ${model}`, stage, category: 'Test & Measurement', class: 'DMM' }, extra);
const items = [
    rec('keysight', '34401A', 'declared', { ru: 2, has: 'pcrk', ports: [{ group: 'HI', side: 'input', domain: 'signal', connector: 'banana', count: 2 },
        { group: 'GPIB', side: 'bidirectional', domain: 'control', connector: 'IEEE-488' }] }),
    rec('keysight', '34410A', 'declared', { has: 'pk', ports: [{ group: 'HI', side: 'input', domain: 'signal', connector: 'banana' }] }),
    rec('acme', 'S1', 'seeded', { has: 'pw', w: 40, ports: [{ group: 'OUT', side: 'output', domain: 'audio', connector: 'XLR', count: 8 }] })
];
const snap = {
    'tree.json': { total: 3, seeded: 1, categories: [{ category: 'Test & Measurement', count: 3, seeded: 1, file: 't.json', hay: 't.hay.json', makers: [] }] },
    't.json': { items },
    't.hay.json': { 'keysight/34401a': 'hp34401 gpib volts', 'acme/s1': 'dante desk' }
};
const fetchSnap = (asked) => async (url) => {
    const name = url.replace(/^\/snap\//, '');
    asked.push(name);
    if (!snap[name]) return { ok: false, status: 404, json: async () => ({}) };
    return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(snap[name])) };
};
const offline = () => L.source({ api: '', snapshot: '/snap/' });

test('offline, a search reads the category\'s words too — and only for a search', async () => {
    const asked = [];
    globalThis.fetch = fetchSnap(asked);
    const src = offline();
    await src.tree();
    await src.search({ category: 'Test & Measurement' });
    assert.ok(!asked.includes('t.hay.json'), 'browsing a category does not fetch its words');
    assert.deepStrictEqual((await src.search({ q: 'gpib' })).parts.map((p) => p.id), ['keysight/34401a']);
    assert.deepStrictEqual((await src.search({ q: 'dante' })).parts.map((p) => p.id), ['acme/s1'], 'a description word, as live');
    assert.strictEqual((await src.search({ q: 'keysight 344' })).total, 2);
});

test('offline lenses: connectors, rack, quality and compare by lenses.py\'s rules', async () => {
    globalThis.fetch = fetchSnap([]);
    const src = offline();
    await src.tree();
    const c = await src.search({ view: 'connectors', per: 1 });
    assert.deepStrictEqual(c.matrix.columns.map((x) => [x.connector, x.parts, x.ports]), [['banana', 2, 3], ['IEEE-488', 1, 1], ['XLR', 1, 8]]);
    assert.deepStrictEqual(c.parts[0].sides, { in: 2, out: 0, control: 1, power: 0 }, 'a page row is a rich row');
    const r = await src.search({ view: 'rack' });
    assert.deepStrictEqual([r.rack.racked, r.rack.unracked, r.rack.ru_total], [1, 2, 2]);
    const q = await src.search({ view: 'quality' });
    const f = Object.fromEntries(q.quality.fields.map((x) => [x.field, [x.declared, x.seeded, x.missing]]));
    assert.deepStrictEqual([f.ports, f.rack_units, f.power], [[2, 1, 0], [1, 0, 2], [0, 1, 2]]);
    const cmp = await src.search({ view: 'compare', ids: ['acme/s1', 'keysight/34401a'] });
    assert.deepStrictEqual(cmp.parts.map((p) => [p.id, p.ports.length]), [['acme/s1', 1], ['keysight/34401a', 2]]);
    const blocks = await src.search({ q: 'gpib' });
    assert.ok(!('hay' in blocks.parts[0]) && !('has' in blocks.parts[0]), 'a block carries no snapshot-only field to the CAD');
});

/* --------------------------------------------------------------- each lens draws */
/* just enough element for a lens: markup in, its children's markup read back live */
function stubEl() {
    const any = () => ({ onclick: null, dataset: {} });
    let html = '';
    let kids = [];
    return { dataset: {}, isConnected: true, className: '',
             get innerHTML() { return html + kids.map((k) => k.innerHTML).join(''); },
             set innerHTML(v) { html = v; kids = []; },
             ownerDocument: { createElement: () => stubEl() },
             appendChild(c) { kids.push(c); }, querySelector: any, querySelectorAll: () => [] };
}
const ctx = (extra) => Object.assign({ api: '', pinned: [], viewers: {}, cad: 'off', filters: () => ({}), filterBy() {}, csv() {}, openPart() {},
    unpinAll() {}, state: () => ({}) }, extra);
const rich = items.map((p) => Object.assign({}, p, { sides: { in: 2, out: 0, control: 1, power: 0 }, connectors: { banana: 2 }, ports_total: 3, rack_units: p.ru }));

test('every lens draws the result it is given', async () => {
    globalThis.location = new URL('http://127.0.0.1:8160/library/');
    globalThis.fetch = fetchSnap([]);
    const src = offline();
    await src.tree();
    const draw = async (lens, q, c) => { const el = stubEl(); Z.render(el, lens, await src.search(q), ctx(c)); return el.innerHTML; };
    assert.match(await draw('table', { view: 'table' }), /<table class="abl-table">[\s\S]*KEYSIGHT 34401A/);
    assert.match(await draw('cards', { view: 'cards' }), /abl-card is-seeded[\s\S]*⚠ seeded/);
    assert.match(await draw('connectors', { view: 'connectors' }), /data-connector="banana"[\s\S]*data-connector="XLR"/);
    assert.match(await draw('rack', { view: 'rack' }), /abl-rack-unit[\s\S]*34401A/);
    assert.match(await draw('quality', { view: 'quality' }), /Connector on every port[\s\S]*Heat strip per maker/);
    assert.match(await draw('compare', { view: 'compare', ids: ['acme/s1', 'keysight/34401a'] }, { pinned: ['acme/s1', 'keysight/34401a'] }),
                 /output · audio · XLR[\s\S]*<b>8<\/b>/);
    assert.match(await draw('compare', { view: 'compare', ids: [] }), /Pin 2–4 parts/);
    assert.match(await draw('blocks', { view: 'blocks' }), /<svg class="abl-blocks-svg"[\s\S]*abl-svg-block is-seeded/);
    assert.match(await draw('3d', { view: 'blocks' }), /finding the 3D viewer/, 'a viewer lens frames VISUALIZER (its host@1 run is checked in Chrome)');
    assert.match(Z.blocksSvg({ parts: rich, page: 1 }), /data-part="keysight\/34401a"/);
});

test('🔌 Vocabulary: a part\'s connector words resolve to the closed vocabulary\'s ids (contracts/ifc/connectors.json, ROAD-3587)', () => {
    const doc = require('../../../../../../contracts/ifc/connectors.json');
    const i = Z.vocabIndex(doc);
    assert.deepStrictEqual(['XLR male', '3-pin XLR male (x2)', 'BNC female', 'RJ45', 'IEC C14 inlet', 'banana', 'no such plug'].map(i.resolve),
                           ['XLR3-M', 'XLR3-M', 'COAX-BNC-F', 'RJ45', 'IEC-C14', 'BANANA', null]);
    assert.strictEqual(Z.normaliseConnector('  XLR \u2013 3  mm. '), 'xlr - 3 mm');
});

test('📖 Catalog draws the engineering face without ownership: grid by category › class, then the specs table (ROAD-3603)', async () => {
    globalThis.fetch = fetchSnap([]);
    const src = offline();
    await src.tree();
    const r = await src.search({ view: 'table', sort: 'catalog' });
    const el = stubEl();
    const c = ctx({ state: () => ({ category: '' }), chooseCategory() {} });
    assert.strictEqual(c.catalogMode, undefined);
    Z.render(el, 'catalog', r, c);
    assert.match(el.innerHTML, /Reading the library/, 'no category chosen: 🗂 Home first (23bd5fd), it reads the tree');
    c.catalogMode = 'visual';
    Z.render(el, 'catalog', r, c);
    assert.match(el.innerHTML, /BIM Library<\/button> <span>›<\/span> <button[^>]*>Catalog<\/button>[\s\S]*🖼 Visual Catalog[\s\S]*Test &amp; Measurement › DMM[\s\S]*data-part="keysight\/34401a"/);
    assert.doesNotMatch(el.innerHTML, /owned|missing|data-own=/, 'no have / missing, no +1 / −1');
    c.catalogMode = 'table';
    Z.render(el, 'catalog', r, c);
    assert.match(el.innerHTML, /<table class="abl-table abl-mc-spec">[\s\S]*Part number[\s\S]*<td class="abl-mono">acme\/s1<\/td>/);
});
