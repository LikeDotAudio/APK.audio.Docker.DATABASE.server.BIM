// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* The shared BIM library browser (ROAD-3570): a thin client of /api/bim/search,
   the snapshot only when no API answers, and a page laid out as BIM blocks.

       node --test PODS/POD.database/DATABASE.server.BIM/SRC/tests/ui/apk-bim-library.test.js
*/
'use strict';

const test = require('node:test');
const assert = require('node:assert');
require('../../bim/ui/apk-bim-library.js');
const L = globalThis.APKBimLibrary;

const part = (maker, model, stage, ports) => ({ id: `${maker}/${model}`, maker, manufacturer: maker.toUpperCase(), model, stage,
                                                category: 'Audio', ports: ports || [{ group: 'IN', side: 'input' }] });
const snap = {
    'tree.json': { total: 3, seeded: 1, categories: [{ category: 'Audio', count: 3, seeded: 1, file: 'audio.json',
                   makers: [{ maker: 'acme', label: 'ACME', count: 2, seeded: 1 }, { maker: 'zed', label: 'ZED', count: 1, seeded: 0 }] }] },
    'audio.json': { items: [part('acme', 'M8', 'declared'), part('acme', 'S1', 'seeded'), part('zed', 'Z9', 'declared')] }
};

const fetchFrom = (answers, asked) => async (url) => {
    asked.push(url);
    const hit = Object.entries(answers).find(([k]) => url.includes(k));
    if (!hit) return { ok: false, status: 404, json: async () => ({}) };
    return { ok: true, status: 200, json: async () => hit[1] };
};

test('with a BIM API the search is the server\'s: one request, the page it returns', async () => {
    const asked = [];
    globalThis.fetch = fetchFrom({ '/api/bim/search': { total: 99, page: 2, per: 10, pages: 10, parts: [part('acme', 'M8', 'declared')] } }, asked);
    const r = await L.source({ api: '/api/bim', snapshot: '/snap/' }).search({ q: 'mixer', category: 'Audio', page: 2, per: 10 });
    assert.strictEqual(r.source, 'api');
    assert.strictEqual(r.total, 99);
    assert.deepStrictEqual(asked, ['/api/bim/search?q=mixer&page=2&per=10&category=Audio']);
});

test('without one, the snapshot: filtered here, paged, and it says so', async () => {
    const asked = [];
    globalThis.fetch = fetchFrom(Object.fromEntries(Object.entries(snap).map(([k, v]) => [`/snap/${k}`, v])), asked);
    const src = L.source({ api: '/api/bim', snapshot: '/snap/' });
    const t = await src.tree();
    assert.strictEqual(t.total, 3);
    assert.strictEqual(src.kind, 'snapshot');
    const r = await src.search({ q: 'acme', page: 1, per: 1 });
    assert.deepStrictEqual([r.source, r.total, r.pages, r.parts[0].model], ['snapshot', 2, 2, 'M8']);
    assert.strictEqual((await src.search({ maker: 'zed' })).parts[0].model, 'Z9');
    assert.strictEqual((await src.search({ q: 'nothing-like-it' })).total, 0);
});

test('no API and no snapshot is an error the page can show, not a silent empty library', async () => {
    globalThis.fetch = fetchFrom({}, []);
    await assert.rejects(L.source({ api: '/api/bim' }).tree(), /HTTP 404/);
});

test('a page is one schematic of the parts themselves; makers are groups; seeded is marked; nothing overlaps', () => {
    const parts = [part('acme', 'M8', 'declared', [{ group: 'IN', side: 'input', count: 40 }]), part('acme', 'S1', 'seeded'), part('zed', 'Z9', 'declared')];
    const { message, box } = L.schematic(parts, 1);
    assert.ok(message.placements.every((p) => p.part === p.ref && message.parts.some((q) => q.id === p.part)));
    assert.deepStrictEqual(message.groups.map((g) => g.name), ['ACME · 1', 'ACME · seeded — unverified · 1', 'ZED · 1']);
    assert.match(message.placements[1].name, /seeded — unverified/);
    assert.deepStrictEqual(message.placements[0].size, [120, 200]);   // 24 header + 16 grouped ports on 10 mm + pads + 14 footer (bimPart BLOCK)
    const rects = message.placements.map((p) => [p.at[0] - p.size[0] / 2, p.at[0] + p.size[0] / 2, p.at[1] - p.size[1] / 2, p.at[1] + p.size[1] / 2]);
    for (let i = 0; i < rects.length; i += 1) for (let j = i + 1; j < rects.length; j += 1) {
        const [a, b] = [rects[i], rects[j]];
        assert.ok(a[1] <= b[0] || b[1] <= a[0] || a[3] <= b[2] || b[3] <= a[2]);
    }
    assert.ok(box.x2 > box.x1);
});

