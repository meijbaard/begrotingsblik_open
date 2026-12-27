// De gedeelde kern van de sectie Landelijk gebied: het datacontract, de
// loaders en de rekenregels achter stikstof, water/bodem, landbouw,
// ontwikkelruimte en beleid.
//
// Waarom een eigen contract en niet gewoon losse JSON per pagina: bij
// stikstof gaat het in het bestuurlijk debat vrijwel altijd mis op de
// herkomst van een getal, niet op het getal zelf. Emissie wordt voor
// depositie aangezien, de KDW voor een wettelijke norm, en cijfers uit twee
// AERIUS-versies worden in één grafiek gelegd. Daarom draagt élk cijfer hier
// zijn eigen verantwoording mee (zie Duiding) en weigert de rekenkern
// stilzwijgend te middelen over modelversies.
//
// Dat is bewust strenger dan de rest van het dashboard: financiële cijfers
// komen uit één vastgestelde bron, deze niet.

// ── Het gedeelde contract ─────────────────────────────────────────────────

// Duiding, Cijfer, Bron, Begrip en de loader staan in lib/opendata.ts: ze
// gelden voor élke open-datasectie, niet alleen voor stikstof. Ze worden hier
// doorgegeven zodat de pagina's van deze sectie ze uit één plek kunnen halen
// en de imports van vóór die splitsing blijven werken.
// De extensie hoort erbij: node --test leest TypeScript rechtstreeks en lost
// een extensieloos pad niet op (Vite doet dat wel). Zelfde afspraak als in de
// toetsbestanden hiernaast.
import { vandaagAmsterdam } from './datum.ts';
import { laadOpenData, OntbrekendeData } from './opendata.ts';
import type {
  BeleidData, BeleidGemeente, GebiedsprocesData, GebiedsprocesGemeente, GebiedsprocesProvinciaal,
} from './opendata.ts';

export type {
  Duiding, Cijfer, Bron, Begrip, Begrippen, Bronnen, Metadata,
  BeleidItem, BeleidData, DataMap, Doel, DoelenData, PercelenData, UplgLaag, UplgData, GebiedsprocesData, StukkenManifest, NatuurData, Kansgebied, KansgebiedenData,
  GebiedsprocesGemeente, GebiedsprocesProvinciaal, BeleidGemeente,
} from './opendata.ts';
export { OntbrekendeData, _wisCache } from './opendata.ts';

// ── Depositie en natuur ───────────────────────────────────────────────────

/** Hoort dit gebied bij de omgeving van deze gemeente? Het eigen gebied
 *  altijd; verder wat de pijplijn in 'omgeving' zette. Zo ziet Woudenberg
 *  niet de duinen bij Katwijk die voor Kaag en Braassem zijn opgehaald. */
export function inOmgeving(g: { gemeenten?: string[]; omgeving?: string[] }, slug: string): boolean {
  return !g.omgeving || g.omgeving.includes(slug) || !!g.gemeenten?.includes(slug);
}

/** Eén punt in een depositiereeks. `versie` is de AERIUS-/modelversie waarin
 *  het cijfer is berekend — zie reeksSegmenten() voor waarom die meereist. */
export interface Reekspunt {
  jaar: number;
  waarde: number;
  versie: string;
  /** Berekend zichtjaar in plaats van een gerealiseerd jaar. */
  prognose?: boolean;
}

export interface Gebied {
  id: string;
  naam: string;
  /** Provincies waar het gebied (deels) in ligt. */
  provincies: string[];
  /** Gemeenten met areaal in of grenzend aan het gebied. */
  gemeenten: string[];
  /** Dashboardgemeenten voor wie het gebied 'in de omgeving' ligt: de
   *  selectie waarvoor het is opgehaald (fetch_stikstof_aerius.py). Een
   *  gemeente ziet alleen deze gebieden; zonder veld: iedereen. */
  omgeving?: string[];
  /** Laagste kritische depositiewaarde van de aanwezige habitattypen,
   *  in mol N/ha/jaar. Het meest gevoelige habitattype bepaalt het beeld. */
  kdw: number;
  /** Habitattype waar die KDW bij hoort — anders is de KDW een kaal getal. */
  kdw_habitattype?: string;
  depositie: Reekspunt[];
  /** Aandeel stikstofgevoelig areaal boven de KDW. */
  overbelast_pct?: Cijfer;
  /** Wie over dit gebied gaat. Vrijwel altijd een provincie — nooit de
   *  gemeente, en dat is precies het misverstand dat de pagina moet wegnemen. */
  bevoegd_gezag?: string;
  /** De buitenlandse bijdrage aan de depositie op dit gebied.
   *
   *  Let op: er staat bewust géén volledige herkomstverdeling in het contract.
   *  Die bestaat niet in de open bronnen — het RIVM-dashboard splitst alleen
   *  het buitenlandse deel uit naar sector; de binnenlandse depositie komt
   *  alleen als totaal beschikbaar. Een veld dat nooit gevuld kan worden is
   *  een belofte die het dashboard niet waarmaakt, dus dat staat er niet. */
  buitenland?: BuitenlandseBijdrage;
  natuurdoelanalyse?: {
    status: 'vastgesteld' | 'concept' | 'ontbreekt';
    datum?: string;
    url?: string;
    conclusie?: string;
  };
}

