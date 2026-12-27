<script setup lang="ts">
// De stand van zaken per domein, op Vandaag (Start.vue): per domein één kaart met
// de kern van de pagina waar hij naar doorlinkt.
//
// ÉÉN BRON PER CIJFER
//   Elk kerncijfer komt uit lib/kern.ts, die rekent met dezelfde bron en
//   dezelfde libfuncties als de detailpagina. Een dashboardcijfer dat afwijkt
//   van zijn detailpagina is erger dan geen cijfer.
//
// ELKE KAART LAADT LOS
//   Meerdere bronnen, en een dashboard dat valt zodra er één ontbreekt is een
//   dashboard dat meestal leeg is. Mist een gemeente een héél domein (geen
//   Landelijk gebied, buiten de selectie van de jeugdcijfers), dan is er geen
//   kaart; gaat het laden mis, dan zegt de kaart dat in één regel en blijft de
//   rest staan. Een ontbrekende
//   sectie verbergen, een lege plek binnen een sectie benoemen.
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadFinData, heeft } from '@/lib/findata';
import { laadRegios, laadTrajecten, OntbrekendeData } from '@/lib/jeugd';
import { laadHuisvesting, laadOekraine } from '@/lib/opvang';
import { laadStikstof, mol, type DepositieData, type IndicatorData } from '@/lib/stikstof';
import type { UplgData } from '@/lib/opendata';
import { bedragLeesbaar, bedragLeesbaarEuro } from '@/lib/bedrag';
import {
  financienKern, financienPeriode, jeugdKern, jeugdCodes, opvangKern, werkKernUit,
  stikstofKern, gebiedKern, pct0, datumTekst, saldoTekst,
  type FinKern, type JeugdKern, type OpvangKern, type WerkKern, type StikstofKern, type GebiedKern,
  type Jaarbedrag, type Kleur,
} from '@/lib/kern';

/** De toestand van één kaart. 'weg' = dit domein heeft de gemeente niet; dan
 *  staat er geen kaart. 'fout' = het hoort er te zijn maar laden mislukte. */
type Kaart<T> = { staat: 'laden' } | { staat: 'ok'; kern: T } | { staat: 'weg' } | { staat: 'fout' };

const gemeente = useGemeente();
const naam = computed(() => gemeente.huidige?.naam ?? '');
const huidigJaar = String(new Date().getFullYear());

const financien = ref<Kaart<FinKern>>({ staat: 'laden' });
const jeugd = ref<Kaart<JeugdKern>>({ staat: 'laden' });
const opvang = ref<Kaart<OpvangKern>>({ staat: 'laden' });
const werk = ref<Kaart<WerkKern>>({ staat: 'laden' });
// Landelijk gebied: wat er op eigen grond ligt (gebied); alleen zonder die
// cijfers de stikstoftelling op Natura 2000 in de omgeving (stikstof).
const landelijk = ref<Kaart<{ gebied: GebiedKern | null; stikstof: StikstofKern | null }>>({ staat: 'laden' });

// Bij een gemeentewissel lopen er nog verzoeken voor de vorige gemeente. Die
// mogen hun antwoord niet meer neerzetten: dan stonden de cijfers van Baarn
// onder de kop van Woudenberg. Elk laadrondje krijgt daarom een volgnummer.
let ronde = 0;

/** Laadt één kaart en vangt alles af: een fout in de ene kaart raakt de
 *  andere niet. Een ontbrekend databestand (OntbrekendeData) is geen fout maar
 *  "dit domein is er niet". */
async function vul<T>(doel: { value: Kaart<T> }, mijn: number, werkje: () => Promise<T | null>) {
  doel.value = { staat: 'laden' };
  let uit: Kaart<T>;
  try {
    const kern = await werkje();
    uit = kern == null ? { staat: 'weg' } : { staat: 'ok', kern };
  } catch (e) {
    uit = e instanceof OntbrekendeData ? { staat: 'weg' } : { staat: 'fout' };
  }
  if (mijn === ronde) doel.value = uit;
}

