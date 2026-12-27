<script setup lang="ts">
// Ontwikkelruimte: wat de stikstofklem betekent voor bouwen en projecten.
//
// Dit is de pagina waar bestuurders het snelst een verkeerde conclusie
// trekken: "er staat ruimte in de bank, dus we kunnen vergunnen". Zo werkt
// het niet — beschikbaar in het register is niet hetzelfde als vergunbaar,
// want per aanvraag geldt nog steeds de ecologische toets en het
// additionaliteitsvereiste. De pagina zet die twee daarom nadrukkelijk uit
// elkaar in plaats van één geruststellend getal te tonen.
import { useProvincieProfiel } from '@/lib/provincie';
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData } from '@/lib/findata';
import { laadStikstof, OntbrekendeData, mol, molRuimte, pct, inOmgeving, type OntwikkelruimteData, datumNL, type ReferentieData } from '@/lib/stikstof';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import Begrip from '@/components/Begrip.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const profiel = useProvincieProfiel();
const data = ref<OntwikkelruimteData | null>(null);
const heeftSectie = ref(false);
// De pagina met de beleidstijdlijn (/uplg) staat alleen open met de
// capability 'uplg' (lib/paginas.ts). Een beleidsbestand in het
// provincieprofiel alleen is geen reden om ernaar te verwijzen: Zuid-Holland
// heeft er een, maar Kaag en Braassem heeft (nog) geen pagina om het te tonen.
const heeftBeleidspagina = ref(false);
const ontbreekt = ref(false);
const fout = ref('');

const STATUS_LABEL: Record<string, string> = {
  vergund: 'Vergund', in_procedure: 'In procedure',
  voorbereiding: 'In voorbereiding', geblokkeerd: 'Geblokkeerd',
};
const STATUS_KLASSE: Record<string, string> = {
  vergund: 'badge-green', in_procedure: 'badge-blue',
  voorbereiding: 'badge-orange', geblokkeerd: 'badge-rood',
};

const woningen = computed(() => {
  const p = data.value?.projecten ?? [];
  const tel = (s: string) => p.filter((x) => x.status === s).reduce((n, x) => n + (x.woningen ?? 0), 0);
  return { vergund: tel('vergund'), procedure: tel('in_procedure'),
    voorbereiding: tel('voorbereiding'), geblokkeerd: tel('geblokkeerd') };
});

const pasmelders = computed(() => Object.entries(data.value?.pasmelders ?? {}));

// De referentiedatum per gebied. Dit is geen ecologisch cijfer maar een
// juridisch feit, en het hoort juist op deze pagina: bij salderen is de
// referentiesituatie het plafond, en die situatie hangt aan deze datum. Wat
// erná is vergund telt niet mee als saldeerbron.
const referentie = ref<ReferentieData | null>(null);
const refGebieden = computed(() => [...(referentie.value?.gebieden ?? [])]
  .sort((a, b) => a.naam.localeCompare(b.naam, 'nl')));

// De spreiding in Vogelrichtlijndata, uit de tabel zelf. Een zin die "van
// 1986 tot 2000" hardcodeert naast een tabel die kan veranderen is een
// onwaarheid in wording.
const vrSpreiding = computed(() => {
  const jaren = refGebieden.value
    .map((g) => g.datum_vr && new Date(g.datum_vr).getFullYear())
    .filter((j): j is number => !!j)
    .sort((a, b) => a - b);
  if (jaren.length < 2) return null;
  return { vroegste: jaren[0], laatste: jaren.at(-1)!, aantal: jaren.length };
});

// De klassen komen als bandenschaal binnen — "Geen overschrijding", "0 - 250",
// tot "Meer dan 1000". De kleur hangt aan de bánd, niet aan de positie in het
// rijtje: kleuren op volgorde toekennen ging mis zodra een gebied een
// middelste band miste, want dan kreeg "250 - 500" daar een andere tint dan
// bij de buren. De ondergrens uit het label bepaalt de stap; de indeling
// zelf komt uit het RIVM-dashboard, hier wordt geen grens verzonnen.
function bandStijl(klasse: string): string {
  if (/geen overschrijding/i.test(klasse)) return 'band-0';
  const onder = Number(/(\d+)/.exec(klasse)?.[1] ?? 0);
  return `band-${Math.min(5, Math.floor(onder / 250) + 1)}`;
}

