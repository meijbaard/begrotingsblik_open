// node --test app/src/lib/iv3.test.ts
//
// De rekenregels van de Iv3-laag, met de echte cijfers van Woudenberg
// (begroting 2024) als geval. De bedragen staan hier letterlijk en worden
// niet uit data/iv3/ gelezen: deze toets moet draaien zonder netwerk en
// zonder bestandssysteem, en een toets die zijn verwachting uit de data haalt
// toetst niets.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  naarKlassiek, hoofdgroepTotalen, totaal, perInwoner, realisatiegraad,
  levering, jarenMet, sorteerCodes, codeSleutel, structureelBoven, structureelZin, type Iv3Gemeente,
  type StructureelBoven,
} from './iv3.ts';

const tv = {
  taakvelden: {
    '0.7': { naam: 'Algemene uitkeringen', hoofdgroep: '0' },
    '6.71': { naam: 'Maatwerkdienstverlening 18+', hoofdgroep: '6' },
    '6.71a': { naam: 'Huishoudelijke hulp (WMO)', hoofdgroep: '6', ouder: '6.71', indeling: 2023 },
    '6.71b': { naam: 'Begeleiding (WMO)', hoofdgroep: '6', ouder: '6.71', indeling: 2023 },
    '6.71c': { naam: 'Dagbesteding (WMO)', hoofdgroep: '6', ouder: '6.71', indeling: 2023 },
    '6.71d': { naam: 'Overige maatwerkarrangementen (WMO)', hoofdgroep: '6', ouder: '6.71', indeling: 2023 },
    '6.72': { naam: 'Maatwerkdienstverlening 18-', hoofdgroep: '6' },
    '6.72b': { naam: 'Jeugdhulp behandeling', hoofdgroep: '6', ouder: '6.72', indeling: 2023 },
    '6.73a': { naam: 'Pleegzorg', hoofdgroep: '6', ouder: '6.72', indeling: 2023 },
    '6.74b': { naam: 'Jeugdhulp crisis/LTA/GGZ-verblijf', hoofdgroep: '6', ouder: '6.72', indeling: 2023 },
    '6.92': { naam: 'Coördinatie en beleid Jeugd', hoofdgroep: '6', ouder: '6.72', indeling: 2025 },
  },
};

// Woudenberg, begroting 2024, × €1.000 — dezelfde getallen als in de
// Findo-export en in de zelftest van de pijplijn.
const woudenberg = {
  '0.7': { l: 0, b: 23234 },
  '6.71': { l: 0, b: 0 },
  '6.71a': { l: 862, b: 76 },
  '6.71b': { l: 270, b: 0 },
  '6.71c': { l: 149, b: 0 },
  '6.71d': { l: 344, b: 1 },
  '6.72': { l: 0, b: 0 },
  '6.72b': { l: 1692, b: 0 },
  '6.73a': { l: 276, b: 0 },
  '6.74b': { l: 554, b: 0 },
};

test('naarKlassiek telt ouder en kinderen op tot het klassieke taakveld', () => {
  const k = naarKlassiek(woudenberg, tv);
  assert.deepEqual(k['6.71'], { l: 1625, b: 77 });
  assert.deepEqual(k['6.72'], { l: 2522, b: 0 });
  assert.deepEqual(k['0.7'], { l: 0, b: 23234 });
  assert.equal('6.71a' in k, false, 'sub-taakvelden blijven niet als eigen sleutel over');
});

test('een oudercode met een eigen bedrag telt mee bij haar kinderen', () => {
  const k = naarKlassiek({ '6.71': { l: 100, b: 0 }, '6.71a': { l: 50, b: 0 } }, tv);
  assert.deepEqual(k['6.71'], { l: 150, b: 0 });
});

test('de indeling van 2025 komt via dezelfde ouder-koppeling bij het klassieke taakveld', () => {
  const k = naarKlassiek({ '6.92': { l: 300, b: 0 }, '6.72': { l: 0, b: 0 } }, tv);
  assert.deepEqual(k['6.72'], { l: 300, b: 0 });
});

test('hoofdgroepTotalen groepeert op de eerste positie van de code', () => {
  const h = hoofdgroepTotalen(woudenberg, tv);
  assert.deepEqual(h['0'], { l: 0, b: 23234 });
  assert.deepEqual(h['6'], { l: 4147, b: 77 });
  assert.deepEqual(totaal(woudenberg), { l: 4147, b: 23311 });
});

test('perInwoner rekent × €1.000 om en geeft null in plaats van Infinity', () => {
  assert.equal(perInwoner(23234, 14637), 1587);
  assert.equal(perInwoner(23234, 0), null);
  assert.equal(perInwoner(23234, undefined), null);
  assert.equal(perInwoner(null, 14637), null);
});

test('realisatiegraad is rekening als percentage van begroting, null bij nul', () => {
  assert.equal(realisatiegraad(23234, 24411), 105.1);
  assert.equal(realisatiegraad(0, 500), null);
  assert.equal(realisatiegraad(100, null), null);
});

