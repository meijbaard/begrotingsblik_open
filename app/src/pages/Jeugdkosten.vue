<script setup lang="ts">
// Jeugdzorg: kosten. De lasten van de Jeugdwet uit de Iv3-levering aan het
// CBS, per inwoner en per jongere met jeugdzorg, naast een vergelijkingsgroep.
//
// ALLEEN 6.72 + 6.82 SAMEN. In 2023 kregen de jeugdtaakvelden lettercodes en
// schoof jeugdhulp met verblijf van 6.82 naar 6.72; in 2025 kwamen er weer
// nieuwe nummers. Elk afzonderlijk taakveld maakt daardoor een sprong die er
// niet is. Opgeteld blijft de reeks vergelijkbaar, want elke nieuwe code
// heeft een van deze twee als ouder (data/iv3/taakvelden.json). Een fijnere
// vertaling oud → nieuw bestaat niet, en die verzinnen we hier niet.
//
// DE TOEGANG TELT NIET MEE. Wijkteams staan op 6.2 (tot 2024) of 6.21–6.23
// (vanaf 2025), samen met de Wmo. Sommige gemeenten boeken de jeugdtoegang op
// 'Integraal' (6.23). Optellen zou de Wmo meetellen; weglaten maakt het
// bedrag een ondergrens. De pagina zegt dat.
//
// PER JONGERE is een verhouding tussen twee registraties: Iv3-lasten gedeeld
// door het CBS-aantal jongeren met jeugdzorg in hetzelfde kalenderjaar. Het
// is geen kostprijs; pgb-lasten zitten in de teller en pgb-jongeren in de
// noemer, maar overhead en voorzieningen buiten de Jeugdwet ook.
import { landelijkeProvincie } from '@/lib/landelijk';
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { gebruikJeugdKeuze } from '@/lib/jeugdkeuze';
import {
  laadIv3Index, laadIv3Taakvelden, laadIv3Gemeente, levering, jarenMet, perInwoner,
  inwonersVan, realisatiegraad,
  type Iv3Index, type Iv3Taakvelden, type Iv3Gemeente,
} from '@/lib/iv3';
import { mediaan } from '@/lib/buren';
import { bedragLeesbaar } from '@/lib/bedrag';
import {
  laadGebruik, jeugdLasten, jeugdUitsplitsing, perJongere, OntbrekendeData,
  type GebruikData,
} from '@/lib/jeugd';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';

const { maak, wis } = gebruikGrafieken();
const k = gebruikJeugdKeuze();
const { gemeente } = k;

const index = ref<Iv3Index | null>(null);
const tv = ref<Iv3Taakvelden | null>(null);
const gebruik = ref<GebruikData | null>(null);
const bestanden = ref<Record<string, Iv3Gemeente>>({});
const ontbreekt = ref(false);
const fout = ref('');

const infoVan = (code: string) => index.value?.gemeenten.find((g) => g.code === code) ?? null;
const eigenIv3 = computed(() => (k.code.value ? bestanden.value[k.code.value] : undefined));

/** Jongeren met jeugdzorg in een kalenderjaar (CBS), of null. */
const jongeren = (code: string, jaar: number) =>
  gebruik.value?.gebieden[code]?.reeks[`${jaar}JJ00`]?.jeugdzorg?.n ?? null;

interface Jaarregel {
  jaar: number;
  rekening: number | null; // × €1.000
  begroting: number | null;
  perInw: number | null;
  perInwBeg: number | null;
  jongeren: number | null;
  perJongere: number | null;
}

function regelsVan(code: string): Jaarregel[] {
  const g = bestanden.value[code];
  const info = infoVan(code);
  if (!g || !tv.value) return [];
  const alle = [...new Set([...jarenMet(g, 'jaarrekening'), ...jarenMet(g, 'begroting')])].sort();
  return alle.map((jaar) => {
    const rek = levering(g, jaar, 'jaarrekening');
    const beg = levering(g, jaar, 'begroting');
    const rekL = rek ? jeugdLasten(rek.taakvelden, tv.value!).l : null;
    const begL = beg ? jeugdLasten(beg.taakvelden, tv.value!).l : null;
    const inw = inwonersVan(info, jaar);
    const n = jongeren(code, jaar);
    return {
      jaar,
      rekening: rekL,
      begroting: begL,
      perInw: perInwoner(rekL, inw),
      perInwBeg: perInwoner(begL, inw),
      jongeren: n,
      perJongere: perJongere(rekL, n),
    };
  });
}

