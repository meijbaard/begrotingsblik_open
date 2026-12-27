<script setup lang="ts">
// Het lijf van een pagina in Wmo, Afval, Inclusie of Gezondheid: per
// indicator een kaart met het eigen cijfer, de vergelijkingen en het verloop;
// daaronder de regiokaart en een vergelijkingstabel.
//
// WAAROM ÉÉN ONDERDEEL VOOR TIEN PAGINA'S
//   De vier domeinen delen één datacontract (scripts/fetch_sociaal.py). Wat
//   per pagina verschilt, is welke indicatoren er staan en welke uitleg erbij
//   hoort; dat geeft de pagina mee. Zo gedraagt een vergelijking zich op elke
//   pagina hetzelfde, en wordt een fout op één plek hersteld.
//
// WAARMEE VERGELEKEN WORDT
//   Nederland, de provincie en de GGD-regio zijn cijfers van de bron zelf.
//   Voor Regio Amersfoort en voor gemeenten van dezelfde omvang bestaat geen
//   eigen cijfer; daar staat de mediaan van de andere leden, zonder de eigen
//   gemeente. Dezelfde regel als op Vroege signalen (Jeugd). De groepen komen
//   uit dezelfde bron als bij Jeugd (gebruikJeugdKeuze); de jeugdzorgregio
//   laten we hier weg, want die indeling zegt niets over afval of de Wmo.
//
// GEEN TOTAALSCORE
//   Een kaart zegt per indicator of de gemeente gunstiger of ongunstiger ligt
//   dan Nederland (of de GGD-regio), in de richting van die indicator. Er wordt
//   nooit opgeteld of gemiddeld over indicatoren heen.
import { ref, computed, watch } from 'vue';
import { gebruikGrafieken } from '@/lib/grafiek';
import { gebruikJeugdKeuze } from '@/lib/jeugdkeuze';
import {
  laadSociaal, laatste, laatsteGedeeld, sociaalWaarde, mediaan, oordeel, buitenInterval, toon, NEDERLAND, OntbrekendeData,
  oordeelTelling, tellingZin,
  type Domein, type SociaalData,
} from '@/lib/sociaal';
import { PROVINCIE_CODE } from '@/lib/landelijk';
import Terugval from '@/components/Terugval.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import RegioKaart from '@/components/RegioKaart.vue';

/** aantal: een absoluut aantal (leerlingen, woningen). Dan alleen het eigen
 *  verloop: 1.480 leerlingen naast 1,3 miljoen voor Nederland zegt niets. */
export interface Blok { sleutel: string; uitleg?: string; aantal?: boolean }
export interface Thema { id: string; naam: string; blokken: Blok[]; kaart?: string[] }

const props = defineProps<{
  domein: Domein;
  themas: Thema[];
  /** Kop boven de regiokaart. */
  kaartKop?: string;
}>();

const { maak, wis } = gebruikGrafieken();
const k = gebruikJeugdKeuze();
const data = ref<SociaalData | null>(null);
const ontbreekt = ref(false);
const fout = ref('');
const themaId = ref(props.themas[0]?.id ?? '');
// Geen grenzenbestand (zie RegioKaart): dan geen kaartblok.
const geenKaart = ref(false);
const thema = computed(() => props.themas.find((t) => t.id === themaId.value) ?? props.themas[0]);

const code = computed(() => k.code.value);
const naam = computed(() => (code.value ? data.value?.gebieden[code.value]?.naam : null) ?? k.gemeente.huidige?.naam ?? '');
const buiten = computed(() => !!data.value && !!k.regios.value && (!code.value || !data.value.gebieden[code.value]));

const provincie = computed(() => (code.value ? data.value?.gebieden[code.value]?.provincie : undefined) ?? null);
const provCode = computed(() => (provincie.value && data.value?.gebieden[PROVINCIE_CODE[provincie.value]] ? PROVINCIE_CODE[provincie.value] : null));
const ggdCode = computed(() => {
  const g = code.value ? data.value?.gebieden[code.value]?.ggdregio : undefined;
  return g && data.value?.gebieden[g] ? g : null;
});
const ggdNaam = computed(() => (ggdCode.value ? data.value?.gebieden[ggdCode.value]?.naam : null) ?? null);

