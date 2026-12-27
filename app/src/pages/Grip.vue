<script setup lang="ts">
// Grip op de begroting: zag de organisatie de uiteindelijke afwijking zelf
// aankomen? Per programma per jaar drie meetpunten uit HETZELFDE jaarstuk —
// primitieve begroting (P), begroting na wijziging (NW) en realisatie (R).
// Dat de drie uit één document komen is de kern: alleen dan staan ze op
// dezelfde grondslag. Het KETEN-blok bevat daarom een eigen extractie en
// niet de cijfers uit BASE_FIN, waar de begrotingsjaren uit de
// begrotingsboeken komen en de rekeningjaren uit de jaarstukken.
//
// NW-P is precies wat de raad gedurende het jaar te horen kreeg (de optelsom
// van voorjaarsnota, najaarsnota en losse wijzigingen); R-NW is wat er ná het
// laatste bijstelmoment nog bij kwam.
//
// Saldoconventie: baten min lasten, dus positief = voordelig. Alle bedragen
// zijn VÓÓR bestemming: reservemutaties staan er bewust buiten, want alleen
// vóór bestemming zijn de drie kolommen vergelijkbaar. Het reserveblok
// onderaan laat zien hoeveel er met reserves is opgevangen.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, laadRapportages, type FinData, type Rapportages } from '@/lib/findata';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import { bedragK, bedragLeesbaar } from '@/lib/bedrag';
import Terugval from '@/components/Terugval.vue';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();


const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const rapportages = ref<Rapportages | null>(null);
const fout = ref('');
const jaar = ref('');
const basis = ref<'eigen' | 'alles'>('eigen');
const open = ref<Record<string, boolean>>({});

type Bedrag = { l: number; b: number };
type Kolom = Record<string, Bedrag>;
interface KetenJaar {
  prim: Kolom; nw: Kolom; rek: Kolom;
  resultaat: { prim: number; nw: number; rek: number };
  alleen_totaal?: boolean;
  let_op?: string;
}
interface KetenMeta {
  dekking: string; labels: Record<string, string>; bron: string; let_op?: string;
  /** Hoe de mutatielijsten van deze gemeente gelezen moeten worden. */
  rapportages_let_op?: string;
  /** false als de gemelde mutaties niet op dezelfde grondslag staan als de
   *  bijstelling uit de jaarstukken. Dan tonen we de posten wel, maar niet
   *  het verschil — dat zou een precisie suggereren die er niet is. */
  rapportages_vergelijkbaar?: boolean;
}

const keten = computed(() => (data.value?.fin.KETEN ?? {}) as Record<string, KetenJaar>);
const meta = computed(() => (data.value?.fin.KETEN_META ?? { dekking: '', labels: {}, bron: '' }) as KetenMeta);
const jaren = computed(() => Object.keys(keten.value).sort());
const heeftKeten = computed(() => jaren.value.length > 0);

const naamVan = (id: string) =>
  meta.value.labels?.[id]
  ?? data.value?.fin.PROGRAMMAS?.find((p) => p.id === id)?.naam
  ?? id;

const saldo = (k: Kolom, id: string) => k[id].b - k[id].l;

interface Regel {
  id: string; naam: string; dekking: boolean;
  p: number; nw: number; r: number;
  bijstelling: number; nagekomen: number; afwijking: number;
  raak: number; gemist: number; ruis: number;
  oordeel: 'raak' | 'gemist' | 'opgelopen' | 'teruim' | 'klein';
}

