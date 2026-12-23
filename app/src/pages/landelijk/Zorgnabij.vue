<script setup lang="ts">
// Zorg dichtbij voor een gemeente zonder verwerkte jaarstukken: alleen de
// buurtkaart. De vergelijking met de regio op Zorgnabij.vue vraagt cijfers die
// alleen voor de verwerkte gemeenten zijn opgehaald.
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import BuurtKaart from '@/components/BuurtKaart.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const VELDEN = ['afstand_huisarts', 'afstand_apotheek', 'afstand_hap', 'afstand_ziekenhuis', 'pct_65plus'];
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Zorg dichtbij — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Afstand tot huisarts, apotheek, huisartsenpost en ziekenhuis, per buurt</p>
    <PaginaUitleg>
      Hoe ver inwoners gemiddeld moeten reizen naar de huisarts, de apotheek, de huisartsenpost en het
      ziekenhuis, over de weg. Per buurt zie je waar ouderen ver van de eerste zorg wonen, wat telt bij een
      vraag over vervoer of een gezondheidscentrum.
    </PaginaUitleg>
    <div class="card blok">
      <BuurtKaart :velden="VELDEN" />
    </div>
    <div class="card blok">
      <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
      <Toelichting kop="Afstand is geen toegang">
        <p>
          Een huisarts dichtbij die geen nieuwe patiënten aanneemt, helpt een nieuwe inwoner niet.
          Inschrijfstops, wachttijden en de bezetting van de huisartsenpost worden niet als open data per
          gemeente gepubliceerd.
        </p>
      </Toelichting>
      <Toelichting kop="Een gemiddelde over alle inwoners">
        <p>
          Het CBS rekent van elk woonadres naar de dichtstbijzijnde voorziening en middelt dat. In een
          gemeente met een kern en een buitengebied wonen de mensen in de kern dichterbij en die in het
          buitengebied verder weg dan het gemiddelde. De buurtkaart laat dat verschil zien.
        </p>
      </Toelichting>
    </div>
    <BronVermelding map="sociaal" :sleutels="['cbs_nabijheid', 'cbs_kwb', 'pdok_buurten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { margin-bottom: 6px; }
.blok-kop h3 { font-size: 14px; font-weight: 600; }
</style>