// ── Vergelijkingsgroepen ──────────────────────────────────────────────────
type Soort = 'regio' | 'omvang' | 'provincie';
const groepen = computed(() => {
  const uit: { soort: Soort; naam: string; leden: string[] }[] = k.groepen.value
    .filter((g) => g.soort !== 'jeugdregio')
    .map((g) => ({ soort: g.soort as Soort, naam: g.naam, leden: g.leden.filter((c) => data.value?.gebieden[c]) }));
  if (provincie.value && data.value) {
    const leden = Object.entries(data.value.gebieden)
      .filter(([, g]) => g.soort === 'gemeente' && g.provincie === provincie.value).map(([c]) => c);
    if (leden.length > 1) uit.push({ soort: 'provincie', naam: `Gemeenten in ${provincie.value}`, leden });
  }
  return uit.filter((g) => g.leden.length > 1);
});
const anderen = (soort: Soort) => (groepen.value.find((g) => g.soort === soort)?.leden ?? []).filter((c) => c !== code.value);
const groepNaam = (soort: Soort) => groepen.value.find((g) => g.soort === soort)?.naam ?? null;
const keuze = ref<Soort>('regio');
const gekozen = computed(() => groepen.value.find((g) => g.soort === keuze.value) ?? groepen.value[0] ?? null);
watch(() => k.gemeente.actief, () => { keuze.value = 'regio'; });

// ── De kaarten ────────────────────────────────────────────────────────────
const veld = (s: string) => data.value?.metadata.velden[s];
const kaarten = computed(() => (thema.value?.blokken ?? []).filter((b) => veld(b.sleutel)).map((b) => {
  const v = veld(b.sleutel)!;
  const eigen = laatste(data.value, code.value, b.sleutel);
  // Zonder eigen cijfer (Kaag en Braassem levert de Wmo-cliënten niet aan het
  // CBS) toch de buren laten zien: dan het jongste jaar waarin de regio of de
  // provincie wél cijfers heeft. Anders bleef de hele kaart leeg, ook de
  // mediaan van de regio die er gewoon is.
  const p = eigen?.periode.code
    ?? laatsteGedeeld(data.value, b.sleutel, [...anderen('regio'), ...anderen('provincie')])?.code ?? null;
  const w = (c: string | null) => (p && c ? sociaalWaarde(data.value, c, b.sleutel, p) : null);
  const interval = p && code.value ? data.value?.gebieden[code.value]?.interval?.[b.sleutel]?.[p] ?? null : null;
  const nl = w(NEDERLAND);
  const ggd = w(ggdCode.value);
  const ref_ = ggd ?? nl ?? (p ? mediaan(anderen('provincie').map((c) => w(c))) : null);
  const refNaam = ggd != null ? ggdNaam.value : nl != null ? 'Nederland' : `de ${(groepNaam('provincie') ?? 'Regio').replace(/^./, (c) => c.toLowerCase())} (mediaan)`;
  let uitspraak: string | null = null;
  if (interval && ref_ != null) {
    uitspraak = buitenInterval(interval, ref_)
      ? `verschil met ${refNaam} buiten de onzekerheid` : `geen aantoonbaar verschil met ${refNaam}`;
  }
  const o = b.aantal ? null : interval && ref_ != null && !buitenInterval(interval, ref_) ? 'gelijk' : oordeel(eigen?.waarde, ref_, v.richting);
  return {
    ...b, veld: v, eigen, interval, nl, ggd, refNaam, oordeel: o, uitspraak, periode: p,
    periodeLabel: p ? data.value?.metadata.perioden[b.sleutel]?.find((x) => x.code === p)?.label ?? null : null,
    provincie: w(provCode.value),
    regio: p ? mediaan(anderen('regio').map((c) => w(c))) : null,
    omvang: p ? mediaan(anderen('omvang').map((c) => w(c))) : null,
    heeftTrend: !!(code.value && data.value?.gebieden[code.value]?.trend?.[b.sleutel]),
  };
}));
// De kernzin boven de kaarten (eerst de conclusie,
// dan de cijfers). Alleen een telling; nooit een totaalscore.
const telling = computed(() => oordeelTelling(kaarten.value));
const OORDEEL: Record<string, { tekst: string; klasse: string }> = {
  gunstig: { tekst: 'gunstiger', klasse: 'badge-green' },
  ongunstig: { tekst: 'ongunstiger', klasse: 'badge-orange' },
  gelijk: { tekst: 'vergelijkbaar', klasse: 'badge-grijs' },
};

