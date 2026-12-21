// WAT EEN DOMEIN KOST, PER TAAKVELD
//
//   Onderwijs, Vrije tijd, Wonen en Buitenruimte kregen een domein omdat ze in
//   de begroting groot zijn. Hun
//   eerste pagina beantwoordt de vraag die voor elke gemeente te beantwoorden
//   is: wat kost het, waaraan, en klopt de raming? Uit de Iv3-levering aan het
//   CBS, dezelfde bron als Afwijkingen, voor elke gemeente.
//
//   Netto = lasten min baten, × € 1.000, per klassiek taakveld (naarKlassiek:
//   de splitsingen van 2023 en 2025 tellen bij hun ouder). De taakvelden per
//   pagina zijn die van het cluster in genereer_structureel.mjs, zodat de
//   geldregel bovenaan en de tabel eronder over hetzelfde gaan.
//
// Puur, zonder Vue: getoetst in domeinkosten.test.ts.
import {
  naarKlassiek, levering, jarenMet, taakveldNaam, perInwoner,
  type Iv3Gemeente, type Iv3Taakvelden,
} from './iv3.ts';

export interface DomeinKostenDef {
  /** Het domein in lib/paginas.ts. */
  domein: string;
  /** Klassieke taakveldcodes, in leesvolgorde. */
  codes: string[];
  /** Hoe het domein in een zin heet ("sport, cultuur en groen"). */
  onderwerp: string;
  /** Taakvelden die onder het totaal apart staan en er niet in meetellen.
   *  Alleen de grondexploitatie: winst of verlies op grond schommelt per jaar
   *  met de verkoop van kavels, en zou de kosten van wonen anders onleesbaar
   *  maken. De geldregel bovenaan (cluster 'ruimte') telt hem ook niet. */
  apart?: string[];
}

export const DOMEIN_KOSTEN: Record<string, DomeinKostenDef> = {
  onderwijs: { domein: 'Onderwijs', codes: ['4.1', '4.2', '4.3'], onderwerp: 'onderwijs' },
  vrijetijd: { domein: 'Vrije tijd', codes: ['5.1', '5.2', '5.3', '5.4', '5.5', '5.6', '5.7'], onderwerp: 'sport, cultuur, recreatie en groen' },
  wonen: { domein: 'Wonen', codes: ['8.1', '8.3'], apart: ['8.2'], onderwerp: 'ruimtelijke ordening en wonen' },
  buitenruimte: { domein: 'Buitenruimte', codes: ['2.1', '2.2', '2.3', '2.4', '2.5', '7.2', '7.3', '7.4', '7.5'], onderwerp: 'wegen, water, riolering, afval en milieu' },
};

export interface KostenRij {
  code: string;
  naam: string;
  /** Netto per jaar uit de jaarrekening, × € 1.000. */
  rekening: Record<number, number>;
  /** Netto in de primitieve begroting van het laatste rekeningjaar. */
  begroot: number | null;
}

export interface DomeinKosten {
  jaren: number[];
  laatste: number;
  rijen: KostenRij[];
  totaal: { rekening: Record<number, number>; begroot: number | null };
  /** De taakvelden uit `apart`, niet in het totaal. */
  apart: KostenRij[];
  /** Netto per inwoner in het laatste jaar, in hele euro's. */
  perInwoner: number | null;
}

const netto = (d: { l: number; b: number } | undefined) => (d ? (d.l ?? 0) - (d.b ?? 0) : 0);

/** De kosten van een domein over de laatste `aantal` rekeningjaren. null als er
 *  geen jaarrekening is. */
export function domeinKosten(
  def: DomeinKostenDef, g: Iv3Gemeente, tv: Pick<Iv3Taakvelden, 'taakvelden'>,
  inwoners: Record<string, number> | null | undefined, aantal = 3,
): DomeinKosten | null {
  const jaren = jarenMet(g, 'jaarrekening').sort((a, b) => a - b).slice(-aantal);
  if (!jaren.length) return null;
  const laatste = jaren.at(-1)!;
  const perJaar = new Map(jaren.map((j) => [j, naarKlassiek(levering(g, j, 'jaarrekening')!.taakvelden, tv)]));
  const beg = levering(g, laatste, 'begroting');
  const kBeg = beg ? naarKlassiek(beg.taakvelden, tv) : null;

  const rij = (code: string): KostenRij => ({
    code,
    naam: taakveldNaam(code, tv),
    rekening: Object.fromEntries(jaren.map((j) => [j, netto(perJaar.get(j)![code])])),
    begroot: kBeg ? netto(kBeg[code]) : null,
  });
  // Een taakveld dat in geen enkel jaar iets boekt, is ruis in de tabel.
  const iets = (r: KostenRij) => Object.values(r.rekening).some((v) => v !== 0) || (r.begroot ?? 0) !== 0;
  const rijen = def.codes.map(rij).filter(iets);
  const apart = (def.apart ?? []).map(rij).filter(iets);

  const som = (f: (r: KostenRij) => number) => rijen.reduce((s, r) => s + f(r), 0);
  const totaal = {
    rekening: Object.fromEntries(jaren.map((j) => [j, som((r) => r.rekening[j])])),
    begroot: kBeg ? som((r) => r.begroot ?? 0) : null,
  };
  return {
    jaren, laatste, rijen, totaal, apart,
    perInwoner: perInwoner(totaal.rekening[laatste], inwoners?.[String(laatste)]),
  };
}

/** Het grootste taakveld in het laatste jaar, als dat minstens een kwart van
 *  het totaal is; anders zegt "het grootste deel" niets. */
export function grootste(k: DomeinKosten): KostenRij | null {
  const t = k.totaal.rekening[k.laatste];
  if (!(t > 0)) return null;
  const top = [...k.rijen].sort((a, b) => b.rekening[k.laatste] - a.rekening[k.laatste])[0];
  // Groter dan het totaal kan (baten elders, zoals heffingen): dan is het geen deel.
  return top && top.rekening[k.laatste] >= t / 4 && top.rekening[k.laatste] <= t ? top : null;
}
