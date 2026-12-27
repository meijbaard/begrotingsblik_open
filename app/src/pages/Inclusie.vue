<script setup lang="ts">
// Meedoen & inclusie: kan iedereen meedoen? Openbare cijfers over
// eenzaamheid, beperkingen, regie, vrijwilligerswerk, mantelzorg en geld.
//
// SIGNALEN, GEEN INDEX. Inclusie heeft geen eenduidige maat. Deze pagina zet
// cijfers naast elkaar die er elk een kant van laten zien, en telt ze nooit op.
//
// WAT ER BEWUST NIET STAAT. Herkomst per buurt of gemeente: dat zegt niets over
// meedoen, en een kaart die gemeenten of buurten op herkomst inkleurt,
// nodigt uit tot het verkeerde gesprek. Toegankelijkheid van gebouwen en de
// lokale inclusieagenda (VN-verdrag Handicap) bestaan niet als uniforme open
// data per gemeente.
import SociaalCijfers, { type Thema } from '@/components/SociaalCijfers.vue';
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const THEMAS: Thema[] = [
  { id: 'verbonden', naam: 'Eenzaamheid en steun', blokken: [
    { sleutel: 'eenzaam' }, { sleutel: 'sterk_eenzaam' }, { sleutel: 'sociaal_eenzaam' },
    { sleutel: 'sociale_steun' }, { sleutel: 'regie' },
  ] },
  { id: 'beperking', naam: 'Leven met een beperking', blokken: [
    { sleutel: 'langdurig_beperkt' }, { sleutel: 'lich_beperking' }, { sleutel: 'beperking_bewegen' },
    { sleutel: 'beperking_horen' }, { sleutel: 'beperking_zien' },
  ] },
  { id: 'meedoen', naam: 'Meedoen en zorgen', blokken: [
    { sleutel: 'vrijwilligerswerk' }, { sleutel: 'mantelzorger' }, { sleutel: 'zwaar_mantelzorger' },
  ] },
  { id: 'geld', naam: 'Rondkomen', blokken: [
    { sleutel: 'laag_inkomen' }, { sleutel: 'laag_inkomen_lang' }, { sleutel: 'sociaal_minimum_120' },
    { sleutel: 'moeite_rondkomen' }, { sleutel: 'stress_geld' },
  ] },
];
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Meedoen &amp; inclusie — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Eenzaamheid, beperkingen, regie, vrijwilligerswerk, mantelzorg en rondkomen, naast GGD-regio en Nederland</p>
    <PaginaUitleg>
      Een inclusieve gemeente is er een waar iedereen mee kan doen, ook wie eenzaam is, een beperking heeft
      of weinig geld. Deze pagina zet de openbare cijfers daarover naast elkaar, in vier thema's. Ze komen
      uit de Gezondheidsmonitor van de GGD (2024, een steekproef met
      <Begrip sleutel="betrouwbaarheidsinterval" map="sociaal">95%-interval</Begrip>) en uit de
      inkomensstatistiek van het CBS. Het zijn signalen, geen totaalscore. Per buurt staan ze op
      <em>Inclusie in de wijk</em>.
    </PaginaUitleg>
    <SociaalCijfers domein="inclusie" :themas="THEMAS" kaart-kop="Op de kaart: de regio">
      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Een steekproef: kijk naar het interval">
          <p>
            Bij een kleinere gemeente hebben een paar honderd inwoners de vragenlijst ingevuld. Het interval
            tussen haakjes laat zien hoe ver het werkelijke cijfer ervan af kan liggen. Ligt het cijfer van de
            GGD-regio daarbinnen, dan staat er 'vergelijkbaar', ook als de getallen verschillen.
          </p>
        </Toelichting>
        <Toelichting kop="Wat de begrippen precies meten">
          <p>
            <Begrip sleutel="eenzaamheid" map="sociaal">Eenzaamheid</Begrip>,
            <Begrip sleutel="regie" map="sociaal">regie</Begrip>,
            <Begrip sleutel="langdurig_beperkt" map="sociaal">langdurig beperkt</Begrip> en
            <Begrip sleutel="mantelzorg" map="sociaal">mantelzorg</Begrip> zijn vaste vragenlijsten; klik
            op het woord voor de uitleg. De inkomensgrenzen: de
            <Begrip sleutel="lage_inkomensgrens" map="sociaal">lage-inkomensgrens</Begrip> van het CBS en
            120% van het <Begrip sleutel="sociaal_minimum" map="sociaal">sociaal minimum</Begrip>.
          </p>
        </Toelichting>
        <Toelichting kop="Wat hier niet staat, en waarom">
          <p>
            Herkomst staat hier bewust niet: dat zegt niets over of mensen meedoen. Toegankelijkheid van
            gebouwen en openbare ruimte en de voortgang van de lokale inclusieagenda (VN-verdrag Handicap)
            bestaan niet als uniforme open data per gemeente. Ze horen in de eigen stukken.
          </p>
        </Toelichting>
      </div>
    </SociaalCijfers>
    <BronVermelding map="sociaal" :sleutels="['rivm_ggd_2024', 'rivm_buurt', 'cbs_laag_inkomen', 'pdok_gemeenten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
</style>
