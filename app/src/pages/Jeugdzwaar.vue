<script setup lang="ts">
// Zware zorg: jeugdhulp met verblijf, gesloten plaatsing, jeugdbescherming en
// jeugdreclassering. De duurste zorg, en de zorg waar het meest misgaat.
//
// KLEINE AANTALLEN. In een kleine gemeente gaat dit over enkele kinderen. Het
// CBS rondt af op vijftallen en publiceert te kleine aantallen niet; deze
// pagina toont voor de eigen gemeente uitsluitend wat het CBS publiceert en
// rekent niets terug uit totalen. Het beeld van de zwaarste vormen (gesloten,
// gezinsgericht) staat daarom op regioniveau.
//
// GEEN INCIDENTEN. Wat er in een instelling gebeurt, staat niet in deze
// cijfers en hoort niet in een dashboard. Hier staat alleen hoeveel zorg er
// loopt en wat ze kost.
//
// KOSTEN NAAR SOORT ALLEEN VANAF 2025. Toen kregen ambulant en verblijf een
// eigen reeks codes in Iv3. Voor eerdere jaren bestaat de splitsing niet
// betrouwbaar; die tonen we dus niet (zie jeugdNaarSoort in lib/jeugd.ts).
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { gebruikJeugdKeuze } from '@/lib/jeugdkeuze';
import {
  laadIv3Index, laadIv3Gemeente, levering, perInwoner, inwonersVan,
  type Iv3Index, type Iv3Gemeente,
} from '@/lib/iv3';
import {
  laadPeildatum, laadIndicatoren, jaren, laatsteMet, aandeel, jeugdNaarSoort,
  NEDERLAND, STATUS_LABEL, OntbrekendeData,
  type PeildatumData, type IndicatorData, type Periode,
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

const peildatum = ref<PeildatumData | null>(null);
const indicatoren = ref<IndicatorData | null>(null);
const index = ref<Iv3Index | null>(null);
const eigenIv3 = ref<Iv3Gemeente | null>(null);
const ontbreekt = ref(false);
const fout = ref('');

const regioCode = computed(() => k.eigen.value?.jeugdregio ?? null);
const regioNaam = computed(() => peildatum.value?.gebieden[regioCode.value ?? '']?.naam ?? 'Jeugdzorgregio');
const peilPerioden = computed(() => peildatum.value?.metadata.perioden ?? []);
const peil = computed<Periode | null>(() =>
  laatsteMet(peilPerioden.value, k.code.value ? peildatum.value?.gebieden[k.code.value] : undefined,
    (c) => c.jeugdzorg != null));
const pCel = (code: string | null | undefined, p = peil.value?.code) =>
  (code && p ? peildatum.value?.gebieden[code]?.reeks[p] : undefined) ?? null;

const VORMEN = [
  { sleutel: 'met_verblijf', label: 'Jeugdhulp met verblijf', diepte: 0 },
  { sleutel: 'pleegzorg', label: 'Pleegzorg', diepte: 1 },
  { sleutel: 'gezinsgericht', label: 'Gezinsgericht (gezinshuis)', diepte: 1 },
  { sleutel: 'gesloten', label: 'Gesloten plaatsing', diepte: 1 },
  { sleutel: 'ander_verblijf', label: 'Ander verblijf bij een aanbieder', diepte: 1 },
  { sleutel: 'jeugdbescherming', label: 'Jeugdbescherming', diepte: 0 },
  { sleutel: 'ondertoezichtstelling', label: 'Ondertoezichtstelling', diepte: 1 },
  { sleutel: 'voogdij', label: 'Voogdij', diepte: 1 },
  { sleutel: 'jeugdreclassering', label: 'Jeugdreclassering', diepte: 0 },
] as const;

const standRijen = computed(() => {
  const e = pCel(k.code.value);
  const r = pCel(regioCode.value);
  const n = pCel(NEDERLAND);
  return VORMEN.map((v) => ({
    ...v,
    eigen: e?.[v.sleutel] ?? null,
    regio: r?.[v.sleutel] ?? null,
    regioDeel: aandeel(r?.[v.sleutel], r?.jeugdzorg),
    nlDeel: aandeel(n?.[v.sleutel], n?.jeugdzorg),
  }));
});

// ── Reeks: aandeel verblijf en jeugdbescherming per jaar ──────────────────
const jaarPerioden = computed(() => jaren(indicatoren.value?.metadata.perioden ?? []));
const iCel = (code: string | null | undefined, p: string) =>
  (code ? indicatoren.value?.gebieden[code]?.reeks[p] : undefined) ?? null;
const reeks = computed(() => jaarPerioden.value.map((p) => ({
  periode: p,
  verblijf: iCel(k.code.value, p.code)?.verblijf_aandeel ?? null,
  verblijfRegio: iCel(regioCode.value, p.code)?.verblijf_aandeel ?? null,
  verblijfNl: iCel(NEDERLAND, p.code)?.verblijf_aandeel ?? null,
  jb: iCel(k.code.value, p.code)?.jeugdbescherming ?? null,
  jbRegio: iCel(regioCode.value, p.code)?.jeugdbescherming ?? null,
  jbNl: iCel(NEDERLAND, p.code)?.jeugdbescherming ?? null,
})));
const velden = computed(() => indicatoren.value?.metadata.velden ?? {});

// De kernzin bovenaan: het nieuwste jaar waarin de eigen gemeente een
// gepubliceerd aandeel verblijf heeft, met regio en Nederland uit dezelfde
// rij. Geen eigen rekenwerk; dezelfde cijfers als de tabel eronder.
const kern = computed(() => [...reeks.value].reverse().find((r) => r.verblijf != null) ?? null);
/** " (Regio 5,1%, Nederland 4,8%)", of niets als beide ontbreken. */
const naast = (regio: number | null, nl: number | null) => {
  const delen = [regio != null ? `${regioNaam.value} ${pct1(regio)}` : '', nl != null ? `Nederland ${pct1(nl)}` : '']
    .filter(Boolean);
  return delen.length ? ` (${delen.join(', ')})` : '';
};

// ── Kosten naar soort, vanaf 2025 ─────────────────────────────────────────
const SOORT_LABEL: Record<string, string> = {
  verblijf: 'Jeugdhulp met verblijf', ambulant: 'Jeugdhulp ambulant',
  bescherming: 'Jeugdbescherming en -reclassering', pgb: 'Pgb jeugd', beleid: 'Coördinatie en beleid',
};
const kosten = computed(() => {
  const g = eigenIv3.value;
  const info = index.value?.gemeenten.find((x) => x.code === k.code.value) ?? null;
  if (!g) return [];
  const uit: { jaar: number; soort: 'jaarrekening' | 'begroting'; per: Record<string, number>; totaal: number; inw: number | null }[] = [];
  for (const jaar of Object.keys(g.jaren).map(Number).sort()) {
    const soort = levering(g, jaar, 'jaarrekening') ? 'jaarrekening' : 'begroting';
    const lev = levering(g, jaar, soort);
    const per = lev ? jeugdNaarSoort(lev.taakvelden, jaar) : null;
    if (!per) continue;
    uit.push({ jaar, soort, per, totaal: Object.values(per).reduce((a, b) => a + b, 0), inw: inwonersVan(info, jaar) });
  }
  return uit;
});

// ── Grafiek ───────────────────────────────────────────────────────────────
const canvas = ref<HTMLCanvasElement>();
const kleur = (naam: string) => getComputedStyle(document.documentElement).getPropertyValue(naam).trim();
function teken() {
  wis();
  const r = reeks.value;
  if (!canvas.value || !r.length) return;
  const lijn = (label: string, data: (number | null)[], var_: string) => ({
    label, data, borderColor: kleur(var_), backgroundColor: kleur(var_), borderWidth: 2, pointRadius: 4,
  });
  maak(canvas.value, {
    type: 'line',
    data: {
      labels: r.map((x) => x.periode.label),
      datasets: [
        lijn(k.eigen.value?.naam ?? 'Gemeente', r.map((x) => x.verblijf), '--serie-1'),
        lijn(regioNaam.value, r.map((x) => x.verblijfRegio), '--serie-2'),
        lijn('Nederland', r.map((x) => x.verblijfNl), '--serie-3'),
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      scales: { y: { beginAtZero: true, ticks: { callback: (v) => `${v}%` } } },
      plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${c.parsed.y == null ? 'niet gepubliceerd' : pct1(c.parsed.y)}` } } },
    },
  });
}

// ── Opmaak ────────────────────────────────────────────────────────────────
const getal = (v: number | null | undefined) => (v == null ? 'niet gepubliceerd' : v.toLocaleString('nl-NL'));
const pct0 = (v: number | null | undefined) => (v == null ? '—' : `${Math.round(v)}%`);
const pct1 = (v: number | null | undefined) =>
  v == null ? '—' : `${v.toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
const duizend = (v: number | null | undefined) => (v == null ? '—' : Math.round(v).toLocaleString('nl-NL'));
const euro = (v: number | null | undefined) => (v == null ? '—' : `€ ${Math.round(v).toLocaleString('nl-NL')}`);
const statusBadge = (p: Periode | null) => (p && p.status !== 'definitief' ? STATUS_LABEL[p.status] : '');

async function laadIv3() {
  eigenIv3.value = null;
  if (!k.code.value) return;
  try {
    index.value = await laadIv3Index();
    eigenIv3.value = await laadIv3Gemeente(k.code.value);
  } catch { /* geen kostenblok */ }
}

async function laad() {
  await k.laad();
  try {
    [peildatum.value, indicatoren.value] = await Promise.all([laadPeildatum(), laadIndicatoren()]);
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
    return;
  }
  await laadIv3();
}
laad();

watch(() => k.code.value, () => { if (peildatum.value) laadIv3(); });
watch([reeks, canvas], () => teken());
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Zware zorg: verblijf en bescherming — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Jeugdhulp met verblijf, gesloten plaatsing, jeugdbescherming en jeugdreclassering</p>

    <PaginaUitleg>
      Jeugdhulp met <Begrip sleutel="verblijf" map="jeugd">verblijf</Begrip>,
      <Begrip sleutel="jeugdbescherming" map="jeugd">jeugdbescherming</Begrip> en
      <Begrip sleutel="jeugdreclassering" map="jeugd">jeugdreclassering</Begrip> zijn de zwaarste
      en duurste vormen van jeugdzorg. Het gaat in een kleine gemeente om enkele kinderen, dus het CBS
      <Begrip sleutel="afronding" map="jeugd">rondt af en laat kleine aantallen weg</Begrip>. Deze
      pagina toont voor de eigen gemeente alleen wat het CBS publiceert; de zwaarste vormen staan
      op het niveau van de jeugdzorgregio.
    </PaginaUitleg>

    <Terugval v-if="fout || k.fout.value" soort="fout">{{ fout || k.fout.value }}</Terugval>
    <Terugval v-else-if="ontbreekt || k.ontbreekt.value" soort="ontbreekt">
      De jeugdcijfers zijn nog niet opgehaald.
    </Terugval>
    <Terugval v-else-if="peildatum && k.regios.value && !k.code.value" soort="ontbreekt" badge="Buiten de selectie">
      {{ gemeente.huidige?.naam }} staat niet in de selectie van de jeugdcijfers.
    </Terugval>

    <template v-else-if="peildatum && k.eigen.value && peil">
      <p v-if="kern" class="kernzin">
        In {{ kern.periode.label }} kreeg <strong>{{ pct1(kern.verblijf) }}</strong> van de jongeren met
        jeugdhulp in {{ k.eigen.value.naam }} hulp met verblijf{{ naast(kern.verblijfRegio, kern.verblijfNl) }}<template
          v-if="kern.jb != null">; <strong>{{ pct1(kern.jb) }}</strong> van alle jongeren tot 18 stond onder
        jeugdbescherming{{ naast(kern.jbRegio, kern.jbNl) }}</template>.
        <span v-if="statusBadge(kern.periode)" class="status">Cijfer {{ statusBadge(kern.periode) }}.</span>
      </p>
      <div class="card blok">
        <div class="blok-kop">
          <h3>Lopende trajecten op {{ peil.label }}</h3>
          <span v-if="statusBadge(peil)" class="badge badge-orange">{{ statusBadge(peil) }}</span>
        </div>
        <p class="inleiding">
          Een stand op één dag. Voor {{ k.eigen.value.naam }} het aantal zoals het CBS het publiceert;
          voor de regio het aantal en het aandeel in alle lopende trajecten jeugdzorg in natura.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Vorm</th>
                <th class="num">{{ k.eigen.value.naam }}</th>
                <th class="num">{{ regioNaam }}</th>
                <th class="num">Aandeel regio</th>
                <th class="num">Aandeel Nederland</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in standRijen" :key="r.sleutel" :class="{ hoofd: r.diepte === 0 }">
                <td :style="{ paddingLeft: `${8 + r.diepte * 14}px` }">{{ r.label }}</td>
                <td class="num">{{ getal(r.eigen) }}</td>
                <td class="num">{{ getal(r.regio) }}</td>
                <td class="num">{{ pct0(r.regioDeel) }}</td>
                <td class="num">{{ pct0(r.nlDeel) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="voet">
          Trajecten, afgerond op vijftallen. "Niet gepubliceerd" betekent dat het aantal te klein is om
          te tonen, niet dat het nul is. Een kind kan meer dan één traject hebben.
        </p>
      </div>

      <div class="card blok" v-if="reeks.length">
        <div class="blok-kop"><h3>Aandeel jeugdhulp met verblijf, per jaar</h3></div>
        <p class="inleiding">
          Welk deel van de jongeren tot 18 jaar met jeugdhulp verblijf kreeg. Dit zegt of de zorg
          verschuift van uithuisplaatsing naar hulp thuis; het zegt niets over het totale aantal.
        </p>
        <div class="grafiek"><canvas ref="canvas" /></div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th rowspan="2">Jaar</th>
                <th class="num kop-groep" colspan="3">Met verblijf (% van jongeren met jeugdhulp)</th>
                <th class="num kop-groep" colspan="3">Jeugdbescherming (% van jongeren tot 18)</th>
              </tr>
              <tr>
                <th class="num">Eigen</th><th class="num">Regio</th><th class="num">NL</th>
                <th class="num">Eigen</th><th class="num">Regio</th><th class="num">NL</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in [...reeks].reverse()" :key="r.periode.code">
                <td>{{ r.periode.label }}<span v-if="statusBadge(r.periode)" class="status"> ({{ statusBadge(r.periode) }})</span></td>
                <td class="num">{{ pct1(r.verblijf) }}</td>
                <td class="num">{{ pct1(r.verblijfRegio) }}</td>
                <td class="num">{{ pct1(r.verblijfNl) }}</td>
                <td class="num">{{ pct1(r.jb) }}</td>
                <td class="num">{{ pct1(r.jbRegio) }}</td>
                <td class="num">{{ pct1(r.jbNl) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <Cijferuitleg v-if="velden.verblijf_aandeel" map="jeugd" :duiding="velden.verblijf_aandeel.duiding"
                      kop="Hoe is het aandeel verblijf berekend?" />
      </div>

      <div class="card blok" v-if="kosten.length">
        <div class="blok-kop"><h3>Wat de zware zorg kost</h3></div>
        <p class="inleiding">
          Lasten jeugd naar soort (Iv3). Deze splitsing bestaat pas vanaf 2025, toen ambulante hulp en
          hulp met verblijf elk eigen codes kregen. Eerdere jaren zijn niet op dezelfde manier te splitsen
          en staan hier daarom niet.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Soort</th>
                <template v-for="j in kosten" :key="j.jaar">
                  <th class="num">{{ j.soort }} {{ j.jaar }} (× € 1.000)</th>
                  <th class="num">Deel</th>
                </template>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in Object.keys(SOORT_LABEL)" :key="s">
                <td>{{ SOORT_LABEL[s] }}</td>
                <template v-for="j in kosten" :key="j.jaar">
                  <td class="num">{{ duizend(j.per[s]) }}</td>
                  <td class="num">{{ pct0(aandeel(j.per[s], j.totaal)) }}</td>
                </template>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <th>Totaal</th>
                <template v-for="j in kosten" :key="j.jaar">
                  <th class="num">{{ duizend(j.totaal) }}</th>
                  <th class="num">{{ euro(perInwoner(j.totaal, j.inw)) }} p.i.</th>
                </template>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="voet">
          De begroting is de primitieve. Gemeenten boeken niet allemaal op dezelfde codes; een post op nul
          kan betekenen dat de kosten elders staan. P.i.: per inwoner.
        </p>
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Eén kind meer of minder verschuift het beeld">
          <p>
            Bij twintig of dertig trajecten is een verandering van vijf een afrondingsstap van het CBS.
            Kijk daarom naar de richting over meerdere jaren en naar de regio, niet naar het verschil
            tussen twee peildata.
          </p>
        </Toelichting>
        <Toelichting kop="Weinig verblijf is niet vanzelf goed nieuws">
          <p>
            Een laag aandeel verblijf kan betekenen dat hulp thuis werkt. Het kan ook betekenen dat er geen
            plek is en kinderen wachten. Dat onderscheid staat niet in deze cijfers; het vraagt de
            wachtlijst- en casusinformatie van de regio en de aanbieders.
          </p>
        </Toelichting>
        <Toelichting kop="Wat hier bewust niet staat">
          <p>
            Incidenten en de kwaliteit van instellingen staan niet in open data per gemeente. Het toezicht
            daarop ligt bij de Inspectie Gezondheidszorg en Jeugd; haar rapporten zijn openbaar per
            instelling. Dit dashboard toont ze niet naast cijfers over enkele kinderen uit één gemeente.
          </p>
        </Toelichting>
      </div>

      <p class="bron">
        {{ peildatum.metadata.bron }} · {{ indicatoren?.metadata.bron }} · Iv3-levering van gemeenten aan het CBS ·
        CBS bijgewerkt {{ peildatum.metadata.cbs_gewijzigd }}
      </p>
    </template>

    <p v-else-if="!ontbreekt && !fout" class="leeg">Laden…</p>
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.kernzin { font-size: var(--letter-basis); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok-kop { display: flex; align-items: baseline; gap: 10px; margin-bottom: 6px; flex-wrap: wrap; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin: 8px 0 14px; max-width: var(--maat); }
.grafiek { height: 240px; margin-bottom: 16px; }
.tabel tr.hoofd td { font-weight: 600; }
.tabel .kop-groep { text-align: center; }
.tabel tfoot th { font-size: var(--letter-gewoon); font-weight: 600; padding: 6px 8px; border-top: 1px solid var(--border); text-align: left; }
.tabel tfoot th.num { text-align: right; font-variant-numeric: tabular-nums; }
.status { color: var(--text-muted); font-size: var(--letter-klein); }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; max-width: var(--maat); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
