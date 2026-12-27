<script setup lang="ts">
// Wmo-gebruik: hoeveel inwoners een maatwerkvoorziening hebben, van welk type
// en in welke leeftijd, naast de regio en Nederland.
//
// GEBRUIK IS GEEN BEHOEFTE. Een gemeente die meer met algemene voorzieningen
// werkt (een inloop, een was- en strijkservice zonder indicatie) telt minder
// maatwerkcliënten zonder dat er minder ondersteuning is. En een vergrijzende
// gemeente telt er vanzelf meer; daarom staat het cijfer per 1.000 inwoners
// van 75+ ernaast.
import SociaalCijfers, { type Thema } from '@/components/SociaalCijfers.vue';
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const THEMAS: Thema[] = [
  { id: 'clienten', naam: 'Cliënten', kaart: ['wmo_clienten', 'wmo_leeftijd_75plus', 'wmo_clienten_hbh'], blokken: [
    { sleutel: 'wmo_clienten' },
    { sleutel: 'wmo_leeftijd_75plus' },
    { sleutel: 'wmo_aantal' },
    { sleutel: 'wmo_voorz_instroom', uitleg: 'Nieuw gestarte maatwerkvoorzieningen in het jaar; een cliënt kan er meer hebben.' },
  ] },
  { id: 'type', naam: 'Per soort voorziening', blokken: [
    { sleutel: 'wmo_clienten_hbh' },
    { sleutel: 'wmo_clienten_thuis' },
    { sleutel: 'wmo_clienten_hulpmiddelen' },
    { sleutel: 'wmo_clienten_verblijf', uitleg: 'Beschermd wonen en opvang. Voor de meeste gemeenten regelt de centrumgemeente dit.' },
  ] },
];
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Wmo-gebruik — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Inwoners met een Wmo-maatwerkvoorziening, per soort en leeftijd, naast regio en Nederland</p>
    <PaginaUitleg>
      Hoeveel inwoners ondersteuning krijgen uit de <Begrip sleutel="wmo" map="sociaal">Wmo</Begrip>, en
      welke: hulp bij het huishouden, begeleiding en dagbesteding, hulpmiddelen zoals een scootmobiel of
      woningaanpassing, en beschermd wonen. Het gaat om
      <Begrip sleutel="maatwerkvoorziening" map="sociaal">maatwerkvoorzieningen</Begrip>: wat de gemeente na
      een gesprek voor één inwoner toekent. De cijfers komen uit de
      <Begrip sleutel="gmsd" map="sociaal">Monitor Sociaal Domein</Begrip> van het CBS. De kaart onderaan
      zet de gemeenten in de regio naast elkaar; per buurt staat het op <em>Wmo in de wijk</em>.
    </PaginaUitleg>

    <SociaalCijfers domein="wmo" :themas="THEMAS" kaart-kop="Op de kaart: Wmo-gebruik in de regio">
      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Meer cliënten is niet slechter, en ook niet beter">
          <p>
            Een hoog cijfer kan betekenen dat de gemeente toegankelijk is, of dat er veel ouderen wonen, of dat
            er weinig algemene voorzieningen zijn. Kijk daarom ook naar het cijfer per 1.000 inwoners van 75
            jaar of ouder: dat haalt het grootste deel van het leeftijdseffect eruit.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom het gebruik sinds 2019 steeg">
          <p>
            Sinds 2019 betaalt iedere cliënt hetzelfde <Begrip sleutel="abonnementstarief" map="sociaal">abonnementstarief</Begrip>,
            ongeacht inkomen. Landelijk nam vooral het gebruik van hulp bij het huishouden daarna toe. Een
            stijging na 2019 is dus deels landelijk beleid, niet alleen lokaal.
          </p>
        </Toelichting>
        <Toelichting kop="Wat hier niet staat">
          <p>
            Wachttijden, de doorlooptijd van een melding tot een besluit en de ervaring van cliënten worden
            niet als uniforme open data per gemeente gepubliceerd. Het cliëntervaringsonderzoek dat elke
            gemeente doet, staat in de eigen stukken.
          </p>
        </Toelichting>
      </div>
    </SociaalCijfers>
    <BronVermelding map="sociaal" :sleutels="['cbs_wmo', 'pdok_gemeenten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
</style>
