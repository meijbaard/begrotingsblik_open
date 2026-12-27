<script setup lang="ts">
// De verantwoording onder één cijfer: wat het meet, hoe het tot stand komt,
// over welk moment het gaat, wat je er niet uit mag concluderen, en waar het
// vandaan komt.
//
// Dit is geen versiering. Bij stikstof gaat het bestuurlijk debat vrijwel
// altijd mis op de herkomst van een getal, niet op het getal zelf. Bij opvang
// van vluchtelingen net zo: een taakstelling wordt voor een opvangopgave
// aangezien en een inschrijving voor een bezetting. Elk cijfer in die secties
// draagt daarom zijn eigen Duiding mee en toont die hier; de validators laten
// de toets falen op een cijfer zonder duiding.
//
// De prop `map` zegt uit welk bronregister de verwijzing komt. Standaard
// stikstof, zodat de bestaande pagina's ongewijzigd blijven werken.
import { ref, computed } from 'vue';
import { laadOpenData, type DataMap, type Bron, type Bronnen, type Duiding } from '@/lib/opendata';
import { mol } from '@/lib/stikstof';
import Toelichting from '@/components/Toelichting.vue';

const props = withDefaults(defineProps<{
  duiding: Duiding;
  /** De regel die altijd zichtbaar is. */
  kop?: string;
  /** De datamap met het bronregister waarin duiding.bron thuishoort. */
  map?: DataMap;
}>(), { kop: 'Waar komt dit cijfer vandaan?', map: 'stikstof' });

const bronnen = ref<Bron[]>([]);
laadOpenData<Bronnen>(props.map, 'bronnen.json')
  .then((d) => { bronnen.value = d.bronnen; })
  .catch(() => { bronnen.value = []; });

const bron = computed(() => bronnen.value.find((b) => b.sleutel === props.duiding.bron) ?? null);

const band = computed(() => {
  const o = props.duiding.onzekerheid;
  return o ? `${mol(o.onder)} – ${mol(o.boven)} ${props.duiding.eenheid}` : null;
});
</script>

<template>
  <Toelichting :kop="kop">
    <p><strong>Wat het meet.</strong> {{ duiding.wat }}</p>
    <p><strong>Hoe het tot stand komt.</strong> {{ duiding.hoe }}</p>
    <p>
      <strong>Peildatum.</strong> {{ duiding.peildatum }} ·
      <strong>eenheid</strong> {{ duiding.eenheid }}
      <template v-if="band"> · <strong>bandbreedte</strong> {{ band }}</template>
    </p>
    <p v-if="duiding.let_op" class="letop"><strong>Let op.</strong> {{ duiding.let_op }}</p>
    <p class="bronregel">
      <strong>Bron.</strong>
      <template v-if="bron">
        {{ bron.naam }} — {{ bron.instantie }} ·
        <a :href="bron.url" target="_blank" rel="noopener">bekijk de bron</a>
        <template v-if="bron.licentie"> · {{ bron.licentie }}</template>
      </template>
      <template v-else>{{ duiding.bron }}</template>
    </p>
  </Toelichting>
</template>

<style scoped>
/* De let-op-regel is het enige dat visueel uit de toelichting springt: dat is
   de zin die voorkomt dat een cijfer verkeerd wordt gebruikt. */
.letop :deep(strong), .letop strong { color: var(--orange); }
.bronregel { font-size: var(--letter-klein); }
</style>
