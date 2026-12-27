// PER PAGINA DE VRAAG, EN WAT JE ER DE ORGANISATIE OVER VRAAGT
//
//   Begrotingsblik is er voor het goede gesprek met beleid en financiën. Een pagina vol cijfers zegt niet welke
//   vraag ze beantwoordt, en ook niet wat je daarna aan de organisatie vraagt.
//   Daarom staat bovenaan elke pagina, onder de kop, één regel:
//
//     de vraag die de pagina beantwoordt   (vet)
//     om te bespreken: een gespreksvraag   (gewoon)
//
//   De gespreksvraag is een vraag, geen conclusie: de pagina laat zien, de
//   lezer stelt de vraag. Zo is ze ook bruikbaar als de
//   cijfers er voor een gemeente anders uitzien.
//
//   PaginaUitleg.vue toont de regel boven "Over deze pagina", op elke pagina
//   die hier staat; een pagina zonder regel toont niets. Eerst Financiën (de
//   ruggengraat); de domeinen volgen, en dan is het alleen een regel hier.
//   vragen.test.ts eist dat elke pagina van Financiën er een heeft.
//
// Puur, zonder Vue.

export interface PaginaVraag {
  /** De vraag die de pagina beantwoordt, in de woorden van een bestuurder. */
  vraag: string;
  /** Wat je daarna de organisatie vraagt. */
  gesprek: string;
}