export interface BuitenlandseBijdrage {
  /** Totaal over alle landen, in mol N/ha/jaar. */
  totaal: number;
  /** Bronland → bijdrage. */
  per_land: Record<string, number>;
  /** Sector → bijdrage, over alle landen samen. */
  per_sector: Record<string, number>;
  duiding: Duiding;
}

export interface DepositieData {
  metadata: Metadata & {
    monitorversie: string;
    /** Bron en peiljaar van de buitenlandse bijdrage: die komt uit een ander
     *  product dan de depositie zelf en hoort apart verantwoord te worden. */
    buitenland_bron?: string;
    buitenland_peiljaar?: string;
  };
  gebieden: Gebied[];
}

// ── Indicatorreeksen (landbouw, water en bodem) ───────────────────────────

/** Beschrijving van één indicator. Zelfde vorm als de CBS-indicatoren op
 *  Wijken & buurten, aangevuld met een volledige Duiding — hier is de
 *  herkomst van een cijfer nadrukkelijk onderdeel van het cijfer. */
export interface Indicator {
  label: string;
  eenheid: string;
  categorie: string;
  /** Is een hoge waarde ongunstig? Bepaalt alleen de kleur, niet het oordeel. */
  hoog_is_slecht?: boolean;
  duiding: Duiding;
}

/** Indicator -> jaar -> waarde. */
export type Tijdreeksen = Record<string, Record<string, number>>;

/** De landbouw in een gemeente: 2019 naast de laatste telling, voor
 *  bedrijven, melkkoeien, varkens en kippen. Context, geen doel. Eén functie
 *  voor Kansrijke gebieden (de tabel) en Landbouw (de kernzin), zodat beide
 *  pagina's hetzelfde getal tonen. Een reeks zonder 2019 valt weg: een
 *  verloop vanaf een ander beginjaar is niet vergelijkbaar. */
export interface StructuurRij { sleutel: string; label: string; van: number; naar: number; jaar: string; pct: number }
export const STRUCTUUR_REEKSEN: Array<[string, string]> = [
  ['bedrijven', 'Landbouwbedrijven'], ['melkkoeien', 'Melkkoeien'], ['varkens', 'Varkens'], ['kippen', 'Kippen'],
];
export function landbouwStructuur(t: Tijdreeksen | undefined | null): StructuurRij[] {
  if (!t) return [];
  const uit: StructuurRij[] = [];
  for (const [sleutel, label] of STRUCTUUR_REEKSEN) {
    const r = t[sleutel];
    if (!r?.['2019']) continue;
    const jaar = Object.keys(r).sort().at(-1)!;
    uit.push({ sleutel, label, van: r['2019'], naar: r[jaar], jaar, pct: ((r[jaar] - r['2019']) / r['2019']) * 100 });
  }
  return uit;
}

export interface IndicatorData {
  metadata: Metadata & {
    indicatoren: Record<string, Indicator>;
    /** Per dashboardgemeente de slugs van haar vergelijkingsgroep (regio en
     *  buren); alleen in landbouw.json. */
    vergelijking?: Record<string, string[]>;
  };
  /** Per gemeenteslug, plus eventueel 'provincie-utrecht' en 'nederland'
   *  als vergelijkingsreeks. */
  gebieden: Record<string, {
    naam: string; soort: 'gemeente' | 'provincie' | 'land'; tijdreeksen: Tijdreeksen;
    /** De provincie van een gemeente (CBS-indeling); alleen in landbouw.json. */
    provincie?: string;
  }>;
}

// ── Uitscheiding van de veestapel ─────────────────────────────────────────

/** Eén reeks in excretie.json, met de verantwoording die de sectie eist. */
export interface ExcretieReeks {
  label: string;
  eenheid: string;
  duiding: Duiding;
}

/**
 * Stikstof- en fosfaatuitscheiding, in twee blokken die NIET met elkaar
 * verrekend mogen worden.
 *
 * `uitscheiding` is wat CBS publiceert en gaat over een PROVINCIE: deze
 * cijfers bestaan niet per gemeente. `aandeel` is het deel van de provinciale
 * veestapel dat in een gemeente staat, een exacte verhouding binnen de
 * landbouwtelling.
 *
 * De verleiding is om ze te vermenigvuldigen tot een gemeentelijke
 * uitscheiding. Doe dat niet. Dat veronderstelt dat elk dier in de provincie
 * evenveel uitscheidt, en dat is nagerekend en onjuist: de teruggerekende
 * uitscheiding per dier verschilt tussen provincies van 5% (melkkoeien, 2023)
 * tot 113% (kalkoenen, 2021). Zie de kop van
 * scripts/fetch_stikstof_excretie.py; valideer_stikstof.mjs bewaakt dat de
 * twee blokken gescheiden blijven.
 */
