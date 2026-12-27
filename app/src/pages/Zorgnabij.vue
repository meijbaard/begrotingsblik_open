<script setup lang="ts">
// Zorg dichtbij: hoe ver de eerste zorg is. CBS Nabijheid voorzieningen: per
// gemeente sinds 2006 (80305ned), per buurt voor 2024 (86134NED).
//
// AFSTAND IS GEEN TOEGANG. Een huisarts op 800 meter met een patiëntenstop is
// verder weg dan een op drie kilometer die nog inschrijft. Wachttijden en
// inschrijfstops bestaan niet als open data per gemeente; de pagina zegt dat.
import SociaalCijfers, { type Thema } from '@/components/SociaalCijfers.vue';
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import BuurtKaart from '@/components/BuurtKaart.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const THEMAS: Thema[] = [
  { id: 'afstand', naam: 'Afstand', blokken: [
    { sleutel: 'afstand_huisarts' }, { sleutel: 'afstand_apotheek' },
    { sleutel: 'afstand_hap', uitleg: 'De huisartsenpost voor avond, nacht en weekend. Die zit meestal bij een ziekenhuis, dus deze afstand is vaak gelijk aan die tot het ziekenhuis.' },
    { sleutel: 'afstand_ziekenhuis', uitleg: 'Een ziekenhuis met een volledige polikliniek, geen buitenpolikliniek.' },
  ] },
];
const VELDEN = ['afstand_huisarts', 'afstand_apotheek', 'afstand_hap', 'afstand_ziekenhuis', 'pct_65plus'];
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Zorg dichtbij — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Afstand tot huisarts, apotheek, huisartsenpost en ziekenhuis, per gemeente en per buurt</p>
    <PaginaUitleg>
      Hoe ver inwoners gemiddeld moeten reizen naar de huisarts, de apotheek, de huisartsenpost en het
      ziekenhuis, over de weg. Eerst de gemeente naast de regio, dan per buurt: daar zie je waar ouderen
      ver van de eerste zorg wonen, wat telt bij een vraag over vervoer of een gezondheidscentrum.
    </PaginaUitleg>
    <SociaalCijfers domein="gezondheid" :themas="THEMAS" kaart-kop="Op de kaart: afstand tot zorg in de regio">
      <div class="card blok">
        <div class="blok-kop"><h3>Per buurt</h3></div>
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
    </SociaalCijfers>
    <BronVermelding map="sociaal" :sleutels="['cbs_nabijheid', 'cbs_kwb', 'pdok_gemeenten', 'pdok_buurten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
</style>
