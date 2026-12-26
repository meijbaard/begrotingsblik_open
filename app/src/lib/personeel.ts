// PERSONEEL & INHUUR
//
//   Wat kost het ambtelijk apparaat, hoeveel daarvan is inhuur, en raamt de
//   begroting het goed? Alles uit de sectie STRUCTUREEL, dus voor elke gemeente
//   in data/iv3/index.json:
//   - iv3.kostensoorten 'personeel' (L1.1 salarissen en sociale lasten),
//     'inhuur' (L3.5.1 ingeleend personeel) en 'personeel_inhuur' (samen):
//     primitieve begroting, rekening en het ramingspatroon;
//   - vergelijk.personeel: per rekeningjaar het totaal per inwoner en het
//     inhuurpercentage, naast vergelijkbare gemeenten en alle andere.
//
// HET INHUURPERCENTAGE
//   Inhuur als deel van personeel plus inhuur. Dat is het getal dat raad en
//   rekenkamer gebruiken. Een gemeente die haar apparaat in een werkorganisatie
//   heeft ondergebracht, boekt de loonkosten als bijdrage aan die regeling; de
//   pijplijn markeert haar als `elders` (onder PERSONEEL_ELDERS_PI) en laat haar
//   buiten de kwartielen.
//
// INHUUR: OP RUIMTE EN BOVEN BUDGET
//   Vallen de personeelskosten lager uit dan begroot, dan is dat ruimte om van in
//   te huren. Alleen wat daarbovenop komt, is meer dan er begroot was. Zie
//   splitsInhuur(). Per jaar: ruimte in het ene jaar dekt geen ander jaar.
//
// Puur, zonder Vue: getoetst in personeel.test.ts.
import { patroonVan, type Structureel, type Reeks, type Kwartielen, type Patroon } from './structureel.ts';
import { bedragLeesbaar } from './bedrag.ts';

export interface PersoneelJaar {
  personeel: number; inhuur: number; totaal: number;
  totaal_pi: number | null; inhuur_pct: number | null; elders: boolean;
}
export interface PersoneelVergelijk {
  jaren: string[];
  laatste: string | null;
  elders_pi: number;
  eigen: Record<string, PersoneelJaar | null>;
  groep: Record<string, { totaal_pi: Kwartielen | null; inhuur_pct: Kwartielen | null }>;
  alle: Record<string, { totaal_pi: Kwartielen | null; inhuur_pct: Kwartielen | null; rang_inhuur: number | null }>;
  buren: { naam: string; totaal_pi: number | null; inhuur_pct: number | null; elders: boolean }[];
}

export type Plek = 'boven' | 'onder' | 'midden' | null;

/** Boven het 75e of onder het 25e percentiel van de vergelijkbare gemeenten. */
export function plek(waarde: number | null | undefined, k: Kwartielen | null | undefined): Plek {
  if (waarde == null || !k || k.n < 4) return null;
  if (waarde > k.p75) return 'boven';
  if (waarde < k.p25) return 'onder';
  return 'midden';
}

export interface InhuurJaar {
  jaar: string;
  /** Personeel in de primitieve begroting min de rekening. Negatief: hoger uitgevallen. */
  over: number;
  /** Inhuur in de rekening min inhuur in de primitieve begroting. */
  verschil: number;
  /** Het deel daarvan dat past in wat er op personeelskosten overbleef. */
  opRuimte: number;
  /** De rest. Negatief: minder ingehuurd dan begroot. */
  bovenBudget: number;
}
export interface InhuurSplitsing {
  jaren: InhuurJaar[];
  laatste: InhuurJaar;
  /** Gemiddeld per jaar over de laatste vier bruikbare jaren, of minder als er niet meer zijn. */
  gemiddeld: { verschil: number; opRuimte: number; bovenBudget: number };
  aantal4: number;
  /** Het patroon in bovenBudget, met de inhuur in de rekening als basis. */
  patroon: Patroon;
}

/** Splitst het verschil op inhuur, voor de jaren met alle vier de bedragen (× € 1.000). */
export function splitsInhuur(personeel: Reeks | null | undefined, inhuur: Reeks | null | undefined): InhuurSplitsing | null {
  if (!personeel || !inhuur) return null;
  const jaren = Object.keys(inhuur.rek).sort()
    .filter((j) => [personeel.prim[j], personeel.rek[j], inhuur.prim[j], inhuur.rek[j]].every((v) => Number.isFinite(v)))
    .map((jaar) => {
      const verschil = inhuur.rek[jaar] - inhuur.prim[jaar];
      const over = personeel.prim[jaar] - personeel.rek[jaar];
      const opRuimte = Math.min(Math.max(0, over), Math.max(0, verschil));
      return { jaar, over, verschil, opRuimte, bovenBudget: verschil - opRuimte };
    });
  if (!jaren.length) return null;
  const vier = jaren.slice(-4);
  const gem = (veld: 'verschil' | 'opRuimte' | 'bovenBudget') => Math.round(vier.reduce((t, r) => t + r[veld], 0) / vier.length);
  return {
    jaren,
    laatste: jaren[jaren.length - 1],
    gemiddeld: { verschil: gem('verschil'), opRuimte: gem('opRuimte'), bovenBudget: gem('bovenBudget') },
    aantal4: vier.length,
    patroon: patroonVan(Object.fromEntries(jaren.map((r) => [r.jaar, r.bovenBudget])), inhuur.rek),
  };
}

