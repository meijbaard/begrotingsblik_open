// De gedeelde kern van de sectie Jeugd: datacontracten, loaders en de
// rekenregels achter jeugdzorggebruik, trajecten en kosten.
//
// TWEE BRONNEN, NOOIT DOOR ELKAAR
//
//   1. Gebruik: CBS-opendata over jongeren en trajecten (data/jeugd/). Per
//      halfjaar en per jaar, volgens het woonplaatsbeginsel, afgerond op
//      vijftallen.
//   2. Kosten: de Iv3-levering aan het CBS (data/iv3/), per begrotings- of
//      rekeningjaar. Alleen 6.72 + 6.82 samen: in 2023 schoof jeugdhulp met
//      verblijf van 6.82 naar 6.72, en de toegang (6.2x) is niet los te zien
//      van de Wmo. Zie jeugdLasten() hieronder.
//
// Kosten per jongere deelt een Iv3-jaarbedrag door het aantal jongeren met
// jeugdzorg in hetzelfde kalenderjaar. Dat is een verhouding tussen twee
// registraties, geen kostprijs: pgb en hulp buiten de Jeugdwet tellen in de
// ene wel en in de andere niet mee. De pagina zegt dat erbij.
//
// DE KANTTEKENING DIE ER ALTIJD BIJ HOORT
//
// Volgens het CBS komen verschillen tussen gemeenten deels voort uit hoe een
// gemeente de jeugdzorg organiseert. Een vergelijking op deze pagina's is dus
// een aanleiding voor een vraag, geen oordeel. scripts/valideer_jeugd.mjs
// eist die zin in elk databestand.
//
// De extensie in de import hoort erbij: node --test leest TypeScript
// rechtstreeks en lost een extensieloos pad niet op (Vite doet dat wel).
import { laadOpenData } from './opendata.ts';
import type { Duiding, Metadata } from './opendata.ts';
import type { Bedrag, Iv3Taakvelden } from './iv3.ts';

export { OntbrekendeData } from './opendata.ts';

export interface Veld { label: string; duiding: Duiding }
type Velden = Record<string, Veld>;

export type PeriodeStatus = 'definitief' | 'nader_voorlopig' | 'voorlopig';
export interface Periode { code: string; label: string; status: PeriodeStatus }

export type JeugdMetadata = Metadata & {
  tabel: string;
  cbs_gewijzigd: string;
  afronding: number;
  perioden: Periode[];
  velden: Velden;
};

export interface Gebied<T> {
  naam: string;
  soort: 'gemeente' | 'jeugdregio' | 'land' | 'grootteklasse' | 'overig';
  reeks: Record<string, T>;
}

// ── gebruik.json ──────────────────────────────────────────────────────────

export type Vorm = 'jeugdzorg' | 'jeugdhulp' | 'pgb' | 'natura' | 'zonder_verblijf' | 'wijkteam'
  | 'niet_wijkteam' | 'met_verblijf' | 'pleegzorg' | 'jeugdbescherming' | 'jeugdreclassering';
export interface GebruikCel { n: number | null; pct: number | null; trajecten: number | null }
export interface GebruikData {
  schema: string;
  metadata: JeugdMetadata & { vormen: Record<Vorm, { code: string; label: string; deel_van: Vorm | null }> };
  gebieden: Record<string, Gebied<Partial<Record<Vorm, GebruikCel>>>>;
}

// ── indicatoren.json ──────────────────────────────────────────────────────

export type Indicator = 'jeugdhulp_natura' | 'verblijf_aandeel' | 'jeugdbescherming'
  | 'jb_met_verblijf' | 'jeugdreclassering';
export type IndicatorCel = Record<Indicator, number | null>;
export interface IndicatorData {
  schema: string;
  metadata: JeugdMetadata;
  gebieden: Record<string, Gebied<IndicatorCel>>;
}

// ── trajecten.json ────────────────────────────────────────────────────────

export type Verwijzer = 'gemeente' | 'huisarts' | 'jeugdarts' | 'gecertificeerde_instelling'
  | 'medisch_specialist' | 'rechter_ovj' | 'geen' | 'onbekend';
