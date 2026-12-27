<script setup lang="ts">
// Het zoekpalet: Ctrl+K (op een Mac Cmd+K), of de zoekknop in de kop.
//
// WAAROM ZOEKEN, NAAST HET MENU
//   Ruim veertig pagina's in drie secties en tien domeinen. Wie weet wat hij
//   zoekt, hoeft de indeling niet te kennen: "jeugdkosten" typen is korter dan
//   Domeinen → Jeugd → Kosten. Zo haalt zoeken de druk van het menu.
//
// WAAROM ALLEEN PAGINA'S, EN ALLEEN IN DE BROWSER
//   Het zoekt in de pagina's die NavKop al zichtbaar heeft gemaakt, na de
//   regel "geen data". Er gaat geen verzoek naar de webserver: wat je typt
//   blijft in je browser.
//
// DE VORM: EEN DIALOOG MET EEN KEUZELIJST
//   role=dialog met aria-modal, een gelabeld invoerveld als combobox en de
//   uitkomsten als listbox. De focus blijft in het veld; de pijltjes verschuiven
//   de keuze via aria-activedescendant, zodat een schermlezer de gekozen pagina
//   voorleest zonder dat de focus het veld verlaat. Tab blijft binnen de dialoog
//   (veld en Sluiten), en bij sluiten — met Escape, Sluiten of na Enter — gaat
//   de focus terug naar waar hij was. aria-expanded volgt of er uitkomsten
//   zijn: een combobox die "open" meldt met een lege lijst, laat een
//   schermlezer naar opties zoeken die er niet zijn.
import { computed, nextTick, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { icoonVan } from '@/lib/iconen';
import type { Pagina } from '@/lib/paginas';
import { X } from '@lucide/vue';

const props = defineProps<{
  open: boolean;
  /** De pagina's die deze gebruiker bij deze gemeente in het menu heeft. */
  paginas: readonly Pagina[];
  gedimd?: (p: Pagina) => boolean;
  dofUitleg?: string;
}>();
const emit = defineEmits<{ 'update:open': [boolean] }>();

const router = useRouter();
const vraag = ref('');
const keuze = ref(0);
const veld = ref<HTMLInputElement | null>(null);
const sluitKnop = ref<HTMLButtonElement | null>(null);
const lijst = ref<HTMLElement | null>(null);
let terug: HTMLElement | null = null;

/** Kleine letters en zonder accenten: "financien" vindt Financiën, "oekraine"
 *  vindt Oekraïense ontheemden. */
const plat = (t: string) => t.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();

/** Waar je in staat, als pad: "Domeinen › Jeugd". Zo zie je bij twee gelijk
 *  klinkende uitkomsten ("Kosten", "Regelingen & geld") waar ze horen. */
const plek = (p: Pagina) => [p.sectie, p.domein].filter(Boolean).join(' › ');

// RANGSCHIKKING, BEWUST EENVOUDIG
//   Elk woord van de vraag moet ergens voorkomen (titel, tab, sectie of
//   domein). Daarna: begint de titel ermee, begint een woord in de titel of tab
//   ermee, staat het er middenin, of staat het alleen in de sectie of het
//   domein. Bij gelijke stand de volgorde van het register, die ook de volgorde
//   van het menu is — dan staat Begroting vóór Meerjaren, zoals in de balk.
const uitkomsten = computed(() => {
  const woorden = plat(vraag.value).split(/\s+/).filter(Boolean);
  if (!woorden.length) return props.paginas.slice();
  const gescoord: { p: Pagina; score: number; i: number }[] = [];
  props.paginas.forEach((p, i) => {
    const titel = plat(`${p.titel} ${p.tab ?? ''}`);
    const rest = plat(`${plek(p)}`);
    let score = 0;
    for (const w of woorden) {
      if (titel.startsWith(w)) score += 4;
      else if (new RegExp(`(^|[^a-z0-9])${w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`).test(titel)) score += 3;
      else if (titel.includes(w)) score += 2;
      else if (rest.includes(w)) score += 1;
      else return;   // een woord dat nergens staat: geen uitkomst
    }
    gescoord.push({ p, score, i });
  });
  return gescoord.sort((a, b) => b.score - a.score || a.i - b.i).map((x) => x.p);
});

watch(vraag, () => { keuze.value = 0; });

/** Zet de focus terug op wat hem vóór het openen had, als dat er nog is. Het
 *  palet zelf verdwijnt uit de DOM, en zonder dit belandt de focus op <body>:
 *  wie met het toetsenbord werkt, begint dan weer bovenaan de pagina. */
function focusTerug() {
  const doel = terug;
  terug = null;
  if (doel && doel !== document.body && document.contains(doel)) doel.focus();
}

// immediate: NavKop laadt dit palet pas bij de eerste keer openen
// (defineAsyncComponent). Dan wordt het gemount met open = true al gezet, en
// een gewone watch zou die eerste opening nooit zien — geen focus in het veld,
// en niets om naar terug te keren.
watch(() => props.open, (open) => {
  if (open) {
    terug = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    vraag.value = '';
    keuze.value = 0;
    nextTick(() => veld.value?.focus());
  } else {
    nextTick(focusTerug);
  }
}, { immediate: true });

function sluit() { emit('update:open', false); }

async function ga(p: Pagina | undefined) {
  if (!p) return;
  // Ook na Enter terug naar waar je was (meestal de zoekknop of de menuknop in
  // de kop). Die staan op elke pagina, dus na de routewissel bestaan ze nog.
  // Pas ná de navigatie: stond het doel in de oude pagina (een link in de
  // inhoud), dan is het nu weg en laat focusTerug() het bij <body>.
  const doel = terug;
  terug = null;
  sluit();
  await router.push({ name: p.id });
  terug = doel;
  await nextTick();
  focusTerug();
}

function verschuif(stap: number) {
  const n = uitkomsten.value.length;
  if (!n) return;
  keuze.value = (keuze.value + stap + n) % n;
  nextTick(() => lijst.value?.querySelector<HTMLElement>(`#zoek-optie-${keuze.value}`)
    ?.scrollIntoView({ block: 'nearest' }));
}

function opToets(e: KeyboardEvent) {
  if (e.key === 'ArrowDown') { e.preventDefault(); verschuif(1); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); verschuif(-1); }
  else if (e.key === 'Home' && e.ctrlKey) { e.preventDefault(); keuze.value = 0; }
  else if (e.key === 'Enter') { e.preventDefault(); ga(uitkomsten.value[keuze.value]); }
  else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); sluit(); }
}

