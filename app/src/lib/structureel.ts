// Structureel saldo: typen en pure rekenhulpen voor pages/Structureel.vue.
//
// De sectie STRUCTUREEL wordt gemaakt door scripts/genereer_structureel.mjs:
// een register met de hand uit de P&C-stukken (data/structureel/<slug>.json)
// plus een afleiding uit de Iv3-levering. Deze module rekent niets opnieuw uit
// wat daar al staat; ze zet het alleen in de vorm die de pagina nodig heeft.
//
// Bedragen × € 1.000. Een saldo is baten min lasten: positief is voordelig.
// Een afwijking in netto lasten (de clusters en kostensoorten) is het
// omgekeerde: positief is duurder dan geraamd. De pagina zegt dat bij elke tabel.

/** Verwijzing naar de vindplaats in een P&C-stuk. */
export interface Vindplaats { doc: string; regel?: number | string }

export interface Vintage {
  id: string;
  document: string;
  soort: 'kaderbrief' | 'kadernota' | 'begroting';
  periode: string;
  /** Het saldo zoals het document het presenteert, per jaar. */
  saldo: Record<string, number>;
  /** Het BBV-structurele begrotingssaldo, als het document het geeft. */
  structureel?: Record<string, number> | null;
  toelichting?: string;
  bron?: Vindplaats;
}

export interface Correctie { naam: string; bedrag: number; bron?: Vindplaats }

/** Het rekeningresultaat in de opdeling die de jaarstukken zelf maken:
 *  vóór bestemming = normale bedrijfsvoering + grondbedrijf + incidenteel. */
export interface RekeningJaar {
  /** Resultaat na bestemming (het "rekeningresultaat"). */
  resultaat: number;
  resultaat_voor_bestemming?: number | null;
  grondbedrijf?: number | null;
  /** Saldo van de incidentele baten en lasten, zonder grondbedrijf. */
  incidenteel?: number | null;
  /** "Saldo normale bedrijfsvoering" zoals de jaarstukken het noemen. */
  normale_bedrijfsvoering?: number | null;
  /** Kengetal structurele exploitatieruimte als bedrag: (B − A) + (D − C). */
  exploitatieruimte?: number | null;
  /** Correcties van Begrotingsblik: posten die de jaarstukken incidenteel
   *  noemen maar elk jaar terugkeren, of omgekeerd. Een analyse, geen feit. */
  correcties?: Correctie[];
  bron?: Vindplaats;
}

export interface Patroon {
  soort: 'te_laag_geraamd' | 'te_hoog_geraamd' | 'wisselend' | 'geen';
  jaren_boven: number;
  jaren_onder: number;
  jaren: number;
  gemiddeld: number;
  gemiddeld_laatste4: number;
}

/** De regel van patroon() in scripts/genereer_structureel.mjs, voor een reeks die
 *  pas op de pagina ontstaat. scripts/patroon.test.mjs legt de twee naast elkaar. */
export function patroonVan(verschil: Record<string, number>, basis: Record<string, number>): Patroon {
  const jaren = Object.keys(verschil).sort();
  const telt = jaren.filter((j) => Math.abs(verschil[j]) > Math.max(75, 0.03 * Math.abs(basis[j] ?? 0)));
  const boven = telt.filter((j) => verschil[j] > 0).length;
  const onder = telt.filter((j) => verschil[j] < 0).length;
  const gem = (js: string[]) => (js.length ? Math.round(js.reduce((t, j) => t + verschil[j], 0) / js.length) : 0);
  const n = jaren.length;
  const genoeg = Math.ceil(0.7 * n);
  const soort = boven >= genoeg ? 'te_laag_geraamd' : onder >= genoeg ? 'te_hoog_geraamd'
    : boven + onder >= Math.ceil(n / 2) ? 'wisselend' : 'geen';
  return { soort, jaren_boven: boven, jaren_onder: onder, jaren: n, gemiddeld: gem(jaren), gemiddeld_laatste4: gem(jaren.slice(-4)) };
}

export interface Reeks {
  id: string;
  naam: string;
  prim: Record<string, number>;
  rek: Record<string, number>;
  verschil: Record<string, number>;
  patroon: Patroon;
  dekking?: boolean;
  samen?: boolean;
  codes?: string[];
  categorieen?: string[];
  toelichting?: string | null;
}

export interface KettingJaar {
  prim: number | null;
  prim_voor_bestemming: number | null;
  rek: number | null;
  rek_voor_bestemming: number | null;
  rek_reserves: number | null;
}

export interface Conclusie { kop: string; tekst: string }

