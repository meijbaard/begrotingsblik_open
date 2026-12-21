// De gedeelde kern van de sectie Opvang & nieuwkomers: de datacontracten, de
// loaders en de rekenregels achter huisvesting, asielopvang, Oekraïense
// ontheemden en de regelingen.
//
// DRIE POPULATIES, DRIE BESTANDEN — LEES DIT EERST
//
// Er zijn drie groepen mensen die in het debat één woord dragen en die
// bestuurlijk en juridisch niets met elkaar te maken hebben:
//
//   1. Vergunninghouders krijgen een WONING. Het rijk verdeelt die opgave per
//      halfjaar naar inwonertal (huisvesting.json).
//   2. Asielzoekers hebben een OPVANGPLEK nodig. De Spreidingswet verdeelt die
//      opgave over provincies en indicatief over gemeenten (spreidingswet.json).
//   3. Oekraïense ontheemden vallen onder de Richtlijn Tijdelijke Bescherming
//      en doorlopen geen asielprocedure (oekraine.json).
//
// Woudenberg heeft op 1 juli 2026 een taakstelling van 12 personen, een
// indicatieve opgave van 88 opvangplaatsen en 241 ingeschreven Oekraïners.
// "341 nieuwkomers" is geen getal dat bestaat: het telt een persoon bij een
// bed op. Daarom staat er in dit bestand GEEN enkele functie die getallen uit
// twee van deze contracten optelt, aftrekt of tot een verhouding maakt, en
// hoort er ook nooit een te komen. scripts/valideer_opvang.mjs weigert al een
// veldNAAM die over de bestandsgrens heen wijst.
//
// Voor het duidingscontract, het bronregister en de loader: zie
// lib/opendata.ts. Die regels gelden voor elke open-datasectie.
//
// De extensie in de import hoort erbij: node --test leest TypeScript
// rechtstreeks en lost een extensieloos pad niet op (Vite doet dat wel).
import { laadOpenData } from './opendata.ts';

export type {
  Duiding, Cijfer, Bron, Begrip, Begrippen, Bronnen, Metadata,
  BeleidItem, BeleidData, DataMap,
} from './opendata.ts';
export { OntbrekendeData } from './opendata.ts';

import type { Duiding, Metadata, BeleidData } from './opendata.ts';

/** Een cijferkolom met haar verantwoording. De metadata van elk databestand
 *  in deze sectie beschrijft zo elke kolom die een pagina toont; de validator
 *  laat de toets falen op een kolom zonder beschrijving. */
export interface Veld {
  label: string;
  duiding: Duiding;
}

type Velden = Record<string, Veld>;

// ── Huisvesting vergunninghouders ─────────────────────────────────────────

/**
 * Eén regel uit het maandelijkse overzicht van BZK, voor één gemeente of voor
 * de provincie als geheel.
 *
 * TEKENAFSPRAAK. De bron zet in de kolom "achter/voor" de opgave min de
 * realisatie: een achterstand is daar positief en een voorsprong negatief.
 * Dat leest op een dashboardkaart precies omgekeerd. Hier is `saldo` daarom
 * realisatie min opgave — positief betekent voorsprong — en zijn
 * `achterstand` en `voorsprong` niet-negatieve tellingen.
 *
 * LET OP BIJ DE PROVINCIEREGEL. Voor een gemeente geldt
 * achterstand = max(0, −saldo) en voorsprong = max(0, saldo), en is er dus
 * precies één van de twee gevuld. Bij de provincieregel zijn het SOMMEN over
 * haar gemeenten en zijn ze allebei gevuld: Utrecht heeft op 1 juli 2026 een
 * achterstand van 707 en een voorsprong van 70 bij een saldo van −637. Uit
 * het saldo van de provincie zijn die twee getallen dus niet af te leiden.
 */
