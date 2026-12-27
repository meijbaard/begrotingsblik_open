<script setup lang="ts">
// Afval: kosten. Wat de gemeente uitgeeft en ontvangt op Iv3-taakveld 7.3, per
// inwoner, met de kostendekking (baten als percentage van de lasten).
//
// DE DEKKING IS GEEN TOETS OP DE HEFFING. De afvalstoffenheffing mag niet meer
// opbrengen dan de kosten (art. 229b Gemeentewet), maar overhead, btw en
// kwijtschelding staan vaak op andere taakvelden. Een dekking boven 100% op
// 7.3 alleen is daarom geen overschrijding; de toets hoort in de paragraaf
// lokale heffingen van de eigen begroting.
import SociaalCijfers, { type Thema } from '@/components/SociaalCijfers.vue';
import { useGemeente } from '@/stores/gemeente';
import { laatste, toon, type SociaalData } from '@/lib/sociaal';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const THEMAS: Thema[] = [
  { id: 'kosten', naam: 'Kosten voor de gemeente', kaart: ['iv3_afval_lasten', 'iv3_afval_baten_pi', 'iv3_afval_dekking'], blokken: [
    { sleutel: 'iv3_afval_lasten' },
    { sleutel: 'iv3_afval_baten_pi' },
    { sleutel: 'iv3_afval_dekking' },
    { sleutel: 'afval_restafval', uitleg: 'Ter vergelijking: minder restafval drukt de verbrandingskosten.' },
  ] },
];

// Het antwoordblok bovenaan, zoals op Afval: hoeveel van de lasten terugkomt. Dezelfde cijfers als de kaarten eronder
// (laatste periode per indicator), geen eigen berekening.
const nu = (d: SociaalData, code: string, sleutel: string) => laatste(d, code, sleutel);
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Afval: kosten — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">De lasten, baten en dekking van afval per inwoner</p>
    <PaginaUitleg>
      Wat afvalinzameling en -verwerking de gemeente per inwoner kost, en wat er terugkomt, vooral via de
      afvalstoffenheffing. De cijfers komen uit de jaarrekening zoals de gemeente die aan het CBS leverde
      (Iv3), dezelfde bron als bij Financiën.
    </PaginaUitleg>
    <SociaalCijfers domein="afval" :themas="THEMAS" kaart-kop="Op de kaart: afvalkosten in de regio">
      <template #boven="{ data, code }">
        <div v-if="nu(data, code, 'iv3_afval_dekking')" class="card blok antwoord">
          <p class="kernzin">
            De baten, vooral de afvalstoffenheffing, dekken
            <strong>{{ toon(nu(data, code, 'iv3_afval_dekking')!.waarde, '%') }}</strong> van wat afval de gemeente
            kost (jaarrekening {{ nu(data, code, 'iv3_afval_dekking')!.periode.label }}).
          </p>
          <p class="voet">
            De dekking telt alleen het taakveld afval; overhead, btw en kwijtschelding staan vaak elders. Of de
            heffing kostendekkend is, staat in de paragraaf lokale heffingen van de eigen begroting.
          </p>
        </div>
      </template>
      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Boven 100% dekking is niet vanzelf te veel heffing">
          <p>
            Overhead, btw en kwijtschelding worden vaak op andere taakvelden geboekt, terwijl de opbrengst van
            de heffing wel op 7.3 staat. Of de heffing kostendekkend is, staat in de paragraaf lokale heffingen
            van de eigen begroting, met alle kosten erbij.
          </p>
        </Toelichting>
        <Toelichting kop="Gemeenschappelijke regeling of eigen dienst">
          <p>
            Gemeenten die inzameling via een gemeenschappelijke regeling of een eigen bedrijf laten lopen,
            boeken de kosten soms anders dan gemeenten die het zelf uitbesteden. Vergelijk daarom vooral het
            verloop binnen de eigen gemeente.
          </p>
        </Toelichting>
      </div>
    </SociaalCijfers>
    <BronVermelding map="sociaal" :sleutels="['cbs_iv3_gemeenten', 'cbs_afval', 'pdok_gemeenten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.kernzin { font-size: var(--letter-basis); line-height: var(--regel-ruim); margin: 0 0 6px; max-width: 72ch; text-wrap: pretty; }
.voet { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 6px; max-width: var(--maat); }
</style>
