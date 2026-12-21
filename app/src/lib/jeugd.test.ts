// node --test app/src/lib/jeugd.test.ts
//
// De rekenregels van de sectie Jeugd. De gevallen staan hier letterlijk en
// worden niet uit data/jeugd/ gelezen: een toets die zijn verwachting uit de
// data haalt, toetst niets. De getallen zijn wel echt: Woudenberg, CBS-levering
// van 30 oktober 2026, en de Iv3-jaarrekening 2024.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  isJaar, jaarVan, jaren, halfjaren, laatsteMet, codeVanSlug, vergelijkingsgroepen,
  aandeel, verschilPp, dagenNaarMaanden, jeugdLasten, jeugdUitsplitsing, perJongere,
  type Periode, type RegioData, type Gebied,
} from './jeugd.ts';

const P = (code: string, status: Periode['status'] = 'definitief'): Periode =>
  ({ code, label: code, status });
const PERIODEN = [P('2024HJ01'), P('2024HJ02'), P('2024JJ00'),
  P('2025HJ01', 'nader_voorlopig'), P('2025JJ00', 'nader_voorlopig'), P('2026HJ01', 'voorlopig')];

const REGIOS: RegioData = {
  schema: 'jeugd-regios/1',
  metadata: { gegenereerd_op: '2026-11-27', bron: '', toelichting: '', let_op: '' },
  gemeenten: {
    GM0351: { naam: 'Woudenberg', slug: 'woudenberg', jeugdregio: 'JZ20', grootteklasse: 'A007397', inwoners: 15099, inwoners_jaar: 2026 },
    GM0307: { naam: 'Amersfoort', slug: 'amersfoort', jeugdregio: 'JZ20', grootteklasse: 'A007403', inwoners: 163764, inwoners_jaar: 2026 },
    GM0203: { naam: 'Barneveld', slug: null, jeugdregio: 'JZ21', grootteklasse: 'A007399', inwoners: 63926, inwoners_jaar: 2026 },
    GM0312: { naam: 'Bunnik', slug: 'bunnik', jeugdregio: 'JZ23', grootteklasse: 'A007397', inwoners: 16402, inwoners_jaar: 2026 },
  },
  jeugdregios: {
    JZ20: { naam: 'Eemland', leden: ['Amersfoort', 'Baarn', 'Bunschoten', 'Eemnes', 'Leusden', 'Soest', 'Woudenberg'] },
    JZ21: { naam: 'Food Valley', leden: ['Barneveld'] },
    JZ23: { naam: 'Zuidoost Utrecht', leden: ['Bunnik'] },
  },
  grootteklassen: {
    A007397: { naam: 'Minder dan 20.000 inwoners', van: 0, tot: 20000 },
    A007399: { naam: '50.000 tot 100.000 inwoners', van: 50000, tot: 100000 },
    A007403: { naam: '150.000 tot 250.000 inwoners', van: 150000, tot: 250000 },
  },
};

test('perioden: jaar en halfjaar uit elkaar houden', () => {
  assert.equal(isJaar('2025JJ00'), true);
  assert.equal(isJaar('2025HJ01'), false);
  assert.equal(jaarVan('2025HJ02'), 2025);
  assert.deepEqual(jaren(PERIODEN).map((p) => p.code), ['2024JJ00', '2025JJ00']);
  assert.deepEqual(halfjaren(PERIODEN).map((p) => p.code),
    ['2024HJ01', '2024HJ02', '2025HJ01', '2026HJ01']);
});

test('laatsteMet slaat een periode zonder waarde over', () => {
  const g: Gebied<{ n: number | null }> = {
    naam: 'Woudenberg', soort: 'gemeente',
    reeks: { '2024JJ00': { n: 435 }, '2025JJ00': { n: null } },
  };
  assert.equal(laatsteMet(jaren(PERIODEN), g, (c) => c.n != null)?.code, '2024JJ00');
  assert.equal(laatsteMet(jaren(PERIODEN), g)?.code, '2025JJ00');
  assert.equal(laatsteMet(jaren(PERIODEN), undefined), null);
});

