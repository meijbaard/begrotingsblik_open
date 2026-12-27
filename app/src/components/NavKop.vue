<script setup lang="ts">
// De kop: boven de secties, eronder de pagina's van de gekozen sectie als
// tabbladen. Binnen Domeinen is dat één tab per domein; de pagina's van een
// domein staan op de pagina zelf (DomeinNav.vue). Tot en met 768px staat er één
// knop Menu, die een paneel opent met alles.
import { computed, defineAsyncComponent, ref, watch, nextTick, onMounted, onBeforeUnmount } from 'vue';
import { useRoute } from 'vue-router';
import {
  SECTIES, menuVoor, beschikbaar, zichtbareDomeinen,
  type Pagina, type ManifestLite,
} from '@/lib/paginas';
import { icoonVan, type IcoonNaam } from '@/lib/iconen';
import { ChevronDown, Search, Menu, X } from '@lucide/vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData } from '@/lib/findata';
import { laadWapens, type Wapen } from '@/lib/wapens';
import GemeenteKiezer from '@/components/GemeenteKiezer.vue';
// Het zoekpalet pas laden als iemand het opent. NavKop staat op elke pagina en
// zit dus in de startbundel; het palet (met zijn rangschikking en opmaak) zou
// die bundel voor iedereen zwaarder maken, ook voor wie nooit zoekt. Een
// tiende van een seconde bij de eerste Ctrl+K is de betere ruil.
const ZoekPalet = defineAsyncComponent(() => import('@/components/ZoekPalet.vue'));

const gemeente = useGemeente();
const route = useRoute();

const manifest = ref<ManifestLite | null>(null);
watch(() => gemeente.actief, async (slug) => {
  manifest.value = null;
  if (!slug || gemeente.landelijk) return;
  try { manifest.value = (await laadFinData(slug)).manifest; }
  catch { manifest.value = null; }
}, { immediate: true });

// De pagina's in het menu voor deze gemeente. De balk, de domeinen, het mobiele
// menu en het zoekpalet lezen alleen deze lijst, zodat ze gelijk lopen.
const zichtbaar = computed(() => (gemeente.actief ? menuVoor(gemeente.landelijk, manifest.value) : []));
const secties = computed(() =>
  SECTIES.filter((s) => zichtbaar.value.some((p) => p.sectie === s.naam)));
const domeinen = computed(() => zichtbareDomeinen(zichtbaar.value));

// Een route buiten het menu (een onbekend adres) markeert geen sectie.
const hier = computed(() => zichtbaar.value.find((p) => p.id === route.name));
const actieveSectie = computed(() =>
  hier.value?.sectie ?? '');
const actiefDomein = computed(() => hier.value?.domein ?? '');

const eerste = (sectie: string) => zichtbaar.value.find((p) => p.sectie === sectie);
const eersteVanDomein = (domein: string) => zichtbaar.value.find((p) => p.domein === domein);
// Het gemeentewapen, als dat er is (lib/wapens.ts).
const wapen = ref<Wapen | null>(null);
watch(() => gemeente.huidige?.code, async (code) => {
  wapen.value = null;
  const w = code ? (await laadWapens())[code] ?? null : null;
  if (code === gemeente.huidige?.code) wapen.value = w;
}, { immediate: true });

const label = (p: Pagina) => p.tab ?? p.titel;

/** Een pagina waarvan deze gemeente de gegevens niet heeft, blijft klikbaar maar
 *  gedimd — anders verspringt de balk per gemeente en weet je niet of iets weg
 *  is of nooit bestond. De uitleg staat in de tooltip én in de toegankelijke
 *  naam, en op de pagina zelf de terugvalkaart: niet alleen bij hover. */
const gedimd = (p: Pagina) => !gemeente.landelijk && !beschikbaar(p.id, manifest.value);
const dofUitleg = computed(() => `nog geen gegevens voor ${gemeente.huidige?.naam ?? 'deze gemeente'}`);

/** Eén vorm voor de tabrij, of hij nu pagina's draagt of domeinen. */
interface Tab {
  sleutel: string;
  label: string;
  titel: string;
  icoon: IcoonNaam;
  naar: string;
  actief: boolean;
  /** 'page' als de tab de huidige pagina ís, 'true' als hij er de ouder van is. */
  huidig: 'page' | 'true' | undefined;
  dof: boolean;
  /** Alleen binnen Domeinen: het cluster (sociaal of fysiek domein) waarmee
   *  deze tab een nieuw blok begint, behalve bij de eerste. Daar komt een
   *  scheidingslijn vóór, zodat zorg en fysiek domein niet door elkaar lezen. */
  clusterNieuw?: string;
}

