// node --test app/src/lib/personeel.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { personeelBeeld, personeelZin, plek, type PersoneelVergelijk } from './personeel.ts';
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
    + 'dat is meer dan bij vergelijkbare gemeenten (16,2%); '
    + 'de begroting raamt inhuur elk jaar te laag, gemiddeld +€ 2,0 mln per jaar.');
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