const kaartIndicatoren = computed(() => thema.value?.kaart ?? (thema.value?.blokken ?? []).filter((b) => !b.aantal).map((b) => b.sleutel).filter((s) => veld(s)));
// De vergelijkingstabel alleen over cijfers die zich laten vergelijken.
const vergelijkbaar = computed(() => kaarten.value.filter((kt) => !kt.aantal));

// ── Vergelijkingstabel ────────────────────────────────────────────────────
const rijen = computed(() => (gekozen.value?.leden ?? []).map((c) => ({
  code: c, naam: data.value?.gebieden[c]?.naam ?? c, eigen: c === code.value,
  w: Object.fromEntries(kaarten.value.map((kt) => [kt.sleutel, kt.periode ? sociaalWaarde(data.value, c, kt.sleutel, kt.periode) : null])),
})).filter((r) => r.eigen || Object.values(r.w).some((v) => v != null))
  .sort((a, b) => a.naam.localeCompare(b.naam, 'nl')));
const groepMediaan = computed(() => Object.fromEntries(kaarten.value.map((kt) => [kt.sleutel,
  kt.periode ? mediaan((gekozen.value?.leden ?? []).filter((c) => c !== code.value)
    .map((c) => sociaalWaarde(data.value, c, kt.sleutel, kt.periode!))) : null])));
// Heeft de eigen gemeente op deze pagina geen enkel cijfer, dan zeggen we dat
// één keer bovenaan, in plaats van elke kaart 'niet gepubliceerd' te laten
// roepen zonder uitleg.
const nietsEigen = computed(() => kaarten.value.length > 0 && kaarten.value.every((kt) => !kt.eigen));

// ── Grafieken ─────────────────────────────────────────────────────────────
const canvassen = ref<Record<string, HTMLCanvasElement | null>>({});
const zetCanvas = (s: string) => (el: unknown) => { canvassen.value[s] = el as HTMLCanvasElement | null; };
const kleur = (n: string) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const reeksVan = (c: string | null, s: string, ps: string[], bak: 'reeks' | 'trend') =>
  ps.map((p) => (c ? data.value?.gebieden[c]?.[bak]?.[s]?.[p] ?? null : null));
const lijn = (label: string, d: (number | null)[], token: string, streep = false) => ({
  label, data: d, borderColor: kleur(token), backgroundColor: kleur(token), borderWidth: 2,
  pointRadius: streep ? 0 : 2.5, spanGaps: true, ...(streep ? { borderDash: [5, 4] } : {}),
});

