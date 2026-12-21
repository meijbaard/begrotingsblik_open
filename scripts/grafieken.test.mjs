// node --test scripts/grafieken.test.mjs
//
// De grafiekregistratie moet dekken wat de pagina's tekenen.
//
// WAAROM DIT ER IS
//   `chart.js/auto` registreerde élke controller, schaal en plugin die Chart.js
//   kent — doughnut, pie, radar, polarArea, bubble, scatter, de radiale schaal,
//   de tijdschaal. Deze applicatie tekent er twee: 15 keer `bar`, 14 keer
//   `line`. De rest werd meegeleverd in de grootste brok van de bundel.
//
//   Expliciet registreren scheelde 31 kB (210 → 179 kB, gzip 72 → 62 kB), maar
//   koopt een nieuw soort fout: registreer je iets niet, dan komt er geen nette
//   melding maar een lége grafiek. Dat is precies het soort fout dat pas opvalt
//   als iemand die ene pagina opent.
//
//   Deze toets leest wat de pagina's gebruiken en vergelijkt dat met wat
//   chartthema.ts registreert.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const wortel = new URL('../', import.meta.url);
const thema = readFileSync(new URL('app/src/lib/chartthema.ts', wortel), 'utf8');

const paginas = [];
for (const map of ['app/src/pages/', 'app/src/components/']) {
  for (const naam of readdirSync(new URL(map, wortel))) {
    if (naam.endsWith('.vue')) paginas.push([map + naam, readFileSync(new URL(map + naam, wortel), 'utf8')]);
  }
}
const alleBron = paginas.map(([, b]) => b).join('\n');

test('elk gebruikt grafiektype is geregistreerd', () => {
  const soortNaarController = {
    bar: 'BarController', line: 'LineController', pie: 'PieController',
    doughnut: 'DoughnutController', radar: 'RadarController', scatter: 'ScatterController',
    bubble: 'BubbleController', polarArea: 'PolarAreaController',
  };
  const gebruikt = new Set([...alleBron.matchAll(/type:\s*'([a-zA-Z]+)'/g)].map((m) => m[1])
    .filter((s) => s in soortNaarController));
  assert.ok(gebruikt.size > 0, 'geen enkel grafiektype gevonden — klopt de zoekopdracht nog?');

  for (const soort of gebruikt) {
    assert.match(thema, new RegExp(`\\b${soortNaarController[soort]}\\b`),
      `pagina's tekenen type '${soort}' maar chartthema.ts registreert ${soortNaarController[soort]} niet. `
      + 'Dat geeft geen foutmelding maar een lege grafiek.');
  }
});