const eigenRegels = computed(() => (k.code.value ? regelsVan(k.code.value) : []));
const laatsteRek = computed(() => [...eigenRegels.value].reverse().find((r) => r.rekening != null) ?? null);
const laatsteBeg = computed(() => [...eigenRegels.value].reverse().find((r) => r.begroting != null) ?? null);
const metJongeren = computed(() => [...eigenRegels.value].reverse().find((r) => r.perJongere != null) ?? null);

/** De uitsplitsing naar sub-code, alleen voor het laatste rekeningjaar: binnen
 *  één indeling, nooit over de grens van 2023 of 2025 heen. */
const uitsplitsing = computed(() => {
  const g = eigenIv3.value;
  const jaar = laatsteRek.value?.jaar;
  if (!g || !jaar || !tv.value) return [];
  const rek = levering(g, jaar, 'jaarrekening');
  return rek ? jeugdUitsplitsing(rek.taakvelden, tv.value).sort((a, b) => b.lasten - a.lasten) : [];
});
const indelingVan = (jaar: number) => (jaar >= 2025 ? 'de indeling vanaf 2025' : jaar >= 2023 ? 'de indeling van 2023–2024' : 'de klassieke indeling (tot en met 2022)');

// ── Vergelijkingsgroep ────────────────────────────────────────────────────
const groepRegels = computed(() => (k.groep.value?.leden ?? []).map((c) => ({
  code: c, naam: k.naamVan(c), eigen: c === k.code.value, regels: regelsVan(c),
})));
const vergelijkJaar = computed(() => laatsteRek.value?.jaar ?? null);
const groepRijen = computed(() => {
  const j = vergelijkJaar.value;
  if (!j) return [];
  return groepRegels.value.map((g) => {
    const r = g.regels.find((x) => x.jaar === j);
    const r21 = g.regels.find((x) => x.jaar === 2021);
    return {
      ...g,
      perInw: r?.perInw ?? null,
      perJongere: r?.perJongere ?? null,
      perInwBeg: g.regels.find((x) => x.jaar === laatsteBeg.value?.jaar)?.perInwBeg ?? null,
      groei: r?.perInw != null && r21?.perInw ? Math.round(((r.perInw / r21.perInw) - 1) * 100) : null,
    };
  }).sort((a, b) => (b.perInw ?? -1) - (a.perInw ?? -1));
});
const groepMediaan = computed(() => {
  const anderen = groepRijen.value.filter((r) => !r.eigen);
  const m = (s: 'perInw' | 'perJongere' | 'perInwBeg') =>
    mediaan(anderen.map((r) => r[s]).filter((v): v is number => v != null));
  return { perInw: m('perInw'), perJongere: m('perJongere'), perInwBeg: m('perInwBeg'), n: anderen.length };
});

async function laadGroep() {
  const nodig = [...new Set([...(k.groep.value?.leden ?? []), ...(k.code.value ? [k.code.value] : [])])]
    .filter((c) => !bestanden.value[c] && infoVan(c));
  const binnen = await Promise.all(nodig.map((c) => laadIv3Gemeente(c).then((g) => [c, g] as const).catch(() => null)));
  const nieuw = { ...bestanden.value };
  for (const x of binnen) if (x) nieuw[x[0]] = x[1];
  bestanden.value = nieuw;
}

