// node --test app/src/lib/buren.test.ts
//
// De rekenregels van "Naast vergelijkbare gemeenten". De verwachtingen staan
// hier letterlijk: een toets die zijn uitkomst uit data/iv3/ haalt, toetst
// niets.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  groepVan, kiesBuren, peiljaar, reeksen, mediaan, gemiddeldNetto, signaal, vergelijk,
  vergelijkingsjaren, heeftJaren, signaalLabel, verspreid, perCategorie, perSoort, soortRijen, soortVan, type Iv3Categorie,
} from './buren.ts';
import type { Iv3Gemeente, Iv3GemeenteInfo, Iv3Index } from './iv3.ts';

const tv = {
  hoofdgroepen: { '0': 'Bestuur en ondersteuning', '2': 'Verkeer', '6': 'Sociaal domein', '8': 'Volkshuisvesting' },
  taakvelden: {
    '0.1': { naam: 'Bestuur', hoofdgroep: '0' },
    '0.4': { naam: 'Overhead', hoofdgroep: '0' },
    '0.7': { naam: 'Algemene uitkering', hoofdgroep: '0' },
    '0.10': { naam: 'Mutaties reserves', hoofdgroep: '0' },
    '2.1': { naam: 'Verkeer en vervoer', hoofdgroep: '2' },
    '6.72': { naam: 'Maatwerkdienstverlening 18-', hoofdgroep: '6' },
    '6.72b': { naam: 'Jeugdhulp behandeling', hoofdgroep: '6', ouder: '6.72' },
    '8.2': { naam: 'Grondexploitatie', hoofdgroep: '8' },
  },
};

const info = (code: string, naam: string, inw: number, extra: Partial<Iv3GemeenteInfo> = {}): Iv3GemeenteInfo => ({
  code, naam, provincie: 'Utrecht', jaren: [2023, 2024],
  inwoners: { '2023': inw, '2024': inw, '2025': inw }, inwoners_geschat: ['2025'],
  bestand: `gemeente/${code}.json`, ...extra,
});

test('hoofdgroep 0 splitst in organisatie en dekking; sub-taakvelden volgen hun ouder', () => {
  assert.equal(groepVan('0.1', tv), 'org');
  assert.equal(groepVan('0.4', tv), 'org');
  assert.equal(groepVan('0.7', tv), 'dekking');
  assert.equal(groepVan('0.10', tv), 'dekking');
  assert.equal(groepVan('6.72b', tv), '6');
  assert.equal(groepVan('2.1', tv), '2');
});

test('buren op omvang: 0,6 tot 1,4 keer het gemeten inwonertal, zonder opgeheven gemeenten', () => {
  const eigen = info('GM0351', 'Woudenberg', 14760);
  const index = { gemeenten: [
    eigen,
    info('GM0331', 'Lopik', 14800),
    info('GM0339', 'Renswoude', 5782),          // te klein
    info('GM0340', 'Rhenen', 20235),            // net binnen 1,4 × 14760 = 20664
    info('GM0307', 'Amersfoort', 161852),       // te groot
    info('GM0620', 'Vianen', 14000, { opgevolgd_door: 'GM1961' }),
  ] } as unknown as Iv3Index;
  assert.equal(peiljaar(eigen), 2024, 'een doorgetrokken inwonertal is geen peiljaar');
  const k = kiesBuren(index, eigen);
  assert.deepEqual(k.buren.map((g) => g.naam), ['Lopik', 'Rhenen']);
  assert.equal(k.bron, 'omvang');
  assert.equal(k.inwoners, 14760);
});

test('een vaste lijst wint, en een onbekende naam wordt gemeld in plaats van genegeerd', () => {
  const eigen = info('GM0351', 'Woudenberg', 14760);
  const index = { gemeenten: [eigen, info('GM0331', 'Lopik', 14800), info('GM0339', 'Renswoude', 5782)] } as unknown as Iv3Index;
  const k = kiesBuren(index, eigen, ['renswoude', 'Lopik', 'Atlantis']);
  assert.deepEqual(k.buren.map((g) => g.naam), ['Renswoude', 'Lopik']);
  assert.deepEqual(k.onbekend, ['Atlantis']);
  assert.equal(k.bron, 'vast');
});