async function laad() {
  const slug = gemeente.actief;
  if (!slug) return;
  const mijn = ++ronde;

  // FinData eerst als belofte delen: drie kaarten lezen eruit, en de
  // capability-vraag voor Landelijk gebied hangt eraan.
  const finBelofte = laadFinData(slug);
  finBelofte.catch(() => {});

  vul(financien, mijn, async () => {
    const d = await finBelofte;
    return financienKern(d.fin.BASE_FIN, huidigJaar);
  });

  vul(werk, mijn, async () => {
    const d = await finBelofte;
    // werkKernUit kiest de bron: de eigen taakvelden, anders de Iv3-levering
    // (WERK_IV3). De kaart noemt die bron in de voet.
    return werkKernUit(d.fin);
  });

  vul(landelijk, mijn, async () => {
    // Zonder manifest weten we niet of de gemeente de sectie heeft; dan geen
    // kaart, net als het menu de sectie dan verbergt.
    const d = await finBelofte.catch(() => null);
    if (!d || !heeft(d.manifest, 'landelijk_gebied')) return null;
    const [dep, lb, uplg] = await Promise.all([
      laadStikstof<DepositieData>('depositie.json').catch(() => null),
      laadStikstof<IndicatorData>('landbouw.json').catch(() => null),
      laadStikstof<UplgData>(`uplg/${slug}.json`).catch(() => null),
    ]);
    const stikstof = stikstofKern(dep, slug);
    const gebied = gebiedKern(lb, uplg, slug, stikstof ? stikstof.eigenGebied : null);
    if (!gebied && !stikstof) return null;
    return { gebied, stikstof: gebied ? null : stikstof };
  });

  vul(jeugd, mijn, async () => {
    const regios = await laadRegios();
    const codes = jeugdCodes(regios, slug);
    if (!codes) return null;
    return jeugdKern(await laadTrajecten(), codes.code, codes.regioCode);
  });

  vul(opvang, mijn, async () => {
    // Twee bronnen, elk mag ontbreken. Alleen als beide ontbreken is er geen
    // kaart; faalt er één echt, dan toont de kaart de andere.
    const [h, o] = await Promise.allSettled([laadHuisvesting(), laadOekraine()]);
    const waarde = <T,>(x: PromiseSettledResult<T>) => (x.status === 'fulfilled' ? x.value : null);
    const echteFout = [h, o].find((x) => x.status === 'rejected' && !(x.reason instanceof OntbrekendeData));
    const kern = opvangKern(waarde(h), waarde(o), slug, naam.value);
    if (!kern && echteFout) throw (echteFout as PromiseRejectedResult).reason;
    return kern;
  });
}

watch(() => gemeente.actief, laad, { immediate: true });

// ── Afgeleide teksten ─────────────────────────────────────────────────────
const fk = computed(() => (financien.value.staat === 'ok' ? financien.value.kern : null));

// ── Het meerjarenbeeld als staafjes op eigen schaal ───────────────────────
// Geen canvas maar gewone elementen: zo staat het bedrag als tekst bij elke
// staaf (ook voor een schermlezer en bij afdrukken), en heeft elke reeks zijn
// eigen schaal. Dat laatste is de hele reparatie: op één schaal met de
// realisatie waren de tekortjaren 2028 en 2029 streepjes rond nul.
interface Staaf { jaar: string; bedrag: number; boven: number; hoogte: number; tekort: boolean; label: string }
function staven(reeks: Jaarbedrag[]): { staven: Staaf[]; nul: number } {
  const max = Math.max(0, ...reeks.map((r) => r.bedrag));
  const min = Math.min(0, ...reeks.map((r) => r.bedrag));
  const span = max - min || 1;
  const nul = (max / span) * 100;   // de nullijn, in % van boven
  return {
    nul,
    staven: reeks.map((r) => {
      const h = (Math.abs(r.bedrag) / span) * 100;
      return { jaar: r.jaar, bedrag: r.bedrag, tekort: r.bedrag < 0, hoogte: Math.max(h, 1),
        boven: r.bedrag >= 0 ? nul - h : nul, label: bedragLeesbaar(r.bedrag) };
    }),
  };
}
const ramingStaven = computed(() => staven(fk.value?.raming ?? []));
const realisatieStaven = computed(() => staven(fk.value?.realisatie ?? []));
/** Wat de staafjes zeggen, in één zin: de tekstsamenvatting bij de grafiek. */
const reeksTekst = (reeks: Jaarbedrag[]) =>
  reeks.map((r) => `${r.jaar}: ${bedragLeesbaar(r.bedrag)} ${r.bedrag < 0 ? 'tekort' : 'voordelig'}`).join('; ');
