// De gedeelde kern onder de open-datasecties van het dashboard: het
// duidingscontract, het bronregister, de begrippenlijst, de beleidstijdlijn
// en de loader.
//
// Waarom dit apart staat van stikstof.ts: die regels zijn geschreven voor de
// sectie Landelijk gebied, maar ze gaan helemaal niet over stikstof. Ze gaan
// over cijfers die niet uit één vastgestelde gemeentelijke bron komen maar
// uit een rijkspublicatie, en waarbij het bestuurlijk debat vrijwel altijd
// misgaat op de herkomst van een getal en niet op het getal zelf. Dat geldt
// voor depositie net zo goed als voor een taakstelling huisvesting.
//
// Dus: élk cijfer draagt hier zijn eigen verantwoording mee (zie Duiding),
// élke verwijzing komt uit op een sleutel in het bronregister van zijn eigen
// map, en een bestand dat de pijplijn nog niet heeft opgeleverd levert een
// eigen fouttype op zodat de pagina "nog geen gegevens" kan tonen in plaats
// van "er ging iets mis".

import { padVoor } from './landelijk.ts';
/** De mappen onder data/ die dit contract volgen. Bewust een gesloten lijst:
 *  de loader zet er een pad mee samen, en een tikfout hoort een compilerfout
 *  te zijn en geen 404 in de browser. */
export type DataMap = 'stikstof' | 'opvang' | 'iv3' | 'jeugd' | 'sociaal' | 'landelijk' | 'buurten';

// ── Het duidingscontract ──────────────────────────────────────────────────

/** De verantwoording bij één cijfer. Zonder dit blok komt een cijfer niet in
 *  beeld; de validators laten de toets falen op een cijfer zonder duiding. */
export interface Duiding {
  /** Wat meet dit cijfer, in één zin, zonder jargon. */
  wat: string;
  /** Gemeten, gemodelleerd of geteld — en waarmee. Het verschil tussen een
   *  meetpunt en een modeluitkomst is voor de lezer wezenlijk. */
  hoe: string;
  /** ISO-datum of jaartal waar het cijfer over gaat (niet: wanneer opgehaald). */
  peildatum: string;
  /** Sleutel in bronnen.json. */
  bron: string;
  eenheid: string;
  /** Wat je er níet uit mag concluderen. */
  let_op?: string;
  /** Bandbreedte rond een gemodelleerde waarde, in dezelfde eenheid. */
  onzekerheid?: { onder: number; boven: number };
}

export interface Cijfer {
  waarde: number;
  duiding: Duiding;
}

// ── Bronnen en begrippen ──────────────────────────────────────────────────

export interface Bron {
  sleutel: string;
  naam: string;
  instantie: string;
  url: string;
  /** Hoe de data binnenkomt: wfs, odata, download of handmatig. */
  wijze: 'wfs' | 'odata' | 'download' | 'handmatig';
  licentie: string;
  /** Wanneer de bronhouder de dataset voor het laatst bijwerkte. */
  bijgewerkt?: string;
  toelichting?: string;
}

export interface Begrip {
  term: string;
  uitleg: string;
  let_op?: string;
  bron?: string;
}

export interface Bronnen {
  metadata: Metadata;
  bronnen: Bron[];
}

export interface Begrippen {
  metadata: Metadata;
  begrippen: Record<string, Begrip>;
}

export interface Metadata {
  gegenereerd_op: string;
  bron: string;
  toelichting: string;
  let_op?: string;
}

// ── Beleid ────────────────────────────────────────────────────────────────

/** Een gedateerd beleidsfeit. `status` is niet decoratief: het scheidt wat
 *  vaststaat van wat is aangekondigd of nog in onderhandeling is. Een
 *  dashboard dat dat onderscheid laat vallen, produceert onjuiste
 *  besluitvorming. */
export interface BeleidItem {
  id: string;
  datum: string;
  titel: string;
  spoor: 'rijk' | 'provincie' | 'europa' | 'rechter';
  status: 'vastgesteld' | 'voorgenomen' | 'in_onderhandeling' | 'vervallen';
  /** Voor welke gemeenten dit item geldt: slugs, of '*' voor alle. Verplicht
   *  in data/opvang/beleid.json (zie beleidVoor in opvang.ts): een besluit over
   *  één gemeente mag niet bij een andere opduiken. De stikstoftijdlijn kent
   *  het veld niet; die scheidt het gemeentedeel in een eigen bestand. */
  gemeenten?: string[];
  samenvatting: string;
  /** Wat dit concreet betekent voor een gemeente. */
  gevolg_gemeente?: string;
  /** Harde, narekenbare doelen die uit dit item volgen. */
  doelen?: Array<{ omschrijving: string; waarde?: string; jaar?: number }>;
  bron: string;
  url?: string;
  /** Waarop deze samenvatting is gebaseerd. 'samenvatting' betekent: op
   *  tweedehands berichtgeving, nog niet tegen de brontekst gelegd. De pagina
   *  markeert die items zichtbaar — een beleidsdashboard dat het verschil
   *  tussen "gelezen" en "gehoord" verdoezelt, is niet te vertrouwen. */
  controle: 'brontekst' | 'samenvatting';
}

