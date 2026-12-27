<script setup lang="ts">
// Oekraïense ontheemden: hoeveel mensen met de Oekraïense nationaliteit in
// deze gemeente staan ingeschreven, hoe ze wonen, en hoe de landelijke opvang
// zich ontwikkelt.
//
// TWEE TELLINGEN DIE ELKAAR NIET VERVANGEN.
//
// Het CBS telt inschrijvingen in de Basisregistratie Personen, per gemeente,
// halfjaarlijks. Dat zegt wie waar woont, niet wie in de opvang zit: iemand
// die zelfstandig huurt staat er ook in. Justitie en Veiligheid telt bedden in
// de opvang, ongeveer maandelijks, maar alléén landelijk — er bestaat geen
// openbare beddenreeks per gemeente. Die twee staan daarom in aparte blokken
// en worden nooit van elkaar afgetrokken.
//
// KLEINE AANTALLEN. Het CBS publiceert deze tabel zonder onderdrukking, dus er
// staan gemeenten met een handvol mensen in. Onder de grens in het databestand
// (metadata.klein) toont deze pagina alleen het totaal en geen uitsplitsing:
// een leeftijdsverdeling van acht mensen is een beschrijving van een gezin.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import {

  laadOekraine, laatstePeiling, laatstePunt, magUitsplitsen,
  OntbrekendeData, type OekraineData, type OekraineGemeente,
} from '@/lib/opvang';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import Begrip from '@/components/Begrip.vue';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();

const gemeente = useGemeente();
const data = ref<OekraineData | null>(null);
const ontbreekt = ref(false);
const fout = ref('');

const peiling = computed(() => laatstePeiling(data.value?.peilingen));
const eigen = computed<OekraineGemeente | null>(() => peiling.value?.gemeenten[gemeente.actief] ?? null);
const nederland = computed(() => peiling.value?.nederland ?? null);
const velden = computed(() => data.value?.metadata.velden ?? {});
const klein = computed(() => data.value?.metadata.klein ?? 10);
const uitsplitsen = computed(() => !!eigen.value && magUitsplitsen(eigen.value, klein.value));
const punt = computed(() => laatstePunt(data.value?.landelijk));

const MAANDEN = ['januari', 'februari', 'maart', 'april', 'mei', 'juni',
  'juli', 'augustus', 'september', 'oktober', 'november', 'december'];
const datumNL = (iso?: string) => {
  if (!iso) return '';
  const [j, m, d] = iso.split('-').map(Number);
  return `${d} ${MAANDEN[m - 1]} ${j}`;
};
const getal = (v: number) => v.toLocaleString('nl-NL');
const eenDecimaal = (v: number) =>
  v.toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

const groepen = computed(() => Object.entries(eigen.value?.leeftijd ?? {}).map(([label, aantal]) => ({ label, aantal })));

/** Het aandeel dat op een voorheen onbewoond adres woont. Zegt of de opvang
 *  in leegstaande panden zit of tussen bestaande bewoners. */
const onbewoondDeel = computed(() => {
  const e = eigen.value;
  if (!e?.huisvesting || !e.totaal) return null;
  return (e.huisvesting.voorheen_onbewoond / e.totaal) * 100;
});

const vergelijking = computed(() => {
  const p = peiling.value;
  if (!p) return [];
  const mij = gemeente.huidige;
  const regios = new Set(mij?.regios ?? []);
  return gemeente.vergelijkers
    .filter((g) => {
      if (g.slug === gemeente.actief) return true;
      if (!p.gemeenten[g.slug]) return false;
      if (!regios.size) return true;
      return (g.regios ?? []).some((r) => regios.has(r));
    })
    .filter((g) => p.gemeenten[g.slug])
    .map((g) => {
      const c = p.gemeenten[g.slug];
      return {
        slug: g.slug,
        naam: c.naam,
        eigen: g.slug === gemeente.actief,
        totaal: c.totaal,
        per_1000: c.per_1000,
        zelfstandig: c.totaal && c.adresbewoning ? (c.adresbewoning.zelfstandig / c.totaal) * 100 : null,
      };
    })
    .sort((a, b) => b.per_1000 - a.per_1000);
});

