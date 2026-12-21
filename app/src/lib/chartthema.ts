// Eén huisstijl voor alle grafieken.
//
// Chart.js tekent standaard een rasterhok: horizontale én verticale lijnen, een
// donkere rand eromheen, tien y-lijnen, en zijn eigen Helvetica in #666. Naast
// een interface die verder alleen dunne randen en systeemletters gebruikt, leest
// dat als een venster uit een andere toepassing.
//
// Hier wordt dat één keer rechtgezet, globaal. De pagina's geven per grafiek
// alleen nog data en de opties die écht per grafiek verschillen; alles wat
// overal hetzelfde hoort te zijn — lettertype, raster, assen, tooltip, de
// afronding van een staaf — staat in dit bestand.
//
// De uitgangspunten, in lijn met het palet in base.css:
//   * Het instrument is grijs. Raster en assen zijn zo licht als leesbaar
//     toelaat, zodat de kleur van de data het enige is dat opvalt.
//   * Geen kader. Eén horizontale hulplijn per stap volstaat; de verticale
//     lijnen en de omranding voegen niets toe en maken het beeld druk.
//   * Minder maatstreepjes. Zes hulplijnen lezen sneller dan tien.
//   * De tooltip is een kaartje uit dezelfde ontwerptaal: --surface met een
//     --border-rand en dezelfde hoekstraal als de knoppen.
//   * Kleur draagt het onderscheid tussen reeksen niet alleen; zie
//     streepPerReeks verderop.

// GEEN `chart.js/auto`, EN DAT SCHEELT MEER DAN HET LIJKT.
//
// `auto` registreert élke controller, schaal en plugin die Chart.js kent:
// doughnut, pie, radar, polarArea, bubble, scatter, de radiale schaal, de
// tijdschaal. Deze applicatie tekent er twee — 15 keer `bar`, 14 keer `line` —
// en betaalde de rest mee in de grootste brok van de hele bundel.
//
// De prijs van expliciet registreren is dat een vergeten onderdeel niet met een
// nette foutmelding komt maar met een lege grafiek. Vandaar dat de lijst hier
// is opgebouwd uit wat de pagina's aantoonbaar gebruiken, en niet uit wat
// waarschijnlijk nodig is:
//   Bar/LineController  de twee typen
//   Category/LinearScale  de assen; `stacked` is een optie hierop, geen extra
//                         registratie. LogarithmicScale staat erbij omdat het
//                         thema er standaardwaarden voor zet — die belofte moet
//                         waar blijven als iemand er ooit een gebruikt.
//   Bar/Line/PointElement  wat er getekend wordt
//   Filler               vijf pagina's zetten `fill:`
//   Legend, Tooltip      overal
//   Title                de astitels in Stikstof.vue en Benchmark.vue
//
// Komt er een type bij, dan hoort het hier bij. Een grafiek die leeg blijft
// terwijl de data klopt, is bijna altijd dit.
import {
  Chart,
  BarController, LineController,
  CategoryScale, LinearScale, LogarithmicScale,
  BarElement, LineElement, PointElement,
  Filler, Legend, Title, Tooltip,
} from 'chart.js';

Chart.register(
  BarController, LineController,
  CategoryScale, LinearScale, LogarithmicScale,
  BarElement, LineElement, PointElement,
  Filler, Legend, Title, Tooltip,
);

/** De letter van de interface, uit de interface zelf.
 *
 *  Hier stond de stack nog een tweede keer uitgeschreven. Dat ging goed zolang
 *  base.css hem ook letterlijk had, maar het is precies het patroon dat bij de
 *  formuliervelden misging: één plek verandert, de andere blijft staan, en dan
 *  leest een grafiek in een andere letter dan de tekst eromheen.
 *
 *  De kleuren kwamen hier al uit de tokens via token(); de letter hoort dat
 *  net zo te doen. Chart.js tekent op een canvas en erft dus niets — vandaar
 *  dat het uitgelezen moet worden en niet met `inherit` kan. */
function letters(): string {
  return getComputedStyle(document.body).fontFamily
    || "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
}

