<script setup lang="ts">
// Wijken & buurten: CBS-kerncijfers per buurt op de kaart. Leaflet komt uit
// vendor/leaflet/, runtime geladen. Kleur = één tint van
// licht (laagste buurt) naar donker (hoogste buurt) binnen de gemeente.
// Klik op een buurt voor de tijdreeks naast het gemeentegemiddelde.
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import BronVermelding from '@/components/BronVermelding.vue';
import { buurtSpreiding, buurtZin, laadBuurten, laadBuurtIndex, laadBuurtReeks, type BuurtData, type BuurtIndex, type BuurtReeks, type Reeks } from '@/lib/sociaal';
import { ACHTERGROND, esc, laadLeaflet, schaalKleuren } from '@/lib/leaflet';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();


const gemeente = useGemeente();
const fout = ref('');
const ontbreekt = ref(false);
const index = ref<BuurtIndex | null>(null);
const cbs = ref<BuurtReeks | null>(null);
const geo = ref<BuurtData | null>(null);
const indicator = ref('aantal_inwoners');
const jaar = ref('');
const gekozenBuurt = ref<{ code: string; naam: string } | null>(null);

const kaartEl = ref<HTMLElement>();
const reeksCanvas = ref<HTMLCanvasElement>();
/* eslint-disable @typescript-eslint/no-explicit-any */
let kaart: any = null;
// Zie de uitleg bij Stikstof.vue: zonder de waarnemer en de klok op te ruimen
// blijft `invalidateSize()` vuren op een kaart zonder DOM, en dat is een
// onafgevangen TypeError die de pagina halverwege het monteren laat vallen.
let waarnemer: ResizeObserver | null = null;
let hermeetKlok: ReturnType<typeof setTimeout> | undefined;

function ruimKaartOp() {
  clearTimeout(hermeetKlok);
  waarnemer?.disconnect();
  waarnemer = null;
  kaart?.remove();
  kaart = null;
}
let laag: any = null;

// Alleen indicatoren waarvoor deze gemeente minstens één buurtcijfer heeft.
const indicatoren = computed(() => Object.fromEntries(Object.entries(index.value?.indicatoren ?? {})
  .filter(([k]) => Object.values(cbs.value?.buurten ?? {}).some((b) => b[k]))));
/** De waarde van een indicator in een jaar. */
const uit = (reeks: Reeks | undefined, j: string) =>
  reeks?.[indicator.value]?.[index.value?.jaren.indexOf(Number(j)) ?? -1] ?? null;
const meta = computed(() => indicatoren.value[indicator.value]);
// Alleen jaren waarin minstens één buurt écht een cijfer heeft. CBS levert
// de nieuwste jaargangen vaak als lege plekken mee (arbeidsparticipatie en
// inkomen lopen twee jaar achter); die stonden bovenaan in de keuzelijst en
// werden dus standaard gekozen — een kaart zonder enig cijfer.
const jaren = computed(() => (index.value?.jaren ?? []).map(String)
  .filter((j) => Object.values(cbs.value?.buurten ?? {}).some((b) => uit(b, j) != null)).reverse());
const gemeenteWaarde = computed(() => uit(cbs.value?.gemeente.reeks, jaar.value));

function waardeVan(code: string) {
  return uit(cbs.value?.buurten[code], jaar.value);
}

// De kleurschaal loopt over de spreiding van de buurten zélf. Afzetten tegen
// het gemeentecijfer ging mis bij alles wat een aantal is: een buurt heeft
// altijd minder inwoners dan de hele gemeente, dus kwam elke buurt op -100%
// uit en werd de kaart overal even rood. Min-max binnen het gekozen jaar
// vergelijkt appels met appels en werkt voor aantallen én percentages.
const schaal = computed(() => {
  const waarden = Object.keys(cbs.value?.buurten ?? {})
    .map(waardeVan)
    .filter((w): w is number => w != null);
  if (!waarden.length) return null;
  return { min: Math.min(...waarden), max: Math.max(...waarden) };
});

// Eén kleur, van licht naar donker: donkerder is meer, niet beter of slechter
// (zoals op BuurtKaart en de regiokaart). Rood-geel-groen over alle buurten
// maakte van elk klein verschil een signaal.
const kleuren = ref<string[]>([]);
function kleurVoor(code: string): string {
  const w = waardeVan(code);
  const s = schaal.value;
  if (w == null || !s || !kleuren.value.length) return '#94a3b8';
  const t = s.max === s.min ? 0.5 : (w - s.min) / (s.max - s.min);
  return kleuren.value[Math.min(kleuren.value.length - 1, Math.floor(t * kleuren.value.length))];
}

