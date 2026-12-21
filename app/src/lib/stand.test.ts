// node --test app/src/lib/stand.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { cyclus, type Stukken } from './cyclus.ts';
import { cyclusTegel, structureelTegel, afwijkingTegel, rijkTegel, standTegels } from './stand.ts';
import type { Structureel, Reeks, AuCluster } from './structureel.ts';

const stukken = (): Stukken => ({
  pc: [{ soort: 'jaarstukken', jaar: 2025 }, { soort: 'voorjaarsnota', jaar: 2026 }, { soort: 'kadernota', jaar: 2027 },
    { soort: 'begroting', jaar: 2027 }, { soort: 'najaarsnota', jaar: 2025 }, { soort: 'najaarsnota', jaar: 2026 }],
  rekeningen: ['2025'], begrotingen: ['2026', '2027'], rapportages: { 2026: ['voorjaar', 'najaar'] },
});

const reeks = (id: string, soort: Reeks['patroon']['soort'], g: number, dekking = false): Reeks => ({
  id, naam: id, prim: {}, rek: {}, verschil: {}, dekking,
  patroon: { soort, jaren_boven: 0, jaren_onder: 0, jaren: 4, gemiddeld: g, gemiddeld_laatste4: g },
});

const au = (id: string, ratio: number | null, mediaan: number | null): AuCluster => ({
  id, naam: id, codes: [],
  eigen: { 2025: ratio == null ? null : { netto: 0, au: 0, rijk: 0, netto_pi: 0, au_pi: 0, ratio } },
  groep: { 2025: { ratio: mediaan == null ? null : { p25: 0, mediaan, p75: 0, n: 5 }, netto_pi: null } },
  alle: {}, buren: [],
});

/** Vier jaar rekening en primitieve begroting uit Iv3, plus clusters en de vergelijking. */
const s = (rek: number[], prim: number[]): Structureel => ({
  schema: 'structureel/1',
  duiding: { wat: '', hoe: '', peildatum: '', bron: '', eenheid: '' },
  bron: { register: {}, iv3: null },
  rekening: {}, begrotingNW: {}, vintages: [], conclusies: [],
  iv3: {
    jaren: ['2022', '2023', '2024', '2025'],
    ketting: Object.fromEntries(['2022', '2023', '2024', '2025'].map((j, i) =>
      [j, { prim: prim[i], prim_voor_bestemming: 0, rek: rek[i], rek_voor_bestemming: 0, rek_reserves: 0 }])),
    clusters: [reeks('Jeugd', 'te_laag_geraamd', 400), reeks('Wmo', 'te_laag_geraamd', 900),
      reeks('Afval', 'wisselend', 10), reeks('Algemene uitkering', 'te_laag_geraamd', 5000, true)],
    kostensoorten: [],
  },
  vergelijk: {
    groep: { regel: 'omvang', jaar: '2025', inwoners: 1, omvang: [0.5, 2], gemeenten: [] }, aantal: 5,
    au: { jaren: [], laatste_rekening: '2025', clusters: [au('Jeugd', 1.6, 1.2), au('Wmo', 1.1, 1.0)], totaal: au('totaal', 1.2, 1.0) },
    raming: { jaren: [], drempel_pi: 0, clusters: [] }, specifiek: [],
  },
});

test('cyclus: op weg naar het volgende stuk, met het laatst ingelezen erbij', () => {
  const t = cyclusTegel(cyclus('2026-12-10', stukken()))!;
  assert.equal(t.waarde, 'Op weg naar jaarrekening 2026');
  assert.match(t.sub, /^Rond juni\/juli 2027; laatst ingelezen: najaarsnota 2026$/);
  assert.equal(t.signaal, null);
});

test('cyclus: een ontbrekend stuk is een signaal, met het woord erbij', () => {
  const st = stukken();
  st.pc = st.pc!.filter((p) => p.soort !== 'kadernota');
  st.pc.push({ soort: 'kadernota', jaar: 2026 });   // houdt de kadernota in het spel
  const t = cyclusTegel(cyclus('2026-12-10', st))!;
  assert.equal(t.signaal, 'één stuk niet ingelezen');
});

