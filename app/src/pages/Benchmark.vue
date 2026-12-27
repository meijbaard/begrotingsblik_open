<script setup lang="ts">
// Benchmark regio, volledig datagedreven: de gemeentelijst en volgorde komen
// uit data/gemeenten/index.json en de cijfers per gemeente uit hun eigen
// financien.json.
// Alleen de gekozen gemeente heeft kleur.
import { ref, computed, watch, onBeforeUnmount } from 'vue';
import { laadJsData } from '@/lib/jsdata';
import { Chart } from '@/lib/chartthema';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente, eigenEerst } from '@/stores/gemeente';
import { kengetalTekst, grootteklasse, inGrootteklasse, signaal, type FinData } from '@/lib/findata';
import ZieOok from '@/components/ZieOok.vue';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import Terugval from '@/components/Terugval.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import Begrip from '@/components/Begrip.vue';
import BurenVergelijking from '@/components/BurenVergelijking.vue';
import { gemiddelde } from '@/lib/buren';
import { laadOpenData } from '@/lib/opendata';
import {
  laadIv3Index, laadIv3Taakvelden, laadIv3Gemeente, naarKlassiek, hoofdgroepTotalen, totaal,
  perInwoner as perInwonerIv3, levering, jarenMet, inwonersVan, OntbrekendeData,
  VERSLAGSOORTEN, VERSLAGSOORT_LABEL,
  type Iv3Index, type Iv3Taakvelden, type Iv3Gemeente, type Iv3GemeenteInfo, type Verslagsoort, type Bedrag,
} from '@/lib/iv3';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();

const gemeente = useGemeente();
const alles = ref<{ info: { slug: string; naam: string; kleur?: string; regios?: string[] }; data: FinData }[]>([]);
const fout = ref('');

// ── Regiogroepen (U16, Regio Amersfoort, Foodvalley): vergelijk binnen een
//    bestuurlijke regio. De indeling en labels staan in het register; een
//    regio verschijnt pas als filter zodra er minstens twee gemeenten met
//    cijfers in zitten (Foodvalley staat klaar voor toekomstige gemeenten).
const regioLabels = ref<Record<string, string>>({});

// ── Referentie buiten de eigen regio: het CBS-gemiddelde van de
//    gemeentegrootteklasse van de actieve gemeente en van Nederland, uit
//    dezelfde Iv3-bron als de taakveldbenchmark (T001282 = totaal, €/inw).
interface Iv3 { metadata: { jaren: number[]; regio_labels: Record<string, string> };
  regios: Record<string, Record<string, Record<string, { l: number | null; b: number | null }>>> }
const iv3 = ref<Iv3 | null>(null);
const iv3Referenties = computed(() => {
  if (!iv3.value) return [];
  const inw = eigen.value?.data.manifest.inwoners;
  if (!inw) return [];
  const jaar = String(Math.max(...iv3.value.metadata.jaren));
  const uit: { naam: string; l: number; b: number }[] = [];
  for (const alias of [grootteklasse(inw), 'nederland']) {
    const t001282 = iv3.value.regios[alias]?.T001282?.[jaar];
    if (!t001282?.l) continue;
    const label = alias === 'nederland' ? 'Nederland'
      : `Gemeenten ${iv3.value.metadata.regio_labels[alias] ?? alias}`
        + (inGrootteklasse(inw) ? '' : ' (dichtstbijzijnde klasse)');
    uit.push({ naam: `${label} (CBS ${jaar})`, l: Math.round(t001282.l), b: Math.round(t001282.b ?? 0) });
  }
  return uit;
});
// DE VERGELIJKING BEGINT BIJ DE EIGEN REGIO
//   Hier stonden de regioknoppen van álle dashboardgemeenten, en de
//   standaard was "Alle gemeenten": bij Kaag en Braassem dus tien Utrechtse
//   gemeenten, U16 en Regio Amersfoort. Nu:
//   - knoppen alleen voor regio's waar de eigen gemeente in zit;
//   - de standaard is de eigen regio, als daar minstens één andere
//     dashboardgemeente met jaarstukken in zit; anders alleen de eigen
//     gemeente, met de CBS-referenties ernaast ('eigen');
//   - "Alle dashboardgemeenten" ('alle') blijft een bewuste keuze.
//   De vergelijking met álle leden van de regio staat verderop, op de
//   Iv3-cijfers van het CBS: die zijn er voor elke gemeente.
const EIGEN = 'eigen';
const ALLE = 'alle';
const regioFilter = ref('');
const eigenRegios = computed(() => eigen.value?.info.regios ?? []);
const leden = (regio: string) => alles.value.filter((g) => (g.info.regios ?? []).includes(regio));
const regioOpties = computed(() => eigenRegios.value
  .filter((id) => leden(id).length >= 2)
  .map((id) => ({ id, label: regioLabels.value[id] ?? id }))
  .sort((a, b) => a.label.localeCompare(b.label)));
// De standaard bij elke (nieuwe) gemeente.
function standaardFilter() {
  regioFilter.value = regioOpties.value[0]?.id ?? EIGEN;
}
const zichtbaarBm = computed(() => {
  if (regioFilter.value === ALLE) return alles.value;
  if (regioFilter.value === EIGEN || !regioFilter.value) return alles.value.filter((g) => g.info.slug === gemeente.actief);
  return leden(regioFilter.value);
});
// De naam van de eigen regio(s), voor de uitleg als er geen buren met
// jaarstukken in het dashboard staan.
const eigenRegioNaam = computed(() => eigenRegios.value.map((id) => regioLabels.value[id] ?? id).join(', '));

const JAREN = [2022, 2023, 2024, 2025, 2026, 2027, 2028, 2029];

