// De taakveldcijfers van een gemeente (TV_DATA) staan per kolom, en welke kolom
// wat is verschilt per gemeente: TV_KOLOM zegt het. Nooit een vaste index nemen;
// zonder benoemde kolom geen oordeel.
export interface TvRij { naam: string; l: number[]; b: number[] }
export interface TvKolommen { rek: number; budget: number | null; prev: number | null; jaar: string }

// Leidt de kolomindexen af uit TV_KOLOM. rek<jaar> = realisatie (het hoogste
// jaar), defBeg<jaar> = de begroting na wijziging van datzelfde jaar (het
// budget), en een eerder jaar (defBeg of anders rek) om codewisselingen te
// herkennen. Ontbreekt TV_KOLOM of de realisatiekolom, dan null → geen oordeel.
export function tvKolommen(tvKolom: Record<string, number> | undefined | null): TvKolommen | null {
  if (!tvKolom) return null;
  const jaren = Object.keys(tvKolom)
    .map((k) => k.match(/^rek(\d{4})$/)?.[1])
    .filter((j): j is string => !!j)
    .map(Number)
    .sort((a, b) => b - a);
  if (!jaren.length) return null;
  const jaar = jaren[0];
  const prevJaar = jaren.find((j) => j < jaar);
  return {
    rek: tvKolom[`rek${jaar}`],
    budget: tvKolom[`defBeg${jaar}`] ?? null,
    prev: prevJaar != null
      ? (tvKolom[`defBeg${prevJaar}`] ?? tvKolom[`rek${prevJaar}`] ?? null)
      : null,
    jaar: String(jaar),
  };
}