const tabbladen = computed<Tab[]>(() => {
  if (actieveSectie.value === 'Domeinen') {
    // Eén tab per domein, met de eerste zichtbare pagina als doel. Een domein
    // zonder zichtbare pagina staat er niet (zichtbareDomeinen), dus `doel`
    // bestaat altijd.
    return domeinen.value.map((d, i, alle) => {
      const doel = eersteVanDomein(d.naam)!;
      const actief = d.naam === actiefDomein.value;
      return {
        sleutel: `domein:${d.naam}`, label: d.tab ?? d.naam, titel: `${d.naam} (${d.cluster.toLowerCase()})`, icoon: d.icoon,
        naar: doel.id, actief, huidig: actief ? 'true' : undefined, dof: false,
        clusterNieuw: i > 0 && alle[i - 1].cluster !== d.cluster ? d.cluster : undefined,
      };
    });
  }
  // Binnen Financiën een lijn waar de groep wisselt (FINANCIEN_GROEPEN), zoals
  // tussen sociaal en fysiek domein.
  return zichtbaar.value.filter((p) => p.sectie === actieveSectie.value).map((p, i, alle) => {
    const actief = p.id === route.name;
    return {
      sleutel: p.id, label: label(p), titel: p.groep ? `${p.titel} (${p.groep.toLowerCase()})` : p.titel, icoon: p.icoon, naar: p.id,
      actief, huidig: actief ? 'page' : undefined, dof: gedimd(p),
      clusterNieuw: i > 0 && p.groep && alle[i - 1].groep !== p.groep ? p.groep : undefined,
    };
  });
});

/** Pagina's van één sectie, opgedeeld waar `groep` wisselt (Financiën); de
 *  groep is dan de kop, net als het cluster bij Domeinen. Zonder groep één blok. */
function groepeerOpGroep(paginas: Pagina[]) {
  const uit: { naam: string; paginas: Pagina[]; cluster: string | undefined }[] = [];
  for (const p of paginas) {
    const laatste = uit.at(-1);
    if (laatste && laatste.cluster === p.groep) laatste.paginas.push(p);
    else uit.push({ naam: '', paginas: [p], cluster: p.groep });
  }
  return uit.length ? uit : [{ naam: '', paginas, cluster: undefined }];
}

// Het mobiele menu: elke sectie als kop met haar pagina's, en binnen Domeinen
// de domeinen als tussenkop. Dezelfde bron als de balk, dus wat daar ontbreekt
// (rol, geen data) ontbreekt hier ook.
//
// Een sectie met maar één pagina (Vandaag, sinds Start en Dashboard samen zijn)
// is geen uitklapper maar een gewone link: een kop die openklapt naar één
// regel met dezelfde naam is een tik voor niets.
const mobielMenu = computed(() => secties.value.map((s) => ({
  ...s,
  enkel: (() => {
    const eigen = zichtbaar.value.filter((p) => p.sectie === s.naam);
    return eigen.length === 1 ? eigen[0] : null;
  })(),
  groepen: s.naam === 'Domeinen'
    ? domeinen.value.map((d, j, alle) => ({
      naam: d.naam, paginas: zichtbaar.value.filter((p) => p.domein === d.naam),
      cluster: j === 0 || alle[j - 1].cluster !== d.cluster ? d.cluster : undefined,
    }))
    : groepeerOpGroep(zichtbaar.value.filter((p) => p.sectie === s.naam)),
})));

// De tabbladen beginnen onder het actieve sectie-icoon, zodat je ziet dat ze
// erbij horen. De plek hangt af van het aantal secties en is niet in CSS te
// weten, dus wordt hij gemeten. Scrolt een van beide rijen, dan beginnen de
// tabbladen gewoon links.
const kop = ref<HTMLElement | null>(null);
const sectieRij = ref<HTMLElement | null>(null);
const tabRij = ref<HTMLElement | null>(null);
const inspring = ref(32);

/** De x van een element in de layout, zónder transforms of lopende overgangen
 *  mee te tellen. getBoundingClientRect() doet dat wel en meet dan de vorige
 *  stand of iets halverwege de animatie. */
function xInLayout(el: HTMLElement): number {
  let x = 0;
  let n: HTMLElement | null = el;
  while (n) { x += n.offsetLeft; n = n.offsetParent as HTMLElement | null; }
  return x;
}

const scrolt = (el: HTMLElement | null) => !!el && el.scrollWidth > el.clientWidth + 1;

