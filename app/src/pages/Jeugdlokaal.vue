<script setup lang="ts">
// Lokaal opvangen: werkt het? Eén beeld van de strategie om jeugdhulp zoveel
// mogelijk in het lokale team op te vangen, zodat zwaardere en duurdere hulp
// minder vaak nodig is.
//
// WAT DE CIJFERS WEL EN NIET BEWIJZEN. Een stijgend aandeel "geen verwijzer"
// en "uitgevoerd door het wijkteam" laat zien dat het lokale team meer doet.
// Of dat zwaardere zorg voorkomt, staat er niet in: dat is een samenhang over
// een paar jaar bij kleine aantallen, geen bewezen oorzaak. De pagina zet de
// reeksen naast elkaar en trekt die conclusie niet zelf.
//
// VOORKANT TEGENOVER MAATWERK. De taakvelden 6.1, 6.2 en 7.1 zijn breder dan
// jeugd (Wmo-toegang, welzijn voor volwassenen). Het is de best beschikbare
// benadering van wat een gemeente vóór de zorg uitgeeft, en gemeenten boeken
// dit verschillend. Daarom per inwoner, en met die kanttekening erbij.
//
// STREEFWAARDEN ZIJN EEN VOORSTEL. Het blok bovenaan rekent per indicator een
// voorstel uit volgens één vaste regel (jeugd.ts: streefwaarde()). Het is geen
// vastgesteld beleid; een vaste waarde in streefwaarden.json gaat voor.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { gebruikJeugdKeuze } from '@/lib/jeugdkeuze';
import {
  laadIv3Index, laadIv3Taakvelden, laadIv3Gemeente, levering, jarenMet, perInwoner, inwonersVan,
  realisatiegraad, type Iv3Index, type Iv3Taakvelden, type Iv3Gemeente,
} from '@/lib/iv3';
import { mediaan } from '@/lib/buren';
import {
  laadGebruik, laadTrajecten, laadIndicatoren, jaren, verwijzerAandelen, jeugdLasten,
  voorkantLasten, NEDERLAND, STATUS_LABEL, OntbrekendeData,
  laadSignalen, laadStreefwaarden, signaalGroep, mediaanVan, basisEnActueel, streefwaarde, telStreefwaarden,
  type GebruikData, type TrajectData, type IndicatorData, type Periode,
  type SignalenData, type StreefData, type StreefSpec, type Meting, type Signaal,
} from '@/lib/jeugd';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';

const { maak, wis } = gebruikGrafieken();
const k = gebruikJeugdKeuze();
const { gemeente } = k;

const gebruik = ref<GebruikData | null>(null);
const trajecten = ref<TrajectData | null>(null);
const indicatoren = ref<IndicatorData | null>(null);
const index = ref<Iv3Index | null>(null);
const tv = ref<Iv3Taakvelden | null>(null);
const bestanden = ref<Record<string, Iv3Gemeente>>({});
const ontbreekt = ref(false);
const fout = ref('');

const regioCode = computed(() => k.eigen.value?.jeugdregio ?? null);
const regioNaam = computed(() => trajecten.value?.gebieden[regioCode.value ?? '']?.naam ?? 'Jeugdzorgregio');
const jaarPerioden = computed<Periode[]>(() => jaren(trajecten.value?.metadata.perioden ?? []));

// ── De reeks per jaar ─────────────────────────────────────────────────────
const tCel = (code: string | null | undefined, p: string) =>
  (code ? trajecten.value?.gebieden[code]?.reeks[p] : undefined) ?? null;
const gCel = (code: string | null | undefined, p: string) =>
  (code ? gebruik.value?.gebieden[code]?.reeks[p] : undefined) ?? null;
const iCel = (code: string | null | undefined, p: string) =>
  (code ? indicatoren.value?.gebieden[code]?.reeks[p] : undefined) ?? null;

