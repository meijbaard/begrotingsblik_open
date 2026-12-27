<script setup lang="ts">
// De startpagina van een gemeente zonder verwerkte jaarstukken. Alles hier komt
// uit de Iv3-leveringen aan het CBS: waar het geld naartoe gaat, per inwoner.
import { computed, ref } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import Terugval from '@/components/Terugval.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import { bedragLeesbaar } from '@/lib/bedrag';
import {
  laadIv3Gemeente, laadIv3Taakvelden, laadLandelijk, hoofdgroepTotalen, inwonersVan, jarenMet, levering, perInwoner,
  totaal, OntbrekendeData, VERSLAGSOORT_LABEL,
  type Iv3Gemeente, type Iv3GemeenteInfo, type Iv3Taakvelden, type Verslagsoort,
} from '@/lib/iv3';

const gemeente = useGemeente();
const domeinen = [
  { naam: 'jeugdlokaal', titel: 'Jeugd', tekst: 'Hoeveel jongeren krijgen hulp, en welke?' },
  { naam: 'wmogebruik', titel: 'Wmo', tekst: 'Wie krijgt hulp thuis, en hoe is dat in de wijken?' },
  { naam: 'gezondheid', titel: 'Gezondheid', tekst: 'Hoe gaat het met de inwoners?' },
  { naam: 'participatie', titel: 'Werk en inkomen', tekst: 'Uitkeringen, werk en wat het kost.' },
  { naam: 'wonen', titel: 'Wonen', tekst: 'Huizen, bouw en huur.' },
  { naam: 'stikstof', titel: 'Landelijk gebied', tekst: 'Natuur, water en landbouw.' },
];
const status = ref<'laden' | 'klaar' | 'ontbreekt' | 'fout'>('laden');
const fout = ref('');
const g = ref<Iv3Gemeente | null>(null);
const tv = ref<Iv3Taakvelden | null>(null);
const info = ref<Iv3GemeenteInfo | null>(null);

async function laad() {
  const code = gemeente.huidige?.code ?? '';
  try {
    const [d, t, i] = await Promise.all([laadIv3Gemeente(code), laadIv3Taakvelden(), laadLandelijk()]);
    g.value = d; tv.value = t;
    info.value = i.gemeenten.find((x) => x.code === code) ?? null;
    keuze.value = opties.value[0]?.sleutel ?? '';
    status.value = info.value && opties.value.length ? 'klaar' : 'ontbreekt';
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
    status.value = e instanceof OntbrekendeData ? 'ontbreekt' : 'fout';
  }
}

// ── Eén levering kiezen: de jongste begroting voorop ─────────────────────────
const keuze = ref('');
const opties = computed(() => {
  if (!g.value) return [];
  const uit = (['begroting', 'jaarrekening'] as Verslagsoort[])
    .flatMap((soort) => jarenMet(g.value!, soort).map((jaar) => ({ sleutel: `${soort}-${jaar}`, soort, jaar })));
  return uit.sort((a, b) => b.jaar - a.jaar || a.soort.localeCompare(b.soort));
});
const gekozen = computed(() => opties.value.find((o) => o.sleutel === keuze.value) ?? null);
const beeld = computed(() => {
  const o = gekozen.value;
  const lev = o && g.value ? levering(g.value, o.jaar, o.soort) : null;
  if (!o || !lev || !tv.value) return null;
  const inw = inwonersVan(info.value, o.jaar);
  const som = totaal(lev.taakvelden);
  const rijen = Object.entries(hoofdgroepTotalen(lev.taakvelden, tv.value))
    .map(([id, b]) => ({
      id, naam: tv.value!.hoofdgroepen[id] ?? id, l: b.l, b: b.b,
      lInw: perInwoner(b.l, inw), nInw: perInwoner(b.l - b.b, inw), deel: som.l > 0 ? (100 * b.l) / som.l : 0,
    }))
    .sort((a, b) => b.l - a.l);
  return { inw, som, lInw: perInwoner(som.l, inw), rijen, plaatsing: lev.plaatsing,
    geschat: info.value?.inwoners_geschat.includes(String(o.jaar)) ?? false };
});
const grootste = computed(() => Math.max(1, ...(beeld.value?.rijen ?? []).map((r) => r.l)));
const zin = computed(() => {
  const b = beeld.value; const o = gekozen.value;
  if (!b || !o || b.lInw == null) return '';
  const top = b.rijen[0];
  const werkwoord = o.soort === 'begroting' ? 'begroot' : 'gaf';
  const eind = o.soort === 'begroting' ? '' : ' uit';
  return `${gemeente.huidige?.naam} ${werkwoord} in ${o.jaar} ${bedragLeesbaar(b.som.l)}${eind}: ${euro(b.lInw)} per inwoner. `
    + `Het meeste gaat naar ${top.naam.charAt(0).toLowerCase()}${top.naam.slice(1)} (${Math.round(top.deel)}%).`;
});
const euro = (v: number | null) => (v == null ? '–' : `${v < 0 ? '−' : ''}€\u00a0${Math.abs(v).toLocaleString('nl-NL')}`);

laad();
</script>