test('cyclus: zonder ingelezen stuk geen tegel', () => {
  assert.equal(cyclusTegel(cyclus('2026-12-10', { pc: null, rekeningen: [], begrotingen: [], rapportages: null })), null);
});

test('structureel: het gemiddelde van de rekening, naast de raming van dezelfde jaren', () => {
  const t = structureelTegel(s([1000, 2000, 3000, 2000], [-500, -500, -500, -500]))!;
  assert.equal(t.waarde, '+€ 2,0 mln per jaar');
  assert.match(t.sub, /jaarrekening 2022–2025; de begroting raamde gemiddeld −€ 500\.000/);
  // Begroting raamt een tekort, de rekening laat een overschot zien: het gesprek.
  assert.equal(t.signaal, 'ruimer dan begroot');
});

test('structureel: een gemiddeld tekort is een signaal, met het aantal jaren', () => {
  const t = structureelTegel(s([-1000, 200, -800, -400], [0, 0, 0, 0]))!;
  assert.equal(t.signaal, 'tekort in 3 van 4 jaar');
  assert.equal(structureelTegel(s([100, 100, 100, 100], [60, 60, 60, 60]))!.signaal, null);
  // Woudenberg 2022–2025: rekening gemiddeld +3,7 mln, begroting +0,4 mln.
  assert.equal(structureelTegel(s([3300, 4200, 3700, 3600], [400, 450, 450, 456]))!.signaal, 'ruimer dan begroot');
});

test('structureel: zonder sectie of zonder rekening geen tegel', () => {
  assert.equal(structureelTegel(null), null);
  const leeg = s([0, 0, 0, 0], [0, 0, 0, 0]);
  leeg.iv3 = null;
  assert.equal(structureelTegel(leeg), null);
});

test('afwijking: de clusters die elk jaar te laag geraamd zijn, grootste eerst, zonder dekkingsmiddelen', () => {
  const t = afwijkingTegel(s([0, 0, 0, 0], [0, 0, 0, 0]))!;
  assert.equal(t.waarde, '2 van 3 clusters');
  assert.match(t.sub, /het meest: Wmo, gemiddeld \+€ 900\.000 per jaar/);
  assert.equal(t.signaal, 'structureel te laag geraamd');
  assert.deepEqual(t.naar, { name: 'structureel', hash: '#per-taakveld' });
});

test('rijk: de verhouding met de vergelijkbare gemeenten en het cluster dat het verst boven de verdeling zit', () => {
  const t = rijkTegel(s([0, 0, 0, 0], [0, 0, 0, 0]))!;
  assert.equal(t.waarde, '1,20 × de verdeling');
  assert.equal(t.sub, 'uitgaven ÷ rijksverdeling 2025; vergelijkbare gemeenten 1,00; het meest erboven: Jeugd (1,60)');
  assert.equal(t.signaal, 'meer dan vergelijkbare gemeenten');
});

test('rijk: binnen de marge geen signaal; zonder vergelijking geen tegel', () => {
  const x = s([0, 0, 0, 0], [0, 0, 0, 0]);
  x.vergelijk!.au.totaal = au('totaal', 1.05, 1.0);
  assert.equal(rijkTegel(x)!.signaal, null);
  x.vergelijk = null;
  assert.equal(rijkTegel(x), null);
});

test('standTegels: vaste volgorde, en wat er niet is valt weg', () => {
  const c = cyclus('2026-12-10', stukken());
  assert.deepEqual(standTegels(c, s([1, 1, 1, 1], [1, 1, 1, 1])).map((t) => t.id), ['cyclus', 'structureel', 'afwijking', 'rijk']);
  assert.deepEqual(standTegels(c, null).map((t) => t.id), ['cyclus']);
  assert.deepEqual(standTegels(null, null), []);
});
