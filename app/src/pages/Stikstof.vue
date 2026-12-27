<script setup lang="ts">
// Stikstof & natuur: depositie en KDW-overschrijding per Natura 2000-gebied,
// op UPLG-schaal, met de gemeente als inzoom.
//
// Twee ontwerpkeuzes die hier het meeste uitmaken:
//
// 1. De trendgrafiek tekent per AERIUS-versie een eigen lijn (zie
//    reeksSegmenten in lib/stikstof.ts). Een doorgetrokken lijn over een
//    versiewissel suggereert een daling die een modelwijziging is.
// 2. Geen enkel cijfer staat er zonder Duiding. De KPI's dragen hun
//    verantwoording mee in een uitklapper eronder.
import { esc } from '@/lib/leaflet';
import { ref, computed, watch, onBeforeUnmount } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData } from '@/lib/findata';
import {
  laadStikstof, OntbrekendeData, klasse, KLASSE_LABEL, overschrijding,
  reeksSegmenten, mengtVersies, trend, herkomstAandelen, mol, molFijn, pct, pctVerschil,
  datumNL, inOmgeving,
  type DepositieData, type Gebied, type Klasse, type ReferentieData,
} from '@/lib/stikstof';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import Begrip from '@/components/Begrip.vue';
import StikstofHefboom from '@/components/StikstofHefboom.vue';
import BronVermelding from '@/components/BronVermelding.vue';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();

const gemeente = useGemeente();
const data = ref<DepositieData | null>(null);
const geo = ref<GeoJSON.FeatureCollection | null>(null);
const heeftSectie = ref(false);
const ontbreekt = ref(false);
const fout = ref('');
const gekozenId = ref('');
// Standaard alleen de gebieden waar deze gemeente aan raakt; het UPLG is
// provinciaal, maar een bestuurder begint bij het eigen grondgebied.
const alleenEigen = ref(true);

const kaartEl = ref<HTMLElement>();
const trendCanvas = ref<HTMLCanvasElement>();
const herkomstCanvas = ref<HTMLCanvasElement>();
let kaart: any = null;
// DE OPRUIMING
//   `kaart.remove()` haalt de Leaflet-kaart uit het DOM, maar de twee dingen
//   die daarná nog naar die kaart wijzen bleven staan: de ResizeObserver en de
//   setTimeout van 400ms. Die riepen `invalidateSize()` aan op een kaart zonder
//   DOM, en gaven dan:
//
//     Uncaught TypeError: can't access property "_leaflet_pos", t is undefined
//
//   `kaart?.` beschermde daar niet tegen: de variabele bleef na `remove()` naar
//   het kapotte object wijzen, dus de optional chaining sloeg nooit aan. Hij
//   wordt nu op null gezet — pas dán betekent `kaart?.` wat het suggereert.
//
//   Waarom dit niet alleen lelijk maar schadelijk was: een onafgevangen fout
//   tijdens het monteren van een pagina laat Vue met een halve boom achter, en
//   dan blijft <main> leeg zonder dat er iets op het scherm verschijnt.
let waarnemer: ResizeObserver | null = null;
let hermeetKlok: ReturnType<typeof setTimeout> | undefined;

/** Alles wat naar de kaart wijst losmaken, in de juiste volgorde: eerst de
 *  aanroepers, dan de kaart zelf. Andersom kan de waarnemer er nog één keer
 *  tussendoor vuren. */
function ruimKaartOp() {
  clearTimeout(hermeetKlok);
  waarnemer?.disconnect();
  waarnemer = null;
  kaart?.remove();
  kaart = null;
}
let laag: any = null;

