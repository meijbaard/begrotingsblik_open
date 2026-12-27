<script setup lang="ts">
// Gezondheid inwoners: hoe gezond voelen en leven volwassenen, naast GGD-regio
// en Nederland. De enquête van 2024 als kerncijfer, met interval; het verloop
// sinds 2012 uit de modelschatting van het RIVM (zie fetch_sociaal.py, 'twee
// GGD-bronnen').
import SociaalCijfers, { type Thema } from '@/components/SociaalCijfers.vue';
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const THEMAS: Thema[] = [
  { id: 'ervaren', naam: 'Gezondheid', blokken: [
    { sleutel: 'goed_ervaren' }, { sleutel: 'aandoening' }, { sleutel: 'langdurig_beperkt' },
  ] },
  { id: 'mentaal', naam: 'Mentaal', blokken: [
    { sleutel: 'angst_depressie' }, { sleutel: 'stress' },
  ] },
  { id: 'leefstijl', naam: 'Leefstijl', blokken: [
    { sleutel: 'overgewicht' }, { sleutel: 'obesitas' }, { sleutel: 'roken' },
    { sleutel: 'overmatig_drinken' }, { sleutel: 'beweegrichtlijn' }, { sleutel: 'sporter' },
  ] },
  { id: 'kosten', naam: 'Wat de gemeente uitgeeft', blokken: [
    { sleutel: 'iv3_volksgezondheid' },
  ] },
];
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Gezondheid inwoners — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Ervaren gezondheid, mentale gezondheid en leefstijl van volwassenen, naast GGD-regio en Nederland</p>
    <PaginaUitleg>
      Hoe gezond de volwassen inwoners zich voelen, hoe het mentaal gaat en hoe ze leven: overgewicht,
      roken, drinken en <Begrip sleutel="beweegrichtlijn" map="sociaal">bewegen</Begrip>. De kerncijfers
      komen uit de Gezondheidsmonitor van de GGD (2024), met het
      <Begrip sleutel="betrouwbaarheidsinterval" map="sociaal">95%-interval</Begrip>; het verloop sinds
      2012 uit de <Begrip sleutel="modelschatting" map="sociaal">modelschatting</Begrip> van het RIVM.
      Onder <em>Wat de gemeente uitgeeft</em> staan de lasten van taakveld 7.1, vooral de GGD. Per buurt
      staat het op <em>Gezondheid in de wijk</em>; hoe ver de huisarts is, op <em>Zorg dichtbij</em>.
    </PaginaUitleg>
    <SociaalCijfers domein="gezondheid" :themas="THEMAS" kaart-kop="Op de kaart: de regio">
      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="2022 was een coronajaar">
          <p>
            De meting van 2022 viel kort na de coronamaatregelen. Landelijk lag de ervaren gezondheid toen
            lager en de eenzaamheid hoger dan in 2020 en 2024. Een dip in 2022 is dus vooral landelijk.
          </p>
        </Toelichting>
        <Toelichting kop="Enquête en modelschatting geven een iets ander getal">
          <p>
            Het kerncijfer is de enquête van 2024. De lijn eronder is de modelschatting van het RIVM, die over
            alle jaren op dezelfde manier is berekend en daardoor een eerlijk verloop geeft. Voor 2024 liggen
            ze dicht bij elkaar maar niet op hetzelfde getal.
          </p>
        </Toelichting>
        <Toelichting kop="De gemeente gaat over preventie, niet over de zorg">
          <p>
            Huisarts, ziekenhuis en ggz worden betaald uit de zorgverzekering, niet door de gemeente. Wat de
            gemeente doet en betaalt, is publieke gezondheid: de GGD, de jeugdgezondheidszorg, preventie en
            sport. Daarom staan hier geen zorgkosten per inwoner.
          </p>
        </Toelichting>
      </div>
    </SociaalCijfers>
    <BronVermelding map="sociaal" :sleutels="['rivm_ggd_2024', 'rivm_buurt', 'cbs_iv3_gemeenten', 'pdok_gemeenten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
</style>