const perInwoner = (d: FinData, jaar: number) => {
  const saldo = d.fin.BASE_FIN.saldo?.[String(jaar)];
  return saldo != null ? Math.round((saldo * 1000) / d.manifest.inwoners) : null;
};
// Laatste jaarrekeningjaar van één gemeente; null als er geen enkele is.
const laatsteRealisatie = (d: FinData) => {
  const jaren = Object.keys(d.fin.BASE_FIN.jaarrekening ?? {}).map(Number);
  return jaren.length ? Math.max(...jaren) : null;
};
// Het vergelijkingsjaar voor de rangorde: het jongste jaarrekeningjaar dat
// er is. Wie dat jaar (nog) geen jaarrekening heeft, valt expliciet buiten
// de rangorde in plaats van met een raming mee te doen — hardcoded 2025
// legde bij zo'n gemeente een raming naast andermans realisatie, en één
// achterblijver mag de vergelijking van de rest niet terugtrekken naar een
// ouder jaar.
const vergelijkingsjaar = computed(() => {
  const per = zichtbaarBm.value.map((g) => laatsteRealisatie(g.data)).filter((j): j is number => j != null);
  return per.length ? Math.max(...per) : null;
});
const buitenRangorde = computed(() => {
  const j = vergelijkingsjaar.value;
  if (j == null) return [];
  return zichtbaarBm.value.filter((g) => (laatsteRealisatie(g.data) ?? -1) < j).map((g) => g.info.naam);
});

const actieveNaam = computed(() => gemeente.huidige?.naam ?? '');
const rangorde = computed(() => {
  const j = vergelijkingsjaar.value;
  if (j == null) return [];
  return zichtbaarBm.value
    // alleen gemeenten die dat jaar écht als jaarrekening hebben — de
    // saldo-reeks maakt zelf geen onderscheid tussen rekening en raming
    .filter((g) => (laatsteRealisatie(g.data) ?? -1) >= j)
    .map((g) => ({ naam: g.info.naam, v: perInwoner(g.data, j) }))
    .filter((x) => x.v != null)
    .sort((a, b) => (b.v ?? 0) - (a.v ?? 0));
});
// null (niet 0) als de eigen gemeente buiten de vergelijking valt — "0e van
// 7" was onzin bij een regiofilter zonder de eigen gemeente.
const eigenPositie = computed(() => {
  const i = rangorde.value.findIndex((x) => x.naam === actieveNaam.value);
  return i < 0 ? null : i + 1;
});
const eigen = computed(() =>
  alles.value.find((g) => g.info.slug === gemeente.actief) ?? null);
// De tweede KPI: het eigen resultaat tegen het
// gemiddelde van de ándere gemeenten in de rangorde, ongewogen. Vroeger stond
// hier de hoogste gemeente — een getal over een ander, niet over jezelf. Het
// gemiddelde rekent met gemiddelde() uit lib/buren.ts (met toets).
const verschilGemiddelde = computed(() => {
  const ik = rangorde.value.find((x) => x.naam === actieveNaam.value);
  const anderen = rangorde.value.filter((x) => x.naam !== actieveNaam.value).map((x) => x.v as number);
  const gem = gemiddelde(anderen);
  if (!ik || ik.v == null || gem == null) return null;
  return { verschil: ik.v - Math.round(gem), gemiddelde: Math.round(gem), n: anderen.length };
});
const euroInw = (v: number, plus = false) =>
  `${v < 0 ? '−' : plus && v > 0 ? '+' : ''}€ ${Math.abs(v).toLocaleString('nl-NL')}`;

// Alleen de eigen gemeente krijgt kleur in de grafieken; de andere gemeenten
// en de referenties zijn grijs. De
// registerkleur per gemeente gaf een regenboog waarin je jezelf moest zoeken.
const kleurVar = (n: string) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const kleurVoor = (eigenGemeente: boolean) => (eigenGemeente ? kleurVar('--serie-1') : kleurVar('--text-muted'));
// Wat je te zien krijgt: jouw gemeente vooraan in de tabel en in de
// grafieklegenda. Het register begint met Woudenberg omdat het dashboard daar
// ontstond — voor een gebruiker in Leusden is die volgorde willekeurig.
// Sorteren bij het tonen (niet bij het laden), zodat wisselen van gemeente
// meteen doorwerkt.
const getoond = computed(() => eigenEerst(zichtbaarBm.value, gemeente.actief));

// Kengetallen naast elkaar: de ids die (vrijwel) elke gemeente publiceert.
const KENGETAL_IDS = ['schuldquote', 'solvabiliteit', 'structureel', 'belastingcap'];
const kengetalNaam: Record<string, string> = {
  schuldquote: 'Netto schuldquote', solvabiliteit: 'Solvabiliteit',
  structureel: 'Structurele exploitatieruimte', belastingcap: 'Belastingcapaciteit',
};
function kengetal(d: FinData, id: string) {
  const k = d.fin.KENGETALLEN?.find((x) => x.id === id);
  if (!k) return null;
  const jaarR = Object.keys(k.realisatie ?? {}).sort().at(-1);
  return jaarR ? { ...k, jaar: jaarR, waarde: k.realisatie![jaarR] } : null;
}

