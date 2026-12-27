<script setup lang="ts">
// Reserves & voorzieningen: de vermogenskant van de balans. De rest van het
// dashboard gaat over de exploitatie — wat er in een jaar binnenkomt en
// uitgaat. Dit gaat over wat eronder ligt: hoeveel buffer er is, waar die
// voor bestemd is, en welke verplichtingen er al vastliggen.
//
// De pagina werkt in lagen, want de data groeit per gemeente aan:
//   1. RESERVE_DATA in financien.json — verloop algemene reserve plus één
//      totaal bestemmingsreserves. Aanwezig bij zes gemeenten.
//   2. WEERSTAND in financien.json — benodigd tegen beschikbaar. Vijf
//      gemeenten, en tot nu toe door geen enkele pagina getoond.
//   3. reserves.json — het detail per bestemmingsreserve en de
//      voorzieningen. Moet uit de staat van reserves in de jaarstukken
//      komen; zolang dat niet is overgenomen zegt de pagina dat, in plaats
//      van een leeg blok te tonen.
//
// Het onderscheid dat deze pagina moet maken: een reserve is eigen vermogen
// dat de raad kan herbestemmen, een voorziening is vreemd vermogen voor een
// verplichting die al vaststaat. Daarom aparte blokken, aparte woorden
// (storting/onttrekking tegenover toevoeging/aanwending) en nergens een
// optelling over de twee heen.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import {
  laadFinData, laadReserves, weerstandReeks, signaal, kengetalTekst, laatsteWaarde,
  type FinData, type Reserves, type Voorziening,
  type VoorzieningCategorie,
} from '@/lib/findata';
import { bedragK, bedragLeesbaar } from '@/lib/bedrag';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();

const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const detail = ref<Reserves | null>(null);
const fout = ref('');
// Apart van `fout`: het detail is optioneel, dus een probleem daarmee mag de
// rest van de pagina niet wegnemen — maar het moet wél te zien zijn.
const detailFout = ref('');
const fmtK = bedragK;
const kleur = (n: string) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

// ── Laag 1: de samenvatting uit financien.json ────────────────────────────
const samenvatting = computed(() => data.value?.fin.RESERVE_DATA ?? null);
const jaren = computed(() => Object.keys(samenvatting.value?.jaren ?? {}).sort());
const laatsteRealisatie = computed(() =>
  jaren.value.filter((j) => samenvatting.value!.jaren[j].soort !== 'raming').at(-1));
const heeftBestemming = computed(() =>
  jaren.value.some((j) => samenvatting.value!.jaren[j].bestemmingsreserves != null));

// Het laatste gerealiseerde jaar draagt de kerncijfers: een raming als
// kopcijfer zetten suggereert een stand die er nog niet is.
const peiljaar = computed(() => laatsteRealisatie.value ?? jaren.value.at(-1));
const stand = computed(() => (peiljaar.value ? samenvatting.value!.jaren[peiljaar.value] : null));

// ── Laag 2: weerstandsvermogen ────────────────────────────────────────────
// Twee bronnen, en de uitgewerkte gaat voor: reserves.json draagt een echte
// jaarreeks, WEERSTAND heeft het jaar in de veldnaam staan.
const weerstand = computed(() => {
  const uit = detail.value?.weerstand?.jaren;
  if (uit && Object.keys(uit).length) return uit;
  return weerstandReeks(data.value?.fin.WEERSTAND);
});
const weerstandJaar = computed(() => Object.keys(weerstand.value).sort().at(-1) ?? null);
const ratio = computed(() => {
  const j = weerstandJaar.value;
  if (!j) return null;
  const { benodigd, beschikbaar } = weerstand.value[j];
  return benodigd ? beschikbaar / benodigd : null;
});
const streef = computed(() =>
  detail.value?.weerstand?.streef ?? (data.value?.fin.WEERSTAND?.streef as number | undefined) ?? null);
const weerstandNoot = computed(() =>
  detail.value?.weerstand?.noot ?? (data.value?.fin.WEERSTAND?.noot as string | undefined) ?? '');