export interface BeleidData {
  metadata: Metadata;
  items: BeleidItem[];
  /** Rolverdeling rijk/provincie/waterschap/gemeente. */
  rollen?: Array<{ partij: string; rol: string; toelichting: string }>;
  /** Middelen die richting het gebied lopen. */
  middelen?: Array<{ regeling: string; bedrag_mln?: number; periode?: string;
    ontvanger: string; status: BeleidItem['status']; bron: string; toelichting?: string }>;
  /** Uitleg in gewone taal: vraag en antwoord, elk met een bron. */
  uitleg?: { kop: string; inleiding?: string; vragen: Array<{ vraag: string; antwoord: string; bron?: string }> };
}

// ── Landbouwkaart ─────────────────────────────────────────────────────────

/** Een doel of regel, met de soort grond en het type bedrijf dat het raakt.
 *  `grond` leeg betekent: het raakt het bedrijf (de stal), niet de grond. */
export interface Doel {
  id: string;
  spoor: BeleidItem['spoor'];
  wat: string;
  waarde?: string | null;
  jaar?: number | null;
  niveau: 'sector' | 'bedrijf' | 'gebied';
  grond: string[];
  bedrijven: string[];
  status: BeleidItem['status'];
  uitleg?: string;
  bron: string;
  /** Het beleidsitem in beleid.json waar dit doel uit komt. */
  beleid?: string;
  /** Alleen binnen deze UPLG-kaartlaag (sleutel uit uplg/<gemeente>.json). */
  kaartlaag?: string;
  /** Pagina('s) in het bronstuk. */
  vindplaats?: string;
  /** Thema's waarop het doel ook getoond wordt, bijv. ['natuur'] op Natuurdoelen. */
  thema?: string[];
  controle: BeleidItem['controle'];
}

export interface DoelenData {
  metadata: Metadata;
  bedrijfstypen: Record<string, string>;
  doelen: Doel[];
}

/** Eén UPLG-kaartlaag rond een gemeente, met de landbouwgrond erin. */
export interface UplgLaag {
  laag: string;
  groep: 'natuur' | 'stikstof' | 'water' | 'gebied';
  label: string;
  uitleg: string;
  laagnummer: number;
  features: number;
  raakt_landbouwgrond: boolean;
  ha_landbouw: number;
  aandeel_landbouw: number;
  onderverdelingen: Array<{ onderverdeling: string | null; ha_landbouw: number }>;
}

export interface UplgData {
  metadata: Metadata & { gemeente: string; dienst: string; viewer: string;
    /** Sinds de Zuid-Hollandse kaarten: provincie, programma (UPLG, ZH-PLG)
     *  en de sleutel in bronnen.json. Ontbreekt in oudere bestanden. */
    provincie?: string; programma?: string; bron_sleutel?: string };
  landbouwgrond_ha: number;
  lagen: UplgLaag[];
}

/** Natuurdoelen rond een gemeente (data/stikstof/natuur/<gemeente>.json). */
export interface NatuurData {
  metadata: Metadata & { gemeente: string; dienst: string; provincie?: string; bron_sleutel?: string;
    /** Wat de provinciale bron niet heeft, met de reden (Zuid-Holland). */
    niet_in_bron?: Record<string, string> };
  beheertypen: Array<{ code: string; naam: string | null; huidig_ha: number; ambitie_ha: number; verschil_ha: number }>;
  totaal: { huidig_ha: number; ambitie_ha: number };
  prioriteiten: Record<string, Record<string, string[]>>;
  leefgebieden: Array<{ soort: string; ha: number }>;
  zoekgebied_bos_ha: number | null;
  anlb_gebieden: string[];
  groenblauwe_dooradering: { gemeente_pct: number | null; gemeente_groen_pct: number | null; gemeente_blauw_pct: number | null };
  natura2000: Array<{ naam: string; bescherming: string | null; afstand_km: number }>;
}