export interface Structureel {
  schema: 'structureel/1';
  duiding: { wat: string; hoe: string; peildatum: string; bron: string; eenheid: string; let_op?: string };
  bron: { register: Record<string, { titel: string; bestand?: string; url?: string }>;
    iv3: { gemeentecode: string; tabellen: Record<string, string>; bestand: string } | null };
  rekening: Record<string, RekeningJaar>;
  begrotingNW: Record<string, { saldo: number; bron?: Vindplaats }>;
  vintages: Vintage[];
  /** Wat de najaarsnota's zelf zeggen over het saldo zonder Oekraïne. */
  rapportages?: { jaar: string; titel: string; saldo: number; oekraine: number; zonder_oekraine: number;
    berekend?: boolean; bron?: Vindplaats }[];
  maatregelen?: { naam: string; bedragen: Record<string, number>; bron?: Vindplaats }[];
  conclusies: Conclusie[];
  /** False als de saldi uit de stukken en de conclusies (nog) niet met de hand
   *  zijn overgenomen: dan alleen wat uit Iv3 en het rekenmodel volgt. */
  handwerk?: boolean;
  /** Opmerkingen per jaar bij de ketting (tegenstrijdige bronnen e.d.). */
  noten?: Record<string, string>;
  iv3: { jaren: string[]; ketting: Record<string, KettingJaar>; clusters: Reeks[]; kostensoorten: Reeks[] } | null;
  /** Naast de rijksverdeling en andere gemeenten (Iv3 en rekenmodel BZK). */
  vergelijk?: Vergelijk | null;
}

// ── Vergelijking met de rijksverdeling en met andere gemeenten ────────────

export interface Kwartielen { p25: number; mediaan: number; p75: number; n: number }

/** Eén cluster in één jaar. Bedragen × € 1.000, per inwoner in hele euro's.
 *  ratio = netto lasten / algemene uitkering voor dat cluster. */
export interface AuWaarde {
  netto: number; au: number; rijk: number;
  netto_pi: number; au_pi: number; ratio: number | null;
}

export interface AuCluster {
  id: string;
  naam: string;
  codes: string[];
  toelichting?: string | null;
  eigen: Record<string, AuWaarde | null>;
  groep: Record<string, { ratio: Kwartielen | null; netto_pi: Kwartielen | null }>;
  alle: Record<string, { ratio: Kwartielen | null; rang: number | null; netto_pi: Kwartielen | null }>;
  buren: { naam: string; ratio: number | null; netto_pi: number | null }[];
}

export interface RamingTelling { pi: Kwartielen | null; te_laag: number; te_hoog: number; n: number }

export interface RamingVergelijk {
  id: string;
  naam: string;
  dekking: boolean;
  /** Gemiddelde afwijking rekening − primitief per inwoner, laatste vier jaar. */
  eigen: { pi: number | null; soort: Patroon['soort'] | null };
  groep: RamingTelling;
  alle: RamingTelling & { rang: number | null };
}

export interface Specifiek {
  taakveld: string;
  naam: string;
  toelichting?: string | null;
  jaren: Record<string, { soort: 'jaarrekening' | 'begroting'; rijk: number; lasten: number; netto: number }>;
}

export interface Vergelijk {
  groep: { regel: 'omvang' | 'vast'; jaar: string | null; inwoners: number | null; omvang: number[]; gemeenten: string[] };
  /** Aantal andere gemeenten in de vergelijking. */
  aantal: number;
  au: {
    jaren: { jaar: string; soort: 'jaarrekening' | 'begroting'; circulaire: string; blad: string; bestand: string }[];
    laatste_rekening: string | null;
    clusters: AuCluster[];
    totaal: AuCluster;
  };
  raming: { jaren: string[]; drempel_pi: number; clusters: RamingVergelijk[] };
  specifiek: Specifiek[];
}

/** Hoe ver een verhouding van de mediaan van de vergelijkbare gemeenten mag
 *  liggen voor "gelijk": 0,15 (15% van de rijksverdeling). */
export const RATIO_MARGE = 0.15;

export type Positie = 'hoger' | 'lager' | 'gelijk' | null;

/** Ligt de eigen verhouding duidelijk boven of onder de vergelijkbare gemeenten? */
export function positie(eigen: number | null | undefined, mediaan: number | null | undefined): Positie {
  if (eigen == null || mediaan == null) return null;
  if (eigen - mediaan >= RATIO_MARGE) return 'hoger';
  if (mediaan - eigen >= RATIO_MARGE) return 'lager';
  return 'gelijk';
}

/** Is het eigen ramingspatroon gewoon (de meerderheid van de andere gemeenten
 *  heeft hetzelfde) of eigen? Null bij geen of een wisselend patroon. */
export function ramingGewoon(r: RamingVergelijk): 'gewoon' | 'eigen' | null {
  const s = r.eigen.soort;
  if (s !== 'te_laag_geraamd' && s !== 'te_hoog_geraamd') return null;
  const zelfde = s === 'te_laag_geraamd' ? r.alle.te_laag : r.alle.te_hoog;
  return r.alle.n && zelfde / r.alle.n >= 0.5 ? 'gewoon' : 'eigen';
}

/** De AU-clusters gesorteerd op hoe ver ze boven de vergelijkbare gemeenten
 *  uitkomen in een jaar (grootste verschil eerst). */
export function sorteerAu(c: AuCluster[], jaar: string): AuCluster[] {
  const d = (x: AuCluster) => (x.eigen[jaar]?.ratio ?? 0) - (x.groep[jaar]?.ratio?.mediaan ?? 0);
  return [...c].sort((a, b) => d(b) - d(a));
}

