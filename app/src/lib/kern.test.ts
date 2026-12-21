// node --test app/src/lib/kern.test.ts
//
// De kern per domein op het Dashboard. Twee soorten toetsen:
//  1. de uitkomst bij de echte cijfers van Woudenberg en Baarn (letterlijk
//     overgenomen, niet uit data/ gelezen — een toets die zijn verwachting uit
//     de data haalt toetst niets);
//  2. dat de kern hetzelfde zegt als de detailpagina: dezelfde libfuncties,
//     dezelfde randgevallen. Een dashboardcijfer dat afwijkt van zijn
//     detailpagina is erger dan geen cijfer.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  financienKern, financienZin, financienPeriode, jeugdKern, jeugdCodes, opvangKern, werkKern, werkInvoer, werkKernUit,
  stikstofKern, gebiedKern, telwoord, saldoReeksGeldt, gemeentefondsKern,
} from './kern.ts';
import { tvKolommen, type TvRij } from './taakvelden.ts';
import { huisvestingsOordeel, type HuisvestingData, type HuisvestingRij, type OekraineData } from './opvang.ts';
import type { TrajectData, RegioData } from './jeugd.ts';
import type { DepositieData, IndicatorData } from './stikstof.ts';
import type { UplgData } from './opendata.ts';

// ── Financiën ─────────────────────────────────────────────────────────────

const WOUDENBERG = {
  saldo: { 2021: 477, 2022: 3252, 2023: 4167, 2024: 3651, 2025: 3627, 2026: 275, 2027: 111, 2028: -58, 2029: -113, 2030: 153 },
  jaarrekening: { 2021: {}, 2022: {}, 2023: {}, 2024: {}, 2025: {} },
};
const BAARN = {
  saldo: { 2022: 3330, 2023: 3458, 2024: 2717, 2025: 1042, 2026: 501, 2027: 472, 2028: 748, 2029: -312 },
  jaarrekening: { 2022: {}, 2023: {}, 2024: {}, 2025: {} },
};

test('financiën Woudenberg: jaarresultaat, lopend jaar, twee tekortjaren vanaf 2028', () => {
  const k = financienKern(WOUDENBERG, '2026')!;
  assert.equal(k.laatsteRekening, '2025');
  assert.equal(k.jaarresultaat, 3627);
  assert.equal(k.saldoLopend, 275);
  assert.deepEqual(k.raming.map((r) => r.jaar), ['2026', '2027', '2028', '2029', '2030']);
  assert.deepEqual(k.realisatie.map((r) => r.jaar), ['2021', '2022', '2023', '2024', '2025']);
  assert.deepEqual(k.tekortjaren, ['2028', '2029']);
  assert.equal(k.eersteTekort, '2028');
  assert.deepEqual(k.status, { kleur: 'mid', tekst: 'twee tekortjaren geraamd' });
});

test('financiën: het eerste tekortjaar is het ravijnjaar van Meerjaren.vue', () => {
  // Letterlijk de regel uit Meerjaren.vue, hier nagebouwd om de twee naast
  // elkaar te leggen.
  for (const bf of [WOUDENBERG, BAARN]) {
    const saldo = bf.saldo as Record<string, number>;
    const laatste = Object.keys(bf.jaarrekening).sort().at(-1)!;
    const ravijn = Object.keys(saldo).sort().find((j) => j > laatste && saldo[j] < 0) ?? null;
    assert.equal(financienKern(bf, '2026')!.eersteTekort, ravijn);
  }
});

test('financiën: de conclusiezin klopt met de kerncijfers', () => {
  assert.equal(financienZin('Woudenberg', financienKern(WOUDENBERG, '2026')),
    'Woudenberg sloot 2025 af met € 3,6 mln voordelig. De begroting 2026 is sluitend, '
    + 'maar de gemeente raamt twee tekortjaren, het eerste in 2028.');
  assert.equal(financienZin('Baarn', financienKern(BAARN, '2026')),
    'Baarn sloot 2025 af met € 1,0 mln voordelig. De begroting 2026 is sluitend, '
    + 'maar de gemeente raamt een tekort in 2029.');
});

