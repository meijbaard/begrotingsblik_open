<script setup lang="ts">
// Natuurdoelen: wat er aan natuur ligt, wat het moet worden, en welke
// opgaven er op het grondgebied van de gemeente liggen — van Europees
// (Natura 2000, Natuurherstelverordening) via provinciaal (NNN,
// Natuurbeheerplan, UPLG) tot op het boerenerf (agrarisch natuurbeheer,
// groenblauwe dooradering).
//
// De ambitiekaart is het doel van de PROVINCIE, geen verplichting voor de
// eigenaar: omvorming is vrijwillig en loopt via subsidie. De pagina zegt dat
// bij de tabel, want "doel" leest in een raadsvoorstel al snel als "moet".
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData } from '@/lib/findata';
import { bronnenVoorProvincie,
  laadStikstof, OntbrekendeData,
  type NatuurData, type DoelenData, type BeleidItem, type UplgData, type Bron, type Bronnen,
} from '@/lib/stikstof';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';
import GebiedKaart from '@/components/GebiedKaart.vue';
import BronVermelding from '@/components/BronVermelding.vue';
import { laadProvincieBestand, laadProvincieProfiel, type ProvincieProfiel } from '@/lib/provincie';

const gemeente = useGemeente();
const heeftSectie = ref(false);
const ontbreekt = ref(false);
const fout = ref('');
const natuur = ref<NatuurData | null>(null);
const doelen = ref<DoelenData | null>(null);
// Het programma van de eigen provincie (UPLG, ZH-PLG) en of er een Utrechtse
// uitwerking bij hoort; zie lib/provincie.ts.
const profiel = ref<ProvincieProfiel | null>(null);
const prog = computed(() => profiel.value?.programma.afk ?? 'het provinciale programma');
const utrechts = computed(() => profiel.value?.provincie === 'Utrecht');
const uplg = ref<UplgData | null>(null);
const bronnen = ref<Bron[]>([]);
const alleTypen = ref(false);

const STATUS_LABEL: Record<BeleidItem['status'], string> = {
  vastgesteld: 'Vastgesteld', voorgenomen: 'Voorgenomen', in_onderhandeling: 'In onderhandeling', vervallen: 'Vervallen',
};
const STATUS_KLASSE: Record<BeleidItem['status'], string> = {
  vastgesteld: 'badge-green', voorgenomen: 'badge-orange', in_onderhandeling: 'badge-rood', vervallen: 'badge-grijs',
};
const getal = (v: number, cijfers = 0) =>
  v.toLocaleString('nl-NL', { minimumFractionDigits: cijfers, maximumFractionDigits: cijfers });
const bronVan = (s?: string) => (s ? bronnen.value.find((b) => b.sleutel === s) ?? null : null);

const omvorming = computed(() => (natuur.value?.beheertypen ?? []).filter((r) => Math.abs(r.verschil_ha) >= 0.5));
const tabelRijen = computed(() => {
  const rijen = natuur.value?.beheertypen ?? [];
  // Standaard alleen wat verandert, de grootste verschuiving eerst: dat is de
  // opgave. De volledige lijst staat achter de knop.
  return alleTypen.value ? rijen
    : [...omvorming.value].sort((a, b) => Math.abs(b.verschil_ha) - Math.abs(a.verschil_ha));
});
const eraf = computed(() => omvorming.value.reduce((s, r) => s + Math.max(0, -r.verschil_ha), 0));
const erbij = computed(() => omvorming.value.reduce((s, r) => s + Math.max(0, r.verschil_ha), 0));
const nnnLandbouw = computed(() => uplg.value?.lagen.find((l) => l.laag === 'nnn')?.ha_landbouw ?? null);
const natuurDoelen = computed(() => (doelen.value?.doelen ?? []).filter((d) => d.thema?.includes('natuur')));
const PRIO_LABEL: Record<string, string> = {
  prioriteit_1: 'Prioriteit 1', prioriteit_2: 'Prioriteit 2', prioriteit_3: 'Prioriteit 3', prioriteit_4: 'Prioriteit 4',
};
// Streefwaarde uit de WUR-quickscan (p. 7): landelijk 10–15% groenblauwe dooradering.
const GBDA_STREEF = '10–15%';

