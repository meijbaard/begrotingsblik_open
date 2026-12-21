<script setup lang="ts">
// De bronnen van een pagina van Landelijk gebied, als links, onderaan elke
// pagina. Waarom een aparte regel naast de verantwoording per cijfer
// (Cijferuitleg): die zit achter een uitklapper bij één getal, en wie de
// pagina doorstuurt of print, moet zonder klikken kunnen zien waar het
// vandaan komt — PDOK, de provincie, AERIUS/RIVM of CBS.
//
// De sleutels wijzen naar data/stikstof/bronnen.json, zodat een gewijzigde URL
// op één plek verandert. Een sleutel die daar niet staat, wordt als kale
// sleutel getoond in plaats van weggelaten: een verdwenen bron moet opvallen.
import { ref, computed } from 'vue';
import { laadOpenData, type DataMap, type Bron, type Bronnen } from '@/lib/opendata';

const props = withDefaults(defineProps<{
  /** De bronsleutels uit bronnen.json, in de volgorde waarin ze moeten staan. */
  sleutels: string[];
  /** De datamap met het bronregister. */
  map?: DataMap;
}>(), { map: 'stikstof' });

const register = ref<Bron[] | null>(null);
laadOpenData<Bronnen>(props.map, 'bronnen.json')
  .then((d) => { register.value = d.bronnen ?? []; })
  .catch(() => { register.value = []; });

const rijen = computed(() => props.sleutels.map((s) => ({
  sleutel: s,
  bron: register.value?.find((b) => b.sleutel === s) ?? null,
})));
</script>

<template>
  <nav v-if="register" class="bronvermelding" aria-label="Bronnen van deze pagina">
    <span class="kop">Bronnen</span>
    <ul>
      <li v-for="r in rijen" :key="r.sleutel">
        <template v-if="r.bron">
          <a :href="r.bron.url" target="_blank" rel="noopener">{{ r.bron.naam }}</a>
          <span class="instantie"> — {{ r.bron.instantie }}</span>
          <span v-if="r.bron.licentie" class="licentie"> · {{ r.bron.licentie }}</span>
        </template>
        <template v-else><code>{{ r.sleutel }}</code> (niet in het bronregister)</template>
      </li>
    </ul>
  </nav>
</template>

<style scoped>
.bronvermelding { margin-top: 18px; padding-top: 10px; border-top: 1px solid var(--border); font-size: 11.5px; color: var(--text-muted); }
.kop { font-size: 11px; text-transform: uppercase; letter-spacing: .5px; }
ul { list-style: none; padding: 0; margin: 4px 0 0; display: flex; flex-direction: column; gap: 3px; }
a { color: var(--accent); }
.licentie { opacity: .85; }
</style>
