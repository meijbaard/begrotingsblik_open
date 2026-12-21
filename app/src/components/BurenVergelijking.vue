<script setup lang="ts">
// "Naast vergelijkbare gemeenten": welke verschillen met de buren zijn echt?
// Netto per inwoner, gemiddeld over de laatste vier jaarrekeningen, tegen de
// mediaan van gemeenten van vergelijkbare omvang. Per groep een signaal; een
// klik toont de taakvelden en daarna de kostensoorten erachter. De rekenregels
// en hun waarom staan in lib/buren.ts.
//
// Alles komt uit data/iv3/: openbare CBS-leveringen over alle gemeenten, dus
// niets hiervan is gemeente-eigen. De vaste lijst buren per gemeente staat in
// data/iv3/vergelijking.json (met de hand); ontbreekt die, dan op omvang.
// Daarnaast de regio's uit datzelfde bestand: een gemeente die in een regio
// staat, kan zich ook met de andere leden vergelijken.
import { ref, computed, watch } from 'vue';
import Terugval from '@/components/Terugval.vue';
import { laadIv3Gemeente, sorteerCodes, OntbrekendeData,
  type Iv3Index, type Iv3Taakvelden, type Iv3GemeenteInfo, type Iv3Gemeente } from '@/lib/iv3';
import { laadOpenData } from '@/lib/opendata';
import {
  groepen as alleGroepen, DEKKING, groepVan, klassiekVan, kiesBuren, OMVANG, vergelijkingsjaren, heeftJaren, type Groepering,
  reeksen, vergelijk, perCategorie, perSoort, soortRijen, soortVan, SOORTEN, laadIv3Categorie, signaalLabel, verspreid,
  DREMPEL_EURO, DREMPEL_DEEL, type Rij, type Reeks, type Iv3Categorie, type SoortRij,
} from '@/lib/buren';

const props = defineProps<{
  index: Iv3Index;
  tv: Iv3Taakvelden;
  eigen: Iv3GemeenteInfo;
  slug: string;
}>();

interface Regio { naam: string; gemeenten: string[] }
interface Vergelijking { buren?: Record<string, string[]>; regios?: Record<string, Regio> }

const status = ref<'laden' | 'klaar' | 'fout'>('laden');
const fout = ref('');
const eigenData = ref<Iv3Gemeente | null>(null);
const burenData = ref<{ info: Iv3GemeenteInfo; data: Iv3Gemeente }[]>([]);
const uitgesloten = ref<string[]>([]);
const vast = ref<string[] | null>(null);
const regios = ref<{ id: string; naam: string; gemeenten: string[] }[]>([]);
/** 'omvang', 'stedelijk', 'omvang-stedelijk' of de id van een regio. */
const modus = ref('omvang');
const regio = computed(() => regios.value.find((r) => r.id === modus.value) ?? null);
// Op stedelijkheid: dezelfde CBS-klasse, met of zonder de
// omvangsgrens. Alleen te kiezen als de eigen gemeente een klasse heeft.
const KLASSE_MODI: Groepering[] = ['stedelijk', 'omvang-stedelijk'];
const opKlasse = computed(() => KLASSE_MODI.includes(modus.value as Groepering));
const eigenKlasse = computed(() => props.eigen.stedelijkheid?.klasse ?? null);
// Omvang én stedelijkheid kan leeg uitkomen (Woudenberg: geen matig stedelijke
// gemeente tussen 9.000 en 21.000 inwoners). Dan geen knop die alleen "geen
// gegevens" oplevert.
const heeftOmvangStedelijk = computed(() => eigenKlasse.value != null
  && kiesBuren(props.index, props.eigen, undefined, 'omvang-stedelijk').buren.length > 0);
const klasseLabel = computed(() => (eigenKlasse.value == null ? ''
  : props.index.stedelijkheid_duiding?.labels?.[String(eigenKlasse.value)] ?? `klasse ${eigenKlasse.value}`));
const gekozen = ref<string | null>(null);
const gekozenTaakveld = ref<string | null>(null);
const categorie = ref<Record<string, Iv3Categorie | null>>({});
const categorieStatus = ref<'laden' | 'klaar' | 'ontbreekt'>('laden');

