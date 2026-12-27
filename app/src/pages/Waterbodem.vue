<script setup lang="ts">
// Water & bodem: de KRW-toestand van de waterlichamen en de reeksen voor
// grondwater en bodemdaling.
//
// In het UPLG staat deze opgave qua urgentie naast natuurherstel, en voor een
// gemeente is hij vaak concreter: bodemdaling en waterkwaliteit landen in het
// rioleringsplan en in de eigen begroting, terwijl stikstofdepositie een
// provinciale bevoegdheid is.
import { esc } from '@/lib/leaflet';
import { useProvincieProfiel } from '@/lib/provincie';
import { ref, computed, watch, onBeforeUnmount } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData } from '@/lib/findata';
import { laadStikstof, OntbrekendeData, krwGoedTelling, type WaterbodemData } from '@/lib/stikstof';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import IndicatorReeks from '@/components/IndicatorReeks.vue';
import Begrip from '@/components/Begrip.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
// Het programma van de eigen provincie (lib/provincie.ts), voor de tekst.
const profiel = useProvincieProfiel();
const prog = computed(() => profiel.value?.programma.afk ?? 'het provinciale programma');
const data = ref<WaterbodemData | null>(null);
const heeftSectie = ref(false);
const ontbreekt = ref(false);
const fout = ref('');
const alleenEigen = ref(true);

const heeftReeksen = computed(() =>
  Object.keys(data.value?.metadata?.indicatoren ?? {}).length > 0);

// De KRW-export van het Waterkwaliteitsportaal bevat wél een provincie en een
// beheerder, maar géén gemeenten. Zonder die koppeling kan het filter niet
// werken; stil terugvallen op alles zou een filter tonen dat niets doet.
const geenGemeenten = computed(() =>
  !!data.value && ![...(data.value.waterlichamen ?? []),
                    ...(data.value.grondwaterlichamen ?? [])].some((w) => w.gemeenten?.length));

const waterlichamen = computed(() => {
  const alle = data.value?.waterlichamen ?? [];
  if (!alleenEigen.value || geenGemeenten.value) return alle;
  return alle.filter((w) => w.gemeenten.includes(gemeente.actief));
});

// De KRW kent one-out-all-out: het slechtste kwaliteitselement bepaalt het
// eindoordeel. Kolommen worden daarom uit de data zelf afgeleid en niet
// vastgezet — welke elementen bemonsterd zijn, verschilt per waterlichaam.
//
// Maar niet élk element verdient een kolom. De export van het
// Waterkwaliteitsportaal noemt iedere afzonderlijke stof een
// kwaliteitselement — zink, uranium, trifluraline, en zo nog ruim honderd
// andere. Die allemaal naast elkaar zetten levert een tabel van meer dan
// honderd kolommen op waarin niets meer te lezen valt.
//
// De scheidslijn ligt niet in de naam maar in de schaal: de biologische en
// fysisch-chemische elementen krijgen een oordeel uit de vijfdelige
// ecologische schaal, de normstoffen krijgen "voldoet" of "voldoet niet".
// Alleen de eerste groep bepaalt het eindoordeel, en alleen die groep krijgt
// hier dus een eigen kolom. De stoffen worden samengevat en per waterlichaam
// uitklapbaar getoond — de vraag daar is immers niet "hoe scoort uranium"
// maar "welke stoffen voldoen niet".
const ECO_SCHAAL = ['slecht', 'ontoereikend', 'matig', 'goed', 'zeer goed'];
const inSchaal = (oordeel: string | undefined) =>
  !!oordeel && ECO_SCHAAL.includes(oordeel.toLowerCase());

const verdeeld = computed(() => {
  const schaal = new Map<string, number>();
  const overig = new Map<string, number>();
  for (const w of waterlichamen.value) {
    for (const [element, oordeel] of Object.entries(w.elementen)) {
      const doel = inSchaal(oordeel) ? schaal : overig;
      doel.set(element, (doel.get(element) ?? 0) + 1);
    }
  }
  // Een element dat in één waterlichaam toevallig buiten de schaal valt hoort
  // toch bij de kolommen: de talrijkste plek wint.
  for (const element of schaal.keys()) overig.delete(element);
  return {
    // Meest bemonsterd eerst: de elementen die overal gemeten zijn, zijn de
    // elementen waarop waterlichamen te vergelijken vallen.
    kolommen: [...schaal.entries()].sort((a, b) => b[1] - a[1]).map(([e]) => e),
    stoffen: [...overig.keys()].sort((a, b) => a.localeCompare(b, 'nl')),
  };
});
const elementen = computed(() => verdeeld.value.kolommen);
const stoffen = computed(() => verdeeld.value.stoffen);

// De kaart. Zelfde opzet als op Stikstof & natuur: Leaflet uit vendor/, de
// grijze achtergrondkaart van PDOK, en het vangnet met invalidateSize() voor
// een container die bij het opbouwen nog niet op maat is.
const kaartEl = ref<HTMLElement>();
const geo = ref<GeoJSON.FeatureCollection | null>(null);
const gemarkeerd = ref('');
let kaart: any = null;
// Zie de uitleg bij Stikstof.vue.
let waarnemer: ResizeObserver | null = null;
let hermeetKlok: ReturnType<typeof setTimeout> | undefined;

