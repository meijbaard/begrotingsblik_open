<script setup lang="ts">
// De tabellen van deze pagina als csv-bestand. Eén blok onderaan in plaats van een
// knop per tabel: zo doet elke pagina mee, ook een nieuwe. De lijst wordt gemaakt op
// het moment dat je haar opent of er iets verandert, dus ze volgt je keuzes.
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue';
import { bestandsnaam, leesTabel, maakCsv } from '@/lib/csv';

const props = defineProps<{ gemeente?: string | null }>();

const wortel = ref<HTMLElement>();
const tabellen = ref<{ naam: string; el: HTMLTableElement }[]>([]);

const tekstVan = (e: Element) => (e.textContent ?? '').replace(/\s+/g, ' ').trim();

/** De kop zonder de toelichting in kleine letters; alleen een eenheid blijft staan. */
function kopVan(e: Element) {
  const kopie = e.cloneNode(true) as Element;
  const klein = [...kopie.querySelectorAll('.eenheid, .kop-noot')];
  const eenheid = klein.some((k) => tekstVan(k).includes('× €1.000')) ? ' (× €1.000)' : '';
  klein.forEach((k) => k.remove());
  return tekstVan(kopie) + eenheid;
}

function zoek() {
  const inhoud = wortel.value?.parentElement;
  if (!inhoud) return;
  // In documentvolgorde: een tabel heet naar de laatste kop die erboven staat.
  let kop = '';
  const uit: { naam: string; el: HTMLTableElement }[] = [];
  for (const e of inhoud.querySelectorAll('h1, h2, h3, h4, table')) {
    if (!(e instanceof HTMLTableElement)) { kop = kopVan(e); continue; }
    if (e.rows.length < 2) continue;
    // Staat er "393k" in de cellen, dan staan er in het bestand hele euro's en zou
    // "× €1.000" uit de kop niet meer kloppen.
    const naam = (e.caption && tekstVan(e.caption)) || e.getAttribute('aria-label') || kop || 'Tabel';
    const basis = /\dk\b/.test(e.textContent ?? '') ? naam.replace(/\s*\(× €1\.000\)/, '') : naam;
    const zelfde = uit.filter((t) => t.naam === basis || t.naam.startsWith(`${basis} (`)).length;
    uit.push({ naam: zelfde ? `${basis} (${zelfde + 1})` : basis, el: e });
  }
  const nu = tabellen.value;
  if (uit.length !== nu.length || uit.some((t, i) => t.el !== nu[i].el || t.naam !== nu[i].naam)) tabellen.value = uit;
}

function download(t: { naam: string; el: HTMLTableElement }) {
  const url = URL.createObjectURL(new Blob([maakCsv(leesTabel(t.el))], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = bestandsnaam(props.gemeente, t.naam);
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Pagina's laden hun cijfers na het tekenen; hooguit een paar keer per seconde kijken.
let wacht: ReturnType<typeof setTimeout> | undefined;
let kijker: MutationObserver | undefined;
onMounted(async () => {
  await nextTick();
  zoek();
  kijker = new MutationObserver(() => { wacht ??= setTimeout(() => { wacht = undefined; zoek(); }, 250); });
  if (wortel.value?.parentElement) kijker.observe(wortel.value.parentElement, { childList: true, subtree: true });
});
onBeforeUnmount(() => { kijker?.disconnect(); clearTimeout(wacht); });
</script>

<template>
  <div ref="wortel">
    <details v-if="tabellen.length" class="downloads">
      <summary>Tabellen downloaden (csv)</summary>
      <p>Je krijgt de tabel zoals hij hierboven staat, met je keuzes. Bedragen die op het scherm zijn afgerond, zijn dat
        ook in het bestand. Het opent in Excel.</p>
      <ul>
        <li v-for="t in tabellen" :key="t.naam"><button type="button" class="btn" @click="download(t)">{{ t.naam }}</button></li>
      </ul>
    </details>
  </div>
</template>

<style scoped>
.downloads { margin: 24px 0 0; font-size: var(--letter-gewoon); }
summary { cursor: pointer; color: var(--text-muted); width: fit-content; }
summary:hover { color: var(--text); }
p { color: var(--text-muted); max-width: var(--maat); margin: 8px 0 12px; }
ul { list-style: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 8px; }
.btn { text-align: left; }
@media print { .downloads { display: none; } }
</style>
