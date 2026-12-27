<script setup lang="ts">
// Structureel saldo: is er structureel ruimte of een structureel tekort?
//
// Vier blikken op dezelfde vraag, van het bestuurlijke beeld naar de oorzaak:
//   1. De ketting per begrotingsjaar: kaderbrief → primitieve begroting → na
//      wijziging → jaarrekening. Laat zien waar het "gevoel" van tekort vandaan
//      komt (de kaderbrief) en waar het jaar werkelijk eindigt (de rekening).
//   2. Elke meerjarenraming naast wat er later van terechtkwam, met het
//      BBV-structurele saldo zoals de gemeente het zelf rapporteert.
//   3. Het structurele rekeningresultaat: de rekening zonder het incidentele.
//   4. Per taakveld en per kostensoort: wat de primitieve begroting jaar na jaar
//      te laag of te hoog raamt (uit Iv3). Dat is het antwoord op de vraag wáár
//      er structureel ruimte of tekort zit.
//   5. De vergelijking: netto lasten per cluster naast de algemene uitkering die
//      het rekenmodel van BZK ervoor verdeelt, naast vergelijkbare gemeenten;
//      of andere gemeenten net zo (te laag) ramen; en het geoormerkte rijksgeld
//      per taakveld. Uit sectie.vergelijk, ook door genereer_structureel.mjs.
// Alles uit de sectie STRUCTUREEL (capability 'structureel'), gemaakt door
// scripts/genereer_structureel.mjs. Zonder die sectie: een terugvalkaart.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, heeft, type FinData } from '@/lib/findata';
import { bedragK } from '@/lib/bedrag';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import ZieOok from '@/components/ZieOok.vue';
import Terugval from '@/components/Terugval.vue';
import {
  ketting, kern, vintageJaren, structureelResultaat, sorteerReeksen, PATROON_TEKST,
  positie, ramingGewoon, sorteerAu,
  type Structureel, type Reeks, type Positie, type Kwartielen,
} from '@/lib/structureel';

const { maak, wis } = gebruikGrafieken();
const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const fout = ref('');

const s = computed(() => (data.value && heeft(data.value.manifest, 'structureel')
  ? (data.value.fin.STRUCTUREEL as Structureel | undefined) ?? null : null));

const rijen = computed(() => (s.value ? ketting(s.value) : []));
const kerncijfers = computed(() => kern(rijen.value, s.value?.iv3?.jaren.at(-4) ?? '0000'));
const vJaren = computed(() => vintageJaren(s.value?.vintages ?? []));
const rekeningJaren = computed(() => Object.keys(s.value?.rekening ?? {}).sort());
const clusters = computed(() => sorteerReeksen((s.value?.iv3?.clusters ?? []).filter((c) => !c.dekking)));
const dekking = computed(() => (s.value?.iv3?.clusters ?? []).filter((c) => c.dekking));
// De rij 'personeel en inhuur samen' bovenaan: los zeggen die twee weinig.
const kostensoorten = computed(() => {
  const k = s.value?.iv3?.kostensoorten ?? [];
  return [...k.filter((x) => x.samen), ...sorteerReeksen(k.filter((x) => !x.samen))];
});
const iv3Jaren = computed(() => s.value?.iv3?.jaren ?? []);

// ── Vergelijking met de rijksverdeling en andere gemeenten
const v = computed(() => s.value?.vergelijk ?? null);
const auJaren = computed(() => v.value?.au.jaren ?? []);
const laatste = computed(() => v.value?.au.laatste_rekening ?? null);
const auClusters = computed(() => (v.value && laatste.value ? sorteerAu(v.value.au.clusters, laatste.value) : []));
const ramingRijen = computed(() => [...(v.value?.raming.clusters ?? []).filter((x) => !x.dekking)]
  .sort((a, b) => Math.abs(b.eigen.pi ?? 0) - Math.abs(a.eigen.pi ?? 0)));
const ramingDekking = computed(() => (v.value?.raming.clusters ?? []).filter((x) => x.dekking));
const ramingLaatste = computed(() => v.value?.raming.jaren.slice(-4) ?? []);
const specJaren = computed(() => [...new Set((v.value?.specifiek ?? []).flatMap((t) => Object.keys(t.jaren)))].sort());
const isBegroting = (j: string) => auJaren.value.find((x) => x.jaar === j)?.soort === 'begroting';

