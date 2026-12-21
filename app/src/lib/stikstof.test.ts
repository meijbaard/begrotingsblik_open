// node --test app/src/lib/stikstof.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { bronnenVoorProvincie,
  overschrijding, klasse, reeksSegmenten, mengtVersies, trend,
  herkomstAandelen, mol, molFijn, pct, pctVerschil, puntInGeometrie, type Reekspunt,
  stelGebiedsprocesSamen, stelBeleidSamen, krwGoedTelling, landbouwStructuur,
  type GebiedsprocesProvinciaal, type GebiedsprocesGemeente, type BeleidData, type BeleidGemeente,
} from './stikstof.ts';

const punt = (jaar: number, waarde: number, versie = 'M25', prognose = false): Reekspunt =>
  ({ jaar, waarde, versie, ...(prognose ? { prognose: true } : {}) });

test('overschrijding is het verschil met de KDW, met teken', () => {
  assert.equal(overschrijding(1600, 1400), 200);
  assert.equal(overschrijding(1200, 1400), -200);
  assert.equal(overschrijding(1400, 1400), 0);
});

test('klasse weegt de overschrijding tegen de KDW zelf', () => {
  // Dezelfde 500 mol overschrijding valt anders uit bij een gevoelig
  // habitattype (lage KDW) dan bij een robuust type.
  assert.equal(klasse(900, 400), 'sterk');   // +125%
  assert.equal(klasse(2900, 2400), 'licht'); // +21%
  assert.equal(klasse(1400, 1400), 'onder'); // precies op de KDW telt niet als overschrijding
  assert.equal(klasse(1700, 1400), 'licht'); // +21%
  assert.equal(klasse(1850, 1400), 'matig'); // +32%
  assert.equal(klasse(2200, 1400), 'sterk'); // +57%
});

test('klasse geeft onbekend bij onbruikbare invoer in plaats van een oordeel', () => {
  assert.equal(klasse(null, 1400), 'onbekend');
  assert.equal(klasse(1600, null), 'onbekend');
  assert.equal(klasse(1600, 0), 'onbekend');      // deling door nul
  assert.equal(klasse(1600, -100), 'onbekend');
  assert.equal(klasse(NaN, 1400), 'onbekend');
  assert.equal(klasse(1600, undefined), 'onbekend');
});

test('reeksSegmenten knipt op de modelversie en sorteert op jaar', () => {
  const reeks = [punt(2021, 1700, 'M22'), punt(2019, 1800, 'M22'), punt(2023, 1500, 'M25'), punt(2022, 1600, 'M25')];
  const s = reeksSegmenten(reeks);
  assert.equal(s.length, 2);
  assert.deepEqual(s[0].map((p) => p.jaar), [2019, 2021]);
  assert.deepEqual(s[1].map((p) => p.jaar), [2022, 2023]);
});

test('reeksSegmenten houdt vervlochten versies als hele lijnen bij elkaar', () => {
  // Het echte geval: de historie (s20) dekt 2020 en 2023, de monitor (M25)
  // dekt 2023 ook. Gesorteerd op jaar staat M25 tússen de twee s20-punten in;
  // knippen op versie-wissels brak de s20-lijn dan in twee losse punten met
  // een dubbele legenda-ingang.
  const s = reeksSegmenten([
    punt(2020, 1700, 'dashboard-s20'), punt(2023, 1538, 'dashboard-s20'),
    punt(2023, 1657, 'M25'),
    punt(2025, 1500, 'dashboard-s22', true), punt(2030, 1400, 'dashboard-s22', true),
  ]);
  assert.equal(s.length, 3);
  assert.deepEqual(s.map((seg) => seg[0].versie), ['dashboard-s20', 'M25', 'dashboard-s22']);
  assert.deepEqual(s[0].map((p) => p.jaar), [2020, 2023]);
});

