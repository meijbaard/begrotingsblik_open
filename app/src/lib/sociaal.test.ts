// node --test app/src/lib/sociaal.test.ts
//
// De rekenregels onder Wmo, Afval, Inclusie en Gezondheid. De gevallen staan
// hier letterlijk en worden niet uit data/sociaal/ gelezen: een toets die zijn
// verwachting uit de data haalt, toetst niets. Woudenberg-cijfers uit de
// CBS-levering van november 2026.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  laatste, laatsteGedeeld, mediaan, buitenInterval, oordeel, klassen, klasseVan, hoortBij,
  lastenPerInwoner, dekking, toon, spreidingVan, basisscholenKern, oordeelTelling, tellingZin, type SociaalData, type Spreiding, type BasisscholenData,
} from './sociaal.ts';

const D: SociaalData = {
  schema: 'sociaal-cijfers/1',
  metadata: {
    gegenereerd_op: '2026-11-30', domein: 'afval', bron: '', toelichting: '', let_op: '',
    velden: {},
    perioden: { rest: [{ code: '2023JJ00', label: '2023' }, { code: '2024JJ00', label: '2024' }, { code: '2025JJ00', label: '2025' }] },
  },
  gebieden: {
    GM0351: { naam: 'Woudenberg', soort: 'gemeente', reeks: { rest: { '2023JJ00': 80, '2024JJ00': 74, '2025JJ00': null } } },
    GM0307: { naam: 'Amersfoort', soort: 'gemeente', reeks: { rest: { '2023JJ00': 190, '2024JJ00': 183, '2025JJ00': 182.8 } } },
    GM0308: { naam: 'Baarn', soort: 'gemeente', reeks: { rest: { '2024JJ00': 120 } } },
  },
};

test('laatste slaat een leeg jaar over en zegt welk jaar het werd', () => {
  assert.deepEqual(laatste(D, 'GM0351', 'rest'), { periode: { code: '2024JJ00', label: '2024' }, waarde: 74 });
  assert.equal(laatste(D, 'GM9999', 'rest'), null);
  assert.equal(laatste(null, 'GM0351', 'rest'), null);
});

test('de kaart kiest het laatste jaar dat de meeste gemeenten hebben', () => {
  // 2025 heeft alleen Amersfoort: dan kleurt de kaart 2024, niet een grijze regio.
  assert.equal(laatsteGedeeld(D, 'rest', ['GM0351', 'GM0307', 'GM0308'])?.code, '2024JJ00');
});

test('mediaan', () => {
  assert.equal(mediaan([3, null, 1, 2]), 2);
  assert.equal(mediaan([1, 2, 3, 4]), 2.5);
  assert.equal(mediaan([null, undefined]), null);
});

test('een verschil binnen het interval is geen verschil', () => {
  // Woudenberg eenzaam 2024: 41,2 (37,4 – 45,0); GGD regio Utrecht 43,0.
  assert.equal(buitenInterval([37.4, 45.0], 43.0), false);
  assert.equal(buitenInterval([37.4, 45.0], 46.2), true);
  assert.equal(buitenInterval(null, 43), null);
});

test('het oordeel volgt de richting van de indicator', () => {
  assert.equal(oordeel(74, 120, 'lager'), 'gunstig');
  assert.equal(oordeel(74, 120, 'hoger'), 'ongunstig');
  assert.equal(oordeel(100, 101, 'lager'), 'gelijk', 'een procent verschil is geen oordeel waard');
  assert.equal(oordeel(74, 120, null), null, 'zonder richting geen oordeel');
});

test('klassen: kwantielen zonder dubbele grenzen', () => {
  assert.deepEqual(klassen([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]), [3, 5, 7, 9]);
  assert.deepEqual(klassen([5, 5, 5, 6]), [6], 'drie gelijke waarden worden geen vier klassen');
  assert.deepEqual(klassen([5]), []);
  assert.equal(klasseVan(1, [3, 5]), 0);
  assert.equal(klasseVan(3, [3, 5]), 1);
  assert.equal(klasseVan(9, [3, 5]), 2);
});

