// De rekenkern onder het blok "Naast vergelijkbare gemeenten" op Benchmark
// regio. Geen Vue erin, zodat node --test hem kan draaien (zie buren.test.ts).
//
// De vraag die het blok beantwoordt: welke verschillen met de buren zijn
// echt? De taakveldbenchmark daarboven zet bruto lasten van één jaar naast
// elkaar; daarin tellen grondverkopen, doorbelastingen en rijksvergoedingen
// mee als kosten, en schommelt een jaar met een incident. Hier daarom:
//
// * Netto: lasten min baten per inwoner. Een grondexploitatie met verkopen
//   ertegenover is netto bijna nul; een rijksvergoeding op een taakveld drukt
//   het netto bedrag en dat is precies wat je wilt zien.
// * Over meerdere jaren: het gemiddelde van de laatste jaarrekeningen die de
//   eigen gemeente én de buur allebei hebben.
// * Tegen de mediaan van de buren, niet het gemiddelde: met zeven buren
//   trekt één uitschieter een gemiddelde scheef.
// * Bestuur en ondersteuning gesplitst: wat de organisatie kost (0.1-0.4,
//   0.8, 0.9) apart van de dekkingsmiddelen en reserves (0.5, 0.6x, 0.7,
//   0.10, 0.11). Die laatste zijn geen beleidskosten en zouden het verschil
//   in bestuur anders overstemmen.
//
// De signalen zijn bewust eenvoudig en uitlegbaar: buiten de spreiding van
// de buren, een afwijking van minstens een vijfde, of een verschil dat per
// jaar van teken wisselt. Het blok zegt wáár een verschil zit en waaraan het
// geld opging; waaróm staat in de eigen stukken.
import type { Bedrag, Iv3Gemeente, Iv3GemeenteInfo, Iv3Index, Iv3Taakvelden } from './iv3.ts';
import { laadOpenData } from './opendata.ts';

type Indeling = Pick<Iv3Taakvelden, 'taakvelden' | 'hoofdgroepen'>;

// ── Groepen ───────────────────────────────────────────────────────────────

/** Bestuur en organisatie: de klassieke taakvelden van hoofdgroep 0 die
 *  kosten van de organisatie zijn. De rest van hoofdgroep 0 is dekking. */
export const ORGANISATIE = new Set(['0.1', '0.2', '0.3', '0.4', '0.8', '0.9']);

export interface Groep { id: string; naam: string }

/** De groepen in weergavevolgorde. 'dekking' staat los: geen signaal. */
export function groepen(tv: Indeling): Groep[] {
  const uit: Groep[] = [{ id: 'org', naam: 'Bestuur en organisatie' }];
  for (const [nr, naam] of Object.entries(tv.hoofdgroepen)) if (nr !== '0') uit.push({ id: nr, naam });
  return uit;
}
export const DEKKING: Groep = { id: 'dekking', naam: 'Dekkingsmiddelen en reserves' };

export function klassiekVan(code: string, tv: Indeling): string {
  return tv.taakvelden[code]?.ouder ?? code;
}

export function groepVan(code: string, tv: Indeling): string {
  const hoofd = tv.taakvelden[code]?.hoofdgroep ?? code.split('.')[0];
  if (hoofd !== '0') return hoofd;
  return ORGANISATIE.has(klassiekVan(code, tv)) ? 'org' : 'dekking';
}

// ── De buren kiezen ───────────────────────────────────────────────────────

/** Vergelijkbare omvang: een vijfde tot twee vijfde kleiner of groter. */
export const OMVANG = [0.6, 1.4] as const;

/** Hoe de buren gekozen worden als er geen vaste lijst of regio is
 * : op omvang, op dezelfde stedelijkheidsklasse, of op allebei. */
export type Groepering = 'omvang' | 'stedelijk' | 'omvang-stedelijk';

export interface Burenkeuze {
  buren: Iv3GemeenteInfo[];
  bron: Groepering | 'vast';
  /** De stedelijkheidsklasse van de eigen gemeente, als die meetelde. */
  klasse?: number | null;
  /** Namen uit de vaste lijst die niet in de Iv3-index staan. */
  onbekend: string[];
  /** Het inwonertal waarop de omvang is bepaald, en het jaar ervan. */
  inwoners: number | null;
  jaar: number | null;
}

/** Het laatste jaar met een gemeten (niet doorgetrokken) inwonertal. */
export function peiljaar(info: Iv3GemeenteInfo): number | null {
  const jaren = Object.keys(info.inwoners)
    .filter((j) => !info.inwoners_geschat.includes(j))
    .map(Number);
  return jaren.length ? Math.max(...jaren) : null;
}