// ── Landelijke reeks: ingeschrevenen en bedden ────────────────────────────
const canvas = ref<HTMLCanvasElement>();
const kleur = (naam: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(naam).trim();

function tekenGrafiek() {
  wis();
  const reeks = data.value?.landelijk ?? [];
  if (!canvas.value || reeks.length < 2) return;
  maak(canvas.value, {
    type: 'line',
    data: {
      labels: reeks.map((r) => r.datum),
      datasets: [
        {
          label: 'Ingeschreven bij gemeenten',
          data: reeks.map((r) => r.ingeschreven),
          borderColor: kleur('--serie-1'),
          backgroundColor: kleur('--serie-1'),
          pointRadius: 0,
          tension: 0.15,
        },
        {
          label: 'Bedden in gebruik',
          data: reeks.map((r) => r.bedden_in_gebruik),
          borderColor: kleur('--serie-3'),
          backgroundColor: kleur('--serie-3'),
          pointRadius: 0,
          tension: 0.15,
        },
        {
          label: 'Beschikbare bedden',
          data: reeks.map((r) => r.bedden_beschikbaar),
          borderColor: kleur('--serie-4'),
          backgroundColor: kleur('--serie-4'),
          pointRadius: 0,
          borderDash: [4, 3],
          tension: 0.15,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      scales: {
        x: { ticks: { maxTicksLimit: 8, callback: (_v, i) => reeks[i]?.datum.slice(0, 7) ?? '' } },
        y: { beginAtZero: true, ticks: { callback: (v) => getal(Number(v)) } },
      },
      plugins: {
        tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${getal(Number(c.parsed.y))}` } },
      },
    },
  });
}

async function laad() {
  try {
    data.value = await laadOekraine();
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
}
laad();

watch([data, canvas], () => tekenGrafiek());
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Oekraïense ontheemden — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      Ingeschreven ontheemden per gemeente, en de landelijke opvangcapaciteit
    </p>

    <PaginaUitleg>
      Mensen die door de oorlog uit Oekraïne zijn gevlucht, verblijven hier onder de
      <Begrip sleutel="richtlijn_tijdelijke_bescherming" map="opvang">Richtlijn Tijdelijke
      Bescherming</Begrip>. Ze doorlopen <strong>geen asielprocedure</strong>, tellen niet mee in de
      taakstelling huisvesting en niet in de opgave uit de Spreidingswet. De cijfers per gemeente
      komen uit de <Begrip sleutel="brp" map="opvang">Basisregistratie Personen</Begrip> en gaan over
      inschrijvingen: wie zelfstandig huurt staat er net zo goed in als wie in een gemeentelijke
      opvanglocatie zit. De beddencijfers gaan wél over opvang, maar bestaan alleen landelijk.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      De cijfers over Oekraïense ontheemden zijn nog niet opgehaald.
    </Terugval>

    <template v-else-if="data">
      <template v-if="eigen && peiling">
        <div class="card blok">
          <div class="blok-kop">
            <h3>Ingeschreven in {{ eigen.naam }}</h3>
            <span class="badge badge-blue">stand {{ datumNL(peiling.peildatum) }}</span>
          </div>

          <div class="kpis">
            <div class="kpi">
              <span class="kpi-label">Ingeschreven</span>
              <span class="kpi-waarde">{{ getal(eigen.totaal) }}</span>
              <span class="kpi-noot">personen met de Oekraïense nationaliteit</span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Per 1.000 inwoners</span>
              <span class="kpi-waarde">{{ eenDecimaal(eigen.per_1000) }}</span>
              <span class="kpi-noot" v-if="nederland">
                landelijk {{ eenDecimaal(nederland.per_1000) }}
              </span>
            </div>
            <div v-if="uitsplitsen && eigen.adresbewoning" class="kpi">
              <span class="kpi-label">Zelfstandig wonend</span>
              <span class="kpi-waarde">{{ getal(eigen.adresbewoning.zelfstandig) }}</span>
              <span class="kpi-noot">
                de overige {{ getal(eigen.adresbewoning.overig) }}
                wonen op een ander soort adres
              </span>
            </div>
            <div v-if="uitsplitsen && eigen.huisvesting && onbewoondDeel !== null" class="kpi">
              <span class="kpi-label">Op een voorheen leeg adres</span>
              <span class="kpi-waarde">{{ Math.round(onbewoondDeel) }}%</span>
              <span class="kpi-noot">
                {{ getal(eigen.huisvesting.voorheen_onbewoond) }} van de {{ getal(eigen.totaal) }}
              </span>
            </div>
          </div>

          <div v-if="uitsplitsen" class="naast-elkaar">
            <div v-if="groepen.length">
              <h4>Naar leeftijd</h4>
              <div class="tabel-wrap">
                <table class="tabel">
                  <thead>
                    <tr><th>Leeftijd</th><th class="num">Personen</th><th class="num">Deel</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="g in groepen" :key="g.label">
                      <td>{{ g.label }}</td>
                      <td class="num">{{ getal(g.aantal) }}</td>
                      <td class="num">{{ Math.round((g.aantal / eigen.totaal) * 100) }}%</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <p class="voet">
                Het CBS publiceert zeven leeftijdsgroepen; die zijn hier samengevoegd, zodat er geen groep van
                een paar mensen in beeld komt.
              </p>
            </div>
            <div v-if="eigen.adresbewoning">
              <h4>Naar type adres</h4>
              <div class="tabel-wrap">
                <table class="tabel">
                  <thead>
                    <tr><th>Type</th><th class="num">Personen</th></tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>Zelfstandig wonend</td>
                      <td class="num">{{ getal(eigen.adresbewoning.zelfstandig) }}</td>
                    </tr>
                    <tr>
                      <td>Overig</td>
                      <td class="num">{{ getal(eigen.adresbewoning.overig) }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <p class="voet">
                "Overig" is geen synoniem voor gemeentelijke opvang: het bevat elk adres dat niet
                zelfstandig bewoond is, en ook wie inwoont bij andere Oekraïners.
              </p>
            </div>
          </div>

          <Terugval v-else soort="ontbreekt" badge="Te kleine aantallen">
            Er staan {{ getal(eigen.totaal) }} mensen ingeschreven. Onder {{ klein }} personen toont
            deze pagina geen uitsplitsing naar leeftijd of woonsituatie: bij zulke aantallen wordt
            dat een beschrijving van een enkel huishouden. Het CBS publiceert de cijfers zelf wel.
          </Terugval>

          <Cijferuitleg v-if="velden.totaal" map="opvang" :duiding="velden.totaal.duiding"
                        kop="Wat telt dit cijfer precies?" />
          <Cijferuitleg v-if="uitsplitsen && velden.adresbewoning" map="opvang"
                        :duiding="velden.adresbewoning.duiding"
                        kop="Hoe is het type adres bepaald?" />
        </div>

        <div v-if="vergelijking.length > 1" class="card blok">
          <div class="blok-kop"><h3>De regio, per duizend inwoners</h3></div>
          <p class="inleiding">
            Absolute aantallen zeggen weinig naast elkaar: de grootste gemeente telt al snel tien keer zoveel inwoners als de kleinste. Per
            duizend inwoners is de vergelijking eerlijk.
          </p>
          <div class="tabel-wrap">
            <table class="tabel">
              <thead>
                <tr>
                  <th>Gemeente</th>
                  <th class="num">Ingeschreven</th>
                  <th class="num">Per 1.000</th>
                  <th class="num">Zelfstandig</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="g in vergelijking" :key="g.slug" :class="{ eigen: g.eigen }">
                  <td>{{ g.naam }}</td>
                  <td class="num">{{ getal(g.totaal) }}</td>
                  <td class="num">{{ eenDecimaal(g.per_1000) }}</td>
                  <td class="num">
                    {{ g.zelfstandig === null ? '—' : `${Math.round(g.zelfstandig)}%` }}
                  </td>
                </tr>
              </tbody>
              <tfoot v-if="nederland">
                <tr>
                  <th>Nederland</th>
                  <th class="num">{{ getal(nederland.totaal) }}</th>
                  <th class="num">{{ eenDecimaal(nederland.per_1000) }}</th>
                  <th class="num">
                    {{ Math.round((nederland.adresbewoning.zelfstandig / nederland.totaal) * 100) }}%
                  </th>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>
      </template>

      <Terugval v-else-if="peiling" soort="ontbreekt" badge="Buiten de dataset">
        {{ gemeente.huidige?.naam }} staat niet in de opgehaalde CBS-tabellenset. 
      </Terugval>

      <div v-if="data.landelijk.length > 1" class="card blok">
        <div class="blok-kop">
          <h3>Landelijk: inschrijvingen en opvangbedden</h3>
          <span v-if="punt" class="badge badge-blue">stand {{ datumNL(punt.datum) }}</span>
        </div>
        <p class="inleiding">
          Deze reeks gaat over <strong>heel Nederland</strong>. Er bestaat geen openbare beddenreeks
          per gemeente of per veiligheidsregio, dus deze lijnen staan nooit naast een gemeentelijk
          cijfer alsof het één maat is.
        </p>
        <div class="grafiek">
          <canvas ref="canvas" />
        </div>
        <div v-if="punt" class="kpis">
          <div class="kpi">
            <span class="kpi-label">Ingeschreven bij gemeenten</span>
            <span class="kpi-waarde">{{ getal(punt.ingeschreven) }}</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Bedden in gebruik</span>
            <span class="kpi-waarde">{{ getal(punt.bedden_in_gebruik) }}</span>
            <span class="kpi-noot">
              van {{ getal(punt.bedden_beschikbaar) }} beschikbaar
            </span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Niet in de opvang</span>
            <span class="kpi-waarde">
              {{ getal(punt.ingeschreven - punt.bedden_in_gebruik) }}
            </span>
            <span class="kpi-noot">
              het verschil tussen de twee tellingen; grotendeels mensen die zelfstandig of bij
              particulieren wonen
            </span>
          </div>
        </div>
        <Cijferuitleg v-if="velden.bedden_in_gebruik" map="opvang"
                      :duiding="velden.bedden_in_gebruik.duiding"
                      kop="Wat is een bed in gebruik?" />
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>

        <Toelichting kop="Inschrijving is geen opvangbezetting">
          <p>
            Het CBS telt wie zich als ingezetene bij een gemeente heeft ingeschreven. Daarin staat
            iemand die een eigen woning huurt naast iemand die in een gemeentelijke opvanglocatie
            zit. Het type adres benadert dat verschil — zelfstandig, inwonend of overig — maar het
            is een benadering en geen registratie van opvangplekken.
          </p>
          <p>
            De beddencijfers hierboven gaan wél over opvang, maar bestaan alleen landelijk. Het
            verschil tussen die twee landelijke getallen aftrekken geeft ruwweg het aantal mensen
            dat buiten de opvang woont; dat is de enige plek waar dit dashboard die twee tellingen
            naast elkaar zet, en dan alleen op hetzelfde schaalniveau.
          </p>
        </Toelichting>

        <Toelichting kop="Waarom er geen cijfer per opvanglocatie staat">
          <p>
            Dat bestaat niet als openbare data, en dit dashboard zou het niet tonen als het bestond.
            Een bezettingscijfer naast een locatienaam maakt van een bestuurlijk overzicht iets
            anders, en bij de aantallen waar het in een gemeente als deze om gaat, is de stap naar
            herleidbare personen klein.
          </p>
          <p>
            Om diezelfde reden verdwijnt de uitsplitsing naar leeftijd en woonsituatie onder
            {{ klein }} ingeschrevenen, en ook daarboven als er anders een groep van minder dan vijf
            mensen in beeld komt. Het totaal blijft staan; dat is een gemeentekenmerk.
          </p>
        </Toelichting>

        <Toelichting kop="Wat betekent 'voorheen leeg adres'?">
          <p>
            Het CBS heeft van elk adres gekeken of het op 1 januari 2022 bewoond was. Woont iemand
            nu op een adres dat toen leegstond, dan is er woonruimte bijgekomen; woont iemand op een
            adres dat toen al bewoond was, dan gaat het meestal om inwoning bij de bewoners.
          </p>
          <p>
            Dat tweede betekent niet dat er iemand is verdrongen. Het is vooral een aanwijzing hoe
            de opvang lokaal is georganiseerd: in leegstaande panden, of bij mensen thuis.
          </p>
        </Toelichting>

        <Toelichting kop="Deze cijfers horen niet bij de andere twee pagina's opgeteld">
          <p>
            Een ontheemde uit Oekraïne is geen asielzoeker en geen vergunninghouder. De taakstelling
            huisvesting gaat over mensen met een verblijfsvergunning na een asielprocedure; de
            Spreidingswet over bedden voor mensen die nog in procedure zijn. Ontheemden vallen buiten
            beide.
          </p>
          <p>
            De regelingen verschillen ook: voor ontheemden geldt tot eind 2026 een eigen
            bekostigingsregeling. Wat daarna verandert, staat op de pagina over de regelingen.
          </p>
        </Toelichting>
      </div>

      <p class="bron">
        {{ data.metadata.bron }}
        <template v-if="peiling">
          ·
          <a v-if="peiling.publicatie.url" :href="peiling.publicatie.url" target="_blank"
             rel="noopener">{{ peiling.publicatie.titel }}</a>
          <template v-else>{{ peiling.publicatie.titel }}</template>
        </template>
        · bijgewerkt {{ datumNL(data.metadata.gegenereerd_op) }}
      </p>
    </template>

    <p v-else-if="!ontbreekt && !fout" class="leeg">Laden…</p>
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 10px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin-bottom: 14px; max-width: var(--maat); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin: 14px 0 20px; }
.kpi { display: flex; flex-direction: column; gap: 2px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 600; font-variant-numeric: tabular-nums; }
.kpi-noot { font-size: var(--letter-klein); color: var(--text-muted); }
/* Twee tabellen naast elkaar en niet onder elkaar: onder elkaar leest de
   tweede als een vervolg op de eerste, terwijl het twee uitsplitsingen van
   hetzelfde totaal zijn. */
.naast-elkaar { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; align-items: start; margin-bottom: 8px; }
@media (max-width: 900px) { .naast-elkaar { grid-template-columns: 1fr; } }
.naast-elkaar h4 { font-size: var(--letter-klein); font-weight: 600; margin-bottom: 6px; }
.grafiek { height: 260px; margin-bottom: 16px; }
.tabel tr.eigen td { font-weight: 600; }
.tabel tfoot th { font-size: var(--letter-gewoon); font-weight: 500; padding: 6px 8px; border-top: 1px solid var(--border); text-align: left; }
.tabel tfoot th.num { text-align: right; font-variant-numeric: tabular-nums; }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; max-width: var(--maat); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
