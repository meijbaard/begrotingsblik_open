<script setup lang="ts">
// "Naast vergelijkbare gemeenten": welke verschillen met de groep zijn echt?
// Netto per inwoner, gemiddeld over de laatste vier jaarrekeningen, tegen de
// mediaan van de groep. Per groep taakvelden een signaal; een klik toont de
// taakvelden en daarna de kostensoorten erachter. De rekenregels en hun waarom
// staan in lib/buren.ts, de keuze van de groep in lib/vergelijkgroep.ts.
//
// Alles komt uit openbare CBS-leveringen over alle gemeenten. De netto bedragen
// van heel Nederland staan in één bestand (data/landelijk/netto.json), dus een
// grotere groep kost geen extra verzoeken. Alleen de kostensoorten zijn een
// bestand per gemeente; die laden pas bij een klik, voor hooguit acht leden.
import { ref, computed, watch } from 'vue';
import Terugval from '@/components/Terugval.vue';
import GroepKiezer from '@/components/GroepKiezer.vue';
import { laadIv3Taakvelden, laadLandelijk, sorteerCodes, OntbrekendeData,
  type Iv3Index, type Iv3Taakvelden, type Iv3GemeenteInfo } from '@/lib/iv3';
import { laadOpenData } from '@/lib/opendata';
import {
  groepen as alleGroepen, DEKKING, groepVan, klassiekVan, vergelijkingsjaren, heeftJaren,
  reeksen, vergelijk, perCategorie, perSoort, soortRijen, soortVan, SOORTEN, laadIv3Categorie, signaalLabel, verspreid,
  DREMPEL_EURO, DREMPEL_DEEL, type Rij, type Reeks, type Iv3Categorie, type SoortRij, type Netto,
} from '@/lib/buren';
import { kiesGroep, plek, type Regio } from '@/lib/vergelijkgroep';
import { useVergelijk } from '@/stores/vergelijk';

const props = defineProps<{ code: string }>();
const vergelijkKeuze = useVergelijk();

const status = ref<'laden' | 'klaar' | 'ontbreekt' | 'fout'>('laden');
const fout = ref('');
const index = ref<Iv3Index | null>(null);
const taakvelden = ref<Iv3Taakvelden | null>(null);
const netto = ref<Netto | null>(null);
const alleRegios = ref<Regio[]>([]);

const eigen = computed<Iv3GemeenteInfo>(() => index.value!.gemeenten.find((g) => g.code === props.code)!);
const tv = computed(() => taakvelden.value!);
const regios = computed(() => alleRegios.value
  .filter((r) => r.gemeenten.some((n) => n.toLowerCase() === eigen.value.naam.toLowerCase())));
const jaren = computed(() => (netto.value ? vergelijkingsjaren(netto.value, props.code) : []));
const groep = computed(() => kiesGroep(index.value!, eigen.value, vergelijkKeuze.keuze, regios.value));
// Alleen leden met dezelfde jaren: anders vergelijk je een gemiddelde over vier
// jaar met een gemiddelde over drie.
const burenData = computed(() => (status.value === 'klaar'
  ? groep.value.leden.filter((g) => heeftJaren(netto.value!, g.code, jaren.value)) : []));
const uitgesloten = computed(() => (status.value === 'klaar'
  ? groep.value.leden.filter((g) => !heeftJaren(netto.value!, g.code, jaren.value)).map((g) => g.naam) : []));
/** De namen alleen uitschrijven als dat te lezen is. */
const kleineGroep = computed(() => burenData.value.length <= 40);

const gekozen = ref<string | null>(null);
const gekozenTaakveld = ref<string | null>(null);
const categorie = ref<Record<string, Iv3Categorie | null>>({});
const categorieStatus = ref<'laden' | 'klaar' | 'ontbreekt'>('laden');

const fmt = (v: number) => (v < 0 ? '−' : '') + '€ ' + Math.abs(v).toLocaleString('nl-NL');
const fmtVerschil = (v: number) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toLocaleString('nl-NL');
const fmtN = (v: number) => v.toLocaleString('nl-NL');

