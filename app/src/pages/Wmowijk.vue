<script setup lang="ts">
// Wmo in de wijk: de buurtkaart. Wmo-cliënten per 1.000 inwoners per buurt
// (CBS, Kerncijfers wijken en buurten 2024), met de kenmerken die het gebruik
// het meest verklaren ernaast: leeftijd, alleenwonen en de GGD-schattingen
// voor beperkingen, eenzaamheid en mantelzorg.
//
// Alleen openbare buurtcijfers; niets op adres of persoon. Het CBS laat
// buurten met te weinig inwoners leeg, en dat blijft leeg.
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import BuurtKaart from '@/components/BuurtKaart.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const VELDEN = ['wmo_relatief', 'pct_65plus', 'pct_eenpersoons', 'langdurig_beperkt', 'eenzaam', 'mantelzorger', 'moeite_rondkomen'];
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Wmo in de wijk — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Wmo-cliënten per buurt, met leeftijd, alleenwonen en gezondheid ernaast</p>
    <PaginaUitleg>
      Waar in de gemeente wonen de inwoners met Wmo-ondersteuning, en wat kenmerkt die buurten? Kies een
      indicator; klik op een buurt voor alle cijfers naast het gemeentecijfer. Leg Wmo-cliënten naast het
      aandeel 65-plussers of langdurig beperkten: waar het gebruik hoog is zonder dat die hoog zijn, of
      andersom, is een vraag voor het wijkteam, geen conclusie.
    </PaginaUitleg>
    <div class="card blok">
      <BuurtKaart :velden="VELDEN" />
    </div>
    <div class="card blok">
      <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
      <Toelichting kop="Kleine buurten blijven grijs">
        <p>
          Het CBS publiceert per buurt geen cijfer als er te weinig mensen wonen of te weinig cliënten zijn.
          Een grijze buurt is dus onbekend, niet nul. In het buitengebied is dat vaak het geval.
        </p>
      </Toelichting>
      <Toelichting kop="Cijfers uit 2024, en twee soorten">
        <p>
          De Wmo-cliënten, de leeftijd en de huishoudens zijn tellingen van het CBS (2024). Beperkingen,
          eenzaamheid, mantelzorg en rondkomen zijn modelschattingen van het RIVM per buurt (2024). Die
          laatste zijn goed om buurten onderling te vergelijken, maar meten een buurt niet precies.
        </p>
      </Toelichting>
    </div>
    <BronVermelding map="sociaal" :sleutels="['cbs_kwb', 'rivm_buurt', 'pdok_buurten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
</style>
