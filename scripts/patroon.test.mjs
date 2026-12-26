// De regel voor een patroon staat op twee plekken: patroon() in
// genereer_structureel.mjs (bij het maken van de cijfers) en patroonVan() in
// app/src/lib/structureel.ts (op de pagina). Hier liggen ze naast elkaar.
//
//   node --test scripts/patroon.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { patroon } from './genereer_structureel.mjs';
import { patroonVan } from '../app/src/lib/structureel.ts';

const gelijk = (verschil, basis) => {
  const p = patroonVan(verschil, basis);
  assert.deepEqual(p, patroon(verschil, basis));
  return p.soort;
};

test('de vier soorten en de grenzen', () => {
  assert.equal(gelijk({}, {}), 'te_laag_geraamd'); // n = 0: zo doet het script het ook
  assert.equal(gelijk({ 2020: 500, 2021: 400, 2022: 300, 2023: -10 }, {}), 'te_laag_geraamd');
  assert.equal(gelijk({ 2020: -500, 2021: -400, 2022: -300, 2023: 10 }, {}), 'te_hoog_geraamd');
  assert.equal(gelijk({ 2020: 500, 2021: -500, 2022: 500, 2023: -500 }, {}), 'wisselend');
  assert.equal(gelijk({ 2020: 75, 2021: 75 }, {}), 'geen');
  assert.equal(gelijk({ 2020: 76, 2021: 76 }, {}), 'te_laag_geraamd');
  assert.equal(gelijk({ 2020: 300, 2021: 300 }, { 2020: 10000, 2021: 10000 }), 'geen');
  assert.equal(gelijk({ 2020: 301, 2021: 301 }, { 2020: -10000, 2021: 10000 }), 'te_laag_geraamd');
});

test('elke reeks van elke gemeente', () => {
  let n = 0;
  const map = new URL('../data/gemeenten/', import.meta.url);
  for (const slug of readdirSync(map)) {
    let fin;
    try { fin = JSON.parse(readFileSync(new URL(`${slug}/financien.json`, map), 'utf8')); } catch { continue; }
    const iv3 = fin.STRUCTUREEL?.iv3;
    for (const r of [...(iv3?.clusters ?? []), ...(iv3?.kostensoorten ?? [])]) { gelijk(r.verschil, r.rek); n++; }
  }
  assert.ok(n > 100, `maar ${n} reeksen`);
});