// ── Taakvelden per inwoner (Iv3, CBS) ────────────────────────────────────
//    De vergelijking die hierboven niet kan: één taakveld, meerdere gemeenten,
//    op de landelijke Iv3-indeling. Bron is data/iv3/ — de leveringen aan het
//    CBS, per gemeente. De peer-keuze staat
//    los van de regiopillen hierboven: dit is de referentie buiten de
//    eigen regio, en die kies je hier met de hand.
const iv3Index = ref<Iv3Index | null>(null);
const iv3Tv = ref<Iv3Taakvelden | null>(null);
const iv3Status = ref<'laden' | 'klaar' | 'ontbreekt' | 'fout'>('laden');
const iv3Fout = ref('');
// code → gemeentebestand; codes waarvan het bestand niet te laden was.
const iv3Bestanden = ref<Record<string, Iv3Gemeente>>({});
const iv3Zonder = ref<string[]>([]);
const iv3Soort = ref<Verslagsoort>('jaarrekening');
const iv3Jaar = ref<number | null>(null);
// '' = alle hoofdgroepen (totalen per gemeente); anders '0'…'8'.
const iv3Hoofdgroep = ref('6');
// '' = de hele hoofdgroep; anders één klassiek taakveld.
const iv3Taakveld = ref('');
// De gemeenten in de vergelijking, op GM-code. Start met de gemeenten op
// deze site; de eigen gemeente zit er altijd in.
const iv3Keuze = ref<string[]>([]);
const iv3Peers = ref(false);

const iv3Eigen = computed(() =>
  iv3Index.value?.gemeenten.find((g) => g.slug === gemeente.actief) ?? null);
const iv3EigenBestand = computed(() =>
  iv3Eigen.value ? iv3Bestanden.value[iv3Eigen.value.code] ?? null : null);
const iv3Jaren = computed(() => iv3Index.value?.selectie.jaren ?? []);
const iv3Hoofdgroepen = computed(() => Object.entries(iv3Tv.value?.hoofdgroepen ?? {}));
const iv3Taakvelden = computed(() => {
  if (!iv3Tv.value || !iv3Hoofdgroep.value) return [];
  return iv3Tv.value.klassiek.filter((c) => c[0] === iv3Hoofdgroep.value)
    .map((code) => ({ code, naam: iv3Tv.value!.taakvelden[code]?.naam ?? code }));
});
const iv3PerProvincie = computed(() => {
  const per = new Map<string, Iv3GemeenteInfo[]>();
  for (const g of iv3Index.value?.gemeenten ?? []) {
    if (!per.has(g.provincie)) per.set(g.provincie, []);
    per.get(g.provincie)!.push(g);
  }
  return [...per.entries()].sort((a, b) => a[0].localeCompare(b[0]));
});
const iv3Titel = computed(() => {
  if (iv3Taakveld.value) return `${iv3Taakveld.value} ${iv3Tv.value?.taakvelden[iv3Taakveld.value]?.naam ?? ''}`;
  if (iv3Hoofdgroep.value) return `Hoofdgroep ${iv3Hoofdgroep.value} · ${iv3Tv.value?.hoofdgroepen[iv3Hoofdgroep.value] ?? ''}`;
  return 'Alle taakvelden samen';
});
// De keuze uit de indeling van 2025 dwingt bij hoofdgroep 6 tot één
// leesregel; die staat in de data zelf en niet hier hardcoded.
const iv3Noot = computed(() =>
  iv3Hoofdgroep.value === '6' && (iv3Jaar.value ?? 0) >= 2023 ? iv3Tv.value?.metadata.let_op ?? '' : '');

// De kolom Iv3-levering: het CBS plaatst elke levering twee keer, de tweede
// keer met de correcties van de gemeente (zie scripts/fetch_iv3_gemeenten.py).
// Wij tonen de tweede als die er is.
const IV3_PLAATSING_UITLEG = 'Iv3-levering: het CBS publiceert de Iv3-cijfers in twee plaatsingen. '
  + 'De 2e plaatsing bevat de correcties en is de stand waarop we vergelijken; '
  + 'een 1e plaatsing betekent dat de gecorrigeerde cijfers er nog niet zijn.';
interface Iv3Rij { code: string; naam: string; kleur: string; eigen: boolean; l: number; b: number;
  lInw: number | null; bInw: number | null; inwoners: number | null; plaatsing: 1 | 2 }
const iv3Rijen = computed<Iv3Rij[]>(() => {
  if (!iv3Index.value || !iv3Tv.value || iv3Jaar.value == null) return [];
  const rijen: Iv3Rij[] = [];
  for (const code of iv3Keuze.value) {
    const info = iv3Index.value.gemeenten.find((g) => g.code === code);
    const bestand = iv3Bestanden.value[code];
    if (!info || !bestand) continue;
    const lev = levering(bestand, iv3Jaar.value, iv3Soort.value);
    if (!lev) continue;
    let d: Bedrag | undefined;
    if (iv3Taakveld.value) d = naarKlassiek(lev.taakvelden, iv3Tv.value)[iv3Taakveld.value];
    else if (iv3Hoofdgroep.value) d = hoofdgroepTotalen(lev.taakvelden, iv3Tv.value)[iv3Hoofdgroep.value];
    else d = totaal(lev.taakvelden);
    d ??= { l: 0, b: 0 };
    const inw = inwonersVan(info, iv3Jaar.value);
    rijen.push({
      code, naam: info.naam, eigen: info.slug === gemeente.actief,
      kleur: kleurVoor(info.slug === gemeente.actief),
      l: d.l, b: d.b, lInw: perInwonerIv3(d.l, inw), bInw: perInwonerIv3(d.b, inw), inwoners: inw,
      plaatsing: lev.plaatsing,
    });
  }
  return rijen.sort((a, b) => (b.lInw ?? -Infinity) - (a.lInw ?? -Infinity));
});
// Wie in de keuze zit maar dit jaar geen levering heeft, hoort met naam
// genoemd — een ontbrekende balk leest anders als nul.
const iv3ZonderLevering = computed(() => {
  if (!iv3Index.value || iv3Jaar.value == null) return [];
  return iv3Keuze.value.flatMap((code) => {
    const info = iv3Index.value!.gemeenten.find((g) => g.code === code);
    const bestand = iv3Bestanden.value[code];
    if (!info) return [];
    if (iv3Zonder.value.includes(code)) return [`${info.naam} (bestand niet te laden)`];
    if (!bestand) return [];
    return levering(bestand, iv3Jaar.value!, iv3Soort.value) ? [] : [info.naam];
  });
});
// Ongewogen, en zo gelabeld: het gemiddelde van de gekozen gemeenten, niet
// van de provincie. Utrecht-stad zou een gewogen gemiddelde domineren.
const iv3Gemiddelde = computed(() => {
  const l = iv3Rijen.value.map((r) => r.lInw).filter((v): v is number => v != null);
  const b = iv3Rijen.value.map((r) => r.bInw).filter((v): v is number => v != null);
  if (l.length < 2) return null;
  const gem = (xs: number[]) => Math.round(xs.reduce((s, x) => s + x, 0) / xs.length);
  return { n: l.length, l: gem(l), b: gem(b) };
});