export interface HuisvestingRij {
  naam?: string;
  /** De provincie van de gemeente, zoals het overzicht haar indeelt. Alleen
   *  in peilingen met `provincies`; de oudere vorm had één provincie. */
  provincie?: string;
  /** De stand van het vorige halfjaar, zoals de bron die meegeeft. */
  vorige: { stand_begin: number; taakstelling: number; realisatie: number };
  /** Achterstand of voorsprong waarmee dit halfjaar begon. Negatief betekent
   *  dat de gemeente met een voorsprong begon. */
  stand_begin: number;
  /** De opgave voor dit halfjaar, verdeeld naar inwonertal. */
  taakstelling: number;
  /** Bijstellingen van het rijk op de lopende taakstelling. */
  correcties: number;
  /** stand_begin + taakstelling + correcties. Kan negatief zijn: dan is de
   *  voorsprong groter dan de nieuwe opgave. */
  taakstelling_incl: number;
  /** Maandsleutel ('2026-03') naar het aantal in die maand gehuisveste personen. */
  realisatie_maand: Record<string, number>;
  realisatie_tot_peildatum: number;
  /** realisatie_tot_peildatum − taakstelling_incl. Positief is voorsprong. */
  saldo: number;
  achterstand: number;
  voorsprong: number;
}

export interface Peiling {
  peildatum: string;
  periode: { label: string; maanden: string[] };
  publicatie: { titel: string; url: string; datum: string };
  /** De oude vorm: één provincie per bestand (metadata.provincie). */
  provincie?: HuisvestingRij;
  /** Per provincie haar totaalregel; elke gemeente draagt haar `provincie`. */
  provincies?: Record<string, HuisvestingRij>;
  gemeenten: Record<string, HuisvestingRij>;
}

/** De landelijke taakstelling per halfjaar, uit de Staatscourant.
 *
 *  `amv_capaciteit_nidos` staat náást de taakstelling en is er geen deel van:
 *  het is de landelijke capaciteitsbehoefte van Nidos voor alleenstaande
 *  minderjarigen in de kleinschalige opvang. Het is ook iets anders dan de
 *  amv-plaatsen uit de Spreidingswet, die wél een deel van een aantal zijn. */
export interface LandelijkeTaakstelling {
  periode: string;
  personen: number;
  amv_capaciteit_nidos?: number;
  bron: string;
  url?: string;
  status: string;
  bekendgemaakt?: string;
}

export interface HuisvestingData {
  schema: string;
  metadata: Metadata & { provincie?: string; provincies?: string[]; velden: Velden; herkomst?: string };
  landelijk: LandelijkeTaakstelling[];
  peilingen: Peiling[];
}

// ── Asielopvang: de Spreidingswet ─────────────────────────────────────────

export interface SpreidingGemeente {
  naam: string;
  /** Indicatief aantal opvangplaatsen. Geen personen, en geen verplichting:
   *  de werkelijke verdeling maken gemeenten aan de provinciale regietafel. */
  plaatsen: number;
  /** Deelverzameling van `plaatsen`, niet iets wat erbij komt. */
  waarvan_amv: number;
}

export interface SpreidingProvincie {
  naam: string;
  opgave: number;
  /** Plaatsen die op grond van een bestuursovereenkomst al beschikbaar zijn.
   *  Andere peildatum dan de opgave, en deels een verwachting. */
  al_beschikbaar: number;
  nog_benodigd: number;
}

export interface SpreidingData {
  schema: string;
  metadata: Metadata & { velden: Velden; herkomst?: string };
  landelijk: { opvangplaatsen: number; waarvan_amv: number; doeldatum: string };
  provincies: Record<string, SpreidingProvincie>;
  gemeenten: Record<string, SpreidingGemeente>;
  /** De capaciteitsraming zelf. `status` is niet decoratief: 'indicatief'
   *  betekent dat deze aantallen een gespreksinzet zijn. Of er voor een
   *  gemeente al een vastgestelde opgave is, staat in `verdeelbesluiten`. */
  besluit: { titel: string; datum: string; url: string; status: string };
  /** Per provincie (slug) het verdeelbesluit, zodra het is ingelezen. Een
   *  provincie zonder besluit houdt de indicatieve verdeling. */
  verdeelbesluiten?: Record<string, Verdeelbesluit>;
}

