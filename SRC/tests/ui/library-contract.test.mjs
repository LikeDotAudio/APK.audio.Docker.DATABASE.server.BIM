// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* apk.bim.library@1 (ROAD-3575/3576): the samples fit the schema, and what the picker
   loader builds — an item from the app's `part` message, the drag
   payload, the iframe address — fits it too.

       node --test PODS/POD.database/DATABASE.server.BIM/SRC/tests/ui/library-contract.test.mjs */
import test from 'node:test';
import assert from 'node:assert';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { checkSamples, validate, validateMessage } from '../../bim/ui/contract/validate.mjs';

const dir = new URL('../../bim/ui/contract/library@1/', import.meta.url);
const schema = JSON.parse(readFileSync(new URL('library.schema.json', dir), 'utf8'));
const samples = JSON.parse(readFileSync(new URL('samples.json', dir), 'utf8'));
const L = createRequire(import.meta.url)('../../bim/ui/library-picker.js');
const def = (name) => schema.$defs[name];

test('every sample fits, one of each message', () => {
    assert.deepStrictEqual(checkSamples(schema, samples), []);
});

test('a broken message is caught (the validator is not a rubber stamp)', () => {
    const part = samples.toHost.find((m) => m.type === 'part');
    assert.ok(validateMessage(schema, 'toHost', { ...part, ref: { part: 'x' } }).length > 0, 'a ref without url / rev');
    assert.ok(validateMessage(schema, 'toHost', { ...part, type: 'nope' }).length > 0);
});

test('the app\'s part message becomes an item with an absolute ref', () => {
    const msg = { protocol: L.PROTOCOL, type: 'part', part: samples.pick[0].bim, bim: samples.pick[0].bim,
                  ref: { part: 'keysight/34401a', url: '/api/bim/parts/keysight/34401a', rev: '3f1c0a9be27d4410' } };
    const item = L.toItem(msg, 'http://bench:8160');
    assert.strictEqual(item.ref.url, 'http://bench:8160/api/bim/parts/keysight/34401a');
    assert.deepStrictEqual(validate(def('item'), item, schema), []);
    assert.deepStrictEqual(validate(def('pick'), [item], schema), []);
    assert.strictEqual(L.toItem({ protocol: 'other', type: 'part', part: {} }), null);
    // a host written before @1 carried bim / ref: the part alone still makes an item
    const old = L.toItem({ protocol: L.PROTOCOL, type: 'part', part: { id: 'acme/m8' } }, 'http://bench:8160');
    assert.deepStrictEqual(validate(def('item'), old, schema), []);
});

test('the drag payload round-trips and fits `drag`', () => {
    const text = L.dragPayload(samples.pick[1]);
    const back = L.parseDrop(text);
    assert.deepStrictEqual(validate(def('drag'), back, schema), []);
    assert.deepStrictEqual(back, samples.pick[1]);
    assert.strictEqual(L.parseDrop('{"bim":{}}'), null);
    assert.strictEqual(L.parseDrop('not json'), null);
    const dt = { data: {}, types: [], setData(k, v) { this.data[k] = v; this.types.push(k); }, getData(k) { return this.data[k] || ''; } };
    const el = { listeners: {}, addEventListener(n, f) { this.listeners[n] = f; }, removeEventListener() {} };
    L.dragSource(el, samples.pick[0]);
    el.listeners.dragstart({ dataTransfer: dt });
    assert.ok(el.draggable);
    assert.ok(L.carries({ dataTransfer: dt }));
    assert.strictEqual(dt.getData('text/plain'), 'keysight/34401a');
    assert.deepStrictEqual(L.readDrop({ dataTransfer: dt }), samples.pick[0]);
});