function regelsVoor(j: string): Regel[] {
  const kj = keten.value[j];
  if (!kj) return [];
  return Object.keys(kj.prim).map((id) => {
    const p = saldo(kj.prim, id);
    const nw = saldo(kj.nw, id);
    const r = saldo(kj.rek, id);
    const bijstelling = nw - p;
    const nagekomen = r - nw;
    const afwijking = r - p;
    // Elke euro afwijking valt in precies één emmer. "Raak" is het deel van
    // de bijstelling dat ook echt nodig bleek: alleen als de bijstelling
    // dezelfde kant op wees als de uiteindelijke afwijking telt hij mee, en
    // nooit voor meer dan die afwijking groot was.
    const zelfdeKant = bijstelling !== 0 && afwijking !== 0
      && Math.sign(bijstelling) === Math.sign(afwijking);
    const raak = zelfdeKant ? Math.min(Math.abs(bijstelling), Math.abs(afwijking)) : 0;

    // Drempel: €100k, met een bodem van 1% van de programmaomvang zodat een
    // klein programma niet bij elke rimpeling kleurt en een groot programma
    // niet standaard groen blijft.
    const drempel = Math.max(100, kj.prim[id].l * 0.01);
    let oordeel: Regel['oordeel'] = 'klein';
    if (Math.abs(afwijking) >= drempel || Math.abs(nagekomen) >= drempel) {
      if (Math.abs(nagekomen) < drempel) oordeel = 'raak';
      // Een bijstelling die onder de drempel blijft, of die in het niet valt
      // bij wat er daarna nog kwam, telt niet als signaal: dan is de afwijking
      // in de kern pas bij de jaarrekening in beeld gekomen.
      else if (Math.abs(bijstelling) < drempel || Math.abs(nagekomen) > 2 * Math.abs(bijstelling))
        oordeel = 'gemist';
      else oordeel = Math.sign(nagekomen) === Math.sign(bijstelling) ? 'opgelopen' : 'teruim';
    }
    return {
      id, naam: naamVan(id), dekking: id === meta.value.dekking,
      p, nw, r, bijstelling, nagekomen, afwijking,
      raak, gemist: Math.abs(afwijking) - raak, ruis: Math.abs(bijstelling) - raak,
      oordeel,
    };
  });
}

const meetelt = (r: Regel) => basis.value === 'alles' || !r.dekking;

interface Score {
  jaar: string; afwijking: number; gezien: number | null;
  gemist: number; ruis: number; bijstelling: number; nagekomen: number;
  bruikbaar: boolean;
}
const scores = computed<Score[]>(() => jaren.value.map((j) => {
  // Jaren waarvoor de bron alleen kolomtotalen geeft bevatten de algemene
  // dekkingsmiddelen onlosmakelijk in dat totaal. Op de basis "eigen
  // programma's" staan ze dus niet naast de andere jaren; dan tonen we ze
  // wel, maar zonder score, in plaats van een getal te suggereren dat op een
  // andere grondslag staat.
  const bruikbaar = !(keten.value[j]?.alleen_totaal && basis.value === 'eigen');
  const rr = bruikbaar ? regelsVoor(j).filter(meetelt) : [];
  const afwijking = rr.reduce((s, x) => s + Math.abs(x.afwijking), 0);
  const raak = rr.reduce((s, x) => s + x.raak, 0);
  return {
    jaar: j,
    afwijking,
    gezien: bruikbaar && afwijking > 0 ? raak / afwijking : null,
    gemist: rr.reduce((s, x) => s + x.gemist, 0),
    ruis: rr.reduce((s, x) => s + x.ruis, 0),
    bijstelling: rr.reduce((s, x) => s + x.bijstelling, 0),
    nagekomen: rr.reduce((s, x) => s + x.nagekomen, 0),
    bruikbaar,
  };
}));

const regels = computed(() => {
  if (!jaar.value) return [];
  // Rijen die in alle drie de kolommen nul zijn (zoals een Vpb-post die dat
  // jaar niet speelde) zeggen niets; die laten we weg uit de tabel. Ze tellen
  // ook nergens in mee, dus de totalen veranderen er niet door.
  return regelsVoor(jaar.value)
    .filter((r) => r.p !== 0 || r.nw !== 0 || r.r !== 0)
    .sort((a, b) => Math.abs(b.afwijking) - Math.abs(a.afwijking));
});
const jaarPartieel = computed(() => !!keten.value[jaar.value]?.alleen_totaal);
const jaarLetOp = computed(() => keten.value[jaar.value]?.let_op ?? '');

// ── Laag 3: wat is er tijdens het jaar gemeld, en waar liep het langs?
// De rapportagemomenten van het gekozen jaar, in volgorde.
const VOLGORDE = ['voorjaar', 'najaar'];
const momenten = computed(() => {
  const j = rapportages.value?.[jaar.value];
  if (!j) return [];
  return VOLGORDE.filter((m) => j[m]).map((m) => ({ moment: m, ...j[m] }));
});

/** Wat er voor dit programma in de rapportages van dit jaar is gemeld.
 *  Posten van nul zijn budgettair neutrale mutaties (lasten en baten even
 *  groot). Ze horen bij het verhaal maar niet in de lijst; we tellen ze en
 *  noemen alleen het aantal. */
