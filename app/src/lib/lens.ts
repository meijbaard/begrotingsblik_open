// De ring op de voorpagina: de lasten per programma, met daarin het saldo per
// jaar. Echte cijfers van één gemeente, geen illustratie.
import type { Financien } from './findata';

const MIDDEN = 400;
const STRAAL = 352;
const GAT = 2.2;          // graden tussen twee bogen
const BREED = 26;
const TUSSEN = 16;
const HOOG = 170;         // de grootste staaf
export const GRONDLIJN = 540;

export interface Boog { naam: string; deel: number; pad: string }
export interface Staaf { jaar: string; saldo: number; raming: boolean; x: number; y: number; h: number }
export interface Lens { jaar: string; totaal: number; bogen: Boog[]; staven: Staaf[]; van: number; tot: number }

function boog(van: number, tot: number): string {
  const punt = (graden: number) => {
    const h = ((graden - 90) * Math.PI) / 180;
    return `${(MIDDEN + STRAAL * Math.cos(h)).toFixed(1)} ${(MIDDEN + STRAAL * Math.sin(h)).toFixed(1)}`;
  };
  return `M ${punt(van)} A ${STRAAL} ${STRAAL} 0 ${tot - van > 180 ? 1 : 0} 1 ${punt(tot)}`;
}

/** Bedragen in duizenden euro's, zoals in financien.json. Null als de cijfers
 *  voor dit beeld er niet zijn. */
export function maakLens(fin: Pick<Financien, 'PROGRAMMAS' | 'BASE_FIN'>, ditJaar: number): Lens | null {
  const { begroting, jaarrekening, saldo } = fin.BASE_FIN;
  const jaar = Object.keys(begroting ?? {}).filter((j) => Number(j) <= ditJaar).sort().at(-1);
  if (!jaar || !saldo || !Object.keys(saldo).length) return null;
  const namen = new Map(fin.PROGRAMMAS.map((p) => [p.id, p.short ?? p.naam]));
  // De algemene dekkingsmiddelen zijn geen programma en hebben bijna geen lasten.
  const rijen = Object.entries(begroting[jaar])
    .filter(([id, v]) => id !== 'adm' && v.l > 0)
    .map(([id, v]) => ({ naam: namen.get(id) ?? id, l: v.l }))
    .sort((a, b) => b.l - a.l);
  const totaal = rijen.reduce((s, r) => s + r.l, 0);
  if (!totaal) return null;

  let hoek = 0;
  const vrij = 360 - GAT * rijen.length;
  const bogen = rijen.map((r) => {
    const lengte = (vrij * r.l) / totaal;
    const pad = boog(hoek, hoek + lengte);
    hoek += lengte + GAT;
    return { naam: r.naam, deel: (100 * r.l) / totaal, pad };
  });

  const jaren = Object.keys(saldo).sort();
  const laatste = Object.keys(jaarrekening ?? {}).sort().at(-1) ?? jaar;
  const schaal = HOOG / Math.max(1, ...Object.values(saldo).map(Math.abs));
  const van = MIDDEN - (jaren.length * BREED + (jaren.length - 1) * TUSSEN) / 2;
  const staven = jaren.map((j, i) => {
    // Minstens 3 hoog: een klein saldo is juist het verhaal.
    const h = Math.max(3, Math.abs(saldo[j]) * schaal);
    return { jaar: j, saldo: saldo[j], raming: j > laatste, x: van + i * (BREED + TUSSEN), y: saldo[j] < 0 ? GRONDLIJN : GRONDLIJN - h, h };
  });
  return { jaar, totaal, bogen, staven, van, tot: van + jaren.length * BREED + (jaren.length - 1) * TUSSEN };
}