async function laad() {
  ontbreekt.value = false; fout.value = '';
  const naam = gemeente.huidige?.naam;
  if (!naam) return;
  try {
    profiel.value = await laadProvincieProfiel(naam);
    const m = await laadFinData(gemeente.actief).then((d) => d.manifest).catch(() => null);
    heeftSectie.value = !!m?.capabilities.includes('landelijk_gebied');
    if (!heeftSectie.value) return;
    natuur.value = await laadStikstof<NatuurData>(`natuur/${gemeente.actief}.json`);
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
    return;
  }
  const [d, u, b] = await Promise.all([
    // De doelen per soort grond zijn provinciaal; zonder bestand voor deze
    // provincie geen doelen, en niet die van Utrecht.
    laadProvincieBestand(naam, 'doelen', (f) => laadStikstof<DoelenData>(f)),
    laadStikstof<UplgData>(`uplg/${gemeente.actief}.json`).catch(() => null),
    laadStikstof<Bronnen>('bronnen.json').catch(() => null),
  ]);
  doelen.value = d; uplg.value = u; bronnen.value = b?.bronnen ?? [];
}
watch(() => gemeente.huidige?.naam, laad, { immediate: true });
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Natuurdoelen — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Welke natuur er ligt, wat die moet worden, en de natuuropgaven uit het {{ prog }}</p>

    <PaginaUitleg>
      Natuurdoelen komen op drie niveaus. <strong>Europa</strong>: de instandhoudingsdoelen van de
      <Begrip sleutel="natura2000">Natura 2000</Begrip>-gebieden, en vanaf 2027 de Natuurherstelverordening.
      <strong>Provincie</strong>: het Natuurnetwerk (NNN) en het Natuurbeheerplan, met per plek wat de natuur
      nu is (beheertype) en wat die moet worden (ambitie); het <Begrip :sleutel="profiel?.programma.begrip ?? 'uplg'">{{ prog }}</Begrip> voegt
      daar de opgave voor Vogel- en Habitatrichtlijnsoorten aan toe. <strong>Het boerenerf</strong>:
      agrarisch natuurbeheer en groenblauwe dooradering — houtwallen, akkerranden, natuurvriendelijke oevers.
      Belangrijk: de ambitiekaart is het doel van de provincie, geen plicht voor de eigenaar. Omvorming
      gebeurt vrijwillig, met subsidie.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>
    <Terugval v-else-if="!heeftSectie" soort="ontbreekt">
      Landelijk gebied staat voor {{ gemeente.huidige?.naam ?? 'deze gemeente' }} nog niet aan: de gegevens voor deze gemeente
      zijn er nog niet.
    </Terugval>
    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      De natuurdoelen voor {{ gemeente.huidige?.naam }} zijn nog niet opgehaald.
    </Terugval>

    <template v-else-if="natuur">
      <div class="kpis">
        <div class="card kpi">
          <div class="kpi-label">Natuur nu</div>
          <div class="kpi-waarde">{{ getal(natuur.totaal.huidig_ha) }} ha</div>
          <div class="kpi-sub">met een natuur- of landschapsbeheertype</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Ambitie</div>
          <div class="kpi-waarde">{{ getal(natuur.totaal.ambitie_ha) }} ha</div>
          <div class="kpi-sub">waarvan {{ getal(erbij) }} ha nog te ontwikkelen of om te vormen</div>
        </div>
        <!-- De groenblauwe dooradering is een Utrechtse kaart (per ULG-deelgebied);
             Zuid-Holland publiceert hem niet (metadata.niet_in_bron). Dan geen
             kaart met een streepje, maar weg. -->
        <div v-if="natuur.groenblauwe_dooradering.gemeente_pct != null" class="card kpi">
          <div class="kpi-label">Groenblauwe dooradering</div>
          <div class="kpi-waarde">{{ natuur.groenblauwe_dooradering.gemeente_pct != null ? `${getal(natuur.groenblauwe_dooradering.gemeente_pct, 1)}%` : '—' }}</div>
          <div class="kpi-sub">van het landelijk gebied · landelijke streefwaarde {{ GBDA_STREEF }}</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Landbouwgrond in het NNN</div>
          <div class="kpi-waarde">{{ nnnLandbouw != null ? `${getal(nnnLandbouw)} ha` : '—' }}</div>
          <div class="kpi-sub">waar natuurontwikkeling en landbouw elkaar raken</div>
        </div>
      </div>

      <section class="card blok">
        <div class="blok-kop"><h3>Van huidig naar ambitie <span class="eenheid">per beheertype, in hectare</span></h3></div>
        <p class="inleiding">
          De ambitiekaart zegt wat de natuur op een plek moet worden. Waar de ambitie groter is dan wat er
          nu ligt, is er natuur te ontwikkelen of om te vormen; waar ze kleiner is, gaat die grond naar een
          ander type. Het is een doel van de provincie, geen verplichting voor de eigenaar.
        </p>
        <p v-if="omvorming.length" class="kernzin-klein">
          <strong>{{ omvorming.length }} {{ omvorming.length === 1 ? 'beheertype verandert' : 'beheertypen veranderen' }}</strong>:
          {{ getal(erbij, 0) }} ha moet erbij komen<template v-if="eraf >= 0.5">, {{ getal(eraf, 0) }} ha gaat naar een ander type</template>.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr><th scope="col">Beheertype</th><th scope="col" class="num">Nu</th>
                <th scope="col" class="num">Ambitie</th><th scope="col" class="num">Verschil</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in tabelRijen" :key="r.code" :class="{ nadruk: Math.abs(r.verschil_ha) >= 0.5 }">
                <td><span class="code">{{ r.code }}</span> {{ r.naam ?? 'geen omschrijving in de bron' }}</td>
                <td class="num">{{ getal(r.huidig_ha, 1) }}</td>
                <td class="num">{{ getal(r.ambitie_ha, 1) }}</td>
                <td class="num">
                  {{ Math.abs(r.verschil_ha) < 0.5 ? '—' : `${r.verschil_ha > 0 ? '+' : ''}${getal(r.verschil_ha, 1)}` }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <button type="button" class="knop-link" @click="alleTypen = !alleTypen">
          {{ alleTypen ? 'Alleen de typen die veranderen' : `Alle ${natuur.beheertypen.length} beheertypen tonen` }}
        </button>
        <p class="voet">
          Codes zonder omschrijving (N00.xx) hebben in de legenda van de provincie geen naam. Wat ermee
          bedoeld is, staat in het Natuurbeheerplan zelf; hier wordt het bewust niet ingevuld.
        </p>
      </section>

      <section class="card blok">
        <div class="blok-kop">
          <h3>Natuur op de kaart <span class="eenheid">klik op een plek: wat ligt er, wat moet het worden</span></h3>
        </div>
        <GebiedKaart :standaard="['natuur_ambitie', 'uplg_nnn', 'uplg_groene_contour', 'natura']"
                     :volgorde="['natuur', 'uplg', 'landbouw']" />
      </section>

      <section class="card blok">
        <div class="blok-kop"><h3>Prioriteiten van de provincie <span class="eenheid">per deelgebied, uit de ambitiekaart</span></h3></div>
        <div class="prio-grid">
          <div v-for="(prio, gebied) in natuur.prioriteiten" :key="gebied">
            <h4>{{ gebied }}</h4>
            <dl class="prio">
              <template v-for="(lijst, sleutel) in prio" :key="sleutel">
                <dt>{{ PRIO_LABEL[sleutel] ?? sleutel }}</dt>
                <dd>{{ lijst.join('; ') }}</dd>
              </template>
            </dl>
          </div>
        </div>
      </section>

      <section class="card blok">
        <div class="blok-kop"><h3>Natuuropgaven uit het {{ prog }} en het Natuurbeheerplan</h3></div>
        <ul class="doelen">
          <li v-for="d in natuurDoelen" :key="d.id">
            <div class="badges">
              <span class="badge" :class="STATUS_KLASSE[d.status]">{{ STATUS_LABEL[d.status] }}</span>
            </div>
            <strong>{{ d.wat }}</strong>
            <span v-if="d.waarde" class="waarde">{{ d.waarde }}</span>
            <span v-if="d.uitleg" class="uitleg">{{ d.uitleg }}</span>
            <span class="bronregel">{{ bronVan(d.bron)?.naam ?? d.bron }}<template v-if="d.vindplaats">, {{ d.vindplaats }}</template></span>
          </li>
        </ul>
      </section>

      <div class="twee">
        <section class="card blok">
          <div class="blok-kop"><h3>Agrarisch natuurbeheer <span class="eenheid">waar het kan</span></h3></div>
          <p class="inleiding">
            Het Natuurbeheerplan wijst leefgebieden aan waar boeren via het agrarisch collectief
            natuurbeheer kunnen doen (ANLb). De hectares zijn de omvang van de zone waarin dat kan, niet
            wat er al gebeurt; de zones overlappen.
          </p>
          <div class="tabel-wrap">
          <table class="tabel">
            <tbody>
              <tr v-for="l in natuur.leefgebieden" :key="l.soort"><td>{{ l.soort }}</td><td class="num">{{ getal(l.ha) }} ha</td></tr>
            </tbody>
          </table>
          </div>
          <p v-if="natuur.anlb_gebieden.length" class="voet">ANLb-gebieden: {{ natuur.anlb_gebieden.join(', ') }}.</p>
        </section>

        <section class="card blok">
          <div class="blok-kop"><h3>Natura 2000 in de buurt <span class="eenheid">afstand tot de gemeentegrens</span></h3></div>
          <div class="tabel-wrap">
          <table class="tabel">
            <thead><tr><th scope="col">Gebied</th><th scope="col">Bescherming</th><th scope="col" class="num">Afstand</th></tr></thead>
            <tbody>
              <tr v-for="n in natuur.natura2000" :key="n.naam">
                <td>{{ n.naam }}</td>
                <td>{{ n.bescherming === 'HR' ? 'Habitatrichtlijn' : n.bescherming === 'VR' ? 'Vogelrichtlijn' : n.bescherming ?? '—' }}</td>
                <td class="num">{{ getal(n.afstand_km, 1) }} km</td>
              </tr>
            </tbody>
          </table>
          </div>
          <p class="voet">
            <template v-if="natuur.natura2000.length && natuur.natura2000[0].afstand_km > 0">Geen Natura 2000-gebied binnen de gemeente. </template>Depositie en kritische depositiewaarde per gebied
            staan op <RouterLink to="/stikstof">Stikstof &amp; natuur</RouterLink>.
          </p>
        </section>
      </div>

      <section class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Is de ambitiekaart een plicht voor de eigenaar?">
          <p>
            Nee. De ambitiekaart legt vast wat de provincie op een plek wil bereiken en waarvoor subsidie
            mogelijk is. Een eigenaar die zijn natuur wil omvormen of landbouwgrond tot natuur wil maken,
            kan daarvoor subsidie krijgen; verplicht is het niet.<template v-if="utrechts"> Voor de essentiële
            percelen natuur gaat het {{ prog }} uit van vrijwillige verwerving tegen een toereikende vergoeding.</template>
          </p>
        </Toelichting>
        <Toelichting v-if="utrechts" kop="Wat komt er nog?">
          <p>
            Voor de natuurdoelen uit de Europese Natuurherstelverordening verwacht de provincie rond de
            zomer van 2027 meer duidelijkheid in het definitieve Natuurplan; het {{ prog }} anticipeert daar via
            de VHR-opgaven op (memo GS, 14 juli 2026). De doelen op deze pagina zijn dus het vertrekpunt,
            niet het eindpunt.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom tellen de hectares anders dan op de Gebiedskaart?">
          <p>
            Hier tellen de vlakken van het Natuurbeheerplan, inclusief bos en water, met hun zwaartepunt
            in de gemeente. Op de Gebiedskaart tellen de landbouwpercelen uit de BRP. Het zijn twee kaarten
            van verschillende grond; ze tellen niet bij elkaar op.
          </p>
        </Toelichting>
      </section>

      <p class="bron">
        {{ natuur.metadata.bron }} · bijgewerkt {{ new Date(natuur.metadata.gegenereerd_op).toLocaleDateString('nl-NL') }} ·
        {{ natuur.metadata.toelichting }}<template v-if="natuur.groenblauwe_dooradering.gemeente_pct != null"> Streefwaarde groenblauwe dooradering: WUR-quickscan, p. 7.</template>
      </p>
    </template>

    <p v-else-if="heeftSectie" class="leeg">Laden…</p>
    <!-- De bronnen van deze pagina met link, altijd zichtbaar: wie de pagina
         doorstuurt of print, ziet zonder klikken waar de cijfers vandaan komen. -->
    <BronVermelding :sleutels="bronnenVoorProvincie(['natuurbeheerplan', 'gbda_provincie', 'uplg_kaarten', 'pdok_n2000'],
      { natuur: natuur?.metadata.bron_sleutel, uplg: natuur?.metadata.bron_sleutel === 'natuurbeheerplan_zh' ? 'zhplg_kaarten' : null })" />
  </div>
