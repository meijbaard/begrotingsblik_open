<script setup lang="ts">
// Een domeinpagina met delen (lib/deel.ts). De route is die van de gastpagina;
// ?deel=<id> kiest een deel, zonder ?deel= staat het eerste deel open.
//
// De pagina's zelf zijn ongewijzigd: elk deel is de oude pagina, met haar kop,
// haar uitleg en haar vraag. DomeinNav staat hier één keer bovenaan, en de
// keuze tussen de delen eronder, op de plek waar je de pagina's van het domein
// al zoekt.
import { computed, provide, defineAsyncComponent, type Component } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { delenVan, isLandelijk } from '@/lib/paginas';
import { DEEL } from '@/lib/deel';
import { useGemeente } from '@/stores/gemeente';
import DomeinNav from '@/components/DomeinNav.vue';
import { DEEL_LADER } from './delen';

const route = useRoute();
const router = useRouter();
const gemeente = useGemeente();

const gast = computed(() => String(route.name ?? ''));
const delen = computed(() => delenVan(gast.value)
  .filter((p) => DEEL_LADER[p.id] && (!gemeente.landelijk || isLandelijk(p.id))));
const actief = computed(() => {
  const gevraagd = typeof route.query.deel === 'string' ? route.query.deel : '';
  return delen.value.find((p) => p.id === gevraagd) ?? delen.value[0] ?? null;
});
const deelId = computed(() => actief.value?.id ?? gast.value);
provide(DEEL, deelId);

const geladen = new Map<string, Component>();
const component = computed(() => {
  const p = actief.value;
  if (!p) return null;
  if (!geladen.has(p.id)) geladen.set(p.id, defineAsyncComponent(DEEL_LADER[p.id]));
  return geladen.get(p.id)!;
});

function kies(id: string) {
  if (id === deelId.value) return;
  router.replace({ name: gast.value, query: id === delen.value[0]?.id ? {} : { deel: id } });
}
</script>

<template>
  <div>
    <DomeinNav hoofd />
    <div v-if="delen.length > 1" class="delen" role="group" aria-label="Delen van deze pagina">
      <button
        v-for="p in delen" :key="p.id" type="button" class="pil"
        :class="{ actief: p.id === deelId }" :aria-pressed="p.id === deelId" @click="kies(p.id)"
      >{{ p.deel ?? p.tab ?? p.titel }}</button>
    </div>
    <component :is="component" v-if="component" :key="deelId" />
  </div>
</template>

<style scoped>
.delen { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 14px; }
</style>
