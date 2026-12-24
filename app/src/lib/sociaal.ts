// De gedeelde kern onder de domeinen met open data per gemeente: Wmo, Afval,
// Inclusie en Gezondheid (fetch_sociaal.py), en sinds 10-12-2026 Onderwijs,
// Vrije tijd, Wonen en Buitenruimte (fetch_domeinen.py).
//
// Waarom één bestand voor vier domeinen: ze delen één datacontract
// (scripts/fetch_sociaal.py schrijft ze alle vier in dezelfde vorm), één
// bronregister (data/sociaal/bronnen.json) en dezelfde twee kaarten. Wat per
// domein verschilt, is welke indicatoren een pagina toont en wat er bij staat;
// dat staat in de pagina's zelf.
//
// Zonder Vue: alles hier draait onder node --test (sociaal.test.ts).
import { landelijkeProvincie } from './landelijk.ts';
import { laadOpenData, OntbrekendeData, type Duiding } from './opendata.ts';

export { OntbrekendeData } from './opendata.ts';

export type Domein = 'wmo' | 'afval' | 'inclusie' | 'gezondheid' | 'onderwijs' | 'vrijetijd' | 'wonen' | 'buitenruimte';
export const DOMEIN_BESTANDEN: Record<Domein, string> = {
  wmo: 'wmo.json', afval: 'afval.json', inclusie: 'inclusie.json', gezondheid: 'gezondheid.json',
  onderwijs: 'onderwijs.json', vrijetijd: 'vrijetijd.json', wonen: 'wonen.json', buitenruimte: 'buitenruimte.json',
};

/** Welke kant gunstig is. null: geen oordeel (meer mantelzorg is niet goed of slecht). */
export type Richting = 'hoger' | 'lager' | null;

export interface SociaalVeld {
  label: string;
  eenheid: string;
  richting: Richting;
  duiding: Duiding;
  /** Een tweede duiding voor het verloop, als dat uit een andere bron komt (RIVM-modelschatting). */
  trend?: Duiding;
  groep?: string;
}

export interface SociaalPeriode { code: string; label: string }

export interface SociaalGebied {
  naam: string;
  soort: 'gemeente' | 'provincie' | 'land' | 'ggd';
  provincie?: string;
  slug?: string | null;
  ggdregio?: string;
  reeks: Record<string, Record<string, number | null>>;
  interval?: Record<string, Record<string, [number, number]>>;
  trend?: Record<string, Record<string, number | null>>;
}

export interface SociaalData {
  schema: string;
  metadata: {
    gegenereerd_op: string;
    domein: Domein;
    bron: string;
    toelichting: string;
    let_op: string;
    velden: Record<string, SociaalVeld>;
    /** Per indicator de perioden met een waarde; het verloop staat onder '<sleutel>@trend'. */
    perioden: Record<string, SociaalPeriode[]>;
  };
  gebieden: Record<string, SociaalGebied>;
  /** Waar inwoners naar school gaan, per soort onderwijs (nu alleen 'mbo'). */
  spreiding?: Record<string, Spreiding>;
}

export interface SpreidingBestemming { plaats: string; instellingen: string[]; reeks: Record<string, number> }
export interface Spreiding {
  bron: string;
  jaren: string[];
  toelichting: string;
  gemeenten: Record<string, {
    totaal: Record<string, number>;
    /** Aantal cellen dat de bron afschermde (1 tot 4 studenten elk), niet het aantal studenten. */
    afgeschermd: Record<string, number>;
    bestemmingen: SpreidingBestemming[];
  }>;
}

export interface GrensFeature {
  type: 'Feature';
  properties: { code: string; naam: string };
  geometry: unknown;
}
export interface GrenzenData {
  schema: string;
  type: 'FeatureCollection';
  features: GrensFeature[];
}

export interface BuurtVeld {
  label: string;
  eenheid: string;
  richting: Richting;
  /** Bij welk domein de indicator hoort; 'beide' voor inclusie én gezondheid. */
  domein: 'wmo' | 'inclusie' | 'gezondheid' | 'beide';
  duiding: Duiding;
}
export interface BuurtFeature {
  type: 'Feature';
  geometry: unknown;
  properties: { code: string; naam: string; inwoners: number | null; w: Record<string, number | null>; klein?: boolean };
}
export interface BuurtData {
  schema: string;
  metadata: { gegenereerd_op: string; indeling: number; min_inwoners?: number; bron: string; toelichting: string; velden: Record<string, BuurtVeld> };
  gemeente: { code: string; waarden: Record<string, number | null> };
  type: 'FeatureCollection';
  features: BuurtFeature[];
}

