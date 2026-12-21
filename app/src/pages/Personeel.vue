<script setup lang="ts">
// Personeel & inhuur: wat kost het
// ambtelijk apparaat, hoeveel daarvan is inhuur, hoe verhoudt zich dat tot
// vergelijkbare gemeenten, en raamt de begroting het goed?
//
// Eén bron: de sectie STRUCTUREEL (genereer_structureel.mjs), dus voor elke
// gemeente met Iv3-cijfers. Rekenwerk en tekst in lib/personeel.ts.
//
// De opbouw volgt een vast patroon: eerst het antwoord in één zin en drie
// getallen, dan het verloop per jaar, dan de buren. Grijs; alleen een
// afwijking van de vergelijkbare gemeenten of van de raming krijgt kleur.
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, heeft, type FinData } from '@/lib/findata';
import { bedragLeesbaar } from '@/lib/bedrag';
import { PATROON_TEKST, type Structureel } from '@/lib/structureel';
import { personeelBeeld, personeelZin, type PersoneelVergelijk } from '@/lib/personeel';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import ZieOok from '@/components/ZieOok.vue';
import Terugval from '@/components/Terugval.vue';

const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const fout = ref('');

const s = computed(() => (data.value && heeft(data.value.manifest, 'structureel')
  ? (data.value.fin.STRUCTUREEL as Structureel | undefined) ?? null : null));
const b = computed(() => personeelBeeld(s.value));
const pv = computed(() => (s.value?.vergelijk as { personeel?: PersoneelVergelijk } | null | undefined)?.personeel ?? null);

const euro = (v: number | null | undefined) => (v == null ? '–' : `€ ${Math.round(v).toLocaleString('nl-NL')}`);
const pct = (v: number | null | undefined) => (v == null ? '–'
  : `${v.toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`);
const k = (v: number | null | undefined) => (v == null ? '–' : Math.round(v).toLocaleString('nl-NL'));

// Per jaar: begroot en rekening, plus het inhuurpercentage naast de mediaan
// van de vergelijkbare gemeenten. Het laatste jaar heeft vaak alleen een
// begroting; dat staat erbij zonder rekening.
const jaren = computed(() => {
  const r = b.value?.reeksen;
  if (!r?.personeel || !r.inhuur) return [];
  const alle = new Set([...Object.keys(r.personeel.prim), ...Object.keys(r.personeel.rek)]);
  return [...alle].sort().map((j) => ({
    jaar: j,
    persPrim: r.personeel!.prim[j], persRek: r.personeel!.rek[j],
    inhPrim: r.inhuur!.prim[j], inhRek: r.inhuur!.rek[j],
    pct: pv.value?.eigen[j]?.inhuur_pct ?? null,
    mediaan: pv.value?.groep[j]?.inhuur_pct?.mediaan ?? null,
  }));
});
const afw = (prim: number | undefined, rek: number | undefined) =>
  (prim != null && rek != null && Math.abs(rek - prim) >= 75 && Math.abs(rek - prim) >= 0.1 * Math.abs(prim)
    ? (rek > prim ? 'boven' : 'onder') : '');

const burenVergelijkbaar = computed(() => (pv.value?.buren ?? []).filter((x) => !x.elders));
const burenElders = computed(() => (pv.value?.buren ?? []).filter((x) => x.elders));

async function laad() {
  if (!gemeente.actief) return;
  fout.value = '';
  data.value = null;
  try {
    data.value = await laadFinData(gemeente.actief);
  } catch (e) {
    fout.value = e instanceof Error ? e.message : String(e);
  }
}
watch(() => gemeente.actief, laad, { immediate: true });
</script>

