<script setup lang="ts">
// Over- & onderschrijding: realisatie vs begroting-na-wijziging per
// programma, met de duidingsteksten uit de jaarstukken (capability
// 'duiding'). Zonder begrotingNW of jaarrekening: nette melding.
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, type FinData } from '@/lib/findata';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import ZieOok from '@/components/ZieOok.vue';
import Terugval from '@/components/Terugval.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import Begrip from '@/components/Begrip.vue';
import { bedragK } from '@/lib/bedrag';
import {
  laadIv3Index, laadIv3Taakvelden, laadIv3Gemeente, naarKlassiek, realisatiegraad,
  levering, jarenMet, sorteerCodes, taakveldNaam, structureelBoven, structureelZin, OntbrekendeData,
  type Iv3Index, type Iv3Taakvelden, type Iv3Gemeente,
} from '@/lib/iv3';

const gemeente = useGemeente();
const data = ref<FinData | null>(null);
const fout = ref('');
const jaar = ref('');

const jaren = computed(() => {
  const jr = data.value?.fin.BASE_FIN.jaarrekening ?? {};
  const nw = data.value?.fin.BASE_FIN.begrotingNW ?? {};
  return Object.keys(jr).filter((j) => j in nw).sort();
});
const duiding = computed(() =>
  ((data.value?.fin.DUIDING ?? {}) as Record<string, Record<string, string>>)[jaar.value] ?? {});

const rijen = computed(() => {
  if (!data.value || !jaar.value) return [];
  const jr = (data.value.fin.BASE_FIN.jaarrekening as Record<string, Record<string, { l: number; b: number }>>)[jaar.value] ?? {};
  const nw = (data.value.fin.BASE_FIN.begrotingNW as Record<string, Record<string, { l: number; b: number }>>)[jaar.value] ?? {};
  return (data.value.fin.PROGRAMMAS ?? [])
    .filter((p) => jr[p.id] && nw[p.id])
    .map((p) => {
      const afwL = jr[p.id].l - nw[p.id].l;
      // Geen percentage op een kleine of negatieve basis. Onder €500k begroot
      // wordt elk verschil optisch dramatisch (+306% op €51k), en bij een
      // negatieve basis (dekkingsprogramma's boeken lasten weleens negatief)
      // draait het teken om: een stíjging van de lasten kleurde dan groen.
      // Het absolute bedrag ernaast blijft gewoon staan — dat is dan het getal.
      const pct = nw[p.id].l >= 500 ? (100 * afwL) / nw[p.id].l : null;
      return { id: p.id, naam: p.naam, begroot: nw[p.id].l, werkelijk: jr[p.id].l,
        afwijking: afwL, pct, duiding: duiding.value[p.id] ?? '' };
    });
});

const fmtK = bedragK;
const fmtPct = (v: number | null) =>
  v == null ? '–' : (v > 0 ? '+' : '') + v.toLocaleString('nl-NL', { maximumFractionDigits: 1 }) + '%';
// Drempels: >5% erboven rood, 2-5% oranje.
// Zonder percentage (kleine/negatieve basis) ook geen kleuroordeel.
// Binnen budget krijgt geen kleur: grijs is de basis, kleur is voor wat
// aandacht vraagt. Vroeger was dat groen, en
// dan had elke rij een kleur.
const klasse = (pct: number | null) =>
  pct == null ? '' : (pct > 5 ? 'neg' : pct > 2 ? 'mid' : pct < -10 ? 'mid' : '');
// De Iv3-kolom toont een realisatiegraad (100% = volgens raming), niet een
// afwijkingspercentage; de drempels liggen dus 100 hoger. Ruimer ook: tegen de
// primitieve begroting is 5% verschil normaal, want alle wijzigingen van het
// jaar zitten erin.
const klasseIv3 = (pct: number | null) =>
  pct == null ? '' : (pct > 115 ? 'neg' : pct > 105 ? 'mid' : pct < 85 ? 'mid' : '');

