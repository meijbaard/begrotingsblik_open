<script setup lang="ts">
// Begroting & Rekening: alles komt uit data/gemeenten/<slug>/financien.json en wat
// er staat volgt de capabilities uit het manifest. Onderaan de Iv3-benchmark
// (CBS-rekeningen per taakveldgroep, € per inwoner). Een bedrag bijstellen gaat
// via een pull request met bron en reden; zie CONTRIBUTING.md.
import { ref, computed, watch, onBeforeUnmount } from 'vue';
import { laadJsData } from '@/lib/jsdata';
import { Chart } from '@/lib/chartthema';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, heeft, signaal, laatsteWaarde, grootteklasse, inGrootteklasse, kengetalTekst, type FinData } from '@/lib/findata';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import { bedragK, bedragLeesbaar } from '@/lib/bedrag';
import { financienKern, financienZin, saldoReeksGeldt } from '@/lib/kern';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import {
  laadIv3Index, laadIv3Taakvelden, laadIv3Gemeente, hoofdgroepTotalen, levering,
  inwonersVan, type Iv3Index, type Iv3Taakvelden, type Iv3Gemeente, type Iv3GemeenteInfo,
} from '@/lib/iv3';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();

const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const fout = ref('');
const boek = ref<'begroting' | 'begrotingNW' | 'jaarrekening'>('jaarrekening');
const jaar = ref('');

const BOEK_LABEL = {
  begroting: 'Primitieve begroting',
  begrotingNW: 'Begroting na wijziging',
  jaarrekening: 'Realisatie (jaarrekening)',
} as const;

const boeken = computed(() =>
  (Object.keys(BOEK_LABEL) as (keyof typeof BOEK_LABEL)[])
    .filter((b) => data.value?.fin.BASE_FIN[b]));
const jaren = computed(() => {
  const reeks = data.value?.fin.BASE_FIN[boek.value];
  return reeks ? Object.keys(reeks).sort() : [];
});
const cijfers = computed(() => {
  const reeks = data.value?.fin.BASE_FIN[boek.value] as
    Record<string, Record<string, { l: number; b: number }>> | undefined;
  return reeks?.[jaar.value] ?? null;
});
const programmas = computed(() =>
  (data.value?.fin.PROGRAMMAS ?? []).filter((p) => cijfers.value?.[p.id]));
const totaal = computed(() => {
  let l = 0; let b = 0;
  for (const p of programmas.value) {
    l += cijfers.value![p.id].l;
    b += cijfers.value![p.id].b;
  }
  return { l, b, saldo: b - l };
});
// De brug naar het gerapporteerde saldo. De programmaregels staan bij de ene
// gemeente vóór en bij de andere ná bestemming; het verschil met de
// saldo-reeks is (vrijwel geheel) het saldo van de reservemutaties. Zonder
// deze regel stonden twee getallen die allebei "saldo <jaar>" heten 10 cm
// uit elkaar op één scherm — bij De Bilt 2026 met tegengesteld teken
// (tabel −662, grafiek +73) — en las een bestuurder "onze begroting sluit
// niet" terwijl de vastgestelde begroting sluit.
//
// Alleen waar de saldoreeks bij het gekozen boekwerk hoort (saldoReeksGeldt):
// onder de primitieve begroting van een jaar met een jaarrekening stond
// anders het rekeningresultaat als "gerapporteerd saldo".
const gerapporteerd = computed(() => {
  const s = data.value?.fin.BASE_FIN.saldo?.[jaar.value];
  if (s == null || !saldoReeksGeldt(data.value?.fin.BASE_FIN, boek.value, jaar.value)) return null;
  const brug = s - totaal.value.saldo;
  return { saldo: s, brug, brugZichtbaar: Math.abs(brug) > 2 };
});
// Het antwoord bovenaan: het saldo van de laatste rekening
// en van de lopende begroting, in dezelfde zin en met dezelfde libfunctie als
// de startpagina — twee pagina's die over hetzelfde saldo iets anders zeggen,
// zijn er één te veel.
const kernzin = computed(() => {
  if (!data.value) return '';
  return financienZin(gemeente.huidige?.naam ?? data.value.manifest.naam,
    financienKern(data.value.fin.BASE_FIN, String(new Date().getFullYear())));
});
// Onder de kernzin, als de tabel een ander getal toont dan het saldo: de
// programma's samen tegen het gerapporteerde saldo van het gekozen jaar.
const brugZin = computed(() => {
  const g = gerapporteerd.value;
  if (!g || !g.brugZichtbaar) return '';
  const wat = boek.value === 'jaarrekening' ? `De jaarrekening ${jaar.value} sloot` : `De begroting ${jaar.value} sluit`;
  return `${wat} met ${bedragLeesbaar(Math.abs(g.saldo))} ${g.saldo >= 0 ? 'voordelig' : 'nadelig'}; `
    + `de programma's samen komen op ${bedragLeesbaar(totaal.value.saldo, { plus: true })}, `
    + `het verschil van ${bedragLeesbaar(g.brug, { plus: true })} komt uit mutaties in de reserves en overige dekking.`;
});