export interface TrajectCel {
  totaal: Record<string, number | null>;
  verwijzers: Partial<Record<Verwijzer, { trajecten: number | null; begonnen: number | null }>>;
}
export interface TrajectData {
  schema: string;
  metadata: JeugdMetadata;
  gebieden: Record<string, Gebied<TrajectCel>>;
}

// ── peildatum.json ────────────────────────────────────────────────────────

export interface PeildatumData {
  schema: string;
  metadata: JeugdMetadata;
  gebieden: Record<string, Gebied<Record<string, number | null>>>;
}

// ── regios.json ───────────────────────────────────────────────────────────

export interface JeugdGemeente {
  naam: string;
  slug: string | null;
  jeugdregio: string;
  grootteklasse: string | null;
  inwoners: number | null;
  inwoners_jaar: number | null;
}
export interface RegioData {
  schema: string;
  metadata: Metadata;
  gemeenten: Record<string, JeugdGemeente>;
  jeugdregios: Record<string, { naam: string; leden: string[] }>;
  grootteklassen: Record<string, { naam: string; van: number; tot: number | null }>;
}

// ── Loaders ───────────────────────────────────────────────────────────────

export const laadGebruik = () => laadOpenData<GebruikData>('jeugd', 'gebruik.json');
export const laadIndicatoren = () => laadOpenData<IndicatorData>('jeugd', 'indicatoren.json');
export const laadTrajecten = () => laadOpenData<TrajectData>('jeugd', 'trajecten.json');
export const laadPeildatum = () => laadOpenData<PeildatumData>('jeugd', 'peildatum.json');
export const laadRegios = () => laadOpenData<RegioData>('jeugd', 'regios.json');

// ── Perioden ──────────────────────────────────────────────────────────────

export const NEDERLAND = 'NL01';

/** '2025JJ00' is een heel jaar, '2025HJ01' een halfjaar. Bij 85094NED is
 *  HJ01 een peildatum (30 juni), geen periode. */
export const isJaar = (code: string) => code.endsWith('JJ00');
export const jaarVan = (code: string) => Number(code.slice(0, 4));

export function jaren(perioden: Periode[]): Periode[] {
  return perioden.filter((p) => isJaar(p.code));
}
export function halfjaren(perioden: Periode[]): Periode[] {
  return perioden.filter((p) => !isJaar(p.code));
}

/** De laatste periode van een soort waarvoor het gebied een waarde heeft. */
export function laatsteMet<T>(perioden: Periode[], gebied: Gebied<T> | undefined,
  heeft: (cel: T) => boolean = () => true): Periode | null {
  if (!gebied) return null;
  for (let i = perioden.length - 1; i >= 0; i--) {
    const cel = gebied.reeks[perioden[i].code];
    if (cel !== undefined && heeft(cel)) return perioden[i];
  }
  return null;
}

export const STATUS_LABEL: Record<PeriodeStatus, string> = {
  definitief: 'definitief',
  nader_voorlopig: 'nader voorlopig',
  voorlopig: 'voorlopig',
};

// ── Vergelijkingsgroepen ──────────────────────────────────────────────────

export type GroepSoort = 'jeugdregio' | 'regio' | 'omvang';
export interface Groep {
  soort: GroepSoort;
  naam: string;
  /** GM-codes van de leden die in de data staan, eigen gemeente inbegrepen. */
  leden: string[];
  /** De code van een CBS-aggregaat voor de hele groep, als dat bestaat. Een
   *  jeugdzorgregio heeft er een in elke tabel, een grootteklasse alleen in
   *  de indicatoren; voor Regio Amersfoort bestaat er geen. */
  aggregaat: string | null;
  /** Hoeveel leden de groep in werkelijkheid heeft, ook buiten de data. */
  ledenTotaal: number;
}

/** Slug van het dashboard → CBS-gemeentecode. */
export function codeVanSlug(regios: RegioData | null | undefined, slug: string): string | null {
  if (!regios || !slug) return null;
  for (const [code, g] of Object.entries(regios.gemeenten)) if (g.slug === slug) return code;
  return null;
}

/** De drie manieren om te vergelijken, in vaste volgorde: de jeugdzorgregio
 *  eerst — dat is de groep waarmee een gemeente de zorg inkoopt en daarom de
 *  eerlijkste — dan de samenwerkingsregio's uit vergelijking.json en dan
 *  gemeenten van dezelfde grootteklasse. */
