<script setup lang="ts">
// De eerste pagina van Onderwijs, Vrije tijd, Wonen en Buitenruimte (10-12-2026):
// wat het domein netto kost, per taakveld, en of de begroting dat goed raamde.
// Eén component voor vier routes; welk domein volgt uit de route (DOMEIN_KOSTEN
// in lib/domeinkosten.ts). Bovenaan, via PaginaUitleg, de vraag en de
// geldregel.
//
// Begint met het antwoord: één zin, dan de tabel
// met vijf kolommen. Geen kleur: hogere kosten zijn geen fout.
//
// Daaronder: wat er in het domein gebeurt (open data, fetch_domeinen.py),
// alleen indicatoren waar de gemeente zelf op stuurt of voor betaalt:
// woningbouw en sociale huur, leerlingen (huisvesting, vervoer), zwembad en
// bibliotheek, zonnepanelen en afval. Afstand tot station of snelweg niet:
// daar gaat de gemeente niet over.
import { ref, computed, watch } from 'vue';
import { useRoute } from 'vue-router';
import { useGemeente } from '@/stores/gemeente';
import { PAGINAS } from '@/lib/paginas';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Terugval from '@/components/Terugval.vue';
import Toelichting from '@/components/Toelichting.vue';
import ZieOok from '@/components/ZieOok.vue';
import { bedragK, bedragLeesbaar } from '@/lib/bedrag';
import {
  laadIv3Index, laadIv3Taakvelden, laadIv3Gemeente, OntbrekendeData,
  type Iv3Index, type Iv3Taakvelden, type Iv3Gemeente,
} from '@/lib/iv3';
import { DOMEIN_KOSTEN, domeinKosten, grootste } from '@/lib/domeinkosten';
import SociaalCijfers, { type Thema } from '@/components/SociaalCijfers.vue';
import {
  spreidingVan, laatste, laadBasisscholen, basisscholenKern, laadSociaal,
  type Domein, type SociaalData, type BasisscholenData,
} from '@/lib/sociaal';

const route = useRoute();
const gemeente = useGemeente();

const id = computed(() => String(route.name ?? ''));
const def = computed(() => DOMEIN_KOSTEN[id.value] ?? null);
const pagina = computed(() => PAGINAS.find((p) => p.id === id.value) ?? null);

// Per domein een verwijzing naar de pagina's die er al over gaan.
const ZIE_OOK: Record<string, { pagina: string; waarom: string }[]> = {
  onderwijs: [{ pagina: 'jeugdsignalen', waarom: 'voortijdig schoolverlaten staat bij Jeugd.' }],
  vrijetijd: [{ pagina: 'gezondheid', waarom: 'bewegen en de beweegrichtlijn per inwoner.' }],
  wonen: [
    { pagina: 'huisvesting', waarom: 'de taakstelling voor statushouders.' },
    { pagina: 'ontwikkelruimte', waarom: 'woningbouw die op stikstof wacht.' },
  ],
  buitenruimte: [{ pagina: 'afval', waarom: 'hoeveel afval er is en hoeveel er gescheiden wordt.' }],
};