const saldoJaren = computed(() =>
  Object.keys(data.value?.fin.BASE_FIN.saldo ?? {}).sort());

const fmtK = bedragK;

// ── Grafieken (chart.js): opnieuw opbouwen bij elke data- of keuzewijziging.
const progCanvas = ref<HTMLCanvasElement>();
const saldoCanvas = ref<HTMLCanvasElement>();
const iv3Canvas = ref<HTMLCanvasElement>();
let iv3Chart: Chart | null = null;

// ── Iv3-benchmark: CBS-rekeningencijfers per taakveldgroep (€/inwoner) naast
//    de eigen jaarstukken. De eigen balken worden opgeteld uit TV_DATA per
//    0.x/1.x/…-prefix; de CBS-groep "bestuur en ondersteuning" telt reserves
//    en rekeningresultaat mee, en de 0.x-prefix hier dus ook — dat is de
//    CBS-indeling, geen fout.
interface Iv3 {
  metadata: { jaren: number[]; hoofdgroepen: string[]; taakvelden: Record<string, string>;
              regio_labels: Record<string, string>; bron: string };
  regios: Record<string, Record<string, Record<string, { l: number | null }>>>;
}
const iv3 = ref<Iv3 | null>(null);
const GROEP_PREFIX: Record<string, string> = {
  A041550: '0.', A041596: '1.', A041559: '2.', A041563: '3.', A041566: '4.',
  A041569: '5.', A041577: '6.', A041586: '7.', A041591: '8.',
};
const iv3Jaar = computed(() => iv3.value?.metadata.jaren.at(-1) ?? null);
// Alleen tonen als de gemeente taakvelddata heeft én de eigen jaarstukken een
// rekeningkolom voor het CBS-jaar kennen (TV_KOLOM heet rek<jaar>).
const iv3Kolom = computed(() => {
  const kolommen = (data.value?.fin.TV_KOLOM ?? {}) as Record<string, number>;
  return iv3Jaar.value != null ? kolommen[`rek${iv3Jaar.value}`] : undefined;
});
// Twee bronnen voor de eigen balken, in deze volgorde:
//   'jaarstukken' — TV_DATA uit de eigen bijlage uniforme taakvelden. Dat is
//                   het cijfer zoals de gemeente het zelf publiceerde en dus
//                   het meest herkenbaar; het bestaat alleen bij gemeenten met
//                   capability 'tv_data' én een rekeningkolom voor het CBS-jaar.
//   'iv3'         — de Iv3-levering aan het CBS uit data/iv3/. Bestaat voor
//                   elke opgehaalde gemeente en maakt deze grafiek dus ook
//                   bruikbaar voor gemeenten waarvan de taakveldbijlage nog
//                   niet is ingelezen. Herkomst staat in het label en in de
//                   noot: het is niet hetzelfde cijfer, want de Iv3-toerekening
//                   kan afwijken van de jaarstukken.
const iv3Land = ref<Iv3Index | null>(null);
const iv3Tv = ref<Iv3Taakvelden | null>(null);
const iv3Gem = ref<Iv3Gemeente | null>(null);
const iv3Info = ref<Iv3GemeenteInfo | null>(null);

const uitJaarstukken = computed(() =>
  Boolean(data.value && heeft(data.value.manifest, 'tv_data') && iv3Kolom.value !== undefined));
// De Iv3-levering van het CBS-benchmarkjaar; alleen bruikbaar als er voor dat
// jaar ook echt een jaarrekening ligt.
const iv3Levering = computed(() =>
  iv3Gem.value && iv3Jaar.value != null ? levering(iv3Gem.value, iv3Jaar.value, 'jaarrekening') : null);
