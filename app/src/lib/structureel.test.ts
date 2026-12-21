// node --test app/src/lib/structureel.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { ketting, eersteJaar, kern, structureelResultaat, gecorrigeerd, sorteerReeksen, vintageJaren,
  positie, ramingGewoon, sorteerAu,
  type Structureel, type Reeks } from './structureel.ts';

const basis = (): Structureel => ({
  schema: 'structureel/1',
  duiding: { wat: '', hoe: '', peildatum: '', bron: '', eenheid: '' },
  bron: { register: {}, iv3: null },
  rekening: {},
  begrotingNW: { 2024: { saldo: 2516 } },
  vintages: [
    { id: 'kn24', document: 'Kadernota 2024-2027', soort: 'kadernota', periode: '2024-2027', saldo: { 2024: 408, 2025: 222 } },
    { id: 'b24', document: 'Begroting 2024-2027', soort: 'begroting', periode: '2024-2027', saldo: { 2024: 1276, 2025: 172 } },
    { id: 'b27', document: 'Begroting 2027-2030', soort: 'begroting', periode: '2027-2030', saldo: { 2027: 111 } },
  ],
  conclusies: [],
  iv3: { jaren: ['2024'], clusters: [], kostensoorten: [], ketting: {
    2024: { prim: 1276, prim_voor_bestemming: 1379, rek: 3651, rek_voor_bestemming: 3477, rek_reserves: 172 } } },
});

test('eersteJaar leest het begin van de periode', () => {
  assert.equal(eersteJaar({ periode: '2027-2030' }), '2027');
  assert.equal(eersteJaar({ periode: 'onbekend' }), null);
});

test('ketting zet kaderbrief, primitief, na wijziging en rekening per jaar naast elkaar', () => {
  const k = ketting(basis());
  assert.deepEqual(k.find((r) => r.jaar === '2024'),
    { jaar: '2024', kader: 408, kaderDoc: 'Kadernota 2024-2027', prim: 1276, nw: 2516, rek: 3651 });
  // Geen Iv3 voor 2027: dan het eerste jaar van de begroting zelf, en geen rekening.
  assert.deepEqual(k.find((r) => r.jaar === '2027'),
    { jaar: '2027', kader: null, kaderDoc: null, prim: 111, nw: null, rek: null });
});

test('kern telt alleen jaren met een rekening', () => {
  const k = kern(ketting(basis()), '2019');
  assert.deepEqual(k.jaren, ['2024']);
  assert.equal(k.rekeningGemiddeld, 3651);
  assert.equal(k.rekeningTekorten, 0);
  assert.equal(k.kaderTekorten, 0);
  assert.equal(k.kaderAantal, 1);
});

test('structureelResultaat: normale bedrijfsvoering eerst, anders berekend, anders null', () => {
  assert.equal(structureelResultaat({ resultaat: 1, normale_bedrijfsvoering: 924 }), 924);
  // Woudenberg 2024: 3.478 − 283 − 2.272 = 923 (de jaarstukken zeggen 924, afronding).
  assert.equal(structureelResultaat({ resultaat: 1, resultaat_voor_bestemming: 3478, grondbedrijf: 283, incidenteel: 2272 }), 923);
  assert.equal(structureelResultaat({ resultaat: 1, resultaat_voor_bestemming: 3000 }), null);
});

test('gecorrigeerd telt de correcties op bij de normale bedrijfsvoering', () => {
  assert.equal(gecorrigeerd({ resultaat: 1, normale_bedrijfsvoering: 1000, correcties: [{ naam: 'a', bedrag: -300 }, { naam: 'b', bedrag: 50 }] }), 750);
  assert.equal(gecorrigeerd({ resultaat: 1, normale_bedrijfsvoering: 1000 }), null);
});

test('sorteerReeksen zet structurele patronen bovenaan, grootste eerst', () => {
  const r = (id: string, soort: Reeks['patroon']['soort'], g: number): Reeks => ({ id, naam: id, prim: {}, rek: {}, verschil: {},
    patroon: { soort, jaren_boven: 0, jaren_onder: 0, jaren: 0, gemiddeld: 0, gemiddeld_laatste4: g } });
  const s = sorteerReeksen([r('a', 'geen', 900), r('b', 'te_laag_geraamd', 100), r('c', 'te_hoog_geraamd', -800), r('d', 'wisselend', 50)]);
  assert.deepEqual(s.map((x) => x.id), ['c', 'b', 'd', 'a']);
});

test('vintageJaren verenigt de jaren van alle documenten', () => {
  assert.deepEqual(vintageJaren(basis().vintages), ['2024', '2025', '2027']);
});

test('positie: boven of onder de vergelijkbare gemeenten met een marge van 0,15', () => {
  assert.equal(positie(1.4, 1.0), 'hoger');
  assert.equal(positie(1.1, 1.0), 'gelijk');
  assert.equal(positie(0.8, 1.0), 'lager');
  assert.equal(positie(null, 1.0), null);
});

test('ramingGewoon: een patroon dat de meeste gemeenten delen is gewoon', () => {
  const r = (soort: 'te_laag_geraamd' | 'wisselend', te_laag: number) => ({
    id: 'jeugd', naam: 'Jeugd', dekking: false, eigen: { pi: 40, soort },
    groep: { pi: null, te_laag: 0, te_hoog: 0, n: 8 },
    alle: { pi: null, te_laag, te_hoog: 0, n: 43, rang: 22 },
  });
  assert.equal(ramingGewoon(r('te_laag_geraamd', 35)), 'gewoon');
  assert.equal(ramingGewoon(r('te_laag_geraamd', 5)), 'eigen');
  assert.equal(ramingGewoon(r('wisselend', 35)), null);
});

test('sorteerAu: grootste verschil met de vergelijkbare gemeenten eerst', () => {
  const c = (id: string, ratio: number, mediaan: number) => ({
    id, naam: id, codes: [], eigen: { 2025: { netto: 0, au: 0, rijk: 0, netto_pi: 0, au_pi: 0, ratio } },
    groep: { 2025: { ratio: { p25: 0, mediaan, p75: 0, n: 8 }, netto_pi: null } }, alle: {}, buren: [],
  });
  assert.deepEqual(sorteerAu([c('a', 1, 1), c('b', 1.4, 1), c('c', 0.5, 1)], '2025').map((x) => x.id), ['b', 'a', 'c']);
});
