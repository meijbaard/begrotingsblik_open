<script setup lang="ts">
// Het beeld op de voorpagina: een echte begroting (lib/lens.ts). Komen de cijfers
// niet, dan blijft de plek leeg; de pagina staat er ook zonder.
import { computed, ref } from 'vue';
import { laadFinData } from '@/lib/findata';
import { GRONDLIJN, maakLens, type Lens } from '@/lib/lens';

const props = defineProps<{ slug: string }>();
const naam = ref('');
const lens = ref<Lens | null>(null);
laadFinData(props.slug).then((d) => {
  naam.value = d.manifest.naam;
  lens.value = maakLens(d.fin, new Date().getFullYear());
}).catch(() => { /* geen beeld */ });

// Goud, in de tinten van het beeldmerk. Overhead is grijs: dat is geen programma.
const GOUD = ['#ca8a04', '#a16207', '#dcae4a', '#e8cd8a', '#ddc9a0'];
const kleuren = computed(() => {
  let i = 0;
  return (lens.value?.bogen ?? []).map((b) => (b.naam === 'Overhead' ? '#a8a29e' : GOUD[i++ % GOUD.length]));
});
const mln = (k: number) => (k / 1000).toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const uitleg = computed(() => {
  const l = lens.value;
  if (!l) return '';
  return `De begroting ${l.jaar} van ${naam.value}: ${mln(l.totaal)} miljoen euro aan lasten. `
    + `Verdeling: ${l.bogen.map((b) => `${b.naam} ${Math.round(b.deel)} procent`).join(', ')}. `
    + `Saldo per jaar in miljoenen: ${l.staven.map((s) => `${s.jaar} ${mln(s.saldo)}${s.raming ? ' (raming)' : ''}`).join(', ')}.`;
});
</script>

<template>
  <figure class="lens">
    <svg v-if="lens" viewBox="28 28 744 744" role="img" :aria-label="uitleg">
      <g fill="none" stroke-width="24">
        <path v-for="(b, i) in lens.bogen" :key="b.naam" :d="b.pad" :stroke="kleuren[i]">
          <title>{{ b.naam }}: {{ Math.round(b.deel) }}% van de lasten</title>
        </path>
      </g>
      <text class="label" x="400" y="238">BEGROTING {{ lens.jaar }} · {{ naam.toUpperCase() }}</text>
      <text class="cijfer" x="400" y="298">€ {{ mln(lens.totaal) }} mln</text>
      <rect v-for="s in lens.staven" :key="s.jaar" class="staaf" :class="{ raming: s.raming }"
            :x="s.x" :y="s.y" width="26" :height="s.h" rx="3">
        <title>{{ s.jaar }}: saldo € {{ mln(s.saldo) }} mln ({{ s.raming ? 'raming' : 'realisatie' }})</title>
      </rect>
      <line class="grond" :x1="lens.van - 18" :x2="lens.tot + 18" :y1="GRONDLIJN" :y2="GRONDLIJN" />
      <template v-for="(s, i) in lens.staven" :key="s.jaar">
        <text v-if="i === 0 || i === lens.staven.length - 1 || (s.raming && !lens.staven[i - 1].raming)"
              class="jaar" :x="s.x + 13" :y="GRONDLIJN + 36">{{ s.jaar }}</text>
      </template>
      <text class="bij" x="400" :y="GRONDLIJN + 78">saldo per jaar · vol is realisatie, omlijnd is raming</text>
    </svg>
  </figure>
</template>

<style scoped>
.lens { width: min(100%, 440px); aspect-ratio: 1; margin: 0 auto; }
svg { display: block; width: 100%; height: 100%; }
text { text-anchor: middle; fill: var(--text-muted); }
.label { font-size: 16px; font-weight: 700; letter-spacing: 3px; }
.cijfer { font-size: 50px; font-weight: 800; letter-spacing: -.02em; fill: var(--text); }
.jaar { font-size: 20px; font-weight: 600; }
.bij { font-size: 18px; }
.staaf { fill: var(--text); }
.staaf.raming { fill: none; stroke: var(--text); stroke-width: 2; opacity: .6; }
.grond { stroke: var(--border-sterk); stroke-width: 2; }
</style>
