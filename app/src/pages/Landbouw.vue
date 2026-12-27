<script setup lang="ts">
// Landbouw & bedrijven: wat er in de gemeente staat en hoe dat zich
// ontwikkelt — bedrijven, dieren en grondgebruik, uit de CBS-landbouwtelling.
//
// De uitscheiding staat er sinds 03-09-2026 wél, maar per PROVINCIE en niet
// per gemeente — want zo publiceert CBS haar. Daarnaast staat het aandeel van
// deze gemeente in de provinciale veestapel, dat exact is. Die twee worden
// bewust niet met elkaar vermenigvuldigd: dat zou een gemeentelijk
// kilogrammencijfer opleveren dat eruitziet als een meting en het niet is.
// De onderbouwing staat in de kop van scripts/fetch_stikstof_excretie.py.
//
// Om dezelfde reden staat er geen grootvee-eenheid per hectare maar een
// dichtheid per diersoort: een samengesteld getal hangt aan een onzichtbare
// keuze welke dieren meetellen, en die keuze scheelt voor Barneveld een
// factor dertien.
//
// Dit is de emissiekant. De depositiekant staat op Stikstof & natuur en de
// twee zijn niet met elkaar te verrekenen: wat hier wordt uitgestoten slaat
// grotendeels elders neer. De pagina zegt dat er expliciet bij, want juist
// die verwarring maakt het debat onnavolgbaar.
import { ref, computed } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData } from '@/lib/findata';
import { laadStikstof, OntbrekendeData, landbouwStructuur, type IndicatorData, type ExcretieData } from '@/lib/stikstof';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import IndicatorReeks from '@/components/IndicatorReeks.vue';
import Begrip from '@/components/Begrip.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const data = ref<IndicatorData | null>(null);
const excretie = ref<ExcretieData | null>(null);
const heeftSectie = ref(false);
const ontbreekt = ref(false);
const fout = ref('');

const inDataset = computed(() => !!data.value?.gebieden[gemeente.actief]);

const getal = (v: number, cijfers = 0) =>
  v.toLocaleString('nl-NL', { minimumFractionDigits: cijfers, maximumFractionDigits: cijfers });

/** De kernzin bovenaan: bedrijven en dieren 2019 naast de laatste telling.
 *  Dezelfde berekening als de tabel op Kansrijke gebieden (lib/stikstof.ts). */