const reeks = computed(() => jaarPerioden.value.map((p) => {
  const e = tCel(k.code.value, p.code);
  const a = verwijzerAandelen(e);
  return {
    periode: p,
    trajecten: e?.totaal.trajecten ?? null,
    geenN: e?.verwijzers.geen?.trajecten ?? null,
    geen: a.geen ?? null,
    toegang: a.gemeente ?? null,
    huisarts: a.huisarts ?? null,
    geenRegio: verwijzerAandelen(tCel(regioCode.value, p.code)).geen ?? null,
    geenNl: verwijzerAandelen(tCel(NEDERLAND, p.code)).geen ?? null,
    wijkteam: gCel(k.code.value, p.code)?.wijkteam?.pct ?? null,
    wijkteamRegio: gCel(regioCode.value, p.code)?.wijkteam?.pct ?? null,
    wijkteamNl: gCel(NEDERLAND, p.code)?.wijkteam?.pct ?? null,
    jeugdhulp: gCel(k.code.value, p.code)?.natura?.pct ?? null,
    verblijf: iCel(k.code.value, p.code)?.verblijf_aandeel ?? null,
    verblijfRegio: iCel(regioCode.value, p.code)?.verblijf_aandeel ?? null,
    verblijfNl: iCel(NEDERLAND, p.code)?.verblijf_aandeel ?? null,
  };
}).filter((r) => r.trajecten != null));
const laatste = computed(() => reeks.value.at(-1) ?? null);
const eerste = computed(() => reeks.value[0] ?? null);

// ── Geld: voorkant tegenover maatwerk ─────────────────────────────────────
const infoVan = (code: string) => index.value?.gemeenten.find((g) => g.code === code) ?? null;
function geldVan(code: string) {
  const g = bestanden.value[code];
  const info = infoVan(code);
  if (!g || !tv.value) return [];
  return jarenMet(g, 'jaarrekening').map((jaar) => {
    const rek = levering(g, jaar, 'jaarrekening')!;
    const inw = inwonersVan(info, jaar);
    const voor = voorkantLasten(rek.taakvelden, tv.value!);
    const beg = levering(g, jaar, 'begroting');
    return {
      jaar,
      realisatie: beg ? realisatiegraad(jeugdLasten(beg.taakvelden, tv.value!).l, jeugdLasten(rek.taakvelden, tv.value!).l) : null,
      voorkant: perInwoner(voor.totaal, inw),
      samenkracht: perInwoner(voor.per['6.1'], inw),
      toegang: perInwoner(voor.per['6.2'], inw),
      volksgezondheid: perInwoner(voor.per['7.1'], inw),
      maatwerk: perInwoner(jeugdLasten(rek.taakvelden, tv.value!).l, inw),
    };
  });
}
const geld = computed(() => (k.code.value ? geldVan(k.code.value) : []));
const regioLeden = computed(() =>
  (k.groepen.value.find((g) => g.soort === 'jeugdregio')?.leden ?? []).filter((c) => c !== k.code.value));
const regioGeld = computed(() => regioLeden.value.map((c) => geldVan(c)));
const med = (jaar: number, veld: 'voorkant' | 'maatwerk') => mediaan(regioGeld.value
  .map((g) => g.find((r) => r.jaar === jaar)?.[veld]).filter((v): v is number => v != null));

async function laadGeld() {
  const nodig = [...new Set([...regioLeden.value, ...(k.code.value ? [k.code.value] : [])])]
    .filter((c) => !bestanden.value[c] && infoVan(c));
  const binnen = await Promise.all(nodig.map((c) => laadIv3Gemeente(c).then((g) => [c, g] as const).catch(() => null)));
  const nieuw = { ...bestanden.value };
  for (const x of binnen) if (x) nieuw[x[0]] = x[1];
  bestanden.value = nieuw;
}

// ── Streefwaarden (voorstel) ──────────────────────────────────────────────
const signalen = ref<SignalenData | null>(null);
const streefData = ref<StreefData | null>(null);

const tMeting = (code: string | null | undefined, kies: (a: ReturnType<typeof verwijzerAandelen>) => number | null | undefined): Meting[] =>
  jaarPerioden.value.map((p) => ({ jaar: Number(p.code.slice(0, 4)), label: p.label, waarde: kies(verwijzerAandelen(tCel(code, p.code))) ?? null }));
const iMeting = (code: string | null | undefined): Meting[] =>
  jaarPerioden.value.map((p) => ({ jaar: Number(p.code.slice(0, 4)), label: p.label, waarde: iCel(code, p.code)?.verblijf_aandeel ?? null }));
