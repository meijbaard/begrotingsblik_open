<script setup lang="ts">
// Trajecten & verwijzers: hoe jongeren in de jeugdhulp komen, hoe lang die
// duurt en hoe ze eindigt. Alleen jeugdhulp in natura: voor pgb telt het CBS
// geen trajecten.
//
// AANDELEN EN NIET ALLEEN AANTALLEN. Amersfoort heeft tien keer zoveel
// trajecten als Woudenberg; naast elkaar zeggen de aantallen niets. De
// vergelijkingen hieronder gaan daarom over aandelen binnen de eigen
// gemeente: welk deel komt via de huisarts, welk deel eindigt volgens plan.
//
// "GEEN VERWIJZER" is meestal hulp die het wijkteam zelf geeft. Of dat als
// traject geregistreerd wordt, verschilt per gemeente; een hoog aandeel is dus
// eerder een kenmerk van de inrichting dan van de jongeren.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { gebruikJeugdKeuze } from '@/lib/jeugdkeuze';
import {
  laadTrajecten, laadPeildatum, jaren, laatsteMet, aandeel, dagenNaarMaanden,
  NEDERLAND, STATUS_LABEL, OntbrekendeData,
  type TrajectData, type PeildatumData, type Verwijzer, type Periode,
} from '@/lib/jeugd';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import Begrip from '@/components/Begrip.vue';

const { maak, wis } = gebruikGrafieken();
const k = gebruikJeugdKeuze();
const { gemeente } = k;

const trajecten = ref<TrajectData | null>(null);
const peildatum = ref<PeildatumData | null>(null);
const ontbreekt = ref(false);
const fout = ref('');

const regioCode = computed(() => k.eigen.value?.jeugdregio ?? null);
const jaarPerioden = computed(() => jaren(trajecten.value?.metadata.perioden ?? []));
const jaar = computed<Periode | null>(() =>
  laatsteMet(jaarPerioden.value, k.code.value ? trajecten.value?.gebieden[k.code.value] : undefined,
    (c) => c.totaal.trajecten != null));

const cel = (code: string | null | undefined) =>
  (code && jaar.value ? trajecten.value?.gebieden[code]?.reeks[jaar.value.code] : undefined) ?? null;

const eigen = computed(() => cel(k.code.value));
const regio = computed(() => cel(regioCode.value));
const nl = computed(() => cel(NEDERLAND));
const regioNaam = computed(() => trajecten.value?.gebieden[regioCode.value ?? '']?.naam ?? 'Jeugdzorgregio');

// ── Verwijzers ────────────────────────────────────────────────────────────
const VERWIJZERS: { sleutel: Verwijzer; label: string }[] = [
  { sleutel: 'gemeente', label: 'Gemeentelijke toegang' },
  { sleutel: 'geen', label: 'Geen verwijzer' },
  { sleutel: 'huisarts', label: 'Huisarts' },
  { sleutel: 'medisch_specialist', label: 'Medisch specialist' },
  { sleutel: 'jeugdarts', label: 'Jeugdarts' },
  { sleutel: 'gecertificeerde_instelling', label: 'Gecertificeerde instelling' },
  { sleutel: 'rechter_ovj', label: 'Rechter of officier van justitie' },
  { sleutel: 'onbekend', label: 'Onbekend' },
];
const verwijzerDeel = (c: ReturnType<typeof cel>, v: Verwijzer) =>
  aandeel(c?.verwijzers[v]?.trajecten, c?.totaal.trajecten);
const verwijzerRijen = computed(() => VERWIJZERS.map((v) => ({
  ...v,
  aantal: eigen.value?.verwijzers[v.sleutel]?.trajecten ?? null,
  eigen: verwijzerDeel(eigen.value, v.sleutel),
  regio: verwijzerDeel(regio.value, v.sleutel),
  nl: verwijzerDeel(nl.value, v.sleutel),
})));

