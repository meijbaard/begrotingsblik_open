// ELK DOMEIN OPENT MET HET GELD
//
//   De domeinen dienen twee doelen: financiële verdieping en beleidsmonitor.
//   Het geld zat verspreid; nu staat bovenaan elke pagina van een domein één
//   regel met wat het kost, wat het Rijk ervoor verdeelt, hoe dat zich
//   verhoudt tot vergelijkbare gemeenten, en of de begroting het jaar na jaar
//   goed raamt.
//
// ÉÉN BRON
//   Alles komt uit de sectie STRUCTUREEL (genereer_structureel.mjs), dezelfde
//   cijfers als op Structureel saldo: de netto lasten per cluster uit de
//   Iv3-levering, de algemene uitkering per cluster uit het rekenmodel van het
//   gemeentefonds, en het ramingspatroon. De regel linkt naar die pagina.
//
// WELK DOMEIN, WELK CLUSTER
//   Alleen waar het cluster het domein zuiver dekt. Bewust niet:
//   - Afval: riolering en afval zijn één cluster en worden uit heffingen
//     betaald; een negatief netto bedrag zou daar meer verwarren dan zeggen.
//   - Opvang & nieuwkomers en Inclusie: het enige passende cluster
//     (samenkracht, toegang en wijkteam) bevat veel meer dan het domein, en de
//     Oekraïne-vergoeding vertekent het.
//   - Landelijk gebied: geen cluster dat het gebiedsproces dekt.
//   Liever geen cijfer dan een cijfer dat iets anders meet dan de pagina eronder.
//
// Puur, zonder Vue: getoetst in domeingeld.test.ts.
import { positie, type Structureel } from './structureel.ts';
import { bedragLeesbaar } from './bedrag.ts';

/** Per domein: het Iv3-cluster (ramingspatroon, netto lasten) en het cluster
 *  van het verdeelmodel (rijksverdeling, vergelijking). */
export const GELD_PER_DOMEIN: Record<string, { iv3: string; au: string | null }> = {
  'Participatie en inkomen': { iv3: 'inkomen', au: 'participatie' },
  Jeugd: { iv3: 'jeugd', au: 'jeugd' },
  Wmo: { iv3: 'wmo', au: 'wmo' },
  Gezondheid: { iv3: 'gezondheid', au: null },
  // De nieuwe domeinen (10-12-2026). Onderwijs en Vrije tijd hebben een eigen
  // cluster in het verdeelmodel; Wonen deelt er één met verkeer en milieu
  // (infrastructuur, ruimte en milieu), dus daar geen vergelijking met de
  // rijksverdeling. Het cluster dekt precies het totaal op de pagina Wonen
  // (8.1 en 8.3, de grondexploitatie apart; lib/domeinkosten.ts).
  // Bewust niet: Buitenruimte. Daar zou het enige zuivere cluster (verkeer)
  // een ander bedrag noemen dan het totaal eronder, dat ook riolering, afval
  // en milieu telt. De pagina zelf is daar het geld.
  Onderwijs: { iv3: 'onderwijs', au: 'onderwijs' },
  'Vrije tijd': { iv3: 'sport', au: 'sport' },
  Wonen: { iv3: 'ruimte', au: null },
};

export interface DomeinGeld {
  /** De losse delen van de regel, in leesvolgorde. */
  delen: string[];
  /** Afwijkingen in woorden; leeg = niets bijzonders. */
  signalen: string[];
  /** Het cluster zoals het op Structureel saldo heet. */
  cluster: string;
}

const verhouding = (x: number) =>
  x.toLocaleString('nl-NL', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const euro = (x: number) => `€ ${Math.round(x).toLocaleString('nl-NL')}`;

export function domeinGeld(domein: string | null | undefined, s: Structureel | null | undefined): DomeinGeld | null {
  const k = domein ? GELD_PER_DOMEIN[domein] : undefined;
  if (!k || !s) return null;
  const reeks = s.iv3?.clusters.find((c) => c.id === k.iv3) ?? null;
  const v = s.vergelijk;
  const jaar = v?.au.laatste_rekening ?? null;
  const au = k.au && jaar ? v?.au.clusters.find((c) => c.id === k.au) ?? null : null;
  const eigen = au && jaar ? au.eigen[jaar] ?? null : null;
  const groep = au && jaar ? au.groep[jaar] ?? null : null;

  const delen: string[] = [];
  const signalen: string[] = [];

  if (eigen && jaar) {
    const pi = groep?.netto_pi?.mediaan;
    delen.push(`netto ${bedragLeesbaar(eigen.netto)} in ${jaar}, ${euro(eigen.netto_pi)} per inwoner`
      + (pi != null ? ` (vergelijkbare gemeenten ${euro(pi)})` : ''));
    if (eigen.ratio != null) {
      const m = groep?.ratio?.mediaan ?? null;
      delen.push(`${verhouding(eigen.ratio)} × wat het Rijk ervoor verdeelt`
        + (m != null ? ` (vergelijkbaar ${verhouding(m)})` : ''));
      const p = positie(eigen.ratio, m);
      if (p === 'hoger') signalen.push('meer dan vergelijkbare gemeenten');
      if (p === 'lager') signalen.push('minder dan vergelijkbare gemeenten');
    }
  } else if (reeks) {
    // Zonder vergelijking: de netto lasten uit de laatste rekening.
    const jaren = Object.keys(reeks.rek).sort();
    const laatste = jaren.at(-1);
    if (laatste != null) delen.push(`netto ${bedragLeesbaar(reeks.rek[laatste])} in ${laatste}`);
  }

  if (reeks) {
    const g = reeks.patroon.gemiddeld_laatste4;
    if (reeks.patroon.soort === 'te_laag_geraamd') {
      delen.push(`de begroting raamt dit jaar na jaar te laag, gemiddeld ${bedragLeesbaar(g, { plus: true })} per jaar`);
      signalen.push('structureel te laag geraamd');
    } else if (reeks.patroon.soort === 'te_hoog_geraamd') {
      delen.push(`de begroting raamt dit jaar na jaar te ruim, gemiddeld ${bedragLeesbaar(Math.abs(g))} per jaar`);
    } else if (reeks.patroon.soort === 'wisselend') {
      delen.push('de rekening wijkt wisselend af van de begroting');
    } else {
      delen.push('de rekening volgt de begroting');
    }
  }

  if (!delen.length) return null;
  return { delen, signalen, cluster: au?.naam ?? reeks?.naam ?? domein! };
}