async function laadIv3Basis() {
  try {
    [iv3Index.value, iv3Tv.value] = await Promise.all([laadIv3Index(), laadIv3Taakvelden()]);
    iv3Status.value = 'klaar';
    await laadIv3Regio();
    await kiesIv3Standaard();
  } catch (e) {
    if (e instanceof OntbrekendeData) { iv3Status.value = 'ontbreekt'; return; }
    iv3Status.value = 'fout';
    iv3Fout.value = e instanceof Error ? e.message : String(e);
  }
}
// De beginkeuze van het taakveldblok: de leden van de eigen regio
// (data/iv3/vergelijking.json), zodat Kaag en Braassem met Holland Rijnland
// begint en Woudenberg met Regio Amersfoort. Zit de gemeente in geen regio,
// dan de dashboardgemeenten zoals voorheen. Alleen als de keuze nog leeg is:
// wat iemand met de hand kiest, blijft staan.
async function laadIv3Regio() {
  if (iv3Keuze.value.length || !iv3Index.value) return;
  const naam = actieveNaam.value;
  let leden: string[] = [];
  try {
    const v = await laadOpenData<{ regios?: Record<string, { gemeenten: string[] }> }>('iv3', 'vergelijking.json');
    leden = Object.values(v.regios ?? {}).find((r) => r.gemeenten.includes(naam))?.gemeenten ?? [];
  } catch { /* geen vergelijkingsbestand: terugvallen */ }
  iv3Keuze.value = leden.length
    ? iv3Index.value.gemeenten.filter((g) => leden.includes(g.naam)).map((g) => g.code)
    : iv3Index.value.gemeenten.filter((g) => g.slug).map((g) => g.code);
}
// De eigen gemeente hoort altijd in de keuze, en het standaardjaar is het
// jongste jaar waarvoor zíj de gekozen verslagsoort heeft.
async function kiesIv3Standaard() {
  const eigen = iv3Eigen.value;
  if (!eigen) return;
  if (!iv3Keuze.value.includes(eigen.code)) iv3Keuze.value = [eigen.code, ...iv3Keuze.value];
  await laadIv3Bestanden();
  const bestand = iv3Bestanden.value[eigen.code];
  const jaren = bestand ? jarenMet(bestand, iv3Soort.value) : iv3Jaren.value;
  if (iv3Jaar.value == null || !jaren.includes(iv3Jaar.value)) iv3Jaar.value = jaren.at(-1) ?? null;
}
async function laadIv3Bestanden() {
  const nodig = iv3Keuze.value.filter((c) => !iv3Bestanden.value[c] && !iv3Zonder.value.includes(c));
  await Promise.all(nodig.map(async (code) => {
    try {
      // Eerst afwachten, dan pas spreiden: in `{ ...x, [k]: await f() }`
      // wordt x gelezen vóór de await, en tien gelijktijdige laders
      // overschreven zo elkaars resultaat tot er één gemeente overbleef.
      const bestand = await laadIv3Gemeente(code);
      iv3Bestanden.value = { ...iv3Bestanden.value, [code]: bestand };
    } catch {
      iv3Zonder.value = [...iv3Zonder.value, code];
    }
  }));
}
function wisselIv3(code: string) {
  if (iv3Eigen.value?.code === code) return;
  iv3Keuze.value = iv3Keuze.value.includes(code)
    ? iv3Keuze.value.filter((c) => c !== code)
    : [...iv3Keuze.value, code];
}

const iv3Canvas = ref<HTMLCanvasElement>();
let iv3Chart: Chart | null = null;
const iv3Hoogte = computed(() => `${Math.max(240, (iv3Rijen.value.length + 1) * 28 + 70)}px`);