/** Streeppatronen per reeks, zodat kleur het onderscheid niet alleen draagt.
 *
 *  WAAROM DIT ER IS
 *    De ontwerptaal zegt dat kleur nooit alleen een toestand draagt, en de
 *    statuskleuren zijn op deuteranopie getoetst. Voor de acht seriekleuren
 *    gold dat niet: vier lijnen door elkaar in een tijdreeks waren voor een
 *    kleurenblinde lezer vier lijnen zonder onderscheid. De legenda hielp niet,
 *    want die wijst met dezelfde kleur aan.
 *
 *  WAAROM HET NIET ALTIJD MAG, EN DIT IS DE VALKUIL
 *    Een streepjeslijn betekent hier al iets. In Meerjaren.vue en Reserves.vue
 *    onderscheidt `segment.borderDash` de raming van de realisatie — het
 *    onderscheid doorgetrokken/gestippeld. Zou dit patroon daaroverheen
 *    komen, dan weet de lezer niet meer of een streepje "reeks 2" of "nog niet
 *    gerealiseerd" betekent, en dan is de grafiek slechter af dan met kleur
 *    alleen.
 *
 *    Vandaar twee grenzen: het patroon komt alleen op grafieken met drie of
 *    meer lijnen (bij twee doet kleur het nog prima), en alleen als geen enkele
 *    dataset zelf al iets met streepjes doet.
 *
 *  De eerste reeks blijft doorgetrokken: dat is de rustigste lijn en meestal de
 *  hoofdreeks. */
const STREEPPATRONEN: number[][] = [
  [],            // doorgetrokken
  [6, 3],        // lange streep
  [2, 2],        // stippel
  [8, 3, 2, 3],  // streep-punt
  [1, 3],        // fijne stippel
  [10, 4],       // lange streep, ruimer
  [4, 2, 1, 2],  // korte streep-punt
  [12, 3, 3, 3], // zeer lange streep-punt
];

const streepPerReeks = {
  id: 'streepPerReeks',
  beforeUpdate(grafiek: Chart) {
    const lijnen = grafiek.data.datasets.filter((d: any) => {
      const soort = d.type ?? grafiek.config.type;
      return soort === 'line';
    }) as any[];

    if (lijnen.length < 3) return;
    // Doet de pagina zelf al iets met streepjes? Dan is dat een betekenis die
    // hier niet overheen mag.
    if (lijnen.some((d) => d.borderDash !== undefined || d.segment?.borderDash !== undefined)) return;

    lijnen.forEach((d, i) => {
      if (d.borderDash === undefined) d.borderDash = STREEPPATRONEN[i % STREEPPATRONEN.length];
    });

    // DE LEGENDA MOET HET PATROON MEETONEN, ANDERS WIJST DIE NOG STEEDS MET
    // KLEUR ALLEEN AAN EN IS ER NIETS GEWONNEN.
    //
    //   Chart.js tekent het legenda-blokje met de `pointStyle` van de dataset,
    //   en `'line'` tekent een lijnstukje mét de borderDash erin. Twee omwegen
    //   die ik eerst nam werkten niet en zijn de moeite van het opschrijven
    //   waard, want ze zien er allebei juist uit:
    //     * `plugins.legend.labels.pointStyle` op de instantie zetten — dat
    //       wordt genegeerd; gemeten stond er 'line' en kregen alle vier de
    //       items 'circle'.
    //     * een eigen `generateLabels` — die werd niet eens bereikt.
    //
    //   De echte oorzaak zat een stuk verderop in dit bestand: het thema zette
    //   `pointStyle: 'circle'` als globale standaard, en die wint van de
    //   dataset. Die regel is daar nu weg, zodat de dataset beslist. Een
    //   staafdiagram zet niets en valt terug op `elements.point.pointStyle`,
    //   dus die houdt zijn rondje.
    lijnen.forEach((d) => { if (d.pointStyle === undefined) d.pointStyle = 'line'; });
  },
};

Chart.register(streepPerReeks);

function token(naam: string, terugval = ''): string {
  const v = getComputedStyle(document.documentElement).getPropertyValue(naam).trim();
  return v || terugval;
}

/** Mengt een kleur met de achtergrond tot een subtiele hulplijn. color-mix
 *  werkt hier niet: Chart.js tekent op canvas en kent geen CSS-functies, dus we
 *  hebben een echte kleurwaarde nodig. Vandaar hex met alfa. */
function metAlfa(hex: string, alfa: number): string {
  const h = hex.replace('#', '');
  const vol = h.length === 3 ? h.split('').map((c) => c + c).join('') : h;
  const a = Math.round(Math.min(1, Math.max(0, alfa)) * 255).toString(16).padStart(2, '0');
  return `#${vol}${a}`;
}