// Onder de streefwaarde is een signaal, ruim eronder een probleem. Zonder
// eigen streefwaarde geen oordeel: 1,0 is voor de ene gemeente ruim en voor
// de andere krap, en die keuze is aan de raad.
const ratioSignaal = computed(() => {
  if (ratio.value == null || streef.value == null) return '';
  return signaal({ richting: 'hoog', grens: [streef.value, streef.value * 0.8] }, ratio.value);
});

// ── Kengetallen die over het vermogen gaan ────────────────────────────────
// Solvabiliteit en schuldquote zijn balanscijfers, dus ze horen hier en niet
// alleen op Begroting & Rekening. Ze zijn overgenomen uit de jaarstukken en
// niet uit eigen data herleid — de balans zelf zit niet in dit dashboard.
const VERMOGEN_KENGETALLEN = ['solvabiliteit', 'schuldquote'];
const kengetallen = computed(() =>
  (data.value?.fin.KENGETALLEN ?? []).filter((k) => VERMOGEN_KENGETALLEN.includes(k.id)));
// Hoogstens drie kerncijfers bovenaan: algemene
// reserve, weerstandsratio en solvabiliteit. De bestemmingsreserves en de
// schuldquote staan eronder in een uitklapper — gekozen, niet weggelaten.
const solvabiliteit = computed(() => kengetallen.value.find((k) => k.id === 'solvabiliteit') ?? null);
const schuldquote = computed(() => kengetallen.value.find((k) => k.id === 'schuldquote') ?? null);
const heeftMeer = computed(() => stand.value?.bestemmingsreserves != null || !!schuldquote.value);
/** Realisatie gaat vóór raming, ook al ligt de raming verder in de tijd. De
 *  twee reeksen mengen levert anders een kopcijfer op dat als vastgestelde
 *  stand leest terwijl het een doorrekening is — en juist bij solvabiliteit
 *  en schuldquote loopt de raming ver vooruit op de laatste jaarrekening.
 *  Is er alleen een raming, dan staat dat er met zoveel woorden bij. */
const kengetalStand = (k: { realisatie?: Record<string, number>; raming?: Record<string, number> }) => {
  const echt = laatsteWaarde(k.realisatie);
  if (echt) return { ...echt, raming: false };
  const raming = laatsteWaarde(k.raming);
  return raming ? { ...raming, raming: true } : null;
};

// ── Laag 3: het detail uit reserves.json ──────────────────────────────────
const bestemmingsreserves = computed(() => detail.value?.bestemmingsreserves ?? []);
// Een kolom die bij géén enkele reserve gevuld is, kost breedte en zegt niets
// — dan drukt hij de bedragen kapot in plaats van iets toe te voegen. Soort en
// eindjaar staan lang niet in elke staat van reserves.
const toontSoort = computed(() => bestemmingsreserves.value.some((r) => r.soort));
const toontEindjaar = computed(() => bestemmingsreserves.value.some((r) => r.eindjaar != null));
const voorzieningen = computed(() => detail.value?.voorzieningen ?? []);

const CATEGORIE_LABEL: Record<VoorzieningCategorie, string> = {
  verplichtingen: 'Verplichtingen en verliezen',
  risicos: "Bestaande risico's",
  egalisatie: 'Onderhoudsegalisatie',
  vervanging: 'Vervangingsinvesteringen met heffing',
  derden: 'Van derden verkregen middelen',
  onbekend: 'Niet ingedeeld in de jaarstukken',
};
const CATEGORIE_BBV: Record<VoorzieningCategorie, string> = {
  verplichtingen: 'art. 44 lid 1a',
  risicos: 'art. 44 lid 1b',
  egalisatie: 'art. 44 lid 1c',
  vervanging: 'art. 44 lid 1d',
  derden: 'art. 44 lid 2',
  onbekend: '',
};
const VOLGORDE: VoorzieningCategorie[] =
  ['verplichtingen', 'risicos', 'egalisatie', 'vervanging', 'derden', 'onbekend'];

const perCategorie = computed(() => VOLGORDE
  .map((c) => ({ categorie: c, items: voorzieningen.value.filter((v) => v.categorie === c) }))
  .filter((g) => g.items.length));

