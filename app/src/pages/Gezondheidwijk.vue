<script setup lang="ts">
// Gezondheid in de wijk: de buurtkaart. RIVM-modelschattingen per buurt (2024)
// voor ervaren gezondheid, mentale gezondheid en leefstijl.
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';
import BuurtKaart from '@/components/BuurtKaart.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const VELDEN = ['goed_ervaren', 'angst_depressie', 'stress', 'overgewicht', 'roken', 'beweegrichtlijn',
  'langdurig_beperkt', 'eenzaam'];
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Gezondheid in de wijk — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Ervaren gezondheid, mentale gezondheid en leefstijl per buurt</p>
    <PaginaUitleg>
      Waar wonen de inwoners die zich minder gezond voelen, meer roken of minder bewegen? De kaart toont per
      buurt de <Begrip sleutel="modelschatting" map="sociaal">modelschatting</Begrip> van het RIVM voor 2024.
      Klik op een buurt voor alle cijfers naast de gemeente. Een plek om te beginnen bij de keuze waar
      preventie, sport of een gezonde-leefstijlaanpak het eerst landt.
    </PaginaUitleg>
    <div class="card blok">
      <BuurtKaart :velden="VELDEN" />
    </div>
    <div class="card blok">
      <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
      <Toelichting kop="Verschillen tussen buurten volgen vaak leeftijd en inkomen">
        <p>
          Het model gebruikt wat er bekend is over de bewoners. Buurten met meer ouderen of lagere inkomens
          krijgen daardoor vaak een ongunstiger schatting. Dat is geen fout: daar zijn de verschillen in
          gezondheid ook echt. Maar het betekent dat de kaart vooral laat zien wíé er woont, en minder wat een
          buurt zelf doet.
        </p>
      </Toelichting>
    </div>
    <BronVermelding map="sociaal" :sleutels="['rivm_buurt', 'pdok_buurten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
</style>
