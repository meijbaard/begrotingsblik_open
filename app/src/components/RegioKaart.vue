<script setup lang="ts">
// De regiokaart van de sociale domeinen: elke vergelijkingsgemeente gekleurd
// naar één indicator, de eigen gemeente met een dikke rand.
//
// WAT DE KLEUR ZEGT
//   Donkerder is méér van de indicator, niet beter. Of meer gunstig is, staat
//   in de legenda erbij. Een rood-groene schaal zou een oordeel inkleuren dat
//   bij de helft van de indicatoren niet bestaat (meer mantelzorgers, meer
//   Wmo-cliënten: goed of slecht?). De klassen zijn kwantielen over de
//   gemeenten op de kaart; de kaart vergelijkt dus binnen deze regio, niet met
//   een landelijke norm.
//
// HET JAAR
//   De laatste periode waarin minstens de helft van de gemeenten een cijfer
//   heeft (laatsteGedeeld). De lezer kan een ander jaar kiezen.
//
// Opbouw en opruiming van Leaflet zoals in Stikstof.vue en GebiedKaart.vue:
// waarnemer en klok eerst, dan de kaart, en de variabele op null
// (scripts/kaartlevenscyclus.test.mjs).
import { ref, computed, watch, onBeforeUnmount } from 'vue';
import {
  laadGrenzen, sociaalWaarde, laatsteGedeeld, klassen, klasseVan, toon, OntbrekendeData,
  type SociaalData, type GrenzenData,
} from '@/lib/sociaal';
import { laadLeaflet, ACHTERGROND, esc, schaalKleuren } from '@/lib/leaflet';

const props = withDefaults(defineProps<{
  data: SociaalData;
  /** De indicatoren waaruit de lezer kiest; de eerste staat bij het openen aan. */
  indicatoren: string[];
  /** De eigen gemeente (GM-code). */
  eigen: string | null;
  /** De leden van de eigen regio (GM-codes); bepalen mee welke provincies op
   *  de kaart komen. */
  regioLeden?: string[];
  hoogte?: number;
}>(), { hoogte: 440 });
// Zonder grenzenbestand is er geen kaart, en dat is geen fout: de ouder
// laat de kaart dan weg in plaats van een foutmelding te tonen.
const emit = defineEmits<{ geenKaart: [] }>();

const kaartEl = ref<HTMLDivElement>();
const grenzen = ref<GrenzenData | null>(null);
const fout = ref('');
const indicator = ref(props.indicatoren[0] ?? '');
const periode = ref('');
watch(() => props.indicatoren, (l) => { if (!l.includes(indicator.value)) indicator.value = l[0] ?? ''; });

const veld = computed(() => props.data.metadata.velden[indicator.value]);
// WELKE GEMEENTEN OP DE KAART
//   Het grenzenbestand bevat elke gemeente die het dashboard ergens kent: de
//   Utrechtse én Holland Rijnland. Bij Kaag en Braassem stonden daardoor de
//   Utrechtse gemeenten op de kaart, bij Woudenberg die van Holland Rijnland.
//   Nu: de provincie van de eigen gemeente, plus de provincies waarin haar
//   regiogenoten liggen (Regio Amersfoort reikt tot Barneveld en Nijkerk in
//   Gelderland). Zonder eigen gemeente of provincie: alles, zoals voorheen.
const provincies = computed(() => {
  const g = props.data.gebieden;
  const eigenProv = props.eigen ? g[props.eigen]?.provincie : undefined;
  if (!eigenProv) return null;
  return new Set([eigenProv, ...(props.regioLeden ?? []).map((c) => g[c]?.provincie).filter(Boolean)]);
});
const opKaart = (c: string) => Boolean(props.data.gebieden[c])
  && (!provincies.value || provincies.value.has(props.data.gebieden[c]?.provincie ?? ''));
const codes = computed(() => (grenzen.value?.features ?? []).map((f) => f.properties.code).filter(opKaart));
const perioden = computed(() => (props.data.metadata.perioden[indicator.value] ?? [])
  .filter((p) => codes.value.some((c) => sociaalWaarde(props.data, c, indicator.value, p.code) != null)));