test('Iv3: lettervarianten tellen mee bij hun taakveld', () => {
  assert.ok(hoortBij('6.71a', '6.71'));
  assert.ok(!hoortBij('6.711', '6.71'), 'een nieuw nummer is geen lettervariant');
  assert.ok(!hoortBij('6.7', '6.71'));
  const tv = { '7.3': { l: 1500, b: 2000 }, '7.1': { l: 900, b: 0 } };
  assert.equal(lastenPerInwoner(tv, ['7.3'], 15000), 100);
  assert.equal(lastenPerInwoner(tv, ['7.3'], 0), null);
  assert.equal(lastenPerInwoner(tv, ['6.6'], 15000), null);
  assert.equal(dekking(tv, ['7.3']), 133.3);
  assert.equal(dekking(tv, ['6.6']), null);
});

test('toon: elke eenheid op zijn Nederlands', () => {
  assert.equal(toon(41.2, '%'), '41,2%');
  assert.equal(toon(74, 'kg per inwoner'), '74 kg');
  assert.equal(toon(1.05, 'km'), '1,1 km');
  assert.equal(toon(3076, 'euro per cliënt'), '€ 3.076');
  assert.equal(toon(null, '%'), '—');
});

test('spreiding: aandeel van wat DUO telt, en wat buiten beeld blijft', () => {
  // Woudenberg, DUO-levering december 2026 (mbo, naar plaats van de instelling).
  const sp: Spreiding = {
    bron: 'duo_mbo', jaren: ['2021', '2025'], toelichting: '',
    gemeenten: { GM0351: {
      totaal: { 2021: 308, 2025: 295 }, afgeschermd: { 2021: 91, 2025: 76 },
      bestemmingen: [
        { plaats: 'Amersfoort', instellingen: ['MBO Amersfoort'], reeks: { 2021: 213, 2025: 187 } },
        { plaats: 'Utrecht', instellingen: [], reeks: { 2021: 84, 2025: 96 } },
        { plaats: 'Elders', instellingen: [], reeks: { 2021: 11, 2025: 12 } },
      ],
    } },
  };
  const s = spreidingVan(sp, 'GM0351')!;
  assert.equal(s.jaar, '2025');
  assert.equal(s.eerste, '2021');
  assert.deepEqual(s.verborgen, [76, 304]);
  assert.deepEqual(s.rijen.map((r) => r.aandeel), [63, 33, 4]);
  assert.equal(s.rijen[0].toen, 213);
  // Een andere gemeente krijgt niets terug, ook niet die van Woudenberg.
  assert.equal(spreidingVan(sp, 'GM0355'), null);
  assert.equal(spreidingVan(sp, null), null);
  assert.equal(spreidingVan(undefined, 'GM0351'), null);
});

test('basisscholen: telling nu, tien jaar terug, prognose over 5 en 15 jaar', () => {
  // Woudenberg, DUO december 2026 (twee van de vijf scholen).
  const d = {
    schema: 'basisscholen/1', gemeente: { code: 'GM0351', naam: 'Woudenberg' },
    metadata: { gegenereerd_op: '', bron: 'duo_po', toelichting: '', jaren: [], prognosejaren: [] },
    scholen: [
      { code: '10SO00', naam: 'Griftschool', denominatie: 'Openbaar', reeks: { 2015: 175, 2025: 155 }, prognose: { 2030: 100, 2040: 114 } },
      { code: '24DW00', naam: 'De Wartburg', denominatie: '', reeks: { 2015: 366, 2025: 368 }, prognose: { 2030: 316, 2040: 345 } },
    ],
    totaal: { 2015: 541, 2025: 523 }, prognose: { 2030: 416, 2040: 459 },
  } as unknown as BasisscholenData;
  const k = basisscholenKern(d)!;
  assert.deepEqual([k.nu, k.terug, k.vijf, k.tien], ['2025', '2015', '2030', '2040']);
  assert.deepEqual([k.totaal, k.totaalTerug, k.totaalVijf, k.totaalTien], [523, 541, 416, 459]);
  assert.equal(k.scholen[0].naam, 'De Wartburg');
  assert.equal(k.scholen[1].vijf, 100);
  assert.equal(basisscholenKern(null), null);
});

