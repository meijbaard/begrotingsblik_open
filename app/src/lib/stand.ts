// DE STAND IN VIER TEGELS
//
//   Bovenaan de startpagina vier tegels, elk het antwoord op één vraag:
//
//     Waar staan we        welk P&C-stuk ligt achter ons, welk komt eraan
//     Structureel          is er structureel ruimte of tekort
//     Waar wijkt het af    waar zit de begroting elk jaar naast
//     Geld van het Rijk    geven we meer of minder uit dan het Rijk verdeelt
//
//   Vier is bewust: meer nieuwe stukken informatie houdt niemand in één blik
//   vast (het werkgeheugen telt er drie à vier). De tegels zijn grijs; alleen
//   een afwijking krijgt een signaalwoord, en dat woord staat er altijd bij, zodat
//   kleur nooit het enige teken is.
//
// ÉÉN BRON PER CIJFER
//   Elk getal hier rekent met dezelfde libfuncties als de pagina waar de tegel
//   naartoe linkt (lib/cyclus.ts, ketting() en kern() uit lib/structureel.ts).
//   Een tegel die iets anders zegt dan zijn pagina is erger dan geen tegel.
//   Ontbreekt de bron voor een gemeente, dan is er geen tegel: een lege plek
//   met een streepje erin is ruis.
//
// Puur, zonder Vue: getoetst in stand.test.ts.
import { type Cyclus } from './cyclus.ts';
import { ketting, kern, positie, type Structureel } from './structureel.ts';
import { bedragLeesbaar } from './bedrag.ts';

export interface Tegel {
  id: 'cyclus' | 'structureel' | 'afwijking' | 'rijk';
  titel: string;
  /** Het antwoord, kort: een naam, een bedrag of een verhouding. */
  waarde: string;
  /** Eén regel die zegt wat de waarde betekent. */
  sub: string;
  /** Een afwijking in één woord of een paar woorden; null = niets bijzonders. */
  signaal: string | null;
  naar: { name: string; hash?: string };
}