function gemeldVoor(id: string) {
  const uit = momenten.value
    .map((r) => {
      const b = r.programmas[id] ?? { mutatie: 0, reserve: 0, posten: [] };
      const posten = b.posten.filter((p) => p.bedrag !== 0);
      return {
        moment: r.moment, titel: r.titel, mutatie: b.mutatie, reserve: b.reserve,
        posten: [...posten].sort((a, c) => Math.abs(c.bedrag) - Math.abs(a.bedrag)),
        reserveposten: b.reserveposten ?? [],
        neutraal: b.posten.length - posten.length,
      };
    })
    .filter((r) => r.mutatie !== 0 || r.posten.length || r.reserveposten.length);
  return { regels: uit, totaal: uit.reduce((s, r) => s + r.mutatie, 0) };
}

/** Per programma: bijstelling, wat daarvan via een rapportage liep, en de rest.
 *  Dat residu is geen restpost maar een bevinding op zich: die bijstellingen
 *  liepen via losse raadsbesluiten en circulaires, buiten een integraal
 *  rapportagedebat om. */
const detail = computed(() => {
  const uit: Record<string, { gemeld: number; residu: number; regels: ReturnType<typeof gemeldVoor>['regels'] }> = {};
  for (const r of regels.value) {
    const g = gemeldVoor(r.id);
    uit[r.id] = { gemeld: g.totaal, residu: r.bijstelling - g.totaal, regels: g.regels };
  }
  return uit;
});

const heeftRapportages = computed(() => momenten.value.length > 0);
const vergelijkbaar = computed(() => meta.value.rapportages_vergelijkbaar !== false);
const jaarTotalen = computed(() => {
  const bij = regels.value.reduce((s, r) => s + r.bijstelling, 0);
  const gem = regels.value.reduce((s, r) => s + (detail.value[r.id]?.gemeld ?? 0), 0);
  return { bijstelling: bij, gemeld: gem, residu: bij - gem };
});

// Reservebrug: het verschil tussen het saldo vóór bestemming en het resultaat
// dat de gemeente zelf rapporteert (ná bestemming) is per definitie de netto
// reservemutatie. Zonder dit blok leest een negatief saldo als een tekort,
// terwijl het opgevangen kan zijn uit een reserve.
interface Brug { jaar: string; voor: number; na: number; reserve: number }
// Bij gemeenten die reservemutaties ín de programmacijfers boeken (Bunnik:
// alles onder Algemene dekkingsmiddelen) is "voor" al ná bestemming en is het
// verschil met het resultaat een restpost, géén reservemutatie. De brug zou
// daar een getal tonen dat niet bestaat.
const reservesInProgrammas = computed(() => !!(meta.value as any)?.reserves_in_programmas);
const brug = computed<Brug[]>(() => jaren.value.map((j) => {
  const kj = keten.value[j];
  const voor = Object.keys(kj.rek).reduce((s, id) => s + saldo(kj.rek, id), 0);
  return { jaar: j, voor, na: kj.resultaat.rek, reserve: kj.resultaat.rek - voor };
}));

const OORDEEL = {
  raak: { label: 'Raak', uitleg: 'de realisatie landt dicht bij de bijgestelde begroting' },
  gemist: { label: 'Niet gezien', uitleg: 'er is nauwelijks bijgesteld; de afwijking kwam pas bij de jaarrekening in beeld' },
  opgelopen: { label: 'Verder opgelopen', uitleg: 'er is bijgesteld, maar de afwijking groeide daarna dóór in dezelfde richting' },
  teruim: { label: 'Te ruim bijgesteld', uitleg: 'er is bijgesteld, maar achteraf bleek dat niet nodig' },
  klein: { label: 'Binnen marge', uitleg: 'de afwijking blijft onder de drempel voor dit programma' },
} as const;

// Afwijkingen dragen een expliciete plus (richting is hier de boodschap),
// en sinds de bedrag-lib ook het euroteken en de k die overal elders staan.
const fmt = (v: number | null | undefined) => bedragK(v, { plus: true });
const fmtAbs = (v: number) => Math.round(v).toLocaleString('nl-NL');
// Het antwoord bovenaan: het laatste jaar met
// een score, in één zin, vóór de tabel.
const laatsteScore = computed(() => [...scores.value].reverse().find((s) => s.bruikbaar && s.gezien != null) ?? null);
const fmtPct = (v: number | null) => (v == null ? '–' : Math.round(v * 100) + '%');