/** Kansrijke gebieden: de vier gebiedstypen uit de brief van Van Essen, met de
 *  landbouwgrond erin (data/stikstof/kansgebieden/, voor elke gemeente). */
export type KansType = 'natura2000' | 'beekdal' | 'grondwater' | 'veenweide';
export interface Kansgebied {
  id: string; naam: string; type: KansType;
  /** Breedte van de zone; bij een beek aan weerszijden. */
  zone_m?: number;
  /** Alleen bij een beek: noemt de brief deze breedte zelf? Anders volgt een eigen uitwerking. */
  vaste_zone?: boolean;
  /** Hectares in de eigen gemeente. */
  landbouw_ha: number; grasland_ha: number; bouwland_ha: number;
  /** Daarvan ook in een ander gebiedstype. */
  gestapeld_ha: number;
  samen_met: Array<{ type: KansType; ha: number }>;
  gemeenten: Array<{ slug: string; naam: string; ha: number }>;
}
export interface KansgebiedenData {
  metadata: Metadata & { gemeente: string; peiljaar_brp: number };
  methode: { typen: Record<KansType, string>; beek_m: number };
  /** Alle landbouwgrond in de gemeente, en het deel in minstens één of in meer gebiedstypen. */
  landbouw_ha: number; in_opgave_ha: number; gestapeld_ha: number;
  per_type_ha: Record<KansType, number>;
  gebieden: Kansgebied[];
  /** De gemeente en haar buren; alleen bij gemeenten met verwerkte jaarstukken. */
  regio?: Array<{ slug: string; naam: string }>;
}

/** Het landschap van één gemeente in het UPLG (alleen in het gemeentedeel). */
export interface GebiedsprocesGebied {
  focus: string; focus_bron: string; focus_vindplaats?: string; toelichting: string; toelichting_bron?: string;
}
/** Wat de maatregelen een gemiddeld bedrijf in het landschap van één gemeente
 *  kosten (alleen in het gemeentedeel: de WUR rekent per landschap). */
export interface GebiedsprocesEconomie {
  titel: string;
  referentie: { bedrijven: number; koeien_per_bedrijf: number; ha_per_bedrijf: number; koeien_per_ha: number };
  kosten: Array<{ maatregel: string; euro_per_jaar: number; van_toepassing: boolean; noot?: string }>;
  kanttekeningen: string[];
  bron: string;
  vindplaats?: string;
}
type Kans = { laag: string; titel: string; wat: string; wie: string; bron?: string; vindplaats?: string };
type Stap = { stap: string; wat: string; wie: string };
type Spoor = { titel: string; tekst: string; bron?: string; vindplaats?: string };

/** Het gemeentedeel van het gebiedsproces (data/stikstof/gebiedsproces/<slug>.json).
 *  Elk veld dat hier staat, vervangt op de pagina het provinciale; gebied en
 *  economie bestaan alleen hier. */
export interface GebiedsprocesGemeente {
  metadata: Metadata & { gemeente: string };
  gebied?: GebiedsprocesGebied;
  economie?: GebiedsprocesEconomie;
  kansen?: Kans[];
  stappen?: Stap[];
  hefboom_sporen?: Spoor[];
}

/** Het gebiedsproces zoals de pagina het toont: het provinciale deel
 *  (data/stikstof/gebiedsproces.json), met het gemeentedeel eroverheen als die
 *  gemeente er een heeft. Zonder gemeentedeel zijn gebied en economie leeg en
 *  is `eigen` false: dan toont de pagina daar 'Nog geen gegevens' in plaats van
 *  de uitwerking van een andere gemeente. */
export interface GebiedsprocesData {
  /** false als de provincie van deze gemeente nog geen provinciaal verhaal
   *  heeft (data/stikstof/provincies.json): dan zijn waarom, wat, regelingen,
   *  kanttekeningen en hefboom leeg, en toont de pagina die delen niet. */
  provinciaal?: boolean;
  metadata: Metadata;
  /** Heeft deze gemeente een eigen deel? Alleen dan zegt een gebiedsbeeld
   *  'Samengesteld door de gemeente …'. */
  eigen: boolean;
  waarom: string;
  wat: string;
  gebied: GebiedsprocesGebied | null;
  kansen: Kans[];
  economie: GebiedsprocesEconomie | null;
  regelingen: Array<{ naam: string; voor: string; wat: string; bedrag: string | null; bron: string; vindplaats?: string }>;
  regelingen_let_op?: string;
  sociaal: Array<{ punt: string; vindplaats?: string }>;
  sociaal_bron: string;
  sociaal_let_op?: string;
  juridisch: Array<{ punt: string; vindplaats?: string }>;
  juridisch_bron: string;
  stappen: Stap[];
  stappen_let_op: string;
  /** Wat een gebiedsproces wel en niet losmaakt voor stikstof. */
  hefboom?: { kop: string; inleiding: string; conclusie: string; woningbouw_link?: string; sporen: Spoor[] };
  meetlat_let_op?: string;
}

