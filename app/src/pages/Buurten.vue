<script setup lang="ts">
// Wijken & buurten: CBS-kerncijfers per buurt op de kaart. Leaflet komt uit
// vendor/leaflet/, runtime geladen. Kleur = één tint van
// licht (laagste buurt) naar donker (hoogste buurt) binnen de gemeente.
// Klik op een buurt voor de tijdreeks naast het gemeentegemiddelde.
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { laadJsData } from '@/lib/jsdata';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, heeft, type Manifest } from '@/lib/findata';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import { buurtSpreiding, buurtZin } from '@/lib/sociaal';
import { esc, schaalKleuren } from '@/lib/leaflet';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();


interface Indicator { label: string; eenheid: string; hoog_is_slecht: boolean }
interface Cbs {
  metadata: { indicatoren: Record<string, Indicator> };
  gemeente: { naam: string; tijdreeksen: Record<string, Record<string, number>> };
  buurten: Record<string, { naam: string; tijdreeksen: Record<string, Record<string, number>> }>;
}

const gemeente = useGemeente();
const fout = ref('');
const cbs = ref<Cbs | null>(null);
const geo = ref<GeoJSON.FeatureCollection | null>(null);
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

// Capability in plaats van een hardcoded slug: krijgt een tweede gemeente
// ooit buurtdata, dan is dat één regel in haar manifest — en de zijbalk dimt
// het menu-item op dezelfde vlag.
const manifest = ref<Manifest | null>(null);
watch(() => gemeente.actief, async (slug) => {
  manifest.value = null;
  if (!slug) return;
  try { manifest.value = (await laadFinData(slug)).manifest; } catch { /* terugvalkaart */ }
}, { immediate: true });
const eigen = computed(() => !!manifest.value && heeft(manifest.value, 'buurten'));
const indicatoren = computed(() => cbs.value?.metadata.indicatoren ?? {});
const meta = computed(() => indicatoren.value[indicator.value]);
// Alleen jaren waarin minstens één buurt écht een cijfer heeft. CBS levert
// de nieuwste jaargangen vaak als lege plekken mee (arbeidsparticipatie en
// inkomen lopen twee jaar achter); die stonden bovenaan in de keuzelijst en
// werden dus standaard gekozen — een kaart zonder enig cijfer.
const jaren = computed(() => {
  const per = new Set<string>();
  for (const b of Object.values(cbs.value?.buurten ?? {})) {
    for (const [j, w] of Object.entries(b.tijdreeksen[indicator.value] ?? {})) {
      if (w != null) per.add(j);
    }
  }
  return [...per].sort().reverse();
});
const gemeenteWaarde = computed(() =>
  cbs.value?.gemeente.tijdreeksen[indicator.value]?.[jaar.value]);

function waardeVan(code: string) {
  return cbs.value?.buurten[code]?.tijdreeksen[indicator.value]?.[jaar.value];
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
  // De namen staan in de buurtgrenzen; in de CBS-cijfers is de naam de code.
  const namen = new Map((geo.value?.features ?? []).map((f) => [f.properties?.buurtcode, f.properties?.buurtnaam]));
  const feats = Object.entries(cbs.value?.buurten ?? {}).map(([code, x]) => ({ type: 'Feature' as const, geometry: null,
    properties: { code, naam: String(namen.get(code) ?? x.naam), inwoners: null, w: { v: x.tijdreeksen[indicator.value]?.[jaar.value] ?? null } } }));
  const label = meta.value ? `${meta.value.label} (${jaar.value}${meta.value.eenheid ? `, ${meta.value.eenheid}` : ''})` : '';
  return buurtZin(label, '', buurtSpreiding(feats, 'v'), gemeenteWaarde.value ?? null);
});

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

function tekenKaart() {
  if (!kaart || !geo.value) return;
  const L = (window as any).L;
  if (!kleuren.value.length) kleuren.value = schaalKleuren(5);
  if (laag) laag.remove();
  laag = L.geoJSON(geo.value, {
    style: (f: any) => ({
      color: '#475569', weight: 1, fillColor: kleurVoor(f.properties.buurtcode), fillOpacity: 0.65,
    }),
    onEachFeature: (f: any, l: any) => {
      const w = waardeVan(f.properties.buurtcode);
      l.bindTooltip(`${esc(f.properties.buurtnaam)}: ${w != null ? w.toLocaleString('nl-NL') : '–'} ${esc(meta.value?.eenheid)}`);
      l.on('click', () => {
        gekozenBuurt.value = { code: f.properties.buurtcode, naam: f.properties.buurtnaam };
        requestAnimationFrame(tekenReeks);
      });
    },
  }).addTo(kaart);
}

