<script setup lang="ts">
// De buurtkaart van de sociale domeinen: de buurten van de eigen gemeente,
// gekleurd naar één indicator, met per buurt alle indicatoren van de pagina
// naast het gemeentecijfer.
//
// WAAR DE DATA VANDAAN KOMT
//   data/buurten/kaart/<code>.json, voor elke gemeente (scripts/fetch_buurten.py).
//
// WAT DE KLEUR ZEGT
//   Zoals op de regiokaart: donkerder is meer, niet beter, en de klassen zijn
//   kwantielen over de buurten van deze gemeente. Een grijze stippelbuurt
//   heeft geen cijfer, meestal omdat er te weinig mensen wonen: onbekend, niet
//   nul.
//
// Opruimen zoals in RegioKaart.vue (scripts/kaartlevenscyclus.test.mjs).
import { ref, computed, watch, onBeforeUnmount } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadBuurten, klassen, klasseVan, toon, buurtSpreiding, buurtZin, type BuurtData, type BuurtFeature } from '@/lib/sociaal';
import { laadLeaflet, ACHTERGROND, esc, schaalKleuren } from '@/lib/leaflet';
import Terugval from '@/components/Terugval.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';

const props = withDefaults(defineProps<{
  /** Sleutels uit metadata.velden van data/buurten/index.json; de eerste staat aan. */
  velden: string[];
  hoogte?: number;
}>(), { hoogte: 480 });

const gemeente = useGemeente();
const data = ref<BuurtData | null>(null);
const ontbreekt = ref(false);
const fout = ref('');
const indicator = ref(props.velden[0] ?? '');
const gekozen = ref<string | null>(null);
const kaartEl = ref<HTMLDivElement>();

const beschikbaar = computed(() => props.velden.filter((v) => data.value?.metadata.velden[v]
  && data.value.features.some((f) => f.properties.w[v] != null)));
const veld = computed(() => data.value?.metadata.velden[indicator.value]);
const waardeVan = (f: BuurtFeature) => f.properties.w[indicator.value] ?? null;
const grenzen = computed(() => klassen((data.value?.features ?? []).map(waardeVan)));
const kleuren = ref<string[]>([]);
const gemeenteWaarde = computed(() => data.value?.gemeente.waarden[indicator.value] ?? null);

const legenda = computed(() => {
  const vals = (data.value?.features ?? []).map(waardeVan).filter((x): x is number => x != null);
  if (!vals.length) return [];
  const g = grenzen.value;
  const randen = [Math.min(...vals), ...g, Math.max(...vals)];
  const e = veld.value?.eenheid ?? '';
  return kleuren.value.slice(0, g.length + 1).map((k, i) => ({ kleur: k, tekst: `${toon(randen[i], e)} – ${toon(randen[i + 1], e)}` }));
});
const richtingTekst = computed(() => (veld.value?.richting === 'hoger' ? 'hoger is gunstig'
  : veld.value?.richting === 'lager' ? 'lager is gunstig' : 'hoger is niet vanzelf beter of slechter'));

const gesorteerd = computed(() => [...(data.value?.features ?? [])].filter((f) => !f.properties.klein)
  .sort((a, b) => (waardeVan(b) ?? -Infinity) - (waardeVan(a) ?? -Infinity)));
// Het antwoord boven de kaart: waar het hoogst en laagst
// is, volgt de gekozen indicator.
const kernzin = computed(() => buurtZin(veld.value?.label ?? '', veld.value?.eenheid ?? '',
  buurtSpreiding(data.value?.features ?? [], indicator.value), gemeenteWaarde.value));
const buurt = computed(() => data.value?.features.find((f) => f.properties.code === gekozen.value) ?? null);

// ── Leaflet ───────────────────────────────────────────────────────────────
let kaart: any = null;
let laag: any = null;
let waarnemer: ResizeObserver | null = null;
let hermeetKlok: ReturnType<typeof setTimeout> | undefined;

function ruimKaartOp() {
  clearTimeout(hermeetKlok);
  waarnemer?.disconnect();
  waarnemer = null;
  kaart?.remove();
  kaart = null;
  laag = null;
}

