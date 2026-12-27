<script setup lang="ts">
// "Zie ook": een verwijzing naar de pagina die dezelfde vraag verder uitwerkt.
// Pagina's die elkaar raken (Structureel saldo, Over- & onderschrijding,
// Gemeentefonds, Benchmark) wijzen zo naar elkaar in plaats van elkaar te
// herhalen.
import { computed } from 'vue';
import { PAGINAS } from '@/lib/paginas';

const props = defineProps<{ pagina: string }>();
const p = computed(() => PAGINAS.find((x) => x.id === props.pagina) ?? null);
</script>

<template>
  <p v-if="p" class="zie-ook">
    <span class="label">Zie ook</span>
    <RouterLink :to="{ name: p.id }">{{ p.titel }}</RouterLink>
    <span class="waarom"> — <slot /></span>
  </p>
</template>

<style scoped>
.zie-ook { font-size: var(--letter-gewoon); color: var(--text-muted); margin: 10px 0 0; }
.label { text-transform: uppercase; letter-spacing: .04em; font-size: var(--letter-klein); font-weight: 600; margin-right: 6px; }
</style>