function tekenReeks() {
  wis();
  if (!reeksCanvas.value || !gekozenBuurt.value || !cbs.value) return;
  const buurt = cbs.value.buurten[gekozenBuurt.value.code]?.tijdreeksen[indicator.value] ?? {};
  const gem = cbs.value.gemeente.tijdreeksen[indicator.value] ?? {};
  const labels = [...new Set([...Object.keys(buurt), ...Object.keys(gem)])].sort();
  const kleur = (n: string) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  maak(reeksCanvas.value, {
    type: 'line',
    data: { labels, datasets: [
      { label: gekozenBuurt.value.naam, data: labels.map((j) => buurt[j] ?? null), borderColor: kleur('--serie-1'), tension: 0.2, spanGaps: true },
      { label: 'Gemeente', data: labels.map((j) => gem[j] ?? null), borderColor: kleur('--text-muted'), borderDash: [5, 4], tension: 0.2, spanGaps: true },
    ] },
    options: { responsive: true, maintainAspectRatio: false, elements: { point: { radius: 2 } } },
  });
}

// Een `window.NAAM = …`-databestand als gegevens lezen, zonder het uit te
// voeren (lib/jsdata.ts; geen 'unsafe-eval' in de CSP nodig).
const laadGlobal = laadJsData;

// Niet aan onMounted hangen: het manifest (en dus `eigen`) komt async binnen,
// en bij mount is die nog false — de kaart kwam er dan nooit. De watch vuurt
// zodra de capability bevestigd is; de gestartVlag voorkomt een tweede
// initialisatie als de gebruiker heen en weer wisselt.
let gestart = false;
watch(eigen, async (ja) => {
  if (!ja || gestart) return;
  gestart = true;
  // De buurtbestanden staan in de map van de gemeente zelf. De globale namen (BUURTEN_WB, CBS_WB) zijn
  // historisch en tellen hier niet, laadJsData leest ze alleen uit.
  const slug = gemeente.actief;
  try {
    const [g, c, L] = await Promise.all([
      laadGlobal<GeoJSON.FeatureCollection>(`/data/gemeenten/${slug}/${slug}_buurten.js`, 'BUURTEN_WB'),
      laadGlobal<Cbs>(`/data/gemeenten/${slug}/${slug}_cbs.js`, 'CBS_WB'),
      laadLeaflet(),
    ]);
    geo.value = g;
    cbs.value = c;
    jaar.value = jaren.value[0] ?? '';
    kaart = L.map(kaartEl.value, { scrollWheelZoom: false });
    L.tileLayer('https://service.pdok.nl/brt/achtergrondkaart/wmts/v2_0/grijs/EPSG:3857/{z}/{x}/{y}.png', {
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
});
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

    <PaginaUitleg v-if="eigen && !fout">
      Op de kaart staan de CBS-kerncijfers per buurt: kies een indicator en een jaar, en klik op een
      buurt voor de tijdreeks naast het gemeentegemiddelde. De <strong>kleur</strong> is puur relatief —
      de schaal loopt van de laagste tot de hoogste buurtwaarde binnen {{ gemeente.huidige?.naam }} in
      dat jaar; de donkerste buurt heeft de hoogste waarde binnen déze gemeente. Dat is niet vanzelf
      beter of slechter, en het zegt niets over de positie ten opzichte van Nederland. In de <strong>jarenlijst</strong> staan alleen jaargangen
      waarin minstens één buurt een cijfer heeft; inkomen en arbeidsparticipatie lopen bij het CBS
      enkele jaren achter op nu. Een grijze buurt heeft geen cijfer: het CBS publiceerde het niet, of
      de buurt had dat jaar minder dan 200 inwoners. Dan tonen we behalve het inwonertal niets, ook als het
      CBS het wel publiceert, want bij zo weinig inwoners gaat een telling over herkenbare mensen. Grijs
      betekent onbekend, niet nul.
    </PaginaUitleg>

    <div v-if="!eigen" class="card"><span class="badge badge-orange">Niet beschikbaar</span>
      <p class="tekst">De buurtkaart is er alleen voor gemeenten met ingelezen CBS-buurtdata (nu Woudenberg).</p></div>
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
    </template>
  </div>
</template>

<style scoped>
.kernzin { font-size: 15px; line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.keuzes { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; }
.veld { padding: 8px 10px; font-size: 13px; color: var(--text); background: var(--surface2);
  border: 1px solid var(--border); border-radius: var(--hoek-sm); max-width: 320px; }
.veld-klein { max-width: 110px; }
.legenda { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
.legenda .balk { width: 140px; height: 10px; border-radius: var(--hoek-xs); }
.legenda .zwak { color: var(--text-muted); }
.kaart { height: 440px; border-radius: var(--hoek-lg); }
.kop { font-size: 14px; font-weight: 600; margin-bottom: 12px; }
.grafiek { height: 240px; }
.tekst { color: var(--text-muted); font-size: 12.5px; }
</style>