/** De laatste stand van een reserve of voorziening, plus het jaar erbij —
 *  zonder jaar is een bedrag hier betekenisloos. */
function laatsteStand(item: { jaren: Record<string, { eind: number; soort?: string }> }) {
  const j = Object.keys(item.jaren).sort().at(-1);
  return j ? { jaar: j, ...item.jaren[j] } : null;
}
const sorteerOpStand = <T extends { jaren: Record<string, { eind: number; soort?: string }> }>(lijst: T[]) =>
  [...lijst].sort((a, b) => (laatsteStand(b)?.eind ?? 0) - (laatsteStand(a)?.eind ?? 0));

/** Een beheerplan dat niet meer actueel is, is een BBV-bevinding: de
 *  onderhoudsvoorziening steunt dan op een onderbouwing die verlopen is. */
const verlopenBeheerplan = (v: Voorziening) =>
  v.beheerplan_actueel_tm != null && peiljaar.value != null
  && v.beheerplan_actueel_tm < Number(peiljaar.value);

// ── Grafieken ─────────────────────────────────────────────────────────────
const reserveCanvas = ref<HTMLCanvasElement>();
const voorzieningCanvas = ref<HTMLCanvasElement>();

function teken() {
  wis();

  if (reserveCanvas.value && samenvatting.value && jaren.value.length) {
    const rij = (j: string) => samenvatting.value!.jaren[j];
    // Eén doorlopende lijn; de raming krijgt streepjes via segment-styling,
    // zodat de reeks niet op het overgangsjaar breekt. Zelfde afspraak als
    // op Meerjarenperspectief, waar dezelfde reeks staat.
    maak(reserveCanvas.value, {
      type: 'line',
      data: {
        labels: jaren.value,
        datasets: [
          {
            label: 'Algemene reserve (stand ultimo)',
            data: jaren.value.map((j) => rij(j).eind),
            borderColor: kleur('--serie-1'),
            backgroundColor: kleur('--serie-1') + '22',
            fill: true, tension: 0.25, pointRadius: 3,
            segment: {
              borderDash: (ctx) => (laatsteRealisatie.value
                && jaren.value[ctx.p0DataIndex] >= laatsteRealisatie.value ? [5, 4] : undefined),
            },
          },
          ...(heeftBestemming.value ? [{
            label: 'Bestemmingsreserves (totaal)',
            data: jaren.value.map((j) => rij(j).bestemmingsreserves ?? null),
            borderColor: kleur('--serie-4'),
            borderWidth: 1.5, pointRadius: 0, fill: false, tension: 0.25,
          }] : []),
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: true, position: 'bottom' } },
        scales: { y: { ticks: { callback: (v) => fmtK(Number(v)) } } },
      },
    });
  }

  if (voorzieningCanvas.value && perCategorie.value.length) {
    // Gestapeld per categorie: het gaat om de verhouding tussen de soorten
    // verplichting, niet om de omvang van een losse voorziening.
    const alleJaren = [...new Set(voorzieningen.value.flatMap((v) => Object.keys(v.jaren)))].sort();
    maak(voorzieningCanvas.value, {
      type: 'bar',
      data: {
        labels: alleJaren,
        datasets: perCategorie.value.map((g, i) => ({
          label: CATEGORIE_LABEL[g.categorie],
          data: alleJaren.map((j) => g.items.reduce((s, v) => s + (v.jaren[j]?.eind ?? 0), 0)),
          backgroundColor: kleur(`--serie-${(i % 8) + 1}`) + 'b3',
        })),
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: true, position: 'bottom' } },
        scales: {
          x: { stacked: true },
          y: { stacked: true, ticks: { callback: (v) => fmtK(Number(v)) } },
        },
      },
    });
  }
}