async function laad() {
  status.value = 'laden';
  try {
    const [i, t, n, v] = await Promise.all([
      laadLandelijk(), laadIv3Taakvelden(), laadOpenData<Netto>('landelijk', 'netto.json'),
      laadOpenData<{ regios?: Record<string, Omit<Regio, 'id'>> }>('iv3', 'vergelijking.json')
        .catch((): { regios?: Record<string, Omit<Regio, 'id'>> } => ({})),
    ]);
    index.value = i; taakvelden.value = t; netto.value = n;
    alleRegios.value = Object.entries(v.regios ?? {}).map(([id, r]) => ({ id, naam: r.naam, gemeenten: r.gemeenten }));
    status.value = i.gemeenten.some((g) => g.code === props.code) ? 'klaar' : 'ontbreekt';
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
    status.value = e instanceof OntbrekendeData ? 'ontbreekt' : 'fout';
  }
}
laad();

// De kostensoorten: de eigen gemeente en de leden die qua inwonertal het dichtst
// bij liggen. Meer dan acht kolommen leest niemand, en elk lid is een bestand.
const MAX_KOSTEN = 8;
const kostenLeden = computed(() => {
  if (status.value !== 'klaar') return [];
  const n = groep.value.inwoners ?? 0;
  const inw = (g: Iv3GemeenteInfo) => g.inwoners[String(groep.value.jaar)] ?? 1;
  return [...burenData.value]
    .sort((a, b) => Math.abs(Math.log(inw(a) / n)) - Math.abs(Math.log(inw(b) / n)))
    .slice(0, MAX_KOSTEN)
    .sort((a, b) => a.naam.localeCompare(b.naam, 'nl'));
});
async function laadCategorieen() {
  const codes = [props.code, ...kostenLeden.value.map((g) => g.code)];
  const nodig = codes.filter((c) => !(c in categorie.value));
  if (nodig.length) categorieStatus.value = 'laden';
  const paren = await Promise.all(nodig.map(async (c) =>
    [c, await laadIv3Categorie(c).catch(() => null)] as const));
  categorie.value = { ...categorie.value, ...Object.fromEntries(paren) };
  categorieStatus.value = categorie.value[props.code] ? 'klaar' : 'ontbreekt';
}
watch([gekozen, kostenLeden], () => { if (gekozen.value) laadCategorieen(); });
watch([() => props.code, () => vergelijkKeuze.keuze], () => { gekozen.value = null; gekozenTaakveld.value = null; });

// ── Groepen ───────────────────────────────────────────────────────────────
const naarGroep = (code: string) => groepVan(code, tv.value);
const eigenGroep = computed<Reeks>(() => reeksen(netto.value!, eigen.value, jaren.value, naarGroep));
const burenGroep = computed<Record<string, Reeks>>(() =>
  Object.fromEntries(burenData.value.map((g) => [g.naam, reeksen(netto.value!, g, jaren.value, naarGroep)])));
