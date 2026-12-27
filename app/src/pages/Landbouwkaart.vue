<script setup lang="ts">
// Gebiedskaart: welke grond er in de gemeente ligt, waar de agrarische erven
// liggen volgens het omgevingsplan, hoeveel bedrijven er per buurt zijn, welke
// UPLG-opgaven (natuur, water, stikstof) waar liggen — en welke doelen op
// welk soort grond en in welk UPLG-gebied gelden.
//
// Route en id heten nog 'landbouwkaart': bladwijzers van vóór de natuurlagen
// blijven zo werken.
//
// DE GRENS DIE DEZE PAGINA BEWAAKT
//   Op de kaart staan drie lagen die elk op zichzelf openbaar zijn: percelen
//   met hun gewas (BRP, zonder gebruiker), de planologische kaart (bestemming
//   en bouwvlak) en een aantal bedrijven per buurt (CBS, op vijftallen). Wat
//   er NIET staat, is een koppeling tussen die lagen tot "dit bedrijf, met
//   deze grond, moet dit doel halen". Een doel wordt getoond bij een SOORT
//   grond, nooit bij een bedrijf of bouwvlak. Dat is geen technisch
//   onvermogen maar een keuze: een openbare site is geen
//   handhavingsinstrument, en een boer die zijn eigen erf met een
//   reductieopgave op een gemeentelijke kaart ziet staan, ziet een besluit
//   dat niemand heeft genomen.
//
// DE STATUS STAAT BIJ ELK DOEL
//   Bijna alles wat het rijk over normen per bedrijf, grondgebondenheid en
//   zones zegt, is op dit moment voornemen. Op een kaart naast een concreet
//   perceel leest een voornemen al snel als "geldt hier". Vandaar dat de
//   status in het paneel vóór de tekst staat en niet erachter.
import { laadProvincieBestand, laadProvincieProfiel, type ProvincieProfiel } from '@/lib/provincie';
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData } from '@/lib/findata';
import { bronnenVoorProvincie,
  laadStikstof, OntbrekendeData,
  type PercelenData, type DoelenData, type Doel, type BeleidItem, type Bron, type Bronnen, type UplgData,
} from '@/lib/stikstof';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';
import GebiedKaart from '@/components/GebiedKaart.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const heeftSectie = ref(false);
// De pagina met de beleidstijdlijn (/uplg) staat alleen open met de
// capability 'uplg' (lib/paginas.ts). Een beleidsbestand in het
// provincieprofiel alleen is geen reden om ernaar te verwijzen: Zuid-Holland
// heeft er een, maar Kaag en Braassem heeft (nog) geen pagina om het te tonen.
const heeftBeleidspagina = ref(false);
const ontbreekt = ref(false);
const fout = ref('');
const samenvatting = ref<PercelenData | null>(null);
const doelen = ref<DoelenData | null>(null);
const bronnen = ref<Bron[]>([]);
const uplg = ref<UplgData | null>(null);

// Het provinciale spoor heet naar het programma van de eigen provincie (prog, verderop).
const spoorLabel = (s: BeleidItem['spoor']) => ({ rijk: 'Rijk', provincie: prog.value, europa: 'Europa', rechter: 'Rechter' })[s];
const STATUS_LABEL: Record<BeleidItem['status'], string> = {
  vastgesteld: 'Vastgesteld', voorgenomen: 'Voorgenomen',
  in_onderhandeling: 'In onderhandeling', vervallen: 'Vervallen',
};
const STATUS_KLASSE: Record<BeleidItem['status'], string> = {
  vastgesteld: 'badge-green', voorgenomen: 'badge-orange',
  in_onderhandeling: 'badge-rood', vervallen: 'badge-grijs',
};
const NIVEAU_LABEL: Record<Doel['niveau'], string> = {
  sector: 'voor de hele sector', bedrijf: 'per bedrijf', gebied: 'per gebied',
};
const GRONDKOLOMMEN = ['Grasland', 'Bouwland', 'Natuurterrein'];

const getal = (v: number, cijfers = 0) =>
  v.toLocaleString('nl-NL', { minimumFractionDigits: cijfers, maximumFractionDigits: cijfers });