test('buren op stedelijkheid: dezelfde klasse, met of zonder omvangsgrens; de vaste lijst telt dan niet', () => {
  const k3 = { stedelijkheid: { klasse: 3, oad: 1100 } };
  const eigen = info('GM0351', 'Woudenberg', 14760, k3);
  const index = { gemeenten: [
    eigen,
    info('GM0327', 'Leusden', 30000, k3),                                    // zelfde klasse, te groot
    info('GM0313', 'Bunschoten', 22000, k3),                                 // zelfde klasse, te groot (1,4 × 14760 = 20664)
    info('GM1904', 'Wijk bij Duurstede', 20000, k3),                         // zelfde klasse en omvang
    info('GM0331', 'Lopik', 14800, { stedelijkheid: { klasse: 5, oad: 300 } }), // andere klasse
    info('GM0339', 'Renswoude', 5782),                                       // geen klasse
    info('GM0620', 'Vianen', 14000, { opgevolgd_door: 'GM1961', ...k3 }),     // opgeheven
  ] } as unknown as Iv3Index;
  const s = kiesBuren(index, eigen, ['Lopik'], 'stedelijk');
  assert.deepEqual(s.buren.map((g) => g.naam), ['Bunschoten', 'Leusden', 'Wijk bij Duurstede']);
  assert.equal(s.bron, 'stedelijk');
  assert.equal(s.klasse, 3);
  const b = kiesBuren(index, eigen, null, 'omvang-stedelijk');
  assert.deepEqual(b.buren.map((g) => g.naam), ['Wijk bij Duurstede']);
  assert.equal(b.bron, 'omvang-stedelijk');
  assert.deepEqual(kiesBuren(index, eigen, ['Lopik']).buren.map((g) => g.naam), ['Lopik'], 'op omvang wint de vaste lijst nog steeds');
});

test('zonder eigen stedelijkheidsklasse geen buren op klasse, ook niet stil op omvang', () => {
  const eigen = info('GM0351', 'Woudenberg', 14760);
  const index = { gemeenten: [eigen, info('GM0331', 'Lopik', 14800, { stedelijkheid: { klasse: 3, oad: 1100 } })] } as unknown as Iv3Index;
  const k = kiesBuren(index, eigen, null, 'stedelijk');
  assert.deepEqual(k.buren, []);
  assert.equal(k.klasse, null);
});

const gem = (jaren: Record<string, Record<string, { l: number; b: number }>>): Iv3Gemeente => ({
  jaren: Object.fromEntries(Object.entries(jaren).map(([j, t]) => [j, { jaarrekening: { taakvelden: t } }])),
} as unknown as Iv3Gemeente);

test('netto per inwoner per groep: lasten min baten, per jaar met het inwonertal van dat jaar', () => {
  const g = gem({
    '2023': { '0.4': { l: 5000, b: 200 }, '8.2': { l: 9000, b: 9500 }, '6.72': { l: 1000, b: 0 }, '6.72b': { l: 500, b: 0 } },
    '2024': { '0.4': { l: 5600, b: 0 }, '8.2': { l: 100, b: 0 } },
  });
  const i = info('GM0351', 'Woudenberg', 10000);
  const r = reeksen(g, i, [2023, 2024], tv, (c) => groepVan(c, tv));
  assert.deepEqual(r.org['2023'], { l: 500, b: 20, n: 480 });
  assert.equal(r['8']['2023'].n, -50, 'een grondverkoop is netto een opbrengst');
  assert.equal(r['6']['2023'].n, 150, 'ouder en kind tellen samen');
  assert.equal(gemiddeldNetto(r, 'org', [2023, 2024]), 520);
  assert.equal(gemiddeldNetto(r, '6', [2023, 2024]), 75, 'een jaar zonder boeking telt als nul');
  assert.deepEqual(vergelijkingsjaren(g, 1), [2024]);
  assert.equal(heeftJaren(g, [2023, 2024]), true);
  assert.equal(heeftJaren(g, [2022, 2023]), false);
});