function ruimKaartOp() {
  clearTimeout(hermeetKlok);
  waarnemer?.disconnect();
  waarnemer = null;
  kaart?.remove();
  kaart = null;
}
let laag: any = null;

// Het eindoordeel als schaal. De tokens staan in base.css en zijn per helft
// getoetst als eenkleurig verloop; hier alleen de koppeling klasse → token.
const KRW_TOKEN: Record<string, string> = {
  slecht: '--krw-slecht', ontoereikend: '--krw-ontoereikend', matig: '--krw-matig',
  goed: '--krw-goed', 'zeer goed': '--krw-zeer-goed',
};
function kleurVan(oordeel: string | undefined): string {
  const token = KRW_TOKEN[(oordeel ?? '').toLowerCase()];
  if (!token) return '#94a3b8';
  return getComputedStyle(document.documentElement).getPropertyValue(token).trim() || '#94a3b8';
}

// Grondwater staat niet op deze kaart: die pakketten beslaan hele regio's en
// zouden alles eronder bedekken. Het blok zelf zegt al dat het om een
// regionaal cijfer gaat.
const kaartlaag = computed(() => {
  if (!geo.value) return null;
  const zichtbaar = new Set(waterlichamen.value.map((w) => w.id));
  return {
    type: 'FeatureCollection',
    features: (geo.value.features ?? []).filter((f: any) =>
      !/grondwater/i.test(f.properties?.laag ?? '') && zichtbaar.has(f.properties?.id)),
  } as GeoJSON.FeatureCollection;
});

const OORDEEL_KLASSE: Record<string, string> = {
  // Goed krijgt geen kleur: grijs is de basis, kleur is voor wat niet op orde
  // is. Groen op elke cel maakte een mozaïek.
  goed: '', 'zeer goed': '', voldoende: '', voldoet: '',
  matig: 'mid', ontoereikend: 'neg', slecht: 'neg', 'voldoet niet': 'neg',
};
const klasseVan = (oordeel: string) => OORDEEL_KLASSE[oordeel?.toLowerCase()] ?? '';

// Per waterlichaam: welke normstoffen hebben welk oordeel. Geen eigen
// rekenregel — de waarden uit de bron worden geteld zoals ze er staan, zodat
// een onbekende term zichtbaar blijft in plaats van stilletjes bij "voldoet"
// te belanden.
function stoffenPer(w: { elementen: Record<string, string> }) {
  const per = new Map<string, string[]>();
  for (const element of stoffen.value) {
    const oordeel = w.elementen[element];
    if (!oordeel) continue;
    const sleutel = oordeel.toLowerCase();
    per.set(sleutel, [...(per.get(sleutel) ?? []), element]);
  }
  // Slechtste bovenaan: 'voldoet niet' is waar de maatregel zit.
  return [...per.entries()]
    .map(([oordeel, lijst]) => ({ oordeel, lijst }))
    .sort((a, b) => (klasseVan(a.oordeel) === 'neg' ? -1 : 0)
      - (klasseVan(b.oordeel) === 'neg' ? -1 : 0) || a.oordeel.localeCompare(b.oordeel, 'nl'));
}

// Uitgeklapte waterlichamen. Een set en geen vlag per rij, zodat de tabel
// zelf een platte lijst blijft.
const open = ref(new Set<string>());
function klap(id: string) {
  const nieuw = new Set(open.value);
  if (!nieuw.delete(id)) nieuw.add(id);
  open.value = nieuw;
}

// Ingeklapte beheerders — ingeklapt en niet uitgeklapt bijgehouden, zodat
// alles standaard open staat en niemand data mist die hij niet zocht. Eigen
// set naast `open`, anders zou het dichtklappen van een groep de uitklap van
// een waterlichaam meenemen.
const dicht = ref(new Set<string>());
function klapGroep(naam: string) {
  const nieuw = new Set(dicht.value);
  if (!nieuw.delete(naam)) nieuw.add(naam);
  dicht.value = nieuw;
}

// Per waterbeheerder, niet per waterschap: één van de drie in Utrecht is de
// provincie, en dat verschil is de rolverdeling zelf. De export bevat geen
// gemeenten, dus dit is ook de enige ordening die de data toestaat — en hij
// sluit aan op hoe het werkt: elke beheerder heeft een eigen
// maatregelenpakket en een eigen bestuur.
function groepeer<T extends { beheerder: string; naam: string }>(rijen: T[]) {
  const per = new Map<string, T[]>();
  for (const w of rijen) per.set(w.beheerder, [...(per.get(w.beheerder) ?? []), w]);
  return [...per.entries()]
    .map(([beheerder, leden]) => ({
      beheerder,
      // Binnen een groep blijft de naamvolgorde staan. Op oordeel sorteren zou
      // het slechtste bovenaan zetten, maar dan is een waterlichaam niet meer
      // terug te vinden — de groepskop geeft het overzicht al.
      leden: [...leden].sort((a, b) => a.naam.localeCompare(b.naam, 'nl')),
    }))
    .sort((a, b) => a.beheerder.localeCompare(b.beheerder, 'nl'));
}