test('de plugins die de pagina\'s aanspreken zijn geregistreerd', () => {
  const eisen = [
    [/\bfill:\s*(true|'|")/, 'Filler', 'een pagina zet `fill:` op een dataset'],
    [/scales:\s*\{[^}]*title:/s, 'Title', 'een pagina zet een astitel'],
    [/legend:/, 'Legend', 'een pagina configureert de legenda'],
    [/tooltip:/, 'Tooltip', 'een pagina configureert de tooltip'],
  ];
  for (const [patroon, naam, waarom] of eisen) {
    if (!patroon.test(alleBron)) continue;
    assert.match(thema, new RegExp(`\\b${naam}\\b`),
      `${waarom}, maar chartthema.ts registreert ${naam} niet`);
  }
});

test('geen pagina importeert rechtstreeks uit chart.js', () => {
  // Alles gaat via chartthema.ts, die Chart doorexporteert. Zou een pagina
  // rechtstreeks importeren, dan mist die het thema én de registratie — en dan
  // is het toeval of de grafiek eruitziet als de rest.
  const fouten = paginas
    .filter(([, bron]) => /from\s+'chart\.js/.test(bron))
    .map(([pad]) => pad);
  assert.deepEqual(fouten, [],
    'deze bestanden importeren buiten chartthema.ts om uit chart.js:\n  ' + fouten.join('\n  '));
});

test('chart.js/auto wordt niet meer gebruikt', () => {
  assert.doesNotMatch(thema, /from\s+'chart\.js\/auto'/,
    "chartthema.ts is terug op `chart.js/auto`. Dat registreert alle acht "
    + 'grafiektypes terwijl er twee gebruikt worden, en kost 31 kB in de grootste '
    + 'brok van de bundel. Registreer expliciet wat de pagina\'s nodig hebben.');
  assert.match(thema, /Chart\.register\(/, 'er wordt niets geregistreerd');
});

test('het streeppatroon respecteert een eigen betekenis van streepjes', () => {
  // In Meerjaren.vue en Reserves.vue onderscheidt segment.borderDash de raming
  // van de realisatie. Zou streepPerReeks daaroverheen komen, dan betekent een
  // streepje twee dingen tegelijk en is de grafiek slechter af dan met kleur
  // alleen. De plugin slaat zulke grafieken over; deze toets houdt die grens.
  assert.match(thema, /segment\?\.borderDash/,
    'streepPerReeks controleert niet meer op een eigen segment.borderDash. Dan komt '
    + 'het reekspatroon over de raming/realisatie-markering heen.');
  assert.match(thema, /lijnen\.length < 3/,
    'de ondergrens van drie lijnen is weg; bij twee reeksen doet kleur het nog prima '
    + 'en zijn streepjes onnodige ruis.');

  // En de globale pointStyle mag niet terugkomen: die won van de dataset en
  // maakte de patronen onzichtbaar in de legenda.
  assert.doesNotMatch(thema, /usePointStyle:\s*true,\s*pointStyle:\s*'circle'/,
    "de globale `pointStyle: 'circle'` staat terug in het thema. Die wint van de "
    + 'dataset, waardoor de legenda weer rondjes toont en het streeppatroon daar '
    + 'onzichtbaar is.');
});

test('elk bestand dat Chart gebruikt, importeert hem ook', () => {
  // DIT GING MIS BIJ HET INVOEREN VAN gebruikGrafieken(), EN NIETS VING HET.
  //
  //   De omzetting verving `import { Chart } from '@/lib/chartthema'` door de
  //   composable. In Financien.vue en Benchmark.vue bleef `Chart` echter nog
  //   rechtstreeks in gebruik voor de Iv3-grafiek, die een eigen levenscyclus
  //   heeft. Resultaat: `ReferenceError: Chart is not defined` bij het tekenen.
  //
  //   De build slaagde en alle 289 toetsen bleven groen. Vue compileert een
  //   `<script setup>` zonder te controleren of elke naam bestaat, dus de fout
  //   valt pas als de grafiek getekend wordt. Hij kwam boven water door de
  //   pagina in de browser te openen en de console te lezen — twee grafieken
  //   stonden leeg terwijl de derde het deed. Deze toets doet statisch wat
  //   anders alleen een mens met een browser vindt.
  const fouten = [];
  for (const [pad, bron] of paginas) {
    const script = bron.split('<script')[1]?.split('</script>')[0] ?? '';
    const zonderRuis = script
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/\/\/[^\n]*/g, '')
      .replace(/^import [^\n]*$/gm, '');
    if (!/\bChart\b/.test(zonderRuis)) continue;
    if (script.includes("from '@/lib/chartthema'")) continue;
    fouten.push(pad);
  }
  assert.deepEqual(fouten, [],
    'deze bestanden gebruiken Chart zonder hem te importeren; dat is een ReferenceError '
    + 'bij het tekenen, niet bij het bouwen:\n  ' + fouten.join('\n  '));
});

test('geen pagina houdt zelf de levenscyclus van een grafiek bij', () => {
  // Veertien bestanden deden dit met de hand: een array, een destroy-lus en een
  // onBeforeUnmount. Alle veertien correct, maar veertien keer dezelfde code is
  // veertien kansen om één regel te vergeten — en een Chart die niet vernietigd
  // wordt houdt zijn canvas, zijn waarnemers en zijn data vast.
  //
  // Sinds gebruikGrafieken() staat dat op één plek. Deze toets houdt het zo.
  const fouten = [];
  for (const [pad, bron] of paginas) {
    if (/\bnew Chart\(/.test(bron) && !bron.includes('gebruikGrafieken')) {
      fouten.push(`${pad}: maakt zelf een Chart aan zonder gebruikGrafieken()`);
    }
    if (/let charts: Chart\[\]/.test(bron)) {
      fouten.push(`${pad}: houdt zelf een lijst grafieken bij`);
    }
    if (/onBeforeUnmount\([^)]*charts\.forEach/.test(bron)) {
      fouten.push(`${pad}: ruimt zelf op bij het verlaten van de pagina`);
    }
  }
  assert.deepEqual(fouten, [],
    'gebruik `const { maak, wis } = gebruikGrafieken()` uit lib/grafiek.ts; die regelt '
    + 'het aanmaken, het opruimen bij hertekenen en het opruimen bij unmount:\n  '
    + fouten.join('\n  '));
});

test('een staaf kan niet over de volle breedte uitrekken', () => {
  // WAT DIT VOORKOMT
  //   Chart.js verdeelt de plotbreedte over het aantal categorieën. Heeft een
  //   reeks er maar één — Voorzieningen op Reserves.vue, waar Woudenberg alleen
  //   2025 heeft — dan wordt die ene staaf honderden pixels breed en leest het
  //   blok als een gekleurd vlak in plaats van als een grafiek. De twee getallen
  //   die hij toont staan in de tabel eronder ook, dus de grafiek kost ruimte
  //   zonder iets toe te voegen.
  //
  //   Dit is geen fout in een pagina maar een ontbrekende bovengrens in het
  //   thema: alle vijftien staafgrafieken kunnen er tegenaan lopen zodra een
  //   gemeente weinig jaren heeft. Vandaar één regel op één plek.
  assert.match(thema, /zet\('datasets\.bar',\s*\{[^}]*maxBarThickness/,
    'chartthema.ts zet geen maxBarThickness op datasets.bar; een staafdiagram met '
    + 'één categorie krijgt dan een staaf over de volle breedte');

  const waarde = Number(thema.match(/maxBarThickness:\s*(\d+)/)?.[1]);
  assert.ok(waarde >= 24 && waarde <= 120,
    `maxBarThickness staat op ${waarde}; onder de 24 wordt een gewone reeks te dun `
    + 'en boven de 120 lost hij het probleem niet meer op');
});
