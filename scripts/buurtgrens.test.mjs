// node --test scripts/buurtgrens.test.mjs
//
// Kleine buurten krijgen geen cijfers. Bij minder dan 200 inwoners gaat een
// telling als "20 bijstandsontvangers" over herkenbare mensen. Deze toets
// houdt alle gepubliceerde buurtbestanden eraan:
//   - data/buurten/ (alle gemeenten, scripts/fetch_buurten.py)
//   - data/gemeenten/<slug>/buurtcijfers.json
//   - data/gemeenten/<slug>/<slug>_cbs.js
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import vm from 'node:vm';

const WORTEL = new URL('../', import.meta.url);
const lees = (p) => readFileSync(new URL(p, WORTEL), 'utf8');
const GRENS = 200;
const slugs = readdirSync(new URL('data/gemeenten/', WORTEL), { withFileTypes: true })
  .filter((d) => d.isDirectory()).map((d) => d.name);

test('<slug>_cbs.js: geen cijfers in een jaar onder de grens', () => {
  let bestanden = 0;
  for (const slug of slugs) {
    const pad = `data/gemeenten/${slug}/${slug}_cbs.js`;
    if (!existsSync(new URL(pad, WORTEL))) continue;
    bestanden++;
    const ctx = { window: {} };
    vm.runInNewContext(lees(pad), ctx);
    for (const [code, b] of Object.entries(ctx.window.CBS_WB.buurten)) {
      for (const [jaar, n] of Object.entries(b.tijdreeksen.aantal_inwoners ?? {})) {
        if (n == null || n >= GRENS) continue;
        for (const [sleutel, reeks] of Object.entries(b.tijdreeksen)) {
          if (sleutel === 'aantal_inwoners') continue;
          assert.equal(reeks[jaar] ?? null, null, `${pad} ${code} ${jaar} (${n} inwoners): ${sleutel}`);
        }
      }
    }
  }
  assert.ok(bestanden >= 1);
});

test('buurtcijfers.json: kleine buurten zonder waarden', () => {
  let bestanden = 0;
  for (const slug of slugs) {
    const pad = `data/gemeenten/${slug}/buurtcijfers.json`;
    if (!existsSync(new URL(pad, WORTEL))) continue;
    bestanden++;
    for (const f of JSON.parse(lees(pad)).features) {
      const n = f.properties.inwoners;
      if (n == null || n >= GRENS) continue;
      assert.deepEqual(f.properties.w, {}, `${pad} ${f.properties.code} (${n} inwoners)`);
    }
  }
  assert.ok(bestanden >= 1);
});

test('data/buurten/: elke gemeente heeft haar kaart en haar reeksen, en kleine buurten geen cijfers', () => {
  const json = (p) => JSON.parse(lees(p));
  const index = json('data/buurten/index.json');
  assert.equal(index.metadata.min_inwoners, GRENS);
  const codes = json('data/landelijk/gemeenten.json').gemeenten.map((g) => g.code).sort();
  for (const soort of ['kaart', 'reeks']) {
    assert.deepEqual(readdirSync(new URL(`data/buurten/${soort}/`, WORTEL)).sort(), codes.map((c) => `${c}.json`), soort);
  }
  for (const code of codes) {
    const kaart = json(`data/buurten/kaart/${code}.json`);
    const reeks = json(`data/buurten/reeks/${code}.json`);
    assert.equal(kaart.gemeente.code, code);
    assert.equal(reeks.gemeente.code, code);
    assert.ok(kaart.features.length > 0, code);
    const opKaart = new Set();
    for (const { properties: p, geometry } of kaart.features) {
      opKaart.add(p.code);
      assert.ok(p.code.startsWith(`BU${code.slice(2)}`) && geometry?.coordinates.length, p.code);
      assert.deepEqual(Object.keys(p.w).filter((k) => !index.metadata.velden[k]), [], p.code);
      const klein = p.inwoners == null || p.inwoners < GRENS;
      assert.equal(!!p.klein, klein, p.code);
      if (klein) assert.deepEqual(p.w, {}, p.code);
    }
    for (const [buurt, r] of [['', reeks.gemeente.reeks], ...Object.entries(reeks.buurten)]) {
      if (buurt) assert.ok(opKaart.has(buurt), `${buurt} staat niet op de kaart`);
      for (const [k, w] of Object.entries(r)) {
        assert.ok(index.indicatoren[k] && w.length === index.jaren.length, `${code} ${buurt} ${k}`);
        if (!buurt || k === 'aantal_inwoners') continue;
        w.forEach((x, i) => {
          if (x != null) assert.ok(r.aantal_inwoners?.[i] >= GRENS, `${buurt} ${index.jaren[i]}: ${k}`);
        });
      }
    }
  }
});
