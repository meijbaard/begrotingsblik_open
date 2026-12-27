<script setup lang="ts">
// Opvang: regelingen & geld. De enige pagina van deze sectie die naar de eigen
// cijfers van de gemeente kijkt in plaats van naar een rijkspublicatie.
//
// Ze plakt bestaande gegevens aan elkaar en voegt geen nieuwe bron toe: de
// specifieke uitkeringen met thema 'nieuwkomers' uit financien.json, de
// bestemmingsreserves uit reserves.json waarvan de naam of het doel over
// opvang gaat, en de rijksregelingen uit de beleidstijdlijn van deze sectie. Voor Woudenberg
// levert dat het beeld dat in de P&C-stukken verspreid staat: ruim €21 miljoen
// rijksbijdrage sinds 2022, een reserve die de afloop van die vergoedingen
// moet dempen, en een regeling die per 2027 van karakter verandert.
//
// Elk blok valt zelfstandig weg als de gemeente die gegevens niet heeft. De
// pagina blijft dan staan met wat er wél is; een gemeente zonder uitgewerkte
// SPUK-lijst hoort geen lege kaart te zien.
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, laadReserves, type FinData, type Reserves } from '@/lib/findata';
import { laadOpvangBeleid, type BeleidData, type BeleidItem } from '@/lib/opvang';
import { bedragEuro, bedragK, bedragLeesbaar, bedragLeesbaarEuro } from '@/lib/bedrag';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Tijdlijn from '@/components/Tijdlijn.vue';
import Begrip from '@/components/Begrip.vue';

const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const reserves = ref<Reserves | null>(null);
const beleid = ref<BeleidData | null>(null);
const fout = ref('');

/** Waar het over opvang en nieuwkomers gaat, voor de gegevens die géén
 *  thema-veld hebben: de reserves.
 *
 *  De ankers zijn er na een echte misser. Zonder woordgrens matcht 'opvang'
 *  ook in 'kinderopvangtoeslagaffaire' en 'inburger' in
 *  'bijzondere bijstand/inburgering voor gedupeerden'; het dossier
 *  'Jeugd & gezin' kwam zo op deze pagina terecht met de toeslagenregelingen
 *  erbij. Vandaar: opvang, asiel en inburgering alleen aan het begin van een
 *  woord, en de samenstellingen die wél meedoen erbij genoemd. */
const RAAKT_OPVANG =
  /ontheemd|oekra|\bopvang|noodopvang|asielopvang|nieuwkom|\binburger|vluchteling|statushouder|\basiel/i;
/** En wat er ondanks die ankers toch in glipt. Bewust een aparte lijst: zo is
 *  te zien welke uitzonderingen er zijn in plaats van dat ze in een lange
 *  reguliere expressie verstopt zitten. */
const NIET_OPVANG = /kinderopvang|toeslag|gedupeerde/i;
const gaatOverOpvang = (tekst: string) =>
  RAAKT_OPVANG.test(tekst) && !NIET_OPVANG.test(tekst);

interface SpukRij {
  code: string; naam: string; doel?: string; thema?: string; looptijd?: string;
  rijksbijdrage?: number | null; besteed?: number | null; cumulatief?: number | null;
  jaren?: Record<string, number> | null; eind?: string; noot?: string;
}

/** De uitkeringen die over nieuwkomers gaan.
 *
 *  Eerste keus is het thema-veld: dat is met de hand gecureerd en zegt
 *  precies wat we willen weten. Alleen als geen enkele uitkering van deze
 *  gemeente een thema draagt, valt de selectie terug op de tekst — en dan met
 *  de uitzonderingen hierboven, want de toeslagenregelingen dragen het woord
 *  kinderopvang en inburgering in hun doelomschrijving. */
const spuks = computed<SpukRij[]>(() => {
  const alle = (data.value?.fin.SPUK_DATA ?? []) as SpukRij[];
  if (alle.some((r) => r.thema)) return alle.filter((r) => r.thema === 'nieuwkomers');
  return alle.filter((r) => gaatOverOpvang(`${r.naam} ${r.doel ?? ''}`));
});

/** Alle jaren die in de gevonden uitkeringen voorkomen, oplopend. */
const spukJaren = computed(() => {
  const jaren = new Set<string>();
  for (const r of spuks.value) for (const j of Object.keys(r.jaren ?? {})) jaren.add(j);
  return [...jaren].sort();
});

