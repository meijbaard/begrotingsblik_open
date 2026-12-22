<script setup lang="ts">
// Vergelijken voor een gemeente zonder verwerkte jaarstukken: het blok dat ook op
// Benchmark regio staat, op CBS-cijfers.
import { useGemeente } from '@/stores/gemeente';
import BurenVergelijking from '@/components/BurenVergelijking.vue';

const gemeente = useGemeente();
</script>

<template>
  <div v-if="gemeente.huidige?.code">
    <h1 class="section-title">Vergelijken — {{ gemeente.huidige.naam }}</h1>
    <p class="section-sub">Wat de gemeente per inwoner uitgeeft, naast gemeenten die op haar lijken</p>
    <BurenVergelijking :code="gemeente.huidige.code" />
  </div>
</template>