/** Waarom een gemeente niet meedeed bij het verdelen van de restopgave. */
export type Uitsluiting = 'indicatieve_verdeling' | 'historisch_asiel' | 'historisch_oekraine';

/** De vastgestelde opgave van één gemeente.
 *
 *  LET OP: hier telt `amv` ERBIJ. regulier + amv = totaal. In de indicatieve
 *  tabel (SpreidingGemeente) is `waarvan_amv` juist een deel van `plaatsen`.
 *  Vergelijk dus `totaal` met `plaatsen`, en nooit amv met amv als
 *  'verschil'. */
export interface VerdeelGemeente {
  naam: string;
  regulier: number;
  amv: number;
  totaal: number;
  uitgesloten?: Uitsluiting[];
  /** Kreeg (een deel van) de restopgave van de minister, voor deze soorten. */
  restopgave?: Array<'regulier' | 'amv'>;
}

export interface Verdeelbesluit {
  titel: string;
  nummer: string;
  datum: string;
  status: string;
  provincie: string;
  /** Uiterlijke datum om de plaatsen mogelijk te maken. */
  uiterlijk: string;
  url: string;
  opgave: { regulier: number; amv: number; totaal: number };
  uit_verslag: { regulier: number; amv: number };
  restopgave: { regulier: number; amv: number };
  uitgesloten: Record<Uitsluiting, string[]>;
  vervangt?: { datum: string; nummer: string };
  gemeenten: Record<string, VerdeelGemeente>;
}

/** Het verdeelbesluit waarin deze gemeente staat, met haar eigen regel; of
 *  null als haar provincie nog geen ingelezen besluit heeft. Gezocht op de
 *  gemeente zelf en niet op de provincie: zo hangt het niet af van een
 *  gemeente-naar-provincie-koppeling die kan ontbreken, en kan een gemeente
 *  nooit de regel van een andere krijgen. */
export function verdeelbesluitVoor(data: SpreidingData | null, slug: string):
  { besluit: Verdeelbesluit; eigen: VerdeelGemeente } | null {
  if (!slug) return null;
  for (const besluit of Object.values(data?.verdeelbesluiten ?? {})) {
    const eigen = besluit.gemeenten?.[slug];
    if (eigen) return { besluit, eigen };
  }
  return null;
}

/** Leesbare redenen van uitsluiting, zoals de toelichting bij het besluit ze
 *  geeft. Uitsluiting gaat alleen over de RESTOPGAVE: een uitgesloten gemeente
 *  houdt wat zij zelf aan de regietafel aanbood. */
export const UITSLUITING: Record<Uitsluiting, string> = {
  indicatieve_verdeling: 'bood aan de regietafel minstens haar indicatieve aantal aan',
  historisch_asiel: 'bood de afgelopen tien jaar gemiddeld meer asielopvang dan haar indicatieve aantal',
  historisch_oekraine: 'vangt sinds 2023 gemiddeld meer dan twee keer haar indicatieve aantal aan '
    + 'Oekraïense ontheemden op',
};

// ── Oekraïense ontheemden ─────────────────────────────────────────────────

/** De CBS-cijfers van één gebied. Alle drie de uitsplitsingen tellen op tot
 *  `totaal`; de validator rekent dat na. */
export interface OekraineCel {
  totaal: number;
  /** De zeven leeftijdsgroepen zoals het CBS ze publiceert. */
  leeftijd: Record<string, number>;
  /** 'overig' is geen synoniem voor gemeentelijke opvang: het bevat elk adres
   *  dat niet zelfstandig bewoond is en niet inwoning bij Oekraïners. */
  adresbewoning: { zelfstandig: number; inwonend: number; overig: number };
  huisvesting: { voorheen_onbewoond: number; voorheen_bewoond: number };
}

export interface OekraineGemeente extends OekraineCel {
  naam: string;
  gemeentecode: string;
  inwoners: number;
  per_1000: number;
}

export interface OekrainePeiling {
  peildatum: string;
  publicatie: { titel: string; url: string };
  nederland: OekraineCel & { inwoners: number; per_1000: number };
  gemeenten: Record<string, OekraineGemeente>;
}