function tekenIv3() {
  iv3Chart?.destroy(); iv3Chart = null;
  if (!iv3Canvas.value || !iv3Rijen.value.length) return;
  const rijen = [...iv3Rijen.value.map((r) => ({ naam: r.naam, kleur: r.kleur, l: r.lInw, b: r.bInw }))];
  if (iv3Gemiddelde.value) {
    rijen.push({ naam: `Gemiddelde (${iv3Gemiddelde.value.n} gemeenten, ongewogen)`, kleur: kleurVoor(false),
      l: iv3Gemiddelde.value.l, b: iv3Gemiddelde.value.b });
  }
  iv3Chart = new Chart(iv3Canvas.value, {
    type: 'bar',
    data: {
      labels: rijen.map((r) => r.naam),
      datasets: [
        { label: 'Lasten per inwoner', data: rijen.map((r) => r.l), backgroundColor: rijen.map((r) => r.kleur), borderRadius: 4 },
        { label: 'Baten per inwoner', data: rijen.map((r) => r.b), backgroundColor: rijen.map((r) => r.kleur + '59'), borderRadius: 4 },
      ],
    },
    options: {
      indexAxis: 'y', responsive: true, maintainAspectRatio: false,
      plugins: { legend: { labels: { font: { size: 11 } } } },
      scales: {
        x: { title: { display: true, text: `€ per inwoner · ${VERSLAGSOORT_LABEL[iv3Soort.value]} ${iv3Jaar.value ?? ''}` },
             ticks: { callback: (v) => '€ ' + Number(v).toLocaleString('nl-NL') } },
        y: { ticks: { font: { size: 11 } }, grid: { display: false } },
      },
    },
  });
}

watch(iv3Keuze, () => { laadIv3Bestanden().then(() => requestAnimationFrame(tekenIv3)); });
watch(iv3Soort, () => { kiesIv3Standaard().then(() => requestAnimationFrame(tekenIv3)); });
watch(iv3Hoofdgroep, () => { iv3Taakveld.value = ''; });
watch([iv3Jaar, iv3Hoofdgroep, iv3Taakveld, iv3Bestanden], () => requestAnimationFrame(tekenIv3));

const resultaatCanvas = ref<HTMLCanvasElement>();
const lastenCanvas = ref<HTMLCanvasElement>();

