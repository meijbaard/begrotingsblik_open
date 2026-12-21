// De cijfers van een gemeente: losse JSON-bestanden onder
// /data/gemeenten/<slug>/, bijgehouden in deze repository. Welke secties een
// gemeente heeft, staat in manifest.capabilities; de pagina's tonen daarop wat
// er is.

export interface Manifest {
  schema: string;
  slug: string;
  naam: string;
  inwoners: number;
  bron: string;
  dataVersie: string;
  eigen: boolean;
  capabilities: string[];
}

export interface ProgrammaRij { id: string; naam: string; short?: string }
export interface LastenBaten { l: number; b: number }
export interface JaarCijfers { [programmaId: string]: LastenBaten }

/** De samenvatting van de vermogenskant, in financien.json. Per jaar het
 *  verloop van de algemene reserve plus één totaal bestemmingsreserves;
 *  het detail per reserve staat in reserves.json (zie `laadReserves`).
 *  `soort` scheidt gerealiseerde jaren (jaarstukken) van geraamde
 *  (begroting/kadernota) — dat onderscheid is het halve verhaal. */
export interface ReserveSamenvatting {
  jaren: Record<string, {
    begin?: number; storting?: number; onttrekking?: number; eind: number;
    soort?: 'realisatie' | 'raming'; bestemmingsreserves?: number;
  }>;
  punten?: { label: string; tekst: string }[];
  let_op?: string;
}

export interface Financien {
  PROGRAMMAS: ProgrammaRij[];
  PROGRAMMAS_OUD?: ProgrammaRij[];
  BASE_FIN: {
    begroting: Record<string, JaarCijfers>;
    begrotingNW?: Record<string, JaarCijfers>;
    jaarrekening?: Record<string, JaarCijfers & { resultaat?: number }>;
    saldo?: Record<string, number>;
    [k: string]: unknown;
  };
  KENGETALLEN?: { id: string; naam?: string; label?: string; eenheid?: string;
    realisatie?: Record<string, number>; raming?: Record<string, number>;
    [k: string]: unknown }[];
  RESERVE_DATA?: ReserveSamenvatting;
  /** Weerstandsvermogen met het jaar in de veldnaam (`benodigd2025`), en dat
   *  jaar verschilt per gemeente. Ontleed met `weerstandReeks()`. */
  WEERSTAND?: Record<string, unknown>;
  [k: string]: unknown;
}

export interface FinData { manifest: Manifest; fin: Financien }

const cache = new Map<string, Promise<FinData>>();

/** Haalt een bestand op. Ontbreekt het, dan is dat voor de reserves en de
 *  rapportages gewoon (niet elke gemeente heeft ze) en voor de cijfers zelf een
 *  melding waard. */
async function haal<T>(slug: string, bestand: string, { leegIsNull }: { leegIsNull: boolean }): Promise<T | null> {
  let r: Response;
  try {
    r = await fetch(`/data/gemeenten/${encodeURIComponent(slug)}/${bestand}`, { cache: 'no-cache' });
  } catch {
    throw new Error('De cijfers zijn nu niet bereikbaar: de server antwoordt niet. Probeer het straks opnieuw.');
  }
  if (r.status === 404) {
    if (leegIsNull) return null;
    throw new Error('Voor deze gemeente staan nog geen cijfers klaar.');
  }
  if (!r.ok) throw new Error(`De cijfers konden niet worden geladen (${r.status}).`);
  return (await r.json()) as T;
}

/** Eén verzoek per gemeente en bestand; een mislukte poging blijft niet hangen. */
function onthoud<T>(cache: Map<string, Promise<T>>, slug: string, laad: () => Promise<T>): Promise<T> {
  let p = cache.get(slug);
  if (!p) {
    p = laad();
    cache.set(slug, p);
    p.catch(() => cache.delete(slug));
  }
  return p;
}

export function laadFinData(slug: string): Promise<FinData> {
  return onthoud(cache, slug, async () => {
    const [manifest, fin] = await Promise.all([
      haal<Manifest>(slug, 'manifest.json', { leegIsNull: false }),
      haal<Financien>(slug, 'financien.json', { leegIsNull: false }),
    ]);
    return { manifest: manifest!, fin: fin! };
  });
}

export const heeft = (m: Manifest, cap: string) => m.capabilities.includes(cap);

// ── Tussenrapportages (voorjaars-/najaarsnota, bestuursrapportage)
// Deze mutatielijsten staan bewust in een eigen bestand en niet in
// financien.json: ze zijn omvangrijk en maar één pagina heeft ze nodig,
// terwijl financien.json op elke pagina wordt geladen.

