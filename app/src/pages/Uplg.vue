<script setup lang="ts">
// {programma} & beleid: de beleidslijn achter het stikstofvraagstuk als
// gedateerde feiten met een status. Het programma is dat van de eigen
// provincie (UPLG in Utrecht, ZH-PLG in Zuid-Holland), uit het provincieprofiel
// (lib/provincie.ts). De pagina-id blijft 'uplg', de tekst niet.
//
// De status is het hele punt van deze pagina. In het debat over stikstof
// wordt aangekondigd beleid routineus als vaststaand behandeld, en andersom.
// Een tijdlijn die dat onderscheid niet maakt, is erger dan geen tijdlijn:
// hij geeft valse zekerheid aan een raadsvoorstel. Vandaar dat status en
// herkomstcontrole hier even prominent staan als de tekst zelf.
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData } from '@/lib/findata';
import { laadProvincieProfiel, type ProvincieProfiel } from '@/lib/provincie';
import { laadStikstof, laadStikstofBeleid, OntbrekendeData, type BeleidData, type BeleidItem, type Bron, type Bronnen } from '@/lib/stikstof';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const data = ref<BeleidData | null>(null);
const bronnen = ref<Bron[]>([]);
const ontbreekt = ref(false);
const fout = ref('');

const SPOOR_LABEL: Record<BeleidItem['spoor'], string> = {
  rijk: 'Rijk', provincie: 'Provincie', europa: 'Europa', rechter: 'Rechter',
};
const STATUS_LABEL: Record<BeleidItem['status'], string> = {
  vastgesteld: 'Vastgesteld',
  voorgenomen: 'Voorgenomen',
  in_onderhandeling: 'In onderhandeling',
  vervallen: 'Vervallen',
};
const STATUS_KLASSE: Record<BeleidItem['status'], string> = {
  vastgesteld: 'badge-green',
  voorgenomen: 'badge-orange',
  in_onderhandeling: 'badge-rood',
  vervallen: 'badge-grijs',
};

const spoorFilter = ref<'alle' | BeleidItem['spoor']>('alle');
// Dicht bij de start: de pagina heeft al een uitleg (PaginaUitleg), en de
// statustellers horen het eerste te zijn wat je ziet.
const uitlegOpen = ref(false);

// Aflopend op datum: wat het meest recent besloten of aangekondigd is, staat
// boven. Toekomstige data (de verankering in november, de KRW-deadline)
// komen daarmee vanzelf bovenaan te staan — dat is ook waar de aandacht
// hoort te liggen.
const items = computed(() => {
  const alles = [...(data.value?.items ?? [])].sort((a, b) => b.datum.localeCompare(a.datum));
  return spoorFilter.value === 'alle' ? alles : alles.filter((i) => i.spoor === spoorFilter.value);
});

const telling = computed(() => {
  const t: Record<string, number> = {};
  for (const i of data.value?.items ?? []) t[i.status] = (t[i.status] ?? 0) + 1;
  return t;
});

// Het antwoord bovenaan: wat vaststaat, wat nog kan
// schuiven, en het eerstvolgende moment op de tijdlijn.
const kernzin = computed(() => {
  const alle = (data.value?.items ?? []).filter((i) => i.status !== 'vervallen');
  if (!alle.length) return '';
  const t = telling.value;
  const n = (k: string) => t[k] ?? 0;
  const delen = [`${n('vastgesteld')} ${n('vastgesteld') === 1 ? 'staat' : 'staan'} vast`];
  if (n('voorgenomen')) delen.push(`${n('voorgenomen')} ${n('voorgenomen') === 1 ? 'is' : 'zijn'} voorgenomen`);
  if (n('in_onderhandeling')) delen.push(`over ${n('in_onderhandeling')} wordt nog onderhandeld`);
  const lijst = delen.length > 1 ? `${delen.slice(0, -1).join(', ')} en ${delen.at(-1)}` : delen[0];
  const komend = alle.filter((i) => toekomst(i.datum)).sort((x, y) => x.datum.localeCompare(y.datum))[0];
  return `Van de ${alle.length} lopende besluiten en afspraken op deze tijdlijn ${lijst}.`
    + (komend ? ` Het eerstvolgende moment: ${komend.titel} (${fmtDatum(komend.datum)}).` : '');
});

