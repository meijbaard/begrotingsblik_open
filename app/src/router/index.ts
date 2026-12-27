import { createRouter, createWebHistory } from 'vue-router';
import Start from '@/pages/Start.vue';
import { useGemeente, zetInAdres } from '@/stores/gemeente';
import { useVergelijk } from '@/stores/vergelijk';
import { zetTitel } from '@/lib/titel';
import { laadfout, GEDULD_MS } from '@/lib/laadfout';

// Een domeinpagina met delen (lib/deel.ts, pages/DomeinDelen.vue). Een pagina die
// erin opging houdt haar adres, als doorverwijzing naar ?deel=<id>.
const DomeinDelen = () => import('@/pages/DomeinDelen.vue');
const DomeinKosten = () => import('@/pages/DomeinKosten.vue');

// Elke route is een pagina uit lib/paginas.ts; scripts/openbaar.test.mjs toetst
// dat. De webserver geeft voor onbekende paden index.html terug.
export const router = createRouter({
  history: createWebHistory('/'),
  routes: [
    { path: '/', name: 'start', component: Start },
    { path: '/dashboard', name: 'dashboard', redirect: { name: 'start' } },
    { path: '/financien', name: 'financien', component: () => import('@/pages/Financien.vue') },
    { path: '/benchmark', name: 'benchmark', component: () => import('@/pages/Benchmark.vue') },
    { path: '/verbonden', name: 'verbonden', component: () => import('@/pages/GrFinancien.vue') },
    { path: '/meerjaren', name: 'meerjaren', component: () => import('@/pages/Meerjaren.vue') },
    { path: '/structureel', name: 'structureel', component: () => import('@/pages/Structureel.vue') },
    { path: '/personeel', name: 'personeel', component: () => import('@/pages/Personeel.vue') },
    { path: '/reserves', name: 'reserves', component: () => import('@/pages/Reserves.vue') },
    { path: '/spuks', name: 'spuks', component: () => import('@/pages/Spuks.vue') },
    { path: '/arbeidsmarkt', name: 'arbeidsmarkt', component: () => import('@/pages/Arbeidsmarkt.vue') },
    { path: '/gemeentefonds', name: 'gemeentefonds', component: () => import('@/pages/Gemeentefonds.vue') },
    { path: '/grip', name: 'grip', component: () => import('@/pages/Grip.vue') },
    { path: '/participatie', name: 'participatie', component: () => import('@/pages/Participatie.vue') },
    { path: '/analyse', name: 'analyse', component: () => import('@/pages/Analyse.vue') },
    { path: '/jeugdzorg', name: 'jeugdzorg', component: () => import('@/pages/Jeugdzorg.vue') },
    { path: '/jeugdtrajecten', name: 'jeugdtrajecten', redirect: { name: 'jeugdlokaal', query: { deel: 'jeugdtrajecten' } } },
    { path: '/jeugdkosten', name: 'jeugdkosten', component: () => import('@/pages/Jeugdkosten.vue') },
    { path: '/jeugdlokaal', name: 'jeugdlokaal', component: DomeinDelen },
    { path: '/jeugdzwaar', name: 'jeugdzwaar', component: () => import('@/pages/Jeugdzwaar.vue') },
    { path: '/jeugdsignalen', name: 'jeugdsignalen', component: () => import('@/pages/Jeugdsignalen.vue') },
    { path: '/huisvesting', name: 'huisvesting', component: () => import('@/pages/Huisvesting.vue') },
    { path: '/asielopvang', name: 'asielopvang', component: () => import('@/pages/Asielopvang.vue') },
    { path: '/oekraine', name: 'oekraine', component: () => import('@/pages/Oekraine.vue') },
    { path: '/opvangregelingen', name: 'opvangregelingen', component: () => import('@/pages/Opvangregelingen.vue') },
    { path: '/stikstof', name: 'stikstof', component: DomeinDelen },
    { path: '/waterbodem', name: 'waterbodem', component: () => import('@/pages/Waterbodem.vue') },
    { path: '/landbouw', name: 'landbouw', component: () => import('@/pages/Landbouw.vue') },
    { path: '/landbouwkaart', name: 'landbouwkaart', component: DomeinDelen },
    { path: '/natuurdoelen', name: 'natuurdoelen', redirect: { name: 'landbouwkaart', query: { deel: 'natuurdoelen' } } },
    { path: '/ontwikkelruimte', name: 'ontwikkelruimte', redirect: { name: 'stikstof', query: { deel: 'ontwikkelruimte' } } },
    { path: '/uplg', name: 'uplg', component: () => import('@/pages/Uplg.vue') },
    { path: '/kansgebieden', name: 'kansgebieden', component: () => import('@/pages/Kansgebieden.vue') },
    // De oude naam: wie een bewaarde of gedeelde link opent, komt goed uit.
    { path: '/gebiedsproces', redirect: { name: 'kansgebieden' } },
    { path: '/wmogebruik', name: 'wmogebruik', component: () => import('@/pages/Wmogebruik.vue') },
    { path: '/wmokosten', name: 'wmokosten', component: () => import('@/pages/Wmokosten.vue') },
    { path: '/wmowijk', name: 'wmowijk', redirect: { name: 'gezondheidwijk', query: { deel: 'wmowijk' } } },
    { path: '/onderwijs', name: 'onderwijs', component: DomeinKosten },
    { path: '/vrijetijd', name: 'vrijetijd', component: DomeinKosten },
    { path: '/wonen', name: 'wonen', component: DomeinKosten },
    { path: '/buitenruimte', name: 'buitenruimte', component: DomeinKosten },
    { path: '/afval', name: 'afval', component: () => import('@/pages/Afval.vue') },
    { path: '/afvalkosten', name: 'afvalkosten', component: () => import('@/pages/Afvalkosten.vue') },
    { path: '/inclusie', name: 'inclusie', redirect: { name: 'gezondheid', query: { deel: 'inclusie' } } },
    { path: '/inclusiewijk', name: 'inclusiewijk', redirect: { name: 'gezondheidwijk', query: { deel: 'inclusiewijk' } } },
    { path: '/gezondheid', name: 'gezondheid', component: DomeinDelen },
    { path: '/gezondheidwijk', name: 'gezondheidwijk', component: DomeinDelen },
    { path: '/zorgnabij', name: 'zorgnabij', component: () => import('@/pages/Zorgnabij.vue') },
    { path: '/buurten', name: 'buurten', component: () => import('@/pages/Buurten.vue') },
    // App.vue toont deze pagina, ook als er nog geen gemeente gekozen is.
    { path: '/over', name: 'over', component: () => import('@/pages/Over.vue') },
    { path: '/:rest(.*)', name: 'nietgevonden', component: () => import('@/pages/NietGevonden.vue') },
  ],
  // De inhoud is een eigen scrollgebied (zie App.vue); de router kan dat niet
  // zelf resetten, dus doen we het hier bij elke navigatie.
  //
  // Met een anker (/structureel#per-taakveld, vanaf een tegel op Vandaag) naar
  // dat blok. De pagina laadt haar gegevens pas na de navigatie, dus het blok
  // bestaat nog niet: we kijken een paar seconden lang of het er is. Komt het
  // niet (andere gemeente, geen gegevens), dan blijft de pagina bovenaan staan.
  scrollBehavior(naar) {
    document.querySelector('.inhoud')?.scrollTo({ top: 0 });
    if (naar.hash && /^#[a-z][a-z0-9-]*$/.test(naar.hash)) {
      let pogingen = 0;
      const zoek = () => {
        const doel = document.querySelector(naar.hash);
        if (doel) doel.scrollIntoView({ block: 'start' });
        else if (++pogingen < 30) setTimeout(zoek, 100);
      };
      setTimeout(zoek, 0);
    }
    return { top: 0 };
  },
});