test('mediaan: oneven het middelste, even het afgeronde gemiddelde van de twee', () => {
  assert.equal(mediaan([5, 1, 3]), 3);
  assert.equal(mediaan([1, 2, 3, 6]), 3);
  assert.equal(mediaan([]), null);
});

test('signalen: buiten de spreiding, afwijkend, wisselend en binnen', () => {
  const buren = [456, 473, 385, 442, 501, 456, 571];
  // Overhead Woudenberg: lager dan alle buren en ruim boven de drempel.
  assert.equal(signaal(334, buren, [312, 315, 344, 367], [450, 455, 460, 465]), 'buiten');
  // Binnen de spreiding, maar meer dan een vijfde onder de mediaan.
  assert.equal(signaal(100, [80, 130, 140, 160, 170], [100, 100], [140, 140]), 'afwijkend');
  // Klein verschil: geen signaal.
  assert.equal(signaal(91, [88, 95, 65, 90, 75, 105, 105], [90, 92], [90, 90]), 'binnen');
  // Grondexploitatie: het ene jaar ver boven, het andere ver onder de buren.
  assert.equal(signaal(5, [88, 148, 76, 74, 23, -130, -272], [120, -110], [60, 70]), 'wisselend');
  // Een uitschieter onder de drempel telt niet als wisseling.
  assert.equal(signaal(334, buren, [440, 340], [450, 455]), 'buiten');
});

test('vergelijk levert per groep eigen, mediaan, spreiding, verschil en signaal', () => {
  const eigen = { org: { '2023': { n: 300, l: 0, b: 0 }, '2024': { n: 340, l: 0, b: 0 } } };
  const buren = {
    A: { org: { '2023': { n: 450, l: 0, b: 0 }, '2024': { n: 470, l: 0, b: 0 } } },
    B: { org: { '2023': { n: 500, l: 0, b: 0 }, '2024': { n: 520, l: 0, b: 0 } } },
    C: { org: { '2023': { n: 420, l: 0, b: 0 }, '2024': { n: 440, l: 0, b: 0 } } },
  };
  const [r] = vergelijk([{ sleutel: 'org', naam: 'Bestuur en organisatie' }], eigen, buren, [2023, 2024]);
  assert.equal(r.eigen, 320);
  assert.deepEqual(r.buren, { A: 460, B: 510, C: 430 });
  assert.equal(r.mediaan, 460);
  assert.equal(r.min, 430);
  assert.equal(r.max, 510);
  assert.equal(r.verschil, -140);
  assert.equal(r.signaal, 'buiten');
});

test('kostensoorten: baten tellen negatief, gemiddeld over de jaren', () => {
  const c = {
    jaren: {
      '2023': { jaarrekening: { '0.4': { 'L1.1': 3000, 'L3.4.1': 400, 'B3.8': 100 }, '2.1': { 'L5.1': 50 } } },
      '2024': { jaarrekening: { '0.4': { 'L1.1': 3200, 'L3.4.1': 600 } } },
    },
  } as unknown as Iv3Categorie;
  const i = info('GM0351', 'Woudenberg', 10000);
  const e = perCategorie(c, i, [2023, 2024], (code) => code === '0.4');
  assert.deepEqual(e, { 'L1.1': 310, 'L3.4.1': 50, 'B3.8': -5 });
});