const kleurVan = (naam: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(naam).trim();

const KLASSE_TOKEN: Record<Klasse, string> = {
  onder: '--green', licht: '--orange', matig: '--orange', sterk: '--red', onbekend: '--border',
};
// Twee klassen delen --orange; het verschil zit in de dekking, zodat de
// kaart ook in grijstinten en voor kleurenblinde lezers oplopend blijft.
const KLASSE_DEKKING: Record<Klasse, number> = {
  onder: 0.55, licht: 0.4, matig: 0.7, sterk: 0.8, onbekend: 0.25,
};

// Geen enkel gebied dat deze gemeente noemt. Dat is voor veel gemeenten de
// normale toestand — Natura 2000-gebieden liggen nu eenmaal niet overal — en
// het is iets anders dan "geen data". De pagina zegt het daarom met zoveel
// woorden in plaats van een leeg scherm te tonen.
const geenEigenGebied = computed(() =>
  !!data.value && !(data.value.gebieden ?? []).some((g) => g.gemeenten.includes(gemeente.actief)));

// Alleen de gebieden in de omgeving van deze gemeente (veld 'omgeving'):
// het bestand draagt ook de gebieden die voor andere gemeenten zijn opgehaald.
const inDeBuurt = computed(() => (data.value?.gebieden ?? []).filter((g) => inOmgeving(g, gemeente.actief)));

const gebieden = computed(() => {
  const alles = inDeBuurt.value;
  if (!alleenEigen.value || geenEigenGebied.value) return alles;
  return alles.filter((g) => g.gemeenten.includes(gemeente.actief));
});

// Referentiedata: onder welke richtlijn een gebied valt en sinds wanneer.
// Met de hand bijgehouden en optioneel — ontbreekt het bestand, dan blijft de
// pagina verder gewoon werken.
const referentie = ref<ReferentieData | null>(null);
const refVanGebied = computed(() => {
  const naam = gekozen.value?.naam?.toLowerCase();
  return (referentie.value?.gebieden ?? []).find((r) => r.naam.toLowerCase() === naam) ?? null;
});

const gekozen = computed<Gebied | null>(() =>
  gebieden.value.find((g) => g.id === gekozenId.value) ?? gebieden.value[0] ?? null);

/** Het laatste gerealiseerde punt uit de hoofdreeks.
 *
 *  Twee filters, en allebei zijn ze een keer nodig gebleken. Prognosepunten
 *  vallen af, want een doorgerekend jaar is een beleidsaanname. En van wat er
 *  overblijft telt alléén de monitorversie uit de metadata: sinds er ook een
 *  dashboardreeks meekomt, staan er voor hetzelfde jaar twee waarden uit twee
 *  producten, en dan kaapt de laatste in de sortering de kop-KPI. Welke dat
 *  is, hangt af van hoe de versienamen toevallig sorteren — geen basis voor
 *  het getal dat bovenaan de pagina staat.
 *
 *  Ontbreekt de monitorreeks, dan valt hij terug op wat er wél is; de
 *  KPI vermeldt altijd uit welke versie de waarde komt. */
const laatste = computed(() => {
  const punten = (gekozen.value?.depositie ?? []).filter((p) => !p.prognose);
  const monitor = data.value?.metadata.monitorversie;
  const hoofdreeks = monitor ? punten.filter((p) => p.versie === monitor) : [];
  const bruikbaar = hoofdreeks.length ? hoofdreeks : punten;
  return [...bruikbaar].sort((a, b) => a.jaar - b.jaar).at(-1) ?? null;
});

const huidigeKlasse = computed(() => klasse(laatste.value?.waarde, gekozen.value?.kdw));
// Dekken twee reeksen hetzelfde jaar? Dan is dat een kruiscontrole tussen
// twee producten, en dat vraagt uitleg — anders leest het als tegenspraak.
const dubbelJaar = computed(() => {
  const perJaar = new Map<number, Set<string>>();
  for (const p of gekozen.value?.depositie ?? []) {
    if (!perJaar.has(p.jaar)) perJaar.set(p.jaar, new Set());
    perJaar.get(p.jaar)!.add(p.versie);
  }
  for (const [jaar, versies] of perJaar) if (versies.size > 1) return jaar;
  return null;
});

const eenPeiljaar = computed(() =>
  new Set((gekozen.value?.depositie ?? []).filter((p) => !p.prognose).map((p) => p.jaar)).size < 2);
const huidigeTrend = computed(() => (gekozen.value ? trend(gekozen.value.depositie) : null));

const samenvatting = computed(() => {
  const lijst = gebieden.value;
  const met = lijst.map((g) => {
    const p = [...g.depositie.filter((x) => !x.prognose)].sort((a, b) => a.jaar - b.jaar).at(-1);
    return { g, klasse: klasse(p?.waarde, g.kdw) };
  });
  return {
    totaal: lijst.length,
    boven: met.filter((m) => m.klasse !== 'onder' && m.klasse !== 'onbekend').length,
    sterk: met.filter((m) => m.klasse === 'sterk').length,
  };
});

function tekenGrafieken() {
  wis();
  const g = gekozen.value;
  if (!g) return;

  // ── Eén peiljaar: geen lijn maar een staafvergelijking.
  // Een lijngrafiek door één punt is geen grafiek — je ziet een stip en
  // verder niets, en de KDW-lijn heeft geen lengte om over te lopen. Zolang
  // er maar één jaar is gehaald, is de vergelijking tússen gebieden het
  // enige zinnige beeld; zodra er een tweede jaar bij komt verschijnt de
  // trendlijn vanzelf.
  const jarenVanGebied = [...new Set(g.depositie.filter((p) => !p.prognose).map((p) => p.jaar))];
  if (trendCanvas.value && jarenVanGebied.length < 2) {
    const lijst = gebieden.value;
    const dep = (x: Gebied) =>
      [...x.depositie.filter((p) => !p.prognose)].sort((a, b) => a.jaar - b.jaar).at(-1)?.waarde ?? null;
    maak(trendCanvas.value, {
      type: 'bar',
      data: {
        labels: lijst.map((x) => x.naam),
        datasets: [
          {
            label: 'Depositie', data: lijst.map(dep),
            backgroundColor: lijst.map((x) =>
              kleurVan(KLASSE_TOKEN[klasse(dep(x), x.kdw)]) + 'cc'),
          },
          {
            label: 'KDW', data: lijst.map((x) => x.kdw),
            type: 'line' as const, borderColor: kleurVan('--red'),
            borderDash: [4, 4], pointStyle: 'line', pointRadius: 8, showLine: false,
          },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false, indexAxis: 'y' as const,
        scales: { x: { title: { display: true, text: 'mol N/ha/jaar' } } },
      },
    });
    return;
  }

  // ── Trend: één dataset per modelversie, bewust niet doorgetrokken.
  if (trendCanvas.value && g.depositie.length) {
    const segmenten = reeksSegmenten(g.depositie);
    const jaren = [...new Set(g.depositie.map((p) => p.jaar))].sort((a, b) => a - b);
    // De gemeten monitorreeks krijgt --serie-1 en een groter punt; de
    // modelreeksen wijken er zichtbaar van af. De monitor is bovendien vaak
    // maar één punt, dat zonder extra straal wegviel tussen de lijnen.
    // Vier reekskleuren die geen van alle bij --red in de buurt komen, want de
    // KDW-lijn hieronder is rood. Eerder stonden hier twee grijzen naast
    // elkaar (--accent-light en --text-muted), en in het lichte thema waren
    // #0e1116 en #5b5f68 op dunne lijnen niet uit elkaar te houden.
    const monitor = data.value?.metadata.monitorversie;
    const modelkleuren = [kleurVan('--serie-4'), kleurVan('--serie-7'), kleurVan('--serie-3')];
    let model = 0;
    maak(trendCanvas.value, {
      type: 'line',
      data: {
        labels: jaren,
        datasets: [
          ...segmenten.map((seg) => {
            const gemeten = seg[0].versie === monitor;
            return {
              label: `Depositie (${seg[0].versie})`,
              data: jaren.map((j) => seg.find((p) => p.jaar === j)?.waarde ?? null),
              borderColor: gemeten ? kleurVan('--serie-1') : modelkleuren[model++ % modelkleuren.length],
              borderWidth: gemeten ? 3 : 2,
              pointRadius: gemeten ? 5 : 3,
              borderDash: seg[0].prognose ? [6, 4] : undefined,
              tension: 0.2, spanGaps: false,
            };
          }),
          {
            label: `KDW (${g.kdw_habitattype ?? 'meest gevoelige habitattype'})`,
            data: jaren.map(() => g.kdw),
            borderColor: kleurVan('--red'), borderDash: [4, 4], pointRadius: 0, tension: 0,
          },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: 'index' as const, intersect: false },
        elements: { point: { radius: 2 } },
        scales: { y: { title: { display: true, text: 'mol N/ha/jaar' } } },
      },
    });
  }

  // ── Buitenlandse bijdrage, uitgesplitst naar sector.
  const aandelen = herkomstAandelen(g.buitenland?.per_sector);
  if (herkomstCanvas.value && aandelen.length) {
    maak(herkomstCanvas.value, {
      type: 'bar',
      data: {
        labels: aandelen.map((a) => a.sector),
        datasets: [{
          label: 'Bijdrage', data: aandelen.map((a) => a.waarde),
          backgroundColor: kleurVan('--serie-2') + 'cc',
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false, indexAxis: 'y' as const,
        plugins: { legend: { display: false } },
        scales: { x: { title: { display: true, text: 'mol N/ha/jaar' } } },
      },
    });
  }
}

function tekenKaart() {
  if (!kaart || !geo.value) return;
  const L = (window as any).L;
  if (laag) laag.remove();
  const perId = new Map(gebieden.value.map((g) => [g.id, g]));
  const buurt = new Set(inDeBuurt.value.map((g) => g.id));
  laag = L.geoJSON(geo.value, {
    // Vlakken van gebieden buiten de omgeving horen niet op deze kaart.
    filter: (f: any) => buurt.has(f.properties.id) || !(data.value?.gebieden ?? []).some((g) => g.id === f.properties.id),
    style: (f: any) => {
      const g = perId.get(f.properties.id);
      const p = g ? [...g.depositie.filter((x: any) => !x.prognose)].sort((a: any, b: any) => a.jaar - b.jaar).at(-1) : null;
      const k = klasse(p?.waarde, g?.kdw);
      return { color: '#475569', weight: 1, fillColor: kleurVan(KLASSE_TOKEN[k]), fillOpacity: KLASSE_DEKKING[k] };
    },
    onEachFeature: (f: any, l: any) => {
      const g = perId.get(f.properties.id);
      const p = g ? [...g.depositie.filter((x: any) => !x.prognose)].sort((a: any, b: any) => a.jaar - b.jaar).at(-1) : null;
      l.bindTooltip(g
        ? `${esc(g.naam)}: ${mol(p?.waarde)} mol · KDW ${mol(g.kdw)} · ${KLASSE_LABEL[klasse(p?.waarde, g.kdw)]}`
        : esc(f.properties.naam ?? 'Onbekend gebied'));
      if (g) l.on('click', () => { gekozenId.value = g.id; });
    },
  }).addTo(kaart);
  if (laag.getBounds().isValid()) kaart.fitBounds(laag.getBounds());
}

async function laadLeaflet(): Promise<any> {
  const w = window as any;
  if (w.L) return w.L;
  if (!document.querySelector('link[href*="leaflet.css"]')) {
    const css = document.createElement('link');
    css.rel = 'stylesheet'; css.href = '/vendor/leaflet/leaflet.css';
    document.head.appendChild(css);
  }
  await new Promise<void>((klaar, faal) => {
    const s = document.createElement('script');
    s.src = '/vendor/leaflet/leaflet.js';
    s.onload = () => klaar();
    s.onerror = () => faal(new Error('Leaflet niet gevonden'));
    document.head.appendChild(s);
  });
  return w.L;
}

async function startKaart() {
  if (kaart || !kaartEl.value || !geo.value) return;
  const L = await laadLeaflet();
  kaart = L.map(kaartEl.value, { scrollWheelZoom: false });
  L.tileLayer('https://service.pdok.nl/brt/achtergrondkaart/wmts/v2_0/grijs/EPSG:3857/{z}/{x}/{y}.png', {
    attribution: 'Kaart: PDOK · Depositie: RIVM/AERIUS', maxZoom: 18,
  }).addTo(kaart);
  tekenKaart();
  // Leaflet meet de container bij init; is die nog niet op maat, dan staat de
  // kaart scheef. Zelfde vangnet als op Wijken & buurten.
  hermeetKlok = setTimeout(() => {
    if (!kaart) return;
    kaart.invalidateSize();
    if (laag?.getBounds().isValid()) kaart.fitBounds(laag.getBounds());
  }, 400);
  waarnemer = new ResizeObserver(() => kaart?.invalidateSize());
  waarnemer.observe(kaartEl.value);
}

async function laad() {
  try {
    const m = gemeente.landelijk ? null : await laadFinData(gemeente.actief).then((d) => d.manifest).catch(() => null);
    heeftSectie.value = gemeente.landelijk || !!m?.capabilities.includes('landelijk_gebied');
    if (!heeftSectie.value) return;

    data.value = await laadStikstof<DepositieData>('depositie.json');
    gekozenId.value = gebieden.value[0]?.id ?? '';
    // De kaartlaag is optioneel: zonder gebieden.geojson blijven de cijfers
    // gewoon staan, alleen de kaart ontbreekt.
    geo.value = await laadStikstof<GeoJSON.FeatureCollection>('gebieden.geojson').catch(() => null);
    referentie.value = await laadStikstof<ReferentieData>('referentie.json').catch(() => null);
    requestAnimationFrame(() => { tekenGrafieken(); startKaart(); });
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
}
laad();

watch(gekozenId, () => requestAnimationFrame(tekenGrafieken));
watch(alleenEigen, () => {
  if (!gebieden.value.some((g) => g.id === gekozenId.value)) gekozenId.value = gebieden.value[0]?.id ?? '';
  requestAnimationFrame(() => { tekenGrafieken(); tekenKaart(); });
});
watch(() => gemeente.actief, () => { laad(); });
onBeforeUnmount(ruimKaartOp);
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Stikstof &amp; natuur — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      Berekende stikstofdepositie per Natura 2000-gebied, afgezet tegen de kritische depositiewaarde
    </p>

    <PaginaUitleg>
      Deze pagina toont hoeveel stikstof er volgens AERIUS neerslaat op de Natura 2000-gebieden in en
      rond {{ gemeente.huidige?.naam }}, en hoe zich dat verhoudt tot de
      <Begrip sleutel="kdw">kritische depositiewaarde</Begrip> van het meest gevoelige habitattype
      daar. Drie dingen om vast te houden. Ten eerste: <Begrip sleutel="depositie">depositie</Begrip>
      is <strong>berekend, niet gemeten</strong> — het model is geijkt op metingen, maar een enkele
      hexagoon is een modeluitkomst met een bandbreedte. Ten tweede:
      <Begrip sleutel="emissie">emissie</Begrip> en depositie zijn niet hetzelfde, en de herkomstgrafiek
      hieronder gaat over de bijdrage áán dít gebied, niet over wat er in de gemeente wordt uitgestoten.
      Ten derde: de trendlijn wordt <strong>per AERIUS-versie</strong> getekend en niet doorgetrokken,
      omdat een <Begrip sleutel="monitorversie">nieuwe modelversie</Begrip> ook de historie herrekent —
      een sprong tussen twee versies is een modelwijziging, geen verandering in het veld.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <Terugval v-else-if="!heeftSectie" soort="ontbreekt">
      Landelijk gebied staat voor {{ gemeente.huidige?.naam ?? 'deze gemeente' }} nog niet aan: de gegevens voor deze gemeente
      zijn er nog niet.
    </Terugval>
    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      De stikstofcijfers voor deze gemeente zijn nog niet opgehaald.
      Tot die tijd toont deze pagina bewust niets in plaats van voorbeeldcijfers.
    </Terugval>

    <Terugval v-else-if="data && !gekozen" soort="ontbreekt" badge="Geen gebied in de buurt">
      Binnen ongeveer 15 kilometer van {{ gemeente.huidige?.naam }} ligt geen Natura 2000-gebied met
      stikstofgevoelige natuur waarvoor AERIUS een cijfer geeft. Er is hier dus niets te tonen.
    </Terugval>

    <template v-else-if="data && gekozen">
      <!-- Het antwoord eerst: de telling stond klein
           rechts in de filterbalk en is nu de kopzin boven de cijfers. Ze
           volgt het vinkje "alleen gebieden waar de gemeente aan raakt". -->
      <p class="kernzin">
        <strong>{{ samenvatting.boven }} van de {{ samenvatting.totaal }}</strong>
        {{ alleenEigen && !geenEigenGebied
          ? `Natura 2000-gebieden waar ${gemeente.huidige?.naam ?? 'de gemeente'} aan raakt`
          : 'Natura 2000-gebieden in de omgeving' }}
        krijgen meer stikstof dan de kritische depositiewaarde<template v-if="samenvatting.boven">,
        waarvan {{ samenvatting.sterk }} sterk</template>.
      </p>

      <StikstofHefboom />

      <div class="balk">
        <label class="filterlabel" for="gebied">Gebied</label>
        <select id="gebied" v-model="gekozenId" class="keuze">
          <option v-for="g in gebieden" :key="g.id" :value="g.id">{{ g.naam }}</option>
        </select>
        <label class="vink" :class="{ uit: geenEigenGebied }">
          <input v-model="alleenEigen" type="checkbox" :disabled="geenEigenGebied">
          Alleen gebieden waar {{ gemeente.huidige?.naam }} aan raakt
        </label>
      </div>

      <div v-if="geenEigenGebied" class="card waarschuwing" role="note">
        <span class="badge badge-blue">Geen eigen Natura 2000-gebied</span>
        <p>
          Er is geen Natura 2000-gebied dat {{ gemeente.huidige?.naam }} als betrokken gemeente
          noemt. Dat is voor veel gemeenten normaal: stikstofgevoelige natuur ligt niet overal, en
          AERIUS rekent alleen op die gebieden. Wat wél telt is de depositie op de gebieden in de
          omgeving — daar draagt de uitstoot vanuit deze gemeente aan bij, en daar loopt de
          vergunningverlening op vast. Hieronder staan de gebieden binnen ongeveer 15 kilometer.
        </p>
      </div>

      <div class="kpis">
        <div class="card kpi">
          <div class="kpi-label">Depositie {{ laatste?.jaar ?? '–' }}</div>
          <div class="kpi-waarde">{{ mol(laatste?.waarde) }}</div>
          <div class="kpi-sub">mol N/ha/jaar · versie {{ laatste?.versie ?? '–' }}</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Kritische depositiewaarde</div>
          <div class="kpi-waarde">{{ mol(gekozen.kdw) }}</div>
          <div class="kpi-sub">{{ gekozen.kdw_habitattype ?? 'meest gevoelige habitattype' }}</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Overschrijding</div>
          <div class="kpi-waarde" :class="huidigeKlasse === 'onder' ? 'pos' : 'neg'">
            {{ laatste ? (overschrijding(laatste.waarde, gekozen.kdw) > 0 ? '+' : '') + mol(overschrijding(laatste.waarde, gekozen.kdw)) : '–' }}
          </div>
          <div class="kpi-sub">{{ KLASSE_LABEL[huidigeKlasse] }}</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Ontwikkeling</div>
          <div class="kpi-waarde" :class="(huidigeTrend?.verschil ?? 0) <= 0 ? 'pos' : 'neg'">
            {{ huidigeTrend ? pctVerschil(huidigeTrend.pct, 1) : '–' }}
          </div>
          <div class="kpi-sub">
            <template v-if="huidigeTrend">
              {{ huidigeTrend.vanJaar }}–{{ huidigeTrend.totJaar }}, binnen versie {{ huidigeTrend.versie }}
            </template>
            <template v-else>geen twee jaren binnen dezelfde versie</template>
          </div>
        </div>
      </div>
      <!-- Bevoegd gezag en beschermingsdatum waren twee eigen KPI-kaarten; het
           zijn feiten over het gebied, geen cijfers, dus één regel eronder. -->
      <p v-if="gekozen.bevoegd_gezag || refVanGebied" class="gebiedsfeiten">
        <template v-if="gekozen.bevoegd_gezag">
          <strong>Bevoegd gezag:</strong> {{ gekozen.bevoegd_gezag }} — gaat over de vergunningen
          voor dit gebied, niet de gemeente.
        </template>
        <template v-if="refVanGebied">
          <strong>Beschermd sinds</strong> {{ datumNL(refVanGebied.datum_hr ?? refVanGebied.datum_vr) }}
          ({{ refVanGebied.regime === 'HR' ? 'Habitatrichtlijn'
             : refVanGebied.regime === 'VR' ? 'Vogelrichtlijn'
             : 'Vogel- én Habitatrichtlijn' }}, N2000-nr {{ refVanGebied.nummer }}).
        </template>
      </p>

      <div v-if="gekozen.overbelast_pct" class="card blok">
        <div class="blok-kop">
          <h3>Overbelast areaal
            <span class="eenheid">aandeel stikstofgevoelige natuur boven de KDW</span></h3>
        </div>
        <div class="groot">{{ pct(gekozen.overbelast_pct.waarde, 1) }}</div>
        <Cijferuitleg :duiding="gekozen.overbelast_pct.duiding" />
      </div>

      <div class="card blok">
        <div class="blok-kop">
          <h3 v-if="eenPeiljaar">Alle gebieden — depositie tegen de KDW
            <span class="eenheid">mol N/ha/jaar · één peiljaar, dus nog geen ontwikkeling</span></h3>
          <h3 v-else>{{ gekozen.naam }} — depositie tegen de KDW
            <span class="eenheid">mol N/ha/jaar · lijn per modelversie</span></h3>
        </div>
        <div class="grafiek"><canvas ref="trendCanvas"></canvas></div>
        <p v-if="eenPeiljaar" class="modelnoot">
          Er is één peiljaar opgehaald, dus een trendlijn zou een lijn door één punt zijn. Hierboven
          staan daarom alle gebieden naast elkaar, elk tegen zijn eigen KDW. Zodra er een tweede jaar
          bij dezelfde AERIUS-versie is opgehaald, verschijnt de ontwikkeling vanzelf.
        </p>
        <p v-if="mengtVersies(gekozen.depositie)" class="modelnoot">
          <strong>Let op:</strong> deze reeks bevat meer dan één versie. De lijnen zijn daarom niet
          doorgetrokken. Het verschil tussen twee versies is een modelwijziging en geen ontwikkeling
          in het veld; een percentage over de hele reeks zou onjuist zijn.
        </p>
        <p v-if="dubbelJaar" class="modelnoot">
          <strong>Twee waarden voor {{ dubbelJaar }}:</strong> AERIUS Monitor en het RIVM-dashboard
          rekenen dat jaar allebei door, met een andere aggregatie. Dat is geen tegenspraak maar een
          productverschil — net als het verschil tussen twee AERIUS-versies. Gebruik in een stuk één
          van de twee en zeg welke; ze naast elkaar zetten hoort alleen thuis in een kruiscontrole.
        </p>
        <Toelichting kop="Wat betekent de rode stippellijn?">
          <p>
            Dat is de <strong>kritische depositiewaarde</strong> van het meest gevoelige habitattype in
            dit gebied: de hoeveelheid stikstof die dat type op termijn kan verdragen zonder achteruit
            te gaan. Ligt de blauwe lijn erboven, dan valt er meer stikstof dan dat type verdraagt.
          </p>
          <p>
            De KDW is sinds de kabinetslijn van 26 juni 2026 <strong>niet meer de basis van de
            wettelijke doelen</strong> — die verschuiven naar sectorale emissiedoelen. Hij blijft wel de
            ecologische maatstaf en werkt door in de vergunningverlening via de Habitatrichtlijn.
            "Geen wettelijk doel" is dus iets anders dan "niet meer relevant".
          </p>
        </Toelichting>
      </div>

      <div v-if="gekozen.buitenland" class="card blok">
        <div class="blok-kop">
          <h3>Bijdrage vanuit het buitenland
            <span class="eenheid">{{ molFijn(gekozen.buitenland.totaal) }} mol N/ha/jaar · per sector</span></h3>
        </div>
        <div class="grafiek grafiek-smal"><canvas ref="herkomstCanvas"></canvas></div>
        <div class="aandelen">
          <span v-for="a in herkomstAandelen(gekozen.buitenland.per_land)" :key="a.sector" class="chip">
            {{ a.sector }} {{ molFijn(a.waarde) }} mol · {{ pct(a.aandeel) }}
          </span>
        </div>
        <Cijferuitleg :duiding="gekozen.buitenland.duiding"
                      kop="Waar komt dit buitenlandcijfer vandaan?" />
        <Toelichting kop="En wat is dan het binnenlandse deel?">
          <p>
            Dat staat hier bewust <strong>niet</strong>. Het RIVM splitst alleen de buitenlandse
            bijdrage uit naar sector; voor de binnenlandse depositie is in deze open bronnen alleen
            het totaal beschikbaar. Het verschil uitrekenen — totale depositie min buitenland — zou
            kunnen lijken op een antwoord, maar die twee getallen komen uit
            <strong>verschillende aggregaties</strong>: de totale depositie hierboven weegt op
            habitatoppervlak, het buitenlandcijfer middelt over de receptoren van het gebied. Het
            verschil van twee ongelijk berekende getallen is geen cijfer maar een suggestie.
          </p>
          <p>
            Let ook op wat dit getal <em>niet</em> betekent. Een aanzienlijke buitenlandse bijdrage is
            geen argument dat binnenlandse maatregelen niet werken: het is een verdeling van wat er
            néérslaat, niet van wat er te sturen valt. De ruimte die Nederland zelf heeft, zit in het
            binnenlandse deel — en dat is nu juist het deel waar beleid op aangrijpt.
          </p>
        </Toelichting>
      </div>

      <div v-if="geo" class="card blok">
        <div class="blok-kop">
          <h3>Gebieden op de kaart <span class="eenheid">kleur = overschrijding van de KDW · klik voor detail</span></h3>
        </div>
        <div ref="kaartEl" class="kaart"></div>
        <div class="legenda">
          <span v-for="k in (['onder', 'licht', 'matig', 'sterk'] as Klasse[])" :key="k" class="legenda-item">
            <span class="vlak" :style="{ background: `color-mix(in srgb, var(${KLASSE_TOKEN[k]}) ${KLASSE_DEKKING[k] * 100}%, transparent)` }"></span>
            {{ KLASSE_LABEL[k] }}
          </span>
        </div>
        <p class="modelnoot">
          De indeling in licht, matig en sterk is een <strong>presentatiekeuze van dit dashboard</strong>
          — de overschrijding uitgedrukt als percentage van de KDW zelf. Het is geen wettelijke of
          ecologische classificatie en er hangt geen norm aan.
        </p>
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Alle gebieden</h3></div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col">Gebied</th>
                <th scope="col" class="num">Depositie</th>
                <th scope="col" class="num">KDW</th>
                <th scope="col" class="num">Verschil</th>
                <th scope="col">Beeld</th>
                <th scope="col">Natuurdoelanalyse</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="g in gebieden" :key="g.id" :class="{ actief: g.id === gekozen.id }"
                  @click="gekozenId = g.id">
                <td>
                  <strong>{{ g.naam }}</strong>
                  <span class="gemeenten">{{ g.provincies.join(', ') }}</span>
                </td>
                <td class="num">{{ mol([...g.depositie.filter((p) => !p.prognose)].sort((a, b) => a.jaar - b.jaar).at(-1)?.waarde) }}</td>
                <td class="num">{{ mol(g.kdw) }}</td>
                <td class="num">{{ mol(overschrijding([...g.depositie.filter((p) => !p.prognose)].sort((a, b) => a.jaar - b.jaar).at(-1)?.waarde ?? NaN, g.kdw)) }}</td>
                <td>
                  <span class="klasse" :style="{ color: `var(${KLASSE_TOKEN[klasse([...g.depositie.filter((p) => !p.prognose)].sort((a, b) => a.jaar - b.jaar).at(-1)?.waarde, g.kdw)]})` }">
                    {{ KLASSE_LABEL[klasse([...g.depositie.filter((p) => !p.prognose)].sort((a, b) => a.jaar - b.jaar).at(-1)?.waarde, g.kdw)] }}
                  </span>
                </td>
                <td>
                  <a v-if="g.natuurdoelanalyse?.url" :href="g.natuurdoelanalyse.url" target="_blank" rel="noopener"
                     @click.stop>{{ g.natuurdoelanalyse.status }}</a>
                  <span v-else class="gemeenten">{{ g.natuurdoelanalyse?.status ?? 'onbekend' }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <p class="bron">
        {{ data.metadata.bron }} · AERIUS-versie {{ data.metadata.monitorversie }} · bijgewerkt
        {{ new Date(data.metadata.gegenereerd_op).toLocaleDateString('nl-NL') }} ·
        {{ data.metadata.toelichting }}
      </p>
    </template>

    <p v-else-if="heeftSectie && !ontbreekt" class="leeg">Laden…</p>
    <!-- De bronnen van deze pagina met link, altijd zichtbaar: wie de pagina
         doorstuurt of print, ziet zonder klikken waar de cijfers vandaan komen. -->
    <BronVermelding :sleutels="['aerius_depositie', 'aerius_hexagonen', 'aerius_monitor', 'rivm_open', 'pdok_n2000']" />
  </div>
</template>

<style scoped>
.balk { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-bottom: 16px; }
.filterlabel { font-size: var(--letter-klein); color: var(--text-muted); }
.keuze { padding: 6px 8px; font-size: var(--letter-klein); color: var(--text); background: var(--surface2);
  border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.vink { font-size: var(--letter-klein); color: var(--text-muted); display: flex; gap: 6px; align-items: center; }
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.gebiedsfeiten { font-size: var(--letter-klein); color: var(--text-muted); margin: -8px 0 20px; max-width: var(--maat); }
.gebiedsfeiten strong { color: var(--text); font-weight: 600; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin-bottom: 20px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; font-variant-numeric: tabular-nums; }
.kpi-waarde.klein { font-size: var(--letter-groot); line-height: var(--regel-cijfer); }
.kpi-sub { font-size: var(--letter-klein); color: var(--text-muted); }
.blok { margin-bottom: 20px; }
.blok-kop { margin-bottom: 14px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.groot { font-size: var(--letter-titel); font-weight: 700; font-variant-numeric: tabular-nums; }
.grafiek { height: 300px; }
.grafiek-smal { height: 220px; }
.kaart { height: 420px; border-radius: var(--hoek-lg); }
.legenda { display: flex; gap: 14px; flex-wrap: wrap; margin-top: 12px; font-size: var(--letter-klein); color: var(--text-muted); }
.legenda-item { display: flex; gap: 6px; align-items: center; }
.vlak { width: 14px; height: 14px; border-radius: var(--hoek-xs); border: 1px solid var(--border); }
.modelnoot { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 12px; max-width: var(--maat); }
.waarschuwing { margin-bottom: 18px; }
.waarschuwing p { font-size: var(--letter-gewoon); color: var(--text-muted); margin-top: 8px; max-width: var(--maat); }
.waarschuwing .klein { font-size: var(--letter-klein); }
.vink.uit { font-style: italic; }
.modelnoot strong { color: var(--orange); }
.aandelen { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 10px; }
.chip { font-size: var(--letter-klein); padding: 3px 10px; border-radius: var(--hoek-sm);
  background: color-mix(in srgb, var(--accent) 15%, transparent); color: var(--accent-light); }
/* Alleen nowrap is hier eigen; de kapitalen komen uit de bodem in base.css.
   Deze kolomnamen komen ongefilterd uit de bron en zijn lang — afbreken
   maakt de koprij drie regels hoog. */
.tabel th { white-space: nowrap; }
.tabel tbody tr { cursor: pointer; }
.tabel tbody tr:hover { background: color-mix(in srgb, var(--accent) 8%, transparent); }
.tabel tbody tr.actief { background: color-mix(in srgb, var(--accent) 14%, transparent); }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.klasse { font-weight: 600; }
.gemeenten { display: block; font-size: var(--letter-klein); color: var(--text-muted); }
.pos { color: var(--green); }
.neg { color: var(--red); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
