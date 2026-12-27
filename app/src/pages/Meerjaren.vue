<script setup lang="ts">
// Meerjarenperspectief, gemeente-parametrisch: de saldo-reeks (realisatie
// doorgetrokken, raming als omlijnde balk), het ravijnjaar-signaal, de
// meta-kaart (alleen gemeenten met capability 'meerjaren' — nu Woudenberg),
// het verloop van de algemene reserve (capability 'reserves') en per
// BBV-kengetal een minigrafiek met VNG-signalering op de laatste
// realisatie. Alles uit data/gemeenten/<slug>/financien.json.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, heeft, signaal, laatsteWaarde, kengetalTekst, type FinData } from '@/lib/findata';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import { bedragK, bedragLeesbaar } from '@/lib/bedrag';
import Terugval from '@/components/Terugval.vue';
import { financienKern, financienZin } from '@/lib/kern';

// De levenscyclus van de grafieken zit in gebruikGrafieken(); zie lib/grafiek.ts.
const { maak, wis } = gebruikGrafieken();

const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const fout = ref('');

interface MeerjarenMeta {
  kerntaken_maatregelen?: number;
  algemene_reserve?: number;
  weerstandsratio_van?: number;
  weerstandsratio_jaar_van?: number;
  weerstandsratio_naar?: number;
  weerstandsratio_jaar_naar?: number;
  weerstandsratio_streef?: number;
}
const meta = computed(() => (data.value?.fin.MEERJAREN_META ?? null) as MeerjarenMeta | null);

// Verloop van de algemene reserve: per jaar de stand ultimo plus de
// mutaties die ertoe leidden. Het type staat sinds de reservepagina in
// findata.ts, want twee pagina's delen het nu.

// Voorheen een kaal getal zonder euroteken of k — de enige pagina die dat
// deed. Nu dezelfde notatie als de rest van het dashboard.
const fmtK = bedragK;

const reserve = computed(() => data.value?.fin.RESERVE_DATA ?? null);
const reserveJaren = computed(() => Object.keys(reserve.value?.jaren ?? {}).sort());
const heeftBestemming = computed(() =>
  reserveJaren.value.some((j) => reserve.value!.jaren[j].bestemmingsreserves != null));

const saldo = computed(() => (data.value?.fin.BASE_FIN.saldo ?? {}) as Record<string, number>);
const saldoJaren = computed(() => Object.keys(saldo.value).sort());
// Realisatie = jaren waarvoor een jaarrekening bestaat; de rest is raming.
const laatsteRekening = computed(() => {
  const jr = data.value?.fin.BASE_FIN.jaarrekening ?? {};
  return Object.keys(jr).sort().at(-1) ?? '';
});
const ravijnjaar = computed(() =>
  saldoJaren.value.find((j) => j > laatsteRekening.value && saldo.value[j] < 0) ?? '');

// Het antwoord bovenaan, met dezelfde zin als Begroting & Rekening en de
// startpagina: drie pagina's, één uitspraak over hetzelfde saldo.
const kernzin = computed(() => {
  if (!data.value) return '';
  return financienZin(gemeente.huidige?.naam ?? data.value.manifest.naam,
    financienKern(data.value.fin.BASE_FIN, String(new Date().getFullYear())));
});

const kengetallen = computed(() => data.value?.fin.KENGETALLEN ?? []);

// MEERJAREN_META staat in miljoenen ("12.2"); hier stond dat als "€ 12,2M",
// een notatie die nergens anders op het dashboard voorkomt. Nu naar duizenden
// en door bedragLeesbaar: "€ 12,2 mln", zoals de kerncijfers elders.
const fmtM = (v: number) => bedragLeesbaar(v * 1000);