const tekortTekst = computed(() => {
  const k = fk.value;
  if (!k || !k.raming.length) return '';
  const t = k.raming.filter((r) => r.bedrag < 0);
  if (!t.length) return `Alle geraamde jaren ${k.raming[0].jaar}–${k.raming.at(-1)!.jaar} sluiten met een overschot.`;
  return `Tekort geraamd in ${t.map((r) => `${r.jaar} (${bedragLeesbaar(r.bedrag)})`).join(' en ')}.`;
});

/** Houdt een bedrag in lopende tekst bij elkaar: op telefoon brak de regel
 *  anders tussen het minteken en het euroteken ("(−" / "€ 113.000)"). Alleen
 *  voor weergave; de tekst zelf komt ongewijzigd uit lib/kern.ts. */
const bijeen = (t: string) => t.replace(/−€ /g, '−\u2060€\u00a0').replace(/€ /g, '€\u00a0');

const pct1 = (v: number) => v.toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const STATUSKLASSE: Record<Kleur, string> = { pos: 'badge-green', mid: 'badge-orange', neg: 'badge-red', grijs: 'badge-blue' };

const zichtbaar = (k: Kaart<unknown>) => k.staat !== 'weg';
</script>

<template>
  <section id="per-domein" aria-labelledby="kop-per-domein">
    <h2 id="kop-per-domein" class="kop-sectie">Per domein</h2>
    <p class="kop-uitleg">De kern van elke pagina: eerst de conclusie, dan de cijfers waar die op rust, met de
      vergelijking en de peildatum. Een status staat er alleen waar een norm bestaat, en altijd in woorden.</p>
    <div class="domeinen">
      <!-- ── Financiën ─────────────────────────────────────────────────── -->
      <section class="card domein breed" aria-labelledby="kop-financien">
        <div class="domein-kop">
          <h2 id="kop-financien">Financiën</h2>
          <span v-if="fk" class="badge" :class="STATUSKLASSE[fk.status.kleur]">{{ fk.status.tekst }}</span>
        </div>
        <p v-if="financien.staat === 'laden'" class="stil">Laden…</p>
        <p v-else-if="financien.staat !== 'ok'" class="stil">De financiële cijfers zijn nu niet beschikbaar.</p>
        <template v-else-if="fk">
          <div class="cijfers">
            <div v-if="fk.jaarresultaat != null" class="cijfer">
              <div class="cijfer-label">Jaarresultaat {{ fk.laatsteRekening }}</div>
              <div class="cijfer-waarde" :class="fk.jaarresultaat >= 0 ? 'pos' : 'neg'">{{ bedragLeesbaar(fk.jaarresultaat) }}</div>
              <div class="cijfer-sub">{{ fk.jaarresultaat >= 0 ? 'voordelig' : 'nadelig' }} · vastgestelde jaarrekening</div>
            </div>
            <div v-if="fk.saldoLopend != null" class="cijfer">
              <div class="cijfer-label">Saldo begroting {{ fk.lopendJaar }}</div>
              <div class="cijfer-waarde" :class="fk.saldoLopend >= 0 ? 'pos' : 'neg'">{{ bedragLeesbaar(fk.saldoLopend) }}</div>
              <div class="cijfer-sub">{{ fk.saldoLopend >= 0 ? 'sluitend' : 'tekort geraamd' }} · lopend jaar</div>
            </div>
            <div v-if="fk.raming.length" class="cijfer">
              <div class="cijfer-label">Meerjarenbeeld t/m {{ fk.raming.at(-1)!.jaar }}</div>
              <div class="cijfer-waarde" :class="fk.tekortjaren.length ? 'neg' : 'pos'">
                {{ fk.tekortjaren.length ? `${fk.tekortjaren.length} ${fk.tekortjaren.length === 1 ? 'tekortjaar' : 'tekortjaren'}` : 'sluitend' }}
              </div>
              <div class="cijfer-sub">{{ fk.eersteTekort ? `eerste: ${fk.eersteTekort}` : 'hele reeks positief geraamd' }}</div>
            </div>
          </div>

          <div class="reeksen">
            <figure v-if="fk.raming.length" class="reeks">
              <figcaption>Meerjarenraming <span class="eenheid">begrotingssaldo per jaar · eigen schaal</span></figcaption>
              <div class="staafjes" role="img"
                   :aria-label="`Meerjarenraming begrotingssaldo: ${reeksTekst(fk.raming)}`">
                <div class="nullijn" :style="{ top: `${ramingStaven.nul}%` }"></div>
                <div v-for="s in ramingStaven.staven" :key="s.jaar" class="kolom">
                  <div class="staaf" :class="s.tekort ? 'neg-vlak' : 'pos-vlak raming'"
                       :style="{ top: `${s.boven}%`, height: `${s.hoogte}%` }"></div>
                  <span class="staaf-label" :class="{ neg: s.tekort }"
                        :style="s.tekort ? { top: `calc(${s.boven + s.hoogte}% + 3px)` } : { bottom: `calc(${100 - s.boven}% + 3px)` }">{{ s.label }}</span>
                </div>
              </div>
              <div class="jaren" aria-hidden="true">
                <span v-for="s in ramingStaven.staven" :key="s.jaar" :class="{ neg: s.tekort }">{{ s.jaar }}<template v-if="s.tekort"><br>tekort</template></span>
              </div>
              <p class="samenvatting">{{ bijeen(tekortTekst) }}</p>
            </figure>

            <figure v-if="fk.realisatie.length" class="reeks">
              <figcaption>Jaarresultaten <span class="eenheid">vastgestelde jaarrekeningen · eigen schaal</span></figcaption>
              <div class="staafjes" role="img"
                   :aria-label="`Jaarresultaten uit de jaarrekeningen: ${reeksTekst(fk.realisatie)}`">
                <div class="nullijn" :style="{ top: `${realisatieStaven.nul}%` }"></div>
                <div v-for="s in realisatieStaven.staven" :key="s.jaar" class="kolom">
                  <div class="staaf" :class="s.tekort ? 'neg-vlak' : 'pos-vlak'"
                       :style="{ top: `${s.boven}%`, height: `${s.hoogte}%` }"></div>
                  <span class="staaf-label" :class="{ neg: s.tekort }"
                        :style="s.tekort ? { top: `calc(${s.boven + s.hoogte}% + 3px)` } : { bottom: `calc(${100 - s.boven}% + 3px)` }">{{ s.label }}</span>
                </div>
              </div>
              <div class="jaren" aria-hidden="true">
                <span v-for="s in realisatieStaven.staven" :key="s.jaar" :class="{ neg: s.tekort }">{{ s.jaar }}<template v-if="s.tekort"><br>nadelig</template></span>
              </div>
              <p class="samenvatting">Terugkijkend en definitief; de raming ernaast schuift nog met begrotingswijzigingen.</p>
            </figure>
          </div>

          <div class="voet">
            <span>{{ financienPeriode(fk) }} · saldo = baten min lasten</span>
            <span class="links">
              <RouterLink :to="{ name: 'meerjaren' }">Naar Meerjarenperspectief</RouterLink>
              <RouterLink :to="{ name: 'financien' }">Naar Financiën</RouterLink>
            </span>
          </div>
        </template>
      </section>

      <!-- ── Jeugd ─────────────────────────────────────────────────────── -->
      <section v-if="zichtbaar(jeugd)" class="card domein" aria-labelledby="kop-jeugd">
        <div class="domein-kop">
          <h2 id="kop-jeugd">Jeugd</h2>
          <span v-if="jeugd.staat === 'ok' && jeugd.kern.voorlopig" class="badge badge-blue">cijfers {{ jeugd.kern.voorlopig }}</span>
        </div>
        <p v-if="jeugd.staat === 'laden'" class="stil">Laden…</p>
        <p v-else-if="jeugd.staat === 'fout'" class="stil">De jeugdcijfers zijn nu niet beschikbaar.</p>
        <template v-else-if="jeugd.staat === 'ok'">
          <p class="duiding">{{ bijeen(jeugd.kern.zin) }}</p>
          <div class="cijfers">
            <div class="cijfer">
              <div class="cijfer-label">Trajecten zonder verwijzer</div>
              <div class="cijfer-waarde">{{ pct0(jeugd.kern.geen) }}</div>
              <div class="cijfer-sub"><template v-if="jeugd.kern.geenN != null && jeugd.kern.trajecten != null">{{ jeugd.kern.geenN.toLocaleString('nl-NL') }} van {{ jeugd.kern.trajecten.toLocaleString('nl-NL') }} · </template>regio {{ pct0(jeugd.kern.geenRegio) }} · landelijk {{ pct0(jeugd.kern.geenNl) }}</div>
            </div>
            <div v-if="jeugd.kern.eerste" class="cijfer">
              <div class="cijfer-label">Was in {{ jeugd.kern.eerste.periode.label }}</div>
              <div class="cijfer-waarde">{{ pct0(jeugd.kern.eerste.geen) }}</div>
              <div class="cijfer-sub">eerste jaar met cijfers</div>
            </div>
          </div>
          <div class="voet">
            <span>CBS, {{ jeugd.kern.periode.label }} · regio = {{ jeugd.kern.regioNaam }}</span>
            <RouterLink :to="{ name: 'jeugdlokaal' }">Naar Jeugd</RouterLink>
          </div>
        </template>
      </section>

      <!-- ── Opvang & nieuwkomers ─────────────────────────────────────── -->
      <section v-if="zichtbaar(opvang)" class="card domein" aria-labelledby="kop-opvang">
        <div class="domein-kop">
          <h2 id="kop-opvang">Opvang &amp; nieuwkomers</h2>
          <span v-if="opvang.staat === 'ok' && opvang.kern.statushouders" class="badge"
                :class="STATUSKLASSE[opvang.kern.statushouders.status.kleur]">{{ opvang.kern.statushouders.status.tekst }}</span>
        </div>
        <p v-if="opvang.staat === 'laden'" class="stil">Laden…</p>
        <p v-else-if="opvang.staat === 'fout'" class="stil">De opvangcijfers zijn nu niet beschikbaar.</p>
        <template v-else-if="opvang.staat === 'ok'">
          <p class="duiding">{{ bijeen(opvang.kern.zin) }}</p>
          <div class="cijfers">
            <div v-if="opvang.kern.statushouders" class="cijfer">
              <div class="cijfer-label">Statushouders: saldo</div>
              <div class="cijfer-waarde" :class="opvang.kern.statushouders.saldo >= 0 ? 'pos' : 'neg'">{{ saldoTekst(opvang.kern.statushouders.saldo) }}</div>
              <div class="cijfer-sub">{{ opvang.kern.statushouders.gerealiseerd }} gehuisvest, opgave {{ opvang.kern.statushouders.taakstellingIncl }} · halfjaar {{ opvang.kern.statushouders.periode }} · {{ datumTekst(opvang.kern.statushouders.peildatum) }}</div>
            </div>
            <div v-if="opvang.kern.oekraine" class="cijfer">
              <div class="cijfer-label">Oekraïense ontheemden</div>
              <div class="cijfer-waarde">{{ opvang.kern.oekraine.totaal.toLocaleString('nl-NL') }}</div>
              <div class="cijfer-sub">{{ pct1(opvang.kern.oekraine.per1000) }} per 1.000 inwoners<template v-if="opvang.kern.oekraine.nlPer1000 != null"> · landelijk {{ pct1(opvang.kern.oekraine.nlPer1000) }}</template> · {{ datumTekst(opvang.kern.oekraine.peildatum) }}</div>
            </div>
          </div>
          <p v-if="opvang.kern.statushouders" class="noot">{{ opvang.kern.statushouders.oordeel.reden }} Twee groepen onder andere regels: deze getallen worden niet opgeteld.</p>
          <div class="voet">
            <span>BZK en CBS, elk met eigen peildatum</span>
            <span class="links">
              <RouterLink v-if="opvang.kern.oekraine" :to="{ name: 'oekraine' }">Naar Oekraïners</RouterLink>
              <RouterLink :to="{ name: 'huisvesting' }">Naar Opvang &amp; nieuwkomers</RouterLink>
            </span>
          </div>
        </template>
      </section>

      <!-- ── Participatie en inkomen ──────────────────────────────────── -->
      <section v-if="zichtbaar(werk)" class="card domein" aria-labelledby="kop-werk">
        <div class="domein-kop"><h2 id="kop-werk">Participatie en inkomen</h2></div>
        <p v-if="werk.staat === 'laden'" class="stil">Laden…</p>
        <p v-else-if="werk.staat === 'fout'" class="stil">De cijfers over werk en inkomen zijn nu niet beschikbaar.</p>
        <template v-else-if="werk.staat === 'ok'">
          <p class="duiding">{{ bijeen(werk.kern.zin) }}</p>
          <div class="cijfers">
            <div class="cijfer">
              <div class="cijfer-label">Netto-uitgaven werk &amp; inkomen</div>
              <div class="cijfer-waarde">{{ bedragLeesbaar(werk.kern.netto) }}</div>
              <div class="cijfer-sub">taakvelden 6.3–6.5, lasten min baten · rekening {{ werk.kern.jaar }}</div>
            </div>
            <div v-if="werk.kern.rijk" class="cijfer">
              <div class="cijfer-label">Rijksverdeling cluster Participatie</div>
              <div class="cijfer-waarde">{{ bedragLeesbaar(werk.kern.rijk.bedrag) }}</div>
              <div class="cijfer-sub">verdeling 2026 · eigen inzet {{ bedragLeesbaar(Math.abs(werk.kern.rijk.verschil)) }} {{ werk.kern.rijk.verschil > 0 ? 'erboven' : 'eronder' }}</div>
            </div>
            <div v-if="werk.kern.buig" class="cijfer">
              <div class="cijfer-label">BUIG-resultaat</div>
              <div class="cijfer-waarde" :class="werk.kern.buig.restant >= 0 ? 'pos' : 'neg'">{{ bedragLeesbaarEuro(werk.kern.buig.restant) }}</div>
              <div class="cijfer-sub">{{ werk.kern.buig.restant >= 0 ? 'over' : 'tekort' }} · rijksbijdrage {{ bedragLeesbaarEuro(werk.kern.buig.rijksbijdrage) }}</div>
            </div>
          </div>
          <div class="voet">
            <!-- De bron hoort bij het cijfer. Bij Iv3 met een
                 link naar de CBS-tabel; bij de eigen cijfers de naam van
                 het stuk. -->
            <span v-if="werk.kern.bron?.soort === 'iv3'">
              Bron: <a v-if="werk.kern.bron.url" :href="werk.kern.bron.url" target="_blank" rel="noopener">{{ werk.kern.bron.tekst }}</a>
              <template v-else>{{ werk.kern.bron.tekst }}</template>
            </span>
            <span v-else>
              Bron: jaarstukken van de gemeente<template v-if="werk.kern.buig"> en SiSa</template>
            </span>
            <RouterLink :to="{ name: 'participatie' }">Naar Participatie en inkomen</RouterLink>
          </div>
        </template>
      </section>

      <!-- ── Landelijk gebied ─────────────────────────────────────────── -->
      <section v-if="zichtbaar(landelijk)" class="card domein" aria-labelledby="kop-landelijk">
        <div class="domein-kop">
          <h2 id="kop-landelijk">Landelijk gebied</h2>
          <span v-if="landelijk.staat === 'ok'" class="badge" :class="STATUSKLASSE[(landelijk.kern.gebied ?? landelijk.kern.stikstof)!.status.kleur]">{{ (landelijk.kern.gebied ?? landelijk.kern.stikstof)!.status.tekst }}</span>
        </div>
        <p v-if="landelijk.staat === 'laden'" class="stil">Laden…</p>
        <p v-else-if="landelijk.staat === 'fout'" class="stil">De stikstofcijfers zijn nu niet beschikbaar.</p>
        <template v-else-if="landelijk.staat === 'ok' && landelijk.kern.gebied">
          <p class="duiding">{{ bijeen(landelijk.kern.gebied.zin) }}</p>
          <div class="cijfers">
            <div v-if="landelijk.kern.gebied.bedrijven" class="cijfer">
              <div class="cijfer-label">Landbouwbedrijven · {{ landelijk.kern.gebied.bedrijven.jaar }}</div>
              <div class="cijfer-waarde">{{ landelijk.kern.gebied.bedrijven.aantal.toLocaleString('nl-NL') }}</div>
              <div class="cijfer-sub"><template v-if="landelijk.kern.gebied.bedrijven.van != null">2019: {{ landelijk.kern.gebied.bedrijven.van.toLocaleString('nl-NL') }}</template><template v-if="landelijk.kern.gebied.melkkoeien"> · {{ landelijk.kern.gebied.melkkoeien.aantal.toLocaleString('nl-NL') }} melkkoeien</template></div>
            </div>
            <div v-if="landelijk.kern.gebied.opgave" class="cijfer">
              <div class="cijfer-label">Natuuropgave op landbouwgrond</div>
              <div class="cijfer-waarde">{{ landelijk.kern.gebied.opgave.ha.toLocaleString('nl-NL') }} <span class="eenheid">ha</span></div>
              <div class="cijfer-sub">van {{ landelijk.kern.gebied.opgave.van.toLocaleString('nl-NL') }} ha · Natuurnetwerk en groene contour</div>
            </div>
          </div>
          <div class="voet">
            <span>CBS-landbouwtelling · kaarten {{ landelijk.kern.gebied.opgave?.programma ?? 'provincie' }}</span>
            <RouterLink :to="{ name: 'kansgebieden' }">Naar de kansrijke gebieden</RouterLink>
          </div>
        </template>
        <template v-else-if="landelijk.staat === 'ok' && landelijk.kern.stikstof">
          <p class="duiding">{{ bijeen(landelijk.kern.stikstof.zin) }}</p>
          <div class="cijfers">
            <div class="cijfer">
              <div class="cijfer-label">Gebieden boven de KDW</div>
              <div class="cijfer-waarde" :class="landelijk.kern.stikstof.boven ? 'neg' : 'pos'">{{ landelijk.kern.stikstof.boven }} van {{ landelijk.kern.stikstof.totaal }}</div>
              <div class="cijfer-sub">waarvan {{ landelijk.kern.stikstof.sterk }} meer dan 50% erboven</div>
            </div>
            <div v-if="landelijk.kern.stikstof.gebied" class="cijfer">
              <div class="cijfer-label">{{ landelijk.kern.stikstof.gebied.naam }}<template v-if="landelijk.kern.stikstof.gebied.jaar"> · {{ landelijk.kern.stikstof.gebied.jaar }}</template></div>
              <div class="cijfer-waarde" :class="landelijk.kern.stikstof.gebied.klasse === 'onder' ? 'pos' : 'neg'">{{ mol(landelijk.kern.stikstof.gebied.depositie) }} <span class="eenheid">mol</span></div>
              <div class="cijfer-sub">KDW {{ mol(landelijk.kern.stikstof.gebied.kdw) }} · {{ landelijk.kern.stikstof.gebied.label }}</div>
            </div>
          </div>
          <div class="voet">
            <span>AERIUS, berekend<template v-if="landelijk.kern.stikstof.gebied?.versie"> · versie {{ landelijk.kern.stikstof.gebied.versie }}</template> · mol N/ha/jaar</span>
            <RouterLink :to="{ name: 'stikstof' }">Naar Landelijk gebied</RouterLink>
          </div>
        </template>
      </section>
    </div>
  </section>