function teken(L: any) {
  if (!kaart || !data.value) return;
  laag?.remove();
  const e = veld.value?.eenheid ?? '';
  const nadruk = getComputedStyle(document.documentElement).getPropertyValue('--text').trim() || '#222';
  laag = L.geoJSON({ type: 'FeatureCollection', features: data.value.features } as any, {
    style: (f: any) => {
      const w = f.properties.w[indicator.value] ?? null;
      const actief = f.properties.code === gekozen.value;
      return {
        color: actief ? nadruk : '#ffffff', weight: actief ? 3 : 0.8, opacity: 1,
        fillColor: w == null ? 'transparent' : kleuren.value[klasseVan(w, grenzen.value)],
        fillOpacity: w == null ? 0 : 0.8, dashArray: w == null ? '3 3' : undefined,
      };
    },
    onEachFeature: (f: any, lay: any) => {
      const w = f.properties.w[indicator.value] ?? null;
      const leeg = f.properties.klein ? `minder dan ${data.value?.metadata.min_inwoners ?? 200} inwoners: geen cijfers` : 'geen cijfer';
      lay.bindTooltip(`<strong>${esc(f.properties.naam)}</strong><br>${esc(w == null ? leeg : toon(w, e))}`, { sticky: true });
      lay.on('click', () => { gekozen.value = f.properties.code; });
    },
  }).addTo(kaart);
}

async function bouw() {
  ruimKaartOp();
  data.value = null; ontbreekt.value = false; fout.value = ''; gekozen.value = null;
  const code = gemeente.huidige?.code;
  if (!code) return;
  try {
    const [d, L] = await Promise.all([laadBuurten(code), laadLeaflet()]);
    if (code !== gemeente.huidige?.code) return;
    if (!d) { ontbreekt.value = true; return; }
    data.value = d;
    if (!beschikbaar.value.includes(indicator.value)) indicator.value = beschikbaar.value[0] ?? indicator.value;
    kleuren.value = schaalKleuren(5);
    await new Promise((r) => requestAnimationFrame(r));
    if (!kaartEl.value) return;
    kaart = L.map(kaartEl.value, { scrollWheelZoom: false });
    L.tileLayer(ACHTERGROND, { attribution: 'Kaart: PDOK · Cijfers: CBS, RIVM', maxZoom: 18 }).addTo(kaart);
    teken(L);
    const pas = () => { if (kaart && laag) kaart.fitBounds(laag.getBounds(), { padding: [6, 6] }); };
    pas();
    hermeetKlok = setTimeout(() => { if (!kaart) return; kaart.invalidateSize(); pas(); }, 400);
    waarnemer = new ResizeObserver(() => kaart?.invalidateSize());
    waarnemer.observe(kaartEl.value);
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
}
watch(() => gemeente.huidige?.code, bouw, { immediate: true });
watch([indicator, gekozen], async () => { if (kaart) teken(await laadLeaflet()); });
onBeforeUnmount(ruimKaartOp);
</script>

<template>
  <div class="buurtkaart">
    <Terugval v-if="ontbreekt" soort="ontbreekt">
      Voor {{ gemeente.huidige?.naam }} zijn de buurtcijfers nog niet opgehaald.
    </Terugval>
    <Terugval v-else-if="fout" soort="fout">{{ fout }}</Terugval>
    <!-- Het bestand is er, maar zonder deze velden: opgehaald vóór ze erbij
         kwamen. Liever dat zeggen dan een lege keuzelijst. -->
    <Terugval v-else-if="data && !beschikbaar.length" soort="ontbreekt">
      De buurtcijfers van {{ gemeente.huidige?.naam }} hebben deze indicatoren nog niet.
    </Terugval>
    <template v-else>
      <p v-if="kernzin" class="kernzin">{{ kernzin }}</p>
      <div class="keuzes" v-if="data">
        <label>
          <span class="sr-only">Indicator</span>
          <select v-model="indicator" class="veld">
            <option v-for="v in beschikbaar" :key="v" :value="v">{{ data.metadata.velden[v].label }}</option>
          </select>
        </label>
        <span class="gem">{{ gemeente.huidige?.naam }} als geheel: <strong>{{ toon(gemeenteWaarde, veld?.eenheid ?? '') }}</strong></span>
      </div>
      <div class="raster">
        <div>
          <div ref="kaartEl" class="kaart" :style="{ height: `${hoogte}px` }" role="img"
               :aria-label="`Buurtkaart: ${veld?.label ?? ''}`" />
          <div class="legenda" aria-hidden="true">
            <span v-for="l in legenda" :key="l.tekst" class="stap"><i :style="{ background: l.kleur }" />{{ l.tekst }}</span>
            <span class="stap"><i class="leeg" />geen cijfer, of minder dan {{ data?.metadata.min_inwoners ?? 200 }} inwoners</span>
          </div>
        </div>
        <aside class="paneel" v-if="data">
          <template v-if="buurt">
            <div class="paneel-kop">
              <h4>{{ buurt.properties.naam }}</h4>
              <button class="pil" @click="gekozen = null">Sluiten</button>
            </div>
            <p class="sub" v-if="buurt.properties.inwoners">{{ buurt.properties.inwoners.toLocaleString('nl-NL') }} inwoners</p>
            <div class="tabel-wrap">
            <table class="tabel">
              <thead><tr><th></th><th class="num">Buurt</th><th class="num">Gemeente</th></tr></thead>
              <tbody>
                <tr v-for="v in beschikbaar" :key="v" :class="{ eigen: v === indicator }">
                  <td>{{ data.metadata.velden[v].label }}</td>
                  <td class="num">{{ toon(buurt.properties.w[v], data.metadata.velden[v].eenheid) }}</td>
                  <td class="num">{{ toon(data.gemeente.waarden[v], data.metadata.velden[v].eenheid) }}</td>
                </tr>
              </tbody>
            </table>
            </div>
          </template>
          <template v-else>
            <h4>Buurten op volgorde</h4>
            <p class="sub">Klik op een buurt op de kaart of hier voor alle cijfers.</p>
            <ol class="lijst">
              <li v-for="f in gesorteerd" :key="f.properties.code">
                <button class="link" @click="gekozen = f.properties.code">{{ f.properties.naam }}</button>
                <span class="num">{{ toon(waardeVan(f), veld?.eenheid ?? '') }}</span>
              </li>
            </ol>
          </template>
        </aside>
      </div>
      <p class="voet" v-if="data">
        {{ veld?.label }}: donkerder is meer, {{ richtingTekst }}. De klassen verdelen de buurten van
        {{ gemeente.huidige?.naam }} in even grote groepen; de kaart zegt dus welke buurten er binnen de
        gemeente uitspringen, niet hoe ze tegen Nederland afsteken. Buurten met minder dan
        {{ data.metadata.min_inwoners ?? 200 }} inwoners tonen we zonder cijfers, ook als de bron ze publiceert:
        daar gaat een cijfer over een handvol herkenbare mensen. Buurtindeling {{ data.metadata.indeling }}.
      </p>
      <Cijferuitleg v-if="veld" map="sociaal" :duiding="veld.duiding" kop="Hoe is dit per buurt bepaald?" />
    </template>
  </div>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 12px; max-width: 72ch; text-wrap: pretty; }
