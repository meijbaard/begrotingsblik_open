<script setup lang="ts">
// De voorpagina van het domein zelf, als er nog geen gemeente gekozen is. Ze vertelt
// waarom Begrotingsblik er is en wat je ermee ziet. Wat er per gemeente wel en niet
// in zit, hoort op Over: hier leidt het af.
import GemeenteKiezer from '@/components/GemeenteKiezer.vue';
import VoorpaginaLens from '@/components/VoorpaginaLens.vue';
import VoorpaginaVerhaal from '@/components/VoorpaginaVerhaal.vue';
import { icoonVan, type IcoonNaam } from '@/lib/iconen';
import { useGemeente } from '@/stores/gemeente';
import dashLicht from '@/assets/voorpagina/dashboard-licht.webp';
import dashDonker from '@/assets/voorpagina/dashboard-donker.webp';
import wijkLicht from '@/assets/voorpagina/wijken-licht.webp';
import wijkDonker from '@/assets/voorpagina/wijken-donker.webp';
import natuurLicht from '@/assets/voorpagina/natuur-licht.webp';
import natuurDonker from '@/assets/voorpagina/natuur-donker.webp';

const gemeente = useGemeente();

const DOMEINEN: { icoon: IcoonNaam; naam: string; vraag: string }[] = [
  { icoon: 'Baby', naam: 'Jeugd', vraag: 'Hoeveel jongeren krijgen hulp, en wie verwees ze door?' },
  { icoon: 'Accessibility', naam: 'Wmo', vraag: 'Wie krijgt er hulp thuis, en in welke wijken?' },
  { icoon: 'Activity', naam: 'Gezondheid', vraag: 'Hoe voelen inwoners zich, en wie is er eenzaam?' },
  { icoon: 'HandHelping', naam: 'Werk en inkomen', vraag: 'Hoeveel mensen hebben een uitkering?' },
  { icoon: 'Globe', naam: 'Opvang', vraag: 'Hebben statushouders al een huis?' },
  { icoon: 'GraduationCap', naam: 'Onderwijs', vraag: 'Hoeveel kinderen zitten er straks nog op school?' },
  { icoon: 'Volleyball', naam: 'Vrije tijd', vraag: 'Wat geven we uit aan sport, cultuur en de bibliotheek?' },
  { icoon: 'Key', naam: 'Wonen', vraag: 'Hoeveel huizen komen erbij?' },
  { icoon: 'TreeDeciduous', naam: 'Buitenruimte', vraag: 'Wat kosten de wegen, het groen en het afval?' },
  { icoon: 'Sprout', naam: 'Landelijk gebied', vraag: 'Hoe staat het met de natuur, het water en de boeren?' },
];
// De wapens zijn rechtenvrij (data/landelijk/wapens.json).
const WAPENS = ['woudenberg', 'groningen', 'harlingen', 'zwolle', 'texel', 'amersfoort', 'rotterdam', 'ede', 'middelburg', 'maastricht'];
const wapens = WAPENS.flatMap((s) => gemeente.alle.find((g) => g.slug === s) ?? []);
</script>

