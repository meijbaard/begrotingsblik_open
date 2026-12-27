<script setup lang="ts">
// Asielopvang & spreidingswet: hoeveel opvangplaatsen er volgens de
// capaciteitsraming in deze gemeente zouden moeten komen, hoe dat zich
// verhoudt tot de provinciale opgave, en waar het besluitvormingsproces staat.
//
// HET WOORD "INDICATIEF" IS HIER GEEN NUANCE MAAR DE KERN.
//
// Tabel 2 van de Staatscourant is een verdeling "op basis van de huidige
// situatie". De werkelijke verdeling maken de gemeenten van een provincie
// samen aan de regietafel; pas als dat niet lukt, stelt de minister haar bij
// verdeelbesluit vast. Woudenberg staat in de raming van 2026 op 88 plaatsen,
// terwijl het verdeelbesluit van eind 2024 de opgave nog op nul zette. Een
// dashboard dat dat verschil laat vallen, produceert onjuiste besluitvorming.
// Daarom draagt besluit.status een badge en geen bijzin.
//
// Sinds 16 december 2026 is er voor de provincie Utrecht een verdeelbesluit.
// Voor een gemeente die daarin staat, is het vastgestelde aantal het hoofdgetal
// en het indicatieve een vergelijking; voor een gemeente uit een provincie
// zonder ingelezen besluit blijft het indicatieve aantal staan, met de badge.
// Let op de amv-plaatsen: in het verdeelbesluit komen ze bovenop de reguliere
// plaatsen, in de raming zijn ze er een deel van.
//
// En: een opvangplaats is geen te huisvesten persoon. De taakstelling van
// vergunninghouders staat op een eigen pagina en de twee worden nooit opgeteld.
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import {
  laadSpreiding, laadOpvangBeleid, OntbrekendeData, verdeelbesluitVoor, UITSLUITING,
  type SpreidingData, type BeleidData, type BeleidItem,
} from '@/lib/opvang';
import { laadIv3Index } from '@/lib/iv3';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import Tijdlijn from '@/components/Tijdlijn.vue';
import Begrip from '@/components/Begrip.vue';

const gemeente = useGemeente();
const data = ref<SpreidingData | null>(null);
const beleid = ref<BeleidData | null>(null);
const ontbreekt = ref(false);
const fout = ref('');

const eigen = computed(() => data.value?.gemeenten[gemeente.actief] ?? null);
const velden = computed(() => data.value?.metadata.velden ?? {});
/** Het verdeelbesluit met de regel van deze gemeente, of null: dan geldt
 *  alleen de indicatieve verdeling. */
const vast = computed(() => verdeelbesluitVoor(data.value, gemeente.actief));
/** Vastgesteld min indicatief, in totalen (beide tellen amv mee). */
const verschil = computed(() =>
  vast.value && eigen.value ? vast.value.eigen.totaal - eigen.value.plaatsen : null);
/** De datum van een ingelezen verdeelbesluit van een ándere provincie: dan
 *  weten we dat er ook voor deze gemeente een besluit is, maar staat het hier
 *  nog niet. Alleen de datum, nooit cijfers uit dat andere besluit. */
const besluitElders = computed(() => {
  if (vast.value) return '';
  return Object.values(data.value?.verdeelbesluiten ?? {})[0]?.datum ?? '';
});
const tekenGetal = (v: number) => (v > 0 ? `+${getal(v)}` : v < 0 ? `−${getal(-v)}` : '0');

/** De provincie waar deze gemeente in ligt. De tabel kent geen koppeling
 *  gemeente naar provincie; die komt uit de CBS-gebiedsindeling in
 *  data/iv3/index.json. Staat de gemeente daar niet in, dan geen
 *  provinciecijfer: liever niets dan de opgave van een andere provincie. */
const provincieNaam = ref<string | null>(null);
const provSlug = (naam: string) =>
  naam.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-+|-+$/g, '');
const provincie = computed(() => {
  const p = data.value?.provincies ?? {};
  if (provincieNaam.value) return p[provSlug(provincieNaam.value)] ?? null;
  const alle = Object.values(p);
  return alle.length === 1 ? alle[0] : null;
});
async function laadProvincie(slug: string) {
  provincieNaam.value = await laadIv3Index()
    .then((i) => i.gemeenten.find((g) => g.slug === slug)?.provincie ?? null)
    .catch(() => null);
}

const MAANDEN = ['januari', 'februari', 'maart', 'april', 'mei', 'juni',
  'juli', 'augustus', 'september', 'oktober', 'november', 'december'];