test('financiën: tekort in het lopende jaar, en een sluitende reeks', () => {
  const tekort = financienKern({ saldo: { 2025: -400, 2026: -662, 2027: -10, 2028: 50 }, jaarrekening: { 2025: {} } }, '2026')!;
  assert.equal(tekort.status.kleur, 'neg');
  assert.equal(financienZin('X', tekort),
    'X sloot 2025 af met € 400.000 nadelig. De begroting 2026 is niet sluitend: er is een tekort van '
    + '€ 662.000 geraamd, en in het meerjarenbeeld tot en met 2028 volgt nog één tekortjaar.');
  const sluitend = financienKern({ saldo: { 2025: 0, 2026: 0, 2027: 5 }, jaarrekening: { 2025: {} } }, '2026')!;
  assert.equal(sluitend.status.kleur, 'pos');
  assert.equal(financienZin('Y', sluitend),
    'Y sloot 2025 precies sluitend af. De begroting 2026 is sluitend, en het meerjarenbeeld tot en met 2027 ook.');
});

test('financiën: geen saldi is geen kaart, geen rekening is alleen raming', () => {
  assert.equal(financienKern({}, '2026'), null);
  assert.equal(financienKern(null, '2026'), null);
  const k = financienKern({ saldo: { 2026: 10, 2027: -3 } }, '2026')!;
  assert.equal(k.laatsteRekening, '');
  assert.equal(k.jaarresultaat, null);
  assert.deepEqual(k.tekortjaren, ['2027']);
});

test('financiën: de periode komt uit de data, niet uit manifest.bron', () => {
  // De bron zegt "Jaarstukken 2022-2025", maar de reeks begint bij 2021.
  assert.equal(financienPeriode(financienKern(WOUDENBERG, '2026')), 'jaarrekeningen 2021–2025, ramingen 2026–2030');
  assert.equal(financienPeriode(financienKern(BAARN, '2026')), 'jaarrekeningen 2022–2025, ramingen 2026–2029');
});

test('telwoord: tot tien in woorden', () => {
  assert.equal(telwoord(1), 'één');
  assert.equal(telwoord(2), 'twee');
  assert.equal(telwoord(12), '12');
});

// ── Jeugd ─────────────────────────────────────────────────────────────────

const cel = (trajecten: number, geen: number) => ({
  totaal: { trajecten }, verwijzers: { geen: { trajecten: geen, begonnen: null } },
});
const TRAJECTEN = {
  schema: 'x',
  metadata: { perioden: [
    { code: '2023JJ00', label: '2023', status: 'definitief' },
    { code: '2024HJ01', label: '1e halfjaar 2024', status: 'definitief' },
    { code: '2024JJ00', label: '2024', status: 'definitief' },
    { code: '2025JJ00', label: '2025', status: 'nader_voorlopig' },
  ] },
  gebieden: {
    GM0351: { naam: 'Woudenberg', soort: 'gemeente', reeks: {
      '2023JJ00': cel(400, 100), '2024HJ01': cel(999, 999), '2024JJ00': cel(420, 126), '2025JJ00': cel(430, 146) } },
    JZ20: { naam: 'Eemland', soort: 'jeugdregio', reeks: { '2025JJ00': cel(10000, 3000) } },
    NL01: { naam: 'Nederland', soort: 'land', reeks: { '2025JJ00': cel(100000, 32000) } },
  },
} as unknown as TrajectData;

