// De rekenkern onder de Iv3-laag (data/iv3/): typen, loaders en de
// optellingen die de pagina's nodig hebben. Geen Vue erin, zodat node --test
// hem kan draaien (zie iv3.test.ts).
//
// Wat hier vastligt en waarom:
//
// * De data staat per gemeente zoals het CBS haar levert: per jaar, per
//   verslagsoort (begroting of jaarrekening), per taakveldcode lasten en
//   baten in duizenden euro's. Sub-taakvelden (6.71a…, 6.711…) staan er
//   náást hun oudercode; de klassieke indeling van 53 taakvelden is ouder
//   plús kinderen en wordt hier uitgerekend (naarKlassiek). Zo staat er één
//   waarheid in de data en kan een verouderd aggregaat niemand misleiden.
// * Begroting is de primitieve begroting. Wie hem naast de begroting na
//   wijziging uit de eigen jaarstukken legt, vergelijkt twee dingen.
// * Per inwoner rekent altijd met het CBS-inwonertal van dát jaar uit
//   index.json, ook voor de eigen gemeente — niet met manifest.inwoners, dat
//   één handmatig getal zonder jaar is. Anders staan er twee inwonertallen
//   voor één gemeente op één scherm.
import { laadOpenData } from './opendata.ts';
import { landelijkeProvincie } from './landelijk.ts';
import { bedragLeesbaar } from './bedrag.ts';
import type { Duiding, Metadata } from './opendata.ts';

export { OntbrekendeData } from './opendata.ts';

export type Verslagsoort = 'begroting' | 'jaarrekening';
export const VERSLAGSOORTEN: readonly Verslagsoort[] = ['begroting', 'jaarrekening'];
export const VERSLAGSOORT_LABEL: Record<Verslagsoort, string> = {
  begroting: 'Begroting (primitief)',
  jaarrekening: 'Jaarrekening',
};

/** Lasten en baten in duizenden euro's. */
export interface Bedrag { l: number; b: number }

export interface Iv3Taakveld {
  naam: string;
  hoofdgroep: string;
  /** Het klassieke taakveld waar dit sub-taakveld bij optelt. */
  ouder?: string;
  /** De BBV-indeling die deze code invoerde (2023: lettercodes, 2025: nieuwe codes). */
  indeling?: number;
  geldig_vanaf?: number;
  geldig_tot?: number;
  /** De verslagjaren waarin deze code in de CBS-dimensie voorkomt. Staat in
   *  het bestand omdat de pijplijn hem nodig heeft om een deelrun aan te
   *  vullen; de schil leest hem niet. */
  jaren?: number[];
}

export interface Iv3Taakvelden {
  schema: string;
  metadata: Metadata & { per_jaar: Record<string, number>; tabellen: Record<string, string> };
  hoofdgroepen: Record<string, string>;
  /** De 53 klassieke codes, in natuurlijke volgorde. */
  klassiek: string[];
  taakvelden: Record<string, Iv3Taakveld>;
}

export interface Iv3GemeenteInfo {
  code: string;
  naam: string;
  /** Alleen bij gemeenten die een eigen dashboard hebben. */
  slug?: string;
  provincie: string;
  jaren: number[];
  /** Inwoners op 1 januari, per jaar (sleutel is het jaartal als tekst). */
  inwoners: Record<string, number>;
  inwoners_geschat: string[];
  bestand: string;
  voorgangers?: string[];
  opgevolgd_door?: string;
  /** Mate van stedelijkheid (CBS, KWB): klasse 1 zeer sterk tot 5 niet
   *  stedelijk, en de omgevingsadressendichtheid waarop die rust. */
  stedelijkheid?: { klasse: number; oad: number | null };
}

export interface Iv3Index {
  schema: string;
  metadata: Metadata;
  selectie: { provincies: string[]; extra: string[]; jaren: number[] };
  inwoners_duiding: Duiding;
  stedelijkheid_duiding?: Duiding & { labels?: Record<string, string> };
  gemeenten: Iv3GemeenteInfo[];
}