test('reeksSegmenten laat één versie ongemoeid', () => {
  const s = reeksSegmenten([punt(2019, 1800), punt(2020, 1750), punt(2021, 1700)]);
  assert.equal(s.length, 1);
  assert.equal(s[0].length, 3);
});

test('mengtVersies herkent een modelbreuk', () => {
  assert.equal(mengtVersies([punt(2019, 1800, 'M22'), punt(2023, 1500, 'M25')]), true);
  assert.equal(mengtVersies([punt(2019, 1800), punt(2023, 1500)]), false);
  assert.equal(mengtVersies([]), false);
});

test('trend rekent alleen binnen één modelversie', () => {
  // De M22-reeks is de langste; de M25-punten horen er niet bij opgeteld te
  // worden, anders wordt een modelwijziging als daling gepresenteerd.
  const t = trend([
    punt(2019, 2000, 'M22'), punt(2020, 1900, 'M22'), punt(2021, 1800, 'M22'),
    punt(2022, 1400, 'M25'), punt(2023, 1350, 'M25'),
  ])!;
  assert.equal(t.versie, 'M22');
  assert.equal(t.vanJaar, 2019);
  assert.equal(t.totJaar, 2021);
  assert.equal(t.verschil, -200);
  assert.equal(t.pct, -0.1);
});

test('trend negeert prognosejaren', () => {
  const t = trend([punt(2019, 2000), punt(2023, 1800), punt(2035, 1000, 'M25', true)])!;
  assert.equal(t.totJaar, 2023);
  assert.equal(t.verschil, -200);
});

test('trend levert niets bij te weinig vergelijkbare punten', () => {
  assert.equal(trend([]), null);
  assert.equal(trend([punt(2023, 1500)]), null);
  // Twee punten, twee versies: geen enkel segment heeft er twee.
  assert.equal(trend([punt(2019, 1800, 'M22'), punt(2023, 1500, 'M25')]), null);
  // Alleen prognoses telt niet als ontwikkeling.
  assert.equal(trend([punt(2030, 1200, 'M25', true), punt(2035, 1000, 'M25', true)]), null);
});

test('herkomstAandelen sorteert aflopend en telt op tot 1', () => {
  const a = herkomstAandelen({ landbouw: 600, wegverkeer: 200, buitenland: 150, industrie: 50 });
  assert.deepEqual(a.map((x) => x.sector), ['landbouw', 'wegverkeer', 'buitenland', 'industrie']);
  assert.equal(a[0].aandeel, 0.6);
  assert.equal(a.reduce((s, x) => s + x.aandeel, 0), 1);
});

test('herkomstAandelen valt niet om zonder data of bij een som van nul', () => {
  assert.deepEqual(herkomstAandelen(undefined), []);
  assert.deepEqual(herkomstAandelen({}), []);
  assert.deepEqual(herkomstAandelen({ landbouw: 0, verkeer: 0 }),
    [{ sector: 'landbouw', waarde: 0, aandeel: 0 }, { sector: 'verkeer', waarde: 0, aandeel: 0 }]);
});

test('molFijn houdt kleine bijdragen zichtbaar', () => {
  // Buitenlandse bijdragen zijn klein; op hele mol afronden maakt van 0,4
  // een 0 en dus van "weinig" een "niets".
  assert.equal(molFijn(0.4), '0,4');
  assert.equal(molFijn(6.9), '6,9');
  assert.equal(molFijn(11.85), '11,9');
  // Boven de honderd is een decimaal weer valse precisie.
  assert.equal(molFijn(1523.7), '1.524');
  assert.equal(molFijn(null), '–');
  assert.equal(molFijn(NaN), '–');
});

test('opmaak toont geen valse precisie en geen lege cel', () => {
  assert.equal(mol(1523.7), '1.524');
  assert.equal(mol(null), '–');
  assert.equal(mol(NaN), '–');
  assert.equal(pct(0.213, 1), '21,3%');
  assert.equal(pct(undefined), '–');
  assert.equal(pctVerschil(0.1), '+10%');
  assert.equal(pctVerschil(-0.1), '-10%');
});

