// De tekst op de voorpagina en in README.md noemt bedragen van Lindehoeve, de verzonnen
// voorbeeldgemeente. Ze horen bij de beelden ernaast te passen.
//
//   node --test scripts/voorpagina.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { VOORBEELD, vanHonderd } from '../app/src/lib/verhaal.ts';

const { fin, wonen, buren } = VOORBEELD;

test('zo\'n 43 miljoen, 52 euro naar Samenleving en 14 naar Leefomgeving', () => {
  const d = vanHonderd(fin, '2026');
  assert.deepEqual([d[0].naam, Math.round(d[0].euro)], ['Samenleving', 52]);
  assert.equal(Math.round(d.find((x) => x.naam === 'Leefomgeving').euro), 14);
  const som = Object.entries(fin.BASE_FIN.begroting['2026']).reduce((s, [id, v]) => s + (id === 'adm' ? 0 : v.l), 0);
  assert.equal(Math.round(som / 1000), 43);
});

test('vier jaar meer dan 3 miljoen over, daarna bijna niets en in 2028 en 2029 een tekort', () => {
  const s = fin.BASE_FIN.saldo;
  assert.equal(Object.keys(fin.BASE_FIN.jaarrekening).sort().at(-1), '2025');
  assert.ok(['2022', '2023', '2024', '2025'].every((j) => s[j] > 3000) && s['2021'] < 3000);
  assert.ok(['2026', '2027'].every((j) => s[j] >= 0 && s[j] < 500));
  assert.ok(['2028', '2029'].every((j) => s[j] < 0 && s[j] > -500));
});

test('wonen en bouwen: negen jaar meer uitgegeven en meer ontvangen dan begroot', () => {
  assert.deepEqual([wonen.length, wonen[0].jaar], [9, '2017']);
  assert.ok(wonen.every((x) => x.werkelijk > x.begroot && x.batenWerkelijk > x.batenBegroot));
});

test('de buren: Lindehoeve 764 euro, Heuvelburg 1.503 en het hoogst', () => {
  assert.equal(buren.find((x) => x.naam === 'Lindehoeve').bedrag, 764);
  assert.deepEqual(buren.at(-1), { naam: 'Heuvelburg', bedrag: 1503 });
});

test('de voorbeeldgemeenten bestaan niet, en dat staat er ook', () => {
  const echt = new Set(JSON.parse(readFileSync(new URL('../data/landelijk/gemeenten.json', import.meta.url), 'utf8')).gemeenten.map((g) => g.naam));
  assert.deepEqual(buren.filter((b) => echt.has(b.naam)), []);
  for (const p of ['../app/src/pages/Voorpagina.vue', '../README.md']) {
    assert.match(readFileSync(new URL(p, import.meta.url), 'utf8'), /Lindehoeve bestaat niet/, p);
  }
});