const bronVan = (sleutel: string) => bronnen.value.find((b) => b.sleutel === sleutel) ?? null;
const typen = (d: Doel) => d.bedrijven.map((t) => doelen.value?.bedrijfstypen[t] ?? t).join(', ');
const uplgLabel = (s: string) => uplg.value?.lagen.find((l) => l.laag === s)?.label ?? s;
/** Doelen die het bedrijf raken en niet de grond. */
const bedrijfsdoelen = computed(() => (doelen.value?.doelen ?? []).filter((d) => !d.grond.length));

// Het programma van de eigen provincie (lib/provincie.ts): 'UPLG' of 'ZH-PLG'.
const profiel = ref<ProvincieProfiel | null>(null);
const prog = computed(() => profiel.value?.programma.afk ?? 'het provinciale programma');
async function laad() {
  ontbreekt.value = false; fout.value = '';
  const naam = gemeente.huidige?.naam;
  if (!naam) return;
  try {
    profiel.value = await laadProvincieProfiel(naam);
    const m = await laadFinData(gemeente.actief).then((d) => d.manifest).catch(() => null);
    heeftSectie.value = !!m?.capabilities.includes('landelijk_gebied');
    heeftBeleidspagina.value = !!m?.capabilities.includes('uplg');
    if (!heeftSectie.value) return;
    samenvatting.value = await laadStikstof<PercelenData>(`percelen/${gemeente.actief}.json`);
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
    return;
  }
  const [d, b, u] = await Promise.all([
    // De doelen per soort grond zijn provinciaal (de Utrechtse 42 kg-norm);
    // zonder bestand voor deze provincie geen doelen.
    laadProvincieBestand(naam, 'doelen', (f) => laadStikstof<DoelenData>(f)),
    laadStikstof<Bronnen>('bronnen.json').catch(() => null),
    laadStikstof<UplgData>(`uplg/${gemeente.actief}.json`).catch(() => null),
  ]);
  doelen.value = d; bronnen.value = b?.bronnen ?? []; uplg.value = u;
}
watch(() => gemeente.huidige?.naam, laad, { immediate: true });
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Gebiedskaart — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      Landbouwgrond per perceel, de natuur-, water- en stikstofopgaven uit het {{ prog }}, en wat er per plek geldt
    </p>

    <PaginaUitleg>
      Op deze kaart staat welke grond er in de gemeente ligt, <strong>perceel voor perceel</strong>,
      met het gewas dat er volgens de <Begrip sleutel="brp">Basisregistratie Percelen</Begrip> op
      groeide. Daaroverheen liggen de kaarten van het <Begrip :sleutel="profiel?.programma.begrip ?? 'uplg'">{{ prog }}</Begrip>: het
      Natuurnetwerk, de groene contour, beekdalen, verdrogingsgevoelige natuur en de stikstofzones.
      Je kunt ook de planologische kaart aanzetten, met de agrarische
      <Begrip sleutel="bouwvlak">bouwvlakken</Begrip>, en het aantal landbouwbedrijven per buurt.
      Klik op een perceel om te zien in welke gebieden van het {{ prog }} het ligt en welke doelen daar gelden — met
      hun status. Een doel geldt nooit voor één bedrijf op deze kaart: rijksdoelen gelden voor de
      sector of per bedrijf, het {{ prog }} werkt per gebied. Waar opgaven samenkomen, staat op
      <RouterLink to="/kansgebieden">Kansrijke gebieden</RouterLink>.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <Terugval v-else-if="!heeftSectie" soort="ontbreekt">
      Landelijk gebied staat voor {{ gemeente.huidige?.naam ?? 'deze gemeente' }} nog niet aan: de gegevens voor deze gemeente
      zijn er nog niet.
    </Terugval>

    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      De percelen van {{ gemeente.huidige?.naam }} zijn nog niet opgehaald.
    </Terugval>

    <template v-else-if="samenvatting">
      <div class="kpis">
        <div class="card kpi">
          <div class="kpi-label">Landbouwgrond in de BRP</div>
          <div class="kpi-waarde">{{ getal(samenvatting.totaal_ha) }} ha</div>
          <div class="kpi-sub">{{ getal(samenvatting.percelen) }} percelen · peiljaar {{ samenvatting.metadata.peiljaar_brp }}</div>
        </div>
        <div v-for="c in samenvatting.categorieen.slice(0, 2)" :key="c.categorie" class="card kpi">
          <div class="kpi-label">{{ c.categorie }}</div>
          <div class="kpi-waarde">{{ getal(c.aandeel * 100, 0) }}%</div>
          <div class="kpi-sub">{{ getal(c.ha) }} ha</div>
        </div>
      </div>

      <div class="card blok">
        <GebiedKaart :standaard="['percelen', 'natura', 'uplg_nnn', 'uplg_groene_contour', 'uplg_waterberging']"
                     :volgorde="['landbouw', 'uplg', 'natuur']" />
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Doelen per soort grond <span class="eenheid">{{ prog }}, rijk en Europa</span></h3></div>
        <p class="inleiding">
          Welk doel raakt welke grond, en waar. Een vinkje betekent dat het doel over die soort grond
          gáát, niet dat elk perceel van die soort eraan moet voldoen. Een doel met een plek in de
          kolom <em>Waar</em> geldt alleen binnen die kaart van het {{ prog }}. Lees de status mee: alleen wat
          <strong>vastgesteld</strong> is, kun je in een raadsvoorstel als gegeven gebruiken.
        </p>
        <div v-if="doelen" class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col">Doel</th>
                <th scope="col">Status</th>
                <th v-for="g in GRONDKOLOMMEN" :key="g" scope="col" class="midden">{{ g }}</th>
                <th scope="col">Waar</th>
                <th scope="col">Voor wie</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="d in doelen.doelen.filter((x) => x.grond.length)" :key="d.id">
                <td>
                  <span class="spoor">{{ spoorLabel(d.spoor) }}</span>
                  {{ d.wat }}
                  <span v-if="d.waarde" class="doel-waarde">{{ d.waarde }}</span>
                  <span v-if="d.uitleg" class="uitleg-regel">{{ d.uitleg }}</span>
                </td>
                <td><span class="badge" :class="STATUS_KLASSE[d.status]">{{ STATUS_LABEL[d.status] }}</span></td>
                <td v-for="g in GRONDKOLOMMEN" :key="g" class="midden">
                  <span v-if="d.grond.includes(g)" aria-label="ja">●</span>
                  <span v-else class="nee" aria-label="nee">–</span>
                </td>
                <td class="uitleg-cel">{{ d.kaartlaag ? `alleen in ${uplgLabel(d.kaartlaag).toLowerCase()}` : 'overal' }}</td>
                <td class="uitleg-cel">{{ NIVEAU_LABEL[d.niveau] }}<br>{{ typen(d) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <Terugval v-else soort="ontbreekt">
          <code>data/stikstof/doelen.json</code> ontbreekt; zonder dat bestand staan er geen doelen bij de kaart.
        </Terugval>

        <template v-if="bedrijfsdoelen.length">
          <h4 class="subkop">Doelen voor het bedrijf, niet voor de grond</h4>
          <ul class="bedrijfsdoelen">
            <li v-for="d in bedrijfsdoelen" :key="d.id">
              <span class="badge" :class="STATUS_KLASSE[d.status]">{{ STATUS_LABEL[d.status] }}</span>
              <strong>{{ d.wat }}</strong>
              <span v-if="d.waarde" class="doel-waarde">{{ d.waarde }}</span>
              — {{ typen(d) }}. <span class="uitleg-regel-inline">{{ d.uitleg }}</span>
            </li>
          </ul>
        </template>

        <p v-if="doelen" class="bron blok-bron">
          {{ doelen.metadata.bron }} · bijgewerkt
          {{ new Date(doelen.metadata.gegenereerd_op).toLocaleDateString('nl-NL') }} ·
          {{ doelen.metadata.let_op }}
          <template v-if="bronVan('rijk_stikstofplannen')">
            · <a :href="bronVan('rijk_stikstofplannen')!.url" target="_blank" rel="noopener">rijksplannen</a>
          </template>
          <template v-if="profiel?.bestanden.beleid && heeftBeleidspagina">· de tijdlijn met data staat op <RouterLink to="/uplg">{{ prog }} &amp; beleid</RouterLink></template>
        </p>
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat er groeit <span class="eenheid">gewassen naar oppervlakte</span></h3></div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr><th scope="col">Gewas</th><th scope="col">Soort grond</th>
                <th scope="col" class="num">Percelen</th><th scope="col" class="num">Hectare</th></tr>
            </thead>
            <tbody>
              <tr v-for="g in samenvatting.gewassen.slice(0, 12)" :key="g.gewas">
                <td>{{ g.gewas }}</td>
                <td>{{ g.categorie }}</td>
                <td class="num">{{ getal(g.percelen) }}</td>
                <td class="num">{{ getal(g.ha, 1) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat deze kaart wel en niet zegt</h3></div>
        <Toelichting kop="Waarom staat er niet bij welk bedrijf welke grond heeft?">
          <p>
            Omdat de open BRP dat niet bevat, en dit dashboard het ook niet zou tonen als het kon. Een
            eenmanszaak of maatschap is in de zin van de AVG een persoon; grond, erf en een
            reductieopgave aan elkaar koppelen maakt van drie openbare kaarten één dossier over iemand.
            Dat gesprek hoort in het gebiedsproces, met de provincie als regievoerder — niet op een
            openbare site.
          </p>
          <p>
            Daarom staan de drie lagen naast elkaar en niet in elkaar: een perceel is een stuk grond
            met een teelt, een bouwvlak is wat het omgevingsplan op een erf toestaat, en het
            bedrijvenaantal is een CBS-telling per buurt.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom telt dit niet op tot de cultuurgrond op Landbouw & bedrijven?">
          <p>
            Twee tellingen met een andere eenheid. Het CBS telt de grond <strong>per bedrijf</strong>,
            bij de gemeente waar het bedrijf gevestigd is — ook als het perceel over de grens ligt.
            Deze kaart telt <strong>per perceel</strong>, bij de gemeente waar het perceel ligt. Beide
            kloppen; vergelijk ze niet met elkaar.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom staan de zones rond Natura 2000 er niet op?">
          <p>
            Omdat ze nog niet bestaan. Het kabinet wil extra regels in zones rond kwetsbare natuur en
            water, maar hoe breed die worden en waar ze liggen, is nog niet bekendgemaakt. Een zelf
            getekende ring van een paar honderd meter zou er precies uitzien als beleid. Op de kaart
            staat daarom alleen de Natura 2000-grens zelf.
          </p>
        </Toelichting>
        <Toelichting kop="Wat betekent een bouwvlak op de kaart?">
          <p>
            Een <Begrip sleutel="bouwvlak">bouwvlak</Begrip> laat zien waar het omgevingsplan bouwen
            toestaat, niet wat er staat of wie er boert. Een bedrijf kan gestopt zijn terwijl het
            bouwvlak blijft. De laag komt rechtstreeks van PDOK en is bij gemeenten die al met een
            nieuw omgevingsplan werken mogelijk niet volledig.
          </p>
        </Toelichting>
      </div>

      <p class="bron">
        {{ samenvatting.metadata.bron }} · bijgewerkt
        {{ new Date(samenvatting.metadata.gegenereerd_op).toLocaleDateString('nl-NL') }} ·
        {{ samenvatting.metadata.toelichting }}
      </p>
    </template>

    <p v-else-if="heeftSectie" class="leeg">Laden…</p>
    <!-- De bronnen van deze pagina met link, altijd zichtbaar: wie de pagina
         doorstuurt of print, ziet zonder klikken waar de cijfers vandaan komen. -->
    <BronVermelding :sleutels="bronnenVoorProvincie(['brp_gewaspercelen', 'cbs_kwb', 'ruimtelijke_plannen', 'uplg_kaarten', 'natuurbeheerplan'],
      { uplg: uplg?.metadata.bron_sleutel, natuur: uplg?.metadata.bron_sleutel === 'zhplg_kaarten' ? 'natuurbeheerplan_zh' : null })" />
  </div>
</template>

<style scoped>
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 18px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; font-variant-numeric: tabular-nums; }
.kpi-sub { font-size: var(--letter-klein); color: var(--text-muted); }
.blok { margin-bottom: 20px; }
.blok-kop { margin-bottom: 8px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin-bottom: 12px; max-width: var(--maat); text-align: left; hyphens: manual; }
.lagen { display: flex; flex-wrap: wrap; gap: 6px 18px; border: 0; padding: 0; margin: 0 0 10px; font-size: var(--letter-gewoon); }
.lagen-kop { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); margin-bottom: 6px; }
.lagen label { display: inline-flex; gap: 6px; align-items: center; cursor: pointer; }
.hint { font-size: var(--letter-klein); color: var(--text-muted); margin-bottom: 8px; }
.kaart-en-paneel { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 16px; }
@media (max-width: 900px) { .kaart-en-paneel { grid-template-columns: 1fr; } }
.kaart { height: 520px; border-radius: var(--hoek); border: 1px solid var(--border); }
@media (max-width: 600px) { .kaart { height: 380px; } }
.paneel { font-size: var(--letter-gewoon); }
.paneel-kop { font-size: var(--letter-basis); font-weight: 600; }
.paneel-sub { color: var(--text-muted); margin: 2px 0 10px; }
.paneel-uitleg { color: var(--text-muted); margin: 8px 0; }
.doellijst { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 12px; }
.doellijst li { display: flex; flex-direction: column; gap: 3px; padding-top: 10px; border-top: 1px solid var(--border); }
.badges { display: flex; gap: 6px; flex-wrap: wrap; }
.doel-wat { font-weight: 600; }
.doel-waarde { display: block; font-weight: 600; color: var(--text); font-variant-numeric: tabular-nums; }
.doel-niveau { color: var(--text-muted); font-size: var(--letter-klein); }
.legenda { list-style: none; padding: 0; margin: 8px 0; display: flex; flex-direction: column; gap: 6px; }
.legenda li { display: flex; align-items: center; gap: 8px; }
.vlak { width: 14px; height: 14px; border-radius: 3px; opacity: .75; flex: none; }
.vlakje { display: inline-block; width: 12px; height: 12px; border-radius: 3px; border: 2px solid; flex: none; vertical-align: -2px; }
.paneel-subkop { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); margin: 10px 0 6px; }
.gebiedlijst { list-style: none; padding: 0; margin: 0 0 8px; display: flex; flex-direction: column; gap: 8px; }
.gebiedlijst li { display: flex; gap: 8px; align-items: flex-start; }
.gebied-uitleg { font-size: var(--letter-klein); color: var(--text-muted); }
.noot { font-size: var(--letter-klein); color: var(--text-muted); margin-left: 6px; }
.lijn-buurt { background: color-mix(in srgb, var(--serie-2) 45%, transparent); border: 1px dashed var(--text-muted); }
.lijn-natura { background: transparent; border: 2px dashed var(--serie-6); }
.knop-link { background: none; border: 0; padding: 0; margin-bottom: 6px; font-size: var(--letter-klein); color: var(--text-muted);
  text-decoration: underline; cursor: pointer; }