<template>
  <div class="voor">
    <section class="held">
      <h1>Grip op gemeentelijke financiën.</h1>
      <p class="inleiding">
        Een paar keer per jaar gaat het in de gemeenteraad over geld. Dan ligt er een begroting of een jaarrekening op
        tafel, vol cijfers. Begrotingsblik helpt je om die te begrijpen: wat staat er, wat valt op en waar kun je naar vragen?
      </p>
      <p v-if="gemeente.onbekend" class="onbekend" role="status">
        <strong>{{ gemeente.onbekend }}</strong> is geen gemeente die we kennen. Zoek haar hieronder op.
      </p>
      <div class="zoek"><GemeenteKiezer groot /></div>
      <VoorpaginaLens />
    </section>

    <section class="waarom">
      <h2>Waarom we dit doen.</h2>
      <p>
        De cijfers van je gemeente zijn openbaar. Ze staan in de begroting, in de jaarstukken en in de lijsten van het Rijk. Je
        moet alleen weten waar je moet kijken, en dan nog kunnen lezen wat er staat.
      </p>
      <p>
        Dat is lastig, ook voor de mensen die erover beslissen. Veel raadsleden en wethouders komen niet uit de financiën. En
        kom je uit het bedrijfsleven, dan is het wennen: een gemeente maakt geen winst. Wat binnenkomt, gaat er ook weer uit.
      </p>
      <p>
        Begrotingsblik zet die cijfers bij elkaar, zodat je ze zonder financiële achtergrond kunt volgen. Dan kun je met elkaar
        het goede gesprek voeren. 
      </p>
      <p>
        We laten het zien aan de hand van Lindehoeve, een gemeente met ruim 15.000 inwoners. Lindehoeve bestaat niet en de cijfers
        zijn verzonnen, maar ze zien eruit als die van een echte begroting. Straks kijk je naar je eigen gemeente.
      </p>
    </section>

    <VoorpaginaVerhaal />

    <section class="breed">
      <h2>En wat merk je daarvan?</h2>
      <p class="tekst">
        Achter elk bedrag zitten mensen en plekken. Een jongere die hulp krijgt, een gezin dat een huis zoekt, een boer naast een
        natuurgebied. Daarom vind je naast het geld ook tien onderwerpen waar een gemeente over gaat, vaak tot in de wijk.
      </p>
      <div class="platen">
        <figure>
          <picture><source media="(prefers-color-scheme: dark)" :srcset="wijkDonker"><img
            :src="wijkLicht" width="1200" height="800" loading="lazy" alt="Kaart van Amersfoort, elke buurt gekleurd naar het aantal inwoners"></picture>
          <figcaption>Amersfoort: het aantal inwoners per buurt. Kaart: PDOK.</figcaption>
        </figure>
        <figure>
          <picture><source media="(prefers-color-scheme: dark)" :srcset="natuurDonker"><img
            :src="natuurLicht" width="1200" height="800" loading="lazy" alt="Kaart met de natuurgebieden bij Ede, gekleurd naar de hoeveelheid stikstof"></picture>
          <figcaption>De natuurgebieden rond Ede, en waar te veel stikstof op valt. Kaart: PDOK.</figcaption>
        </figure>
      </div>
      <ul class="domeinen">
        <li v-for="d in DOMEINEN" :key="d.naam">
          <component :is="icoonVan(d.icoon)" class="icoon" :size="24" :stroke-width="1.75" aria-hidden="true" />
          <div><h3>{{ d.naam }}</h3><p>{{ d.vraag }}</p></div>
        </li>
      </ul>
    </section>

    <section class="breed">
      <h2>Zo ziet het eruit.</h2>
      <p class="tekst">
        Elke gemeente begint met één zin over hoe ze ervoor staat. Daaronder staat per onderwerp de kern, en vanaf daar klik je
        door. Bij elk cijfer lees je waar het vandaan komt, zodat je het zelf kunt nagaan.
      </p>
      <figure class="scherm">
        <picture><source media="(prefers-color-scheme: dark)" :srcset="dashDonker"><img
          :src="dashLicht" width="1600" height="1000" loading="lazy" alt="De eerste pagina van de verzonnen gemeente Lindehoeve, met de financiële stand en een kaart per onderwerp"></picture>
        <figcaption>De verzonnen gemeente Lindehoeve.</figcaption>
      </figure>
    </section>

    <section class="slot">
      <h2>En hoe zit het bij jou?</h2>
      <p class="tekst">Zoek je eigen gemeente op, of begin bij een van deze.</p>
      <div class="zoek"><GemeenteKiezer groot /></div>
      <ul class="wapens">
        <li v-for="g in wapens" :key="g.slug">
          <button type="button" @click="gemeente.kies(g.slug)">
            <img :src="`/assets/wapens/${g.code}.png`" alt="" height="56" loading="lazy">{{ g.naam }}
          </button>
        </li>
      </ul>
      <p class="tekst">
        Meer weten over hoe dit gemaakt is? <RouterLink :to="{ name: 'over' }">Lees het hele verhaal</RouterLink>. Zie je iets
        wat niet klopt, <a href="mailto:beheer@begrotingsblik.nl">laat het ons weten</a>.
      </p>
    </section>
  </div>
</template>

<style scoped>
.voor, .voor p { hyphens: manual; }
.voor .inleiding, .breed .tekst, .slot .tekst { text-align: center; }
.waarom p, .domeinen p { text-align: left; }
.held, .breed, .slot { text-align: center; }
section { max-width: 1040px; margin: 0 auto; padding: 44px 0; }
.held { padding-top: 24px; }
h1 { font-size: clamp(32px, 5.5vw, 58px); font-weight: 800; letter-spacing: -.02em; line-height: var(--regel-strak); text-wrap: balance; margin: 0 0 14px; }
h2 { font-size: clamp(23px, 3.2vw, 34px); font-weight: 800; letter-spacing: -.02em; line-height: var(--regel-strak); margin: 0 0 14px; }
.inleiding { font-size: clamp(16px, 1.8vw, 19px); color: var(--text-muted); max-width: 64ch; margin: 0 auto 24px; line-height: var(--regel-ruim); text-wrap: pretty; }
.onbekend { margin: 0 0 12px; }
.zoek { max-width: 520px; margin: 0 auto 36px; }
.waarom { max-width: 680px; }
.waarom p { font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 14px; text-wrap: pretty; }
.tekst { font-size: var(--letter-groot); color: var(--text-muted); max-width: 66ch; margin: 0 auto 24px; line-height: var(--regel-ruim); text-wrap: pretty; }
figure { margin: 0; }
img { display: block; max-width: 100%; }
.platen { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
.platen img, .scherm img { width: 100%; height: auto; border: 1px solid var(--border); border-radius: 12px; }
figcaption { font-size: var(--letter-gewoon); color: var(--text-muted); margin-top: 8px; }
.domeinen { list-style: none; margin: 32px 0 0; padding: 0; display: grid; gap: 20px 40px; text-align: left; grid-template-columns: 1fr 1fr; }
.domeinen li { display: flex; gap: 14px; }
.icoon { color: var(--goud); flex: none; margin-top: 2px; }
h3 { font-size: var(--letter-groot); margin: 0 0 2px; }
.domeinen p { font-size: var(--letter-groot); color: var(--text-muted); margin: 0; line-height: var(--regel-ruim); }
.scherm { margin-bottom: 24px; }
.wapens { list-style: none; margin: 0 0 34px; padding: 0; display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; }
.wapens button { display: grid; justify-items: center; gap: 8px; width: 112px; padding: 12px 6px; font: inherit; font-size: var(--letter-basis); color: var(--text);
  background: none; border: 1px solid transparent; border-radius: 10px; cursor: pointer; }
.wapens button:hover { background: var(--surface); border-color: var(--border-sterk); }
.wapens img { height: 56px; width: auto; }
@media (max-width: 760px) {
  section { padding: 30px 0; }
  .platen, .domeinen { grid-template-columns: 1fr; }
}
</style>