export interface ExcretieData {
  schema: string;
  metadata: Metadata & {
    uitscheiding: Record<string, ExcretieReeks>;
    diercategorieen: Record<string, {
      label: string;
      cbs_code: string;
      /** De reeks in landbouw.json die hetzelfde dier telt — puur om de twee
       *  blokken naast elkaar leesbaar te maken, nooit om mee te rekenen. */
      komt_overeen_met: string | null;
    }>;
    aandeelreeksen: Record<string, ExcretieReeks>;
    herkomst: {
      uitscheiding_tabel: string;
      aandeel_tabel: string;
      aandeel_groepspaden: Record<string, string>;
      provincie_indeling_volgens: string | null;
      gemeenten_in_mesttabel: string[];
    };
  };
  /** Provincieslug of 'nederland' → diercategorie → soort → jaar → waarde.
   *  Nooit een gemeenteslug: CBS publiceert dit niet per gemeente. */
  uitscheiding: Record<string, Record<string, Record<string, Record<string, number>>>>;
  /** Gemeenteslug → reeks → jaar → percentage van de provincie. */
  aandeel: Record<string, {
    naam: string;
    provincie: string;
    provincienaam: string;
    reeksen: Record<string, Record<string, number>>;
  }>;
}

/** De KRW-toestand van één waterlichaam. De richtlijn kent het
 *  one-out-all-out-principe: het slechtste kwaliteitselement bepaalt het
 *  eindoordeel. Daarom staan de elementen los én is het oordeel apart
 *  opgenomen — een gemiddelde zou hier onjuist zijn. */
export interface Waterlichaam {
  id: string;
  naam: string;
  beheerder: string;
  /** De provincies waar dit waterlichaam onder ligt. */
  provincies?: string[];
  gemeenten: string[];
  /** Kwaliteitselement -> oordeel (bijvoorbeeld 'ontoereikend'). */
  elementen: Record<string, string>;
  eindoordeel: string;
  peiljaar: number;
}

/** Hoeveel waterlichamen de KRW-doelstelling halen: eindoordeel "goed" of
 *  "zeer goed". Geen oordeel telt mee in het totaal maar niet als goed, want
 *  "niet beoordeeld" is niet hetzelfde als "op orde". Voor de kernzin op
 *  Water & bodem. */
export function krwGoedTelling(lijst: Array<Pick<Waterlichaam, 'eindoordeel'>>): { goed: number; totaal: number } {
  const goed = lijst.filter((w) => /^(zeer )?goed$/i.test((w.eindoordeel ?? '').trim())).length;
  return { goed, totaal: lijst.length };
}

/** Een grondwaterlichaam. Bewust een ánder type dan Waterlichaam.
 *
 *  De KRW beoordeelt grondwater op twee toestanden — chemisch en
 *  kwantitatief — elk met een eigen tweedeling (goed / ontoereikend), en
 *  rapporteert die apart. Er is dus geen eindoordeel en geen
 *  one-out-all-out over de twee heen: dat cijfer bestaat niet in de
 *  richtlijn. Eén gedeeld type met een optioneel eindoordeel zou die fout
 *  vroeg of laat uitnodigen. */
export interface Grondwaterlichaam {
  id: string;
  naam: string;
  beheerder: string;
  gemeenten: string[];
  /** De provincies waar dit pakket onder ligt. Iets anders dan `beheerder`:
   *  een grondwaterlichaam loopt over provinciegrenzen heen en de export
   *  noemt de trékkende beheerder, die in een Utrechtse download zomaar
   *  Noord-Brabant kan zijn. Zonder dit veld lijkt de tabel over de verkeerde
   *  regio te gaan. */
  provincies?: string[];
  /** Chemische toestand: goed of ontoereikend. */
  chemisch: string | null;
  /** Waar of afwezig. De beknopte export noemt de chemische toestand niet met
   *  zoveel woorden maar geeft één regel per stof; de toestand is daaruit af
   *  te leiden, want de richtlijn definieert hem zo — goed als geen enkele
   *  norm wordt overschreden. Afgeleid is iets anders dan gerapporteerd, en
   *  de pagina laat dat zien. */
  chemisch_afgeleid?: boolean;
  /** Kwantitatieve toestand: goed of ontoereikend. Gaat over de waterbalans
   *  en staat niet in de beknopte export; dan blijft hij leeg in plaats van
   *  dat er iets voor wordt verzonnen. */
  kwantitatief: string | null;
  /** Wat op geen van beide toestanden past — bijvoorbeeld een losse stof.
   *  Blijft staan in plaats van te verdwijnen, maar telt nergens in mee. */
  elementen: Record<string, string>;
  peiljaar: number;
}

export interface WaterbodemData extends IndicatorData {
  waterlichamen?: Waterlichaam[];
  grondwaterlichamen?: Grondwaterlichaam[];
}

// ── Referentiedata Vogel- en Habitatrichtlijn ─────────────────────────────