const perBeheerder = computed(() => groepeer(waterlichamen.value));

// De kernzin bovenaan: hoeveel waterlichamen op
// orde zijn. Volgt het filter "Alleen bij ..." net als de tabel.
const goedTelling = computed(() => krwGoedTelling(waterlichamen.value));

// De stand van een beheerder in één regel: hoeveel waterlichamen per
// eindoordeel, van slecht naar goed. Zo is de groepskop te lezen zonder de
// rijen eronder open te klappen.
const VOLGORDE = ['slecht', 'ontoereikend', 'matig', 'goed', 'zeer goed'];
function verdeling(leden: Array<{ eindoordeel: string }>) {
  const tel = new Map<string, number>();
  for (const w of leden) {
    const o = (w.eindoordeel || 'onbekend').toLowerCase();
    tel.set(o, (tel.get(o) ?? 0) + 1);
  }
  return [...tel.entries()]
    .map(([oordeel, aantal]) => ({ oordeel, aantal }))
    .sort((a, b) => {
      const i = VOLGORDE.indexOf(a.oordeel), j = VOLGORDE.indexOf(b.oordeel);
      return (i < 0 ? 99 : i) - (j < 0 ? 99 : j);
    });
}

// Grondwater is een eigen spoor met een eigen beoordeling; zie de toelichting
// bij dat blok. Bewust NIET gegroepeerd op waterbeheerder: een
// grondwaterlichaam loopt over provinciegrenzen heen, en de export noemt de
// trekkende beheerder. In een download voor Utrecht staan daardoor
// Flevoland, Noord-Brabant en Noord-Holland als beheerder — drie kopjes over
// regio's waar de lezer niets mee te maken heeft. De provincie waarvoor is
// opgehaald staat in de kop; de beheerder blijft als kolom staan, want dat is
// wél waar je moet zijn met een vraag.
const grondwater = computed(() => {
  const alle = data.value?.grondwaterlichamen ?? [];
  const zichtbaar = (!alleenEigen.value || geenGemeenten.value)
    ? alle : alle.filter((w) => w.gemeenten.includes(gemeente.actief));
  return [...zichtbaar].sort((a, b) => a.naam.localeCompare(b.naam, 'nl'));
});

// Onder welke provincie(s) dít stel grondwaterlichamen ligt. Elk lichaam
// noemt de provincies waar het onder doorloopt; wat ze gemeen hebben is de
// provincie waarvoor je de export hebt opgehaald. Die doorsnede is dus
// zelfafleidend — en valt hij leeg uit, dan noemt de kop ze allemaal in
// plaats van er stilzwijgend één te kiezen.
const grondwaterprovincie = computed(() => {
  const lijsten = grondwater.value.map((w) => w.provincies ?? []).filter((l) => l.length);
  if (!lijsten.length) return '';
  const gedeeld = lijsten.reduce((a, b) => a.filter((p) => b.includes(p)));
  return (gedeeld.length ? gedeeld : [...new Set(lijsten.flat())]).join(', ');
});

// Stoffen per grondwaterlichaam, net als de normstoffen bij het
// oppervlaktewater: een telling per oordeel in plaats van een kolom per stof.
// De echte export heeft er honderden, en die naast elkaar zetten levert weer
// de tabel op waarin niets te lezen valt.
function gwStoffen(w: { elementen: Record<string, string> }) {
  const per = new Map<string, string[]>();
  for (const [element, oordeel] of Object.entries(w.elementen)) {
    const sleutel = (oordeel || '').toLowerCase();
    if (!sleutel) continue;
    per.set(sleutel, [...(per.get(sleutel) ?? []), element]);
  }
  return [...per.entries()]
    .map(([oordeel, lijst]) => ({ oordeel, lijst }))
    .sort((a, b) => (klasseVan(a.oordeel) === 'neg' ? -1 : 0)
      - (klasseVan(b.oordeel) === 'neg' ? -1 : 0) || a.oordeel.localeCompare(b.oordeel, 'nl'));
}

// Groeperen heeft alleen zin bij meer dan één groep. Bij grondwater is de
// provincie het bevoegd gezag en staat er in de praktijk één beheerder in de
// export; een uitklapbare kop met één ingang eronder is dan een lege huls.
// Dan komt de naam als regel bóven de tabel te staan.
const enigeBeheerder = (groepen: Array<{ beheerder: string }>) =>
  groepen.length === 1 ? groepen[0].beheerder : null;

// De twee exports zijn niet per se van hetzelfde moment: het portaal
// rapporteerde grondwater over 2023 en oppervlaktewater over 2025. Twee
// peiljaren in één tabel is geen fout, maar wel iets om te weten voordat
// iemand ze naast elkaar legt.
const jaren = (rijen: Array<{ peiljaar: number }>) =>
  [...new Set(rijen.map((w) => w.peiljaar))].sort((a, b) => a - b);