// Uitersten voor de legenda: van laag naar hoog.
const legenda = computed(() => {
  const s = schaal.value;
  if (!s) return null;
  const fmt = (n: number) => n.toLocaleString('nl-NL');
  return { laag: fmt(s.min), hoog: fmt(s.max) };
});
const verloop = computed(() => `linear-gradient(to right, ${kleuren.value.join(', ')})`);

// Het antwoord boven de kaart: waar het hoogst en laagst is.
const kernzin = computed(() => {
  const feats = (geo.value?.features ?? []).map((f) => ({ type: 'Feature' as const, geometry: null,
    properties: { code: f.properties.code, naam: f.properties.naam, inwoners: null, w: { v: waardeVan(f.properties.code) } } }));
  const label = meta.value ? `${meta.value.label} (${jaar.value}${meta.value.eenheid ? `, ${meta.value.eenheid}` : ''})` : '';
  return buurtZin(label, '', buurtSpreiding(feats, 'v'), gemeenteWaarde.value ?? null);
});

function tekenKaart() {
  if (!kaart || !geo.value) return;
  const L = (window as any).L;
  if (!kleuren.value.length) kleuren.value = schaalKleuren(5);
  if (laag) laag.remove();
  laag = L.geoJSON(geo.value, {
    style: (f: any) => ({
      color: '#475569', weight: 1, fillColor: kleurVoor(f.properties.code), fillOpacity: 0.65,
    }),
    onEachFeature: (f: any, l: any) => {
      const w = waardeVan(f.properties.code);
      l.bindTooltip(`${esc(f.properties.naam)}: ${w != null ? w.toLocaleString('nl-NL') : '–'} ${esc(meta.value?.eenheid)}`);
      l.on('click', () => {
        gekozenBuurt.value = { code: f.properties.code, naam: f.properties.naam };
        requestAnimationFrame(tekenReeks);
      });
    },
  }).addTo(kaart);
}

function tekenReeks() {
  wis();
  if (!reeksCanvas.value || !gekozenBuurt.value || !cbs.value) return;
  const buurt = cbs.value.buurten[gekozenBuurt.value.code];
  const gem = cbs.value.gemeente.reeks;
  const labels = (index.value?.jaren ?? []).map(String).filter((j) => uit(buurt, j) != null || uit(gem, j) != null);
  const kleur = (n: string) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  maak(reeksCanvas.value, {
    type: 'line',
    data: { labels, datasets: [
      { label: gekozenBuurt.value.naam, data: labels.map((j) => uit(buurt, j)), borderColor: kleur('--serie-1'), tension: 0.2, spanGaps: true },
      { label: 'Gemeente', data: labels.map((j) => uit(gem, j)), borderColor: kleur('--text-muted'), borderDash: [5, 4], tension: 0.2, spanGaps: true },
    ] },
    options: { responsive: true, maintainAspectRatio: false, elements: { point: { radius: 2 } } },
  });
}