</template>

<style scoped>
.duiding, .noot, .samenvatting, .cijfer-sub { text-align: left; hyphens: manual; }
.kop-sectie { font-size: var(--letter-gewoon); font-weight: 600; text-transform: uppercase; letter-spacing: .06em; margin: 8px 0 4px; }
.kop-uitleg { font-size: var(--letter-gewoon); color: var(--text-muted); max-width: 72ch; margin-bottom: 12px; text-wrap: pretty; }

.domeinen { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 360px), 1fr)); gap: 16px; margin-bottom: 20px; }
.domein { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.breed { grid-column: 1 / -1; }
.domein-kop { display: flex; align-items: center; justify-content: space-between; gap: 8px 12px; flex-wrap: wrap; }
.domein-kop h2 { font-size: var(--letter-groot); font-weight: 600; }
.duiding { font-size: var(--letter-gewoon); line-height: var(--regel-ruim); text-wrap: pretty; }
.stil { color: var(--text-muted); font-size: var(--letter-gewoon); }
.stil-inline { color: var(--text-muted); }
.noot { color: var(--text-muted); font-size: var(--letter-gewoon); line-height: var(--regel-ruim); text-wrap: pretty; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }

.cijfers { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px 20px; }
.cijfer-label { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .4px; color: var(--text-muted); }
.cijfer-waarde { font-size: var(--letter-cijfer); font-weight: 700; margin: 2px 0; font-variant-numeric: tabular-nums; }
.cijfer-sub { font-size: var(--letter-klein); color: var(--text-muted); }

/* Voet: bron en periode links, de doorklik rechts. Op smal scherm onder elkaar. */
.voet { text-align: left; margin-top: auto; padding-top: 10px; border-top: 1px solid var(--border); display: flex; justify-content: space-between;
  align-items: baseline; gap: 6px 16px; flex-wrap: wrap; font-size: var(--letter-klein); color: var(--text-muted); }
.voet a { font-size: var(--letter-gewoon); font-weight: 600; color: var(--text); text-decoration: underline; text-underline-offset: 3px; white-space: nowrap; }
.voet a::after { content: ' →'; }
.links { display: flex; gap: 6px 18px; flex-wrap: wrap; }

/* ── Staafjes ───────────────────────────────────────────────────────────── */
.reeksen { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); gap: 16px 32px; }
.reeks { margin: 0; min-width: 0; }
.reeks figcaption { font-size: var(--letter-gewoon); font-weight: 600; margin-bottom: 8px; }
/* De labels krijgen ruimte boven en onder het tekenvlak, anders valt het
   bedrag bij de hoogste en de laagste staaf buiten de kaart. */
