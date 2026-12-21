// node --test app/src/lib/opvang.test.ts
//
// De rekenregels van de sectie Opvang & nieuwkomers, met de echte cijfers van
// 1 juli 2026 als geval. De rijen staan hier letterlijk en worden niet uit
// data/opvang/ gelezen: deze toets moet draaien zonder netwerk en zonder
// bestandssysteem, en een toets die zijn eigen verwachting uit de data haalt
// toetst niets.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  huisvestingsOordeel, realisatiePct, cumulatief, leeftijdsgroepen,
  magUitsplitsen, perDuizend, laatstePeiling, laatstePunt, beleidVoor,
  provincieRegel, gemeentenInProvincie, verdeelbesluitVoor, UITSLUITING,
  type SpreidingData, type HuisvestingRij, type HuisvestingData, type Peiling, type OekraineCel, type BeleidData, type BeleidItem,
} from './opvang.ts';

/** Een rij bouwen met alleen de velden die het geval nodig heeft. */
const rij = (o: Partial<HuisvestingRij>): HuisvestingRij => {
  const maanden = o.realisatie_maand ?? {};
  const realisatie = o.realisatie_tot_peildatum
    ?? Object.values(maanden).reduce((a, b) => a + b, 0);
  const incl = o.taakstelling_incl ?? 0;
  const saldo = o.saldo ?? realisatie - incl;
  return {
    vorige: { stand_begin: 0, taakstelling: 0, realisatie: 0 },
    stand_begin: 0,
    taakstelling: 0,
    correcties: 0,
    taakstelling_incl: incl,
    realisatie_maand: maanden,
    realisatie_tot_peildatum: realisatie,
    saldo,
    achterstand: Math.max(0, -saldo),
    voorsprong: Math.max(0, saldo),
    ...o,
    taakstelling_incl: incl,
    realisatie_tot_peildatum: realisatie,
    saldo,
  };
};

// Woudenberg, peiling 1 juli 2026, letterlijk uit het BZK-overzicht.
const WOUDENBERG: HuisvestingRij = {
  naam: 'Woudenberg',
  vorige: { stand_begin: -4, taakstelling: 11, realisatie: 11 },
  stand_begin: -4,
  taakstelling: 12,
  correcties: 0,
  taakstelling_incl: 8,
  realisatie_maand: {
    '2026-01': 4, '2026-02': 5, '2026-03': 2, '2026-04': 5, '2026-05': 0, '2026-06': 2,
  },
  realisatie_tot_peildatum: 18,
  saldo: 10,
  achterstand: 0,
  voorsprong: 10,
};

// De provincieregel van Utrecht: hier zijn achterstand en voorsprong sommen
// over gemeenten en dus allebei gevuld.
const UTRECHT: HuisvestingRij = {
  naam: 'Utrecht',
  vorige: { stand_begin: 994, taakstelling: 1015, realisatie: 1274 },
  stand_begin: 735,
  taakstelling: 1171,
  correcties: 0,
  taakstelling_incl: 1906,
  realisatie_maand: {
    '2026-01': 129, '2026-02': 160, '2026-03': 238, '2026-04': 232, '2026-05': 172, '2026-06': 338,
  },
  realisatie_tot_peildatum: 1269,
  saldo: -637,
  achterstand: 707,
  voorsprong: 70,
};

test('Woudenberg staat voor op de taakstelling', () => {
  const o = huisvestingsOordeel(WOUDENBERG);
  assert.equal(o.kleur, 'pos');
  assert.match(o.reden, /10 personen/);
});

test('een gehaalde opgave zonder overschot is ook groen', () => {
  const o = huisvestingsOordeel(rij({ taakstelling_incl: 12, realisatie_tot_peildatum: 12 }));
  assert.equal(o.kleur, 'pos');
  assert.match(o.reden, /precies gehaald/);
});

test('zonder opgave dit halfjaar is er niets te beoordelen', () => {
  // Komt echt voor: een voorsprong die groter is dan de nieuwe taakstelling
  // maakt taakstelling_incl nul of negatief. Rood zou dan onzin zijn.
  for (const incl of [0, -4]) {
    const o = huisvestingsOordeel(rij({ taakstelling_incl: incl, realisatie_tot_peildatum: 0 }));
    assert.equal(o.kleur, 'grijs', `opgave ${incl}`);
    assert.match(o.reden, /Geen opgave/);
  }
});

test('een achterstand van twee personen blijft oranje, ook bij een kleine opgave', () => {
  // De absolute ondergrens. Twee van acht is een kwart plus, dus de
  // percentageregel alleen zou hier rood geven — terwijl het om één woning gaat.
  const o = huisvestingsOordeel(rij({ taakstelling_incl: 8, realisatie_tot_peildatum: 6 }));
  assert.equal(o.kleur, 'mid');
});