test('jeugd: het laatste hele jaar, met regio en Nederland, zoals Jeugdlokaal', () => {
  const k = jeugdKern(TRAJECTEN, 'GM0351', 'JZ20')!;
  assert.equal(k.periode.code, '2025JJ00');      // halfjaren tellen niet mee
  assert.equal(k.voorlopig, 'nader voorlopig');
  assert.equal(k.geen, 34);                       // aandeel(146, 430) = 34,0
  assert.equal(k.geenRegio, 30);
  assert.equal(k.geenNl, 32);
  assert.equal(k.eerste?.periode.code, '2023JJ00');
  assert.equal(k.eerste?.geen, 25);
  assert.equal(k.regioNaam, 'Eemland');
  assert.equal(k.zin, 'In 2025 had 34% van de jeugdhulptrajecten geen verwijzer, meer dan in de jeugdzorgregio (30%). '
    + 'Dat is meestal hulp van het lokale team zelf.');
});

test('jeugd: buiten de selectie is geen kaart', () => {
  assert.equal(jeugdKern(TRAJECTEN, 'GM9999', null), null);
  assert.equal(jeugdKern(TRAJECTEN, null, null), null);
  const regios = { gemeenten: { GM0351: { slug: 'woudenberg', jeugdregio: 'JZ20' } } } as unknown as RegioData;
  assert.deepEqual(jeugdCodes(regios, 'woudenberg'), { code: 'GM0351', regioCode: 'JZ20' });
  assert.equal(jeugdCodes(regios, 'baarn'), null);
});

// ── Opvang ────────────────────────────────────────────────────────────────

const hrij = (o: Partial<HuisvestingRij>): HuisvestingRij => ({
  vorige: { stand_begin: 0, taakstelling: 0, realisatie: 0 }, stand_begin: 0, taakstelling: 0, correcties: 0,
  taakstelling_incl: 0, realisatie_maand: {}, realisatie_tot_peildatum: 0, saldo: 0, achterstand: 0, voorsprong: 0, ...o,
});
const HUIS = {
  peilingen: [
    { peildatum: '2026-01-01', periode: { label: '2025-II', maanden: [] }, gemeenten: { woudenberg: hrij({ taakstelling_incl: 5, saldo: -5, achterstand: 5 }) } },
    { peildatum: '2026-07-01', periode: { label: '2026-I', maanden: [] }, gemeenten: {
      woudenberg: hrij({ taakstelling_incl: 8, realisatie_tot_peildatum: 18, saldo: 10, voorsprong: 10 }),
      soest: hrij({ taakstelling_incl: 40, realisatie_tot_peildatum: 20, saldo: -20, achterstand: 20 }),
    } },
  ],
} as unknown as HuisvestingData;
const OEK = {
  peilingen: [{ peildatum: '2025-11-01', nederland: { per_1000: 7.2 }, gemeenten: { woudenberg: { totaal: 241, per_1000: 16 } } }],
} as unknown as OekraineData;

test('opvang: laatste peiling en het oordeel van huisvestingsOordeel()', () => {
  const k = opvangKern(HUIS, OEK, 'woudenberg', 'Woudenberg')!;
  assert.equal(k.statushouders?.peildatum, '2026-07-01');
  assert.equal(k.statushouders?.saldo, 10);
  assert.deepEqual(k.statushouders?.oordeel, huisvestingsOordeel(HUIS.peilingen[1].gemeenten.woudenberg));
  assert.equal(k.statushouders?.status.tekst, 'Opgave gehaald');
  assert.deepEqual(k.oekraine, { peildatum: '2025-11-01', totaal: 241, per1000: 16, nlPer1000: 7.2 });
  assert.equal(k.zin, 'Woudenberg heeft de opgave voor statushouders van dit halfjaar gehaald: 18 personen gehuisvest bij een opgave van 8.');
  const s = opvangKern(HUIS, null, 'soest', 'Soest')!;
  assert.equal(s.statushouders?.status.kleur, 'neg');
  assert.equal(s.zin, 'Soest heeft 20 van de 40 statushouders van dit halfjaar gehuisvest; er zijn er nog 20 te gaan.');
  assert.equal(s.oekraine, null);
});

test('opvang: in geen van beide bronnen is geen kaart', () => {
  assert.equal(opvangKern(HUIS, OEK, 'utrecht', 'Utrecht'), null);
  assert.equal(opvangKern(null, null, 'woudenberg', 'Woudenberg'), null);
});