/** Eén meting uit de landelijke reeks van Justitie en Veiligheid. Deze reeks
 *  gaat over OPVANGBEDDEN en bestaat alleen landelijk; hij hoort nooit naast
 *  een gemeentelijk inschrijvingscijfer te staan alsof het één maat is. */
export interface LandelijkPunt {
  datum: string;
  ingeschreven: number;
  bedden_in_gebruik: number;
  bedden_beschikbaar: number;
}

export interface OekraineData {
  schema: string;
  metadata: Metadata & { velden: Velden; klein: number; herkomst?: unknown };
  landelijk: LandelijkPunt[];
  peilingen: OekrainePeiling[];
}

// ── Loaders ───────────────────────────────────────────────────────────────

export function laadHuisvesting(): Promise<HuisvestingData> {
  return laadOpenData<HuisvestingData>('opvang', 'huisvesting.json');
}

export function laadSpreiding(): Promise<SpreidingData> {
  return laadOpenData<SpreidingData>('opvang', 'spreidingswet.json');
}

export function laadOekraine(): Promise<OekraineData> {
  return laadOpenData<OekraineData>('opvang', 'oekraine.json');
}

/** De beleidstijdlijn van deze sectie, alleen met de items die voor deze
 *  gemeente gelden. Aparte loader en geen doorgeefluik van laadOpenData: dan
 *  staat op één plek welke bestanden deze sectie kent.
 *
 *  WAAROM DE SLUG HIER VERPLICHT IS
 *    Het bestand is gemeente-overstijgend, maar er staan ook besluiten in die
 *    over één gemeente gaan (het verdeelbesluit dat de opgave van Woudenberg
 *    op nul zette). Zonder filter zag elke gemeente dat onder haar eigen naam.
 *    Door het filter in de loader te zetten en niet in elke pagina, kan geen
 *    lezer het vergeten: wie de tijdlijn wil, moet zeggen voor wie. */
export async function laadOpvangBeleid(slug: string): Promise<BeleidData> {
  const algemeen = await laadOpenData<BeleidData>('opvang', 'beleid.json');
  if (!slug) return beleidVoor(algemeen, slug);
  // Besluiten die over één gemeente gaan staan in de map van die gemeente. Geen
  // bestand is gewoon: dan heeft zij geen eigen besluiten. Elke andere fout
  // moet zichtbaar zijn, anders ontbreekt een besluit zonder dat iemand het ziet.
  let eigen: BeleidData['items'] = [];
  const r = await fetch(`/data/gemeenten/${encodeURIComponent(slug)}/opvang_beleid.json`, { cache: 'no-cache' });
  if (r.ok) eigen = ((await r.json()) as Partial<BeleidData>).items ?? [];
  else if (r.status !== 404) throw new Error(`opvang_beleid.json van ${slug} laadt niet (${r.status})`);
  const samen = { ...algemeen, items: [...(algemeen.items ?? []), ...eigen] };
  samen.items.sort((a, b) => String(a.datum ?? '').localeCompare(String(b.datum ?? '')));
  return beleidVoor(samen, slug);
}

/** De tijdlijn met alleen de items voor deze gemeente: een item telt mee als
 *  zijn lijst `gemeenten` de slug noemt, of '*' (alle gemeenten). Een item
 *  zonder die lijst valt weg — dicht bij twijfel: een vergeten veld kost een
 *  regel op de pagina, geen besluit bij de verkeerde gemeente. Een lege slug
 *  (nog geen gemeente gekozen) geeft een lege tijdlijn, ook zonder de
 *  '*'-items: er is dan niemand voor wie de pagina spreekt.
 *
 *  Geeft een nieuw object terug; de gecachete data van de loader blijft
 *  ongemoeid, anders zou de eerste gemeente het filter van de tweede bepalen. */
export function beleidVoor(data: BeleidData, slug: string): BeleidData {
  const geldt = (i: { gemeenten?: string[] }) =>
    !!slug && Array.isArray(i.gemeenten) && (i.gemeenten.includes('*') || i.gemeenten.includes(slug));
  return { ...data, items: (data.items ?? []).filter(geldt) };
}