const fmtR = (x: number | null | undefined) => (x == null ? '–'
  : x.toLocaleString('nl-NL', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const fmtE = (x: number | null | undefined, plus = false) => (x == null ? '–'
  : `${plus && x > 0 ? '+' : x < 0 ? '−' : ''}€ ${Math.abs(Math.round(x)).toLocaleString('nl-NL')}`);
const spreiding = (k: Kwartielen | null | undefined) => (k ? `midden van de groep: ${fmtR(k.p25)} tot ${fmtR(k.p75)} (n = ${k.n})` : '');
const POSITIE_TEKST: Record<Exclude<Positie, null>, string> = {
  hoger: 'meer dan vergelijkbare', lager: 'minder dan vergelijkbare', gelijk: 'als vergelijkbare',
};
const positieBadge = (p: Positie) => ({ 'badge-orange': p === 'hoger', 'badge-blue': p === 'lager', 'badge-grijs': p === 'gelijk' });
/** Verhouding netto/AU: boven 1 geeft de gemeente meer uit dan het rekenmodel verdeelt. */
const ratioKlasse = (x: number | null | undefined) => (x == null ? '' : x >= 1.15 ? 'neg' : x <= 0.85 ? 'pos' : '');

const fmt = (v: number | null | undefined) => bedragK(v ?? null);
const fmtPlus = (v: number | null | undefined) => bedragK(v ?? null, { plus: true });
/** Saldo: + is voordelig. */
const saldoKlasse = (v: number | null | undefined) => (v == null ? '' : v < 0 ? 'neg' : 'pos');
/** Afwijking in netto lasten: + is duurder dan geraamd, dus nadelig. */
const afwKlasse = (v: number | null | undefined, drempel = 75) =>
  (v == null || Math.abs(v) <= drempel ? 'stil' : v > 0 ? 'neg' : 'pos');
const patroonBadge = (r: Reeks) => ({
  'badge-red': r.patroon.soort === 'te_laag_geraamd',
  'badge-green': r.patroon.soort === 'te_hoog_geraamd',
  'badge-orange': r.patroon.soort === 'wisselend',
});
/** Voor de dekkingsmiddelen is "meer baten dan geraamd" voordelig; in netto
 *  lasten staat dat als een negatief getal. De tekst moet dan iets anders zeggen. */
const dekkingTekst = (r: Reeks) =>
  r.patroon.soort === 'te_hoog_geraamd' ? 'structureel hoger dan geraamd'
    : r.patroon.soort === 'te_laag_geraamd' ? 'structureel lager dan geraamd'
      : PATROON_TEKST[r.patroon.soort];

const vintageWaarde = (id: string, j: string) => s.value?.vintages.find((v) => v.id === id)?.saldo[j];
const rekVoor = (j: string) => rijen.value.find((r) => r.jaar === j)?.rek ?? null;

// ── Grafieken
const kettingCanvas = ref<HTMLCanvasElement>();
const clusterCanvas = ref<HTMLCanvasElement>();
const auCanvas = ref<HTMLCanvasElement>();
const kleur = (naam: string) => getComputedStyle(document.documentElement).getPropertyValue(naam).trim();
const asK = { ticks: { callback: (v: string | number) => Number(v).toLocaleString('nl-NL') } };

function teken() {
  wis();
  if (!s.value) return;
  const r = rijen.value;
  maak(kettingCanvas.value, {
    type: 'bar',
    data: {
      labels: r.map((x) => x.jaar),
      datasets: [
        { label: 'Kaderbrief / kadernota', data: r.map((x) => x.kader), backgroundColor: kleur('--serie-2') },
        { label: 'Primitieve begroting', data: r.map((x) => x.prim), backgroundColor: kleur('--serie-4') },
        { label: 'Na wijziging (najaarsnota)', data: r.map((x) => x.nw), backgroundColor: kleur('--serie-7') },
        { label: 'Jaarrekening', data: r.map((x) => x.rek), backgroundColor: kleur('--serie-1') },
      ],
    },
    options: { responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: true, position: 'bottom' },
        tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${fmt(c.parsed.y)}` } } },
      scales: { y: asK } },
  });

  const c = clusters.value.filter((x) => Math.abs(x.patroon.gemiddeld_laatste4) >= 50);
  maak(clusterCanvas.value, {
    type: 'bar',
    data: {
      labels: c.map((x) => x.naam),
      datasets: [{
        label: 'Gemiddelde afwijking laatste vier jaar',
        data: c.map((x) => x.patroon.gemiddeld_laatste4),
        backgroundColor: c.map((x) => (x.patroon.gemiddeld_laatste4 > 0 ? kleur('--red') : kleur('--green'))),
      }],
    },
    options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false },
        tooltip: { callbacks: { label: (ctx) => `${fmtPlus(ctx.parsed.x)} per jaar t.o.v. de primitieve begroting` } } },
      scales: { x: asK } },
  });

  const j = laatste.value;
  if (v.value && j) {
    const a = auClusters.value;
    maak(auCanvas.value, {
      type: 'bar',
      data: {
        labels: a.map((x) => x.naam),
        datasets: [
          { label: data.value?.manifest.naam ?? 'Eigen gemeente', data: a.map((x) => x.eigen[j]?.ratio ?? null),
            backgroundColor: kleur('--serie-1') },
          { label: 'Mediaan vergelijkbare gemeenten', data: a.map((x) => x.groep[j]?.ratio?.mediaan ?? null),
            backgroundColor: kleur('--text-muted') },
        ],
      },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: true, position: 'bottom' },
          tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${fmtR(ctx.parsed.x)} × de rijksverdeling` } } },
        scales: { x: { min: 0, ticks: { callback: (t: string | number) => fmtR(Number(t)) } } } },
    });
  }
}

