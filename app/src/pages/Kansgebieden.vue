<script setup lang="ts">
// Kansrijke gebieden (tot 27-12-2026: Gebiedsproces). Een gebiedsproces begint in
// een gebied, met de mensen daar; deze pagina laat zien waar de opgaven liggen.
//
// De gebieden volgen voor elke gemeente dezelfde landelijke regel: de vier
// gebiedstypen uit de brief van minister Van Essen (scripts/analyseer_kansgebieden.py).
// Heeft de gemeente ook kaarten en stukken van haar provincie, dan staan die
// eronder: de provinciale opgaven, de kosten, de regelingen en de stappen.
//
// WAT HIER BEWUST NIET STAAT
//   Een taakverdeling: de stappen zijn een voorstel om het gesprek te beginnen,
//   en de pagina zegt dat bij de stappen zelf.
import { ref, computed, watch, onBeforeUnmount } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData } from '@/lib/findata';
import { bronnenVoorProvincie,
  laadStikstof, laadGebiedsproces, OntbrekendeData, landbouwStructuur,
  type GebiedsprocesData, type UplgData, type PercelenData, type IndicatorData,
  type Bron, type Bronnen, type KansgebiedenData, type Kansgebied, type KansType,
  type NatuurData, type ExcretieData, type DepositieData,
} from '@/lib/stikstof';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';
import GebiedKaart from '@/components/GebiedKaart.vue';
import { laadProvincieProfiel, type ProvincieProfiel } from '@/lib/provincie';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const heeftSectie = ref(false);
const ontbreekt = ref(false);
const fout = ref('');
const gp = ref<GebiedsprocesData | null>(null);
// Het programma landelijk gebied van de eigen provincie (lib/provincie.ts):
// UPLG in Utrecht, ZH-PLG in Zuid-Holland. 'provinciaal' is false als die
// provincie nog geen uitgewerkt verhaal heeft; dan toont de pagina de
// gemeentecijfers en kaarten, en niet het verhaal van een andere provincie.
const profiel = ref<ProvincieProfiel | null>(null);
const prog = computed(() => profiel.value?.programma.afk ?? 'het provinciale programma');
const provinciaal = computed(() => gp.value?.provinciaal !== false);
const uplg = ref<UplgData | null>(null);
const percelen = ref<PercelenData | null>(null);
const landbouw = ref<IndicatorData | null>(null);
const bronnen = ref<Bron[]>([]);
const kaart = ref<InstanceType<typeof GebiedKaart> | null>(null);
const kans = ref<KansgebiedenData | null>(null);
const natuur = ref<NatuurData | null>(null);
const excretie = ref<ExcretieData | null>(null);
const depositie = ref<DepositieData | null>(null);
const route = useRoute();
const router = useRouter();

// ── Gebiedsbeeld: één gebied, om te printen of als pdf te delen ───────────
const beeld = computed(() => {
  const id = typeof route.query.beeld === 'string' ? route.query.beeld : '';
  return id ? kans.value?.gebieden.find((g) => g.id === id) ?? null : null;
});
const typeLabel = (t: KansType) => kans.value?.methode.typen[t] ?? t;
/** Wat de brief en de uitwerking van 3 november per gebiedstype vragen. Voornemens, geen regels. */
const VRAAGT: Record<KansType, string> = {
  natura2000: 'Minder stikstof en meer water voor de natuur. Voorgenomen: hooguit 170 kg stikstof uit mest per hectare per jaar, eens in de drie jaar een rustgewas en regels voor grondwater.',
  beekdal: 'Schoner beekwater. Voorgenomen: hooguit 170 kg stikstof uit mest per hectare per jaar, eens in de drie jaar een rustgewas en een strook van 5 meter zonder mest langs de beek.',
  grondwater: 'Minder nitraat in het grondwater waar drinkwater van komt. Voorgenomen: hooguit 170 kg stikstof uit mest per hectare per jaar en eens in de drie jaar een rustgewas.',
  veenweide: 'Hoger grondwater, zodat de bodem minder daalt. De provincie heeft hier de regie; het Rijk noemt geen vaste regels.',
};
function omschrijving(g: Kansgebied): string {
  if (g.type === 'natura2000') return `In dit Natura 2000-gebied en tot ${getal(g.zone_m ?? 0)} meter eromheen`;
  if (g.type === 'beekdal') return g.vaste_zone ? `${g.zone_m} meter aan weerszijden van de beek`
    : `Deze beek krijgt een eigen uitwerking; hier getekend met ${g.zone_m} meter aan weerszijden`;
  if (g.type === 'grondwater') return 'Grondwaterbeschermingsgebied voor drinkwater';
  return 'Grasland op veengrond';
}
/** Lange lijsten beginnen met de belangrijkste; de rest achter één knop. */
const EERSTE = 6;
const grond = (g: Kansgebied) => [[g.grasland_ha, 'gras'], [g.bouwland_ha, 'bouwland']]
  .filter(([v]) => (v as number) > 0).map(([v, wat]) => `${ha(v as number)} ${wat}`).join(', ');
const KANS_BRONNEN = ['kamerbrief_ve_bijlage', 'kamerbrief_ve_november', 'pdok_n2000', 'krw_geometrie', 'rivm_grondwater',
  'bodemkaart', 'brp_gewaspercelen'];
const alles = ref(false);
const getoond = computed(() => (alles.value ? kans.value?.gebieden : kans.value?.gebieden.slice(0, EERSTE)) ?? []);
const aandeel = computed(() => (kans.value?.landbouw_ha ? (kans.value.in_opgave_ha / kans.value.landbouw_ha) * 100 : 0));
const aanwezig = computed(() => (Object.keys(kans.value?.methode.typen ?? {}) as KansType[])
  .filter((t) => kans.value!.gebieden.some((g) => g.type === t)));