export interface Iv3Levering {
  plaatsing: 1 | 2;
  opgehaald: string;
  cellen_gevuld: number;
  cellen_alleen_andere_plaatsing: number;
  taakvelden: Record<string, Bedrag>;
}

export interface Iv3Gemeente {
  schema: string;
  metadata: Metadata & {
    tabellen: Record<string, string>;
    ontbrekend: Array<{ jaar: number; verslagsoort: Verslagsoort; reden: string }>;
  };
  gemeente: { code: string; naam: string; slug?: string; provincie: string };
  duiding: Duiding;
  jaren: Record<string, Partial<Record<Verslagsoort, Iv3Levering>>>;
}

// ── Loaders ───────────────────────────────────────────────────────────────

const GM = /^GM\d{4}$/;

/** De gemeenten waarmee de domeinpagina's werken: de selectie van het dashboard, en
 *  voor een landelijke gemeente heel Nederland, met het adres als slug. */
export const laadIv3Index = async (): Promise<Iv3Index> => {
  if (!landelijkeProvincie()) return laadOpenData<Iv3Index>('iv3', 'index.json');
  const [index, lijst] = await Promise.all([laadOpenData<Iv3Index>('landelijk', 'index.json'),
    laadOpenData<{ gemeenten: { code: string; adres: string; naam: string }[] }>('landelijk', 'gemeenten.json')]);
  const nu = new Map(lijst.gemeenten.map((g) => [g.code, g]));
  return { ...index, gemeenten: index.gemeenten.filter((g) => nu.has(g.code))
    .map((g) => ({ ...g, naam: nu.get(g.code)!.naam, slug: nu.get(g.code)!.adres })) };
};
/** Alle gemeenten van Nederland, in dezelfde vorm. */
export const laadLandelijk = async (): Promise<Iv3Index> => {
  const index = await laadOpenData<Iv3Index>('landelijk', 'index.json');
  // Het CBS zet soms "(gemeente)" achter een naam; een lezer heeft daar niets aan.
  return { ...index, gemeenten: index.gemeenten.map((g) => ({ ...g, naam: g.naam.replace(/ \(gemeente\)$/, '') })) };
};
export const laadIv3Taakvelden = () => laadOpenData<Iv3Taakvelden>('iv3', 'taakvelden.json');

/** Eén gemeentebestand. De code wordt eerst getoetst: een pad mag nooit uit
 *  een ongecontroleerde tekst worden samengesteld, ook niet uit eigen data. */
export function laadIv3Gemeente(code: string): Promise<Iv3Gemeente> {
  if (!GM.test(code)) return Promise.reject(new Error(`'${code}' is geen gemeentecode`));
  return laadOpenData<Iv3Gemeente>('iv3', `gemeente/${code}.json`);
}

// ── Rekenregels ───────────────────────────────────────────────────────────

type Indeling = Pick<Iv3Taakvelden, 'taakvelden'>;

const tel = (uit: Record<string, Bedrag>, sleutel: string, d: Bedrag) => {
  const k = (uit[sleutel] ??= { l: 0, b: 0 });
  k.l += d.l ?? 0;
  k.b += d.b ?? 0;
};

/** Ouder plus kinderen: de klassieke 53 taakvelden. Een code zonder ouder
 *  telt op zichzelf; een oudercode die zelf een bedrag draagt (dat gebeurt
 *  na 2023) telt mee bij haar eigen kinderen. */
export function naarKlassiek(taakvelden: Record<string, Bedrag>, tv: Indeling): Record<string, Bedrag> {
  const uit: Record<string, Bedrag> = {};
  for (const [code, d] of Object.entries(taakvelden)) tel(uit, tv.taakvelden[code]?.ouder ?? code, d);
  return uit;
}

/** Totalen per hoofdgroep 0–8. */
export function hoofdgroepTotalen(taakvelden: Record<string, Bedrag>, tv: Indeling): Record<string, Bedrag> {
  const uit: Record<string, Bedrag> = {};
  for (const [code, d] of Object.entries(taakvelden)) tel(uit, tv.taakvelden[code]?.hoofdgroep ?? code[0], d);
  return uit;
}