function meetUitlijning() {
  const el = kop.value;
  const rij = tabRij.value;
  const actief = sectieRij.value?.querySelector<HTMLElement>('.sectie.aan');
  if (!el || !rij) return;
  if (!actief || scrolt(sectieRij.value)) { inspring.value = 32; return; }

  const doel = xInLayout(actief) - xInLayout(rij);
  // Niet verder inspringen dan er ruimte is, anders schuift het laatste tabblad
  // uit beeld. Opgeteld per kind, met marges en de gap van 2px.
  const breedte = ([...rij.children] as HTMLElement[]).reduce((a, k) => {
    const st = getComputedStyle(k);
    return a + k.offsetWidth + parseFloat(st.marginLeft || '0') + parseFloat(st.marginRight || '0') + 2;
  }, 0);
  const ruimte = Math.max(32, rij.clientWidth - breedte - 32 - 4);
  inspring.value = Math.round(Math.max(32, Math.min(doel, ruimte)));
}

// DE VERVAAGDE RAND: ZIEN DAT ER MEER IS
//   Een rij die horizontaal scrolt, verbergt wat rechts staat zonder dat te
//   zeggen — op een tablet zonder zichtbare schuifbalk helemaal. Een rand die
//   uitloopt naar transparant zegt "hier gaat het verder", aan de kant waar
//   het verder gaat. Gemeten bij elke scroll en elke maatwisseling.
const randSecties = ref({ links: false, rechts: false });
const randTabs = ref({ links: false, rechts: false });
function meetRand(el: HTMLElement | null) {
  if (!el || !scrolt(el)) return { links: false, rechts: false };
  return {
    links: el.scrollLeft > 2,
    rechts: el.scrollLeft + el.clientWidth < el.scrollWidth - 2,
  };
}
function meetRanden() {
  randSecties.value = meetRand(sectieRij.value);
  randTabs.value = meetRand(tabRij.value);
}

/** Het actieve item in beeld schuiven als de rij scrolt: anders sta je op een
 *  tablet op het negende tabblad en zie je niet welk er open staat. */
function actiefInBeeld() {
  for (const rij of [sectieRij.value, tabRij.value]) {
    if (!rij || !scrolt(rij)) continue;
    const aan = rij.querySelector<HTMLElement>('.aan, .tab-aan');
    if (!aan) continue;
    const links = aan.offsetLeft - rij.offsetLeft;
    if (links < rij.scrollLeft || links + aan.offsetWidth > rij.scrollLeft + rij.clientWidth) {
      rij.scrollLeft = links - 24;
    }
  }
}

// Past de rij met secties niet, dan tonen ze alleen hun icoon, met de naam als
// tooltip en voor de schermlezer. Alleen opnieuw beslissen bij een andere breedte
// of andere secties: het omschakelen verandert zelf de breedte.
const compact = ref(false);
let compactSleutel = '';
async function beslisCompact() {
  const sleutel = `${kop.value?.clientWidth ?? 0}|${secties.value.map((s) => s.naam).join(',')}|${actieveSectie.value}`;
  if (sleutel === compactSleutel) return;
  compactSleutel = sleutel;
  compact.value = false;
  await nextTick();
  compact.value = scrolt(sectieRij.value);
}

async function herteken() {
  await beslisCompact();
  meetUitlijning();
  // De inspringing is reactief en staat pas na de volgende tick in de DOM. Wie
  // de randen meteen meet, meet de oude stand: dan bleef er een vervaagde rand
  // staan op een rij die na het inspringen precies paste.
  nextTick(() => { actiefInBeeld(); meetRanden(); });
}

watch(() => `${actieveSectie.value}|${route.name as string}|${tabbladen.value.map((t) => t.sleutel).join(',')}`,
  () => nextTick(herteken), { immediate: true });

onMounted(() => {
  herteken();
  // Alle rijen in de gaten houden: de kop verandert niet van formaat als alleen
  // de gemeentenaam korter wordt, en dan klopte de meting tientallen pixels niet.
  const ro = new ResizeObserver(() => requestAnimationFrame(herteken));
  for (const kies of ['.secties', '.tabbladen', '.rechts']) {
    const e = kop.value?.querySelector(kies);
    if (e) ro.observe(e);
  }
  if (kop.value) ro.observe(kop.value);
  onBeforeUnmount(() => ro.disconnect());
});

// HET MOBIELE MENU
//   Een uitklappaneel en geen dialoog: de kop blijft gewoon staan en het paneel
//   is wat eronder openklapt, zonder dialoog. Daarom aria-expanded op
//   de knop en geen focusval. Wel de twee dingen die een paneel van dit formaat
//   nodig heeft: de focus gaat bij openen naar het eerste item (anders begint
//   een toetsenbord- of schermlezer-gebruiker onder een scherm vol links) en bij
//   sluiten terug naar de knop (anders staat de focus op iets wat weg is).
const mobielOpen = ref(false);
const menuKnop = ref<HTMLButtonElement | null>(null);
const paneel = ref<HTMLElement | null>(null);