/** Wanneer een gebied onder de bescherming van de richtlijn is komen te
 *  vallen, en onder wélke richtlijn.
 *
 *  WAAROM DIT IN EEN STIKSTOFDASHBOARD STAAT
 *  De referentiedatum is in het model voor de provinciale beleidsregels
 *  salderen bepalend voor de referentiesituatie (artikel 1 onder k). Wat ná
 *  die datum is vergund hoort niet bij die situatie en telt dus niet mee als
 *  saldeerbron. Het is daarmee een van de weinige harde, per gebied
 *  verschillende feiten achter de vraag wat er nog vergunbaar is.
 *
 *  Het regime verklaart daarnaast iets wat de depositiepagina anders niet
 *  uitlegt: een gebied dat alleen onder de Vogelrichtlijn valt is aangewezen
 *  voor vogelsoorten en heeft geen stikstofgevoelige habitattypen in dezelfde
 *  zin — de KDW speelt daar niet op dezelfde manier.
 *
 *  Met de hand bijgehouden, net als bronnen, begrippen en beleid: de bron is
 *  een PDF en heeft bovendien geen officiële status. */
export interface Referentiegebied {
  naam: string;
  /** Het Natura 2000-nummer, voor de koppeling met natura2000.nl. */
  nummer: string;
  regime: 'VR' | 'HR' | 'VR+HR';
  /** Aanwijzingsdatum Vogelrichtlijn, of null bij een HR-gebied. */
  datum_vr: string | null;
  /** Datum van plaatsing op de communautaire lijst; voor de meeste gebieden
   *  7 december 2004. */
  datum_hr: string | null;
  /** Bijzonderheden bij dit gebied — bijvoorbeeld een samengesteld gebied met
   *  meer dan één VR-peildatum. */
  let_op?: string;
}

export interface ReferentieData {
  metadata: {
    bron: string; url: string; peildatum: string;
    toelichting: string; let_op: string; waarvoor: string;
  };
  gebieden: Referentiegebied[];
}

/** Datum uit het contract (ISO) als Nederlandse datum. Leeg blijft leeg — een
 *  streepje is hier informatiever dan een verzonnen datum. */
export function datumNL(iso: string | null | undefined): string {
  if (!iso) return '–';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso
    : d.toLocaleDateString('nl-NL', { day: 'numeric', month: 'long', year: 'numeric' });
}

// ── Ontwikkelruimte ───────────────────────────────────────────────────────

/** Verdeling van een per-hectare-grootheid over hexagonen.
 *
 *  Bewust géén totaal. Stikstofruimte staat in mol per hectare per jaar; die
 *  waarden over hexagonen optellen levert een getal met een eenheid die niet
 *  bestaat, en dat leest als "zoveel ruimte hebben we". Wat je wél kunt
 *  zeggen: op hoeveel plekken er ruimte staat, en hoeveel dat er per plek is.
 */
export interface Verdeling {
  hexagonen: number;
  /** Hexagonen met een waarde groter dan nul. */
  metRuimte: number;
  /** In mol/ha/jaar, op twee decimalen. Niet afronden op hele mollen: 64%
   *  van de waarden ligt onder 1 en wordt dan nul. */
  mediaan: number;
  /** Negentigste percentiel — zegt waar de ruimte zit. De Veluwe heeft een
   *  mediaan van 0,68 en een maximum van 157; zonder tussenmaat lijkt dat
   *  maximum een losse uitschieter. */
  p90: number;
  maximum: number;
}

/** Eén bank op één Natura 2000-gebied.
 *
 *  Beheerder en doel staan bewust niet in dit type: die velden bestaan niet
 *  in de open bron en zouden dus handwerk zijn dat stilzwijgend veroudert. */
export interface BankInGebied {
  naam: string;
  /** Ruimte die al is gereserveerd of vergund. */
  gereserveerd?: Verdeling;
  /** Ruimte die nog uitgegeven kan worden — administratief, zie de pagina. */
  beschikbaar?: Verdeling;
}

export interface GebiedBankruimte {
  /** Gelijk aan het gebied-id op de depositiepagina. */
  id: string;
  naam: string;
  /** Hexagonen van dit gebied waarop een bank een saldo voert. */
  hexagonen: number;
  banken: BankInGebied[];
  /** Zie Gebied.omgeving. */
  omgeving?: string[];
  /** Alleen als deze stand afwijkt van bankruimte.peildatum (een gebied dat
   *  later is bijgehaald voor een nieuwe gemeente). */
  peildatum?: string;
}

/** De stand van de stikstofbanken, per Natura 2000-gebied.
 *
 *  Niet per gemeente, en dat is geen tekortkoming van de pijplijn: de banken
 *  voeren saldi op stikstofgevoelige Natura 2000-natuur, en de meeste
 *  gemeenten liggen daar niet op. Woudenberg heeft nul hexagonen. De vraag
 *  "kan mijn project een vergunning krijgen" heeft wél een antwoord, maar op
 *  het gebied waar dat project tegenaan loopt — dezelfde eenheid als de
 *  depositiepagina. */
