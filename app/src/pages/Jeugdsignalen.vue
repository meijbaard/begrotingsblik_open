<script setup lang="ts">
// Vroege signalen: openbare cijfers over de omgeving waarin kinderen
// opgroeien, vóórdat er jeugdzorg aan te pas komt. Drie thema's: omgeving
// (CBS), schoolverzuim (DUO) en gezondheid (GGD-monitor).
//
// CONTEXT, GEEN VERKLARING. Kinderarmoede, schooluitval, verzuim en jonge
// verdachten hangen op landelijk niveau samen met jeugdzorggebruik, maar op
// het niveau van één gemeente is dat verband zwak. De pagina zet ze naast
// elkaar en maakt er nooit één score van.
//
// STEEKPROEF IS GEEN TELLING. De GGD-cijfers komen uit een vragenlijst. Bij
// een kleine gemeente is het 95%-interval breed; de pagina toont het en zegt
// erbij of een verschil met de regio buiten die onzekerheid valt.
//
// ALLEEN WAT OPENBAAR IS. Thuiszitters, het bereik van de
// jeugdgezondheidszorg en aanvragen voor diagnostiek bestaan niet als open
// data per gemeente. Ze staan hier niet, ook niet geschat.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { gebruikJeugdKeuze } from '@/lib/jeugdkeuze';
import { laadIv3Index, type Iv3Index } from '@/lib/iv3';
import {
  laadSignalen, laatsteSignaal, signaalGroep, signaalInterval, mediaanVan, NEDERLAND, OntbrekendeData,
  signaalOordeel, SIGNAAL_RICHTING,
  type SignalenData, type Signaal, type SignaalOordeel,
} from '@/lib/jeugd';
import { PROVINCIE_CODE } from '@/lib/landelijk';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import Begrip from '@/components/Begrip.vue';

const { maak, wis } = gebruikGrafieken();
const k = gebruikJeugdKeuze();
const { gemeente } = k;

const data = ref<SignalenData | null>(null);
const index = ref<Iv3Index | null>(null);

// ── Waarmee vergelijken we ────────────────────────────────────────────────
// Nederland en de provincie hebben een eigen CBS-cijfer. Voor Regio Amersfoort
// en voor gemeenten van dezelfde omvang bestaat dat niet: daar tonen we de
// mediaan van de andere leden, zonder de eigen gemeente.
const provincie = computed(() => index.value?.gemeenten.find((g) => g.code === k.code.value)?.provincie ?? null);
const provincieCode = computed(() => {
  const c = provincie.value ? PROVINCIE_CODE[provincie.value] : undefined;
  return c && data.value?.gebieden[c] ? c : null;
});
const anderen = (soort: 'regio' | 'omvang' | 'jeugdregio') =>
  (k.groepen.value.find((g) => g.soort === soort)?.leden ?? []).filter((c) => c !== k.code.value);
const regioNaam = computed(() => k.groepen.value.find((g) => g.soort === 'regio')?.naam ?? null);
const omvangNaam = computed(() => k.groepen.value.find((g) => g.soort === 'omvang')?.naam ?? null);
const mediaan = (leden: string[], s: Signaal, p: string) => mediaanVan(leden.map((c) => waarde(c, s, p)));

// De keuze in de tabel: de drie groepen uit de rest van de sectie, plus de
// gemeenten van de eigen provincie.
type Keuze = 'jeugdregio' | 'regio' | 'omvang' | 'provincie';
const keuze = ref<Keuze>('jeugdregio');
const keuzes = computed(() => {
  const uit: { soort: Keuze; naam: string; leden: string[] }[] =
    k.groepen.value.map((g) => ({ soort: g.soort, naam: g.naam, leden: g.leden }));
  if (provincie.value && index.value) {
    const leden = index.value.gemeenten
      .filter((g) => g.provincie === provincie.value && data.value?.gebieden[g.code])
      .map((g) => g.code);
    if (leden.length > 1) uit.push({ soort: 'provincie', naam: `Provincie ${provincie.value}`, leden });
  }
  return uit;
});
const gekozen = computed(() => keuzes.value.find((x) => x.soort === keuze.value) ?? keuzes.value[0] ?? null);
const ontbreekt = ref(false);
const fout = ref('');