const peiljaarverschil = computed(() => {
  const ow = jaren(data.value?.waterlichamen ?? []);
  const gw = jaren(data.value?.grondwaterlichamen ?? []);
  if (!ow.length || !gw.length) return null;
  if (ow.join() === gw.join()) return null;
  return { ow: ow.join(', '), gw: gw.join(', ') };
});

async function laadLeaflet(): Promise<any> {
  const w = window as any;
  if (w.L) return w.L;
  if (!document.querySelector('link[href*="leaflet.css"]')) {
    const css = document.createElement('link');
    css.rel = 'stylesheet'; css.href = '/vendor/leaflet/leaflet.css';
    document.head.appendChild(css);
  }
  await new Promise<void>((klaar, faal) => {
    const script = document.createElement('script');
    script.src = '/vendor/leaflet/leaflet.js';
    script.onload = () => klaar();
    script.onerror = () => faal(new Error('Leaflet niet gevonden'));
    document.head.appendChild(script);
  });
  return w.L;
}

function tekenKaart() {
  const L = (window as any).L;
  if (!kaart || !L || !kaartlaag.value) return;
  if (laag) laag.remove();
  const per = new Map((data.value?.waterlichamen ?? []).map((w) => [w.id, w]));
  laag = L.geoJSON(kaartlaag.value, {
    style: (f: any) => {
      const w = per.get(f.properties?.id);
      const kleur = kleurVan(w?.eindoordeel);
      // Een vlak krijgt een vulling, een watergang een dikte: dezelfde
      // stijlfunctie bedient beide, want de export levert lijnen én vlakken.
      const lijn = /line/i.test(f.geometry?.type ?? '');
      return { color: kleur, weight: lijn ? 3 : 1, opacity: 1, fillColor: kleur, fillOpacity: 0.55 };
    },
    onEachFeature: (f: any, l: any) => {
      const w = per.get(f.properties?.id);
      l.bindTooltip(w
        ? `${esc(w.naam)} — ${esc(w.eindoordeel)}<br><span class="dun">${esc(w.beheerder)}</span>`
        : esc(f.properties?.naam ?? 'Onbekend waterlichaam'));
      // Klikken markeert de rij en klapt zo nodig de groep open, anders wijst
      // de kaart naar iets wat je in de tabel niet kunt vinden.
      if (w) l.on('click', () => {
        gemarkeerd.value = w.id;
        const zonder = new Set(dicht.value); zonder.delete(w.beheerder); dicht.value = zonder;
        document.getElementById(`wl-${w.id}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' });
      });
    },
  }).addTo(kaart);
  if (laag.getBounds().isValid()) kaart.fitBounds(laag.getBounds(), { padding: [12, 12] });
}

async function startKaart() {
  if (kaart || !kaartEl.value || !kaartlaag.value?.features.length) return;
  const L = await laadLeaflet();
  kaart = L.map(kaartEl.value, { scrollWheelZoom: false });
  L.tileLayer('https://service.pdok.nl/brt/achtergrondkaart/wmts/v2_0/grijs/EPSG:3857/{z}/{x}/{y}.png', {
    attribution: 'Kaart: PDOK · KRW-toestand: Waterkwaliteitsportaal', maxZoom: 18,
  }).addTo(kaart);
  tekenKaart();
  hermeetKlok = setTimeout(() => {
    if (!kaart) return;
    kaart.invalidateSize();
    if (laag?.getBounds().isValid()) kaart.fitBounds(laag.getBounds(), { padding: [12, 12] });
  }, 400);
  waarnemer = new ResizeObserver(() => kaart?.invalidateSize());
  waarnemer.observe(kaartEl.value);
}

async function laad() {
  try {
    const m = gemeente.landelijk ? null : await laadFinData(gemeente.actief).then((d) => d.manifest).catch(() => null);
    heeftSectie.value = gemeente.landelijk || !!m?.capabilities.includes('landelijk_gebied');
    if (!heeftSectie.value) return;
    data.value = await laadStikstof<WaterbodemData>('waterbodem.json');
    // De kaartlaag is optioneel, net als op Stikstof: zonder het geojson
    // blijven de tabellen staan en ontbreekt alleen de kaart.
    geo.value = await laadStikstof<GeoJSON.FeatureCollection>('waterlichamen.geojson')
      .catch(() => null);
    requestAnimationFrame(() => startKaart());
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
}
laad();

watch(alleenEigen, () => requestAnimationFrame(tekenKaart));
onBeforeUnmount(ruimKaartOp);
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Water &amp; bodem — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      KRW-toestand van de waterlichamen, grondwater en bodemdaling
    </p>

    <PaginaUitleg>
      <template v-if="profiel">Water en bodem zijn in het <Begrip :sleutel="profiel.programma.begrip">{{ prog }}</Begrip>
      sturend: ze bepalen mede wat waar nog kan.</template> De <Begrip sleutel="krw">Kaderrichtlijn Water</Begrip> vraagt een goede toestand in 2027
      en is een <strong>eigen juridisch spoor</strong> naast de natuurdoelen — met een eigen deadline
      en eigen consequenties. Let bij de tabel op het <strong>one-out-all-out-principe</strong>: één
      onvoldoende kwaliteitselement maakt het hele waterlichaam onvoldoende. Een waterlichaam dat op
      vier van de vijf elementen goed scoort, is daarmee niet "bijna goed" maar gewoon niet op orde.
      <Begrip sleutel="veenweide">Bodemdaling</Begrip> ten slotte is voor veel gemeenten in het veenweidegebied
      financieel directer voelbaar dan stikstof: de kosten van wegen, riolering en funderingen landen
      in de gemeentelijke begroting.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <Terugval v-else-if="!heeftSectie" soort="ontbreekt">
      Landelijk gebied staat voor {{ gemeente.huidige?.naam ?? 'deze gemeente' }} nog niet aan: de gegevens voor deze gemeente
      zijn er nog niet.
    </Terugval>

    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      De KRW-gegevens zijn er nog niet. Het Waterkwaliteitsportaal biedt ze alleen als download aan.
    </Terugval>

    <template v-else-if="data">
      <p v-if="goedTelling.totaal" class="kernzin">
        <strong>{{ goedTelling.goed }} van de {{ goedTelling.totaal }} waterlichamen</strong>
        {{ alleenEigen && !geenGemeenten ? `bij ${gemeente.huidige?.naam ?? 'de gemeente'}` : 'in de export' }}
        {{ goedTelling.goed === 1 ? 'heeft' : 'hebben' }} een goede toestand; de Kaderrichtlijn Water
        vraagt dat in 2027 voor allemaal.
      </p>
      <p v-else-if="alleenEigen" class="kernzin">
        {{ gemeente.huidige?.naam }} raakt geen oppervlaktewater dat onder de Kaderrichtlijn Water valt.
        Zet het vinkje uit om de waterlichamen in de rest van de provincie te zien.
      </p>
      <!-- KRW-oordelen zijn toestanden, geen reeksen; grondwater en
           bodemdaling zijn dat wel. Het grafiekblok verschijnt dus pas als er
           werkelijk reeksen zijn, in plaats van een lege kiezer te tonen. -->
      <IndicatorReeks v-if="heeftReeksen" :data="data" :hoofdgebied="gemeente.actief" />

      <div v-if="kaartlaag?.features.length" class="card blok">
        <div class="blok-kop">
          <h3>Waterlichamen op de kaart
            <span class="eenheid">kleur = eindoordeel &middot; klik voor de rij in de tabel</span></h3>
          <div class="legenda">
            <span v-for="k in ['slecht', 'ontoereikend', 'matig', 'goed']" :key="k">
              <i :style="{ background: `var(--krw-${k.replace(' ', '-')})` }"></i>{{ k }}
            </span>
          </div>
        </div>
        <div ref="kaartEl" class="kaart"></div>
        <p class="noot">
          Alleen oppervlaktewater. Grondwaterlichamen beslaan hele regio's en zouden alles eronder
          bedekken; die staan in het blok onderaan.
        </p>
      </div>

      <div v-if="data.waterlichamen?.length" class="card blok">
        <div class="blok-kop">
          <h3>KRW-toestand per waterlichaam
            <span class="eenheid">het slechtste element bepaalt het eindoordeel</span></h3>
          <label class="vink" :class="{ uit: geenGemeenten }">
            <input v-model="alleenEigen" type="checkbox" :disabled="geenGemeenten">
            Alleen bij {{ gemeente.huidige?.naam }}
          </label>
        </div>
        <p v-if="!geenGemeenten" class="noot">
          <strong>De koppeling met gemeenten is afgeleid, niet gegeven.</strong> De export van het
          Waterkwaliteitsportaal noemt geen gemeenten; die zijn hier bepaald door de geometrie van
          elk waterlichaam te snijden met de gemeentegrenzen van PDOK. Dat is exact voor de vlakken
          en lijnen zoals ze in het bestand staan, maar dat bestand is zelf een vereenvoudiging &mdash;
          een watergang die {{ gemeente.huidige?.naam }} over enkele meters schampt kan er net binnen
          of buiten vallen. Gebruik het filter om te navigeren, niet als juridische afbakening.
        </p>
        <p v-if="geenGemeenten" class="noot">
          De KRW-export noemt per waterlichaam wel een beheerder en een provincie, maar geen
          gemeenten — filteren op {{ gemeente.huidige?.naam }} kan daarom niet. Hieronder staan alle
          waterlichamen uit de export, <strong>geordend per waterbeheerder</strong>: dat is de
          indeling die de data wél toestaat, en hij sluit aan op hoe het werkt, want elke beheerder
          heeft een eigen maatregelenpakket en een eigen bestuur.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col" class="vast">Waterlichaam</th>
                <th scope="col" class="oordeel">Eindoordeel</th>
                <th v-for="e in elementen" :key="e" scope="col">{{ e }}</th>
                <th v-if="stoffen.length" scope="col">Normstoffen</th>
                <th scope="col">Peiljaar</th>
              </tr>
            </thead>
            <tbody v-for="groep in perBeheerder" :key="groep.beheerder">
              <tr v-if="!enigeBeheerder(perBeheerder)" class="beheerder">
                <th scope="colgroup" class="vast" :colspan="elementen.length + (stoffen.length ? 4 : 3)">
                  <button class="klapper" type="button" :aria-expanded="!dicht.has(groep.beheerder)"
                          @click="klapGroep(groep.beheerder)">
                    <span class="pijl" :class="{ uit: !dicht.has(groep.beheerder) }">›</span>
                    {{ groep.beheerder }}
                    <span class="telling">{{ groep.leden.length }}
                      {{ groep.leden.length === 1 ? 'waterlichaam' : 'waterlichamen' }}</span>
                    <span v-for="v in verdeling(groep.leden)" :key="v.oordeel"
                          class="chip" :class="klasseVan(v.oordeel)">{{ v.aantal }}&times; {{ v.oordeel }}</span>
                  </button>
                </th>
              </tr>
              <template v-for="w in (dicht.has(groep.beheerder) && !enigeBeheerder(perBeheerder)
                                     ? [] : groep.leden)" :key="w.id">
                <tr :id="`wl-${w.id}`" :class="{ gemarkeerd: gemarkeerd === w.id }">
                  <th scope="row" class="vast">
                    <button v-if="stoffen.length" class="klapper" type="button"
                            :aria-expanded="open.has(w.id)" @click="klap(w.id)">
                      <span class="pijl" :class="{ uit: open.has(w.id) }">›</span>{{ w.naam }}
                    </button>
                    <span v-else>{{ w.naam }}</span>
                  </th>
                  <td class="oordeel" :class="klasseVan(w.eindoordeel)">
                    <strong>{{ w.eindoordeel }}</strong>
                  </td>
                  <td v-for="e in elementen" :key="e" :class="klasseVan(w.elementen[e])">
                    {{ w.elementen[e] ?? '–' }}
                  </td>
                  <td v-if="stoffen.length" class="stoffen">
                    <span v-for="g in stoffenPer(w)" :key="g.oordeel" :class="klasseVan(g.oordeel)">
                      {{ g.lijst.length }}&times; {{ g.oordeel }}
                    </span>
                    <span v-if="!stoffenPer(w).length" class="dun">–</span>
                  </td>
                  <td class="dun">{{ w.peiljaar }}</td>
                </tr>
                <tr v-if="open.has(w.id)" class="detail">
                  <td :colspan="elementen.length + 4">
                    <div v-for="g in stoffenPer(w)" :key="g.oordeel" class="groep">
                      <span class="etiket" :class="klasseVan(g.oordeel)">{{ g.oordeel }}</span>
                      <span class="lijst">{{ g.lijst.join(', ') }}</span>
                    </div>
                    <p v-if="!stoffenPer(w).length" class="dun">
                      Voor dit waterlichaam staan er geen normstoffen in de export.
                    </p>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
        <p v-if="stoffen.length" class="noot">
          De export noemt elke afzonderlijke stof een kwaliteitselement — {{ stoffen.length }} stuks
          hier. Die krijgen geen eigen kolom: ze worden beoordeeld op een norm ("voldoet" of "voldoet
          niet") en niet op de vijfdelige ecologische schaal, en tellen daarom ook niet mee in het
          eindoordeel hierboven. Klap een waterlichaam uit om te zien wélke stoffen niet voldoen.
        </p>
        <Toelichting kop="Waarom is 'bijna goed' hier geen categorie?">
          <p>
            De Kaderrichtlijn Water beoordeelt volgens <strong>one-out-all-out</strong>: het slechtst
            scorende kwaliteitselement bepaalt het eindoordeel van het hele waterlichaam. Vier keer
            goed en één keer ontoereikend levert dus "ontoereikend" op, niet een gemiddelde.
          </p>
          <p>
            Dat lijkt streng, maar het is de bedoeling: een watersysteem waarin één schakel ontbreekt,
            functioneert ecologisch niet. Voor de bestuurlijke praktijk betekent het dat je moet weten
            wélk element het oordeel veroorzaakt — daar zit de maatregel, en vaak ook de discussie over
            haalbaarheid en kosten.
          </p>
        </Toelichting>
      </div>

      <div v-if="data.grondwaterlichamen?.length" class="card blok">
        <div class="blok-kop">
          <h3>Grondwater
            <span class="eenheid">chemische en kwantitatieve toestand<template
              v-if="grondwaterprovincie"> &middot; onder {{ grondwaterprovincie }}</template></span></h3>
        </div>
        <p class="noot">
          <strong>Dit is een regionaal cijfer, geen cijfer over {{ gemeente.huidige?.naam }}.</strong>
          Een grondwaterlichaam is een groot watervoerend pakket &mdash; Nederland heeft er 23 voor
          het hele land &mdash; en de <strong>provincie</strong> is er het bevoegd gezag voor, niet
          het waterschap en niet de gemeente. Ze lopen bovendien over provinciegrenzen heen: de
          kolom Beheerder noemt de tr&eacute;kkende provincie, en dat is niet altijd degene onder
          wiens grondgebied het pakket hier ligt. Dat maakt de toestand niet minder relevant &mdash;
          het is de schaal waarop over nitraat en over onttrekkingen wordt besloten.
        </p>
        <p v-if="peiljaarverschil" class="noot">
          <strong>Ander peiljaar dan het oppervlaktewater.</strong> Grondwater is hier gerapporteerd
          over {{ peiljaarverschil.gw }}, het oppervlaktewater over {{ peiljaarverschil.ow }}. Dat is
          geen fout in de data &mdash; het portaal rapporteert de twee sporen op hun eigen ritme
          &mdash; maar leg de twee tabellen niet naast elkaar alsof ze hetzelfde moment beschrijven.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col" class="vast">Grondwaterlichaam</th>
                <th scope="col" class="oordeel">Chemisch</th>
                <th scope="col" class="oordeel">Kwantitatief</th>
                <th scope="col">Stoffen</th>
                <th scope="col">Beheerder</th>
                <th scope="col">Peiljaar</th>
              </tr>
            </thead>
            <tbody>
              <template v-for="w in grondwater" :key="w.id">
                <tr>
                  <th scope="row" class="vast">
                    <button v-if="Object.keys(w.elementen).length" class="klapper" type="button"
                            :aria-expanded="open.has(w.id)" @click="klap(w.id)">
                      <span class="pijl" :class="{ uit: open.has(w.id) }">&rsaquo;</span>{{ w.naam }}
                    </button>
                    <span v-else>{{ w.naam }}</span>
                  </th>
                  <td class="oordeel" :class="klasseVan(w.chemisch ?? '')">
                    {{ w.chemisch ?? '&ndash;' }}
                    <span v-if="w.chemisch_afgeleid" class="afgeleid"
                          title="Afgeleid uit de stoffen, niet als toestand gerapporteerd">afgeleid</span>
                  </td>
                  <td class="oordeel" :class="klasseVan(w.kwantitatief ?? '')">
                    <template v-if="w.kwantitatief">{{ w.kwantitatief }}</template>
                    <span v-else class="dun">niet in deze export</span>
                  </td>
                  <td class="stoffen">
                    <span v-for="g in gwStoffen(w)" :key="g.oordeel" :class="klasseVan(g.oordeel)">
                      {{ g.lijst.length }}&times; {{ g.oordeel }}
                    </span>
                    <span v-if="!gwStoffen(w).length" class="dun">&ndash;</span>
                  </td>
                  <td class="dun">{{ w.beheerder }}</td>
                  <td class="dun">{{ w.peiljaar }}</td>
                </tr>
                <tr v-if="open.has(w.id)" class="detail">
                  <td colspan="6">
                    <div v-for="g in gwStoffen(w)" :key="g.oordeel" class="groep">
                      <span class="etiket" :class="klasseVan(g.oordeel)">{{ g.oordeel }}</span>
                      <span class="lijst">{{ g.lijst.join(', ') }}</span>
                    </div>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
        <Toelichting kop="Waarom staat hier geen eindoordeel, en wat betekent 'afgeleid'?">
          <p>
            Grondwater is onder de Kaderrichtlijn een <strong>eigen spoor</strong>. Het wordt niet op
            de vijfdelige ecologische schaal beoordeeld maar op <strong>twee toestanden</strong> die
            elk maar twee uitkomsten kennen: goed of ontoereikend. Chemisch gaat over wat erin zit,
            kwantitatief over de balans tussen wat eruit wordt onttrokken en wat er aangevuld wordt.
            Die twee worden apart gerapporteerd, dus er staat bewust geen eindoordeel: het
            one-out-all-out-principe van het oppervlaktewater geldt niet over deze twee heen en zou
            een getal opleveren dat in de richtlijn niet bestaat.
          </p>
          <p>
            De beknopte export noemt de chemische toestand niet met zoveel woorden &mdash; er staat
            &eacute;&eacute;n regel per stof. De toestand is daaruit w&eacute;l af te leiden, want de
            richtlijn definieert hem precies zo: <strong>goed als geen enkele norm wordt
            overschreden</strong>. Waar dat is gebeurd staat "afgeleid" bij het oordeel, want
            afgeleid is iets anders dan gerapporteerd. Stoffen die niet toetsbaar of niet van
            toepassing zijn tellen niet mee; klap een grondwaterlichaam uit om te zien welke stof
            welk oordeel kreeg.
          </p>
          <p>
            De <strong>kwantitatieve toestand</strong> gaat over de waterbalans en staat niet in deze
            export. Daar valt niets uit af te leiden, dus daar staat "niet in deze export" in plaats
            van een getal &mdash; die staat in de uitgebreide variant op het Waterkwaliteitsportaal.
          </p>
          <p>
            Voor de gemeentelijke praktijk is vooral de chemische toestand herkenbaar: die hangt
            samen met bemesting<template v-if="profiel"> en met de opgave van het
            <Begrip :sleutel="profiel.programma.begrip">{{ prog }}</Begrip> in het landelijk gebied</template>. De kwantitatieve toestand raakt eerder aan onttrekkingen en aan
            verdroging van natuur.
          </p>
        </Toelichting>
      </div>


      <p class="bron">
        {{ data.metadata.bron }} · bijgewerkt
        {{ new Date(data.metadata.gegenereerd_op).toLocaleDateString('nl-NL') }} ·
        {{ data.metadata.toelichting }}
      </p>
    </template>

    <p v-else-if="heeftSectie && !ontbreekt" class="leeg">Laden…</p>
    <!-- De bronnen van deze pagina met link, altijd zichtbaar: wie de pagina
         doorstuurt of print, ziet zonder klikken waar de cijfers vandaan komen. -->
    <BronVermelding :sleutels="['wkp_krw', 'pdok_n2000']" />
  </div>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px;
  flex-wrap: wrap; margin-bottom: 14px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.vink { font-size: var(--letter-klein); color: var(--text-muted); display: flex; gap: 6px; align-items: center; }
.vink.uit { font-style: italic; }
.noot { font-size: var(--letter-klein); color: var(--text-muted); margin-bottom: 12px; max-width: var(--maat); }
.tabel { width: 100%; border-collapse: separate; border-spacing: 0; font-size: var(--letter-gewoon); }
/* Kapitalen en kleur komen uit de bodem; hier alleen wat deze tabel extra
   nodig heeft. De koprij blijft staan bij verticaal schuiven en de kolomnamen
   uit het Waterkwaliteitsportaal ("Algemeen fysisch-chemische parameters")
   mogen niet afbreken. De eigen achtergrond is geen opmaak maar een
   voorwaarde: zonder schuift de inhoud eronderdoor. */
.tabel thead th { white-space: nowrap; position: sticky; top: 0;
  background: var(--surface); z-index: 2; }
/* De naamkolom blijft staan bij horizontaal schuiven: met tientallen kolommen
   ben je anders kwijt naar welk waterlichaam je kijkt. Een eigen achtergrond
   is daarbij geen opmaak maar een voorwaarde — zonder schuift de tekst
   eronderdoor. */
.tabel .vast { position: sticky; left: 0; background: var(--surface); z-index: 1;
  font-weight: 600; text-align: left; white-space: nowrap;
  border-right: 1px solid color-mix(in srgb, var(--border) 60%, transparent); }
.tabel thead .vast { z-index: 3; }
.tabel tbody tr:hover .vast { background: var(--surface2); }
.tabel tbody tr:hover td { background: color-mix(in srgb, var(--surface2) 60%, transparent); }
.tabel .oordeel { white-space: nowrap; }
.tabel .stoffen span { white-space: nowrap; margin-right: 8px; }
.dun { color: var(--text-muted); }
/* "afgeleid" hoort bij het oordeel te staan en niet in een voetnoot: wie het
   cijfer overneemt moet meteen zien dat het een gevolgtrekking is. */
.afgeleid { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .3px;
  color: var(--text-muted); border: 1px solid var(--border); border-radius: var(--hoek-sm);
  padding: 0 4px; margin-left: 5px; vertical-align: 1px; }
.klapper { background: none; border: 0; padding: 0; font: inherit; color: inherit;
  cursor: pointer; display: flex; align-items: center; gap: 6px; }
.pijl { display: inline-block; transition: transform .12s; color: var(--text-muted); }
.pijl.uit { transform: rotate(90deg); }
.detail td { background: color-mix(in srgb, var(--surface2) 50%, transparent);
  font-size: var(--letter-klein); line-height: var(--regel-ruim); }
/* Ook de uitklap schuift niet mee weg: bij tientallen kolommen zou de lijst
   met stoffen anders buiten beeld staan zodra je naar rechts scrolt. */
/* De rij die een waterbeheerder aankondigt. Blijft net als de naamkolom
   staan bij horizontaal schuiven: bij tientallen kolommen wil je niet kwijt
   zijn onder wie de rijen hangen. */
.beheerder th { background: var(--surface2); padding: 6px 10px; text-transform: none;
  letter-spacing: 0; font-size: var(--letter-klein); color: var(--text); position: sticky; left: 0; }
.beheerder .klapper { gap: 10px; flex-wrap: wrap; }
.telling { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.chip { font-size: var(--letter-klein); font-weight: 500; padding: 1px 7px; border-radius: var(--hoek-sm);
  background: color-mix(in srgb, var(--border) 45%, transparent); }
.detail .groep, .detail p { position: sticky; left: 10px; width: fit-content; }
.groep { display: flex; gap: 10px; align-items: baseline; max-width: 120ch; }
.etiket { min-width: 9ch; font-weight: 600; }
.lijst { color: var(--text-muted); }
.pos { color: var(--green); }
.mid { color: var(--orange); }
.neg { color: var(--red); }
.kaart { height: 420px; border-radius: var(--hoek-lg); }
.legenda { display: flex; gap: 12px; flex-wrap: wrap; font-size: var(--letter-klein); color: var(--text-muted); }
.legenda span { display: flex; align-items: center; gap: 5px; }
.legenda i { width: 11px; height: 11px; border-radius: var(--hoek-xs); display: inline-block; }
/* De rij waar je vanaf de kaart naartoe springt: zonder markering weet je na
   het scrollen niet meer welke rij het antwoord was. */
.tabel tr.gemarkeerd th, .tabel tr.gemarkeerd td {
  background: color-mix(in srgb, var(--accent) 16%, transparent); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