// ── Iv3-taakvelden: realisatie tegen de PRIMITIEVE begroting ─────────────
//    Bewust een tweede blok naast de programmatabel hierboven en niet een
//    uitbreiding ervan, want het meet iets anders. Hierboven staat de
//    realisatie tegen het door de raad geautoriseerde budget (begroting na
//    wijziging); hier tegen de begroting zoals die in november werd
//    vastgesteld, vóór elke wijziging. Het verschil tussen die twee is dus
//    begrotingswijziging plús afwijking samen — dat is precies waarom dit
//    zichtbaar hoort te zijn: een taakveld dat elk jaar 40% boven zijn
//    primitieve begroting uitkomt, wordt structureel te laag begroot, ook al
//    is er formeel nooit een overschrijding geweest.
//
//    Bron: data/iv3/ (de leveringen aan het CBS), niet de eigen jaarstukken.
//    Werkt daarom ook voor gemeenten zonder capability 'tv_data'.
const iv3Index = ref<Iv3Index | null>(null);
const iv3Tv = ref<Iv3Taakvelden | null>(null);
const iv3Gem = ref<Iv3Gemeente | null>(null);
const iv3Status = ref<'laden' | 'klaar' | 'ontbreekt' | 'buiten' | 'fout'>('laden');
const iv3Fout = ref('');
const iv3Jaar = ref<number | null>(null);
// Alleen taakvelden met een noemenswaardig bedrag: onder €50k begroot wordt
// elk percentage optisch dramatisch. Zelfde gedachte als de €500k-drempel
// hierboven, maar op taakveldniveau ligt de schaal een orde lager.
const IV3_DREMPEL = 50;
// Twee taakvelden horen niet in een afwijkingsanalyse. 0.10 (mutaties
// reserves) en 0.11 (resultaat van de rekening) zijn geen uitgavenpost maar de
// sluitpost: het resultaat is per definitie pas ná afloop bekend, dus staat er
// tegenover een primitieve raming van vrijwel nul. Zonder dit filter komt 0.11
// bij elke gemeente bovenaan met een percentage van vierciifers — een getal dat
// niets zegt en in een raadsvergadering wél wordt geciteerd.
const IV3_SLUITPOSTEN = ['0.10', '0.11'];

const iv3Jaren = computed(() => {
  const g = iv3Gem.value;
  if (!g) return [];
  const rek = new Set(jarenMet(g, 'jaarrekening'));
  return jarenMet(g, 'begroting').filter((j) => rek.has(j));
});

const iv3Rijen = computed(() => {
  const g = iv3Gem.value;
  const tv = iv3Tv.value;
  if (!g || !tv || iv3Jaar.value == null) return [];
  const beg = levering(g, iv3Jaar.value, 'begroting');
  const rek = levering(g, iv3Jaar.value, 'jaarrekening');
  if (!beg || !rek) return [];
  const kBeg = naarKlassiek(beg.taakvelden, tv);
  const kRek = naarKlassiek(rek.taakvelden, tv);
  return sorteerCodes(Object.keys(kBeg), tv)
    .filter((code) => !IV3_SLUITPOSTEN.includes(code))
    .map((code) => {
      const b = kBeg[code]?.l ?? 0;
      const r = kRek[code]?.l ?? 0;
      const groot = Math.max(Math.abs(b), Math.abs(r));
      return {
        code, naam: taakveldNaam(code, tv), begroot: b, werkelijk: r, afwijking: r - b,
        // Geen percentage op een kleine of negatieve basis — zelfde regel als
        // de programmatabel hierboven, en om dezelfde reden: bij een negatieve
        // basis draait het teken om en kleurt een stijging groen.
        pct: b >= IV3_DREMPEL ? realisatiegraad(b, r) : null,
        klein: groot < IV3_DREMPEL,
      };
    })
    .filter((r) => !r.klein)
    .sort((a, b) => Math.abs(b.afwijking) - Math.abs(a.afwijking));
});

const iv3Totaal = computed(() => {
  const rijen = iv3Rijen.value;
  if (!rijen.length) return null;
  const begroot = rijen.reduce((s, r) => s + r.begroot, 0);
  const werkelijk = rijen.reduce((s, r) => s + r.werkelijk, 0);
  return { begroot, werkelijk, afwijking: werkelijk - begroot, pct: realisatiegraad(begroot, werkelijk) };
});