const klein = (t: string) => t.charAt(0).toLowerCase() + t.slice(1);
const verhouding = (x: number) =>
  x.toLocaleString('nl-NL', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Waar staan we in de P&C-cyclus. Null zonder enig ingelezen stuk. */
export function cyclusTegel(c: Cyclus): Tegel | null {
  if (!c.laatste) return null;
  const v = c.volgende;
  const achter = c.achter.length;
  return {
    id: 'cyclus',
    titel: 'Waar staan we',
    waarde: v ? `Op weg naar ${klein(v.naam)}` : c.laatste.naam,
    sub: v
      ? `${v.verwacht.charAt(0).toUpperCase()}${v.verwacht.slice(1)}; laatst ingelezen: ${klein(c.laatste.naam)}`
      : 'het laatst ingelezen P&C-stuk',
    signaal: achter ? `${achter === 1 ? 'één stuk' : `${achter} stukken`} niet ingelezen` : null,
    naar: { name: 'financien' },
  };
}

/** De jaren waarover de tegel en het korte antwoord op Structureel rekenen:
 *  de laatste vier Iv3-jaren, zoals op die pagina. */
const vanafJaar = (s: Structureel) => s.iv3?.jaren.at(-4) ?? '0000';

/** Structureel ruimte of tekort: het gemiddelde jaarrekeningresultaat naast
 *  wat de begroting voor dezelfde jaren raamde. */
export function structureelTegel(s: Structureel | null | undefined): Tegel | null {
  if (!s) return null;
  const k = kern(ketting(s), vanafJaar(s));
  if (!k.jaren.length || k.rekeningGemiddeld == null) return null;
  const periode = k.jaren.length > 1 ? `${k.jaren[0]}–${k.jaren.at(-1)}` : k.jaren[0];
  const prim = k.primGemiddeld;
  // Een rekening die jaar na jaar ver boven de begroting uitkomt, is geen
  // tekort maar wel het gesprek: waar zit de ruimte die er elk jaar achteraf
  // blijkt? "Ver" is relatief: het verschil is groter dan de helft van het
  // grootste van de twee bedragen (Woudenberg 2022–2025: +3,7 mln tegen +0,4
  // mln geraamd). Geen vast bedrag als drempel: wat bij Woudenberg veel is,
  // is bij Utrecht ruis.
  const rek = k.rekeningGemiddeld;
  const ruimer = prim != null && rek > 0 && rek - prim > Math.max(Math.abs(prim), Math.abs(rek)) / 2;
  return {
    id: 'structureel',
    titel: 'Structureel',
    waarde: `${bedragLeesbaar(k.rekeningGemiddeld, { plus: true })} per jaar`,
    sub: prim != null
      ? `gemiddeld resultaat in de jaarrekening ${periode}; de begroting raamde gemiddeld ${bedragLeesbaar(prim, { plus: true })}`
      : `gemiddeld resultaat in de jaarrekening ${periode}`,
    signaal: k.rekeningGemiddeld < 0
      ? `tekort in ${k.rekeningTekorten} van ${k.jaren.length} jaar`
      : ruimer ? 'ruimer dan begroot' : null,
    naar: { name: 'structureel' },
  };
}

/** Waar de begroting elk jaar naast zit: de clusters die de primitieve
 *  begroting jaar na jaar te laag raamt (patroon uit de Iv3-reeks). */
export function afwijkingTegel(s: Structureel | null | undefined): Tegel | null {
  const clusters = (s?.iv3?.clusters ?? []).filter((c) => !c.dekking);
  if (!clusters.length) return null;
  const te = clusters
    .filter((c) => c.patroon.soort === 'te_laag_geraamd')
    .sort((a, b) => b.patroon.gemiddeld_laatste4 - a.patroon.gemiddeld_laatste4);
  const g = te[0];
  return {
    id: 'afwijking',
    titel: 'Waar wijkt het af',
    waarde: te.length ? `${te.length} van ${clusters.length} clusters` : 'Geen vast patroon',
    sub: g
      ? `elk jaar duurder dan geraamd; het meest: ${g.naam}, gemiddeld ${bedragLeesbaar(g.patroon.gemiddeld_laatste4, { plus: true })} per jaar`
      : 'geen cluster komt jaar na jaar boven de raming uit',
    signaal: te.length ? 'structureel te laag geraamd' : null,
    naar: { name: 'structureel', hash: '#per-taakveld' },
  };
}

/** Geld van het Rijk: de netto lasten naast wat het rekenmodel van het
 *  gemeentefonds verdeelt, in het laatste jaar met een jaarrekening, naast de
 *  vergelijkbare gemeenten. */
export function rijkTegel(s: Structureel | null | undefined): Tegel | null {
  const v = s?.vergelijk;
  const jaar = v?.au.laatste_rekening;
  if (!v || !jaar) return null;
  const eigen = v.au.totaal.eigen[jaar]?.ratio;
  if (eigen == null) return null;
  const mediaan = v.au.totaal.groep[jaar]?.ratio?.mediaan ?? null;
  const p = positie(eigen, mediaan);
  // Het cluster dat het verst boven zijn deel van de verdeling uitkomt: daar
  // zit het gesprek over de juiste potjes.
  const boven = v.au.clusters
    .map((c) => ({ naam: c.naam, r: c.eigen[jaar]?.ratio ?? null }))
    .filter((c): c is { naam: string; r: number } => c.r != null && c.r >= 1.15)
    .sort((a, b) => b.r - a.r)[0];
  const delen = [`uitgaven ÷ rijksverdeling ${jaar}`];
  if (mediaan != null) delen.push(`vergelijkbare gemeenten ${verhouding(mediaan)}`);
  if (boven) delen.push(`het meest erboven: ${boven.naam} (${verhouding(boven.r)})`);
  return {
    id: 'rijk',
    titel: 'Geld van het Rijk',
    waarde: `${verhouding(eigen)} × de verdeling`,
    sub: delen.join('; '),
    signaal: p === 'hoger' ? 'meer dan vergelijkbare gemeenten' : p === 'lager' ? 'minder dan vergelijkbare gemeenten' : null,
    naar: { name: 'structureel', hash: '#rijksverdeling' },
  };
}

/** De tegels die er voor deze gemeente zijn, in vaste volgorde. */
export function standTegels(c: Cyclus | null, s: Structureel | null | undefined): Tegel[] {
  return [c ? cyclusTegel(c) : null, structureelTegel(s), afwijkingTegel(s), rijkTegel(s)]
    .filter((t): t is Tegel => !!t);
}
