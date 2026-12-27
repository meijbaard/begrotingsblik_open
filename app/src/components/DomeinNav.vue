<script setup lang="ts">
// De pagina's van één beleidsdomein, als navigatie op de domeinpagina zelf.
//
// WAAROM HIER EN NIET IN DE KOP
//   Domeinen is een derde niveau: sectie → domein → pagina. De kop draagt de
//   eerste twee (NavKop.vue: binnen Domeinen één tab per domein). Een derde
//   kopregel zou op een laptop nog eens een regel verticale ruimte kosten, op
//   elke pagina, ook waar je hem niet nodig hebt. Een domein is een plek waar
//   je even blijft, dus de pagina's ervan staan bóvenaan de pagina, waar je ze
//   ziet zodra je binnenkomt en waar ze wegscrollen zodra je leest.
//
// DEZELFDE FILTER ALS DE KOP, NIET EEN EIGEN
//   Eerst wat er voor deze gemeente is (menuVoor), en wat overblijft maar voor deze
//   gemeente leeg is staat gedimd (beschikbaar).
//   Wijkt dit af van NavKop, dan toont de kop een domein met vier pagina's en
//   de pagina zelf er drie. Daarom precies dezelfde functies uit lib/paginas,
//   in dezelfde volgorde.
//
// WAAROM DE PLEK BOVEN DE <h1>, OP ELKE PAGINA BUITEN DE v-if
//   Een pagina die terugvalt op een kaart ("nog geen gegevens", "buiten de
//   selectie") is juist de pagina waarvan je wilt kunnen doorklikken naar de
//   buurpagina die wél iets heeft. Staat de navigatie in de tak die alleen bij
//   data rendert, dan is hij weg op het moment dat je hem het hardst nodig hebt.
//   Hij bepaalt zelf of hij iets toont; de pagina hoeft er niets voor te weten.
import { computed, ref, watch, nextTick, onMounted, onBeforeUnmount, inject } from 'vue';
import { DEEL } from '@/lib/deel';
import { useRoute } from 'vue-router';
import {
  PAGINAS, DOMEINEN, menuVoor, beschikbaar,
  type Pagina, type ManifestLite,
} from '@/lib/paginas';
import { icoonVan } from '@/lib/iconen';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData } from '@/lib/findata';

const gemeente = useGemeente();
const route = useRoute();

// Op een pagina met delen (lib/deel.ts) staat de navigatie één keer, in de kop
// van de gastpagina (`hoofd`), en niet nog eens in het deel eronder.
const props = defineProps<{ hoofd?: boolean }>();
const inDeel = inject(DEEL, null) !== null && !props.hoofd;

// Hetzelfde manifest als de kop. laadFinData cachet per gemeente, dus dit is
// geen tweede verzoek maar dezelfde belofte.
const manifest = ref<ManifestLite | null>(null);
watch(() => gemeente.actief, async (slug) => {
  manifest.value = null;
  if (!slug || gemeente.landelijk) return;
  try { manifest.value = (await laadFinData(slug)).manifest; }
  catch { manifest.value = null; }
}, { immediate: true });

// De pagina komt uit het hele register en niet uit de zichtbare lijst: ook wie
// via een oude link op een pagina belandt die hij niet in het menu heeft, hoort
// te zien in welk domein hij staat en wat hij er wél kan openen.
const hier = computed(() => PAGINAS.find((p) => p.id === route.name));
const domein = computed(() => DOMEINEN.find((d) => d.naam === hier.value?.domein) ?? null);

const paginas = computed(() => {
  const d = domein.value;
  if (!d) return [];
  return menuVoor(gemeente.landelijk, manifest.value).filter((p) => p.domein === d.naam);
});

// Eén pagina is geen keuze: dan staat er een balk met één tab die nergens heen
// gaat, en het domein staat al als actieve tab in de kop. Dezelfde drempel als
// de tabrij in NavKop (tabbladen.length > 1).
const tonen = computed(() => !inDeel && paginas.value.length > 1);

const label = (p: Pagina) => p.tab ?? p.titel;
const gedimd = (p: Pagina) => !gemeente.landelijk && !beschikbaar(p.id, manifest.value);
const dofUitleg = computed(() => `nog geen gegevens voor ${gemeente.huidige?.naam ?? 'deze gemeente'}`);

// DE VERVAAGDE RAND, ZOALS IN DE KOP
//   Op een telefoon passen zeven jeugdpagina's nooit naast elkaar. De rij scrolt
//   dan horizontaal, en een rand die uitloopt naar transparant zegt aan de kant
//   waar meer staat dat het verder gaat — een telefoon toont geen schuifbalk.
//   Hetzelfde masker als NavKop, zodat het overal hetzelfde betekent.
const rij = ref<HTMLElement | null>(null);
const rand = ref({ links: false, rechts: false });
const scrolt = (el: HTMLElement | null) => !!el && el.scrollWidth > el.clientWidth + 1;

