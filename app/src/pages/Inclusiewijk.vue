<script setup lang="ts">
// Inclusie in de wijk: de buurtkaart. Modelschattingen van het RIVM per buurt
// (2024) voor eenzaamheid, beperkingen, rondkomen, regie, vrijwilligerswerk en
// mantelzorg, plus alleenwonen en leeftijd uit de CBS-buurtcijfers.
//
// Herkomst staat er bewust niet tussen; zie de kop van Inclusie.vue.
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';
import BuurtKaart from '@/components/BuurtKaart.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const VELDEN = ['eenzaam', 'sterk_eenzaam', 'moeite_rondkomen', 'langdurig_beperkt', 'regie', 'vrijwilligerswerk',
  'mantelzorger', 'pct_eenpersoons', 'pct_65plus'];
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Inclusie in de wijk — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Eenzaamheid, beperkingen, rondkomen en meedoen per buurt</p>
    <PaginaUitleg>
      Waar in de gemeente is meedoen het lastigst? De kaart toont per buurt een
      <Begrip sleutel="modelschatting" map="sociaal">modelschatting</Begrip> van het RIVM: hoeveel volwassenen
      zich eenzaam voelen, beperkt zijn, moeite hebben met rondkomen of vrijwilligerswerk doen. Klik op een
      buurt voor alle cijfers naast de gemeente. Handig om te zien waar een buurthuis, een
      ontmoetingsplek of het wijkteam het meeste verschil kan maken.
    </PaginaUitleg>
    <div class="card blok">
      <BuurtKaart :velden="VELDEN" />
    </div>
    <div class="card blok">
      <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
      <Toelichting kop="Een schatting per buurt, geen meting">
        <p>
          Het RIVM rekent uit hoe vaak iets in een buurt waarschijnlijk voorkomt, uit de antwoorden in de
          Gezondheidsmonitor en wat er bekend is over de bewoners (leeftijd, inkomen, huishoudens). Een buurt
          met veel ouderen krijgt zo vanzelf een hogere schatting voor beperkingen. Gebruik de kaart om buurten
          te vergelijken, niet om één buurt precies te kennen.
        </p>
      </Toelichting>
      <Toelichting kop="Waarom de gemeente hier anders uitkomt dan op Meedoen & inclusie">
        <p>
          Het gemeentecijfer op deze pagina is de modelschatting; op <em>Meedoen &amp; inclusie</em> staat de
          enquête zelf. Die twee geven een iets ander getal. Vergelijk buurten met het gemeentecijfer op
          deze pagina.
        </p>
      </Toelichting>
    </div>
    <BronVermelding map="sociaal" :sleutels="['rivm_buurt', 'cbs_kwb', 'pdok_buurten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
</style>