export interface Bankruimte {
  peildatum: string;
  bron: string;
  gebieden: GebiedBankruimte[];
  /** Gebieden waar geen enkele bank ruimte voert. Expliciet, want weglaten
   *  zou lezen als 'niet gekeken' in plaats van 'gekeken, niets gevonden'. */
  zonder_ruimte: Array<{ id: string; naam: string; omgeving?: string[]; peildatum?: string }>;
}

/** Ruimte tot de kritische depositiewaarde, uit de doorrekening van het
 *  RIVM-dashboard.
 *
 *  Nadrukkelijk iets anders dan de stikstofruimte uit AERIUS Register: dit is
 *  ecologische marge — waar ligt de depositie nog ónder de KDW — en geen
 *  vergunbare ruimte. Voor een vergunning gelden daarnaast de ecologische
 *  toets en het additionaliteitsvereiste. En een doorgerekend zichtjaar is
 *  een beleidsaanname, geen stand van zaken. */
export interface KdwRuimteGebied {
  gebied: string;
  /** Zie Gebied.omgeving. */
  omgeving?: string[];
  jaar: number;
  scenario: string;
  /** Aandeel van het areaal dat de bron zelf classificeert als "geen
   *  overschrijding" van de KDW. Uit `kdw_class`, niet zelf afgeleid.
   *
   *  WAAROM UIT DE BRON EN NIET UIT `distance_to_kdw`
   *  Dezelfde RIVM-laag draagt twee antwoorden op deze vraag, en op de echte
   *  data lopen die uiteen: de afleiding uit `distance_to_kdw` valt áltijd
   *  gunstiger uit, nooit andersom, en beweegt sterker met het zichtjaar dan
   *  de classificatie. Waarschijnlijk classificeert de bron per receptor
   *  one-out-all-out terwijl de afstand per habitat rekent, maar dat is niet
   *  vastgesteld — `--kdwcontrole` in de pijplijn maakt het uit. Zolang dat
   *  loopt staat hier het voorzichtige cijfer: bij "kunnen we bouwen" is de
   *  marge overschatten de schadelijke fout. */
  aandeel_geen_overschrijding: number;
  /** Mediane marge tot de KDW dáár waar er marge is, in mol N/ha/jaar.
   *  Afgeleid uit `distance_to_kdw` — hetzelfde veld dat hierboven afwijkt.
   *  De pagina zegt erbij dat dit een afleiding is. */
  mediane_marge: number;
  /** KDW-klasse → aandeel areaal. De onderbouwing van
   *  `aandeel_geen_overschrijding`, dat de som is van de klassen die op
   *  "geen overschrijding" matchen. */
  klassen: Record<string, number>;
  receptoren: number;
  /** Wat de afleiding uit `distance_to_kdw` zou hebben opgeleverd, en hoeveel
   *  dat scheelt. Niet om te tonen — om het verschil vast te leggen zolang de
   *  reden onbekend is. Weggooien zou de vondst weggooien. */
  controle?: { aandeel_uit_marge: number; verschil: number };
}

export interface KdwRuimte {
  /** Welk doorrekenscenario. Twee scenario's zijn twee aannames over beleid
   *  en horen nooit door elkaar. */
  scenario: string;
  /** Alle doorgerekende jaren. De pagina laat kiezen en begint bij de
   *  dichtstbijzijnde horizon: voor "kunnen we bouwen" is het verste
   *  zichtjaar juist het minst besluitrelevante. */
  jaren: Array<{ jaar: number; gebieden: KdwRuimteGebied[] }>;
  duiding: Duiding;
}

export interface OntwikkelruimteData {
  metadata: Metadata;
  /** Ecologische marge tot de KDW. Optioneel: komt uit een andere pijplijn
   *  dan de banken. */
  kdw_ruimte?: KdwRuimte;
  /** Optioneel, en dat is geen slordigheid: zonder een geslaagde run van
   *  scripts/fetch_stikstof_ruimte.py draagt het bestand deze sleutel niet.
   *  Stond hier tot 03-09-2026 als een verplichte `banken: Bank[]`, terwijl
   *  het sjabloon zich al indekte met `?.` — een type dat iets anders
   *  belooft dan de data levert. Wie het vraagteken weglaat komt door de
   *  typecontrole en valt om in de browser. */
  bankruimte?: Bankruimte;
  /** Aantal PAS-melders met een raakvlak met deze gemeente. */
  pasmelders?: Record<string, Cijfer>;
  /** Eigen projecten naast de beschikbare ruimte. Handmatig, want dit komt
   *  uit de gemeentelijke programmering en niet uit een open bron. */
  projecten?: Array<{
    naam: string; soort: string; woningen?: number;
    status: 'vergund' | 'in_procedure' | 'voorbereiding' | 'geblokkeerd';
    toelichting?: string;
  }>;
}

// ── Loader ────────────────────────────────────────────────────────────────

/** Haalt één databestand uit data/stikstof/ op. `bestand` is de naam zonder
 *  pad, bijvoorbeeld 'depositie.json'. Dunne laag over laadOpenData(), zodat
 *  de pagina's van deze sectie de map niet hoeven te herhalen. */
export function laadStikstof<T>(bestand: string): Promise<T> {
  return laadOpenData<T>('stikstof', bestand);
}