// Wat er gebeurt: per domein de thema's van SociaalCijfers.
const CIJFERS: Record<string, { domein: Domein; themas: Thema[] }> = {
  wonen: { domein: 'wonen', themas: [
    { id: 'bouwen', naam: 'Bouwen', kaart: ['wonen_nieuwbouw_per1000'], blokken: [
      { sleutel: 'wonen_nieuwbouw_per1000' }, { sleutel: 'wonen_nieuwbouw', aantal: true },
      { sleutel: 'wonen_voorraad', aantal: true },
    ] },
    { id: 'voorraad', naam: 'Wie bezit de woningen', kaart: ['wonen_corporatie_pct', 'wonen_woz'], blokken: [
      { sleutel: 'wonen_corporatie_pct', uitleg: 'Daarover maakt de gemeente prestatieafspraken met de corporatie.' },
      { sleutel: 'wonen_koop_pct' },
      { sleutel: 'wonen_woz', uitleg: 'De grondslag van de OZB; de gemeente kiest het tarief.' },
    ] },
  ] },
  onderwijs: { domein: 'onderwijs', themas: [
    { id: 'leerlingen', naam: 'Leerlingen', blokken: [
      { sleutel: 'leerlingen_po', aantal: true, uitleg: 'Bepaalt hoeveel lokalen de gemeente moet huisvesten.' },
      { sleutel: 'leerlingen_vo', aantal: true },
      { sleutel: 'leerlingen_so', aantal: true, uitleg: 'Vaak met leerlingenvervoer, dat de gemeente betaalt.' },
    ] },
    { id: 'verder', naam: 'Mbo, hbo en wo', blokken: [
      { sleutel: 'leerlingen_mbo', aantal: true }, { sleutel: 'leerlingen_hbo', aantal: true },
      { sleutel: 'leerlingen_wo', aantal: true },
    ] },
  ] },
  vrijetijd: { domein: 'vrijetijd', themas: [
    { id: 'bewegen', naam: 'Sporten en bewegen', blokken: [{ sleutel: 'sporter' }, { sleutel: 'beweegrichtlijn' }] },
    { id: 'voorzieningen', naam: 'Voorzieningen', kaart: ['afstand_zwembad', 'afstand_bibliotheek'], blokken: [
      { sleutel: 'afstand_zwembad', uitleg: 'Een eigen zwembad of niet is een keuze van de raad.' },
      { sleutel: 'afstand_bibliotheek' }, { sleutel: 'afstand_podium' },
    ] },
  ] },
  buitenruimte: { domein: 'buitenruimte', themas: [
    { id: 'afval', naam: 'Afval', blokken: [{ sleutel: 'afval_restafval' }, { sleutel: 'afval_gescheiden' }] },
    { id: 'zon', naam: 'Zonnepanelen', blokken: [{ sleutel: 'zon_installaties_per1000' }] },
  ] },
};
const cijfers = computed(() => CIJFERS[id.value] ?? null);
const nu = (d: SociaalData, code: string, s: string) => laatste(d, code, s);
const fmt = (n: number) => n.toLocaleString('nl-NL');

// Onderwijs: de basisscholen in de gemeente (DUO), voor onderwijshuisvesting.
// Naast het aantal kinderen dat er woont (CBS), want dat verschil gaat elders
// naar school, of komt van elders.
const scholen = ref<BasisscholenData | null>(null);
const wonend = ref<{ waarde: number; periode: string } | null>(null);
watch([() => gemeente.actief, id], async ([slug, pid]) => {
  scholen.value = null; wonend.value = null;
  if (pid !== 'onderwijs' || !slug) return;
  try {
    const d = await laadBasisscholen(slug);
    if (gemeente.actief === slug) scholen.value = d;
    const o = await laadSociaal('onderwijs');
    const l = d ? laatste(o, d.gemeente.code, 'leerlingen_po') : null;
    if (gemeente.actief === slug && l) wonend.value = { waarde: l.waarde, periode: l.periode.label };
  } catch { /* zonder scholen geen blok; de rest van de pagina staat er gewoon */ }
}, { immediate: true });
const sk = computed(() => basisscholenKern(scholen.value));

const index = ref<Iv3Index | null>(null);
const tv = ref<Iv3Taakvelden | null>(null);
const g = ref<Iv3Gemeente | null>(null);
const status = ref<'laden' | 'klaar' | 'buiten' | 'ontbreekt' | 'fout'>('laden');
const fout = ref('');

watch(() => gemeente.actief, async (slug) => {
  status.value = 'laden';
  g.value = null;
  if (!slug) return;
  try {
    if (!index.value || !tv.value) [index.value, tv.value] = await Promise.all([laadIv3Index(), laadIv3Taakvelden()]);
    const info = index.value.gemeenten.find((x) => x.slug === slug);
    if (!info) { status.value = 'buiten'; return; }
    g.value = await laadIv3Gemeente(info.code);
    status.value = 'klaar';
  } catch (e) {
    if (e instanceof OntbrekendeData) { status.value = 'ontbreekt'; return; }
    status.value = 'fout';
    fout.value = e instanceof Error ? e.message : String(e);
  }
}, { immediate: true });

