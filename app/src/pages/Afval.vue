<script setup lang="ts">
// Afval & scheiding: hoeveel huishoudelijk afval de gemeente inzamelt, hoeveel
// daarvan restafval is en hoeveel gescheiden. CBS 83452NED, kg per inwoner.
//
// HET STREEFDOEL IS GEEN NORM. Het VANG-programma (2014) noemde 100 kg
// restafval per inwoner in 2020 en 30 kg in 2025. Dat staat hier als
// referentielijn, niet als oordeel: er hangt geen sanctie aan, en een
// toeristische gemeente of een gemeente met nascheiding haalt het lastiger.
//
// GEEN LANDELIJK CIJFER. 83452NED bevat alleen gemeenten. Het landelijke
// totaal staat in een andere tabel in tonnen per inzamelmethode; omrekenen
// zou eigen aannames vragen. Vergeleken wordt dus met de regio, gemeenten van
// dezelfde omvang en de gemeenten in de provincie (mediaan).

import SociaalCijfers, { type Thema } from '@/components/SociaalCijfers.vue';
import { useGemeente } from '@/stores/gemeente';
import { laatste, toon, type SociaalData } from '@/lib/sociaal';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import DomeinNav from '@/components/DomeinNav.vue';
import Toelichting from '@/components/Toelichting.vue';
import Begrip from '@/components/Begrip.vue';
import BronVermelding from '@/components/BronVermelding.vue';

const gemeente = useGemeente();
const THEMAS: Thema[] = [
  { id: 'rest', naam: 'Restafval en scheiding', kaart: ['afval_restafval', 'afval_gescheiden', 'afval_totaal'], blokken: [
    { sleutel: 'afval_restafval' },
    { sleutel: 'afval_gescheiden' },
    { sleutel: 'afval_totaal' },
    { sleutel: 'afval_grofrest' },
  ] },
  { id: 'fracties', naam: 'Gescheiden stromen', blokken: [
    { sleutel: 'afval_gft' },
    { sleutel: 'afval_papier' },
    { sleutel: 'afval_pmd' },
    { sleutel: 'afval_glas' },
    { sleutel: 'afval_textiel' },
    { sleutel: 'afval_rest' },
  ] },
];
const DOELEN = [{ jaar: 2020, kg: 100 }, { jaar: 2025, kg: 30 }];
const restNu = (d: SociaalData, code: string) => laatste(d, code, 'afval_restafval');
</script>

<template>
  <div>
    <DomeinNav />
    <h1 class="section-title">Afval &amp; scheiding — {{ gemeente.huidige?.naam }}</h1>
    <p class="section-sub">Ingezameld huishoudelijk afval per inwoner, restafval en het aandeel dat gescheiden wordt ingezameld</p>
    <PaginaUitleg>
      Hoeveel kilo afval de gemeente per inwoner ophaalt en hoeveel daarvan
      <Begrip sleutel="restafval" map="sociaal">restafval</Begrip> is. Minder restafval betekent meer
      grondstoffen terug en lagere verbrandingskosten, want op restafval rust een rijksbelasting. Onder
      <em>Gescheiden stromen</em> staat wat er apart wordt opgehaald: gft, papier,
      <Begrip sleutel="pmd" map="sociaal">pmd</Begrip>, glas en textiel. Wat het kost, staat op
      <em>Afval: kosten</em>.
    </PaginaUitleg>

    <SociaalCijfers domein="afval" :themas="THEMAS" kaart-kop="Op de kaart: afval in de regio">
      <template #boven="{ data, code }">
        <div v-if="restNu(data, code)" class="card blok doel">
          <div class="blok-kop"><h3>Restafval tegen het landelijke streefdoel</h3></div>
          <p class="tekst">
            {{ gemeente.huidige?.naam }} haalde in {{ restNu(data, code)!.periode.label }}
            <strong>{{ toon(restNu(data, code)!.waarde, 'kg') }}</strong> restafval per inwoner op (fijn en grof samen).
          </p>
          <div class="balken" role="img" :aria-label="`Restafval ${restNu(data, code)!.waarde} kg tegen 100 en 30 kg`">
            <div class="balk eigen" :style="{ width: `${Math.min(100, restNu(data, code)!.waarde / 2.5)}%` }">
              <span>{{ toon(restNu(data, code)!.waarde, 'kg') }}</span>
            </div>
            <div v-for="d in DOELEN" :key="d.jaar" class="streep" :style="{ left: `${d.kg / 2.5}%` }">
              <span>{{ d.kg }} kg ({{ d.jaar }})</span>
            </div>
          </div>
          <p class="voet">
            De lijnen zijn het <Begrip sleutel="vang" map="sociaal">VANG-streefdoel</Begrip>: een landelijke
            ambitie, geen wettelijke norm. Schaal tot 250 kg.
          </p>
        </div>
      </template>
      <div class="card blok">
        <div class="blok-kop"><h3>Wat dit wel en niet zegt</h3></div>
        <Toelichting kop="Gescheiden ingezameld is niet hetzelfde als het scheidingspercentage van Rijkswaterstaat">
          <p>
            Het percentage hier is eenvoudig: wat geen (grof) restafval is, gedeeld door alles. Rijkswaterstaat
            corrigeert onder meer voor <Begrip sleutel="nascheiding" map="sociaal">nascheiding</Begrip> en voor
            bouw- en sloopafval. Een gemeente met nascheiding van pmd komt hier daardoor lager uit dan in die cijfers.
          </p>
        </Toelichting>
        <Toelichting kop="Toerisme en tuinen tellen mee">
          <p>
            Het CBS deelt door het aantal inwoners. Afval van toeristen, recreatiewoningen en kleine bedrijven
            die meedoen met de huishoudelijke inzameling telt dus mee per inwoner. Een gemeente met veel tuinen
            haalt bovendien vanzelf meer gft op.
          </p>
        </Toelichting>
        <Toelichting kop="Waarom er geen buurtkaart is">
          <p>
            Ingezameld afval wordt niet per buurt gepubliceerd. De regiokaart hierboven zet de gemeenten naast
            elkaar; voor een kaart per buurt is de inzamelregistratie van de eigen afvaldienst nodig.
          </p>
        </Toelichting>
      </div>
    </SociaalCijfers>
    <BronVermelding map="sociaal" :sleutels="['cbs_afval', 'pdok_gemeenten']" />
  </div>
</template>

<style scoped>
.blok { margin-bottom: 20px; }
.blok-kop { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.blok-kop h3 { font-size: var(--letter-basis); font-weight: 600; }
.tekst { font-size: var(--letter-gewoon); margin-bottom: 10px; }
.balken { position: relative; height: 34px; background: var(--surface2); border-radius: var(--hoek-xs, 4px); margin: 26px 0 8px; }
.balk { height: 100%; background: var(--serie-1); border-radius: var(--hoek-xs, 4px); display: flex; align-items: center; justify-content: flex-end; padding-right: 6px; }
.balk span { color: #fff; font-size: var(--letter-klein); font-weight: 600; font-variant-numeric: tabular-nums; }
.streep { position: absolute; top: -22px; bottom: 0; border-left: 2px dashed var(--text); }
.streep span { position: absolute; top: 0; left: 4px; font-size: var(--letter-klein); white-space: nowrap; color: var(--text-muted); }
.voet { font-size: var(--letter-klein); color: var(--text-muted); max-width: var(--maat); }
</style>