/** Kleur in de tabel: meer dan 10% van de begrote inhuur én meer dan € 75.000 boven budget. */
export function ruimBovenBudget(r: InhuurJaar | undefined, begroot: number | undefined): boolean {
  return r != null && begroot != null && r.bovenBudget > 75 && r.bovenBudget > 0.1 * Math.abs(begroot);
}

export interface PersoneelBeeld {
  jaar: string;
  eigen: PersoneelJaar;
  groep: { totaal_pi: Kwartielen | null; inhuur_pct: Kwartielen | null };
  rang: number | null;
  aantal: number | null;
  plekInhuur: Plek;
  plekTotaal: Plek;
  reeksen: { personeel: Reeks | null; inhuur: Reeks | null; samen: Reeks | null };
  splitsing: InhuurSplitsing | null;
}

/** Het beeld voor de pagina, of null als de sectie of het personeelsdeel ontbreekt. */
export function personeelBeeld(s: Structureel | null | undefined): PersoneelBeeld | null {
  const p = (s?.vergelijk as { personeel?: PersoneelVergelijk } | null | undefined)?.personeel;
  const jaar = p?.laatste;
  const eigen = jaar ? p?.eigen[jaar] : null;
  if (!p || !jaar || !eigen) return null;
  const ks = (id: string) => s?.iv3?.kostensoorten.find((k) => k.id === id) ?? null;
  const groep = p.groep[jaar] ?? { totaal_pi: null, inhuur_pct: null };
  return {
    jaar,
    eigen,
    groep,
    rang: p.alle[jaar]?.rang_inhuur ?? null,
    aantal: p.alle[jaar]?.inhuur_pct?.n != null ? p.alle[jaar].inhuur_pct!.n + 1 : null,
    plekInhuur: eigen.elders ? null : plek(eigen.inhuur_pct, groep.inhuur_pct),
    plekTotaal: eigen.elders ? null : plek(eigen.totaal_pi, groep.totaal_pi),
    reeksen: { personeel: ks('personeel'), inhuur: ks('inhuur'), samen: ks('personeel_inhuur') },
    splitsing: splitsInhuur(ks('personeel'), ks('inhuur')),
  };
}

const pct = (v: number) => `${v.toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;

/** Eén zin voor bovenaan de pagina: het antwoord op de vraag. */
export function personeelZin(b: PersoneelBeeld): string {
  const delen = [`In ${b.jaar} kostten personeel en inhuur samen ${bedragLeesbaar(b.eigen.totaal)}`
    + (b.eigen.inhuur_pct != null ? `, waarvan ${pct(b.eigen.inhuur_pct)} inhuur` : '')];
  const m = b.groep.inhuur_pct?.mediaan;
  if (b.eigen.elders) {
    delen.push('een groot deel van het ambtelijk apparaat zit in een werkorganisatie of regeling, dus vergelijken met andere gemeenten zegt hier weinig');
  } else if (m != null && b.plekInhuur) {
    const hoe = b.plekInhuur === 'boven' ? 'meer dan' : b.plekInhuur === 'onder' ? 'minder dan' : 'ongeveer zoveel als';
    delen.push(`dat is ${hoe} bij vergelijkbare gemeenten (${pct(m)})`);
  }
  return `${delen.join('; ')}.`;
}

/** De zin erachter: kwam de inhuur boven de begroting uit, en was daar ruimte voor?
 *  Leeg als er niet meer is ingehuurd dan begroot. */
export function inhuurZin(b: PersoneelBeeld): string {
  const l = b.splitsing?.laatste;
  if (!l || l.verschil <= 0) return '';
  const begin = `De inhuur kwam in ${l.jaar} ${bedragLeesbaar(l.verschil)} boven de begroting uit`;
  if (l.opRuimte === 0) return `${begin}; op de personeelskosten was geen ruimte om dat op te vangen.`;
  if (l.bovenBudget === 0) return `${begin}, maar dat past helemaal binnen wat er op personeelskosten overbleef.`;
  return `${begin}; ${bedragLeesbaar(l.opRuimte)} daarvan past binnen wat er op personeelskosten overbleef, `
    + `${bedragLeesbaar(l.bovenBudget)} is echt meer dan begroot.`;
}

/** Een bedrag zoals het in de tabel staat: × € 1.000, met een echt minteken. */
export const duizend = (v: number): string => Math.round(v).toLocaleString('nl-NL').replace('-', '−');

/** Leest één rij van de tabel voor, met dezelfde getallen (× € 1.000). */
export function rijUitleg(r: InhuurJaar): string {
  const p = r.over > 0 ? `Op personeel bleef ${duizend(r.over)} over`
    : r.over < 0 ? `Personeel kostte ${duizend(-r.over)} meer dan begroot, dus daar was geen ruimte`
      : 'Op personeel bleef niets over';
  if (r.verschil <= 0) {
    return `${p}. Aan inhuur is ${r.verschil < 0 ? `${duizend(-r.verschil)} minder uitgegeven dan begroot` : 'precies uitgegeven wat er begroot was'}, `
      + 'dus er was geen ruimte nodig.';
  }
  const i = `${p}. Aan inhuur is ${duizend(r.verschil)} meer uitgegeven dan begroot.`;
  if (r.opRuimte === 0) return `${i} Dat is dus helemaal boven budget.`;
  if (r.bovenBudget === 0) return `${i} Dat past helemaal in wat er op personeel overbleef, dus boven budget is 0.`;
  return `${i} Daarvan past ${duizend(r.opRuimte)} in wat er op personeel overbleef; de andere ${duizend(r.bovenBudget)} is boven budget.`;
}