test('soorten: elke categorie in precies één soort, en de totaalrij is het netto bedrag', () => {
  assert.equal(soortVan('L1.1'), 'personeel');
  assert.equal(soortVan('L3.5.1'), 'inhuur');
  assert.equal(soortVan('L4.3.2'), 'samenwerking', 'betalen aan een andere gemeente');
  assert.equal(soortVan('L4.3.3'), 'samenwerking', 'betalen aan een gemeenschappelijke regeling');
  assert.equal(soortVan('L4.4.3'), 'samenwerking');
  assert.equal(soortVan('L4.3.8'), 'overdrachten');
  assert.equal(soortVan('L4.2'), 'overdrachten');
  assert.equal(soortVan('L3.4.1'), 'zorg');
  assert.equal(soortVan('L3.8'), 'goederen');
  assert.equal(soortVan('L2.1'), 'goederen');
  assert.equal(soortVan('L7.3'), 'kapitaal');
  assert.equal(soortVan('L7.5'), 'verrekening');
  assert.equal(soortVan('B4.3.1'), 'overheid');
  assert.equal(soortVan('B3.7'), 'eigenbaten');
  // Woudenberg heeft personeel in dienst, Oudewater betaalt een andere gemeente.
  const wb = perSoort({ 'L1.1': 209, 'L3.5.1': 37, 'L3.8': 100, 'B3.8': -3 });
  const rijen = soortRijen(wb, {
    Oudewater: perSoort({ 'L1.1': 13, 'L4.3.2': 630, 'L7.5': -157 }),
    Lopik: perSoort({ 'L1.1': 252, 'L3.8': 185 }),
  });
  assert.deepEqual(rijen.map((r) => r.id), ['personeel', 'inhuur', 'samenwerking', 'goederen', 'verrekening', 'eigenbaten', 'totaal']);
  const totaal = rijen.at(-1)!;
  assert.equal(totaal.eigen, 343);
  assert.deepEqual(totaal.buren, { Oudewater: 486, Lopik: 437 });
  assert.equal(rijen[2].buren.Oudewater, 630);
  assert.equal(rijen[2].eigen, 0);
});

test('labels dragen de richting, en zeggen niets over goed of fout', () => {
  assert.equal(signaalLabel('buiten', -116), 'Lager dan alle buren');
  assert.equal(signaalLabel('buiten', 40), 'Hoger dan alle buren');
  assert.equal(signaalLabel('afwijkend', -52), 'Duidelijk lager');
  assert.equal(signaalLabel('afwijkend', 25), 'Duidelijk hoger');
  assert.equal(signaalLabel('binnen', -3), 'Vergelijkbaar');
  assert.equal(signaalLabel('wisselend', -78), 'Wisselt per jaar');
  assert.equal(signaalLabel('buiten', -57, 'regio'), 'Lager dan de hele regio');
  assert.equal(signaalLabel('afwijkend', -47, 'regio'), 'Duidelijk lager');
});

test('een groepsverschil dat over taakvelden verspreid zit krijgt uitleg; anders niet', () => {
  const rij = (sleutel: string, verschil: number, s: 'buiten' | 'afwijkend' | 'binnen') =>
    ({ sleutel, naam: sleutel, verschil, signaal: s }) as unknown as Parameters<typeof verspreid>[0];
  // Volksgezondheid en milieu, Woudenberg 2022-2025.
  const groep = rij('7', 33, 'afwijkend');
  const tv = [rij('7.1 Volksgezondheid', 12, 'binnen'), rij('7.2 Riolering', 13, 'binnen'),
    rij('7.3 Afval', -6, 'binnen'), rij('7.4 Milieubeheer', 6, 'binnen'), rij('7.5 Begraafplaatsen', -2, 'binnen')];
  const v = verspreid(groep, tv)!;
  assert.deepEqual(v.bijdragen.map((b) => [b.sleutel, b.verschil]),
    [['7.2 Riolering', 13], ['7.1 Volksgezondheid', 12], ['7.4 Milieubeheer', 6]]);
  assert.equal(v.somVerschillen, 23);
  assert.equal(v.groepsverschil, 33);
  // Heeft een taakveld zelf een label, dan is er niets te verklaren.
  assert.equal(verspreid(groep, [...tv.slice(1), rij('7.1', 30, 'afwijkend')]), null);
  // Een groep zonder label ook niet.
  assert.equal(verspreid(rij('1', 2, 'binnen'), tv), null);
});