/** De vier momenten waarop een begrotingsjaar een saldo krijgt. */
export interface KettingRij {
  jaar: string;
  /** Het eerste jaar van de kaderbrief/kadernota voor dit begrotingsjaar. */
  kader: number | null;
  kaderDoc: string | null;
  prim: number | null;
  nw: number | null;
  rek: number | null;
}

/** Per begrotingsjaar: kaderbrief → primitieve begroting → na wijziging →
 *  jaarrekening. De primitieve begroting en de rekening komen uit Iv3; waar
 *  Iv3 voor de primitieve begroting nog niets heeft, het eerste jaar van de
 *  begroting zelf. */
export function ketting(s: Structureel): KettingRij[] {
  const jaren = new Set<string>([
    ...Object.keys(s.iv3?.ketting ?? {}),
    ...Object.keys(s.begrotingNW ?? {}),
    ...Object.keys(s.rekening ?? {}),
    ...s.vintages.map((v) => eersteJaar(v)).filter((j): j is string => !!j),
  ]);
  return [...jaren].sort().map((jaar) => {
    const kader = s.vintages.find((v) => (v.soort === 'kaderbrief' || v.soort === 'kadernota') && eersteJaar(v) === jaar);
    const begroting = s.vintages.find((v) => v.soort === 'begroting' && eersteJaar(v) === jaar);
    const iv = s.iv3?.ketting?.[jaar];
    return {
      jaar,
      kader: kader ? kader.saldo[jaar] ?? null : null,
      kaderDoc: kader?.document ?? null,
      prim: iv?.prim ?? (begroting ? begroting.saldo[jaar] ?? null : null),
      nw: s.begrotingNW?.[jaar]?.saldo ?? null,
      rek: iv?.rek ?? s.rekening?.[jaar]?.resultaat ?? null,
    };
  });
}

/** Het eerste begrotingsjaar van een document ("2027-2030" → "2027"). */
export function eersteJaar(v: Pick<Vintage, 'periode'>): string | null {
  return v.periode.match(/^(\d{4})/)?.[1] ?? null;
}

/** Alle jaren die in de vintages voorkomen, gesorteerd. */
export function vintageJaren(v: Vintage[]): string[] {
  return [...new Set(v.flatMap((x) => Object.keys(x.saldo)))].sort();
}

/** De kerncijfers voor het antwoord bovenaan. Alleen jaren met een rekening. */
export function kern(rijen: KettingRij[], vanaf: string) {
  const met = rijen.filter((r) => r.jaar >= vanaf && r.rek != null);
  const som = (f: (r: KettingRij) => number | null) => met.reduce((t, r) => t + (f(r) ?? 0), 0);
  const kaderJaren = rijen.filter((r) => r.kader != null);
  return {
    jaren: met.map((r) => r.jaar),
    rekeningTotaal: som((r) => r.rek),
    rekeningGemiddeld: met.length ? Math.round(som((r) => r.rek) / met.length) : null,
    rekeningTekorten: met.filter((r) => (r.rek ?? 0) < 0).length,
    primGemiddeld: met.length ? Math.round(som((r) => r.prim) / met.length) : null,
    kaderTekorten: kaderJaren.filter((r) => (r.kader ?? 0) < 0).length,
    kaderAantal: kaderJaren.length,
  };
}

/** Het structurele rekeningresultaat volgens de jaarstukken: de normale
 *  bedrijfsvoering, of als die er niet staat vóór bestemming − grondbedrijf −
 *  incidenteel. Null als er te weinig is om het te bepalen. */
export function structureelResultaat(r: RekeningJaar): number | null {
  if (r.normale_bedrijfsvoering != null) return r.normale_bedrijfsvoering;
  if (r.resultaat_voor_bestemming == null || r.incidenteel == null) return null;
  return r.resultaat_voor_bestemming - (r.grondbedrijf ?? 0) - r.incidenteel;
}

/** De normale bedrijfsvoering na de correcties van Begrotingsblik. */
export function gecorrigeerd(r: RekeningJaar): number | null {
  const basis = structureelResultaat(r);
  if (basis == null || !r.correcties?.length) return null;
  return basis + r.correcties.reduce((t, c) => t + c.bedrag, 0);
}

export const PATROON_TEKST: Record<Patroon['soort'], string> = {
  te_laag_geraamd: 'structureel te laag geraamd',
  te_hoog_geraamd: 'structureel ruim geraamd',
  wisselend: 'wisselend',
  geen: 'volgens raming',
};

/** Sorteer reeksen: eerst de structurele patronen, dan op gemiddelde van de
 *  laatste vier jaar (grootste afwijking eerst). */
export function sorteerReeksen(r: Reeks[]): Reeks[] {
  const gewicht = (p: Patroon) => (p.soort === 'te_laag_geraamd' || p.soort === 'te_hoog_geraamd' ? 0 : p.soort === 'wisselend' ? 1 : 2);
  return [...r].sort((a, b) => gewicht(a.patroon) - gewicht(b.patroon)
    || Math.abs(b.patroon.gemiddeld_laatste4) - Math.abs(a.patroon.gemiddeld_laatste4));
}
