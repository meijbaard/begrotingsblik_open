<script setup lang="ts">
// Gemeentefonds: accres-tracker (raming per circulaire vs realisatie),
// domeinvergelijking rijk/inzet en het circulaire-logboek. Capability 'gf'
// — nu alleen Woudenberg; andere gemeenten krijgen een nette melding.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, heeft, type FinData } from '@/lib/findata';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import ZieOok from '@/components/ZieOok.vue';
import { bedragK } from '@/lib/bedrag';
import { gemeentefondsKern } from '@/lib/kern';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();

interface GfData {
  ramingen: { label: string; kleur?: string; jaren: Record<string, number> }[];
  realisatie: Record<string, number>;
  clusters: { naam: string; rijk2026: number; inzet2025: number; inzet2024?: number; duiding?: string }[];
  logboek: { circ: string; effect: string; verwerkt?: string }[];
}

const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const fout = ref('');
const gf = computed(() => (data.value?.fin.GF_DATA ?? null) as GfData | null);

// Kernzin en de twee ramingen die kleur krijgen: lib/kern.ts (met toets).
const kern = computed(() => gemeentefondsKern(gemeente.huidige?.naam ?? data.value?.manifest.naam ?? '', gf.value));

const accresCanvas = ref<HTMLCanvasElement>();
const kleur = (n: string) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const fmtK = bedragK;

function teken() {
  wis();
  if (!accresCanvas.value || !gf.value) return;
  const jaren = [...new Set([
    ...gf.value.ramingen.flatMap((r) => Object.keys(r.jaren)),
    ...Object.keys(gf.value.realisatie),
  ])].sort();
  maak(accresCanvas.value, {
    type: 'line',
    data: {
      labels: jaren,
      datasets: [
        // Alleen de laatste begroting en de laatste raming daarna krijgen kleur;
        // de oudere circulaires zijn context en staan lichtgrijs en dun
        //. De kleur uit de data (r.kleur) wordt
        // daarom niet meer gebruikt: die gaf elke circulaire een eigen tint.
        ...gf.value.ramingen.map((r, i) => {
          const begroting = i === kern.value?.begroting;
          const laatste = i === kern.value?.laatste;
          const accent = begroting || laatste;
          return {
            label: r.label, data: jaren.map((j) => r.jaren[j] ?? null),
            borderColor: begroting ? kleur('--serie-1') : laatste ? kleur('--serie-7') : kleur('--text-muted') + '55',
            borderWidth: accent ? 2.5 : 1, pointRadius: accent ? 2 : 0,
            borderDash: [5, 4], tension: 0.2, spanGaps: true, order: accent ? 1 : 2,
          };
        }),
        // --serie-3 naast --serie-1 en --serie-7 (geen oranje: dat is de
        // signaalkleur). De realisatie is de enige doorgetrokken lijn en staat
        // ook op kleur los.
        { label: 'Realisatie', data: jaren.map((j) => gf.value!.realisatie[j] ?? null),
          borderColor: kleur('--serie-3'), borderWidth: 3, tension: 0.2, spanGaps: true, order: 0 },
      ],
    },
    options: { responsive: true, maintainAspectRatio: false, elements: { point: { radius: 2 } },
      scales: { y: { ticks: { callback: (v) => Number(v).toLocaleString('nl-NL') } } } },
  });
}

async function laad() {
  if (!gemeente.actief) return;
  fout.value = ''; data.value = null;
  try {
    data.value = await laadFinData(gemeente.actief);
    requestAnimationFrame(teken);
  } catch (e) { fout.value = e instanceof Error ? e.message : String(e); }
}
watch(() => gemeente.actief, laad, { immediate: true });
</script>

