<script setup lang="ts">
// SPUK's & specifieke uitkeringen, gemeente-parametrisch en capability-gated
// ('spuk' — nu Woudenberg volledig en Baarn met een eerste vulling). De
// Woudenbergse dataset draagt type-indeling (declaratie/budget/plafond),
// jaarreeksen en prestatie-informatie; buurgemeenten leveren een kaler
// contract. Elke kolom en detailregel rendert alleen als het veld bestaat.
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, heeft, type FinData } from '@/lib/findata';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import { bedragK, bedragLeesbaarEuro } from '@/lib/bedrag';
import Terugval from '@/components/Terugval.vue';
import { spukBijleg, spukBijlegZin } from '@/lib/spuk';

interface SpukRij {
  code: string; codeHist?: string; dept?: string; type?: string; naam: string;
  doel?: string; thema?: string; looptijd?: string; rijksbijdrage?: number | null;
  besteed?: number | null; cumulatief?: number | null; restant?: number | null;
  jaren?: Record<string, number>; prestatie?: string; eind?: string;
  eindJaar?: number | string; noot?: string; noot2026?: string;
}
interface SpukType { label: string; uitleg: string }

const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const fout = ref('');

const types = computed(() => (data.value?.fin.SPUK_TYPES ?? null) as Record<string, SpukType> | null);
const alle = computed(() => (data.value?.fin.SPUK_DATA ?? []) as SpukRij[]);
const actief = computed(() => alle.value.filter((r) => r.eind !== 'ja'));
const archief = computed(() => alle.value.filter((r) => r.eind === 'ja'));

// Groepering: op type als de gemeente SPUK_TYPES kent, anders één platte lijst.
const groepen = computed(() => {
  if (!types.value) return actief.value.length ? [{ id: '', label: 'Regelingen', uitleg: '', rijen: actief.value }] : [];
  return Object.entries(types.value)
    .map(([id, t]) => ({ id, label: t.label, uitleg: t.uitleg, rijen: actief.value.filter((r) => r.type === id) }))
    .filter((g) => g.rijen.length);
});

const totaalBesteed = computed(() =>
  alle.value.reduce((som, r) => som + (r.besteed ?? 0), 0));
const totaalCumulatief = computed(() =>
  alle.value.reduce((som, r) => som + (r.cumulatief ?? 0), 0));

// SPUK_DATA staat in hele euro's. Op het scherm in de notatie van de rest
// van het dashboard: een los bedrag als
// "€ 3,9 mln", in de tabellen in duizenden ("€ 3.865k"). Tot de euro
// nauwkeurig was schijnprecisie naast pagina's die in duizenden rekenen.
const fmtLos = bedragLeesbaarEuro;
const fmtTabel = (v: number | null | undefined) => (v == null ? '–' : bedragK(v / 1000));

// Restant: alleen een negatief restant (overbesteed, de gemeente legt bij)
// krijgt kleur. Nog te besteden is gewoon: grijs.
const restantKlasse = (v: number | null | undefined) =>
  v == null || Math.round(v / 1000) >= 0 ? '' : 'neg';

// Het antwoord bovenaan: wat de gemeente zelf bijlegt.
// Zeker bij een negatief restant, voorzichtig bij besteed boven de bijdrage.
const kernzin = computed(() => (data.value && alle.value.length
  ? spukBijlegZin(data.value.manifest.naam, spukBijleg(alle.value)) : ''));

