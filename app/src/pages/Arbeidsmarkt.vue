<script setup lang="ts">
// Arbeidsmarkt, gemeente-parametrisch: de WW-indexreeks van de arbeidsmarkt-
// regio naast Nederland, de maandreeksen van de actieve gemeente en de
// per-1.000-inwoners-vergelijking van de gemeenten van het dashboard. UWV_DATA
// is per gemeente-slug gestructureerd; welke gemeenten erin staan bepaalt
// scripts/fetch_uwv_arbeidsmarkt.py uit data/gemeenten/index.json, dus deze
// pagina noemt geen vaste lijst of vaste regio.
import { ref, computed, watch } from 'vue';
import { laadJsData } from '@/lib/jsdata';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import { laadUwv, type UwvData } from '@/lib/uwv';
import { laadIv3Index } from '@/lib/iv3';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import BuurtKaart from '@/components/BuurtKaart.vue';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();

// De maandelijkse UWV-nieuwsflits: exacte WW-standen per gemeente
// (CBS rondt op tientallen af, UWV niet), de sectorentabel van de regio en de
// kansrijke beroepen. Het bestand ontbreekt gewoon
// netjes zolang er nog geen editie is gepubliceerd.
interface FlitsCijfer { naam: string; stand: number; vorige_maand?: number; maandmutatie_pct?: number;
  vorig_jaar?: number; jaarmutatie_pct?: number; ww_pct?: number }
interface Flits {
  metadata: { bron: string; maand_label: string; toelichting: string };
  regio: FlitsCijfer; nederland: { stand: number; maandmutatie_pct?: number; jaarmutatie_pct?: number; ww_pct: number };
  gemeenten: Record<string, FlitsCijfer>;
  sectoren: Array<{ naam: string; stand: number; maandmutatie_pct?: number; jaarmutatie_pct?: number }>;
  kansrijk: { toelichting: string; nieuw: string[]; onder_druk?: string };
}

const gemeente = useGemeente();
const uwv = ref<UwvData | null>(null);
const flits = ref<Flits | null>(null);

async function laadFlits() {
  if (flits.value) return;
  try {
    flits.value = await laadJsData<Flits>('/data/uwv_nieuwsflits.js', 'UWV_FLITS');
  } catch { /* sectie verbergt zichzelf */ }
}

// De flits van de éigen arbeidsmarktregio: het bestand is per regio
// gestructureerd en de koppeling gemeente→regio staat in de UWV-metadata.
const flitsRegio = computed(() => {
  const alias = uwv.value?.metadata.arbeidsmarktregio_per_gemeente?.[gemeente.actief];
  return alias ? (flits.value as unknown as Record<string, Flits> | null)?.[alias] ?? null : null;
});
const flitsEigen = computed(() => flitsRegio.value?.gemeenten[gemeente.actief] ?? null);

// UWV Regio in Beeld: waar is personeel het schaarst, per
// beroepsrichting, en welke beroepen worden tot 2030 nog krapper. Eén editie
// per jaar per arbeidsmarktregio, met de hand gecontroleerd. Regio's zonder editie zien het blok niet.
interface Beroepen {
  metadata: { bron: string; peildatum: string; editie: string; url: string };
  vacatures?: number; ww_kort?: number;
  totaal?: { spanning: number; typering: string }; nederland?: { spanning: number };
  spanning: Array<{ beroepsrichting: string; spanning: number; typering: string }>;
  gevraagd?: string[];
  krapte_2030?: Array<{ segment: string; niveau: number | null; werkenden?: number; krapte_2024: string; ontwikkeling: string }>;
}
const beroepen = ref<Record<string, Beroepen> | null>(null);
async function laadBeroepen() {
  if (beroepen.value) return;
  try {
    beroepen.value = await laadJsData<Record<string, Beroepen>>('/data/uwv_beroepen.js', 'UWV_BEROEPEN');
  } catch { /* blok verbergt zichzelf */ }
}
const beroepenRegio = computed(() => {
  const alias = uwv.value?.metadata.arbeidsmarktregio_per_gemeente?.[gemeente.actief];
  return alias ? beroepen.value?.[alias] ?? null : null;
});
const spanningGesorteerd = computed(() =>
  [...(beroepenRegio.value?.spanning ?? [])].sort((a, b) => b.spanning - a.spanning));