/** De focus binnen de dialoog houden: er zijn maar twee doelen. */
function opTab(e: KeyboardEvent) {
  if (e.key !== 'Tab') return;
  const doelen = [veld.value, sluitKnop.value].filter(Boolean) as HTMLElement[];
  const i = doelen.indexOf(document.activeElement as HTMLElement);
  e.preventDefault();
  doelen[(i + (e.shiftKey ? -1 : 1) + doelen.length) % doelen.length]?.focus();
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="achtergrond" @mousedown.self="sluit">
      <div class="palet" role="dialog" aria-modal="true" aria-labelledby="zoek-kop" @keydown="opTab">
        <div class="kopregel">
          <h2 id="zoek-kop" class="kop">Zoek een pagina</h2>
          <button ref="sluitKnop" class="sluit" type="button" aria-label="Sluiten" @click="sluit"
                  @keydown.escape.prevent="sluit">
            <X :size="16" :stroke-width="1.75" aria-hidden="true" />
          </button>
        </div>
        <label class="onzichtbaar" for="zoek-veld">Paginanaam, onderwerp of sectie</label>
        <input
          id="zoek-veld"
          ref="veld"
          v-model="vraag"
          class="veld"
          type="text"
          enterkeyhint="go"
          role="combobox"
          aria-autocomplete="list"
          :aria-expanded="uitkomsten.length > 0"
          aria-controls="zoek-lijst"
          :aria-activedescendant="uitkomsten.length ? `zoek-optie-${keuze}` : undefined"
          placeholder="Bijvoorbeeld: reserves, jeugd, stikstof"
          autocomplete="off"
          spellcheck="false"
          @keydown="opToets"
        >
        <ul id="zoek-lijst" ref="lijst" class="lijst" role="listbox" aria-label="Pagina's">
          <li
            v-for="(p, i) in uitkomsten"
            :id="`zoek-optie-${i}`"
            :key="p.id"
            class="optie"
            :class="{ gekozen: i === keuze, dof: gedimd?.(p) }"
            role="option"
            :aria-selected="i === keuze"
            @mousemove="keuze = i"
            @click="ga(p)"
          >
            <component :is="icoonVan(p.icoon)" class="icoon" :size="16" :stroke-width="1.75" aria-hidden="true" />
            <span class="titel">{{ p.titel }}</span>
            <span class="plek">{{ plek(p) }}<template v-if="gedimd?.(p)"> · {{ dofUitleg }}</template></span>
          </li>
        </ul>
        <!-- Ook als er niets gevonden is iets zeggen, en dat hardop: een lege
             lijst is voor een schermlezer geen antwoord. -->
        <p class="status" role="status" aria-live="polite">
          <template v-if="!uitkomsten.length">Geen pagina gevonden voor "{{ vraag }}".</template>
          <template v-else-if="vraag">{{ uitkomsten.length }} {{ uitkomsten.length === 1 ? 'pagina' : "pagina's" }} gevonden.</template>
        </p>
        <p class="hulp" aria-hidden="true">
          <kbd>↑</kbd><kbd>↓</kbd> kiezen · <kbd>Enter</kbd> openen · <kbd>Esc</kbd> sluiten
        </p>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.achtergrond {
  position: fixed; inset: 0; z-index: 100;
  background: rgb(0 0 0 / 45%);
  display: flex; justify-content: center; align-items: flex-start;
  padding: 10vh 16px 16px;
}
.palet {
  width: 100%; max-width: 560px; max-height: 80vh;
  display: flex; flex-direction: column;
  background: var(--surface); color: var(--text);
  border: 1px solid var(--border); border-radius: var(--hoek-lg);
  box-shadow: 0 16px 40px rgb(0 0 0 / 35%);
  padding: 12px;
}
.kopregel { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.kop { font-size: var(--letter-basis); font-weight: 600; margin: 0 4px; }
.sluit {
  display: flex; padding: 6px; border: 0; background: transparent; color: var(--text-muted);
  border-radius: var(--hoek-sm); cursor: pointer;
}
.sluit:hover { background: var(--hover); color: var(--text); }
.sluit:focus-visible { outline: 2px solid var(--focus); outline-offset: 1px; }
.veld {
  width: 100%; font: inherit; font-size: var(--letter-groot);
  padding: 9px 11px; color: var(--text);
  background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek-sm);
}
.veld:focus-visible { outline: 2px solid var(--focus); outline-offset: 1px; }
.lijst { list-style: none; margin: 8px 0 0; padding: 0; overflow-y: auto; min-height: 0; }
.optie {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 10px; border-radius: var(--hoek-sm); cursor: pointer; font-size: var(--letter-gewoon);
}
/* De keuze hangt niet aan kleur alleen: achtergrond plus een rand links. */
.optie.gekozen { background: var(--kies); box-shadow: inset 3px 0 0 var(--focus); }
.optie.dof .titel { color: var(--text-muted); }
.icoon { flex-shrink: 0; color: var(--text-muted); }
.titel { font-weight: 500; }
.plek { margin-left: auto; font-size: var(--letter-klein); color: var(--text-muted); text-align: right; }
.status { margin: 8px 4px 0; font-size: var(--letter-gewoon); color: var(--text-muted); min-height: 1em; }
.status:empty { display: none; }
.hulp { margin: 6px 4px 0; font-size: var(--letter-klein); color: var(--text-muted); }
kbd {
  font: inherit; font-size: var(--letter-klein); padding: 0 4px; margin-right: 2px;
  border: 1px solid var(--border); border-radius: var(--hoek-xs);
}
.onzichtbaar {
  position: absolute; width: 1px; height: 1px; overflow: hidden;
  clip-path: inset(50%); white-space: nowrap;
}
@media (max-width: 768px) {
  .achtergrond { padding-top: 12px; }
  .hulp { display: none; }
  /* De plek blijft, onder de titel: op een smal scherm is "Kosten" zonder
     "Domeinen › Jeugd" erbij niet te plaatsen. */
  .optie { flex-wrap: wrap; row-gap: 2px; }
  .plek { margin-left: 26px; width: 100%; text-align: left; }
}
</style>
