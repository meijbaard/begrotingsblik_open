// node --test app/src/lib/vergelijkgroep.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { kiesGroep, leesKeuze, schrijfKeuze, peiljaar, plek, AANTAL } from './vergelijkgroep.ts';
import type { Iv3GemeenteInfo, Iv3Index } from './iv3.ts';

const g = (n: number, naam: string, inw: number, klasse: number | null, extra: Partial<Iv3GemeenteInfo> = {}): Iv3GemeenteInfo => ({
  code: `GM${String(n).padStart(4, '0')}`, naam, provincie: 'Utrecht', jaren: [2025, 2026],
  inwoners: { '2025': inw, '2026': inw }, inwoners_geschat: ['2026'], bestand: '',
  ...(klasse == null ? {} : { stedelijkheid: { klasse, oad: 0 } }), ...extra,
} as Iv3GemeenteInfo);
const index = (gemeenten: Iv3GemeenteInfo[]) => ({ gemeenten, selectie: { jaren: [2025, 2026] } }) as unknown as Iv3Index;
const eigen = g(1, 'Eigen', 15000, 4);
const reeks = (vanaf: number, aantal: number, klasse: number, inw = 15000) =>
  Array.from({ length: aantal }, (_, i) => g(vanaf + i, `N${vanaf + i}`, inw + i, klasse));

test('standaard: de 15 dichtstbijzijnde met dezelfde stedelijkheid, zonder opgeheven gemeenten', () => {
  const k = kiesGroep(index([eigen, ...reeks(100, 20, 4), ...reeks(200, 20, 5),
    g(300, 'Weg', 15000, 4, { jaren: [2025] })]), eigen, { soort: 'vergelijkbaar' });
  assert.equal(k.leden.length, AANTAL);
  assert.equal(k.ruimer, 0);
  assert.deepEqual(k.leden.map((x) => x.naam).sort(), Array.from({ length: 15 }, (_, i) => `N${100 + i}`));
  assert.equal(k.jaar, 2025, 'een doorgetrokken inwonertal is geen peiljaar');
  assert.equal(peiljaar(eigen), 2025);
});

test('dichtbij is een verhouding, en hooguit een factor twee', () => {
  const k = kiesGroep(index([eigen, ...reeks(100, 5, 4), g(8, 'Dubbel', 30000, 4), g(9, 'Meer', 30100, 4),
    g(10, 'Helft', 7500, 4), g(11, 'Minder', 7400, 4)]), eigen, { soort: 'vergelijkbaar' });
  assert.deepEqual(k.leden.map((x) => x.naam).filter((n) => !n.startsWith('N')), ['Dubbel', 'Helft']);
});

test('te weinig van dezelfde klasse: eerst de klasse ernaast, dan alleen de grootte', () => {
  const naast = kiesGroep(index([eigen, ...reeks(100, 3, 4), ...reeks(200, 4, 5), ...reeks(300, 9, 1)]), eigen, { soort: 'vergelijkbaar' });
  assert.equal(naast.ruimer, 1);
  assert.equal(naast.leden.length, 7);
  const groot = g(1, 'Hoofdstad', 900000, 1);
  const ver = kiesGroep(index([groot, ...reeks(100, 9, 5, 100000)]), groot, { soort: 'vergelijkbaar' });
  assert.equal(ver.ruimer, 2);
  assert.deepEqual(ver.leden.map((x) => x.naam), ['N104', 'N105', 'N106', 'N107', 'N108'], 'de vijf grootste');
});

test('zonder stedelijkheidsklasse telt alleen de grootte, en dat staat erbij', () => {
  const kaal = g(1, 'Eigen', 15000, null);
  assert.equal(kiesGroep(index([kaal, ...reeks(100, 9, 4)]), kaal, { soort: 'vergelijkbaar' }).ruimer, 2);
});

test('regio, provincie, Nederland en zelf gekozen; onbekend valt terug op de standaard', () => {
  const alles = index([eigen, ...reeks(100, 6, 4), g(7, 'Assen', 70000, 2, { provincie: 'Drenthe' })]);
  const regios = [{ id: 'heuvel', naam: 'Heuvel', gemeenten: ['Eigen', 'assen', 'Atlantis'] }];
  const r = kiesGroep(alles, eigen, { soort: 'regio', id: 'heuvel' }, regios);
  assert.deepEqual([r.leden.map((x) => x.naam), r.onbekend, r.regio?.id], [['Assen'], ['Atlantis'], 'heuvel']);
  assert.equal(kiesGroep(alles, eigen, { soort: 'regio', id: 'elders' }, regios).soort, 'vergelijkbaar');
  assert.equal(kiesGroep(alles, eigen, { soort: 'provincie' }).leden.length, 6);
  assert.equal(kiesGroep(alles, eigen, { soort: 'nederland' }).leden.length, 7);
  assert.deepEqual(kiesGroep(alles, eigen, { soort: 'zelf', codes: ['GM0007', 'GM0001'] }).leden.map((x) => x.naam), ['Assen']);
  assert.equal(kiesGroep(alles, eigen, { soort: 'zelf', codes: ['GM0001'] }).soort, 'vergelijkbaar', 'jezelf is geen groep');
});

test('de keuze gaat heen en terug door het adres; onzin wordt de standaard', () => {
  for (const t of ['', 'provincie', 'nederland', 'regio-fv-amersfoort', 'GM0351,GM0307']) assert.equal(schrijfKeuze(leesKeuze(t)), t);
  assert.deepEqual(leesKeuze('<script>'), { soort: 'vergelijkbaar' });
  assert.deepEqual(leesKeuze('GM0001,GM0001,x,GM0002,GM0003,GM0004,GM0005,GM0006'),
    { soort: 'zelf', codes: ['GM0001', 'GM0002', 'GM0003', 'GM0004', 'GM0005'] });
});

test('plek in de groep telt wie lager zit; gelijk telt niet mee', () => {
  assert.deepEqual(plek(10, [5, 10, 12, 1]), { hoger: 2, van: 4 });
});