function teken() {
  wis();
  if (!data.value || !code.value) return;
  for (const kt of kaarten.value) {
    const c = canvassen.value[kt.sleutel];
    if (!c) continue;
    const e = kt.veld.eenheid;
    const ps = (data.value.metadata.perioden[kt.sleutel] ?? [])
      .filter((p) => sociaalWaarde(data.value, code.value, kt.sleutel, p.code) != null);
    const opties = (as: 'x' | 'y') => ({
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index' as const, intersect: false },
      scales: { [as]: { beginAtZero: !e.startsWith('km') && !e.startsWith('%'), ticks: { callback: (v: unknown) => toon(Number(v), e) } } },
      plugins: { tooltip: { callbacks: { label: (x: any) => `${x.dataset.label ?? x.label}: ${toon(as === 'y' ? x.parsed.y : x.parsed.x, e)}` } } },
    });
    if (ps.length > 1) {
      const codes = ps.map((p) => p.code);
      const sets = [lijn(naam.value, reeksVan(code.value, kt.sleutel, codes, 'reeks'), '--serie-1')];
      if (kt.aantal) {
        maak(c, { type: 'line', data: { labels: ps.map((p) => p.label), datasets: sets },
          options: { ...opties('y'), plugins: { ...opties('y').plugins, legend: { display: false } } } as any });
        continue;
      }
      if (codes.some((p) => sociaalWaarde(data.value, NEDERLAND, kt.sleutel, p) != null)) sets.push(lijn('Nederland', reeksVan(NEDERLAND, kt.sleutel, codes, 'reeks'), '--serie-3'));
      if (provCode.value && codes.some((p) => sociaalWaarde(data.value, provCode.value, kt.sleutel, p) != null)) {
        sets.push(lijn(`Provincie ${provincie.value}`, reeksVan(provCode.value, kt.sleutel, codes, 'reeks'), '--serie-4'));
      }
      for (const [s, t] of [['regio', '--serie-2'], ['omvang', '--serie-5']] as const) {
        const n = groepNaam(s);
        if (n) sets.push(lijn(`${n} (mediaan)`, codes.map((p) => mediaan(anderen(s).map((x) => sociaalWaarde(data.value, x, kt.sleutel, p)))), t, true));
      }
      maak(c, { type: 'line', data: { labels: ps.map((p) => p.label), datasets: sets }, options: opties('y') as any });
    } else if (kt.heeftTrend) {
      const tp = data.value.metadata.perioden[`${kt.sleutel}@trend`] ?? [];
      const codes = tp.map((p) => p.code);
      maak(c, { type: 'line', data: { labels: tp.map((p) => p.label), datasets: [
        lijn(`${naam.value} (modelschatting)`, reeksVan(code.value, kt.sleutel, codes, 'trend'), '--serie-1'),
        lijn('Nederland (modelschatting)', reeksVan(NEDERLAND, kt.sleutel, codes, 'trend'), '--serie-3'),
      ] }, options: opties('y') as any });
    } else {
      const r: [string, number | null, string][] = [[naam.value, kt.eigen?.waarde ?? null, '--serie-1']];
      if (kt.ggd != null) r.push([ggdNaam.value ?? 'GGD-regio', kt.ggd, '--serie-4']);
      if (groepNaam('regio')) r.push([`${groepNaam('regio')} (mediaan)`, kt.regio, '--serie-2']);
      if (groepNaam('omvang')) r.push(['Vergelijkbare gemeenten (mediaan)', kt.omvang, '--serie-5']);
      if (kt.nl != null) r.push(['Nederland', kt.nl, '--serie-3']);
      maak(c, { type: 'bar', data: { labels: r.map((x) => x[0]),
        datasets: [{ label: kt.veld.label, data: r.map((x) => x[1]), backgroundColor: r.map((x) => kleur(x[2])) }] },
      options: { ...opties('x'), indexAxis: 'y', plugins: { ...opties('x').plugins, legend: { display: false } } } as any });
    }
  }
}

async function laad() {
  await k.laad();
  try { data.value = await laadSociaal(props.domein); } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = true;
    else fout.value = e instanceof Error ? e.message : String(e);
  }
}
laad();
watch([data, thema, code, groepen, canvassen], () => teken(), { deep: true, flush: 'post' });

defineExpose({ data, code });
</script>

