// Waar staan we in de P&C-cyclus?
//
// Afgeleid uit twee dingen die er al zijn: de datum van vandaag en de stukken
// die van deze gemeente zijn ingelezen. Niemand hoeft het in te vullen. Wie in
// december de najaarsnota heeft ingelezen, ziet: het jaar is bijna rond, de
// volgende stukken zijn de jaarrekening, de voorjaarsnota en de kadernota.
//
// TWEE MOMENTEN PER JAAR
//   Rond juni/juli van jaar J, vaak tegelijk aangeboden:
//     jaarstukken J-1    wat er in het vorige jaar echt is gebeurd
//     voorjaarsnota J    de eerste bijstelling van het lopende jaar
//     kadernota J+1      de kadernota, kaderbrief of perspectiefnota: de
//                        opmaat naar de begroting en de start van de cyclus
//   Rond oktober/november van jaar J:
//     begroting J+1
//     najaarsnota J      de laatste bijstelling van het lopende jaar
//   Het jaar bij een kadernota is het begrotingsjaar waar hij de opmaat naar
//   is, zoals fetch_pc_documenten.py het vastlegt (kadernota 2027 verschijnt in
//   de zomer van 2026).
//
// WAT "INGELEZEN" BETEKENT
//   Eerst de lijst P&C-stukken van de gemeente, als die er is (soort en jaar,
//   geen inhoud). Daarnaast tellen de cijfers:
//     jaarstukken J   — er is een jaarrekening voor J
//     voor-/najaar J  — er is een tussenrapportage voor J
//     begroting J     — er zijn begrotingscijfers voor J, én het is na
//                       1 september van J-1. Een begroting bevat ook de
//                       meerjarenraming: begroting 2026 heeft al cijfers voor
//                       2027. Vóór september kan begroting 2027 er nog niet
//                       zijn, dus dan tellen die cijfers als raming.
//   Zonder stukkenlijst valt de kadernota weg, en zonder stukkenlijst én zonder
//   tussenrapportages ook de voor- en najaarsnota: een stap die we niet kunnen
//   controleren, tonen we niet als "er" of als "ontbreekt".

export type StukSoort = 'jaarstukken' | 'voorjaarsnota' | 'kadernota' | 'begroting' | 'najaarsnota';

export interface Stukken {
  /** De P&C-stukken van de gemeente (soort en jaar), of null als die lijst er niet is. */
  pc: { soort: string; jaar: number }[] | null;
  /** Jaren met een jaarrekening in de cijfers. */
  rekeningen: string[];
  /** Jaren met begrotingscijfers (inclusief meerjarenraming). */
  begrotingen: string[];
  /** Per jaar de tussenrapportages: 'voorjaar' en/of 'najaar'. */
  rapportages: Record<string, string[]> | null;
}

export interface CyclusStap {
  soort: StukSoort;
  /** Het jaar waar het stuk over gaat. */
  jaar: number;
  naam: string;
  /** Het moment waarop het in de raad komt: 'zomer' of 'najaar' van `kalenderjaar`. */
  moment: 'zomer' | 'najaar';
  kalenderjaar: number;
  /** In woorden, kort: 'jun/jul 2027'. */
  wanneer: string;
  /** In woorden, voor een zin: 'rond juni/juli 2027'. */
  verwacht: string;
  sleutel: number;
  ingelezen: boolean;
  /** Na deze datum (JJJJ-MM-DD) is het stuk er gewoonlijk; zonder is het laat. */
  uiterlijk: string;
}

export interface Cyclus {
  stappen: CyclusStap[];
  laatste: CyclusStap | null;
  volgende: CyclusStap | null;
  /** Stukken die er volgens de gebruikelijke planning al hadden moeten zijn. */
  achter: CyclusStap[];
  zin: string;
  /** De vraag om met de organisatie te bespreken, bij het volgende stuk. */
  vraag: string;
}

const NAAM: Record<StukSoort, string> = {
  jaarstukken: 'Jaarrekening',
  voorjaarsnota: 'Voorjaarsnota',
  kadernota: 'Kadernota',
  begroting: 'Begroting',
  najaarsnota: 'Najaarsnota',
};

type Basis = Omit<CyclusStap, 'ingelezen'>;

/** De stappen van kalenderjaar J, in de volgorde van de raad. */
function stappenVan(J: number): Basis[] {
  const zomer = (soort: StukSoort, jaar: number, volg: number): Basis => ({
    soort, jaar, naam: `${NAAM[soort]} ${jaar}`, moment: 'zomer', kalenderjaar: J,
    wanneer: `jun/jul ${J}`, verwacht: `rond juni/juli ${J}`,
    sleutel: J * 12 + 5 + volg / 10, uiterlijk: `${J}-08-15`,
  });
  const najaar = (soort: StukSoort, jaar: number, volg: number): Basis => ({
    soort, jaar, naam: `${NAAM[soort]} ${jaar}`, moment: 'najaar', kalenderjaar: J,
    wanneer: `okt/nov ${J}`, verwacht: `rond oktober/november ${J}`,
    sleutel: J * 12 + 9 + volg / 10, uiterlijk: `${J}-12-31`,
  });
  return [
    zomer('jaarstukken', J - 1, 0),
    zomer('voorjaarsnota', J, 1),
    zomer('kadernota', J + 1, 2),
    najaar('begroting', J + 1, 0),
    najaar('najaarsnota', J, 1),
  ];
}

