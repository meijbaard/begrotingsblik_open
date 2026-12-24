// Werk en inkomen uit de Iv3-levering: de taakvelden 6.3, 6.4 en 6.5. Gebruikt door
// scripts/genereer_werk_iv3.mjs (legt ze vast in data/gemeenten/<slug>/) en door
// Participatie voor een gemeente zonder verwerkte jaarstukken.
import { WERK_TAAKVELDEN } from './kern.ts';
import type { Iv3Gemeente } from './iv3.ts';

const DATADERDEN = 'https://dataderden.cbs.nl/ODataApi/OData';
const AANTAL_JAREN = 2;

/** De jaren met een jaarrekening waarin minstens één van de drie taakvelden
 *  gevuld is, nieuwste eerst. */
export function rekeningjaren(iv3: Iv3Gemeente): string[] {
  return Object.keys(iv3?.jaren ?? {})
    .filter((j) => {
      const tv = iv3.jaren[j]?.jaarrekening?.taakvelden;
      return tv && WERK_TAAKVELDEN.some((id) => tv[id] && (tv[id].l != null || tv[id].b != null));
    })
    .sort((a, b) => Number(b) - Number(a));
}

/** De WERK_IV3-sectie voor één gemeente, of null als de levering niets bruikbaars
 *  heeft. `namen` komt uit data/iv3/taakvelden.json; `tabellen` uit de
 *  metadata van het gemeentebestand (jaar → CBS-tabel). */
export function werkIv3(iv3: Iv3Gemeente, namen: Record<string, { naam: string }>) {
  const jaren = rekeningjaren(iv3).slice(0, AANTAL_JAREN);
  if (!jaren.length) return null;
  const code = iv3.gemeente?.code;
  const tabellen = iv3.metadata?.tabellen ?? {};
  const kolommen = Object.fromEntries(jaren.map((j, i) => [`rek${j}`, i]));
  const cel = (j: string, id: string, kant: 'l' | 'b') => {
    const v = iv3.jaren[j].jaarrekening?.taakvelden[id]?.[kant];
    return typeof v === 'number' && Number.isFinite(v) ? v : null;
  };
  const taakvelden: Record<string, { naam: string; l: (number | null)[]; b: (number | null)[] }> = {};
  for (const id of WERK_TAAKVELDEN) {
    if (!jaren.some((j) => iv3.jaren[j].jaarrekening?.taakvelden[id])) continue;
    taakvelden[id] = {
      naam: namen?.[id]?.naam ?? id,
      l: jaren.map((j) => cel(j, id, 'l')),
      b: jaren.map((j) => cel(j, id, 'b')),
    };
  }
  const per = <T>(f: (j: string) => T): Record<string, T> => Object.fromEntries(jaren.map((j) => [j, f(j)]));
  return {
    bron: {
      sleutel: 'cbs_iv3_gemeenten',
      naam: 'CBS — Gemeenten <jaar> onbewerkte Iv3-data',
      instantie: 'CBS',
      gemeentecode: code,
      verslagsoort: 'jaarrekening',
      tabellen: per((j) => tabellen[j] ?? null),
      // De TableInfos van de tabel: titel, omschrijving en periode, leesbaar
      // zonder de hele dataset te downloaden.
      urls: per((j) => (tabellen[j] ? `${DATADERDEN}/${tabellen[j]}/TableInfos` : null)),
      plaatsing: per((j) => iv3.jaren[j].jaarrekening?.plaatsing ?? null),
      opgehaald: per((j) => iv3.jaren[j].jaarrekening?.opgehaald ?? null),
      bestand: `data/iv3/gemeente/${code}.json`,
    },
    duiding: {
      wat: 'Lasten en baten op de taakvelden 6.3 Inkomensregelingen, 6.4 WSW en beschut werk en 6.5 Arbeidsparticipatie, zoals de gemeente ze in de jaarrekening aan het CBS leverde (Iv3).',
      hoe: 'Overgenomen uit de Iv3-levering: per taakveld de som van alle lasten- en batencategorieën; de tweede, gecorrigeerde plaatsing als die er is. Afgeleid door scripts/genereer_werk_iv3.mjs, niet met de hand.',
      peildatum: `jaarrekening ${jaren.join(' en ')}`,
      bron: 'cbs_iv3_gemeenten',
      eenheid: '× € 1.000',
      // De vergelijking achter de tweede zin draait elke keer mee (zie draai()):
      // in november 2026 week geen van de vijf gemeenten met beide bronnen meer
      // dan één eenheid (€ 1.000) af. Wordt dat ooit meer, dan meldt het script het.
      let_op: 'Dit is niet de taakveldbijlage uit de eigen jaarstukken. De toerekening in de Iv3-levering kan daarvan afwijken; bij de gemeenten waarvan beide er zijn, verschillen ze op deze drie taakvelden hooguit € 1.000 (afronding).',
    },
    kolommen,
    taakvelden,
  };
}