const datumNL = (iso?: string) => {
  if (!iso) return '';
  const [j, m, d] = iso.split('-').map(Number);
  return `${d} ${MAANDEN[m - 1]} ${j}`;
};
const getal = (v: number) => v.toLocaleString('nl-NL');

const STATUSLABEL: Record<string, string> = {
  indicatief: 'indicatief',
  vastgesteld: 'vastgesteld',
  vervallen: 'vervallen',
};

/** De gemeenten waarmee vergeleken wordt: de eigen regio's, en anders alle
 *  gemeenten van het dashboard. */
const vergelijking = computed(() => {
  const d = data.value;
  if (!d) return [];
  const mij = gemeente.huidige;
  const regios = new Set(mij?.regios ?? []);
  return gemeente.vergelijkers
    .filter((g) => {
      if (g.slug === gemeente.actief) return true;
      if (!d.gemeenten[g.slug]) return false;
      if (!regios.size) return true;
      return (g.regios ?? []).some((r) => regios.has(r));
    })
    .filter((g) => d.gemeenten[g.slug])
    .map((g) => ({
      slug: g.slug,
      naam: d.gemeenten[g.slug].naam,
      eigen: g.slug === gemeente.actief,
      plaatsen: d.gemeenten[g.slug].plaatsen,
      amv: d.gemeenten[g.slug].waarvan_amv,
      vast: verdeelbesluitVoor(d, g.slug)?.eigen ?? null,
    }))
    .sort((a, b) => (b.vast?.totaal ?? b.plaatsen) - (a.vast?.totaal ?? a.plaatsen));
});
/** Staat er in de vergelijking minstens één gemeente met een verdeelbesluit?
 *  Dan krijgt de tabel de kolommen daarvan. */
const vergelijkingVast = computed(() => vergelijking.value.some((g) => g.vast));

/** De tijdlijn, jongste bovenaan: bij een dossier dat nog beweegt is de
 *  laatste stand het antwoord op de vraag "waar staan we nu".
 *
 *  Alleen de besluiten over de opgave zelf. De regelingen die het geld
 *  bepalen staan op de pagina Opvang: regelingen & geld, en de halfjaarlijkse
 *  taakstelling bij Statushouders & taakstelling. Eén tijdlijn met alles
 *  erin zou precies de drie sporen door elkaar halen die deze sectie uit
 *  elkaar houdt. */
const OPGAVE = /spreidingswet|capaciteitsraming|verdeelbesluit|verdeling|opvangplaats|regietafel/i;
const tijdlijn = computed<BeleidItem[]>(() =>
  (beleid.value?.items ?? [])
    .filter((i) => OPGAVE.test(`${i.titel} ${i.samenvatting}`))
    .sort((a, b) => b.datum.localeCompare(a.datum)));