test('slug naar gemeentecode', () => {
  assert.equal(codeVanSlug(REGIOS, 'woudenberg'), 'GM0351');
  assert.equal(codeVanSlug(REGIOS, 'bestaat-niet'), null);
  assert.equal(codeVanSlug(null, 'woudenberg'), null);
});

test('vergelijkingsgroepen: jeugdzorgregio eerst, dan samenwerking, dan omvang', () => {
  const groepen = vergelijkingsgroepen(REGIOS, 'GM0351', {
    'regio-amersfoort': { naam: 'Regio Amersfoort', gemeenten: ['Amersfoort', 'Barneveld', 'Woudenberg'] },
    'elders': { naam: 'Elders', gemeenten: ['Bunnik'] },
  });
  assert.deepEqual(groepen.map((g) => g.soort), ['jeugdregio', 'regio', 'omvang']);

  const [jz, regio, omvang] = groepen;
  assert.equal(jz.naam, 'Jeugdzorgregio Eemland');
  assert.equal(jz.aggregaat, 'JZ20');
  // Alleen leden die in de data staan, maar het werkelijke aantal blijft zichtbaar.
  assert.deepEqual(jz.leden.sort(), ['GM0307', 'GM0351']);
  assert.equal(jz.ledenTotaal, 7);

  // Regio Amersfoort heeft geen CBS-aggregaat; Barneveld zit wél in de regio
  // maar níet in de jeugdzorgregio.
  assert.equal(regio.aggregaat, null);
  assert.deepEqual(regio.leden.sort(), ['GM0203', 'GM0307', 'GM0351']);

  assert.equal(omvang.aggregaat, 'A007397');
  assert.deepEqual(omvang.leden.sort(), ['GM0312', 'GM0351']);
  assert.match(omvang.naam, /minder dan 20\.000/);
});

test('vergelijkingsgroepen voor een onbekende gemeente: leeg, geen fout', () => {
  assert.deepEqual(vergelijkingsgroepen(REGIOS, 'GM9999'), []);
});

test('aandeel, verschil en duur', () => {
  assert.equal(aandeel(230, 810), 28.4);
  assert.equal(aandeel(null, 810), null);
  assert.equal(aandeel(5, 0), null);
  assert.equal(verschilPp(11.6, 11.0), 0.6);
  assert.equal(verschilPp(null, 11), null);
  assert.equal(dagenNaarMaanden(402), 13.2);
  assert.equal(dagenNaarMaanden(null), null);
});

// De indeling uit data/iv3/taakvelden.json, ingekort tot wat de toets nodig heeft.
const TV = {
  taakvelden: {
    '6.2': { naam: 'Wijkteams', hoofdgroep: '6' },
    '6.23': { naam: 'Integraal', hoofdgroep: '6', ouder: '6.2' },
    '6.72': { naam: 'Maatwerkdienstverlening 18-', hoofdgroep: '6' },
    '6.82': { naam: 'Geëscaleerde zorg 18-', hoofdgroep: '6' },
    '6.72b': { naam: 'Jeugdhulp behandeling', hoofdgroep: '6', ouder: '6.72' },
    '6.73c': { naam: 'Jeugdhulp met verblijf overig', hoofdgroep: '6', ouder: '6.72' },
    '6.74b': { naam: 'Jeugdhulp crisis/LTA/GGZ-verblijf', hoofdgroep: '6', ouder: '6.72' },
    '6.82a': { naam: 'Jeugdbescherming', hoofdgroep: '6', ouder: '6.82' },
    '6.71': { naam: 'Maatwerkdienstverlening 18+', hoofdgroep: '6' },
  },
};

test('jeugdLasten: 6.72 en 6.82 met alle sub-codes, zonder toegang en Wmo', () => {
  // Woudenberg, jaarrekening 2024 (× €1.000), plus een toegang en een Wmo-post
  // die er niet bij horen.
  const tv = {
    '6.72b': { l: 5020, b: 0 }, '6.73c': { l: 65, b: 0 }, '6.74b': { l: 410, b: 0 },
    '6.82a': { l: 0, b: 0 }, '6.23': { l: 2724, b: 50 }, '6.71': { l: 900, b: 0 },
    '6.72': { l: 10, b: 2 },
  };
  assert.deepEqual(jeugdLasten(tv, TV), { l: 5505, b: 2 });
});

