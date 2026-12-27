<script setup lang="ts">
// Indicatorkiezer + tijdreeks + standentabel voor de datasets die per gebied
// een reeks per jaar leveren (landbouw, water en bodem).
//
// Bewust één component en niet twee bijna gelijke pagina's: die duplicatie
// heeft in deze repo al eerder gekost (de laadGlobal-helper staat in vijf
// bestanden en is daar uit elkaar gaan lopen). De pagina's houden hun eigen
// uitleg en hun eigen extra blokken; alleen dit stuk is gedeeld.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { pct, type IndicatorData } from '@/lib/stikstof';
import Cijferuitleg from '@/components/Cijferuitleg.vue';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();


const props = defineProps<{
  data: IndicatorData;
  /** Het gebied dat als hoofdreeks wordt getekend (meestal de gemeenteslug). */
  hoofdgebied: string;
}>();

const canvas = ref<HTMLCanvasElement>();

const indicatoren = computed(() => props.data.metadata.indicatoren);
const sleutels = computed(() => Object.keys(indicatoren.value));
const gekozen = ref('');

// Bij het eerste binnenkomen én bij een dataset-wissel een geldige keuze
// afdwingen; een indicator die niet meer bestaat levert anders een lege
// grafiek zonder melding.
watch(sleutels, (s) => { if (!s.includes(gekozen.value)) gekozen.value = s[0] ?? ''; }, { immediate: true });

const perCategorie = computed(() => {
  const groepen = new Map<string, Array<{ sleutel: string; label: string }>>();
  for (const [sleutel, i] of Object.entries(indicatoren.value)) {
    if (!groepen.has(i.categorie)) groepen.set(i.categorie, []);
    groepen.get(i.categorie)!.push({ sleutel, label: i.label });
  }
  return [...groepen.entries()];
});

const indicator = computed(() => indicatoren.value[gekozen.value] ?? null);

// Nederland telt anderhalf miljoen melkkoeien, Woudenberg drieduizend. Op één
// absolute as drukt de landelijke reeks alle gemeenten tot een platte lijn
// onderin — de grafiek wordt dan onleesbaar precies voor wie hem nodig heeft.
// Vandaar twee weergaven in plaats van één: gemeenten onderling in absolute
// aantallen, en de grote referentiereeksen alleen geïndexeerd, waar de
// ontwikkeling wél vergelijkbaar is.
type Weergave = 'gemeenten' | 'geindexeerd';
const weergave = ref<Weergave>('gemeenten');
const heeftReferentie = computed(() =>
  Object.values(props.data.gebieden).some((g) => g.soort !== 'gemeente'));

const jaren = computed(() => {
  const alle = new Set<string>();
  for (const [s, g] of Object.entries(props.data.gebieden)) {
    if (relevant.value && !relevant.value.has(s)) continue;
    for (const j of Object.keys(g.tijdreeksen[gekozen.value] ?? {})) alle.add(j);
  }
  return [...alle].sort();
});

// WELKE GEBIEDEN
//   Staat er in de metadata per gemeente een vergelijkingsgroep (regio en
//   buren, fetch_stikstof_landbouw.py), dan alleen die: de eigen gemeente,
//   haar groep, de eigen provincie en Nederland. Anders stonden bij Kaag en
//   Braassem alleen Utrechtse gemeenten en de provincie Utrecht in de grafiek.
//   Zonder groep (oudere data, Water & bodem) blijft alles zichtbaar.
const relevant = computed<Set<string> | null>(() => {
  const groep = props.data.metadata.vergelijking?.[props.hoofdgebied];
  if (!groep) return null;
  const g = props.data.gebieden;
  const prov = g[props.hoofdgebied]?.provincie;
  const refs = Object.keys(g).filter((s) => g[s].soort === 'land'
    || (g[s].soort === 'provincie' && (!prov || g[s].naam.startsWith(prov))));
  return new Set([props.hoofdgebied, ...groep, ...refs]);
});
/** Het hoofdgebied eerst, daarna de rest. */
const volgorde = computed(() => {
  const sleutels = Object.keys(props.data.gebieden).filter((s) => !relevant.value || relevant.value.has(s));
  return [
    ...sleutels.filter((s) => s === props.hoofdgebied),
    ...sleutels.filter((s) => s !== props.hoofdgebied),
  ];
});

/** Welke reeksen in de grafiek: in de absolute weergave alleen gemeenten,
 *  geïndexeerd alles. Het hoofdgebied doet altijd mee, ook als dat geen
 *  gemeente is. */
const getekend = computed(() => volgorde.value.filter((s) =>
  weergave.value === 'geindexeerd'
  || props.data.gebieden[s].soort === 'gemeente'
  || s === props.hoofdgebied));

