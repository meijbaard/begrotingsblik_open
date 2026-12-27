<script setup lang="ts">
// Jeugdzorggebruik: hoeveel jongeren in deze gemeente jeugdzorg krijgen, in
// welke vorm, en hoe dat zich verhoudt tot de jeugdzorgregio, Nederland en een
// gekozen vergelijkingsgroep.
//
// TWEE NOEMERS. De kerncijfers (85099NED) delen door alle 0- tot 23-jarigen,
// de indicatoren (85098NED) door de jongeren tot 18. Ze staan op deze pagina
// in aparte kolommen met hun eigen kop; een percentage uit de ene tabel naast
// een uit de andere zetten alsof het één maat is, zou een verschil laten zien
// dat er niet is.
//
// VOORLOPIG. De laatste perioden zijn (nader) voorlopig en vallen vaak lager
// uit dan straks definitief. De grafiek tekent die stukken gestippeld en de
// kaarten dragen de status als badge.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { gebruikJeugdKeuze } from '@/lib/jeugdkeuze';
import {
  laadGebruik, laadIndicatoren, jaren, halfjaren, laatsteMet, verschilPp,
  NEDERLAND, STATUS_LABEL, OntbrekendeData,
  type GebruikData, type IndicatorData, type Vorm, type Periode,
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

const gebruik = ref<GebruikData | null>(null);
const indicatoren = ref<IndicatorData | null>(null);
const ontbreekt = ref(false);
const fout = ref('');

const perioden = computed(() => gebruik.value?.metadata.perioden ?? []);
const jaarPerioden = computed(() => jaren(perioden.value));
const eigenGebied = computed(() => (k.code.value ? gebruik.value?.gebieden[k.code.value] : undefined));
const regioCode = computed(() => k.eigen.value?.jeugdregio ?? null);

/** Het laatste jaar met een gepubliceerd totaal voor deze gemeente. */
const jaar = computed<Periode | null>(() =>
  laatsteMet(jaarPerioden.value, eigenGebied.value, (c) => c.jeugdzorg?.n != null));

const cel = (code: string | null | undefined, vorm: Vorm, periode = jaar.value?.code) =>
  (code && periode ? gebruik.value?.gebieden[code]?.reeks[periode]?.[vorm] : undefined) ?? null;
const ind = (code: string | null | undefined, periode = jaar.value?.code) =>
  (code && periode ? indicatoren.value?.gebieden[code]?.reeks[periode] : undefined) ?? null;

const eigenTotaal = computed(() => cel(k.code.value, 'jeugdzorg'));
const regioTotaal = computed(() => cel(regioCode.value, 'jeugdzorg'));
const nlTotaal = computed(() => cel(NEDERLAND, 'jeugdzorg'));
const vorigJaar = computed(() => {
  const i = jaarPerioden.value.findIndex((p) => p.code === jaar.value?.code);
  return i > 0 ? jaarPerioden.value[i - 1] : null;
});
const eigenVorig = computed(() => cel(k.code.value, 'jeugdzorg', vorigJaar.value?.code));

// ── Uitsplitsing naar vorm ────────────────────────────────────────────────
// Ingesprongen naar de boom uit metadata.vormen: een deel staat onder zijn
// geheel. De delen tellen niet op tot het geheel en de tabel zegt dat.
const VORMEN: { vorm: Vorm; diepte: number }[] = [
  { vorm: 'jeugdzorg', diepte: 0 },
  { vorm: 'jeugdhulp', diepte: 1 },
  { vorm: 'natura', diepte: 2 },
  { vorm: 'zonder_verblijf', diepte: 3 },
  { vorm: 'wijkteam', diepte: 4 },
  { vorm: 'niet_wijkteam', diepte: 4 },
  { vorm: 'met_verblijf', diepte: 3 },
  { vorm: 'pleegzorg', diepte: 4 },
  { vorm: 'pgb', diepte: 2 },
  { vorm: 'jeugdbescherming', diepte: 1 },
  { vorm: 'jeugdreclassering', diepte: 1 },
];
const vormRijen = computed(() => VORMEN.map(({ vorm, diepte }) => ({
  vorm, diepte,
  label: gebruik.value?.metadata.vormen[vorm]?.label ?? vorm,
  eigen: cel(k.code.value, vorm),
  regio: cel(regioCode.value, vorm),
  nl: cel(NEDERLAND, vorm),
})));

// ── Vergelijkingsgroep ────────────────────────────────────────────────────
const groepRijen = computed(() => {
  const g = k.groep.value;
  if (!g) return [];
  return g.leden
    .map((c) => ({
      code: c,
      naam: k.naamVan(c),
      eigen: c === k.code.value,
      jongeren: cel(c, 'jeugdzorg'),
      ind: ind(c),
    }))
    .sort((a, b) => (b.jongeren?.pct ?? -1) - (a.jongeren?.pct ?? -1));
});
const groepAggregaat = computed(() => {
  const a = k.groep.value?.aggregaat;
  if (!a) return null;
  // Een grootteklasse bestaat alleen in de indicatoren, een jeugdzorgregio in beide.
  return {
    naam: gebruik.value?.gebieden[a]?.naam ?? indicatoren.value?.gebieden[a]?.naam ?? a,
    jongeren: cel(a, 'jeugdzorg'),
    ind: ind(a),
  };
});

// ── Grafiek ───────────────────────────────────────────────────────────────
const perHalfjaar = ref(false);
const canvas = ref<HTMLCanvasElement>();
const kleur = (naam: string) => getComputedStyle(document.documentElement).getPropertyValue(naam).trim();

function teken() {
  wis();
  const g = gebruik.value;
  if (!g || !canvas.value || !k.code.value) return;
  const reeks = perHalfjaar.value ? halfjaren(perioden.value) : jaarPerioden.value;
  const voorlopig = reeks.map((p) => p.status !== 'definitief');
  const lijn = (code: string | null, label: string, var_: string) => {
    if (!code || !g.gebieden[code]) return null;
    return {
      label,
      data: reeks.map((p) => g.gebieden[code].reeks[p.code]?.jeugdzorg?.pct ?? null),
      borderColor: kleur(var_),
      backgroundColor: kleur(var_),
      borderWidth: 2,
      pointRadius: 4,
      spanGaps: false,
      segment: { borderDash: (ctx: { p1DataIndex: number }) => (voorlopig[ctx.p1DataIndex] ? [5, 4] : undefined) },
    };
  };
  const datasets = [
    lijn(k.code.value, k.eigen.value?.naam ?? 'Gemeente', '--serie-1'),
    lijn(regioCode.value, g.gebieden[regioCode.value ?? '']?.naam ?? 'Jeugdzorgregio', '--serie-2'),
    lijn(NEDERLAND, 'Nederland', '--serie-3'),
  ].filter((d): d is NonNullable<typeof d> => d !== null);
  maak(canvas.value, {
    type: 'line',
    data: { labels: reeks.map((p) => p.label), datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      scales: {
        y: { beginAtZero: true, ticks: { callback: (v) => `${v}%` } },
      },
      plugins: {
        tooltip: {
          callbacks: {
            label: (c) => `${c.dataset.label}: ${c.parsed.y == null ? 'niet gepubliceerd' : pct(c.parsed.y)}`,
            afterBody: (items) => {
              const p = reeks[items[0]?.dataIndex ?? -1];
              return p && p.status !== 'definitief' ? [`(${STATUS_LABEL[p.status]})`] : [];
            },
          },
        },
      },
    },
  });
}

// ── Opmaak ────────────────────────────────────────────────────────────────
const getal = (v: number | null | undefined) => (v == null ? '—' : v.toLocaleString('nl-NL'));
const pct = (v: number | null | undefined) =>
  v == null ? '—' : `${v.toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
const pp = (v: number | null) =>
  v == null ? '' : `${v > 0 ? '+' : v < 0 ? '−' : '±'}${Math.abs(v).toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} procentpunt`;
const statusBadge = (p: Periode | null) => (p && p.status !== 'definitief' ? STATUS_LABEL[p.status] : '');
const velden = computed(() => gebruik.value?.metadata.velden ?? {});
const indVelden = computed(() => indicatoren.value?.metadata.velden ?? {});

async function laad() {
  await k.laad();
  try {
    [gebruik.value, indicatoren.value] = await Promise.all([laadGebruik(), laadIndicatoren()]);
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
}
laad();

watch([gebruik, canvas, perHalfjaar, () => k.code.value], () => teken());
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Jeugdzorggebruik — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Hoeveel jongeren jeugdzorg krijgen, in welke vorm, naast de regio en Nederland</p>

    <PaginaUitleg>
      <Begrip sleutel="jeugdzorg" map="jeugd">Jeugdzorg</Begrip> is de verzamelnaam voor
      <Begrip sleutel="jeugdhulp" map="jeugd">jeugdhulp</Begrip>,
      <Begrip sleutel="jeugdbescherming" map="jeugd">jeugdbescherming</Begrip> en
      <Begrip sleutel="jeugdreclassering" map="jeugd">jeugdreclassering</Begrip>. De cijfers komen van
      het CBS, per halfjaar en per jaar, en gaan over de jongeren die volgens het
      <Begrip sleutel="woonplaatsbeginsel" map="jeugd">woonplaatsbeginsel</Begrip> onder deze gemeente
      vallen. Het CBS rondt af op vijftallen en publiceert te kleine aantallen niet. Verschillen met
      andere gemeenten komen volgens het CBS deels voort uit hoe een gemeente de jeugdzorg organiseert:
      een vergelijking hier is een aanleiding voor een vraag, geen oordeel.
    </PaginaUitleg>

    <Terugval v-if="fout || k.fout.value" soort="fout">{{ fout || k.fout.value }}</Terugval>

    <Terugval v-else-if="ontbreekt || k.ontbreekt.value" soort="ontbreekt">
      De jeugdcijfers zijn nog niet opgehaald.
    </Terugval>

    <Terugval v-else-if="gebruik && k.regios.value && !k.code.value" soort="ontbreekt" badge="Buiten de selectie">
      {{ gemeente.huidige?.naam }} staat niet in de selectie van de jeugdcijfers. 
    </Terugval>

    <template v-else-if="gebruik && k.eigen.value">
      <div class="card blok">
        <div class="blok-kop">
          <h3>Jongeren met jeugdzorg in {{ k.eigen.value.naam }}</h3>
          <span v-if="jaar" class="badge badge-blue">{{ jaar.label }}</span>
          <span v-if="statusBadge(jaar)" class="badge badge-orange">{{ statusBadge(jaar) }}</span>
        </div>

        <div class="kpis">
          <div class="kpi">
            <span class="kpi-label">Jongeren met jeugdzorg</span>
            <span class="kpi-waarde">{{ getal(eigenTotaal?.n) }}</span>
            <span class="kpi-noot" v-if="eigenVorig?.n != null && vorigJaar">
              {{ getal(eigenVorig.n) }} in {{ vorigJaar.label }}
            </span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Van alle 0- tot 23-jarigen</span>
            <span class="kpi-waarde">{{ pct(eigenTotaal?.pct) }}</span>
            <span class="kpi-noot" v-if="eigenVorig?.pct != null && vorigJaar">
              {{ pct(eigenVorig.pct) }} in {{ vorigJaar.label }}
            </span>
          </div>
          <div class="kpi" v-if="regioTotaal">
            <span class="kpi-label">{{ gebruik.gebieden[regioCode ?? '']?.naam }}</span>
            <span class="kpi-waarde">{{ pct(regioTotaal.pct) }}</span>
            <span class="kpi-noot">{{ pp(verschilPp(eigenTotaal?.pct, regioTotaal.pct)) }} ten opzichte van de jeugdzorgregio</span>
          </div>
          <div class="kpi" v-if="nlTotaal">
            <span class="kpi-label">Nederland</span>
            <span class="kpi-waarde">{{ pct(nlTotaal.pct) }}</span>
            <span class="kpi-noot">{{ pp(verschilPp(eigenTotaal?.pct, nlTotaal.pct)) }} ten opzichte van landelijk</span>
          </div>
        </div>

        <div class="grafiek-kop">
          <h4>Aandeel jongeren met jeugdzorg</h4>
          <div class="pillen" role="group" aria-label="Periode">
            <button class="pil" :class="{ actief: !perHalfjaar }" @click="perHalfjaar = false">Per jaar</button>
            <button class="pil" :class="{ actief: perHalfjaar }" @click="perHalfjaar = true">Per halfjaar</button>
          </div>
        </div>
        <div class="grafiek"><canvas ref="canvas" /></div>
        <p class="voet">
          Gestippeld: <Begrip sleutel="voorlopig" map="jeugd">voorlopige cijfers</Begrip>, die nog
          kunnen veranderen. Een heel jaar telt elke jongere die in dat jaar zorg had, en ligt daarom hoger dan
          elk van zijn halfjaren. Een jaar en een halfjaar zijn dus niet met elkaar te vergelijken.
        </p>

        <Cijferuitleg v-if="velden.pct" map="jeugd" :duiding="velden.pct.duiding" kop="Wat telt dit percentage precies?" />
      </div>

      <div class="card blok">
        <div class="blok-kop">
          <h3>Naar vorm van jeugdzorg</h3>
          <span v-if="jaar" class="badge badge-blue">{{ jaar.label }}</span>
        </div>
        <p class="inleiding">
          Een jongere telt per vorm één keer. Wie zowel ambulante hulp als pleegzorg kreeg, staat in
          beide regels; de vormen tellen daarom <strong>niet op</strong> tot het totaal.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Vorm</th>
                <th class="num">Jongeren</th>
                <th class="num">% van de leeftijdsgroep</th>
                <th class="num">{{ gebruik.gebieden[regioCode ?? '']?.naam ?? 'Jeugdzorgregio' }}</th>
                <th class="num">Nederland</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in vormRijen" :key="r.vorm">
                <td :style="{ paddingLeft: `${8 + r.diepte * 14}px` }">{{ r.label }}</td>
                <td class="num">{{ r.eigen?.n == null ? 'niet gepubliceerd' : getal(r.eigen.n) }}</td>
                <td class="num">{{ pct(r.eigen?.pct) }}</td>
                <td class="num">{{ pct(r.regio?.pct) }}</td>
                <td class="num">{{ pct(r.nl?.pct) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="voet">
          Percentages van alle 0- tot 23-jarigen; bij jeugdbescherming van de 0- tot 18-jarigen en bij
          jeugdreclassering van de 12- tot 23-jarigen. Met
          <Begrip sleutel="pgb" map="jeugd">pgb</Begrip> en
          <Begrip sleutel="in_natura" map="jeugd">in natura</Begrip> overlappen elkaar ook.
        </p>
        <Cijferuitleg v-if="velden.n" map="jeugd" :duiding="velden.n.duiding" kop="Hoe telt het CBS de jongeren?" />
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
        <p class="inleiding" v-if="k.groep.value">
          <template v-if="k.groep.value.soort === 'jeugdregio'">
            De gemeenten waarmee {{ k.eigen.value.naam }} volgens het CBS één
            <Begrip sleutel="jeugdzorgregio" map="jeugd">jeugdzorgregio</Begrip> vormt.
          </template>
          <template v-else-if="k.groep.value.soort === 'omvang'">
            Gemeenten uit de selectie in dezelfde
            <Begrip sleutel="grootteklasse" map="jeugd">grootteklasse</Begrip>. Het gemiddelde onderaan
            is dat van álle Nederlandse gemeenten van die omvang.
          </template>
          <template v-else>De leden van {{ k.groep.value.naam }} die in de selectie staan.</template>
          <template v-if="k.groep.value.leden.length < k.groep.value.ledenTotaal">
            {{ k.groep.value.leden.length }} van de {{ k.groep.value.ledenTotaal }} leden staan in de selectie.
          </template>
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th rowspan="2">Gemeente</th>
                <th class="num kop-groep" colspan="2">Kerncijfers (0–23 jaar)</th>
                <th class="num kop-groep" colspan="3">Indicatoren (tot 18 jaar)</th>
              </tr>
              <tr>
                <th class="num">Jongeren</th>
                <th class="num">Jeugdzorg</th>
                <th class="num">Jeugdhulp in natura</th>
                <th class="num">Met verblijf*</th>
                <th class="num">Jeugd&shy;bescherming</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in groepRijen" :key="r.code" :class="{ eigen: r.eigen }">
                <td>{{ r.naam }}</td>
                <td class="num">{{ getal(r.jongeren?.n) }}</td>
                <td class="num">{{ pct(r.jongeren?.pct) }}</td>
                <td class="num">{{ pct(r.ind?.jeugdhulp_natura) }}</td>
                <td class="num">{{ pct(r.ind?.verblijf_aandeel) }}</td>
                <td class="num">{{ pct(r.ind?.jeugdbescherming) }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr v-if="groepAggregaat">
                <th>{{ groepAggregaat.naam }}</th>
                <th class="num">{{ getal(groepAggregaat.jongeren?.n) }}</th>
                <th class="num">{{ pct(groepAggregaat.jongeren?.pct) }}</th>
                <th class="num">{{ pct(groepAggregaat.ind?.jeugdhulp_natura) }}</th>
                <th class="num">{{ pct(groepAggregaat.ind?.verblijf_aandeel) }}</th>
                <th class="num">{{ pct(groepAggregaat.ind?.jeugdbescherming) }}</th>
              </tr>
              <tr>
                <th>Nederland</th>
                <th class="num">{{ getal(cel(NEDERLAND, 'jeugdzorg')?.n) }}</th>
                <th class="num">{{ pct(cel(NEDERLAND, 'jeugdzorg')?.pct) }}</th>
                <th class="num">{{ pct(ind(NEDERLAND)?.jeugdhulp_natura) }}</th>
                <th class="num">{{ pct(ind(NEDERLAND)?.verblijf_aandeel) }}</th>
                <th class="num">{{ pct(ind(NEDERLAND)?.jeugdbescherming) }}</th>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="voet">
          * Met verblijf: als deel van de jongeren mét jeugdhulp, niet van alle jongeren.
          Een streep betekent dat het CBS het cijfer niet publiceert.
        </p>
        <Cijferuitleg v-if="indVelden.jeugdhulp_natura" map="jeugd" :duiding="indVelden.jeugdhulp_natura.duiding"
                      kop="Waarom wijken de twee percentages af?" />
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Een hoger percentage is niet vanzelf meer zorg of slechter beleid">
          <p>
            Het CBS wijst er zelf op dat verschillen tussen gemeenten deels voortkomen uit hoe de
            jeugdzorg is georganiseerd. Geeft het <Begrip sleutel="wijkteam" map="jeugd">wijkteam</Begrip>
            zelf lichte hulp en registreert de gemeente die als traject, dan telt die jongere mee. Doet een
            andere gemeente hetzelfde zonder registratie, dan niet.
          </p>
          <p>
            Een afwijking van de regio is daarom een vraag aan de eigen organisatie — hoe is de toegang
            ingericht, wat telt als traject — en geen conclusie over het beleid.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom het laatste halfjaar vaak een daling laat zien">
          <p>
            De cijfers over het laatste halfjaar zijn voorlopig. Aanbieders leveren nog na, dus die
            aantallen kunnen nog stijgen. Een daling die alleen in het voorlopige halfjaar zit, is nog
            geen trend.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom de reeks pas in 2021 begint">
          <p>
            Het CBS heeft de telling in 2021 herzien. De cijfers over 2015–2020 staan in een aparte tabel
            en zijn niet zonder sprong aan deze reeks te koppelen; dit dashboard toont ze daarom niet.
          </p>
        </Toelichting>
      </div>

      <p class="bron">
        {{ gebruik.metadata.bron }} · {{ indicatoren?.metadata.bron }} · CBS bijgewerkt
        {{ gebruik.metadata.cbs_gewijzigd }} · opgehaald {{ gebruik.metadata.gegenereerd_op }}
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
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin: 14px 0 20px; }
.kpi { display: flex; flex-direction: column; gap: 2px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 600; font-variant-numeric: tabular-nums; }
.kpi-noot { font-size: var(--letter-klein); color: var(--text-muted); }
.grafiek-kop { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }
.grafiek-kop h4 { font-size: var(--letter-klein); font-weight: 600; }
.pillen { display: flex; flex-wrap: wrap; gap: 6px; }
.grafiek { height: 260px; margin-bottom: 8px; }
.tabel tr.eigen td { font-weight: 600; }
.tabel .kop-groep { text-align: center; }
.tabel tfoot th { font-size: var(--letter-gewoon); font-weight: 500; padding: 6px 8px; border-top: 1px solid var(--border); text-align: left; }
.tabel tfoot th.num { text-align: right; font-variant-numeric: tabular-nums; }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; max-width: var(--maat); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