// ── Participatie en inkomen ───────────────────────────────────────────────

const TV_WB: Record<string, TvRij> = {
  '6.3': { naam: 'Inkomensregelingen', l: [3211, 3163, 2728, 2771], b: [2276, 2224, 1890, 1878] },
  '6.4': { naam: 'Begeleide participatie', l: [485, 466, 466, 451], b: [0, 0, 0, 0] },
  '6.5': { naam: 'Arbeidsparticipatie', l: [201, 207, 229, 186], b: [1, 0, 0, 0] },
};
const KOL_WB = { rek2025: 0, defBeg2025: 1, primBeg2025: 2, rek2024: 3 };

test('werk en inkomen Woudenberg: netto 6.3–6.5 uit de rekeningkolom, rijksverdeling en BUIG', () => {
  const k = werkKern(TV_WB, tvKolommen(KOL_WB),
    { clusters: [{ naam: 'Participatie', rijk2026: 1491 }] },
    [{ code: 'G2', restant: -223764, rijksbijdrage: 2197897, besteed: 2421661 }])!;
  assert.equal(k.jaar, '2025');
  assert.equal(k.lasten, 3897);
  assert.equal(k.baten, 2277);
  assert.equal(k.netto, 1620);          // gelijk aan "inzet2025" in GF_DATA
  assert.equal(k.rijk?.verschil, 129);
  assert.equal(k.zin, 'De gemeente gaf in 2025 per saldo € 1,6 mln uit aan werk en inkomen, '
    + '€ 129.000 meer dan wat het Rijk daarvoor verdeelt. Op de bijstand (BUIG) legde de gemeente € 224.000 toe.');
});

test('werk en inkomen: zonder rekeningkolom geen cijfer (niet raden), BUIG alleen met cijfers', () => {
  assert.equal(werkKern(TV_WB, tvKolommen(null), null, null), null);
  assert.equal(werkKern(TV_WB, tvKolommen({ defBeg2025: 0 }), null, null), null);
  assert.equal(werkKern({}, tvKolommen(KOL_WB), null, null), null);
  const k = werkKern(TV_WB, tvKolommen(KOL_WB), null, [{ code: 'G2', restant: null, rijksbijdrage: null }])!;
  assert.equal(k.buig, null);
  assert.equal(k.rijk, null);
});

const WERK_IV3 = {
  bron: { sleutel: 'cbs_iv3_gemeenten', naam: 'CBS', instantie: 'CBS', gemeentecode: 'GM0313',
    verslagsoort: 'jaarrekening', tabellen: { 2025: '45071NED', 2024: '45067NED' },
    urls: { 2025: 'https://dataderden.cbs.nl/ODataApi/OData/45071NED/TableInfos', 2024: null },
    plaatsing: { 2025: 2, 2024: 2 }, opgehaald: { 2025: '2026-11-04', 2024: '2026-11-04' },
    bestand: 'data/iv3/gemeente/GM0313.json' },
  duiding: { wat: 'w', hoe: 'h', peildatum: 'p', bron: 'cbs_iv3_gemeenten', eenheid: '× € 1.000' },
  kolommen: { rek2025: 0, rek2024: 1 },
  taakvelden: {
    '6.3': { naam: 'Inkomensregelingen', l: [6159, 5453], b: [3898, 3672] },
    '6.4': { naam: 'WSW en beschut werk', l: [1092, 1126], b: [0, 0] },
    '6.5': { naam: 'Arbeidsparticipatie', l: [461, 456], b: [0, 71] },
  },
};

test('werk en inkomen: eigen taakvelden gaan vóór de Iv3-levering', () => {
  const inv = werkInvoer({ TV_DATA: TV_WB, TV_KOLOM: KOL_WB, WERK_IV3 })!;
  assert.equal(inv.bron.soort, 'jaarstukken');
  assert.equal(inv.tvData, TV_WB);
  assert.equal(inv.bron.url, null);
});

