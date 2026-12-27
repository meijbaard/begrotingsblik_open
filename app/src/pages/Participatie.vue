<script setup lang="ts">
// Participatie & werk: wat de gemeente aan werk en inkomen uitgeeft, uit de eigen
// jaarstukken en SiSa, of anders uit de Iv3-levering aan het CBS. De bron staat op
// de pagina.
import { ref, computed, watch } from 'vue';
import { laadJsData } from '@/lib/jsdata';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, grootteklasse, inGrootteklasse, type FinData } from '@/lib/findata';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import { bedragK, bedragEuro } from '@/lib/bedrag';
import { tvKolommen } from '@/lib/taakvelden';
import { werkInvoer } from '@/lib/kern';
import { werkIv3 } from '@/lib/werkiv3';
import { laadIv3Gemeente, laadIv3Index, laadIv3Taakvelden } from '@/lib/iv3';
import Cijferuitleg from '@/components/Cijferuitleg.vue';

const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const iv3 = ref<any>(null);
const fout = ref('');

// Een `window.NAAM = …`-databestand als gegevens lezen, zonder het uit te
// voeren (lib/jsdata.ts; geen 'unsafe-eval' in de CSP nodig).
const laadGlobal = laadJsData;

/** Zonder verwerkte jaarstukken: alleen de Iv3-levering en het inwonertal. */
async function laadUitIv3(): Promise<FinData> {
  const [index, tv] = await Promise.all([laadIv3Index(), laadIv3Taakvelden()]);
  const info = index.gemeenten.find((g) => g.slug === gemeente.actief);
  if (!info) throw new Error('Voor deze gemeente heeft het CBS geen levering.');
  const werk = werkIv3(await laadIv3Gemeente(info.code), tv.taakvelden);
  return { manifest: { naam: info.naam, inwoners: Object.values(info.inwoners).at(-1) ?? 0, capabilities: [] },
    fin: werk ? { WERK_IV3: werk } : {} } as unknown as FinData;
}