<template>
  <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>

  <div v-else-if="data && !b">
    <h1 class="section-title">Personeel & inhuur — {{ data.manifest.naam }}</h1>
    <Terugval soort="ontbreekt">
      Voor {{ data.manifest.naam }} zijn er (nog) geen Iv3-cijfers over personeel en inhuur. Ze komen uit de
      jaarrekening die de gemeente aan het CBS levert.
    </Terugval>
  </div>

  <div v-else-if="data && b">
    <h1 class="section-title">Personeel & inhuur — {{ data.manifest.naam }}</h1>
    <p class="section-sub">Jaarrekening en primitieve begroting volgens de Iv3-levering aan het CBS · × €1.000</p>

    <PaginaUitleg>
      Wat het ambtelijk apparaat kost, en welk deel daarvan inhuur is. <strong>Personeel</strong> is Iv3-categorie
      1.1, salarissen en sociale lasten van eigen medewerkers. <strong>Inhuur</strong> is categorie 3.5.1,
      ingeleend personeel. Het <strong>inhuurpercentage</strong> is inhuur gedeeld door personeel plus inhuur: het
      getal dat raad en rekenkamer gebruiken. <strong>Vergelijkbare gemeenten</strong> zijn dezelfde als op
      Structureel saldo. Gemeenten met minder dan € {{ pv?.elders_pi ?? 400 }} per inwoner aan personeel en inhuur
      hebben hun apparaat grotendeels in een werkorganisatie of gemeenschappelijke regeling; daar staan de
      loonkosten als bijdrage aan die regeling, en ze tellen niet mee in de vergelijking. Hoe gemeenten
      inhuur boeken verschilt: een opvallend laag percentage kan ook betekenen dat inhuur onder een andere
      categorie staat. De begroting is de primitieve, vóór de wijzigingen in het jaar.
    </PaginaUitleg>

    <div class="card blok">
      <p class="antwoord">{{ personeelZin(b) }}</p>
      <div class="meta-grid">
        <div>
          <div class="meta-label">Personeel en inhuur {{ b.jaar }}</div>
          <div class="meta-waarde">{{ bedragLeesbaar(b.eigen.totaal) }}</div>
          <div class="meta-sub">{{ euro(b.eigen.totaal_pi) }} per inwoner<template v-if="!b.eigen.elders && b.groep.totaal_pi">;
            vergelijkbare gemeenten {{ euro(b.groep.totaal_pi.mediaan) }}</template></div>
        </div>
        <div>
          <div class="meta-label">Inhuur</div>
          <div class="meta-waarde" :class="{ signaal: b.plekInhuur === 'boven' }">{{ pct(b.eigen.inhuur_pct) }}</div>
          <div class="meta-sub">
            <template v-if="b.eigen.elders">niet te vergelijken: apparaat grotendeels elders</template>
            <template v-else>vergelijkbare gemeenten {{ pct(b.groep.inhuur_pct?.mediaan) }}<template v-if="b.rang && b.aantal">;
              {{ b.rang }}e hoogste van {{ b.aantal }}</template></template>
          </div>
        </div>
        <div v-if="b.reeksen.inhuur">
          <div class="meta-label">Raming van de inhuur</div>
          <div class="meta-waarde" :class="{ signaal: b.reeksen.inhuur.patroon.soort === 'te_laag_geraamd' }">
            {{ bedragLeesbaar(b.reeksen.inhuur.patroon.gemiddeld_laatste4, { plus: true }) }}</div>
          <div class="meta-sub">per jaar boven de begroting, gemiddeld over vier jaar ·
            {{ PATROON_TEKST[b.reeksen.inhuur.patroon.soort] }}</div>
        </div>
      </div>
      <p v-if="b.reeksen.samen" class="tekst">
        Personeel en inhuur samen: {{ PATROON_TEKST[b.reeksen.samen.patroon.soort] }}, gemiddeld
        {{ bedragLeesbaar(b.reeksen.samen.patroon.gemiddeld_laatste4, { plus: true }) }} per jaar ten opzichte van de
        begroting. Samen lezen: een vacature die niet wordt vervuld is een meevaller op salarissen en vaak een
        tegenvaller op inhuur.
      </p>
    </div>

    <div class="card blok">
      <div class="blok-kop"><h3>Per jaar <span class="eenheid">primitieve begroting en jaarrekening · × €1.000</span></h3></div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr>
              <th scope="col">Jaar</th>
              <th scope="col" class="num">Personeel begroot</th><th scope="col" class="num">rekening</th>
              <th scope="col" class="num">Inhuur begroot</th><th scope="col" class="num">rekening</th>
              <th scope="col" class="num">Inhuur %</th><th scope="col" class="num">vergelijkbaar</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in jaren" :key="r.jaar">
              <td>{{ r.jaar }}</td>
              <td class="num stil">{{ k(r.persPrim) }}</td>
              <td class="num" :class="afw(r.persPrim, r.persRek)">{{ k(r.persRek) }}</td>
              <td class="num stil">{{ k(r.inhPrim) }}</td>
              <td class="num" :class="afw(r.inhPrim, r.inhRek)">{{ k(r.inhRek) }}</td>
              <td class="num sterk">{{ pct(r.pct) }}</td>
              <td class="num stil">{{ pct(r.mediaan) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="tekst">Een rekening die meer dan 10% en € 75.000 boven de begroting uitkomt, staat in kleur.</p>
    </div>

    <div v-if="pv?.buren.length" class="card blok">
      <div class="blok-kop"><h3>Vergelijkbare gemeenten <span class="eenheid">jaarrekening {{ b.jaar }}</span></h3></div>
      <div class="tabel-wrap">
        <table class="tabel">
          <thead>
            <tr><th scope="col">Gemeente</th><th scope="col" class="num">Per inwoner</th><th scope="col" class="num">Inhuur %</th></tr>
          </thead>
          <tbody>
            <tr class="eigen">
              <td>{{ data.manifest.naam }}</td><td class="num">{{ euro(b.eigen.totaal_pi) }}</td><td class="num">{{ pct(b.eigen.inhuur_pct) }}</td>
            </tr>
            <tr v-for="g in burenVergelijkbaar" :key="g.naam">
              <td>{{ g.naam }}</td><td class="num">{{ euro(g.totaal_pi) }}</td><td class="num">{{ pct(g.inhuur_pct) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="burenElders.length" class="tekst">
        Niet vergeleken, want het apparaat zit grotendeels in een werkorganisatie of regeling:
        {{ burenElders.map((g) => `${g.naam} (${euro(g.totaal_pi)} per inwoner)`).join(', ') }}.
      </p>
    </div>

    <ZieOok pagina="structureel">de raming van alle kostensoorten en de vergelijkbare gemeenten</ZieOok>
    <ZieOok pagina="verbonden">wat de gemeenschappelijke regelingen kosten, ook een werkorganisatie</ZieOok>
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.blok-kop h3 { font-size: 14px; font-weight: 600; }
.eenheid { font-size: 11px; color: var(--text-muted); font-weight: 400; }
.antwoord { font-size: 15px; line-height: var(--regel-ruim); margin: 0 0 16px; text-wrap: pretty; }
.meta-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; }
.meta-label { font-size: 11px; text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.meta-waarde { font-size: 22px; font-weight: 700; margin: 4px 0; }
.meta-sub { font-size: 12px; color: var(--text-muted); }
.signaal { color: color-mix(in srgb, var(--orange) 80%, var(--text)); }
.tabel-wrap { overflow-x: auto; }
.tabel .sterk { font-weight: 600; }
.tabel td.stil { color: var(--text-muted); }
.tabel td.boven { color: color-mix(in srgb, var(--orange) 80%, var(--text)); font-weight: 600; }
.tabel tr.eigen td { font-weight: 600; }
.tekst { color: var(--text-muted); font-size: 12.5px; line-height: var(--regel-ruim); margin-top: 14px; text-wrap: pretty; }
</style>