<template>
  <div>
    <Terugval v-if="fout || k.fout.value" soort="fout">{{ fout || k.fout.value }}</Terugval>
    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      De cijfers zijn nog niet opgehaald.
    </Terugval>
    <Terugval v-else-if="buiten" soort="ontbreekt" badge="Buiten de selectie">
      {{ k.gemeente.huidige?.naam }} staat niet in de selectie van deze cijfers.
    </Terugval>

    <template v-else-if="data && code">
      <div v-if="themas.length > 1" class="pillen" role="group" aria-label="Thema">
        <button v-for="t in themas" :key="t.id" class="pil" :class="{ actief: thema?.id === t.id }"
                :aria-pressed="thema?.id === t.id" @click="themaId = t.id">{{ t.naam }}</button>
      </div>
      <slot name="boven" :data="data" :code="code" />
      <p v-if="nietsEigen" class="geen-eigen" role="note">
        Het CBS publiceert deze cijfers niet voor {{ naam }}: de gemeente levert ze niet aan de bron
        (bij de Wmo is dat de Gemeentelijke Monitor Sociaal Domein). Hieronder staan daarom
        {{ groepNaam('regio') ? `de cijfers van ${groepNaam('regio')}` : 'de cijfers van de regio' }} en van
        vergelijkbare gemeenten, zodat je wel ziet waar de omgeving staat. Zodra de gemeente aanlevert, verschijnen de eigen cijfers hier vanzelf.
      </p>

      <p v-if="telling" class="kernzin">{{ tellingZin(telling, naam) }}</p>
      <div class="raster">
        <div v-for="kt in kaarten" :key="kt.sleutel" class="card blok">
          <div class="blok-kop">
            <h3>{{ kt.veld.label }}</h3>
            <span v-if="kt.eigen" class="badge badge-blue">{{ kt.eigen.periode.label }}</span>
            <span v-else-if="kt.periodeLabel" class="badge badge-grijs">buren {{ kt.periodeLabel }}</span>
            <span v-if="kt.oordeel" class="badge" :class="OORDEEL[kt.oordeel].klasse"
                  :title="`In de richting van deze indicator, tegen ${kt.refNaam}`">
              {{ OORDEEL[kt.oordeel].tekst }} dan {{ kt.refNaam }}
            </span>
          </div>
          <div class="kpi">
            <span class="kpi-waarde">{{ kt.eigen ? toon(kt.eigen.waarde, kt.veld.eenheid) : 'niet gepubliceerd' }}
              <span v-if="kt.interval" class="kpi-interval">({{ toon(kt.interval[0], kt.veld.eenheid) }} – {{ toon(kt.interval[1], kt.veld.eenheid) }})</span>
            </span>
            <span class="kpi-noot">{{ kt.uitleg ?? kt.veld.duiding.wat }}</span>
            <span v-if="kt.uitspraak" class="kpi-noot"><strong>{{ kt.uitspraak }}</strong></span>
          </div>
          <details v-if="kt.periode && !kt.aantal" class="vergelijk">
            <summary>Vergeleken met regio en land</summary>
            <dl class="naast">
              <div v-if="kt.ggd != null"><dt>{{ ggdNaam }}</dt><dd>{{ toon(kt.ggd, kt.veld.eenheid) }}</dd></div>
              <div v-if="groepNaam('regio')"><dt>{{ groepNaam('regio') }}</dt><dd>{{ toon(kt.regio, kt.veld.eenheid) }}</dd></div>
              <div v-if="groepNaam('omvang')"><dt>Vergelijkbare gemeenten</dt><dd>{{ toon(kt.omvang, kt.veld.eenheid) }}</dd></div>
              <div v-if="kt.provincie != null"><dt>Provincie {{ provincie }}</dt><dd>{{ toon(kt.provincie, kt.veld.eenheid) }}</dd></div>
              <div v-if="kt.nl != null"><dt>Nederland</dt><dd>{{ toon(kt.nl, kt.veld.eenheid) }}</dd></div>
            </dl>
          </details>
          <div class="grafiek"><canvas :ref="zetCanvas(kt.sleutel)" /></div>
          <p v-if="kt.heeftTrend && (data.metadata.perioden[kt.sleutel]?.length ?? 0) <= 1" class="voet">
            Het verloop is de modelschatting van het RIVM; die geeft voor {{ naam }} een iets ander getal dan de enquête hierboven.
          </p>
          <Cijferuitleg map="sociaal" :duiding="kt.veld.duiding" kop="Hoe is dit geteld?" />
        </div>
      </div>

      <div v-if="!geenKaart && kaartIndicatoren.length" class="card blok">
        <div class="blok-kop"><h3>{{ kaartKop ?? 'Op de kaart: de regio' }}</h3></div>
        <RegioKaart :data="data" :indicatoren="kaartIndicatoren" :eigen="code"
                  :regio-leden="groepen.find((g) => g.soort === 'regio')?.leden ?? []" @geen-kaart="geenKaart = true" />
      </div>

      <div class="card blok" v-if="groepen.length && vergelijkbaar.length">
        <div class="blok-kop"><h3>Vergelijken</h3></div>
        <div class="pillen" role="group" aria-label="Vergelijkingsgroep">
          <button v-for="g in groepen" :key="g.soort" class="pil" :class="{ actief: gekozen?.soort === g.soort }"
                  @click="keuze = g.soort">{{ g.naam }}</button>
        </div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr>
                <th>Gemeente</th>
                <th v-for="kt in vergelijkbaar" :key="kt.sleutel" class="num">{{ kt.veld.label }}<br><span class="sub">{{ kt.eigen?.periode.label }}</span></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in rijen" :key="r.code" :class="{ eigen: r.eigen }">
                <td>{{ r.naam }}</td>
                <td v-for="kt in vergelijkbaar" :key="kt.sleutel" class="num">{{ toon(r.w[kt.sleutel], kt.veld.eenheid) }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <th>Mediaan van de anderen</th>
                <th v-for="kt in vergelijkbaar" :key="kt.sleutel" class="num">{{ toon(groepMediaan[kt.sleutel], kt.veld.eenheid) }}</th>
              </tr>
              <tr v-if="vergelijkbaar.some((kt) => kt.nl != null)">
                <th>Nederland</th>
                <th v-for="kt in vergelijkbaar" :key="kt.sleutel" class="num">{{ toon(kt.nl, kt.veld.eenheid) }}</th>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="voet">
          Elke indicator in het laatste jaar waarvoor {{ naam }} een cijfer heeft. Nederland, de provincie
          en de GGD-regio zijn cijfers van de bron zelf; voor de groepen staat de mediaan van de andere
          gemeenten. Een streep: niet gepubliceerd.
        </p>
      </div>

      <slot :data="data" :code="code" />
      <p class="bron">{{ data.metadata.bron }} · opgehaald {{ data.metadata.gegenereerd_op }}</p>
    </template>
    <p v-else-if="!ontbreekt && !fout" class="leeg">Laden…</p>
  </div>
</template>

<style scoped>
.raster { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 400px), 1fr)); gap: 20px; margin-bottom: 20px; }
.raster .blok { margin-bottom: 0; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; flex-wrap: wrap; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.kpi { display: flex; flex-direction: column; gap: 2px; margin: 8px 0 12px; }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 600; font-variant-numeric: tabular-nums; }
.kpi-noot { font-size: var(--letter-klein); color: var(--text-muted); }
.kpi-interval { font-size: var(--letter-gewoon); font-weight: 400; color: var(--text-muted); }
.naast { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 6px 14px; margin: 0 0 12px; }
.naast div { display: flex; justify-content: space-between; gap: 8px; font-size: var(--letter-klein); border-bottom: 1px solid var(--border); padding-bottom: 3px; }
.naast dt { color: var(--text-muted); }
.naast dd { font-variant-numeric: tabular-nums; font-weight: 600; }
.grafiek { height: 220px; margin-bottom: 8px; }
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; }
.vergelijk { margin: 0 0 12px; }
.vergelijk summary { font-size: var(--letter-klein); color: var(--text-muted); cursor: pointer; margin-bottom: 6px; }
.pillen { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 12px; }
.tabel tr.eigen td { font-weight: 600; }
.tabel .sub { font-weight: 400; text-transform: none; letter-spacing: 0; }
.tabel tfoot th { font-size: var(--letter-gewoon); font-weight: 500; padding: 6px 8px; border-top: 1px solid var(--border); text-align: left; }
.tabel tfoot th.num { text-align: right; font-variant-numeric: tabular-nums; }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; max-width: var(--maat); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
.geen-eigen { margin: 0 0 14px; padding: 10px 12px; border-left: 3px solid var(--accent);
  background: var(--surface); border-radius: var(--hoek-sm); font-size: var(--letter-gewoon); line-height: var(--regel-ruim); max-width: 90ch; }
</style>