interface Themakleuren {
  tekst: string;
  gedempt: string;
  rand: string;
  vlak: string;
  raster: string;
  hoek: number;
}

function huidigeKleuren(): Themakleuren {
  const rand = token('--border', '#3c4049');
  return {
    tekst: token('--text', '#f2f3f5'),
    gedempt: token('--text-muted', '#9aa0ab'),
    rand,
    vlak: token('--surface', '#26282f'),
    raster: metAlfa(rand, 0.55),
    hoek: parseInt(token('--hoek-sm', '4px'), 10) || 4,
  };
}

export function pasGrafiekthemaToe(): void {
  const { tekst, gedempt, rand, vlak, raster, hoek } = huidigeKleuren();

  // Alles via Chart.defaults.set(): dat voegt samen en maakt ontbrekende paden
  // aan. Rechtstreeks toewijzen (Chart.defaults.scales.category.grid.display)
  // klapt om zodra een schaaltype nog geen grid-object heeft.
  const zet = Chart.defaults.set.bind(Chart.defaults);

  zet({
    font: { family: letters(), size: 11 },
    color: gedempt,
    borderColor: rand,
    // De ingebouwde animatie is kort en subtiel; bij "verminder beweging" uit.
    animation: window.matchMedia('(prefers-reduced-motion: reduce)').matches
      ? false
      : { duration: 300, easing: 'easeOutQuart' },
  });

  // ── Assen ──────────────────────────────────────────────────────────────
  // Geen kader en geen maatstreepjes: de hulplijn zelf wijst het niveau aan.
  zet('scale', {
    border: { display: false },
    grid: { drawTicks: false, color: raster, lineWidth: 1 },
    ticks: { padding: 8, color: gedempt },
  });

  // Verticale lijnen uit: bij een tijdreeks of programma-indeling zeggen ze
  // niets wat het label eronder niet al zegt.
  // De kanteling van de labels blijft staan zoals Chart.js hem berekent.
  // Overwogen en verworpen: ze globaal horizontaal forceren. Dat leest mooier
  // bij een lange maandreeks, maar op een staafdiagram met zeven
  // programmanamen laat autoSkip er dan drie wegvallen — en dan weet je niet
  // meer welke staaf welk programma is. Waar een reeks écht te dicht is, zet de
  // pagina zelf maxRotation: 0 (zie Arbeidsmarkt.vue).
  zet('scales.category', { grid: { display: false } });
  zet('scales.linear', { grid: { drawOnChartArea: true }, ticks: { maxTicksLimit: 6 } });
  zet('scales.logarithmic', { ticks: { maxTicksLimit: 6 } });

  // ── Elementen ──────────────────────────────────────────────────────────
  zet('elements.bar', { borderRadius: 3, borderSkipped: false });

  // Een bovengrens aan de staafdikte. Chart.js verdeelt de plotbreedte over het
  // aantal categorieën, dus bij één of twee jaren wordt een staaf honderden
  // pixels breed en leest het blok als een gekleurd vlak in plaats van als een
  // grafiek. Dat viel op bij Voorzieningen (Reserves.vue), waar Woudenberg maar
  // één jaar heeft: één staaf over de volle breedte, voor twee getallen die in
  // de tabel eronder ook staan.
  //
  // 64px is boven de dikte die een gewone reeks van zes tot tien jaargangen
  // toch al krijgt, dus dit bijt alleen waar het moet. Hier en niet per pagina:
  // alle vijftien staafgrafieken hebben dezelfde ondergrens aan categorieën.
  zet('datasets.bar', { maxBarThickness: 64 });
  zet('elements.line', { tension: 0.25, borderWidth: 2 });
  // Punten alleen tonen waar de muis is: een tijdreeks met twintig stippen
  // leest onrustiger dan de lijn zelf.
  zet('elements.point', { radius: 0, hoverRadius: 4, hitRadius: 12 });

  // ── Legenda ────────────────────────────────────────────────────────────
  zet('plugins.legend.labels', {
    // GEEN pointStyle HIER. Die stond op 'circle' en won daarmee van de
    // dataset, waardoor de streeppatronen van streepPerReeks onzichtbaar
    // bleven in de legenda. Zonder deze regel beslist de dataset, en een
    // staafdiagram valt terug op elements.point.pointStyle — nog steeds een
    // rondje.
    usePointStyle: true,
    boxWidth: 8, boxHeight: 8, padding: 14, color: gedempt,
  });

  // ── Tooltip: een kaartje uit dezelfde ontwerptaal ──────────────────────
  zet('plugins.tooltip', {
    backgroundColor: vlak,
    titleColor: tekst,
    bodyColor: tekst,
    borderColor: rand,
    borderWidth: 1,
    cornerRadius: hoek,
    padding: 10,
    boxPadding: 6,
    usePointStyle: true,
    displayColors: true,
    titleFont: { family: letters(), size: 12, weight: 'bold' },
    bodyFont: { family: letters(), size: 12 },
  });
}