const keuze = computed(() => (regio.value
  ? kiesBuren(props.index, props.eigen, regio.value.gemeenten.filter((n) => n.toLowerCase() !== props.eigen.naam.toLowerCase()))
  : kiesBuren(props.index, props.eigen, vast.value, opKlasse.value ? modus.value as Groepering : 'omvang')));
const jaren = computed(() => (eigenData.value ? vergelijkingsjaren(eigenData.value) : []));
const fmt = (v: number) => (v < 0 ? '−' : '') + '€ ' + Math.abs(v).toLocaleString('nl-NL');
const fmtVerschil = (v: number) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toLocaleString('nl-NL');
const fmtN = (v: number) => v.toLocaleString('nl-NL');

async function laad() {
  status.value = 'laden';
  modus.value = 'omvang';
  try {
    try {
      const v = await laadOpenData<Vergelijking>('iv3', 'vergelijking.json');
      vast.value = v.buren?.[props.slug] ?? null;
      const eigenNaam = props.eigen.naam.toLowerCase();
      regios.value = Object.entries(v.regios ?? {})
        .filter(([, r]) => r.gemeenten.some((n) => n.toLowerCase() === eigenNaam))
        .map(([id, r]) => ({ id, naam: r.naam, gemeenten: r.gemeenten }));
    } catch (e) {
      if (!(e instanceof OntbrekendeData)) throw e;
      vast.value = null;
      regios.value = [];
    }
    eigenData.value = await laadIv3Gemeente(props.eigen.code);
    await laadBuren();
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
    status.value = 'fout';
  }
}

async function laadBuren() {
  gekozen.value = null;
  gekozenTaakveld.value = null;
  categorie.value = {};
  categorieStatus.value = 'laden';
  try {
    const j = vergelijkingsjaren(eigenData.value!);
    const geladen = await Promise.all(keuze.value.buren.map(async (info) => ({ info, data: await laadIv3Gemeente(info.code) })));
    // Alleen buren met dezelfde jaren: anders vergelijk je een gemiddelde over
    // vier jaar met een gemiddelde over drie.
    burenData.value = geladen.filter((b) => heeftJaren(b.data, j));
    uitgesloten.value = geladen.filter((b) => !heeftJaren(b.data, j)).map((b) => b.info.naam);
    status.value = 'klaar';
    laadCategorieen();
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
    status.value = 'fout';
  }
}

// De kostensoorten zijn een tweede, zwaarder bestand per gemeente; pas laden
// als de rest staat, en zonder die bestanden werkt het blok gewoon.
async function laadCategorieen() {
  const codes = [props.eigen.code, ...burenData.value.map((b) => b.info.code)];
  try {
    const uit: Record<string, Iv3Categorie | null> = {};
    await Promise.all(codes.map(async (c) => {
      try { uit[c] = await laadIv3Categorie(c); } catch (e) {
        if (e instanceof OntbrekendeData) uit[c] = null; else throw e;
      }
    }));
    categorie.value = uit;
    categorieStatus.value = uit[props.eigen.code] ? 'klaar' : 'ontbreekt';
  } catch {
    categorieStatus.value = 'ontbreekt';
  }
}

watch(() => props.eigen.code, laad, { immediate: true });
watch(modus, () => { if (eigenData.value && status.value !== 'laden') laadBuren(); });

// ── Groepen ───────────────────────────────────────────────────────────────
const naarGroep = (code: string) => groepVan(code, props.tv);
const eigenGroep = computed<Reeks>(() =>
  eigenData.value ? reeksen(eigenData.value, props.eigen, jaren.value, props.tv, naarGroep) : {});
const burenGroep = computed<Record<string, Reeks>>(() =>
  Object.fromEntries(burenData.value.map((b) => [b.info.naam, reeksen(b.data, b.info, jaren.value, props.tv, naarGroep)])));
const rijen = computed<Rij[]>(() => {
  if (!burenData.value.length) return [];
  const sleutels = [...alleGroepen(props.tv), DEKKING].map((g) => ({ sleutel: g.id, naam: g.naam }));
  return vergelijk(sleutels, eigenGroep.value, burenGroep.value, jaren.value)
    .map((r) => (r.sleutel === 'dekking' ? { ...r, signaal: 'binnen' as const } : r));
});
const beleidsrijen = computed(() => rijen.value.filter((r) => r.sleutel !== 'dekking'));
const signalen = computed(() => beleidsrijen.value.filter((r) => r.signaal === 'buiten' || r.signaal === 'afwijkend'));