test('werk en inkomen: zonder eigen taakvelden de Iv3-levering, met bron en link', () => {
  const k = werkKernUit({ BASE_FIN: {}, WERK_IV3 })!;
  assert.equal(k.jaar, '2025');
  assert.equal(k.netto, 6159 + 1092 + 461 - 3898);
  assert.equal(k.bron?.soort, 'iv3');
  assert.equal(k.bron?.tekst, 'CBS, Iv3-levering jaarrekening 2025 (2e plaatsing, tabel 45071NED)');
  assert.equal(k.bron?.url, 'https://dataderden.cbs.nl/ODataApi/OData/45071NED/TableInfos');
  assert.equal(k.bron?.duiding?.bron, 'cbs_iv3_gemeenten');
  // Geen GF of SPUK in de levering: dan ook geen rijks- of BUIG-cijfer.
  assert.equal(k.rijk, null);
  assert.equal(k.buig, null);
  // TV_DATA zonder rekeningkolom is niet bruikbaar; dan ook Iv3.
  assert.equal(werkInvoer({ TV_DATA: TV_WB, TV_KOLOM: { defBeg2025: 0 }, WERK_IV3 })!.bron.soort, 'iv3');
});

test('werk en inkomen: niets bruikbaars is geen kaart, nooit een terugval', () => {
  assert.equal(werkKernUit(null), null);
  assert.equal(werkKernUit({}), null);
  assert.equal(werkKernUit({ WERK_IV3: { ...WERK_IV3, kolommen: { primBeg2026: 0 } } }), null);
  assert.equal(werkKernUit({ WERK_IV3: { ...WERK_IV3, taakvelden: {} } }), null);
  assert.equal(werkKernUit({ WERK_IV3: 'kapot' }), null);
});

test('werk en inkomen: de echte bestanden — Iv3 alleen waar de eigen bijlage ontbreekt', async () => {
  // Leest de gemeentebestanden zelf: zo vangt deze toets een WERK_IV3 die bij
  // een gemeente met eigen taakvelden staat, of een capability zonder data.
  const { readFileSync, readdirSync } = await import('node:fs');
  const map = new URL('../../../data/gemeenten/', import.meta.url);
  const slugs = readdirSync(map, { withFileTypes: true })
    .filter((d: { isDirectory(): boolean }) => d.isDirectory()).map((d: { name: string }) => d.name);
  const iv3: string[] = [];
  for (const slug of slugs) {
    const fin = JSON.parse(readFileSync(new URL(`${slug}/financien.json`, map), 'utf8'));
    const man = JSON.parse(readFileSync(new URL(`${slug}/manifest.json`, map), 'utf8'));
    const inv = werkInvoer(fin);
    assert.equal(man.capabilities.includes('werk_iv3'), inv?.bron.soort === 'iv3',
      `${slug}: capability werk_iv3 en de bron horen samen te gaan`);
    if (man.capabilities.includes('tv_data')) assert.notEqual(inv?.bron.soort, 'iv3', `${slug}: tv_data maar Iv3`);
    if (inv?.bron.soort === 'iv3') {
      iv3.push(slug);
      assert.ok(inv.bron.url?.startsWith('https://dataderden.cbs.nl/'), `${slug}: geen bronlink`);
    }
  }
  assert.deepEqual(iv3.sort(), ['amersfoort', 'bunschoten', 'de-bilt', 'eemnes', 'leusden']);
});

// ── Landelijk gebied ──────────────────────────────────────────────────────

