<script setup lang="ts">
// Over- & onderschrijding: realisatie vs begroting-na-wijziging per
// programma, met de duidingsteksten uit de jaarstukken (capability
// 'duiding'). Zonder begrotingNW of jaarrekening: nette melding.
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, type FinData } from '@/lib/findata';
import Iv3Afwijking from '@/components/Iv3Afwijking.vue';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import { bedragK } from '@/lib/bedrag';

const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const fout = ref('');
const jaar = ref('');

const jaren = computed(() => {
  const jr = data.value?.fin.BASE_FIN.jaarrekening ?? {};
  const nw = data.value?.fin.BASE_FIN.begrotingNW ?? {};
  return Object.keys(jr).filter((j) => j in nw).sort();
});
const duiding = computed(() =>
  ((data.value?.fin.DUIDING ?? {}) as Record<string, Record<string, string>>)[jaar.value] ?? {});

const rijen = computed(() => {
  if (!data.value || !jaar.value) return [];
  const jr = (data.value.fin.BASE_FIN.jaarrekening as Record<string, Record<string, { l: number; b: number }>>)[jaar.value] ?? {};
  const nw = (data.value.fin.BASE_FIN.begrotingNW as Record<string, Record<string, { l: number; b: number }>>)[jaar.value] ?? {};
  return (data.value.fin.PROGRAMMAS ?? [])
    .filter((p) => jr[p.id] && nw[p.id])
    .map((p) => {
      const afwL = jr[p.id].l - nw[p.id].l;
      // Geen percentage op een kleine of negatieve basis. Onder €500k begroot
      // wordt elk verschil optisch dramatisch (+306% op €51k), en bij een
      // negatieve basis (dekkingsprogramma's boeken lasten weleens negatief)
      // draait het teken om: een stíjging van de lasten kleurde dan groen.
      // Het absolute bedrag ernaast blijft gewoon staan — dat is dan het getal.
      const pct = nw[p.id].l >= 500 ? (100 * afwL) / nw[p.id].l : null;
      return { id: p.id, naam: p.naam, begroot: nw[p.id].l, werkelijk: jr[p.id].l,
        afwijking: afwL, pct, duiding: duiding.value[p.id] ?? '' };
    });
});

const fmtK = bedragK;
const fmtPct = (v: number | null) =>
  v == null ? '–' : (v > 0 ? '+' : '') + v.toLocaleString('nl-NL', { maximumFractionDigits: 1 }) + '%';
// Drempels: >5% erboven rood, 2-5% oranje.
// Zonder percentage (kleine/negatieve basis) ook geen kleuroordeel.
// Binnen budget krijgt geen kleur: grijs is de basis, kleur is voor wat
// aandacht vraagt. Vroeger was dat groen, en
// dan had elke rij een kleur.
const klasse = (pct: number | null) =>
  pct == null ? '' : (pct > 5 ? 'neg' : pct > 2 ? 'mid' : pct < -10 ? 'mid' : '');
// De Iv3-kant staat in Iv3Afwijking.vue; die geeft de kernzin terug.
const kernzin = ref('');

async function laad() {
  if (!gemeente.actief) return;
  fout.value = ''; data.value = null;
  try {
    data.value = await laadFinData(gemeente.actief);
    jaar.value = jaren.value.at(-1) ?? '';
  } catch (e) { fout.value = e instanceof Error ? e.message : String(e); }
}
watch(() => gemeente.actief, laad, { immediate: true });
</script>

