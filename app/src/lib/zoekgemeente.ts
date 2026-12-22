// Een gemeente zoeken op naam. Zonder accenten en leestekens, zodat "sudwest" en
// "den haag" ook iets vinden; wie met de letters begint staat boven wie ze
// ergens middenin heeft.

export interface Zoekbaar { slug: string; naam: string; provincie?: string; ook?: string; volledig?: boolean }

export const kaal = (t: string) => t.normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
  .toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

function rang(naam: string, vraag: string): number {
  const n = kaal(naam);
  if (n === vraag) return 0;
  if (n.startsWith(vraag)) return 1;
  if (` ${n}`.includes(` ${vraag}`)) return 2;
  return n.includes(vraag) ? 3 : 9;
}

/** De treffers, beste eerst. Een lege vraag geeft de gemeenten met alle
 *  pagina's, want die lijst is kort genoeg om te tonen. */
export function zoekGemeenten<T extends Zoekbaar>(lijst: readonly T[], vraag: string, max = 12): T[] {
  const v = kaal(vraag);
  if (!v) return lijst.filter((g) => g.volledig);
  return lijst
    .map((g) => ({ g, r: Math.min(rang(g.naam, v), g.ook ? rang(g.ook, v) : 9) }))
    .filter((x) => x.r < 9)
    .sort((a, b) => a.r - b.r || a.g.naam.localeCompare(b.g.naam, 'nl'))
    .slice(0, max)
    .map((x) => x.g);
}