// ── Provinciaal deel en gemeentedeel ──────────────────────────────────────
// Het bestand zelf is het provinciale deel en noemt geen gemeente; wat voor
// één gemeente geldt staat in <naam>/<slug>.json.
//
// Een ontbrekend gemeentedeel is geen fout maar het gewone geval: dan staat
// alleen het provinciale deel er, en zegt de pagina bij de rest 'Nog geen
// gegevens'. Een andere fout (een kapot bestand) gaat door: dan klopt
// er iets niet, en dat hoort zichtbaar te zijn.

/** Het gemeentedeel van `bestand` voor deze slug, of null als het er niet is.
 *  Zonder slug (nog geen gemeente gekozen) wordt er niets gevraagd. */
async function gemeentedeel<T>(map: string, slug: string): Promise<T | null> {
  if (!slug) return null;
  try { return await laadStikstof<T>(`${map}/${slug}.json`); }
  catch (e) { if (e instanceof OntbrekendeData) return null; throw e; }
}

/** Provinciaal deel met het gemeentedeel eroverheen. Puur, voor de toets. */
export function stelGebiedsprocesSamen(prov: GebiedsprocesProvinciaal,
  eigen: GebiedsprocesGemeente | null): GebiedsprocesData {
  return {
    ...prov,
    eigen: !!eigen,
    gebied: eigen?.gebied ?? null,
    economie: eigen?.economie ?? null,
    kansen: eigen?.kansen ?? prov.kansen ?? [],
    stappen: eigen?.stappen ?? prov.stappen ?? [],
    hefboom: prov.hefboom && eigen?.hefboom_sporen
      ? { ...prov.hefboom, sporen: eigen.hefboom_sporen } : prov.hefboom,
  };
}

/** Het gebiedsproces voor deze gemeente. Ontbreekt het provinciale deel, dan
 *  gooit dit OntbrekendeData, net als laadStikstof. */
export async function laadGebiedsproces(slug: string, bestand: string | null = 'gebiedsproces.json'): Promise<GebiedsprocesData> {
  // Het provinciale bestand komt uit het provincieprofiel (lib/provincie.ts);
  // null betekent dat de provincie nog geen uitwerking heeft. Dan alleen het
  // gemeentedeel, met een leeg provinciaal deel, en nooit het bestand van een
  // andere provincie.
  const [prov, eigen] = await Promise.all([
    bestand ? laadStikstof<GebiedsprocesProvinciaal>(bestand) : Promise.resolve(leegProvinciaal()),
    gemeentedeel<GebiedsprocesGemeente>('gebiedsproces', slug),
  ]);
  return { ...stelGebiedsprocesSamen(prov, eigen), provinciaal: !!bestand };
}

/** Een provinciaal deel zonder inhoud, voor een provincie zonder uitwerking. */
export function leegProvinciaal(): GebiedsprocesProvinciaal {
  return {
    metadata: { gegenereerd_op: vandaagAmsterdam(), bron: '', toelichting: '', let_op: '' },
    waarom: '', wat: '', kansen: [], regelingen: [], regelingen_let_op: '',
    sociaal: [], sociaal_bron: '', sociaal_let_op: '', juridisch: [], juridisch_bron: '',
    stappen: [], stappen_let_op: '', hefboom: null, meetlat_let_op: '',
  } as unknown as GebiedsprocesProvinciaal;
}

/** De tijdlijn met de gevolgen voor deze gemeente waar die er zijn. Puur. */
export function stelBeleidSamen(prov: BeleidData, eigen: BeleidGemeente | null): BeleidData {
  const gevolg = eigen?.gevolg_gemeente ?? {};
  return { ...prov, items: (prov.items ?? []).map((i) =>
    (gevolg[i.id] ? { ...i, gevolg_gemeente: gevolg[i.id] } : i)) };
}

/** De stikstoftijdlijn voor deze gemeente. */
export async function laadStikstofBeleid(slug: string, bestand = 'beleid.json'): Promise<BeleidData> {
  const [prov, eigen] = await Promise.all([
    // Het beleidsbestand van de eigen provincie (lib/provincie.ts).
    laadStikstof<BeleidData>(bestand),
    gemeentedeel<BeleidGemeente>('beleid', slug),
  ]);
  return stelBeleidSamen(prov, eigen);
}

// ── Rekenkern ─────────────────────────────────────────────────────────────

/** Overschrijding van de kritische depositiewaarde, in mol N/ha/jaar.
 *  Negatief betekent: onder de KDW. */
export function overschrijding(depositie: number, kdw: number): number {
  return depositie - kdw;
}

/** Indeling van een overschrijding in vier klassen, als percentage van de
 *  KDW zelf — 500 mol boven een KDW van 400 weegt zwaarder dan 500 mol boven
 *  een KDW van 2.400.
 *
 *  LET OP: dit is een presentatiekeuze van dit dashboard, géén wettelijke of
 *  ecologische indeling. De pagina zegt dat er expliciet bij; wie de klassen
 *  verschuift moet die tekst meeverschuiven. */