/** Alles bij elkaar. */
export function totaal(taakvelden: Record<string, Bedrag>): Bedrag {
  const uit = { l: 0, b: 0 };
  for (const d of Object.values(taakvelden)) { uit.l += d.l ?? 0; uit.b += d.b ?? 0; }
  return uit;
}

/** × €1.000 → hele euro's per inwoner. null in plaats van Infinity of NaN
 *  als het inwonertal ontbreekt: een pagina toont dan een streep. */
export function perInwoner(bedragK: number | null | undefined, inwoners: number | null | undefined): number | null {
  if (bedragK == null || inwoners == null || !(inwoners > 0)) return null;
  return Math.round((bedragK * 1000) / inwoners);
}

/** Jaarrekening als percentage van de begroting, één decimaal. null bij een
 *  begroting van nul: dan is elke realisatie oneindig en zegt het getal niets. */
export function realisatiegraad(begroting: number | null | undefined, rekening: number | null | undefined): number | null {
  if (begroting == null || rekening == null || begroting === 0) return null;
  return Math.round((rekening / begroting) * 1000) / 10;
}

/** De levering van één jaar en verslagsoort, of null als het CBS die niet heeft. */
export function levering(g: Iv3Gemeente, jaar: number, soort: Verslagsoort): Iv3Levering | null {
  return g.jaren[String(jaar)]?.[soort] ?? null;
}

/** De jaren waarvoor een gemeente deze verslagsoort heeft, oplopend. */
export function jarenMet(g: Iv3Gemeente, soort: Verslagsoort): number[] {
  return Object.entries(g.jaren)
    .filter(([, blok]) => blok[soort])
    .map(([jaar]) => Number(jaar))
    .sort((a, b) => a - b);
}

/** Inwoners van een gemeente in een jaar, uit index.json. */
export function inwonersVan(info: Iv3GemeenteInfo | null | undefined, jaar: number): number | null {
  return info?.inwoners[String(jaar)] ?? null;
}

/** '6.71a' → [6, 71, 'a']: de natuurlijke volgorde, 0.9 vóór 0.10. */
export function codeSleutel(code: string): [number, number, string] {
  const [hoofd, rest = ''] = code.split('.');
  const m = /^(\d+)([a-d]?)$/.exec(rest);
  return [Number(hoofd), m ? Number(m[1]) : 0, m?.[2] ?? ''];
}

const vergelijkNatuurlijk = (a: string, b: string) => {
  const [ha, na, la] = codeSleutel(a);
  const [hb, nb, lb] = codeSleutel(b);
  return ha - hb || na - nb || la.localeCompare(lb);
};

/** Sorteert taakveldcodes. Mét de indeling volgt de volgorde de klassieke
 *  lijst van het CBS (0.61 tussen 0.5 en 0.7, 0.10 ná 0.9) met elk
 *  sub-taakveld direct achter zijn ouder; zonder indeling de natuurlijke
 *  volgorde — die krijgt 0.61 níet goed, gebruik hem alleen als terugval. */
export function sorteerCodes(codes: string[], tv?: Pick<Iv3Taakvelden, 'klassiek' | 'taakvelden'>): string[] {
  const doel = (code: string) => tv?.taakvelden[code]?.ouder ?? code;
  const rang = (code: string) => {
    const i = tv?.klassiek.indexOf(doel(code)) ?? -1;
    return i < 0 ? Number.MAX_SAFE_INTEGER : i;
  };
  return [...codes].sort((a, b) =>
    rang(a) - rang(b)
    || vergelijkNatuurlijk(doel(a), doel(b))
    || Number(a !== doel(a)) - Number(b !== doel(b))
    || vergelijkNatuurlijk(a, b));
}

export function taakveldNaam(code: string, tv: Indeling | null | undefined): string {
  return tv?.taakvelden[code]?.naam ?? code;
}

// ── Structureel boven de raming (Over- & onderschrijding) ─────────────────