/** Tienden alleen onder de tien hectare. */
const ha = (v: number) => `${getal(v, v < 10 ? 1 : 0)} ha`;
function openBeeld(g: Kansgebied) { router.push({ query: { beeld: g.id } }); }
function sluitBeeld() { router.push({ query: {} }); }
function print() { window.print(); }
// De kopregel van de schil hoort niet op de afdruk; een klasse op <html> zet
// hem uit zolang het gebiedsbeeld open is (zie de niet-gescopete stijl onderaan).
watch(beeld, (b) => {
  document.documentElement.classList.toggle('gebiedsbeeld-open', !!b);
  if (b) setTimeout(() => kaart.value?.toonGebied(b.id), 1200);
}, { immediate: true });
onBeforeUnmount(() => document.documentElement.classList.remove('gebiedsbeeld-open'));
const vandaag = new Date().toLocaleDateString('nl-NL', { day: 'numeric', month: 'long', year: 'numeric' });

// ── Meetlat: een nulmeting uit openbare bronnen ───────────────────────────
// Er is geen monitoring van het gebiedsproces zelf. Wat er wél is: de stand
// van de dingen waar het proces aan moet bijdragen, uit bronnen die elk jaar
// een nieuwe jaargang krijgen. Elke regel zegt wat de bron is en op welk
// schaalniveau hij meet — de ammoniak is provinciaal, want lager publiceert
// het CBS hem niet (zie Landbouw & bedrijven).
interface Maat { titel: string; stand: string; doel: string; pct: number | null; toelichting: string; bron: string }
const meetlat = computed<Maat[]>(() => {
  const uit: Maat[] = [];
  const prov = (excretie.value?.aandeel[gemeente.actief] as any)?.provincie as string | undefined;
  const nh3 = prov ? (excretie.value?.uitscheiding[prov]?.totaal as any)?.ammoniak as Record<string, number> | undefined : undefined;
  if (nh3?.['2019']) {
    const jaar = Object.keys(nh3).sort().at(-1)!;
    const daling = (1 - nh3[jaar] / nh3['2019']) * 100;
    uit.push({ titel: 'Ammoniak uit de veestapel, provincie', stand: `${getal(-daling, 1)}% sinds 2019 (${jaar})`,
      doel: '−46% in 2035', pct: Math.max(0, Math.min(100, (daling / 46) * 100)),
      toelichting: 'Provinciecijfer: per gemeente publiceert het CBS dit niet. Ammoniak uit stal en opslag, niet de hele bedrijfsemissie.',
      bron: 'cbs_mest' });
  }
  const gb = natuur.value?.groenblauwe_dooradering.gemeente_pct;
  if (gb != null) uit.push({ titel: 'Groenblauwe dooradering', stand: `${getal(gb, 1)}% van het landelijk gebied`,
    doel: '10% (onderkant landelijke streefwaarde 10–15%)', pct: Math.min(100, (gb / 10) * 100),
    toelichting: 'Houtwallen, singels, oevers en poelen in het landelijk gebied van de gemeente.', bron: profiel.value?.bronnen.dooradering ?? 'gbda_provincie' });
  if (natuur.value) {
    const t = natuur.value.totaal;
    uit.push({ titel: 'Natuur volgens het Natuurbeheerplan', stand: `${getal(t.huidig_ha)} van ${getal(t.ambitie_ha)} ha`,
      doel: 'de ambitiekaart', pct: Math.min(100, (t.huidig_ha / t.ambitie_ha) * 100),
      toelichting: 'Hectares met een beheertype, afgezet tegen de ambitie. Omvorming is vrijwillig.',
      bron: natuur.value.metadata.bron_sleutel ?? profiel.value?.bronnen.natuur ?? 'natuurbeheerplan' });
  }
  for (const n of (natuur.value?.natura2000 ?? []).slice(0, 3)) {
    const g = depositie.value?.gebieden.find((x) => x.naam === n.naam);
    if (!g) continue;
    const versie = (depositie.value!.metadata as any).monitorversie;
    const p = [...g.depositie].filter((x) => !x.prognose && x.versie === versie).sort((a, b) => a.jaar - b.jaar).at(-1);
    if (!p) continue;
    const over = p.waarde - g.kdw;
    uit.push({ titel: `Stikstofdepositie ${g.naam} (${getal(n.afstand_km, 0)} km)`,
      stand: `${getal(p.waarde)} mol/ha/jaar (${p.jaar})`, doel: `onder de KDW van ${getal(g.kdw)}`,
      pct: over <= 0 ? 100 : Math.max(0, Math.min(100, (g.kdw / p.waarde) * 100)),
      toelichting: over <= 0 ? 'Gemiddeld onder de kritische depositiewaarde.' : `${getal(over)} mol boven de kritische depositiewaarde. Berekend, niet gemeten.`,
      bron: 'aerius_depositie' });
  }
  return uit;
});
/** De landbouw in de gemeente, 2019 naast de laatste telling: context, geen doel. */
// De berekening staat in lib/stikstof.ts, zodat Landbouw & bedrijven in
// zijn kernzin hetzelfde getal toont.
const structuur = computed(() => landbouwStructuur(landbouw.value?.gebieden[gemeente.actief]?.tijdreeksen));

const getal = (v: number, cijfers = 0) =>
  v.toLocaleString('nl-NL', { minimumFractionDigits: cijfers, maximumFractionDigits: cijfers });
const euro = (v: number) => `€ ${getal(v)}`;
const bronVan = (sleutel?: string) => (sleutel ? bronnen.value.find((b) => b.sleutel === sleutel) ?? null : null);
const bronNaam = (sleutel?: string) => bronVan(sleutel)?.naam ?? sleutel ?? '';

const laag = (sleutel: string) => uplg.value?.lagen.find((l) => l.laag === sleutel) ?? null;