async function bouw() {
  ruimKaartOp();
  wis();
  fout.value = ''; ontbreekt.value = false; gekozenBuurt.value = null; geo.value = null; cbs.value = null;
  const code = gemeente.huidige?.code;
  if (!code) return;
  try {
    const [g, c, i, L] = await Promise.all([laadBuurten(code), laadBuurtReeks(code), laadBuurtIndex(), laadLeaflet()]);
    if (code !== gemeente.huidige?.code) return;
    if (!g || !c) { ontbreekt.value = true; return; }
    index.value = i;
    geo.value = g;
    cbs.value = c;
    // Eerst de indicator van de vorige gemeente, als die hier ook cijfers heeft.
    if (!indicatoren.value[indicator.value]) indicator.value = 'aantal_inwoners';
    await nextTick();
    if (!kaartEl.value) return;
    jaar.value = jaren.value[0] ?? '';
    kaart = L.map(kaartEl.value, { scrollWheelZoom: false });
    L.tileLayer(ACHTERGROND, {
      attribution: 'Kaart: PDOK · Cijfers: CBS', maxZoom: 18,
    }).addTo(kaart);
    tekenKaart();
    kaart.fitBounds(laag.getBounds());
    // Leaflet meet de container bij init; was die (nog) niet zichtbaar of
    // net van maat veranderd, dan staat de kaart verkeerd gecentreerd.
    // Hermeten zodra de maat wijzigt én kort na de mount.
    hermeetKlok = setTimeout(() => {
      if (!kaart) return;
      kaart.invalidateSize();
      kaart.fitBounds(laag.getBounds());
    }, 400);
    waarnemer = new ResizeObserver(() => kaart?.invalidateSize());
    waarnemer.observe(kaartEl.value!);
  } catch (e) { fout.value = e instanceof Error ? e.message : String(e); }
}
watch(() => gemeente.huidige?.code, bouw, { immediate: true });
watch([indicator, jaar], () => {
  if (!jaren.value.includes(jaar.value)) jaar.value = jaren.value[0] ?? '';
  tekenKaart();
  if (gekozenBuurt.value) requestAnimationFrame(tekenReeks);
});
onBeforeUnmount(ruimKaartOp);
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Wijken &amp; buurten — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">CBS-kerncijfers per buurt · donkerder is hoger, binnen de gemeente</p>

    <PaginaUitleg v-if="!ontbreekt && !fout">
      Op de kaart staan de CBS-kerncijfers per buurt: kies een indicator en een jaar, en klik op een
      buurt voor de tijdreeks naast het gemeentegemiddelde. De <strong>kleur</strong> is puur relatief —
      de schaal loopt van de laagste tot de hoogste buurtwaarde binnen {{ gemeente.huidige?.naam }} in
      dat jaar; de donkerste buurt heeft de hoogste waarde binnen déze gemeente. Dat is niet vanzelf
      beter of slechter, en het zegt niets over de positie ten opzichte van Nederland. In de <strong>jarenlijst</strong> staan alleen jaargangen
      waarin minstens één buurt een cijfer heeft; inkomen en arbeidsparticipatie lopen bij het CBS
      enkele jaren achter op nu. Een grijze buurt heeft geen cijfer: het CBS publiceerde het niet, of
      de buurt had dat jaar minder dan 200 inwoners. Dan tonen we behalve het inwonertal niets, ook als het
      CBS het wel publiceert, want bij zo weinig inwoners gaat een telling over herkenbare mensen. Grijs
      betekent onbekend, niet nul. De buurten zijn die van 2024. Veranderde een buurt van grens, dan begint of
      stopt haar tijdreeks daar: het is dan een ander gebied.
    </PaginaUitleg>

    <Terugval v-if="ontbreekt" soort="ontbreekt">Voor {{ gemeente.huidige?.naam }} zijn er geen buurtcijfers.</Terugval>
    <Terugval v-else-if="fout" soort="fout">{{ fout }}</Terugval>

    <template v-else>
      <p v-if="kernzin" class="kernzin">{{ kernzin }}</p>
      <div class="card blok">
        <div class="keuzes">
          <select v-model="indicator" class="veld">
            <option v-for="(m, k) in indicatoren" :key="k" :value="k">{{ m.label }}</option>
          </select>
          <select v-model="jaar" class="veld veld-klein">
            <option v-for="j in jaren" :key="j" :value="j">{{ j }}</option>
          </select>
          <span v-if="gemeenteWaarde != null" class="tekst">
            Gemeente: <strong>{{ gemeenteWaarde.toLocaleString('nl-NL') }}</strong> {{ meta?.eenheid }}
          </span>
        </div>
        <!-- Zonder legenda is een kleurverloop niet te lezen: de uitersten
             erbij maken duidelijk wat licht en donker betekenen. -->
        <div v-if="legenda" class="legenda">
          <span class="tekst">{{ legenda.laag }}</span>
          <span class="balk" :style="{ background: verloop }"></span>
          <span class="tekst">{{ legenda.hoog }}</span>
          <span class="tekst zwak">{{ meta?.eenheid }} · schaal over de buurten van {{ jaar }}</span>
        </div>
        <div ref="kaartEl" class="kaart"></div>
      </div>

      <div v-if="gekozenBuurt" class="card blok">
        <h3 class="kop">{{ gekozenBuurt.naam }} — {{ meta?.label }} <span class="tekst">({{ meta?.eenheid }})</span></h3>
        <div class="grafiek"><canvas ref="reeksCanvas"></canvas></div>
      </div>
      <p v-else class="tekst">Klik op een buurt voor de tijdreeks naast het gemeentegemiddelde.</p>
      <BronVermelding map="sociaal" :sleutels="['cbs_kwb', 'pdok_buurten']" />
    </template>
  </div>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.keuzes { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; }
.veld { padding: 8px 10px; font-size: var(--letter-gewoon); color: var(--text); background: var(--surface2);
  border: 1px solid var(--border); border-radius: var(--hoek-sm); max-width: 320px; }
.veld-klein { max-width: 110px; }
.legenda { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
.legenda .balk { width: 140px; height: 10px; border-radius: var(--hoek-xs); }
.legenda .zwak { color: var(--text-muted); }
.kaart { height: 440px; border-radius: var(--hoek-lg); }
.kop { font-size: var(--letter-basis); font-weight: 600; margin-bottom: 12px; }
.grafiek { height: 240px; }
.tekst { color: var(--text-muted); font-size: var(--letter-gewoon); }
</style>