test('een achterstand tot een kwart van de opgave is oranje', () => {
  const o = huisvestingsOordeel(rij({ taakstelling_incl: 20, realisatie_tot_peildatum: 16 }));
  assert.equal(o.kleur, 'mid');
  assert.match(o.reden, /4 van de 20/);
});

test('een achterstand boven een kwart is rood, ook bij kleine aantallen', () => {
  // Vier van twaalf: boven de absolute ondergrens én boven een kwart.
  const o = huisvestingsOordeel(rij({ taakstelling_incl: 12, realisatie_tot_peildatum: 8 }));
  assert.equal(o.kleur, 'neg');
});

test('een grote achterstand is rood', () => {
  const o = huisvestingsOordeel(rij({ taakstelling_incl: 100, realisatie_tot_peildatum: 60 }));
  assert.equal(o.kleur, 'neg');
  assert.match(o.reden, /40 van de 100/);
});

test('het oordeel leunt niet op het tempo binnen het halfjaar', () => {
  // Twee gemeenten met dezelfde stand, de een gelijkmatig en de ander met
  // alles in de laatste maand. Een pro-rata-oordeel zou die twee verschillend
  // beoordelen; dat doen we bewust niet.
  const gelijkmatig = rij({
    taakstelling_incl: 6,
    realisatie_maand: { '2026-01': 1, '2026-02': 1, '2026-03': 1, '2026-04': 1, '2026-05': 1, '2026-06': 1 },
  });
  const laat = rij({
    taakstelling_incl: 6,
    realisatie_maand: { '2026-01': 0, '2026-02': 0, '2026-03': 0, '2026-04': 0, '2026-05': 0, '2026-06': 6 },
  });
  assert.equal(huisvestingsOordeel(gelijkmatig).kleur, huisvestingsOordeel(laat).kleur);
});

test('de provincieregel draagt achterstand en voorsprong naast elkaar', () => {
  // Dat is geen fout maar de aard van een som: 707 − 70 = 637, en het saldo
  // is −637. Uit het saldo alleen zijn die twee getallen niet te herleiden.
  assert.equal(UTRECHT.achterstand - UTRECHT.voorsprong, -UTRECHT.saldo);
  assert.equal(huisvestingsOordeel(UTRECHT).kleur, 'neg');
});

test('realisatiePct rekent alleen bij een echte opgave', () => {
  assert.equal(realisatiePct(WOUDENBERG), 225);
  for (const incl of [0, -4]) {
    assert.equal(realisatiePct(rij({ taakstelling_incl: incl, realisatie_tot_peildatum: 3 })), null);
  }
});

test('cumulatief telt op tot de stand op de peildatum', () => {
  const reeks = cumulatief(WOUDENBERG);
  assert.equal(reeks.length, 6);
  assert.equal(reeks[0].maand, '2026-01');
  assert.equal(reeks.at(-1)!.tot, WOUDENBERG.realisatie_tot_peildatum);
  assert.equal(reeks.reduce((s, r) => s + r.aantal, 0), 18);
});

test('cumulatief sorteert de maanden, ook als de sleutels door de war staan', () => {
  const r = rij({
    taakstelling_incl: 3,
    realisatie_maand: { '2026-03': 1, '2026-01': 1, '2026-02': 1 },
  });
  assert.deepEqual(cumulatief(r).map((x) => x.maand), ['2026-01', '2026-02', '2026-03']);
});

// Woudenberg, CBS-peiling 1 november 2025.
const CEL: OekraineCel = {
  totaal: 241,
  leeftijd: {
    '0 tot 4 jaar': 8, '4 tot 12 jaar': 32, '12 tot 18 jaar': 36, '18 tot 25 jaar': 28,
    '25 tot 45 jaar': 79, '45 tot 65 jaar': 45, '65 jaar of ouder': 13,
  },
  adresbewoning: { zelfstandig: 37, inwonend: 0, overig: 204 },
  huisvesting: { voorheen_onbewoond: 129, voorheen_bewoond: 112 },
};

test('de zeven leeftijdsgroepen worden drie, zonder personen te verliezen', () => {
  const g = leeftijdsgroepen(CEL);
  assert.equal(g.length, 3);
  assert.deepEqual(g.map((x) => x.label), ['tot 18 jaar', '18 tot 65 jaar', '65 jaar en ouder']);
  assert.deepEqual(g.map((x) => x.aantal), [76, 152, 13]);
  assert.equal(g.reduce((s, x) => s + x.aantal, 0), CEL.totaal);
});

test('een ontbrekende leeftijdsgroep wordt nul en geen gat', () => {
  const kaal: OekraineCel = { ...CEL, totaal: 8, leeftijd: { '25 tot 45 jaar': 8 } };
  const g = leeftijdsgroepen(kaal);
  assert.deepEqual(g.map((x) => x.aantal), [0, 8, 0]);
});

