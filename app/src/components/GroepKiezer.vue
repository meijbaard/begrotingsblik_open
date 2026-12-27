<script setup lang="ts">
// Met wie je vergelijkt. De keuze geldt voor de hele site (stores/vergelijk.ts).
import { computed, ref } from 'vue';
import { X } from '@lucide/vue';
import { useVergelijk } from '@/stores/vergelijk';
import { zoekGemeenten } from '@/lib/zoekgemeente';
import { kiesGroep, MAX_ZELF, type Keuze, type Regio } from '@/lib/vergelijkgroep';
import type { Iv3GemeenteInfo, Iv3Index } from '@/lib/iv3';

const props = defineProps<{ index: Iv3Index; eigen: Iv3GemeenteInfo; regios: Regio[] }>();
const winkel = useVergelijk();

// Wat er werkelijk geldt: een regio uit andermans link valt terug op de standaard.
const actief = computed(() => kiesGroep(props.index, props.eigen, winkel.keuze, props.regios));
const opties = computed<{ sleutel: string; label: string; keuze: Keuze }[]>(() => [
  { sleutel: 'vergelijkbaar', label: 'Vergelijkbare gemeenten', keuze: { soort: 'vergelijkbaar' } },
  ...props.regios.map((r) => ({ sleutel: r.id, label: r.naam, keuze: { soort: 'regio' as const, id: r.id } })),
  { sleutel: 'provincie', label: props.eigen.provincie, keuze: { soort: 'provincie' } },
  { sleutel: 'nederland', label: 'Nederland', keuze: { soort: 'nederland' } },
]);
const aan = computed(() => (zelfOpen.value ? 'zelf' : actief.value.regio?.id ?? actief.value.soort));

const zelfOpen = ref(winkel.keuze.soort === 'zelf');
const vraag = ref('');
const codes = computed(() => (winkel.keuze.soort === 'zelf' ? winkel.keuze.codes : []));
const gekozen = computed(() => codes.value.flatMap((c) => props.index.gemeenten.find((g) => g.code === c) ?? []));
const nu = computed(() => Math.max(...props.index.selectie.jaren));
const treffers = computed(() => (vraag.value.trim()
  ? zoekGemeenten(props.index.gemeenten
    .filter((g) => g.jaren.includes(nu.value) && g.code !== props.eigen.code && !codes.value.includes(g.code))
    .map((g) => ({ slug: g.code, naam: g.naam, provincie: g.provincie })), vraag.value, 6)
  : []));

function kies(k: Keuze) { zelfOpen.value = false; winkel.kies(k); }
function voegToe(code: string) {
  vraag.value = '';
  winkel.kies({ soort: 'zelf', codes: [...codes.value, code].slice(0, MAX_ZELF) });
}
function haalWeg(code: string) {
  const over = codes.value.filter((c) => c !== code);
  winkel.kies(over.length ? { soort: 'zelf', codes: over } : { soort: 'vergelijkbaar' });
}
</script>

<template>
  <div class="groep">
    <div class="pillen" role="group" aria-label="Vergelijk met">
      <button v-for="o in opties" :key="o.sleutel" type="button" class="pil" :class="{ actief: aan === o.sleutel }"
              :aria-pressed="aan === o.sleutel" @click="kies(o.keuze)">{{ o.label }}</button>
      <button type="button" class="pil" :class="{ actief: aan === 'zelf' }" :aria-pressed="aan === 'zelf'"
              @click="zelfOpen = true">Zelf kiezen</button>
    </div>
    <div v-if="zelfOpen" class="zelf">
      <button v-for="g in gekozen" :key="g.code" type="button" class="btn lid" :aria-label="`${g.naam} weghalen`"
              @click="haalWeg(g.code)">{{ g.naam }} <X :size="13" aria-hidden="true" /></button>
      <template v-if="codes.length < MAX_ZELF">
        <input v-model="vraag" class="veld" type="text" autocomplete="off" aria-label="Gemeente toevoegen"
               :placeholder="`Voeg een gemeente toe (hooguit ${MAX_ZELF})`"
               @keydown.enter.prevent="treffers[0] && voegToe(treffers[0].slug)">
        <button v-for="g in treffers" :key="g.slug" type="button" class="btn" @click="voegToe(g.slug)">+ {{ g.naam }}</button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.groep { margin: 0 0 12px; }
.pillen, .zelf { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.zelf { margin-top: 8px; }
.pil { padding: 6px 14px; font-size: var(--letter-klein); }
.btn { font-size: var(--letter-klein); padding: 5px 10px; }
.veld { padding: 6px 8px; min-width: 260px; font: inherit; font-size: var(--letter-klein); color: var(--text);
  background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek-sm); }
</style>