export function vergelijkingsgroepen(
  regios: RegioData,
  code: string,
  samenwerking: Record<string, { naam: string; gemeenten: string[] }> = {},
): Groep[] {
  const eigen = regios.gemeenten[code];
  if (!eigen) return [];
  const opNaam = new Map(Object.entries(regios.gemeenten).map(([c, g]) => [g.naam, c]));
  const uit: Groep[] = [];

  const jz = regios.jeugdregios[eigen.jeugdregio];
  if (jz) {
    uit.push({
      soort: 'jeugdregio',
      naam: `Jeugdzorgregio ${jz.naam}`,
      leden: jz.leden.map((n) => opNaam.get(n)).filter((c): c is string => !!c),
      aggregaat: eigen.jeugdregio,
      ledenTotaal: jz.leden.length,
    });
  }

  for (const r of Object.values(samenwerking)) {
    if (!r.gemeenten.includes(eigen.naam)) continue;
    uit.push({
      soort: 'regio',
      naam: r.naam,
      leden: r.gemeenten.map((n) => opNaam.get(n)).filter((c): c is string => !!c),
      aggregaat: null,
      ledenTotaal: r.gemeenten.length,
    });
  }

  if (eigen.grootteklasse) {
    const leden = Object.entries(regios.gemeenten)
      .filter(([, g]) => g.grootteklasse === eigen.grootteklasse)
      .map(([c]) => c);
    uit.push({
      soort: 'omvang',
      naam: `Gemeenten met ${regios.grootteklassen[eigen.grootteklasse]?.naam.toLowerCase() ?? 'dezelfde omvang'}`,
      leden,
      aggregaat: eigen.grootteklasse,
      ledenTotaal: leden.length,
    });
  }
  return uit;
}

// ── Rekenregels ───────────────────────────────────────────────────────────

/** Een aandeel in procenten, één decimaal; null als een van beide ontbreekt
 *  of de noemer nul is. Afgeronde aantallen delen geeft een afgerond
 *  percentage: bij kleine aantallen is één decimaal al schijnprecisie, dus de
 *  pagina's tonen het als heel getal. */
export function aandeel(deel: number | null | undefined, geheel: number | null | undefined): number | null {
  if (deel == null || geheel == null || !(geheel > 0)) return null;
  return Math.round((deel / geheel) * 1000) / 10;
}

/** Verschil in procentpunten, één decimaal. */
export function verschilPp(a: number | null | undefined, b: number | null | undefined): number | null {
  if (a == null || b == null) return null;
  return Math.round((a - b) * 10) / 10;
}

/** De gemiddelde duur van beëindigde trajecten ligt bij het CBS in dagen;
 *  een bestuurder denkt in maanden. */
export const dagenNaarMaanden = (d: number | null | undefined) =>
  d == null ? null : Math.round((d / 30.44) * 10) / 10;

// ── Kosten uit Iv3 ────────────────────────────────────────────────────────

/** De twee klassieke taakvelden van de Jeugdwet. Alles wat sinds 2023 een
 *  lettercode of een nieuw nummer kreeg, heeft een van deze twee als ouder in
 *  data/iv3/taakvelden.json. */
export const JEUGD_TAAKVELDEN = ['6.72', '6.82'] as const;

/** Lasten en baten jeugd (× €1.000) uit één Iv3-levering: 6.72 en 6.82 met
 *  al hun sub-codes. De toegang (6.2 / 6.21–6.23) telt niet mee: die is in
 *  de Iv3-data niet te scheiden van de Wmo, en sommige gemeenten boeken haar
 *  op 'Integraal' (6.23). */
export function jeugdLasten(taakvelden: Record<string, Bedrag>, tv: Pick<Iv3Taakvelden, 'taakvelden'>): Bedrag {
  const uit = { l: 0, b: 0 };
  for (const [code, d] of Object.entries(taakvelden)) {
    const ouder = tv.taakvelden[code]?.ouder ?? code;
    if ((JEUGD_TAAKVELDEN as readonly string[]).includes(ouder)) {
      uit.l += d.l ?? 0;
      uit.b += d.b ?? 0;
    }
  }
  return uit;
}

