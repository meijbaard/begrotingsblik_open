// De tekst op de voorpagina noemt bedragen van Woudenberg. Verandert de data, dan
// faalt deze toets en hoort de tekst in VoorpaginaVerhaal.vue mee te veranderen.
//
//   node --test scripts/voorpagina.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { BUREN, VOORBEELD, begrootEnWerkelijk, sociaalPerInwoner, vanHonderd } from '../app/src/lib/verhaal.ts';

const lees = (p) => JSON.parse(readFileSync(new URL(`../data/${p}`, import.meta.url), 'utf8'));
const fin = lees(`gemeenten/${VOORBEELD.slug}/financien.json`);

test('bijna 45 miljoen, 52 euro naar Samenleving en 14 naar Leefomgeving', () => {
  const d = vanHonderd(fin, '2026');
  assert.deepEqual([d[0].naam, Math.round(d[0].euro)], ['Samenleving', 52]);
  assert.equal(Math.round(d.find((x) => x.naam === 'Leefomgeving').euro), 14);
  const som = Object.entries(fin.BASE_FIN.begroting['2026']).reduce((s, [id, v]) => s + (id === 'adm' ? 0 : v.l), 0);
  assert.ok(som > 44500 && som < 45000, String(som));
});

test('vier jaar meer dan 3 miljoen over, daarna bijna niets en in 2028 en 2029 een tekort', () => {
  const s = fin.BASE_FIN.saldo;
  assert.equal(Object.keys(fin.BASE_FIN.jaarrekening).sort().at(-1), '2025');
  assert.ok(['2022', '2023', '2024', '2025'].every((j) => s[j] > 3000) && s['2021'] < 3000);
  assert.ok(['2026', '2027'].every((j) => s[j] >= 0 && s[j] < 500));
  assert.ok(['2028', '2029'].every((j) => s[j] < 0 && s[j] > -500));
});

test('wonen en bouwen: negen jaar meer uitgegeven en meer ontvangen dan begroot', () => {
  const r = begrootEnWerkelijk(lees(`iv3/gemeente/${VOORBEELD.code}.json`), '8.3');
  assert.deepEqual([r.length, r[0].jaar], [9, '2017']);
  assert.ok(r.every((x) => x.werkelijk > x.begroot && x.batenWerkelijk > x.batenBegroot));
});

test('de buren: Woudenberg 823 euro, Zeist 1.253 en het hoogst', () => {
  const b = sociaalPerInwoner(lees('landelijk/netto.json'), lees('landelijk/index.json'), BUREN, '2025');
  assert.equal(b.length, BUREN.length);
  assert.equal(b.find((x) => x.naam === 'Woudenberg').bedrag, 823);
  assert.deepEqual(b.at(-1), { naam: 'Zeist', bedrag: 1253 });
});