const spukTotaalPerJaar = computed(() => spukJaren.value.map((j) => ({
  jaar: j,
  bedrag: spuks.value.reduce((som, r) => som + (r.jaren?.[j] ?? 0), 0),
})));

const spukCumulatief = computed(() =>
  spuks.value.reduce((som, r) => som + (r.cumulatief ?? 0), 0));

const opvangReserves = computed(() =>
  (reserves.value?.bestemmingsreserves ?? [])
    .filter((r) => gaatOverOpvang(`${r.naam} ${r.doel ?? ''}`)));

/** Het laatste jaar waarvoor een reserve een stand heeft. */
const laatsteReserveJaar = (jaren: Record<string, unknown>) =>
  Object.keys(jaren).sort().at(-1) ?? '';

/** De regelingen uit de tijdlijn: alleen wat over geld gaat. De besluiten over
 *  aantallen staan op de pagina Asielopvang. */
const GELD = /faciliteitenbesluit|decentralisatie|regeling|bekostiging|dfr|financier/i;
const regelingen = computed<BeleidItem[]>(() =>
  (beleid.value?.items ?? [])
    .filter((i) => GELD.test(`${i.titel} ${i.samenvatting}`))
    .sort((a, b) => a.datum.localeCompare(b.datum)));

// Het antwoord bovenaan: wat er binnenkwam, wat er in
// reserve staat, en wat er in 2027 verandert. Dat laatste stond onderaan in
// een uitklapper, terwijl het de begroting van volgend jaar raakt.
const kernzin = computed(() => {
  const naam = gemeente.huidige?.naam ?? 'De gemeente';
  const delen: string[] = [];
  if (spukCumulatief.value) {
    const eerste = spukJaren.value[0];
    delen.push(`${naam} ontving${eerste ? ` sinds ${eerste}` : ''} ${bedragLeesbaarEuro(spukCumulatief.value)} aan specifieke uitkeringen voor nieuwkomers.`);
  }
  const standen = opvangReserves.value
    .map((r) => { const j = laatsteReserveJaar(r.jaren); return { j, eind: r.jaren[j]?.eind }; })
    .filter((x) => x.j && x.eind != null);
  if (standen.length) {
    const jaar = standen.map((x) => x.j).sort().at(-1)!;
    const som = standen.filter((x) => x.j === jaar).reduce((t, x) => t + (x.eind ?? 0), 0);
    delen.push(`In ${standen.length === 1 ? 'de reserve' : 'de reserves'} rond opvang stond eind ${jaar} ${bedragLeesbaar(som)}.`);
  }
  delen.push('Vanaf 2027 vergoedt het rijk de werkelijke kosten in plaats van een bedrag per bezette plek; een overschot zoals onder de oude regeling ontstaat dan niet meer.');
  return delen.join(' ');
});

const ietsTeZien = computed(() =>
  spuks.value.length || opvangReserves.value.length);