.keuzes { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; margin-bottom: 10px; }
.gem { font-size: var(--letter-gewoon); color: var(--text-muted); }
.raster { display: grid; grid-template-columns: minmax(0, 2fr) minmax(220px, 1fr); gap: 16px; }
@media (max-width: 860px) { .raster { grid-template-columns: 1fr; } }
.kaart { width: 100%; border-radius: var(--hoek-s, 8px); overflow: hidden; background: var(--surface2); }
.paneel { font-size: var(--letter-gewoon); max-height: 540px; overflow: auto; }
.paneel h4 { font-size: var(--letter-gewoon); font-weight: 600; margin-bottom: 4px; }
.paneel-kop { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
.sub { font-size: var(--letter-klein); color: var(--text-muted); margin-bottom: 8px; }
.lijst { list-style: decimal; padding-left: 22px; margin: 0; }
.lijst li { display: flex; justify-content: space-between; gap: 8px; padding: 2px 0; border-bottom: 1px solid var(--border); }
.lijst li::marker { color: var(--text-muted); }
.link { background: none; border: 0; padding: 0; color: inherit; text-align: left; cursor: pointer; font: inherit; }
.link:hover, .link:focus-visible { text-decoration: underline; }
.num { font-variant-numeric: tabular-nums; text-align: right; white-space: nowrap; }
.tabel tr.eigen td { font-weight: 600; }
.legenda { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 8px; font-size: var(--letter-klein); color: var(--text-muted); }
.stap { display: inline-flex; align-items: center; gap: 5px; font-variant-numeric: tabular-nums; }
.stap i { width: 14px; height: 10px; border-radius: 2px; display: inline-block; }
.stap i.leeg { border: 1px dashed var(--text-muted); }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 8px; max-width: var(--maat); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
</style>
