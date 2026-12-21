<script setup lang="ts">
// Statushouders & taakstelling: hoeveel vergunninghouders deze gemeente dit
// halfjaar aan woonruimte moet helpen, hoeveel er tot de peildatum zijn
// gehuisvest, en hoe dat zich verhoudt tot de buurgemeenten en de provincie.
//
// De bron is het maandelijkse Overzicht huisvesting vergunninghouders van
// BZK. Dat is een opgemaakte PDF en geen open data; scripts/
// fetch_opvang_huisvesting.py leest hem en rekent de somrelaties na.
//
// TWEE DINGEN DIE DEZE PAGINA BEWUST NIET DOET.
//
// Ze telt niets bij de opvangplaatsen uit de Spreidingswet of bij de
// Oekraïense ontheemden op. Dat zijn andere mensen onder andere regels; de
// getallen staan op eigen pagina's en de reden staat in de toelichting.
//
// En ze geeft geen tempo-oordeel. Huisvesting komt in sprongen van hele
// huishoudens: of een woning in maart of in juni vrijkomt, is geen
// beleidskeuze. Een pro-rata-norm zou een aanname van dit dashboard zijn en
// geen cijfer uit de bron, en hij zou juist de kleine gemeenten structureel
// rood zetten. Zie huisvestingsOordeel() in lib/opvang.ts.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import {

  laadHuisvesting, laadOpvangBeleid, laatstePeiling, huisvestingsOordeel, realisatiePct,
  cumulatief, provincieRegel, gemeentenInProvincie, OntbrekendeData,
  type HuisvestingData, type HuisvestingRij, type BeleidData, type BeleidItem,
} from '@/lib/opvang';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import Tijdlijn from '@/components/Tijdlijn.vue';
import Begrip from '@/components/Begrip.vue';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();

const gemeente = useGemeente();
const data = ref<HuisvestingData | null>(null);
const beleid = ref<BeleidData | null>(null);
const ontbreekt = ref(false);
const fout = ref('');

const peiling = computed(() => laatstePeiling(data.value?.peilingen));
const rij = computed<HuisvestingRij | null>(() => peiling.value?.gemeenten[gemeente.actief] ?? null);
const inDataset = computed(() => !!rij.value);
const prov = computed(() => provincieRegel(data.value, peiling.value, rij.value));
const oordeel = computed(() => (rij.value ? huisvestingsOordeel(rij.value) : null));
const velden = computed(() => data.value?.metadata.velden ?? {});

const MAANDEN = ['januari', 'februari', 'maart', 'april', 'mei', 'juni',
  'juli', 'augustus', 'september', 'oktober', 'november', 'december'];
const datumNL = (iso: string) => {
  const [j, m, d] = iso.split('-').map(Number);
  return `${d} ${MAANDEN[m - 1]} ${j}`;
};
const maandKort = (sleutel: string) => {
  const [, m] = sleutel.split('-').map(Number);
  return MAANDEN[m - 1].slice(0, 3);
};
const getal = (v: number) => v.toLocaleString('nl-NL');
/** Een saldo leest alleen goed met zijn teken erbij. */
const metTeken = (v: number) => `${v > 0 ? '+' : ''}${getal(v)}`;

/** De landelijke taakstelling van het halfjaar waar deze peiling over gaat. */
const landelijk = computed(() =>
  data.value?.landelijk.find((t) => t.periode === peiling.value?.periode.label) ?? null);

/** De gemeenten waarmee vergeleken wordt: de eigen regio's uit het
 *  gemeenteregister, en anders alle gemeenten van het dashboard die in deze
 *  peiling staan. Een gemeente zonder regio (Bunnik, De Bilt, Woerden) zou
 *  anders een tabel met alleen zichzelf krijgen. */
const vergelijking = computed(() => {
  const p = peiling.value;
  if (!p) return [];
  const eigen = gemeente.huidige;
  const regios = new Set(eigen?.regios ?? []);
  const kandidaten = gemeente.lijst.filter((g) => {
    if (g.slug === gemeente.actief) return true;
    if (!p.gemeenten[g.slug]) return false;
    if (!regios.size) return true;
    return (g.regios ?? []).some((r: string) => regios.has(r));
  });
  return kandidaten
    .filter((g) => p.gemeenten[g.slug])
    .map((g) => {
      const r = p.gemeenten[g.slug];
      return {
        slug: g.slug,
        naam: r.naam ?? g.naam,
        eigen: g.slug === gemeente.actief,
        incl: r.taakstelling_incl,
        gerealiseerd: r.realisatie_tot_peildatum,
        saldo: r.saldo,
        pct: realisatiePct(r),
        kleur: huisvestingsOordeel(r).kleur,
      };
    })
    .sort((a, b) => a.saldo - b.saldo);
});