/** Het deelgebied en het landschap met de meeste landbouwgrond. */
function grootste(sleutel: string) {
  const o = [...(laag(sleutel)?.onderverdelingen ?? [])].sort((a, b) => b.ha_landbouw - a.ha_landbouw)[0];
  return o && o.ha_landbouw > 0 ? o : null;
}
const deelgebied = computed(() => grootste('deelgebied'));
const landschap = computed(() => grootste('landschap'));

/** Laatste telling van het aantal landbouwbedrijven (CBS). */
const bedrijven = computed(() => {
  const reeks = (landbouw.value?.gebieden[gemeente.actief] as any)?.tijdreeksen?.bedrijven as Record<string, number> | undefined;
  if (!reeks) return null;
  const jaar = Object.keys(reeks).sort().at(-1)!;
  return { jaar, aantal: reeks[jaar] };
});

const kansen = computed(() => (gp.value?.kansen ?? []).map((k) => {
  const l = laag(k.laag);
  return { ...k, ha: l?.ha_landbouw ?? 0, aandeel: l?.aandeel_landbouw ?? 0, aanwezig: (l?.features ?? 0) > 0 };
}));

async function laad() {
  ontbreekt.value = false; fout.value = ''; alles.value = false;
  gp.value = null; kans.value = null;
  // Wacht op de gemeentenaam: zonder naam is de provincie onbekend.
  const naam = gemeente.huidige?.naam;
  if (!naam) return;
  try {
    kans.value = await laadStikstof<KansgebiedenData>(`kansgebieden/${gemeente.actief}.json`);
    profiel.value = await laadProvincieProfiel(naam);
    const m = gemeente.landelijk ? null : await laadFinData(gemeente.actief).then((d) => d.manifest).catch(() => null);
    heeftSectie.value = !!m?.capabilities.includes('landelijk_gebied');
    if (!heeftSectie.value) return;
    // Het provinciale deel met het gemeentedeel eroverheen, als deze gemeente
    // er een heeft. Zonder eigen deel zijn gebied en economie leeg en zegt de
    // pagina daar 'Nog geen gegevens' — nooit de uitwerking van een ander.
    gp.value = await laadGebiedsproces(gemeente.actief,
      profiel.value ? profiel.value.bestanden.gebiedsproces : 'gebiedsproces.json');
  } catch (e) {
    if (e instanceof OntbrekendeData) ontbreekt.value = !kans.value;
    else fout.value = e instanceof Error ? e.message : String(e);
    return;
  }
  // Alles hieronder is aanvulling: ontbreekt het, dan valt alleen dat deel weg.
  const [u, p, l, b, nt, ex, dp] = await Promise.all([
    laadStikstof<UplgData>(`uplg/${gemeente.actief}.json`).catch(() => null),
    laadStikstof<PercelenData>(`percelen/${gemeente.actief}.json`).catch(() => null),
    laadStikstof<IndicatorData>('landbouw.json').catch(() => null),
    laadStikstof<Bronnen>('bronnen.json').catch(() => null),
    laadStikstof<NatuurData>(`natuur/${gemeente.actief}.json`).catch(() => null),
    laadStikstof<ExcretieData>('excretie.json').catch(() => null),
    laadStikstof<DepositieData>('depositie.json').catch(() => null),
  ]);
  natuur.value = nt; excretie.value = ex; depositie.value = dp;
  uplg.value = u; percelen.value = p; landbouw.value = l; bronnen.value = b?.bronnen ?? [];
}
watch(() => gemeente.huidige?.naam, laad, { immediate: true });
</script>

