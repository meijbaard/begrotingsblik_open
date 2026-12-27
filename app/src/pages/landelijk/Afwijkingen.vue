<script setup lang="ts">
// Over- & onderschrijding voor een gemeente zonder verwerkte jaarstukken: alleen
// de Iv3-kant, zonder de programmatabel.
import { ref } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import Iv3Afwijking from '@/components/Iv3Afwijking.vue';

const gemeente = useGemeente();
const kern = ref('');
</script>

<template>
  <div v-if="gemeente.huidige?.code">
    <h1 class="section-title">Over- &amp; onderschrijding — {{ gemeente.huidige.naam }}</h1>
    <p class="section-sub">Lasten: jaarrekening tegen de begroting zoals die vóór het jaar werd vastgesteld · × €1.000</p>
    <p v-if="kern" class="kern">{{ kern }}</p>
    <Iv3Afwijking :code="gemeente.huidige.code" :naam="gemeente.huidige.naam" landelijk @kern="kern = $event" />
  </div>
</template>

<style scoped>
.kern { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
</style>
