// node --test app/src/lib/personeel.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { personeelBeeld, personeelZin, inhuurZin, splitsInhuur, ruimBovenBudget, rijUitleg, plek, type PersoneelVergelijk } from './personeel.ts';
import type { Structureel, Reeks } from './structureel.ts';

const k = (p25: number, mediaan: number, p75: number, n = 6) => ({ p25, mediaan, p75, n });
const reeks = (id: string, soort: Reeks['patroon']['soort'], g: number): Reeks => ({
  id, naam: id, prim: {}, rek: {}, verschil: {},
  patroon: { soort, jaren_boven: 0, jaren_onder: 0, jaren: 7, gemiddeld: g, gemiddeld_laatste4: g },
});

// Woudenberg 2025 zoals genereer_structureel.mjs het op 10-12-2026 rekent.
const pv = (elders = false): PersoneelVergelijk => ({
  jaren: ['2024', '2025'], laatste: '2025', elders_pi: 400,
  eigen: { 2025: { personeel: 9228, inhuur: 2971, totaal: 12199, totaal_pi: 826, inhuur_pct: 24.4, elders } },
  groep: { 2025: { totaal_pi: k(852, 947, 1078), inhuur_pct: k(15.6, 16.2, 23.5) } },
  alle: { 2025: { totaal_pi: k(738, 861, 1007, 38), inhuur_pct: k(14, 17.2, 21.9, 38), rang_inhuur: 8 } },
  buren: [],
});
const s = (p: PersoneelVergelijk | null): Structureel => ({
  iv3: { jaren: [], ketting: {}, clusters: [], kostensoorten: [
    reeks('personeel', 'geen', -797), reeks('inhuur', 'te_laag_geraamd', 2039), reeks('personeel_inhuur', 'te_laag_geraamd', 1242),
  ] },
  vergelijk: p ? { personeel: p } : null,
} as unknown as Structureel);

test('het beeld voor Woudenberg 2025', () => {
  const b = personeelBeeld(s(pv()))!;
  assert.equal(b.jaar, '2025');
  assert.equal(b.plekInhuur, 'boven');
  assert.equal(b.plekTotaal, 'onder');
  assert.equal(b.rang, 8);
  assert.equal(b.aantal, 39);
  assert.equal(b.reeksen.inhuur?.patroon.soort, 'te_laag_geraamd');
  assert.equal(personeelZin(b),
    'In 2025 kostten personeel en inhuur samen € 12,2 mln, waarvan 24,4% inhuur; '
    + 'dat is meer dan bij vergelijkbare gemeenten (16,2%).');
  assert.equal(b.splitsing, null, 'zonder bedragen per jaar geen splitsing');
  assert.equal(inhuurZin(b), '');
});