// ── Duur en einde ─────────────────────────────────────────────────────────
const DUUR = [
  { sleutel: 'duur_0_3m', label: 'Korter dan 3 maanden' },
  { sleutel: 'duur_3_6m', label: '3 tot 6 maanden' },
  { sleutel: 'duur_6_12m', label: '6 maanden tot 1 jaar' },
  { sleutel: 'duur_1_2j', label: '1 tot 2 jaar' },
  { sleutel: 'duur_2_3j', label: '2 tot 3 jaar' },
  { sleutel: 'duur_3_4j', label: '3 tot 4 jaar' },
  { sleutel: 'duur_4j_plus', label: '4 jaar of langer' },
];
const EINDE = [
  { sleutel: 'volgens_plan', label: 'Volgens plan' },
  { sleutel: 'voortijdig_overeenstemming', label: 'Voortijdig, in overeenstemming' },
  { sleutel: 'voortijdig_client', label: 'Voortijdig, door de cliënt' },
  { sleutel: 'voortijdig_aanbieder', label: 'Voortijdig, door de aanbieder' },
  { sleutel: 'voortijdig_extern', label: 'Voortijdig, externe omstandigheden' },
  { sleutel: 'voortijdig_onbekend', label: 'Voortijdig, reden onbekend' },
];
const deelVanBeeindigd = (c: ReturnType<typeof cel>, s: string) => aandeel(c?.totaal[s], c?.totaal.beeindigd);
const rijenVan = (lijst: { sleutel: string; label: string }[]) => computed(() => lijst.map((r) => ({
  ...r,
  aantal: eigen.value?.totaal[r.sleutel] ?? null,
  eigen: deelVanBeeindigd(eigen.value, r.sleutel),
  regio: deelVanBeeindigd(regio.value, r.sleutel),
  nl: deelVanBeeindigd(nl.value, r.sleutel),
})));
const duurRijen = rijenVan(DUUR);
const eindeRijen = rijenVan(EINDE);

// ── Stand op de peildatum ─────────────────────────────────────────────────
const peilPerioden = computed(() => peildatum.value?.metadata.perioden ?? []);
const peil = computed(() =>
  laatsteMet(peilPerioden.value, k.code.value ? peildatum.value?.gebieden[k.code.value] : undefined,
    (c) => c.jeugdzorg != null));
const PEIL = [
  { sleutel: 'jeugdzorg', label: 'Alle trajecten jeugdzorg in natura', diepte: 0 },
  { sleutel: 'jeugdhulp', label: 'Jeugdhulp', diepte: 1 },
  { sleutel: 'zonder_verblijf', label: 'Zonder verblijf', diepte: 2 },
  { sleutel: 'wijkteam', label: 'Door het wijkteam', diepte: 3 },
  { sleutel: 'ambulant_aanbieder', label: 'Ambulant bij de aanbieder', diepte: 3 },
  { sleutel: 'daghulp', label: 'Daghulp bij de aanbieder', diepte: 3 },
  { sleutel: 'netwerk', label: 'In het netwerk van de jongere', diepte: 3 },
  { sleutel: 'met_verblijf', label: 'Met verblijf', diepte: 2 },
  { sleutel: 'pleegzorg', label: 'Pleegzorg', diepte: 3 },
  { sleutel: 'jeugdbescherming', label: 'Jeugdbescherming', diepte: 1 },
  { sleutel: 'jeugdreclassering', label: 'Jeugdreclassering', diepte: 1 },
];
const peilCel = (code: string | null | undefined) =>
  (code && peil.value ? peildatum.value?.gebieden[code]?.reeks[peil.value.code] : undefined) ?? null;
const peilRijen = computed(() => {
  const e = peilCel(k.code.value);
  const r = peilCel(regioCode.value);
  const n = peilCel(NEDERLAND);
  return PEIL.map((p) => ({
    ...p,
    aantal: e?.[p.sleutel] ?? null,
    eigen: aandeel(e?.[p.sleutel], e?.jeugdzorg),
    regio: aandeel(r?.[p.sleutel], r?.jeugdzorg),
    nl: aandeel(n?.[p.sleutel], n?.jeugdzorg),
  }));
});