/** De sub-codes van jeugd in één levering, met hun bedrag. Alleen zinvol
 *  binnen één indeling (2023–2024 of 2025 en later): over die grens heen
 *  bestaat geen vertaling, en die maakt dit dashboard ook niet zelf. */
export function jeugdUitsplitsing(taakvelden: Record<string, Bedrag>,
  tv: Pick<Iv3Taakvelden, 'taakvelden'>): { code: string; naam: string; lasten: number }[] {
  return Object.entries(taakvelden)
    // De oudercode zelf hoort erbij: na 2023 draagt die soms een eigen
    // bedrag naast haar kinderen ("tel altijd ouder én kinderen").
    .filter(([code]) => (JEUGD_TAAKVELDEN as readonly string[])
      .includes(tv.taakvelden[code]?.ouder ?? code))
    .map(([code, d]) => ({ code, naam: tv.taakvelden[code]?.naam ?? code, lasten: d.l ?? 0 }))
    .filter((r) => r.lasten !== 0);
}

/** Euro's per jongere met jeugdzorg: Iv3-lasten (× €1.000) gedeeld door het
 *  CBS-aantal in hetzelfde kalenderjaar. Hele euro's, null bij een gat. */
export function perJongere(lastenK: number | null | undefined, jongeren: number | null | undefined): number | null {
  if (lastenK == null || jongeren == null || !(jongeren > 0)) return null;
  return Math.round((lastenK * 1000) / jongeren);
}

// ── Lokaal opvangen en zware zorg ─────────────────────────────────────────

/** Aandelen per verwijzer in één periode, in procenten van alle trajecten.
 *  'geen' is meestal hulp die het lokale team zelf geeft. */
export function verwijzerAandelen(cel: TrajectCel | null | undefined): Partial<Record<Verwijzer, number | null>> {
  const uit: Partial<Record<Verwijzer, number | null>> = {};
  if (!cel) return uit;
  for (const [v, c] of Object.entries(cel.verwijzers)) {
    uit[v as Verwijzer] = aandeel(c?.trajecten, cel.totaal.trajecten);
  }
  return uit;
}

/** De klassieke taakvelden van de voorkant: samenkracht en burgerparticipatie
 *  (6.1), de toegang (6.2, vanaf 2025 6.21–6.23) en volksgezondheid (7.1).
 *  Dat is breder dan jeugd: Wmo-toegang en welzijn voor volwassenen zitten
 *  erin. Het is de best beschikbare benadering, geen jeugdpreventiebudget. */
export const VOORKANT_TAAKVELDEN = ['6.1', '6.2', '7.1'] as const;

/** Lasten aan de voorkant (× €1.000) uit één Iv3-levering, per klassiek
 *  taakveld en opgeteld. */
export function voorkantLasten(taakvelden: Record<string, Bedrag>,
  tv: Pick<Iv3Taakvelden, 'taakvelden'>): { totaal: number; per: Record<string, number> } {
  const per: Record<string, number> = Object.fromEntries(VOORKANT_TAAKVELDEN.map((c) => [c, 0]));
  for (const [code, d] of Object.entries(taakvelden)) {
    const ouder = tv.taakvelden[code]?.ouder ?? code;
    if (ouder in per) per[ouder] += d.l ?? 0;
  }
  return { totaal: Object.values(per).reduce((a, b) => a + b, 0), per };
}

/** De indeling van de jeugdlasten vanaf 2025, toen ambulant en verblijf elk
 *  een eigen reeks codes kregen. Voor eerdere jaren bestaat deze splitsing
 *  niet betrouwbaar (in 2023 schoof verblijf van 6.82 naar 6.72), dus dan
 *  geeft jeugdNaarSoort() null en geen schatting. */
export const JEUGD_SOORTEN: Record<string, string[]> = {
  ambulant: ['6.751', '6.752', '6.753'],
  verblijf: ['6.761', '6.762', '6.763'],
  pgb: ['6.792'],
  bescherming: ['6.821', '6.822'],
  beleid: ['6.92'],
};

export function jeugdNaarSoort(taakvelden: Record<string, Bedrag>, jaar: number): Record<string, number> | null {
  if (jaar < 2025) return null;
  const uit: Record<string, number> = {};
  for (const [soort, codes] of Object.entries(JEUGD_SOORTEN)) {
    uit[soort] = codes.reduce((a, c) => a + (taakvelden[c]?.l ?? 0), 0);
  }
  return uit;
}