// In het mobiele menu staan de secties ingeklapt, behalve die waarin je staat.
const mobielUitgeklapt = ref<Set<string>>(new Set());
function wisselMobielSectie(naam: string) {
  const nieuw = new Set(mobielUitgeklapt.value);
  if (nieuw.has(naam)) nieuw.delete(naam); else nieuw.add(naam);
  mobielUitgeklapt.value = nieuw;
}

function openMobiel() {
  mobielUitgeklapt.value = new Set(actieveSectie.value ? [actieveSectie.value] : []);
  mobielOpen.value = true;
  nextTick(() => paneel.value?.querySelector<HTMLElement>('a, button, select')?.focus());
}
function sluitMobiel(focusTerug = true) {
  if (!mobielOpen.value) return;
  mobielOpen.value = false;
  if (focusTerug) nextTick(() => menuKnop.value?.focus());
}

// Bij een routewissel dicht, maar de focus niet terug naar de knop: wie een
// pagina koos, wil verder op die pagina (App.vue en de skip-link regelen de rest).
watch(() => route.fullPath, () => sluitMobiel(false));

// Het zoekpalet. Ctrl+K of Cmd+K overal, en een knop in de kop. Het palet
// zoekt in `zichtbaar`: wat je niet in het menu mag zien, vind je ook niet.
const zoekOpen = ref(false);
// Wordt waar bij de eerste keer openen en blijft dat: daarna staat het palet
// gewoon in de DOM-boom (met v-if binnenin), zodat het niet bij elke opening
// opnieuw gemount hoeft te worden.
const zoekGeladen = ref(false);
watch(zoekOpen, (open) => { if (open) zoekGeladen.value = true; });
const opMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
const sneltoets = opMac ? '⌘K' : 'Ctrl K';
function openZoeken() {
  // Het mobiele paneel dicht zonder de focus terug te zetten: die gaat naar het
  // palet, en na het palet terug naar wat ervoor focus had.
  if (mobielOpen.value) {
    mobielOpen.value = false;
    nextTick(() => { menuKnop.value?.focus(); zoekOpen.value = true; });
    return;
  }
  zoekOpen.value = true;
}

function opToets(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    if (!zoekOpen.value) openZoeken();
    return;
  }
  if (e.key === 'Escape' && !zoekOpen.value && mobielOpen.value) {
    e.preventDefault();
    sluitMobiel();
  }
}

// Wordt het scherm breder dan het telefoonmenu terwijl het openstaat (een
// tablet die kantelt), dan hoort het dicht: boven 768px is er geen knop meer
// om het mee te sluiten.
let breed: MediaQueryList | null = null;
const opBreed = (e: MediaQueryListEvent) => { if (e.matches) sluitMobiel(false); };
onMounted(() => {
  document.addEventListener('keydown', opToets);
  breed = window.matchMedia('(min-width: 769px)');
  breed.addEventListener('change', opBreed);
});
onBeforeUnmount(() => {
  document.removeEventListener('keydown', opToets);
  breed?.removeEventListener('change', opBreed);
});
</script>

