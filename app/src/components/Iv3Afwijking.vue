<script setup lang="ts">
// Per Iv3-taakveld de jaarrekening naast de primitieve begroting, en welke
// taakvelden daar in de meeste jaren boven uitkomen. Alleen CBS-cijfers, dus er is
// een versie voor elke gemeente (Analyse.vue en LandelijkAfwijkingen.vue).
import { ref, computed, watch } from 'vue';
import ZieOok from '@/components/ZieOok.vue';
import Terugval from '@/components/Terugval.vue';
import Cijferuitleg from '@/components/Cijferuitleg.vue';
import Begrip from '@/components/Begrip.vue';
import { bedragK } from '@/lib/bedrag';
import {
  laadIv3Taakvelden, laadIv3Gemeente, naarKlassiek, realisatiegraad,
  levering, jarenMet, sorteerCodes, taakveldNaam, structureelBoven, structureelZin, OntbrekendeData,
  type Iv3Taakvelden, type Iv3Gemeente,
} from '@/lib/iv3';

const props = withDefaults(defineProps<{ code: string; naam: string; landelijk?: boolean }>(), { landelijk: false });
/** De kernzin, voor bovenaan de pagina. */
const emit = defineEmits<{ kern: [zin: string] }>();

const fmtK = bedragK;
// De Iv3-kolom toont een realisatiegraad (100% = volgens raming), niet een
// afwijkingspercentage; de drempels liggen dus 100 hoger. Ruimer ook: tegen de
// primitieve begroting is 5% verschil normaal, want alle wijzigingen van het
// jaar zitten erin.
const klasseIv3 = (graad: number | null) =>
  graad == null ? '' : (graad > 115 ? 'neg' : graad > 105 ? 'mid' : graad < 85 ? 'mid' : '');

// ── Iv3-taakvelden: realisatie tegen de PRIMITIEVE begroting ─────────────
//    Bewust een tweede blok naast de programmatabel op Analyse.vue en niet een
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
const iv3Tv = ref<Iv3Taakvelden | null>(null);
const iv3Gem = ref<Iv3Gemeente | null>(null);
const iv3Status = ref<'laden' | 'klaar' | 'ontbreekt' | 'fout'>('laden');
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
    iv3Tv.value ??= await laadIv3Taakvelden();
    const code = props.code;
    const g = await laadIv3Gemeente(code);
    if (code !== props.code) return;
    iv3Gem.value = g;
    iv3Status.value = 'klaar';
    iv3Jaar.value = iv3Jaren.value.at(-1) ?? null;
  } catch (e) {
    if (e instanceof OntbrekendeData) { iv3Status.value = 'ontbreekt'; return; }
    iv3Status.value = 'fout';
    iv3Fout.value = e instanceof Error ? e.message : String(e);
  }
}

watch(() => props.code, laadIv3, { immediate: true });
watch(kernzin, (z) => emit('kern', z
  ? `${z} Gerekend over ${iv3Jaren.value.length} jaar tegen de primitieve begroting; de lijst staat onderaan, bij “Structureel boven de raming”.`
  : ''), { immediate: true });
</script>

<template>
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
      <template v-if="!landelijk">De tabel hierboven vergelijkt met het budget dat de raad gedurende het jaar
        heeft geautoriseerd. </template>Deze tabel vergelijkt met de <Begrip sleutel="primitieve_begroting" map="iv3">primitieve begroting</Begrip>:
      de raming zoals die in november werd vastgesteld, vóór elke wijziging. Het verschil is dus
      begrotingswijziging én afwijking samen — en juist dat maakt zichtbaar welke taakvelden
      <strong>structureel te laag geraamd</strong> worden. Een taakveld dat formeel nooit overschrijdt maar
      elk jaar via wijzigingen wordt opgehoogd, valt hier op.
    </p>

    <Terugval v-if="iv3Status === 'ontbreekt'">
      De Iv3-cijfers per taakveld zijn er nog niet.
    </Terugval>
    <Terugval v-else-if="iv3Status === 'fout'" soort="fout">{{ iv3Fout }}</Terugval>
    <p v-else-if="iv3Status === 'laden'" class="tekst">Laden…</p>
    <Terugval v-else-if="!iv3Jaren.length">
      Voor {{ naam }} is er geen jaar met zowel een begroting als een jaarrekening bij het CBS.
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
        <ZieOok v-if="!landelijk" pagina="structureel">per taakveld over alle jaren, naast de rijksverdeling en naast
          vergelijkbare gemeenten</ZieOok>
      </template>

      <p v-if="iv3Noot" class="tekst noot">{{ iv3Noot }}</p>
      <Cijferuitleg v-if="iv3Gem" :duiding="iv3Gem.duiding" map="iv3" />
    </template>
  </div>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.keuze { padding: 6px 8px; font-size: var(--letter-klein); color: var(--text); background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek-sm); }
.duiding { color: var(--text-muted); max-width: 420px; }
.pos { color: var(--green); }
.mid { color: var(--orange); }
.neg { color: var(--red); }
.tekst { color: var(--text-muted); font-size: var(--letter-klein); margin-top: 10px; }
.uitleg { color: var(--text-muted); font-size: var(--letter-gewoon); max-width: var(--maat); margin-bottom: 14px; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.code { display: inline-block; min-width: 3.2em; color: var(--text-muted); font-variant-numeric: tabular-nums; }
.subkop { font-size: var(--letter-gewoon); font-weight: 600; margin: 18px 0 4px; }
.structureel { margin: 8px 0 0 18px; font-size: var(--letter-gewoon); line-height: var(--regel-ruim); }
.totaalrij td { font-weight: 600; border-top: 1px solid var(--border); }
.noot { max-width: var(--maat); }
</style>