test('jeugdUitsplitsing: alleen jeugdcodes met een bedrag, oudercode inbegrepen', () => {
  const r = jeugdUitsplitsing({
    '6.72b': { l: 5020, b: 0 }, '6.82a': { l: 0, b: 0 }, '6.23': { l: 2724, b: 0 },
    '6.72': { l: 10, b: 0 },
  }, TV);
  assert.deepEqual(r.map((x) => x.code).sort(), ['6.72', '6.72b']);
  assert.equal(r.find((x) => x.code === '6.72b')?.naam, 'Jeugdhulp behandeling');
});

test('perJongere: euro per jongere, null bij een gat', () => {
  // 5.505 (× €1.000) gedeeld door 435 jongeren met jeugdzorg in 2024.
  assert.equal(perJongere(5505, 435), 12655);
  assert.equal(perJongere(5505, null), null);
  assert.equal(perJongere(null, 435), null);
  assert.equal(perJongere(5505, 0), null);
});

test('lokaal opvangen: verwijzeraandelen, voorkant en soorten', async () => {
  const { verwijzerAandelen, voorkantLasten, jeugdNaarSoort } = await import('./jeugd.ts');
  // Woudenberg 2025 (CBS 85097NED): 810 trajecten, 375 zonder verwijzer.
  const a = verwijzerAandelen({ totaal: { trajecten: 810 }, verwijzers: {
    geen: { trajecten: 375, begonnen: 155 }, huisarts: { trajecten: 120, begonnen: 30 },
    rechter_ovj: { trajecten: null, begonnen: null } } });
  assert.equal(a.geen, 46.3);
  assert.equal(a.huisarts, 14.8);
  assert.equal(a.rechter_ovj, null);
  assert.deepEqual(verwijzerAandelen(null), {});

  // Woudenberg, jaarrekening 2025 (Iv3, × €1.000).
  const tv = { taakvelden: {
    '6.1': { naam: '', hoofdgroep: '6' }, '7.1': { naam: '', hoofdgroep: '7' },
    '6.21': { naam: '', hoofdgroep: '6', ouder: '6.2' }, '6.23': { naam: '', hoofdgroep: '6', ouder: '6.2' },
    '6.752': { naam: '', hoofdgroep: '6', ouder: '6.72' } } };
  const lev = { '6.1': { l: 3087, b: 0 }, '6.21': { l: 29, b: 0 }, '6.23': { l: 2598, b: 0 },
    '7.1': { l: 865, b: 0 }, '6.752': { l: 2585, b: 0 }, '6.753': { l: 384, b: 0 },
    '6.762': { l: 2911, b: 0 }, '6.763': { l: 75, b: 0 }, '6.792': { l: 322, b: 0 },
    '6.821': { l: 412, b: 0 }, '6.92': { l: 362, b: 0 } };
  const v = voorkantLasten(lev, tv);
  assert.deepEqual(v.per, { '6.1': 3087, '6.2': 2627, '7.1': 865 });
  assert.equal(v.totaal, 6579);
  assert.deepEqual(jeugdNaarSoort(lev, 2025),
    { ambulant: 2969, verblijf: 2986, pgb: 322, bescherming: 412, beleid: 362 });
  // Vóór 2025 bestaat de splitsing niet: null, geen schatting.
  assert.equal(jeugdNaarSoort(lev, 2024), null);
});

test('signalen: laatste gepubliceerde waarde, lege cel overgeslagen', async () => {
  const { laatsteSignaal, signaalGroep } = await import('./jeugd.ts');
  const P = (code: string) => ({ code, label: code, status: 'definitief' as const });
  const d = { metadata: { perioden: { armoede: [P('2023JJ00'), P('2024JJ00'), P('2025JJ00')], vsv: [], verdachten: [] } },
    gebieden: { GM0351: { naam: 'Woudenberg', soort: 'gemeente',
      reeks: { armoede: { '2023JJ00': 1.7, '2024JJ00': 1.0, '2025JJ00': null } } } } } as never;
  assert.deepEqual(laatsteSignaal(d, 'GM0351', 'armoede'), { periode: P('2024JJ00'), waarde: 1.0 });
  assert.equal(laatsteSignaal(d, 'GM0351', 'vsv'), null);
  assert.equal(laatsteSignaal(d, null, 'armoede'), null);
  assert.equal(signaalGroep('verdachten_18_23'), 'verdachten');
  assert.equal(signaalGroep('vsv_aantal'), 'vsv');
  assert.equal(signaalGroep('verzuim_relatief'), 'verzuim');
  assert.equal(signaalGroep('ggd_gepest'), 'ggd_jeugd');
  assert.equal(signaalGroep('ggd_mentaal'), 'ggd_jongvolwassenen');
});