// ── Vergelijkingsgroep ────────────────────────────────────────────────────
const groepRijen = computed(() => (k.groep.value?.leden ?? []).map((c) => {
  const x = cel(c);
  return {
    code: c,
    naam: k.naamVan(c),
    eigen: c === k.code.value,
    trajecten: x?.totaal.trajecten ?? null,
    gemeente: verwijzerDeel(x, 'gemeente'),
    geen: verwijzerDeel(x, 'geen'),
    huisarts: verwijzerDeel(x, 'huisarts'),
    duur: dagenNaarMaanden(x?.totaal.gemiddelde_duur),
    plan: deelVanBeeindigd(x, 'volgens_plan'),
  };
}).sort((a, b) => a.naam.localeCompare(b.naam, 'nl')));
const aggregaatRij = (code: string | null | undefined) => {
  const x = cel(code);
  if (!x || !code) return null;
  return {
    naam: trajecten.value?.gebieden[code]?.naam ?? code,
    trajecten: x.totaal.trajecten,
    gemeente: verwijzerDeel(x, 'gemeente'),
    geen: verwijzerDeel(x, 'geen'),
    huisarts: verwijzerDeel(x, 'huisarts'),
    duur: dagenNaarMaanden(x.totaal.gemiddelde_duur),
    plan: deelVanBeeindigd(x, 'volgens_plan'),
  };
};
const voetRijen = computed(() =>
  [aggregaatRij(k.groep.value?.aggregaat), aggregaatRij(NEDERLAND)].filter((r) => r !== null));

