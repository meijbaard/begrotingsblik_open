<script setup lang="ts">
// Een vakterm in een lopende zin, met de uitleg één klik weg:
//   <Begrip sleutel="kdw">KDW</Begrip>
//
// Waarom geen tooltip op hover: hover bestaat niet op een telefoon, is niet
// te bereiken met het toetsenbord en verdwijnt zodra je de muis beweegt —
// precies wanneer je hem wilt lezen. Dit is een knop met een paneel: te
// openen met Enter of spatie, te sluiten met Escape, en voor te lezen door
// een schermlezer.
import { ref, computed, onMounted, onBeforeUnmount } from 'vue';
import { laadOpenData, type DataMap, type Begrippen, type Begrip as BegripType } from '@/lib/opendata';

// `map` kiest de begrippenlijst: elke sectie houdt haar eigen termen bij.
// Standaard stikstof, zodat de bestaande pagina's niets hoeven te veranderen.
const props = withDefaults(defineProps<{ sleutel: string; map?: DataMap }>(),
  { map: 'stikstof' });

const alle = ref<Record<string, BegripType> | null>(null);
const open = ref(false);
const wortel = ref<HTMLElement>();

const begrip = computed(() => alle.value?.[props.sleutel] ?? null);

// De begrippenlijst is één gedeeld bestand met een modulecache, dus honderd
// <Begrip>'s op een pagina kosten één fetch.
laadOpenData<Begrippen>(props.map, 'begrippen.json')
  .then((d) => { alle.value = d.begrippen; })
  .catch(() => { alle.value = {}; });   // zonder lijst: gewone tekst, geen knop

function buiten(e: MouseEvent) {
  if (open.value && wortel.value && !wortel.value.contains(e.target as Node)) open.value = false;
}
function escape(e: KeyboardEvent) {
  if (e.key === 'Escape' && open.value) open.value = false;
}
onMounted(() => {
  document.addEventListener('click', buiten);
  document.addEventListener('keydown', escape);
});
onBeforeUnmount(() => {
  document.removeEventListener('click', buiten);
  document.removeEventListener('keydown', escape);
});
</script>

<template>
  <span ref="wortel" class="begrip-wrap">
    <button v-if="begrip" class="begrip" type="button" :aria-expanded="open"
            :title="`Wat is ${begrip.term}?`" @click="open = !open">
      <slot />
    </button>
    <template v-else><slot /></template>

    <span v-if="open && begrip" class="paneel" role="note">
      <strong class="term">{{ begrip.term }}</strong>
      <span class="uitleg">{{ begrip.uitleg }}</span>
      <span v-if="begrip.let_op" class="letop"><strong>Let op:</strong> {{ begrip.let_op }}</span>
    </span>
  </span>
</template>

<style scoped>
.begrip-wrap { position: relative; display: inline; }
.begrip {
  padding: 0; border: 0; background: none; font: inherit; color: inherit;
  cursor: help;
  /* Onderstippeling in plaats van onderstreping: een link gaat ergens
     heen, dit klapt iets open. Het verschil moet zichtbaar zijn. */
  border-bottom: 1px dotted currentColor;
}
.begrip:hover, .begrip[aria-expanded="true"] { color: var(--accent); }
.begrip:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: var(--hoek-xs); }
.paneel {
  position: absolute; z-index: 40; top: calc(100% + 6px); left: 0;
  display: flex; flex-direction: column; gap: 6px;
  width: max-content; max-width: min(42ch, 78vw);
  padding: 10px 12px;
  background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek);
  box-shadow: 0 8px 24px rgb(0 0 0 / 28%);
  font-size: var(--letter-klein); color: var(--text-muted);
  text-align: left; white-space: normal;
}
.term { color: var(--text); font-size: var(--letter-gewoon); }
.letop { color: var(--text-muted); }
.letop strong { color: var(--orange); }
</style>