type Thema = 'omgeving' | 'verzuim' | 'gezondheid';
// pct1: een percentage dat de bron met één decimaal publiceert (GGD).
type Eenheid = 'pct' | 'pct1' | 'per10k' | 'per1000';
const THEMAS: { id: Thema; naam: string }[] = [
  { id: 'omgeving', naam: 'Omgeving (CBS)' },
  { id: 'verzuim', naam: 'Schoolverzuim (DUO)' },
  { id: 'gezondheid', naam: 'Gezondheid (GGD)' },
];
const thema = ref<Thema>('omgeving');

const BLOKKEN: { signaal: Signaal; thema: Thema; kop: string; eenheid: Eenheid; uitleg: string }[] = [
  { signaal: 'armoede', thema: 'omgeving', kop: 'Kinderen in armoede', eenheid: 'pct',
    uitleg: 'Aandeel kinderen tot 18 jaar in een huishouden onder de armoedegrens.' },
  { signaal: 'vsv', thema: 'omgeving', kop: 'Voortijdig schoolverlaters', eenheid: 'pct',
    uitleg: 'Aandeel jongeren van 12 tot 23 jaar dat het onderwijs verlaat zonder startkwalificatie.' },
  { signaal: 'verdachten_12_18', thema: 'omgeving', kop: 'Verdachten van 12 tot 18 jaar', eenheid: 'per10k',
    uitleg: 'Jongeren die als verdachte van een misdrijf zijn geregistreerd, per 10.000 leeftijdgenoten.' },
  { signaal: 'verdachten_18_23', thema: 'omgeving', kop: 'Verdachten van 18 tot 23 jaar', eenheid: 'per10k',
    uitleg: 'Jongvolwassenen die als verdachte zijn geregistreerd, per 10.000 leeftijdgenoten.' },
  { signaal: 'verzuim_relatief', thema: 'verzuim', kop: 'Relatief verzuim', eenheid: 'per1000',
    uitleg: 'Meldingen van ongeoorloofde afwezigheid per 1.000 leerplichtigen.' },
  { signaal: 'verzuim_absoluut', thema: 'verzuim', kop: 'Absoluut verzuim', eenheid: 'per1000',
    uitleg: 'Leerplichtigen die nergens staan ingeschreven, per 1.000.' },
  { signaal: 'ggd_gezondheid', thema: 'gezondheid', kop: 'Ervaren gezondheid (zeer) goed', eenheid: 'pct1',
    uitleg: 'Scholieren klas 2 en 4. Hoger is gunstiger.' },
  { signaal: 'ggd_gepest', thema: 'gezondheid', kop: 'Gepest op school', eenheid: 'pct1',
    uitleg: 'Scholieren klas 2 en 4, de afgelopen drie maanden minstens één keer.' },
  { signaal: 'ggd_bingedrinken', thema: 'gezondheid', kop: 'Bingedrinken', eenheid: 'pct1',
    uitleg: 'Scholieren klas 2 en 4: vijf of meer drankjes bij één gelegenheid, afgelopen vier weken.' },
  { signaal: 'ggd_mentaal', thema: 'gezondheid', kop: 'Goed ervaren mentale gezondheid', eenheid: 'pct1',
    uitleg: 'Jongvolwassenen 16 tot 26 jaar. Hoger is gunstiger.' },
  { signaal: 'ggd_stress', thema: 'gezondheid', kop: '(Heel) vaak gestrest', eenheid: 'pct1',
    uitleg: 'Jongvolwassenen 16 tot 26 jaar, afgelopen vier weken.' },
  { signaal: 'ggd_rondkomen', thema: 'gezondheid', kop: 'Moeite met rondkomen', eenheid: 'pct1',
    uitleg: 'Jongvolwassenen 16 tot 26 jaar.' },
];

// De GGD-regio van de gekozen gemeente: de eerlijkste vergelijking voor een
// GGD-cijfer, want dezelfde GGD deed daar het onderzoek.
const ggdCode = computed(() => {
  const c = k.code.value ? data.value?.gebieden[k.code.value]?.ggdregio : undefined;
  return c && data.value?.gebieden[c] ? c : null;
});
const ggdNaam = computed(() => (ggdCode.value ? data.value?.gebieden[ggdCode.value]?.naam ?? null : null));

