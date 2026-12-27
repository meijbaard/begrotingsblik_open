<script setup lang="ts">
// De geldregel bovenaan een domeinpagina.
// De rekenlaag en de keuze welke domeinen een regel krijgen staan in
// lib/domeingeld.ts; hier alleen laden en tonen.
//
// Geen sectie of een laadfout: geen regel en geen melding,
// want de pagina eronder staat op zichzelf.
//
// Grijs, op één plek kleur: de signaalwoorden. Die zijn het doel van de regel,
// de rest is context (grijze basis, kleur alleen voor doelen).
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, heeft } from '@/lib/findata';
import { domeinGeld } from '@/lib/domeingeld';
import type { Structureel } from '@/lib/structureel';

const props = defineProps<{ domein: string | null }>();

const gemeente = useGemeente();
const s = ref<Structureel | null>(null);

async function laad() {
  s.value = null;
  const slug = gemeente.actief;
  if (!slug || !props.domein || gemeente.landelijk) return;
  try {
    const d = await laadFinData(slug);
    if (slug !== gemeente.actief) return;
    s.value = heeft(d.manifest, 'structureel') ? (d.fin.STRUCTUREEL as Structureel | undefined) ?? null : null;
  } catch {
    s.value = null;
  }
}
watch(() => [gemeente.actief, props.domein], laad, { immediate: true });

const g = computed(() => domeinGeld(props.domein, s.value));
// Een bedrag breekt niet tussen € en het getal.
const bijeen = (t: string) => t.replace(/−€ /g, '−⁠€ ').replace(/€ /g, '€ ');
</script>

<template>
  <p v-if="g" class="domein-geld">
    <span class="label">Het geld:</span>
    {{ g.delen.map(bijeen).join('; ') }}.
    <span v-if="g.signalen.length" class="signaal">Let op: {{ g.signalen.join(', ') }}.</span>
    <RouterLink :to="{ name: 'structureel', hash: '#rijksverdeling' }">Naar structureel saldo</RouterLink>
  </p>
</template>

<style scoped>
.domein-geld { margin: 0 0 10px; font-size: var(--letter-basis); line-height: var(--regel-ruim); color: var(--text-muted); text-wrap: pretty; }
.label { font-weight: 600; color: var(--text); margin-right: 4px; }
.signaal { color: color-mix(in srgb, var(--orange) 80%, var(--text)); font-weight: 600; margin-right: 8px; }
a { white-space: nowrap; }
</style>