const sPerioden = (s: Signaal) => signalen.value?.metadata.perioden[signaalGroep(s)] ?? [];
const sLabel = (code: string, label: string) =>
  (code.endsWith('SJ00') ? `${code.slice(0, 4)}/'${String(Number(code.slice(2, 4)) + 1).padStart(2, '0')}` : label);
const sWaarde = (code: string | null | undefined, s: Signaal, p: string) =>
  (code ? signalen.value?.gebieden[code]?.reeks[s]?.[p] : undefined) ?? null;
const sMeting = (s: Signaal, waarde: (p: string) => number | null): Meting[] =>
  sPerioden(s).map((p) => ({ jaar: Number(p.code.slice(0, 4)), label: sLabel(p.code, p.label), waarde: waarde(p.code) }));

/** Eigen reeks en vergelijkingsreeks per indicator, plus de marge. */
function reeksenVoor(s: StreefSpec): { eigen: Meting[]; ref: Meting[]; refNaam: string; marge: number | null } | null {
  const code = k.code.value;
  if (!code) return null;
  const marge = typeof s.marge === 'number' ? s.marge : null;
  switch (s.id) {
    case 'geen_verwijzer': return { eigen: tMeting(code, (a) => a.geen), ref: tMeting(regioCode.value, (a) => a.geen), refNaam: regioNaam.value, marge };
    case 'huisarts': return { eigen: tMeting(code, (a) => a.huisarts), ref: tMeting(NEDERLAND, (a) => a.huisarts), refNaam: 'Nederland', marge };
    case 'verblijf': return { eigen: iMeting(code), ref: iMeting(regioCode.value), refNaam: regioNaam.value, marge };
    case 'maatwerk': return {
      eigen: geld.value.map((r) => ({ jaar: r.jaar, label: String(r.jaar), waarde: r.maatwerk })),
      ref: geld.value.map((r) => ({ jaar: r.jaar, label: String(r.jaar), waarde: med(r.jaar, 'maatwerk') })),
      refNaam: `mediaan ${regioNaam.value}`, marge };
    case 'realisatie': return {
      eigen: geld.value.map((r) => ({ jaar: r.jaar, label: String(r.jaar), waarde: r.realisatie })),
      ref: [], refNaam: 'doel', marge };
    case 'armoede': case 'verdachten_12_18': {
      const sig = s.id as Signaal;
      return { eigen: sMeting(sig, (p) => sWaarde(code, sig, p)),
        ref: sMeting(sig, (p) => mediaanVan(regioLeden.value.map((c) => sWaarde(c, sig, p)))),
        refNaam: `mediaan ${regioNaam.value}`, marge };
    }
    case 'vsv': return { eigen: sMeting('vsv', (p) => sWaarde(code, 'vsv', p)),
      ref: sMeting('vsv', (p) => sWaarde(NEDERLAND, 'vsv', p)), refNaam: 'Nederland', marge };
    case 'ggd_mentaal': case 'ggd_gepest': {
      const sig = s.id as Signaal;
      const gg = signalen.value?.gebieden[code]?.ggdregio ?? null;
      const eigen = sMeting(sig, (p) => sWaarde(code, sig, p));
      const p = eigen.length ? sPerioden(sig).at(-1)!.code : null;
      const iv = p ? signalen.value?.gebieden[code]?.interval?.[sig]?.[p] : undefined;
      return { eigen, ref: sMeting(sig, (q) => sWaarde(gg, sig, q)),
        refNaam: gg ? signalen.value?.gebieden[gg]?.naam ?? 'GGD-regio' : 'GGD-regio',
        marge: iv ? Math.round(((iv[1] - iv[0]) / 2) * 10) / 10 : null };
    }
    default: return null;
  }
}