/** Het provinciale deel zoals het op schijf staat: zonder gebied, economie en
 *  de vlag `eigen`, die pas bij het samenstellen ontstaan. */
export type GebiedsprocesProvinciaal = Omit<GebiedsprocesData, 'eigen' | 'gebied' | 'economie'>;

/** Het gemeentedeel van de stikstoftijdlijn (data/stikstof/beleid/<slug>.json):
 *  per item-id wat het voor deze gemeente betekent. */
export interface BeleidGemeente {
  metadata: Metadata & { gemeente: string };
  gevolg_gemeente: Record<string, string>;
}

/** Manifest van de achtergrondstukken (data/stikstof/stukken/). */
export interface StukkenManifest {
  schema: string;
  /** Het programma waar de stukken bij horen (bijv. 'Utrechts Programma
   *  Landelijk Gebied'); de pagina toont ze alleen bij dat programma. */
  onderwerp?: string;
  bijgewerkt: string;
  documenten: Array<{ slug: string; titel: string; soort: string | null; datum: string | null;
    paginas: number; bron_sleutel?: string }>;
}

/** Samenvatting van de percelen van één gemeente, plus de buurtlaag. */
export interface PercelenData {
  metadata: Metadata & { gemeente: string; peiljaar_brp: number; peiljaar_buurten: number; status_brp?: string[] };
  totaal_ha: number;
  percelen: number;
  percelen_op_kaart: number;
  categorieen: Array<{ categorie: string; ha: number; aandeel: number }>;
  gewassen: Array<{ gewas: string; gewascode: number | null; categorie: string; percelen: number; ha: number }>;
  /** GeoJSON; eigen minimaal type, omdat dit bestand ook onder node --test
   *  draait en daar geen GeoJSON-namespace bestaat. */
  buurten: { type: 'FeatureCollection'; features: Array<{ type: 'Feature'; geometry: unknown;
    properties: { buurtcode: string; buurtnaam: string; bedrijven_landbouw: number | null;
      land_ha: number | null; per_100ha: number | null } }> };
}

// ── Loader ────────────────────────────────────────────────────────────────

// Eén cache per bestand, gedeeld door alle pagina's. Zelfde afspraak als
// lib/uwv.ts: een mislukte belofte wordt niet bewaard, anders blijft een
// tijdelijke fout de rest van de sessie hangen.
const cache = new Map<string, Promise<unknown>>();

/** Haalt één databestand uit data/<map>/ op. `bestand` is de naam zonder
 *  pad, bijvoorbeeld 'depositie.json'. */
export function laadOpenData<T>(map: DataMap, bestand: string): Promise<T> {
  const sleutel = padVoor(map, bestand);
  if (!cache.has(sleutel)) {
    const belofte = (async () => {
      const r = await fetch(`/data/${sleutel}`, { cache: 'no-cache' });
      // 404 is hier de normale toestand zolang de pijplijn nog niet gedraaid
      // heeft; de pagina toont dan een terugvalkaart in plaats van een fout.
      if (r.status === 404) throw new OntbrekendeData(bestand, map);
      if (!r.ok) throw new Error(`${bestand} kon niet worden geladen (${r.status})`);
      return r.json() as Promise<T>;
    })();
    cache.set(sleutel, belofte);
    belofte.catch(() => cache.delete(sleutel));
  }
  return cache.get(sleutel)! as Promise<T>;
}

/** De pijplijn heeft dit bestand nog niet opgeleverd. Bewust een eigen type,
 *  zodat een pagina "nog geen gegevens" kan tonen in plaats van "fout". */
export class OntbrekendeData extends Error {
  // Geen parameter-property (`constructor(public bestand)`): node --test
  // strípt types en voert TypeScript niet uit, en parameter-properties zijn
  // syntax die daarbij hoort. Toewijzen in de body werkt overal.
  bestand: string;
  map: DataMap;
  constructor(bestand: string, map: DataMap = 'stikstof') {
    super(`data/${map}/${bestand} is er nog niet`);
    this.name = 'OntbrekendeData';
    this.bestand = bestand;
    this.map = map;
  }
}

/** Alleen voor toetsen: de modulecache legen tussen gevallen. */
export function _wisCache() { cache.clear(); }
