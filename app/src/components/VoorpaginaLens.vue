<script setup lang="ts">
// Het beeld op de voorpagina (lib/lens.ts): de begroting van de verzonnen gemeente uit het verhaal.
import { GRONDLIJN, maakLens } from '@/lib/lens';
import { VOORBEELD } from '@/lib/verhaal';

const { naam } = VOORBEELD;
const lens = maakLens(VOORBEELD.fin, 2026);

// Goud, in de tinten van het beeldmerk. Overhead is grijs: dat is geen programma.
const GOUD = ['#ca8a04', '#a16207', '#dcae4a', '#e8cd8a', '#ddc9a0'];
let i = 0;
const kleuren = (lens?.bogen ?? []).map((b) => (b.naam === 'Overhead' ? '#a8a29e' : GOUD[i++ % GOUD.length]));
const mln = (k: number) => (k / 1000).toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const uitleg = (() => {
  const l = lens;
  if (!l) return '';
  return `De begroting ${l.jaar} van ${naam}: ${mln(l.totaal)} miljoen euro aan lasten. `
    + `Verdeling: ${l.bogen.map((b) => `${b.naam} ${Math.round(b.deel)} procent`).join(', ')}. `
    + `Saldo per jaar in miljoenen: ${l.staven.map((s) => `${s.jaar} ${mln(s.saldo)}${s.raming ? ' (raming)' : ''}`).join(', ')}.`;
})();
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
    <figcaption>Een voorbeeld, met de verzonnen gemeente Lindehoeve.</figcaption>
  </figure>
</template>

<style scoped>
.lens { width: min(100%, 440px); margin: 0 auto; }
svg { display: block; width: 100%; aspect-ratio: 1; }
figcaption { font-size: 13.5px; color: var(--text-muted); margin-top: 10px; }
text { text-anchor: middle; fill: var(--text-muted); }
.label { font-size: 16px; font-weight: 700; letter-spacing: 3px; }
.cijfer { font-size: 50px; font-weight: 800; letter-spacing: -.02em; fill: var(--text); }
.jaar { font-size: 20px; font-weight: 600; }
.bij { font-size: 18px; }
.staaf { fill: var(--text); }
.staaf.raming { fill: none; stroke: var(--text); stroke-width: 2; opacity: .6; }
.grond { stroke: var(--border-sterk); stroke-width: 2; }
</style>