export interface Basisschool { code: string; naam: string; denominatie: string; reeks: Record<string, number>; prognose: Record<string, number> }
export interface BasisscholenData {
  schema: string;
  metadata: { gegenereerd_op: string; bron: string; toelichting: string; jaren: string[]; prognosejaren: string[] };
  gemeente: { code: string; naam: string };
  scholen: Basisschool[];
  totaal: Record<string, number>;
  prognose: Record<string, number>;
}

export const NEDERLAND = 'NL01';

// ── Loaders ───────────────────────────────────────────────────────────────

export const laadSociaal = (d: Domein) => laadOpenData<SociaalData>('sociaal', DOMEIN_BESTANDEN[d]);
export const laadGrenzen = (): Promise<GrenzenData> => laadOpenData<GrenzenData>('sociaal', 'gemeenten.json');

const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const GM = /^GM\d{4}$/;

/** data/buurten/index.json: wat de buurtcijfers van alle gemeenten betekenen. */
export interface BuurtIndex {
  metadata: BuurtData['metadata'];
  jaren: number[];
  indicatoren: Record<string, { label: string; eenheid: string; hoog_is_slecht: boolean }>;
}
/** Per indicator een waarde per jaar, in de volgorde van BuurtIndex.jaren. */
export type Reeks = Record<string, (number | null)[]>;
export interface BuurtReeks { gemeente: { code: string; reeks: Reeks }; buurten: Record<string, Reeks> }

const buurtbestand = async <T>(soort: 'kaart' | 'reeks', code: string): Promise<T | null> => {
  // De code eerst toetsen: een pad ontstaat nooit uit ongecontroleerde tekst.
  if (!GM.test(code)) throw new Error(`'${code}' is geen gemeentecode`);
  try { return await laadOpenData<T>('buurten', `${soort}/${code}.json`); }
  catch (e) { if (e instanceof OntbrekendeData) return null; throw e; }
};
export const laadBuurtIndex = () => laadOpenData<BuurtIndex>('buurten', 'index.json');
export const laadBuurtReeks = (code: string) => buurtbestand<BuurtReeks>('reeks', code);

/** De buurtgrenzen met de laatste cijfers van één gemeente. null als het bestand
 *  er (nog) niet is. */
export async function laadBuurten(code: string): Promise<BuurtData | null> {
  const [kaart, index] = await Promise.all([
    buurtbestand<Omit<BuurtData, 'metadata'>>('kaart', code), laadBuurtIndex()]);
  return kaart && { ...kaart, metadata: index.metadata };
}

const scholenCache = new Map<string, Promise<BasisscholenData | null>>();

/** De basisscholen van één gemeente (DUO). null als het bestand er niet is. */
export function laadBasisscholen(slug: string): Promise<BasisscholenData | null> {
  if (!SLUG.test(slug)) return Promise.reject(new Error(`'${slug}' is geen gemeente`));
  if (!scholenCache.has(slug)) {
    const p = (async () => {
      const r = await fetch(landelijkeProvincie() ? `/data/landelijk/basisscholen/${slug}.json` : `/data/gemeenten/${slug}/basisscholen.json`, { cache: 'no-cache' });
      if (r.status === 404) return null;
      if (!r.ok) throw new Error(`de basisscholen konden niet worden geladen (${r.status})`);
      return r.json() as Promise<BasisscholenData>;
    })();
    scholenCache.set(slug, p);
    p.catch(() => scholenCache.delete(slug));
  }
  return scholenCache.get(slug)!;
}

// ── Rekenregels ───────────────────────────────────────────────────────────

/** De kern van de basisscholen: het laatste teljaar, vijf en tien jaar
 *  vooruit in de prognose (of het verste jaar dat er is), en per school
 *  dezelfde kolommen. null zonder telling. */
