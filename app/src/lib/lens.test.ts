// node --test app/src/lib/lens.test.ts
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { GRONDLIJN, maakLens } from './lens.ts';

const FIN = {
  PROGRAMMAS: [{ id: 'a', naam: 'Aa' }, { id: 'b', naam: 'Bee', short: 'B' }, { id: 'adm', naam: 'Dekking' }],
  BASE_FIN: {
    begroting: { 2025: { a: { l: 1, b: 0 } }, 2026: { a: { l: 25, b: 0 }, b: { l: 75, b: 0 }, adm: { l: 9, b: 109 } }, 2027: { a: { l: 5, b: 0 } } },
    jaarrekening: { 2025: {} },
    saldo: { 2025: 100, 2026: 50, 2027: -50 },
  },
} as unknown as Parameters<typeof maakLens>[0];

test('de ring toont de begroting van dit jaar, het grootste programma eerst', () => {
  const l = maakLens(FIN, 2026)!;
  assert.equal(l.jaar, '2026');
  assert.equal(l.totaal, 100);
  assert.deepEqual(l.bogen.map((b) => [b.naam, b.deel]), [['B', 75], ['Aa', 25]]);
});

test('na de laatste jaarrekening is het raming, en een tekort hangt onder de lijn', () => {
  const [a, b, c] = maakLens(FIN, 2026)!.staven;
  assert.deepEqual([a.raming, b.raming, c.raming], [false, true, true]);
  assert.equal(a.y + a.h, GRONDLIJN);
  assert.equal(b.h, a.h / 2);
  assert.equal(c.y, GRONDLIJN);
});

test('zonder saldo of begroting is er geen beeld', () => {
  assert.equal(maakLens({ PROGRAMMAS: [], BASE_FIN: { begroting: {} } }, 2026), null);
});