test('puntInGeometrie: binnen, buiten, in een gat en in een multipolygoon', () => {
  const vierkant = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]];
  const gat = [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]];
  const poly = { type: 'Polygon', coordinates: [vierkant, gat] };
  assert.equal(puntInGeometrie(2, 2, poly), true);
  assert.equal(puntInGeometrie(5, 5, poly), false, 'in het gat');
  assert.equal(puntInGeometrie(12, 2, poly), false);
  const multi = { type: 'MultiPolygon', coordinates: [[vierkant], [[[20, 20], [30, 20], [30, 30], [20, 20]]]] };
  assert.equal(puntInGeometrie(28, 22, multi), true);
  assert.equal(puntInGeometrie(5, 5, { type: 'Point', coordinates: [5, 5] }), false);
  assert.equal(puntInGeometrie(5, 5, null), false);
});

// ── Provinciaal deel en gemeentedeel ──────────────────────────────────────
// Tot 28-11-2026 stond 'In Woudenberg ligt geen stikstofzone' in het gedeelde
// gebiedsproces.json, en zag elke gemeente met de sectie dat onder 'Samengesteld
// door de gemeente <X>'. De regel nu: zonder eigen deel alleen het provinciale,
// en dan geen gebied, geen economie en geen 'eigen'.
const meta = { gegenereerd_op: '2026-11-28', bron: 'x', toelichting: 'x' };
const prov = (): GebiedsprocesProvinciaal => ({
  metadata: meta, waarom: 'w', wat: 'w',
  kansen: [{ laag: 'verdroging', titel: 'Verdroging', wat: 'x', wie: 'x' }],
  regelingen: [], sociaal: [], sociaal_bron: 's', juridisch: [], juridisch_bron: 'j',
  stappen: [{ stap: 'Algemeen', wat: 'x', wie: 'x' }], stappen_let_op: 'voorstel',
  hefboom: { kop: 'k', inleiding: 'i', conclusie: 'c', sporen: [{ titel: 'De norm', tekst: 'x' }] },
});
const woudenberg = (): GebiedsprocesGemeente => ({
  metadata: { ...meta, gemeente: 'woudenberg' },
  gebied: { focus: 'beekdalen', focus_bron: 'wur', toelichting: 'Woudenberg valt in de Gelderse Vallei.' },
  economie: { titel: 'Gelderse Vallei', referentie: { bedrijven: 1, koeien_per_bedrijf: 1, ha_per_bedrijf: 1, koeien_per_ha: 1 },
    kosten: [], kanttekeningen: [], bron: 'wur' },
  hefboom_sporen: [{ titel: 'In Woudenberg ligt geen stikstofzone', tekst: 'x' }],
});

test('gebiedsproces zonder eigen deel: alleen het provinciale, niets van een andere gemeente', () => {
  const g = stelGebiedsprocesSamen(prov(), null);
  assert.equal(g.eigen, false);
  assert.equal(g.gebied, null);
  assert.equal(g.economie, null);
  assert.deepEqual(g.hefboom!.sporen.map((s) => s.titel), ['De norm']);
  assert.doesNotMatch(JSON.stringify(g), /Woudenberg/);
});

test('gebiedsproces met eigen deel: dat deel vervangt het provinciale waar het iets zegt', () => {
  const g = stelGebiedsprocesSamen(prov(), woudenberg());
  assert.equal(g.eigen, true);
  assert.equal(g.gebied!.focus, 'beekdalen');
  assert.equal(g.economie!.titel, 'Gelderse Vallei');
  assert.deepEqual(g.hefboom!.sporen.map((s) => s.titel), ['In Woudenberg ligt geen stikstofzone']);
  // Wat het gemeentedeel niet noemt, blijft provinciaal.
  assert.deepEqual(g.kansen.map((k) => k.laag), ['verdroging']);
  assert.deepEqual(g.stappen.map((s) => s.stap), ['Algemeen']);
  assert.equal(g.hefboom!.conclusie, 'c');
});