function meetRand() {
  const el = rij.value;
  if (!el || !scrolt(el)) { rand.value = { links: false, rechts: false }; return; }
  rand.value = {
    links: el.scrollLeft > 2,
    rechts: el.scrollLeft + el.clientWidth < el.scrollWidth - 2,
  };
}

/** De actieve pagina in beeld schuiven: anders sta je op de zevende jeugdpagina
 *  en zie je op een telefoon alleen de eerste drie, zonder te weten waar je bent. */
function actiefInBeeld() {
  const el = rij.value;
  if (!el || !scrolt(el)) return;
  const aan = el.querySelector<HTMLElement>('[aria-current="page"]');
  if (!aan) return;
  const links = aan.offsetLeft - el.offsetLeft;
  const rechts = links + aan.offsetWidth;
  // Valt hij rechts weg, dan zijn rechterkant in beeld en niet zijn linker:
  // anders staat de laatste tab half onder de vervaagde rand, en juist daar
  // staat bij een gedimde pagina "geen gegevens".
  if (links < el.scrollLeft) el.scrollLeft = Math.max(0, links - 24);
  else if (rechts > el.scrollLeft + el.clientWidth) el.scrollLeft = rechts - el.clientWidth + 24;
}

function herteken() { actiefInBeeld(); meetRand(); }

// Ook de gedimde stand telt mee: die komt pas binnen met het manifest, maakt de
// tab breder ("geen gegevens") en verandert dus wat er in beeld moet. De
// ResizeObserver ziet dat niet, want de rij zelf wordt niet breder, alleen
// zijn inhoud.
watch(() => `${route.name as string}|${paginas.value.map((p) => `${p.id}:${gedimd(p)}`).join(',')}`,
  () => nextTick(herteken));

// De rij bestaat pas als `tonen` waar is, en dat hangt aan het manifest dat
// nog binnenkomt. Daarom de rij zelf volgen en niet alleen onMounted: anders
// hangt de waarnemer aan niets en blijft de rand na een draai van de telefoon
// op de oude stand staan.
let ro: ResizeObserver | null = null;
onMounted(() => { ro = new ResizeObserver(() => requestAnimationFrame(meetRand)); if (rij.value) ro.observe(rij.value); herteken(); });
watch(rij, (el, oud) => {
  if (oud) ro?.unobserve(oud);
  if (el) { ro?.observe(el); herteken(); }
}, { flush: 'post' });
onBeforeUnmount(() => ro?.disconnect());
</script>

<template>
  <nav v-if="tonen && domein" class="domeinnav" :aria-label="domein.naam">
    <!-- De naam van het domein staat er zichtbaar bij: de kop zegt het ook, maar
         die is op een telefoon ingeklapt achter Menu. Zonder deze regel zie je
         daar een rij tabs zonder te weten waar ze bij horen. -->
    <p class="domein-naam" aria-hidden="true">
      <component :is="icoonVan(domein.icoon)" :size="15" :stroke-width="1.75" aria-hidden="true" />
      <span class="domein-cluster">{{ domein.cluster }} ›</span>
      {{ domein.naam }}
      <!-- Alleen als de rij niet past. De vervaagde rand zegt dát er meer is,
           dit zegt hoeveel: op een telefoon zie je van zeven jeugdpagina's er
           tweeënhalf, en een afgesneden woord leest snel als een fout. Kort, want
           op 390px moet het naast de langste domeinnaam passen. De pijl wijst
           naar de kant waar nog iets staat. -->
      <span v-if="rand.links || rand.rechts" class="aantal">· {{ paginas.length }} pagina's {{ rand.rechts ? '→' : '←' }}</span>
    </p>
    <ul ref="rij" class="domein-tabs"
        :class="{ 'meer-links': rand.links, 'meer-rechts': rand.rechts }"
        @scroll.passive="meetRand">
      <li v-for="p in paginas" :key="p.id">
        <RouterLink
          class="domein-tab"
          :class="{ dof: gedimd(p), aan: p.id === route.name }"
          :to="{ name: p.id }"
          :aria-current="p.id === route.name ? 'page' : undefined"
          :title="gedimd(p) ? `${p.titel}: ${dofUitleg}` : (p.titel !== label(p) ? p.titel : undefined)"
        >
          <component :is="icoonVan(p.icoon)" :size="16" :stroke-width="1.75" aria-hidden="true" />
          <span class="naam">{{ label(p) }}</span>
          <!-- Zichtbaar en niet alleen in de tooltip: een telefoon kent geen
               hover, en dimmen alleen zegt niet wáárom iets grijs is.
               De spatie staat bínnen de span: Vue haalt witruimte tussen twee
               elementen weg, en dan las een schermlezer "Wijken & buurten· geen
               gegevens". In de flexrij valt een voorloopspatie visueel weg. -->
          <span v-if="gedimd(p)" class="dof-uitleg"> · geen gegevens</span>
        </RouterLink>
      </li>
    </ul>
  </nav>