// ── Puntgrafiek: één schaal voor alle rijen ───────────────────────────────
const W = 820, L = 250, R = 36, RH = 30, T = 24;
// Een lange groepsnaam (hoofdgroep 8) past niet naast de punten; de volle naam
// staat in de tabel en in de tooltip.
const kort = (naam: string) => (naam.length > 34 ? `${naam.slice(0, naam.lastIndexOf(' ', 33))}…` : naam);
const schaal = computed(() => {
  const alle = beleidsrijen.value.flatMap((r) => [r.eigen, ...Object.values(r.buren)]);
  if (!alle.length) return { lo: 0, hi: 1, ticks: [] as number[] };
  const stap = 200;
  const lo = Math.floor(Math.min(0, ...alle) / stap) * stap;
  const hi = Math.ceil(Math.max(...alle) / stap) * stap;
  const ticks: number[] = [];
  for (let t = lo; t <= hi; t += stap) ticks.push(t);
  return { lo, hi, ticks };
});
const x = (v: number) => L + ((v - schaal.value.lo) / (schaal.value.hi - schaal.value.lo || 1)) * (W - L - R);
const hoogte = computed(() => T + beleidsrijen.value.length * RH + 8);

// ── Detail: taakvelden van de gekozen groep ───────────────────────────────
const gekozenRij = computed(() => rijen.value.find((r) => r.sleutel === gekozen.value) ?? null);
const naarKlassiek = (code: string) => klassiekVan(code, props.tv);
const taakveldRijen = computed<Rij[]>(() => {
  if (!gekozen.value || !eigenData.value) return [];
  const g = gekozen.value;
  const eigenTv = reeksen(eigenData.value, props.eigen, jaren.value, props.tv, naarKlassiek);
  const burenTv = Object.fromEntries(burenData.value.map((b) =>
    [b.info.naam, reeksen(b.data, b.info, jaren.value, props.tv, naarKlassiek)]));
  const codes = new Set<string>();
  for (const r of [eigenTv, ...Object.values(burenTv)]) {
    for (const k of Object.keys(r)) if (groepVan(k, props.tv) === g) codes.add(k);
  }
  const sleutels = sorteerCodes([...codes], props.tv)
    .map((c) => ({ sleutel: c, naam: `${c} ${props.tv.taakvelden[c]?.naam ?? ''}`.trim() }));
  return vergelijk(sleutels, eigenTv, burenTv, jaren.value)
    .filter((r) => r.eigen !== 0 || r.mediaan !== 0 || r.max !== 0 || r.min !== 0);
});
const sociaalLetOp = computed(() => gekozen.value === '6');
const uitlegVerspreid = computed(() => (gekozenRij.value ? verspreid(gekozenRij.value, taakveldRijen.value) : null));

function kies(sleutel: string) {
  gekozen.value = gekozen.value === sleutel ? null : sleutel;
  gekozenTaakveld.value = null;
}
function kiesTaakveld(code: string) {
  gekozenTaakveld.value = gekozenTaakveld.value === code ? null : code;
}

// ── Kostensoorten ─────────────────────────────────────────────────────────
const kostenTitel = computed(() => {
  if (gekozenTaakveld.value) return taakveldRijen.value.find((r) => r.sleutel === gekozenTaakveld.value)?.naam ?? '';
  return gekozenRij.value?.naam ?? '';
});
const kostenRijen = computed<SoortRij[]>(() => {
  const g = gekozen.value;
  const eigenCat = categorie.value[props.eigen.code];
  if (!g || !eigenCat) return [];
  const hoort = gekozenTaakveld.value
    ? (code: string) => naarKlassiek(code) === gekozenTaakveld.value
    : (code: string) => groepVan(code, props.tv) === g;
  const buren: Record<string, Record<string, number>> = {};
  for (const b of burenData.value) {
    const c = categorie.value[b.info.code];
    if (c) buren[b.info.naam] = perSoort(perCategorie(c, b.info, jaren.value, hoort));
  }
  if (!Object.keys(buren).length) return [];
  return soortRijen(perSoort(perCategorie(eigenCat, props.eigen, jaren.value, hoort)), buren);
});
const kostenBuren = computed(() => burenData.value.map((b) => b.info.naam).filter((n) => kostenRijen.value[0]?.buren[n] != null));
// Welke CBS-categorie in welke soort zit: de bundeling is een keuze, dus hij
// staat op de pagina. De namen komen uit de CBS-dimensie.
const soortUitleg = computed(() => {
  const namen: Record<string, string> = {};
  for (const c of Object.values(categorie.value)) if (c) Object.assign(namen, c.categorieen);
  return SOORTEN.map((s) => ({
    naam: s.naam,
    cats: Object.keys(namen).filter((k) => soortVan(k) === s.id).map((k) => `${k} ${namen[k]}`),
  })).filter((s) => s.cats.length);
});
const burenZonderCategorie = computed(() =>
  burenData.value.filter((b) => categorie.value[b.info.code] === null).map((b) => b.info.naam));

