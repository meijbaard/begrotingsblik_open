// De cijfers onder het verhaal op de voorpagina. Geen Vue erin, zodat
// scripts/voorpagina.test.mjs kan nagaan of de tekst nog bij de data past.
import type { Financien } from './findata.ts';
import type { Iv3Gemeente } from './iv3.ts';
import type { Netto } from './buren.ts';

export interface Deel { naam: string; euro: number }
/** Van elke 100 euro aan lasten: hoeveel naar welk programma, het grootste eerst. */
export function vanHonderd(fin: Pick<Financien, 'PROGRAMMAS' | 'BASE_FIN'>, jaar: string): Deel[] {
  const namen = new Map(fin.PROGRAMMAS.map((p) => [p.id, p.naam]));
  const rijen = Object.entries(fin.BASE_FIN.begroting?.[jaar] ?? {}).filter(([id, v]) => id !== 'adm' && v.l > 0);
  const som = rijen.reduce((s, [, v]) => s + v.l, 0);
  return rijen.map(([id, v]) => ({ naam: namen.get(id) ?? id, euro: (100 * v.l) / som })).sort((a, b) => b.euro - a.euro);
}

export interface Jaarpaar { jaar: string; begroot: number; werkelijk: number; batenBegroot: number; batenWerkelijk: number }
/** Eén taakveld door de jaren: de begroting naast de rekening, in duizenden euro's. */
export function begrootEnWerkelijk(g: Pick<Iv3Gemeente, 'jaren'>, code: string): Jaarpaar[] {
  return Object.entries(g.jaren).sort(([a], [b]) => a.localeCompare(b)).flatMap(([jaar, v]) => {
    const b = v.begroting?.taakvelden[code];
    const r = v.jaarrekening?.taakvelden[code];
    return b && r ? [{ jaar, begroot: b.l, werkelijk: r.l, batenBegroot: b.b, batenWerkelijk: r.b }] : [];
  });
}

export interface Buur { naam: string; bedrag: number }
/** Netto per inwoner aan het sociaal domein (taakvelden 6), laagste eerst. */
export function sociaalPerInwoner(n: Netto, index: { gemeenten: { code: string; naam: string; inwoners: Record<string, number> }[] },
  codes: string[], jaar: string): Buur[] {
  return codes.flatMap((code) => {
    const info = index.gemeenten.find((g) => g.code === code);
    const rij = n.gemeenten[code]?.[jaar];
    const inw = info?.inwoners[jaar];
    if (!info || !rij || !inw) return [];
    const som = rij.reduce<number>((s, v, i) => s + (n.taakvelden[i].startsWith('6.') ? v ?? 0 : 0), 0);
    return [{ naam: info.naam, bedrag: Math.round((1000 * som) / inw) }];
  }).sort((a, b) => a.bedrag - b.bedrag);
}

/** Het voorbeeld: Woudenberg, met de gemeenten die eraan grenzen. */
export const VOORBEELD = { slug: 'woudenberg', code: 'GM0351' };
export const BUREN = ['GM0351', 'GM0203', 'GM0327', 'GM0339', 'GM0279', 'GM1581', 'GM0355'];
