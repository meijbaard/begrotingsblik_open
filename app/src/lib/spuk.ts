// SPUK's: wat de gemeente zelf bijlegt.
//
// SPUK_DATA kent per regeling de rijksbijdrage, het besteed bedrag en soms een
// restant, in hele euro's. Een eigen bijdrage staat er niet in, dus leiden we
// af wat we kunnen, in twee sterktes:
//  - zeker: een negatief restant. De verantwoording zelf zegt dan dat er meer
//    is uitgegeven dan het rijk vergoedt.
//  - mogelijk: geen restant, maar besteed boven de rijksbijdrage van dat jaar.
//    Dat kan eigen geld zijn, maar ook besteding van een bijdrage uit eerdere
//    jaren. Daarom noemen we het apart en voorzichtig.
import { bedragLeesbaarEuro } from './bedrag.ts';

export interface SpukBedragen {
  naam: string; rijksbijdrage?: number | null; besteed?: number | null; restant?: number | null; eind?: string;
}
export interface SpukBijleg {
  zeker: { naam: string; bedrag: number }[];
  mogelijk: { naam: string; bedrag: number }[];
  totaalZeker: number;
  totaalMogelijk: number;
}

export function spukBijleg(rijen: SpukBedragen[]): SpukBijleg {
  const zeker: SpukBijleg['zeker'] = [];
  const mogelijk: SpukBijleg['mogelijk'] = [];
  for (const r of rijen) {
    if (r.eind === 'ja') continue; // afgesloten regelingen: archief
    if (r.restant != null) {
      if (Math.round(r.restant / 1000) < 0) zeker.push({ naam: r.naam, bedrag: -r.restant });
    } else if (r.rijksbijdrage != null && r.besteed != null && r.besteed - r.rijksbijdrage >= 1000) {
      mogelijk.push({ naam: r.naam, bedrag: r.besteed - r.rijksbijdrage });
    }
  }
  const som = (x: { bedrag: number }[]) => x.reduce((t, y) => t + y.bedrag, 0);
  zeker.sort((a, b) => b.bedrag - a.bedrag);
  mogelijk.sort((a, b) => b.bedrag - a.bedrag);
  return { zeker, mogelijk, totaalZeker: som(zeker), totaalMogelijk: som(mogelijk) };
}

export function spukBijlegZin(naam: string, b: SpukBijleg): string {
  const delen: string[] = [];
  if (b.zeker.length === 1) {
    delen.push(`Bij ${b.zeker[0].naam} legt ${naam} ${bedragLeesbaarEuro(b.totaalZeker)} zelf bij: daar is meer besteed dan het rijk vergoedt.`);
  } else if (b.zeker.length > 1) {
    delen.push(`Bij ${b.zeker.length} regelingen legt ${naam} samen ${bedragLeesbaarEuro(b.totaalZeker)} zelf bij, het meest bij ${b.zeker[0].naam}.`);
  }
  if (b.mogelijk.length) {
    const wie = b.mogelijk.length === 1 ? b.mogelijk[0].naam : `${b.mogelijk.length} regelingen`;
    delen.push(`Bij ${wie} is ${bedragLeesbaarEuro(b.totaalMogelijk)} meer besteed dan de rijksbijdrage van dat jaar; dat kan eigen geld zijn of besteding van een bijdrage uit eerdere jaren.`);
  }
  if (!delen.length) delen.push(`Bij geen van de lopende regelingen blijkt uit de verantwoording dat ${naam} zelf bijlegt.`);
  return delen.join(' ');
}