// Het oordeel per kaart, en de telling erboven, rekenen met signaalOordeel
// (lib/jeugd.ts). De vergelijking: bij een GGD-cijfer de GGD-regio (dezelfde
// GGD deed daar het onderzoek; anders Nederland) met het 95%-interval; bij
// de tellingen van CBS en DUO de mediaan van de andere gemeenten in de
// samenwerkingsregio (anders Nederland).
const OORDEEL_KLASSE: Record<SignaalOordeel, string> = {
  ongunstiger: 'badge-orange', gunstiger: 'badge-blue', gelijk: 'badge-blue',
};
function oordeelTekst(o: SignaalOordeel, refNaam: string, metInterval: boolean): string {
  if (o === 'gelijk') return metInterval ? `Geen aantoonbaar verschil met ${refNaam}` : `Gelijk aan ${refNaam}`;
  return `${o === 'ongunstiger' ? 'Ongunstiger' : 'Gunstiger'} dan ${refNaam}`;
}

const perioden = (s: Signaal) => data.value?.metadata.perioden[signaalGroep(s)] ?? [];
const waarde = (code: string | null | undefined, s: Signaal, p: string) =>
  (code ? data.value?.gebieden[code]?.reeks[s]?.[p] : undefined) ?? null;
const label = (s: Signaal, code: string) => {
  const p = perioden(s).find((x) => x.code === code);
  if (!p) return code;
  // Schooljaren: '2024SJ00' is het schooljaar 2024/'25.
  return code.endsWith('SJ00') ? `${code.slice(0, 4)}/'${String(Number(code.slice(2, 4)) + 1).padStart(2, '0')}` : p.label;
};

const alleKaarten = computed(() => BLOKKEN.map((b) => {
  const eigen = laatsteSignaal(data.value, k.code.value, b.signaal);
  const p = eigen?.periode.code ?? null;
  const interval = p ? signaalInterval(data.value, k.code.value, b.signaal, p) : null;
  const ggd = p && ggdCode.value ? waarde(ggdCode.value, b.signaal, p) : null;
  const nl = p ? waarde(NEDERLAND, b.signaal, p) : null;
  const regio = p && regioNaam.value ? mediaan(anderen('regio'), b.signaal, p) : null;
  const isGgd = b.thema === 'gezondheid';
  const ref_ = isGgd ? ggd ?? nl : regio ?? nl;
  const refNaam = isGgd ? (ggd != null ? ggdNaam.value ?? 'de GGD-regio' : 'Nederland')
    : (regio != null ? `de mediaan van ${regioNaam.value}` : 'Nederland');
  const o = signaalOordeel(eigen?.waarde, ref_, SIGNAAL_RICHTING[b.signaal], interval);
  return {
    ...b,
    eigen,
    interval,
    ggd,
    oordeel: o,
    oordeelTekst: o ? oordeelTekst(o, refNaam, !!interval) : null,
    nl,
    provincie: p && provincieCode.value ? waarde(provincieCode.value, b.signaal, p) : null,
    regio,
    omvang: p && omvangNaam.value ? mediaan(anderen('omvang'), b.signaal, p) : null,
    periodeLabel: p ? label(b.signaal, p) : '',
  };
}));
const kaarten = computed(() => alleKaarten.value.filter((b) => b.thema === thema.value));

/** De telling boven de pillen, over alle drie de thema's. */
const telling = computed(() => {
  const met = alleKaarten.value.filter((b) => b.oordeel);
  const slecht = met.filter((b) => b.oordeel === 'ongunstiger');
  return { n: met.length, ongunstiger: slecht.length, namen: slecht.map((b) => b.kop.toLowerCase()) };
});

// Vergelijking: de gekozen groep, elk signaal in zijn eigen laatste periode.
const groepRijen = computed(() => {
  const leden = gekozen.value?.leden ?? [];
  return leden.map((c) => ({
    code: c, naam: data.value?.gebieden[c]?.naam ?? k.naamVan(c), eigen: c === k.code.value,
    w: Object.fromEntries(kaarten.value.map((b) =>
      [b.signaal, b.eigen ? waarde(c, b.signaal, b.eigen.periode.code) : null])) as Record<Signaal, number | null>,
  }))
    // Een opgeheven gemeente (Vianen) heeft geen enkel cijfer: geen rij met strepen.
    .filter((r) => r.eigen || Object.values(r.w).some((v) => v != null))
    .sort((a, b) => a.naam.localeCompare(b.naam, 'nl'));
});