test('levering en jarenMet lezen het gemeentebestand zonder te gokken', () => {
  const g = {
    jaren: {
      '2023': { begroting: { plaatsing: 2, taakvelden: {} }, jaarrekening: { plaatsing: 2, taakvelden: {} } },
      '2024': { begroting: { plaatsing: 2, taakvelden: {} } },
      '2025': { jaarrekening: { plaatsing: 1, taakvelden: {} } },
    },
  } as unknown as Iv3Gemeente;
  assert.deepEqual(jarenMet(g, 'begroting'), [2023, 2024]);
  assert.deepEqual(jarenMet(g, 'jaarrekening'), [2023, 2025]);
  assert.equal(levering(g, 2024, 'jaarrekening'), null);
  assert.equal(levering(g, 2025, 'jaarrekening')?.plaatsing, 1);
});

test('codes sorteren: zonder indeling natuurlijk, mét indeling in CBS-volgorde met kind achter ouder', () => {
  assert.deepEqual(codeSleutel('6.71a'), [6, 71, 'a']);
  assert.deepEqual(sorteerCodes(['6.72', '0.10', '6.71a', '0.9', '6.71', '6.71d']),
    ['0.9', '0.10', '6.71', '6.71a', '6.71d', '6.72']);
  const indeling = { klassiek: ['0.5', '0.61', '0.7', '0.9', '0.10', '6.71', '6.72'], taakvelden: tv.taakvelden };
  assert.deepEqual(sorteerCodes(['0.10', '6.92', '0.7', '6.71a', '0.61', '6.72', '0.9', '6.71'], indeling),
    ['0.61', '0.7', '0.9', '0.10', '6.71', '6.71a', '6.72', '6.92']);
});

// ── Structureel boven de raming ────────────────────────────────────────────
// Vier jaren, verzonnen bedragen: 6.72 (via zijn kind 6.72b) zit er elk jaar
// boven, 6.71a drie van de vier jaar maar per saldo eronder, 0.11 is een
// sluitpost en 0.7 blijft onder de drempel.
const jaarMet = (beg: Record<string, number>, rek: Record<string, number>) => ({
  begroting: { plaatsing: 2, taakvelden: Object.fromEntries(Object.entries(beg).map(([c, l]) => [c, { l, b: 0 }])) },
  jaarrekening: { plaatsing: 2, taakvelden: Object.fromEntries(Object.entries(rek).map(([c, l]) => [c, { l, b: 0 }])) },
});
const structureelGeval = {
  jaren: {
    '2021': jaarMet({ '6.72b': 1000, '6.71a': 500, '0.11': 0, '0.7': 40 }, { '6.72b': 1200, '6.71a': 510, '0.11': 900, '0.7': 90 }),
    '2022': jaarMet({ '6.72b': 1000, '6.71a': 500, '0.11': 0, '0.7': 40 }, { '6.72b': 1300, '6.71a': 510, '0.11': 900, '0.7': 90 }),
    '2023': jaarMet({ '6.72b': 1000, '6.71a': 500, '0.11': 0, '0.7': 40 }, { '6.72b': 1100, '6.71a': 510, '0.11': 900, '0.7': 90 }),
    '2024': jaarMet({ '6.72b': 1000, '6.71a': 500, '0.11': 0, '0.7': 40 }, { '6.72b': 1400, '6.71a': 300, '0.11': 900, '0.7': 90 }),
  },
} as unknown as Iv3Gemeente;

test('structureelBoven: drie kwart van de jaren erboven én per saldo erboven, zonder sluitposten en kleine posten', () => {
  const uit = structureelBoven(structureelGeval, tv, [2021, 2022, 2023, 2024], { drempel: 50, uitsluiten: ['0.10', '0.11'] });
  assert.deepEqual(uit.map((r) => r.code), ['6.72']);
  assert.deepEqual(uit[0], { code: '6.72', naam: 'Maatwerkdienstverlening 18-', jaren: 4, boven: 4, som: 1000, gemiddeld: 250 });
});

test('structureelBoven: onder drie vergeleken jaren is er geen patroon', () => {
  assert.deepEqual(structureelBoven(structureelGeval, tv, [2021, 2022], { drempel: 50 }), []);
});

test('structureelZin: telt alle taakvelden, noemt de grootste twee, en zwijgt bij nul', () => {
  const r = (naam: string, gemiddeld: number): StructureelBoven =>
    ({ code: '', naam, jaren: 9, boven: 9, som: gemiddeld * 9, gemiddeld });
  assert.equal(structureelZin([]), '');
  assert.equal(structureelZin([r('Wonen en bouwen', 463)]),
    'Eén taakveld zit structureel boven de raming: Wonen en bouwen (gemiddeld € 463.000 per jaar).');
  assert.equal(structureelZin([r('Wonen en bouwen', 463), r('Bestuur', 237)]),
    'Twee taakvelden zitten structureel boven de raming: Wonen en bouwen (gemiddeld € 463.000 per jaar) en Bestuur (gemiddeld € 237.000 per jaar).');
  // Woudenberg, Iv3 2017–2025: elf taakvelden.
  const elf = [r('Wonen en bouwen', 463), r('Geëscaleerde zorg 18-', 550), ...Array.from({ length: 9 }, (_, i) => r(`tv${i}`, 60))];
  assert.equal(structureelZin(elf),
    '11 taakvelden zitten structureel boven de raming, waaronder Wonen en bouwen (gemiddeld € 463.000 per jaar) en Geëscaleerde zorg 18- (gemiddeld € 550.000 per jaar).');
});