export interface RapportagePost {
  naam: string;
  bedrag: number;
  soort?: 'incidenteel' | 'structureel' | null;
  deel?: string;
  toelichting?: string;
}
export interface RapportageProgramma {
  mutatie: number;
  reserve: number;
  posten: RapportagePost[];
  /** Reservemutaties die de gemeente in dezelfde postenlijst presenteert.
   *  Ze tellen op tot `reserve`, niet tot `mutatie`. */
  reserveposten?: RapportagePost[];
}
export interface Rapportage {
  titel: string;
  bron: string;
  saldo_begin?: number;
  saldo_eind?: number;
  programmas: Record<string, RapportageProgramma>;
}
/** Per jaar per moment ('voorjaar' | 'najaar') één rapportage. */
export type Rapportages = Record<string, Record<string, Rapportage>>;

const rapCache = new Map<string, Promise<Rapportages | null>>();

/** Levert null als de gemeente geen rapportages heeft; dat is geen fout. */
export function laadRapportages(slug: string): Promise<Rapportages | null> {
  return onthoud(rapCache, slug, () => haal<Rapportages>(slug, 'rapportages.json', { leegIsNull: true }));
}

// ── Reserves en voorzieningen ─────────────────────────────────────────────
// De vermogenskant. financien.json draagt met RESERVE_DATA alleen de
// samenvatting: het verloop van de algemene reserve plus één totaalbedrag
// bestemmingsreserves per jaar. Het detail — welke bestemmingsreserve waar
// voor is, welke voorzieningen er zijn — staat in een eigen bestand, om
// dezelfde reden als de rapportages: het is omvangrijk en maar één pagina
// heeft het nodig, terwijl financien.json overal wordt geladen.
//
// Reserves en voorzieningen krijgen bewust andere veldnamen. Een reserve is
// eigen vermogen dat de raad kan herbestemmen (storting/onttrekking); een
// voorziening is vreemd vermogen voor een verplichting die al vaststaat
// (toevoeging/aanwending/vrijval). Dezelfde namen delen nodigt uit tot
// optellen, en dat is precies de verwarring die deze pagina moet opheffen.

export interface ReserveJaar {
  begin: number;
  storting: number;
  /** Het deel van `storting` dat uit de bestemming van het jaarresultaat komt
   *  — de staat van reserves zet dat als eigen kolom neer, en het is een
   *  ander verhaal dan een geraamde toevoeging: de raad besluit erover ná
   *  afloop. Zit ÍN `storting`, telt er niet bovenop. */
  resultaatbestemming?: number;
  onttrekking: number;
  /** Vrijval telt bij voorzieningen; bij een reserve is dit meestal leeg. */
  vrijval?: number;
  eind: number;
  soort: 'realisatie' | 'raming';
  /** Het verschil dat de bron zelf niet sluitend krijgt. Uitdrukkelijk een
   *  veld en geen weglating: als het verloopoverzicht in de jaarstukken niet
   *  optelt, hoort dat zichtbaar te zijn, niet weggerekend. Zie `toelichting`. */
  aansluitverschil?: number;
  toelichting?: string;
}
export interface VoorzieningJaar {
  begin: number;
  toevoeging: number;
  aanwending: number;
  vrijval?: number;
  eind: number;
  soort: 'realisatie' | 'raming';
  aansluitverschil?: number;
  toelichting?: string;
}
export interface Bestemmingsreserve {
  id: string;
  naam: string;
  doel?: string;
  soort?: 'bestemming' | 'egalisatie' | 'dekking' | 'grondbedrijf';
  eindjaar?: number;
  raadsbesluit?: string;
  jaren: Record<string, ReserveJaar>;
  let_op?: string;
}
/** De categorieën van BBV artikel 44. Onderhoudsegalisatie is lid 1c, van
 *  derden verkregen middelen lid 2 — en dat laatste is geen eigen vermogen,
 *  ook al staat het bij de voorzieningen op de balans. */
export type VoorzieningCategorie =
  'verplichtingen' | 'risicos' | 'egalisatie' | 'vervanging' | 'derden' | 'onbekend';
export interface Voorziening {
  id: string;
  naam: string;
  doel?: string;
  categorie: VoorzieningCategorie;
  /** Het artikellid waar deze voorziening op steunt, bv. 'art. 44 lid 1a'. */
  bbv?: string;
  /** Voor onderhoudsvoorzieningen: het beheerplan eronder en tot welk jaar
   *  dat actueel is. Een verlopen beheerplan is een BBV-bevinding en hoort
   *  zichtbaar te zijn. */
  beheerplan?: string;
  beheerplan_actueel_tm?: number;
  jaren: Record<string, VoorzieningJaar>;
  let_op?: string;
}
export interface WeerstandJaar {
  benodigd: number;
  beschikbaar: number;
  soort?: 'realisatie' | 'raming';
}
export interface Reserves {
  schema: string;
  bron?: string;
  bijgewerkt?: string;
  /** Bedragen × €1.000, net als in financien.json. */
  eenheid?: string;
  bestemmingsreserves?: Bestemmingsreserve[];
  voorzieningen?: Voorziening[];
  weerstand?: {
    streef?: number;
    bandbreedte?: number[];
    jaren?: Record<string, WeerstandJaar>;
    noot?: string;
  };
  let_op?: string;
  punten?: { label: string; tekst: string }[];
}