const gebied = (id: string, gemeenten: string[], kdw: number, punten: [number, number, string, boolean?][]) => ({
  id, naam: id, provincies: [], gemeenten, kdw,
  depositie: punten.map(([jaar, waarde, versie, prognose]) => ({ jaar, waarde, versie, prognose })),
});
const DEP = {
  metadata: { monitorversie: 'M25' },
  gebieden: [
    gebied('Binnenveld', ['ede'], 1000, [[2022, 1700, 'M25'], [2023, 1600, 'M25'], [2024, 1650, 's20'], [2035, 900, 'M25', true]]),
    gebied('Kolland', ['ede'], 1500, [[2023, 1400, 'M25']]),
    gebied('Rijntakken', ['rhenen'], 2000, [[2023, 2200, 'M25']]),
  ],
} as unknown as DepositieData;

test('stikstof: zonder eigen gebied telt de kaart over alle gebieden, zoals Stikstof.vue', () => {
  const k = stikstofKern(DEP, 'woudenberg')!;
  assert.equal(k.eigenGebied, false);
  assert.equal(k.totaal, 3);
  // Telling: laatste niet-prognosepunt (Binnenveld 2024 = 1650, +65% → sterk).
  assert.equal(k.boven, 2);
  assert.equal(k.sterk, 1);
  // Kop-KPI: laatste punt uit de monitorversie (2023 = 1600), niet s20.
  assert.equal(k.gebied?.jaar, 2023);
  assert.equal(k.gebied?.depositie, 1600);
  assert.equal(k.gebied?.overschrijding, 600);
  assert.equal(k.gebied?.klasse, 'sterk');
  assert.equal(k.status.tekst, '2 van 3 boven de KDW');
  assert.equal(k.zin, 'Twee van de 3 Natura 2000-gebieden in de omgeving krijgen meer stikstof dan de kritische '
    + 'depositiewaarde; bij één is dat meer dan de helft erboven.');
});

test('stikstof: met eigen gebied alleen die gebieden', () => {
  const k = stikstofKern(DEP, 'rhenen')!;
  assert.equal(k.eigenGebied, true);
  assert.equal(k.totaal, 1);
  assert.equal(k.boven, 1);
  assert.equal(k.sterk, 0);
  assert.equal(stikstofKern({ metadata: {}, gebieden: [] } as unknown as DepositieData, 'x'), null);
});

// Woudenberg: CBS-landbouwtelling (landbouw.json, december 2026) en de
// UPLG-kaarten (uplg/woudenberg.json, november 2026).
const LB = { metadata: {}, gebieden: { woudenberg: { naam: 'Woudenberg', soort: 'gemeente', tijdreeksen: {
  bedrijven: { 2019: 74, 2025: 70, 2026: 70 }, melkkoeien: { 2019: 3202, 2026: 3210 },
} } } } as unknown as IndicatorData;
const UPLG = { metadata: { gemeente: 'Woudenberg' }, landbouwgrond_ha: 1776.7, lagen: [
  { laag: 'nnn', ha_landbouw: 93.8 }, { laag: 'groene_contour', ha_landbouw: 128.0 },
  { laag: 'kansen_vhr', ha_landbouw: 999.4 },
] } as unknown as UplgData;

test('landelijk gebied: wat op eigen grond ligt, zonder kleur', () => {
  const k = gebiedKern(LB, UPLG, 'woudenberg', false)!;
  assert.deepEqual(k.bedrijven, { aantal: 70, jaar: '2026', van: 74 });
  // Alleen Natuurnetwerk en groene contour: de kansenkaart is geen opgave.
  assert.deepEqual(k.opgave, { ha: 222, van: 1777, programma: 'UPLG' });
  assert.equal(k.status.kleur, 'grijs');
  assert.equal(k.status.tekst, 'Geen Natura 2000 in de gemeente');
  assert.equal(k.zin, 'In de gemeente werken 70 landbouwbedrijven (2019: 74). 222 van de 1.777 ha landbouwgrond '
    + 'ligt in het Natuurnetwerk of de groene contour: daar wil het UPLG natuur, en faciliteert de gemeente het gebiedsproces.');
});

