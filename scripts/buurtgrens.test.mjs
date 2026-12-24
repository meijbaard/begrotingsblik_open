// node --test scripts/buurtgrens.test.mjs
//
// Kleine buurten krijgen geen cijfers. Bij minder dan 200 inwoners gaat een
// telling als "20 bijstandsontvangers" over herkenbare mensen. Deze toets
// houdt data/buurten/ eraan (alle gemeenten, scripts/fetch_buurten.py).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const WORTEL = new URL('../', import.meta.url);
const lees = (p) => readFileSync(new URL(p, WORTEL), 'utf8');
const GRENS = 200;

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
