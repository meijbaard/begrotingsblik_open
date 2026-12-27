<script setup lang="ts">
// De stikstofhefboom: waarom het stikstofslot via de generieke norm en de
// doelsturingsvergunning loopt, en een gebiedsproces hier over water en
// natuur gaat. Eén tekst (data/stikstof/gebiedsproces.json, `hefboom`) op
// meerdere pagina's, zodat de uitleg overal dezelfde is.
//
// Op Kansrijke gebieden staat hij open; elders ingeklapt, want daar is het een
// toelichting bij de pagina en niet het onderwerp.
import { ref, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadProvincieProfiel } from '@/lib/provincie';
import { laadStikstof, laadGebiedsproces, type GebiedsprocesData, type Bron, type Bronnen } from '@/lib/stikstof';

const props = withDefaults(defineProps<{ open?: boolean }>(), { open: false });

const hefboom = ref<GebiedsprocesData['hefboom'] | null>(null);
const bronnen = ref<Bron[]>([]);
const uit = ref(props.open);
const bronNaam = (s?: string) => (s ? bronnen.value.find((b) => b.sleutel === s)?.naam ?? s : '');

// Ontbreekt het bestand, dan toont het blok niets: het is een toelichting.
// De sporen zijn die van de provincie, of die van de eigen gemeente als zij
// een eigen deel heeft ('In Woudenberg ligt geen stikstofzone' hoort alleen
// bij Woudenberg; zie laadGebiedsproces).
const gemeente = useGemeente();
// Het verhaal is provinciaal (de Utrechtse norm, het juridisch advies over
// het UPLG); zonder uitwerking voor de eigen provincie toont het blok niets
// (lib/provincie.ts).
async function laad() {
  // Pas laden als de gemeente bekend is: zonder naam valt het profiel terug op
  // Utrecht, en dan flitst bij een andere provincie het Utrechtse blok op.
  const naam = gemeente.huidige?.naam;
  // Een gemeente zonder verwerkte stukken krijgt geen provinciaal verhaal.
  if (!naam || gemeente.landelijk) { hefboom.value = null; return; }
  const profiel = await laadProvincieProfiel(naam);
  const bestand = profiel ? profiel.bestanden.gebiedsproces : 'gebiedsproces.json';
  Promise.all([
    bestand ? laadGebiedsproces(gemeente.actief, bestand).catch(() => null) : Promise.resolve(null),
    laadStikstof<Bronnen>('bronnen.json').catch(() => null),
  ]).then(([g, b]) => { hefboom.value = g?.hefboom ?? null; bronnen.value = b?.bronnen ?? []; });
}
watch(() => gemeente.huidige?.naam, laad, { immediate: true });
</script>

<template>
  <section v-if="hefboom" class="card hefboom" aria-labelledby="hefboom-kop">
    <div class="kopregel">
      <h3 id="hefboom-kop">{{ hefboom.kop }} <span class="eenheid">stikstof en gebied zijn twee knoppen</span></h3>
      <button type="button" class="knop-link" :aria-expanded="uit" aria-controls="hefboom-inhoud" @click="uit = !uit">
        {{ uit ? 'Inklappen' : 'Lees de toelichting' }}
      </button>
    </div>
    <p class="inleiding">{{ hefboom.inleiding }}</p>
    <div v-show="uit" id="hefboom-inhoud">
      <ol class="sporen">
        <li v-for="sp in hefboom.sporen" :key="sp.titel">
          <strong>{{ sp.titel }}</strong>
          <p>{{ sp.tekst }}</p>
          <p v-if="sp.bron" class="bronregel">{{ bronNaam(sp.bron) }}<template v-if="sp.vindplaats">, {{ sp.vindplaats }}</template></p>
        </li>
      </ol>
      <p class="conclusie">{{ hefboom.conclusie }}
        <RouterLink v-if="hefboom.woningbouw_link" :to="hefboom.woningbouw_link">Naar Ontwikkelruimte →</RouterLink>
        · <RouterLink to="/kansgebieden">Naar Kansrijke gebieden →</RouterLink></p>
    </div>
  </section>
</template>

<style scoped>
.hefboom { margin-bottom: 20px; }
.kopregel { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; margin-bottom: 6px; }
.kopregel h3 { font-size: var(--letter-basis); font-weight: 600; }
.eenheid { font-size: var(--letter-klein); color: var(--text-muted); font-weight: 400; }
.knop-link { background: none; border: 0; padding: 0; font-size: var(--letter-klein); color: var(--text-muted); text-decoration: underline; cursor: pointer; }
.inleiding { font-size: var(--letter-gewoon); color: var(--text-muted); max-width: var(--maat); text-align: left; }
.sporen { padding-left: 20px; margin-top: 12px; display: flex; flex-direction: column; gap: 10px; font-size: var(--letter-gewoon); max-width: var(--maat); }
.sporen p { color: var(--text-muted); margin-top: 2px; }
.bronregel { font-size: var(--letter-klein); }
.conclusie { font-size: var(--letter-gewoon); margin-top: 14px; padding: 10px 12px; border-radius: var(--hoek); background: var(--surface2); max-width: var(--maat); }
</style>