<template>
  <header ref="kop" class="kop">
    <div class="rij bovenrij">
      <RouterLink class="merkblok" :to="{ name: 'start' }">
        <img v-if="wapen" class="merk" :src="`/assets/wapens/${wapen.bestand}`" alt="" width="26" height="26">
        <picture v-else class="merkbeeld">
          <source :srcset="'/assets/logo/merk-licht.svg'" media="(prefers-color-scheme: dark)">
          <img class="merk" :src="'/assets/logo/merk.svg'" alt="" width="26" height="26">
        </picture>
        <span class="merknaam">{{ gemeente.huidige?.naam ?? 'Begrotingsblik' }}</span>
      </RouterLink>

      <nav v-if="secties.length > 1" ref="sectieRij" class="secties scrolt"
           :class="{ 'meer-links': randSecties.links, 'meer-rechts': randSecties.rechts, compact }"
           aria-label="Hoofdmenu" @scroll.passive="meetRanden">
        <RouterLink
          v-for="s in secties"
          :key="s.naam"
          class="sectie"
          :class="{ aan: s.naam === actieveSectie }"
          :to="{ name: eerste(s.naam)!.id }"
          :aria-current="s.naam === actieveSectie ? 'true' : undefined"
          :title="compact && s.naam !== actieveSectie ? s.naam : undefined"
        >
          <component :is="icoonVan(s.icoon)" class="icoon" :size="18" :stroke-width="1.75" aria-hidden="true" />
          <span class="naam">{{ s.naam }}</span>
        </RouterLink>
      </nav>

      <div class="rechts">
        <button v-if="gemeente.actief" class="zoekknop" type="button" aria-haspopup="dialog" @click="openZoeken">
          <Search :size="16" :stroke-width="1.75" aria-hidden="true" />
          <span class="zoek-tekst">Zoeken</span>
          <kbd class="sneltoets" aria-hidden="true">{{ sneltoets }}</kbd>
        </button>
        <!-- Zonder gemeente staat de kiezer midden op de pagina (App.vue). -->
        <div v-if="gemeente.actief" class="kiezer"><GemeenteKiezer /></div>
      </div>

      <!-- Alleen tot en met 768px: zie de kop van dit bestand. -->
      <div class="mobiel-knoppen">
        <button v-if="gemeente.actief" class="mobiel-knop" type="button" aria-label="Zoeken" aria-haspopup="dialog" @click="openZoeken">
          <Search :size="18" :stroke-width="1.75" aria-hidden="true" />
        </button>
        <button ref="menuKnop" class="mobiel-knop menu-knop" type="button"
                :aria-expanded="mobielOpen" aria-controls="mobiel-menu"
                @click="mobielOpen ? sluitMobiel() : openMobiel()">
          <component :is="mobielOpen ? X : Menu" :size="18" :stroke-width="1.75" aria-hidden="true" />
          <span>Menu</span>
        </button>
      </div>
    </div>

    <!-- De band draagt de kleur en de kleefpositie, de rij erbinnen het kader.
         Andersom — allebei op de nav — liep de helderheidstrede mee in de
         1280px en hield de kleur halverwege het scherm op. Een balk die stopt
         waar de tekst stopt is geen balk maar een vlak. -->
    <div v-if="tabbladen.length > 1" class="tabbalk">
      <nav ref="tabRij" class="rij tabbladen scrolt"
           :class="{ 'meer-links': randTabs.links, 'meer-rechts': randTabs.rechts }"
           :aria-label="actieveSectie === 'Domeinen' ? 'Domeinen' : `Pagina's in ${actieveSectie}`"
           :style="{ paddingLeft: `${inspring}px` }" @scroll.passive="meetRanden">
        <template v-for="t in tabbladen" :key="t.sleutel">
          <span v-if="t.clusterNieuw" class="cluster-scheiding" role="separator" :aria-label="t.clusterNieuw"
                :title="t.clusterNieuw" />
          <RouterLink
            class="tab"
            :class="{ dof: t.dof, 'tab-aan': t.actief }"
            :to="{ name: t.naar }"
            :aria-current="t.huidig"
            :title="t.dof ? `${t.titel}: ${dofUitleg}` : (t.titel !== t.label ? t.titel : undefined)"
          >
            <component :is="icoonVan(t.icoon)" class="icoon" :size="17" :stroke-width="1.75" aria-hidden="true" />
            <span class="naam">{{ t.label }}</span>
            <span v-if="t.dof" class="onzichtbaar">({{ dofUitleg }})</span>
          </RouterLink>
        </template>
      </nav>
    </div>

    <div v-if="mobielOpen" id="mobiel-menu" ref="paneel" class="paneel">
      <button v-if="gemeente.actief" class="paneel-item paneel-zoek" type="button" aria-haspopup="dialog" @click="openZoeken">
        <Search :size="16" :stroke-width="1.75" aria-hidden="true" />
        Zoek een pagina
      </button>
      <nav aria-label="Menu">
        <!-- Id's op volgnummer en niet op naam: "Raad & College" bevat een
             spatie, en een id met een spatie is in aria-controls of
             aria-labelledby twee verwijzingen die allebei nergens heen gaan. -->
        <section v-for="(s, i) in mobielMenu" :key="s.naam" class="paneel-sectie"
                 :aria-labelledby="`mm-kop-${i}`">
          <h2 class="paneel-kop">
            <RouterLink v-if="s.enkel" :id="`mm-kop-${i}`" class="paneel-klap" :class="{ aan: s.enkel.id === route.name }"
                        :to="{ name: s.enkel.id }" :aria-current="s.enkel.id === route.name ? 'page' : undefined">
              <component :is="icoonVan(s.icoon)" :size="15" :stroke-width="1.75" aria-hidden="true" />
              <span>{{ s.naam }}</span>
            </RouterLink>
            <button v-else :id="`mm-kop-${i}`" class="paneel-klap" type="button"
                    :aria-expanded="mobielUitgeklapt.has(s.naam)" :aria-controls="`mm-inhoud-${i}`"
                    @click="wisselMobielSectie(s.naam)">
              <component :is="icoonVan(s.icoon)" :size="15" :stroke-width="1.75" aria-hidden="true" />
              <span>{{ s.naam }}</span>
              <span class="paneel-aantal">{{ s.groepen.reduce((n, g) => n + g.paginas.length, 0) }}</span>
              <ChevronDown class="paneel-pijl" :size="16" :stroke-width="1.75" aria-hidden="true" />
            </button>
          </h2>
          <div v-if="!s.enkel" :id="`mm-inhoud-${i}`" :hidden="!mobielUitgeklapt.has(s.naam)">
            <template v-for="g in s.groepen" :key="g.naam">
              <p v-if="g.cluster" class="paneel-cluster">{{ g.cluster }}</p>
              <h3 v-if="g.naam" class="paneel-tussenkop">{{ g.naam }}</h3>
              <ul class="paneel-lijst">
                <li v-for="p in g.paginas" :key="p.id">
                  <RouterLink class="paneel-item" :class="{ dof: gedimd(p), aan: p.id === route.name }"
                              :to="{ name: p.id }" :aria-current="p.id === route.name ? 'page' : undefined">
                    <component :is="icoonVan(p.icoon)" :size="16" :stroke-width="1.75" aria-hidden="true" />
                    <span>{{ p.titel }}</span>
                    <span v-if="gedimd(p)" class="dof-uitleg">{{ dofUitleg }}</span>
                  </RouterLink>
                </li>
              </ul>
            </template>
          </div>
        </section>
      </nav>

      <section v-if="gemeente.alle.length > 1" class="paneel-sectie paneel-wie" aria-labelledby="mm-gemeente">
        <h2 id="mm-gemeente" class="paneel-kop">Gemeente</h2>
        <div class="paneel-kiezer"><GemeenteKiezer /></div>
      </section>
    </div>

    <ZoekPalet v-if="zoekGeladen" v-model:open="zoekOpen" :paginas="zichtbaar" :gedimd="gedimd" :dof-uitleg="dofUitleg" />
  </header>
