<script setup lang="ts">
// Gemeenschappelijke regelingen onder Financiën: wat betaalt déze gemeente
// aan haar regelingen? Alleen de regelingen waarin de gemeente deelneemt (= in
// de bijdragentabel van de GR-begroting staat) worden getoond.
import { ref, computed, onMounted } from 'vue';
import { laadJsData } from '@/lib/jsdata';
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import { bedragK, bedragLeesbaarEuro } from '@/lib/bedrag';
import Terugval from '@/components/Terugval.vue';

const gemeente = useGemeente();

interface GrCijfers {
  naam: string; jaar: number; bron: string; omschrijving: string; noot?: string;
  totaal: Record<string, number>; bijdragen: Record<string, Record<string, number>>;
}
const alle = ref<Record<string, GrCijfers>>({});
const fout = ref('');
const open = ref<Record<string, boolean>>({});

// Een `window.NAAM = …`-databestand als gegevens lezen, zonder het uit te
// voeren (lib/jsdata.ts; geen 'unsafe-eval' in de CSP nodig).
const laadGlobal = laadJsData;

onMounted(async () => {
  try { alle.value = await laadGlobal('/data/regio_gr_cijfers.js', 'REGIO_GR_CIJFERS'); }
  catch (e) { fout.value = e instanceof Error ? e.message : String(e); }
});

// Deelname = de gemeente staat in de bijdragentabel van de regeling.
const deelnames = computed(() => {
  const naam = gemeente.huidige?.naam ?? '';
  return Object.entries(alle.value)
    .filter(([, gr]) => naam in gr.bijdragen)
    .map(([id, gr]) => ({ id, ...gr }));
});

const jarenVan = (gr: GrCijfers) => Object.keys(gr.totaal).sort();
const eigenBijdrage = (gr: GrCijfers) => {
  const per = gr.bijdragen[gemeente.huidige?.naam ?? ''] ?? {};
  const jaar = jarenVan(gr)[0];
  return { jaar, bedrag: per[jaar] };
};
const bijdragenGesorteerd = (gr: GrCijfers) => {
  const eigen = gemeente.huidige?.naam ?? '';
  const jaar = jarenVan(gr)[0];
  return Object.entries(gr.bijdragen)
    .map(([naam, per]) => ({ naam, per }))
    .sort((a, b) => Number(b.naam === eigen) - Number(a.naam === eigen)
      || (b.per[jaar] ?? 0) - (a.per[jaar] ?? 0));
};
// De GR-cijfers staan in hele euro's. Een los bedrag (kernzin, kaarten) als
// "€ 6,5 mln", de deelnemerstabel in duizenden — dezelfde notatie als de rest
// van het dashboard.
const fmtLos = bedragLeesbaarEuro;
const fmtTabel = (v: number | null | undefined) => (v == null ? '–' : bedragK(v / 1000));
</script>