.ha { margin-left: auto; color: var(--text-muted); font-variant-numeric: tabular-nums; }
.tabel th, .tabel td { text-align: left; padding: 8px 10px;
  border-bottom: 1px solid color-mix(in srgb, var(--border) 50%, transparent); vertical-align: top; }
.tabel .num { text-align: right; font-variant-numeric: tabular-nums; }
.tabel .midden { text-align: center; }
.nee { color: var(--text-muted); }
.spoor { display: block; font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .4px; color: var(--text-muted); }
.uitleg-regel { display: block; font-size: var(--letter-klein); color: var(--text-muted); margin-top: 3px; max-width: 60ch; }
.uitleg-regel-inline { color: var(--text-muted); }
.uitleg-cel { color: var(--text-muted); font-size: var(--letter-klein); }
.subkop { font-size: var(--letter-gewoon); font-weight: 600; margin: 16px 0 6px; }
.bedrijfsdoelen { font-size: var(--letter-gewoon); padding-left: 0; list-style: none; display: flex; flex-direction: column; gap: 8px; max-width: var(--maat); }
.bedrijfsdoelen .doel-waarde { display: inline; margin-left: 4px; }
.badge-rood { background: color-mix(in srgb, var(--red) 18%, transparent); color: var(--red); }
.badge-grijs { background: color-mix(in srgb, var(--border) 60%, transparent); color: var(--text-muted); }
.blok-bron { margin-top: 14px; padding-top: 10px; border-top: 1px solid var(--border); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