// ── signalen.json ─────────────────────────────────────────────────────────
//
// Openbare signalen over de omgeving waarin kinderen opgroeien: CBS (armoede,
// schoolverlaters, verdachten), DUO (verzuim) en de GGD-monitor. Context bij
// de jeugdzorgcijfers, geen verklaring ervoor, en nooit één score.

export type Signaal = 'armoede' | 'armoede_langdurig' | 'vsv' | 'vsv_aantal'
  | 'verdachten_12_18' | 'verdachten_18_23' | 'verzuim_relatief' | 'verzuim_absoluut'
  | 'ggd_gezondheid' | 'ggd_gepest' | 'ggd_bingedrinken' | 'ggd_mentaal' | 'ggd_stress' | 'ggd_rondkomen';
export type SignaalGroep = 'armoede' | 'vsv' | 'verdachten' | 'verzuim' | 'ggd_jeugd' | 'ggd_jongvolwassenen';

export interface SignaalGebied {
  naam: string;
  soort: 'gemeente' | 'provincie' | 'land' | 'ggd';
  /** De GGD-regio waarin de gemeente valt (CBS-indeling). */
  ggdregio?: string;
  reeks: Partial<Record<Signaal, Record<string, number | null>>>;
  /** 95%-betrouwbaarheidsinterval van een GGD-steekproefcijfer: [onder, boven]. */
  interval?: Partial<Record<Signaal, Record<string, [number, number]>>>;
}

export interface SignalenData {
  schema: string;
  metadata: Metadata & {
    cbs_gewijzigd: Record<string, string>;
    perioden: Record<SignaalGroep, Periode[]>;
    velden: Record<string, Veld & { groep?: SignaalGroep }>;
  };
  gebieden: Record<string, SignaalGebied>;
}

export const laadSignalen = () => laadOpenData<SignalenData>('jeugd', 'signalen.json');

const GGD_JEUGD: Signaal[] = ['ggd_gezondheid', 'ggd_gepest', 'ggd_bingedrinken'];
export const signaalGroep = (s: Signaal): SignaalGroep =>
  (s.startsWith('armoede') ? 'armoede' : s.startsWith('vsv') ? 'vsv'
    : s.startsWith('verzuim') ? 'verzuim'
      : s.startsWith('ggd_') ? (GGD_JEUGD.includes(s) ? 'ggd_jeugd' : 'ggd_jongvolwassenen')
        : 'verdachten');

/** Het 95%-interval van een GGD-cijfer, of null. */
export function signaalInterval(d: SignalenData | null | undefined, code: string | null | undefined,
  s: Signaal, periode: string): [number, number] | null {
  return (code ? d?.gebieden[code]?.interval?.[s]?.[periode] : undefined) ?? null;
}

/** De laatste periode waarin dit gebied een gepubliceerde waarde heeft. */
export function laatsteSignaal(d: SignalenData | null | undefined, code: string | null | undefined,
  s: Signaal): { periode: Periode; waarde: number } | null {
  const reeks = code ? d?.gebieden[code]?.reeks[s] : undefined;
  if (!d || !reeks) return null;
  const perioden = d.metadata.perioden[signaalGroep(s)] ?? [];
  for (let i = perioden.length - 1; i >= 0; i--) {
    const v = reeks[perioden[i].code];
    if (v != null) return { periode: perioden[i], waarde: v };
  }
  return null;
}

/** Welke kant gunstig is, per signaal. Bij de meeste is lager gunstiger;
 *  bij ervaren (mentale) gezondheid hoger. De aantallen (vsv_aantal) en
 *  langdurige armoede staan niet op een kaart en krijgen geen oordeel. */
export const SIGNAAL_RICHTING: Partial<Record<Signaal, 'hoger' | 'lager'>> = {
  armoede: 'lager', vsv: 'lager', verdachten_12_18: 'lager', verdachten_18_23: 'lager',
  verzuim_relatief: 'lager', verzuim_absoluut: 'lager',
  ggd_gezondheid: 'hoger', ggd_gepest: 'lager', ggd_bingedrinken: 'lager', ggd_mentaal: 'hoger',
  ggd_stress: 'lager', ggd_rondkomen: 'lager',
};