/** Mediaan van de gekozen groep in de tabel, zonder de eigen gemeente. */
const groepMediaan = computed(() => Object.fromEntries(kaarten.value.map((b) => [b.signaal,
  b.eigen ? mediaan((gekozen.value?.leden ?? []).filter((c) => c !== k.code.value), b.signaal, b.eigen.periode.code) : null,
])) as Record<Signaal, number | null>);

// ── Grafieken: één per signaal, eigen gemeente tegen de vergelijkingen ────
const canvassen = ref<Record<string, HTMLCanvasElement | null>>({});
const zetCanvas = (s: string) => (el: unknown) => { canvassen.value[s] = el as HTMLCanvasElement | null; };
const kleur = (naam: string) => getComputedStyle(document.documentElement).getPropertyValue(naam).trim();
function teken() {
  wis();
  if (!data.value || !k.code.value) return;
  for (const b of kaarten.value) {
    const c = canvassen.value[b.signaal];
    const ps = perioden(b.signaal).filter((p) => waarde(k.code.value, b.signaal, p.code) != null
      || waarde(NEDERLAND, b.signaal, p.code) != null);
    if (!c || !ps.length) continue;
    if (ps.length === 1) { staaf(c, b); continue; }
    const reeks = (naam: string, waarden: (number | null)[], var_: string, streep = false) => ({
      label: naam, data: waarden,
      borderColor: kleur(var_), backgroundColor: kleur(var_), borderWidth: 2,
      pointRadius: streep ? 0 : 3, spanGaps: false, ...(streep ? { borderDash: [5, 4] } : {}),
    });
    const lijn = (naam: string, code: string, var_: string) =>
      reeks(naam, ps.map((p) => waarde(code, b.signaal, p.code)), var_);
    const med = (naam: string, leden: string[], var_: string) =>
      reeks(naam, ps.map((p) => mediaan(leden, b.signaal, p.code)), var_, true);
    const datasets = [lijn(k.eigen.value?.naam ?? 'Gemeente', k.code.value, '--serie-1'), lijn('Nederland', NEDERLAND, '--serie-3')];
    if (provincieCode.value && ps.some((p) => waarde(provincieCode.value, b.signaal, p.code) != null)) {
      datasets.push(lijn(`Provincie ${provincie.value}`, provincieCode.value, '--serie-4'));
    }
    if (regioNaam.value) datasets.push(med(`${regioNaam.value} (mediaan)`, anderen('regio'), '--serie-2'));
    if (omvangNaam.value) datasets.push(med('Vergelijkbare gemeenten (mediaan)', anderen('omvang'), '--serie-5'));
    maak(c, {
      type: 'line',
      data: {
        labels: ps.map((p) => label(b.signaal, p.code)),
        datasets,
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: { y: { beginAtZero: true, ticks: { callback: (v) => (b.eenheid.startsWith('pct') ? `${v}%` : String(v).replace('.', ',')) } } },
        plugins: { tooltip: { callbacks: { label: (x) => `${x.dataset.label}: ${x.parsed.y == null ? 'niet gepubliceerd' : toon(x.parsed.y, b.eenheid)}` } } },
      },
    });
  }
}

/** Eén meting (GGD): staven voor de gemeente en de vergelijkingen, met het
 *  interval van de gemeente in de tooltip. Een lijn met één punt zegt niets. */
function staaf(c: HTMLCanvasElement, b: (typeof kaarten.value)[number]) {
  if (!b.eigen) return;
  const p = b.eigen.periode.code;
  const rijen: [string, number | null, string][] = [[k.eigen.value?.naam ?? 'Gemeente', b.eigen.waarde, '--serie-1']];
  if (ggdNaam.value) rijen.push([ggdNaam.value, b.ggd, '--serie-4']);
  if (regioNaam.value) rijen.push([`${regioNaam.value} (mediaan)`, b.regio, '--serie-2']);
  if (omvangNaam.value) rijen.push(['Vergelijkbare gemeenten (mediaan)', b.omvang, '--serie-5']);
  rijen.push(['Nederland', waarde(NEDERLAND, b.signaal, p), '--serie-3']);
  maak(c, {
    type: 'bar',
    data: {
      labels: rijen.map((r) => r[0]),
      datasets: [{ label: b.kop, data: rijen.map((r) => r[1]), backgroundColor: rijen.map((r) => kleur(r[2])) }],
    },
    options: {
      responsive: true, maintainAspectRatio: false, indexAxis: 'y',
      scales: { x: { beginAtZero: true, ticks: { callback: (v) => `${v}%` } } },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (x) => {
          const v = toon(x.parsed.x, 'pct1');
          return x.dataIndex === 0 && b.interval ? `${v} (95%-interval ${toon(b.interval[0], 'pct1')} tot ${toon(b.interval[1], 'pct1')})` : v;
        } } },
      },
    },
  });
}