const spanningMax = computed(() => Math.max(1, ...spanningGesorteerd.value.map((r) => r.spanning)));
const spanningBreedte = (v: number) => `${Math.max(1, (100 * v) / spanningMax.value)}%`;
const fmtSpanning = (v: number) => v.toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
// Krapte tot 2030 in drie kolommen, in de volgorde van de UWV-tabel.
const KRAPTE_KOLOMMEN = [
  { sleutel: 'nog krapper', kop: 'Wordt nog krapper' },
  { sleutel: 'blijft krap', kop: 'Blijft krap' },
  { sleutel: '(iets) minder krap', kop: 'Wordt (iets) minder krap' },
];
const krapteKolommen = computed(() => KRAPTE_KOLOMMEN
  .map((k) => ({ ...k, rijen: (beroepenRegio.value?.krapte_2030 ?? [])
    .filter((r) => r.ontwikkeling === k.sleutel || (k.sleutel === '(iets) minder krap' && r.ontwikkeling === 'minder krap')) }))
  .filter((k) => k.rijen.length));
// Sectoren op mutatie: waar loopt de WW het hardst op (druk op de sector)
// en waar loopt hij terug. Liefst op jaarbasis; sinds UWV de cijfers vanaf
// januari 2026 opnieuw vaststelde, geeft de flits alleen de maandmutatie, en
// dan rangschikken we daarop (en zegt de kop dat). Kleine standen (< 30)
// laten we buiten de uitschieters — +45% op 16 uitkeringen is ruis.
const sectorBasis = computed<'jaar' | 'maand'>(() =>
  (flitsRegio.value?.sectoren ?? []).some((s) => s.jaarmutatie_pct != null) ? 'jaar' : 'maand');
const sectorMutatie = (s: { maandmutatie_pct?: number; jaarmutatie_pct?: number }) =>
  sectorBasis.value === 'jaar' ? s.jaarmutatie_pct : s.maandmutatie_pct;
const sectorenGesorteerd = computed(() =>
  [...(flitsRegio.value?.sectoren ?? [])].sort((a, b) => (sectorMutatie(b) ?? 0) - (sectorMutatie(a) ?? 0)));
const stijgers = computed(() =>
  sectorenGesorteerd.value.filter((s) => s.stand >= 30 && (sectorMutatie(s) ?? 0) > 0).slice(0, 4));
const dalers = computed(() =>
  [...sectorenGesorteerd.value].reverse().filter((s) => s.stand >= 30 && (sectorMutatie(s) ?? 0) < 0).slice(0, 4));

const fmtPct = (v?: number) =>
  v == null ? '–' : (v > 0 ? '+' : '') + v.toLocaleString('nl-NL', { maximumFractionDigits: 1 }) + '%';
const inwoners = ref<Record<string, { naam: string; inwoners: number; kleur?: string }>>({});
const fout = ref('');
const vergelijkMeting = ref<'ww' | 'bijstand' | 'ao'>('ww');

const METING_LABEL = { ww: 'WW', bijstand: 'Bijstand', ao: 'Arbeidsongeschiktheid' } as const;

const reeks = computed(() => uwv.value?.uitkeringen[gemeente.actief] ?? null);
const maanden = computed(() => Object.keys(reeks.value?.ww ?? {}).sort());
const laatsteMaand = computed(() => maanden.value.at(-1) ?? '');

// KPI: laatste stand + verschil met twaalf maanden eerder.
function kpi(m: 'ww' | 'bijstand' | 'ao') {
  const r = reeks.value?.[m];
  if (!r) return null;
  const mnd = Object.keys(r).sort();
  const nu = mnd.at(-1);
  const vorigJaar = mnd.at(-13);
  if (!nu) return null;
  return { waarde: r[nu], delta: vorigJaar != null ? r[nu] - r[vorigJaar]! : null };
}
const kpis = computed(() => (['ww', 'bijstand', 'ao'] as const)
  .map((m) => ({ id: m, label: METING_LABEL[m], ...kpi(m) }))
  .filter((k) => k.waarde != null));