<template>
  <div>
    <h1 class="section-title">{{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      {{ gemeente.huidige?.provincie }}<template v-if="beeld?.inw"> · {{ beeld.inw.toLocaleString('nl-NL') }} inwoners</template>
    </p>

    <p v-if="status === 'laden'" class="tekst">Laden…</p>
    <Terugval v-else-if="status === 'fout'" soort="fout">{{ fout }}</Terugval>
    <Terugval v-else-if="status === 'ontbreekt'">Voor deze gemeente heeft het CBS geen bruikbare levering.</Terugval>
    <template v-else>
      <p v-if="zin" class="zin">{{ zin }}</p>

      <section v-if="beeld" class="card blok">
        <div class="blok-kop">
          <h2>Waar gaat het geld naartoe?</h2>
          <select v-model="keuze" class="keuze" aria-label="Jaar en stuk">
            <option v-for="o in opties" :key="o.sleutel" :value="o.sleutel">{{ o.jaar }} · {{ VERSLAGSOORT_LABEL[o.soort] }}</option>
          </select>
        </div>
        <div class="tabel-wrap"><table class="tabel">
          <thead><tr>
            <th scope="col">Onderwerp</th><th scope="col" class="balkkolom"><span class="onzichtbaar">Aandeel</span></th>
            <th scope="col" class="num">Lasten</th><th scope="col" class="num">Baten</th>
            <th scope="col" class="num">Lasten per inwoner</th><th scope="col" class="num">Netto per inwoner</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in beeld.rijen" :key="r.id">
              <td>{{ r.naam }}</td>
              <td class="balkkolom" aria-hidden="true"><span class="balk" :style="{ width: `${Math.max(0, (100 * r.l) / grootste)}%` }" /></td>
              <td class="num">{{ bedragLeesbaar(r.l) }}</td><td class="num">{{ bedragLeesbaar(r.b) }}</td>
              <td class="num">{{ euro(r.lInw) }}</td><td class="num">{{ euro(r.nInw) }}</td>
            </tr>
            <tr class="totaal">
              <td>Totaal</td><td /><td class="num">{{ bedragLeesbaar(beeld.som.l) }}</td>
              <td class="num">{{ bedragLeesbaar(beeld.som.b) }}</td><td class="num">{{ euro(beeld.lInw) }}</td>
              <td class="num">{{ euro(perInwoner(beeld.som.l - beeld.som.b, beeld.inw)) }}</td>
            </tr>
          </tbody>
        </table></div>
        <p class="tekst">
          Netto is lasten min baten. Bij bestuur en ondersteuning is dat negatief: daar komt het geld van het Rijk en
          de belastingen binnen.
          <template v-if="beeld.geschat"> Het inwonertal van {{ gekozen?.jaar }} is er nog niet; dit rekent met het laatst bekende.</template>
          <template v-if="beeld.plaatsing === 1"> Dit is de eerste levering aan het CBS; correcties kunnen nog volgen.</template>
        </p>
        <Cijferuitleg v-if="g" :duiding="g.duiding" map="iv3" />
      </section>

      <div class="verder">
        <RouterLink class="card verder-kaart" :to="{ name: 'benchmark' }">
          <strong>Vergelijken</strong><span>Wat geven gemeenten uit die op {{ gemeente.huidige?.naam }} lijken?</span>
        </RouterLink>
        <RouterLink class="card verder-kaart" :to="{ name: 'analyse' }">
          <strong>Over- &amp; onderschrijding</strong><span>Waar komt de rekening elk jaar boven de begroting uit?</span>
        </RouterLink>
        <RouterLink v-for="d in domeinen" :key="d.naam" class="card verder-kaart" :to="{ name: d.naam }">
          <strong>{{ d.titel }}</strong><span>{{ d.tekst }}</span>
        </RouterLink>
      </div>
      <p class="tekst">
        De cijfers van {{ gemeente.huidige?.naam }} komen uit landelijke bronnen, zoals het CBS, het RIVM en DUO. Voor
        {{ gemeente.lijst.length }} gemeenten zijn ook de eigen begrotingen en jaarstukken verwerkt; die hebben meer
        pagina's over geld.
      </p>
    </template>
  </div>
</template>

<style scoped>
.zin { font-size: var(--letter-groot); line-height: var(--regel-ruim); max-width: 68ch; margin: 0 0 18px; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.blok-kop h2 { font-size: var(--letter-basis); font-weight: 600; }
.keuze { padding: 6px 8px; font-size: var(--letter-klein); color: var(--text); background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.balkkolom { width: 22%; min-width: 80px; }
.balk { display: block; height: 10px; background: var(--serie-1); border-radius: 2px; }
.totaal td { font-weight: 600; border-top: 1px solid var(--border-sterk); }
.tekst { color: var(--text-muted); font-size: var(--letter-gewoon); margin: 10px 0 0; max-width: var(--maat); }
.verder { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
.verder-kaart { display: flex; flex-direction: column; gap: 4px; color: var(--text); text-decoration: none; }
.verder-kaart:hover { background: var(--hover); }
.verder-kaart span { font-size: var(--letter-gewoon); color: var(--text-muted); }
.onzichtbaar { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
</style>