// Alle klassen van een gebied, van licht naar donker. De toegankelijkheids-
// tekst gebruikt deze ongefilterd: wie de balk niet ziet, heeft geen zweeftekst
// als vangnet, dus daar telt ook een sliver onder de 0,2% mee (handleiding).
function alleBanden(g: { klassen: Record<string, number> }) {
  return Object.entries(g.klassen)
    .map(([klasse, aandeel]) => ({ klasse, aandeel, stijl: bandStijl(klasse) }))
    .sort((a, b) => Number(a.stijl.slice(5)) - Number(b.stijl.slice(5)));
}

// De verdeling als gestapelde balk in plaats van losse etiketten: één balk
// is het hele stikstofgevoelige areaal van een gebied, en de delen tellen
// zichtbaar op tot dat geheel. Slivers onder de 0,2% vallen weg — die zijn
// sub-pixel en zouden alleen een leeg hokje zonder betekenis opleveren; het
// exacte cijfer blijft via de zweeftekst en de toegankelijkheidstekst.
function banden(g: { klassen: Record<string, number> }) {
  return alleBanden(g).filter((b) => b.aandeel >= 0.002);
}

// Eén legenda boven de tabel in plaats van etiketten in elke rij.
const bandLegenda = computed(() => {
  const gezien = new Map<string, string>();
  for (const g of ruimteGebieden.value) {
    for (const b of banden(g)) if (!gezien.has(b.klasse)) gezien.set(b.klasse, b.stijl);
  }
  return [...gezien].map(([klasse, stijl]) => ({ klasse, stijl }))
    .sort((a, b) => Number(a.stijl.slice(5)) - Number(b.stijl.slice(5)));
});

// Dezelfde RIVM-laag rekent op twee plekken tegen een verschillende KDW.
// `distance_to_kdw` gebruikt één vaste waarde per rekenpunt; de bandenschaal
// `kdw_class` een lagere — die van het gevoeligste habitattype. Daardoor zijn
// er plekken met een negatieve afstand én een band die een overschrijding
// aangeeft. De pagina toont de strenge waarde en legt uit waarom, met het
// grootste verschil uit de eigen data erbij zodat de tekst meebeweegt met wat
// er werkelijk in de tabel staat.
const grootsteAfwijking = computed(() => {
  const alle = (data.value?.kdw_ruimte?.jaren ?? [])
    .flatMap((j) => j.gebieden)
    .filter((g) => inOmgeving(g, gemeente.actief))
    .filter((g) => g.controle && Math.abs(g.controle.verschil) > 0.02);
  return alle.sort((a, b) =>
    Math.abs(b.controle!.verschil) - Math.abs(a.controle!.verschil))[0] ?? null;
});

// Het zichtjaar dat de tabel toont. Standaard de dichtstbijzijnde horizon en
// niet het verste jaar: voor de vraag "kunnen we bouwen" is 2040 het minst
// besluitrelevante van de reeks.
const ruimtejaar = ref<number | null>(null);
const ruimteJaren = computed(() => (data.value?.kdw_ruimte?.jaren ?? [])
  .map((j) => j.jaar).sort((a, b) => a - b));
watch(ruimteJaren, (jaren) => {
  if (ruimtejaar.value != null && jaren.includes(ruimtejaar.value)) return;
  const nu = new Date().getFullYear();
  ruimtejaar.value = jaren.find((j) => j >= nu) ?? jaren[0] ?? null;
}, { immediate: true });

const ruimteGebieden = computed(() =>
  (data.value?.kdw_ruimte?.jaren.find((j) => j.jaar === ruimtejaar.value)?.gebieden ?? [])
    .filter((g) => inOmgeving(g, gemeente.actief)));

// Alleen de gebieden in de omgeving van deze gemeente (zie Gebied.omgeving):
// het bestand draagt ook de gebieden die voor andere gemeenten zijn opgehaald.
const bankGebieden = computed(() =>
  (data.value?.bankruimte?.gebieden ?? []).filter((g) => inOmgeving(g, gemeente.actief)));
