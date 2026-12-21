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
// Puur, zonder Vue: getoetst in personeel.test.ts.
import type { Structureel, Reeks, Kwartielen } from './structureel.ts';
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

export interface PersoneelBeeld {
  jaar: string;
  eigen: PersoneelJaar;
  groep: { totaal_pi: Kwartielen | null; inhuur_pct: Kwartielen | null };
  rang: number | null;
  aantal: number | null;
  plekInhuur: Plek;
  plekTotaal: Plek;
  reeksen: { personeel: Reeks | null; inhuur: Reeks | null; samen: Reeks | null };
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
  const inh = b.reeksen.inhuur?.patroon;
  if (inh?.soort === 'te_laag_geraamd') {
    delen.push(`de begroting raamt inhuur elk jaar te laag, gemiddeld ${bedragLeesbaar(inh.gemiddeld_laatste4, { plus: true })} per jaar`);
  }
  return `${delen.join('; ')}.`;
}