test('apparaat elders: geen vergelijking', () => {
  const b = personeelBeeld(s(pv(true)))!;
  assert.equal(b.plekInhuur, null);
  assert.match(personeelZin(b), /werkorganisatie/);
  assert.doesNotMatch(personeelZin(b), /vergelijkbare gemeenten \(/);
});

test('zonder sectie of personeelsdeel: null', () => {
  assert.equal(personeelBeeld(null), null);
  assert.equal(personeelBeeld(s(null)), null);
});

test('plek: kwartielen, en niets bij te weinig gemeenten', () => {
  assert.equal(plek(30, k(10, 15, 20)), 'boven');
  assert.equal(plek(5, k(10, 15, 20)), 'onder');
  assert.equal(plek(15, k(10, 15, 20)), 'midden');
  assert.equal(plek(30, k(10, 15, 20, 3)), null);
  assert.equal(plek(null, k(10, 15, 20)), null);
});

// [personeel begroot, rekening, inhuur begroot, rekening] per jaar.
type Vier = [number, number, number, number];
const uit = (per: Record<string, Vier>) => {
  const deel = (id: string, a: number, c: number): Reeks => ({ ...reeks(id, 'geen', 0),
    prim: Object.fromEntries(Object.entries(per).map(([j, v]) => [j, v[a]])),
    rek: Object.fromEntries(Object.entries(per).map(([j, v]) => [j, v[c]])) });
  return { personeel: deel('personeel', 0, 1), inhuur: deel('inhuur', 2, 3) };
};
const splits = (per: Record<string, Vier>) => { const r = uit(per); return splitsInhuur(r.personeel, r.inhuur); };
const zin = (v: Vier) => inhuurZin({ splitsing: splits({ 2025: v }) } as Parameters<typeof inhuurZin>[0]);

test('volledig gedekt: Woudenberg 2025', () => {
  const v: Vier = [11428, 9228, 1610, 2971];
  assert.deepEqual(splits({ 2025: v })!.laatste, { jaar: '2025', over: 2200, verschil: 1361, opRuimte: 1361, bovenBudget: 0 });
  assert.equal(zin(v), 'De inhuur kwam in 2025 € 1,4 mln boven de begroting uit, maar dat past helemaal binnen wat er op personeelskosten overbleef.');
});

test('deels gedekt: Baarn 2025', () => {
  const v: Vier = [17690, 15726, 1072, 3542];
  assert.deepEqual(splits({ 2025: v })!.laatste, { jaar: '2025', over: 1964, verschil: 2470, opRuimte: 1964, bovenBudget: 506 });
  assert.equal(zin(v), 'De inhuur kwam in 2025 € 2,5 mln boven de begroting uit; € 2,0 mln daarvan past binnen wat er op personeelskosten overbleef, € 506.000 is echt meer dan begroot.');
});

test('geen ruimte: alles is boven budget', () => {
  const v: Vier = [1000, 1200, 100, 400];
  assert.deepEqual(splits({ 2025: v })!.laatste, { jaar: '2025', over: -200, verschil: 300, opRuimte: 0, bovenBudget: 300 });
  assert.equal(zin(v), 'De inhuur kwam in 2025 € 300.000 boven de begroting uit; op de personeelskosten was geen ruimte om dat op te vangen.');
});

test('minder inhuur dan begroot: negatief, en geen zin', () => {
  const v: Vier = [1000, 500, 400, 100];
  assert.deepEqual(splits({ 2025: v })!.laatste, { jaar: '2025', over: 500, verschil: -300, opRuimte: 0, bovenBudget: -300 });
  assert.equal(zin(v), '');
  assert.equal(zin([1000, 500, 400, 400]), '');
});

test('geen bruikbare jaren: null, en een jaar met alleen een begroting telt niet mee', () => {
  assert.equal(splitsInhuur(null, null), null);
  assert.equal(splits({}), null);
  const r = uit({ 2025: [1000, 900, 100, 200], 2026: [1000, 0, 100, 0] });
  delete r.personeel.rek['2026']; delete r.inhuur.rek['2026'];
  assert.deepEqual(splitsInhuur(r.personeel, r.inhuur)!.jaren.map((x) => x.jaar), ['2025']);
  delete r.personeel.prim['2025'];
  assert.equal(splitsInhuur(r.personeel, r.inhuur), null);
});

test('ruimte in het ene jaar dekt geen overschrijding in een ander jaar', () => {
  const x = splits({ 2024: [2000, 1000, 100, 100], 2025: [1000, 1000, 100, 600] })!;
  assert.equal(x.laatste.bovenBudget, 500);
  assert.deepEqual(x.gemiddeld, { verschil: 250, opRuimte: 0, bovenBudget: 250 });
  assert.equal(x.aantal4, 2);
});

test('kleur: meer dan 10% van de begrote inhuur én meer dan € 75.000', () => {
  const r = (bovenBudget: number) => ({ jaar: '2025', over: 0, verschil: bovenBudget, opRuimte: 0, bovenBudget });
  assert.equal(ruimBovenBudget(r(506), 1072), true);
  assert.equal(ruimBovenBudget(r(75), 100), false);
  assert.equal(ruimBovenBudget(r(200), 2000), false);
  assert.equal(ruimBovenBudget(r(-500), 1000), false);
  assert.equal(ruimBovenBudget(undefined, 1000), false);
});

const echt = (slug: string) => personeelBeeld(JSON.parse(readFileSync(
  new URL(`../../../data/gemeenten/${slug}/financien.json`, import.meta.url), 'utf8')).STRUCTUREEL)!;

test('de cijfers van Baarn en Woudenberg', () => {
  const baarn = echt('baarn').splitsing!;
  assert.deepEqual(baarn.laatste, { jaar: '2025', over: 1964, verschil: 2470, opRuimte: 1964, bovenBudget: 506 });
  assert.deepEqual(baarn.gemiddeld, { verschil: 2590, opRuimte: 1302, bovenBudget: 1288 });
  const w = echt('woudenberg').splitsing!;
  assert.deepEqual(w.jaren.find((x) => x.jaar === '2023'), { jaar: '2023', over: 679, verschil: 2643, opRuimte: 679, bovenBudget: 1964 });
  assert.deepEqual(w.laatste, { jaar: '2025', over: 2200, verschil: 1361, opRuimte: 1361, bovenBudget: 0 });
  assert.deepEqual(w.gemiddeld, { verschil: 2039, opRuimte: 588, bovenBudget: 1452 });
});

test('de uitleg bij een rij gebruikt de getallen uit de tabel', () => {
  const lees = (v: Vier) => rijUitleg(splits({ 2025: v })!.laatste);
  assert.equal(lees([11428, 9228, 1610, 2971]), 'Op personeel bleef 2.200 over. Aan inhuur is 1.361 meer uitgegeven dan begroot. Dat past helemaal in wat er op personeel overbleef, dus boven budget is 0.');
  assert.equal(lees([17690, 15726, 1072, 3542]), 'Op personeel bleef 1.964 over. Aan inhuur is 2.470 meer uitgegeven dan begroot. Daarvan past 1.964 in wat er op personeel overbleef; de andere 506 is boven budget.');
  assert.equal(lees([1000, 1200, 100, 400]), 'Personeel kostte 200 meer dan begroot, dus daar was geen ruimte. Aan inhuur is 300 meer uitgegeven dan begroot. Dat is dus helemaal boven budget.');
  assert.equal(lees([1000, 500, 400, 100]), 'Op personeel bleef 500 over. Aan inhuur is 300 minder uitgegeven dan begroot, dus er was geen ruimte nodig.');
});