// De structurele kant: welke taakvelden komen in de meeste jaren boven hun
// primitieve begroting uit? Eén jaar is een incident, vijf op zes is beleid.
// De regels staan in lib/iv3.ts (structureelBoven, met toets). De volledige
// lijst telt in de kernzin bovenaan; de lijst onderaan toont de grootste zes.
const iv3StructureelAlle = computed(() => {
  const g = iv3Gem.value;
  const tv = iv3Tv.value;
  if (!g || !tv) return [];
  return structureelBoven(g, tv, iv3Jaren.value, { drempel: IV3_DREMPEL, uitsluiten: IV3_SLUITPOSTEN });
});
const iv3Structureel = computed(() => iv3StructureelAlle.value.slice(0, 6));
const kernzin = computed(() => structureelZin(iv3StructureelAlle.value));

// Onder de tabel: wat het percentage níet zegt. De indeling van het sociaal
// domein is in 2023 en 2025 gewijzigd, dus een sprong daar kan een
// indelingswijziging zijn in plaats van een afwijking.
const iv3Noot = computed(() =>
  (iv3Jaar.value ?? 0) >= 2023 ? iv3Tv.value?.metadata.let_op ?? '' : '');

async function laadIv3() {
  iv3Status.value = 'laden';
  iv3Gem.value = null;
  try {
    if (!iv3Index.value || !iv3Tv.value) {
      [iv3Index.value, iv3Tv.value] = await Promise.all([laadIv3Index(), laadIv3Taakvelden()]);
    }
    const info = iv3Index.value.gemeenten.find((g) => g.slug === gemeente.actief);
    if (!info) { iv3Status.value = 'buiten'; return; }
    iv3Gem.value = await laadIv3Gemeente(info.code);
    iv3Status.value = 'klaar';
    iv3Jaar.value = iv3Jaren.value.at(-1) ?? null;
  } catch (e) {
    if (e instanceof OntbrekendeData) { iv3Status.value = 'ontbreekt'; return; }
    iv3Status.value = 'fout';
    iv3Fout.value = e instanceof Error ? e.message : String(e);
  }
}

async function laad() {
  if (!gemeente.actief) return;
  fout.value = ''; data.value = null;
  try {
    data.value = await laadFinData(gemeente.actief);
    jaar.value = jaren.value.at(-1) ?? '';
  } catch (e) { fout.value = e instanceof Error ? e.message : String(e); }
  await laadIv3();
}
watch(() => gemeente.actief, laad, { immediate: true });
</script>