test('kleine aantallen worden niet uitgesplitst', () => {
  assert.equal(magUitsplitsen(CEL), true);
  assert.equal(magUitsplitsen({ totaal: 8 }), false);
  assert.equal(magUitsplitsen({ totaal: 10 }), true);
  // De grens is instelbaar, want het databestand draagt hem mee.
  assert.equal(magUitsplitsen({ totaal: 12 }, 20), false);
});

test('perDuizend komt uit op wat het CBS zelf publiceert', () => {
  assert.equal(perDuizend(241, 15071), 16.0);
  assert.equal(perDuizend(130140, 18131719), 7.2);
  assert.equal(perDuizend(5, 0), null);
});

test('laatstePeiling kijkt naar de datum en niet naar de plek in de rij', () => {
  const p = [{ peildatum: '2026-07-01' }, { peildatum: '2026-01-01' }];
  assert.equal(laatstePeiling(p)!.peildatum, '2026-07-01');
  assert.equal(laatstePeiling([...p].reverse())!.peildatum, '2026-07-01');
  assert.equal(laatstePeiling([]), null);
  assert.equal(laatstePeiling(undefined), null);
});

test('laatstePunt kiest de jongste meting uit de landelijke reeks', () => {
  const reeks = [
    { datum: '2026-05-31', ingeschreven: 137580, bedden_in_gebruik: 97570, bedden_beschikbaar: 97740 },
    { datum: '2026-06-30', ingeschreven: 138890, bedden_in_gebruik: 96910, bedden_beschikbaar: 97120 },
    { datum: '2026-04-30', ingeschreven: 136480, bedden_in_gebruik: 95800, bedden_beschikbaar: 95960 },
  ];
  assert.equal(laatstePunt(reeks)!.datum, '2026-06-30');
  assert.equal(laatstePunt([]), null);
});

// ── Beleidstijdlijn per gemeente ─────────────────────────────────────────
// Het verdeelbesluit dat de opgave van Woudenberg op nul zette, stond tot
// 28-11-2026 bij elke gemeente op de pagina Asielopvang. De regel: een item
// verschijnt alleen bij een gemeente die het noemt, of bij alle als het '*'
// draagt; zonder lijst nergens.
const item = (id: string, gemeenten?: string[]): BeleidItem => ({
  id, datum: '2026-01-01', titel: id, spoor: 'rijk', status: 'vastgesteld',
  samenvatting: 'x', bron: 'x', controle: 'brontekst', ...(gemeenten ? { gemeenten } : {}),
});
const tijdlijn = (): BeleidData => ({
  metadata: { gegenereerd_op: '2026-01-01', bron: 'x', toelichting: 'x' },
  items: [item('alle', ['*']), item('alleen-woudenberg', ['woudenberg']), item('zonder-lijst'),
    item('lege-lijst', []), item('twee', ['baarn', 'soest'])],
});
const ids = (d: BeleidData) => d.items.map((i) => i.id);

test('beleidVoor: een gemeente ziet de landelijke items en die over haarzelf', () => {
  assert.deepEqual(ids(beleidVoor(tijdlijn(), 'woudenberg')), ['alle', 'alleen-woudenberg']);
  assert.deepEqual(ids(beleidVoor(tijdlijn(), 'baarn')), ['alle', 'twee']);
});

test('beleidVoor: een besluit over Woudenberg komt niet bij Baarn', () => {
  assert.ok(!ids(beleidVoor(tijdlijn(), 'baarn')).includes('alleen-woudenberg'));
});

test('beleidVoor: zonder lijst of met een lege lijst nergens, ook niet bij Woudenberg', () => {
  for (const slug of ['woudenberg', 'baarn', 'soest']) {
    const uit = ids(beleidVoor(tijdlijn(), slug));
    assert.ok(!uit.includes('zonder-lijst') && !uit.includes('lege-lijst'), slug);
  }
});

test('beleidVoor: zonder gekozen gemeente een lege tijdlijn', () => {
  assert.deepEqual(ids(beleidVoor(tijdlijn(), '')), []);
});

test('beleidVoor: de gecachete data blijft ongemoeid', () => {
  const d = tijdlijn();
  beleidVoor(d, 'baarn');
  assert.equal(d.items.length, 5);
});