/** De buren van een gemeente: een vaste lijst als die er is, anders alle
 *  gemeenten uit de index van vergelijkbare omvang. Opgeheven gemeenten
 *  (opgevolgd_door) doen niet mee: hun reeks stopt. */
export function kiesBuren(index: Iv3Index, eigen: Iv3GemeenteInfo, vast?: string[] | null,
                          groepering: Groepering = 'omvang'): Burenkeuze {
  const jaar = peiljaar(eigen);
  const inwoners = jaar != null ? eigen.inwoners[String(jaar)] ?? null : null;
  const kandidaten = index.gemeenten.filter((g) => g.code !== eigen.code && !g.opgevolgd_door);
  if (groepering !== 'omvang') return kiesOpKlasse(kandidaten, eigen, groepering, inwoners, jaar);
  if (vast?.length) {
    const opNaam = new Map(kandidaten.map((g) => [g.naam.toLowerCase(), g]));
    const buren: Iv3GemeenteInfo[] = [];
    const onbekend: string[] = [];
    for (const naam of vast) {
      const g = opNaam.get(naam.trim().toLowerCase());
      if (g) buren.push(g); else onbekend.push(naam);
    }
    return { buren, bron: 'vast', onbekend, inwoners, jaar };
  }
  if (inwoners == null) return { buren: [], bron: 'omvang', onbekend: [], inwoners, jaar };
  const [lo, hi] = [inwoners * OMVANG[0], inwoners * OMVANG[1]];
  const buren = kandidaten.filter((g) => {
    const n = g.inwoners[String(jaar)];
    return n != null && n >= lo && n <= hi;
  });
  buren.sort((a, b) => a.naam.localeCompare(b.naam, 'nl'));
  return { buren, bron: 'omvang', onbekend: [], inwoners, jaar };
}

/** Buren op stedelijkheid: dezelfde CBS-klasse als de eigen gemeente, met
 *  ('omvang-stedelijk') of zonder ('stedelijk') de omvangsgrens erbij. Een
 *  vaste lijst telt hier niet: wie op klasse kiest, wil juist een referentie
 *  buiten de eigen buren. Zonder klasse geen buren, in plaats van stil terug
 *  te vallen op omvang. */
function kiesOpKlasse(kandidaten: Iv3GemeenteInfo[], eigen: Iv3GemeenteInfo, groepering: 'stedelijk' | 'omvang-stedelijk',
                      inwoners: number | null, jaar: number | null): Burenkeuze {
  const klasse = eigen.stedelijkheid?.klasse ?? null;
  const leeg = { buren: [], bron: groepering, onbekend: [], inwoners, jaar, klasse };
  if (klasse == null) return leeg;
  if (groepering === 'omvang-stedelijk' && inwoners == null) return leeg;
  const [lo, hi] = inwoners != null ? [inwoners * OMVANG[0], inwoners * OMVANG[1]] : [0, Infinity];
  const buren = kandidaten.filter((g) => {
    if (g.stedelijkheid?.klasse !== klasse) return false;
    if (groepering === 'stedelijk') return true;
    const n = g.inwoners[String(jaar)];
    return n != null && n >= lo && n <= hi;
  });
  buren.sort((a, b) => a.naam.localeCompare(b.naam, 'nl'));
  return { buren, bron: groepering, onbekend: [], inwoners, jaar, klasse };
}

// ── Rekenen ───────────────────────────────────────────────────────────────

/** De laatste n jaren met een jaarrekening bij de eigen gemeente. */
export function vergelijkingsjaren(eigen: Iv3Gemeente, n = 4): number[] {
  return Object.entries(eigen.jaren)
    .filter(([, blok]) => blok.jaarrekening)
    .map(([j]) => Number(j))
    .sort((a, b) => a - b)
    .slice(-n);
}

/** Heeft deze gemeente een jaarrekening voor al deze jaren? */
export function heeftJaren(g: Iv3Gemeente, jaren: number[]): boolean {
  return jaren.every((j) => g.jaren[String(j)]?.jaarrekening);
}

/** Per sleutel (groep of klassiek taakveld) en per jaar: netto, lasten en
 *  baten in hele euro's per inwoner. */
export type Reeks = Record<string, Record<string, { n: number; l: number; b: number }>>;

function perInw(k: number, inw: number) { return Math.round((k * 1000) / inw); }