watch([indicator, codes], () => {
  periode.value = laatsteGedeeld(props.data, indicator.value, codes.value)?.code ?? perioden.value.at(-1)?.code ?? '';
}, { immediate: true });
const periodeLabel = computed(() => perioden.value.find((p) => p.code === periode.value)?.label ?? '');

const waarden = computed(() => Object.fromEntries(codes.value.map((c) =>
  [c, sociaalWaarde(props.data, c, indicator.value, periode.value)])) as Record<string, number | null>);
const grenzenKlassen = computed(() => klassen(Object.values(waarden.value)));
const kleuren = ref<string[]>([]);
const kleurVoor = (w: number | null) => (w == null ? 'transparent' : kleuren.value[klasseVan(w, grenzenKlassen.value)]);

const legenda = computed(() => {
  const g = grenzenKlassen.value;
  const e = veld.value?.eenheid ?? '';
  const vals = Object.values(waarden.value).filter((x): x is number => x != null);
  if (!vals.length) return [];
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const randen = [min, ...g, max];
  return kleuren.value.slice(0, g.length + 1).map((k, i) => ({
    kleur: k, tekst: i === g.length ? `${toon(randen[i], e)} – ${toon(randen[i + 1], e)}` : `${toon(randen[i], e)} – < ${toon(randen[i + 1], e)}`,
  }));
});
const richtingTekst = computed(() => (veld.value?.richting === 'hoger' ? 'Hoger is gunstig.'
  : veld.value?.richting === 'lager' ? 'Lager is gunstig.' : 'Hoger is niet vanzelf beter of slechter.'));

const rangorde = computed(() => {
  const r = Object.entries(waarden.value).filter(([, v]) => v != null).sort((a, b) => (b[1]! - a[1]!));
  const i = r.findIndex(([c]) => c === props.eigen);
  return i < 0 ? null : { plek: i + 1, van: r.length };
});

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
  if (!kaart || !grenzen.value) return;
  laag?.remove();
  const e = veld.value?.eenheid ?? '';
  const rand = getComputedStyle(document.documentElement).getPropertyValue('--text').trim() || '#222';
  laag = L.geoJSON(grenzen.value as any, {
    filter: (f: any) => opKaart(f.properties.code),
    style: (f: any) => {
      const eigen = f.properties.code === props.eigen;
      const w = waarden.value[f.properties.code];
      return {
        color: eigen ? rand : '#ffffff', weight: eigen ? 3 : 0.8, opacity: 1,
        fillColor: kleurVoor(w ?? null), fillOpacity: w == null ? 0 : 0.82,
        dashArray: w == null ? '3 3' : undefined,
      };
    },
    onEachFeature: (f: any, lay: any) => {
      const w = waarden.value[f.properties.code];
      lay.bindTooltip(`<strong>${esc(f.properties.naam)}</strong><br>${esc(w == null ? 'geen cijfer' : toon(w, e))}`
        + `<br><span>${esc(periodeLabel.value)}</span>`, { sticky: true });
    },
  }).addTo(kaart);
  if (props.eigen) laag.eachLayer((l: any) => { if (l.feature?.properties.code === props.eigen) l.bringToFront(); });
}