async function laad() {
  if (!gemeente.actief) return;
  fout.value = ''; data.value = null;
  try {
    const [fin, b] = await Promise.all([
      gemeente.landelijk ? laadUitIv3() : laadFinData(gemeente.actief),
      // De Iv3-benchmark is optioneel: ontbreekt hij, dan valt alleen dat
      // ene blok weg.
      iv3.value ? Promise.resolve(iv3.value)
                : laadGlobal<any>('/data/benchmark_iv3.js', 'IV3_WB').catch(() => null),
    ]);
    data.value = fin; iv3.value = b;
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
}
watch(() => gemeente.actief, laad, { immediate: true });

// ---------- laag 1: de eigen cijfers ----------

const TAAKVELDEN = ['6.3', '6.4', '6.5'];

// De rekeningkolom op naam en niet op positie. De kolommen staan op jaar aflopend, dus
// de eerste kan een begroting zijn. tvKolommen() kiest het hoogste rekeningjaar.
//
// Welke taakveldcijfers: werkInvoer() uit lib/kern.ts, dezelfde keuze als de
// dashboardkaart. Eerst de eigen jaarstukken (TV_DATA), anders de Iv3-levering
// aan het CBS (WERK_IV3, scripts/genereer_werk_iv3.mjs). De bron staat op de
// pagina, met een link.
const werkbron = computed(() => werkInvoer(data.value?.fin));
const rekening = computed(() => werkbron.value?.kol ?? null);
const bron = computed(() => werkbron.value?.bron ?? null);
const uitIv3 = computed(() => bron.value?.soort === 'iv3');
// Het jaar van de rekeningkolom die de tabel toont. Niet manifest.bron:
// die beschrijft de hele set, niet de kolom die hier staat.
const rekeningJaar = computed(() =>
  tvKolommen(data.value?.fin.TV_KOLOM as Record<string, number> | undefined)?.jaar ?? null);

// Wel taakvelden, maar geen benoemde rekeningkolom. Dat is iets anders dan "nog
// niet ingevoerd", en de pagina hoort het verschil te zeggen in plaats van een
// melding te tonen die niet klopt.
const zonderRekeningkolom = computed(() => {
  const tv = data.value?.fin.TV_DATA as Record<string, unknown> | undefined;
  return !!tv && TAAKVELDEN.some((id) => tv[id])
    && !tvKolommen(data.value?.fin.TV_KOLOM as Record<string, number> | undefined) && !werkbron.value;
});

const taakvelden = computed(() => {
  const tv = werkbron.value?.tvData as Record<string, any> | undefined;
  const kol = rekening.value;
  // Zonder benoemde rekeningkolom geen bedragen: raden welke kolom het is, is
  // precies wat hier misging.
  if (!tv || !kol) return null;
  const rijen = TAAKVELDEN.map((id) => tv[id]).filter(Boolean);
  if (!rijen.length) return null;
  const lasten = rijen.reduce((s, r) => s + (r.l?.[kol.rek] ?? 0), 0);
  const baten = rijen.reduce((s, r) => s + (r.b?.[kol.rek] ?? 0), 0);
  return {
    rijen: TAAKVELDEN.filter((id) => tv[id]).map((id) => ({
      id, naam: tv[id].naam, l: tv[id].l?.[kol.rek] ?? 0, b: tv[id].b?.[kol.rek] ?? 0,
    })),
    lasten, baten, saldo: lasten - baten,
  };
});

const cluster = computed(() => {
  const cl = (data.value?.fin.GF_DATA as any)?.clusters as any[] | undefined;
  return cl?.find((c) => /participatie/i.test(c.naam)) ?? null;
});

// De SiSa-regel G2 draagt niet overal bedragen. Baarn bijvoorbeeld heeft de
// uitvoering uitbesteed en verantwoordt een jaar later onder G2A, dus staan
// de velden op nul. Die nul als resultaat tonen zou onjuist zijn — maar de
// regeling wegmoffelen ook, want het tekort is er wel degelijk. Vandaar:
// bedragen als ze er zijn, anders de toelichting waarom niet.
const g2 = computed(() => {
  const sp = data.value?.fin.SPUK_DATA as any[] | undefined;
  return sp?.find((r) => r.code === 'G2') ?? null;
});
// Iv3-benchmark: de eigen uitgaven per inwoner naast gemeenten van dezelfde
// grootte en naast Nederland. Twee taakveldgroepen van het CBS vallen samen
// met wat hierboven staat: A041579 Inkomensregelingen is taakveld 6.3, en
// A041580 Participatie is 6.4 plus 6.5.
const benchmark = computed(() => {
  const b = iv3.value; const tv = taakvelden.value;
  const inw = data.value?.manifest.inwoners;
  if (!b || !tv || !inw) return null;
  const jaar = String(b.metadata.jaren.at(-1));
  const klasse = grootteklasse(inw);
  const perInwoner = (bedrag: number) => (bedrag * 1000) / inw;
  const rij = (label: string, code: string, ids: string[]) => {
    const eigen = tv.rijen.filter((r) => ids.includes(r.id));
    if (!eigen.length) return null;
    const l = perInwoner(eigen.reduce((som, r) => som + r.l, 0));
    const bt = perInwoner(eigen.reduce((som, r) => som + r.b, 0));
    const kl = b.regios[klasse]?.[code]?.[jaar];
    const nl = b.regios.nederland?.[code]?.[jaar];
    if (!kl || !nl) return null;
    const titel = `${ids.length > 1 ? 'Taakvelden' : 'Taakveld'} ${ids.join(' en ')}`;
    return { label, titel, eigen: l - bt, klasse: kl.l - kl.b, nederland: nl.l - nl.b };
  };
  const rijen = [
    rij('Inkomensregelingen', 'A041579', ['6.3']),
    rij('Participatie', 'A041580', ['6.4', '6.5']),
  ].filter(Boolean) as { label: string; titel: string; eigen: number; klasse: number; nederland: number }[];
  if (!rijen.length) return null;
  const klasseLabel = (b.metadata.regio_labels[klasse] ?? klasse)
    + (inGrootteklasse(inw) ? '' : ' (dichtstbijzijnde klasse)');
  return { jaar, klasseLabel, rijen };
});

const buigRegeling = computed(() => {
  const r = g2.value;
  return r && r.restant != null && r.rijksbijdrage != null ? r : null;
});
const buigZonderCijfers = computed(() => (g2.value && !buigRegeling.value ? g2.value : null));
// Het definitieve rijksbudget staat sinds 29-11-2026 bij elke gemeente in G2
// (scripts/genereer_buig.mjs, bron SZW op open.overheid.nl), ook waar de
// besteding ontbreekt. Dan wel het budget tonen, maar geen resultaat: een
// budget zonder besteding van hetzelfde jaar is geen tekort of overschot.
const buigBudget = computed(() => {
  const r = buigZonderCijfers.value;
  return r && r.rijksbijdrage != null ? r : null;
});

// Het saldo van taakveld 6.3 is wat de inkomensregelingen de gemeente per
// saldo kosten. Dat is niet hetzelfde als het BUIG-tekort — 6.3 bevat ook
// bijzondere bijstand, schuldhulp en kwijtschelding — maar het is wel de
// post die elke gemeente heeft, dus daar hangen we de vergelijking aan op.
const inkomensregelingen = computed(() => {
  const tv = werkbron.value?.tvData as Record<string, any> | undefined;
  const kol = rekening.value;
  const r = tv?.['6.3'];
  if (!r || !kol) return null;
  const l = r.l?.[kol.rek] ?? 0;
  const b = r.b?.[kol.rek] ?? 0;
  return { naam: r.naam, l, b, saldo: l - b };
});

const euro = (v: number | null | undefined) => bedragEuro(v);
const duizend = bedragK;
const teken = (v: number) => (Math.round(v) === 0 ? '' : v > 0 ? 'pos' : 'neg');
</script>

<template>
  <DomeinNav />
  <div v-if="fout" class="card">
    <span class="badge badge-orange">Geen data</span>
    <p class="fout-tekst">{{ fout }}</p>
  </div>

  <div v-else-if="data">
    <h1 class="section-title">Participatie &amp; werk — {{ data.manifest.naam }}</h1>

    <PaginaUitleg>
      Deze pagina laat zien wat de gemeente uitgeeft op werk en inkomen,
      <template v-if="uitIv3">uit de Iv3-levering van de jaarrekening aan het CBS (de eigen
      taakveldbijlage is voor deze gemeente nog niet ingelezen)</template>
      <template v-else>uit de eigen jaarstukken en de SiSa-verantwoording</template>. Ernaast staat
      <template v-if="!gemeente.landelijk">de <strong>rijksverdeling</strong> van het cluster Participatie, het
      rijksbudget voor de bijstand (BUIG) en</template> een vergelijking per inwoner met gemeenten van dezelfde grootte. De regionale opgave voor beschut werk
      en de banenafspraak staat hier niet: daarvoor is geen openbare bron per gemeente verwerkt.
    </PaginaUitleg>

    <div class="blok">
      <div class="blok-kop">
        <h3>Wat er nu omgaat</h3>
        <span class="eenheid">bedragen × € 1.000<template v-if="rekening">, rekening {{ rekening.jaar }}<template v-if="uitIv3"> volgens de Iv3-levering aan het CBS</template></template></span>
      </div>

      <div v-if="!taakvelden && zonderRekeningkolom" class="card">
        <span class="badge badge-orange">Geen rekeningkolom</span>
        <p class="fout-tekst">
          Voor {{ data.manifest.naam }} staan de taakvelden 6.3 tot en met 6.5 er wel, maar
          het bestand zegt niet welke kolom de jaarrekening is. Die raden we niet: dan zou
          hier een begroting als rekening kunnen staan.
        </p>
      </div>
      <div v-else-if="!taakvelden" class="card">
        <span class="badge badge-orange">Nog geen gegevens</span>
        <p class="fout-tekst">
          Voor {{ data.manifest.naam }} zijn de taakvelden 6.3 tot en met 6.5 nog niet
          ingevoerd, en ook de Iv3-levering aan het CBS heeft ze niet. Zodra een van beide
          er is, verschijnt dit blok vanzelf.
        </p>
      </div>

      <template v-else>
        <div class="kpis">
          <div>
            <div class="kpi-label">Netto-uitgaven werk &amp; inkomen</div>
            <div class="kpi-waarde">{{ duizend(taakvelden.saldo) }}</div>
            <div class="kpi-sub">
              <span title="Taakvelden 6.3, 6.4 en 6.5">inkomen, participatie en sociale werkvoorziening</span>,
              lasten min baten.
              <!-- Dubbel geld (punt 14): de geldregel bovenaan (lib/domeingeld.ts) telt
                   dezelfde taakvelden netto, maar uit de Iv3-levering en voor het
                   laatste jaar in het verdeelmodel. -->
              <template v-if="gemeente.landelijk" />
              <template v-else-if="uitIv3">Zelfde taakvelden en bron als <em>Het geld</em> bovenaan; een ander bedrag
                daar betekent een ander jaar.</template>
              <template v-else>Zelfde taakvelden als <em>Het geld</em> bovenaan, maar dat komt uit de Iv3-levering
                aan het CBS en dit uit de eigen jaarrekening; een verschil zit in jaar of boeking.</template>
            </div>
          </div>
          <div v-if="cluster">
            <div class="kpi-label">Rijksverdeling cluster Participatie</div>
            <div class="kpi-waarde">{{ duizend(cluster.rijk2026) }}</div>
            <div class="kpi-sub">
              eigen inzet ligt
              <strong :class="teken(taakvelden.saldo - cluster.rijk2026)">
                {{ duizend(Math.abs(taakvelden.saldo - cluster.rijk2026)) }}
              </strong>
              {{ taakvelden.saldo > cluster.rijk2026 ? 'boven' : 'onder' }} de verdeling
            </div>
          </div>
          <div v-if="inkomensregelingen">
            <div class="kpi-label">Saldo inkomensregelingen</div>
            <div class="kpi-waarde">{{ duizend(inkomensregelingen.saldo) }}</div>
            <div class="kpi-sub">
              <span title="Taakveld 6.3">inkomensregelingen</span>: {{ duizend(inkomensregelingen.l) }} aan lasten tegenover
              {{ duizend(inkomensregelingen.b) }} aan baten, grotendeels de BUIG
            </div>
          </div>
          <div v-if="buigRegeling">
            <div class="kpi-label">BUIG-resultaat</div>
            <div class="kpi-waarde" :class="teken(buigRegeling.restant ?? 0)">
              {{ duizend((buigRegeling.restant ?? 0) / 1000) }}
            </div>
            <div class="kpi-sub">
              rijksbijdrage {{ duizend((buigRegeling.rijksbijdrage ?? 0) / 1000) }} tegenover
              {{ duizend((buigRegeling.besteed ?? 0) / 1000) }} besteed
            </div>
          </div>
        </div>

        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <!-- "Netto-uitgaven" en niet "Saldo": elders in het dashboard is
                   saldo baten − lasten (positief = voordelig); hier is het
                   lasten − baten. Dezelfde kop met omgekeerd teken is vragen om
                   een verkeerd geciteerd bedrag. -->
              <tr><th scope="col">Taakveld</th><th scope="col" class="num">Lasten</th><th scope="col" class="num">Baten</th><th scope="col" class="num">Netto-uitgaven</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in taakvelden.rijen" :key="r.id">
                <td :title="`Taakveld ${r.id}`">{{ r.naam }}</td>
                <td class="num">{{ duizend(r.l) }}</td>
                <td class="num">{{ duizend(r.b) }}</td>
                <td class="num">{{ duizend(r.l - r.b) }}</td>
              </tr>
              <tr class="somrij">
                <td>Samen</td>
                <td class="num">{{ duizend(taakvelden.lasten) }}</td>
                <td class="num">{{ duizend(taakvelden.baten) }}</td>
                <td class="num">{{ duizend(taakvelden.saldo) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <!-- De bron onder de tabel, altijd met een link. -->
        <p v-if="bron" class="bronregel">
          <template v-if="uitIv3">
            Bron:
            <a v-if="bron.url" :href="bron.url" target="_blank" rel="noopener">{{ bron.tekst }}</a>
            <template v-else>{{ bron.tekst }}</template>.
            <template v-if="!gemeente.landelijk">De eigen taakveldbijlage van {{ data.manifest.naam }} is nog
              niet ingelezen; zodra die er is, neemt deze pagina die over.</template>
          </template>
          <template v-else>
            Bron: de taakveldbijlage<template v-if="rekeningJaar"> van de jaarrekening {{ rekeningJaar }}</template>
            van {{ data.manifest.naam }}.
          </template>
        </p>
        <Cijferuitleg v-if="uitIv3 && bron?.duiding" map="iv3" :duiding="bron.duiding"
          kop="Waar komen deze taakveldcijfers vandaan?" />
        <Toelichting v-if="buigZonderCijfers"
          :kop="buigBudget ? 'Van de BUIG is het budget bekend, de besteding niet' : 'De BUIG staat in de SiSa zonder bedragen'">
          <p v-if="buigBudget">
            Het definitieve rijksbudget<template v-if="buigBudget.budgetjaar"> {{ buigBudget.budgetjaar }}</template>
            is {{ euro(buigBudget.rijksbijdrage) }}<template v-if="buigBudget.bron?.pdf?.url">
            (<a :href="buigBudget.bron.pdf.url" target="_blank" rel="noopener">SZW, {{ buigBudget.bron.pdf.titel }}</a>)</template>.
          </p>
          <p v-if="buigZonderCijfers.noot">{{ buigZonderCijfers.noot }}</p>
          <p v-if="buigZonderCijfers.prestatie">{{ buigZonderCijfers.prestatie }}.</p>
          <p>
            Het saldo op taakveld 6.3 hierboven laat wel zien wat de inkomensregelingen de
            gemeente per saldo kosten.
          </p>
        </Toelichting>

        <div v-if="benchmark" class="tabel-wrap benchmark">
          <table class="tabel">
            <thead>
              <tr>
                <th scope="col">Netto per inwoner</th>
                <th scope="col" class="num">{{ data.manifest.naam }}</th>
                <th scope="col" class="num">{{ benchmark.klasseLabel }}</th>
                <th scope="col" class="num">Nederland</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in benchmark.rijen" :key="r.label">
                <td :title="r.titel">{{ r.label }}</td>
                <!-- Geen oordeelskleur: de toelichting eronder zegt zelf dat een
                     lager bedrag niet vanzelf beter is. -->
                <td class="num">
                  {{ euro(Math.round(r.eigen)) }}
                </td>
                <td class="num">{{ euro(Math.round(r.klasse)) }}</td>
                <td class="num">{{ euro(Math.round(r.nederland)) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <Toelichting v-if="benchmark" kop="Hoe je deze vergelijking moet lezen">
          <p>
            De vergelijkingscijfers zijn de CBS-gemeenterekeningen over {{ benchmark.jaar }},
            de eigen kolom komt uit
            {{ uitIv3 ? `de Iv3-levering van de jaarrekening ${rekening?.jaar}` : 'de laatste eigen jaarrekening' }}
            — die jaren lopen dus niet altijd gelijk. Lees dit als een orde van grootte, niet als een precieze meting.
          </p>
          <p>
            Een lager bedrag is niet vanzelf beter: het kan betekenen dat er minder nodig is,
            maar ook dat er minder wordt gedaan.
          </p>
        </Toelichting>

        <p v-if="cluster" class="uitleg">{{ cluster.duiding }}.</p>
        <Toelichting v-if="cluster" kop="Waarom de rijksverdeling geen budget is">
          <p>
            Het cluster Participatie is een rekenkundige verdeelsleutel binnen de algemene
            uitkering, geen bedrag dat aan dit doel vastzit. Het verschil tussen verdeling en
            inzet zegt dus iets over de eigen keuze, niet over een tekort.
          </p>
        </Toelichting>
      </template>
    </div>
  </div>

  <p v-else class="fout-tekst">Laden…</p>
</template>

<style scoped>
.blok { margin-bottom: 28px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }

.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin: 16px 0 20px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; font-variant-numeric: tabular-nums; }
.kpi-sub { font-size: var(--letter-klein); color: var(--text-muted); }

.tabel td { padding: 6px 8px; border-bottom: 1px solid color-mix(in srgb, var(--border) 50%, transparent); vertical-align: top; }
.tabel .somrij td { font-weight: 600; border-top: 1px solid var(--border); }
.tabel .subrij td { color: var(--text-muted); }
/* .pos houdt geen kleur: een overschot vraagt geen aandacht, een tekort wel (rood). */
.neg { color: var(--red); }

/* Het verdampingsblok is de kern van de pagina en mag opvallen. */
.verdamping { border: 1px solid var(--border); border-radius: var(--hoek); padding: 16px 18px; margin-bottom: 20px; background: color-mix(in srgb, var(--border) 12%, transparent); }
.verdamping h4 { font-size: var(--letter-gewoon); font-weight: 600; margin: 0 0 10px; }
/* Drie alinea's onder elkaar lezen op een breed scherm als een kolom lucht;
   naast elkaar vullen ze de breedte zonder dat de regel te lang wordt. */
/* De kernregel is de enige tekst die altijd in beeld staat: één zin met het
   antwoord voor déze gemeente. Alles wat uitleg is, zit in een Toelichting. */
.kernzin { font-size: var(--letter-basis); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.kern { font-size: var(--letter-gewoon); color: var(--text); margin: 0 0 4px; max-width: var(--maat); text-wrap: pretty; }
.kern strong { font-weight: 600; }
.waarschuwing { font-size: var(--letter-klein); color: var(--text-muted); max-width: var(--maat);
  margin: 12px 0 0; padding: 9px 12px; border-radius: var(--hoek);
  background: color-mix(in srgb, var(--orange) 10%, transparent); }
.waarschuwing strong { color: var(--text); font-weight: 600; }

.staffel { margin: 16px 0 10px; display: grid; gap: 6px; }
.staffel-rij { display: grid; grid-template-columns: minmax(140px, 1fr) 90px minmax(180px, 2fr); gap: 12px; align-items: center; font-size: var(--letter-klein); padding: 6px 8px; border-radius: var(--hoek); }
/* De drie kolommen vragen samen minstens 450px. Op een telefoon past dat
   niet en zou de hele pagina horizontaal gaan schuiven; dan liever onder
   elkaar. */
@media (max-width: 560px) {
  .staffel-rij { grid-template-columns: 1fr; gap: 4px; }
}
.staffel-rij.eigen { background: color-mix(in srgb, var(--accent) 12%, transparent); font-weight: 600; }
.staffel-model { color: var(--text-muted); }
.staffel-balk { display: flex; gap: 3px; }
.deel { padding: 3px 6px; border-radius: var(--hoek-sm); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.deel.vol { background: color-mix(in srgb, var(--green) 25%, transparent); }
/* Het restdeel is een tracker: de vulling geeft weer hoeveel er van de
   besparing overblijft. Even lange staafjes met alleen een ander kleurtje
   zouden 0% en 66,7% er hetzelfde uit laten zien. */
.deel.rest { position: relative; background: color-mix(in srgb, var(--red) 12%, transparent); color: var(--text-muted); }
.vulling { position: absolute; top: 0; bottom: 0; left: 0; background: color-mix(in srgb, var(--green) 25%, transparent); border-radius: var(--hoek-sm); }
.deel-tekst { position: relative; }


.uitklap { margin-top: 14px; }
.uitklap summary { cursor: pointer; font-size: var(--letter-klein); color: var(--text-muted); padding: 4px 0; }

/* De vier stappen staan onder elkaar als wegvouwbare regels: zo zie je in
   één blik welke stappen er zijn, en lees je alleen de stap die je nodig
   hebt. Als kaarten naast elkaar waren het vier lappen tekst tegelijk. */
.stappen { margin-top: 4px; }
.stappen :deep(.toelichting:first-child) { border-top: 0; }

.velden { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px 28px; margin: 18px 0 12px; }
.veld { display: flex; flex-direction: column; gap: 4px; }
.veld-label { font-size: var(--letter-klein); font-weight: 600; }
.veld input[type="number"] { padding: 6px 8px; border: 1px solid var(--border); border-radius: var(--hoek-sm); background: var(--bg, transparent); color: var(--text); font-size: var(--letter-gewoon); font-variant-numeric: tabular-nums; width: 100%; }
.veld-uitleg { font-size: var(--letter-klein); color: var(--text-muted); }
.veld.keuze { flex-direction: row; align-items: flex-start; gap: 8px; }
.veld.keuze span { display: flex; flex-direction: column; gap: 2px; }
.veld.keuze input { margin-top: 2px; }

.knop-klein { font-size: var(--letter-klein); padding: 4px 10px; border: 1px solid var(--border); border-radius: var(--hoek-sm); background: transparent; color: var(--text-muted); cursor: pointer; }
.knop-klein:hover { color: var(--text); border-color: var(--text-muted); }

.grafiek { height: 260px; margin: 18px 0 6px; }
.benchmark { margin-top: 16px; }
.bronregel { font-size: var(--letter-klein); color: var(--text-muted); margin: 8px 0 0; }

/* De melding hoort op te vallen zonder de pagina te kapen: hij zegt dat je
   naar iets anders kijkt dan de bron. */
.melding-afwijkend { display: flex; gap: 10px; align-items: flex-start; flex-wrap: wrap;
  font-size: var(--letter-klein); color: var(--text-muted); margin: 4px 0 16px;
  padding: 10px 12px; border-radius: var(--hoek);
  background: color-mix(in srgb, var(--orange) 12%, transparent); }
.knop-inline { font-size: var(--letter-klein); padding: 2px 8px; margin-left: 6px; border: 1px solid var(--border);
  border-radius: var(--hoek-sm); background: transparent; color: var(--text-muted); cursor: pointer; }
.knop-inline:hover { color: var(--text); }

.uitleg { font-size: var(--letter-klein); color: var(--text-muted); margin: 12px 0; }
.bronregel { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 14px; }
</style>