export type SignaalOordeel = 'gunstiger' | 'ongunstiger' | 'gelijk';

/** Gunstiger, ongunstiger of gelijk aan de vergelijking, in de richting van
 *  het signaal. Eén regel voor de kaarten én de telling erboven:
 *  - Met een 95%-interval (GGD-steekproef): ligt de vergelijking erbinnen,
 *    dan is er geen aantoonbaar verschil ('gelijk'). Zo zei de kaart het al.
 *  - Zonder interval (CBS, DUO: tellingen): een verschil tot `marge` van de
 *    vergelijking (relatief, standaard 3%) telt als gelijk, net als op de
 *    andere sociale pagina's (oordeel in lib/sociaal.ts). Een gemeente is
 *    niet ongunstiger om een afrondingsverschil.
 *  null: geen cijfer, geen vergelijking of geen richting. */
export function signaalOordeel(eigen: number | null | undefined, ref: number | null | undefined,
  richting: 'hoger' | 'lager' | null | undefined, interval?: [number, number] | null,
  marge = 0.03): SignaalOordeel | null {
  if (eigen == null || ref == null || !richting) return null;
  if (interval) {
    if (ref >= interval[0] && ref <= interval[1]) return 'gelijk';
  } else if (Math.abs(eigen - ref) <= Math.abs(ref) * marge) {
    return 'gelijk';
  }
  return (eigen > ref) === (richting === 'hoger') ? 'gunstiger' : 'ongunstiger';
}

/** Mediaan met één decimaal; null bij een lege lijst. Voor groepen zonder
 *  eigen CBS-cijfer (Regio Amersfoort, gemeenten van dezelfde omvang). Bewust
 *  de mediaan en niet het gemiddelde: één grote stad trekt een gemiddelde van
 *  zeven gemeenten scheef, en een ongewogen gemiddelde van percentages is ook
 *  niet het percentage van de groep. */
export function mediaanVan(waarden: (number | null | undefined)[]): number | null {
  const s = waarden.filter((v): v is number => v != null).sort((a, b) => a - b);
  if (!s.length) return null;
  const m = s.length >> 1;
  return Math.round((s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2) * 10) / 10;
}

// ── streefwaarden.json: voorstel volgens een vaste regel ───────────────────
//
// Een streefwaarde is een bestuurlijke keuze. Dit is een VOORSTEL volgens één
// zichtbare regel, voor elke gemeente gelijk:
//   basis = gemiddelde van de laatste twee jaren t/m basis_tot (of één meting);
//   basis gunstiger dan, gelijk aan of binnen de marge van de vergelijking
//   → vasthouden op de basis; duidelijk ongunstiger → halverwege tussen
//   basis en vergelijking.
// De basis staat vast, zodat het doel niet meeschuift met de resultaten. Een
// vaste waarde van college of raad ('vast') gaat altijd voor.

export type Richting = 'hoger' | 'lager' | 'doel';
export type StreefEenheid = 'pct' | 'euro' | 'per10k';
export interface StreefSpec {
  id: string;
  label: string;
  richting: Richting;
  doel?: number;
  referentie: 'jeugdregio' | 'jeugdregio_mediaan' | 'nederland' | 'ggdregio' | 'doel';
  eenheid: StreefEenheid;
  marge: number | 'interval';
  waarom: string;
  bron: string;
}
export interface StreefData {
  schema: string;
  metadata: Metadata & {
    basis_tot: number;
    regel: string;
    geen_streefwaarde: { wat: string; waarom: string }[];
  };
  indicatoren: StreefSpec[];
  vast: Record<string, Record<string, number>>;
}
export const laadStreefwaarden = () => laadOpenData<StreefData>('jeugd', 'streefwaarden.json');

/** Eén punt van een reeks: het jaar (voor basis_tot), een label en de waarde. */
export interface Meting { jaar: number; label: string; waarde: number | null }

/** De basis (gemiddelde van de laatste twee gepubliceerde jaren t/m basisTot)
 *  en het nieuwste cijfer. Lege jaren tellen niet mee en worden niet geschat. */