const streefRijen = computed(() => {
  const sd = streefData.value;
  if (!sd || !k.code.value) return [];
  const vast = sd.vast[k.eigen.value?.slug ?? ''] ?? {};
  return sd.indicatoren.map((s) => {
    const r = reeksenVoor(s);
    const eigen = r ? basisEnActueel(r.eigen, sd.metadata.basis_tot) : null;
    const ref = r && r.ref.length ? basisEnActueel(r.ref, sd.metadata.basis_tot) : null;
    const u = streefwaarde(s, {
      basis: eigen?.basis ?? null, referentie: ref?.basis ?? null,
      actueel: eigen?.actueel?.waarde ?? null, marge: r?.marge ?? null, vast: vast[s.id],
    });
    return { spec: s, eigen, ref, refNaam: r?.refNaam ?? '', marge: r?.marge ?? null, ...u };
  });
});
// De telling boven de tabel: het antwoord vóór de tien kolommen uitleg.
const streefTelling = computed(() => telStreefwaarden(streefRijen.value.map((r) => r.kleur)));
const REGEL_LABEL = { vasthouden: 'vasthouden', halverwege: 'halverwege naar de vergelijking', doel: 'vaste waarde', vast: 'vastgesteld', geen: '—' } as const;
const STOPLICHT = { pos: '● Gehaald', mid: '◐ Binnen de marge', neg: '○ Niet gehaald', grijs: '– Geen oordeel' } as const;
const toonS = (v: number | null | undefined, s: StreefSpec) =>
  v == null ? '—' : s.eenheid === 'euro' ? euro(v) : s.eenheid === 'per10k' ? Math.round(v).toLocaleString('nl-NL') : pct1(v);
const richtingTekst = (s: StreefSpec) => (s.richting === 'hoger' ? 'minstens' : s.richting === 'lager' ? 'hoogstens' : 'rond');

// ── Grafieken ─────────────────────────────────────────────────────────────
const canvasVerwijzer = ref<HTMLCanvasElement>();
const canvasGeld = ref<HTMLCanvasElement>();
const kleur = (naam: string) => getComputedStyle(document.documentElement).getPropertyValue(naam).trim();
function teken() {
  wis();
  const r = reeks.value;
  const lijn = (label: string, data: (number | null)[], var_: string, streep = false) => ({
    label, data, borderColor: kleur(var_), backgroundColor: kleur(var_), borderWidth: 2,
    pointRadius: 4, ...(streep ? { borderDash: [6, 4] } : {}),
  });
  if (canvasVerwijzer.value && r.length) {
    maak(canvasVerwijzer.value, {
      type: 'line',
      data: {
        labels: r.map((x) => x.periode.label),
        datasets: [
          lijn(`${k.eigen.value?.naam}: geen verwijzer`, r.map((x) => x.geen), '--serie-1'),
          lijn(`${k.eigen.value?.naam}: via huisarts`, r.map((x) => x.huisarts), '--serie-2'),
          lijn(`${regioNaam.value}: geen verwijzer`, r.map((x) => x.geenRegio), '--serie-3', true),
          lijn('Nederland: geen verwijzer', r.map((x) => x.geenNl), '--serie-4', true),
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: { y: { beginAtZero: true, ticks: { callback: (v) => `${v}%` } } },
        plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${pct0(c.parsed.y)}` } } },
      },
    });
  }
  const g = geld.value;
  if (canvasGeld.value && g.length) {
    maak(canvasGeld.value, {
      type: 'line',
      data: {
        labels: g.map((x) => String(x.jaar)),
        datasets: [
          lijn('Voorkant', g.map((x) => x.voorkant), '--serie-1'),
          lijn('Jeugd maatwerk', g.map((x) => x.maatwerk), '--serie-2'),
          lijn(`Mediaan ${regioNaam.value}: voorkant`, g.map((x) => med(x.jaar, 'voorkant')), '--serie-1', true),
          lijn(`Mediaan ${regioNaam.value}: maatwerk`, g.map((x) => med(x.jaar, 'maatwerk')), '--serie-2', true),
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: { y: { beginAtZero: true, ticks: { callback: (v) => `€ ${v}` } } },
        plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${euro(c.parsed.y)} per inwoner` } } },
      },
    });
  }
}