test('where the app is, and the iframe address a filter makes', () => {
    assert.strictEqual(L.baseOf('http://bench:8160/library/picker.js'), 'http://bench:8160/library/');
    assert.strictEqual(L.baseOf('https://apk.audio/APK%3AOS/system/bim/library/picker.js'),
                       'https://apk.audio/APK%3AOS/system/bim/library/library.html', 'the published copy opens the snapshot app');
    assert.strictEqual(L.baseOf(''), L.PUBLIC);
    // a published copy loaded on the bench tries this host's live app first (ROAD-3572)
    const at = (href) => new URL(href);
    assert.strictEqual(L.liveBaseFor(at('http://bench:8080/APK%3ASoftapps/EDITORS/EDITORS.BOM/index.html')), 'http://bench:8160/library/');
    assert.strictEqual(L.liveBaseFor(at('https://apk.local/APK%3AOS/index.html')), 'https://apk.local/library/', 'the gateway: same origin, never mixed content');
    assert.strictEqual(L.liveBaseFor(at('https://apk.audio/APK%3AOS/index.html')), '', 'the public site keeps its snapshot');
    assert.strictEqual(L.liveBaseFor(at('file:///tmp/x.html')), '');
    const u = new URL(L.frameUrl('http://bench:8160/library/', { multiple: true, filter: { q: '34401', category: 'Test & Measurement', connector: ['BNC', 'GPIB'] } }));
    assert.strictEqual(u.searchParams.get('mode'), 'pick');
    assert.strictEqual(u.searchParams.get('multiple'), '1');
    assert.strictEqual(u.searchParams.get('q'), '34401');
    assert.strictEqual(u.searchParams.get('f_connector'), 'BNC,GPIB');
});

test('the bench\'s boxes of a part, and opening one\'s own panel (ROAD-3596)', async () => {
    const was = globalThis.fetch;
    const asked = [];
    globalThis.fetch = async (url) => { asked.push(url); return { ok: true, json: async () => ({ items: [
        { name: 'dmm-2', state: 'offline', panel: { prefix: 'p2' } },
        { name: 'dmm-1', state: 'online', panel: { prefix: 'APK.audio/Gui/Panels/dmm-1' } }] }) }; };
    try {
        const live = await L.liveDevices('keysight/34401a', 'http://bench:8080/api/bim/');
        assert.strictEqual(asked[0], 'http://bench:8080/api/bim/parts/keysight/34401a/live');
        assert.strictEqual(live.length, 2);
        assert.strictEqual((await L.defaultGuiFor('keysight/34401a', 'http://bench:8080/api/bim')).name, 'dmm-1');
        assert.deepStrictEqual(await L.liveDevices('keysight/34401a', ''), [], 'no API (a static site): none');
    } finally { globalThis.fetch = was; }
    assert.strictEqual(L.openDefaultGui({ name: 'x' }), false, 'no panel, nothing to open');
});

test('wide {on} and lens {lens} fit the contract; a wide without `on` does not (ROAD-3603)', () => {
    assert.deepStrictEqual(validateMessage(schema, 'toHost', { protocol: 'apk.bim.library@1', type: 'wide', on: false }), []);
    assert.ok(validateMessage(schema, 'toHost', { protocol: 'apk.bim.library@1', type: 'wide' }).length > 0);
    assert.deepStrictEqual(validateMessage(schema, 'toLibrary', { protocol: 'apk.bim.library@1', type: 'lens', lens: 'part' }), []);
    assert.ok(validateMessage(schema, 'toLibrary', { protocol: 'apk.bim.library@1', type: 'lens' }).length > 0);
});

test('a host leaves Concepts out: exclude and physical make the iframe address and fit `filter` (ROAD-3604)', () => {
    const f = samples.filter;
    assert.deepStrictEqual(validate(def('filter'), f, schema), []);
    assert.deepStrictEqual(validate(def('filter'), { exclude: { category: ['Concepts'], class: ['Software'] } }, schema), []);
    assert.ok(validate(def('filter'), { physical: 'yes' }, schema).length > 0, 'physical is a boolean');
    assert.ok(validate(def('filter'), { exclude: [1] }, schema).length > 0, 'an exclusion names its values');
    const u = new URL(L.frameUrl('http://bench:8160/library/', { filter: f }));
    assert.deepStrictEqual(u.searchParams.getAll('exclude_category'), ['Concepts']);
    assert.strictEqual(u.searchParams.get('physical'), '1');
    assert.strictEqual(u.searchParams.get('f_connector'), 'BNC,GPIB');
    assert.ok(!u.searchParams.has('f_exclude') && !u.searchParams.has('f_physical'), 'the scope is not a facet');
    const two = new URL(L.frameUrl('http://bench:8160/library/', { filter: { exclude: { category: ['Concepts', 'Other'] } } }));
    assert.deepStrictEqual(two.searchParams.getAll('exclude_category'), ['Concepts', 'Other'], 'repeatable');
    const top = new URL(L.frameUrl('http://bench:8160/library/', { physical: true }));
    assert.strictEqual(top.searchParams.get('physical'), '1', 'pick({physical: true}) too');
    assert.ok(!new URL(L.frameUrl('http://bench:8160/library/', {})).searchParams.has('physical'));
});