// Het thema wordt bij het importeren van deze module toegepast, en blijft bij
// een themawissel gelijk. Zonder dat laatste blijven bestaande grafieken in de
// oude kleuren staan tot de pagina opnieuw geladen wordt: elke pagina las de
// kleuren tot nu toe één keer uit op het moment van tekenen. Er wordt naar
// dezelfde twee signalen geluisterd als in base.css — het data-theme-attribuut
// en de systeemvoorkeur.
//
// Een module draait maar één keer, dus de waarnemers worden ook maar één keer
// opgezet, hoeveel pagina's dit bestand ook importeren.
pasGrafiekthemaToe();

/** Zet de themakleuren op een grafiek die al bestaat.
 *
 *  Dit moet apart, en dat is de valkuil die deze hele module bijna nutteloos
 *  maakte: Chart.js lost de opties één keer op bij het aanmaken en zet het
 *  resultaat vast op de instantie. Nieuwe waarden in Chart.defaults gelden
 *  daarna alleen nog voor nieuwe grafieken. Ook `chart.update()` en zelfs
 *  `chart.config.clearCache()` halen ze niet meer op — gemeten in de browser:
 *  de defaults sprongen keurig van #9aa0ab naar #5b5f68, terwijl
 *  chart.options.scales.x.ticks.color op #9aa0ab bleef staan.
 *
 *  Vandaar dat de kleuren hier rechtstreeks op de instantie worden gezet.
 *  Alleen kleuren: al het andere (raster aan/uit, hoeken, lettertype) verandert
 *  niet bij een themawissel. Geen enkele pagina zet zelf een as- of
 *  tooltipkleur, dus hier gaat niets verloren. */
function kleurOm(grafiek: Chart, k: Themakleuren): void {
  const opties = grafiek.options as Record<string, any>;
  opties.color = k.gedempt;
  opties.borderColor = k.rand;

  for (const schaal of Object.values(opties.scales ?? {}) as Record<string, any>[]) {
    if (!schaal) continue;
    if (schaal.ticks) schaal.ticks.color = k.gedempt;
    if (schaal.grid) schaal.grid.color = k.raster;
  }

  const legenda = opties.plugins?.legend?.labels;
  if (legenda) legenda.color = k.gedempt;

  const tooltip = opties.plugins?.tooltip;
  if (tooltip) {
    tooltip.backgroundColor = k.vlak;
    tooltip.titleColor = k.tekst;
    tooltip.bodyColor = k.tekst;
    tooltip.borderColor = k.rand;
  }
}

const ververs = () => {
  pasGrafiekthemaToe();           // voor grafieken die hierna nog getekend worden
  const kleuren = huidigeKleuren();
  // Chart.instances is het register van levende grafieken. update('none')
  // tekent opnieuw zonder de balken te laten opbouwen — een themawissel is
  // geen datawijziging.
  for (const grafiek of Object.values(Chart.instances)) {
    kleurOm(grafiek, kleuren);
    grafiek.update('none');
  }
};

new MutationObserver(ververs).observe(document.documentElement, {
  attributes: true, attributeFilter: ['data-theme'],
});
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', ververs);

// Chart komt hier vandaan en niet rechtstreeks uit 'chart.js/auto': zo is het
// onmogelijk om een grafiek te maken zonder dat het thema is toegepast, én
// blijft Chart.js in de lazy chunk van de grafiekpagina's. Importeren vanuit
// main.ts trok hem naar de hoofdbundel, waardoor ook pagina's zonder grafiek
// 200 kB extra laadden.
export { Chart };