export const VRAGEN: Record<string, PaginaVraag> = {
  // ── Financiën: de stand ──────────────────────────────────────────────────
  financien: {
    vraag: 'Wat staat er in de begroting, en wat kwam er in de jaarrekening uit?',
    gesprek: 'Welke programma’s wijken het meest af, en is dat fasering, een investering die niet doorging of een echte tegenvaller?',
  },
  meerjaren: {
    vraag: 'Sluit de begroting de komende jaren?',
    gesprek: 'Welke aannames zitten onder de latere jaren, en wat gebeurt er als het accres of de rijksbijdragen tegenvallen?',
  },
  reserves: {
    vraag: 'Hoeveel buffer hebben we, en waarvoor ligt die er?',
    gesprek: 'Welke bestemmingsreserves hebben nog een doel, en welke kunnen terug naar de algemene reserve?',
  },
  // ── Financiën: structureel en afwijkingen ────────────────────────────────
  structureel: {
    vraag: 'Is er structureel ruimte of een tekort?',
    gesprek: 'Welk deel van het rekeningresultaat komt elk jaar terug, en waarom staat dat niet in de begroting?',
  },
  analyse: {
    vraag: 'Waar wijken de uitgaven af van het budget dat de raad gaf?',
    gesprek: 'Welke afwijkingen zijn eenmalig, en welke komen volgend jaar terug?',
  },
  grip: {
    vraag: 'Wanneer kwam een afwijking in beeld: tijdens het jaar of pas bij de jaarrekening?',
    gesprek: 'Had deze afwijking al in de voorjaars- of najaarsnota gemeld kunnen worden, en wat is daarvoor nodig?',
  },
  // ── Financiën: geld van het Rijk ─────────────────────────────────────────
  gemeentefonds: {
    vraag: 'Wat krijgen we van het Rijk, en hoe verandert dat per circulaire?',
    gesprek: 'Welke mutaties uit de laatste circulaire zijn al in de begroting verwerkt, en welke zijn voor een bepaald doel bedoeld?',
  },
  spuks: {
    vraag: 'Welk geoormerkt geld krijgen we, en komt het terecht waar het voor bedoeld is?',
    gesprek: 'Welke uitkeringen zijn nog niet besteed, en moet er geld terug naar het Rijk?',
  },
  personeel: {
    vraag: 'Wat kost het ambtelijk apparaat, en hoeveel daarvan is inhuur?',
    gesprek: 'Welke functies vullen we structureel met inhuur, en wat kost het om die vast te bezetten?',
  },
  // ── Financiën: vergelijken en samenwerken ────────────────────────────────
  benchmark: {
    vraag: 'Hoe doen vergelijkbare gemeenten het?',
    gesprek: 'Waar geven wij duidelijk meer of minder uit dan vergelijkbare gemeenten, en kunnen we dat verklaren?',
  },
  verbonden: {
    vraag: 'Wat betalen we aan de gemeenschappelijke regelingen?',
    gesprek: 'Welke bijdrage stijgt sneller dan onze eigen begroting, en hoe sturen we daarop in het algemeen bestuur?',
  },

  // ── Domeinen ────────────────────────────────────────────────
  // Per pagina de beleidsvraag. Het geld staat er per domein al boven
  // (DomeinGeld.vue); de gespreksvraag gaat over wat je de organisatie of de
  // partner vraagt: werkt het, en hoe weten we dat?
  // Participatie en inkomen
  participatie: {
    vraag: 'Wat geven we uit aan werk en inkomen, en komen mensen aan het werk?',
    gesprek: 'Hoeveel mensen in de bijstand zijn het afgelopen jaar uitgestroomd naar werk, en wat werkte daarbij?',
  },
  arbeidsmarkt: {
    vraag: 'Hoeveel inwoners hebben een uitkering, en hoe beweegt dat mee met de regio?',
    gesprek: 'Groeit het aantal uitkeringen hier sneller dan in de regio, en wat is daarvan de oorzaak?',
  },
  buurten: {
    vraag: 'Welke buurten blijven achter op inkomen, werk en voorzieningen?',
    gesprek: 'Waar zetten we extra in op de buurten die achterblijven, en merken bewoners daar iets van?',
  },
  // Jeugd
  jeugdlokaal: {
    vraag: 'Vangen we jongeren lokaal op, zodat minder zware hulp nodig is?',
    gesprek: 'Hoeveel jongeren helpt het lokale team zelf, en waarom stroomt de rest door naar specialistische hulp?',
  },
  jeugdzorg: {
    vraag: 'Hoeveel jongeren krijgen jeugdzorg, en is dat meer dan elders?',
    gesprek: 'Waarom krijgen hier meer of minder jongeren jeugdzorg dan in de regio, en is dat een keuze?',
  },
  jeugdtrajecten: {
    vraag: 'Wie verwijst jongeren naar jeugdhulp, en hoe lang duurt die?',
    gesprek: 'Welk deel komt via de huisarts binnen, en hoe houden we zicht op trajecten die lang doorlopen?',
  },
  jeugdzwaar: {
    vraag: 'Hoeveel jongeren hebben zware zorg: verblijf of jeugdbescherming?',
    gesprek: 'Hoe vaak had zware zorg voorkomen kunnen worden met eerdere, lichtere hulp?',
  },
  jeugdkosten: {
    vraag: 'Wat kost de jeugdzorg per jongere, en hoe groeit dat?',
    gesprek: 'Welke vormen van jeugdhulp drijven de kosten op, en welke afspraken met aanbieders kunnen dat remmen?',
  },
  jeugdsignalen: {
    vraag: 'Zien we problemen bij jongeren aankomen voordat er zorg nodig is?',
    gesprek: 'Welk signaal (armoede, verzuim, uitval) verslechtert hier, en wie pakt dat op?',
  },
  // Wmo
  wmogebruik: {
    vraag: 'Hoeveel inwoners hebben een Wmo-voorziening, en welke?',
    gesprek: 'Groeit het gebruik door vergrijzing of door ons eigen beleid, en wat verwachten we de komende jaren?',
  },
  wmokosten: {
    vraag: 'Wat kost de Wmo per inwoner, en waar gaat het geld heen?',
    gesprek: 'Welke voorziening groeit het hardst in kosten, en wat doen we om de groei te beheersen?',
  },
  wmowijk: {
    vraag: 'In welke buurten wonen de meeste Wmo-cliënten, en waarom daar?',
    gesprek: 'Past het aanbod in de wijk bij waar de cliënten wonen, of moeten ze ver weg voor hulp?',
  },
  // Gezondheid
  gezondheid: {
    vraag: 'Hoe gezond voelen inwoners zich, lichamelijk en mentaal?',
    gesprek: 'Op welk punt scoren we slechter dan de regio, en wat doet ons gezondheidsbeleid daaraan?',
  },
  gezondheidwijk: {
    vraag: 'In welke buurten is de gezondheid het minst goed?',
    gesprek: 'Richten we preventie op de buurten waar de gezondheid het slechtst is?',
  },
  zorgnabij: {
    vraag: 'Is zorg dichtbij: huisarts, apotheek en ziekenhuis?',
    gesprek: 'Welke buurten liggen ver van een huisarts of apotheek, en wat betekent dat voor ouderen daar?',
  },
  // Inclusie
  inclusie: {
    vraag: 'Doen inwoners mee: eenzaamheid, mantelzorg, rondkomen en vrijwilligerswerk?',
    gesprek: 'Welke groep doet het minst mee, en wat vragen we van de partners die we daarvoor subsidiëren?',
  },
  inclusiewijk: {
    vraag: 'In welke buurten doen inwoners het minst mee?',
    gesprek: 'Waar is eenzaamheid of armoede het hoogst, en is daar een plek waar mensen elkaar treffen?',
  },
  // Opvang & nieuwkomers
  huisvesting: {
    vraag: 'Halen we de taakstelling voor het huisvesten van statushouders?',
    gesprek: 'Hoeveel statushouders wachten nog op een woning, en welke woningen komen het komende halfjaar vrij?',
  },
  asielopvang: {
    vraag: 'Wat is onze opgave voor asielopvang onder de spreidingswet?',
    gesprek: 'Hoe ver zijn we met de afspraken aan de regietafel, en welke locatie is reëel?',
  },
  oekraine: {
    vraag: 'Hoeveel Oekraïense ontheemden vangen we op, en tot wanneer?',
    gesprek: 'Wat gebeurt er met de opvang als de rijksvergoeding verandert of de bescherming afloopt?',
  },
  opvangregelingen: {
    vraag: 'Welke rijksregelingen dekken de opvangkosten, en wat blijft voor ons?',
    gesprek: 'Welk deel van de opvangkosten is niet gedekt, en uit welke reserve betalen we dat?',
  },
  // Landelijk gebied
  stikstof: {
    vraag: 'Hoeveel stikstof valt er op de natuur, en hoe ver zitten we boven de grens?',
    gesprek: 'Welke bronnen dragen het meest bij, en welk deel daarvan kan de gemeente zelf beïnvloeden?',
  },
  waterbodem: {
    vraag: 'Halen we de doelen voor water en bodem op tijd?',
    gesprek: 'Welke waterdoelen voor 2027 halen we niet, en wat betekent dat voor wat er nog kan in het gebied?',
  },
  landbouw: {
    vraag: 'Hoeveel boerenbedrijven en dieren zijn er, en hoe verandert dat?',
    gesprek: 'Hoeveel bedrijven stoppen de komende jaren, en wat willen we met de grond en gebouwen die vrijkomen?',
  },
  landbouwkaart: {
    vraag: 'Welke grond ligt waar, en waar overlapt die met de opgaven?',
    gesprek: 'Op welke percelen botsen landbouw en natuuropgave het meest, en wie praat daar met de boeren?',
  },
  natuurdoelen: {
    vraag: 'Welke natuur ligt er, en wat moet die worden?',
    gesprek: 'Hoeveel hectare nieuwe natuur is nog nodig, en met welk geld en welke grond realiseren we die?',
  },
  ontwikkelruimte: {
    vraag: 'Kunnen we nog bouwen, en waar zit de ruimte?',
    gesprek: 'Welke projecten staan stil op stikstofruimte, en wat is de snelste route om ze vlot te trekken?',
  },
  uplg: {
    vraag: 'Wat is er vastgesteld in het rijks- en provinciale programma, en wat niet?',
    gesprek: 'Op welke onzekere afspraak bouwen we nu plannen, en wat als die anders uitvalt?',
  },
  kansgebieden: {
    vraag: 'Waar komen opgaven voor water, natuur en landbouw samen?',
    gesprek: 'In welk gebied beginnen we een gebiedsproces, en wie nodigen we daarvoor uit?',
  },
  // Afval
  afval: {
    vraag: 'Hoeveel afval maken inwoners, en hoeveel wordt gescheiden?',
    gesprek: 'Hoe ver zitten we van het landelijke doel voor restafval, en welke maatregel helpt het meest?',
  },
  afvalkosten: {
    vraag: 'Wat kost afval de gemeente per inwoner, en hoeveel komt er terug?',
    gesprek: 'Waarom stijgt of daalt de afvalstoffenheffing, en is die nog kostendekkend?',
  },
  // De nieuwe domeinen: eerst het geld.
  onderwijs: {
    vraag: 'Wat kost onderwijs de gemeente, en gaat het vooral naar huisvesting of vervoer?',
    gesprek: 'Welke schoolgebouwen moeten de komende jaren worden vernieuwd, en wat kost dat?',
  },
  vrijetijd: {
    vraag: 'Wat kosten sport, cultuur en groen, en wat krijgen inwoners ervoor terug?',
    gesprek: 'Welke accommodaties zijn aan onderhoud toe, en wie gebruikt ze?',
  },
  wonen: {
    vraag: 'Wat kosten ruimtelijke ordening en grondexploitatie, en wat levert het op?',
    gesprek: 'Hoeveel woningen staan er in de planning, en welk risico loopt de grondexploitatie?',
  },
  buitenruimte: {
    vraag: 'Wat kosten wegen, riolering en milieu, en raamt de begroting dat goed?',
    gesprek: 'Is het onderhoud van wegen en riool op niveau, of schuiven we het voor ons uit?',
  },
};

/** De vraag bij een pagina, of null als die er (nog) niet is. */
export function vraagVan(paginaId: string | null | undefined): PaginaVraag | null {
  return paginaId ? VRAGEN[paginaId] ?? null : null;
}