// Sinds Kaag en Braassem (Zuid-Holland) leest de pijplijn meer provincies uit
// één publicatie. De provincieregel bij een gemeente is die van háár
// provincie, nooit die van een andere; de oude vorm (één provincie) blijft werken.
test('provincieRegel kiest de provincie van de gemeente', () => {
  const ut = rij({ taakstelling_incl: 1906, realisatie_tot_peildatum: 1269 });
  const zh = rij({ taakstelling_incl: 4768, realisatie_tot_peildatum: 3297 });
  const wb = { ...rij({ taakstelling_incl: 8 }), provincie: 'Utrecht' };
  const kb = { ...rij({ taakstelling_incl: 57 }), provincie: 'Zuid-Holland' };
  const p = { peildatum: '2026-07-01', periode: { label: '2026-I', maanden: [] },
    publicatie: { titel: '', url: '', datum: '' },
    provincies: { Utrecht: ut, 'Zuid-Holland': zh },
    gemeenten: { woudenberg: wb, 'kaag-en-braassem': kb } } as Peiling;
  assert.equal(provincieRegel(null, p, kb)?.naam, 'Zuid-Holland');
  assert.equal(provincieRegel(null, p, kb)?.rij.taakstelling_incl, 4768);
  assert.equal(provincieRegel(null, p, wb)?.rij.taakstelling_incl, 1906);
  assert.equal(provincieRegel(null, p, { ...kb, provincie: undefined }), null);
  assert.equal(gemeentenInProvincie(p, 'Zuid-Holland'), 1);
  const oud = { ...p, provincies: undefined, provincie: ut } as Peiling;
  const data = { metadata: { provincie: 'Utrecht' } } as unknown as HuisvestingData;
  assert.deepEqual(provincieRegel(data, oud, wb), { naam: 'Utrecht', rij: ut });
  assert.equal(gemeentenInProvincie(oud, 'Utrecht'), 2);
});

// ── Verdeelbesluit ─────────────────────────────────────────────────────────
// Letterlijk uit het Verdeelbesluit Provincie Utrecht 2026 (nr. 8305083),
// ingekort tot drie gemeenten.
const VERDEEL = {
  verdeelbesluiten: {
    utrecht: {
      titel: 'Verdeelbesluit Provincie Utrecht 2026', nummer: '8305083', datum: '2026-12-16',
      status: 'vastgesteld', provincie: 'Utrecht', uiterlijk: '2027-07-01', url: '',
      opgave: { regulier: 7060, amv: 482, totaal: 7542 },
      uit_verslag: { regulier: 4791, amv: 376 }, restopgave: { regulier: 2269, amv: 106 },
      uitgesloten: { indicatieve_verdeling: ['baarn'], historisch_asiel: [], historisch_oekraine: ['woudenberg'] },
      gemeenten: {
        woudenberg: { naam: 'Woudenberg', regulier: 0, amv: 0, totaal: 0, uitgesloten: ['historisch_oekraine'] },
        baarn: { naam: 'Baarn', regulier: 62, amv: 90, totaal: 152, uitgesloten: ['indicatieve_verdeling'] },
        amersfoort: { naam: 'Amersfoort', regulier: 769, amv: 80, totaal: 849, restopgave: ['regulier'] },
      },
    },
  },
} as unknown as SpreidingData;

test('verdeelbesluitVoor: een Utrechtse gemeente krijgt haar eigen regel', () => {
  const r = verdeelbesluitVoor(VERDEEL, 'baarn');
  assert.equal(r?.besluit.nummer, '8305083');
  assert.deepEqual([r?.eigen.regulier, r?.eigen.amv, r?.eigen.totaal], [62, 90, 152]);
});

test('verdeelbesluitVoor: nul is een vastgestelde opgave, geen ontbrekende', () => {
  const r = verdeelbesluitVoor(VERDEEL, 'woudenberg');
  assert.ok(r, 'Woudenberg staat in het besluit, ook met nul plaatsen');
  assert.equal(r.eigen.totaal, 0);
  assert.deepEqual(r.eigen.uitgesloten, ['historisch_oekraine']);
});

test('verdeelbesluitVoor: een gemeente buiten elk besluit houdt de indicatieve verdeling', () => {
  assert.equal(verdeelbesluitVoor(VERDEEL, 'kaag-en-braassem'), null);
  assert.equal(verdeelbesluitVoor(VERDEEL, ''), null);
  assert.equal(verdeelbesluitVoor({} as SpreidingData, 'baarn'), null);
  assert.equal(verdeelbesluitVoor(null, 'baarn'), null);
});

test('in het verdeelbesluit telt amv op tot het totaal', () => {
  for (const g of Object.values(VERDEEL.verdeelbesluiten!.utrecht.gemeenten)) {
    assert.equal(g.regulier + g.amv, g.totaal, g.naam);
  }
});

test('elke reden van uitsluiting heeft een leesbare tekst', () => {
  for (const r of ['indicatieve_verdeling', 'historisch_asiel', 'historisch_oekraine'] as const) {
    assert.ok(UITSLUITING[r].length > 20, r);
  }
});