// ── Grafiek: per jaar wat er tijdens het jaar is bijgesteld en wat er daarna
// nog bij kwam. Gestapeld tellen ze op tot de totale afwijking.
const canvas = ref<HTMLCanvasElement>();
const kleur = (n: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(n).trim();

function teken() {
  wis();
  const reeks = scores.value.filter((s) => s.bruikbaar);
  if (!canvas.value || !reeks.length) return;
  maak(canvas.value, {
    type: 'bar',
    data: {
      labels: reeks.map((s) => s.jaar),
      datasets: [
        // De tweede balk staat op --orange; --serie-1 is het enige slot dat daar
        // op afstand van blijft zonder zelf een oranje of rode toon te hebben.
        { label: 'Bijgesteld tijdens het jaar', data: reeks.map((s) => s.bijstelling),
          backgroundColor: kleur('--serie-1') + 'cc' },
        { label: 'Nagekomen na de laatste bijstelling', data: reeks.map((s) => s.nagekomen),
          backgroundColor: kleur('--orange') + 'cc' },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { position: 'bottom' },
        tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${fmt(Number(c.raw))}` } },
      },
      scales: {
        x: { stacked: true },
        y: { stacked: true, ticks: { callback: (v) => Number(v).toLocaleString('nl-NL') } },
      },
    },
  });
}
watch([scores, basis], () => requestAnimationFrame(teken));

async function laad() {
  if (!gemeente.actief) return;
  fout.value = ''; data.value = null; rapportages.value = null; open.value = {};
  try {
    const slug = gemeente.actief;
    // De rapportages zijn optioneel: ontbreken ze, dan blijft de pagina werken
    // zonder de mutatiedetails.
    const [fin, rap] = await Promise.all([
      laadFinData(slug),
      laadRapportages(slug).catch(() => null),
    ]);
    data.value = fin;
    rapportages.value = rap;
    jaar.value = jaren.value.at(-1) ?? '';
    requestAnimationFrame(teken);
  } catch { fout.value = 'De cijfers konden niet worden geladen.'; }
}
watch(() => gemeente.actief, laad, { immediate: true });
watch(jaar, () => { open.value = {}; });
</script>

<template>
  <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>
  <div v-else-if="data">
    <h1 class="section-title">Grip op de begroting — {{ data.manifest.naam }}</h1>
    <p class="section-sub">
      Zag de organisatie de uiteindelijke afwijking zelf aankomen? · × €1.000 · baten min lasten, dus positief = voordelig
    </p>

    <PaginaUitleg>
      Deze pagina legt per jaar drie meetpunten naast elkaar: de <strong>primitieve begroting</strong>
      zoals de raad die vaststelde, de <strong>begroting na wijziging</strong> aan het eind van het jaar,
      en de <strong>realisatie</strong> uit de jaarrekening. Het verschil tussen de eerste twee is wat de
      raad gedurende het jaar te horen kreeg; het verschil tussen de laatste twee is wat er ná het
      laatste bijstelmoment nog bij kwam. Alle drie komen per jaar uit hetzelfde jaarstuk, want alleen
      dan staan ze op dezelfde grondslag — en alle drie staan vóór bestemming, dus zonder
      reservemutaties. Klap een programma uit om te zien welke posten de bijstelling vormden en wat de
      gemeente er zelf over schreef. Let op: dit is geen oordeel over goed of slecht bestuur, maar over
      de vraag of de organisatie haar eigen jaar zag aankomen.
    </PaginaUitleg>

    <div v-if="!heeftKeten" class="card">
      <span class="badge badge-orange">Nog niet te berekenen</span>
      <p class="tekst">
        Hiervoor zijn drie meetpunten uit hetzelfde jaarstuk nodig: de primitieve begroting, de begroting
        na wijziging en de realisatie. Voor {{ data.manifest.naam }} zijn die nog niet uitgelezen.
      </p>
    </div>

    <template v-else>
      <div class="card blok">
        <div class="blok-kop">
          <h3>Signalering per jaar
            <span class="eenheid">welk deel van de uiteindelijke afwijking bij de laatste begrotingswijziging al bekend was · × €1.000</span>
          </h3>
          <div class="schakel" role="group" aria-label="Rekenbasis">
            <button type="button" :class="{ aan: basis === 'eigen' }" @click="basis = 'eigen'">Eigen programma's</button>
            <button type="button" :class="{ aan: basis === 'alles' }" @click="basis = 'alles'">Inclusief dekkingsmiddelen</button>
          </div>
        </div>
        <p v-if="laatsteScore" class="kernzin">
          In {{ laatsteScore.jaar }} was {{ fmtPct(laatsteScore.gezien) }} van de afwijking al bekend bij de laatste
          begrotingswijziging; {{ bedragLeesbaar(laatsteScore.gemist) }} kwam pas bij de jaarrekening in beeld.
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr><th scope="col">Jaar</th><th scope="col" class="num">Totale afwijking</th><th scope="col" class="num">Gezien</th>
                  <th scope="col" class="num">Niet gezien</th><th scope="col" class="num">Ruis</th></tr>
            </thead>
            <tbody>
              <tr v-for="s in scores" :key="s.jaar" :class="{ leeg: !s.bruikbaar }">
                <td>{{ s.jaar }}</td>
                <template v-if="s.bruikbaar">
                  <td class="num">{{ fmtAbs(s.afwijking) }}</td>
                  <td class="num sterk" :class="s.gezien == null ? '' : s.gezien >= 0.7 ? 'pos' : s.gezien >= 0.4 ? 'mid' : 'neg'">
                    {{ fmtPct(s.gezien) }}
                  </td>
                  <td class="num">{{ fmtAbs(s.gemist) }}</td>
                  <td class="num">{{ fmtAbs(s.ruis) }}</td>
                </template>
                <td v-else colspan="4" class="uitleg-cel">
                  De bron geeft voor dit jaar alleen kolomtotalen, inclusief de algemene
                  dekkingsmiddelen. Kies “Inclusief dekkingsmiddelen” om dit jaar mee te nemen.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <dl class="punten">
          <div>
            <dt>Gezien</dt>
            <dd>Het deel van de afwijking dat al in de bijgestelde begroting stond, en dezelfde kant op wees.</dd>
          </div>
          <div>
            <dt>Niet gezien</dt>
            <dd>Wat pas bij de jaarrekening zichtbaar werd. Dit is het bedrag waarover de raad tijdens het jaar niets hoorde.</dd>
          </div>
          <div>
            <dt>Ruis</dt>
            <dd>Bijgesteld zonder dat het nodig bleek, of de verkeerde kant op. Een hoge score met veel ruis betekent: wél gesignaleerd, maar te grof.</dd>
          </div>
        </dl>
        <div class="duiding">
          <p>
            Twee getallen die los van elkaar gelezen moeten worden. Een gemeente kan hoog scoren op
            <em>gezien</em> en tegelijk veel <em>ruis</em> hebben; dat zijn verschillende gesprekken met de
            organisatie. Kijk naar het patroon over meerdere jaren — één jaar kan een incident zijn.
          </p>
          <p>
            De algemene dekkingsmiddelen staan standaard buiten de score. Een gemeente die de
            septembercirculaire netjes verwerkt scoort daarop vanzelf hoog, terwijl dat niets zegt over de
            beheersing van de eigen programma's. Zet de schakelaar om voor het complete beeld.
          </p>
        </div>
      </div>

      <div class="card blok">
        <div class="blok-kop">
          <h3>Wanneer kwam het in beeld?
            <span class="eenheid">
              gestapeld tellen beide op tot de totale afwijking · × €1.000{{
                basis === 'eigen' ? ' · zonder algemene dekkingsmiddelen' : ' · inclusief algemene dekkingsmiddelen' }}
            </span>
          </h3>
        </div>
        <div class="grafiek"><canvas ref="canvas"></canvas></div>
        <p class="tekst">
          Blauw is wat de raad tijdens het jaar te horen kreeg, oranje wat er ná het laatste
          bijstelmoment nog bij kwam. Hoe kleiner de oranje staaf, hoe beter de organisatie zicht had op
          het eigen jaar.
        </p>
      </div>

      <div class="card blok">
        <div class="blok-kop">
          <h3>Per programma</h3>
          <label class="veldlabel">Jaar
            <select v-model="jaar" class="keuze">
              <option v-for="j in jaren" :key="j" :value="j">{{ j }}</option>
            </select>
          </label>
        </div>
        <p v-if="jaarPartieel" class="tekst waarschuwing">
          De jaarstukken {{ jaar }} kennen nog niet de huidige programma-indeling. Uit dit document zijn
          alleen de kolomtotalen te halen, dus er is voor dit jaar geen uitsplitsing per programma.
        </p>
        <p v-if="jaarLetOp" class="tekst waarschuwing">{{ jaarLetOp }}</p>
        <p v-if="heeftRapportages" class="tekst rapportageregel">
          In {{ jaar }} {{ momenten.length === 1 ? 'verscheen' : 'verschenen' }}
          <template v-for="(m, i) in momenten" :key="m.moment"
            >{{ i ? (i === momenten.length - 1 ? ' en ' : ', ') : '' }}de {{ m.titel.toLowerCase() }}</template>.
          {{ momenten.length === 1 ? 'Die meldt' : 'Samen melden die' }} {{ fmt(jaarTotalen.gemeld) }}<template
            v-if="vergelijkbaar">, terwijl de begroting per saldo
            {{ fmt(jaarTotalen.bijstelling) }} is bijgesteld. Het verschil van
            {{ fmt(jaarTotalen.residu) }} liep via losse raadsbesluiten en circulaires, dus buiten een
            integraal rapportagedebat om</template>.
          Klap een programma uit voor de drie meetpunten, de posten en de toelichting.
        </p>
        <p v-else class="tekst rapportageregel">
          Klap een programma uit voor de drie meetpunten: primitief, na wijziging en realisatie.
        </p>
        <p v-if="heeftRapportages && meta.rapportages_let_op" class="tekst waarschuwing rapportageregel">
          {{ meta.rapportages_let_op }}
        </p>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <!-- Vier kolommen: wat er tijdens het jaar is
                   bijgesteld, wat er daarna nog bij kwam, en het oordeel. De drie
                   meetpunten waar die twee uit volgen staan in de uitklapregel. -->
              <tr><th scope="col">Programma</th><th scope="col" class="num">Bijgesteld</th>
                  <th scope="col" class="num">Nagekomen</th><th scope="col">Oordeel</th></tr>
            </thead>
            <tbody>
              <template v-for="r in regels" :key="r.id">
                <tr :class="{ dekking: r.dekking && basis === 'eigen' }">
                  <td>
                    <button type="button" class="klap"
                            :aria-expanded="!!open[r.id]" @click="open[r.id] = !open[r.id]">
                      <span class="pijl" :class="{ uit: open[r.id] }">›</span>{{ r.naam }}
                    </button>
                  </td>
                  <td class="num">{{ fmt(r.bijstelling) }}</td>
                  <td class="num sterk">{{ fmt(r.nagekomen) }}</td>
                  <td>
                    <span v-if="r.dekking && basis === 'eigen'" class="chip chip-uit" title="Telt niet mee in de score">buiten de score</span>
                    <span v-else class="chip" :class="'chip-' + r.oordeel" :title="OORDEEL[r.oordeel].uitleg">
                      {{ OORDEEL[r.oordeel].label }}
                    </span>
                  </td>
                </tr>
                <tr v-if="open[r.id]" class="detailrij">
                  <td colspan="4">
                    <dl class="stats">
                      <div><dt>Primitief</dt><dd>{{ fmt(r.p) }}</dd></div>
                      <div><dt>Na wijziging</dt><dd>{{ fmt(r.nw) }}</dd></div>
                      <div><dt>Realisatie</dt><dd>{{ fmt(r.r) }}</dd></div>
                      <template v-if="heeftRapportages && vergelijkbaar">
                        <div><dt>Gemeld in rapportages</dt><dd>{{ fmt(detail[r.id].gemeld) }}</dd></div>
                        <div><dt>Buiten rapportage om</dt><dd>{{ fmt(detail[r.id].residu) }}</dd></div>
                      </template>
                    </dl>
                    <template v-if="heeftRapportages">
                      <div v-if="!detail[r.id].regels.length" class="geenposten">
                        De rapportages van {{ jaar }} melden voor dit programma geen mutaties.
                      </div>
                      <div v-for="rg in detail[r.id].regels" :key="rg.moment" class="moment">
                        <h4>{{ rg.titel }} <span class="momentsom">{{ fmt(rg.mutatie) }}</span></h4>
                        <ul class="posten">
                          <li v-for="(p, i) in rg.posten" :key="i">
                            <span class="postbedrag" :class="p.bedrag >= 0 ? 'pos' : 'neg'">{{ fmt(p.bedrag) }}</span>
                            <span class="postnaam">
                              {{ p.naam }}
                              <span v-if="p.deel" class="deelcode">{{ p.deel }}</span>
                              <span v-if="p.soort" class="soort">{{ p.soort }}</span>
                            </span>
                            <span v-if="p.toelichting" class="posttoelichting">{{ p.toelichting }}</span>
                          </li>
                        </ul>
                        <p v-if="rg.neutraal" class="reserveregel">
                          Daarnaast {{ rg.neutraal }} budgettair neutrale
                          {{ rg.neutraal === 1 ? 'mutatie' : 'mutaties' }}, waarbij de lasten en de
                          baten even veel opschuiven — meestal een rijksuitkering met een even groot
                          uitgavenbudget. Die raken het saldo niet.
                        </p>
                        <template v-if="rg.reserve || rg.reserveposten.length">
                          <p class="reserveregel">
                            Daarnaast per saldo {{ fmt(rg.reserve) }} aan reservemutaties. Die staan
                            buiten de bedragen hierboven, want de analyse rekent vóór bestemming.
                          </p>
                          <ul v-if="rg.reserveposten.length" class="posten reserve">
                            <li v-for="(p, i) in rg.reserveposten" :key="'r' + i">
                              <span class="postbedrag" :class="p.bedrag >= 0 ? 'pos' : 'neg'">{{ fmt(p.bedrag) }}</span>
                              <span class="postnaam">{{ p.naam }}</span>
                              <span v-if="p.toelichting" class="posttoelichting">{{ p.toelichting }}</span>
                            </li>
                          </ul>
                        </template>
                      </div>
                    </template>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
        <dl class="punten vier">
          <div v-for="(o, k) in OORDEEL" :key="k">
            <dt>{{ o.label }}</dt>
            <dd>{{ o.uitleg }}</dd>
          </div>
        </dl>
      </div>

      <div v-if="reservesInProgrammas" class="card blok">
        <div class="blok-kop"><h3>Wat is er met reserves opgevangen?</h3></div>
        <p class="tekst">
          Voor deze gemeente is dat niet als aparte regel te tonen: de reservemutaties zitten al
          ín de programmacijfers (onder Algemene dekkingsmiddelen). Het saldo hierboven is daarmee
          ná bestemming, en een aparte reservebrug zou een getal tonen dat geen reservemutatie is.
        </p>
      </div>

      <div v-else class="card blok">
        <div class="blok-kop">
          <h3>Wat is er met reserves opgevangen?
            <span class="eenheid">realisatie · × €1.000</span>
          </h3>
        </div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr><th scope="col">Jaar</th><th scope="col" class="num">Saldo vóór bestemming</th>
                  <th scope="col" class="num">Netto reservemutatie</th><th scope="col" class="num">Gerapporteerd resultaat</th></tr>
            </thead>
            <tbody>
              <tr v-for="b in brug" :key="b.jaar">
                <td>{{ b.jaar }}</td>
                <td class="num">{{ fmt(b.voor) }}</td>
                <td class="num">{{ fmt(b.reserve) }}</td>
                <td class="num sterk">{{ fmt(b.na) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="tekst waarschuwing">
          De analyse hierboven staat op het niveau vóór bestemming, want alleen daar zijn de drie kolommen
          vergelijkbaar. Een gemeente die een tegenvaller opvangt uit een reserve laat daar dus tóch een
          afwijking zien. Dat is inhoudelijk juist — de tegenvaller wás er — maar lees een negatief saldo
          vóór bestemming niet als een tekort. Deze tabel laat zien hoeveel er met reserves is gedekt.
        </p>
      </div>

      <p v-if="meta.let_op" class="tekst waarschuwing bronletop">{{ meta.let_op }}</p>
      <p class="bronregel">
        Bron: {{ meta.bron }}. Alle drie de kolommen komen per jaar uit hetzelfde document, zodat ze op
        dezelfde grondslag staan.
      </p>
    </template>
  </div>
  <p v-else class="tekst">Laden…</p>
</template>

<style scoped>
.kernzin { font-size: var(--letter-basis); line-height: var(--regel-ruim); margin: 0 0 4px; text-wrap: pretty; }
.blok { margin-bottom: 16px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); font-weight: 400; color: var(--text-muted); margin-left: 8px; }
.grafiek { height: 300px; }
.tabel .sterk { font-weight: 600; }
.tabel tr.dekking td { color: var(--text-muted); }
.tabel tr.leeg td { color: var(--text-muted); }
.klap { display: inline-flex; align-items: baseline; gap: 6px; padding: 0; font: inherit;
  color: inherit; background: none; border: 0; cursor: pointer; text-align: left; }
/* --accent-light en niet --accent: --accent ligt sinds de neutrale ladder net
   ondér --text in het donkere thema en net erboven in het lichte, dus die hover
   dempte de tekst juist. --accent-light is in beide thema's het uiterste einde
   van de ladder, dus de regel licht op zoals bedoeld. */
.klap:hover { color: var(--accent-light); }
.pijl { display: inline-block; color: var(--text-muted); transition: transform 0.12s ease; }
.pijl.uit { transform: rotate(90deg); }
.detailrij > td { background: var(--surface2); padding: 12px 14px 14px; }
.stats { display: flex; flex-wrap: wrap; gap: 4px 28px; margin: 0 0 12px; }
.stats dt { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em;
  color: var(--text-muted); font-weight: 600; margin-bottom: 2px; }
.stats dd { margin: 0; font-size: var(--letter-gewoon); font-variant-numeric: tabular-nums; }
.geenposten { font-size: var(--letter-gewoon); color: var(--text-muted); }
.moment + .moment { margin-top: 12px; }
.moment h4 { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em;
  color: var(--text-muted); font-weight: 600; margin: 0 0 6px; }
.momentsom { font-variant-numeric: tabular-nums; letter-spacing: 0; text-transform: none; }
.posten { list-style: none; margin: 0; padding: 0; }
.posten li { display: grid; grid-template-columns: 5.5em 1fr; gap: 2px 12px;
  padding: 5px 0; border-top: 1px solid var(--border); font-size: var(--letter-gewoon); }
.postbedrag { text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; }
.postnaam { line-height: var(--regel-strak); }
.posttoelichting { grid-column: 2; color: var(--text-muted); text-wrap: pretty; }
.deelcode { margin-left: 6px; font-size: var(--letter-klein); color: var(--text-muted);
  font-variant-numeric: tabular-nums; }
.soort { margin-left: 6px; font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em;
  color: var(--text-muted); }
.reserveregel { margin: 8px 0 0; font-size: var(--letter-klein); color: var(--text-muted); }
.rapportageregel { margin-top: 0; margin-bottom: 12px; }
.uitleg-cel { font-size: var(--letter-klein); color: var(--text-muted); text-wrap: pretty; }
.pos { color: var(--green); }
.mid { color: var(--orange); }
.neg { color: var(--red); }
/* Geen overflow: hidden meer. Dat knipte de focusring van de knop erbinnen af,
   waardoor de toetsenbordpositie in deze schakelaar onzichtbaar was; de ronding
   staat daarom op de buitenste knoppen zelf. */
.schakel { display: inline-flex; border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.schakel button { padding: 5px 11px; font-size: var(--letter-klein); color: var(--text-muted);
  background: var(--surface2); border: 0; cursor: pointer; }
.schakel button:first-child { border-radius: var(--hoek-sm) 0 0 var(--hoek-sm); }
.schakel button:last-child { border-radius: 0 var(--hoek-sm) var(--hoek-sm) 0; }
.schakel button + button { border-left: 1px solid var(--border); }
.schakel button.aan { background: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.chip { display: inline-block; padding: 2px 8px; border-radius: var(--hoek-sm); font-size: var(--letter-klein); font-weight: 600; white-space: nowrap; }
.chip-raak { background: color-mix(in srgb, var(--green) 18%, transparent); color: var(--green); }
.chip-gemist { background: color-mix(in srgb, var(--red) 18%, transparent); color: var(--red); }
.chip-opgelopen { background: color-mix(in srgb, var(--red) 18%, transparent); color: var(--red); }
.chip-teruim { background: color-mix(in srgb, var(--orange) 18%, transparent); color: var(--orange); }
.chip-klein { background: var(--surface2); color: var(--text-muted); font-weight: 400; }
.chip-uit { background: var(--surface2); color: var(--text-muted); font-weight: 400; }
.keuze { padding: 5px 9px; font-size: var(--letter-gewoon); color: var(--text); background: var(--surface2);
  border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.veldlabel { display: flex; gap: 6px; align-items: center; font-size: var(--letter-klein); color: var(--text-muted); }
.punten { display: grid; grid-template-columns: 1fr; gap: 4px 32px; margin-top: 16px; }
@media (min-width: 760px) { .punten { grid-template-columns: repeat(3, 1fr); } }
@media (min-width: 760px) { .punten.vier { grid-template-columns: repeat(5, 1fr); } }
.punten > div { padding: 8px 0; border-top: 1px solid var(--border); }
.punten dt { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); font-weight: 600; margin-bottom: 3px; }
.punten dd { margin: 0; font-size: var(--letter-gewoon); }
.tekst { color: var(--text-muted); font-size: var(--letter-gewoon); line-height: var(--regel-ruim); margin-top: 14px; text-wrap: pretty; }
/* Twee leesaanwijzingen naast elkaar: los onder elkaar laten ze de halve
   kaartbreedte leeg, wat als een gat leest in plaats van als opmaak. */
.duiding { display: grid; grid-template-columns: 1fr; gap: 14px 32px; margin-top: 16px; }
@media (min-width: 760px) { .duiding { grid-template-columns: 1fr 1fr; } }
.duiding p { margin: 0; color: var(--text-muted); font-size: var(--letter-gewoon); line-height: var(--regel-ruim); text-wrap: pretty; }
.waarschuwing { border-left: 2px solid var(--orange); padding: 2px 0 2px 12px; }
.bronletop { margin: 0 2px 10px; }
.bronregel { color: var(--text-muted); font-size: var(--letter-klein); margin: 4px 2px 20px; }
</style>