const omvangTekst = computed(() => {
  const k = keuze.value;
  if (regio.value) return `de andere leden van ${regio.value.naam}`;
  if (k.bron === 'vast') return 'vaste lijst voor deze gemeente';
  const klasse = `${klasseLabel.value} (CBS-klasse ${eigenKlasse.value})`;
  if (k.bron === 'stedelijk') return `zelfde stedelijkheid: ${klasse}`;
  if (k.inwoners == null) return 'op omvang';
  const lo = Math.round(k.inwoners * OMVANG[0]), hi = Math.round(k.inwoners * OMVANG[1]);
  const omvang = `${fmtN(lo)} tot ${fmtN(hi)} inwoners in ${k.jaar}`;
  if (k.bron === 'omvang-stedelijk') return `${klasse}, ${omvang}`;
  return `op omvang: ${omvang}`;
});
// Hoe de vergelijkingsgroep heet in koppen en kolommen.
const groepNaam = computed(() => regio.value?.naam ?? 'de buren');
const kolomNaam = computed<'buren' | 'regio'>(() => (regio.value ? 'regio' : 'buren'));
// Een regio is geen groep van gelijke omvang. Wijkt een lid sterk af, dan
// zegt het blok dat: een centrumgemeente draagt taken die per inwoner
// zwaarder wegen, en de mediaan is daar minder gevoelig voor dan een
// gemiddelde, maar niet ongevoelig.
const omvangVerschil = computed(() => {
  if (!regio.value || !keuze.value.jaar) return null;
  const j = String(keuze.value.jaar);
  const eigenInw = props.eigen.inwoners[j];
  if (!eigenInw) return null;
  const ver = burenData.value
    .map((b) => ({ naam: b.info.naam, inw: b.info.inwoners[j] ?? 0 }))
    .filter((b) => b.inw > eigenInw * 2.5 || b.inw < eigenInw * 0.4);
  if (!ver.length) return null;
  const groter = ver.every((b) => b.inw > eigenInw), kleiner = ver.every((b) => b.inw < eigenInw);
  return { leden: ver, richting: groter ? 'veel groter' : kleiner ? 'veel kleiner' : 'veel groter of kleiner' };
});
const periode = computed(() => (jaren.value.length ? `${jaren.value[0]}–${jaren.value.at(-1)}` : ''));
const SIGNAAL_KLASSE: Record<string, string> = {
  buiten: 'sig-buiten', afwijkend: 'sig-afwijkend', wisselend: 'sig-wisselend', binnen: 'sig-binnen',
};
</script>

