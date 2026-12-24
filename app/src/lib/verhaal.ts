// De cijfers onder het verhaal op de voorpagina: Lindehoeve, een verzonnen gemeente met
// verzonnen buren. Ze staan bij de schil en niet in data/, want daar staan alleen echte
// cijfers. Geen Vue erin, zodat scripts/voorpagina.test.mjs ze kan narekenen.
import voorbeeld from '../assets/voorpagina/voorbeeld.json' with { type: 'json' };
import type { Financien } from './findata.ts';

export interface Deel { naam: string; euro: number }
/** Van elke 100 euro aan lasten: hoeveel naar welk programma, het grootste eerst. */
export function vanHonderd(fin: Pick<Financien, 'PROGRAMMAS' | 'BASE_FIN'>, jaar: string): Deel[] {
  const namen = new Map(fin.PROGRAMMAS.map((p) => [p.id, p.naam]));
  const rijen = Object.entries(fin.BASE_FIN.begroting?.[jaar] ?? {}).filter(([id, v]) => id !== 'adm' && v.l > 0);
  const som = rijen.reduce((s, [, v]) => s + v.l, 0);
  return rijen.map(([id, v]) => ({ naam: namen.get(id) ?? id, euro: (100 * v.l) / som })).sort((a, b) => b.euro - a.euro);
}

/** Eén taakveld door de jaren: de begroting naast de rekening, in duizenden euro's. */
export interface Jaarpaar { jaar: string; begroot: number; werkelijk: number; batenBegroot: number; batenWerkelijk: number }
/** Netto euro's per inwoner aan het sociaal domein. */
export interface Buur { naam: string; bedrag: number }

export const VOORBEELD = voorbeeld as unknown as {
  naam: string; fin: Pick<Financien, 'PROGRAMMAS' | 'BASE_FIN'>; wonen: Jaarpaar[]; buren: Buur[];
};