export type Klasse = 'onder' | 'licht' | 'matig' | 'sterk' | 'onbekend';

export function klasse(depositie: number | null | undefined, kdw: number | null | undefined): Klasse {
  if (depositie == null || kdw == null || !Number.isFinite(depositie) || !Number.isFinite(kdw) || kdw <= 0) {
    return 'onbekend';
  }
  const pct = (depositie - kdw) / kdw;
  if (pct <= 0) return 'onder';
  if (pct <= 0.25) return 'licht';
  if (pct <= 0.5) return 'matig';
  return 'sterk';
}

export const KLASSE_LABEL: Record<Klasse, string> = {
  onder: 'Onder de KDW',
  licht: 'Tot 25% boven de KDW',
  matig: '25–50% boven de KDW',
  sterk: 'Meer dan 50% boven de KDW',
  onbekend: 'Onbekend',
};

/** Deelt een reeks op in aaneengesloten stukken van dezelfde modelversie.
 *
 *  Dit is de belangrijkste regel van deze module. RIVM actualiseert AERIUS
 *  jaarlijks; een nieuwe versie rekent óók de historie opnieuw door, en het
 *  verschil tussen twee versies is een modelwijziging, geen verandering in de
 *  werkelijkheid. Een doorgetrokken lijn over een versiewissel suggereert een
 *  daling of stijging die er niet is — precies de fout die in raadsdebatten
 *  wordt gemaakt. De grafiek tekent daarom per segment een eigen lijn. */
export function reeksSegmenten(reeks: Reekspunt[]): Reekspunt[][] {
  // Groeperen op versie, niet knippen op versie-wissels in één gesorteerde
  // rij. Dat laatste werkte toen versies elkaar opvolgden (M24 → M25), maar
  // sinds meerdere producten hetzelfde jaar dekken raakt de rij vervlochten
  // — 2020/s20 · 2023/M25 · 2023/s20 — en dan werd een historische reeks in
  // losse punten geknipt die nooit een lijn vormden, met een dubbele
  // legenda-ingang erbij. Eén versie ís één product en hoort één lijn te
  // zijn; dat belooft het bijschrift van de grafiek ook. Voor opeenvolgende
  // versies is de uitkomst identiek aan de oude. De volgorde van de
  // segmenten volgt de eerste verschijning per versie, zodat kleuren stabiel
  // blijven als er een reeks bijkomt.
  const gesorteerd = [...reeks].sort((a, b) => a.jaar - b.jaar);
  const groepen = new Map<string | undefined, Reekspunt[]>();
  for (const punt of gesorteerd) {
    groepen.set(punt.versie, [...(groepen.get(punt.versie) ?? []), punt]);
  }
  return [...groepen.values()];
}

/** Bevat deze reeks meer dan één modelversie? Zo ja, dan mag er geen
 *  verschil over de hele reeks gepresenteerd worden. */
export function mengtVersies(reeks: Reekspunt[]): boolean {
  return new Set(reeks.map((p) => p.versie)).size > 1;
}

export interface Trend {
  vanJaar: number;
  totJaar: number;
  verschil: number;
  pct: number;
  versie: string;
}

/** Het verschil tussen het eerste en het laatste punt van de langste reeks
 *  binnen één modelversie. Levert null als er geen twee vergelijkbare punten
 *  zijn — liever geen trend dan een trend over een modelbreuk.
 *
 *  Prognosepunten (zichtjaren) tellen niet mee: een berekend 2035 naast een
 *  gerealiseerd 2019 is geen ontwikkeling maar een beleidsaanname. */
export function trend(reeks: Reekspunt[]): Trend | null {
  const segmenten = reeksSegmenten(reeks.filter((p) => !p.prognose));
  const langste = segmenten.reduce<Reekspunt[] | null>(
    (beste, s) => (s.length > (beste?.length ?? 0) ? s : beste), null);
  if (!langste || langste.length < 2) return null;
  const van = langste[0];
  const tot = langste.at(-1)!;
  return {
    vanJaar: van.jaar,
    totJaar: tot.jaar,
    verschil: tot.waarde - van.waarde,
    pct: van.waarde === 0 ? 0 : (tot.waarde - van.waarde) / van.waarde,
    versie: van.versie,
  };
}

/** Aandelen uit een verzameling absolute bijdragen, aflopend gesorteerd.
 *  De noemer is de som en niet een aangeleverd totaal, zodat de percentages
 *  altijd op 100 uitkomen. Wordt gebruikt voor de verdeling van de
 *  buitenlandse bijdrage over landen én over sectoren. */
export function herkomstAandelen(
  herkomst: Record<string, number> | undefined,
): Array<{ sector: string; waarde: number; aandeel: number }> {
  if (!herkomst) return [];
  const totaal = Object.values(herkomst).reduce((s, v) => s + v, 0);
  return Object.entries(herkomst)
    .map(([sector, waarde]) => ({ sector, waarde, aandeel: totaal === 0 ? 0 : waarde / totaal }))
    .sort((a, b) => b.waarde - a.waarde);
}