const toon = (v: number | null | undefined, e: Eenheid) =>
  v == null ? '—' : e === 'per10k'
    ? Math.round(v).toLocaleString('nl-NL')
    : `${v.toLocaleString('nl-NL', { minimumFractionDigits: e === 'pct' ? 0 : 1, maximumFractionDigits: 1 })}${e === 'per1000' ? '' : '%'}`;
const velden = computed(() => data.value?.metadata.velden ?? {});

async function laad() {
  await k.laad();
  try {
    data.value = await laadSignalen();
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
    return;
  }
  // Zonder Iv3-index weten we de provincie niet; dan valt alleen die vergelijking weg.
  try { index.value = await laadIv3Index(); } catch { /* geen provincie */ }
}
laad();

watch(() => k.code.value, () => { keuze.value = 'jeugdregio'; });
watch([data, index, thema, () => k.code.value, () => k.groepen.value, canvassen], () => teken(), { deep: true, flush: 'post' });
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Vroege signalen — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Armoede, schooluitval, verzuim, jonge verdachten en de gezondheid van jongeren, naast regio, provincie en Nederland</p>

    <PaginaUitleg>
      Jeugdzorg begint niet bij de zorg. Deze pagina toont openbare cijfers over de omgeving waarin
      kinderen opgroeien: van het CBS armoede, het verlaten van school zonder
      <Begrip sleutel="startkwalificatie" map="jeugd">startkwalificatie</Begrip> en jonge verdachten;
      van DUO het <Begrip sleutel="verzuim" map="jeugd">schoolverzuim</Begrip>; en uit de
      Gezondheidsmonitor van de GGD hoe jongeren hun gezondheid ervaren. Het zijn signalen bij het
      gesprek over preventie, geen verklaring voor het jeugdzorggebruik, en ze worden niet tot één
      score opgeteld. Thuiszitters en het bereik van de jeugdgezondheidszorg bestaan niet als open
      data per gemeente en staan hier dus niet.
    </PaginaUitleg>

    <Terugval v-if="fout || k.fout.value" soort="fout">{{ fout || k.fout.value }}</Terugval>
    <Terugval v-else-if="ontbreekt || k.ontbreekt.value" soort="ontbreekt">
      De signalen zijn nog niet opgehaald.
    </Terugval>
    <Terugval v-else-if="data && k.regios.value && !k.code.value" soort="ontbreekt" badge="Buiten de selectie">
      {{ gemeente.huidige?.naam }} staat niet in de selectie van de jeugdcijfers.
    </Terugval>

    <template v-else-if="data && k.eigen.value">
      <p v-if="telling.n" class="kernzin">
        <strong>{{ telling.ongunstiger ? telling.ongunstiger : 'Geen' }} van de {{ telling.n }}</strong> signalen
        {{ telling.ongunstiger <= 1 ? 'is' : 'zijn' }} ongunstiger dan de regio<template
          v-if="telling.ongunstiger && telling.ongunstiger <= 3">: {{ telling.namen.join(', ') }}</template>.
        <span class="sub-zin">
          GGD-cijfers tegen de GGD-regio, buiten de onzekerheid van de steekproef; de andere tegen de mediaan
          van de regio, met een marge van 3% voor afronding.
        </span>
      </p>
      <div class="pillen" role="group" aria-label="Thema">
        <button v-for="th in THEMAS" :key="th.id" class="pil" :class="{ actief: thema === th.id }"
                :aria-pressed="thema === th.id" @click="thema = th.id">{{ th.naam }}</button>
      </div>
      <p v-if="thema === 'gezondheid'" class="voet">
        Een steekproef: tussen haakjes het 95%-interval van {{ k.eigen.value.naam }}. Ligt het cijfer van
        de GGD-regio daarbinnen, dan is er geen aantoonbaar verschil, ook al lijken de getallen uiteen te lopen.
      </p>
      <p v-if="thema === 'verzuim'" class="voet">
        Meldingen die scholen bij de leerplichtambtenaar doen. Een gemeente die scherper meldt of beter
        registreert, scoort hoger zonder dat er meer verzuimd wordt. Een streep: minder dan vijf, niet
        gepubliceerd door DUO.
      </p>
      <div class="raster">
        <div v-for="b in kaarten" :key="b.signaal" class="card blok">
          <div class="blok-kop">
            <h3>{{ b.kop }}</h3>
            <span v-if="b.periodeLabel" class="badge badge-blue">{{ b.periodeLabel }}</span>
            <span v-if="b.oordeel" class="badge" :class="OORDEEL_KLASSE[b.oordeel]">{{ b.oordeelTekst }}</span>
          </div>
          <div class="kpi">
            <span class="kpi-waarde">{{ b.eigen ? toon(b.eigen.waarde, b.eenheid) : 'niet gepubliceerd' }}
              <span v-if="b.interval" class="kpi-interval">({{ toon(b.interval[0], 'pct1') }} – {{ toon(b.interval[1], 'pct1') }})</span>
            </span>
            <span class="kpi-noot">{{ b.uitleg }}</span>
          </div>
          <dl class="naast" v-if="b.eigen">
            <div v-if="b.ggd != null"><dt>{{ ggdNaam }}</dt><dd>{{ toon(b.ggd, b.eenheid) }}</dd></div>
            <div v-if="regioNaam"><dt>{{ regioNaam }}</dt><dd>{{ toon(b.regio, b.eenheid) }}</dd></div>
            <div v-if="omvangNaam"><dt>Vergelijkbare gemeenten</dt><dd>{{ toon(b.omvang, b.eenheid) }}</dd></div>
            <div v-if="provincieCode && b.provincie != null"><dt>Provincie {{ provincie }}</dt><dd>{{ toon(b.provincie, b.eenheid) }}</dd></div>
            <div><dt>Nederland</dt><dd>{{ toon(b.nl, b.eenheid) }}</dd></div>
          </dl>
          <div class="grafiek"><canvas :ref="zetCanvas(b.signaal)" /></div>
          <Cijferuitleg v-if="velden[b.signaal]" map="jeugd" :duiding="velden[b.signaal].duiding" kop="Hoe is dit geteld?" />
        </div>
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Vergelijken</h3></div>
        <div class="pillen" role="group" aria-label="Vergelijkingsgroep">
          <button v-for="g in keuzes" :key="g.soort" class="pil"
                  :class="{ actief: gekozen?.soort === g.soort }" @click="keuze = g.soort">
            {{ g.naam }}
          </button>
        </div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Gemeente</th>
                <th v-for="b in kaarten" :key="b.signaal" class="num">{{ b.kop }}<br><span class="sub">{{ b.periodeLabel }}</span></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in groepRijen" :key="r.code" :class="{ eigen: r.eigen }">
                <td>{{ r.naam }}</td>
                <td v-for="b in kaarten" :key="b.signaal" class="num">{{ toon(r.w[b.signaal], b.eenheid) }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <th>Mediaan van de anderen</th>
                <th v-for="b in kaarten" :key="b.signaal" class="num">{{ toon(groepMediaan[b.signaal], b.eenheid) }}</th>
              </tr>
              <tr v-if="ggdNaam && thema === 'gezondheid'">
                <th>{{ ggdNaam }}</th>
                <th v-for="b in kaarten" :key="b.signaal" class="num">{{ toon(b.ggd, b.eenheid) }}</th>
              </tr>
              <tr v-if="provincieCode && thema !== 'gezondheid'">
                <th>Provincie {{ provincie }}</th>
                <th v-for="b in kaarten" :key="b.signaal" class="num">{{ toon(b.provincie, b.eenheid) }}</th>
              </tr>
              <tr>
                <th>Nederland</th>
                <th v-for="b in kaarten" :key="b.signaal" class="num">{{ toon(b.nl, b.eenheid) }}</th>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="voet">
          Elk signaal in het laatste jaar waarvoor {{ k.eigen.value.naam }} een gepubliceerd cijfer heeft.
          Armoede, schoolverlaters en GGD-cijfers in procenten; verdachten per 10.000 leeftijdgenoten;
          verzuim per 1.000 leerplichtigen. Provincie, GGD-regio en Nederland zijn cijfers van de bron zelf.
          Voor {{ regioNaam ?? 'de samenwerkingsregio' }} en voor gemeenten van dezelfde omvang bestaat geen eigen cijfer; daar staat
          de mediaan van de andere gemeenten in de groep, voor zover die in de selectie zitten. Een streep:
          niet gepubliceerd door de bron.
        </p>
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Een gunstig cijfer hier voorspelt geen lage jeugdzorg">
          <p>
            Landelijk gaan armoede en schooluitval vaker samen met jeugdzorg. Voor één gemeente zegt dat
            weinig: het jeugdzorggebruik hangt ook af van hoe de toegang is ingericht, van verwijzers en
            van wat ouders en scholen vragen. Gebruik deze cijfers om te zien waar preventie kan
            aangrijpen, niet om het zorggebruik te verklaren.
          </p>
        </Toelichting>
        <Toelichting kop="Kleine gemeente, grote sprongen">
          <p>
            Bij een paar duizend jongeren verschuiven enkele kinderen het cijfer al zichtbaar, en het CBS
            rondt bovendien af. Kijk naar de richting over meerdere jaren.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom geen langdurig verzuim">
          <p>
            DUO publiceert ook langdurig relatief verzuim per gemeente, maar die aantallen springen bij
            de meeste gemeenten tussen nul en een handvol, ook bij grote. Dat zegt meer over hoe er
            geregistreerd wordt dan over de leerlingen; daarom staat het hier niet.
          </p>
        </Toelichting>
        <Toelichting kop="Wat hier niet staat">
          <p>
            Thuiszitters, het bereik van de jeugdgezondheidszorg, aanvragen voor diagnostiek en de
            instroom per school worden niet als open data per gemeente gepubliceerd. Dit dashboard neemt
            alleen openbare bronnen op en schat die cijfers niet.
          </p>
        </Toelichting>
      </div>

      <p class="bron">{{ data.metadata.bron }} · opgehaald {{ data.metadata.gegenereerd_op }}</p>
    </template>

    <p v-else-if="!ontbreekt && !fout" class="leeg">Laden…</p>
  </div>
</template>

<style scoped>
.raster { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(420px, 100%), 1fr)); gap: 20px; margin-bottom: 20px; }
.raster .blok { margin-bottom: 0; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 10px; margin-bottom: 6px; flex-wrap: wrap; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.kpi { display: flex; flex-direction: column; gap: 2px; margin: 8px 0 12px; }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 600; font-variant-numeric: tabular-nums; }
.kpi-noot { font-size: var(--letter-klein); color: var(--text-muted); }
.kpi-interval { font-size: var(--letter-gewoon); font-weight: 400; color: var(--text-muted); }
.naast { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 6px 14px; margin: 0 0 12px; }
.naast div { display: flex; justify-content: space-between; gap: 8px; font-size: var(--letter-klein); border-bottom: 1px solid var(--border); padding-bottom: 3px; }
.naast dt { color: var(--text-muted); }
.naast dd { font-variant-numeric: tabular-nums; font-weight: 600; }
.grafiek { height: 220px; margin-bottom: 8px; }
.kernzin { font-size: var(--letter-basis); line-height: var(--regel-ruim); margin: 0 0 8px; max-width: 72ch; text-wrap: pretty; }
.sub-zin { display: block; font-size: var(--letter-klein); color: var(--text-muted); margin-top: 2px; }
.pillen { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 12px; }
.tabel tr.eigen td { font-weight: 600; }
.tabel .sub { font-weight: 400; text-transform: none; letter-spacing: 0; }
.tabel tfoot th { font-size: var(--letter-gewoon); font-weight: 500; padding: 6px 8px; border-top: 1px solid var(--border); text-align: left; }
.tabel tfoot th.num { text-align: right; font-variant-numeric: tabular-nums; }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; max-width: var(--maat); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