<template>
  <div v-if="fout" class="card"><span class="badge badge-orange">Geen data</span><p class="tekst">{{ fout }}</p></div>
  <div v-else-if="data">
    <h1 class="section-title">Gemeentefonds — {{ data.manifest.naam }}</h1>
    <p class="section-sub">Algemene uitkering: ramingen per circulaire naast de realisatie · × €1.000</p>

    <p v-if="heeft(data.manifest, 'gf') && kern?.zin" class="kernzin">{{ kern.zin }}</p>

    <PaginaUitleg>
      De algemene uitkering uit het gemeentefonds is de grootste inkomstenpost van
      {{ data.manifest.naam }}, en de omvang ervan verandert bij elke circulaire van het Rijk. De
      <strong>accres-tracker</strong> zet de geraamde reeksen (gestippeld, één per circulaire) naast de
      <strong>realisatie</strong> (dik): het verschil tussen die lijnen is wat het Rijk tussentijds heeft
      bijgesteld, niet wat de gemeente zelf heeft besloten. De <strong>domeinvergelijking</strong> legt per
      cluster de rijksverdeling naast de werkelijke inzet; dat is een rekenkundige vergelijking en geen
      bestedingsverplichting, want de uitkering is vrij besteedbaar. Het
      <strong>circulaire-logboek</strong> houdt bij welk effect elke circulaire had en of dat al in de
      begroting verwerkt is. Bedragen × €1.000.
    </PaginaUitleg>

    <div v-if="!heeft(data.manifest, 'gf') || !gf" class="card">
      <span class="badge badge-orange">Nog geen gemeentefonds-detail</span>
      <p class="tekst">Voor {{ data.manifest.naam }} zijn de circulaire-reeksen nog niet ingelezen.</p>
    </div>

    <template v-else>
      <div class="card blok">
        <div class="blok-kop"><h3>Accres-tracker <span class="eenheid">gestippeld = raming · dik = realisatie · in kleur de laatste begroting<template v-if="kern?.laatste != null"> en de laatste raming</template>, oudere circulaires grijs</span></h3></div>
        <div class="grafiek"><canvas ref="accresCanvas"></canvas></div>
      </div>

      <!-- Niet elke gemeente heeft het circulaire-rekenmodel (clusters) of
           een gevuld logboek; toon die blokken alleen als er data is. -->
      <div v-if="gf.clusters?.length" class="card blok">
        <div class="blok-kop"><h3>Domeinvergelijking <span class="eenheid">rijksverdeling vs werkelijke inzet · × €1.000</span></h3></div>
        <div class="tabel-wrap"><table class="tabel">
          <thead><tr><th scope="col">Cluster</th><th scope="col" class="num">Rijk 2026</th><th scope="col" class="num">Inzet 2025</th><th scope="col" class="num">Verschil</th><th scope="col">Duiding</th></tr></thead>
          <tbody>
            <tr v-for="c in gf.clusters" :key="c.naam">
              <td>{{ c.naam }}</td>
              <td class="num">{{ fmtK(c.rijk2026) }}</td>
              <td class="num">{{ fmtK(c.inzet2025) }}</td>
              <!-- Bewust géén rood/groen: de rijksverdeling is een rekenkundige
                   verdeelsleutel, geen budgetnorm — meer inzetten dan de sleutel
                   is een keuze, geen overschrijding. De kleur velde eerder een
                   oordeel dat de duiding ernaast expliciet weerspreekt. -->
              <td class="num">{{ fmtK(c.inzet2025 - c.rijk2026) }}</td>
              <td class="duiding">{{ c.duiding }}</td>
            </tr>
          </tbody>
        </table></div>
        <ZieOok pagina="structureel">dezelfde vergelijking over meerdere jaren, per inwoner en naast
          vergelijkbare gemeenten</ZieOok>
      </div>

      <div v-if="gf.logboek?.length" class="card blok">
        <div class="blok-kop"><h3>Circulaire-logboek</h3></div>
        <div v-for="l in gf.logboek" :key="l.circ" class="logregel">
          <strong>{{ l.circ }}</strong>
          <p class="tekst">{{ l.effect }}</p>
          <p v-if="l.verwerkt" class="tekst verwerkt">{{ l.verwerkt }}</p>
        </div>
      </div>
    </template>
  </div>
  <p v-else class="tekst">Laden…</p>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { margin-bottom: 12px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.grafiek { height: 300px; }
.duiding { color: var(--text-muted); max-width: 380px; }
.pos { color: var(--green); }
.neg { color: var(--red); }
.logregel { padding: 10px 0; border-bottom: 1px solid color-mix(in srgb, var(--border) 50%, transparent); font-size: var(--letter-gewoon); }
.verwerkt { font-style: italic; }
.tekst { color: var(--text-muted); font-size: var(--letter-gewoon); margin-top: 4px; }
</style>