// ── Grafieken
const saldoCanvas = ref<HTMLCanvasElement>();
const reserveCanvas = ref<HTMLCanvasElement>();
const kengetalCanvases = ref<HTMLCanvasElement[]>([]);
const kleur = (naam: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(naam).trim();

function teken() {
  wis();
  if (!data.value) return;

  if (saldoCanvas.value && saldoJaren.value.length) {
    maak(saldoCanvas.value, {
      type: 'bar',
      data: {
        labels: saldoJaren.value,
        datasets: [{
          label: 'Saldo (× €1.000)',
          data: saldoJaren.value.map((j) => saldo.value[j]),
          // Realisatie vol, raming doorzichtig met rand — doorgetrokken en gestippeld,
          // vertaald naar balken.
          backgroundColor: saldoJaren.value.map((j) => {
            const basis = saldo.value[j] >= 0 ? kleur('--text-muted') : kleur('--red');
            return basis + (j <= laatsteRekening.value ? 'b3' : '33');
          }),
          borderColor: saldoJaren.value.map((j) => (saldo.value[j] >= 0 ? kleur('--text-muted') : kleur('--red'))),
          borderWidth: saldoJaren.value.map((j) => (j <= laatsteRekening.value ? 0 : 1.5)),
        }],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
        scales: { y: { ticks: { callback: (v) => fmtK(Number(v)) } } } },
    });
  }

  if (reserveCanvas.value && reserveJaren.value.length) {
    const jaren = reserveJaren.value;
    const rij = (j: string) => reserve.value!.jaren[j];
    // Eén doorlopende lijn voor de stand; de raming krijgt een streepjeslijn
    // via segment-styling, zodat het één reeks blijft en de grafiek niet
    // op het overgangsjaar breekt.
    const laatsteRealisatie = jaren.filter((j) => rij(j).soort !== 'raming').at(-1);
    maak(reserveCanvas.value, {
      type: 'line',
      data: {
        labels: jaren,
        datasets: [
          {
            label: 'Algemene reserve (stand ultimo)',
            data: jaren.map((j) => rij(j).eind),
            borderColor: kleur('--serie-1'),
            backgroundColor: kleur('--serie-1') + '22',
            fill: true,
            tension: 0.25,
            pointRadius: 3,
            segment: {
              borderDash: (ctx) => (laatsteRealisatie && jaren[ctx.p0DataIndex] >= laatsteRealisatie ? [5, 4] : undefined),
            },
          },
          ...(heeftBestemming.value ? [{
            label: 'Bestemmingsreserves',
            data: jaren.map((j) => rij(j).bestemmingsreserves ?? null),
            borderColor: kleur('--text-muted'),
            borderWidth: 1.5,
            pointRadius: 0,
            fill: false,
            tension: 0.25,
          }] : []),
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: true, position: 'bottom' } },
        scales: { y: { ticks: { callback: (v) => fmtK(Number(v)) } } },
      },
    });
  }

  kengetallen.value.forEach((k, i) => {
    const canvas = kengetalCanvases.value[i];
    if (!canvas) return;
    const jaren = [...new Set([
      ...Object.keys(k.realisatie ?? {}),
      ...Object.keys(k.raming ?? {}),
    ])].sort();
    if (!jaren.length) return;
    maak(canvas, {
      type: 'line',
      data: {
        labels: jaren,
        datasets: [
          { label: 'Realisatie', data: jaren.map((j) => k.realisatie?.[j] ?? null),
            borderColor: kleur('--serie-1'), tension: 0.2, spanGaps: true },
          { label: 'Raming', data: jaren.map((j) => k.raming?.[j] ?? null),
            borderColor: kleur('--text-muted'), borderDash: [5, 4], tension: 0.2, spanGaps: true },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false,
        elements: { point: { radius: 2 } },
        plugins: { legend: { display: false } },
        scales: { y: { ticks: { callback: (v) => Number(v).toLocaleString('nl-NL') } } } },
    });
  });
}

async function laad() {
  if (!gemeente.actief) return;
  fout.value = '';
  data.value = null;
  try {
    data.value = await laadFinData(gemeente.actief);
    requestAnimationFrame(teken);
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
}

watch(() => gemeente.actief, laad, { immediate: true });
</script>

<template>
  <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

  <div v-else-if="data">
    <h1 class="section-title">Meerjarenperspectief — {{ data.manifest.naam }}</h1>
    <p class="section-sub">
      Saldi {{ saldoJaren.at(0) }}–{{ saldoJaren.at(-1) }} · realisatie t/m {{ laatsteRekening }} vol,
      raming omlijnd · {{ data.manifest.bron }}
    </p>
    <p v-if="kernzin" class="kernzin">{{ kernzin }}</p>

    <PaginaUitleg>
      De saldoreeks van {{ data.manifest.naam }} loopt hier van het verleden door naar de raming: jaren
      t/m {{ laatsteRekening || 'het laatst afgesloten jaar' }} komen uit vastgestelde jaarrekeningen, de
      jaren daarna zijn ramingen uit de begroting en schuiven nog. Het <strong>ravijnjaar</strong> is niet
      meer dan het eerste geraamde jaar met een tekort — een signaal dat het meerjarenbeeld niet sluit,
      geen voorspelling dat het zo uitpakt. Het verloop van de <strong>algemene reserve</strong> toont de
      stand ultimo per jaar met de stortingen en onttrekkingen die daartoe leidden; ook daar staat per rij
      of het om jaarstukken of om een raming gaat. De <strong>BBV-kengetallen</strong> zijn getekend met de
      realisatie doorgetrokken en de raming gestippeld, en de signaalkleur hangt aan de laatste realisatie.
      Bedragen × €1.000, saldo = baten min lasten, dus positief is voordelig.
    </PaginaUitleg>

    <div v-if="ravijnjaar" class="card blok waarschuwing">
      <span class="badge badge-orange">Ravijnjaar</span>
      <p class="fout-tekst">
        Eerste geraamde tekortjaar in de reeks: <strong>{{ ravijnjaar }}</strong>
        (tekort van {{ bedragLeesbaar(Math.abs(saldo[ravijnjaar])) }}).
      </p>
    </div>

    <div class="card blok">
      <div class="blok-kop"><h3>Begrotingssaldo meerjarig <span class="eenheid">× €1.000</span></h3></div>
      <div class="grafiek"><canvas ref="saldoCanvas"></canvas></div>
    </div>

    <div v-if="heeft(data.manifest, 'meerjaren') && meta" class="card blok">
      <div class="blok-kop"><h3>Financiële positie</h3></div>
      <div class="meta-grid">
        <div v-if="meta.kerntaken_maatregelen != null">
          <div class="meta-label">Kerntakendiscussie</div>
          <div class="meta-waarde">{{ fmtM(meta.kerntaken_maatregelen) }}</div>
          <div class="meta-sub">maatregelen verwerkt in de reeks</div>
        </div>
        <div v-if="meta.algemene_reserve != null">
          <div class="meta-label">Algemene reserve</div>
          <div class="meta-waarde">{{ fmtM(meta.algemene_reserve) }}</div>
          <div class="meta-sub">na bestemming jaarstukken {{ laatsteRekening }}</div>
        </div>
        <div v-if="meta.weerstandsratio_van != null">
          <div class="meta-label">Weerstandsratio</div>
          <div class="meta-waarde">
            {{ meta.weerstandsratio_van!.toLocaleString('nl-NL') }} → {{ meta.weerstandsratio_naar!.toLocaleString('nl-NL') }}
          </div>
          <div class="meta-sub">
            {{ meta.weerstandsratio_jaar_van }} → begroot {{ meta.weerstandsratio_jaar_naar }}
            · streefwaarde {{ meta.weerstandsratio_streef?.toLocaleString('nl-NL') }}
          </div>
        </div>
      </div>
    </div>

    <div v-if="reserve && reserveJaren.length" class="card blok">
      <div class="blok-kop">
        <h3>Algemene reserve <span class="eenheid">stand ultimo · doorgetrokken = realisatie, gestippeld = raming · × €1.000</span></h3>
      </div>
      <div class="grafiek"><canvas ref="reserveCanvas"></canvas></div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr>
              <th scope="col">Jaar</th><th scope="col" class="num">Beginstand</th><th scope="col" class="num">Stortingen</th>
              <th scope="col" class="num">Onttrekkingen</th><th scope="col" class="num">Stand ultimo</th><th scope="col">Bron</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="j in reserveJaren" :key="j" :class="{ raming: reserve.jaren[j].soort === 'raming' }">
              <td>{{ j }}</td>
              <td class="num">{{ fmtK(reserve.jaren[j].begin) }}</td>
              <!-- Geen groen en rood: een onttrekking is geen fout, het is waar een reserve voor is. -->
              <td class="num">{{ fmtK(reserve.jaren[j].storting) }}</td>
              <td class="num">{{ fmtK(reserve.jaren[j].onttrekking) }}</td>
              <td class="num sterk">{{ fmtK(reserve.jaren[j].eind) }}</td>
              <td>{{ reserve.jaren[j].soort === 'raming' ? 'raming' : 'jaarstukken' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <dl v-if="reserve.punten?.length" class="punten">
        <div v-for="pt in reserve.punten" :key="pt.label">
          <dt>{{ pt.label }}</dt>
          <dd>{{ pt.tekst }}</dd>
        </div>
      </dl>
      <p v-if="reserve.let_op" class="tekst let-op"><strong>Let op</strong> {{ reserve.let_op }}</p>
    </div>

    <template v-if="kengetallen.length">
      <h3 class="tussenkop">BBV-kengetallen <span class="eenheid">realisatie doorgetrokken · raming gestippeld · VNG-signalering op laatste realisatie</span></h3>
      <div class="kengetal-grid">
        <div v-for="(k, i) in kengetallen" :key="k.id" class="card">
          <div class="blok-kop">
            <h3>{{ k.naam ?? k.label }} <span class="eenheid">{{ k.eenheid }}</span></h3>
            <span v-if="laatsteWaarde(k.realisatie)" class="badge"
                  :class="{ 'badge-green': signaal(k, laatsteWaarde(k.realisatie)?.waarde) === 'pos',
                            'badge-orange': signaal(k, laatsteWaarde(k.realisatie)?.waarde) === 'mid',
                            'badge-red': signaal(k, laatsteWaarde(k.realisatie)?.waarde) === 'neg' }">
              {{ kengetalTekst(laatsteWaarde(k.realisatie)!.waarde) }}
              ({{ laatsteWaarde(k.realisatie)!.jaar }})
            </span>
          </div>
          <div class="grafiek-mini">
            <canvas :ref="(el) => { if (el) kengetalCanvases[i] = el as HTMLCanvasElement }"></canvas>
          </div>
        </div>
      </div>
    </template>
  </div>

  <p v-else class="fout-tekst">Laden…</p>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.tussenkop { font-size: var(--letter-basis); font-weight: 600; margin: 4px 0 12px; }
.grafiek { height: 260px; }
.grafiek-mini { height: 150px; }
.waarschuwing { border-color: color-mix(in srgb, var(--orange) 45%, transparent); }
.meta-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; }
.meta-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.meta-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; }
.meta-sub { font-size: var(--letter-klein); color: var(--text-muted); }
.kengetal-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 16px; margin-bottom: 20px; }
.fout-tekst { color: var(--text-muted); font-size: var(--letter-gewoon); margin-top: 8px; }
.tabel-wrap { overflow-x: auto; margin-top: 14px; }
.tabel .sterk { font-weight: 600; }
.tabel tr.raming td { color: var(--text-muted); font-style: italic; }
/* Zelfde maat en kleur als de tekstregels elders in de schil; deze pagina
   had .tekst nog niet, waardoor de toelichting op body-formaat over de
   volle breedte uitliep. Een leesregel van ~80 tekens houdt een alinea
   van deze lengte leesbaar. */