// Het antwoord bovenaan. De reeksen zijn op tientallen
// afgerond: een verschil van tien of minder noemen we "ongeveer gelijk".
const MAAND_VOL = ['januari', 'februari', 'maart', 'april', 'mei', 'juni', 'juli', 'augustus',
  'september', 'oktober', 'november', 'december'];
const kernzin = computed(() => {
  if (!kpis.value.length || !laatsteMaand.value) return '';
  const [j, mm] = laatsteMaand.value.split('-');
  const wat = { ww: 'een WW-uitkering', bijstand: 'een bijstandsuitkering', ao: 'een arbeidsongeschiktheidsuitkering' } as const;
  const delen = kpis.value.map((k) => {
    const d = k.delta;
    const trend = d == null ? '' : Math.abs(d) <= 10 ? ' (ongeveer gelijk aan een jaar eerder)'
      : ` (${Math.abs(d).toLocaleString('nl-NL')} ${d > 0 ? 'meer' : 'minder'} dan een jaar eerder)`;
    return `${k.waarde!.toLocaleString('nl-NL')} inwoners ${wat[k.id]}${trend}`;
  });
  const lijst = delen.length > 1 ? `${delen.slice(0, -1).join(', ')} en ${delen.at(-1)}` : delen[0];
  return `In ${MAAND_VOL[Number(mm) - 1]} ${j} hadden in ${gemeente.huidige?.naam ?? 'de gemeente'} ${lijst}.`;
});

const maandLabel = (m: string) => {
  const [j, mm] = m.split('-');
  return `${['jan','feb','mrt','apr','mei','jun','jul','aug','sep','okt','nov','dec'][Number(mm) - 1]} ${j}`;
};