// ── Rekenkern ─────────────────────────────────────────────────────────────

/** De laatste peiling op datum. Bewust niet "de laatste in de array": de
 *  pijplijn sorteert wel, maar een handmatige toevoeging onderaan zou dan
 *  stilzwijgend de hele pagina van datum doen verschieten. */
export function laatstePeiling<T extends { peildatum: string }>(peilingen: T[] | undefined): T | null {
  if (!peilingen?.length) return null;
  return peilingen.reduce((a, b) => (b.peildatum > a.peildatum ? b : a));
}

/** De rij van één gemeente uit de laatste peiling, of null als die gemeente
 *  niet in de dataset zit. */
export function rijVoor(data: HuisvestingData | null, slug: string): HuisvestingRij | null {
  const p = laatstePeiling(data?.peilingen);
  return p?.gemeenten[slug] ?? null;
}

/** De provincieregel bij een gemeente: die van haar eigen provincie, of in de
 *  oude vorm (één provincie per bestand) de enige. */
export function provincieRegel(data: HuisvestingData | null, peiling: Peiling | null,
  rij: HuisvestingRij | null): { naam: string; rij: HuisvestingRij } | null {
  if (!peiling) return null;
  if (peiling.provincies) {
    const naam = rij?.provincie;
    return naam && peiling.provincies[naam] ? { naam, rij: peiling.provincies[naam] } : null;
  }
  return peiling.provincie ? { naam: data?.metadata.provincie ?? '', rij: peiling.provincie } : null;
}

/** Hoeveel gemeenten in het overzicht in dezelfde provincie liggen. */
export function gemeentenInProvincie(peiling: Peiling, naam: string): number {
  const alle = Object.values(peiling.gemeenten);
  return peiling.provincies ? alle.filter((g) => g.provincie === naam).length : alle.length;
}

/** De Oekraïnecijfers van één gemeente uit de laatste peiling, of null. */
export function celVoor(data: OekraineData | null, slug: string): OekraineGemeente | null {
  const p = laatstePeiling(data?.peilingen);
  return p?.gemeenten[slug] ?? null;
}

export type Oordeelkleur = 'pos' | 'mid' | 'neg' | 'grijs';

export interface Oordeel {
  kleur: Oordeelkleur;
  reden: string;
}

/** De absolute ondergrens waaronder een achterstand oranje blijft in plaats
 *  van rood. Eén huishouden is al vier tot zes personen, dus in een gemeente
 *  met een opgave van acht personen zegt een achterstand van twee niets over
 *  het beleid: dat is één woning die net niet vrijkwam. Een percentagegrens
 *  alleen zou zo'n gemeente rood maken en Amsterdam bij hetzelfde aantal
 *  groen laten. */
const ACHTERSTAND_KLEIN = 3;
/** Daarboven telt de verhouding: een achterstand tot een kwart van de opgave
 *  is een lopende zaak, meer dan een kwart is een signaal. */
const ACHTERSTAND_DEEL = 0.25;

/**
 * Het stoplicht bij de stand van de taakstelling.
 *
 * Bewust GEEN tempo-oordeel ("na vier van de zes maanden hoort tweederde
 * gerealiseerd te zijn"). Huisvesting komt in sprongen van hele huishoudens:
 * een gemeente met een opgave van twaalf personen haalt die met twee of drie
 * woningen, en of die in maart of in juni vrijkomen is geen beleidskeuze. Een
 * pro-rata-norm zou een aanname van dit dashboard zijn en geen cijfer uit de
 * bron, en hij zou juist de kleine gemeenten structureel rood zetten.
 */