<template>
  <div>
    <template v-if="!beeld">
    <DomeinNav />
    <h1 class="section-title">Kansrijke gebieden — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">
      Waar landbouw, natuur en water samen een opgave hebben
    </p>

    <PaginaUitleg>
      Minister Van Essen (LVVN) wijst vier soorten kwetsbare gebieden aan: de zones rond Natura 2000,
      beekdalen, grondwaterbeschermingsgebieden en veenweiden. Deze pagina laat zien welke daarvan in de gemeente
      liggen en hoeveel landbouwgrond erin valt. Dat is nog geen gebiedsproces: dat begint in het gebied zelf, met
      boeren, natuurbeheerders en bewoners. Deze pagina helpt kiezen waar je dat gesprek begint.
      Voor elke gemeente geldt dezelfde regel, met openbare kaarten.
    </PaginaUitleg>
    </template>

    <Terugval v-if="fout" soort="fout">{{ fout }}</Terugval>
    <Terugval v-else-if="ontbreekt" soort="ontbreekt">
      De gegevens over kansrijke gebieden ontbreken nog.
    </Terugval>

    <!-- GEBIEDSBEELD: één kansrijk gebied op een pagina die je kunt printen
         of als pdf kunt delen met boeren, natuurbeheerders en de provincie.
         Alleen openbare gegevens; geen namen, geen bedrijven. -->
    <template v-else-if="kans && beeld">
      <div class="beeld-balk">
        <button type="button" class="toon-knop" @click="sluitBeeld">← Terug naar Kansrijke gebieden</button>
        <button type="button" class="toon-knop primair" @click="print">Print of bewaar als pdf</button>
      </div>
      <article class="gebiedsbeeld">
        <header>
          <p class="beeld-label">Gebiedsbeeld · {{ gemeente.huidige?.naam }} · {{ vandaag }}</p>
          <h2>{{ beeld.naam }}</h2>
          <p class="groot">{{ typeLabel(beeld.type) }}. {{ omschrijving(beeld) }}.</p>
        </header>
        <div class="beeld-cijfers">
          <div><strong>{{ ha(beeld.landbouw_ha) }}</strong><span>landbouwgrond in {{ gemeente.huidige?.naam }}</span></div>
          <div><strong>{{ ha(beeld.grasland_ha) }}</strong><span>grasland</span></div>
          <div><strong>{{ ha(beeld.bouwland_ha) }}</strong><span>bouwland</span></div>
          <div><strong>{{ ha(beeld.gestapeld_ha) }}</strong><span>ook onder een andere opgave</span></div>
        </div>
        <section>
          <h3>Het gebied</h3>
          <GebiedKaart ref="kaart" :hoogte="430" compact
                       :standaard="[`kans_${beeld.type}`, 'gestapeld']"
                       :volgorde="['kans', 'uplg', 'natuur', 'landbouw']" />
        </section>
        <section>
          <h3>Wat hier de opgave is</h3>
          <div class="tabel-wrap">
          <table class="tabel">
            <thead><tr><th scope="col">Opgave</th><th scope="col" class="num">Landbouwgrond</th><th scope="col">Wat het vraagt</th></tr></thead>
            <tbody>
              <tr v-for="o in [{ type: beeld.type, ha: beeld.landbouw_ha }, ...beeld.samen_met]" :key="o.type">
                <td><strong>{{ typeLabel(o.type) }}</strong></td>
                <td class="num">{{ ha(o.ha) }}</td>
                <td class="uitleg-cel">{{ VRAAGT[o.type] }}</td>
              </tr>
            </tbody>
          </table>
          </div>
          <p class="voet">Landbouwgrond in dit gebied: {{ beeld.gemeenten.map((g) => `${g.naam} (${ha(g.ha)})`).join(', ') }}.
            De regels zijn voornemens uit de Kamerbrieven van 26 juni en 3 november 2026.</p>
        </section>
        <section v-if="gp?.regelingen.length">
          <h3>Regelingen en ondersteuning</h3>
          <div class="tabel-wrap">
          <table class="tabel">
            <tbody>
              <tr v-for="r in gp.regelingen" :key="r.naam">
                <td><strong>{{ r.naam }}</strong><br><span class="uitleg-cel">{{ r.wat }}</span></td>
                <td>{{ r.bedrag ?? '' }}</td>
              </tr>
            </tbody>
          </table>
          </div>
          <p class="voet">{{ gp.regelingen_let_op }}</p>
        </section>
        <footer class="voet">
          <p>
            Dit gebiedsbeeld is een hulpmiddel om het gesprek te beginnen, geen besluit en geen begrenzing.
            {{ kans.metadata.let_op }}
          </p>
          <p>
            Bronnen: {{ kans.metadata.bron }}. BRP-gewaspercelen {{ kans.metadata.peiljaar_brp }}<template v-if="gp?.regelingen.length && provinciaal">; regelingen: {{ gp.metadata.bron }}</template>.
            Samengesteld met Begrotingsblik uit openbare stukken; geen stuk van de gemeente.
          </p>
        </footer>
      </article>
    </template>

    <template v-else-if="kans">
      <!-- Het antwoord eerst, met alleen getallen die verderop ook staan. -->
      <p v-if="kans.gebieden.length" class="kernzin">
        Van de <strong>{{ ha(kans.landbouw_ha) }} landbouwgrond</strong> in {{ gemeente.huidige?.naam }} ligt
        <strong>{{ ha(kans.in_opgave_ha) }}</strong> ({{ aandeel < 1 ? 'minder dan 1' : getal(aandeel) }}%) in een kwetsbaar gebied uit de brief van
        minister Van Essen.
        <template v-if="kans.gestapeld_ha > 0">Op {{ ha(kans.gestapeld_ha) }} komen meerdere van die opgaven samen.</template>
        <template v-else>Nergens in de gemeente liggen twee van die opgaven op dezelfde landbouwgrond.</template>
      </p>
      <p v-else class="kernzin">
        In {{ gemeente.huidige?.naam }} ligt geen landbouwgrond in een van de vier kwetsbare gebieden uit de brief van
        minister Van Essen. Dat sluit andere opgaven in de gemeente niet uit.
      </p>

      <!-- Waar de pagina naar heet, staat vooraan: de gebieden en de kaart. -->
      <section v-if="kans.gebieden.length" class="card blok">
        <div class="blok-kop">
          <h3>De gebieden <span class="eenheid">landbouwgrond in {{ gemeente.huidige?.naam }}</span></h3>
        </div>
        <p class="inleiding">
          <template v-if="kans.gebieden.length > 1">De volgorde is hectares maal opgaven: grond die onder twee opgaven valt,
            telt dubbel.</template>
          {{ kans.metadata.let_op }}
        </p>
        <div class="gebieden">
          <article v-for="(g, n) in getoond" :key="g.id" class="gebied">
            <p class="soort">{{ typeLabel(g.type) }}</p>
            <div class="kans-kop">
              <h4><span class="nr">{{ n + 1 }}</span> {{ g.naam }}</h4>
              <span class="kans-ha">{{ ha(g.landbouw_ha) }}</span>
            </div>
            <p class="gebied-sub">{{ omschrijving(g) }}.<template v-if="g.type !== 'veenweide'"> {{ grond(g) }}.</template></p>
            <ul v-if="g.samen_met.length" class="chips" aria-label="Komt samen met">
              <li v-for="o in g.samen_met" :key="o.type">ook {{ typeLabel(o.type).toLowerCase().replace('natura', 'Natura') }} · {{ ha(o.ha) }}</li>
            </ul>
            <p v-if="g.gemeenten.length > 1" class="wie">Loopt door in
              {{ g.gemeenten.slice(1, 5).map((x) => x.naam).join(', ') }}{{ g.gemeenten.length > 5 ? ` en ${g.gemeenten.length - 5} andere` : '' }}</p>
            <div class="gebied-knoppen">
              <button type="button" class="toon-knop" @click="kaart?.toonGebied(g.id)">Toon op de kaart</button>
              <button type="button" class="toon-knop" @click="openBeeld(g)">Gebiedsbeeld om te delen</button>
            </div>
          </article>
        </div>
        <button v-if="kans.gebieden.length > EERSTE" type="button" class="toon-knop meer" :aria-expanded="alles" @click="alles = !alles">
          {{ alles ? 'Toon minder' : `Toon alle ${kans.gebieden.length} gebieden` }}
        </button>
      </section>

      <section class="card blok">
        <div class="blok-kop">
          <h3>Het gebied op de kaart</h3>
          <RouterLink v-if="gp" to="/natuurdoelen" class="naar-kaart">Natuurdoelen →</RouterLink>
        </div>
        <GebiedKaart ref="kaart"
                     :standaard="['kans_natura2000', 'kans_beekdal', 'kans_grondwater', 'kans_veenweide', 'gestapeld']"
                     :volgorde="['kans', 'uplg', 'natuur', 'landbouw']" />
      </section>

      <section v-if="aanwezig.length" class="card blok">
        <div class="blok-kop"><h3>Wat het Rijk hier wil <span class="eenheid">voornemens, nog geen regels</span></h3></div>
        <div class="tabel-wrap">
        <table class="tabel">
          <thead><tr><th scope="col">Opgave</th><th scope="col" class="num">Landbouwgrond</th><th scope="col">Wat het vraagt</th></tr></thead>
          <tbody>
            <tr v-for="t in aanwezig" :key="t">
              <td><strong>{{ typeLabel(t) }}</strong></td>
              <td class="num">{{ ha(kans.per_type_ha[t]) }}</td>
              <td class="uitleg-cel">{{ VRAAGT[t] }}</td>
            </tr>
          </tbody>
        </table>
        </div>
        <p class="voet">Uit de Kamerbrieven van 26 juni en 3 november 2026. Grond in meer dan één gebied telt in elke rij mee.</p>
      </section>

      <Toelichting kop="Zo is dit berekend">
        <ul class="punten">
          <li>Natura 2000: 120 gebieden uit de brief, met een zone van 500 meter vanaf de rand; bij 15 gebieden 1.000 meter. Landbouwgrond in het natuurgebied zelf telt mee.</li>
          <li>Beekdalen: 65 beken waar de landbouw een opgave heeft. Voor 17 beken noemt de brief 250 meter aan weerszijden.
            De andere 48 krijgen een eigen uitwerking; die tekenen wij met dezelfde breedte.</li>
          <li>Grondwater: de 26 beschermingsgebieden uit de brief. Andere beschermingsgebieden tellen niet mee.</li>
          <li>Veenweiden: de brief geeft geen lijst of kaart. Wij tellen grasland op veengrond volgens de Bodemkaart.</li>
          <li>Landbouwgrond is grasland, bouwland en braakland uit de gewaspercelen van {{ kans.metadata.peiljaar_brp }}. Er is geen
            ondergrens: ook kleine gebieden staan erin.</li>
        </ul>
      </Toelichting>
    </template>

    <p v-else class="leeg">Laden…</p>

    <!-- Alleen met kaarten en stukken van de eigen provincie. -->
    <template v-if="gp && kans && !beeld && !fout">
      <h2 class="deelkop">Wat de provincie erbij heeft</h2>
      <div class="twee">
        <section v-if="provinciaal" class="card blok">
          <h3 class="kop">Waarom</h3>
          <p class="groot">{{ gp.waarom }}</p>
        </section>
        <section v-if="provinciaal" class="card blok">
          <h3 class="kop">Wat</h3>
          <p class="groot">{{ gp.wat }}</p>
        </section>
      </div>

      <div class="kpis">
        <div class="card kpi">
          <div class="kpi-label">Deelgebied</div>
          <div class="kpi-waarde klein">{{ deelgebied?.onderverdeling ?? '—' }}</div>
          <div class="kpi-sub">waar het gebiedsproces van de provincie loopt</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Landschap ({{ prog }})</div>
          <div class="kpi-waarde klein">{{ landschap?.onderverdeling?.replace(/^Landschap /, '') ?? '—' }}</div>
          <div class="kpi-sub">{{ gp.gebied?.focus ?? 'nog geen uitwerking voor deze gemeente' }}</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Alle percelen</div>
          <div class="kpi-waarde">{{ percelen ? `${getal(percelen.totaal_ha)} ha` : '—' }}</div>
          <div class="kpi-sub">BRP {{ percelen?.metadata.peiljaar_brp }}, {{ percelen ? getal(percelen.percelen) : '' }} percelen, met natuurterrein en landschapselementen</div>
        </div>
        <div class="card kpi">
          <div class="kpi-label">Landbouwbedrijven</div>
          <div class="kpi-waarde">{{ bedrijven ? getal(bedrijven.aantal) : '—' }}</div>
          <div class="kpi-sub">CBS-landbouwtelling {{ bedrijven?.jaar }}, afgerond op tientallen</div>
        </div>
      </div>
      <p v-if="gp.gebied" class="voet">
        {{ gp.gebied.toelichting }} Focus voor dit landschap volgens het {{ prog }}: {{ gp.gebied.focus }}
        ({{ bronNaam(gp.gebied.focus_bron) }}, {{ gp.gebied.focus_vindplaats }}).
      </p>

      <!-- De stappen stonden bijna onderaan, na tien andere blokken; ze zijn
           het handelingsperspectief en staan sinds 12-12-2026 hier. -->
      <section v-if="gp.stappen.length" class="card blok">
        <div class="blok-kop">
          <h3>Wat de gemeente kan doen <span class="badge badge-orange">voorstel</span></h3>
        </div>
        <p class="inleiding">{{ gp.stappen_let_op }}</p>
        <ol class="stappen">
          <li v-for="s in gp.stappen" :key="s.stap">
            <strong>{{ s.stap }}</strong>
            <p>{{ s.wat }}</p>
            <p class="wie">{{ s.wie }}</p>
          </li>
        </ol>
      </section>

      <section class="card blok">
        <div class="blok-kop">
          <h3>De opgaven per kaart <span class="eenheid">landbouwgrond in de hele gemeente</span></h3>
        </div>
        <p class="inleiding">
          Per kaart van het {{ prog }} hoeveel landbouwgrond erin ligt: percelen uit de BRP waarvan het midden in het
          gebied valt. Een orde van grootte voor het gesprek, geen kadastrale oppervlakte — en niets over
          wie de grond gebruikt.
        </p>
        <div class="kansen">
          <article v-for="k in kansen" :key="k.laag" class="kans" :class="{ afwezig: !k.aanwezig }">
            <div class="kans-kop">
              <h4>{{ k.titel }}</h4>
              <span class="kans-ha">{{ k.aanwezig ? `${getal(k.ha)} ha` : 'niet in dit gebied' }}</span>
            </div>
            <div v-if="k.aanwezig && uplg" class="balk" role="img"
                 :aria-label="`${getal(k.aandeel * 100, 0)}% van de landbouwgrond`">
              <span :style="{ width: `${Math.max(1, k.aandeel * 100)}%` }"></span>
            </div>
            <p>{{ k.wat }}</p>
            <p class="wie"><strong>Met wie:</strong> {{ k.wie }}</p>
            <p v-if="k.bron" class="bronregel">{{ bronNaam(k.bron) }}<template v-if="k.vindplaats">, {{ k.vindplaats }}</template></p>
            <button v-if="k.aanwezig" type="button" class="toon-knop" @click="kaart?.toonLaag(`uplg_${k.laag}`)">
              Toon op de kaart
            </button>
          </article>
        </div>
        <Terugval v-if="!uplg" soort="ontbreekt">
          De kaarten van het {{ prog }} zijn nog niet opgehaald.
        </Terugval>
      </section>

      <section v-if="meetlat.length" class="card blok">
        <div class="blok-kop"><h3>Waar staan we <span class="eenheid">nulmeting uit openbare bronnen</span></h3></div>
        <p v-if="gp.meetlat_let_op" class="inleiding">{{ gp.meetlat_let_op }}</p>
        <div class="meetlat">
          <div v-for="m in meetlat" :key="m.titel" class="maat">
            <div class="maat-kop"><strong>{{ m.titel }}</strong><span>{{ m.stand }}</span></div>
            <div v-if="m.pct !== null" class="balk" role="img" :aria-label="`${getal(m.pct, 0)}% van het doel`">
              <span :style="{ width: `${Math.max(1, m.pct)}%` }"></span>
            </div>
            <p class="maat-doel">Doel: {{ m.doel }}</p>
            <p class="maat-uitleg">{{ m.toelichting }} <span class="bronregel">{{ bronNaam(m.bron) }}</span></p>
          </div>
        </div>
        <template v-if="structuur.length">
          <h4 class="subkop">De landbouw in {{ gemeente.huidige?.naam }} sinds 2019 <span class="eenheid">context, geen doel</span></h4>
          <div class="tabel-wrap">
          <table class="tabel smal">
            <thead><tr><th scope="col"></th><th scope="col" class="num">2019</th><th scope="col" class="num">{{ structuur[0].jaar }}</th><th scope="col" class="num">Verschil</th></tr></thead>
            <tbody>
              <tr v-for="r in structuur" :key="r.label">
                <td>{{ r.label }}</td><td class="num">{{ getal(r.van) }}</td><td class="num">{{ getal(r.naar) }}</td>
                <td class="num">{{ r.pct > 0 ? '+' : '' }}{{ getal(r.pct, 0) }}%</td>
              </tr>
            </tbody>
          </table>
          </div>
          <p class="voet">
            CBS-landbouwtelling. De kostencijfers van het {{ prog }} gaan alleen over melkvee; voor de
            intensieve veehouderij bestaat geen doorrekening.
          </p>
        </template>
      </section>

      <!-- De WUR rekent per landschap. Zonder eigen deel is er geen landschap
           om voor te rekenen, en dan de bedragen van een ander landschap tonen
           zou een cijfer zijn dat niet over deze gemeente gaat. -->
      <section v-if="!gp.economie" class="card blok">
        <div class="blok-kop"><h3>Wat het een bedrijf kost</h3></div>
        <Terugval soort="ontbreekt">
          Voor {{ gemeente.huidige?.naam ?? 'deze gemeente' }} is er nog geen uitwerking van de kosten per
          bedrijf.
        </Terugval>
      </section>
      <section v-else class="card blok">
        <div class="blok-kop"><h3>Wat het een bedrijf kost <span class="eenheid">{{ gp.economie.titel }}</span></h3></div>
        <div class="naast">
          <div>
            <div class="tabel-wrap">
            <table class="tabel">
              <thead><tr><th scope="col">Maatregel</th><th scope="col" class="num">Per jaar</th></tr></thead>
              <tbody>
                <tr v-for="k in gp.economie.kosten" :key="k.maatregel" :class="{ nvt: !k.van_toepassing }">
                  <td>{{ k.maatregel }}<span v-if="k.noot" class="noot-regel">{{ k.noot }}</span></td>
                  <td class="num">{{ euro(k.euro_per_jaar) }}</td>
                </tr>
              </tbody>
            </table>
            </div>
          </div>
          <div class="referentie">
            <h4>Het gemiddelde bedrijf</h4>
            <dl>
              <dt>Melkveebedrijven in het landschap</dt><dd>{{ getal(gp.economie.referentie.bedrijven) }}</dd>
              <dt>Melkkoeien per bedrijf</dt><dd>{{ getal(gp.economie.referentie.koeien_per_bedrijf) }}</dd>
              <dt>Hectare per bedrijf</dt><dd>{{ getal(gp.economie.referentie.ha_per_bedrijf) }}</dd>
              <dt>Koeien per hectare</dt><dd>{{ getal(gp.economie.referentie.koeien_per_ha, 2) }}</dd>
            </dl>
          </div>
        </div>
        <ul class="kanttekeningen">
          <li v-for="(t, n) in gp.economie.kanttekeningen" :key="n">{{ t }}</li>
        </ul>
        <p class="bronregel">{{ bronNaam(gp.economie.bron) }}, {{ gp.economie.vindplaats }}</p>
      </section>

      <section v-if="!provinciaal" class="card blok">
        <div class="blok-kop"><h3>Het verhaal van de provincie</h3></div>
        <Terugval soort="ontbreekt" badge="Nog niet uitgewerkt">
          Voor de provincie {{ profiel?.provincie ?? '' }} staat het verhaal van het {{ prog }} (waarom en wat,
          regelingen, de juridische en sociale kanttekeningen en de stappen voor de gemeente) nog niet in
          het dashboard. Wat hierboven staat, komt uit de kaarten en cijfers van deze gemeente zelf. Het
          verhaal van een andere provincie hoort hier niet.
        </Terugval>
      </section>
      <section v-if="provinciaal" class="card blok">
        <div class="blok-kop"><h3>Regelingen en ondersteuning <span class="eenheid">voor wie wil bewegen</span></h3></div>
        <div class="tabel-wrap">
          <table class="tabel">
            <thead>
              <tr><th scope="col">Regeling</th><th scope="col">Voor</th><th scope="col">Wat</th><th scope="col">Bedrag</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in gp.regelingen" :key="r.naam">
                <td><strong>{{ r.naam }}</strong></td>
                <td>{{ r.voor }}</td>
                <td class="uitleg-cel">{{ r.wat }}</td>
                <td>{{ r.bedrag ?? '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="gp.regelingen_let_op" class="voet">{{ gp.regelingen_let_op }}</p>
      </section>

      <!-- Een provincie zonder sociaal of juridisch onderzoek (Zuid-Holland)
           krijgt geen lege kaart met een kop zonder bron. -->
      <section v-if="provinciaal && (gp.sociaal.length || gp.juridisch.length)" class="card blok">
        <div class="blok-kop"><h3>Kanttekeningen uit de onderzoeken</h3></div>
        <Toelichting v-if="gp.sociaal.length" :kop="`Sociale effecten — ${bronNaam(gp.sociaal_bron)}`">
          <ul class="punten">
            <li v-for="(s, n) in gp.sociaal" :key="n">{{ s.punt }} <span class="vindplaats">{{ s.vindplaats }}</span></li>
          </ul>
          <p v-if="gp.sociaal_let_op" class="voet">{{ gp.sociaal_let_op }}</p>
        </Toelichting>
        <Toelichting v-if="gp.juridisch.length" :kop="`Juridisch — ${bronNaam(gp.juridisch_bron)}`">
          <ul class="punten">
            <li v-for="(s, n) in gp.juridisch" :key="n">{{ s.punt }} <span class="vindplaats">{{ s.vindplaats }}</span></li>
          </ul>
        </Toelichting>
      </section>

      <p v-if="provinciaal" class="bron">
        {{ gp.metadata.bron }} · bijgewerkt {{ new Date(gp.metadata.gegenereerd_op).toLocaleDateString('nl-NL') }} ·
        {{ gp.metadata.let_op }}
      </p>
    </template>

    <!-- De bronnen van deze pagina met link, altijd zichtbaar: wie de pagina
         doorstuurt of print, ziet zonder klikken waar de cijfers vandaan komen. -->
    <BronVermelding :sleutels="[...KANS_BRONNEN, ...(gp ? bronnenVoorProvincie(['uplg_kaarten', 'natuurbeheerplan', 'cbs_landbouw', 'cbs_mest', 'aerius_depositie'],
      { uplg: uplg?.metadata.bron_sleutel, natuur: natuur?.metadata.bron_sleutel }) : [])]" />
  </div>