export function basisscholenKern(d: BasisscholenData | null | undefined) {
  if (!d) return null;
  const jaren = Object.keys(d.totaal).sort();
  const nu = jaren.at(-1);
  if (!nu) return null;
  const pj = Object.keys(d.prognose).sort();
  const kies = (n: number) => {
    const doel = String(Number(nu) + n);
    return pj.includes(doel) ? doel : pj.filter((j) => j <= doel).at(-1) ?? null;
  };
  const vijf = kies(5);
  const tien = kies(15) === vijf ? null : kies(15);
  const terug = jaren.includes(String(Number(nu) - 10)) ? String(Number(nu) - 10) : jaren[0];
  return {
    nu, terug, vijf, tien, aantal: d.scholen.length, totaal: d.totaal[nu],
    totaalTerug: d.totaal[terug] ?? null,
    totaalVijf: vijf ? d.prognose[vijf] ?? null : null, totaalTien: tien ? d.prognose[tien] ?? null : null,
    scholen: d.scholen.map((s) => ({
      naam: s.naam, denominatie: s.denominatie, terug: s.reeks[terug] ?? null, nu: s.reeks[nu] ?? null,
      vijf: vijf ? s.prognose[vijf] ?? null : null, tien: tien ? s.prognose[tien] ?? null : null,
    })).sort((a, b) => (b.nu ?? 0) - (a.nu ?? 0)),
  };
}

/** De waarde van één gebied, indicator en periode; null als die er niet is. */
export function sociaalWaarde(d: SociaalData | null | undefined, code: string | null | undefined,
  ind: string, periode: string): number | null {
  if (!d || !code) return null;
  return d.gebieden[code]?.reeks[ind]?.[periode] ?? null;
}

/** De laatste periode waarin dit gebied een waarde heeft. */
export function laatste(d: SociaalData | null | undefined, code: string | null | undefined, ind: string):
  { periode: SociaalPeriode; waarde: number } | null {
  if (!d || !code) return null;
  const ps = d.metadata.perioden[ind] ?? [];
  for (let i = ps.length - 1; i >= 0; i--) {
    const v = sociaalWaarde(d, code, ind, ps[i].code);
    if (v != null) return { periode: ps[i], waarde: v };
  }
  return null;
}

/** De laatste periode waarin minstens één van de gegeven gebieden een waarde
 *  heeft: het jaar van de regiokaart. Zo kleurt de kaart niet grijs alleen
 *  omdat één gemeente al een nieuwer cijfer heeft dan de rest. */
export function laatsteGedeeld(d: SociaalData | null | undefined, ind: string, codes: string[], minimaal = 0.5):
  SociaalPeriode | null {
  if (!d) return null;
  const ps = d.metadata.perioden[ind] ?? [];
  for (let i = ps.length - 1; i >= 0; i--) {
    const n = codes.filter((c) => sociaalWaarde(d, c, ind, ps[i].code) != null).length;
    if (codes.length && n / codes.length >= minimaal) return ps[i];
  }
  return null;
}