</template>

<style scoped>
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin-bottom: 18px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; font-variant-numeric: tabular-nums; }
.kpi-sub { font-size: var(--letter-klein); color: var(--text-muted); }
.blok { margin-bottom: 20px; }
.blok-kop { margin-bottom: 8px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin-bottom: 12px; max-width: var(--maat); text-align: left; hyphens: manual; }
.tabel th, .tabel td { text-align: left; padding: 7px 10px;
  border-bottom: 1px solid color-mix(in srgb, var(--border) 50%, transparent); vertical-align: top; }
.tabel .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.code { font-size: var(--letter-klein); color: var(--text-muted); font-variant-numeric: tabular-nums; margin-right: 4px; }
.nadruk td:first-child { font-weight: 600; }
.kernzin-klein { font-size: var(--letter-basis); margin: 0 0 10px; }
.knop-link { background: none; border: 0; padding: 0; margin-top: 8px; font-size: var(--letter-klein); color: var(--text-muted);
  text-decoration: underline; cursor: pointer; }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 8px; max-width: var(--maat); }
.prio-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }
.prio-grid h4 { font-size: var(--letter-gewoon); font-weight: 600; margin-bottom: 6px; }
.prio { display: grid; grid-template-columns: auto 1fr; gap: 6px 12px; font-size: var(--letter-gewoon); margin: 0; }
.prio dt { color: var(--text-muted); white-space: nowrap; }
.prio dd { margin: 0; }
.doelen { list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }
.doelen li { display: flex; flex-direction: column; gap: 4px; font-size: var(--letter-gewoon); border: 1px solid var(--border);
  border-radius: var(--hoek); padding: 10px 12px; }
.badges { display: flex; gap: 6px; }
.waarde { font-weight: 600; font-variant-numeric: tabular-nums; }
.uitleg { color: var(--text-muted); }
.bronregel { font-size: var(--letter-klein); color: var(--text-muted); }
.twee { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
@media (max-width: 800px) { .twee { grid-template-columns: 1fr; } }
.badge-rood { background: color-mix(in srgb, var(--red) 18%, transparent); color: var(--red); }
.badge-grijs { background: color-mix(in srgb, var(--border) 60%, transparent); color: var(--text-muted); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