// ── Grafiek: verwijzers als aandeel, drie gebieden naast elkaar ──────────
const canvas = ref<HTMLCanvasElement>();
const kleur = (naam: string) => getComputedStyle(document.documentElement).getPropertyValue(naam).trim();
function teken() {
  wis();
  if (!canvas.value || !eigen.value) return;
  const rijen = verwijzerRijen.value.filter((r) => r.eigen != null || r.regio != null || r.nl != null);
  const set = (label: string, sleutel: 'eigen' | 'regio' | 'nl', var_: string) => ({
    label, data: rijen.map((r) => r[sleutel]),
    backgroundColor: kleur(var_), borderRadius: 4, barPercentage: 0.85, categoryPercentage: 0.75,
  });
  maak(canvas.value, {
    type: 'bar',
    data: {
      labels: rijen.map((r) => r.label),
      datasets: [
        set(k.eigen.value?.naam ?? 'Gemeente', 'eigen', '--serie-1'),
        set(regioNaam.value, 'regio', '--serie-2'),
        set('Nederland', 'nl', '--serie-3'),
      ],
    },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      scales: { x: { beginAtZero: true, ticks: { callback: (v) => `${v}%` } } },
      plugins: {
        tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${c.parsed.x == null ? 'niet gepubliceerd' : pct(c.parsed.x)}` } },
      },
    },
  });
}

// ── Opmaak ────────────────────────────────────────────────────────────────
const getal = (v: number | null | undefined) => (v == null ? '—' : v.toLocaleString('nl-NL'));
const pct = (v: number | null | undefined) => (v == null ? '—' : `${Math.round(v)}%`);
const maanden = (v: number | null | undefined) =>
  v == null ? '—' : `${v.toLocaleString('nl-NL', { maximumFractionDigits: 1 })} mnd`;
const statusBadge = (p: Periode | null) => (p && p.status !== 'definitief' ? STATUS_LABEL[p.status] : '');
const velden = computed(() => trajecten.value?.metadata.velden ?? {});

async function laad() {
  await k.laad();
  try {
    [trajecten.value, peildatum.value] = await Promise.all([laadTrajecten(), laadPeildatum()]);
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
}
laad();

watch([trajecten, canvas, () => k.code.value], () => teken());
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Trajecten & verwijzers — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Hoe jongeren in de jeugdhulp komen, hoe lang die duurt en hoe ze eindigt</p>

    <PaginaUitleg>
      Een <Begrip sleutel="traject" map="jeugd">traject</Begrip> is één vorm van hulp bij één aanbieder;
      een jongere kan er meer hebben. Deze pagina gaat over jeugdhulp
      <Begrip sleutel="in_natura" map="jeugd">in natura</Begrip>: hulp die de gemeente inkoopt. Voor
      hulp met een <Begrip sleutel="pgb" map="jeugd">pgb</Begrip> telt het CBS geen trajecten. De
      <Begrip sleutel="verwijzer" map="jeugd">verwijzer</Begrip> zegt wie de jongere naar de hulp
      stuurde. Huisarts en medisch specialist kunnen dat zonder tussenkomst van de gemeente.
    </PaginaUitleg>

    <Terugval v-if="fout || k.fout.value" soort="fout">{{ fout || k.fout.value }}</Terugval>

    <Terugval v-else-if="ontbreekt || k.ontbreekt.value" soort="ontbreekt">
      De jeugdcijfers zijn nog niet opgehaald.
    </Terugval>

    <Terugval v-else-if="trajecten && k.regios.value && !k.code.value" soort="ontbreekt" badge="Buiten de selectie">
      {{ gemeente.huidige?.naam }} staat niet in de selectie van de jeugdcijfers. Die volgt de
      gemeenten van de Iv3-laag (<code>data/iv3/index.json</code>).
    </Terugval>

    <template v-else-if="trajecten && k.eigen.value">
      <div class="card blok">
        <div class="blok-kop">
          <h3>Jeugdhulptrajecten in {{ k.eigen.value.naam }}</h3>
          <span v-if="jaar" class="badge badge-blue">{{ jaar.label }}</span>
          <span v-if="statusBadge(jaar)" class="badge badge-orange">{{ statusBadge(jaar) }}</span>
        </div>
        <div class="kpis" v-if="eigen">
          <div class="kpi">
            <span class="kpi-label">Trajecten in natura</span>
            <span class="kpi-waarde">{{ getal(eigen.totaal.trajecten) }}</span>
            <span class="kpi-noot">{{ getal(eigen.totaal.begonnen) }} begonnen, {{ getal(eigen.totaal.beeindigd) }} beëindigd</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Via de gemeentelijke toegang</span>
            <span class="kpi-waarde">{{ pct(verwijzerDeel(eigen, 'gemeente')) }}</span>
            <span class="kpi-noot">regio {{ pct(verwijzerDeel(regio, 'gemeente')) }} · landelijk {{ pct(verwijzerDeel(nl, 'gemeente')) }}</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Gemiddelde duur</span>
            <span class="kpi-waarde">{{ maanden(dagenNaarMaanden(eigen.totaal.gemiddelde_duur)) }}</span>
            <span class="kpi-noot">regio {{ maanden(dagenNaarMaanden(regio?.totaal.gemiddelde_duur)) }} · landelijk {{ maanden(dagenNaarMaanden(nl?.totaal.gemiddelde_duur)) }}</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Beëindigd volgens plan</span>
            <span class="kpi-waarde">{{ pct(deelVanBeeindigd(eigen, 'volgens_plan')) }}</span>
            <span class="kpi-noot">regio {{ pct(deelVanBeeindigd(regio, 'volgens_plan')) }} · landelijk {{ pct(deelVanBeeindigd(nl, 'volgens_plan')) }}</span>
          </div>
        </div>
      </div>

      <div class="card blok" v-if="eigen">
        <div class="blok-kop">
          <h3>Wie verwijst</h3>
          <span v-if="jaar" class="badge badge-blue">{{ jaar.label }}</span>
        </div>
        <p class="inleiding">
          Aandeel van alle trajecten in natura in het jaar. "Geen verwijzer" is meestal hulp die het
          <Begrip sleutel="wijkteam" map="jeugd">wijkteam</Begrip> zelf geeft; hoe groot dat deel is,
          hangt sterk af van hoe de gemeente de toegang heeft ingericht.
        </p>
        <div class="grafiek"><canvas ref="canvas" /></div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Verwijzer</th>
                <th class="num">Trajecten</th>
                <th class="num">{{ k.eigen.value.naam }}</th>
                <th class="num">{{ regioNaam }}</th>
                <th class="num">Nederland</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in verwijzerRijen" :key="r.sleutel">
                <td>{{ r.label }}</td>
                <td class="num">{{ getal(r.aantal) }}</td>
                <td class="num">{{ pct(r.eigen) }}</td>
                <td class="num">{{ pct(r.regio) }}</td>
                <td class="num">{{ pct(r.nl) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="voet">
          Elk traject heeft één verwijzer. Doordat het CBS elk aantal afzonderlijk op vijftallen afrondt,
          tellen de aandelen niet altijd precies op tot honderd. Een streep: niet gepubliceerd door het CBS.
        </p>
        <Cijferuitleg v-if="velden.verwijzer" map="jeugd" :duiding="velden.verwijzer.duiding" kop="Hoe is de verwijzer vastgelegd?" />
      </div>

      <div class="card blok" v-if="eigen">
        <div class="blok-kop">
          <h3>Duur en einde van beëindigde trajecten</h3>
          <span v-if="jaar" class="badge badge-blue">{{ jaar.label }}</span>
        </div>
        <div class="naast-elkaar">
          <div>
            <h4>Hoe lang liep het traject?</h4>
            <div class="tabel-wrap">
              <table class="tabel">
                <thead>
                  <tr><th>Duur</th><th class="num">Trajecten</th><th class="num">Eigen</th><th class="num">Regio</th><th class="num">NL</th></tr>
                </thead>
                <tbody>
                  <tr v-for="r in duurRijen" :key="r.sleutel">
                    <td>{{ r.label }}</td>
                    <td class="num">{{ getal(r.aantal) }}</td>
                    <td class="num">{{ pct(r.eigen) }}</td>
                    <td class="num">{{ pct(r.regio) }}</td>
                    <td class="num">{{ pct(r.nl) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
          <div>
            <h4>Hoe eindigde het?</h4>
            <div class="tabel-wrap">
              <table class="tabel">
                <thead>
                  <tr><th>Reden</th><th class="num">Trajecten</th><th class="num">Eigen</th><th class="num">Regio</th><th class="num">NL</th></tr>
                </thead>
                <tbody>
                  <tr v-for="r in eindeRijen" :key="r.sleutel">
                    <td>{{ r.label }}</td>
                    <td class="num">{{ getal(r.aantal) }}</td>
                    <td class="num">{{ pct(r.eigen) }}</td>
                    <td class="num">{{ pct(r.regio) }}</td>
                    <td class="num">{{ pct(r.nl) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
        <p class="voet">Aandelen van alle beëindigde trajecten in het jaar.</p>
        <Cijferuitleg v-if="velden.reden" map="jeugd" :duiding="velden.reden.duiding" kop="Wie bepaalt de reden van beëindiging?" />
      </div>

      <div class="card blok" v-if="peil">
        <div class="blok-kop">
          <h3>Lopende trajecten op {{ peil.label }}</h3>
          <span v-if="statusBadge(peil)" class="badge badge-orange">{{ statusBadge(peil) }}</span>
        </div>
        <p class="inleiding">
          Een stand op één dag: hoeveel trajecten op dat moment liepen, en welk deel dat is van alle
          lopende trajecten in natura.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Vorm</th>
                <th class="num">Trajecten</th>
                <th class="num">{{ k.eigen.value.naam }}</th>
                <th class="num">{{ regioNaam }}</th>
                <th class="num">Nederland</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in peilRijen" :key="r.sleutel">
                <td :style="{ paddingLeft: `${8 + r.diepte * 14}px` }">{{ r.label }}</td>
                <td class="num">{{ r.aantal == null ? 'niet gepubliceerd' : getal(r.aantal) }}</td>
                <td class="num">{{ pct(r.eigen) }}</td>
                <td class="num">{{ pct(r.regio) }}</td>
                <td class="num">{{ pct(r.nl) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card blok">
        <div class="blok-kop">
          <h3>Vergelijken</h3>
          <span v-if="jaar" class="badge badge-blue">{{ jaar.label }}</span>
        </div>
        <div class="pillen" role="group" aria-label="Vergelijkingsgroep">
          <button v-for="g in k.groepen.value" :key="g.soort" class="pil"
                  :class="{ actief: k.groep.value?.soort === g.soort }" @click="k.soort.value = g.soort">
            {{ g.naam }}
          </button>
        </div>
        <p class="inleiding" v-if="k.groep.value && k.groep.value.leden.length < k.groep.value.ledenTotaal">
          {{ k.groep.value.leden.length }} van de {{ k.groep.value.ledenTotaal }} leden staan in de selectie.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Gemeente</th>
                <th class="num">Trajecten</th>
                <th class="num">Via gemeente</th>
                <th class="num">Geen verwijzer</th>
                <th class="num">Via huisarts</th>
                <th class="num">Gem. duur</th>
                <th class="num">Volgens plan</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in groepRijen" :key="r.code" :class="{ eigen: r.eigen }">
                <td>{{ r.naam }}</td>
                <td class="num">{{ getal(r.trajecten) }}</td>
                <td class="num">{{ pct(r.gemeente) }}</td>
                <td class="num">{{ pct(r.geen) }}</td>
                <td class="num">{{ pct(r.huisarts) }}</td>
                <td class="num">{{ maanden(r.duur) }}</td>
                <td class="num">{{ pct(r.plan) }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr v-for="r in voetRijen" :key="r.naam">
                <th>{{ r.naam }}</th>
                <th class="num">{{ getal(r.trajecten) }}</th>
                <th class="num">{{ pct(r.gemeente) }}</th>
                <th class="num">{{ pct(r.geen) }}</th>
                <th class="num">{{ pct(r.huisarts) }}</th>
                <th class="num">{{ maanden(r.duur) }}</th>
                <th class="num">{{ pct(r.plan) }}</th>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="voet">
          De verwijzer- en eindecijfers bestaan niet per grootteklasse; bij die keuze staat onderaan
          alleen Nederland.
        </p>
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Een hoog aandeel 'geen verwijzer' is een kenmerk van de inrichting">
          <p>
            Geeft het wijkteam zelf hulp, dan staat er geen verwijzer bij het traject. Een gemeente die
            veel in het wijkteam organiseert, heeft dus een hoog aandeel zonder verwijzer en een lager
            aandeel via de toegang. Dat zegt iets over de inrichting, niet over de jongeren.
          </p>
        </Toelichting>
        <Toelichting kop="De gemeente stuurt niet op elke verwijzing">
          <p>
            Huisartsen, jeugdartsen en medisch specialisten mogen rechtstreeks verwijzen; de gemeente
            betaalt, maar beslist niet over de toegang. Een stijgend aandeel via de huisarts is daarom
            bestuurlijk iets anders dan een stijgend aandeel via de eigen toegang.
          </p>
        </Toelichting>
        <Toelichting kop="Voortijdig is niet hetzelfde als mislukt">
          <p>
            Een traject dat "in overeenstemming" voortijdig stopt, is in overleg tussen de jongere of
            ouders en de aanbieder beëindigd. Dat is iets anders dan een eenzijdige beëindiging "door de
            cliënt" of "door de aanbieder"; alleen die twee wijzen op een breuk.
          </p>
        </Toelichting>
      </div>

      <p class="bron">
        {{ trajecten.metadata.bron }} · {{ peildatum?.metadata.bron }} · CBS bijgewerkt
        {{ trajecten.metadata.cbs_gewijzigd }} · opgehaald {{ trajecten.metadata.gegenereerd_op }}
      </p>
    </template>

    <p v-else-if="!ontbreekt && !fout" class="leeg">Laden…</p>
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 10px; margin-bottom: 6px; flex-wrap: wrap; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin: 10px 0 14px; max-width: var(--maat); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin: 14px 0 6px; }
.kpi { display: flex; flex-direction: column; gap: 2px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 600; font-variant-numeric: tabular-nums; }
.kpi-noot { font-size: var(--letter-klein); color: var(--text-muted); }
.pillen { display: flex; flex-wrap: wrap; gap: 6px; }
.grafiek { height: 300px; margin-bottom: 16px; }
.naast-elkaar { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; align-items: start; margin: 10px 0 8px; }
@media (max-width: 900px) { .naast-elkaar { grid-template-columns: minmax(0, 1fr); } }
.naast-elkaar h4 { font-size: var(--letter-klein); font-weight: 600; margin-bottom: 6px; }
.tabel tr.eigen td { font-weight: 600; }
.tabel tfoot th { font-size: var(--letter-gewoon); font-weight: 500; padding: 6px 8px; border-top: 1px solid var(--border); text-align: left; }
.tabel tfoot th.num { text-align: right; font-variant-numeric: tabular-nums; }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; max-width: var(--maat); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