export function reeksen(g: Iv3Gemeente, info: Iv3GemeenteInfo, jaren: number[], tv: Indeling,
                        sleutel: (code: string) => string): Reeks {
  const uit: Reeks = {};
  for (const jaar of jaren) {
    const inw = info.inwoners[String(jaar)];
    const tvs = g.jaren[String(jaar)]?.jaarrekening?.taakvelden;
    if (!inw || !tvs) continue;
    const som: Record<string, Bedrag> = {};
    for (const [code, d] of Object.entries(tvs)) {
      const k = (som[sleutel(code)] ??= { l: 0, b: 0 });
      k.l += d.l ?? 0;
      k.b += d.b ?? 0;
    }
    for (const [k, d] of Object.entries(som)) {
      (uit[k] ??= {})[String(jaar)] = { l: perInw(d.l, inw), b: perInw(d.b, inw), n: perInw(d.l - d.b, inw) };
    }
  }
  return uit;
}

export function gemiddelde(waarden: number[]): number | null {
  return waarden.length ? Math.round(waarden.reduce((a, b) => a + b, 0) / waarden.length) : null;
}

export function mediaan(waarden: number[]): number | null {
  if (!waarden.length) return null;
  const s = [...waarden].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : Math.round((s[m - 1] + s[m]) / 2);
}

/** Het gemiddelde netto bedrag per inwoner over de jaren; ontbreekt een
 *  sleutel in een jaar, dan telt dat jaar als nul (er was niets geboekt). */
export function gemiddeldNetto(r: Reeks, sleutel: string, jaren: number[]): number {
  return gemiddelde(jaren.map((j) => r[sleutel]?.[String(j)]?.n ?? 0)) ?? 0;
}

// ── Signalen ──────────────────────────────────────────────────────────────

export type Signaal = 'buiten' | 'afwijkend' | 'wisselend' | 'binnen';

/** Onder deze grens in euro's per inwoner is een verschil nooit een signaal:
 *  bij een gemeente van 15.000 inwoners is dat € 375.000 per jaar. */
export const DREMPEL_EURO = 25;
/** En een verschil moet minstens dit deel van de mediaan zijn. */
export const DREMPEL_DEEL = 0.2;

/** Het label bij een signaal, met de richting erin: een lezer ziet zo meteen
 *  of het om meer of minder geld gaat, zonder dat het label een oordeel
 *  geeft. Lager is niet vanzelf beter. */
export function signaalLabel(s: Signaal, verschil: number, groep: 'buren' | 'regio' = 'buren'): string {
  const lager = verschil < 0;
  const wie = groep === 'regio' ? 'de hele regio' : 'alle buren';
  switch (s) {
    case 'buiten': return `${lager ? 'Lager' : 'Hoger'} dan ${wie}`;
    case 'afwijkend': return lager ? 'Duidelijk lager' : 'Duidelijk hoger';
    case 'wisselend': return 'Wisselt per jaar';
    default: return 'Vergelijkbaar';
  }
}

/** Het signaal bij één groep of taakveld.
 *  - wisselend: het eigen jaarbedrag ligt het ene jaar boven en het andere
 *    onder de mediaan van de buren in dat jaar. Dan zegt het gemiddelde
 *    weinig (grondexploitaties, een incidentele storting).
 *  - buiten: lager dan de laagste of hoger dan de hoogste buur, en boven de
 *    drempel.
 *  - afwijkend: binnen de spreiding, maar minstens € 25 én een vijfde van de
 *    mediaan ernaast.
 *  - binnen: de rest. */
export function signaal(eigen: number, buren: number[], eigenPerJaar: number[], burenMediaanPerJaar: number[]): Signaal {
  const m = mediaan(buren);
  if (m == null) return 'binnen';
  const verschil = eigen - m;
  const groot = Math.abs(verschil) >= DREMPEL_EURO && Math.abs(verschil) >= DREMPEL_DEEL * Math.abs(m);
  const tekens = new Set(eigenPerJaar
    .map((v, i) => Math.sign(v - burenMediaanPerJaar[i]))
    .filter((t, i) => t !== 0 && Math.abs(eigenPerJaar[i] - burenMediaanPerJaar[i]) >= DREMPEL_EURO));
  if (tekens.size > 1) return 'wisselend';
  if (!groot) return 'binnen';
  if (eigen < Math.min(...buren) || eigen > Math.max(...buren)) return 'buiten';
  return 'afwijkend';
}

// ── Vergelijking ──────────────────────────────────────────────────────────

export interface Rij {
  sleutel: string;
  naam: string;
  eigen: number;
  eigenPerJaar: Record<string, number>;
  buren: Record<string, number>;
  mediaan: number;
  min: number;
  max: number;
  verschil: number;
  signaal: Signaal;
}

