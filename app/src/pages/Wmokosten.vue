<script setup lang="ts">
// Wmo: kosten. Twee bronnen naast elkaar, en die verschillen met opzet:
//   - Iv3 (de jaarrekening, taakvelden 6.6, 6.71 en 6.81 en hun opvolgers
//     vanaf 2025): wat de gemeente werkelijk boekte, inclusief beschermd wonen
//     als zij centrumgemeente is.
//   - De opgave aan de Monitor Sociaal Domein (84580NED): de uitgaven aan
//     maatwerkvoorzieningen, per soort, zoals de gemeente ze aan het CBS gaf.
// Ze worden niet tegen elkaar weggestreept: een verschil is meestal
// toerekening, geen fout.
import SociaalCijfers, { type Thema } from '@/components/SociaalCijfers.vue';
import { useGemeente } from '@/stores/gemeente';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const THEMAS: Thema[] = [
  { id: 'totaal', naam: 'Totaal', kaart: ['iv3_wmo', 'wmo_uitgaven', 'wmo_per_client'], blokken: [
    { sleutel: 'iv3_wmo' },
    { sleutel: 'iv3_wmo_begroot' },
    { sleutel: 'wmo_uitgaven' },
    { sleutel: 'wmo_per_client' },
  ] },
  { id: 'soort', naam: 'Per soort voorziening', blokken: [
    { sleutel: 'wmo_uitgaven_hbh' },
    { sleutel: 'wmo_uitgaven_thuis' },
    { sleutel: 'wmo_uitgaven_hulpmiddelen' },
    { sleutel: 'wmo_uitgaven_verblijf' },
  ] },
];
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Wmo: kosten — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Lasten per inwoner uit de jaarrekening, en de uitgaven per soort voorziening uit de Monitor Sociaal Domein</p>
    <PaginaUitleg>
      Wat de Wmo kost, per inwoner, zodat gemeenten van verschillende omvang naast elkaar passen. Bovenaan de
      lasten uit de jaarrekening en de begroting (Iv3, dezelfde laag als bij Financiën en Jeugd); daaronder
      de uitgaven zoals de gemeente ze per soort voorziening aan het CBS opgaf. Die twee verschillen: in de
      jaarrekening staan ook coördinatie, pgb's en beschermd wonen. Gebruik ze naast elkaar, niet als
      controle op elkaar.
    </PaginaUitleg>

    <SociaalCijfers domein="wmo" :themas="THEMAS" kaart-kop="Op de kaart: Wmo-kosten in de regio">
      <!-- Dubbel geld: de geldregel bovenaan
           (lib/domeingeld.ts) rekent netto op hetzelfde cluster; hier staan lasten. -->
      <template #boven>
        <p v-if="!gemeente.landelijk" class="verschil">
          De bedragen uit de jaarrekening hieronder zijn lasten; de regel <em>Het geld</em> bovenaan noemt
          voor dezelfde taakvelden het netto bedrag, met de baten (zoals eigen bijdragen) eraf, en komt
          daardoor lager uit.
        </p>
      </template>
      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Een centrumgemeente is niet te vergelijken op het totaal">
          <p>
            Een centrumgemeente betaalt beschermd wonen en maatschappelijke opvang voor de hele regio, met een
            eigen uitkering uit het gemeentefonds. Haar lasten per inwoner liggen daardoor veel hoger. Vergelijk
            haar op <em>Per soort voorziening</em> zonder verblijf en opvang.
          </p>
        </Toelichting>
        <Toelichting kop="Uitgaven per cliënt is geen kostprijs">
          <p>
            Het is het totaal gedeeld door het aantal cliënten. Een traplift, een jaar huishoudelijke hulp en
            een plek in beschermd wonen tellen allemaal als één cliënt. Een stijging kan dus ook komen door
            een andere mix van voorzieningen.
          </p>
        </Toelichting>
        <Toelichting kop="De indeling van Iv3 veranderde in 2025">
          <p>
            Vanaf 2025 kent Iv3 nieuwe taakvelden (onder meer 6.60, 6.711–6.714, 6.791 en 6.91). Ze tellen hier
            mee bij het taakveld waar ze uit voortkwamen. De toegang (de wijkteams, 6.21) telt niet mee, net
            als vóór 2025 taakveld 6.2.
          </p>
        </Toelichting>
      </div>
    </SociaalCijfers>
    <BronVermelding map="sociaal" :sleutels="['cbs_iv3_gemeenten', 'cbs_wmo_uitgaven', 'cbs_wmo', 'pdok_gemeenten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.verschil { font-size: var(--letter-klein); color: var(--text-muted); margin: 0 0 12px; max-width: var(--maat); }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
</style>