// ── Grafiek: realisatie per maand, met de opgave als streep ───────────────
const canvas = ref<HTMLCanvasElement>();
const kleur = (naam: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(naam).trim();

function tekenGrafiek() {
  wis();
  const r = rij.value;
  if (!canvas.value || !r) return;
  const reeks = cumulatief(r);
  maak(canvas.value, {
    data: {
      labels: reeks.map((x) => maandKort(x.maand)),
      datasets: [
        {
          type: 'bar' as const,
          label: 'Gehuisvest in de maand',
          data: reeks.map((x) => x.aantal),
          backgroundColor: kleur('--serie-1'),
          order: 2,
        },
        {
          type: 'line' as const,
          label: 'Gehuisvest tot dan toe',
          data: reeks.map((x) => x.tot),
          borderColor: kleur('--serie-3'),
          backgroundColor: kleur('--serie-3'),
          tension: 0.2,
          order: 1,
        },
        // De opgave als vlakke lijn: zo is in één oogopslag te zien waar de
        // cumulatieve lijn hem kruist, en dat is de vraag die de kaart stelt.
        {
          type: 'line' as const,
          label: 'Opgave dit halfjaar',
          data: reeks.map(() => r.taakstelling_incl),
          borderColor: kleur('--text-muted'),
          borderDash: [5, 4],
          pointRadius: 0,
          fill: false,
          order: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
      plugins: {
        tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${getal(Number(c.parsed.y))}` } },
      },
    },
  });
}

/** Het saldo per peiling, zodra er meer dan één peiling is. Met één peiling
 *  zou dit een grafiek met één punt zijn en dat zegt minder dan het cijfer
 *  ernaast. */
const saldoReeks = computed(() => {
  const p = data.value?.peilingen ?? [];
  if (p.length < 2) return [];
  return [...p]
    .sort((a, b) => a.peildatum.localeCompare(b.peildatum))
    .map((x) => ({ peildatum: x.peildatum, saldo: x.gemeenten[gemeente.actief]?.saldo ?? null }))
    .filter((x) => x.saldo !== null);
});

/** Alleen de besluiten over de taakstelling. De opgave uit de Spreidingswet
 *  staat op Asielopvang en de geldregelingen op Opvang: regelingen & geld;
 *  één tijdlijn met alles erin zou de drie sporen door elkaar halen die deze
 *  sectie juist uit elkaar houdt. */
const TAAKSTELLING = /taakstelling/i;
const tijdlijn = computed<BeleidItem[]>(() =>
  (beleid.value?.items ?? []).filter((i) => TAAKSTELLING.test(i.titel)));

async function laad() {
  try {
    data.value = await laadHuisvesting();
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
  // De tijdlijn is een aanvulling: ontbreekt het bestand, dan valt alleen dat
  // blok weg en blijft de rest van de pagina staan.
  beleid.value = await laadOpvangBeleid(gemeente.actief).catch(() => null);
}
laad();
// Wisselt de gemeente zonder herladen, dan hoort de
// tijdlijn opnieuw gefilterd te worden: anders bleef het filter van de vorige
// gemeente staan, en daarmee haar besluiten.
watch(() => gemeente.actief, async (slug) => {
  beleid.value = await laadOpvangBeleid(slug).catch(() => null);
});

watch([rij, canvas], () => tekenGrafiek());
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Statushouders &amp; taakstelling — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      Hoeveel vergunninghouders deze gemeente aan woonruimte moet helpen, en hoe ver dat is
    </p>

    <PaginaUitleg>
      Een <Begrip sleutel="vergunninghouder" map="opvang">vergunninghouder</Begrip> heeft asiel
      aangevraagd en een verblijfsvergunning gekregen. De gemeente zorgt voor woonruimte; het rijk
      maakt per halfjaar een landelijk aantal bekend en verdeelt dat naar inwonertal over gemeenten.
      Dat is de <Begrip sleutel="taakstelling" map="opvang">taakstelling</Begrip>, en die gaat over
      <strong>woningen</strong>. De opgave uit de Spreidingswet gaat over
      <Begrip sleutel="opvangplek" map="opvang">opvangplaatsen</Begrip> voor asielzoekers die nog in
      procedure zijn, en de Oekraïense ontheemden vallen onder een eigen richtlijn. Die drie
      getallen staan op drie pagina's en worden nooit bij elkaar opgeteld: het zijn andere mensen
      onder andere regels.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      De huisvestingscijfers zijn nog niet opgehaald.
    </Terugval>

    <template v-else-if="data && peiling">
      <Terugval v-if="!inDataset" soort="ontbreekt" badge="Buiten de dataset">
        {{ gemeente.huidige?.naam }} staat niet in de opgehaalde peiling. Het overzicht van BZK dekt
        alle Nederlandse gemeenten, maar deze pijplijn leest alleen de provincies van de gemeenten
        van het dashboard ({{ (data.metadata.provincies ?? [data.metadata.provincie]).join(', ') }}).
      </Terugval>

      <template v-else-if="rij && oordeel">
        <div class="card blok">
          <div class="blok-kop">
            <h3>Stand op {{ datumNL(peiling.peildatum) }}</h3>
            <span class="badge badge-blue">halfjaar {{ peiling.periode.label }}</span>
          </div>

          <!-- Het saldo eerst: dat is het antwoord (loopt de gemeente achter of
               voor?); de vier tegels erna laten zien hoe het tot stand komt. -->
          <div class="kpis">
            <div class="kpi kpi-saldo">
              <span class="kpi-label">Saldo</span>
              <span class="kpi-waarde" :class="oordeel.kleur">{{ metTeken(rij.saldo) }}</span>
              <span class="kpi-noot">{{ oordeel.reden }}</span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Taakstelling dit halfjaar</span>
              <span class="kpi-waarde">{{ getal(rij.taakstelling) }}</span>
              <span class="kpi-noot">personen</span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Stand aan het begin</span>
              <span class="kpi-waarde">{{ metTeken(rij.stand_begin) }}</span>
              <span class="kpi-noot">
                {{ rij.stand_begin > 0 ? 'achterstand meegenomen' : rij.stand_begin < 0
                  ? 'voorsprong meegenomen' : 'schone lei' }}
              </span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Opgave inclusief die stand</span>
              <span class="kpi-waarde">{{ getal(rij.taakstelling_incl) }}</span>
              <span class="kpi-noot">personen te huisvesten</span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Gehuisvest tot de peildatum</span>
              <span class="kpi-waarde">{{ getal(rij.realisatie_tot_peildatum) }}</span>
              <span class="kpi-noot">
                in {{ peiling.periode.maanden.length }}
                {{ peiling.periode.maanden.length === 1 ? 'maand' : 'maanden' }}
              </span>
            </div>
          </div>

          <div class="grafiek">
            <canvas ref="canvas" />
          </div>

          <Cijferuitleg v-if="velden.taakstelling_incl" map="opvang"
                        :duiding="velden.taakstelling_incl.duiding"
                        kop="Waar komt de opgave vandaan?" />
          <Cijferuitleg v-if="velden.saldo" map="opvang" :duiding="velden.saldo.duiding"
                        kop="Hoe wordt het saldo gerekend?" />

          <p v-if="rij.correcties" class="voet">
            Het rijk heeft dit halfjaar een correctie van {{ metTeken(rij.correcties) }} op de
            taakstelling doorgevoerd.
          </p>
        </div>

        <div v-if="saldoReeks.length" class="card blok">
          <div class="blok-kop"><h3>Verloop van het saldo</h3></div>
          <div class="tabel-wrap">
            <table class="tabel">
              <thead>
                <tr><th>Peildatum</th><th class="num">Saldo</th></tr>
              </thead>
              <tbody>
                <tr v-for="s in saldoReeks" :key="s.peildatum">
                  <td>{{ datumNL(s.peildatum) }}</td>
                  <td class="num" :class="s.saldo! >= 0 ? 'pos' : 'neg'">{{ metTeken(s.saldo!) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div v-if="tijdlijn.length" class="card blok">
          <div class="blok-kop"><h3>De landelijke taakstelling per halfjaar</h3></div>
          <p class="inleiding">
            Waar de opgave van deze gemeente uit volgt. Het rijk maakt het landelijke aantal per
            halfjaar bekend in de Staatscourant en verdeelt het naar inwonertal.
          </p>
          <Tijdlijn :items="tijdlijn" oudste-eerst />
        </div>

        <div v-if="vergelijking.length > 1" class="card blok">
          <div class="blok-kop"><h3>Hoe staan de buurgemeenten ervoor?</h3></div>
          <p class="inleiding">
            Gesorteerd op saldo, van de grootste achterstand naar de grootste voorsprong. Bewust
            zonder rangnummers: een achterstand hangt aan woningen die vrijkomen en aan de
            koppeling van kandidaten door het COA, niet aan de bereidheid van een gemeente.
          </p>
          <div class="tabel-wrap">
            <table class="tabel">
              <thead>
                <tr>
                  <th>Gemeente</th>
                  <th class="num">Opgave</th>
                  <th class="num">Gehuisvest</th>
                  <th class="num">Saldo</th>
                  <th class="num">Gehaald</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="g in vergelijking" :key="g.slug" :class="{ eigen: g.eigen }">
                  <td>{{ g.naam }}</td>
                  <td class="num">{{ getal(g.incl) }}</td>
                  <td class="num">{{ getal(g.gerealiseerd) }}</td>
                  <td class="num" :class="g.kleur">{{ metTeken(g.saldo) }}</td>
                  <td class="num">{{ g.pct === null ? '—' : `${Math.round(g.pct)}%` }}</td>
                </tr>
              </tbody>
              <tfoot v-if="prov">
                <tr>
                  <th>Provincie {{ prov.naam }}</th>
                  <th class="num">{{ getal(prov.rij.taakstelling_incl) }}</th>
                  <th class="num">{{ getal(prov.rij.realisatie_tot_peildatum) }}</th>
                  <th class="num">{{ metTeken(prov.rij.saldo) }}</th>
                  <th class="num">
                    {{ realisatiePct(prov.rij) === null ? '—'
                      : `${Math.round(realisatiePct(prov.rij)!)}%` }}
                  </th>
                </tr>
              </tfoot>
            </table>
          </div>
          <p v-if="prov" class="voet">
            De provincieregel is de som van álle
            {{ gemeentenInProvincie(peiling, prov.naam) }} gemeenten in
            {{ prov.naam }}, niet van de gemeenten in deze tabel. Daar zijn
            achterstand ({{ getal(prov.rij.achterstand) }}) en voorsprong
            ({{ getal(prov.rij.voorsprong) }}) dus allebei gevuld: het zijn tellingen over
            gemeenten en geen saldo.
          </p>
        </div>

        <div class="card blok">
          <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>

          <Toelichting kop="Hoe komt de gemeente aan dit aantal?">
            <p>
              Het rijk maakt per halfjaar bekend voor hoeveel vergunninghouders landelijk
              woonruimte moet worden gevonden en verdeelt dat naar inwonertal.
              <template v-if="landelijk">
                Voor {{ landelijk.periode }} is dat <strong>{{ getal(landelijk.personen) }}
                personen</strong>, bekendgemaakt in de Staatscourant
                <template v-if="landelijk.bekendgemaakt">
                  op {{ datumNL(landelijk.bekendgemaakt) }}</template>.
              </template>
            </p>
            <p>
              Bij die opgave komt de stand waarmee de gemeente het halfjaar begon. Een achterstand
              schuift mee naar voren, een voorsprong gaat eraf. Daarom staat er hier
              {{ getal(rij.taakstelling_incl) }} en niet {{ getal(rij.taakstelling) }}: de gemeente
              begon met
              {{ rij.stand_begin < 0 ? `een voorsprong van ${getal(-rij.stand_begin)}`
                : rij.stand_begin > 0 ? `een achterstand van ${getal(rij.stand_begin)}`
                : 'een schone lei' }}.
            </p>
            <p v-if="landelijk?.amv_capaciteit_nidos">
              De bekendmaking noemt daarnaast een landelijke capaciteitsbehoefte van Nidos voor
              <Begrip sleutel="amv" map="opvang">alleenstaande minderjarigen</Begrip> van circa
              {{ getal(landelijk.amv_capaciteit_nidos) }} plekken in de kleinschalige opvang. Dat
              staat náást de taakstelling en is er geen deel van.
            </p>
          </Toelichting>

          <Toelichting kop="Waarom een achterstand geen verwijt is">
            <p>
              Een gemeente kan een vergunninghouder pas huisvesten als er twee dingen samenkomen:
              een woning die vrijkomt, en een kandidaat die het COA aan deze gemeente koppelt.
              Beide liggen buiten haar directe invloed. Een achterstand zegt daarom iets over de
              woningmarkt en over de koppeling, en niets over de bereidheid.
            </p>
            <p>
              Om die reden staat er hier geen ranglijst met nummers, en kleurt een achterstand van
              een paar personen oranje en niet rood — in een gemeente met een opgave van acht is
              dat één woning die net niet vrijkwam. Eén huishouden is al vier tot zes personen.
            </p>
          </Toelichting>

          <Toelichting kop="Waarom er geen percentage per maand staat">
            <p>
              De verleiding is om te rekenen: na vier van de zes maanden hoort tweederde
              gerealiseerd te zijn. Dat staat hier bewust niet. Huisvesting komt in sprongen van
              hele huishoudens; een gemeente met een opgave van twaalf personen haalt die met twee
              of drie woningen, en of die in maart of in juni vrijkomen is geen beleidskeuze.
            </p>
            <p>
              Zo'n norm zou een aanname van dit dashboard zijn en geen cijfer uit de bron, en hij
              zou juist de kleine gemeenten structureel rood zetten. De maandkolommen staan er wel,
              in de grafiek hierboven, zodat je het patroon zelf ziet.
            </p>
          </Toelichting>

          <Toelichting kop="Wat zijn correcties?">
            <p>
              Bijstellingen die het rijk op een lopende taakstelling doorvoert, bijvoorbeeld na een
              herberekening of een gemeentelijke herindeling. Ze staan als eigen kolom in de bron en
              zijn hier meegenomen in de opgave inclusief de beginstand.
            </p>
          </Toelichting>
        </div>

        <p class="bron">
          {{ data.metadata.bron }} ·
          <a v-if="peiling.publicatie.url" :href="peiling.publicatie.url" target="_blank"
             rel="noopener">{{ peiling.publicatie.titel }}</a>
          <template v-else>{{ peiling.publicatie.titel }}</template>
          · bijgewerkt {{ datumNL(data.metadata.gegenereerd_op) }}
        </p>
      </template>
    </template>

    <p v-else-if="!ontbreekt && !fout" class="leeg">Laden…</p>
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 10px; margin-bottom: 6px; }
.blok-kop h3 { font-size: 14px; font-weight: 600; }
.inleiding { font-size: 12.5px; color: var(--text-muted); margin-bottom: 14px; max-width: var(--maat); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin: 14px 0 20px; }
.kpi { display: flex; flex-direction: column; gap: 2px; }
.kpi-label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); }
.kpi-waarde { font-size: 22px; font-weight: 600; font-variant-numeric: tabular-nums; }
.kpi-noot { font-size: 11.5px; color: var(--text-muted); }
/* Het saldo mag twee kolommen breed zijn: de reden erbij is een halve zin en
   die hoort niet af te breken op vier woorden. */
.kpi-saldo { grid-column: span 2; }
@media (max-width: 700px) { .kpi-saldo { grid-column: span 1; } }
.kpi-waarde.pos, .num.pos { color: var(--green); }
.kpi-waarde.neg, .num.neg { color: var(--red); }
.kpi-waarde.mid, .num.mid { color: var(--orange); }
.kpi-waarde.grijs, .num.grijs { color: var(--text-muted); }
.grafiek { height: 240px; margin-bottom: 16px; }
.tabel tr.eigen td { font-weight: 600; }
.tabel tfoot th { font-size: 12.5px; font-weight: 500; padding: 6px 8px; border-top: 1px solid var(--border); text-align: left; }
.tabel tfoot th.num { text-align: right; font-variant-numeric: tabular-nums; }
.voet { font-size: 11px; color: var(--text-muted); margin-top: 8px; max-width: var(--maat); }
.leeg { font-size: 12.5px; color: var(--text-muted); }
.bron { font-size: 11px; color: var(--text-muted); }
code { font-size: 11.5px; background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