export function huisvestingsOordeel(rij: HuisvestingRij): Oordeel {
  if (rij.taakstelling_incl <= 0) {
    return {
      kleur: 'grijs',
      reden: 'Geen opgave dit halfjaar: de voorsprong van het vorige halfjaar is '
        + 'groter dan de nieuwe taakstelling.',
    };
  }
  if (rij.saldo >= 0) {
    return {
      kleur: 'pos',
      reden: rij.saldo === 0
        ? 'De opgave is precies gehaald.'
        : `${rij.voorsprong} ${rij.voorsprong === 1 ? 'persoon' : 'personen'} meer `
          + 'gehuisvest dan de opgave; dat overschot gaat van het volgende halfjaar af.',
    };
  }
  const deel = rij.achterstand / rij.taakstelling_incl;
  if (rij.achterstand <= ACHTERSTAND_KLEIN || deel <= ACHTERSTAND_DEEL) {
    return {
      kleur: 'mid',
      reden: `${rij.achterstand} van de ${rij.taakstelling_incl} nog te gaan; `
        + 'dat is binnen wat één of twee woningen goedmaken.',
    };
  }
  return {
    kleur: 'neg',
    reden: `${rij.achterstand} van de ${rij.taakstelling_incl} nog te gaan, meer dan `
      + 'een kwart van de opgave.',
  };
}

/** Hoeveel procent van de opgave is gehaald. Null bij een opgave van nul of
 *  minder: een percentage van een niet-bestaande of negatieve opgave is geen
 *  getal dat iets beschrijft. */
export function realisatiePct(rij: HuisvestingRij): number | null {
  if (rij.taakstelling_incl <= 0) return null;
  return (rij.realisatie_tot_peildatum / rij.taakstelling_incl) * 100;
}

/** De maandrealisatie met het oplopende totaal erbij, voor de staafgrafiek
 *  met cumulatieve lijn. */
export function cumulatief(rij: HuisvestingRij): Array<{ maand: string; aantal: number; tot: number }> {
  let tot = 0;
  return Object.keys(rij.realisatie_maand).sort().map((maand) => {
    const aantal = rij.realisatie_maand[maand];
    tot += aantal;
    return { maand, aantal, tot };
  });
}

const GROEPEN: Array<{ label: string; leden: string[] }> = [
  { label: 'tot 18 jaar', leden: ['0 tot 4 jaar', '4 tot 12 jaar', '12 tot 18 jaar'] },
  { label: '18 tot 65 jaar', leden: ['18 tot 25 jaar', '25 tot 45 jaar', '45 tot 65 jaar'] },
  { label: '65 jaar en ouder', leden: ['65 jaar of ouder'] },
];

/** De zeven CBS-leeftijdsgroepen samengevoegd tot drie. Zeven groepen naast
 *  elkaar op een kaart zeggen minder dan drie: de vraag achter dit cijfer is
 *  hoeveel schoolgaande kinderen en hoeveel werkende leeftijd. De som blijft
 *  gelijk aan het totaal, en een groep die de bron niet levert wordt nul en
 *  verdwijnt niet. */
export function leeftijdsgroepen(cel: OekraineCel): Array<{ label: string; aantal: number }> {
  return GROEPEN.map(({ label, leden }) => ({
    label,
    aantal: leden.reduce((som, k) => som + (cel.leeftijd[k] ?? 0), 0),
  }));
}

/** Mag er een uitsplitsing van deze gemeente in beeld?
 *
 *  Onder de grens niet. Het CBS publiceert deze aantallen zelf zonder
 *  onderdrukking, maar een leeftijdsverdeling van acht mensen in één gemeente
 *  is een beschrijving van een gezin, en dat is niet wat een bestuurlijk
 *  dashboard met brede toegang hoort te tonen. Het totaal blijft wel staan. */
export function magUitsplitsen(cel: { totaal: number }, klein = 10): boolean {
  return cel.totaal >= klein;
}

/** Aantal per duizend inwoners, op één decimaal. Null als het inwonertal
 *  ontbreekt of nul is. */
export function perDuizend(aantal: number, inwoners: number): number | null {
  if (!inwoners || inwoners <= 0) return null;
  return Math.round((aantal / inwoners) * 1000 * 10) / 10;
}

/** De laatste meting uit de landelijke beddenreeks. */
export function laatstePunt(reeks: LandelijkPunt[] | undefined): LandelijkPunt | null {
  if (!reeks?.length) return null;
  return reeks.reduce((a, b) => (b.datum > a.datum ? b : a));
}