// Titel per pagina én per gemeente, zodat twee tabbladen met twee gemeenten
// uit elkaar te houden zijn. De gemeentestore is hier al beschikbaar: Pinia
// wordt vóór de router geïnstalleerd (zie main.ts). Bij het allereerste
// bezoek is de lijst nog niet geladen; App.vue werkt de titel dan alsnog bij
// zodra de gemeente bekend is.
router.afterEach((naar) => {
  const gemeente = useGemeente();
  zetTitel(naar.name, gemeente.huidige?.naam);
  // De gekozen gemeente blijft in het adres staan, zodat elke pagina te delen is.
  if (gemeente.actief) zetInAdres(gemeente.actief);
  useVergelijk().zetInAdres();
});

// ─── Een nieuwe versie terwijl je tabblad openstaat ──────────────────────────
// Pagina's worden lui geladen, met een hash in de bestandsnaam. Na een nieuwe
// uitgave bestaat de oude naam niet meer en faalt de import. Dan halen we de
// nieuwe bundel op, met het doelpad (niet het huidige). Per pad hooguit één keer:
// de markering in sessionStorage voorkomt een lus als het bestand echt weg is.
const CHUNK_FOUT = /Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module/i;

router.onError((fout, naar) => {
  if (!CHUNK_FOUT.test(String((fout as Error)?.message ?? fout))) return;
  const sleutel = `herlaad:${naar.fullPath}`;
  let alGeprobeerd = false;
  try {
    alGeprobeerd = Boolean(sessionStorage.getItem(sleutel));
    if (!alGeprobeerd) sessionStorage.setItem(sleutel, '1');
  } catch {
    // Een browser die sessionStorage weigert (privémodus, strenge instelling)
    // krijgt geen lusbescherming. Eén herlaad is dan nog steeds beter dan een
    // pagina die niet komt; twee keer achter elkaar dezelfde fout is zeldzaam
    // genoeg om dat risico te nemen.
  }
  // Al een keer herladen: het bestand is echt weg. Zeg het, in plaats van een
  // leeg scherm te laten staan.
  if (alGeprobeerd) {
    laadfout.value = { soort: 'weg', pad: naar.fullPath };
    return;
  }
  window.location.assign(naar.fullPath);
});

// ─── De wachthond ────────────────────────────────────────────────────────────
//
// Een import die blijft hangen geeft geen fout. Daarom een klok per navigatie:
// komt de pagina niet binnen de geduldsgrens, dan zegt App.vue dat.
let wachthond: ReturnType<typeof setTimeout> | undefined;

router.beforeEach((naar) => {
  laadfout.value = null;
  clearTimeout(wachthond);
  wachthond = setTimeout(() => {
    laadfout.value = { soort: 'traag', pad: naar.fullPath };
  }, GEDULD_MS);
});

router.afterEach((naar) => {
  clearTimeout(wachthond);
  // De pagina is geladen, dus de markering mag weg. Anders slaat het herstel bij
  // de volgende uitgave de herlaad over en blijft het scherm leeg.
  try { sessionStorage.removeItem(`herlaad:${naar.fullPath}`); } catch { /* zie boven */ }
});