</template>

<style scoped>
.kop { position: relative; background: var(--surface); border-bottom: 1px solid var(--border); }
/* Hetzelfde kader als de inhoud (App.vue); de achtergrond loopt wel door. */
.rij { display: flex; align-items: center; gap: 12px;
  max-width: 1280px; margin-inline: auto; width: 100%; padding: 0 32px; }
.bovenrij { min-height: 48px; }

.kiezer { flex: 0 0 auto; width: 12rem; }
.merkblok { display: flex; align-items: center; gap: 8px; flex-shrink: 0; color: var(--text); text-decoration: none; }
.merkblok:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; border-radius: var(--hoek-sm); }
.merk { width: 26px; height: 26px; object-fit: contain; }
.merknaam { font-weight: 600; font-size: var(--letter-basis); white-space: nowrap; }

/* De secties staan gecentreerd. Past de rij niet (tablet), dan krimpt hij en scrolt
   hij: min-width 0 is wat flex dat laat doen in plaats van de kop te laten
   overlopen. */
.secties { display: flex; gap: 2px; margin-inline: auto; min-width: 0; }
.sectie {
  display: flex; align-items: center; gap: 6px; flex-shrink: 0;
  padding: 6px 8px; border-radius: var(--hoek-sm);
  color: var(--text-muted); text-decoration: none; white-space: nowrap; font-size: var(--letter-gewoon);
}
.sectie:hover { background: var(--hover); color: var(--text); }
.sectie:focus-visible { outline: 2px solid var(--focus); outline-offset: -2px; }
/* De stand hangt niet aan kleur alleen: ook een achtergrond en dikkere letter. */
.sectie.aan { background: var(--kies); color: var(--accent-light); font-weight: 600; }
/* Compact: alleen het icoon, behalve bij de actieve sectie. De naam blijft er
   voor de schermlezer (zelfde techniek als .onzichtbaar). */
.secties.compact .sectie:not(.aan) .naam {
  position: absolute; width: 1px; height: 1px; overflow: hidden;
  clip: rect(0 0 0 0); white-space: nowrap;
}
.secties.compact .sectie:not(.aan) { padding-inline: 9px; }

/* EEN RIJ DIE SCROLT, EN DAT LAAT ZIEN
   Geen zichtbare schuifbalk van het systeem (die is op een tablet er niet, en
   op een laptop een grijze streep door de kop), maar een rand die vervaagt aan
   de kant waar meer staat. Het masker en niet een kleurverloop eroverheen: dat
   zou de achtergrondkleur moeten kennen, en die verschilt per rij en per thema.
   De focusrand staat binnen het item (outline-offset negatief), zodat het
   masker en de overflow hem niet afknippen. */