const eigenBron = computed<'jaarstukken' | 'iv3' | null>(() =>
  uitJaarstukken.value ? 'jaarstukken' : (iv3Levering.value && iv3Tv.value ? 'iv3' : null));
const toonIv3 = computed(() => Boolean(data.value && iv3.value && eigenBron.value));

async function laadIv3() {
  if (!iv3.value) {
    try {
      iv3.value = await laadJsData<Iv3>('/data/benchmark_iv3.js', 'IV3_WB');
    } catch { /* sectie verbergt zichzelf */ }
  }
  // De eigen Iv3-levering: alleen nodig als de jaarstukken geen taakvelden
  // leveren. Ontbreekt data/iv3/ of ligt de gemeente buiten de selectie, dan
  // blijft de sectie gewoon verborgen — geen foutmelding op deze pagina.
  iv3Gem.value = null; iv3Info.value = null;
  if (uitJaarstukken.value) return;
  try {
    if (!iv3Land.value || !iv3Tv.value) {
      [iv3Land.value, iv3Tv.value] = await Promise.all([laadIv3Index(), laadIv3Taakvelden()]);
    }
    const info = iv3Land.value.gemeenten.find((g) => g.slug === gemeente.actief);
    if (!info) return;
    iv3Info.value = info;
    iv3Gem.value = await laadIv3Gemeente(info.code);
  } catch { /* sectie verbergt zichzelf */ }
}
const kleur = (naam: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(naam).trim();

function teken() {
  wis();
  requestAnimationFrame(tekenIv3);
  if (progCanvas.value && cijfers.value) {
    maak(progCanvas.value, {
      type: 'bar',
      data: {
        labels: programmas.value.map((p) => p.short ?? p.naam),
        datasets: [
          // Lasten grijs, baten de accentkleur: lasten zijn geen fout, dus geen
          // rood.
          { label: 'Lasten', data: programmas.value.map((p) => cijfers.value![p.id].l), backgroundColor: kleur('--text-muted') + '99' },
          { label: 'Baten', data: programmas.value.map((p) => cijfers.value![p.id].b), backgroundColor: kleur('--accent') + 'b3' },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false,
        scales: { y: { ticks: { callback: (v) => Number(v).toLocaleString('nl-NL') } } } },
    });
  }
  if (saldoCanvas.value && saldoJaren.value.length) {
    const saldo = data.value!.fin.BASE_FIN.saldo!;
    maak(saldoCanvas.value, {
      type: 'bar',
      data: {
        labels: saldoJaren.value,
        datasets: [{
          label: 'Resultaat (× €1.000)',
          data: saldoJaren.value.map((j) => saldo[j]),
          // Kleur alleen als signaal: een tekort valt op, een overschot blijft neutraal.
          backgroundColor: saldoJaren.value.map((j) => (saldo[j] >= 0 ? kleur('--text-muted') : kleur('--red')) + 'b3'),
        }],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
        scales: { y: { ticks: { callback: (v) => Number(v).toLocaleString('nl-NL') } } } },
    });
  }
}

async function laad() {
  if (!gemeente.actief) return;
  fout.value = '';
  data.value = null;
  try {
    data.value = await laadFinData(gemeente.actief);
    await laadIv3();
    // Voorkeursjaar: nieuwste jaar van het gekozen boekwerk; bestaat het
    // boekwerk niet voor deze gemeente, val terug op het eerste dat wél bestaat.
    if (!data.value.fin.BASE_FIN[boek.value]) boek.value = boeken.value[0] ?? 'begroting';
    jaar.value = jaren.value.at(-1) ?? '';
    requestAnimationFrame(teken);
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
}

// De Iv3-grafiek heeft een eigen referentie en niet de gedeelde `charts`-lijst:
// hij wordt vanuit twee plekken getekend (na `teken()` en bij het omzetten van
// de schakelaar), en zonder eigen opruiming maakte de tweede aanroep een
// tweede grafiek op hetzelfde canvas — "Canvas is already in use".
function tekenIv3() {
  iv3Chart?.destroy(); iv3Chart = null;
  if (!iv3Canvas.value || !toonIv3.value || !iv3.value || !data.value) return;
  const m = iv3.value.metadata;
  const jaarCbs = String(iv3Jaar.value);
  // Bij de Iv3-bron telt het CBS-inwonertal van dát jaar, niet het handmatige
  // getal uit het manifest: anders staat een levering van 2024 naast een
  // inwonertal van nu.
  const inwoners = eigenBron.value === 'iv3'
    ? (inwonersVan(iv3Info.value, iv3Jaar.value!) ?? data.value.manifest.inwoners)
    : data.value.manifest.inwoners;

  const uitEigenJaarstukken = (prefix: string) => {
    const tvData = data.value!.fin.TV_DATA as Record<string, { l: number[] }>;
    const kolom = iv3Kolom.value!;
    const somK = Object.entries(tvData)
      .filter(([code]) => code.startsWith(prefix))
      .reduce((s, [, d]) => s + (d.l?.[kolom] || 0), 0);
    return Math.round((somK * 1000) / inwoners);
  };
  const uitIv3Levering = (prefix: string) => {
    const totalen = hoofdgroepTotalen(iv3Levering.value!.taakvelden, iv3Tv.value!);
    const somK = totalen[prefix.replace('.', '')]?.l ?? 0;
    return Math.round((somK * 1000) / inwoners);
  };
  const eigenPerInw = eigenBron.value === 'iv3' ? uitIv3Levering : uitEigenJaarstukken;
  const groepen = m.hoofdgroepen;
  const labels = groepen.map((g) => (m.taakvelden[g] || g).replace(/^Totaal /, ''));
  const perRegio = (alias: string) =>
    groepen.map((g) => iv3.value!.regios[alias]?.[g]?.[jaarCbs]?.l ?? null);

  iv3Chart = new Chart(iv3Canvas.value, {
    type: 'bar',
    data: {
      labels,
      // Drie reeksen naast elkaar, dus de eerste drie slots in vaste volgorde.
      // De dekking is eraf: op 47% zakte de Nederland-balk naar 1,4:1 op de
      // witte kaart, en ook de andere twee halen hun getoetste contrast tegen
      // --surface alleen op volle sterkte.
      datasets: [
        { label: `${data.value.manifest.naam} (${eigenBron.value === 'iv3'
            ? `Iv3-levering aan CBS, rekening ${jaarCbs}` : `jaarstukken ${jaarCbs}`})`,
          data: groepen.map((g) => (GROEP_PREFIX[g] ? eigenPerInw(GROEP_PREFIX[g]) : null)),
          backgroundColor: kleur('--serie-1'), borderRadius: 4 },
        // Referentiegroep op inwonertal — De Bilt hoort zich niet te
        // spiegelen aan gemeenten van 10-20 duizend inwoners.
        { label: (m.regio_labels[grootteklasse(inwoners)] ?? grootteklasse(inwoners))
            + (inGrootteklasse(inwoners) ? '' : ' (dichtstbijzijnde klasse)'),
          data: perRegio(grootteklasse(inwoners)),
          backgroundColor: kleur('--serie-2'), borderRadius: 4 },
        { label: 'Nederland', data: perRegio('nederland'),
          backgroundColor: kleur('--serie-3'), borderRadius: 4 },
      ],
    },
    options: {
      indexAxis: 'y', responsive: true, maintainAspectRatio: false,
      plugins: { legend: { labels: { font: { size: 11 } } } },
      scales: {
        x: { title: { display: true, text: '€ per inwoner (lasten)' } },
        y: { ticks: { font: { size: 11 } }, grid: { display: false } },
      },
    },
  });
}

watch(() => gemeente.actief, laad, { immediate: true });
watch([toonIv3, eigenBron], () => requestAnimationFrame(tekenIv3));
watch([boek, jaar], () => {
  if (!jaren.value.includes(jaar.value)) jaar.value = jaren.value.at(-1) ?? '';
  requestAnimationFrame(teken);
});
onBeforeUnmount(() => { iv3Chart?.destroy(); });
</script>

<template>
  <div v-if="fout" class="card">
    <span class="badge badge-orange">Geen data</span>
    <p class="fout-tekst">{{ fout }}</p>
  </div>

  <div v-else-if="data">
    <h1 class="section-title">Begroting &amp; Rekening — {{ data.manifest.naam }}</h1>
    <p class="section-sub">
      {{ data.manifest.inwoners.toLocaleString('nl-NL') }} inwoners ·
      {{ data.manifest.bron }}
    </p>

    <p v-if="kernzin" class="kernzin">{{ kernzin }}</p>

    <PaginaUitleg>
      De programmacijfers van {{ data.manifest.naam }} op een rij, per boekwerk en per jaar te kiezen.
      Schakelen tussen <strong>primitieve begroting</strong>, <strong>begroting na wijziging</strong> — het
      budget dat de raad gedurende het jaar heeft geautoriseerd — en <strong>realisatie</strong> uit de
      jaarrekening kan, maar vergelijk alleen bedragen uit hetzelfde boekwerk; anders zet je een raming
      naast een uitkomst. Het <strong>saldo</strong> per programma is baten min lasten, dus positief is
      voordelig — maar let op: de optelling van de programma's is niet vanzelf het eindresultaat.
      Reservemutaties staan bij de ene gemeente ín de programma's en bij de andere erbuiten; waar dat
      verschil speelt, staat onder de tabel de brug naar het gerapporteerde saldo. Bedragen zijn
      × €1.000 en volgen de programma-indeling van deze gemeente, die per gemeente verschilt. De <strong>BBV-kengetallen</strong> zijn gekleurd volgens de
      VNG-signaleringswaarden: dat zegt iets over het risicoprofiel, niet over de kwaliteit van het beleid.
      De <strong>Iv3-benchmark</strong> onderaan legt de lasten per inwoner naast gemeenten van
      vergelijkbare grootte en naast Nederland, op de gestandaardiseerde taakveldindeling. Is de eigen
      taakveldbijlage nog niet ingelezen, dan komen die balken uit de Iv3-levering aan het CBS; de noot
      onder de grafiek zegt welke van de twee je ziet.
    </PaginaUitleg>

    <div class="card blok">
      <div class="blok-kop">
        <h3>Lasten en baten per programma <span class="eenheid">× €1.000</span></h3>
        <div class="keuzes">
          <select v-model="boek" class="keuze">
            <option v-for="b in boeken" :key="b" :value="b">{{ BOEK_LABEL[b] }}</option>
          </select>
          <select v-model="jaar" class="keuze">
            <option v-for="j in jaren" :key="j" :value="j">{{ j }}</option>
          </select>
        </div>
      </div>
      <p v-if="brugZin" class="brugzin">{{ brugZin }}</p>
      <div class="grafiek"><canvas ref="progCanvas"></canvas></div>
      <div class="tabel-wrap">
      <table class="tabel">
        <thead><tr><th scope="col">Programma</th><th scope="col" class="num">Lasten</th><th scope="col" class="num">Baten</th><th scope="col" class="num">Saldo</th></tr></thead>
        <tbody>
          <tr v-for="p in programmas" :key="p.id">
            <td>
              {{ p.naam }}
            </td>
            <td class="num">{{ fmtK(cijfers![p.id].l) }}</td>
            <td class="num">{{ fmtK(cijfers![p.id].b) }}</td>
            <td class="num">
              {{ fmtK(cijfers![p.id].b - cijfers![p.id].l) }}
            </td>
          </tr>
          <tr class="totaalrij">
            <td>Totaal programma's</td>
            <td class="num">{{ fmtK(totaal.l) }}</td>
            <td class="num">{{ fmtK(totaal.b) }}</td>
            <td class="num">{{ fmtK(totaal.saldo) }}</td>
          </tr>
          <template v-if="gerapporteerd && gerapporteerd.brugZichtbaar">
            <tr class="brugrij">
              <td colspan="3">Mutaties reserves en overige dekking <span class="eenheid">afgeleid: gerapporteerd saldo − programma's</span></td>
              <td class="num">{{ fmtK(gerapporteerd.brug) }}</td>
            </tr>
            <tr class="totaalrij">
              <td colspan="3">Gerapporteerd saldo {{ jaar }}</td>
              <td class="num" :class="{ neg: gerapporteerd.saldo < 0 }">{{ fmtK(gerapporteerd.saldo) }}</td>
            </tr>
          </template>
        </tbody>
      </table>
      </div>
    </div>

    <div v-if="saldoJaren.length" class="card blok">
      <div class="blok-kop"><h3>Jaarresultaat / begrotingssaldo <span class="eenheid">× €1.000</span></h3></div>
      <div class="grafiek"><canvas ref="saldoCanvas"></canvas></div>
    </div>

    <div v-if="heeft(data.manifest, 'kengetallen')" class="card blok">
      <!-- De weerstandsratio hoort niet bij de vijf BBV-kengetallen en kent
           geen VNG-signaleringswaarde: de grenzen komen uit de eigen nota
           weerstandsvermogen en verschillen per gemeente. Het label bij die
           rij zegt dat, zodat "wij zitten in het oranje volgens de VNG" nooit
           op de eigen streefwaarde gebaseerd wordt. -->
      <div class="blok-kop"><h3>BBV-kengetallen <span class="eenheid">VNG-signalering</span></h3></div>
      <div class="tabel-wrap">
      <table class="tabel">
        <thead><tr><th scope="col">Kengetal</th><th scope="col" class="num">Laatste realisatie</th><th scope="col" class="num">Laatste raming</th><th scope="col">Duiding</th></tr></thead>
        <tbody>
          <tr v-for="k in data.fin.KENGETALLEN" :key="k.id">
            <td>
              {{ k.naam }} <span class="eenheid">{{ k.eenheid }}</span>
              <span v-if="k.id === 'weerstand'" class="eenheid">· eigen streefwaarde, geen VNG-norm</span>
            </td>
            <td class="num" :class="signaal(k, laatsteWaarde(k.realisatie)?.waarde)">
              <template v-if="laatsteWaarde(k.realisatie)">
                {{ kengetalTekst(laatsteWaarde(k.realisatie)!.waarde) }}
                <span class="eenheid">({{ laatsteWaarde(k.realisatie)!.jaar }})</span>
              </template>
              <template v-else>–</template>
            </td>
            <td class="num" :class="signaal(k, laatsteWaarde(k.raming)?.waarde)">
              <template v-if="laatsteWaarde(k.raming)">
                {{ kengetalTekst(laatsteWaarde(k.raming)!.waarde) }}
                <span class="eenheid">({{ laatsteWaarde(k.raming)!.jaar }})</span>
              </template>
              <template v-else>–</template>
            </td>
            <td class="duiding">{{ k.duiding }}</td>
          </tr>
        </tbody>
      </table>
      </div>
    </div>
    <div v-if="toonIv3" class="card blok">
      <div class="blok-kop">
        <h3>Benchmark Iv3 <span class="eenheid">CBS-rekeningen · lasten per inwoner per taakveldgroep — rekening {{ iv3Jaar }}</span></h3>
      </div>
      <div class="grafiek grafiek-hoog"><canvas ref="iv3Canvas"></canvas></div>
      <p class="iv3-noot">
        Referentie: {{ iv3?.metadata.bron }}.
        <template v-if="eigenBron === 'jaarstukken'">
          De balken van {{ data.manifest.naam }} komen uit de eigen jaarstukken (bijlage uniforme taakvelden).
        </template>
        <template v-else>
          De balken van {{ data.manifest.naam }} komen uit de <strong>Iv3-levering aan het CBS</strong>, niet
          uit de eigen jaarstukken: de taakveldbijlage van deze gemeente is nog niet ingelezen. Het is dezelfde
          gemeente die levert, maar de Iv3-toerekening van overhead en kapitaallasten kan afwijken van de
          jaarstukken. Per inwoner is gerekend met het CBS-inwonertal van {{ iv3Jaar }}.
        </template>
        "Bestuur en ondersteuning" is inclusief mutaties reserves en rekeningresultaat, conform de
        CBS-indeling. Grondslagen kunnen licht verschillen — gebruik dit als indicatie, niet als afrekening.
      </p>
      <Cijferuitleg v-if="eigenBron === 'iv3' && iv3Gem" :duiding="iv3Gem.duiding" map="iv3" />
    </div>
  </div>

  <p v-else class="fout-tekst">Laden…</p>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.brugzin { font-size: var(--letter-gewoon); color: var(--text-muted); margin: 0 0 12px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.keuzes { display: flex; gap: 8px; }
.keuze { padding: 6px 8px; font-size: var(--letter-klein); color: var(--text); background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.grafiek { height: 260px; margin-bottom: 14px; }
.totaalrij td { font-weight: 700; border-top: 2px solid var(--border); }
.brugrij td { color: var(--text-muted); font-size: var(--letter-klein); }
.neg { color: var(--red); }
.mid { color: var(--orange); }
.duiding { color: var(--text-muted); max-width: 420px; }
.fout-tekst { color: var(--text-muted); font-size: var(--letter-gewoon); margin-top: 8px; }
@media (max-width: 768px) { .duiding { max-width: none; } }

/* Toegevoegd voor de Iv3-benchmark (13-08): hogere grafiek + bronnoot. */
.grafiek-hoog { height: 420px; }
.iv3-noot { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 10px; }

/* ── Een bedrag bijstellen ──────────────────────────────────────────────── */
</style>