async function laad() {
  if (!gemeente.actief) return;
  fout.value = ''; detailFout.value = ''; data.value = null; detail.value = null;
  try {
    const [fin, res] = await Promise.all([
      laadFinData(gemeente.actief),
      // Ontbreken is de normale toestand en geen fout — laadReserves geeft
      // dan null. Een bestand dat er wél is maar niet leesbaar is, is dat
      // wél: dat mag niet als "nog niet overgenomen" op het scherm komen,
      // want dan blijft een stukgelopen bestand jaren onopgemerkt.
      laadReserves(gemeente.actief).catch((e) => {
        detailFout.value = e instanceof Error ? e.message : String(e);
        return null;
      }),
    ]);
    data.value = fin;
    detail.value = res;
    requestAnimationFrame(teken);
  } catch (e) { fout.value = e instanceof Error ? e.message : String(e); }
}
watch(() => gemeente.actief, laad, { immediate: true });

const heeftIets = computed(() =>
  !!samenvatting.value || !!detail.value || Object.keys(weerstand.value).length > 0);
</script>

<template>
  <div>
    <h1 class="section-title">Reserves &amp; voorzieningen — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Het vermogen onder de begroting: buffer, bestemming en vastliggende verplichtingen</p>

    <PaginaUitleg>
      Deze pagina gaat over de <strong>vermogenskant</strong>, waar de rest van het dashboard over de
      exploitatie gaat. Het verschil dat hier telt: een <strong>reserve</strong> is eigen vermogen —
      geld dat van de gemeente is en dat de raad kan herbestemmen, ook als er al een bestemming aan
      hangt. Een <strong>voorziening</strong> is vreemd vermogen: geld dat is gereserveerd voor een
      verplichting die al vaststaat, en waar de raad niet vrij over gaat. Ze staan daarom in aparte
      blokken en worden nergens bij elkaar opgeteld. De bedragen zijn × €1.000, en realisatie
      (jaarstukken) is doorgetrokken waar raming gestreept is — dezelfde afspraak als elders.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <Terugval v-else-if="detailFout" soort="fout" badge="Detail onleesbaar">
      De staat van reserves en voorzieningen voor {{ gemeente.actief }} is er wel, maar niet te
      lezen: {{ detailFout }}. Hieronder staat wat er zonder die staat bekend is; het detail per
      bestemmingsreserve en de voorzieningen ontbreken tot de staat opnieuw is ingelezen.
    </Terugval>

    <Terugval v-else-if="data && !heeftIets" soort="ontbreekt">
      Voor {{ data.manifest.naam }} is de vermogenskant nog niet overgenomen. Nodig is het
      verloopoverzicht van de reserves uit de jaarstukken (<code>RESERVE_DATA</code>), en voor het
      detail per bestemmingsreserve en de voorzieningen de staat van reserves en voorzieningen.
    </Terugval>

    <template v-else-if="data">
      <!-- 1. Kerncijfers: hoogstens drie -->
      <div class="kpi-rij">
        <div v-if="stand" class="card kpi">
          <span class="kpi-label">Algemene reserve</span>
          <strong class="kpi-waarde">{{ bedragLeesbaar(stand.eind) }}</strong>
          <span class="kpi-noot">stand ultimo {{ peiljaar }}<template v-if="stand.soort === 'raming'"> · raming</template></span>
        </div>
        <div v-if="ratio != null" class="card kpi">
          <span class="kpi-label">Weerstandsratio</span>
          <strong class="kpi-waarde" :class="ratioSignaal">{{ ratio.toFixed(2) }}</strong>
          <span class="kpi-noot">
            {{ weerstandJaar }}<template v-if="streef != null"> · streefwaarde {{ streef.toFixed(1) }}</template>
          </span>
        </div>
        <div v-if="solvabiliteit" class="card kpi">
          <span class="kpi-label">{{ solvabiliteit.naam || solvabiliteit.label }}</span>
          <strong class="kpi-waarde" :class="signaal(solvabiliteit, kengetalStand(solvabiliteit)?.waarde)">
            {{ kengetalTekst(kengetalStand(solvabiliteit)?.waarde) }}<span class="eenheid">{{ solvabiliteit.eenheid }}</span>
          </strong>
          <span class="kpi-noot">
            {{ kengetalStand(solvabiliteit)?.jaar }}<template v-if="kengetalStand(solvabiliteit)?.raming"> · raming</template>
          </span>
        </div>
      </div>
      <details v-if="heeftMeer" class="meer">
        <summary>Meer kerncijfers</summary>
        <dl class="meer-lijst">
          <div v-if="stand?.bestemmingsreserves != null">
            <dt>Bestemmingsreserves</dt>
            <dd>{{ bedragLeesbaar(stand.bestemmingsreserves) }} <span class="kpi-noot">totaal ultimo {{ peiljaar }}</span></dd>
          </div>
          <div v-if="schuldquote">
            <dt>{{ schuldquote.naam || schuldquote.label }}</dt>
            <dd :class="signaal(schuldquote, kengetalStand(schuldquote)?.waarde)">
              {{ kengetalTekst(kengetalStand(schuldquote)?.waarde) }}<span class="eenheid">{{ schuldquote.eenheid }}</span>
              <span class="kpi-noot">{{ kengetalStand(schuldquote)?.jaar }}<template v-if="kengetalStand(schuldquote)?.raming"> · raming</template></span>
            </dd>
          </div>
        </dl>
      </details>

      <!-- 2. Weerstandsvermogen -->
      <div v-if="weerstandJaar" class="card blok">
        <div class="blok-kop"><h3>Weerstandsvermogen</h3></div>
        <div class="tabel-wrap"><table class="tabel">
          <thead>
            <tr><th>Jaar</th><th class="num">Benodigd</th><th class="num">Beschikbaar</th><th class="num">Ratio</th></tr>
          </thead>
          <tbody>
            <tr v-for="j in Object.keys(weerstand).sort()" :key="j">
              <td>{{ j }}</td>
              <td class="num">{{ fmtK(weerstand[j].benodigd) }}</td>
              <td class="num">{{ fmtK(weerstand[j].beschikbaar) }}</td>
              <td class="num">{{ weerstand[j].benodigd ? (weerstand[j].beschikbaar / weerstand[j].benodigd).toFixed(2) : '–' }}</td>
            </tr>
          </tbody>
        </table></div>
        <p v-if="weerstandNoot" class="noot">{{ weerstandNoot }}</p>
        <Toelichting kop="Waarom staat hier geen oordeel bij de ratio?">
          <p>
            Er is geen landelijke norm voor de weerstandsratio, anders dan bij de vijf verplichte
            BBV-kengetallen. Wat genoeg is, bepaalt de raad in de nota weerstandsvermogen — voor de
            ene gemeente is 1,0 ruim, voor de andere krap. De kleur hierboven volgt daarom de
            <strong>eigen streefwaarde</strong> van deze gemeente; staat die er niet, dan staat er
            ook geen oordeel.
          </p>
        </Toelichting>
      </div>

      <!-- 3. Algemene reserve -->
      <div v-if="samenvatting && jaren.length" class="card blok">
        <div class="blok-kop"><h3>Algemene reserve</h3></div>
        <div class="grafiek"><canvas ref="reserveCanvas"></canvas></div>
        <div class="tabel-wrap"><table class="tabel">
          <thead>
            <tr>
              <th>Jaar</th><th class="num">Beginstand</th><th class="num">Stortingen</th>
              <th class="num">Onttrekkingen</th><th class="num">Stand ultimo</th><th>Bron</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="j in jaren" :key="j">
              <td>{{ j }}</td>
              <td class="num">{{ samenvatting.jaren[j].begin != null ? fmtK(samenvatting.jaren[j].begin!) : '–' }}</td>
              <td class="num">{{ samenvatting.jaren[j].storting != null ? fmtK(samenvatting.jaren[j].storting!) : '–' }}</td>
              <td class="num">{{ samenvatting.jaren[j].onttrekking != null ? fmtK(samenvatting.jaren[j].onttrekking!) : '–' }}</td>
              <td class="num"><strong>{{ fmtK(samenvatting.jaren[j].eind) }}</strong></td>
              <td><span class="badge">{{ samenvatting.jaren[j].soort === 'raming' ? 'raming' : 'jaarstukken' }}</span></td>
            </tr>
          </tbody>
        </table></div>
        <p v-if="samenvatting.let_op" class="noot let-op"><strong>Let op:</strong> {{ samenvatting.let_op }}</p>
        <dl v-if="samenvatting.punten?.length" class="punten">
          <template v-for="p in samenvatting.punten" :key="p.label">
            <dt>{{ p.label }}</dt><dd>{{ p.tekst }}</dd>
          </template>
        </dl>
      </div>

      <!-- 4. Bestemmingsreserves -->
      <div class="card blok">
        <div class="blok-kop"><h3>Bestemmingsreserves</h3></div>
        <div v-if="bestemmingsreserves.length" class="tabel-wrap"><table class="tabel">
          <thead>
            <tr>
              <th>Reserve</th><th>Waarvoor</th>
              <th v-if="toontSoort">Soort</th>
              <th class="num">Stand</th><th class="num">Mutatie</th>
              <th v-if="toontEindjaar">Tot</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in sorteerOpStand(bestemmingsreserves)" :key="r.id">
              <td><strong>{{ r.naam }}</strong></td>
              <td class="tekst">{{ r.doel || '–' }}</td>
              <td v-if="toontSoort"><span v-if="r.soort" class="badge">{{ r.soort }}</span></td>
              <td class="num">{{ laatsteStand(r) ? fmtK(laatsteStand(r)!.eind) : '–' }}</td>
              <td class="num">
                <template v-if="laatsteStand(r)">
                  {{ fmtK((r.jaren[laatsteStand(r)!.jaar].storting ?? 0) - (r.jaren[laatsteStand(r)!.jaar].onttrekking ?? 0)) }}
                </template>
                <template v-else>–</template>
              </td>
              <td v-if="toontEindjaar">{{ r.eindjaar ?? '–' }}</td>
            </tr>
          </tbody>
        </table></div>
        <Terugval v-else soort="ontbreekt"
                  :badge="stand?.bestemmingsreserves != null ? 'Alleen het totaal' : ''">
          <template v-if="stand?.bestemmingsreserves != null">
            Van {{ data.manifest.naam }} is wel het <strong>totaal</strong> aan bestemmingsreserves
            bekend ({{ bedragLeesbaar(stand.bestemmingsreserves) }} ultimo {{ peiljaar }}), maar nog niet welke
            reserves dat zijn en waar ze voor bedoeld zijn.
          </template>
          <template v-else>
            Voor {{ data.manifest.naam }} zijn de bestemmingsreserves nog niet overgenomen — ook het
            totaal niet.
          </template>
          Dat detail komt uit de <em>staat van reserves en voorzieningen</em> in de jaarstukken.
        </Terugval>
      </div>

      <!-- 5. Voorzieningen -->
      <div class="card blok">
        <div class="blok-kop"><h3>Voorzieningen</h3></div>
        <template v-if="perCategorie.length">
          <div class="grafiek"><canvas ref="voorzieningCanvas"></canvas></div>
          <div v-for="g in perCategorie" :key="g.categorie" class="categorie">
            <h4 class="categorie-kop">
              {{ CATEGORIE_LABEL[g.categorie] }}
              <span v-if="CATEGORIE_BBV[g.categorie]" class="tekst">· BBV {{ CATEGORIE_BBV[g.categorie] }}</span>
            </h4>
            <div class="tabel-wrap"><table class="tabel">
              <thead>
                <tr>
                  <th>Voorziening</th><th>Waarvoor</th>
                  <th class="num">Stand</th><th class="num">Toevoeging</th>
                  <th class="num">Aanwending</th><th>Onderbouwing</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="v in sorteerOpStand(g.items)" :key="v.id">
                  <td><strong>{{ v.naam }}</strong></td>
                  <td class="tekst">{{ v.doel || '–' }}</td>
                  <td class="num">{{ laatsteStand(v) ? fmtK(laatsteStand(v)!.eind) : '–' }}</td>
                  <td class="num">
                    {{ laatsteStand(v) ? fmtK(v.jaren[laatsteStand(v)!.jaar].toevoeging ?? 0) : '–' }}
                  </td>
                  <td class="num">
                    {{ laatsteStand(v) ? fmtK(v.jaren[laatsteStand(v)!.jaar].aanwending ?? 0) : '–' }}
                  </td>
                  <td>
                    <template v-if="v.beheerplan">
                      {{ v.beheerplan }}
                      <span v-if="verlopenBeheerplan(v)" class="badge badge-orange">verlopen</span>
                    </template>
                    <template v-else>–</template>
                  </td>
                </tr>
              </tbody>
            </table></div>
          </div>
          <Toelichting kop="Waarom staan voorzieningen naar BBV-categorie gegroepeerd?">
            <p>
              Artikel 44 van het BBV noemt limitatief waarvoor een voorziening gevormd mag worden.
              Die indeling is geen boekhoudkundige formaliteit: ze zegt hoe hard de verplichting is.
              Een onderhoudsegalisatie (lid 1c) vlakt kosten uit en steunt op een beheerplan — is
              dat verlopen, dan staat de voorziening op een onderbouwing die niet meer geldt, en dat
              is een terugkerende bevinding van de accountant. Middelen van derden (lid 2) zijn
              helemaal geen eigen geld: die moeten aan het doel worden besteed of terug.
            </p>
          </Toelichting>
        </template>
        <Terugval v-else soort="ontbreekt">
          Voorzieningen zijn voor {{ data.manifest.naam }} nog niet overgenomen. Ze staan in de
          <em>staat van reserves en voorzieningen</em> in de jaarstukken. Anders dan de reserves zijn
          ze nergens in dit dashboard samengevat, dus zonder dat document is hier niets te tonen —
          een schatting zou hier meer kwaad dan goed doen.
        </Terugval>
      </div>

      <!-- 6. Duiding uit reserves.json -->
      <div v-if="detail?.punten?.length || detail?.let_op" class="card blok">
        <div class="blok-kop"><h3>Duiding</h3></div>
        <dl v-if="detail.punten?.length" class="punten">
          <template v-for="p in detail.punten" :key="p.label">
            <dt>{{ p.label }}</dt><dd>{{ p.tekst }}</dd>
          </template>
        </dl>
        <p v-if="detail.let_op" class="noot let-op"><strong>Let op:</strong> {{ detail.let_op }}</p>
      </div>

      <p class="bron">
        {{ data.manifest.bron }}<template v-if="detail?.bron"> · reserves: {{ detail.bron }}</template>
      </p>
    </template>

    <p v-else>Laden…</p>
  </div>