function teken() {
  wis();
  if (resultaatCanvas.value && zichtbaarBm.value.length) {
    maak(resultaatCanvas.value, {
      type: 'line',
      data: {
        labels: JAREN,
        datasets: getoond.value.flatMap((g) => {
          const dik = g.info.slug === gemeente.actief;
          const kleur = kleurVoor(dik) + (dik ? '' : '99');
          // Zonder enige jaarrekening is de hele reeks raming: alles gestippeld.
          const grens = laatsteRealisatie(g.data) ?? -Infinity;
          return [
            { label: g.info.naam, data: JAREN.map((j) => (j <= grens ? perInwoner(g.data, j) : null)),
              borderColor: kleur, backgroundColor: kleurVoor(dik) + '22', tension: 0.3,
              pointRadius: dik ? 3 : 2, borderWidth: dik ? 3 : 1.5, spanGaps: true },
            { label: g.info.naam + ' (raming)', data: JAREN.map((j) => (j >= grens ? perInwoner(g.data, j) : null)),
              borderColor: kleur, borderDash: [5, 4], tension: 0.3, pointRadius: 0,
              borderWidth: dik ? 2.5 : 1.25, spanGaps: true },
          ];
        }),
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        // In de legenda alleen de eigen gemeente: de grijze lijnen zijn
        // context, hun naam staat in de tooltip.
        plugins: { legend: { labels: { filter: (i) => i.text === actieveNaam.value } } },
        scales: { y: { ticks: { callback: (v) => '€ ' + Number(v).toLocaleString('nl-NL') } } },
      },
    });
  }
  if (lastenCanvas.value && zichtbaarBm.value.length) {
    const rijen = getoond.value.flatMap((g) => {
      const jaarR = laatsteRealisatie(g.data);
      if (jaarR == null) return [];   // geen jaarrekening: geen nul-balk suggereren
      const jr = g.data.fin.BASE_FIN.jaarrekening?.[String(jaarR)] ?? {};
      let l = 0; let b = 0;
      for (const p of g.data.fin.PROGRAMMAS) {
        const c = (jr as Record<string, { l: number; b: number }>)[p.id];
        if (c) { l += c.l; b += c.b; }
      }
      const inw = g.data.manifest.inwoners;
      return { naam: g.info.naam, kleur: kleurVoor(g.info.slug === gemeente.actief),
               l: Math.round((l * 1000) / inw), b: Math.round((b * 1000) / inw) };
    });
    // Waarstaatjegemeente-achtige referentie: klassegemiddelde + Nederland.
    for (const ref of iv3Referenties.value) {
      rijen.push({ naam: ref.naam, kleur: kleurVoor(false), l: ref.l, b: ref.b });
    }
    maak(lastenCanvas.value, {
      type: 'bar',
      data: {
        labels: rijen.map((r) => r.naam),
        datasets: [
          { label: 'Lasten per inwoner', data: rijen.map((r) => r.l), backgroundColor: rijen.map((r) => r.kleur + 'b3') },
          { label: 'Baten per inwoner', data: rijen.map((r) => r.b), backgroundColor: rijen.map((r) => r.kleur + '59') },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false,
        scales: { y: { ticks: { callback: (v) => '€ ' + Number(v).toLocaleString('nl-NL') } } } },
    });
  }
}

async function laad() {
  fout.value = '';
  try {
    // Eén bestand met de vergelijkbare cijfers van alle gemeenten, gemaakt door
    // scripts/genereer_benchmark.mjs uit data/gemeenten/.
    const r = await fetch('/data/benchmark_publiek.json', { cache: 'no-cache' });
    if (!r.ok) throw new Error('benchmarkgegevens niet gevonden');
    const bron = (await r.json()) ?? {};
    regioLabels.value = bron.regio_labels ?? {};
    // De pagina leest verderop g.data.fin.* en g.data.manifest.* — de extract
    // draagt exact dat uitgeklede stukje FinData, dus de berekening blijft
    // ongewijzigd.
    alles.value = (bron.gemeenten ?? []).map((g: any) => ({ info: g.info, data: g as FinData }));
    standaardFilter();
    try {
      iv3.value = await laadJsData<Iv3>('/data/benchmark_iv3.js', 'IV3_WB');
    } catch { /* referentie is optioneel */ }
    requestAnimationFrame(teken);
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
  await laadIv3Basis();
  requestAnimationFrame(tekenIv3);
}

watch(() => [gemeente.geladen, gemeente.lijst], laad, { immediate: true });
watch(() => gemeente.actief, () => {
  standaardFilter();
  iv3Keuze.value = [];
  if (iv3Status.value === 'klaar') laadIv3Regio().then(() => kiesIv3Standaard()).then(() => requestAnimationFrame(tekenIv3));
  requestAnimationFrame(teken);
});
watch(regioFilter, () => requestAnimationFrame(teken));
onBeforeUnmount(() => { iv3Chart?.destroy(); });
</script>

<template>
  <div>
    <h1 class="section-title">Benchmark regio</h1>
    <p class="section-sub">
      Alle cijfers uit de eigen jaarstukken en begrotingen van elke gemeente,
      genormaliseerd naar euro per inwoner · programma-indelingen verschillen —
      vergelijk daarom alleen totalen, saldi en kengetallen
    </p>

    <PaginaUitleg>
      Een vergelijking op de weinige cijfers die tussen gemeenten écht naast elkaar kunnen: saldi, totale
      lasten en baten, en de BBV-kengetallen. Alles staat <strong>per inwoner</strong>, omdat een absolute
      vergelijking vooral het verschil in gemeentegrootte laat zien. In de resultaatgrafiek is het
      doorgetrokken deel <strong>realisatie</strong> uit de jaarrekening en het gestippelde deel
      <strong>raming</strong> uit de begroting; die twee horen niet op één lijn beoordeeld te worden. De
      staafgrafiek gebruikt per gemeente het laatste beschikbare jaarrekeningjaar — dat is niet overal
      hetzelfde jaar — met als referentie het CBS-gemiddelde van de eigen grootteklasse en van Nederland.
      Omdat programma-indelingen per gemeente verschillen, kan een verschil in lasten per inwoner ook een
      indelingsverschil zijn; de <strong>kengetallen</strong> met VNG-signalering zijn wel op één grondslag
      berekend. Onderaan staat wat hierboven niet kan: één <strong>taakveld</strong> naast elkaar leggen, op de
      landelijke Iv3-indeling waar elke gemeente op levert, uit de open data van het CBS — begroting én
      jaarrekening, ook met gemeenten buiten de eigen regio.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <template v-else-if="alles.length">
      <div class="kpis">
        <div class="card kpi">
          <div class="kpi-label">Jaarresultaat {{ vergelijkingsjaar ?? '–' }} per inwoner — {{ actieveNaam }}</div>
          <div class="kpi-waarde">
            {{ eigen && vergelijkingsjaar != null && perInwoner(eigen.data, vergelijkingsjaar) != null
               ? '€ ' + perInwoner(eigen.data, vergelijkingsjaar)!.toLocaleString('nl-NL') : '–' }}
          </div>
          <div class="kpi-sub">
            {{ eigenPositie != null ? `${eigenPositie}e van ${rangorde.length} in de vergelijking`
                                    : 'valt buiten deze vergelijking' }}
          </div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Verschil met het gemiddelde {{ vergelijkingsjaar ?? '' }}</div>
          <div class="kpi-waarde">{{ verschilGemiddelde ? euroInw(verschilGemiddelde.verschil, true) : '–' }}</div>
          <div class="kpi-sub">
            {{ verschilGemiddelde
               ? `per inwoner, tegen ${euroInw(verschilGemiddelde.gemiddelde)} gemiddeld bij de andere ${verschilGemiddelde.n === 1 ? 'gemeente' : verschilGemiddelde.n + ' gemeenten'}`
               : 'geen andere gemeenten in deze vergelijking' }}
          </div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Gemeenten in de vergelijking</div>
          <div class="kpi-waarde">{{ rangorde.length }}</div>
          <div class="kpi-sub">
            {{ buitenRangorde.length
               ? `zonder jaarrekening ${vergelijkingsjaar}: ${buitenRangorde.join(', ')}`
               : 'volgorde uit het FinData-register' }}
          </div>
        </div>
      </div>

      <div class="pillen">
        <button v-for="r in regioOpties" :key="r.id" class="pil"
                :class="{ actief: regioFilter === r.id }" @click="regioFilter = r.id">
          {{ r.label }}
        </button>
        <button v-if="!regioOpties.length" class="pil" :class="{ actief: regioFilter === EIGEN }"
                @click="regioFilter = EIGEN">Alleen {{ actieveNaam }}</button>
        <button class="pil" :class="{ actief: regioFilter === ALLE }" @click="regioFilter = ALLE">Alle dashboardgemeenten</button>
      </div>
      <p v-if="regioFilter === EIGEN" class="uitleg">
        Van {{ eigenRegioNaam || 'de eigen regio' }} staan nog geen andere gemeenten met hun jaarstukken in
        het dashboard. Hieronder staat {{ actieveNaam }} daarom naast het CBS-gemiddelde van de eigen
        grootteklasse en van Nederland; de vergelijking met álle gemeenten van {{ eigenRegioNaam || 'de regio' }}
        staat verderop, op de Iv3-cijfers en bij <em>Naast vergelijkbare gemeenten</em>.
      </p>

      <div class="card blok">
        <h3>Jaarresultaat per inwoner <span class="eenheid">realisatie doorgetrokken · raming gestippeld · {{ actieveNaam }} in kleur, de andere gemeenten grijs</span></h3>
        <div class="grafiek"><canvas ref="resultaatCanvas"></canvas></div>
      </div>

      <div class="card blok">
        <h3>Lasten en baten per inwoner <span class="eenheid">laatste jaarrekening per gemeente · {{ actieveNaam }} in kleur</span></h3>
        <div class="grafiek"><canvas ref="lastenCanvas"></canvas></div>
      </div>

      <div class="card blok" id="taakvelden">
        <h3>Taakvelden per inwoner <span class="eenheid">Iv3-levering aan het CBS · alle gemeenten op één indeling</span></h3>

        <Terugval v-if="iv3Status === 'ontbreekt'">
          De Iv3-cijfers per taakveld zijn er nog niet.
        </Terugval>
        <Terugval v-else-if="iv3Status === 'fout'" soort="fout">{{ iv3Fout }}</Terugval>
        <Terugval v-else-if="iv3Status === 'klaar' && iv3Index && !iv3Eigen">
          {{ actieveNaam }} ligt buiten de opgehaalde selectie ({{ iv3Index.selectie.provincies.join(', ') }} en de
          regio's uit <code>data/iv3/vergelijking.json</code>).
        </Terugval>
        <p v-else-if="iv3Status === 'laden'" class="laden">Laden…</p>

        <template v-else-if="iv3Status === 'klaar' && iv3Index && iv3Tv">
          <p class="uitleg">
            Elke gemeente levert haar cijfers aan het CBS op dezelfde taakveldindeling; daarom kan hier wél één
            onderdeel naast elkaar. De begroting is de
            <Begrip sleutel="primitieve_begroting" map="iv3">primitieve begroting</Begrip>, de jaarrekening de
            realisatie. Per inwoner rekent met het CBS-inwonertal van het gekozen jaar.
          </p>

          <div class="keuzes-rij">
            <div class="pillen pillen-strak">
              <button v-for="soort in VERSLAGSOORTEN" :key="soort" class="pil"
                      :class="{ actief: iv3Soort === soort }" @click="iv3Soort = soort">
                {{ VERSLAGSOORT_LABEL[soort] }}
              </button>
            </div>
            <label class="keuze-label">Jaar
              <select v-model="iv3Jaar" class="keuze">
                <option v-for="j in iv3Jaren" :key="j" :value="j">{{ j }}</option>
              </select>
            </label>
            <label class="keuze-label">Hoofdgroep
              <select v-model="iv3Hoofdgroep" class="keuze">
                <option value="">Alle taakvelden samen</option>
                <option v-for="[nr, naam] in iv3Hoofdgroepen" :key="nr" :value="nr">{{ nr }} · {{ naam }}</option>
              </select>
            </label>
            <label v-if="iv3Hoofdgroep" class="keuze-label">Taakveld
              <select v-model="iv3Taakveld" class="keuze">
                <option value="">Hele hoofdgroep</option>
                <option v-for="t in iv3Taakvelden" :key="t.code" :value="t.code">{{ t.code }} · {{ t.naam }}</option>
              </select>
            </label>
          </div>

          <h4 class="subkop">{{ iv3Titel }}</h4>
          <p v-if="iv3Noot" class="noot">{{ iv3Noot }}</p>

          <div v-if="iv3Rijen.length" class="grafiek" :style="{ height: iv3Hoogte }"><canvas ref="iv3Canvas"></canvas></div>
          <Terugval v-else>
            Geen van de gekozen gemeenten heeft een {{ VERSLAGSOORT_LABEL[iv3Soort].toLowerCase() }} {{ iv3Jaar }} bij het CBS.
            Kies een ander jaar of een andere verslagsoort.
          </Terugval>

          <div v-if="iv3Rijen.length" class="scrollwrap">
            <table class="tabel">
              <thead>
                <tr>
                  <th scope="col">Gemeente</th>
                  <th scope="col" class="num">Lasten <span class="eenheid">× €1.000</span></th>
                  <th scope="col" class="num">Baten <span class="eenheid">× €1.000</span></th>
                  <th scope="col" class="num">Lasten per inwoner</th>
                  <th scope="col" class="num">Baten per inwoner</th>
                  <th scope="col" class="num">Inwoners</th>
                  <!-- Geen rangorde: welke CBS-plaatsing van de Iv3-levering het
                       is. Als "Plaatsing" las het als ranglijstpositie, en omdat
                       vrijwel iedereen de 2e heeft leek het een fout. -->
                  <th scope="col" class="num" :title="IV3_PLAATSING_UITLEG">Iv3-levering</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="r in iv3Rijen" :key="r.code" :class="{ eigenrij: r.eigen }">
                  <td><span class="stip" :style="{ background: r.kleur }"></span>{{ r.naam }}</td>
                  <td class="num">{{ r.l.toLocaleString('nl-NL') }}</td>
                  <td class="num">{{ r.b.toLocaleString('nl-NL') }}</td>
                  <td class="num">{{ r.lInw != null ? '€ ' + r.lInw.toLocaleString('nl-NL') : '–' }}</td>
                  <td class="num">{{ r.bInw != null ? '€ ' + r.bInw.toLocaleString('nl-NL') : '–' }}</td>
                  <td class="num">{{ r.inwoners != null ? r.inwoners.toLocaleString('nl-NL') : '–' }}</td>
                  <td class="num">{{ r.plaatsing }}e plaatsing</td>
                </tr>
                <tr v-if="iv3Gemiddelde" class="gemiddelde">
                  <td>Gemiddelde ({{ iv3Gemiddelde.n }} gemeenten, ongewogen)</td>
                  <td class="num">–</td><td class="num">–</td>
                  <td class="num">€ {{ iv3Gemiddelde.l.toLocaleString('nl-NL') }}</td>
                  <td class="num">€ {{ iv3Gemiddelde.b.toLocaleString('nl-NL') }}</td>
                  <td class="num">–</td><td class="num">–</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-if="iv3Rijen.length" class="noot">{{ IV3_PLAATSING_UITLEG }}</p>
          <p v-if="iv3ZonderLevering.length" class="noot">
            Geen {{ VERSLAGSOORT_LABEL[iv3Soort].toLowerCase() }} {{ iv3Jaar }} bij het CBS: {{ iv3ZonderLevering.join(', ') }}.
          </p>

          <details class="peers" :open="iv3Peers" @toggle="iv3Peers = ($event.target as HTMLDetailsElement).open">
            <summary>Gemeenten kiezen — {{ iv3Keuze.length }} van {{ iv3Index.gemeenten.length }} in de vergelijking</summary>
            <div v-for="[provincie, lijst] in iv3PerProvincie" :key="provincie" class="peer-groep">
              <div class="peer-kop">{{ provincie }}</div>
              <label v-for="g in lijst" :key="g.code" class="peer" :class="{ vast: g.code === iv3Eigen?.code }">
                <input type="checkbox" :checked="iv3Keuze.includes(g.code)" :disabled="g.code === iv3Eigen?.code"
                       @change="wisselIv3(g.code)">
                {{ g.naam }}<span v-if="g.opgevolgd_door" class="eenheid"> (tot {{ g.jaren.at(-1) }})</span>
              </label>
            </div>
          </details>

          <Cijferuitleg v-if="iv3EigenBestand" :duiding="iv3EigenBestand.duiding" map="iv3" />
          <ZieOok pagina="structureel">of een verschil elk jaar terugkomt, naast de rijksverdeling, en hoe
            vergelijkbare gemeenten ramen</ZieOok>
        </template>
      </div>

      <BurenVergelijking v-if="gemeente.huidige?.code" :key="gemeente.huidige.code" :code="gemeente.huidige.code" />

      <div class="card blok">
        <h3>BBV-kengetallen naast elkaar <span class="eenheid">laatste realisatie · VNG-signalering</span></h3>
        <div class="scrollwrap">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col">Gemeente</th>
                <th scope="col" v-for="id in KENGETAL_IDS" :key="id" class="num">{{ kengetalNaam[id] }}</th>
                <th scope="col" class="num">Inwoners</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="g in getoond" :key="g.info.slug" :class="{ eigenrij: g.info.slug === gemeente.actief }">
                <td><span class="stip" :style="{ background: kleurVoor(g.info.slug === gemeente.actief) }"></span>{{ g.info.naam }}</td>
                <td v-for="id in KENGETAL_IDS" :key="id" class="num"
                    :class="signaal(kengetal(g.data, id) ?? {}, kengetal(g.data, id)?.waarde)">
                  <template v-if="kengetal(g.data, id)">
                    {{ kengetalTekst(kengetal(g.data, id)!.waarde) }}%
                    <span class="eenheid">({{ kengetal(g.data, id)!.jaar }})</span>
                  </template>
                  <template v-else>–</template>
                </td>
                <td class="num">{{ g.data.manifest.inwoners.toLocaleString('nl-NL') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>

    <p v-else class="laden">Laden…</p>
  </div>
</template>

<style scoped>
.pillen { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 18px; }
/* Compacter dan de globale pil: alle regio's staan hier in één rij naast
   "Alle gemeenten". */
.pil { padding: 6px 14px; font-size: var(--letter-klein); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 20px; }
.kpi-label { font-size: var(--letter-klein); color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 6px 0 2px; }
.kpi-sub { font-size: var(--letter-klein); color: var(--text-muted); }
.blok { margin-bottom: 20px; }
.blok h3 { font-size: var(--letter-basis); font-weight: 600; margin-bottom: 14px; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.grafiek { height: 300px; }
.scrollwrap { overflow-x: auto; }
.eigenrij td { font-weight: 700; background: color-mix(in srgb, var(--accent) 8%, transparent); }
.stip { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 8px; }
.pos { color: var(--green); }
.neg { color: var(--red); }
.mid { color: var(--orange); }
.laden { color: var(--text-muted); }
/* Het taakveldblok: bediening op één rij, tabel eronder, peer-keuze inklapbaar. */
.uitleg { font-size: var(--letter-gewoon); color: var(--text-muted); max-width: var(--maat); margin-bottom: 14px; }
.keuzes-rij { display: flex; flex-wrap: wrap; gap: 12px 18px; align-items: center; margin-bottom: 14px; }
.pillen-strak { margin-bottom: 0; }
.keuze { min-width: 0; max-width: 100%; padding: 6px 8px; font-size: var(--letter-klein); color: var(--text); background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.keuze-label { max-width: 100%; display: inline-flex; align-items: center; gap: 8px; font-size: var(--letter-klein); color: var(--text-muted); }
.subkop { font-size: var(--letter-gewoon); font-weight: 600; margin: 4px 0 10px; }
.noot { font-size: var(--letter-klein); color: var(--text-muted); max-width: var(--maat); margin: 10px 0; }
.gemiddelde td { color: var(--text-muted); font-style: italic; }
.peers { margin-top: 14px; font-size: var(--letter-klein); }
.peers summary { cursor: pointer; color: var(--text-muted); }
.peer-groep { margin-top: 10px; }
.peer-kop { font-size: var(--letter-klein); color: var(--text-muted); text-transform: uppercase; letter-spacing: .04em; margin-bottom: 6px; }
.peer { display: inline-flex; align-items: center; gap: 6px; margin: 0 14px 6px 0; }
.peer.vast { font-weight: 600; }
</style>