const inwoners = computed(() => index.value?.gemeenten.find((x) => x.slug === gemeente.actief)?.inwoners ?? null);
const k = computed(() => (def.value && g.value && tv.value ? domeinKosten(def.value, g.value, tv.value, inwoners.value) : null));
const top = computed(() => (k.value ? grootste(k.value) : null));
const verschil = computed(() => {
  const x = k.value;
  if (!x || x.totaal.begroot == null) return null;
  return x.totaal.rekening[x.laatste] - x.totaal.begroot;
});
const euro = (v: number) => `${v < 0 ? '−' : ''}€ ${Math.abs(v).toLocaleString('nl-NL')}`;
const opbrengst = computed(() => !!k.value && k.value.totaal.rekening[k.value.laatste] < 0);
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">{{ pagina?.titel }} — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Netto lasten per taakveld uit de jaarrekening, met de begroting ernaast</p>
    <PaginaUitleg>
      Wat {{ def?.onderwerp }} de gemeente netto kost: de lasten min de baten, per taakveld, zoals de
      gemeente het aan het CBS levert. De laatste kolom is wat de begroting voor het laatste jaar raamde.
      Een groot verschil tussen begroting en rekening is een vraag aan de organisatie, geen oordeel.
    </PaginaUitleg>

    <Terugval v-if="status === 'ontbreekt'">De Iv3-cijfers zijn nog niet opgehaald.</Terugval>
    <Terugval v-else-if="status === 'fout'" soort="fout">{{ fout }}</Terugval>
    <Terugval v-else-if="status === 'buiten'">
      {{ gemeente.huidige?.naam }} ligt buiten de gemeenten waarvoor de Iv3-cijfers zijn opgehaald.
    </Terugval>
    <p v-else-if="status === 'laden'" class="tekst">Laden…</p>
    <Terugval v-else-if="!k">Voor {{ gemeente.huidige?.naam }} is er nog geen jaarrekening bij het CBS.</Terugval>

    <template v-else>
      <p class="kernzin">
        In {{ k.laatste }} {{ opbrengst ? 'leverde' : 'kostte' }} {{ def?.onderwerp }} de gemeente netto
        <strong>{{ bedragLeesbaar(Math.abs(k.totaal.rekening[k.laatste])) }}</strong>{{ opbrengst ? ' op' : '' }}<template v-if="k.perInwoner != null && !opbrengst">,
        {{ euro(k.perInwoner) }} per inwoner</template>.
        <template v-if="top">Het grootste deel: {{ top.naam.toLowerCase() }} ({{ bedragLeesbaar(top.rekening[k.laatste]) }}).</template>
        <template v-if="verschil != null && k.totaal.begroot != null">
          De begroting raamde {{ bedragLeesbaar(k.totaal.begroot) }}<template v-if="Math.abs(verschil) >= 50">;
          de rekening kwam {{ bedragLeesbaar(Math.abs(verschil)) }} {{ verschil > 0 ? 'hoger' : 'lager' }} uit</template>.
        </template>
      </p>

      <div class="card blok">
        <div class="tabel-wrap"><table class="tabel">
          <thead><tr>
            <th>Taakveld</th>
            <th v-for="j in k.jaren" :key="j" class="getal">{{ j }}</th>
            <th class="getal">Begroot {{ k.laatste }}</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in k.rijen" :key="r.code">
              <td>{{ r.naam }}</td>
              <td v-for="j in k.jaren" :key="j" class="getal">{{ bedragK(r.rekening[j]) }}</td>
              <td class="getal gedempt">{{ r.begroot == null ? '—' : bedragK(r.begroot) }}</td>
            </tr>
          </tbody>
          <tfoot><tr>
            <th>Totaal</th>
            <th v-for="j in k.jaren" :key="j" class="getal">{{ bedragK(k.totaal.rekening[j]) }}</th>
            <th class="getal">{{ k.totaal.begroot == null ? '—' : bedragK(k.totaal.begroot) }}</th>
          </tr>
          <tr v-for="r in k.apart" :key="r.code" class="apart">
            <td>{{ r.naam }} <span class="gedempt">(apart, niet in het totaal)</span></td>
            <td v-for="j in k.jaren" :key="j" class="getal">{{ bedragK(r.rekening[j]) }}</td>
            <td class="getal gedempt">{{ r.begroot == null ? '—' : bedragK(r.begroot) }}</td>
          </tr></tfoot>
        </table></div>
        <p class="eenheid">Netto lasten, × € 1.000. Een negatief bedrag: de baten zijn hoger dan de lasten.
          <template v-if="k.apart.length"> De grondexploitatie staat apart: winst of verlies op grond schommelt
          met de verkoop van kavels en zegt weinig over wat wonen jaarlijks kost.</template></p>
        <Toelichting kop="Wat dit wel en niet zegt">
          <p>
            De cijfers zijn wat de gemeente zelf aan het CBS levert (Iv3), per taakveld. Kosten van het
            ambtelijk apparaat staan grotendeels onder overhead en tellen hier niet mee; een gemeente die
            veel via een gemeenschappelijke regeling doet, ziet hier alleen haar bijdrage.
          </p>
          <p>
            Onder <em>Wat er gebeurt</em> staan alleen cijfers waar de gemeente zelf op stuurt of voor betaalt.
            Verkeersongevallen, de staat van wegen en riolering en de eigen woningbouwplanning staan niet in
            open data per gemeente; die horen in de begroting en de jaarverslagen.
          </p>
        </Toelichting>
      </div>
    </template>

    <template v-if="cijfers && status !== 'laden'">
      <h2 class="kop2">Wat er gebeurt</h2>
      <div v-if="id === 'onderwijs' && sk" class="card blok">
        <div class="blok-kop"><h3>Basisscholen in {{ scholen?.gemeente.naam }}</h3>
          <span class="badge badge-blue">{{ sk.nu }}</span></div>
        <p class="kernzin">
          De {{ sk.aantal }} basisscholen in {{ scholen?.gemeente.naam }} hebben samen
          <strong>{{ fmt(sk.totaal) }} leerlingen</strong><template v-if="sk.totaalTerug != null"> ({{ sk.terug }}: {{ fmt(sk.totaalTerug) }})</template>.
          <template v-if="wonend"> Er wonen {{ fmt(wonend.waarde) }} basisschoolkinderen in de gemeente; het verschil gaat per
            saldo {{ wonend.waarde > sk.totaal ? 'buiten de gemeente naar school' : 'van buiten de gemeente hier naar school' }}.</template>
          <template v-if="sk.totaalVijf != null"> DUO verwacht {{ fmt(sk.totaalVijf) }} leerlingen in {{ sk.vijf }}<template
            v-if="sk.totaalTien != null"> en {{ fmt(sk.totaalTien) }} in {{ sk.tien }}</template>.</template>
        </p>
        <div class="tabel-wrap"><table class="tabel">
          <thead><tr>
            <th>School</th><th class="getal">{{ sk.terug }}</th><th class="getal">{{ sk.nu }}</th>
            <th v-if="sk.vijf" class="getal">Prognose {{ sk.vijf }}</th><th v-if="sk.tien" class="getal">Prognose {{ sk.tien }}</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in sk.scholen" :key="r.naam">
              <td>{{ r.naam }} <span class="gedempt">{{ r.denominatie.toLowerCase() }}</span></td>
              <td class="getal">{{ r.terug == null ? '—' : fmt(r.terug) }}</td>
              <td class="getal">{{ r.nu == null ? '—' : fmt(r.nu) }}</td>
              <td v-if="sk.vijf" class="getal gedempt">{{ r.vijf == null ? '—' : fmt(r.vijf) }}</td>
              <td v-if="sk.tien" class="getal gedempt">{{ r.tien == null ? '—' : fmt(r.tien) }}</td>
            </tr>
          </tbody>
          <tfoot><tr>
            <th>Totaal</th><th class="getal">{{ sk.totaalTerug == null ? '—' : fmt(sk.totaalTerug) }}</th><th class="getal">{{ fmt(sk.totaal) }}</th>
            <th v-if="sk.vijf" class="getal">{{ sk.totaalVijf == null ? '—' : fmt(sk.totaalVijf) }}</th>
            <th v-if="sk.tien" class="getal">{{ sk.totaalTien == null ? '—' : fmt(sk.totaalTien) }}</th>
          </tr></tfoot>
        </table></div>
        <p class="eenheid">{{ scholen?.metadata.toelichting }} Bron: DUO, leerlingen per vestiging en prognoses per vestiging<template
          v-if="wonend">; kinderen die er wonen: CBS {{ wonend.periode }}</template>.</p>
      </div>
      <SociaalCijfers :key="id" :domein="cijfers.domein" :themas="cijfers.themas" kaart-kop="Op de kaart: de regio">
        <template #default="{ data, code }">
          <div v-if="id === 'onderwijs' && spreidingVan(data.spreiding?.mbo, code)" class="card blok">
            <template v-for="sp in [spreidingVan(data.spreiding?.mbo, code)!]" :key="sp.jaar">
              <div class="blok-kop"><h3>Waar mbo-studenten uit {{ data.gebieden[code]?.naam }} studeren</h3>
                <span class="badge badge-blue">{{ sp.jaar }}</span></div>
              <p class="kernzin">
                DUO telt {{ fmt(sp.totaal) }} mbo-studenten uit {{ data.gebieden[code]?.naam }}<template
                  v-if="sp.rijen[0]">; {{ sp.rijen[0].aandeel }}% studeert in {{ sp.rijen[0].plaats }}</template>.
                <template v-if="nu(data, code, 'leerlingen_mbo')">Het CBS telt er
                  {{ fmt(nu(data, code, 'leerlingen_mbo')!.waarde) }}: het verschil zijn kleine groepjes die
                  DUO afschermt.</template>
              </p>
              <ul class="staven" aria-label="Mbo-studenten naar plaats van de instelling">
                <li v-for="r in sp.rijen" :key="r.plaats">
                  <span class="plaats">{{ r.plaats }}</span>
                  <span class="staaf"><span :style="{ width: `${Math.max(1, (r.aantal / sp.rijen[0].aantal) * 100)}%` }" /></span>
                  <span class="getal">{{ fmt(r.aantal) }}</span>
                  <span class="instellingen">{{ r.instellingen.join(', ') || 'plaatsen met minder dan 10 studenten' }}
                    · {{ sp.eerste }}: {{ fmt(r.toen) }}</span>
                </li>
              </ul>
              <p class="eenheid">
                {{ data.spreiding!.mbo.toelichting }} In {{ sp.jaar }} schermde DUO {{ sp.cellen }} cellen af:
                {{ sp.verborgen[0] }} tot {{ sp.verborgen[1] }} studenten die hier niet in staan. Waar vo-leerlingen
                naar school gaan, publiceert DUO alleen tot 2015; voor hbo en wo niet naar woongemeente.
              </p>
            </template>
          </div>
        </template>
      </SociaalCijfers>
    </template>
    <ZieOok v-for="z in (status === 'klaar' ? ZIE_OOK[id] ?? [] : [])" :key="z.pagina" :pagina="z.pagina">{{ z.waarom }}</ZieOok>
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.kernzin { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 16px; max-width: 72ch; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); margin: 8px 0 0; }
.gedempt { color: var(--text-muted); }
.apart td { font-weight: 400; }
.kop2 { font-size: var(--letter-groot); font-weight: 600; margin: 28px 0 10px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; flex-wrap: wrap; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.staven { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; max-width: 720px; }
.staven li { display: grid; grid-template-columns: 9em 1fr 4em; align-items: center; gap: 4px 10px; }
.staven .plaats { font-size: var(--letter-gewoon); }
.staven .staaf { height: 10px; background: var(--surface2); border-radius: 0 4px 4px 0; overflow: hidden; }
.staven .staaf span { display: block; height: 100%; background: var(--serie-1); border-radius: 0 4px 4px 0; }
.staven .getal { text-align: right; font-variant-numeric: tabular-nums; font-size: var(--letter-gewoon); font-weight: 600; }
.staven .instellingen { grid-column: 2 / 4; font-size: var(--letter-klein); color: var(--text-muted); }
tfoot th, .apart td { text-align: left; }
</style>
