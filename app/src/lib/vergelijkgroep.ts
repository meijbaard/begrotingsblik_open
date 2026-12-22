// Met wie vergelijk je? Eén keuze voor de hele site.
//
// Standaard: de 15 gemeenten die qua inwonertal het dichtst bij liggen én net zo
// stedelijk zijn. Omvang alleen zet een dorpengemeente naast een stadje van
// dezelfde grootte; dan verklaart de ligging het verschil en niet het beleid.
// "Dichtst bij" is een verhouding en geen aftreksom: van 15.000 is 30.000 net zo
// ver weg als 7.500.
//
// Zeer grote en zeer landelijke gemeenten hebben die 15 niet. Dan eerst ook de
// klasse ernaast, en als dat te weinig geeft de grootte die het dichtst in de
// buurt komt. De pagina zegt het erbij (`ruimer`).
import type { Iv3GemeenteInfo, Iv3Index } from './iv3.ts';

export const AANTAL = 15;
/** Hooguit twee keer zo groot of zo klein. */
export const FACTOR = 2;
/** Onder dit aantal zegt een mediaan te weinig. */
export const MINIMUM = 5;
export const MAX_ZELF = 5;

export interface Regio { id: string; naam: string; gemeenten: string[] }

export type Keuze =
  | { soort: 'vergelijkbaar' | 'provincie' | 'nederland' }
  | { soort: 'regio'; id: string }
  | { soort: 'zelf'; codes: string[] };

/** De keuze uit het adres of uit de opslag. Alles wat niet klopt, wordt de
 *  standaard: het adres kan van iedereen komen. */
export function leesKeuze(tekst: string | null | undefined): Keuze {
  const t = tekst ?? '';
  if (t === 'provincie' || t === 'nederland') return { soort: t };
  const regio = /^regio-([a-z0-9-]{1,40})$/.exec(t);
  if (regio) return { soort: 'regio', id: regio[1] };
  const codes = [...new Set(t.split(','))].filter((c) => /^GM\d{4}$/.test(c)).slice(0, MAX_ZELF);
  return codes.length ? { soort: 'zelf', codes } : { soort: 'vergelijkbaar' };
}

export function schrijfKeuze(k: Keuze): string {
  if (k.soort === 'regio') return `regio-${k.id}`;
  if (k.soort === 'zelf') return k.codes.join(',');
  return k.soort === 'vergelijkbaar' ? '' : k.soort;
}

/** Het laatste jaar met een gemeten (niet doorgetrokken) inwonertal. */
export function peiljaar(info: Iv3GemeenteInfo): number | null {
  const jaren = Object.keys(info.inwoners).filter((j) => !info.inwoners_geschat.includes(j)).map(Number);
  return jaren.length ? Math.max(...jaren) : null;
}

export interface Groepskeuze {
  leden: Iv3GemeenteInfo[];
  soort: Keuze['soort'];
  jaar: number | null;
  inwoners: number | null;
  klasse: number | null;
  /** Hoeveel ruimer dan "zelfde klasse, hooguit twee keer zo groot": 1 is ook de
   *  klasse ernaast, 2 is alleen nog de dichtstbijzijnde grootte. */
  ruimer: 0 | 1 | 2;
  regio: Regio | null;
  /** Leden van de regio die niet in de index staan. */
  onbekend: string[];
}

/** De groep bij een keuze. Alleen gemeenten die nu bestaan: de reeks van een
 *  opgeheven gemeente stopt. */
export function kiesGroep(index: Iv3Index, eigen: Iv3GemeenteInfo, keuze: Keuze, regios: Regio[] = []): Groepskeuze {
  const nu = Math.max(...index.selectie.jaren);
  const jaar = peiljaar(eigen);
  const inw = (g: Iv3GemeenteInfo) => (jaar == null ? null : g.inwoners[String(jaar)] ?? null);
  const inwoners = inw(eigen);
  const klasse = eigen.stedelijkheid?.klasse ?? null;
  const anderen = index.gemeenten.filter((g) => g.code !== eigen.code && g.jaren.includes(nu));
  const opNaam = (l: Iv3GemeenteInfo[]) => [...l].sort((a, b) => a.naam.localeCompare(b.naam, 'nl'));
  const uit: Groepskeuze = { leden: [], soort: keuze.soort, jaar, inwoners, klasse, ruimer: 0, regio: null, onbekend: [] };

  if (keuze.soort === 'nederland') return { ...uit, leden: opNaam(anderen) };
  if (keuze.soort === 'provincie') return { ...uit, leden: opNaam(anderen.filter((g) => g.provincie === eigen.provincie)) };
  if (keuze.soort === 'zelf') {
    const leden = anderen.filter((g) => keuze.codes.includes(g.code));
    if (leden.length) return { ...uit, leden: opNaam(leden) };
  }
  if (keuze.soort === 'regio') {
    const regio = regios.find((r) => r.id === keuze.id);
    if (regio) {
      const namen = new Map(anderen.map((g) => [g.naam.toLowerCase(), g]));
      const gezocht = regio.gemeenten.filter((n) => n.toLowerCase() !== eigen.naam.toLowerCase());
      return { ...uit, regio, leden: opNaam(gezocht.flatMap((n) => namen.get(n.toLowerCase()) ?? [])),
        onbekend: gezocht.filter((n) => !namen.has(n.toLowerCase())) };
    }
  }
  // De standaard, en waar een keuze niet (meer) bestaat voor deze gemeente: een
  // regio uit de link van een ander, of een groep van alleen jezelf.
  if (!inwoners) return { ...uit, soort: 'vergelijkbaar' };
  const op = anderen
    .flatMap((g) => { const n = inw(g); return n ? [{ g, afstand: Math.abs(Math.log(n / inwoners)) }] : []; })
    .sort((a, b) => a.afstand - b.afstand || a.g.code.localeCompare(b.g.code));
  const binnen = op.filter((x) => x.afstand <= Math.log(FACTOR));
  const stappen = [
    binnen.filter((x) => klasse != null && x.g.stedelijkheid?.klasse === klasse),
    binnen.filter((x) => klasse != null && Math.abs((x.g.stedelijkheid?.klasse ?? 99) - klasse) <= 1),
    op.slice(0, binnen.length >= MINIMUM ? AANTAL : MINIMUM),
  ];
  const ruimer = stappen.findIndex((s) => s.length >= MINIMUM);
  const r = (ruimer < 0 ? 2 : ruimer) as 0 | 1 | 2;
  return { ...uit, soort: 'vergelijkbaar', ruimer: r, leden: opNaam(stappen[r].slice(0, AANTAL).map((x) => x.g)) };
}

/** Waar de eigen waarde staat in de groep: hoger dan zoveel van de zoveel. */
export function plek(eigen: number, groep: readonly number[]): { hoger: number; van: number } {
  return { hoger: groep.filter((v) => v < eigen).length, van: groep.length };
}