export function vergelijk(sleutels: { sleutel: string; naam: string }[], eigen: Reeks,
                          buren: Record<string, Reeks>, jaren: number[]): Rij[] {
  const namen = Object.keys(buren);
  return sleutels.map(({ sleutel, naam }) => {
    const e = gemiddeldNetto(eigen, sleutel, jaren);
    const b = Object.fromEntries(namen.map((n) => [n, gemiddeldNetto(buren[n], sleutel, jaren)]));
    const waarden = Object.values(b);
    const m = mediaan(waarden) ?? 0;
    const eigenJaar = jaren.map((j) => eigen[sleutel]?.[String(j)]?.n ?? 0);
    const mediaanJaar = jaren.map((j) => mediaan(namen.map((n) => buren[n][sleutel]?.[String(j)]?.n ?? 0)) ?? 0);
    return {
      sleutel, naam, eigen: e,
      eigenPerJaar: Object.fromEntries(jaren.map((j, i) => [String(j), eigenJaar[i]])),
      buren: b, mediaan: m,
      min: waarden.length ? Math.min(...waarden) : 0,
      max: waarden.length ? Math.max(...waarden) : 0,
      verschil: e - m,
      signaal: waarden.length ? signaal(e, waarden, eigenJaar, mediaanJaar) : 'binnen',
    };
  });
}

// ── Een verschil dat over taakvelden verspreid zit ───────────────────────
// Een groep kan een label krijgen terwijl geen van haar taakvelden er een
// heeft. Dat is geen rekenfout. Twee dingen spelen: kleine verschillen die
// dezelfde kant op gaan tellen samen over de drempel, en de mediaan van de
// groepstotalen is niet de som van de medianen per taakveld (bij elk
// taakveld kan een andere buur in het midden zitten). Zonder uitleg leest
// dat als een fout; deze functie levert de uitleg.

export interface Verspreid {
  /** De taakvelden die in de richting van de groep wijzen, grootste eerst. */
  bijdragen: { sleutel: string; naam: string; verschil: number }[];
  /** De verschillen per taakveld opgeteld. */
  somVerschillen: number;
  /** Het verschil van de groep met de mediaan van de groepstotalen. */
  groepsverschil: number;
}

const GROOT: Signaal[] = ['buiten', 'afwijkend'];

/** De uitleg bij een groep met een label en taakvelden zonder; anders null. */
export function verspreid(groep: Rij, taakvelden: Rij[], max = 4): Verspreid | null {
  if (!GROOT.includes(groep.signaal) || taakvelden.some((t) => GROOT.includes(t.signaal))) return null;
  const richting = Math.sign(groep.verschil);
  const bijdragen = taakvelden
    .filter((t) => Math.sign(t.verschil) === richting && Math.abs(t.verschil) >= 1)
    .sort((a, b) => Math.abs(b.verschil) - Math.abs(a.verschil))
    .slice(0, max)
    .map((t) => ({ sleutel: t.sleutel, naam: t.naam, verschil: t.verschil }));
  return {
    bijdragen,
    somVerschillen: taakvelden.reduce((s, t) => s + t.verschil, 0),
    groepsverschil: groep.verschil,
  };
}

// ── Kostensoorten ─────────────────────────────────────────────────────────

/** data/iv3/categorie/<code>.json: per taakveld de bedragen per Iv3-categorie. */
export interface Iv3Categorie {
  schema: string;
  gemeente: { code: string; naam: string };
  categorieen: Record<string, string>;
  jaren: Record<string, Partial<Record<'begroting' | 'jaarrekening', Record<string, Record<string, number>>>>>;
}

const GM = /^GM\d{4}$/;
export function laadIv3Categorie(code: string): Promise<Iv3Categorie> {
  if (!GM.test(code)) return Promise.reject(new Error(`'${code}' is geen gemeentecode`));
  return laadOpenData<Iv3Categorie>('iv3', `categorie/${code}.json`);
}

/** Per categorie het gemiddelde bedrag per inwoner over de jaren, voor de
 *  taakvelden die bij `hoort` horen (een groep of een klassiek taakveld).
 *  Lasten positief, baten negatief: dan telt de som op tot het netto bedrag
 *  en is een verschil in baten een verschil met het goede teken. */