async function laad() {
  if (!gemeente.actief) return;
  fout.value = '';
  data.value = null;
  try {
    data.value = await laadFinData(gemeente.actief);
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
}
watch(() => gemeente.actief, laad, { immediate: true });
</script>

<template>
  <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

  <div v-else-if="data">
    <h1 class="section-title">SPUK's &amp; specifieke uitkeringen — {{ data.manifest.naam }}</h1>
    <p class="section-sub">
      SiSa-verantwoording aan het rijk, gegroepeerd naar financieringslogica ·
      {{ data.manifest.bron }}
    </p>

    <PaginaUitleg>
      SPUK's zijn <strong>specifieke uitkeringen</strong>: rijksgeld voor één omschreven doel, waarover
      de gemeente zich verantwoordt via de SiSa-bijlage bij de jaarrekening. <strong>Besteed</strong> is
      wat er in het laatst verantwoorde jaar aan een regeling is uitgegeven,
      <strong>cumulatief</strong> het totaal sinds de start van die regeling; die twee kolommen zijn dus
      niet bij elkaar op te tellen. Het <strong>restant</strong> is wat er van de toekenning openstaat:
      positief betekent nog te besteden, negatief dat er meer is uitgegeven dan het rijk vergoedt en de
      gemeente het verschil zelf draagt. Deze bedragen lopen ook mee in de gewone lasten en baten van de
      begroting; ze komen er niet bovenop.
    </PaginaUitleg>

    <div v-if="!heeft(data.manifest, 'spuk') || !alle.length" class="card">
      <span class="badge badge-orange">Nog geen SiSa-detail</span>
      <p class="fout-tekst">
        Voor {{ data.manifest.naam }} is het SiSa-detail nog niet ingevoerd.
      </p>
    </div>

    <template v-else>
      <p v-if="kernzin" class="kernzin">{{ kernzin }}</p>
      <div class="kpis">
        <div class="card kpi">
          <div class="kpi-label">Regelingen</div>
          <div class="kpi-waarde">{{ actief.length }}</div>
          <div class="kpi-sub">actief · {{ archief.length }} afgerond</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Besteed laatste jaar</div>
          <div class="kpi-waarde">{{ fmtLos(totaalBesteed) }}</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Cumulatief</div>
          <div class="kpi-waarde">{{ fmtLos(totaalCumulatief) }}</div>
        </div>
      </div>

      <div v-for="g in groepen" :key="g.id" class="card blok">
        <div class="blok-kop">
          <h3>{{ g.label }} <span class="eenheid">{{ g.rijen.length }} regelingen</span></h3>
        </div>
        <p v-if="g.uitleg" class="uitleg">{{ g.uitleg }}</p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col">Code</th><th scope="col">Regeling</th><th scope="col">Dept.</th>
                <th scope="col" class="num">Besteed</th><th scope="col" class="num">Cumulatief</th><th scope="col" class="num">Restant</th>
              </tr>
            </thead>
            <tbody>
              <template v-for="r in g.rijen" :key="r.code + r.naam">
                <tr>
                  <td class="code">{{ r.code }}</td>
                  <td>
                    <details class="detail">
                      <summary>{{ r.naam }}</summary>
                      <div class="detail-body">
                        <p v-if="r.doel"><strong>Doel:</strong> {{ r.doel }}</p>
                        <p v-if="r.looptijd"><strong>Looptijd:</strong> {{ r.looptijd }}</p>
                        <p v-if="r.rijksbijdrage != null"><strong>Rijksbijdrage:</strong> {{ fmtLos(r.rijksbijdrage) }}</p>
                        <p v-if="r.prestatie"><strong>Prestatie:</strong> {{ r.prestatie }}</p>
                        <p v-if="r.noot" class="noot">{{ r.noot }}</p>
                        <p v-if="r.noot2026" class="noot">{{ r.noot2026 }}</p>
                        <p v-if="r.codeHist" class="noot">{{ r.codeHist }}</p>
                      </div>
                    </details>
                  </td>
                  <td>{{ r.dept ?? '–' }}</td>
                  <td class="num">{{ fmtTabel(r.besteed) }}</td>
                  <td class="num">{{ fmtTabel(r.cumulatief) }}</td>
                  <td class="num" :class="restantKlasse(r.restant)">{{ fmtTabel(r.restant) }}</td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
      </div>

      <div v-if="archief.length" class="card blok">
        <div class="blok-kop">
          <h3>Afgeronde regelingen <span class="eenheid">{{ archief.length }}</span></h3>
        </div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr><th scope="col">Code</th><th scope="col">Regeling</th><th scope="col" class="num">Cumulatief</th><th scope="col" class="num">Afgerond in</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in archief" :key="r.code + r.naam">
                <td class="code">{{ r.code }}</td>
                <td>{{ r.naam }}<span v-if="r.noot" class="noot-inline"> — {{ r.noot }}</span></td>
                <td class="num">{{ fmtTabel(r.cumulatief) }}</td>
                <td class="num">{{ r.eindJaar ?? '–' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>

  <p v-else class="fout-tekst">Laden…</p>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.uitleg { font-size: var(--letter-klein); color: var(--text-muted); margin-bottom: 12px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 20px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; }
.kpi-sub { font-size: var(--letter-klein); color: var(--text-muted); }
.tabel td { padding: 6px 8px; border-bottom: 1px solid color-mix(in srgb, var(--border) 50%, transparent); vertical-align: top; }
.pos { color: var(--green); }
.neg { color: var(--red); }
.code { font-family: var(--mono); font-size: var(--letter-klein); color: var(--text-muted); }
.detail summary { cursor: pointer; list-style: none; }
.detail summary::after { content: ' ▸'; color: var(--text-muted); font-size: var(--letter-klein); }
.detail[open] summary::after { content: ' ▾'; }
.detail-body { margin-top: 6px; font-size: var(--letter-klein); color: var(--text-muted); display: grid; gap: 4px; }
.detail-body strong { color: var(--text); font-weight: 600; }
.noot { font-style: italic; }
.noot-inline { color: var(--text-muted); font-size: var(--letter-klein); }
.fout-tekst { color: var(--text-muted); font-size: var(--letter-gewoon); margin-top: 8px; }
</style>