test('stikstoftijdlijn: het gevolg voor de gemeente alleen bij die gemeente', () => {
  const b: BeleidData = { metadata: meta, items: [
    { id: 'a', datum: '2026-01-01', titel: 'a', spoor: 'rijk', status: 'vastgesteld', samenvatting: 'x',
      gevolg_gemeente: 'algemeen', bron: 'x', controle: 'samenvatting' },
    { id: 'b', datum: '2026-01-01', titel: 'b', spoor: 'rijk', status: 'vastgesteld', samenvatting: 'x',
      bron: 'x', controle: 'samenvatting' },
  ] };
  const eigen: BeleidGemeente = { metadata: { ...meta, gemeente: 'woudenberg' }, gevolg_gemeente: { a: 'in Woudenberg' } };
  assert.deepEqual(stelBeleidSamen(b, null).items.map((i) => i.gevolg_gemeente), ['algemeen', undefined]);
  assert.deepEqual(stelBeleidSamen(b, eigen).items.map((i) => i.gevolg_gemeente), ['in Woudenberg', undefined]);
  // Het provinciale deel (in de cache van de loader) blijft ongemoeid.
  assert.equal(b.items[0].gevolg_gemeente, 'algemeen');
});

test('bronnenVoorProvincie: Utrecht houdt zijn bronnen, Zuid-Holland krijgt de eigen', () => {
  const lijst = ['natuurbeheerplan', 'gbda_provincie', 'uplg_kaarten', 'kansgebieden_analyse', 'pdok_n2000'];
  assert.deepEqual(bronnenVoorProvincie(lijst, {}), lijst);
  assert.deepEqual(bronnenVoorProvincie(lijst, { uplg: 'zhplg_kaarten', natuur: 'natuurbeheerplan_zh' }),
    ['natuurbeheerplan_zh', 'zhplg_kaarten', 'kansgebieden_analyse_zh', 'pdok_n2000']);
  // Geen UPLG en geen Utrechtse dooradering meer bij Zuid-Holland.
  const zh = bronnenVoorProvincie(lijst, { uplg: 'zhplg_kaarten', natuur: 'natuurbeheerplan_zh' });
  assert.ok(!zh.some((s) => ['uplg_kaarten', 'natuurbeheerplan', 'gbda_provincie', 'kansgebieden_analyse'].includes(s)));
});


test('krwGoedTelling telt goed en zeer goed, en niet-beoordeeld als niet goed', () => {
  assert.deepEqual(krwGoedTelling([
    { eindoordeel: 'goed' }, { eindoordeel: 'Zeer goed' }, { eindoordeel: 'matig' },
    { eindoordeel: 'ontoereikend' }, { eindoordeel: '' },
  ]), { goed: 2, totaal: 5 });
  assert.deepEqual(krwGoedTelling([]), { goed: 0, totaal: 0 });
});

test('landbouwStructuur zet 2019 naast de laatste telling en slaat reeksen zonder 2019 over', () => {
  const rijen = landbouwStructuur({
    bedrijven: { '2019': 200, '2021': 190, '2024': 180 },
    melkkoeien: { '2020': 5000, '2024': 4800 },
    kippen: { '2019': 1000, '2024': 1100 },
  });
  assert.deepEqual(rijen.map((r) => r.sleutel), ['bedrijven', 'kippen']);
  assert.equal(rijen[0].van, 200);
  assert.equal(rijen[0].naar, 180);
  assert.equal(rijen[0].jaar, '2024');
  assert.equal(rijen[0].pct, -10);
  assert.ok(Math.abs(rijen[1].pct - 10) < 1e-9);
  assert.deepEqual(landbouwStructuur(undefined), []);
});