async function laad() {
  try {
    data.value = await laadFinData(gemeente.actief);
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
  // Allebei zijn aanvullingen: ontbreken ze, dan valt hun blok weg en
  // blijft de rest van de pagina staan.
  const [res, bel] = await Promise.all([
    laadReserves(gemeente.actief).catch(() => null),
    laadOpvangBeleid(gemeente.actief).catch(() => null),
  ]);
  reserves.value = res;
  beleid.value = bel;
}
laad();
// Wisselt de gemeente zonder herladen dan hoort de
// tijdlijn opnieuw gefilterd te worden: anders bleef het filter van de vorige
// gemeente staan, en daarmee haar besluiten.
watch(() => gemeente.actief, async (slug) => {
  beleid.value = await laadOpvangBeleid(slug).catch(() => null);
});
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Opvang: regelingen &amp; geld — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      Wat de opvang van nieuwkomers de gemeente oplevert en kost, en welke regelingen dat bepalen
    </p>

    <PaginaUitleg>
      De andere pagina's van deze sectie tellen mensen en plaatsen; deze gaat over geld. Alles hier
      komt uit de cijfers van de gemeente: de specifieke uitkeringen en de bestemmingsreserves. Bij elkaar geeft dat het beeld dat in de begroting en de
      jaarstukken over meerdere programma's verspreid staat. Let bij het lezen op één ding: de
      rijksbijdrage voor Oekraïense ontheemden is een <strong>vergoeding van kosten</strong>, geen
      opbrengst. Een positief saldo betekent dat er minder is uitgegeven dan vergoed, en dat geld
      hoort bij de opvang te blijven.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <template v-else-if="data">
      <p v-if="ietsTeZien" class="kernzin">{{ kernzin }}</p>
      <Terugval v-if="!ietsTeZien" soort="ontbreekt">
        Voor {{ gemeente.huidige?.naam }} zijn nog geen uitkeringen of reserves rond opvang
        vastgelegd. Die komen uit de cijfers van deze gemeente (specifieke uitkeringen en de staat
        van reserves); zodra daar een regeling of reserve over opvang
        in staat, verschijnt ze hier.
      </Terugval>

      <div v-if="spuks.length" class="card blok">
        <div class="blok-kop">
          <h3>Specifieke uitkeringen voor nieuwkomers</h3>
          <span v-if="spukCumulatief" class="badge badge-blue">
            {{ bedragEuro(spukCumulatief) }} cumulatief
          </span>
        </div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Regeling</th>
                <th v-for="j in spukJaren" :key="j" class="num">{{ j }}</th>
                <th class="num">Cumulatief</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in spuks" :key="r.code">
                <td :title="`Code ${r.code}`">
                  {{ r.naam }}
                  <span v-if="r.looptijd" class="sub">{{ r.looptijd }}</span>
                </td>
                <td v-for="j in spukJaren" :key="j" class="num">
                  {{ r.jaren?.[j] ? bedragEuro(r.jaren[j]) : '—' }}
                </td>
                <td class="num">{{ r.cumulatief ? bedragEuro(r.cumulatief) : '—' }}</td>
              </tr>
            </tbody>
            <tfoot v-if="spuks.length > 1">
              <tr>
                <th>Totaal</th>
                <th v-for="t in spukTotaalPerJaar" :key="t.jaar" class="num">
                  {{ t.bedrag ? bedragEuro(t.bedrag) : '—' }}
                </th>
                <th class="num">{{ spukCumulatief ? bedragEuro(spukCumulatief) : '—' }}</th>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="voet">
          Bedragen zoals ze in de jaarstukken en de SiSa-bijlage van deze gemeente staan. Het volledige
          overzicht van alle uitkeringen staat op <em>SPUK's &amp; uitkeringen</em>; hier staat
          alleen wat over opvang en inburgering gaat.
        </p>
      </div>

      <div v-if="opvangReserves.length" class="card blok">
        <div class="blok-kop"><h3>Reserves rond opvang</h3></div>
        <div v-for="r in opvangReserves" :key="r.id" class="reserve">
          <h4>{{ r.naam }}</h4>
          <p v-if="r.doel">{{ r.doel }}</p>
          <div class="tabel-wrap">
            <table class="tabel">
              <thead>
                <tr>
                  <th>Jaar</th>
                  <th class="num">Beginstand</th>
                  <th class="num">Storting</th>
                  <th class="num">Onttrekking</th>
                  <th class="num">Eindstand</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(j, jaar) in r.jaren" :key="jaar"
                    :class="{ eigen: jaar === laatsteReserveJaar(r.jaren) }">
                  <td>{{ jaar }}</td>
                  <td class="num">{{ j.begin == null ? '—' : bedragK(j.begin) }}</td>
                  <td class="num">{{ j.storting ? bedragK(j.storting) : '—' }}</td>
                  <td class="num">{{ j.onttrekking ? bedragK(j.onttrekking) : '—' }}</td>
                  <td class="num">{{ j.eind == null ? '—' : bedragK(j.eind) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-if="r.let_op" class="letop">{{ r.let_op }}</p>
        </div>
        <p class="voet">
          Bedragen × € 1.000, zoals in de jaarstukken. Het volledige verloop van alle reserves staat
          op <em>Reserves &amp; voorzieningen</em>.
        </p>
      </div>

      <div v-if="regelingen.length" class="card blok">
        <div class="blok-kop"><h3>Welke regelingen dit bepalen</h3></div>
        <Tijdlijn :items="regelingen" oudste-eerst />
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>

        <Toelichting kop="Een rijksvergoeding is geen opbrengst">
          <p>
            De <Begrip sleutel="booo" map="opvang">bekostigingsregeling</Begrip> vergoedt de kosten
            van opvangplekken met een normbedrag per bezette plek. Valt de vergoeding hoger uit dan
            de kosten, dan levert dat in de jaarrekening een positief saldo op — maar het is geen
            geld dat de gemeente heeft verdiend. Provincies wijzen gemeenten er daarom op die baten
            en lasten apart te verantwoorden en het overschot niet als vrije ruimte te behandelen.
          </p>
          <p>
            Dat is ook de reden dat er vaak een bestemmingsreserve tegenover staat: als de opvang
            stopt en de vergoeding wegvalt, blijven er kosten door lopen die uit die reserve gedekt
            moeten worden.
          </p>
        </Toelichting>

        <Toelichting kop="Wat verandert er in 2027?">
          <p>
            Vanaf 1 juli 2026 geldt de
            <Begrip sleutel="dfr" map="opvang">doelgroepflexibele regeling</Begrip>, en per
            1 januari 2027 is die verplicht. De oude bekostigingsregeling voor ontheemden loopt tot
            en met 31 december 2026 door.
          </p>
          <p>
            Voor de begroting is dat een verandering van karakter, niet alleen van naam. Waar nu een
            normbedrag per bezette plek binnenkomt, vergoedt het rijk straks op aanvraag de
            werkelijke kosten van investering en beheer, meerjarig. Een overschot zoals dat op de
            oude regeling ontstond, past niet meer in die systematiek — en één locatie mag dan voor
            meerdere doelgroepen worden gebruikt.
          </p>
        </Toelichting>

        <Toelichting kop="Waarom staat hier geen totaalbedrag voor de hele sectie">
          <p>
            Omdat de drie populaties uit drie regelingen betaald worden en er geen som bestaat die
            iets beschrijft. De opvang van ontheemden loopt via een declaratieregeling, de opvang van
            asielzoekers via het COA met een
            <Begrip sleutel="decentralisatie_uitkering" map="opvang">decentralisatie-uitkering</Begrip>
            voor de gemeente die de locatie heeft, en de huisvesting van vergunninghouders zit
            grotendeels in de gewone gemeentelijke taken.
          </p>
          <p>
            Wat er wel staat, is per regeling nagerekend en herleidbaar tot de jaarstukken.
          </p>
        </Toelichting>

        <Toelichting kop="De cijfers achter de begrotingsregels">
          <p>
            In de P&amp;C-stukken van deze gemeente staan de bedragen onder eigen namen. Zoek in die stukken op <em>Opvang Oekraïne (uitvoeringskosten)</em>,
            <em>Opvang Oekraïne (rijksbijdrage)</em>, <em>eigen bijdrage Oekraïners</em> en
            <em>Inburgering (Wet 2021)</em>; dat zijn de regels waarmee de begroting en de
            jaarstukken deze geldstroom benoemen.
          </p>
        </Toelichting>
      </div>

      <p class="bron">
        Jaarstukken en SiSa-bijlage van {{ gemeente.huidige?.naam }}
        <template v-if="reserves?.bron"> · {{ reserves.bron }}</template>
        <template v-if="beleid"> · beleidstijdlijn: {{ beleid.metadata.bron }}</template>
      </p>
    </template>

    <p v-else-if="!fout" class="leeg">Laden…</p>
  </div>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 10px; margin-bottom: 10px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.sub { font-size: var(--letter-klein); color: var(--text-muted); margin-left: 8px; }
.reserve { margin-bottom: 18px; }
.reserve h4 { font-size: var(--letter-gewoon); font-weight: 600; margin-bottom: 4px; }
.reserve p { font-size: var(--letter-gewoon); color: var(--text-muted); max-width: var(--maat); margin-bottom: 8px; }
.letop { color: var(--orange); }
.tabel tr.eigen td { font-weight: 600; }
.tabel tfoot th { font-size: var(--letter-gewoon); font-weight: 500; padding: 6px 8px; border-top: 1px solid var(--border); text-align: left; }
.tabel tfoot th.num { text-align: right; font-variant-numeric: tabular-nums; }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 8px; max-width: var(--maat); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