export function mediaan(waarden: (number | null | undefined)[]): number | null {
  const v = waarden.filter((x): x is number => x != null && Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  const m = Math.floor(v.length / 2);
  return v.length % 2 ? v[m] : Math.round(((v[m - 1] + v[m]) / 2) * 10) / 10;
}

/** Ligt het vergelijkingscijfer buiten het 95%-interval van de gemeente? */
export function buitenInterval(iv: [number, number] | null | undefined, ref: number | null | undefined): boolean | null {
  if (!iv || ref == null) return null;
  return ref < iv[0] || ref > iv[1];
}

/** Gunstig, ongunstig of gelijk ten opzichte van een vergelijking, in de
 *  richting van de indicator. Een verschil kleiner dan `marge` (relatief) telt
 *  als gelijk: een gemeente is niet 'slechter' om 0,1 procentpunt. */
export function oordeel(eigen: number | null | undefined, ref: number | null | undefined, richting: Richting,
  marge = 0.03): 'gunstig' | 'ongunstig' | 'gelijk' | null {
  if (eigen == null || ref == null || richting == null) return null;
  const drempel = Math.abs(ref) * marge;
  if (Math.abs(eigen - ref) <= drempel) return 'gelijk';
  const hoger = eigen > ref;
  return (richting === 'hoger') === hoger ? 'gunstig' : 'ongunstig';
}

/** De telling boven de kaarten van een thema: bij hoeveel indicatoren de
 *  gemeente gunstiger, vergelijkbaar of ongunstiger ligt. Indicatoren zonder
 *  oordeel (geen richting, geen vergelijking) tellen niet mee. De vergelijking
 *  heet bij naam als alle kaarten dezelfde gebruiken. null zonder één oordeel. */
export function oordeelTelling(kaarten: { oordeel: string | null; refNaam?: string | null }[]) {
  const met = kaarten.filter((k) => k.oordeel === 'gunstig' || k.oordeel === 'ongunstig' || k.oordeel === 'gelijk');
  if (!met.length) return null;
  const n = (o: string) => met.filter((k) => k.oordeel === o).length;
  const namen = new Set(met.map((k) => k.refNaam ?? ''));
  return {
    totaal: met.length, gunstig: n('gunstig'), gelijk: n('gelijk'), ongunstig: n('ongunstig'),
    ref: namen.size === 1 ? [...namen][0] || null : null,
  };
}

/** De telling als zin, zonder nullen: "bij 0 ongunstiger" leest als een
 *  conclusie die er niet is. */
export function tellingZin(t: ReturnType<typeof oordeelTelling>, naam: string): string | null {
  if (!t) return null;
  const ref = t.ref ?? 'de vergelijking op de kaart';
  const cijfers = t.totaal === 1 ? 'het ene cijfer' : `de ${t.totaal} cijfers`;
  if (!t.gunstig && !t.ongunstig) {
    return t.totaal === 1 ? `Bij het ene cijfer met een vergelijking ligt ${naam} vergelijkbaar met ${ref}.`
      : `Bij alle ${t.totaal} cijfers met een vergelijking ligt ${naam} vergelijkbaar met ${ref}.`;
  }
  // Gaat alles dezelfde kant op, dan zegt "bij beide" of "bij alle" het in één woord.
  for (const [n, woord] of [[t.ongunstig, 'ongunstiger'], [t.gunstig, 'gunstiger']] as const) {
    if (n === t.totaal) {
      const wie = n === 1 ? 'het ene cijfer met een vergelijking' : n === 2 ? 'beide cijfers met een vergelijking' : `alle ${n} cijfers met een vergelijking`;
      return `Bij ${wie} ligt ${naam} ${woord} dan ${ref}.`;
    }
  }
  const delen: string[] = [];
  if (t.ongunstig) delen.push(`${t.ongunstig} ongunstiger`);
  if (t.gunstig) delen.push(`${t.gunstig} gunstiger`);
  const kern = delen.map((d) => `bij ${d}`).join(' en ');
  const rest = t.gelijk ? `; bij ${t.gelijk} is er geen duidelijk verschil` : '';
  return `Van ${cijfers} met een vergelijking ligt ${naam} ${kern} dan ${ref}${rest}.`;
}

/** Klassegrenzen voor een kaart: kwantielen over de waarden die er zijn,
 *  zonder dubbele grenzen. Bij minder verschillende waarden dan klassen
 *  worden het er minder; een kaart met vijf klassen voor drie getallen
 *  suggereert een spreiding die er niet is. */
export function klassen(waarden: (number | null | undefined)[], aantal = 5): number[] {
  const v = waarden.filter((x): x is number => x != null && Number.isFinite(x)).sort((a, b) => a - b);
  if (v.length < 2) return [];
  const grenzen: number[] = [];
  for (let i = 1; i < aantal; i++) {
    const g = v[Math.min(v.length - 1, Math.floor((i * v.length) / aantal))];
    if (g > v[0] && !grenzen.includes(g)) grenzen.push(g);
  }
  return grenzen;
}

/** In welke klasse (0 … grenzen.length) een waarde valt. */
export function klasseVan(w: number, grenzen: number[]): number {
  let k = 0;
  while (k < grenzen.length && w >= grenzen[k]) k++;
  return k;
}

/** Hoort Iv3-code `code` bij taakveld `tv`? Een lettervariant (6.71a) telt
 *  mee bij zijn taakveld, net als in naarKlassiek() in iv3.ts. */
export const hoortBij = (code: string, tv: string) =>
  code === tv || (code.startsWith(tv) && /^[a-z]$/.test(code.slice(tv.length)));

/** Euro's per inwoner uit Iv3 (× €1.000), voor een set taakvelden. null als
 *  er niets geleverd is of het inwonertal ontbreekt. Baten tellen niet mee:
 *  dit zijn de lasten, zoals op de jeugdkostenpagina. */
export function lastenPerInwoner(taakvelden: Record<string, { l: number; b: number }> | null | undefined,
  codes: readonly string[], inwoners: number | null | undefined, soort: 'l' | 'b' = 'l'): number | null {
  if (!taakvelden || !inwoners || !(inwoners > 0)) return null;
  let som = 0;
  let gevonden = false;
  for (const [code, d] of Object.entries(taakvelden)) {
    if (codes.some((c) => hoortBij(code, c))) {
      som += d[soort] ?? 0;
      gevonden = true;
    }
  }
  return gevonden ? Math.round((som * 1000) / inwoners) : null;
}

/** Kostendekkendheid: baten als percentage van de lasten. */
export function dekking(taakvelden: Record<string, { l: number; b: number }> | null | undefined,
  codes: readonly string[]): number | null {
  if (!taakvelden) return null;
  let l = 0;
  let b = 0;
  for (const [code, d] of Object.entries(taakvelden)) {
    if (codes.some((c) => hoortBij(code, c))) { l += d.l ?? 0; b += d.b ?? 0; }
  }
  return l > 0 ? Math.round((b / l) * 1000) / 10 : null;
}

/** De spreiding van één gemeente in het laatste jaar: per plaats het aantal
 *  en het aandeel van wat de bron zichtbaar telt, en hoeveel er buiten beeld
 *  kan blijven (afgeschermde cellen × 1 tot 4). null zonder cijfers. */
export function spreidingVan(sp: Spreiding | null | undefined, code: string | null | undefined) {
  const g = code ? sp?.gemeenten[code] : undefined;
  const jaar = sp?.jaren[sp.jaren.length - 1];
  if (!g || !jaar) return null;
  const totaal = g.totaal[jaar] ?? 0;
  if (!(totaal > 0)) return null;
  const cellen = g.afgeschermd[jaar] ?? 0;
  const eerste = sp!.jaren[0];
  return {
    jaar, eerste, totaal, cellen, verborgen: [cellen, cellen * 4] as [number, number],
    rijen: g.bestemmingen.map((b) => ({
      plaats: b.plaats, instellingen: b.instellingen, aantal: b.reeks[jaar] ?? 0, toen: b.reeks[eerste] ?? 0,
      aandeel: Math.round(((b.reeks[jaar] ?? 0) / totaal) * 100),
    })),
  };
}

/** Een getal in de eenheid van het veld, op zijn Nederlands. */
export function toon(v: number | null | undefined, eenheid: string): string {
  if (v == null) return '—';
  const nl = (n: number, d = 0) => n.toLocaleString('nl-NL', { minimumFractionDigits: d, maximumFractionDigits: d });
  if (eenheid.startsWith('%')) return `${nl(v, 1)}%`;
  if (eenheid === 'km') return `${nl(v, 1)} km`;
  if (eenheid.startsWith('kg')) return `${nl(v, 0)} kg`;
  if (eenheid.startsWith('euro')) return `€ ${nl(v, 0)}`;
  if (eenheid.startsWith('× €1.000')) return `€ ${nl(v / 1000, 1)} mln`;
  return nl(v, Number.isInteger(v) ? 0 : 1);
}

/** De spreiding van één buurtindicator: de buurt met de hoogste en de laagste
 *  waarde, en hoeveel buurten geen cijfer hebben. Buurten met te weinig
 *  inwoners (klein) tellen niet mee als hoogste of laagste. Minder dan twee
 *  buurten met een cijfer: null, want dan valt er niets te vergelijken. */
export function buurtSpreiding(features: BuurtFeature[], veld: string):
  { hoog: { naam: string; w: number }; laag: { naam: string; w: number }; metCijfer: number; zonder: number } | null {
  const met = features.filter((f) => !f.properties.klein && f.properties.w[veld] != null)
    .map((f) => ({ naam: f.properties.naam, w: f.properties.w[veld] as number }))
    .sort((a, b) => b.w - a.w || a.naam.localeCompare(b.naam, 'nl'));
  if (met.length < 2) return null;
  return { hoog: met[0], laag: met.at(-1)!, metCijfer: met.length, zonder: features.length - met.length };
}

/** De kernzin boven de buurtkaart. */
export function buurtZin(label: string, eenheid: string, sp: ReturnType<typeof buurtSpreiding>, gemeente: number | null): string {
  if (!sp) return '';
  const geheel = gemeente != null ? ` De gemeente als geheel: ${toon(gemeente, eenheid)}.` : '';
  const zonder = sp.zonder ? ` ${sp.zonder} ${sp.zonder === 1 ? 'buurt heeft' : 'buurten hebben'} geen cijfer.` : '';
  return `${label}: het hoogst in ${sp.hoog.naam} (${toon(sp.hoog.w, eenheid)}), het laagst in ${sp.laag.naam} (${toon(sp.laag.w, eenheid)}).${geheel}${zonder}`;
}