<template>
  <div class="card blok" id="buren">
    <h3>Naast vergelijkbare gemeenten
      <span class="eenheid">netto per inwoner · jaarrekeningen {{ periode }} · mediaan van {{ groepNaam }}</span>
    </h3>
    <p v-if="status === 'laden'" class="laden">Laden…</p>
    <Terugval v-else-if="status === 'fout'" soort="fout">{{ fout }}</Terugval>
    <template v-else>
      <p class="uitleg">
        De grafiek hierboven zet bruto lasten van één jaar naast elkaar. Hier staat het netto bedrag (lasten min
        baten) per inwoner, gemiddeld over vier jaar, naast de middenwaarde van
        {{ regio ? `de andere leden van ${regio.naam}`
          : modus === 'stedelijk' ? `gemeenten die net zo stedelijk zijn (${klasseLabel})`
          : modus === 'omvang-stedelijk' ? `gemeenten van vergelijkbare omvang die net zo stedelijk zijn (${klasseLabel})`
          : 'gemeenten van vergelijkbare omvang' }}.
        Grondverkopen en rijksvergoedingen vallen dan weg tegen hun kosten, en één bijzonder jaar weegt minder zwaar.
        Klik op een groep voor de taakvelden en de kostensoorten erachter.
      </p>
      <div v-if="regios.length || eigenKlasse != null" class="pillen" role="group" aria-label="Vergelijk met">
        <button type="button" class="pil" :class="{ actief: modus === 'omvang' }" :aria-pressed="modus === 'omvang'"
                @click="modus = 'omvang'">{{ vast?.length ? 'Vaste buren' : 'Vergelijkbare omvang' }}</button>
        <template v-if="eigenKlasse != null">
          <button type="button" class="pil" :class="{ actief: modus === 'stedelijk' }" :aria-pressed="modus === 'stedelijk'"
                  @click="modus = 'stedelijk'">Zelfde stedelijkheid</button>
          <button v-if="heeftOmvangStedelijk" type="button" class="pil" :class="{ actief: modus === 'omvang-stedelijk' }"
                  :aria-pressed="modus === 'omvang-stedelijk'" @click="modus = 'omvang-stedelijk'">Omvang én stedelijkheid</button>
        </template>
        <button v-for="r in regios" :key="r.id" type="button" class="pil" :class="{ actief: modus === r.id }"
                :aria-pressed="modus === r.id" @click="modus = r.id">{{ r.naam }}</button>
      </div>
      <Terugval v-if="!burenData.length">
        Er zijn geen buren met jaarrekeningen over {{ periode || 'dezelfde jaren' }} ({{ omvangTekst }}).
        <template v-if="keuze.onbekend.length"> Niet gevonden in de Iv3-selectie: {{ keuze.onbekend.join(', ') }}.</template>
      </Terugval>
      <template v-else>
        <p class="buren">
          <strong>{{ regio ? 'Vergelijkingsgroep' : 'Buren' }}</strong> ({{ omvangTekst }}): {{ burenData.map((b) => b.info.naam).join(', ') }}.
          <template v-if="uitgesloten.length"> Niet meegeteld omdat een jaarrekening ontbreekt: {{ uitgesloten.join(', ') }}.</template>
          <template v-if="keuze.onbekend.length"> Niet gevonden in de Iv3-selectie: {{ keuze.onbekend.join(', ') }}.</template>
        </p>
        <p v-if="omvangVerschil" class="noot">
          Let op: de regio verschilt sterk in omvang. {{ omvangVerschil.leden.map((b) => `${b.naam} (${fmtN(b.inw)})`).join(', ') }}
          {{ omvangVerschil.leden.length === 1 ? 'is' : 'zijn' }} {{ omvangVerschil.richting }} dan {{ eigen.naam }}
          ({{ fmtN(eigen.inwoners[String(keuze.jaar)] ?? 0) }} inwoners). Een centrumgemeente draagt taken die per inwoner
          zwaarder wegen, zoals opvang, cultuur en voorzieningen voor de hele regio. De mediaan is daar minder gevoelig voor
          dan een gemiddelde, maar niet ongevoelig.
        </p>

        <p v-if="signalen.length" class="samenvatting">
          <strong>Opvallend:</strong>
          <template v-for="(r, i) in signalen" :key="r.sleutel">
            {{ i ? (i === signalen.length - 1 ? ' en ' : ', ') : ' ' }}{{ r.naam.toLowerCase() }}
            ({{ fmt(r.eigen) }} tegen {{ fmt(r.mediaan) }})</template>.
        </p>
        <p v-else class="samenvatting">Geen groep wijkt meer dan € {{ DREMPEL_EURO }} én een vijfde af van {{ groepNaam }}.</p>

        <div class="legenda" aria-hidden="true">
          <span><span class="punt eigen"></span>{{ eigen.naam }}</span>
          <span><span class="punt buur"></span>{{ regio ? 'Lid van de regio' : 'Buurgemeente' }}</span>
          <span><span class="streep"></span>Mediaan van {{ groepNaam }}</span>
        </div>
        <div class="scrollwrap">
          <svg class="strip" :viewBox="`0 0 ${W} ${hoogte}`" role="img"
               :aria-label="`Puntgrafiek: netto lasten per inwoner per taakveldgroep, ${eigen.naam} naast ${burenData.length} buren. De cijfers staan ook in de tabel.`">
            <g v-for="t in schaal.ticks" :key="t">
              <line :x1="x(t)" :x2="x(t)" :y1="T - 6" :y2="hoogte - 8" class="raster" :class="{ nul: t === 0 }" />
              <text :x="x(t)" :y="T - 11" text-anchor="middle" class="as">{{ t === 0 ? '0' : fmt(t) }}</text>
            </g>
            <g v-for="(r, i) in beleidsrijen" :key="r.sleutel" class="rij" :class="{ actief: gekozen === r.sleutel }"
               @click="kies(r.sleutel)">
              <rect x="0" :y="T + i * RH" :width="W" :height="RH" class="raak" />
              <text x="0" :y="T + i * RH + RH / 2 + 4" class="label">{{ kort(r.naam) }}<title>{{ r.naam }}</title></text>
              <line :x1="x(r.mediaan)" :x2="x(r.mediaan)" :y1="T + i * RH + 6" :y2="T + i * RH + RH - 6" class="mediaan" />
              <circle v-for="(v, n) in r.buren" :key="n" :cx="x(v)" :cy="T + i * RH + RH / 2" r="4.5" class="buur">
                <title>{{ n }} · {{ r.naam }}: {{ fmt(v) }}</title>
              </circle>
              <circle :cx="x(r.eigen)" :cy="T + i * RH + RH / 2" r="6" class="eigen">
                <title>{{ eigen.naam }} · {{ r.naam }}: {{ fmt(r.eigen) }} (mediaan buren {{ fmt(r.mediaan) }})</title>
              </circle>
            </g>
          </svg>
        </div>

        <div class="scrollwrap">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col">Groep</th>
                <th scope="col" class="num">{{ eigen.naam }}</th>
                <th scope="col" class="num">Mediaan {{ kolomNaam }}</th>
                <th scope="col" class="num">Verschil</th>
                <th scope="col" class="num">{{ regio ? 'Laagste – hoogste lid' : 'Laagste – hoogste buur' }}</th>
                <th scope="col">Signaal</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in rijen" :key="r.sleutel" :class="{ gekozen: gekozen === r.sleutel, dekking: r.sleutel === 'dekking' }">
                <td><button type="button" class="link" :aria-expanded="gekozen === r.sleutel" @click="kies(r.sleutel)">{{ r.naam }}</button></td>
                <td class="num sterk">{{ fmt(r.eigen) }}</td>
                <td class="num">{{ fmt(r.mediaan) }}</td>
                <td class="num">{{ fmtVerschil(r.verschil) }}</td>
                <td class="num">{{ fmt(r.min) }} – {{ fmt(r.max) }}</td>
                <td>
                  <span v-if="r.sleutel === 'dekking'" class="dekking-noot">geen beleidskosten</span>
                  <span v-else class="signaal" :class="SIGNAAL_KLASSE[r.signaal]">{{ signaalLabel(r.signaal, r.verschil, kolomNaam) }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="noot">
          Bestuur en organisatie is taakveld 0.1 tot en met 0.4, 0.8 en 0.9. Algemene uitkering, belastingen,
          treasury, reserves en het rekeningresultaat staan apart onder dekkingsmiddelen; een negatief bedrag is daar
          een opbrengst. <em>Lager</em> of <em>hoger dan alle buren</em>: onder de laagste of boven de hoogste buur.
          <em>Duidelijk lager</em> of <em>hoger</em>: binnen de spreiding, maar minstens € {{ DREMPEL_EURO }} en
          {{ DREMPEL_DEEL * 100 }}% naast de mediaan. <em>Wisselt per jaar</em>: het ene jaar ruim boven, het andere ruim
          onder de buren; het gemiddelde zegt dan weinig. Geen van deze labels is een oordeel: lager is niet vanzelf
          beter.
        </p>

        <section v-if="gekozenRij" class="detail" :aria-label="`Taakvelden van ${gekozenRij.naam}`">
          <h4 class="subkop">{{ gekozenRij.naam }} per taakveld</h4>
          <p v-if="uitlegVerspreid" class="verspreid">
            Geen taakveld wijkt op zichzelf genoeg af. Het verschil zit in kleine verschillen die dezelfde kant op
            gaan<template v-if="uitlegVerspreid.bijdragen.length">:
              <template v-for="(b, i) in uitlegVerspreid.bijdragen" :key="b.sleutel">{{ i ? ', ' : ' ' }}{{ b.naam }}
                {{ fmtVerschil(b.verschil) }}</template></template>.
            Opgeteld over alle taakvelden is dat {{ fmtVerschil(uitlegVerspreid.somVerschillen) }} per inwoner.
            <template v-if="uitlegVerspreid.somVerschillen !== uitlegVerspreid.groepsverschil">
              Tegen de middenwaarde van de groepstotalen is het {{ fmtVerschil(uitlegVerspreid.groepsverschil) }}, omdat
              bij elk taakveld een andere buur in het midden kan zitten.
            </template>
          </p>
          <p v-if="sociaalLetOp" class="noot">
            Het sociaal domein is in 2023 en 2025 anders ingedeeld. Een verschuiving tussen taakvelden kan een
            andere boeking zijn; het totaal van de groep is het betrouwbaarst.
          </p>
          <div class="scrollwrap">
            <table class="tabel">
              <thead>
                <tr>
                  <th scope="col">Taakveld</th>
                  <th scope="col" class="num">{{ eigen.naam }}</th>
                  <th scope="col" class="num">Mediaan {{ kolomNaam }}</th>
                  <th scope="col" class="num">Verschil</th>
                  <th v-for="j in jaren" :key="j" scope="col" class="num">{{ j }}</th>
                  <th scope="col">Signaal</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="r in taakveldRijen" :key="r.sleutel" :class="{ gekozen: gekozenTaakveld === r.sleutel }">
                  <td><button type="button" class="link" :aria-expanded="gekozenTaakveld === r.sleutel"
                              @click="kiesTaakveld(r.sleutel)">{{ r.naam }}</button></td>
                  <td class="num sterk">{{ fmt(r.eigen) }}</td>
                  <td class="num">{{ fmt(r.mediaan) }}</td>
                  <td class="num">{{ fmtVerschil(r.verschil) }}</td>
                  <td v-for="j in jaren" :key="j" class="num">{{ fmt(r.eigenPerJaar[String(j)] ?? 0) }}</td>
                  <td><span class="signaal" :class="SIGNAAL_KLASSE[r.signaal]">{{ signaalLabel(r.signaal, r.verschil, kolomNaam) }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>

          <h4 class="subkop">Waaraan het geld opgaat: {{ kostenTitel }}</h4>
          <p v-if="categorieStatus === 'laden'" class="laden">Laden…</p>
          <Terugval v-else-if="categorieStatus === 'ontbreekt'">
            De uitsplitsing naar kostensoort is er nog niet.
          </Terugval>
          <template v-else>
            <p class="uitleg">
              Netto per inwoner, gemiddeld over {{ periode }}, per soort uitgave; baten tellen negatief. Elke buur
              heeft een eigen kolom, want gemeenten organiseren hun werk verschillend: de een heeft personeel in
              dienst, de ander betaalt een andere gemeente of een gemeenschappelijke regeling voor hetzelfde werk.
              Een mediaan per soort zou dat verbergen. Kies hierboven een taakveld om in te zoomen.
            </p>
            <div v-if="kostenRijen.length" class="scrollwrap">
              <table class="tabel">
                <thead>
                  <tr>
                    <th scope="col">Soort</th>
                    <th scope="col" class="num">{{ eigen.naam }}</th>
                    <th v-for="n in kostenBuren" :key="n" scope="col" class="num">{{ n }}</th>
                    <th scope="col" class="num">Mediaan {{ kolomNaam }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="k in kostenRijen" :key="k.id" :class="{ totaal: k.id === 'totaal' }">
                    <td>{{ k.naam }}</td>
                    <td class="num sterk">{{ fmt(k.eigen) }}</td>
                    <td v-for="n in kostenBuren" :key="n" class="num">{{ fmt(k.buren[n]) }}</td>
                    <td class="num">{{ fmt(k.mediaan) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <details class="soorten">
              <summary>Welke CBS-categorieën in welke soort zitten</summary>
              <p class="noot">De bundeling is een keuze van Begrotingsblik; de categorieën en hun namen komen van het CBS.</p>
              <dl>
                <template v-for="s in soortUitleg" :key="s.naam">
                  <dt>{{ s.naam }}</dt>
                  <dd>{{ s.cats.join(' · ') }}</dd>
                </template>
              </dl>
            </details>
            <p v-if="burenZonderCategorie.length" class="noot">
              Zonder uitsplitsing, en dus niet in deze mediaan: {{ burenZonderCategorie.join(', ') }}.
            </p>
          </template>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok h3 { font-size: 14px; font-weight: 600; margin-bottom: 14px; }
.eenheid { font-size: 11px; color: var(--text-muted); font-weight: 400; }
.uitleg, .buren, .samenvatting { font-size: 13px; max-width: var(--maat); margin-bottom: 12px; }
.uitleg { color: var(--text-muted); }
.noot { font-size: 12px; color: var(--text-muted); max-width: var(--maat); margin: 10px 0; }
.laden { color: var(--text-muted); }
.scrollwrap { overflow-x: auto; }
.subkop { font-size: 13px; font-weight: 600; margin: 18px 0 10px; }
.legenda { display: flex; flex-wrap: wrap; gap: 16px; font-size: 12px; color: var(--text-muted); margin: 6px 0 8px; }
.punt { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; vertical-align: -1px; }
.punt.eigen { background: var(--accent); }
.punt.buur { background: var(--text-muted); opacity: .55; }
.streep { display: inline-block; width: 2px; height: 12px; background: var(--text); margin-right: 6px; vertical-align: -2px; }
.strip { display: block; width: 100%; max-width: 820px; min-width: 560px; height: auto; margin-bottom: 12px; }
.strip .as { fill: var(--text-muted); font-size: 11px; font-variant-numeric: tabular-nums; }
.strip .label { fill: var(--text); font-size: 12px; }
.strip .raster { stroke: var(--border); stroke-width: 1; }
.strip .raster.nul { stroke: var(--border-sterk); stroke-width: 1.5; }
.strip .mediaan { stroke: var(--text); stroke-width: 2; }
.strip .buur { fill: var(--text-muted); fill-opacity: .55; stroke: var(--surface); stroke-width: 2; }
.strip .eigen { fill: var(--accent); stroke: var(--surface); stroke-width: 2; }
.strip .raak { fill: transparent; }
.strip .rij { cursor: pointer; }
.strip .rij:hover .raak, .strip .rij.actief .raak { fill: var(--hover); }
.tabel td, .tabel th { white-space: nowrap; }
.tabel td:first-child { white-space: normal; min-width: 200px; }
.sterk { font-weight: 700; color: var(--accent); }
.gekozen td { background: color-mix(in srgb, var(--accent) 8%, transparent); }
.dekking td { color: var(--text-muted); }
.link { background: none; border: 0; padding: 0; font: inherit; color: var(--text); text-align: left; cursor: pointer;
  text-decoration: underline; text-decoration-color: var(--link-onder); text-underline-offset: 3px; }
.link:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
.signaal { display: inline-block; font-size: 11px; font-weight: 600; padding: 1px 8px; border-radius: 99px; border: 1px solid currentColor; }
/* Neutraal: een verschil met de buren is geen oordeel. Rood en groen zouden
   "lager = goed" suggereren, en dat zegt dit blok juist niet. */
.sig-buiten { color: var(--accent-contrast); background: var(--accent); border-color: var(--accent); }
.sig-afwijkend { color: var(--accent); }
.sig-wisselend { color: var(--text-muted); border-style: dashed; }
.sig-binnen { color: var(--text-muted); border-color: transparent; }
.dekking-noot { font-size: 11px; color: var(--text-muted); }
.code { font-variant-numeric: tabular-nums; color: var(--text-muted); margin-right: 4px; }
.pillen { display: flex; gap: 8px; flex-wrap: wrap; margin: 0 0 12px; }
.pil { padding: 6px 14px; font-size: 12px; }
.detail { border-top: 1px solid var(--border); margin-top: 16px; padding-top: 4px; }
.totaal td { font-weight: 600; border-top: 2px solid var(--border-sterk); }
.verspreid { font-size: 13px; max-width: var(--maat); margin: 0 0 10px; padding: 8px 12px; border-left: 3px solid var(--accent); background: color-mix(in srgb, var(--accent) 6%, transparent); }
.soorten { margin-top: 10px; font-size: 12px; }
.soorten summary { cursor: pointer; color: var(--text-muted); }
.soorten dl { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; margin: 8px 0 0; }
.soorten dt { font-weight: 600; }
.soorten dd { margin: 0; color: var(--text-muted); }
@media (max-width: 600px) { .soorten dl { grid-template-columns: 1fr; } }
</style>