function isIngelezen(s: Basis, st: Stukken, vandaag: string): boolean {
  if (st.pc?.some((p) => p.soort === s.soort && p.jaar === s.jaar)) return true;
  const j = String(s.jaar);
  switch (s.soort) {
    case 'jaarstukken': return st.rekeningen.includes(j);
    case 'voorjaarsnota': return !!st.rapportages?.[j]?.includes('voorjaar');
    case 'najaarsnota': return !!st.rapportages?.[j]?.includes('najaar');
    case 'begroting': return st.begrotingen.includes(j) && vandaag >= `${s.jaar - 1}-09-01`;
    case 'kadernota': return false;
  }
}

const VRAAG: Record<StukSoort, string> = {
  jaarstukken: 'Welke afwijkingen uit de tussenrapportages verwacht de organisatie nog in de jaarrekening, en welke daarvan komen elk jaar terug?',
  voorjaarsnota: 'Welke uitkomsten van de jaarrekening werken door in dit jaar, en zijn ze al in de begroting verwerkt?',
  kadernota: 'Welke structurele tegen- en meevallers uit de jaarrekening en de voorjaarsnota neemt de kadernota mee, en wat betekent dat voor de ruimte in de begroting?',
  begroting: 'Welke bijstellingen van de afgelopen jaren komen structureel in de nieuwe begroting, en waar zit de ruimte?',
  najaarsnota: 'Welke afwijkingen van dit jaar zijn eenmalig, en welke komen volgend jaar terug?',
};

const lijst = (namen: string[]) =>
  namen.length <= 1 ? namen.join('') : `${namen.slice(0, -1).join(', ')} en ${namen.at(-1)}`;
const klein = (s: CyclusStap) => s.naam.charAt(0).toLowerCase() + s.naam.slice(1);

/** Waar de gemeente staat in de cyclus, op `vandaag` (JJJJ-MM-DD). */
export function cyclus(vandaag: string, st: Stukken): Cyclus {
  const J = Number(vandaag.slice(0, 4));
  const metPc = !!st.pc && st.pc.length > 0;
  const metRapportages = metPc || (!!st.rapportages && Object.keys(st.rapportages).length > 0);
  const stappen = [J - 1, J, J + 1]
    .flatMap(stappenVan)
    .filter((s) => s.soort !== 'kadernota' || metPc)
    .filter((s) => metRapportages || (s.soort !== 'voorjaarsnota' && s.soort !== 'najaarsnota'))
    .map((s) => ({ ...s, ingelezen: isIngelezen(s, st, vandaag) }))
    .sort((a, b) => a.sleutel - b.sleutel);

  const laatsteIdx = stappen.map((s) => s.ingelezen).lastIndexOf(true);
  const laatste = laatsteIdx >= 0 ? stappen[laatsteIdx] : null;
  const volgende = laatste ? stappen.slice(laatsteIdx + 1).find((s) => !s.ingelezen) ?? null : null;
  // Achter: over de datum en niet ingelezen, maar alleen tot een jaar terug.
  // Wat langer geleden ontbreekt, is een beheerkwestie en geen nieuws vandaag.
  const jaarTerug = `${J - 1}${vandaag.slice(4)}`;
  const achter = stappen.filter((s) => !s.ingelezen && s.uiterlijk <= vandaag && s.uiterlijk > jaarTerug);

  let zin: string;
  if (!laatste) {
    zin = 'Er zijn voor deze gemeente nog geen recente P&C-stukken ingelezen.';
  } else if (!volgende) {
    zin = `Het laatst ingelezen stuk is de ${klein(laatste)}.`;
  } else {
    const fase = laatste.soort === 'najaarsnota'
      ? ` Het jaar ${laatste.jaar} is daarmee bijna rond; de jaarrekening laat zien wat er echt is uitgegeven.`
      : laatste.soort === 'kadernota'
        ? ` Dat is de opmaat naar de begroting ${laatste.jaar}.`
        : laatste.soort === 'begroting'
          ? ` Daarmee ligt het kader voor ${laatste.jaar} vast.`
          : '';
    const samen = stappen.filter((s) => s.moment === volgende.moment
      && s.kalenderjaar === volgende.kalenderjaar && !s.ingelezen);
    const wat = samen.length > 1
      ? `Rond ${volgende.verwacht.replace(/^rond /, '')} komen ${lijst(samen.map(klein))}, vaak tegelijk.`
      : `Het volgende is de ${klein(volgende)}, ${volgende.verwacht}.`;
    zin = `Het laatst ingelezen stuk is de ${klein(laatste)}.${fase} ${wat}`;
  }
  return { stappen, laatste, volgende, achter, zin, vraag: volgende ? VRAAG[volgende.soort] : '' };
}

/** Wat het blok toont: het moment van het laatst ingelezen stuk, het moment
 *  van het volgende, en wat er achter is. In de volgorde van de raad. */
export function cyclusVenster(c: Cyclus): CyclusStap[] {
  const zelfdeMoment = (a: CyclusStap | null) => (s: CyclusStap) =>
    !!a && s.moment === a.moment && s.kalenderjaar === a.kalenderjaar;
  return c.stappen.filter((s) =>
    zelfdeMoment(c.laatste)(s) || zelfdeMoment(c.volgende)(s) || c.achter.includes(s));
}
