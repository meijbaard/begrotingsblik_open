<script setup lang="ts">
// Eén kaart voor "hier valt nu niets te tonen". Voorheen had elke pagina zijn
// eigen badge (Geen data / Niet beschikbaar / Fout / Nog niet beschikbaar …)
// en eigen opmaak voor dezelfde situatie. Dit standaardiseert de badge, de
// kop en de layout; de uitleg blijft per pagina eigen (in de slot), want
// "nog geen SiSa-detail voor Baarn" helpt de lezer meer dan een kaal
// "geen data".
//
// soort bepaalt alleen de badgetekst en -toon:
//   ontbreekt  → oranje, "Nog geen gegevens" (data is er nog niet)
//   fout       → rood, "Er ging iets mis" (laden mislukte)
withDefaults(defineProps<{
  soort?: 'ontbreekt' | 'fout';
  /** Overschrijft de standaard-badgetekst als je iets specifiekers wilt. */
  badge?: string;
}>(), { soort: 'ontbreekt', badge: '' });

const STANDAARD = {
  ontbreekt: 'Nog geen gegevens',
  fout: 'Er ging iets mis',
} as const;
</script>

<template>
  <div class="card terugval" role="status">
    <span class="badge" :class="soort === 'fout' ? 'badge-red' : 'badge-orange'">
      {{ badge || STANDAARD[soort] }}
    </span>
    <p class="terugval-tekst"><slot /></p>
  </div>
</template>

<style scoped>
.terugval-tekst { color: var(--text-muted); font-size: var(--letter-gewoon); margin-top: 8px; max-width: var(--maat); }
</style>
