<script setup lang="ts">
// De voorpagina van het domein zelf, als er nog geen gemeente gekozen is: wat dit
// is, voor wie, en hoe je bij je eigen gemeente komt.
import { computed } from 'vue';
import GemeenteKiezer from '@/components/GemeenteKiezer.vue';
import VoorpaginaLens from '@/components/VoorpaginaLens.vue';
import { icoonVan, type IcoonNaam } from '@/lib/iconen';
import { useGemeente } from '@/stores/gemeente';

const gemeente = useGemeente();
const VOORBEELD = 'woudenberg';
const heeftVoorbeeld = computed(() => gemeente.lijst.some((g) => g.slug === VOORBEELD));

const BLOKKEN: { icoon: IcoonNaam; kop: string; tekst: string }[] = [
  { icoon: 'Euro', kop: 'Waar het geld naartoe gaat',
    tekst: 'Lasten en baten per onderwerp, uit de begroting en de jaarrekening. In totaal en per inwoner, van 2017 tot nu.' },
  { icoon: 'ChartColumn', kop: 'Vergelijken',
    tekst: 'Zet je gemeente naast gemeenten die op haar lijken, naast de provincie of naast een groep die je zelf kiest.' },
  { icoon: 'Siren', kop: 'Waar het telkens afwijkt',
    tekst: 'Waar komt de rekening elk jaar boven de begroting uit, en waar blijft steeds geld over?' },
  { icoon: 'Banknote', kop: 'Structurele ruimte',
    tekst: 'Is er elk jaar geld over of een tekort, wat komt er van het Rijk, en hoe staan de reserves ervoor?' },
  { icoon: 'LayoutGrid', kop: 'Tien beleidsdomeinen',
    tekst: 'Van jeugd, Wmo en opvang tot wonen, afval en het landelijk gebied: wat het kost en wat er speelt.' },
  { icoon: 'ReceiptText', kop: 'Tot op de bron',
    tekst: 'Bij elk cijfer staat waar het vandaan komt en van welk moment het is, zodat je het kunt nagaan.' },
];
</script>

<template>
  <div class="voor">
    <section class="held">
      <h1>Grip op gemeentelijke financiën.</h1>
      <p class="inleiding">
        Waar gaat het geld van je gemeente naartoe, waar zit ruimte of een tekort, en hoe doen andere gemeenten het?
        Uit openbare cijfers, zonder account.
      </p>
      <p v-if="gemeente.onbekend" class="onbekend" role="status">
        <strong>{{ gemeente.onbekend }}</strong> is geen gemeente die we kennen. Zoek haar hieronder op.
      </p>
      <div class="zoek"><GemeenteKiezer groot /></div>
      <VoorpaginaLens v-if="heeftVoorbeeld" :slug="VOORBEELD" />
    </section>

    <section aria-labelledby="kop-wat">
      <h2 id="kop-wat">Eén blik, het hele huishoudboekje.</h2>
      <ul class="blokken">
        <li v-for="b in BLOKKEN" :key="b.kop" class="card">
          <component :is="icoonVan(b.icoon)" class="icoon" :size="24" :stroke-width="1.75" aria-hidden="true" />
          <h3>{{ b.kop }}</h3>
          <p>{{ b.tekst }}</p>
        </li>
      </ul>
    </section>

    <section aria-labelledby="kop-welke">
      <h2 id="kop-welke">Voor elke gemeente.</h2>
      <p class="tekst">
        Van alle {{ gemeente.alle.length }} gemeenten zie je waar het geld naartoe gaat, hoe dat is naast andere gemeenten en
        waar het afwijkt. Ook jeugd, Wmo, gezondheid, werk, opvang, wonen, afval, onderwijs, het landelijk gebied en de
        buurten zijn er voor elke gemeente. Van {{ gemeente.lijst.length }} gemeenten zijn ook de eigen begrotingen en
        jaarstukken verwerkt. Die hebben alle pagina's:
      </p>
      <ul class="namen">
        <li v-for="g in gemeente.lijst" :key="g.slug">
          <button type="button" class="btn" @click="gemeente.kies(g.slug)">{{ g.naam }}</button>
        </li>
      </ul>
    </section>

    <section aria-labelledby="kop-over">
      <h2 id="kop-over">Over Begrotingsblik.</h2>
      <p class="tekst">
        Gemeentefinanciën komen in een paar vaste momenten per jaar, en daartussen is het beeld onoverzichtelijk. Vooral de
        structurele ruimte is slecht te zien. Begrotingsblik geeft daar grip op, ook zonder financiële achtergrond. Niet om
        het beter te weten, maar om het goede gesprek te voeren.
      </p>
      <p class="tekst"><RouterLink :to="{ name: 'over' }">Lees het hele verhaal</RouterLink></p>
    </section>
  </div>
</template>

<style scoped>
.voor, .voor .inleiding, .voor .tekst { text-align: center; hyphens: manual; }
section { max-width: 1000px; margin: 0 auto; padding: 44px 0; }
.held { padding-top: 24px; }
h1 { font-size: clamp(32px, 5.5vw, 58px); font-weight: 800; letter-spacing: -.02em; line-height: var(--regel-strak); text-wrap: balance; margin: 0 0 14px; }
h2 { font-size: clamp(23px, 3.2vw, 34px); font-weight: 800; letter-spacing: -.02em; line-height: var(--regel-strak); margin: 0 0 12px; }
.inleiding { font-size: clamp(16px, 1.8vw, 19px); color: var(--text-muted); max-width: 62ch; margin: 0 auto 24px; line-height: var(--regel-ruim); text-wrap: pretty; }
.onbekend { margin: 0 0 12px; }
.zoek { max-width: 520px; margin: 0 auto 36px; }
.blokken { list-style: none; margin: 26px 0 0; padding: 0; display: grid; gap: 16px; text-align: left;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 270px), 1fr)); }
.blokken li { padding: 22px; }
.icoon { color: var(--text-muted); }
h3 { font-size: 16px; margin: 10px 0 4px; }
.blokken p { font-size: 14px; color: var(--text-muted); margin: 0; line-height: var(--regel-ruim); }
.tekst { font-size: 16px; color: var(--text-muted); max-width: 66ch; margin: 0 auto 14px; line-height: var(--regel-ruim); text-wrap: pretty; }
.namen { list-style: none; margin: 18px 0 0; padding: 0; display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; }
</style>