</template>

<style scoped>
/* Een eigen vlak in --surface2, dezelfde trede als de tabrij in de kop: het is
   dezelfde soort navigatie, een niveau dieper. Geen kleur — die draagt in deze
   ontwerptaal alleen data en status. */
.domeinnav {
  display: flex; align-items: center; gap: 12px;
  margin: 0 0 18px;
  padding: 4px 6px 4px 12px;
  background: var(--surface2);
  border: 1px solid var(--border);
  border-radius: var(--hoek);
}
.domein-naam {
  display: flex; align-items: center; gap: 6px; flex-shrink: 0;
  margin: 0; padding-right: 12px; border-right: 1px solid var(--border);
  font-size: var(--letter-klein); font-weight: 600; text-transform: uppercase; letter-spacing: .05em;
  color: var(--text-muted); white-space: nowrap;
}
/* Naast de tabs, op een tablet, zou de aanwijzing zelf de ruimte opeten waar ze
   over gaat; daar volstaat de vervaagde rand. Op een telefoon staat de naam op
   een eigen regel en kost ze niets. */
.aantal { display: none; font-weight: 400; text-transform: none; letter-spacing: 0; }
.domein-cluster { font-weight: 400; color: var(--text-muted); text-transform: none; letter-spacing: 0; }
@media (max-width: 640px) { .domein-cluster { display: none; } }
/* DOORLOPEN IN PLAATS VAN SCROLLEN. Wat niet op één regel past, staat op de volgende; er
   staat dus nooit een pagina buiten beeld, ook niet op een telefoon. De
   vervaagde rand en de teller hieronder blijven als vangnet, maar met wrap
   scrolt de rij niet meer en meet meetRand() dus niets. */
.domein-tabs {
  display: flex; flex-wrap: wrap; gap: 2px; min-width: 0;
  list-style: none; margin: 0; padding: 0;
}
.domein-tabs::-webkit-scrollbar { display: none; }
.domein-tabs.meer-rechts { mask-image: linear-gradient(to right, #000 calc(100% - 40px), transparent); }
.domein-tabs.meer-links { mask-image: linear-gradient(to left, #000 calc(100% - 40px), transparent); }
.domein-tabs.meer-links.meer-rechts {
  mask-image: linear-gradient(to right, transparent, #000 40px, #000 calc(100% - 40px), transparent);
}
.domein-tabs > li { flex-shrink: 0; }

.domein-tab {
  display: flex; align-items: center; gap: 7px; min-height: 34px;
  padding: 6px 10px; border-radius: var(--hoek-sm);
  color: var(--text-muted); text-decoration: none; white-space: nowrap; font-size: var(--letter-gewoon);
}
.domein-tab:hover { background: var(--hover); color: var(--text); }
/* Binnen het item, zodat het masker en de overflow de focusrand niet afknippen. */
.domein-tab:focus-visible { outline: 2px solid var(--focus); outline-offset: -2px; }
/* De stand hangt niet aan kleur alleen: ook een achtergrond en een dikkere letter. */
.domein-tab.aan { background: var(--kies); color: var(--accent-light); font-weight: 600; }
/* Gedimd zonder de tekst doorzichtig te maken. De kop dimt met opacity, maar
   gemeten haalde dat hier 3,7:1 in beide thema's — onder de 4,5:1 die kleine
   tekst nodig heeft. Wat "hier is niets" zegt, is de zichtbare tekst erachter;
   het icoon mag wijken, want dat is versiering (aria-hidden). */
.domein-tab.dof :deep(svg) { opacity: 0.45; }
.dof-uitleg { font-size: var(--letter-klein); font-weight: 400; }

/* Op een telefoon de naam boven de rij en niet ernaast: naast elkaar blijft er
   voor de tabs zelf een derde van de breedte over. De tabs worden 44px hoog —
   een vinger is geen muis — en de rij loopt tot de rand van het vlak door, zodat
   de vervaagde rand op de plek staat waar je ook echt kunt vegen. */
@media (max-width: 768px) {
  .domeinnav { flex-direction: column; align-items: stretch; gap: 2px; padding: 8px 4px 4px; }
  .domein-naam { border-right: 0; padding: 0 8px; white-space: normal; flex-wrap: wrap; }
  /* Doorlopend over meer regels: 40px is genoeg voor een vinger zolang de tabs
     met ruimte ertussen staan, en het houdt het blok compact. */
  .domein-tab { min-height: 40px; }
  .domein-tabs { gap: 4px; }
  .aantal { display: inline; }
}

/* Op papier is dit geen navigatie maar ruis boven de titel. */
@media print {
  .domeinnav { display: none; }
}
</style>