async function bouw() {
  try {
    // Eerst de grenzen, dan pas Leaflet: zonder grenzen hoeft Leaflet niet
    // geladen te worden.
    let g: GrenzenData;
    try { g = await laadGrenzen(); } catch (e) {
      if (e instanceof OntbrekendeData) { emit('geenKaart'); return; }
      throw e;
    }
    const L = await laadLeaflet();
    grenzen.value = g;
    if (!kaartEl.value) return;
    kleuren.value = schaalKleuren(5);
    kaart = L.map(kaartEl.value, { scrollWheelZoom: false, zoomSnap: 0.25 });
    L.tileLayer(ACHTERGROND, { attribution: 'Kaart: PDOK · Grenzen: CBS', maxZoom: 14 }).addTo(kaart);
    teken(L);
    const pas = () => { if (kaart && laag) kaart.fitBounds(laag.getBounds(), { padding: [8, 8] }); };
    pas();
    hermeetKlok = setTimeout(() => { if (!kaart) return; kaart.invalidateSize(); pas(); }, 400);
    waarnemer = new ResizeObserver(() => kaart?.invalidateSize());
    waarnemer.observe(kaartEl.value);
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
}
watch(kaartEl, (el) => { if (el && !kaart) bouw(); });
watch([indicator, periode, () => props.eigen], async () => { if (kaart) teken(await laadLeaflet()); });
onBeforeUnmount(ruimKaartOp);
</script>

<template>
  <div class="regiokaart">
    <div class="keuzes">
      <label v-if="indicatoren.length > 1">
        <span class="sr-only">Indicator</span>
        <select v-model="indicator" class="veld">
          <option v-for="i in indicatoren" :key="i" :value="i">{{ data.metadata.velden[i]?.label ?? i }}</option>
        </select>
      </label>
      <label v-if="perioden.length > 1">
        <span class="sr-only">Jaar</span>
        <select v-model="periode" class="veld">
          <option v-for="p in [...perioden].reverse()" :key="p.code" :value="p.code">{{ p.label }}</option>
        </select>
      </label>
      <span v-if="rangorde" class="plek">
        {{ data.gebieden[eigen!]?.naam }}: plek {{ rangorde.plek }} van {{ rangorde.van }} (hoogste eerst)
      </span>
    </div>
    <p v-if="fout" class="fout">De kaart kon niet laden: {{ fout }}</p>
    <div ref="kaartEl" class="kaart" :style="{ height: `${hoogte}px` }" role="img"
         :aria-label="`Kaart van de regio: ${veld?.label ?? ''}, ${periodeLabel}`" />
    <div class="legenda" aria-hidden="true">
      <span v-for="l in legenda" :key="l.tekst" class="stap"><i :style="{ background: l.kleur }" />{{ l.tekst }}</span>
      <span class="stap"><i class="leeg" />geen cijfer</span>
    </div>
    <p class="voet">
      {{ veld?.label }}, {{ periodeLabel }}. Donkerder is meer. {{ richtingTekst }} De kleurklassen
      verdelen de gemeenten op de kaart in vijf even grote groepen, dus de kaart vergelijkt binnen deze
      regio. De eigen gemeente heeft een dikke rand.
    </p>
    <!-- De kaart als tabel voor wie hem niet kan zien. -->
    <details class="als-tabel">
      <summary>Toon als tabel</summary>
      <div class="tabel-wrap">
      <table class="tabel">
        <thead><tr><th>Gemeente</th><th class="num">{{ veld?.label }} ({{ periodeLabel }})</th></tr></thead>
        <tbody>
          <tr v-for="[c, v] in Object.entries(waarden).sort((a, b) => (b[1] ?? -Infinity) - (a[1] ?? -Infinity))"
              :key="c" :class="{ eigen: c === eigen }">
            <td>{{ data.gebieden[c]?.naam ?? c }}</td><td class="num">{{ toon(v, veld?.eenheid ?? '') }}</td>
          </tr>
        </tbody>
      </table>
      </div>
    </details>
  </div>
</template>

<style scoped>
.keuzes { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; margin-bottom: 10px; }
.plek { font-size: var(--letter-klein); color: var(--text-muted); }
.kaart { width: 100%; border-radius: var(--hoek-s, 8px); overflow: hidden; background: var(--surface2); }
.legenda { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 8px; font-size: var(--letter-klein); color: var(--text-muted); }
.stap { display: inline-flex; align-items: center; gap: 5px; font-variant-numeric: tabular-nums; }
.stap i { width: 14px; height: 10px; border-radius: 2px; display: inline-block; }
.stap i.leeg { border: 1px dashed var(--text-muted); }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; max-width: var(--maat); }
.fout { font-size: var(--letter-klein); color: var(--red); }
.als-tabel { margin-top: 8px; font-size: var(--letter-klein); }
.als-tabel summary { cursor: pointer; color: var(--text-muted); }
.tabel tr.eigen td { font-weight: 600; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
</style>
