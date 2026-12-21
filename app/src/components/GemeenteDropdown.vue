<script setup lang="ts">
import { useGemeente } from '@/stores/gemeente';

// Zichtbaar zodra er iets te kiezen valt; met één gemeente verbergt hij zich
// en staat de gemeentenaam gewoon in de zijbalkkop.
const gemeente = useGemeente();
</script>

<template>
  <select
    v-if="gemeente.lijst.length > 1"
    class="kiezer"
    aria-label="Kies een gemeente"
    :value="gemeente.actief"
    @change="gemeente.kies(($event.target as HTMLSelectElement).value)"
  >
    <option v-for="g in gemeente.opVolgorde" :key="g.slug" :value="g.slug">
      {{ g.naam }}
    </option>
  </select>
</template>

<style scoped>
.kiezer {
  width: 100%;
  margin-top: 8px;
  padding: 6px 8px;
  font-size: 12px;
  color: var(--text);
  background: var(--surface2);
  border: 1px solid var(--border);
  border-radius: var(--hoek-sm);
}
</style>