.staafjes { position: relative; height: 150px; margin: 22px 0 20px; display: flex; gap: 6px; }
.nullijn { position: absolute; left: 0; right: 0; border-top: 1px solid var(--text-muted); opacity: .6; }
.kolom { position: relative; flex: 1; min-width: 0; }
.staaf { position: absolute; left: 14%; right: 14%; border-radius: 2px; }
.pos-vlak { background: color-mix(in srgb, var(--green) 75%, transparent); }
/* Raming licht met rand, realisatie vol: hetzelfde onderscheid als op Meerjaren. */
.pos-vlak.raming { background: color-mix(in srgb, var(--green) 30%, transparent); border: 1.5px solid var(--green); }
.neg-vlak { background: var(--red); }
.staaf-label { position: absolute; left: -4px; right: -4px; text-align: center; font-size: var(--letter-klein); font-weight: 600;
  white-space: nowrap; font-variant-numeric: tabular-nums; }
.jaren { display: flex; gap: 6px; font-size: var(--letter-klein); color: var(--text-muted); text-align: center; line-height: var(--regel-strak); }
.jaren span { flex: 1; min-width: 0; }
.jaren .neg { font-weight: 600; }
.samenvatting { font-size: var(--letter-gewoon); color: var(--text-muted); margin-top: 8px; text-wrap: pretty; }

.pos { color: var(--green); }
.neg { color: var(--red); }
.mid { color: var(--orange); }

@media (max-width: 600px) {
  .staafjes { height: 170px; gap: 4px; }
  .staaf-label { font-size: var(--letter-klein); }
  .cijfer-waarde { font-size: var(--letter-kop); }
}
</style>