export function basisEnActueel(reeks: Meting[], basisTot: number): {
  basis: number | null; basisLabel: string; actueel: Meting | null;
} {
  const met = reeks.filter((m) => m.waarde != null).sort((a, b) => a.jaar - b.jaar);
  const tot = met.filter((m) => m.jaar <= basisTot).slice(-2);
  const basis = tot.length ? tot.reduce((a, m) => a + (m.waarde as number), 0) / tot.length : null;
  return {
    basis,
    basisLabel: tot.map((m) => m.label).join(' en '),
    actueel: met.at(-1) ?? null,
  };
}

export type Stoplicht = 'pos' | 'mid' | 'neg' | 'grijs';
export interface StreefUitkomst {
  streef: number | null;
  regel: 'vasthouden' | 'halverwege' | 'doel' | 'vast' | 'geen';
  kleur: Stoplicht;
  oordeel: string;
}

const rondAf = (v: number, e: StreefEenheid) => (e === 'pct' ? Math.round(v * 10) / 10 : Math.round(v));

/** Het voorstel en het stoplicht voor één indicator. `marge` is de ruimte voor
 *  afronding of steekproefonzekerheid (bij GGD: halve breedte van het interval). */
export function streefwaarde(spec: Pick<StreefSpec, 'richting' | 'doel' | 'eenheid'>, invoer: {
  basis: number | null; referentie: number | null; actueel: number | null; marge: number | null; vast?: number;
}): StreefUitkomst {
  const { basis, referentie, actueel } = invoer;
  const marge = invoer.marge ?? 0;
  let streef: number | null;
  let regel: StreefUitkomst['regel'];
  if (invoer.vast != null) { streef = invoer.vast; regel = 'vast'; }
  else if (spec.richting === 'doel') { streef = spec.doel ?? null; regel = 'doel'; }
  else if (basis == null) { streef = null; regel = 'geen'; }
  // Gunstiger, gelijk, of een verschil kleiner dan de marge (ruis): vasthouden.
  else if (referentie == null || Math.abs(basis - referentie) <= marge
    || (spec.richting === 'hoger' ? basis >= referentie : basis <= referentie)) {
    streef = rondAf(basis, spec.eenheid); regel = 'vasthouden';
  } else { streef = rondAf(basis + (referentie - basis) / 2, spec.eenheid); regel = 'halverwege'; }

  if (streef == null) return { streef, regel, kleur: 'grijs', oordeel: 'geen basis om een voorstel op te bouwen' };
  if (actueel == null) return { streef, regel, kleur: 'grijs', oordeel: 'geen actueel cijfer' };
  // Hoeveel het nieuwste cijfer gunstiger is dan de streefwaarde (negatief = ongunstiger).
  const ruimte = spec.richting === 'doel' ? -Math.abs(actueel - streef)
    : spec.richting === 'hoger' ? actueel - streef : streef - actueel;
  const eps = 1e-9;
  if (spec.richting === 'doel') {
    if (-ruimte <= marge + eps) return { streef, regel, kleur: 'pos', oordeel: 'gehaald' };
    if (-ruimte <= 2 * marge + eps) return { streef, regel, kleur: 'mid', oordeel: 'net buiten de marge' };
    return { streef, regel, kleur: 'neg', oordeel: 'niet gehaald' };
  }
  if (ruimte >= -eps) return { streef, regel, kleur: 'pos', oordeel: 'gehaald' };
  if (ruimte >= -marge - eps) return { streef, regel, kleur: 'mid', oordeel: 'binnen de marge' };
  return { streef, regel, kleur: 'neg', oordeel: 'niet gehaald' };
}

/** De telling boven de streefwaardentabel: hoeveel indicatoren met een
 *  oordeel de streefwaarde halen. 'Binnen de marge' telt niet als gehaald en
 *  ook niet als niet gehaald; zonder oordeel (grijs) telt niet mee in het
 *  totaal, want daar valt niets te halen. */
export function telStreefwaarden(kleuren: Stoplicht[]): {
  gehaald: number; marge: number; nietGehaald: number; metOordeel: number; zonderOordeel: number;
} {
  const n = (k: Stoplicht) => kleuren.filter((x) => x === k).length;
  const gehaald = n('pos'); const marge = n('mid'); const nietGehaald = n('neg');
  return { gehaald, marge, nietGehaald, metOordeel: gehaald + marge + nietGehaald, zonderOordeel: n('grijs') };
}