// ── Opmaak ────────────────────────────────────────────────────────────────

export const molFormatter = new Intl.NumberFormat('nl-NL', { maximumFractionDigits: 0 });

/** Depositie in mol N/ha/jaar. Bewust zonder decimalen: de modelonzekerheid
 *  is vele malen groter dan een tiende mol, dus decimalen suggereren een
 *  precisie die er niet is. */
export const mol = (v: number | null | undefined) =>
  v == null || !Number.isFinite(v) ? '–' : molFormatter.format(v);

/** Zelfde eenheid, maar voor kleine bijdragen. mol() rondt op hele mol af,
 *  want bij een depositie van 1.500 is een tiende betekenisloos. Bij een
 *  buitenlandse bijdrage van een paar mol is dat juist niet zo: daar maakt
 *  afronden van 0,4 een 0, en dus van "weinig" een "niets". Onder de honderd
 *  dus één decimaal, daarboven weer heel. */
export const molFijn = (v: number | null | undefined) =>
  v == null || !Number.isFinite(v)
    ? '–'
    : Math.abs(v) < 100
      ? v.toLocaleString('nl-NL', { maximumFractionDigits: 1 })
      : molFormatter.format(v);

/** Ruimte in een stikstofbank, mol N/ha/jaar.
 *
 *  Weer een andere schaal, en dus een derde opmaak. Bankruimte is klein: de
 *  mediaan over alle gebieden is 0,64 en 64% van de waarden ligt onder 1
 *  mol. Met mol() wordt dat allemaal "0" en met molFijn() (één decimaal
 *  onder de honderd) wordt 0,04 nog steeds "0,0". Onder de tien dus twee
 *  decimalen — de bron publiceert zelf op honderdsten, dus dat is precies
 *  genoeg en geen schijnprecisie. Daarboven mag het grover: het verschil
 *  tussen 157,41 en 157 doet er niet toe. */
export const molRuimte = (v: number | null | undefined) =>
  v == null || !Number.isFinite(v)
    ? '–'
    : Math.abs(v) < 10
      ? v.toLocaleString('nl-NL', { maximumFractionDigits: 2 })
      : molFijn(v);

export const pct = (v: number | null | undefined, decimalen = 0) =>
  v == null || !Number.isFinite(v)
    ? '–'
    : `${(v * 100).toLocaleString('nl-NL', { maximumFractionDigits: decimalen })}%`;

export const pctVerschil = (v: number | null | undefined, decimalen = 0) =>
  v == null || !Number.isFinite(v) ? '–' : (v > 0 ? '+' : '') + pct(v, decimalen);

// ── Geometrie ─────────────────────────────────────────────────────────────

type Ring = number[][];

function inRing(x: number, y: number, ring: Ring): boolean {
  let binnen = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) binnen = !binnen;
  }
  return binnen;
}

/** Ligt punt (lon, lat) in een GeoJSON-(Multi)Polygon? Gaten tellen mee. Zelfde
 *  regel als in_vlak() in scripts/fetch_landbouw_percelen.py, zodat de kaart
 *  en de hectares van de pijplijn hetzelfde zeggen. */
export function puntInGeometrie(
  lon: number, lat: number,
  geom: { type: string; coordinates: unknown } | null | undefined,
): boolean {
  if (!geom) return false;
  const polys = (geom.type === 'Polygon' ? [geom.coordinates]
    : geom.type === 'MultiPolygon' ? geom.coordinates : []) as Ring[][];
  return polys.some((p) => p.length > 0 && inRing(lon, lat, p[0])
    && !p.slice(1).some((gat) => inRing(lon, lat, gat)));
}


/** De bronnenlijst onderaan een pagina van Landelijk gebied, met de bronnen
 *  van de eigen provincie. De pagina's noemden vast de Utrechtse kaarten
 *  (uplg_kaarten, natuurbeheerplan), ook bij Kaag en Braassem. De gemeentebestanden zeggen zelf welke bron ze gebruiken
 *  (metadata.bron_sleutel in uplg/ en natuur/<slug>.json); zonder die sleutel
 *  is het Utrecht, zoals de bestanden van voor Kaag en Braassem.
 *  Puur, zie stikstof.test.ts. */
export function bronnenVoorProvincie(
  sleutels: string[], bron: { uplg?: string | null; natuur?: string | null },
): string[] {
  const uplg = bron.uplg ?? 'uplg_kaarten';
  const natuur = bron.natuur ?? 'natuurbeheerplan';
  const utrecht = uplg === 'uplg_kaarten';
  return [...new Set(sleutels.flatMap((s) => {
    if (s === 'uplg_kaarten') return [uplg];
    if (s === 'natuurbeheerplan') return [natuur];
    // De groenblauwe dooradering per ULG-deelgebied is een Utrechtse kaart.
    if (s === 'gbda_provincie') return natuur === 'natuurbeheerplan' ? [s] : [];
    if (s === 'kansgebieden_analyse') return [utrecht ? s : 'kansgebieden_analyse_zh'];
    return [s];
  }))];
}