/* ROAD-3604: what a host leaves out — BIM resolves it, the snapshot does it from its tree */
const scoped = {
    'tree.json': { total: 3, seeded: 0, categories: [
        { category: 'Audio', count: 2, seeded: 0, physical: true, file: 'audio.json', makers: [] },
        { category: 'Concepts', count: 1, seeded: 0, physical: false, file: 'concepts.json', makers: [] }] },
    'audio.json': { items: [part('acme', 'M8', 'declared'), Object.assign(part('acme', 'R2', 'declared'), { class: 'Rack' })] },
    'concepts.json': { items: [Object.assign(part('concept', 'mux', 'declared'), { category: 'Concepts' })] }
};

test('exclude and physical go to BIM as exclude_<facet> (repeatable) and physical=1, over GET and the socket (ROAD-3604)', async () => {
    const asked = [];
    globalThis.fetch = fetchFrom({ '/api/bim/search': { total: 0, page: 1, per: 10, pages: 1, parts: [] } }, asked);
    await L.source({ api: '/api/bim' }).search({ q: '', per: 10, exclude: { category: ['Concepts', 'Other'] }, physical: true });
    const qs = new URL(asked[0], 'http://x').searchParams;
    assert.deepStrictEqual(qs.getAll('exclude_category'), ['Concepts', 'Other']);
    assert.strictEqual(qs.get('physical'), '1');
});

test('the snapshot leaves out what physical and exclude name, from the page and every column (ROAD-3604)', async () => {
    const asked = [];
    globalThis.fetch = fetchFrom(scoped, asked);
    const physical = await L.source({ api: '', snapshot: '/snap/' }).search({ q: '', per: 10, physical: true });
    assert.deepStrictEqual(physical.parts.map((p) => p.model).sort(), ['M8', 'R2']);
    assert.ok(!physical.facets.category.some((r) => r.value === 'Concepts'), 'Concepts is in no column');
    assert.ok(!asked.some((u) => u.includes('concepts.json')), 'an excluded category\'s file is not even read');
    const src = L.source({ api: '', snapshot: '/snap/' });
    assert.strictEqual((await src.search({ q: '', per: 10 })).total, 3);
    const byClass = await src.search({ q: '', per: 10, exclude: { class: ['Rack'] } });
    assert.deepStrictEqual(byClass.parts.map((p) => p.model).sort(), ['M8', 'mux']);
    assert.deepStrictEqual(Array.from(L.excludedOf({ physical: true, exclude: { category: ['Audio'] } }, scoped['tree.json']).category).sort(),
                           ['Audio', 'Concepts']);
});

test('a toast is said up the library socket, else through the OS bus, else nowhere (ROAD-3738)', async () => {
    const sent = [];
    class FakeSocket {
        constructor() { setTimeout(() => this.onopen && this.onopen(), 0); }
        send(text) { sent.push(JSON.parse(text)); }
    }
    globalThis.WebSocket = FakeSocket;
    const data = L.source({ api: '/api/bim', socket: 'ws://x/library/ws' });
    assert.strictEqual(data.log('warn', 'not counted'), null);   // the socket not open yet, no OS bus: not said
    await new Promise((r) => setTimeout(r, 5));
    assert.strictEqual(data.log('warn', 'not counted: HTTP 401', { subject: 'lens:collection' }), 'socket');
    assert.deepStrictEqual(sent, [{ type: 'log', level: 'warn', message: 'not counted: HTTP 401', subject: 'lens:collection' }]);
    delete globalThis.WebSocket;
    const heard = [];
    globalThis.window = { APKSoftapp: { log: (level, message, o) => (heard.push([level, message, o.source]), { topic: 't' }) } };
    assert.strictEqual(L.source({ api: '/api/bim' }).log('info', 'hi'), 'bus');
    assert.deepStrictEqual(heard, [['info', 'hi', 'bim-library']]);
    delete globalThis.window;
    assert.strictEqual(L.source({ snapshot: '/snap/' }).log('info', 'hi'), null);
});
