<script setup lang="ts">
// Het verhaal achter de site: waarom ze er is, wat ze doet, waar de cijfers
// vandaan komen en wat er met je gegevens gebeurt.
import { computed } from 'vue';
import { teller } from '@/lib/bezoek';
import { useGemeente } from '@/stores/gemeente';

const gemeente = useGemeente();
const telt = teller(import.meta.env.VITE_STATISTIEK_SCRIPT, import.meta.env.VITE_STATISTIEK_ID) !== null;
const namen = computed(() => new Intl.ListFormat('nl').format(gemeente.lijst.map((g) => g.naam)));
</script>

<template>
  <article class="over">
    <h1>Over Begrotingsblik</h1>

    <h2>Waarom het bestaat</h2>
    <p>
      Een paar keer per jaar gaat het in de gemeenteraad over geld: bij de begroting, bij de jaarrekening en soms bij een
      voorjaars-, najaars- of perspectiefnota. De cijfers staan er dan wel, maar wat ze betekenen is lastig te zien. Is een
      tegenvaller iets van één jaar, of gebeurt het elk jaar? Is een bedrag hoog, of is het overal zo? Daarvoor moet je
      meerdere stukken, en die van andere gemeenten, naast elkaar leggen.
    </p>
    <p>
      Vooral de <strong>structurele ruimte</strong> is slecht te zien. Een gemeente werkt ook anders dan een bedrijf: ze maakt
      geen winst, maar eindigt elk jaar op nul. Wat binnenkomt, gaat er ook weer uit.
    </p>

    <h2>Wat het doet</h2>
    <p>
      Begrotingsblik doet dat voor je. Het haalt de cijfers uit openbare bronnen, zet ze naast elkaar en legt uit wat je ziet,
      ook als je geen financiële achtergrond hebt. Het helpt bij vragen als:
    </p>
    <ul>
      <li>Is er structureel ruimte of een tekort, en waar zit het?</li>
      <li>Waar overschrijden we elk jaar, en waar houden we elk jaar over?</li>
      <li>Wat krijgen we van het Rijk, en waar is dat geld voor bedoeld?</li>
      <li>Hoe doen vergelijkbare gemeenten het?</li>
      <li>Hoe staat het ervoor in een beleidsdomein, en wat kost het?</li>
    </ul>
    <p>
      Het doel is <strong>het goede gesprek</strong>. Niet om het beter te weten, maar om te toetsen of je hetzelfde ziet.
    </p>

    <h2>Welke gemeenten</h2>
    <p>
      Alle {{ gemeente.alle.length }} gemeenten staan erin. Elke gemeente stuurt haar begroting en jaarrekening naar het CBS,
      in een vaste indeling. Daarmee zie je waar het geld naartoe gaat en waar het afwijkt, en kun je gemeenten met elkaar
      vergelijken. De cijfers over onderwerpen als jeugd, zorg, wonen en natuur komen van het Rijk en zijn er ook voor elke
      gemeente.
    </p>
    <p>
      In de eigen stukken van een gemeente staat meer: de verwachting voor de komende jaren, de reserves en de uitleg bij de
      verschillen. Die stukken lezen we per gemeente in. Dat is nu gedaan voor {{ namen }}.
    </p>
    <p>Elke gemeente heeft een eigen adres, dat je kunt delen.</p>

    <h2>Waar de cijfers vandaan komen</h2>
    <p>
      Uit de openbare begrotingen en jaarstukken van gemeenten, en uit open gegevens van onder meer het CBS, het RIVM, de
      GGD'en, DUO, het UWV, het Kadaster (PDOK), de ministeries en de provincies. Elke pagina noemt haar bron en de datum
      van de cijfers.
    </p>
    <p>
      Er staan alleen openbare gegevens in, en geen namen van personen. Bij de cijfers over Oekraïense
      ontheemden laten we groepen van minder dan vijf mensen weg, ook al publiceert de bron ze wel. Begrotingsblik is geen site van een gemeente. Zie je een fout, dan horen we dat graag.
    </p>

    <h2>Wie erachter zit</h2>
    <p>
      Begrotingsblik is gemaakt door <strong>Mark Eijbaard</strong>. Hij is sinds 2 juli 2026 wethouder in Woudenberg, met in
      zijn portefeuille het sociaal domein, afval en duurzaamheid, en een vitaal platteland. Daarvoor was hij in Baarn twaalf
      jaar gemeenteraadslid en vier jaar wethouder.
    </p>
    <p>
      Hij begon met Begrotingsblik als dashboard voor zichzelf, om grip te krijgen op de begroting en op de budgetten waar hij
      als wethouder over gaat. Meer over hem lees je op
      <a href="https://markeijbaard.nl/over/" rel="noopener">markeijbaard.nl</a>.
    </p>
    <p>
      De code en de gegevens zijn openbaar:
      <a href="https://github.com/meijbaard/begrotingsblik_open" rel="noopener">begrotingsblik_open op GitHub</a>.
    </p>

    <h2>Gebouwd met AI</h2>
    <p>
      Deze site is gebouwd met Claude Code, het AI-programmeergereedschap van Anthropic. Er is geen ontwikkelteam: de
      maker beschrijft wat er moet gebeuren, beoordeelt het resultaat en bepaalt de koers; de AI schrijft de code.
      Bij het inlezen van begrotingen en jaarstukken helpt een model met het uitlezen van de tabellen, met een controle door
      een mens voordat de cijfers op de site komen. In de site zelf zit geen AI.
    </p>
    <h2>Privacy</h2>
    <p>
      Er zijn geen accounts en geen cookies<template v-if="!telt">, en we houden geen bezoekstatistieken bij</template>. Voorkeuren, zoals een ingeklapt menu, blijven op je
      eigen apparaat. De webserver houdt een kort logboek bij met IP-adressen, om storingen en misbruik te herkennen. Een
      adres dat de site aanvalt, kan een dag geblokkeerd worden en gemeld worden bij AbuseIPDB, een lijst van aanvallers die
      andere sites ook gebruiken. Oude regels vervallen vanzelf. Op pagina's met een kaart haalt je browser de achtergrond op bij PDOK, van het Kadaster.
    </p>
    <p>
      Op de kaarten van het landelijk gebied staan landbouwpercelen: de omtrek, het gewas, de soort grond en de oppervlakte. Ze
      komen uit het openbare bestand Gewaspercelen van de Rijksdienst voor Ondernemend Nederland (RVO), via PDOK. Er staat niet
      bij wie een perceel gebruikt of bezit, en ook geen adres of perceelnummer. Wie de omgeving kent, kan soms toch weten van
      wie een perceel is. We tonen de kaart om te laten zien waar het in een gebied over gaat, en koppelen er nooit een doel of
      maatregel aan een bedrijf. De grondslag is ons gerechtvaardigd belang. Ben je het niet eens met hoe jouw perceel erop
      staat, dan kun je bezwaar maken via het adres onder Contact.
    </p>
    <template v-if="telt">
      <p>
        We tellen wel hoe vaak de pagina's bekeken worden, om te weten of en hoe de site gebruikt wordt. Dat doen we met Umami,
        op een eigen server. We leggen vast welke pagina je bekijkt en van welke gemeente, via welke site je kwam, je taal, het
        soort browser en apparaat en de grootte van je scherm. Wat er in het adres achter het vraagteken staat, laten we weg.
      </p>
      <p>
        Je IP-adres bewaart de teller niet. Het wordt alleen gebruikt om een code te berekenen die elke dag verandert, zodat
        twee pagina's op één dag als één bezoek tellen. De teller zet niets op je apparaat en volgt je niet op andere sites. De
        grondslag is ons gerechtvaardigd belang. Staat <em>Do Not Track</em> aan in je browser, dan tellen we je niet mee.
      </p>
    </template>

    <h2>Contact</h2>
    <p>
      Vragen of opmerkingen: <a href="mailto:beheer@begrotingsblik.nl">beheer@begrotingsblik.nl</a>. Een fout in de cijfers
      kun je ook <a href="https://github.com/meijbaard/begrotingsblik_open/issues" rel="noopener">op GitHub melden</a>.
    </p>
  </article>
</template>

<style scoped>
.over { max-width: 70ch; margin: 0 auto; }
h1 { font-size: clamp(26px, 4vw, 38px); font-weight: 800; letter-spacing: -.02em; line-height: var(--regel-strak); margin: 0 0 8px; }
h2 { font-size: var(--letter-kop); margin: 28px 0 6px; }
p, li { font-size: var(--letter-groot); line-height: var(--regel-ruim); text-wrap: pretty; }
p { margin: 0 0 12px; }
ul { margin: 0 0 12px; padding-left: 20px; }
</style>