const standen = computed(() => volgorde.value.map((s) => {
  const g = props.data.gebieden[s];
  const reeks = g.tijdreeksen[gekozen.value] ?? {};
  const jr = Object.keys(reeks).sort();
  const nu = jr.at(-1);
  const eerste = jr[0];
  return {
    sleutel: s, naam: g.naam, soort: g.soort,
    jaar: nu, waarde: nu ? reeks[nu] : null,
    verandering: nu && eerste && nu !== eerste && reeks[eerste] !== 0
      ? (reeks[nu] - reeks[eerste]) / reeks[eerste]
      : null,
    vanaf: eerste,
  };
}));

const kleurVan = (naam: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(naam).trim();

// Acht vaste reekskleuren uit base.css. De toewijzing gaat op alfabetische
// slug en niet op de tekenvolgorde, zodat een reeks zijn kleur houdt als je
// van gemeente wisselt of van weergave verandert — kleur hoort bij het
// gebied, niet bij zijn plek in de lijst. Meer dan acht gemeenten: de rest
// gedempt, in plaats van een negende kleur verzinnen die niet meer te
// onderscheiden is.
//
// Het hoofdgebied krijgt de eerste kleur en staat daarmee búiten die
// alfabetische wedloop. Anders kost een vergelijkingsgemeente die vooraan in
// het alfabet staat de eigen gemeente haar kleur: met Barneveld, Renswoude,
// Rhenen, Scherpenzeel en Veenendaal erbij vielen Woudenberg en Soest uit de
// eerste acht en werden ze grijs op hun eigen pagina.
const MAX_KLEUREN = 8;
const kleurSlot = computed(() => {
  const gemeenten = Object.keys(props.data.gebieden)
    .filter((s) => props.data.gebieden[s].soort === 'gemeente' && (!relevant.value || relevant.value.has(s)))
    .sort();
  const eigen = gemeenten.filter((s) => s === props.hoofdgebied);
  const rest = gemeenten.filter((s) => s !== props.hoofdgebied);
  return new Map([...eigen, ...rest].slice(0, MAX_KLEUREN)
    .map((s, i) => [s, `--serie-${i + 1}`]));
});

function teken() {
  wis();
  if (!canvas.value || !gekozen.value || !jaren.value.length) return;
  const geindexeerd = weergave.value === 'geindexeerd';
  // Alleen het hoofdgebied krijgt de accentkleur; de rest is context en mag
  // niet om aandacht concurreren.
  maak(canvas.value, {
    type: 'line',
    data: {
      labels: jaren.value,
      datasets: getekend.value.map((s, i) => {
        const g = props.data.gebieden[s];
        const reeks = g.tijdreeksen[gekozen.value] ?? {};
        const hoofd = s === props.hoofdgebied;
        // Indexeren op het eerste jaar dat déze reeks heeft, niet op het
        // eerste jaar van de tabel: een reeks die later begint zou anders op
        // niets worden gedeeld.
        const basisJaar = jaren.value.find((j) => reeks[j] != null);
        const basis = basisJaar ? reeks[basisJaar] : null;
        const waarde = (j: string) => {
          const v = reeks[j];
          if (v == null) return null;
          if (!geindexeerd) return v;
          return basis ? (100 * v) / basis : null;
        };
        // Provincie en Nederland zijn referentie, geen gelijkwaardige reeks:
        // die krijgen geen eigen kleur maar een gestippelde grijstint, zodat
        // de acht categorische kleuren voor de gemeenten overblijven.
        const referentie = g.soort !== 'gemeente';
        const slot = kleurSlot.value.get(s);
        return {
          label: g.naam,
          data: jaren.value.map(waarde),
          borderColor: referentie || !slot ? kleurVan('--text-muted') : kleurVan(slot),
          // Nadruk komt van dikte en streepjes, niet van kleur — anders zou de
          // actieve gemeente van kleur wisselen zodra je een andere kiest.
          borderDash: hoofd ? undefined : (referentie ? [2, 3] : [5, 4]),
          borderWidth: hoofd ? 3 : 1.75,
          tension: 0.2, spanGaps: true,
          order: hoofd ? 0 : i + 1,
        };
      }),
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      elements: { point: { radius: 2 } },
      interaction: { mode: 'index' as const, intersect: false },
      scales: {
        y: {
          title: {
            display: true,
            text: geindexeerd
              ? `index — eerste jaar met een waarde = 100`
              : (indicator.value?.eenheid ?? ''),
          },
        },
      },
    },
  });
}

watch([gekozen, weergave, () => props.data, () => props.hoofdgebied],
  () => requestAnimationFrame(teken), { immediate: true });
</script>

<template>
  <div class="card blok">
    <div class="blok-kop">
      <h3>
        {{ indicator?.label ?? 'Indicator' }}
        <span class="eenheid">{{ indicator?.eenheid }}</span>
      </h3>
      <div class="knoppen">
        <select v-model="gekozen" class="keuze" aria-label="Kies een indicator">
          <optgroup v-for="[categorie, lijst] in perCategorie" :key="categorie" :label="categorie">
            <option v-for="i in lijst" :key="i.sleutel" :value="i.sleutel">{{ i.label }}</option>
          </optgroup>
        </select>
        <select v-if="heeftReferentie" v-model="weergave" class="keuze" aria-label="Kies de weergave">
          <option value="gemeenten">Gemeenten, absoluut</option>
          <option value="geindexeerd">Met provincie en Nederland, geïndexeerd</option>
        </select>
      </div>
    </div>

    <div class="grafiek"><canvas ref="canvas"></canvas></div>

    <p v-if="heeftReferentie" class="schaalnoot">
      <template v-if="weergave === 'gemeenten'">
        Provincie en Nederland staan niet in deze grafiek: hun aantallen zijn honderden malen groter
        en drukken elke gemeente tot een vlakke lijn onderin. Kies <strong>geïndexeerd</strong> om ze
        er toch naast te leggen — dan vergelijk je de ontwikkeling in plaats van de omvang. De tabel
        hieronder toont wél alle gebieden in hun eigen eenheid.
      </template>
      <template v-else>
        Elke reeks staat op <strong>100 in zijn eerste jaar met een waarde</strong>, dus de lijnen
        tonen de ontwikkeling en niet de omvang. Twee gebieden op dezelfde hoogte zijn even hard
        gegroeid, niet even groot.
      </template>
    </p>

    <div class="tabel-wrap">
      <table class="tabel">
        <thead>
          <tr>
            <th scope="col">Gebied</th>
            <!-- De eenheid hoort hier en niet alleen boven de grafiek: die kop
                 is weggescrold tegen de tijd dat je de tabel leest, en dan is
                 "Baarn 1.682" bij de indicator Geiten net zo goed te lezen als
                 1.682 geitenhouders. Dat is precies één keer gebeurd, en het
                 verschil is een factor duizend. -->
            <th scope="col" class="num">
              Laatste stand<span v-if="indicator?.eenheid" class="eenheid"> ({{ indicator.eenheid }})</span>
            </th>
            <th scope="col">Jaar</th>
            <th scope="col" class="num">Verandering</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in standen" :key="s.sleutel" :class="{ hoofd: s.sleutel === hoofdgebied }">
            <td>
              {{ s.naam }}
              <span v-if="s.soort !== 'gemeente'" class="soort">{{ s.soort }}</span>
            </td>
            <td class="num">
              {{ s.waarde != null ? s.waarde.toLocaleString('nl-NL', { maximumFractionDigits: 1 }) : '–' }}
            </td>
            <td>{{ s.jaar ?? '–' }}</td>
            <td class="num" :class="s.verandering == null ? ''
              : (indicator?.hoog_is_slecht ? (s.verandering <= 0 ? 'pos' : 'neg') : (s.verandering >= 0 ? 'pos' : 'neg'))">
              <template v-if="s.verandering != null">
                {{ s.verandering > 0 ? '+' : '' }}{{ pct(s.verandering, 1) }}
                <span class="sinds">sinds {{ s.vanaf }}</span>
              </template>
              <template v-else>–</template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <Cijferuitleg v-if="indicator" :duiding="indicator.duiding"
                  :kop="`Waar komt '${indicator.label}' vandaan?`" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px;
  flex-wrap: wrap; margin-bottom: 14px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.knoppen { display: flex; gap: 8px; flex-wrap: wrap; }
.keuze { padding: 6px 8px; font-size: var(--letter-klein); color: var(--text); background: var(--surface2);
  border: 1px solid var(--border); border-radius: var(--hoek-sm); max-width: 100%; }
.schaalnoot { font-size: var(--letter-klein); color: var(--text-muted);
  margin: 10px 0 16px; max-width: var(--maat); }
.schaalnoot strong { color: var(--text); }
.grafiek { height: 280px; margin-bottom: 16px; }
/* Alleen nowrap is hier eigen; de kapitalen komen uit de bodem in base.css.
   Deze kolomnamen komen ongefilterd uit de bron en zijn lang — afbreken
   maakt de koprij drie regels hoog. */
.tabel th { white-space: nowrap; }
.tabel tr.hoofd { font-weight: 600; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.sinds { display: block; font-size: var(--letter-klein); font-weight: 400; color: var(--text-muted); }
.soort { font-size: var(--letter-klein); font-weight: 400; color: var(--text-muted); margin-left: 6px; }
.pos { color: var(--green); }
.neg { color: var(--red); }
</style>