const resCache = new Map<string, Promise<Reserves | null>>();

/** Levert null als de gemeente nog geen uitgewerkte reserves heeft — dat is
 *  geen fout, maar de normale toestand zolang de staat van reserves niet is
 *  overgenomen. De pagina valt dan terug op RESERVE_DATA en WEERSTAND. */
export function laadReserves(slug: string): Promise<Reserves | null> {
  return onthoud(resCache, slug, () => haal<Reserves>(slug, 'reserves.json', { leegIsNull: true }));
}

/** WEERSTAND in financien.json heeft het jaar in de veldnaam staan
 *  (`benodigd2025`, `beschikbaar2026`), en welk jaar dat is verschilt per
 *  gemeente. Dat naar een jaarreeks ontleden hoort één keer te gebeuren en
 *  niet op elke pagina opnieuw. */
export function weerstandReeks(w: Record<string, unknown> | null | undefined): Record<string, WeerstandJaar> {
  const uit: Record<string, Partial<WeerstandJaar>> = {};
  for (const [sleutel, waarde] of Object.entries(w ?? {})) {
    const m = /^(benodigd|beschikbaar)(\d{4})$/.exec(sleutel);
    if (!m || typeof waarde !== 'number') continue;
    (uit[m[2]] ??= {})[m[1] as 'benodigd' | 'beschikbaar'] = waarde;
  }
  // Alleen jaren waar beide kanten van staan: een ratio uit één helft is
  // geen ratio maar een half cijfer met een deelteken erbij.
  return Object.fromEntries(Object.entries(uit)
    .filter(([, v]) => typeof v.benodigd === 'number' && typeof v.beschikbaar === 'number')
    .map(([j, v]) => [j, v as WeerstandJaar]));
}

// CBS-gemeentegrootteklasse bij een inwonertal — de referentiegroep voor de
// Iv3-benchmark. De aliassen zijn die van data/benchmark_iv3.js
// (scripts/fetch_iv3_data.py); beide kanten uitbreiden als er een gemeente
// buiten deze klassen bij komt.
export function grootteklasse(inwoners: number): string {
  if (inwoners < 20_000) return 'klasse10_20k';
  if (inwoners < 50_000) return 'klasse20_50k';
  if (inwoners < 100_000) return 'klasse50_100k';
  return 'klasse100_150k';
}

// Valt de gemeente ook écht binnen die klasse? Eemnes (9.500) en Amersfoort
// (163.000) vallen buiten alle vier de klassen van de extract; de
// dichtstbijzijnde is dan nog steeds de beste referentie, maar het label
// hoort er dan bij te zeggen dat het een benadering is — anders staat er
// letterlijk "10 000 tot 20 000 inwoners" naast een gemeente van 9.500.
export function inGrootteklasse(inwoners: number): boolean {
  return inwoners >= 10_000 && inwoners < 150_000;
}

// VNG-signaleringslogica voor kengetallen, gedeeld door Financiën en
// Meerjaren: grens = [groensgrens, roodgrens] in de kijkrichting van het
// kengetal ('laag' = lager is beter, 'hoog' = hoger is beter).
export function signaal(k: { richting?: string; grens?: number[] }, v: number | undefined | null): '' | 'pos' | 'mid' | 'neg' {
  if (v == null || !k.grens) return '';
  const [groen, rood] = k.grens;
  if (k.richting === 'hoog') return v >= groen ? 'pos' : v < rood ? 'neg' : 'mid';
  if (groen === 0 && rood === 0) return v > 0 ? 'pos' : v < 0 ? 'neg' : 'mid';
  return v <= groen ? 'pos' : v > rood ? 'neg' : 'mid';
}

// Kengetallen komen uit de jaarstukken met wisselende precisie: Woudenberg
// levert er twee decimalen bij, Leusden ronde getallen. Naast elkaar in één
// tabel is dat onrustig en suggereert het verschil in nauwkeurigheid dat er
// niet is. Overal één decimaal — de VNG-signaleringsgrenzen liggen ruim
// genoeg uit elkaar dat dat niets verbergt.
export const kengetalTekst = (v: number | null | undefined) =>
  v == null ? '–' : v.toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export function laatsteWaarde(reeks?: Record<string, number>) {
  const j = Object.keys(reeks ?? {}).sort().at(-1);
  return j ? { jaar: j, waarde: reeks![j] } : null;
}