/* Benoemde punten in twee kolommen in plaats van één lopende alinea:
   onder een tabel over de volle breedte oogt een smalle tekstkolom met een
   lege rechterhelft onaf, en in een cijfercontext leest een label sneller
   dan een zin die je moet uitpluizen. */
.punten { display: grid; grid-template-columns: 1fr; gap: 4px 32px; margin-top: 16px; }
/* Vast twee kolommen zodra er ruimte is: bij vier punten geeft auto-fit op
   brede schermen 3+1, en die losse vierde onderaan oogt slordig. */
@media (min-width: 760px) { .punten { grid-template-columns: 1fr 1fr; } }
.punten > div { padding: 8px 0; border-top: 1px solid var(--border); }
.punten dt { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: 0.04em;
  color: var(--text-muted); font-weight: 600; margin-bottom: 3px; }
.punten dd { margin: 0; font-size: var(--letter-gewoon); text-wrap: pretty; }
.tekst { color: var(--text-muted); font-size: var(--letter-gewoon); line-height: var(--regel-ruim);
  margin-top: 14px; text-wrap: pretty; }
/* De waarschuwing gaat over de betrouwbaarheid van de reeks, niet over de
   inhoud ervan — een eigen blokje scheelt de lezer het uitpluizen. */
.let-op { border-left: 2px solid var(--orange); padding: 2px 0 2px 12px; }
.let-op strong { color: var(--orange); font-weight: 600; }
</style>