<template>
  <div v-if="fout" class="card"><span class="badge badge-orange">Geen data</span><p class="tekst">{{ fout }}</p></div>
  <div v-else-if="data">
    <h1 class="section-title">Over- &amp; onderschrijding — {{ data.manifest.naam }}</h1>
    <p class="section-sub">Lasten: realisatie tegen de begroting ná wijziging (het door de raad geautoriseerde budget) · × €1.000</p>

    <!-- Het antwoord bovenaan: wat structureel
         misgaat, vóór de tabellen. De onderbouwing staat onderaan bij
         "Structureel boven de raming". -->
    <p v-if="kernzin" class="kernzin">
      {{ kernzin }}</p>

    <PaginaUitleg>
      Per programma wat er in {{ jaar || 'het laatste afgesloten jaar' }} werkelijk is uitgegeven, naast
      wat de raad had geautoriseerd. <strong>Begroot (NW)</strong> is de begroting ná wijziging, dus
      inclusief alle tussentijdse besluiten; <strong>werkelijk</strong> komt uit de jaarrekening. De
      vergelijking gaat alleen over de <strong>lasten</strong> — een programma kan binnen budget blijven en
      toch nadelig uitpakken als de baten tegenvielen. Een afwijking is op zichzelf geen fout: fasering,
      een investering die niet doorging of een rijksbijdrage die later kwam, leveren hetzelfde percentage
      op als een echte overschrijding. Lees daarom de <strong>duiding</strong> ernaast; die komt
      onbewerkt uit de verschillenanalyse in de jaarstukken zelf.
    </PaginaUitleg>

    <div v-if="!jaren.length" class="card">
      <span class="badge badge-orange">Geen vergelijkbare jaren</span>
      <p class="tekst">Voor {{ data.manifest.naam }} is er geen jaar met én een jaarrekening én een begroting-na-wijziging.</p>
    </div>

    <div v-else class="card blok">
      <div class="blok-kop">
        <h3>Afwijking per programma</h3>
        <select v-model="jaar" class="keuze"><option v-for="j in jaren" :key="j" :value="j">{{ j }}</option></select>
      </div>
      <div class="tabel-wrap"><table class="tabel">
        <thead><tr><th scope="col">Programma</th><th scope="col" class="num">Begroot (NW)</th><th scope="col" class="num">Werkelijk</th><th scope="col" class="num">Afwijking</th><th scope="col" class="num">%</th><th scope="col">Duiding uit de jaarstukken</th></tr></thead>
        <tbody>
          <tr v-for="r in rijen" :key="r.id">
            <td>{{ r.naam }}</td>
            <td class="num">{{ fmtK(r.begroot) }}</td>
            <td class="num">{{ fmtK(r.werkelijk) }}</td>
            <td class="num">{{ fmtK(r.afwijking) }}</td>
            <td class="num" :class="klasse(r.pct)">{{ fmtPct(r.pct) }}</td>
            <td class="duiding">{{ r.duiding }}</td>
          </tr>
        </tbody>
      </table></div>
      <p class="tekst">Rood = lasten &gt;5% boven budget · oranje = 2–5% erboven of &gt;10% eronder (fasering) · duiding uit de verschillenanalyses van de jaarstukken zelf.</p>
    </div>

    <Iv3Afwijking v-if="gemeente.huidige?.code" :code="gemeente.huidige.code" :naam="data.manifest.naam"
                  @kern="kernzin = $event" />
  </div>
  <p v-else class="tekst">Laden…</p>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.keuze { padding: 6px 8px; font-size: var(--letter-klein); color: var(--text); background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.duiding { color: var(--text-muted); max-width: 420px; }
.pos { color: var(--green); }
.mid { color: var(--orange); }
.neg { color: var(--red); }
.tekst { color: var(--text-muted); font-size: var(--letter-klein); margin-top: 10px; }
.uitleg { color: var(--text-muted); font-size: var(--letter-gewoon); max-width: var(--maat); margin-bottom: 14px; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.code { display: inline-block; min-width: 3.2em; color: var(--text-muted); font-variant-numeric: tabular-nums; }
.subkop { font-size: var(--letter-gewoon); font-weight: 600; margin: 18px 0 4px; }
.structureel { margin: 8px 0 0 18px; font-size: var(--letter-gewoon); line-height: var(--regel-ruim); }
.totaalrij td { font-weight: 600; border-top: 1px solid var(--border); }
.noot { max-width: var(--maat); }
</style>