const ongecontroleerd = computed(() =>
  (data.value?.items ?? []).filter((i) => i.controle === 'samenvatting').length);

const bronVan = (sleutel: string) => bronnen.value.find((b) => b.sleutel === sleutel) ?? null;

const fmtDatum = (d: string) =>
  new Date(d).toLocaleDateString('nl-NL', { day: 'numeric', month: 'long', year: 'numeric' });
const toekomst = (d: string) => new Date(d) > new Date();

// Een gemeente zonder de capability 'uplg' ziet de tab niet. Wie de pagina
// toch rechtstreeks opent (bladwijzer, zoeken, geschiedenis), of wiens
// provincie (nog) geen beleidsbestand heeft, krijgt een uitleg in plaats van
// het beleid van een andere provincie.
const heeftUplg = ref(true);
const profiel = ref<ProvincieProfiel | null>(null);
const prog = computed(() => profiel.value?.programma.afk ?? 'het provinciale programma');
const bronSleutels = computed(() => [profiel.value?.bronnen.programma, profiel.value?.bronnen.kaarten,
  'kamerbrief_ve', 'rijk_stikstofplannen'].filter((s): s is string => !!s));
async function laad() {
  data.value = null; ontbreekt.value = false; fout.value = '';
  const naam = gemeente.huidige?.naam;
  if (!naam) return;
  const [m, p] = await Promise.all([
    laadFinData(gemeente.actief).then((d) => d.manifest).catch(() => null),
    laadProvincieProfiel(naam),
  ]);
  profiel.value = p;
  heeftUplg.value = !!p?.bestanden.beleid && (!m || m.capabilities.includes('uplg'));
  if (!heeftUplg.value) return;
  try {
    const [b, br] = await Promise.all([
      // Het provinciale deel, met wat de items voor déze gemeente betekenen
      // als zij een eigen deel heeft (data/stikstof/beleid/<slug>.json).
      laadStikstofBeleid(gemeente.actief, p!.bestanden.beleid!),
      laadStikstof<Bronnen>('bronnen.json').catch(() => ({ bronnen: [] } as unknown as Bronnen)),
    ]);
    data.value = b;
    bronnen.value = br.bronnen ?? [];
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
}
// De gevolgen per item horen bij de actieve gemeente; wisselt die zonder
// herladen, dan hoort de tekst mee te wisselen. Op de naam, want die is
// nodig voor de provincie.
watch(() => gemeente.huidige?.naam, laad, { immediate: true });
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">{{ profiel?.programma.afk ?? 'Provinciaal programma' }} &amp; beleid — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      De beleidslijn rond stikstof en het landelijk gebied, met per feit een datum, een bron en een status
    </p>

    <PaginaUitleg v-if="heeftUplg">
      Deze pagina zet de rijkslijn en het <Begrip v-if="profiel?.programma.begrip" :sleutel="profiel.programma.begrip">{{ prog }}</Begrip><template v-else>{{ prog }}</template> naast elkaar als
      <strong>gedateerde feiten</strong>, elk met een status: vastgesteld, voorgenomen of nog in
      onderhandeling. Dat onderscheid is hier belangrijker dan de inhoud zelf — het grootste deel van
      wat er over stikstof wordt gezegd, gaat over plannen die nog niet vaststaan. Wat
      <strong>vastgesteld</strong> is, kun je in een raadsvoorstel als gegeven opnemen. Wat
      <strong>voorgenomen</strong> of <strong>in onderhandeling</strong> is, niet: dat kan nog schuiven,
      en bij het stikstofpakket zijn juist de onderdelen die ruimtelijk het diepst ingrijpen nog open.
      Onder elk item staat wat het voor een gemeente betekent. Let ten slotte op de markering
      <em>samenvatting</em>: dat item is samengesteld uit berichtgeving en nog niet regel voor regel
      tegen de brontekst gelegd.
    </PaginaUitleg>

    <Terugval v-if="!heeftUplg" soort="ontbreekt" badge="Niet voor deze provincie">
      Voor de provincie van {{ gemeente.huidige?.naam }} is de beleidstijdlijn van het programma
      landelijk gebied nog niet uitgewerkt. De kaarten van dat programma staan op de Gebiedskaart.
    </Terugval>
    <Terugval v-else-if="fout" soort="fout">{{ fout }}</Terugval>

    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      Het bestand <code>data/stikstof/{{ profiel?.bestanden.beleid }}</code> ontbreekt. Dat is een handmatig bijgehouden
      bestand; zonder dat bestand is er geen beleidstijdlijn te tonen.
    </Terugval>

    <template v-else-if="data">
      <p v-if="kernzin" class="kernzin">{{ kernzin }}</p>
      <!-- De uitleg in gewone taal staat bovenaan en niet onderaan: wie niet
           weet wat het programma is, heeft niets aan een tijdlijn van besluiten
           erover. Dicht te klappen voor wie het al weet; de keuze wordt
           alleen per bezoek onthouden, er wordt niets opgeslagen. -->
      <section v-if="data.uitleg?.vragen?.length" class="card blok uitleg" aria-labelledby="uitleg-kop">
        <div class="blok-kop uitleg-kop">
          <h3 id="uitleg-kop">{{ data.uitleg.kop }}</h3>
          <button type="button" class="knop-link" :aria-expanded="uitlegOpen" aria-controls="uitleg-vragen"
                  @click="uitlegOpen = !uitlegOpen">{{ uitlegOpen ? 'Inklappen' : 'Uitklappen' }}</button>
        </div>
        <div v-show="uitlegOpen" id="uitleg-vragen">
          <p v-if="data.uitleg.inleiding" class="uitleg-inleiding">{{ data.uitleg.inleiding }}</p>
          <dl class="vragen">
            <div v-for="(v, n) in data.uitleg.vragen" :key="n" class="vraagblok">
              <dt>{{ v.vraag }}</dt>
              <dd>
                {{ v.antwoord }}
                <span v-if="v.bron" class="vraag-bron">
                  Bron: {{ bronVan(v.bron)?.naam ?? v.bron }}<template v-if="bronVan(v.bron)?.url">
                    · <a :href="bronVan(v.bron)!.url" target="_blank" rel="noopener">bekijk</a></template>
                </span>
              </dd>
            </div>
          </dl>
          <p class="uitleg-verder">
            Kernbegrippen: <Begrip sleutel="programma">programma</Begrip>,
            <Begrip sleutel="emissie">emissie</Begrip> en <Begrip sleutel="depositie">depositie</Begrip>,
            <Begrip sleutel="kdw">KDW</Begrip>, <Begrip sleutel="extensivering">extensivering</Begrip>,
            <Begrip sleutel="grondgebondenheid">grondgebondenheid</Begrip>. Wat het per soort grond
            betekent, staat op de <RouterLink to="/landbouwkaart">Landbouwkaart</RouterLink>.
          </p>
        </div>
      </section>


      <div class="kpis">
        <div class="card kpi">
          <div class="kpi-label">Vastgesteld</div>
          <div class="kpi-waarde">{{ telling.vastgesteld ?? 0 }}</div>
          <div class="kpi-sub">staat vast en werkt door</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Voorgenomen</div>
          <div class="kpi-waarde">{{ telling.voorgenomen ?? 0 }}</div>
          <div class="kpi-sub">aangekondigd, nog niet verankerd</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">In onderhandeling</div>
          <div class="kpi-waarde">{{ telling.in_onderhandeling ?? 0 }}</div>
          <div class="kpi-sub">kan nog alle kanten op</div>
        </div>
      </div>

      <div v-if="ongecontroleerd" class="card waarschuwing" role="note">
        <span class="badge badge-orange">Nog niet tegen de brontekst gelegd</span>
        <p>
          {{ ongecontroleerd }} van de {{ data.items.length }} items zijn samengesteld uit
          berichtgeving en officiële samenvattingen, niet uit de originele stukken. Leg ze naast het
          bronstuk voordat je ze in een advies of raadsvoorstel gebruikt — de link staat bij elk item.
        </p>
      </div>

      <div class="balk">
        <label class="filterlabel" for="spoor">Spoor</label>
        <select id="spoor" v-model="spoorFilter" class="keuze">
          <option value="alle">Alle sporen</option>
          <option v-for="(label, s) in SPOOR_LABEL" :key="s" :value="s">{{ label }}</option>
        </select>
        <span class="tel">{{ items.length }} van {{ data.items.length }}</span>
      </div>

      <ol class="tijdlijn">
        <li v-for="i in items" :key="i.id" class="card item" :class="{ komend: toekomst(i.datum) }">
          <div class="item-kop">
            <time :datetime="i.datum" class="datum">
              {{ fmtDatum(i.datum) }}
              <span v-if="toekomst(i.datum)" class="komt">komt nog</span>
            </time>
            <div class="badges">
              <span class="badge badge-blue">{{ SPOOR_LABEL[i.spoor] }}</span>
              <span class="badge" :class="STATUS_KLASSE[i.status]">{{ STATUS_LABEL[i.status] }}</span>
              <span v-if="i.controle === 'samenvatting'" class="badge badge-grijs"
                    title="Samengesteld uit berichtgeving, nog niet tegen de brontekst gelegd">samenvatting</span>
            </div>
          </div>

          <h3 class="item-titel">{{ i.titel }}</h3>
          <p class="samenvatting">{{ i.samenvatting }}</p>

          <div v-if="i.doelen?.length" class="doelen">
            <div v-for="(d, n) in i.doelen" :key="n" class="doel">
              <span class="doel-waarde">{{ d.waarde ?? (d.jaar ? String(d.jaar) : '–') }}</span>
              <span class="doel-tekst">{{ d.omschrijving }}</span>
            </div>
          </div>

          <div v-if="i.gevolg_gemeente" class="gevolg">
            <strong>Voor de gemeente</strong>
            <p>{{ i.gevolg_gemeente }}</p>
          </div>

          <p class="bronregel">
            Bron: {{ bronVan(i.bron)?.naam ?? i.bron }}
            <template v-if="i.url || bronVan(i.bron)?.url">
              · <a :href="i.url || bronVan(i.bron)!.url" target="_blank" rel="noopener">bekijk het stuk</a>
            </template>
          </p>
        </li>
      </ol>

      <div v-if="data.rollen?.length" class="card blok">
        <div class="blok-kop"><h3>Wie gaat waarover <span class="eenheid">rolverdeling in het gebiedsproces</span></h3></div>
        <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr><th scope="col">Partij</th><th scope="col">Rol</th><th scope="col">Wat dat betekent</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in data.rollen" :key="r.partij">
              <td><strong>{{ r.partij }}</strong></td>
              <td>{{ r.rol }}</td>
              <td class="uitleg-cel">{{ r.toelichting }}</td>
            </tr>
          </tbody>
        </table>
        </div>
        <Toelichting kop="Waarom staat de gemeente hier onderaan?">
          <p>
            Voor stikstofdepositie is de <strong>provincie</strong> bevoegd gezag, niet de gemeente.
            De gemeente heeft geen instrument om depositie te vergunnen of te weigeren. Wat de gemeente
            wél doet: het omgevingsplan, de bouw- en milieuvergunningen buiten de natuurvergunning om,
            en het gesprek met inwoners en ondernemers in het buitengebied.
          </p>
          <p>
            Dat verklaart een terugkerend misverstand in raadsdebatten: een motie die het college
            opdraagt "de stikstofruimte te verdelen" vraagt om iets waarvoor de gemeente de bevoegdheid
            niet heeft. De route loopt via de provincie en het gebiedsproces.
          </p>
        </Toelichting>
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Middelen <span class="eenheid">wat er richting het gebied loopt</span></h3></div>
        <p v-if="!data.middelen?.length" class="leeg">
          Nog niet ingevuld. De bedragen staan in de financiële stukken van het {{ prog }} en in de
          rijksregelingen; ze zijn hier bewust leeg gelaten in plaats van geschat — een geschat bedrag
          in een dashboard gaat een eigen leven leiden.
        </p>
        <div v-else class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr><th scope="col">Regeling</th><th scope="col">Ontvanger</th><th scope="col">Periode</th>
              <th scope="col" class="num">Bedrag</th><th scope="col">Status</th></tr>
          </thead>
          <tbody>
            <tr v-for="m in data.middelen" :key="m.regeling">
              <td>{{ m.regeling }}</td>
              <td>{{ m.ontvanger }}</td>
              <td>{{ m.periode ?? '–' }}</td>
              <td class="num">{{ m.bedrag_mln != null ? `€ ${m.bedrag_mln.toLocaleString('nl-NL')} mln` : '–' }}</td>
              <td><span class="badge" :class="STATUS_KLASSE[m.status]">{{ STATUS_LABEL[m.status] }}</span></td>
            </tr>
          </tbody>
        </table>
        </div>
      </div>

      <p class="bron">
        {{ data.metadata.bron }} · bijgewerkt
        {{ new Date(data.metadata.gegenereerd_op).toLocaleDateString('nl-NL') }} ·
        {{ data.metadata.toelichting }}
      </p>
    </template>

    <p v-else class="leeg">Laden…</p>
    <!-- De bronnen van deze pagina met link, altijd zichtbaar: wie de pagina
         doorstuurt of print, ziet zonder klikken waar de cijfers vandaan komen. -->
    <BronVermelding :sleutels="bronSleutels" />
  </div>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.uitleg { margin-bottom: 18px; }
.uitleg-kop { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
.knop-link { background: none; border: 0; padding: 0; font-size: var(--letter-klein); color: var(--text-muted);
  text-decoration: underline; cursor: pointer; }
.uitleg-inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); max-width: var(--maat); margin-bottom: 12px; }
.vragen { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px 22px; margin: 0; }
.vraagblok dt { font-size: var(--letter-gewoon); font-weight: 600; margin-bottom: 4px; }
.vraagblok dd { margin: 0; text-align: left; hyphens: manual; font-size: var(--letter-gewoon); line-height: var(--regel-ruim); color: var(--text-muted); text-wrap: pretty; }
.vraag-bron { display: block; font-size: var(--letter-klein); margin-top: 4px; }
.uitleg-verder { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 14px; max-width: var(--maat); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 18px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; }
.kpi-sub { font-size: var(--letter-klein); color: var(--text-muted); }
.waarschuwing { margin-bottom: 18px; }
.waarschuwing p { font-size: var(--letter-gewoon); color: var(--text-muted); margin-top: 8px; max-width: var(--maat); }
.balk { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 14px; }
.filterlabel { font-size: var(--letter-klein); color: var(--text-muted); }
.keuze { padding: 6px 8px; font-size: var(--letter-klein); color: var(--text); background: var(--surface2);
  border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.tel { font-size: var(--letter-klein); color: var(--text-muted); }
.tijdlijn { list-style: none; display: flex; flex-direction: column; gap: 14px; margin: 0 0 20px; padding: 0; }
.item { border-left: 3px solid var(--border); }
/* Een zwaardere rand, geen schreeuw: --accent is de contrastpool en zou de
   komende mijlpaal feller maken dan de tekst ernaast. */
.item.komend { border-left-color: var(--border-sterk); }
.item-kop { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; align-items: baseline; }
.datum { font-size: var(--letter-klein); color: var(--text-muted); font-variant-numeric: tabular-nums; }
.komt { margin-left: 6px; color: var(--accent-light); font-weight: 600; }
.badges { display: flex; gap: 6px; flex-wrap: wrap; }
.badge-rood { background: color-mix(in srgb, var(--red) 18%, transparent); color: var(--red); }
.badge-grijs { background: color-mix(in srgb, var(--border) 60%, transparent); color: var(--text-muted); }
.item-titel { font-size: var(--letter-basis); font-weight: 600; margin: 8px 0 6px; }
.samenvatting { font-size: var(--letter-gewoon); line-height: var(--regel-ruim); color: var(--text-muted); max-width: var(--maat); text-wrap: pretty; }
.doelen { display: flex; flex-direction: column; gap: 6px; margin: 12px 0; }
.doel { display: flex; gap: 10px; align-items: baseline; font-size: var(--letter-gewoon); }
.doel-waarde { flex: none; min-width: 9ch; font-weight: 700; color: var(--accent-light); font-variant-numeric: tabular-nums; }
.doel-tekst { color: var(--text-muted); }
.gevolg { margin-top: 12px; padding: 10px 12px; border-radius: var(--hoek); background: var(--surface2); }
.gevolg strong { font-size: var(--letter-klein); }
.gevolg p { font-size: var(--letter-gewoon); color: var(--text-muted); margin-top: 4px; max-width: var(--maat); }
.bronregel { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 10px; }
.blok { margin-bottom: 20px; }
.blok-kop { margin-bottom: 12px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.tabel th, .tabel td { text-align: left; padding: 8px 10px;
  border-bottom: 1px solid color-mix(in srgb, var(--border) 50%, transparent); vertical-align: top; }
.uitleg-cel { color: var(--text-muted); max-width: 46ch; }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); max-width: var(--maat); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