</template>

<style scoped>
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; text-wrap: pretty; }
.twee { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
@media (max-width: 800px) { .twee { grid-template-columns: 1fr; } }
.kop { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); margin-bottom: 6px; }
.groot { font-size: var(--letter-basis); line-height: var(--regel-ruim); max-width: var(--maat); text-wrap: pretty; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin-bottom: 8px; }
.kpi-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.kpi-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 4px 0; font-variant-numeric: tabular-nums; }
.kpi-waarde.klein { font-size: var(--letter-kop); }
.kpi-sub { font-size: var(--letter-klein); color: var(--text-muted); }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin: 6px 0 18px; max-width: var(--maat); }
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.naar-kaart { font-size: var(--letter-klein); }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); margin-bottom: 12px; max-width: var(--maat); text-align: left; hyphens: manual; }
.kansen { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; }
.kans { border: 1px solid var(--border); border-radius: var(--hoek); padding: 12px 14px; font-size: var(--letter-gewoon); display: flex; flex-direction: column; gap: 6px; }
.kans.afwezig { border-style: dashed; }
.kans-kop { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }
.kans-kop h4 { font-size: var(--letter-gewoon); font-weight: 600; }
.kans-ha { font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap; }
.kans p { color: var(--text-muted); text-wrap: pretty; }
.balk { height: 6px; background: var(--surface2); border-radius: 3px; overflow: hidden; }
.balk span { display: block; height: 100%; background: var(--serie-6); }
.wie { font-size: var(--letter-klein); }
.sporen { padding-left: 20px; display: flex; flex-direction: column; gap: 10px; font-size: var(--letter-gewoon); max-width: var(--maat); }
.sporen p { color: var(--text-muted); margin-top: 2px; }
.conclusie { font-size: var(--letter-gewoon); margin-top: 14px; padding: 10px 12px; border-radius: var(--hoek); background: var(--surface2); max-width: var(--maat); }
.gebieden { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
.gebied { border: 1px solid var(--border); border-radius: var(--hoek); padding: 12px 14px; font-size: var(--letter-gewoon); display: flex; flex-direction: column; gap: 8px; }
.gebied h4 { font-size: var(--letter-gewoon); font-weight: 600; }
.nr { display: inline-flex; width: 20px; height: 20px; align-items: center; justify-content: center; border-radius: 50%;
  background: var(--surface2); border: 1px solid var(--border); font-size: var(--letter-klein); margin-right: 4px; }
.gebied-sub { color: var(--text-muted); }
.soort { font-size: var(--letter-klein); color: var(--text-muted); }
.toon-knop.meer { margin-top: 14px; }
.deelkop { font-size: var(--letter-kop); font-weight: 700; margin: 28px 0 12px; }
.chips { list-style: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 6px; }
.chips li { font-size: var(--letter-klein); padding: 2px 8px; border-radius: 999px; border: 1px solid var(--border); background: var(--surface2); }
.gebied-knoppen { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.meetlat { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 16px; }
.maat { font-size: var(--letter-gewoon); display: flex; flex-direction: column; gap: 5px; }
.maat-kop { display: flex; justify-content: space-between; gap: 10px; align-items: baseline; }
.maat-kop span { font-variant-numeric: tabular-nums; white-space: nowrap; }
.maat-doel { font-size: var(--letter-klein); }
.maat-uitleg { font-size: var(--letter-klein); color: var(--text-muted); }
.maat-uitleg .bronregel { display: block; }
.subkop { font-size: var(--letter-gewoon); font-weight: 600; margin: 18px 0 6px; }
.tabel.smal { max-width: 520px; }
.toon-knop.primair { background: var(--text); color: var(--bg, #fff); border-color: var(--text); }
.toon-knop:disabled { opacity: .6; cursor: default; }
.beeld-balk { display: flex; gap: 10px; margin-bottom: 14px; }
.gebiedsbeeld { background: var(--surface, #fff); border: 1px solid var(--border); border-radius: var(--hoek); padding: 28px 32px;
  max-width: 900px; font-size: var(--letter-gewoon); line-height: var(--regel-ruim); }
.gebiedsbeeld h2 { font-size: var(--letter-cijfer); font-weight: 700; margin: 2px 0 10px; }
.gebiedsbeeld h3 { font-size: var(--letter-basis); font-weight: 600; margin: 20px 0 8px; }
.gebiedsbeeld section p { margin-bottom: 6px; max-width: var(--maat); }
.beeld-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); }
.beeld-cijfers { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 16px 0 4px; }
.beeld-cijfers div { border: 1px solid var(--border); border-radius: var(--hoek); padding: 10px 12px; display: flex; flex-direction: column; }
.beeld-cijfers strong { font-size: var(--letter-kop); font-variant-numeric: tabular-nums; }
.beeld-cijfers span { font-size: var(--letter-klein); color: var(--text-muted); }
@media (max-width: 700px) { .beeld-cijfers { grid-template-columns: 1fr 1fr; } }
@media print {
  .beeld-balk { display: none; }
  .gebiedsbeeld { border: 0; padding: 0; max-width: none; }
  .gebiedsbeeld section { break-inside: auto; }
  .gebiedsbeeld tr, .gebiedsbeeld .kaart { break-inside: avoid; }
  .gebiedsbeeld h3 { break-after: avoid; }
}
.toon-knop { align-self: flex-start; margin-top: 4px; font-size: var(--letter-klein); padding: 4px 10px; border-radius: var(--hoek-sm);
  border: 1px solid var(--border); background: var(--surface2); color: var(--text); cursor: pointer; }
.toon-knop:hover { border-color: var(--border-sterk); }
.bronregel { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 4px; }
.naast { display: grid; grid-template-columns: 1.6fr 1fr; gap: 20px; align-items: start; }
@media (max-width: 800px) { .naast { grid-template-columns: 1fr; } }
.tabel th, .tabel td { text-align: left; padding: 8px 10px;
  border-bottom: 1px solid color-mix(in srgb, var(--border) 50%, transparent); vertical-align: top; }
.tabel .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.nvt td { color: var(--text-muted); }
.noot-regel { display: block; font-size: var(--letter-klein); margin-top: 2px; }
.uitleg-cel { color: var(--text-muted); max-width: 46ch; }
.referentie h4 { font-size: var(--letter-klein); font-weight: 600; margin-bottom: 6px; }
.referentie dl { display: grid; grid-template-columns: 1fr auto; gap: 4px 12px; font-size: var(--letter-gewoon); }
.referentie dt { color: var(--text-muted); }
.referentie dd { margin: 0; font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }
.kanttekeningen { font-size: var(--letter-klein); color: var(--text-muted); margin: 12px 0 0; padding-left: 18px; max-width: var(--maat); }
.kanttekeningen li { margin-bottom: 4px; }
.stappen { padding-left: 20px; display: flex; flex-direction: column; gap: 12px; font-size: var(--letter-gewoon); max-width: var(--maat); }
.stappen p { color: var(--text-muted); margin-top: 2px; }
.stappen .wie { font-size: var(--letter-klein); }
.punten { font-size: var(--letter-gewoon); padding-left: 18px; display: flex; flex-direction: column; gap: 6px; }
.vindplaats { font-size: var(--letter-klein); color: var(--text-muted); white-space: nowrap; }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron { font-size: var(--letter-klein); color: var(--text-muted); }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>

<!-- Niet gescopet: de kopregel en de scrollcontainer horen bij de schil. Zolang
     het gebiedsbeeld open is, verdwijnt de kopregel op papier en mag de pagina
     over meerdere vellen doorlopen (de schil is anders één scherm hoog). -->
<style>
@media print {
  html.gebiedsbeeld-open .kop,
  html.gebiedsbeeld-open .skip-link,
  html.gebiedsbeeld-open .kiezer,
  html.gebiedsbeeld-open .leaflet-control-zoom { display: none !important; }
  html.gebiedsbeeld-open .schil,
  html.gebiedsbeeld-open .kolom,
  html.gebiedsbeeld-open .inhoud { height: auto !important; overflow: visible !important; max-width: none !important; padding: 0 !important; }
  html.gebiedsbeeld-open { print-color-adjust: exact; -webkit-print-color-adjust: exact; }
}
</style>