// ── Grafiek: per inwoner, eigen gemeente tegen de mediaan van de groep ────
const canvas = ref<HTMLCanvasElement>();
const kleur = (naam: string) => getComputedStyle(document.documentElement).getPropertyValue(naam).trim();
function teken() {
  wis();
  if (!canvas.value || !eigenRegels.value.length) return;
  const jaren = eigenRegels.value.filter((r) => r.rekening != null).map((r) => r.jaar);
  const anderen = groepRegels.value.filter((g) => !g.eigen);
  const med = jaren.map((j) => mediaan(anderen
    .map((g) => g.regels.find((r) => r.jaar === j)?.perInw)
    .filter((v): v is number => v != null)));
  maak(canvas.value, {
    type: 'line',
    data: {
      labels: jaren.map(String),
      datasets: [
        {
          label: k.eigen.value?.naam ?? 'Gemeente',
          data: jaren.map((j) => eigenRegels.value.find((r) => r.jaar === j)?.perInw ?? null),
          borderColor: kleur('--serie-1'), backgroundColor: kleur('--serie-1'), borderWidth: 2, pointRadius: 4,
        },
        {
          label: `Mediaan ${k.groep.value?.naam ?? 'groep'}`,
          data: med,
          borderColor: kleur('--serie-2'), backgroundColor: kleur('--serie-2'), borderWidth: 2, pointRadius: 4,
          borderDash: [6, 4],
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      scales: { y: { beginAtZero: true, ticks: { callback: (v) => euro(Number(v)) } } },
      plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${euro(c.parsed.y)} per inwoner` } } },
    },
  });
}

// ── Opmaak ────────────────────────────────────────────────────────────────
const euro = (v: number | null | undefined) => (v == null ? '—' : `€ ${Math.round(v).toLocaleString('nl-NL')}`);
// Totaalbedragen (× €1.000 in de data) in de notatie van de rest van het
// dashboard: "€ 4,2 mln", onder het miljoen hele euro's (lib/bedrag.ts).
// Ook in de tabellen, zodat de kop geen "× € 1.000" meer hoeft te dragen.
const bedrag = (k_: number | null | undefined) => bedragLeesbaar(k_);
const getal = (v: number | null | undefined) => (v == null ? '—' : v.toLocaleString('nl-NL'));
const pctTekst = (v: number | null) => (v == null ? '—' : `${v > 0 ? '+' : ''}${v}%`);

async function laad() {
  await k.laad();
  try {
    [index.value, tv.value] = await Promise.all([laadIv3Index(), laadIv3Taakvelden()]);
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
    return;
  }
  // Zonder jeugdcijfers blijven de bedragen staan; alleen 'per jongere' valt weg.
  try { gebruik.value = await laadGebruik(); } catch { /* per jongere wordt een streep */ }
  await laadGroep();
}
laad();

watch([() => k.groep.value, () => k.code.value], () => { if (index.value) laadGroep(); });
watch([eigenRegels, groepRegels, canvas], () => teken());
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Jeugdzorg: kosten — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">De lasten van de Jeugdwet uit de Iv3-levering, per inwoner en per jongere</p>

    <PaginaUitleg>
      Elke gemeente levert haar begroting en jaarrekening per taakveld aan het CBS (Iv3). Deze pagina
      telt de twee taakvelden van de Jeugdwet op: <strong>6.72</strong> (maatwerkdienstverlening 18-)
      en <strong>6.82</strong> (geëscaleerde zorg 18-), met alle sub-codes die sinds 2023 zijn
      ingevoerd. Alleen die som is over de jaren vergelijkbaar. De toegang via het
      <Begrip sleutel="wijkteam" map="jeugd">wijkteam</Begrip> telt níet mee: die is in de Iv3-data niet
      los te zien van de Wmo. Het bedrag is daarom een ondergrens van wat jeugd de gemeente kost.
    </PaginaUitleg>

    <Terugval v-if="fout || k.fout.value" soort="fout">{{ fout || k.fout.value }}</Terugval>

    <Terugval v-else-if="ontbreekt || k.ontbreekt.value" soort="ontbreekt">
      De Iv3-gegevens of de jeugdregio's zijn nog niet opgehaald.
    </Terugval>

    <Terugval v-else-if="index && k.regios.value && !k.code.value" soort="ontbreekt" badge="Buiten de selectie">
      {{ gemeente.huidige?.naam }} staat niet in de selectie van de Iv3-laag (<code>data/iv3/index.json</code>).
    </Terugval>

    <template v-else-if="index && k.eigen.value && eigenIv3">
      <div class="card blok">
        <div class="blok-kop">
          <h3>Lasten jeugd in {{ k.eigen.value.naam }}</h3>
          <span v-if="laatsteRek" class="badge badge-blue">jaarrekening {{ laatsteRek.jaar }}</span>
        </div>
        <div class="kpis">
          <div class="kpi">
            <span class="kpi-label" title="Taakvelden 6.72 en 6.82, met hun sub-codes">Lasten jeugdhulp</span>
            <span class="kpi-waarde">{{ bedrag(laatsteRek?.rekening) }}</span>
            <span class="kpi-noot">jaarrekening {{ laatsteRek?.jaar }}</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Per inwoner</span>
            <span class="kpi-waarde">{{ euro(laatsteRek?.perInw) }}</span>
            <span class="kpi-noot" v-if="groepMediaan.perInw != null">
              mediaan {{ k.groep.value?.naam }}: {{ euro(groepMediaan.perInw) }}
            </span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Per jongere met jeugdzorg</span>
            <span class="kpi-waarde">{{ euro(metJongeren?.perJongere) }}</span>
            <span class="kpi-noot" v-if="metJongeren">
              {{ metJongeren.jaar }}: {{ getal(metJongeren.jongeren) }} jongeren (CBS)
            </span>
          </div>
          <div class="kpi" v-if="laatsteBeg">
            <span class="kpi-label">Begroot per inwoner</span>
            <span class="kpi-waarde">{{ euro(laatsteBeg.perInwBeg) }}</span>
            <span class="kpi-noot">primitieve begroting {{ laatsteBeg.jaar }}</span>
          </div>
        </div>

        <!-- Dubbel geld: de geldregel bovenaan
             (lib/domeingeld.ts) noemt het netto bedrag van hetzelfde cluster. -->
        <p v-if="!landelijkeProvincie()" class="voet verschil">
          Dit zijn de lasten; de regel <em>Het geld</em> bovenaan noemt voor dezelfde taakvelden het netto
          bedrag, met de baten (zoals bijdragen van regiogemeenten) eraf, en komt daardoor lager uit.
        </p>

        <div class="pillen" role="group" aria-label="Vergelijkingsgroep">
          <button v-for="g in k.groepen.value" :key="g.soort" class="pil"
                  :class="{ actief: k.groep.value?.soort === g.soort }" @click="k.soort.value = g.soort">
            {{ g.naam }}
          </button>
        </div>
        <div class="grafiek"><canvas ref="canvas" /></div>
        <p class="voet">
          Jaarrekening, lasten per inwoner. De mediaan is die van de andere
          {{ groepMediaan.n }} gemeenten in de groep die in de Iv3-selectie staan, zonder
          {{ k.eigen.value.naam }} zelf.
        </p>
      </div>


      <div class="card blok">
        <div class="blok-kop"><h3>Per jaar</h3></div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Jaar</th>
                <th class="num">Begroting</th>
                <th class="num">Jaarrekening</th>
                <th class="num">Realisatie</th>
                <th class="num">Per inwoner</th>
                <th class="num">Jongeren (CBS)</th>
                <th class="num">Per jongere</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in [...eigenRegels].reverse()" :key="r.jaar">
                <td>{{ r.jaar }}</td>
                <td class="num">{{ bedrag(r.begroting) }}</td>
                <td class="num">{{ bedrag(r.rekening) }}</td>
                <td class="num">{{ realisatiegraad(r.begroting, r.rekening) == null ? '—' : `${Math.round(realisatiegraad(r.begroting, r.rekening)!)}%` }}</td>
                <td class="num">{{ euro(r.perInw) }}</td>
                <td class="num">{{ getal(r.jongeren) }}</td>
                <td class="num">{{ euro(r.perJongere) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="voet">
          De begroting is de primitieve: zoals vastgesteld vóór het jaar begon, zonder
          begrotingswijzigingen. Jongeren met jeugdzorg zijn er vanaf 2021; het laatste jaar is bij het
          CBS nog nader voorlopig.
        </p>
      </div>

      <div class="card blok" v-if="uitsplitsing.length && laatsteRek">
        <div class="blok-kop">
          <h3>Waaruit de lasten bestaan</h3>
          <span class="badge badge-blue">jaarrekening {{ laatsteRek.jaar }}</span>
        </div>
        <p class="inleiding">
          Per sub-code volgens {{ indelingVan(laatsteRek.jaar) }}. Deze uitsplitsing staat er alleen voor
          één jaar: de codes zijn in 2023 en 2025 veranderd, en een vertaling van de oude naar de nieuwe
          indeling bestaat niet. Gemeenten boeken bovendien niet allemaal op dezelfde manier: een
          verschuiving tussen twee sub-codes kan een andere boeking zijn en geen andere zorg.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr><th>Taakveld</th><th class="num">Lasten</th><th class="num">Deel</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in uitsplitsing" :key="r.code">
                <td :title="`Taakveld ${r.code}`">{{ r.naam }}</td>
                <td class="num">{{ bedrag(r.lasten) }}</td>
                <td class="num">{{ laatsteRek.rekening ? `${Math.round((r.lasten / laatsteRek.rekening) * 100)}%` : '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card blok">
        <div class="blok-kop">
          <h3>Vergelijken</h3>
          <span v-if="vergelijkJaar" class="badge badge-blue">jaarrekening {{ vergelijkJaar }}</span>
        </div>
        <p class="inleiding" v-if="k.groep.value && k.groep.value.leden.length < k.groep.value.ledenTotaal">
          {{ k.groep.value.leden.length }} van de {{ k.groep.value.ledenTotaal }} leden staan in de Iv3-selectie.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Gemeente</th>
                <th class="num">Per inwoner</th>
                <th class="num">Per jongere</th>
                <th class="num">Sinds 2021</th>
                <th class="num">Begroot per inwoner {{ laatsteBeg?.jaar }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in groepRijen" :key="r.code" :class="{ eigen: r.eigen }">
                <td>{{ r.naam }}</td>
                <td class="num">{{ euro(r.perInw) }}</td>
                <td class="num">{{ euro(r.perJongere) }}</td>
                <td class="num">{{ pctTekst(r.groei) }}</td>
                <td class="num">{{ euro(r.perInwBeg) }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <th>Mediaan van de anderen</th>
                <th class="num">{{ euro(groepMediaan.perInw) }}</th>
                <th class="num">{{ euro(groepMediaan.perJongere) }}</th>
                <th class="num"></th>
                <th class="num">{{ euro(groepMediaan.perInwBeg) }}</th>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="voet">
          Een streep: de jaarrekening of het CBS-aantal ontbreekt voor die gemeente of dat jaar.
        </p>
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Waarom alleen 6.72 en 6.82 samen">
          <p>
            In 2023 zijn de jeugdtaakvelden opgesplitst in lettercodes, en daarbij verhuisde jeugdhulp
            met verblijf van 6.82 naar 6.72. In 2025 kwamen er opnieuw nieuwe nummers. Elk taakveld
            afzonderlijk laat daardoor een sprong zien die in werkelijkheid niet bestaat; de som van de
            twee niet.
          </p>
        </Toelichting>
        <Toelichting kop="Het bedrag is een ondergrens">
          <p>
            De toegang — het wijkteam, het jeugdteam — staat in de Iv3-data op hetzelfde taakveld als de
            Wmo, en sommige gemeenten boeken die op 'Integraal'. Ook de lasten van overhead en van
            preventie buiten de Jeugdwet tellen hier niet mee. Wat jeugd een gemeente in totaal kost, is
            dus hoger.
          </p>
        </Toelichting>
        <Toelichting kop="Per jongere is geen kostprijs">
          <p>
            Het bedrag per jongere deelt de Iv3-lasten door het aantal jongeren met jeugdzorg volgens het
            CBS. Het zijn twee registraties met een eigen afbakening: dezelfde jongere telt bij het CBS bij
            de gemeente van het woonplaatsbeginsel, en de lasten staan bij de gemeente die betaalt. Het is
            een aanwijzing voor de zwaarte van de zorg, geen prijs per kind.
          </p>
        </Toelichting>
        <Toelichting kop="Verschillen komen ook uit de inkoop">
          <p>
            Gemeenten in één jeugdzorgregio kopen vaak samen in en verdelen de kosten volgens een eigen
            verdeelsleutel. Een lager bedrag per inwoner kan dus een andere verdeling binnen de regio zijn,
            en niet minder zorg.
          </p>
        </Toelichting>
      </div>

      <p class="bron">
        Iv3-levering van gemeenten aan het CBS · jongeren met jeugdzorg: CBS 85099NED ·
        Iv3 opgehaald {{ index.metadata.gegenereerd_op }}
      </p>
    </template>

    <p v-else-if="!ontbreekt && !fout" class="leeg">Laden…</p>
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 10px; margin-bottom: 6px; flex-wrap: wrap; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin: 10px 0 14px; max-width: var(--maat); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin: 14px 0 20px; }
.kpi { display: flex; flex-direction: column; gap: 2px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 600; font-variant-numeric: tabular-nums; }
.kpi-noot { font-size: var(--letter-klein); color: var(--text-muted); }
.pillen { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
.grafiek { height: 260px; margin-bottom: 8px; }
.tabel tr.eigen td { font-weight: 600; }
.tabel tfoot th { font-size: var(--letter-gewoon); font-weight: 500; padding: 6px 8px; border-top: 1px solid var(--border); text-align: left; }
.tabel tfoot th.num { text-align: right; font-variant-numeric: tabular-nums; }
.voet.verschil { margin: -8px 0 14px; }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; max-width: var(--maat); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