const structuur = computed(() => landbouwStructuur(data.value?.gebieden[gemeente.actief]?.tijdreeksen));
const structuurBedrijven = computed(() => structuur.value.find((r) => r.sleutel === 'bedrijven') ?? null);
const structuurDieren = computed(() => structuur.value.filter((r) => r.sleutel !== 'bedrijven'));
const verloop = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${getal(Math.abs(v), 0)}%`;

/** De gemeente in het aandeel-blok, of niets. Ontbreken is geen fout: de
 *  Foodvalley-gemeenten en de provincies staan hier niet als hoofdgebied. */
const aandeel = computed(() => excretie.value?.aandeel[gemeente.actief] ?? null);

/** De provinciereeks waar deze gemeente bij hoort. Zonder gemeente in het
 *  bestand valt het hele blok weg — een provinciecijfer zonder te zeggen bij
 *  welke gemeente het hoort, zegt hier niets. */
const provincie = computed(() => {
  const a = aandeel.value;
  return a ? (excretie.value?.uitscheiding[a.provincie] ?? null) : null;
});

const jaren = computed(() => {
  const p = provincie.value;
  if (!p) return [] as string[];
  return [...new Set(Object.values(p).flatMap((c) => Object.keys(c.stikstof ?? {})))].sort();
});
const laatsteJaar = computed(() => jaren.value.at(-1) ?? '');
const eersteJaar = computed(() => jaren.value[0] ?? '');

/** De uitscheiding van de provincie per diercategorie, laatste jaar, met het
 *  verloop sinds het eerste jaar erbij. */
const provincieRijen = computed(() => {
  const p = provincie.value;
  const meta = excretie.value?.metadata.diercategorieen ?? {};
  if (!p) return [];
  return Object.entries(p)
    .filter(([sleutel]) => sleutel !== 'totaal')
    .map(([sleutel, soorten]) => {
      const n = soorten.stikstof?.[laatsteJaar.value] ?? null;
      const eerst = soorten.stikstof?.[eersteJaar.value] ?? null;
      return {
        sleutel,
        label: meta[sleutel]?.label ?? sleutel,
        stikstof: n,
        fosfaat: soorten.fosfaat?.[laatsteJaar.value] ?? null,
        ammoniak: soorten.ammoniak?.[laatsteJaar.value] ?? null,
        verloop: n !== null && eerst ? ((n - eerst) / eerst) * 100 : null,
      };
    })
    .filter((r) => r.stikstof !== null)
    .sort((a, b) => (b.stikstof ?? 0) - (a.stikstof ?? 0));
});

const totaalProvincie = computed(() => {
  const p = provincie.value;
  return p?.totaal?.stikstof?.[laatsteJaar.value] ?? null;
});

/** Het aandeel van deze gemeente in de provinciale veestapel, laatste jaar. */
const aandeelRijen = computed(() => {
  const a = aandeel.value;
  const meta = excretie.value?.metadata.aandeelreeksen ?? {};
  if (!a) return [];
  return Object.entries(a.reeksen)
    .map(([sleutel, jaren]) => {
      const jaar = Object.keys(jaren).sort().at(-1) ?? '';
      return { sleutel, label: meta[sleutel]?.label ?? sleutel, jaar, pct: jaren[jaar] };
    })
    .filter((r) => typeof r.pct === 'number')
    .sort((x, y) => y.pct - x.pct);
});

async function laad() {
  try {
    const m = gemeente.landelijk ? null : await laadFinData(gemeente.actief).then((d) => d.manifest).catch(() => null);
    heeftSectie.value = gemeente.landelijk || !!m?.capabilities.includes('landelijk_gebied');
    if (!heeftSectie.value) return;
    data.value = await laadStikstof<IndicatorData>('landbouw.json');
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
  // De uitscheiding is een aanvulling: ontbreekt het bestand, dan valt alleen
  // dat blok weg en blijft de rest van de pagina staan.
  if (heeftSectie.value) {
    excretie.value = await laadStikstof<ExcretieData>('excretie.json').catch(() => null);
  }
}
laad();
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Landbouw &amp; bedrijven — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      Bedrijven, dieren en grondgebruik uit de CBS-landbouwtelling
    </p>

    <PaginaUitleg>
      De landbouwtelling is een <strong>telling, geen schatting</strong>: elk bedrijf boven een
      ondergrens doet mee. Peildatum voor dieraantallen is 1 april, voor gewassen 15 mei. Dat maakt dit
      de stevigste dataset van de hele sectie — maar let op twee dingen. De
      <Begrip sleutel="emissie">emissie</Begrip> die hieruit volgt is iets anders dan de
      <Begrip sleutel="depositie">depositie</Begrip> op de natuurgebieden: wat hier wordt uitgestoten
      slaat grotendeels elders neer, en de depositie hier komt grotendeels van elders. En de
      uitscheiding van de veestapel staat er wel, maar <strong>per provincie</strong> — fijner
      publiceert het CBS haar niet, en omrekenen naar een gemeente is onderzocht en afgewezen. Voor
      het gesprek over <Begrip sleutel="doelsturing">doelsturing</Begrip> is dat verschil wezenlijk:
      doelsturing vraagt om cijfers per bedrijf, en die staan hier niet.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <Terugval v-else-if="!heeftSectie" soort="ontbreekt">
      Landelijk gebied staat voor {{ gemeente.huidige?.naam ?? 'deze gemeente' }} nog niet aan: de gegevens voor deze gemeente
      zijn er nog niet.
    </Terugval>

    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      De landbouwcijfers zijn nog niet opgehaald. Tot die tijd
      toont deze pagina bewust niets in plaats van voorbeeldcijfers.
    </Terugval>

    <template v-else-if="data">
      <Terugval v-if="!inDataset" soort="ontbreekt" badge="Buiten de dataset">
        {{ gemeente.huidige?.naam }} zit nog niet in de opgehaalde reeks.
      </Terugval>

      <!-- Het antwoord eerst: de pagina opende met een grafiek en vier
           uitklappers, zonder te zeggen wat er gebeurt. -->
      <p v-if="structuur.length" class="kernzin">
        <template v-if="structuurBedrijven">
          {{ gemeente.huidige?.naam }} telde in {{ structuurBedrijven.jaar }}
          <strong>{{ getal(structuurBedrijven.naar) }} landbouwbedrijven</strong>, tegen
          {{ getal(structuurBedrijven.van) }} in 2019 ({{ verloop(structuurBedrijven.pct) }}).
        </template>
        <template v-if="structuurDieren.length">
          {{ structuurBedrijven ? 'Sinds 2019:' : `Sinds 2019 in ${gemeente.huidige?.naam}:` }}
          {{ structuurDieren.map((r) => `${r.label.toLowerCase()} ${verloop(r.pct)}`).join(', ') }}
          (telling {{ structuurDieren[0].jaar }}).
        </template>
      </p>

      <IndicatorReeks :data="data" :hoofdgebied="gemeente.actief" />

      <div v-if="aandeel && provincieRijen.length" class="card blok">
        <div class="blok-kop"><h3>Uitscheiding van de veestapel</h3></div>
        <p class="inleiding">
          Hieronder staan <strong>twee cijfers die je niet met elkaar moet verrekenen</strong>. Links
          wat de veestapel van {{ aandeel.provincienaam }} uitscheidt — zo publiceert het CBS het,
          en fijner dan de provincie bestaat het niet. Rechts welk deel van die provinciale
          veestapel bij bedrijven in {{ aandeel.naam }} staat. Dat aandeel op het provinciecijfer
          loslaten geeft een gemeentelijk kilogrammencijfer dat eruitziet als een meting, maar dat
          veronderstelt dat elk dier in de provincie evenveel uitscheidt — en dat is nagerekend en
          onjuist. Zie de uitleg onderaan.
        </p>

        <div class="naast-elkaar">
          <div>
            <h4>
              {{ aandeel.provincienaam }} — uitscheiding {{ laatsteJaar }}
              <span v-if="totaalProvincie" class="kop-noot">
                totaal {{ getal(totaalProvincie) }} ton N
              </span>
            </h4>
            <div class="tabel-wrap">
              <table class="tabel">
                <thead>
                  <tr>
                    <th>Diercategorie</th>
                    <th class="num">Stikstof</th>
                    <th class="num">Ammoniak</th>
                    <th class="num">Fosfaat</th>
                    <th class="num">Sinds {{ eersteJaar }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in provincieRijen" :key="r.sleutel">
                    <td>{{ r.label }}</td>
                    <td class="num">{{ r.stikstof === null ? '—' : getal(r.stikstof) }}</td>
                    <td class="num">{{ r.ammoniak === null ? '—' : getal(r.ammoniak) }}</td>
                    <td class="num">{{ r.fosfaat === null ? '—' : getal(r.fosfaat) }}</td>
                    <td class="num" :class="r.verloop === null ? '' : r.verloop > 0 ? 'neg' : 'pos'">
                      {{ r.verloop === null ? '—' : `${r.verloop > 0 ? '+' : ''}${getal(r.verloop, 1)}%` }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p class="voet">Stikstof en ammoniak in ton N, fosfaat in ton P₂O₅.</p>
          </div>

          <div>
            <!-- 'in de provincie' en niet 'in de veestapel': er staat ook
                 cultuurgrond in deze tabel, en die is geen vee. -->
            <h4>
              {{ aandeel.naam }} — aandeel
              <span class="kop-noot">in {{ aandeel.provincienaam }}</span>
            </h4>
            <div class="tabel-wrap">
              <table class="tabel">
                <thead>
                  <tr>
                    <th>Reeks</th>
                    <th class="num">Aandeel</th>
                    <th class="num">Jaar</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in aandeelRijen" :key="r.sleutel">
                    <td>{{ r.label }}</td>
                    <td class="num">{{ getal(r.pct, 2) }}%</td>
                    <td class="num">{{ r.jaar }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p class="voet">
              Een exacte verhouding: teller en noemer komen uit dezelfde landbouwtelling en
              hetzelfde peiljaar.
            </p>
          </div>
        </div>

        <p v-if="excretie" class="bron blok-bron">
          {{ excretie.metadata.bron }} · bijgewerkt
          {{ new Date(excretie.metadata.gegenereerd_op).toLocaleDateString('nl-NL') }}
        </p>
      </div>

      <Terugval v-else-if="excretie" soort="ontbreekt" badge="Geen uitscheidingscijfers">
        Voor {{ gemeente.huidige?.naam }} zijn er nog geen uitscheidingscijfers.
      </Terugval>

      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting v-if="aandeel" kop="Waarom staat de uitscheiding niet per gemeente?">
          <p>
            Omdat het CBS haar zo niet publiceert. De mesttabel kent Nederland, vier landsdelen,
            twaalf provincies en landbouwgebieden — geen enkele gemeente. Wie toch een gemeentelijk
            cijfer wil, moet een uitscheiding per dier terugrekenen uit het provinciecijfer en die
            op de lokale dieraantallen loslaten.
          </p>
          <p>
            Dat is uitgerekend en afgewezen. Die teruggerekende uitscheiding per dier is namelijk
            geen landelijke constante: tussen de twaalf provincies verschilt hij van 5% voor
            melkkoeien tot 113% voor kalkoenen. Melkvee is de stabielste categorie en zit in het
            slechtste jaar nog altijd 16% uit elkaar. En dat is het verschil <em>tussen</em>
            provincies, gebruikt als maat voor het verschil <em>binnen</em> een provincie — dat we
            niet kunnen meten en dat bij minder bedrijven eerder groter is dan kleiner.
          </p>
          <p>
            Een cijfer dat op twee gestapelde aannames rust en eruitziet als een meting, hoort niet
            op een dashboard waaruit in een raadsvergadering wordt geciteerd. Daarom staan de twee
            blokken hierboven náást elkaar en niet in elkaar.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom dieren per hectare, en geen grootvee-eenheden?">
          <p>
            Een <Begrip sleutel="emissie">emissie</Begrip>gesprek vraagt om een maat voor
            intensiteit, en de gebruikelijke is “grootvee-eenheden per hectare”. Die staat hier
            bewust niet, omdat de uitkomst volledig afhangt van een keuze die de lezer niet ziet:
            welke dieren tel je mee? Voor Barneveld levert dezelfde term <strong>1,16</strong> op
            als je alleen melkvee telt en <strong>15,64</strong> als je alle diersoorten meetelt.
            Onder de eerste definitie oogt de pluimveehoofdstad van Nederland dunner bezet dan
            Leusden.
          </p>
          <p>
            Daar komt bij dat de normen uit het grondgebondenheidsdossier — 1,5 en 2,6
            grootvee-eenheden per hectare — alléén melkvee tellen en <strong>per bedrijf</strong>
            gelden, niet per gemeente. Eén getal in dezelfde eenheid naast een norm met een andere
            definitie leest als een overschrijding die er niet is.
          </p>
          <p>
            Daarom staat er een dichtheid <em>per diersoort</em> in de kiezer hierboven: het aantal
            dieren van één soort per hectare cultuurgrond. Geen coëfficiënt, geen keuze, geen
            normverwarring. Soorten worden nooit bij elkaar opgeteld — kippen en koeien zijn niet
            optelbaar, en juist dat optellen maakt het getal misleidend.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom staat er geen cijfer per bedrijf?">
          <p>
            De landbouwtelling is openbaar op <strong>gemeenteniveau</strong>. Cijfers die tot een
            individueel bedrijf herleidbaar zijn, publiceert het CBS niet — en dit dashboard zou ze ook
            niet tonen als ze er waren: dit is een openbare site, geen
            handhavingsinstrument.
          </p>
          <p>
            Voor het gebiedsproces betekent dat: deze pagina laat zien hoe de sector zich in deze
            gemeente ontwikkelt, niet wie waar staat. Dat laatste gesprek hoort in het gebiedsproces
            thuis, met de provincie als regievoerder.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom telt een dalend aantal bedrijven niet als winst?">
          <p>
            Minder bedrijven betekent niet automatisch minder dieren: bij bedrijfsbeëindiging worden
            dieren en grond vaak overgenomen. Kijk daarom altijd naar de dieraantallen náást het
            aantal bedrijven — de reeksen staan in dezelfde kiezer hierboven. Zet het aantal
            bedrijven en een dierreeks van {{ gemeente.huidige?.naam ?? 'deze gemeente' }} naast
            elkaar: een licht dalend aantal bedrijven kan samengaan met een groeiende veestapel.
          </p>
          <p>
            Let bij het aantal bedrijven op de afronding: CBS rondt dat cijfer vanaf 2024 af op
            tientallen. Een verschil van minder dan tien tussen 2024 en later zegt dus niets. De
            dieraantallen en oppervlakten houden wél hun volle precisie.
          </p>
          <p>
            Omgekeerd kan <Begrip sleutel="extensivering">extensivering</Begrip> de emissie per hectare
            verlagen zonder dat het aantal bedrijven verandert. Het aantal bedrijven is dus een
            indicator van de sociale structuur van het buitengebied, niet van de milieudruk.
          </p>
        </Toelichting>
      </div>

      <p class="bron">
        {{ data.metadata.bron }} · bijgewerkt
        {{ new Date(data.metadata.gegenereerd_op).toLocaleDateString('nl-NL') }} ·
        {{ data.metadata.toelichting }}
      </p>
    </template>

    <p v-else-if="heeftSectie && !ontbreekt" class="leeg">Laden…</p>
    <!-- De bronnen van deze pagina met link, altijd zichtbaar: wie de pagina
         doorstuurt of print, ziet zonder klikken waar de cijfers vandaan komen. -->
    <BronVermelding :sleutels="['cbs_landbouw', 'cbs_mest']" />
  </div>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin-bottom: 14px; max-width: var(--maat); }
/* De twee blokken staan náást elkaar omdat ze naast elkaar gelézen moeten
   worden: onder elkaar leest de tweede tabel als een vervolg op de eerste, en
   dat is precies het verband dat er niet is. */
.naast-elkaar { display: grid; grid-template-columns: 1.6fr 1fr; gap: 20px; align-items: start; }
@media (max-width: 900px) { .naast-elkaar { grid-template-columns: minmax(0, 1fr); } }
.naast-elkaar h4 {
  font-size: var(--letter-klein); font-weight: 600; margin-bottom: 6px;
  display: flex; flex-wrap: wrap; gap: 6px; align-items: baseline;
}
.kop-noot { font-size: var(--letter-klein); font-weight: 400; color: var(--text-muted); }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; }
.blok-bron { margin-top: 14px; padding-top: 10px; border-top: 1px solid var(--border); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