.scrolt { overflow-x: auto; scrollbar-width: none; }
.tabbladen.scrolt { overflow-x: visible; }
.scrolt::-webkit-scrollbar { display: none; }
.scrolt.meer-rechts { mask-image: linear-gradient(to right, #000 calc(100% - 40px), transparent); }
.scrolt.meer-links { mask-image: linear-gradient(to left, #000 calc(100% - 40px), transparent); }
.scrolt.meer-links.meer-rechts {
  mask-image: linear-gradient(to right, transparent, #000 40px, #000 calc(100% - 40px), transparent);
}

.rechts { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }
.zoekknop {
  display: flex; align-items: center; gap: 6px;
  font: inherit; font-size: var(--letter-gewoon);
  padding: 5px 8px; border: 1px solid var(--border); background: transparent; color: var(--text-muted);
  border-radius: var(--hoek-sm); cursor: pointer;
}
.zoekknop:hover { background: var(--hover); color: var(--text); }
.zoekknop:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
.sneltoets {
  font: inherit; font-size: var(--letter-klein); padding: 0 4px;
  border: 1px solid var(--border); border-radius: var(--hoek-xs); color: var(--text-muted);
}
/* Alleen deze rij plakt: twee plakkende rijen kosten op een laptop te veel ruimte. */
/* De band: volle breedte, en hij draagt de helderheidstrede en de kleefpositie.
   EEN TREDE ANDERS DAN DE RIJ ERBOVEN, EN GEEN ANDERE KLEUR.
   De ontwerptaal is neutraal grijs: kleur draagt alleen data en status. Het
   verschil tussen de twee rijen hoort dus in helderheid te zitten, en daar is
   --surface2 precies de trede voor. */
.tabbalk {
  position: sticky; top: 0; z-index: 10;
  background: var(--surface2);
  border-top: 1px solid var(--border);
}
.tabbladen {
  gap: 2px; padding-block: 6px;
  /* Doorlopen op een tweede regel in plaats van scrollen: wat niet past, staat
     eronder in plaats van onzichtbaar rechts. */
  flex-wrap: wrap; row-gap: 2px;
  /* padding-left komt uit meetUitlijning(): de rij begint onder het actieve
     sectie-item. Deze waarde geldt tot de eerste meting en als een rij scrolt. */
}
/* Dezelfde vorm als de secties erboven: een icoon met zijn naam ernaast. */
.tab {
  display: flex; align-items: center; gap: 7px; flex-shrink: 0;
  padding: 6px 9px; border-radius: var(--hoek-sm);
  color: var(--text-muted); text-decoration: none; white-space: nowrap; font-size: var(--letter-gewoon);
}
.tab:hover { background: var(--hover); color: var(--text); }
.tab:focus-visible { outline: 2px solid var(--focus); outline-offset: -2px; }
/* De stand hangt niet aan kleur alleen: het actieve tabblad draagt ook een
   zwaardere achtergrond en een dikkere letter. */
.tab-aan { background: var(--kies); color: var(--accent-light); font-weight: 600; }
/* Geen gegevens: het icoon wijkt en de naam staat cursief. De tekst zelf blijft
   leesbaar; doorzichtig haalde ze 2,4:1. */
.tab.dof { font-style: italic; }
.tab.dof :deep(svg) { opacity: 0.45; }
/* Tussen sociaal en fysiek domein: een lijn, geen ruimte die op een
   ontbrekend tabblad lijkt. */
.cluster-scheiding {
  flex-shrink: 0; align-self: center; width: 1px; height: 20px; margin-inline: 8px;
  background: var(--border-sterk);
}
/* Voor een schermlezer: de uitleg bij een gedimd tabblad, die anders alleen in
   de tooltip staat. */
.onzichtbaar {
  position: absolute; width: 1px; height: 1px; overflow: hidden;
  clip-path: inset(50%); white-space: nowrap;
}

@media (max-width: 1440px) {
  .sneltoets { display: none; }
}
@media (max-width: 960px) {
  .zoek-tekst { display: none; }
  .zoekknop { padding: 6px; }
}

.mobiel-knoppen { display: none; }
.paneel { display: none; }

/* ── TELEFOON ────────────────────────────────────────────────────────────── */
@media (max-width: 768px) {
  /* Dezelfde inspringing als .inhoud op deze breedte (App.vue:220). Blijft de
     kopregel op 32px staan terwijl de tekst eronder op 16px begint, dan lijnt
     juist op een klein scherm niets meer uit — en daar is de ruimte het
     schaarst. */
  .rij { padding-inline: 16px; }
  .secties, .rechts, .tabbalk { display: none; }

  .mobiel-knoppen { display: flex; gap: 6px; margin-left: auto; }
  .mobiel-knop {
    display: flex; align-items: center; gap: 6px;
    min-height: 40px; min-width: 40px; justify-content: center;
    font: inherit; font-size: var(--letter-basis); font-weight: 600;
    padding: 6px 10px; border: 1px solid var(--border); background: transparent;
    color: var(--text); border-radius: var(--hoek-sm); cursor: pointer;
  }
  .mobiel-knop[aria-expanded="true"] { background: var(--kies); }
  .mobiel-knop:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }

  /* Onder de kop, over de inhoud heen, en zelf scrollend: het paneel is langer
     dan een telefoonscherm en de pagina eronder hoort niet mee te schuiven. */
  .paneel {
    display: block;
    position: absolute; left: 0; right: 0; top: 100%; z-index: 30;
    max-height: calc(100dvh - 49px); overflow-y: auto; overscroll-behavior: contain;
    background: var(--surface); border-bottom: 1px solid var(--border);
    box-shadow: 0 10px 24px rgb(0 0 0 / 25%);
    padding: 8px 16px 20px;
  }
  .paneel-sectie { padding-block: 8px; border-top: 1px solid var(--border); }
  .paneel-kop {
    display: flex; align-items: center; gap: 8px;
    font-size: var(--letter-klein); font-weight: 600; text-transform: uppercase; letter-spacing: .06em;
    color: var(--text-muted); margin: 6px 0 4px;
  }
  /* De sectiekop is in het mobiele menu een knop over de volle breedte: 44px
     hoog, met het aantal pagina's en een pijl die meedraait. */
  .paneel-sectie:not(.paneel-wie) > .paneel-kop { margin: 0; }
  .paneel-klap {
    display: flex; align-items: center; gap: 8px; width: 100%; min-height: 44px;
    padding: 6px 10px 6px 2px; border: 0; background: transparent; cursor: pointer;
    font: inherit; font-size: var(--letter-klein); font-weight: 600; text-transform: uppercase; letter-spacing: .06em;
    color: var(--text-muted); text-align: left; border-radius: var(--hoek-sm);
  }
  .paneel-klap:hover { background: var(--hover); color: var(--text); }
  .paneel-klap:focus-visible { outline: 2px solid var(--focus); outline-offset: -2px; }
  .paneel-klap[aria-expanded="true"] { color: var(--text); }
  /* Een sectie met één pagina is een link in dezelfde vorm. */
  a.paneel-klap { text-decoration: none; }
  a.paneel-klap.aan { color: var(--text); }
  .paneel-aantal { margin-left: auto; font-weight: 400; letter-spacing: 0; }
  .paneel-pijl { flex-shrink: 0; transition: transform .15s ease; }
  .paneel-klap[aria-expanded="true"] .paneel-pijl { transform: rotate(180deg); }
  @media (prefers-reduced-motion: reduce) { .paneel-pijl { transition: none; } }
  .paneel-wie .paneel-kop { text-transform: none; letter-spacing: 0; font-size: var(--letter-basis); color: var(--text); }
  .paneel-tussenkop { font-size: var(--letter-gewoon); font-weight: 600; margin: 10px 0 2px 2px; color: var(--text); }
  .paneel-cluster { font-size: var(--letter-klein); font-weight: 600; letter-spacing: .06em; text-transform: uppercase; margin: 16px 0 0 2px; color: var(--text-muted); }
  .paneel-lijst { list-style: none; margin: 0; padding: 0; }
  /* 44px hoog: een vinger is geen muis. */
  .paneel-item {
    display: flex; align-items: center; gap: 10px; width: 100%; min-height: 44px;
    font: inherit; font-size: var(--letter-groot); text-align: left;
    padding: 8px 10px; border: 0; background: transparent;
    color: var(--text); text-decoration: none; border-radius: var(--hoek-sm); cursor: pointer;
  }
  .paneel-item:hover { background: var(--hover); }
  .paneel-item:focus-visible { outline: 2px solid var(--focus); outline-offset: -2px; }
  .paneel-item.aan { background: var(--kies); font-weight: 600; }
  .paneel-item.dof { color: var(--text-muted); }
  .dof-uitleg { margin-left: auto; font-size: var(--letter-klein); color: var(--text-muted); text-align: right; }
  .paneel-zoek { border: 1px solid var(--border); margin-bottom: 8px; color: var(--text-muted); }
  .paneel-kiezer :deep(select) { font-size: var(--letter-groot); padding: 8px; margin: 4px 0 6px; }
}
.merkbeeld { display: contents; }
</style>