<template>
  <div v-if="fout" class="card"><span class="badge badge-orange">Geen data</span><p class="tekst">{{ fout }}</p></div>
  <div v-else-if="data">
    <h1 class="section-title">Over- &amp; onderschrijding — {{ data.manifest.naam }}</h1>
    <p class="section-sub">Lasten: realisatie tegen de begroting ná wijziging (het door de raad geautoriseerde budget) · × €1.000</p>

    <!-- Het antwoord bovenaan: wat structureel
         misgaat, vóór de tabellen. De onderbouwing staat onderaan bij
         "Structureel boven de raming". -->
    <p v-if="kernzin" class="kernzin">
      {{ kernzin }} Gerekend over {{ iv3Jaren.length }} jaar tegen de primitieve begroting; de lijst
      staat onderaan, bij “Structureel boven de raming”.
    </p>

    <PaginaUitleg>
      Per programma wat er in {{ jaar || 'het laatste afgesloten jaar' }} werkelijk is uitgegeven, naast
      wat de raad had geautoriseerd. <strong>Begroot (NW)</strong> is de begroting ná wijziging, dus
      inclusief alle tussentijdse besluiten; <strong>werkelijk</strong> komt uit de jaarrekening. De
      vergelijking gaat alleen over de <strong>lasten</strong> — een programma kan binnen budget blijven en
      toch nadelig uitpakken als de baten tegenvielen. Een afwijking is op zichzelf geen fout: fasering,
      een investering die niet doorging of een rijksbijdrage die later kwam, leveren hetzelfde percentage
      op als een echte overschrijding. Lees daarom de <strong>duiding</strong> ernaast; die komt
      onbewerkt uit de verschillenanalyse in de jaarstukken zelf.
    </PaginaUitleg>

    <div v-if="!jaren.length" class="card">
      <span class="badge badge-orange">Geen vergelijkbare jaren</span>
      <p class="tekst">Voor {{ data.manifest.naam }} is er geen jaar met én een jaarrekening én een begroting-na-wijziging.</p>
    </div>

    <div v-else class="card blok">
      <div class="blok-kop">
        <h3>Afwijking per programma</h3>
        <select v-model="jaar" class="keuze"><option v-for="j in jaren" :key="j" :value="j">{{ j }}</option></select>
      </div>
      <div class="tabel-wrap"><table class="tabel">
        <thead><tr><th scope="col">Programma</th><th scope="col" class="num">Begroot (NW)</th><th scope="col" class="num">Werkelijk</th><th scope="col" class="num">Afwijking</th><th scope="col" class="num">%</th><th scope="col">Duiding uit de jaarstukken</th></tr></thead>
        <tbody>
          <tr v-for="r in rijen" :key="r.id">
            <td>{{ r.naam }}</td>
            <td class="num">{{ fmtK(r.begroot) }}</td>
            <td class="num">{{ fmtK(r.werkelijk) }}</td>
            <td class="num">{{ fmtK(r.afwijking) }}</td>
            <td class="num" :class="klasse(r.pct)">{{ fmtPct(r.pct) }}</td>
            <td class="duiding">{{ r.duiding }}</td>
          </tr>
        </tbody>
      </table></div>
      <p class="tekst">Rood = lasten &gt;5% boven budget · oranje = 2–5% erboven of &gt;10% eronder (fasering) · duiding uit de verschillenanalyses van de jaarstukken zelf.</p>
    </div>

    <div class="card blok">
      <div class="blok-kop">
        <h3>
          Iv3-taakvelden: realisatie tegen de <em>primitieve</em> begroting
          <span class="eenheid">lasten · bron CBS</span>
        </h3>
        <select v-if="iv3Jaren.length" v-model="iv3Jaar" class="keuze">
          <option v-for="j in iv3Jaren" :key="j" :value="j">{{ j }}</option>
        </select>
      </div>

      <p class="uitleg">
        De tabel hierboven vergelijkt met het budget dat de raad gedurende het jaar heeft geautoriseerd.
        Deze vergelijkt met de <Begrip sleutel="primitieve_begroting" map="iv3">primitieve begroting</Begrip>:
        de raming zoals die in november werd vastgesteld, vóór elke wijziging. Het verschil is dus
        begrotingswijziging én afwijking samen — en juist dat maakt zichtbaar welke taakvelden
        <strong>structureel te laag geraamd</strong> worden. Een taakveld dat formeel nooit overschrijdt maar
        elk jaar via wijzigingen wordt opgehoogd, valt hier op en daar niet.
      </p>

      <Terugval v-if="iv3Status === 'ontbreekt'">
        De Iv3-cijfers per taakveld zijn er nog niet.
      </Terugval>
      <Terugval v-else-if="iv3Status === 'fout'" soort="fout">{{ iv3Fout }}</Terugval>
      <Terugval v-else-if="iv3Status === 'buiten'">
        {{ data.manifest.naam }} ligt buiten de gemeenten waarvoor de Iv3-cijfers zijn opgehaald.
      </Terugval>
      <p v-else-if="iv3Status === 'laden'" class="tekst">Laden…</p>
      <Terugval v-else-if="!iv3Jaren.length">
        Voor {{ data.manifest.naam }} is er geen jaar met zowel een begroting als een jaarrekening bij het CBS.
      </Terugval>

      <template v-else-if="iv3Rijen.length">
        <div class="tabel-wrap"><table class="tabel">
          <thead><tr>
            <th scope="col">Taakveld</th>
            <th scope="col" class="num">Primitief begroot</th>
            <th scope="col" class="num">Werkelijk</th>
            <th scope="col" class="num">Afwijking</th>
            <th scope="col" class="num">Realisatie</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in iv3Rijen" :key="r.code">
              <td><span class="code">{{ r.code }}</span> {{ r.naam }}</td>
              <td class="num">{{ fmtK(r.begroot) }}</td>
              <td class="num">{{ fmtK(r.werkelijk) }}</td>
              <td class="num" :class="klasseIv3(r.pct)">{{ fmtK(r.afwijking) }}</td>
              <td class="num" :class="klasseIv3(r.pct)">{{ r.pct != null ? r.pct.toLocaleString('nl-NL', { maximumFractionDigits: 1 }) + '%' : '–' }}</td>
            </tr>
            <tr v-if="iv3Totaal" class="totaalrij">
              <td>Totaal getoonde taakvelden</td>
              <td class="num">{{ fmtK(iv3Totaal.begroot) }}</td>
              <td class="num">{{ fmtK(iv3Totaal.werkelijk) }}</td>
              <td class="num">{{ fmtK(iv3Totaal.afwijking) }}</td>
              <td class="num">{{ iv3Totaal.pct != null ? iv3Totaal.pct.toLocaleString('nl-NL', { maximumFractionDigits: 1 }) + '%' : '–' }}</td>
            </tr>
          </tbody>
        </table></div>
        <p class="tekst">
          Gesorteerd op de grootste afwijking in euro's, niet in procenten. Taakvelden onder
          €{{ IV3_DREMPEL }}.000 blijven buiten beeld: daar maakt elk bedrag een groot percentage.
          100% is precies volgens raming, meer is hogere lasten dan begroot. Buiten beeld blijven ook
          <strong>0.10 mutaties reserves</strong> en <strong>0.11 resultaat van de rekening</strong>: dat zijn
          sluitposten, geen uitgaven — daar staat per definitie geen raming tegenover.
        </p>

        <template v-if="iv3Structureel.length">
          <h4 class="subkop">Structureel boven de raming</h4>
          <p class="tekst">
            {{ iv3StructureelAlle.length > iv3Structureel.length
              ? `De grootste ${iv3Structureel.length} van ${iv3StructureelAlle.length}. ` : '' }}Taakvelden die in minstens drie kwart van de {{ iv3Jaren.length }} vergeleken jaren boven hun
            primitieve begroting uitkwamen. Dat is geen incident meer maar een raming die de werkelijkheid
            structureel niet volgt — of bewust beleid dat elk jaar via een wijziging wordt geregeld.
          </p>
          <ul class="structureel">
            <li v-for="r in iv3Structureel" :key="r.code">
              <strong :title="`Taakveld ${r.code}`">{{ r.naam }}</strong> —
              {{ r.boven }} van {{ r.jaren }} jaar boven de raming, gemiddeld
              {{ fmtK(r.gemiddeld) }} per jaar
            </li>
          </ul>
          <ZieOok pagina="structureel">per taakveld over alle jaren, naast de rijksverdeling en naast
            vergelijkbare gemeenten</ZieOok>
        </template>

        <p v-if="iv3Noot" class="tekst noot">{{ iv3Noot }}</p>
        <Cijferuitleg v-if="iv3Gem" :duiding="iv3Gem.duiding" map="iv3" />
      </template>
    </div>
  </div>
  <p v-else class="tekst">Laden…</p>
</template>

<style scoped>
.kernzin { font-size: 15px; line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.blok-kop h3 { font-size: 14px; font-weight: 600; }
.keuze { padding: 6px 8px; font-size: 12px; color: var(--text); background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.duiding { color: var(--text-muted); max-width: 420px; }
.pos { color: var(--green); }
.mid { color: var(--orange); }
.neg { color: var(--red); }
.tekst { color: var(--text-muted); font-size: 12px; margin-top: 10px; }
.uitleg { color: var(--text-muted); font-size: 13px; max-width: var(--maat); margin-bottom: 14px; }
.eenheid { font-size: 11px; color: var(--text-muted); font-weight: 400; }
.code { display: inline-block; min-width: 3.2em; color: var(--text-muted); font-variant-numeric: tabular-nums; }
.subkop { font-size: 13px; font-weight: 600; margin: 18px 0 4px; }
.structureel { margin: 8px 0 0 18px; font-size: 12.5px; line-height: var(--regel-ruim); }
.totaalrij td { font-weight: 600; border-top: 1px solid var(--border); }
.noot { max-width: var(--maat); }
</style>