const rijen = computed<Rij[]>(() => {
  if (!burenData.value.length) return [];
  const sleutels = [...alleGroepen(tv.value), DEKKING].map((g) => ({ sleutel: g.id, naam: g.naam }));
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
  // Meer dan zo'n tien streepjes en de bedragen lopen in elkaar over.
  const breed = Math.max(...alle) - Math.min(0, ...alle);
  const stap = [200, 500, 1000, 2000, 5000].find((s) => breed / s <= 9) ?? 10000;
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
const naarKlassiek = (code: string) => klassiekVan(code, tv.value);
const taakveldRijen = computed<Rij[]>(() => {
  if (!gekozen.value) return [];
  const g = gekozen.value;
  const eigenTv = reeksen(netto.value!, eigen.value, jaren.value, naarKlassiek);
  const burenTv = Object.fromEntries(burenData.value.map((b) => [b.naam, reeksen(netto.value!, b, jaren.value, naarKlassiek)]));
  const codes = new Set<string>();
  for (const r of [eigenTv, ...Object.values(burenTv)]) {
    for (const k of Object.keys(r)) if (groepVan(k, tv.value) === g) codes.add(k);
  }
  const sleutels = sorteerCodes([...codes], tv.value)
    .map((c) => ({ sleutel: c, naam: `${c} ${tv.value.taakvelden[c]?.naam ?? ''}`.trim() }));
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
  const eigenCat = categorie.value[props.code];
  if (!g || !eigenCat) return [];
  const hoort = gekozenTaakveld.value
    ? (code: string) => naarKlassiek(code) === gekozenTaakveld.value
    : (code: string) => groepVan(code, tv.value) === g;
  const buren: Record<string, Record<string, number>> = {};
  for (const b of kostenLeden.value) {
    const c = categorie.value[b.code];
    if (c) buren[b.naam] = perSoort(perCategorie(c, b, jaren.value, hoort));
  }
  if (!Object.keys(buren).length) return [];
  return soortRijen(perSoort(perCategorie(eigenCat, eigen.value, jaren.value, hoort)), buren);
});
const kostenBuren = computed(() => kostenLeden.value.map((b) => b.naam).filter((n) => kostenRijen.value[0]?.buren[n] != null));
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
  kostenLeden.value.filter((b) => categorie.value[b.code] === null).map((b) => b.naam));

const klasseLabel = computed(() => {
  const k = groep.value.klasse;
  return k == null ? '' : index.value!.stedelijkheid_duiding?.labels?.[String(k)] ?? `klasse ${k}`;
});
/** Waarom juist deze gemeenten: staat boven de lijst met namen. */
const waarom = computed(() => {
  const g = groep.value;
  const n = burenData.value.length;
  if (g.soort === 'regio') return `de andere leden van ${g.regio!.naam}`;
  if (g.soort === 'provincie') return `alle andere gemeenten in ${eigen.value.provincie}`;
  if (g.soort === 'nederland') return 'alle andere gemeenten van Nederland';
  if (g.soort === 'zelf') return 'zelf gekozen';
  if (!n) return 'op omvang en stedelijkheid';
  if (g.ruimer === 0) return `de ${n} die qua inwonertal het dichtst bij liggen en net zo stedelijk zijn (${klasseLabel.value})`;
  if (g.ruimer === 1) {
    return `de ${n} die qua inwonertal het dichtst bij liggen en ongeveer net zo stedelijk zijn; met precies `
      + `dezelfde stedelijkheid (${klasseLabel.value}) zijn er te weinig`;
  }
  return `de ${n} die qua inwonertal het dichtst bij liggen; vergelijkbaar grote én even stedelijke gemeenten zijn er te weinig`;
});
const groepNaam = computed(() => (groep.value.regio ? groep.value.regio.naam
  : groep.value.soort === 'provincie' ? eigen.value.provincie
    : groep.value.soort === 'nederland' ? 'Nederland' : 'de groep'));
// Een provincie, een regio of een eigen keuze is geen groep van gelijke omvang.
// Verschilt die sterk, dan zegt het blok dat: een grote gemeente draagt taken die
// per inwoner zwaarder wegen.
const omvangVerschil = computed(() => {
  const { soort, inwoners, jaar } = groep.value;
  if (soort === 'vergelijkbaar' || soort === 'nederland' || !inwoners) return null;
  const ver = burenData.value
    .map((b) => ({ naam: b.naam, inw: b.inwoners[String(jaar)] ?? 0 }))
    .filter((b) => b.inw > inwoners * 2.5 || b.inw < inwoners * 0.4);
  if (!ver.length) return null;
  const groter = ver.every((b) => b.inw > inwoners), kleiner = ver.every((b) => b.inw < inwoners);
  return { leden: ver, richting: groter ? 'veel groter' : kleiner ? 'veel kleiner' : 'veel groter of kleiner' };
});
const plekTekst = (rij: Rij) => {
  const p = plek(rij.eigen, Object.values(rij.buren));
  return `hoger dan ${p.hoger} van ${p.van}`;
};
const periode = computed(() => (jaren.value.length ? `${jaren.value[0]}–${jaren.value.at(-1)}` : ''));
const SIGNAAL_KLASSE: Record<string, string> = {
  buiten: 'sig-buiten', afwijkend: 'sig-afwijkend', wisselend: 'sig-wisselend', binnen: 'sig-binnen',
};
</script>

<template>
  <div class="card blok" id="buren">
    <h3>Naast andere gemeenten
      <span v-if="status === 'klaar'" class="eenheid">netto per inwoner · jaarrekeningen {{ periode }} · mediaan van {{ groepNaam }}</span>
    </h3>
    <p v-if="status === 'laden'" class="laden">Laden…</p>
    <Terugval v-else-if="status === 'fout'" soort="fout">{{ fout }}</Terugval>
    <Terugval v-else-if="status === 'ontbreekt'">De landelijke cijfers zijn er nog niet.</Terugval>
    <template v-else>
      <p class="uitleg">
        Het netto bedrag (lasten min baten) per inwoner, gemiddeld over de laatste jaarrekeningen, naast de middenwaarde
        van de groep. Grondverkopen en rijksvergoedingen vallen zo weg tegen hun kosten, en één bijzonder jaar weegt
        minder zwaar. Klik op een groep taakvelden voor wat erachter zit.
      </p>
      <GroepKiezer :index="index!" :eigen="eigen" :regios="regios" />
      <Terugval v-if="!burenData.length">
        Er zijn geen gemeenten met jaarrekeningen over {{ periode || 'dezelfde jaren' }} in deze groep ({{ waarom }}).
      </Terugval>
      <template v-else>
        <p class="buren">
          <strong>Vergeleken met</strong> {{ waarom }}<template v-if="kleineGroep">: {{ burenData.map((b) => b.naam).join(', ') }}</template>.
          <template v-if="uitgesloten.length && kleineGroep"> Niet meegeteld omdat een jaarrekening ontbreekt: {{ uitgesloten.join(', ') }}.</template>
          <template v-else-if="uitgesloten.length"> {{ uitgesloten.length }} gemeenten tellen niet mee omdat een jaarrekening ontbreekt.</template>
          <template v-if="groep.onbekend.length"> Niet gevonden: {{ groep.onbekend.join(', ') }}.</template>
        </p>
        <p v-if="omvangVerschil" class="noot">
          Let op: de groep verschilt sterk in omvang.
          <template v-if="omvangVerschil.leden.length <= 6">{{ omvangVerschil.leden.map((b) => `${b.naam} (${fmtN(b.inw)})`).join(', ') }}
            {{ omvangVerschil.leden.length === 1 ? 'is' : 'zijn' }}</template>
          <template v-else>{{ omvangVerschil.leden.length }} gemeenten zijn</template>
          {{ omvangVerschil.richting }} dan {{ eigen.naam }} ({{ fmtN(groep.inwoners ?? 0) }} inwoners). Een grote gemeente
          draagt taken die per inwoner zwaarder wegen, zoals opvang en cultuur voor de hele regio.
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
          <span><span class="punt buur"></span>Andere gemeente</span>
          <span><span class="streep"></span>Mediaan van {{ groepNaam }}</span>
        </div>
        <div class="scrollwrap">
          <svg class="strip" :viewBox="`0 0 ${W} ${hoogte}`" role="img"
               :aria-label="`Puntgrafiek: netto lasten per inwoner per taakveldgroep, ${eigen.naam} naast ${burenData.length} andere gemeenten. De cijfers staan ook in de tabel.`">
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
                <title>{{ eigen.naam }} · {{ r.naam }}: {{ fmt(r.eigen) }} (mediaan {{ fmt(r.mediaan) }})</title>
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
                <th scope="col" class="num">Mediaan</th>
                <th scope="col" class="num">Verschil</th>
                <th scope="col" class="num">Plek in de groep</th>
                <th scope="col">Signaal</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in rijen" :key="r.sleutel" :class="{ gekozen: gekozen === r.sleutel, dekking: r.sleutel === 'dekking' }">
                <td><button type="button" class="link" :aria-expanded="gekozen === r.sleutel" @click="kies(r.sleutel)">{{ r.naam }}</button></td>
                <td class="num sterk">{{ fmt(r.eigen) }}</td>
                <td class="num">{{ fmt(r.mediaan) }}</td>
                <td class="num">{{ fmtVerschil(r.verschil) }}</td>
                <td class="num" :title="`laagste ${fmt(r.min)}, hoogste ${fmt(r.max)}`">{{ plekTekst(r) }}</td>
                <td>
                  <span v-if="r.sleutel === 'dekking'" class="dekking-noot">geen beleidskosten</span>
                  <span v-else class="signaal" :class="SIGNAAL_KLASSE[r.signaal]">{{ signaalLabel(r.signaal, r.verschil) }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="noot">
          Bestuur en organisatie is taakveld 0.1 tot en met 0.4, 0.8 en 0.9. Algemene uitkering, belastingen,
          treasury, reserves en het rekeningresultaat staan apart onder dekkingsmiddelen; een negatief bedrag is daar
          een opbrengst. <em>Lager</em> of <em>hoger dan de hele groep</em>: onder de laagste of boven de hoogste.
          <em>Duidelijk lager</em> of <em>hoger</em>: binnen de spreiding, maar minstens € {{ DREMPEL_EURO }} en
          {{ DREMPEL_DEEL * 100 }}% naast de mediaan. <em>Wisselt per jaar</em>: het ene jaar ruim boven, het andere ruim
          onder de mediaan; het gemiddelde zegt dan weinig. Geen van deze labels is een oordeel: lager is niet vanzelf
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
              bij elk taakveld een andere gemeente in het midden kan zitten.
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
                  <th scope="col" class="num">Mediaan</th>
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
                  <td><span class="signaal" :class="SIGNAAL_KLASSE[r.signaal]">{{ signaalLabel(r.signaal, r.verschil) }}</span></td>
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
              Netto per inwoner, gemiddeld over {{ periode }}, per soort uitgave; baten tellen negatief. Elke gemeente
              heeft een eigen kolom, want gemeenten organiseren hun werk verschillend: de een heeft personeel in
              dienst, de ander betaalt een andere gemeente of een gemeenschappelijke regeling voor hetzelfde werk.
              Een mediaan per soort zou dat verbergen.<template v-if="burenData.length > kostenLeden.length"> Hier staan de {{ kostenLeden.length }} die qua inwonertal het dichtst bij liggen; de mediaan is van die {{ kostenLeden.length }}.</template> Kies hierboven een taakveld om in te zoomen.
            </p>
            <div v-if="kostenRijen.length" class="scrollwrap">
              <table class="tabel">
                <thead>
                  <tr>
                    <th scope="col">Soort</th>
                    <th scope="col" class="num">{{ eigen.naam }}</th>
                    <th v-for="n in kostenBuren" :key="n" scope="col" class="num">{{ n }}</th>
                    <th scope="col" class="num">Mediaan</th>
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
.blok h3 { font-size: var(--letter-basis); font-weight: 600; margin-bottom: 14px; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.uitleg, .buren, .samenvatting { font-size: var(--letter-gewoon); max-width: var(--maat); margin-bottom: 12px; }
.uitleg { color: var(--text-muted); }
.noot { font-size: var(--letter-klein); color: var(--text-muted); max-width: var(--maat); margin: 10px 0; }
.laden { color: var(--text-muted); }
.scrollwrap { overflow-x: auto; }
.subkop { font-size: var(--letter-gewoon); font-weight: 600; margin: 18px 0 10px; }
.legenda { display: flex; flex-wrap: wrap; gap: 16px; font-size: var(--letter-klein); color: var(--text-muted); margin: 6px 0 8px; }
.punt { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; vertical-align: -1px; }
.punt.eigen { background: var(--accent); }
.punt.buur { background: var(--text-muted); opacity: .55; }
.streep { display: inline-block; width: 2px; height: 12px; background: var(--text); margin-right: 6px; vertical-align: -2px; }
.strip { display: block; width: 100%; max-width: 820px; min-width: 560px; height: auto; margin-bottom: 12px; }
.strip .as { fill: var(--text-muted); font-size: var(--letter-klein); font-variant-numeric: tabular-nums; }
.strip .label { fill: var(--text); font-size: var(--letter-klein); }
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
.signaal { display: inline-block; font-size: var(--letter-klein); font-weight: 600; padding: 1px 8px; border-radius: 99px; border: 1px solid currentColor; }
/* Neutraal: een verschil met de buren is geen oordeel. Rood en groen zouden
   "lager = goed" suggereren, en dat zegt dit blok juist niet. */
.sig-buiten { color: var(--accent-contrast); background: var(--accent); border-color: var(--accent); }
.sig-afwijkend { color: var(--accent); }
.sig-wisselend { color: var(--text-muted); border-style: dashed; }
.sig-binnen { color: var(--text-muted); border-color: transparent; }
.dekking-noot { font-size: var(--letter-klein); color: var(--text-muted); }
.code { font-variant-numeric: tabular-nums; color: var(--text-muted); margin-right: 4px; }
.detail { border-top: 1px solid var(--border); margin-top: 16px; padding-top: 4px; }
.totaal td { font-weight: 600; border-top: 2px solid var(--border-sterk); }
.verspreid { font-size: var(--letter-gewoon); max-width: var(--maat); margin: 0 0 10px; padding: 8px 12px; border-left: 3px solid var(--accent); background: color-mix(in srgb, var(--accent) 6%, transparent); }
.soorten { margin-top: 10px; font-size: var(--letter-klein); }
.soorten summary { cursor: pointer; color: var(--text-muted); }
.soorten dl { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; margin: 8px 0 0; }
.soorten dt { font-weight: 600; }
.soorten dd { margin: 0; color: var(--text-muted); }
@media (max-width: 600px) { .soorten dl { grid-template-columns: 1fr; } }
</style>
