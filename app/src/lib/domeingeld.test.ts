// node --test app/src/lib/domeingeld.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { domeinGeld, GELD_PER_DOMEIN } from './domeingeld.ts';
import { DOMEINEN } from './paginas.ts';
import type { Structureel, Reeks, AuCluster } from './structureel.ts';

const reeks = (id: string, soort: Reeks['patroon']['soort'], g: number, rek: Record<string, number> = { 2025: 866 }): Reeks => ({
  id, naam: `cluster ${id}`, prim: {}, rek, verschil: {},
  patroon: { soort, jaren_boven: 0, jaren_onder: 0, jaren: 7, gemiddeld: g, gemiddeld_laatste4: g },
});
const au = (id: string, netto: number, pi: number, ratio: number, mPi: number, mRatio: number): AuCluster => ({
  id, naam: `Individuele voorzieningen ${id}`, codes: [],
  eigen: { 2025: { netto, au: 0, rijk: 0, netto_pi: pi, au_pi: 0, ratio } },
  groep: { 2025: { ratio: { p25: 0, mediaan: mRatio, p75: 0, n: 8 }, netto_pi: { p25: 0, mediaan: mPi, p75: 0, n: 8 } } },
  alle: {}, buren: [],
});

// Woudenberg 2025 zoals de pijplijn het op 10-12-2026 rekent.
const s = (): Structureel => ({
  schema: 'structureel/1',
  duiding: { wat: '', hoe: '', peildatum: '', bron: '', eenheid: '' },
  bron: { register: {}, iv3: null },
  rekening: {}, begrotingNW: {}, vintages: [], conclusies: [],
  iv3: { jaren: [], ketting: {}, kostensoorten: [], clusters: [
    reeks('jeugd', 'te_laag_geraamd', 612), reeks('wmo', 'wisselend', 88), reeks('gezondheid', 'geen', 92),
  ] },
  vergelijk: {
    groep: { regel: 'omvang', jaar: '2025', inwoners: 1, omvang: [0.6, 1.4], gemeenten: [] }, aantal: 43,
    au: { jaren: [], laatste_rekening: '2025', totaal: au('totaal', 0, 0, 1, 0, 1),
      clusters: [au('jeugd', 7051, 478, 1.4, 302, 0.96), au('wmo', 2486, 168, 0.88, 197, 0.83)] },
    raming: { jaren: [], drempel_pi: 0, clusters: [] }, specifiek: [],
  },
});

test('Jeugd: netto, per inwoner, naast de rijksverdeling en het ramingspatroon', () => {
  const g = domeinGeld('Jeugd', s())!;
  assert.deepEqual(g.delen, [
    'netto € 7,1 mln in 2025, € 478 per inwoner (vergelijkbare gemeenten € 302)',
    '1,40 × wat het Rijk ervoor verdeelt (vergelijkbaar 0,96)',
    'de begroting raamt dit jaar na jaar te laag, gemiddeld +€ 612.000 per jaar',
  ]);
  assert.deepEqual(g.signalen, ['meer dan vergelijkbare gemeenten', 'structureel te laag geraamd']);
  assert.equal(g.cluster, 'Individuele voorzieningen jeugd');
});

test('Wmo: binnen de marge en wisselend geeft geen signaal', () => {
  const g = domeinGeld('Wmo', s())!;
  assert.deepEqual(g.signalen, []);
  assert.equal(g.delen.at(-1), 'de rekening wijkt wisselend af van de begroting');
});

test('Gezondheid: zonder cluster in de verdeling alleen de netto lasten en het patroon', () => {
  const g = domeinGeld('Gezondheid', s())!;
  assert.deepEqual(g.delen, ['netto € 866.000 in 2025', 'de rekening volgt de begroting']);
});

test('geen regel zonder koppeling of zonder sectie', () => {
  assert.equal(domeinGeld('Afval', s()), null);
  assert.equal(domeinGeld('Jeugd', null), null);
  assert.equal(domeinGeld(null, s()), null);
});

test('elke koppeling hoort bij een bestaand domein', () => {
  const namen = new Set(DOMEINEN.map((d) => d.naam));
  for (const d of Object.keys(GELD_PER_DOMEIN)) assert.ok(namen.has(d), `${d} staat niet in DOMEINEN`);
});