<template>
  <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>
  <div v-else>
    <h1 class="section-title">Gemeenschappelijke regelingen — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      De bijdrage van {{ gemeente.huidige?.naam }} aan haar regelingen, uit de eigen GR-begrotingen
    </p>

    <PaginaUitleg>
      Per regeling waarin {{ gemeente.huidige?.naam }} deelneemt staat hier de <strong>bijdrage</strong>
      die de gemeente betaalt, naast het totaal van alle deelnemers en het aantal deelnemers. De
      bedragen komen uit de <strong>begroting van de regeling zelf</strong> en niet uit de
      gemeentebegroting: het is dus een geraamd bedrag voor het genoemde jaar, geen gerealiseerde
      uitgave. Het <strong>totaal</strong> is de som van de deelnemersbijdragen en niet de hele
      begroting van de regeling — die heeft meestal ook rijksmiddelen en eigen opbrengsten. Alleen
      regelingen waarvan de begroting is ingelezen verschijnen hier, dus de optelsom is geen volledig
      beeld van wat de gemeente aan samenwerking uitgeeft.
    </PaginaUitleg>

    <p v-if="!deelnames.length" class="tekst leeg">
      Nog geen GR-begrotingen beschikbaar voor {{ gemeente.huidige?.naam }} —
      regelingen komen hier te staan zodra hun cijfers zijn toegevoegd.
    </p>

    <!-- Het antwoord bovenaan: wat alle regelingen
         samen kosten, vóór de kaart per regeling. -->
    <p v-if="deelnames.length > 1" class="kernzin">
      Samen {{ fmtLos(deelnames.reduce((t, gr) => t + (eigenBijdrage(gr).bedrag ?? 0), 0)) }} aan
      {{ deelnames.length }} gemeenschappelijke regelingen, volgens de laatste begroting van elke regeling.
    </p>

    <div v-for="gr in deelnames" :key="gr.id" class="card blok">
      <div class="blok-kop">
        <h3>{{ gr.naam }} <span class="eenheid">begroting {{ gr.jaar }}</span></h3>
      </div>
      <div class="kpis">
        <div class="kpi">
          <span class="kpi-label">Bijdrage {{ gemeente.huidige?.naam }} · {{ eigenBijdrage(gr).jaar }}</span>
          <span class="kpi-waarde">{{ fmtLos(eigenBijdrage(gr).bedrag) }}</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">Totale bijdragen · {{ jarenVan(gr)[0] }}</span>
          <span class="kpi-waarde">{{ fmtLos(gr.totaal[jarenVan(gr)[0]]) }}</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">Deelnemers</span>
          <span class="kpi-waarde">{{ Object.keys(gr.bijdragen).length }}</span>
        </div>
      </div>
      <p class="tekst omschrijving">{{ gr.omschrijving }}</p>

      <button class="pil" @click="open[gr.id] = !open[gr.id]">
        {{ open[gr.id] ? 'Verberg' : 'Toon' }} alle deelnemersbijdragen
      </button>
      <div v-if="open[gr.id]" class="tabel-wrap">
        <table class="gr-tabel">
          <thead>
            <tr><th scope="col">Gemeente</th><th scope="col" v-for="j in jarenVan(gr)" :key="j" class="num">{{ j }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="rij in bijdragenGesorteerd(gr)" :key="rij.naam"
                :class="{ eigen: rij.naam === gemeente.huidige?.naam }">
              <td>{{ rij.naam }}</td>
              <td v-for="j in jarenVan(gr)" :key="j" class="num">{{ fmtTabel(rij.per[j]) }}</td>
            </tr>
            <tr class="totaal">
              <td>Totaal</td>
              <td v-for="j in jarenVan(gr)" :key="j" class="num">{{ fmtTabel(gr.totaal[j]) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="tekst bronregel">Bron: {{ gr.bron }}<template v-if="gr.noot"> · {{ gr.noot }}</template></p>
    </div>
  </div>
</template>

<style scoped>
.kernzin { font-size: var(--letter-basis); line-height: var(--regel-ruim); margin: 0 0 14px; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.kpis { display: flex; gap: 28px; flex-wrap: wrap; margin: 12px 0; }
.kpi-label { display: block; font-size: var(--letter-klein); color: var(--text-muted); text-transform: uppercase; letter-spacing: .04em; }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; font-variant-numeric: tabular-nums; }
.omschrijving { font-size: var(--letter-gewoon); margin-bottom: 12px; }
/* Alleen de afwijking van base.css: deze uitklapknop staat onder de lopende
   tekst van een kaart en blijft daarom een maat kleiner. */
.pil { padding: 5px 12px; font-size: var(--letter-klein); }
.tabel-wrap { overflow-x: auto; margin-top: 12px; }
.gr-tabel { border-collapse: collapse; font-size: var(--letter-gewoon); min-width: 420px; }
.gr-tabel th { text-align: left; color: var(--text-muted); font-weight: 600; padding: 6px 14px 6px 0;
  border-bottom: 1px solid var(--border); }
.gr-tabel td { padding: 4px 14px 4px 0; border-bottom: 1px solid color-mix(in srgb, var(--border) 50%, transparent); }
.gr-tabel .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.gr-tabel tr.eigen td { font-weight: 700; color: var(--accent-light); }
.gr-tabel tr.totaal td { font-weight: 700; border-top: 2px solid var(--border); border-bottom: none; }
.bronregel { margin-top: 10px; }
.tekst { color: var(--text-muted); font-size: var(--letter-klein); }
.leeg { font-size: var(--letter-gewoon); }
</style>