export interface StructureelBoven {
  code: string;
  naam: string;
  /** Vergeleken jaren met een begroting boven de drempel. */
  jaren: number;
  /** Waarvan de realisatie boven de primitieve begroting uitkwam. */
  boven: number;
  /** Som van realisatie min begroting over die jaren, × € 1.000. */
  som: number;
  gemiddeld: number;
}

/** Taakvelden die in de meeste jaren boven hun primitieve begroting
 *  uitkomen. Eén jaar is een incident, drie kwart van de jaren is een raming
 *  die de werkelijkheid structureel niet volgt. Regels, gelijk aan wat
 *  Analyse.vue tot 12-12-2026 inline deed:
 *  - alleen jaren met een begroting van minstens `drempel` (× € 1.000): op
 *    een klein bedrag wordt elk verschil een groot percentage;
 *  - minstens drie vergeleken jaren, in minstens drie kwart daarvan erboven,
 *    en per saldo erboven;
 *  - de sluitposten (`uitsluiten`) doen niet mee.
 *  Gesorteerd op de som, de grootste eerst. De volledige lijst: de pagina
 *  telt hem in de kernzin en toont er zelf een deel van. */
export function structureelBoven(g: Iv3Gemeente, tv: Indeling, jaren: number[],
  opties: { drempel: number; uitsluiten?: string[] }): StructureelBoven[] {
  if (jaren.length < 3) return [];
  const per = new Map<string, { jaren: number; boven: number; som: number }>();
  for (const j of jaren) {
    const beg = levering(g, j, 'begroting');
    const rek = levering(g, j, 'jaarrekening');
    if (!beg || !rek) continue;
    const kBeg = naarKlassiek(beg.taakvelden, tv);
    const kRek = naarKlassiek(rek.taakvelden, tv);
    for (const code of Object.keys(kBeg)) {
      if (opties.uitsluiten?.includes(code)) continue;
      const b = kBeg[code]?.l ?? 0;
      const r = kRek[code]?.l ?? 0;
      if (b < opties.drempel) continue;
      const p = per.get(code) ?? { jaren: 0, boven: 0, som: 0 };
      p.jaren += 1;
      if (r > b) p.boven += 1;
      p.som += r - b;
      per.set(code, p);
    }
  }
  return [...per.entries()]
    .filter(([, p]) => p.jaren >= 3 && p.boven >= Math.ceil(p.jaren * 0.75) && p.som > 0)
    .map(([code, p]) => ({ code, naam: taakveldNaam(code, tv), ...p, gemiddeld: Math.round(p.som / p.jaren) }))
    .sort((a, b) => b.som - a.som);
}

const TELWOORD = ['nul', 'één', 'twee', 'drie', 'vier', 'vijf', 'zes', 'zeven', 'acht', 'negen', 'tien'];
// "Eén" en niet "Één": aan het begin van een zin vervalt het tweede accent.
const hoofdletter = (t: string) => (t === 'één' ? 'Eén' : t.charAt(0).toUpperCase() + t.slice(1));

/** De kernzin boven de afwijkingentabel: hoeveel taakvelden structureel
 *  boven de raming zitten, met de grootste twee bij naam en hun gemiddelde
 *  overschrijding per jaar. Leeg als er geen zijn: dan is er ook niets te
 *  melden, en "nul taakvelden" bovenaan een pagina leest als een fout. */
export function structureelZin(lijst: StructureelBoven[], genoemd = 2): string {
  const n = lijst.length;
  if (!n) return '';
  const getal = n <= 10 ? TELWOORD[n] : n.toLocaleString('nl-NL');
  const namen = lijst.slice(0, genoemd)
    .map((r) => `${r.naam} (gemiddeld ${bedragLeesbaar(r.gemiddeld)} per jaar)`);
  const opsomming = namen.length > 1 ? `${namen.slice(0, -1).join(', ')} en ${namen.at(-1)}` : namen[0];
  const kop = `${hoofdletter(getal)} ${n === 1 ? 'taakveld zit' : 'taakvelden zitten'} structureel boven de raming`;
  return n > genoemd ? `${kop}, waaronder ${opsomming}.` : `${kop}: ${opsomming}.`;
}