async function laad() {
  if (!gemeente.actief) return;
  fout.value = '';
  data.value = null;
  try {
    data.value = await laadFinData(gemeente.actief);
    requestAnimationFrame(teken);
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
}
watch(() => gemeente.actief, laad, { immediate: true });
</script>

<template>
  <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

  <div v-else-if="data && !s">
    <h1 class="section-title">Structureel saldo — {{ data.manifest.naam }}</h1>
    <Terugval soort="ontbreekt">
      Voor {{ data.manifest.naam }} is de structurele analyse nog niet gemaakt. Daarvoor zijn de saldi uit de
      kaderbrieven, begrotingen en jaarstukken nodig (zie scripts/genereer_structureel.mjs).
    </Terugval>
  </div>

  <div v-else-if="data && s">
    <h1 class="section-title">Structureel saldo — {{ data.manifest.naam }}</h1>
    <p class="section-sub">{{ s.duiding.peildatum }} · × €1.000</p>

    <PaginaUitleg>
      Deze pagina zet vier blikken op dezelfde vraag naast elkaar. <strong>Eerst de ketting</strong>: per
      begrotingsjaar het saldo in de kaderbrief, de primitieve begroting, de begroting na de najaarsnota en
      de jaarrekening. <strong>Dan de meerjarenramingen</strong>: wat elk document voor de jaren erna
      verwachtte, met het structurele begrotingssaldo zoals de gemeente het zelf volgens het BBV rapporteert.
      <strong>Dan de rekening zonder het incidentele</strong>. <strong>Tot slot per taakveld en per
      kostensoort</strong> wat de primitieve begroting jaar na jaar te laag of te hoog raamt; dat komt uit de
      Iv3-levering aan het CBS. <strong>Daaronder de vergelijking</strong>: per cluster de uitgaven naast wat het
      rekenmodel van het gemeentefonds ervoor verdeelt, naast vergelijkbare gemeenten; of andere gemeenten net zo
      ramen; en welk deel van de lasten met geoormerkt rijksgeld is gedekt. Een saldo is baten min lasten: positief is voordelig. In de tabellen per
      taakveld staan netto lasten: positief betekent daar duurder dan geraamd. {{ s.duiding.hoe }}
    </PaginaUitleg>

    <!-- Het antwoord -->
    <div class="card blok antwoord">
      <div class="blok-kop"><h3>Het korte antwoord</h3></div>
      <div class="meta-grid">
        <div>
          <div class="meta-label">Jaarrekening {{ kerncijfers.jaren.at(0) }}–{{ kerncijfers.jaren.at(-1) }}</div>
          <div class="meta-waarde" :class="saldoKlasse(kerncijfers.rekeningGemiddeld)">{{ fmtPlus(kerncijfers.rekeningGemiddeld) }}</div>
          <div class="meta-sub">gemiddeld resultaat per jaar; {{ kerncijfers.rekeningTekorten }} van {{ kerncijfers.jaren.length }} jaar met tekort</div>
        </div>
        <div>
          <div class="meta-label">Primitieve begroting, zelfde jaren</div>
          <div class="meta-waarde">{{ fmtPlus(kerncijfers.primGemiddeld) }}</div>
          <div class="meta-sub">gemiddeld geraamd saldo bij de start van het jaar</div>
        </div>
        <div v-if="kerncijfers.kaderAantal">
          <div class="meta-label">Kaderbrieven en kadernota's</div>
          <div class="meta-waarde neg">{{ kerncijfers.kaderTekorten }} van {{ kerncijfers.kaderAantal }}</div>
          <div class="meta-sub">tonen voor hun eerste jaar een tekort</div>
        </div>
      </div>
      <p v-if="s.handwerk === false" class="tekst">Voor {{ data.manifest.naam }} staan hier de cijfers die voor
        elke gemeente uit de Iv3-levering aan het CBS en het rekenmodel van het gemeentefonds volgen. De saldi van de
        kaderbrieven en de begroting na wijziging, en de duiding uit de eigen P&amp;C-stukken, zijn nog niet
        overgenomen; daarom zijn die kolommen leeg.</p>
      <p class="tekst let-op"><strong>Let op</strong> Dit is een analyse van Begrotingsblik op de openbare stukken,
        geen standpunt van de gemeente. Waar de pagina zelf rekent, staat dat erbij.</p>
    </div>

    <!-- 1. De ketting -->
    <div class="card blok">
      <div class="blok-kop">
        <h3>Van kaderbrief tot jaarrekening <span class="eenheid">saldo na bestemming per begrotingsjaar · × €1.000</span></h3>
      </div>
      <div class="grafiek"><canvas ref="kettingCanvas" aria-label="Saldo per begrotingsjaar: kaderbrief, primitieve begroting, na wijziging en jaarrekening"></canvas></div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr>
              <th scope="col">Jaar</th><th scope="col" class="num">Kaderbrief</th><th scope="col" class="num">Primitief</th>
              <th scope="col" class="num">Na wijziging</th><th scope="col" class="num">Jaarrekening</th>
              <th scope="col" class="num">Rekening − primitief</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rijen" :key="r.jaar">
              <td>{{ r.jaar }}</td>
              <td class="num" :class="saldoKlasse(r.kader)" :title="r.kaderDoc ?? ''">{{ fmt(r.kader) }}</td>
              <td class="num" :class="saldoKlasse(r.prim)">{{ fmt(r.prim) }}</td>
              <td class="num" :class="saldoKlasse(r.nw)">{{ fmt(r.nw) }}</td>
              <td class="num sterk" :class="saldoKlasse(r.rek)">{{ fmt(r.rek) }}</td>
              <td class="num">{{ r.rek != null && r.prim != null ? fmtPlus(r.rek - r.prim) : '–' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="tekst">Primitieve begroting en jaarrekening uit de Iv3-levering (taakveld 0.11, resultaat na
        bestemming); kaderbrief en na wijziging uit de P&amp;C-stukken. Een leeg vak: het stuk zit niet in de set.</p>
      <p v-for="(n, j) in s.noten ?? {}" :key="j" class="tekst let-op"><strong>{{ j }}</strong> {{ n }}</p>
    </div>

    <!-- 2. Meerjarenramingen -->
    <div v-if="s.vintages.length" class="card blok">
      <div class="blok-kop">
        <h3>Wat elke meerjarenraming verwachtte <span class="eenheid">gepresenteerd saldo · S = structureel saldo (BBV) · × €1.000</span></h3>
      </div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr><th scope="col">Document</th><th v-for="j in vJaren" :key="j" scope="col" class="num">{{ j }}</th></tr>
          </thead>
          <tbody>
            <template v-for="v in s.vintages" :key="v.id">
              <tr>
                <td :title="v.toelichting ?? ''">{{ v.document }}<span v-if="v.toelichting" class="voetnoot"> · {{ v.toelichting }}</span></td>
                <td v-for="j in vJaren" :key="j" class="num" :class="saldoKlasse(vintageWaarde(v.id, j))">
                  {{ vintageWaarde(v.id, j) != null ? fmt(vintageWaarde(v.id, j)) : '' }}
                </td>
              </tr>
              <tr v-if="v.structureel" class="sub">
                <td>&nbsp;&nbsp;S — structureel saldo</td>
                <td v-for="j in vJaren" :key="j" class="num" :class="saldoKlasse(v.structureel[j])">
                  {{ v.structureel[j] != null ? fmt(v.structureel[j]) : '' }}
                </td>
              </tr>
            </template>
            <tr class="rekening">
              <td>Jaarrekening (werkelijk)</td>
              <td v-for="j in vJaren" :key="j" class="num sterk" :class="saldoKlasse(rekVoor(j))">
                {{ rekVoor(j) != null ? fmt(rekVoor(j)) : '' }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 3. Structureel rekeningresultaat -->
    <div v-if="rekeningJaren.length" class="card blok">
      <div class="blok-kop">
        <h3>De rekening zonder het incidentele <span class="eenheid">resultaat vóór bestemming = normale bedrijfsvoering + grondbedrijf + incidenteel · × €1.000</span></h3>
      </div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr>
              <th scope="col">Jaar</th><th scope="col" class="num">Na bestemming</th>
              <th scope="col" class="num">Vóór bestemming</th><th scope="col" class="num">Grondbedrijf</th>
              <th scope="col" class="num">Incidenteel</th><th scope="col" class="num">Normale bedrijfsvoering</th>
              <th scope="col" class="num">Kengetal structureel</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="j in rekeningJaren" :key="j">
              <td>{{ j }}</td>
              <td class="num" :class="saldoKlasse(s.rekening[j].resultaat)">{{ fmt(s.rekening[j].resultaat) }}</td>
              <td class="num">{{ fmt(s.rekening[j].resultaat_voor_bestemming) }}</td>
              <td class="num">{{ fmt(s.rekening[j].grondbedrijf) }}</td>
              <td class="num">{{ fmt(s.rekening[j].incidenteel) }}</td>
              <td class="num sterk" :class="saldoKlasse(structureelResultaat(s.rekening[j]))">{{ fmt(structureelResultaat(s.rekening[j])) }}</td>
              <td class="num" :class="saldoKlasse(s.rekening[j].exploitatieruimte)">{{ fmt(s.rekening[j].exploitatieruimte) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="tekst">Normale bedrijfsvoering, grondbedrijf en incidenteel staan zo in de resultaatbepaling van
        de jaarstukken. Het kengetal is de structurele exploitatieruimte als bedrag: structurele baten min
        structurele lasten plus structurele reservemutaties, uit de weerstandsparagraaf.</p>
    </div>

    <!-- 3b. Zonder Oekraïne -->
    <div v-if="s.rapportages?.length" class="card blok">
      <div class="blok-kop">
        <h3>Het verwachte overschot, met en zonder Oekraïne <span class="eenheid">stand na de najaarsnota · × €1.000</span></h3>
      </div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr><th scope="col">Jaar</th><th scope="col" class="num">Verwacht saldo</th><th scope="col" class="num">Opvang Oekraïne</th>
              <th scope="col" class="num">Zonder Oekraïne</th><th scope="col">Bron</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in s.rapportages" :key="r.jaar">
              <td>{{ r.jaar }}</td>
              <td class="num" :class="saldoKlasse(r.saldo)">{{ fmt(r.saldo) }}</td>
              <td class="num">{{ fmtPlus(r.oekraine) }}</td>
              <td class="num sterk" :class="saldoKlasse(r.zonder_oekraine)">{{ fmt(r.zonder_oekraine) }}</td>
              <td class="klein">{{ r.titel }}{{ r.berekend ? ' · zelf afgetrokken' : ' · staat zo in de nota' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 4. Per taakveld -->
    <div v-if="s.iv3" id="per-taakveld" class="card blok">
      <div class="blok-kop">
        <h3>Waar de begroting elk jaar naast zit: per taakveld
          <span class="eenheid">netto lasten, jaarrekening − primitieve begroting · + = duurder dan geraamd · × €1.000</span></h3>
      </div>
      <div class="grafiek hoog"><canvas ref="clusterCanvas" aria-label="Gemiddelde afwijking per taakveld over de laatste vier jaar"></canvas></div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr>
              <th scope="col">Taakvelden</th>
              <th v-for="j in iv3Jaren" :key="j" scope="col" class="num">{{ j }}</th>
              <th scope="col" class="num">Gem. laatste 4</th><th scope="col">Patroon</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in clusters" :key="c.id">
              <td :title="c.codes?.join(', ')">{{ c.naam }}<div v-if="c.toelichting" class="reeks-noot">{{ c.toelichting }}</div></td>
              <td v-for="j in iv3Jaren" :key="j" class="num" :class="afwKlasse(c.verschil[j])">{{ fmtPlus(c.verschil[j]) }}</td>
              <td class="num sterk" :class="afwKlasse(c.patroon.gemiddeld_laatste4)">{{ fmtPlus(c.patroon.gemiddeld_laatste4) }}</td>
              <td><span class="badge" :class="patroonBadge(c)">{{ PATROON_TEKST[c.patroon.soort] }}</span></td>
            </tr>
          </tbody>
          <tbody class="dekking">
            <tr><th scope="rowgroup" :colspan="iv3Jaren.length + 3">Algemene dekkingsmiddelen (− = meer opbrengst dan geraamd)</th></tr>
            <tr v-for="c in dekking" :key="c.id">
              <td :title="c.codes?.join(', ')">{{ c.naam }}<div v-if="c.toelichting" class="reeks-noot">{{ c.toelichting }}</div></td>
              <td v-for="j in iv3Jaren" :key="j" class="num" :class="afwKlasse(c.verschil[j])">{{ fmtPlus(c.verschil[j]) }}</td>
              <td class="num sterk" :class="afwKlasse(c.patroon.gemiddeld_laatste4)">{{ fmtPlus(c.patroon.gemiddeld_laatste4) }}</td>
              <td><span class="badge" :class="patroonBadge(c)">{{ dekkingTekst(c) }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="tekst let-op"><strong>Let op</strong> {{ s.duiding.let_op }}</p>
    </div>

    <!-- 5. Per kostensoort -->
    <div v-if="kostensoorten.length" class="card blok">
      <div class="blok-kop">
        <h3>En naar kostensoort <span class="eenheid">lasten, jaarrekening − primitieve begroting · + = meer uitgegeven · × €1.000</span></h3>
      </div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr>
              <th scope="col">Kostensoort</th>
              <th v-for="j in iv3Jaren" :key="j" scope="col" class="num">{{ j }}</th>
              <th scope="col" class="num">Gem. laatste 4</th><th scope="col">Patroon</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="k in kostensoorten" :key="k.id" :class="{ samen: k.samen }">
              <td :title="k.categorieen?.join(', ')">{{ k.naam }}<div v-if="k.toelichting" class="reeks-noot">{{ k.toelichting }}</div></td>
              <td v-for="j in iv3Jaren" :key="j" class="num" :class="afwKlasse(k.verschil[j])">{{ fmtPlus(k.verschil[j]) }}</td>
              <td class="num sterk" :class="afwKlasse(k.patroon.gemiddeld_laatste4)">{{ fmtPlus(k.patroon.gemiddeld_laatste4) }}</td>
              <td><span class="badge" :class="patroonBadge(k)">{{ PATROON_TEKST[k.patroon.soort] }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="tekst">Iv3-categorieën, zonder treasury (0.5) en reserves. Personeel en inhuur horen bij elkaar
        gelezen te worden: een onvervulde vacature is een meevaller op salarissen en vaak een tegenvaller op inhuur.</p>
    </div>

    <!-- 6. Naast de rijksverdeling -->
    <div v-if="v && laatste" id="rijksverdeling" class="card blok">
      <div class="blok-kop">
        <h3>Uitgaven naast de rijksverdeling
          <span class="eenheid">netto lasten ÷ algemene uitkering per cluster · 1,00 = wat het rekenmodel van het gemeentefonds verdeelt</span></h3>
      </div>
      <div class="grafiek hoog"><canvas ref="auCanvas" :aria-label="`Verhouding netto lasten en algemene uitkering per cluster in ${laatste}, eigen gemeente en mediaan van vergelijkbare gemeenten`"></canvas></div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr>
              <th scope="col">Cluster</th>
              <th v-for="j in auJaren" :key="j.jaar" scope="col" class="num" :title="`${j.soort} ${j.jaar} tegen de ${j.circulaire}`">{{ j.jaar }}{{ j.soort === 'begroting' ? ' B' : '' }}</th>
              <th scope="col" class="num">Netto {{ laatste }}</th><th scope="col" class="num">Rijk {{ laatste }}</th>
              <th scope="col" class="num">Verschil</th>
              <th scope="col" class="num">Vergelijkbaar</th><th scope="col" class="num">Alle</th>
              <th scope="col" class="num">Plaats</th><th scope="col">{{ laatste }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in [...auClusters, v.au.totaal]" :key="c.id" :class="{ totaal: c.id === 'totaal' }">
              <td :title="c.codes.join(', ')">{{ c.naam }}<div v-if="c.toelichting" class="reeks-noot">{{ c.toelichting }}</div></td>
              <td v-for="j in auJaren" :key="j.jaar" class="num" :class="[ratioKlasse(c.eigen[j.jaar]?.ratio), { stil: isBegroting(j.jaar) }]">{{ fmtR(c.eigen[j.jaar]?.ratio) }}</td>
              <td class="num">{{ fmt(c.eigen[laatste]?.netto) }}</td>
              <td class="num">{{ fmt(c.eigen[laatste]?.au) }}</td>
              <td class="num sterk">{{ c.eigen[laatste] ? fmtPlus(c.eigen[laatste]!.netto - c.eigen[laatste]!.au) : '–' }}</td>
              <td class="num" :title="spreiding(c.groep[laatste]?.ratio)">{{ fmtR(c.groep[laatste]?.ratio?.mediaan) }}</td>
              <td class="num" :title="spreiding(c.alle[laatste]?.ratio)">{{ fmtR(c.alle[laatste]?.ratio?.mediaan) }}</td>
              <td class="num klein">{{ c.alle[laatste]?.rang ?? '–' }} / {{ (c.alle[laatste]?.ratio?.n ?? 0) + 1 }}</td>
              <td>
                <span v-if="positie(c.eigen[laatste]?.ratio, c.groep[laatste]?.ratio?.mediaan)" class="badge"
                      :class="positieBadge(positie(c.eigen[laatste]?.ratio, c.groep[laatste]?.ratio?.mediaan))">
                  {{ POSITIE_TEKST[positie(c.eigen[laatste]?.ratio, c.groep[laatste]?.ratio?.mediaan)!] }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <details class="buren">
        <summary>Per vergelijkbare gemeente, {{ laatste }}</summary>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr><th scope="col">Cluster</th><th scope="col" class="num">{{ data.manifest.naam }}</th>
                <th v-for="n in v.groep.gemeenten" :key="n" scope="col" class="num">{{ n }}</th></tr>
            </thead>
            <tbody>
              <tr v-for="c in [...auClusters, v.au.totaal]" :key="c.id">
                <td>{{ c.naam }}</td>
                <td class="num sterk" :class="ratioKlasse(c.eigen[laatste]?.ratio)">{{ fmtR(c.eigen[laatste]?.ratio) }}</td>
                <td v-for="n in v.groep.gemeenten" :key="n" class="num" :class="ratioKlasse(c.buren.find((b) => b.naam === n)?.ratio)"
                    :title="c.buren.find((b) => b.naam === n) ? `${fmtE(c.buren.find((b) => b.naam === n)?.netto_pi)} netto per inwoner` : ''">
                  {{ fmtR(c.buren.find((b) => b.naam === n)?.ratio) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </details>
      <p class="tekst">Per cluster de netto lasten uit de Iv3-levering (jaarrekening; B = begroting) gedeeld door wat het
        rekenmodel van het gemeentefonds in de septembercirculaire van hetzelfde jaar aan de gemeente toekent. Netto is
        na specifieke rijksbijdragen zoals BUIG en de Oekraïne-vergoeding. Het rekenmodel is een
        <strong>verdeelsleutel, geen budget</strong>: de gemeente mag het geld vrij besteden, en het model verwacht dat
        een deel uit de eigen OZB komt. Daarom ligt het totaal bij de meeste gemeenten rond 1,0. Grondexploitatie,
        dekkingsmiddelen en reserves tellen niet mee. <strong>Vergelijkbaar</strong>:
        {{ v.groep.regel === 'vast' ? 'de vaste lijst buren' : `gemeenten met ${fmtR(v.groep.omvang[0])} tot ${fmtR(v.groep.omvang[1])} keer het inwonertal (${v.groep.jaar})` }}:
        {{ v.groep.gemeenten.join(', ') }}. <strong>Alle</strong>: de {{ v.aantal }} andere gemeenten in de Iv3-selectie
        (provincie Utrecht, Foodvalley en Holland Rijnland). Plaats 1 = de hoogste verhouding. Een cijfer dat
        rood is, ligt 15% of meer boven de rijksverdeling, groen 15% of meer eronder.</p>
    </div>

    <!-- 7. Ramen anderen ook zo? -->
    <div v-if="v && ramingRijen.length" class="card blok">
      <div class="blok-kop">
        <h3>Raamt {{ data.manifest.naam }} anders dan andere gemeenten?
          <span class="eenheid">jaarrekening − primitieve begroting, netto per inwoner, gemiddeld {{ ramingLaatste.at(0) }}–{{ ramingLaatste.at(-1) }} · + = duurder dan geraamd</span></h3>
      </div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr>
              <th scope="col">Taakvelden</th><th scope="col" class="num">{{ data.manifest.naam }}</th><th scope="col">Patroon</th>
              <th scope="col" class="num">Vergelijkbaar</th><th scope="col" class="num">Alle</th>
              <th scope="col" class="num">Ook te laag</th><th scope="col" class="num">Ook ruim</th><th scope="col">Oordeel</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in ramingRijen" :key="r.id">
              <td>{{ r.naam }}</td>
              <td class="num sterk" :class="afwKlasse(r.eigen.pi, 5)">{{ fmtE(r.eigen.pi, true) }}</td>
              <td><span v-if="r.eigen.soort" class="badge" :class="{ 'badge-red': r.eigen.soort === 'te_laag_geraamd', 'badge-green': r.eigen.soort === 'te_hoog_geraamd', 'badge-orange': r.eigen.soort === 'wisselend' }">{{ PATROON_TEKST[r.eigen.soort] }}</span></td>
              <td class="num" :title="r.groep.pi ? `${fmtE(r.groep.pi.p25, true)} tot ${fmtE(r.groep.pi.p75, true)}` : ''">{{ fmtE(r.groep.pi?.mediaan, true) }}</td>
              <td class="num" :title="r.alle.pi ? `${fmtE(r.alle.pi.p25, true)} tot ${fmtE(r.alle.pi.p75, true)}` : ''">{{ fmtE(r.alle.pi?.mediaan, true) }}</td>
              <td class="num klein">{{ r.alle.te_laag }} / {{ r.alle.n }}</td>
              <td class="num klein">{{ r.alle.te_hoog }} / {{ r.alle.n }}</td>
              <td>
                <span v-if="ramingGewoon(r) === 'gewoon'" class="badge badge-grijs">doen de meeste gemeenten</span>
                <span v-else-if="ramingGewoon(r) === 'eigen'" class="badge badge-orange">eigen patroon</span>
              </td>
            </tr>
          </tbody>
          <tbody class="dekking">
            <tr><th scope="rowgroup" colspan="8">Algemene dekkingsmiddelen (− = meer opbrengst dan geraamd)</th></tr>
            <tr v-for="r in ramingDekking" :key="r.id">
              <td>{{ r.naam }}</td>
              <td class="num sterk" :class="afwKlasse(r.eigen.pi, 5)">{{ fmtE(r.eigen.pi, true) }}</td>
              <td><span v-if="r.eigen.soort" class="badge" :class="{ 'badge-green': r.eigen.soort === 'te_hoog_geraamd', 'badge-orange': r.eigen.soort === 'wisselend' }">{{ r.eigen.soort === 'te_hoog_geraamd' ? 'structureel hoger dan geraamd' : PATROON_TEKST[r.eigen.soort] }}</span></td>
              <td class="num">{{ fmtE(r.groep.pi?.mediaan, true) }}</td>
              <td class="num">{{ fmtE(r.alle.pi?.mediaan, true) }}</td>
              <td class="num klein">{{ r.alle.te_laag }} / {{ r.alle.n }}</td>
              <td class="num klein">{{ r.alle.te_hoog }} / {{ r.alle.n }}</td>
              <td>
                <span v-if="ramingGewoon(r) === 'gewoon'" class="badge badge-grijs">doen de meeste gemeenten</span>
                <span v-else-if="ramingGewoon(r) === 'eigen'" class="badge badge-orange">eigen patroon</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="tekst">Dezelfde patroonregel als het blok per taakveld, maar per inwoner, zodat grote en kleine gemeenten
        vergelijkbaar zijn: structureel als minstens 70% van de jaren ({{ v.raming.jaren.at(0) }}–{{ v.raming.jaren.at(-1) }})
        dezelfde kant op afwijkt, met meer dan € {{ v.raming.drempel_pi }} per inwoner en meer dan 3%.
        <strong>Ook te laag / ook ruim</strong>: hoeveel van de andere gemeenten dat patroon hebben. Een patroon dat de
        meeste gemeenten delen, zegt iets over hoe gemeenten ramen (of over het Rijk), niet over deze gemeente.</p>
    </div>

    <!-- 8. Geoormerkt rijksgeld -->
    <div v-if="v?.specifiek.length" class="card blok">
      <div class="blok-kop">
        <h3>Geoormerkt rijksgeld per taakveld
          <span class="eenheid">specifieke rijksbijdragen (Iv3 B4.3.1) naast de netto lasten van hetzelfde taakveld · × €1.000</span></h3>
      </div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr><th scope="col">Taakveld</th><th v-for="j in specJaren" :key="j" scope="col" class="num">{{ j }}</th></tr>
          </thead>
          <tbody>
            <template v-for="t in v.specifiek" :key="t.taakveld">
              <tr>
                <td>{{ t.taakveld }} {{ t.naam }} — rijksbijdrage<div v-if="t.toelichting" class="reeks-noot">{{ t.toelichting }}</div></td>
                <td v-for="j in specJaren" :key="j" class="num" :class="{ stil: t.jaren[j]?.soort === 'begroting' }">{{ t.jaren[j] ? fmt(t.jaren[j].rijk) : '' }}</td>
              </tr>
              <tr class="sub">
                <td>&nbsp;&nbsp;netto lasten taakveld (− = overschot)</td>
                <td v-for="j in specJaren" :key="j" class="num" :class="t.jaren[j] && t.jaren[j].netto < 0 ? 'pos' : ''">{{ t.jaren[j] ? fmt(t.jaren[j].netto) : '' }}</td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <p class="tekst">Inkomensoverdrachten van het Rijk op een taakveld, zonder de algemene uitkering (0.7): specifieke
        uitkeringen, BUIG en vergoedingen op normbedragen. Zijn de netto lasten van het taakveld negatief, dan dekt het
        rijksgeld meer dan alle kosten op dat taakveld, en vloeit het verschil naar het resultaat. Taakvelden met minder
        dan € 100.000 per jaar staan er niet bij; het laatste jaar zonder rekening is de begroting (grijs).</p>
      <ZieOok pagina="spuks">wat er per regeling binnenkwam en wat er nog over is</ZieOok>
    </div>

    <nav class="bronvermelding" aria-label="Bronnen van deze pagina">
      <span class="kop">Bronnen</span>
      <ul>
        <li v-for="(b, id) in s.bron.register" :key="id">{{ b.titel }}<span v-if="b.bestand" class="klein"> — {{ b.bestand }}</span></li>
        <li v-if="s.bron.iv3">CBS, onbewerkte Iv3-data gemeenten ({{ s.bron.iv3.gemeentecode }}), primitieve begroting en jaarrekening</li>
        <li v-if="v">CBS, Iv3-data van {{ v.aantal }} andere gemeenten (provincie Utrecht, Foodvalley, Holland Rijnland)</li>
        <li v-for="j in auJaren" :key="j.jaar">BZK, rekenmodel {{ j.circulaire }}, blad “{{ j.blad }}”</li>
      </ul>
    </nav>
  </div>

  <p v-else class="fout-tekst">Laden…</p>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.grafiek { height: 280px; }
.grafiek.hoog { height: 360px; }
.meta-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; }
.meta-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.meta-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; }
.meta-sub { font-size: var(--letter-klein); color: var(--text-muted); }
.meta-waarde.pos { color: var(--green); }
.meta-waarde.neg { color: var(--red); }
.tabel-wrap { overflow-x: auto; margin-top: 14px; }
.tabel .sterk { font-weight: 600; }
.tabel td.stil { color: var(--text-muted); }
.tabel tr.sub td { color: var(--text-muted); font-style: italic; font-size: var(--letter-klein); }
.tabel tr.rekening td { border-top: 2px solid var(--border); }
.tabel tbody.dekking th { text-align: left; font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .04em;
  color: var(--text-muted); font-weight: 600; padding-top: 14px; }
.voetnoot, .klein { color: var(--text-muted); font-size: var(--letter-klein); }
.fout-tekst { color: var(--text-muted); font-size: var(--letter-gewoon); margin-top: 8px; }
.punten { display: grid; grid-template-columns: 1fr; gap: 4px 32px; margin-top: 16px; }
@media (min-width: 760px) { .punten { grid-template-columns: 1fr 1fr; } }
.punten > div { padding: 8px 0; border-top: 1px solid var(--border); }
.punten dt { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em;
  color: var(--text-muted); font-weight: 600; margin-bottom: 3px; }
.punten dd { margin: 0; font-size: var(--letter-gewoon); text-wrap: pretty; }
.tekst { color: var(--text-muted); font-size: var(--letter-gewoon); line-height: var(--regel-ruim); margin-top: 14px; text-wrap: pretty; }
.let-op { border-left: 2px solid var(--orange); padding: 2px 0 2px 12px; }
.let-op strong { color: var(--orange); font-weight: 600; }
.reeks-noot { font-size: var(--letter-klein); color: var(--text-muted); max-width: 46ch; margin-top: 2px; text-wrap: pretty; }
.tabel tr.samen td { border-bottom: 2px solid var(--border); font-weight: 600; }
.tabel tr.totaal td { border-top: 2px solid var(--border); font-weight: 600; }
.buren { margin-top: 12px; font-size: var(--letter-gewoon); }
.buren summary { cursor: pointer; color: var(--text-muted); }
.bronvermelding { margin: 8px 0 24px; font-size: var(--letter-klein); color: var(--text-muted); }
.bronvermelding .kop { font-weight: 600; text-transform: uppercase; font-size: var(--letter-klein); letter-spacing: .04em; }
.bronvermelding ul { margin: 6px 0 0; padding-left: 18px; }
</style>