test('streefwaarden: basis staat vast op de jaren tot en met basis_tot', async () => {
  const { basisEnActueel } = await import('./jeugd.ts');
  const r = [
    { jaar: 2022, label: '2022', waarde: 40 }, { jaar: 2023, label: '2023', waarde: null },
    { jaar: 2024, label: '2024', waarde: 44 }, { jaar: 2025, label: '2025', waarde: 48 },
    { jaar: 2026, label: '2026', waarde: 30 },
  ];
  const u = basisEnActueel(r, 2025);
  // 2026 telt niet mee in de basis (anders schuift het doel mee), wel als actueel.
  assert.equal(u.basis, 46);
  assert.equal(u.basisLabel, '2024 en 2025');
  assert.equal(u.actueel?.jaar, 2026);
  // Een leeg jaar wordt overgeslagen, niet als nul gerekend.
  assert.equal(basisEnActueel(r.slice(0, 3), 2025).basis, 42);
  assert.deepEqual(basisEnActueel([], 2025), { basis: null, basisLabel: '', actueel: null });
});

test('streefwaarden: vasthouden, halverwege, vast en het stoplicht', async () => {
  const { streefwaarde } = await import('./jeugd.ts');
  const hoger = { richting: 'hoger' as const, eenheid: 'pct' as const };
  const lager = { richting: 'lager' as const, eenheid: 'euro' as const };
  // Gunstiger dan de regio: vasthouden op de basis.
  let u = streefwaarde(hoger, { basis: 45.5, referentie: 29, actueel: 46, marge: 3 });
  assert.deepEqual([u.streef, u.regel, u.kleur], [45.5, 'vasthouden', 'pos']);
  u = streefwaarde(hoger, { basis: 45.5, referentie: 29, actueel: 43, marge: 3 });
  assert.equal(u.kleur, 'mid');                       // 2,5 onder de streefwaarde, binnen de marge
  u = streefwaarde(hoger, { basis: 45.5, referentie: 29, actueel: 40, marge: 3 });
  assert.equal(u.kleur, 'neg');
  // Ongunstiger: halverwege, afgerond op hele euro's.
  u = streefwaarde(lager, { basis: 478, referentie: 387, actueel: 478, marge: 25 });
  assert.deepEqual([u.streef, u.regel, u.kleur], [433, 'halverwege', 'neg']);
  u = streefwaarde(lager, { basis: 478, referentie: 387, actueel: 450, marge: 25 });
  assert.equal(u.kleur, 'mid');
  // Ongunstiger, maar binnen de marge (ruis, of het GGD-interval): vasthouden, niet halveren.
  u = streefwaarde({ richting: 'lager', eenheid: 'pct' }, { basis: 14.5, referentie: 14.0, actueel: 14.5, marge: 5.1 });
  assert.deepEqual([u.streef, u.regel, u.kleur], [14.5, 'vasthouden', 'pos']);
  // Precies gelijk aan de vergelijking telt als gunstig: vasthouden.
  assert.equal(streefwaarde(lager, { basis: 10, referentie: 10, actueel: 10, marge: 1 }).regel, 'vasthouden');
  // Geen vergelijking: vasthouden. Geen basis: grijs. Geen actueel cijfer: grijs.
  assert.equal(streefwaarde(lager, { basis: 10, referentie: null, actueel: 9, marge: 1 }).regel, 'vasthouden');
  assert.deepEqual(streefwaarde(lager, { basis: null, referentie: 5, actueel: 9, marge: 1 }).kleur, 'grijs');
  assert.deepEqual(streefwaarde(lager, { basis: 10, referentie: 5, actueel: null, marge: 1 }).kleur, 'grijs');
  // Een vaste waarde van college of raad gaat voor de regel.
  u = streefwaarde(lager, { basis: 478, referentie: 387, actueel: 420, marge: 25, vast: 400 });
  assert.deepEqual([u.streef, u.regel, u.kleur], [400, 'vast', 'mid']);
  // Doel (realisatie 100%): binnen 5 groen, binnen 10 oranje, daarbuiten rood, beide kanten op.
  const doel = { richting: 'doel' as const, doel: 100, eenheid: 'pct' as const };
  assert.equal(streefwaarde(doel, { basis: null, referentie: null, actueel: 96, marge: 5 }).kleur, 'pos');
  assert.equal(streefwaarde(doel, { basis: null, referentie: null, actueel: 108, marge: 5 }).kleur, 'mid');
  assert.equal(streefwaarde(doel, { basis: null, referentie: null, actueel: 129, marge: 5 }).kleur, 'neg');
  assert.equal(streefwaarde(doel, { basis: null, referentie: null, actueel: 88, marge: 5 }).kleur, 'neg');
});

