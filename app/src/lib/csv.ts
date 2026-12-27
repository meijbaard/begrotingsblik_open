// Een tabel op het scherm als csv-bestand.
//
// Het bestand bevat precies wat er in de tabel staat, dus ook de gekozen jaren en
// filters. Bedragen worden gewone getallen: "€ 21.971k" wordt 21971000. Wat op het
// scherm afgerond is, blijft dus afgerond.
//
// Puntkomma, komma als decimaalteken en een BOM: zo opent een Nederlandse Excel het
// zonder importscherm.

const FACTOR: Record<string, number> = { k: 1e3, mln: 1e6, mld: 1e9 };

/** Een bedrag of getal als csv-getal, of null als het gewone tekst is. */
export function alsGetal(tekst: string): string | null {
  const t = tekst.replace(/[\s\u00a0\u202f]+/g, '').replace(/[−–]/g, '-');
  const m = /^([+-]?)€?([+-]?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(k|mln|mld)?$/.exec(t);
  if (!m || (m[1] && m[2])) return null;
  const [, voor, na, heel, deel = '', eenheid] = m;
  const min = voor === '-' || na === '-' ? '-' : '';
  const cijfers = heel.replace(/\./g, '');
  if (!eenheid) return min + cijfers + (deel ? `,${deel}` : '');
  // Via gehele getallen, zodat 5,6 mln geen 5599999,999 wordt.
  const waarde = Math.round(Number(`${cijfers}${deel}`) * FACTOR[eenheid]) / 10 ** deel.length;
  return min + String(waarde).replace('.', ',');
}

/** Eén cel: getallen kaal, tekst zo nodig tussen aanhalingstekens. */
export function csvCel(tekst: string, getal = false): string {
  const schoon = tekst.replace(/[\s\u00a0\u202f]+/g, ' ').trim();
  if (/^[–—-]$/.test(schoon)) return '';
  const n = getal || schoon.includes('€') ? alsGetal(schoon) : null;
  if (n !== null) return n;
  // Een spreadsheet leest tekst die zo begint als een formule.
  const veilig = /^[=+\-@−]/.test(schoon) && !/^[+\-−]\s?[€\d]/.test(schoon) ? `'${schoon}` : schoon;
  return /[;"\n]/.test(veilig) ? `"${veilig.replace(/"/g, '""')}"` : veilig;
}

export interface Cel { tekst: string; getal: boolean; breed: number; hoog: number }

/** Rijen met samengevoegde cellen worden rechte rijen: de waarde staat in de
 *  eerste cel en de rest is leeg, zodat elke kolom op zijn plek blijft. */
export function maakCsv(rijen: Cel[][]): string {
  const bezet: number[] = [];
  const uit: string[][] = [];
  for (const rij of rijen) {
    const regel: string[] = [];
    const schuif = () => { while (bezet[regel.length] > 0) { bezet[regel.length]--; regel.push(''); } };
    for (const c of rij) {
      schuif();
      for (let i = 0; i < c.breed; i++) {
        if (c.hoog > 1) bezet[regel.length] = c.hoog - 1;
        regel.push(i === 0 ? csvCel(c.tekst, c.getal) : '');
      }
    }
    schuif();
    uit.push(regel);
  }
  const breedte = Math.max(0, ...uit.map((r) => r.length));
  return `\ufeff${uit.map((r) => [...r, ...Array(breedte - r.length).fill('')].join(';')).join('\r\n')}\r\n`;
}

/** Een bestandsnaam uit losse delen: 'Soest', 'Lasten en baten' → soest-lasten-en-baten.csv */
export function bestandsnaam(...delen: (string | null | undefined)[]): string {
  const naam = delen.filter(Boolean).join(' ').normalize('NFD').replace(/\p{M}/gu, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 90).replace(/-+$/, '');
  return `${naam || 'tabel'}.csv`;
}

/** De cellen van een tabel zoals een lezer ze ziet, zonder iconen en hulptekst. */
export function leesTabel(tabel: HTMLTableElement): Cel[][] {
  return [...tabel.rows].map((rij) => [...rij.cells].map((cel) => {
    const kopie = cel.cloneNode(true) as HTMLElement;
    kopie.querySelectorAll('svg, [aria-hidden="true"], [role="note"], select, input').forEach((e) => e.remove());
    // Een onderdeel op een eigen regel plakt anders vast aan het woord ervoor.
    kopie.querySelectorAll('br, span, small, div, p').forEach((e) => e.before(' '));
    return {
      tekst: kopie.textContent ?? '', getal: cel.tagName === 'TD' && cel.classList.contains('num'),
      breed: cel.colSpan || 1, hoog: cel.rowSpan || 1,
    };
  })).filter((r) => r.length > 0);
}