test('oordeelTelling: alleen kaarten met een oordeel, de vergelijking bij naam als die gelijk is', () => {
  const t = oordeelTelling([
    { oordeel: 'gunstig', refNaam: 'Nederland' }, { oordeel: 'ongunstig', refNaam: 'Nederland' },
    { oordeel: 'gelijk', refNaam: 'Nederland' }, { oordeel: null, refNaam: 'Nederland' },
  ])!;
  assert.deepEqual(t, { totaal: 3, gunstig: 1, gelijk: 1, ongunstig: 1, ref: 'Nederland' });
  assert.equal(oordeelTelling([{ oordeel: 'gunstig', refNaam: 'GGD Midden-Nederland' }, { oordeel: 'gelijk', refNaam: 'Nederland' }])!.ref, null);
  assert.equal(oordeelTelling([{ oordeel: null }]), null);
});

test('tellingZin: geen nullen in de zin', () => {
  assert.equal(tellingZin({ totaal: 3, gunstig: 0, gelijk: 3, ongunstig: 0, ref: 'GGD Regio Utrecht' }, 'Woudenberg'),
    'Bij alle 3 cijfers met een vergelijking ligt Woudenberg vergelijkbaar met GGD Regio Utrecht.');
  assert.equal(tellingZin({ totaal: 4, gunstig: 1, gelijk: 1, ongunstig: 2, ref: 'Nederland' }, 'Baarn'),
    'Van de 4 cijfers met een vergelijking ligt Baarn bij 2 ongunstiger en bij 1 gunstiger dan Nederland; bij 1 is er geen duidelijk verschil.');
  assert.equal(tellingZin({ totaal: 2, gunstig: 2, gelijk: 0, ongunstig: 0, ref: null }, 'Eemnes'),
    'Bij beide cijfers met een vergelijking ligt Eemnes gunstiger dan de vergelijking op de kaart.');
  assert.equal(tellingZin({ totaal: 5, gunstig: 0, gelijk: 0, ongunstig: 5, ref: 'Nederland' }, 'Lindehoeve'),
    'Bij alle 5 cijfers met een vergelijking ligt Lindehoeve ongunstiger dan Nederland.');
  assert.equal(tellingZin({ totaal: 1, gunstig: 1, gelijk: 0, ongunstig: 0, ref: 'Nederland' }, 'X'),
    'Bij het ene cijfer met een vergelijking ligt X gunstiger dan Nederland.');
  assert.equal(tellingZin(null, 'X'), null);
});

test('buurtSpreiding en buurtZin: hoogste en laagste buurt, kleine buurten tellen niet mee', async () => {
  const { buurtSpreiding, buurtZin } = await import('./sociaal.ts');
  const f = (naam: string, w: number | null, klein = false) =>
    ({ type: 'Feature' as const, geometry: null, properties: { code: naam, naam, inwoners: 500, w: { x: w }, klein } });
  const feats = [f('Centrum', 12.5), f('Noord', 4), f('Buitengebied', null), f('Klein', 40, true), f('Oost', 8)];
  const sp = buurtSpreiding(feats, 'x')!;
  assert.equal(sp.hoog.naam, 'Centrum');
  assert.equal(sp.laag.naam, 'Noord');
  assert.equal(sp.metCijfer, 3);
  assert.equal(sp.zonder, 2);
  assert.equal(buurtZin('Wmo per 1.000', '', sp, 9),
    'Wmo per 1.000: het hoogst in Centrum (12,5), het laagst in Noord (4). De gemeente als geheel: 9. 2 buurten hebben geen cijfer.');
  assert.equal(buurtSpreiding([f('A', 1)], 'x'), null);
  assert.equal(buurtZin('x', '', null, 1), '');
});