// ── Opmaak ────────────────────────────────────────────────────────────────
const getal = (v: number | null | undefined) => (v == null ? '—' : v.toLocaleString('nl-NL'));
const pct0 = (v: number | null | undefined) => (v == null ? '—' : `${Math.round(v)}%`);
const pct1 = (v: number | null | undefined) =>
  v == null ? '—' : `${v.toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
const euro = (v: number | null | undefined) => (v == null ? '—' : `€ ${Math.round(v).toLocaleString('nl-NL')}`);
const statusBadge = (p: Periode | undefined) => (p && p.status !== 'definitief' ? STATUS_LABEL[p.status] : '');

async function laad() {
  await k.laad();
  try {
    [gebruik.value, trajecten.value, indicatoren.value] =
      await Promise.all([laadGebruik(), laadTrajecten(), laadIndicatoren()]);
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
    return;
  }
  // Zonder signalen of streefwaarden valt alleen het voorstelblok weg.
  try {
    [signalen.value, streefData.value] = await Promise.all([laadSignalen(), laadStreefwaarden()]);
  } catch { /* geen streefwaarden */ }
  // Zonder Iv3 blijft het zorgdeel staan; alleen het geldblok valt weg.
  try {
    [index.value, tv.value] = await Promise.all([laadIv3Index(), laadIv3Taakvelden()]);
    await laadGeld();
  } catch { /* geen geldblok */ }
}
laad();

watch([() => k.code.value, regioLeden], () => { if (index.value) laadGeld(); });
watch([reeks, geld, regioGeld, canvasVerwijzer, canvasGeld], () => teken());
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Lokaal opvangen: werkt het? — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Wat het lokale team doet, wat er doorstroomt naar zwaardere hulp en wat het kost</p>

    <PaginaUitleg>
      Veel gemeenten proberen hulpvragen zoveel mogelijk in het lokale team op te vangen, zodat
      zwaardere en duurdere jeugdhulp minder vaak nodig is. Deze pagina zet de cijfers die daarover
      iets zeggen naast elkaar: het aandeel trajecten zonder
      <Begrip sleutel="verwijzer" map="jeugd">verwijzer</Begrip> (meestal hulp van het
      <Begrip sleutel="wijkteam" map="jeugd">lokale team</Begrip> zelf), de route via de huisarts,
      het aandeel hulp met <Begrip sleutel="verblijf" map="jeugd">verblijf</Begrip> en de uitgaven.
      De cijfers laten zien óf er iets verschuift, niet waardóór: bij deze aantallen is een
      samenhang over een paar jaar geen bewijs.
    </PaginaUitleg>

    <Terugval v-if="fout || k.fout.value" soort="fout">{{ fout || k.fout.value }}</Terugval>
    <Terugval v-else-if="ontbreekt || k.ontbreekt.value" soort="ontbreekt">
      De jeugdcijfers zijn nog niet opgehaald.
    </Terugval>
    <Terugval v-else-if="trajecten && k.regios.value && !k.code.value" soort="ontbreekt" badge="Buiten de selectie">
      {{ gemeente.huidige?.naam }} staat niet in de selectie van de jeugdcijfers.
    </Terugval>

    <template v-else-if="trajecten && k.eigen.value && laatste">
      <div class="card blok" v-if="streefData && streefRijen.length">
        <div class="blok-kop">
          <h3>Streefwaarden</h3>
          <span class="badge badge-orange">Voorstel, niet vastgesteld</span>
        </div>
        <p v-if="streefTelling.metOordeel" class="kernzin">
          <strong>{{ streefTelling.gehaald }} van de {{ streefTelling.metOordeel }}</strong> streefwaarden gehaald<template
            v-if="streefTelling.marge">, {{ streefTelling.marge }} binnen de marge</template><template
            v-if="streefTelling.nietGehaald">, {{ streefTelling.nietGehaald }} niet gehaald</template>.
          <span v-if="streefTelling.zonderOordeel" class="sub-zin">
            Bij {{ streefTelling.zonderOordeel }} {{ streefTelling.zonderOordeel === 1 ? 'indicator' : 'indicatoren' }} is
            (nog) geen oordeel mogelijk.
          </span>
        </p>
        <p class="inleiding">
          Per indicator een voorstel volgens één vaste regel. De basis is het gemiddelde van de laatste twee
          jaren tot en met {{ streefData.metadata.basis_tot }}. Staat {{ k.eigen.value.naam }} al gunstiger dan de
          vergelijking, of scheelt het minder dan de marge, dan is het voorstel dat niveau <strong>vasthouden</strong>;
          staat ze duidelijk ongunstiger, dan is het voorstel <strong>de helft van de afstand</strong> te overbruggen. Het stoplicht kijkt naar het nieuwste
          cijfer. Een streefwaarde blijft een bestuurlijke keuze: het college of de raad kan een eigen waarde
          vastleggen, die dit voorstel vervangt.
        </p>
        <div class="tabel-wrap">
          <table class="tabel streef">
            <thead>
              <tr>
                <th>Stoplicht</th>
                <th>Indicator</th>
                <th class="num">Basis</th>
                <th class="num">Vergelijking</th>
                <th class="num">Voorstel</th>
                <th class="num">Nu</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in streefRijen" :key="r.spec.id">
                <td><span class="stoplicht" :class="`sl-${r.kleur}`">{{ STOPLICHT[r.kleur] }}</span></td>
                <td>
                  {{ r.spec.label }}
                  <span class="sub">{{ r.spec.richting === 'hoger' ? 'hoger is gunstiger' : r.spec.richting === 'lager' ? 'lager is gunstiger' : `doel ${r.spec.doel}%` }}</span>
                </td>
                <td class="num">{{ toonS(r.eigen?.basis, r.spec) }}<span class="sub">{{ r.eigen?.basisLabel }}</span></td>
                <td class="num">{{ r.spec.richting === 'doel' ? '—' : toonS(r.ref?.basis, r.spec) }}<span class="sub">{{ r.spec.richting === 'doel' ? '' : r.refNaam }}</span></td>
                <td class="num sterk">{{ r.streef == null ? '—' : `${richtingTekst(r.spec)} ${toonS(r.streef, r.spec)}` }}<span class="sub">{{ REGEL_LABEL[r.regel] }}<template v-if="r.marge != null"> · marge {{ r.spec.eenheid === 'euro' ? euro(r.marge) : r.marge.toLocaleString('nl-NL') }}</template></span></td>
                <td class="num">{{ toonS(r.eigen?.actueel?.waarde, r.spec) }}<span class="sub">{{ r.eigen?.actueel?.label }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <Toelichting kop="Waarom deze indicatoren, en waarom niet meer">
          <ul class="lijst">
            <li v-for="r in streefRijen" :key="r.spec.id"><strong>{{ r.spec.label }}.</strong> {{ r.spec.waarom }}</li>
          </ul>
          <p><strong>Bewust zonder streefwaarde:</strong></p>
          <ul class="lijst">
            <li v-for="g in streefData.metadata.geen_streefwaarde" :key="g.wat"><strong>{{ g.wat }}.</strong> {{ g.waarom }}</li>
          </ul>
        </Toelichting>
        <p class="voet">
          Gehaald: het nieuwste cijfer haalt de streefwaarde. Binnen de marge: het verschil is kleiner dan de
          afronding of de onzekerheid van de bron. Bij de GGD-cijfers is de marge de helft van het
          95%-interval, en volgt een nieuw cijfer pas bij de volgende monitor. Vergelijking: het cijfer van de
          bron zelf voor de jeugdzorgregio en Nederland, anders de mediaan van de andere gemeenten in de regio.
        </p>
      </div>

      <div class="card blok">
        <div class="blok-kop">
          <h3>Het lokale team en de verwijzers</h3>
          <span class="badge badge-blue">{{ laatste.periode.label }}</span>
          <span v-if="statusBadge(laatste.periode)" class="badge badge-orange">{{ statusBadge(laatste.periode) }}</span>
        </div>
        <div class="kpis">
          <div class="kpi">
            <span class="kpi-label">Trajecten zonder verwijzer</span>
            <span class="kpi-waarde">{{ pct0(laatste.geen) }}</span>
            <span class="kpi-noot">
              {{ getal(laatste.geenN) }} van {{ getal(laatste.trajecten) }} · regio {{ pct0(laatste.geenRegio) }} ·
              landelijk {{ pct0(laatste.geenNl) }}
            </span>
          </div>
          <div class="kpi" v-if="eerste && eerste !== laatste">
            <span class="kpi-label">Was in {{ eerste.periode.label }}</span>
            <span class="kpi-waarde">{{ pct0(eerste.geen) }}</span>
            <span class="kpi-noot">{{ getal(eerste.geenN) }} van {{ getal(eerste.trajecten) }} trajecten</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Jongeren met hulp van het wijkteam</span>
            <span class="kpi-waarde">{{ pct1(laatste.wijkteam) }}</span>
            <span class="kpi-noot">van alle 0- tot 23-jarigen · regio {{ pct1(laatste.wijkteamRegio) }} · landelijk {{ pct1(laatste.wijkteamNl) }}</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Via de huisarts</span>
            <span class="kpi-waarde">{{ pct0(laatste.huisarts) }}</span>
            <span class="kpi-noot">van de trajecten; de gemeente beslist hier niet over de toegang</span>
          </div>
        </div>
        <div class="grafiek"><canvas ref="canvasVerwijzer" /></div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Jaar</th>
                <th class="num">Trajecten</th>
                <th class="num">Geen verwijzer</th>
                <th class="num">Gemeentelijke toegang</th>
                <th class="num">Huisarts</th>
                <th class="num">Jongeren via wijkteam</th>
                <th class="num">Jeugdhulp in natura</th>
                <th class="num">Met verblijf*</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in [...reeks].reverse()" :key="r.periode.code">
                <td>{{ r.periode.label }}</td>
                <td class="num">{{ getal(r.trajecten) }}</td>
                <td class="num">{{ pct0(r.geen) }}</td>
                <td class="num">{{ pct0(r.toegang) }}</td>
                <td class="num">{{ pct0(r.huisarts) }}</td>
                <td class="num">{{ pct1(r.wijkteam) }}</td>
                <td class="num">{{ pct1(r.jeugdhulp) }}</td>
                <td class="num">{{ pct1(r.verblijf) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="voet">
          Verwijzers als aandeel van alle trajecten in natura. Jongeren via wijkteam en jeugdhulp in natura
          als aandeel van alle 0- tot 23-jarigen. * Met verblijf: aandeel van de jongeren tot 18 jaar mét
          jeugdhulp (regio {{ pct1(laatste.verblijfRegio) }}, landelijk {{ pct1(laatste.verblijfNl) }}).
          Aantallen afgerond op vijftallen.
        </p>
      </div>

      <div class="card blok" v-if="geld.length">
        <div class="blok-kop"><h3>Geld: de voorkant tegenover maatwerk</h3></div>
        <p class="inleiding">
          Lasten per inwoner uit de jaarrekening (Iv3). De voorkant is samenkracht en burgerparticipatie,
          de toegang en wijkteams en volksgezondheid. Dat is breder dan jeugd: ook de Wmo-toegang en
          welzijn voor volwassenen zitten erin. Maatwerk is de jeugdhulp zelf. De taakveldcodes staan bij
          de kolomkoppen als je erop wijst.
          Gestippeld: de mediaan van de andere gemeenten in de jeugdzorgregio.
        </p>
        <div class="grafiek"><canvas ref="canvasGeld" /></div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Jaar</th>
                <th class="num" title="Taakveld 6.1">Samenkracht</th>
                <th class="num" title="Taakveld 6.2">Toegang</th>
                <th class="num" title="Taakveld 7.1">Volksgezondheid</th>
                <th class="num" title="Taakvelden 6.1, 6.2 en 7.1">Voorkant samen</th>
                <th class="num" title="Taakvelden 6.72 en 6.82">Jeugd maatwerk</th>
                <th class="num">Regio: voorkant</th>
                <th class="num">Regio: maatwerk</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in [...geld].reverse()" :key="r.jaar">
                <td>{{ r.jaar }}</td>
                <td class="num">{{ euro(r.samenkracht) }}</td>
                <td class="num">{{ euro(r.toegang) }}</td>
                <td class="num">{{ euro(r.volksgezondheid) }}</td>
                <td class="num sterk">{{ euro(r.voorkant) }}</td>
                <td class="num sterk">{{ euro(r.maatwerk) }}</td>
                <td class="num">{{ euro(med(r.jaar, 'voorkant')) }}</td>
                <td class="num">{{ euro(med(r.jaar, 'maatwerk')) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="voet">
          Euro per inwoner. Gemeenten boeken de toegang verschillend (apart, of integraal met de Wmo), dus
          een verschil met de regio kan een andere boeking zijn. Hetzelfde geldt binnen één gemeente: een
          sprong van het ene op het andere jaar in één taakveld is vaak een verschuiving in de
          administratie en geen nieuw beleid. Leg zo'n sprong naast de eigen jaarstukken voordat je er
          een conclusie aan verbindt.
        </p>
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Een verschuiving is nog geen bewijs dat het werkt">
          <p>
            Als het lokale team meer zelf doet, stijgt het aandeel trajecten zonder verwijzer. Of daardoor
            minder kinderen zwaardere hulp nodig hebben, is uit deze cijfers niet af te leiden: daarvoor
            zijn de aantallen te klein en de reeks te kort, en spelen ook andere dingen mee, zoals de
            nieuwe werkwijze in de regio sinds 2024. Lees de reeksen als aanleiding voor het gesprek met
            het team en de regio.
          </p>
        </Toelichting>
        <Toelichting kop="Meer registreren lijkt op meer zorg">
          <p>
            Hulp van het lokale team telt in de CBS-cijfers mee zodra de gemeente die als traject
            registreert. Een gemeente die lokaal veel opvangt, kan daardoor méér jongeren met jeugdhulp
            laten zien dan een gemeente die doorverwijst. Het totaalpercentage is dus geen maat voor succes
            of falen van deze aanpak.
          </p>
        </Toelichting>
        <Toelichting kop="Wie investeert, en wie heeft het voordeel">
          <p>
            Wat een gemeente aan de voorkant uitgeeft, levert niet altijd een besparing op in haar eigen
            begroting. Een deel van het voordeel valt bij de zorgverzekeraar, het onderwijs of later in het
            leven. Dat maakt investeren in preventie bestuurlijk lastig te verantwoorden met alleen de eigen
            cijfers; deze pagina laat daarom beide kanten zien en niet één saldo.
          </p>
        </Toelichting>
        <Toelichting kop="Wat hier ontbreekt">
          <p>
            Hoe het lokale team er zelf voor staat (caseload, bezetting, wachttijd) staat in geen openbare
            bron, en ook aanvragen voor diagnostiek en de instroom per school niet. De actuele stand per
            kwartaal ligt bij de aanbieders in de regio.
          </p>
        </Toelichting>
      </div>

      <p class="bron">
        {{ trajecten.metadata.bron }} · {{ gebruik?.metadata.bron }} · Iv3-levering van gemeenten aan het CBS ·
        CBS bijgewerkt {{ trajecten.metadata.cbs_gewijzigd }}
      </p>
    </template>

    <p v-else-if="!ontbreekt && !fout" class="leeg">Laden…</p>
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 10px; margin-bottom: 6px; flex-wrap: wrap; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.kernzin { font-size: var(--letter-basis); line-height: var(--regel-ruim); margin: 0 0 10px; max-width: 72ch; text-wrap: pretty; }
.sub-zin { font-size: var(--letter-gewoon); color: var(--text-muted); }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin: 8px 0 14px; max-width: var(--maat); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin: 14px 0 20px; }
.kpi { display: flex; flex-direction: column; gap: 2px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 600; font-variant-numeric: tabular-nums; }
.kpi-noot { font-size: var(--letter-klein); color: var(--text-muted); }
.grafiek { height: 260px; margin-bottom: 16px; }
.tabel .sterk { font-weight: 600; }
.streef .sub { display: block; font-size: var(--letter-klein); font-weight: 400; color: var(--text-muted); }
.stoplicht { display: inline-block; padding: 2px 8px; border-radius: var(--hoek-xs); font-size: var(--letter-klein); font-weight: 600; white-space: nowrap; }
.sl-pos { background: color-mix(in srgb, var(--green) 20%, transparent); color: var(--green); }
.sl-mid { background: color-mix(in srgb, var(--orange) 20%, transparent); color: var(--orange); }
.sl-neg { background: color-mix(in srgb, var(--red) 20%, transparent); color: var(--red); }
.sl-grijs { background: var(--surface2); color: var(--text-muted); }
.lijst { margin: 4px 0 8px 18px; font-size: var(--letter-gewoon); }
.lijst li { margin-bottom: 4px; }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; max-width: var(--maat); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