// ── Grafieken
const indexCanvas = ref<HTMLCanvasElement>();
const gemeenteCanvas = ref<HTMLCanvasElement>();
const vergelijkCanvas = ref<HTMLCanvasElement>();
const kleur = (naam: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(naam).trim();

function teken() {
  wis();
  if (!uwv.value) return;
  const lijnOpties = {
    responsive: true, maintainAspectRatio: false,
    elements: { point: { radius: 0 } }, interaction: { mode: 'index' as const, intersect: false },
    // Deze twee grafieken lopen over ruim tachtig maanden. Chart.js kantelt de
    // datumlabels dan tot een waaier schuine tekst; horizontaal houden en er een
    // paar overslaan leest veel rustiger. Alleen hier, niet globaal: op een
    // staafdiagram met lange programmanamen zou autoSkip er juist te veel
    // weglaten (zie het commentaar in lib/chartthema.ts).
    scales: { x: { ticks: { maxRotation: 0 } } },
  };

  // 1. WW-index van de éigen arbeidsmarktregio vs Nederland (eerste maand
  // = 100). Welke regio dat is staat in de metadata; zonder koppeling blijft
  // de grafiek leeg in plaats van andermans regio te tonen.
  const regioAlias = uwv.value.metadata.arbeidsmarktregio_per_gemeente?.[gemeente.actief] ?? '';
  const regio = uwv.value.ww_seizoengecorrigeerd[regioAlias] ?? {};
  const regioLabel = uwv.value.metadata.arbeidsmarktregio_labels?.[regioAlias] ?? 'Arbeidsmarktregio';
  const nl = uwv.value.ww_seizoengecorrigeerd.nederland ?? {};
  const idxMaanden = Object.keys(regio).filter((m) => m in nl).sort();
  if (indexCanvas.value && idxMaanden.length) {
    const basis = { regio: regio[idxMaanden[0]], nl: nl[idxMaanden[0]] };
    maak(indexCanvas.value, {
      type: 'line',
      data: {
        labels: idxMaanden.map(maandLabel),
        datasets: [
          { label: regioLabel, data: idxMaanden.map((m) => 100 * regio[m] / basis.regio), borderColor: kleur('--serie-1'), tension: 0.2 },
          { label: 'Nederland', data: idxMaanden.map((m) => 100 * nl[m] / basis.nl), borderColor: kleur('--text-muted'), borderDash: [6, 4], tension: 0.2 },
        ],
      },
      options: lijnOpties,
    });
  }

  // 2. Maandreeksen van de actieve gemeente.
  if (gemeenteCanvas.value && reeks.value) {
    // Drie soorten uitkering zijn drie reeksen, geen oordelen: de vaste
    // reekskleuren in vaste volgorde, niet de statuskleuren oranje en groen
    // (die lieten de bijstandslijn als waarschuwing en de AO-lijn als goed
    // lezen).
    const kleuren = { ww: kleur('--serie-1'), bijstand: kleur('--serie-2'), ao: kleur('--serie-3') };
    maak(gemeenteCanvas.value, {
      type: 'line',
      data: {
        labels: maanden.value.map(maandLabel),
        datasets: (['ww', 'bijstand', 'ao'] as const)
          .filter((m) => reeks.value![m])
          .map((m) => ({
            label: METING_LABEL[m],
            data: maanden.value.map((mnd) => reeks.value![m][mnd] ?? null),
            borderColor: kleuren[m], tension: 0.2, spanGaps: true,
          })),
      },
      options: lijnOpties,
    });
  }

  // 3. Per 1.000 inwoners over de gemeenten in de dataset, laatste maand.
  const slugs = Object.keys(uwv.value.uitkeringen)
    .filter((s) => s in inwoners.value && uwv.value!.uitkeringen[s][vergelijkMeting.value]);
  if (vergelijkCanvas.value && slugs.length && laatsteMaand.value) {
    const waarde = (s: string) => {
      const r = uwv.value!.uitkeringen[s][vergelijkMeting.value];
      const mnd = Object.keys(r).sort().at(-1)!;
      return 1000 * r[mnd] / inwoners.value[s].inwoners;
    };
    const volgorde = slugs.sort((a, b) => waarde(b) - waarde(a));
    maak(vergelijkCanvas.value, {
      type: 'bar',
      data: {
        labels: volgorde.map((s) => inwoners.value[s].naam),
        datasets: [{
          label: `${METING_LABEL[vergelijkMeting.value]} per 1.000 inwoners`,
          data: volgorde.map(waarde),
          // De eigen gemeente vol in kleur, de rest neutraal maar wél zichtbaar:
          // --border haalde op wit 1,35:1 en die balken verdwenen. --text-muted
          // op 70% komt in beide thema's boven 3:1 uit en blijft toch context.
          backgroundColor: volgorde.map((s) =>
            (s === gemeente.actief ? kleur('--serie-1') : kleur('--text-muted') + 'b3')),
        }],
      },
      options: { responsive: true, maintainAspectRatio: false, indexAxis: 'y',
        plugins: { legend: { display: false } },
        scales: { x: { ticks: { callback: (v) => Number(v).toLocaleString('nl-NL', { maximumFractionDigits: 1 }) } } } },
    });
  }
}

/** Naam en inwoners per gemeente: uit het register, en voor een landelijke gemeente
 *  uit de Iv3-index. Dan alleen de eigen provincie, anders is de grafiek niet te lezen. */
async function laadInwoners() {
  const lijst = gemeente.landelijk
    ? (await laadIv3Index()).gemeenten.filter((g) => g.provincie === gemeente.huidige?.provincie)
      .map((g) => ({ slug: g.slug ?? '', naam: g.naam, inwoners: Object.values(g.inwoners).at(-1) ?? 0 }))
    : gemeente.lijst.map((g) => ({ ...g, inwoners: g.inwoners ?? 0 }));
  return Object.fromEntries(lijst.filter((g) => g.inwoners > 0).map((g) => [g.slug, g]));
}

async function laad() {
  fout.value = '';
  try {
    // laadFlits en laadBeroepen vullen hun eigen ref en levert niets terug; ze staan bewust
    // NIET in de destructuring — een extra element middenin zou register
    // stilletjes verschuiven.
    const [data, wie] = await Promise.all([
      laadUwv(),
      laadInwoners(),
      laadFlits(),
      laadBeroepen(),
    ]);
    uwv.value = data;
    inwoners.value = wie;
    requestAnimationFrame(teken);
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
}

watch(() => gemeente.actief, () => requestAnimationFrame(teken));
watch(vergelijkMeting, () => requestAnimationFrame(teken));
laad();
</script>

<template>
  <DomeinNav />
  <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

  <div v-else-if="uwv">
    <h1 class="section-title">Arbeidsmarkt — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      UWV/SZW-registraties via CBS StatLine · t/m {{ maandLabel(laatsteMaand) }} ·
      aantallen afgerond op tientallen
    </p>

    <PaginaUitleg>
      Deze pagina telt <strong>lopende uitkeringen</strong> per maand: WW, bijstand en
      arbeidsongeschiktheid, met daarnaast de WW-index van de arbeidsmarktregio tegen Nederland en een
      vergelijking per 1.000 inwoners. Het gaat om uitkeringen aan inwoners van de gemeente en niet om
      werkloosheid: wie geen recht (meer) heeft op een uitkering telt hier niet mee. De reeksen komen
      van UWV en SZW via CBS StatLine en zijn <strong>afgerond op tientallen</strong>, dus een verschil
      van tien personen kan afronding zijn; de standen in de UWV-nieuwsflits zijn wél exact en wijken
      daarom licht af. De <strong>vergelijking per 1.000 inwoners</strong> deelt door de hele bevolking
      en niet door de beroepsbevolking; ze zegt iets over de verhouding tussen de gemeenten, niet over
      het aandeel werkzoekenden.
    </PaginaUitleg>

    <div v-if="!reeks" class="card blok">
      <span class="badge badge-orange">Geen arbeidsmarktdata</span>
      <p class="fout-tekst">
        Voor {{ gemeente.huidige?.naam }} zijn (nog) geen maandreeksen opgenomen. De
        dataset volgt de gemeenten van dit dashboard; zodra de reeks bij een volgende
        verversing meekomt, verschijnt ze hier vanzelf.
      </p>
    </div>

    <template v-else>
      <p v-if="kernzin" class="kernzin">{{ kernzin }}</p>
      <div class="kpis">
        <div v-for="k in kpis" :key="k.id" class="card kpi">
          <div class="kpi-label">{{ k.label }}</div>
          <div class="kpi-waarde">{{ k.waarde!.toLocaleString('nl-NL') }}</div>
          <div v-if="k.delta != null" class="kpi-delta" :class="{ neg: k.delta > 10 }">
            {{ k.delta > 0 ? '+' : '' }}{{ k.delta.toLocaleString('nl-NL') }} t.o.v. een jaar eerder
          </div>
        </div>
      </div>

      <div class="card blok">
        <div class="blok-kop">
          <h3>Uitkeringen {{ gemeente.huidige?.naam }} <span class="eenheid">personen per maand</span></h3>
        </div>
        <div class="grafiek"><canvas ref="gemeenteCanvas"></canvas></div>
      </div>
    </template>

    <div class="card blok">
      <div class="blok-kop">
        <h3>WW seizoengecorrigeerd, geïndexeerd <span class="eenheid">{{ uwv.metadata.vanaf }} = 100 · reeks achter de UWV-Nieuwsflits</span></h3>
      </div>
      <div class="grafiek"><canvas ref="indexCanvas"></canvas></div>
    </div>

    <div class="card blok">
      <div class="blok-kop">
        <h3>Regiovergelijking per 1.000 inwoners <span class="eenheid">laatste maand</span></h3>
        <select v-model="vergelijkMeting" class="keuze">
          <option v-for="(label, m) in METING_LABEL" :key="m" :value="m">{{ label }}</option>
        </select>
      </div>
      <div class="grafiek grafiek-smal"><canvas ref="vergelijkCanvas"></canvas></div>
    </div>

    <!-- Per buurt. UWV splitst niet uit naar buurt; het CBS telt wel
         per buurt wie een uitkering heeft. -->
    <div class="card blok">
      <div class="blok-kop">
        <h3>Uitkeringen per buurt <span class="eenheid">per 1.000 inwoners · CBS, 2024</span></h3>
      </div>
      <p class="flits-sub">
        Waar in de gemeente wonen de inwoners met een bijstands-, WW- of arbeidsongeschiktheidsuitkering? Het CBS telt
        ze per buurt en rondt af op tientallen, dus in een kleine buurt is één tiental al een groot verschil. Buurten met
        minder dan 200 inwoners blijven grijs, en een 0 betekent minder dan vijf mensen, niet niemand. Een hoog cijfer
        zegt waar de vraag zit, niet waarom.
      </p>
      <BuurtKaart :velden="['bijstand_relatief', 'ww_relatief', 'ao_relatief']" :hoogte="420" />
    </div>

    <!-- Alleen voor gemeenten die zelf in de nieuwsflits staan: de tabel in
         de flits ís de regio-indeling, dus wie er niet in voorkomt (Eemnes,
         straks Bunnik/De Bilt/Woerden in Midden-Utrecht) ligt buiten de
         regio en hoort deze cijfers niet als de zijne gepresenteerd te
         krijgen. -->
    <div v-if="flitsRegio && flitsEigen" class="card blok">
      <div class="blok-kop">
        <h3>UWV-nieuwsflits {{ flitsRegio.metadata.maand_label }}
          <span class="eenheid">exacte WW-standen · {{ flitsRegio.regio.naam }}</span></h3>
      </div>

      <div class="flits-kpis">
        <div v-if="flitsEigen" class="flits-kpi">
          <span class="flits-label">{{ flitsEigen.naam }}</span>
          <span class="flits-waarde">{{ flitsEigen.stand.toLocaleString('nl-NL') }}</span>
          <span class="flits-sub">WW-uitkeringen · {{ fmtPct(flitsEigen.maandmutatie_pct) }} t.o.v. vorige maand ·
            <template v-if="flitsEigen.jaarmutatie_pct != null">{{ fmtPct(flitsEigen.jaarmutatie_pct) }} op jaarbasis · </template>WW-percentage {{ flitsEigen.ww_pct?.toLocaleString('nl-NL') }}%</span>
        </div>
        <div class="flits-kpi">
          <span class="flits-label">Regio</span>
          <span class="flits-waarde">{{ flitsRegio.regio.stand.toLocaleString('nl-NL') }}</span>
          <span v-if="flitsRegio.regio.jaarmutatie_pct != null" class="flits-sub">{{ fmtPct(flitsRegio.regio.jaarmutatie_pct) }} op jaarbasis · WW {{ flitsRegio.regio.ww_pct?.toLocaleString('nl-NL') }}%
            (Nederland {{ fmtPct(flitsRegio.nederland.jaarmutatie_pct) }} · {{ flitsRegio.nederland.ww_pct.toLocaleString('nl-NL') }}%)</span>
          <span v-else class="flits-sub">{{ fmtPct(flitsRegio.regio.maandmutatie_pct) }} t.o.v. vorige maand · WW {{ flitsRegio.regio.ww_pct?.toLocaleString('nl-NL') }}%
            (Nederland {{ fmtPct(flitsRegio.nederland.maandmutatie_pct) }} · {{ flitsRegio.nederland.ww_pct.toLocaleString('nl-NL') }}%)</span>
        </div>
      </div>

      <div class="druk">
        <div class="druk-kolom">
          <h4>WW loopt op <span class="eenheid">{{ sectorBasis === 'jaar' ? 'jaarmutatie' : 'mutatie t.o.v. vorige maand' }} · sectoren ≥ 30 uitkeringen</span></h4>
          <div v-for="s in stijgers" :key="s.naam" class="druk-rij">
            <span class="druk-naam">{{ s.naam }}</span>
            <span class="druk-pct neg">{{ fmtPct(sectorMutatie(s)) }}</span>
          </div>
        </div>
        <div class="druk-kolom">
          <h4>WW loopt terug</h4>
          <div v-for="s in dalers" :key="s.naam" class="druk-rij">
            <span class="druk-naam">{{ s.naam }}</span>
            <span class="druk-pct pos">{{ fmtPct(sectorMutatie(s)) }}</span>
          </div>
        </div>
      </div>

      <div class="kansrijk">
        <strong>Kansrijke beroepen</strong>
        <p class="flits-sub">{{ flitsRegio.kansrijk.toelichting }}</p>
        <div class="chips">
          <span v-for="b in flitsRegio.kansrijk.nieuw" :key="b" class="chip">{{ b }}</span>
        </div>
        <p v-if="flitsRegio.kansrijk.onder_druk" class="flits-sub">{{ flitsRegio.kansrijk.onder_druk }}</p>
      </div>

      <p class="bron">{{ flitsRegio.metadata.bron }} · {{ flitsRegio.metadata.toelichting }}
        Volledige lijst: <a href="https://www.uwv.nl/nl/arbeidsmarktinformatie" target="_blank" rel="noopener">uwv.nl</a>.</p>
    </div>

    <!-- Waar is personeel het schaarst. UWV Regio in Beeld, één
         keer per jaar per arbeidsmarktregio. -->
    <div v-if="beroepenRegio" class="card blok">
      <div class="blok-kop">
        <h3>Spanning per beroepsrichting
          <span class="eenheid">vacatures per kortdurende WW-uitkering · {{ beroepenRegio.metadata.peildatum }} · {{ uwv.metadata.arbeidsmarktregio_labels?.[uwv.metadata.arbeidsmarktregio_per_gemeente?.[gemeente.actief] ?? ''] ?? 'arbeidsmarktregio' }}</span></h3>
      </div>
      <p class="flits-sub">
        De spanningsindicator deelt de openstaande vacatures door het aantal mensen dat korter dan een half jaar een
        WW-uitkering heeft. Een cijfer van 9 betekent negen vacatures per werkzoekende: daar is personeel het
        schaarst. Bij een laag cijfer is er meer aanbod en zijn de kansen voor werkzoekenden kleiner.
        <template v-if="beroepenRegio.totaal">
          De regio als geheel komt uit op {{ fmtSpanning(beroepenRegio.totaal.spanning) }}
          ({{ beroepenRegio.totaal.typering }}<template v-if="beroepenRegio.nederland">; Nederland {{ fmtSpanning(beroepenRegio.nederland.spanning) }}</template>)<template
            v-if="beroepenRegio.vacatures">, met {{ beroepenRegio.vacatures.toLocaleString('nl-NL') }} openstaande vacatures</template>.
        </template>
      </p>
      <table class="spanning" aria-label="Spanningsindicator per beroepsrichting">
        <thead>
          <tr><th scope="col">Beroepsrichting</th><th scope="col" class="r">Spanning</th><th scope="col"><span class="sr">Balk</span></th><th scope="col">Typering</th></tr>
        </thead>
        <tbody>
          <tr v-for="r in spanningGesorteerd" :key="r.beroepsrichting">
            <th scope="row">{{ r.beroepsrichting }}</th>
            <td class="r getal">{{ fmtSpanning(r.spanning) }}</td>
            <td class="balk-cel" aria-hidden="true">
              <span class="balk" :style="{ width: spanningBreedte(r.spanning) }" />
              <span v-if="beroepenRegio.totaal" class="streep" :style="{ left: spanningBreedte(beroepenRegio.totaal.spanning) }"
                :title="`Regio: ${fmtSpanning(beroepenRegio.totaal.spanning)}`" />
            </td>
            <td class="typering">{{ r.typering }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="beroepenRegio.totaal" class="bron">De verticale streep is de regio als geheel ({{ fmtSpanning(beroepenRegio.totaal.spanning) }}).</p>

      <div v-if="beroepenRegio.gevraagd?.length" class="kansrijk">
        <strong>Veel gevraagd</strong>
        <div class="chips">
          <span v-for="b in beroepenRegio.gevraagd" :key="b" class="chip">{{ b }}</span>
        </div>
      </div>

      <template v-if="krapteKolommen.length">
        <h4 class="tussen">Krapte tot 2030 <span class="eenheid">vier grootste beroepsrichtingen · beroepssegment (ISCO-niveau) en aantal werkenden · ROA/UWV</span></h4>
        <p class="flits-sub">
          Alle segmenten hieronder waren in 2024 al zeer krap. De kolommen laten zien wat ROA en UWV tot 2030
          verwachten. "Minder krap" betekent dat de piek iets afvlakt, niet dat er genoeg mensen zijn.
        </p>
        <div class="druk">
          <div v-for="k in krapteKolommen" :key="k.sleutel" class="druk-kolom">
            <h4>{{ k.kop }}</h4>
            <div v-for="r in k.rijen" :key="r.segment" class="druk-rij">
              <span class="druk-naam">{{ r.segment }}<span v-if="r.niveau" class="eenheid"> · niveau {{ r.niveau }}</span></span>
              <span v-if="r.werkenden" class="druk-pct">{{ r.werkenden.toLocaleString('nl-NL') }}</span>
            </div>
          </div>
        </div>
      </template>

      <p class="bron">Bron: <a :href="beroepenRegio.metadata.url" target="_blank" rel="noopener">{{ beroepenRegio.metadata.bron }}</a>.
        Eén editie per jaar.</p>
    </div>

    <p class="bron">
      Bron: {{ uwv.metadata.bron }} · bijgewerkt
      {{ new Date(uwv.metadata.gegenereerd_op).toLocaleDateString('nl-NL') }} ·
      duiding en kansrijke beroepen:
      <a href="https://www.uwv.nl/arbeidsmarktinformatie" target="_blank" rel="noopener">uwv.nl/arbeidsmarktinformatie</a>
    </p>
    <!-- De tabellen zelf als link: wie een getal wil nagaan, hoeft niet te
         zoeken welke CBS-tabel "80794ned" is. Oudere databestanden hebben
         deze lijst niet; dan blijft alleen de regel hierboven staan. -->
    <p v-if="uwv.metadata.bronnen?.length" class="bron">
      Bekijk de bron:
      <template v-for="(b, i) in uwv.metadata.bronnen" :key="b.url">
        <template v-if="i"> · </template>
        <a :href="b.url" target="_blank" rel="noopener">{{ b.naam }}</a>
      </template>
    </p>
  </div>

  <p v-else class="fout-tekst">Laden…</p>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.keuze { padding: 6px 8px; font-size: var(--letter-klein); color: var(--text); background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.grafiek { height: 280px; }
.grafiek-smal { height: 220px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 20px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; }
.kpi-delta { font-size: var(--letter-klein); }
.flits-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; margin-bottom: 16px; }
.flits-kpi { display: flex; flex-direction: column; gap: 2px; }
.flits-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.flits-waarde { font-size: var(--letter-cijfer); font-weight: 700; }
.flits-sub { font-size: var(--letter-klein); color: var(--text-muted); margin: 2px 0; }
.druk { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 18px; margin: 6px 0 16px; }
.druk-kolom h4 { font-size: var(--letter-gewoon); font-weight: 600; margin-bottom: 8px; }
.druk-rij { display: flex; justify-content: space-between; gap: 10px; padding: 4px 0;
  border-bottom: 1px solid color-mix(in srgb, var(--border) 50%, transparent); font-size: var(--letter-gewoon); }
.druk-pct { font-variant-numeric: tabular-nums; font-weight: 600; }
.druk-pct.neg { color: var(--red); }
/* Een daling krijgt geen kleur: kleur alleen waar iets aandacht vraagt. */
.kansrijk strong { font-size: var(--letter-gewoon); }
.chips { display: flex; gap: 6px; flex-wrap: wrap; margin: 6px 0; }
.chip { font-size: var(--letter-klein); padding: 3px 10px; border-radius: var(--hoek-sm);
  background: color-mix(in srgb, var(--green) 15%, transparent); color: var(--green); }
.neg { color: var(--red); }
.fout-tekst { color: var(--text-muted); font-size: var(--letter-gewoon); margin-top: 8px; }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
.spanning { width: 100%; border-collapse: collapse; font-size: var(--letter-gewoon); margin: 4px 0 6px; }
.spanning th, .spanning td { padding: 4px 8px 4px 0; text-align: left; border-bottom: 1px solid var(--border); }
.spanning thead th { font-size: var(--letter-klein); font-weight: 600; color: var(--text-muted); }
.spanning tbody th { font-weight: 400; white-space: nowrap; }
.spanning .r { text-align: right; }
.spanning .getal { font-variant-numeric: tabular-nums; font-weight: 600; width: 4em; }
.spanning .balk-cel { position: relative; width: 45%; }
.spanning .balk { display: block; height: 10px; background: var(--accent); border-radius: 0 4px 4px 0; }
.spanning .streep { position: absolute; top: 2px; bottom: 2px; width: 2px; background: var(--text); opacity: .55; }
.spanning .typering { color: var(--text-muted); white-space: nowrap; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
.tussen { font-size: var(--letter-gewoon); font-weight: 600; margin: 18px 0 6px; }
</style>