test('landelijk gebied: zonder eigen cijfers geen kern, met één bron wel', () => {
  assert.equal(gebiedKern(null, null, 'woudenberg', null), null);
  // De cijfers van een andere gemeente komen niet mee.
  assert.equal(gebiedKern(LB, null, 'baarn', null), null);
  const k = gebiedKern(LB, null, 'woudenberg', null)!;
  assert.equal(k.opgave, null);
  assert.equal(k.status.tekst, 'Gebiedsproces');
});

// ── Begroting & Rekening: welk saldo hoort bij welke tabel ─────────────────

test('saldoReeksGeldt: de saldoreeks hoort bij de rekening t/m de laatste jaarrekening en daarna bij de begroting', () => {
  // Woudenberg: rekeningen 2021–2025, saldoreeks 2021–2030.
  const b = {
    saldo: { 2024: 3651, 2025: 3627, 2026: 275 },
    jaarrekening: { 2024: {}, 2025: {} },
  };
  assert.equal(saldoReeksGeldt(b, 'jaarrekening', '2025'), true);
  // De primitieve begroting 2025: het saldo in de reeks is het
  // rekeningresultaat, dus geen brug eronder.
  assert.equal(saldoReeksGeldt(b, 'begroting', '2025'), false);
  assert.equal(saldoReeksGeldt(b, 'begroting', '2026'), true);
  assert.equal(saldoReeksGeldt(b, 'begrotingNW', '2025'), false);
  assert.equal(saldoReeksGeldt(b, 'begroting', '2031'), false);
  assert.equal(saldoReeksGeldt(null, 'jaarrekening', '2025'), false);
});

// ── Gemeentefonds ──────────────────────────────────────────────────────────

// Woudenberg, GF_DATA zoals in financien.json (× € 1.000, jaren ingekort).
const gfWoudenberg = {
  ramingen: [
    { label: 'Begroting 2024 (meicirc. 2023)', jaren: { 2024: 23234, 2025: 23181 } },
    { label: 'Begroting 2025 (meicirc. 2024)', jaren: { 2025: 24282, 2026: 22884 } },
    { label: 'Begroting 2026 (meicirc. 2025)', jaren: { 2026: 26277, 2027: 26230 } },
    { label: 'Meicirculaire 2026 (rekenmodel rijk)', jaren: { 2026: 25839, 2027: 26794 } },
  ],
  realisatie: { 2024: 24411, 2025: 26752 },
};

test('gemeentefondsKern: realisatie tegen de startraming, laatste circulaire tegen de begroting (Woudenberg)', () => {
  const k = gemeentefondsKern('Woudenberg', gfWoudenberg)!;
  assert.equal(k.begroting, 2);
  assert.equal(k.laatste, 3);
  assert.equal(k.zin,
    'In 2025 ontving Woudenberg € 26,8 mln uit het gemeentefonds, € 2,5 mln meer dan bij de start van dat jaar geraamd. '
    + 'Volgens de laatste raming, Meicirculaire 2026 (rekenmodel rijk), valt 2026 € 438.000 lager uit dan begroot.');
});

test('gemeentefondsKern: zonder latere raming geen tweede zin; een terugblik telt niet als laatste raming', () => {
  const zonder = { ...gfWoudenberg, ramingen: gfWoudenberg.ramingen.slice(0, 3) };
  const k = gemeentefondsKern('Woudenberg', zonder)!;
  assert.equal(k.laatste, null);
  assert.ok(!k.zin.includes('laatste raming'));
  // Woerden: na de begroting nog een "Begroting na wijziging (eindstand
  // jaarstukken)" over 2021–2025. Die is geen nieuwe stand voor 2026.
  const terugblik = { ...zonder, ramingen: [...zonder.ramingen,
    { label: 'Begroting na wijziging (eindstand jaarstukken)', jaren: { 2024: 24400, 2025: 26700 } }] };
  assert.equal(gemeentefondsKern('Woerden', terugblik)!.laatste, null);
  assert.equal(gemeentefondsKern('X', null), null);
  assert.equal(gemeentefondsKern('X', { ramingen: [], realisatie: {} }), null);
});