async function laad() {
  try {
    data.value = await laadSpreiding();
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
  // De tijdlijn is een aanvulling: ontbreekt het bestand, dan valt alleen dat
  // blok weg en blijft de rest van de pagina staan.
  beleid.value = await laadOpvangBeleid(gemeente.actief).catch(() => null);
  await laadProvincie(gemeente.actief);
}
laad();
// Wisselt de gemeente zonder herladen, dan hoort de
// tijdlijn opnieuw gefilterd te worden: anders bleef het filter van de vorige
// gemeente staan, en daarmee haar besluiten.
watch(() => gemeente.actief, async (slug) => {
  beleid.value = await laadOpvangBeleid(slug).catch(() => null);
  await laadProvincie(slug);
});
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Asielopvang &amp; spreidingswet — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      De opgave aan asielopvangplaatsen, en waar het besluit daarover staat
    </p>

    <PaginaUitleg>
      De <Begrip sleutel="spreidingswet" map="opvang">Spreidingswet</Begrip> verdeelt de behoefte aan
      asielopvang over de provincies. Binnen een provincie spreken gemeenten aan de
      <Begrip sleutel="prt" map="opvang">provinciale regietafel</Begrip> zelf af wie hoeveel
      <Begrip sleutel="opvangplek" map="opvang">opvangplaatsen</Begrip> levert; komen ze er niet uit,
      dan stelt de minister het bij <Begrip sleutel="verdeelbesluit" map="opvang">verdeelbesluit</Begrip>
      vast. <template v-if="vast">Voor {{ gemeente.huidige?.naam }} is dat besluit er: het
      <strong>{{ vast.besluit.titel }}</strong> van {{ datumNL(vast.besluit.datum) }}. Het aantal
      daaruit is een wettelijke taak; het indicatieve aantal uit de capaciteitsraming staat ernaast
      ter vergelijking.</template>
      <template v-else>Het aantal op deze pagina komt uit de capaciteitsraming en is
      <strong>indicatief</strong>: het is de gespreksinzet, niet een verplichting die vandaag
      geldt.</template>
      Deze plaatsen zijn bedoeld voor <Begrip sleutel="asielzoeker" map="opvang">asielzoekers</Begrip>
      die nog in procedure zijn, en dus voor andere mensen dan de vergunninghouders van de
      taakstelling huisvesting.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      De cijfers van de Spreidingswet zijn nog niet opgehaald.
    </Terugval>

    <template v-else-if="data">
      <Terugval v-if="!eigen" soort="ontbreekt" badge="Buiten de dataset">
        {{ gemeente.huidige?.naam }} staat niet in de opgehaalde tabel. De bekendmaking bevat alle
        Nederlandse gemeenten, dus dit duidt op een leesfout.
      </Terugval>

      <template v-else>
        <div v-if="vast" class="card blok">
          <div class="blok-kop">
            <h3>Opgave volgens het verdeelbesluit</h3>
            <span class="badge badge-green">vastgesteld</span>
          </div>

          <div class="kpis">
            <div class="kpi">
              <span class="kpi-label">Opvangplaatsen</span>
              <span class="kpi-waarde">{{ getal(vast.eigen.totaal) }}</span>
              <span class="kpi-noot">
                uiterlijk {{ datumNL(vast.besluit.uiterlijk) }} mogelijk maken
              </span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Regulier</span>
              <span class="kpi-waarde">{{ getal(vast.eigen.regulier) }}</span>
              <span class="kpi-noot">reguliere opvangplaatsen</span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Amv</span>
              <span class="kpi-waarde">{{ getal(vast.eigen.amv) }}</span>
              <span class="kpi-noot">
                plaatsen voor alleenstaande minderjarigen, bovenop de reguliere
              </span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Indicatief was</span>
              <span class="kpi-waarde">{{ getal(eigen.plaatsen) }}</span>
              <span class="kpi-noot">
                capaciteitsraming {{ datumNL(data.besluit.datum) }};
                verschil {{ tekenGetal(verschil ?? 0) }}
              </span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Opgave provincie {{ vast.besluit.provincie }}</span>
              <span class="kpi-waarde">{{ getal(vast.besluit.opgave.totaal) }}</span>
              <span class="kpi-noot">
                {{ getal(vast.besluit.uit_verslag.regulier + vast.besluit.uit_verslag.amv) }}
                aangeboden aan de regietafel,
                {{ getal(vast.besluit.restopgave.regulier + vast.besluit.restopgave.amv) }}
                verdeeld door de minister
              </span>
            </div>
          </div>

          <p class="uitleg-vast">
            <template v-if="vast.eigen.restopgave?.length">
              {{ vast.eigen.naam }} kreeg van de minister een deel van de restopgave
              ({{ vast.eigen.restopgave.join(' en ') }}), bovenop wat aan de regietafel werd aangeboden.
            </template>
            <template v-else-if="vast.eigen.uitgesloten?.length">
              {{ vast.eigen.naam }} deed niet mee bij het verdelen van de restopgave: de gemeente
              {{ vast.eigen.uitgesloten.map((r) => UITSLUITING[r]).join(', en ') }}.
              Het aantal hierboven is wat zij zelf aan de regietafel aanbood.
            </template>
            <template v-else>
              Het aantal hierboven is overgenomen uit het provinciaal verslag van de regietafel.
              <template v-if="vast.eigen.totaal === 0">
                De toelichting bij het besluit noemt geen reden waarom {{ vast.eigen.naam }} op nul
                staat.
              </template>
            </template>
          </p>

          <Cijferuitleg v-if="velden.totaal" map="opvang" :duiding="velden.totaal.duiding"
                        kop="Waar komt dit aantal vandaan?" />
          <Cijferuitleg v-if="velden.amv" map="opvang" :duiding="velden.amv.duiding"
                        kop="Waarom telt amv hier op?" />
        </div>

        <div v-else class="card blok">
          <div class="blok-kop">
            <h3>Indicatieve opgave</h3>
            <span class="badge" :class="data.besluit.status === 'vastgesteld'
              ? 'badge-green' : 'badge-orange'">
              {{ STATUSLABEL[data.besluit.status] ?? data.besluit.status }}
            </span>
          </div>

          <div class="kpis">
            <div class="kpi">
              <span class="kpi-label">Opvangplaatsen</span>
              <span class="kpi-waarde">{{ getal(eigen.plaatsen) }}</span>
              <span class="kpi-noot">indicatief voor {{ eigen.naam }}</span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Waarvan voor amv</span>
              <span class="kpi-waarde">{{ getal(eigen.waarvan_amv) }}</span>
              <span class="kpi-noot">
                deel van de {{ getal(eigen.plaatsen) }}, geen extra opgave
              </span>
            </div>
            <div v-if="provincie" class="kpi">
              <span class="kpi-label">Opgave provincie {{ provincie.naam }}</span>
              <span class="kpi-waarde">{{ getal(provincie.opgave) }}</span>
              <span class="kpi-noot">
                {{ getal(provincie.al_beschikbaar) }} al beschikbaar,
                {{ getal(provincie.nog_benodigd) }} nog nodig
              </span>
            </div>
            <div class="kpi">
              <span class="kpi-label">Landelijk nodig</span>
              <span class="kpi-waarde">{{ getal(data.landelijk.opvangplaatsen) }}</span>
              <span class="kpi-noot">
                per {{ datumNL(data.landelijk.doeldatum) }}, waarvan
                {{ getal(data.landelijk.waarvan_amv) }} voor amv
              </span>
            </div>
          </div>

          <p v-if="besluitElders" class="uitleg-vast">
            De minister heeft op {{ datumNL(besluitElders) }} voor elke provincie een verdeelbesluit
            genomen. Dat van {{ provincie ? `de provincie ${provincie.naam}` : 'deze provincie' }}
            is hier nog niet ingelezen; tot dan staat hier het indicatieve aantal.
          </p>

          <Cijferuitleg v-if="velden.plaatsen" map="opvang" :duiding="velden.plaatsen.duiding"
                        kop="Waar komt dit aantal vandaan?" />
          <Cijferuitleg v-if="velden.al_beschikbaar" map="opvang"
                        :duiding="velden.al_beschikbaar.duiding"
                        kop="Wat betekent 'al beschikbaar'?" />
        </div>

        <div v-if="vergelijking.length > 1" class="card blok">
          <div class="blok-kop"><h3>De opgave in de regio</h3></div>
          <div class="tabel-wrap">
            <table class="tabel">
              <thead>
                <tr v-if="vergelijkingVast">
                  <th>Gemeente</th>
                  <th class="num">Verdeelbesluit</th>
                  <th class="num">waarvan regulier</th>
                  <th class="num">waarvan amv</th>
                  <th class="num">Indicatief</th>
                </tr>
                <tr v-else>
                  <th>Gemeente</th>
                  <th class="num">Opvangplaatsen</th>
                  <th class="num">Waarvan amv</th>
                </tr>
              </thead>
              <tbody v-if="vergelijkingVast">
                <tr v-for="g in vergelijking" :key="g.slug" :class="{ eigen: g.eigen }">
                  <td>{{ g.naam }}</td>
                  <td class="num">{{ g.vast ? getal(g.vast.totaal) : '—' }}</td>
                  <td class="num">{{ g.vast ? getal(g.vast.regulier) : '—' }}</td>
                  <td class="num">{{ g.vast ? getal(g.vast.amv) : '—' }}</td>
                  <td class="num muted">{{ getal(g.plaatsen) }}</td>
                </tr>
              </tbody>
              <tbody v-else>
                <tr v-for="g in vergelijking" :key="g.slug" :class="{ eigen: g.eigen }">
                  <td>{{ g.naam }}</td>
                  <td class="num">{{ getal(g.plaatsen) }}</td>
                  <td class="num">{{ getal(g.amv) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-if="vergelijkingVast" class="voet">
            Verdeelbesluit: de vastgestelde aantallen, waarbij amv-plaatsen bovenop de reguliere komen.
            Indicatief: de capaciteitsraming, waarin de amv-plaatsen een deel van het aantal zijn. Een
            streepje betekent dat er voor die gemeente nog geen verdeelbesluit is ingelezen.
          </p>
          <p v-else class="voet">
            Indicatieve aantallen uit de capaciteitsraming. Wat een gemeente daadwerkelijk levert,
            komt uit het gesprek aan de provinciale regietafel; die verdeling kan hier flink van
            afwijken.
          </p>
        </div>

        <div v-if="tijdlijn.length" class="card blok">
          <div class="blok-kop"><h3>Waar staat het besluit?</h3></div>
          <p class="inleiding">
            Jongste ontwikkeling bovenaan. De status zegt of iets vaststaat of is aangekondigd, en
            de markering erachter of de samenvatting op de brontekst zelf is gebaseerd of op
            berichtgeving erover.
          </p>
          <Tijdlijn :items="tijdlijn" />
        </div>

        <div class="card blok">
          <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>

          <Toelichting kop="Een opvangplaats is geen te huisvesten persoon">
            <p>
              Deze pagina telt bedden voor asielzoekers die nog in procedure zijn:
              <template v-if="vast">{{ getal(vast.eigen.totaal) }} volgens het verdeelbesluit</template>
              <template v-else>{{ getal(eigen.plaatsen) }} indicatief</template> voor {{ eigen.naam }}. De pagina
              <em>Statushouders &amp; taakstelling</em> telt mensen met een verblijfsvergunning die
              een woning moeten krijgen, en dat is een heel ander getal. De pagina over Oekraïense
              ontheemden telt mensen die onder een Europese richtlijn hier zijn en helemaal geen
              asielprocedure doorlopen.
            </p>
            <p>
              Drie tellingen, drie regelingen, drie soorten kosten. Bij elkaar opgeteld leveren ze
              een getal op dat niets beschrijft: een persoon plus een bed. Het dashboard weigert die
              som ook technisch: een controle keurt een veldnaam af die over die grens heen wijst.
            </p>
          </Toelichting>

          <Toelichting kop="Wat betekent 'indicatief' precies?">
            <p>
              De minister stelt de opgave per <em>provincie</em> vast. De verdeling per gemeente in
              de bijbehorende tabel is een rekenkundige spreiding op basis van de huidige situatie —
              inwonertal, sociaaleconomische kenmerken en wat er al staat.
            </p>
            <p>
              Gemeenten mogen daarvan afwijken zolang de provincie haar totaal haalt. Eén gemeente
              kan dus veel meer leveren dan haar indicatieve aantal en een andere niets, zonder dat
              er iets misgaat. Pas als de provincie er niet uitkomt, komt er een verdeelbesluit met
              aantallen die wél gelden.
            </p>
            <p v-if="vast">
              Voor {{ eigen.naam }} is die stap gezet: het {{ vast.besluit.titel }}
              (nr. {{ vast.besluit.nummer }}) van {{ datumNL(vast.besluit.datum) }}<template
                v-if="vast.besluit.vervangt">, dat het verdeelbesluit van
                {{ datumNL(vast.besluit.vervangt.datum) }} vervangt</template>. Bezwaar kan binnen
              zes weken na bekendmaking.
            </p>
            <p v-if="data.besluit.url">
              De capaciteitsraming staat in
              <a :href="data.besluit.url" target="_blank" rel="noopener">{{ data.besluit.titel }}</a>
              van {{ datumNL(data.besluit.datum) }}.
            </p>
          </Toelichting>

          <Toelichting kop="Waarom staat hier geen bezetting per locatie?">
            <p>
              Die cijfers bestaan niet als open data per gemeente. Het COA publiceert de bezetting
              van de asielopvang maandelijks, maar alleen landelijk, uitgesplitst naar nationaliteit
              en opvangtype — niet per locatie en niet per gemeente.
            </p>
            <p>
              Dit dashboard zou het ook niet tonen als het bestond. Een bezettingsgraad naast een
              locatienaam, of een amv-aantal naast een adres, maakt van een bestuurlijk overzicht
              iets anders. De opgave en de realisatie op gemeenteniveau zijn wat nodig
              is om het gesprek aan de regietafel te voeren.
            </p>
          </Toelichting>
        </div>

        <p v-if="vast" class="bron">
          {{ vast.besluit.titel }}, nr. {{ vast.besluit.nummer }}, {{ datumNL(vast.besluit.datum) }}
          (ministerie van Asiel en Migratie)
        </p>
        <p class="bron">
          {{ data.metadata.bron }} ·
          <a v-if="data.besluit.url" :href="data.besluit.url" target="_blank" rel="noopener">
            {{ data.besluit.titel }}</a>
          <template v-else>{{ data.besluit.titel }}</template>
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
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin-bottom: 14px; max-width: var(--maat); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin: 14px 0 20px; }
.kpi { display: flex; flex-direction: column; gap: 2px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 600; font-variant-numeric: tabular-nums; }
.kpi-noot { font-size: var(--letter-klein); color: var(--text-muted); }
.tabel tr.eigen td { font-weight: 600; }
.uitleg-vast { font-size: var(--letter-gewoon); margin: 0 0 12px; max-width: var(--maat); }
.num.muted { color: var(--text-muted); }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 8px; max-width: var(--maat); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