</template>

<style scoped>
.kpi-rij { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 20px; }
.kpi { padding: 14px 16px; display: flex; flex-direction: column; gap: 4px; }
.kpi-label { font-size: var(--letter-klein); color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-kop); font-weight: 600; font-variant-numeric: tabular-nums; }
.kpi-noot { font-size: var(--letter-klein); color: var(--text-muted); }
.meer { margin: -8px 0 20px; font-size: var(--letter-gewoon); }
.meer summary { cursor: pointer; color: var(--text-muted); }
.meer-lijst { display: flex; flex-wrap: wrap; gap: 8px 32px; margin: 10px 0 0; }
.meer-lijst dt { font-size: var(--letter-klein); color: var(--text-muted); }
.meer-lijst dd { margin: 2px 0 0; font-size: var(--letter-basis); font-weight: 600; font-variant-numeric: tabular-nums; }
.meer-lijst .kpi-noot { font-weight: 400; margin-left: 4px; }
.grafiek { height: 280px; margin-bottom: 18px; }
/* Een verlooptabel heeft zes kolommen en past onder de 400px niet; hij
   scrollt dan in zijn eigen kader in plaats van de pagina mee te trekken. */
/* .blok en .eenheid staan niet in base.css; .tabel wél, en die draagt sinds
   de convergentie ook de kopstijl. Hier dus niets meer over tabellen. */
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center;
  gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.categorie { margin-top: 20px; }
.categorie-kop { font-size: var(--letter-gewoon); font-weight: 600; margin-bottom: 8px; }
.punten { margin-top: 14px; }
.punten dt { font-size: var(--letter-gewoon); font-weight: 600; margin-top: 10px; }
.punten dd { font-size: var(--letter-gewoon); color: var(--text-muted); margin: 2px 0 0; }
.noot { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 12px; }
.let-op { border-left: 2px solid var(--border-sterk); padding-left: 10px; }
.tekst { color: var(--text-muted); font-size: var(--letter-klein); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 18px; }
</style>