test('mediaanVan: één decimaal, lege cellen tellen niet mee', async () => {
  const { mediaanVan } = await import('./jeugd.ts');
  assert.equal(mediaanVan([2, 1.6, 1.8, 2.9, 1.4, 3]), 1.9);   // Eemland zonder Woudenberg, armoede 2025
  assert.equal(mediaanVan([3, null, 1, undefined, 2]), 2);
  assert.equal(mediaanVan([null]), null);
  assert.equal(mediaanVan([]), null);
});

test('signaalOordeel: richting, marge zonder interval, interval bij een steekproef', async () => {
  const { signaalOordeel, SIGNAAL_RICHTING } = await import('./jeugd.ts');
  // Lager is gunstiger (armoede): 2,4% tegen een regiomediaan van 1,9%.
  assert.equal(signaalOordeel(2.4, 1.9, 'lager'), 'ongunstiger');
  assert.equal(signaalOordeel(1.5, 1.9, 'lager'), 'gunstiger');
  // Binnen 3% van de vergelijking is gelijk; net daarbuiten niet.
  assert.equal(signaalOordeel(103, 100, 'lager'), 'gelijk');
  assert.equal(signaalOordeel(103.5, 100, 'lager'), 'ongunstiger');
  // Hoger is gunstiger (ervaren gezondheid), met interval: de GGD-regio
  // binnen het interval is geen aantoonbaar verschil, ook bij een groot gat.
  assert.equal(signaalOordeel(78, 84, 'hoger', [72, 85]), 'gelijk');
  assert.equal(signaalOordeel(78, 86, 'hoger', [72, 85]), 'ongunstiger');
  assert.equal(signaalOordeel(90, 84, 'hoger', [86, 94]), 'gunstiger');
  // Met interval telt de relatieve marge niet: buiten het interval is buiten.
  assert.equal(signaalOordeel(10.2, 10, 'lager', [10.1, 10.3]), 'ongunstiger');
  // Geen cijfer, geen vergelijking of geen richting: geen oordeel.
  assert.equal(signaalOordeel(null, 2, 'lager'), null);
  assert.equal(signaalOordeel(2, null, 'lager'), null);
  assert.equal(signaalOordeel(2, 1, null), null);
  assert.equal(SIGNAAL_RICHTING.ggd_mentaal, 'hoger');
  assert.equal(SIGNAAL_RICHTING.vsv_aantal, undefined);
});

test('telStreefwaarden: grijs telt niet mee, binnen de marge is niet gehaald en niet mislukt', async () => {
  const { telStreefwaarden } = await import('./jeugd.ts');
  assert.deepEqual(telStreefwaarden(['pos', 'neg', 'mid', 'grijs', 'pos']),
    { gehaald: 2, marge: 1, nietGehaald: 1, metOordeel: 4, zonderOordeel: 1 });
  assert.deepEqual(telStreefwaarden([]),
    { gehaald: 0, marge: 0, nietGehaald: 0, metOordeel: 0, zonderOordeel: 0 });
});