const zonderRuimte = computed(() =>
  (data.value?.bankruimte?.zonder_ruimte ?? []).filter((g) => inOmgeving(g, gemeente.actief)));

async function laad() {
  try {
    const m = gemeente.landelijk ? null : await laadFinData(gemeente.actief).then((d) => d.manifest).catch(() => null);
    heeftSectie.value = gemeente.landelijk || !!m?.capabilities.includes('landelijk_gebied');
    heeftBeleidspagina.value = !!m?.capabilities.includes('uplg');
    if (!heeftSectie.value) return;
    data.value = await laadStikstof<OntwikkelruimteData>('ontwikkelruimte.json');
    // Met de hand bijgehouden en optioneel; ontbreekt het, dan verdwijnt
    // alleen dit blok.
    referentie.value = await laadStikstof<ReferentieData>('referentie.json').catch(() => null);
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
}
laad();
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Ontwikkelruimte — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      Stikstofbanken, PAS-melders en wat de klem betekent voor de bouwopgave
    </p>

    <PaginaUitleg>
      Deze pagina gaat over de vraag die in elke raad terugkomt: <em>kunnen we nog bouwen?</em> Het
      korte antwoord is dat <strong>ruimte in een <Begrip sleutel="stikstofbank">stikstofbank</Begrip>
      niet hetzelfde is als een vergunning</strong>. Voor elke aanvraag geldt daarnaast het
      <Begrip sleutel="additionaliteit">additionaliteitsvereiste</Begrip>: ruimte mag alleen worden
      uitgegeven als die niet nodig is om de natuurdoelen te halen. Zolang natuurdoelanalyses laten
      zien dat die doelen niet gehaald worden, is er per definitie weinig uitgeefbare ruimte — dat is
      de kern van de klem, en niet de administratieve stand van een register. Let er ook op dat de
      gemeente hier <strong>geen bevoegd gezag</strong> is: de natuurvergunning loopt via de provincie.
    </PaginaUitleg>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

    <Terugval v-else-if="!heeftSectie" soort="ontbreekt">
      Landelijk gebied staat voor {{ gemeente.huidige?.naam ?? 'deze gemeente' }} nog niet aan: de gegevens voor deze gemeente
      zijn er nog niet.
    </Terugval>

    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      <strong>De ontwikkelruimte is nog niet opgehaald.</strong>
      <br><br>
      De banken komen per Natura 2000-gebied binnen en niet per gemeente: de saldi staan op
      stikstofgevoelige natuur, en de meeste gemeenten liggen daar niet op. Ze staan bovendien in
      mol per hectare per jaar, wat een <strong>intensiteit per plek is en geen voorraad</strong> —
      daarom vind je hier nergens een totaal.
      <br><br>
      De PAS-melders zijn een ander verhaal: daarvoor bestaat geen open bron op enig niveau. De
      landelijke stand staat in Kamerbrieven, en van de twaalf provincies publiceren er drie een
      getal dat telkens iets anders telt. Per gemeente bestaat het cijfer nergens. Die aantallen en
      de projectenlijst worden daarom met de hand bijgehouden.
    </Terugval>

    <Terugval v-else-if="data && !ruimteGebieden.length && !bankGebieden.length && !zonderRuimte.length"
              soort="ontbreekt" badge="Geen gebied in de buurt">
      Binnen ongeveer 15 kilometer van {{ gemeente.huidige?.naam }} ligt geen Natura 2000-gebied met
      stikstofgevoelige natuur. De stikstofbanken en de ruimte tot de kritische depositiewaarde gaan over
      zulke gebieden, dus er is hier niets te tonen.
    </Terugval>

    <template v-else-if="data">
      <!-- Het antwoord eerst: wat de klem betekent
           voor de eigen woningbouw stond onderaan en staat nu bovenaan. -->
      <div v-if="data.projecten?.length" class="card blok">
        <div class="blok-kop">
          <h3>Eigen projecten <span class="eenheid">uit de gemeentelijke programmering</span></h3>
        </div>
        <p class="kernzin">
          <strong>{{ woningen.geblokkeerd.toLocaleString('nl-NL') }} woningen geblokkeerd</strong>;
          ruimte in een bank is geen vergunning.
        </p>
        <div class="kpis">
          <div class="kpi-blok"><div class="kpi-label">Vergund</div>
            <div class="kpi-waarde">{{ woningen.vergund.toLocaleString('nl-NL') }}</div>
            <div class="kpi-sub">woningen</div></div>
          <div class="kpi-blok"><div class="kpi-label">In procedure</div>
            <div class="kpi-waarde">{{ woningen.procedure.toLocaleString('nl-NL') }}</div>
            <div class="kpi-sub">woningen</div></div>
          <div class="kpi-blok"><div class="kpi-label">In voorbereiding</div>
            <div class="kpi-waarde">{{ woningen.voorbereiding.toLocaleString('nl-NL') }}</div>
            <div class="kpi-sub">woningen</div></div>
          <div class="kpi-blok"><div class="kpi-label">Geblokkeerd</div>
            <div class="kpi-waarde" :class="{ neg: woningen.geblokkeerd > 0 }">{{ woningen.geblokkeerd.toLocaleString('nl-NL') }}</div>
            <div class="kpi-sub">woningen</div></div>
        </div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr><th scope="col">Project</th><th scope="col">Soort</th>
                <th scope="col" class="num">Woningen</th><th scope="col">Status</th><th scope="col">Toelichting</th></tr>
            </thead>
            <tbody>
              <tr v-for="p in data.projecten" :key="p.naam">
                <td><strong>{{ p.naam }}</strong></td>
                <td>{{ p.soort }}</td>
                <td class="num">{{ p.woningen != null ? p.woningen.toLocaleString('nl-NL') : '–' }}</td>
                <td><span class="badge" :class="STATUS_KLASSE[p.status]">{{ STATUS_LABEL[p.status] }}</span></td>
                <td class="sub-cel">{{ p.toelichting ?? '' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="waarschuwing">
          <strong>Handmatig bijgehouden.</strong> Deze lijst komt uit de eigen programmering en niet uit
          een open bron; hij is zo actueel als de laatste bewerking.
        </p>
      </div>

      <!-- De stikstofhefboom staat sinds 10-12-2026 alleen nog op Stikstof, het
           deel hiernaast: vier keer hetzelfde blok was drie keer te veel. -->
      <div v-if="data.kdw_ruimte" class="card blok">
        <div class="blok-kop">
          <h3>Ruimte tot de KDW
            <span class="eenheid">scenario {{ data.kdw_ruimte.scenario }}</span></h3>
          <label class="jaarkiezer">
            Zichtjaar
            <select v-model.number="ruimtejaar" class="keuze">
              <option v-for="j in ruimteJaren" :key="j" :value="j">{{ j }}</option>
            </select>
          </label>
        </div>
        <div class="staaf-legenda">
          <span v-for="b in bandLegenda" :key="b.klasse">
            <i class="segment" :class="b.stijl"></i>{{ b.klasse }}
          </span>
        </div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col">Gebied</th>
                <th scope="col" class="num">Geen overschrijding
                  <span class="kop-sub">classificatie van het RIVM</span></th>
                <th scope="col" class="num">Mediane marge
                  <span class="kop-sub">tegen de ruimere KDW van het afstandsveld</span></th>
                <th scope="col" class="verdeling-kop">Hoe ver boven de KDW?
                  <span class="kop-sub">verdeling van het areaal &middot; banden in mol boven de KDW</span></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="g in ruimteGebieden" :key="g.gebied">
                <td><strong>{{ g.gebied }}</strong>
                  <span class="sub">{{ g.receptoren.toLocaleString('nl-NL') }} receptoren</span></td>
                <td class="num" :class="g.aandeel_geen_overschrijding > 0 ? 'pos' : 'neg'">
                  {{ pct(g.aandeel_geen_overschrijding, 1) }}
                </td>
                <td class="num">{{ g.mediane_marge ? `${mol(g.mediane_marge)} mol` : '–' }}</td>
                <td class="verdeling-cel">
                  <div class="staaf" role="img"
                       :aria-label="alleBanden(g).map((b) => `${b.klasse}: ${pct(b.aandeel, 1)}`).join(', ')">
                    <span v-for="b in banden(g)" :key="b.klasse" class="segment" :class="b.stijl"
                          :style="{ width: `${b.aandeel * 100}%` }"
                          :title="`${b.klasse} mol boven de KDW: ${pct(b.aandeel, 1)} van het areaal`">
                      <template v-if="b.aandeel >= 0.14">{{ pct(b.aandeel) }}</template>
                    </span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="noot">
          <strong>Zo lees je de balk:</strong> elke balk is het stikstofgevoelige areaal van
          &eacute;&eacute;n gebied. Groen ligt onder de kritische depositiewaarde; de rode banden
          zeggen hoe v&eacute;r de depositie erboven zit, in stappen van 250 mol N/ha/jaar &mdash;
          hoe donkerder, hoe verder erboven en hoe groter de opgave om er weer onder te komen. De
          indeling in banden komt uit het RIVM-dashboard zelf. Beweeg over een deel voor het
          precieze percentage.
        </p>
        <p class="waarschuwing">
          <strong>Dit is ecologische marge, geen vergunbare ruimte.</strong> Het zegt waar de
          berekende depositie onder de kritische depositiewaarde blijft — niet wat er vergund kan
          worden. Daarvoor gelden de ecologische toets en het additionaliteitsvereiste per aanvraag,
          en dit is bovendien een <em>doorgerekend zichtjaar</em>: een beleidsaanname, geen stand van
          zaken.
        </p>
        <Toelichting v-if="grootsteAfwijking" kop="Waarom staat hier het strengste van twee cijfers?">
          <p>
            Deze kaartlaag van het RIVM rekent op twee plekken tegen een
            <strong>verschillende kritische depositiewaarde</strong>. Het veld met de afstand tot
            de KDW gebruikt één vaste waarde per rekenpunt. De klassenverdeling ernaast — de
            bandenschaal van "geen overschrijding" tot "meer dan 1000 mol" — gebruikt een
            <em>lagere</em>. Daardoor zijn er plekken waar de afstand zegt "eronder" terwijl de
            band een overschrijding aangeeft.
          </p>
          <p>
            Dat is nagerekend en niet aangenomen. Bij het Geuldal levert hetzelfde rekenpunt in
            2023 en in 2030 exact dezelfde KDW van 1.399 mol uit het afstandsveld — dus die waarde
            ligt vast per punt. De band die de bron voor datzelfde punt geeft, kan alleen kloppen
            bij een KDW tussen 1.088 en 1.211: minstens 188 mol strenger. Over de hele laag geldt
            dat voor vrijwel elk rekenpunt.
          </p>
          <p>
            De ruimere waarde hoort bij één habitattype, de strengere bij het
            <strong>gevoeligste type dat er voorkomt</strong>. Onder de Wet natuurbescherming telt
            dat gevoeligste type, en de depositiepagina van dit dashboard past diezelfde regel al
            toe: de laagste KDW wint. Daarom staat hier het aandeel uit de classificatie van de
            bron. Bij {{ grootsteAfwijking.gebied }} in {{ grootsteAfwijking.jaar }} scheelt dat
            {{ pct(Math.abs(grootsteAfwijking.controle!.verschil), 1) }} van het areaal:
            {{ pct(grootsteAfwijking.aandeel_geen_overschrijding, 1) }} tegenover
            {{ pct(grootsteAfwijking.controle!.aandeel_uit_marge, 1) }}.
          </p>
          <p>
            Het scheelt dus naar één kant, en het strengste cijfer is hier ook het veilige: bij de
            vraag "kunnen we hier nog bouwen" levert een overschatte marge een plan op dat later
            strandt. De ruimere waarde is niet weggegooid: die is per gebied bewaard. De
            <strong>mediane marge</strong> in de tabel komt er wél uit, en is dus tegen de ruimere
            KDW gerekend; dat staat in de kolomkop.
          </p>
        </Toelichting>
        <Cijferuitleg :duiding="data.kdw_ruimte.duiding" kop="Hoe is dit berekend?" />
      </div>

      <div v-if="refGebieden.length" class="card blok">
        <div class="blok-kop">
          <h3>Referentiedatum per gebied
            <span class="eenheid">het ijkpunt voor salderen</span></h3>
        </div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col">Gebied</th>
                <th scope="col">Beschermd onder</th>
                <th scope="col">Vogelrichtlijn</th>
                <th scope="col">Habitatrichtlijn</th>
                <th scope="col" class="num">N2000-nr</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="g in refGebieden" :key="g.naam">
                <td>
                  <strong>{{ g.naam }}</strong>
                  <span v-if="g.let_op" class="sub">{{ g.let_op }}</span>
                </td>
                <td>{{ g.regime === 'HR' ? 'Habitatrichtlijn'
                       : g.regime === 'VR' ? 'Vogelrichtlijn' : 'beide' }}</td>
                <td>{{ datumNL(g.datum_vr) }}</td>
                <td>{{ datumNL(g.datum_hr) }}</td>
                <td class="num sub-cel">{{ g.nummer }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="waarschuwing">
          <strong>Informerend, geen officiële status.</strong>
          {{ referentie?.metadata.let_op }}
        </p>
        <Toelichting kop="Waarom staat een datum uit 1986 op een stikstofpagina?">
          <p>
            Omdat hij het <strong>ijkpunt voor salderen</strong> is. In het model voor de
            provinciale beleidsregels is de referentiedatum bepalend voor de
            <em>referentiesituatie</em>: de toestand waarmee een nieuwe activiteit wordt
            vergeleken. Wat ná die datum is vergund hoort niet bij die situatie en telt dus niet
            mee als saldeerbron. Twee bedrijven met dezelfde vergunning kunnen daardoor een
            verschillende saldeerwaarde hebben, puur omdat ze bij een ander gebied liggen.
          </p>
          <p v-if="vrSpreiding">
            En dat scheelt hier flink. De {{ vrSpreiding.aantal }} Vogelrichtlijngebieden in deze
            tabel lopen uiteen van <strong>{{ vrSpreiding.vroegste }}</strong> tot
            <strong>{{ vrSpreiding.laatste }}</strong>, terwijl vrijwel alle
            Habitatrichtlijngebieden op 7 december 2004 staan — de dag dat ze op de lijst van
            gebieden van communautair belang kwamen. Dat is
            {{ vrSpreiding.laatste - vrSpreiding.vroegste }} jaar verschil in wat als bestaand
            recht geldt.
          </p>
          <p>
            Het <strong>regime</strong> in de tweede kolom verklaart bovendien waarom niet elk
            gebied even hard op stikstof stuurt. Een gebied dat alleen onder de Vogelrichtlijn
            valt is aangewezen voor vogelsoorten en heeft geen stikstofgevoelige habitattypen in
            dezelfde zin; de kritische depositiewaarde speelt daar niet op dezelfde manier als bij
            een Habitatrichtlijngebied.
          </p>
          <p>
            Wat deze tabel <em>niet</em> zegt: wat er op die datum feitelijk vergund was. Dat is
            de referentiesituatie zelf, en die staat in de vergunningdossiers — niet in een
            landelijke tabel. De datum is de haak, niet het antwoord.
          </p>
        </Toelichting>
      </div>

      <div v-if="bankGebieden.length" class="card blok">
        <div class="blok-kop">
          <h3>
            Stikstofbanken
            <span class="eenheid">
              per Natura 2000-gebied · mol N/ha/jaar · stand {{ data.bankruimte!.peildatum }}
            </span>
          </h3>
        </div>
        <p class="inleiding">
          De banken voeren hun saldi op stikstofgevoelige natuur, niet binnen gemeentegrenzen.
          Daarom staat hier per <strong>gebied</strong> wat er in welke bank zit — dat is de plek
          waar een vergunningaanvraag tegenaan loopt, en dezelfde eenheid als op Stikstof &amp;
          natuur.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col">Gebied</th>
                <th scope="col">Bank</th>
                <th scope="col" class="num">Plekken met ruimte</th>
                <th scope="col" class="num">Mediaan</th>
                <th scope="col" class="num">p90</th>
                <th scope="col" class="num">Hoogste</th>
                <th scope="col" class="num">Gereserveerd</th>
              </tr>
            </thead>
            <tbody>
              <template v-for="g in bankGebieden" :key="g.id">
                <tr v-for="(b, i) in g.banken" :key="g.id + b.naam">
                  <td>
                    <template v-if="i === 0"><strong>{{ g.naam }}</strong>
                      <span v-if="g.peildatum" class="sub">stand {{ g.peildatum }}</span></template>
                  </td>
                  <td>{{ b.naam }}</td>
                  <td class="num">
                    <template v-if="b.beschikbaar">
                      {{ b.beschikbaar.metRuimte.toLocaleString('nl-NL') }}
                      <span class="sub">van {{ b.beschikbaar.hexagonen.toLocaleString('nl-NL') }} hexagonen</span>
                    </template>
                    <template v-else>–</template>
                  </td>
                  <td class="num">{{ molRuimte(b.beschikbaar?.mediaan) }}</td>
                  <td class="num">{{ molRuimte(b.beschikbaar?.p90) }}</td>
                  <td class="num">{{ molRuimte(b.beschikbaar?.maximum) }}</td>
                  <td class="num">
                    <template v-if="b.gereserveerd?.metRuimte">
                      {{ b.gereserveerd.metRuimte.toLocaleString('nl-NL') }}
                      <span class="sub">plekken · tot {{ molRuimte(b.gereserveerd.maximum) }}</span>
                    </template>
                    <template v-else>–</template>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
        <p v-if="zonderRuimte.length" class="voetnoot">
          Geen enkele bank voert ruimte op
          <strong>{{ zonderRuimte.map((g) => g.naam).join(' en ') }}</strong>.
          Dat is gecontroleerd, niet overgeslagen.
        </p>
        <p class="waarschuwing">
          <strong>Er staat bewust geen totaal.</strong> Stikstofruimte is een hoeveelheid <em>per
          hectare per jaar</em>; die waarden over hexagonen optellen levert een getal met een eenheid
          die niet bestaat — en het leest als "zoveel ruimte hebben we". Wat je wél kunt zeggen staat
          hierboven: op hoeveel plekken er ruimte staat, en hoeveel dat per plek is.
        </p>
        <p class="waarschuwing">
          <strong>En beschikbaar is niet vergunbaar.</strong> Dit is de administratieve stand van het
          register. Of die ruimte daadwerkelijk kan worden uitgegeven, hangt af van de ecologische
          toets en het additionaliteitsvereiste bij de individuele aanvraag.
        </p>
      </div>

      <div v-if="pasmelders.length" class="card blok">
        <div class="blok-kop">
          <h3>PAS-melders <span class="eenheid">bedrijven zonder geldige vergunning sinds 2019</span></h3>
        </div>
        <div class="kpis">
          <div v-for="[sleutel, c] in pasmelders" :key="sleutel" class="kpi-blok">
            <div class="kpi-label">{{ sleutel }}</div>
            <div class="kpi-waarde">{{ c.waarde.toLocaleString('nl-NL') }}</div>
            <Cijferuitleg :duiding="c.duiding" />
          </div>
        </div>
        <Toelichting kop="Wat is er met de termijnen aan de hand?">
          <p>
            Het Programma Maatwerk PAS-melders kent harde data: ontbrekende gegevens uiterlijk
            <strong>1 oktober 2026</strong>, uitkomst van de verificatie door de provincie uiterlijk
            <strong>15 januari 2027</strong>, en een plan van aanpak voor legalisatie vóór
            <strong>1 maart 2028</strong>.<template v-if="profiel?.bestanden.beleid && heeftBeleidspagina"> Die staan ook op de pagina {{ profiel.programma.afk }} &amp; beleid.</template>
          </p>
          <p>
            De gemeente is hier geen bevoegd gezag, maar wel het eerste loket waar een ondernemer
            aanklopt. Het helpt om te weten dat de juridische ruimte voor legalisatie op dit moment
            beperkt is, juist door het additionaliteitsvereiste — dat is geen onwil van de provincie.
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
    <BronVermelding :sleutels="['aerius_ruimte', 'aerius_depositie', 'bij12_nda']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok-kop { display: flex; justify-content: space-between; align-items: center;
  gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.jaarkiezer { font-size: var(--letter-klein); color: var(--text-muted); display: flex; gap: 8px; align-items: center; }
.keuze { padding: 6px 8px; font-size: var(--letter-klein); color: var(--text); background: var(--surface2);
  border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 18px; margin-bottom: 16px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; font-variant-numeric: tabular-nums; }
.kpi-sub { font-size: var(--letter-klein); color: var(--text-muted); }
.tabel th, .tabel td { text-align: left; padding: 8px 10px;
  border-bottom: 1px solid color-mix(in srgb, var(--border) 50%, transparent); vertical-align: top; }
/* Alleen nowrap is hier eigen; de kapitalen komen uit de bodem in base.css.
   Deze kolomnamen komen ongefilterd uit de bron en zijn lang — afbreken
   maakt de koprij drie regels hoog. */
.tabel th { white-space: nowrap; }
/* Een tweede regel in de kolomkop: welk product het cijfer levert. Dat hoort
   bij het getal en niet alleen in de uitleg eronder — twee kolommen die uit
   verschillende velden komen moeten dat zelf zeggen. */
.kop-sub { display: block; text-transform: none; letter-spacing: 0; font-weight: 400;
  font-size: var(--letter-klein); margin-top: 2px; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.sub { display: block; font-size: var(--letter-klein); font-weight: 400; color: var(--text-muted); }
.sub-cel { color: var(--text-muted); max-width: 44ch; }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin-bottom: 12px; max-width: var(--maat); }
.voetnoot { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 10px; }
.badge-rood { background: color-mix(in srgb, var(--red) 18%, transparent); color: var(--red); }
/* De verdeling als gestapelde balk: één balk is het hele areaal, de delen
   tellen zichtbaar op tot 100%. Ordinale tint per band — groen is onder de
   KDW, daarna elke band een stap dieper rood. De mix blijft onder de 55%
   zodat het percentage erin leesbaar blijft met de gewone tekstkleur, in
   licht én donker; het label staat er alleen als het deel breed genoeg is,
   de zweeftekst heeft altijd het precieze cijfer. Tussen de delen zit 2px
   kaartkleur, zodat de grenzen ook zonder kleurzicht te zien zijn. */
.verdeling-cel { min-width: 220px; }
.staaf { display: flex; width: 100%; height: 20px; border-radius: var(--hoek-sm); overflow: hidden; }
.segment { display: flex; align-items: center; justify-content: center;
  font-size: var(--letter-klein); font-weight: 600; color: var(--text); min-width: 0; overflow: hidden; }
.segment + .segment { margin-left: 2px; }
.staaf-legenda { display: flex; gap: 14px; flex-wrap: wrap; font-size: var(--letter-klein);
  color: var(--text-muted); margin-bottom: 10px; }
.staaf-legenda span { display: flex; align-items: center; gap: 6px; }
.staaf-legenda i { width: 12px; height: 12px; border-radius: var(--hoek-xs); flex-shrink: 0; }
.noot { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 12px;
  max-width: var(--maat); }
.band-0 { background: color-mix(in srgb, var(--green) 38%, var(--surface)); }
.band-1 { background: color-mix(in srgb, var(--red) 14%, var(--surface)); }
.band-2 { background: color-mix(in srgb, var(--red) 25%, var(--surface)); }
.band-3 { background: color-mix(in srgb, var(--red) 36%, var(--surface)); }
.band-4 { background: color-mix(in srgb, var(--red) 46%, var(--surface)); }
.band-5 { background: color-mix(in srgb, var(--red) 55%, var(--surface)); }
.waarschuwing { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 12px; max-width: var(--maat); }
.waarschuwing strong { color: var(--orange); }
.pos { color: var(--green); }
.neg { color: var(--red); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