export function perCategorie(c: Iv3Categorie, info: Iv3GemeenteInfo, jaren: number[],
                             hoort: (code: string) => boolean): Record<string, number> {
  const som: Record<string, number> = {};
  for (const jaar of jaren) {
    const inw = info.inwoners[String(jaar)];
    const tvs = c.jaren[String(jaar)]?.jaarrekening;
    if (!inw || !tvs) continue;
    for (const [code, cats] of Object.entries(tvs)) {
      if (!hoort(code)) continue;
      for (const [k, v] of Object.entries(cats)) {
        som[k] = (som[k] ?? 0) + (k.startsWith('B') ? -v : v) * 1000 / inw;
      }
    }
  }
  return Object.fromEntries(Object.entries(som).map(([k, v]) => [k, Math.round(v / jaren.length)]));
}

// ── Soorten: kostensoorten gebundeld ──────────────────────────────────────
// Een mediaan per losse Iv3-categorie misleidt. Buren organiseren hun
// ambtelijk apparaat verschillend: de een heeft personeel in dienst (L1.1),
// de ander betaalt een andere gemeente of een gemeenschappelijke regeling
// voor hetzelfde werk (L4.3.2, L4.3.3). De mediaan van L1.1 legt die
// modellen over elkaar heen. Daarom een handvol soorten, en per buur een
// eigen kolom. De bundeling is een keuze van Begrotingsblik; welke
// CBS-categorie waar zit, staat hieronder en op de pagina.

export interface Soort { id: string; naam: string; kant: 'lasten' | 'baten' }

export const SOORTEN: Soort[] = [
  { id: 'personeel', naam: 'Eigen personeel', kant: 'lasten' },
  { id: 'inhuur', naam: 'Ingeleend personeel', kant: 'lasten' },
  { id: 'samenwerking', naam: 'Bijdragen aan gemeenten en regelingen', kant: 'lasten' },
  { id: 'goederen', naam: 'Goederen en diensten', kant: 'lasten' },
  { id: 'zorg', naam: 'Uitkeringen en zorg', kant: 'lasten' },
  { id: 'overdrachten', naam: 'Subsidies en overige overdrachten', kant: 'lasten' },
  { id: 'kapitaal', naam: 'Afschrijvingen en rente', kant: 'lasten' },
  { id: 'verrekening', naam: 'Reserves, voorzieningen en verrekeningen', kant: 'lasten' },
  { id: 'overheid', naam: 'Baten van Rijk en andere overheden', kant: 'baten' },
  { id: 'eigenbaten', naam: 'Overige baten', kant: 'baten' },
];

/** De soort van een Iv3-categorie. Elke L- en B-sleutel valt in precies één. */
export function soortVan(cat: string): string {
  if (cat.startsWith('B')) return /^B4\./.test(cat) ? 'overheid' : 'eigenbaten';
  if (cat === 'L1.1') return 'personeel';
  if (cat === 'L3.5.1') return 'inhuur';
  if (/^L4\.[34]\.[23]$/.test(cat)) return 'samenwerking';
  if (cat === 'L3.4.1' || cat === 'L4.1.1') return 'zorg';
  if (/^L4\./.test(cat)) return 'overdrachten';
  if (/^L[23]\./.test(cat)) return 'goederen';
  if (cat === 'L5.1' || cat === 'L7.3' || cat === 'L7.4') return 'kapitaal';
  return 'verrekening';
}

/** Bedragen per categorie (uit perCategorie) opgeteld per soort. */
export function perSoort(cats: Record<string, number>): Record<string, number> {
  const uit: Record<string, number> = {};
  for (const [k, v] of Object.entries(cats)) uit[soortVan(k)] = (uit[soortVan(k)] ?? 0) + v;
  return uit;
}

export interface SoortRij { id: string; naam: string; eigen: number; buren: Record<string, number>; mediaan: number }

/** Een rij per soort die bij iemand voorkomt, in vaste volgorde, plus het
 *  totaal. Het totaal is het netto bedrag van de groep of het taakveld. */
export function soortRijen(eigen: Record<string, number>, buren: Record<string, Record<string, number>>): SoortRij[] {
  const namen = Object.keys(buren);
  const rij = (id: string, naam: string, waarde: (r: Record<string, number>) => number): SoortRij => {
    const b = Object.fromEntries(namen.map((n) => [n, waarde(buren[n])]));
    return { id, naam, eigen: waarde(eigen), buren: b, mediaan: mediaan(Object.values(b)) ?? 0 };
  };
  const uit = SOORTEN
    .map((s) => rij(s.id, s.naam, (r) => r[s.id] ?? 0))
    .filter((r) => r.eigen !== 0 || Object.values(r.buren).some((v) => v !== 0));
  uit.push(rij('totaal', 'Netto totaal', (r) => Object.values(r).reduce((a, b) => a + b, 0)));
  return uit;
}
