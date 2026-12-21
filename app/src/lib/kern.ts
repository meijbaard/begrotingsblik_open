// De kern per domein voor het Dashboard: per domein één tot drie cijfers, een
// zin die zegt wat ze betekenen, en waar dat betekenis heeft een status in
// woorden.
//
// DE REGEL DIE DIT BESTAND DRAAGT
//   Een dashboardcijfer dat afwijkt van zijn detailpagina is erger dan geen
//   cijfer: wie het overneemt in een raadsvraag en daarna de detailpagina
//   opent, vertrouwt geen van beide meer. Daarom rekent elke functie hier met
//   dezelfde bron en dezelfde libfuncties als de pagina waar de kaart naar
//   doorlinkt, en kiest ze het cijfer waarmee die pagina zelf opent:
//
//     Financiën              BASE_FIN.saldo en .jaarrekening, met de regels
//                            van Meerjaren.vue (laatste rekening, ravijnjaar)
//     Jeugd                  trajecten.json + verwijzerAandelen(), de kop van
//                            Jeugdlokaal.vue ("Trajecten zonder verwijzer")
//     Opvang & nieuwkomers   huisvesting.json + huisvestingsOordeel() zoals
//                            Huisvesting.vue, oekraine.json zoals Oekraine.vue
//     Participatie en inkomen TV_DATA 6.3–6.5 met tvKolommen() — of, zonder
//                            eigen taakvelden, WERK_IV3 (werkInvoer) —, GF_DATA
//                            en SPUK_DATA G2, zoals het blok "Wat er nu omgaat"
//                            op Participatie.vue
//     Landelijk gebied       landbouw.json en uplg/<slug>.json, zoals de
//                            structuur en de opgaven op Gebiedsproces.vue: wat
//                            er op eigen grond ligt en waar de gemeente een rol
//                            heeft. Alleen zonder die bestanden de oude telling
//                            uit depositie.json (stikstofKern), zoals Stikstof.vue
//
//   Een deel van die regels staat op de pagina's nog inline (Meerjaren,
//   Participatie, Stikstof). Die zijn hier letterlijk overgenomen en met
//   toetsen vastgelegd; de pagina's horen op termijn deze functies aan te
//   roepen, zodat er één bron is in plaats van twee kopieën die gelijk lopen
//   zolang niemand er één verandert.
//
// Puur en zonder Vue, zodat node --test het rechtstreeks leest. De extensies
// in de imports horen daarbij (zie lib/jeugd.ts).
import { bedragLeesbaar, bedragLeesbaarEuro } from './bedrag.ts';
import { tvKolommen, type TvKolommen, type TvRij } from './taakvelden.ts';
import {
  jaren, verwijzerAandelen, codeVanSlug, NEDERLAND, STATUS_LABEL,
  type Periode, type TrajectData, type RegioData,
} from './jeugd.ts';
import {
  laatstePeiling, huisvestingsOordeel, realisatiePct,
  type HuisvestingData, type OekraineData, type Oordeel,
} from './opvang.ts';
import {
  klasse, overschrijding, KLASSE_LABEL, inOmgeving, type DepositieData, type Klasse, type IndicatorData,
} from './stikstof.ts';
import type { UplgData } from './opendata.ts';

/** De vier kleuren die overal op het dashboard terugkomen. Nooit alleen als
 *  kleur tonen: elke status heeft hieronder een woord. */
export type Kleur = 'pos' | 'mid' | 'neg' | 'grijs';
export interface Status { kleur: Kleur; tekst: string }

// ── Kleine opmaak ─────────────────────────────────────────────────────────

const GETALWOORD = ['nul', 'één', 'twee', 'drie', 'vier', 'vijf', 'zes', 'zeven', 'acht', 'negen', 'tien'];
/** Tot en met tien in woorden, zoals in een raadsvoorstel; daarboven cijfers. */
export const telwoord = (n: number) => (n >= 0 && n <= 10 ? GETALWOORD[n] : n.toLocaleString('nl-NL'));
const meervoud = (n: number, een: string, meer: string) => (n === 1 ? een : meer);
/** Hele procenten, zoals pct0 op Jeugdlokaal: bij afgeronde CBS-aantallen is
 *  een decimaal schijnprecisie. */
export const pct0 = (v: number | null | undefined) => (v == null ? '—' : `${Math.round(v)}%`);
const getal = (v: number) => v.toLocaleString('nl-NL');
const metTeken = (v: number) => `${v > 0 ? '+' : ''}${getal(v)}`;

const MAANDEN = ['januari', 'februari', 'maart', 'april', 'mei', 'juni',
  'juli', 'augustus', 'september', 'oktober', 'november', 'december'];
/** '2026-07-01' → '1 juli 2026', zoals datumNL op de opvangpagina's. */
export function datumTekst(iso: string | null | undefined): string {
  if (!iso) return '';
  const [j, m, d] = iso.split('-').map(Number);
  if (!j || !m || !d) return iso;
  return `${d} ${MAANDEN[m - 1]} ${j}`;
}

// ── Financiën ─────────────────────────────────────────────────────────────

export interface Jaarbedrag { jaar: string; bedrag: number }
export interface FinKern {
  /** Het laatste jaar met een vastgestelde jaarrekening. */
  laatsteRekening: string;
  jaarresultaat: number | null;
  /** Het lopende begrotingsjaar en zijn saldo, als dat er is. */
  lopendJaar: string;
  saldoLopend: number | null;
  /** Gerealiseerde jaren: alle saldi t/m de laatste rekening. */
  realisatie: Jaarbedrag[];
  /** De meerjarenraming: alle saldi ná de laatste rekening. Dit is dezelfde
   *  reeks waar Meerjaren.vue het ravijnjaar in zoekt. */
  raming: Jaarbedrag[];
  tekortjaren: string[];
  /** Het eerste geraamde tekortjaar — het "ravijnjaar" van Meerjaren.vue. */
  eersteTekort: string | null;
  status: Status;
}

interface BaseFinLite {
  saldo?: Record<string, number>;
  jaarrekening?: Record<string, unknown>;
}

/**
 * De financiële kern. Regels gelijk aan Meerjaren.vue en het oude
 * Dashboard: realisatie = jaren waarvoor een jaarrekening bestaat; de rest
 * is raming; het ravijnjaar is het eerste geraamde jaar met saldo < 0; een
 * saldo van precies nul is sluitend. Saldo = baten − lasten, × € 1.000.
 */
export function financienKern(basefin: BaseFinLite | null | undefined, huidigJaar: string): FinKern | null {
  const saldo = basefin?.saldo ?? {};
  const alle = Object.keys(saldo).filter((j) => typeof saldo[j] === 'number').sort();
  if (!alle.length) return null;
  const laatsteRekening = Object.keys(basefin?.jaarrekening ?? {}).sort().at(-1) ?? '';
  const realisatie = alle.filter((j) => j <= laatsteRekening).map((jaar) => ({ jaar, bedrag: saldo[jaar] }));
  const raming = alle.filter((j) => j > laatsteRekening).map((jaar) => ({ jaar, bedrag: saldo[jaar] }));
  const tekortjaren = raming.filter((r) => r.bedrag < 0).map((r) => r.jaar);
  const saldoLopend = saldo[huidigJaar] ?? null;

  let status: Status;
  if (saldoLopend != null && saldoLopend < 0) {
    status = { kleur: 'neg', tekst: `Begroting ${huidigJaar} niet sluitend` };
  } else if (tekortjaren.length) {
    status = { kleur: 'mid', tekst: `${telwoord(tekortjaren.length)} ${meervoud(tekortjaren.length, 'tekortjaar', 'tekortjaren')} geraamd` };
  } else if (raming.length) {
    status = { kleur: 'pos', tekst: 'Meerjarenbeeld sluitend' };
  } else {
    status = { kleur: 'grijs', tekst: 'Geen raming' };
  }

  return {
    laatsteRekening,
    jaarresultaat: laatsteRekening ? saldo[laatsteRekening] ?? null : null,
    lopendJaar: huidigJaar,
    saldoLopend,
    realisatie,
    raming,
    tekortjaren,
    eersteTekort: tekortjaren[0] ?? null,
    status,
  };
}

/**
 * De conclusie bovenaan het dashboard, in woorden en uit dezelfde kern als de
 * kerncijfers eronder — niets in deze zin is los ingetypt. Een bestuurder
 * leest eerst de conclusie en daarna de onderbouwing; de cijfers moeten er
 * dus letterlijk mee kloppen (zie kern.test.ts).
 */
export function financienZin(naam: string, k: FinKern | null): string {
  if (!k) return '';
  const delen: string[] = [];
  if (k.laatsteRekening && k.jaarresultaat != null) {
    const v = k.jaarresultaat;
    delen.push(v === 0
      ? `${naam} sloot ${k.laatsteRekening} precies sluitend af.`
      : `${naam} sloot ${k.laatsteRekening} af met ${bedragLeesbaar(Math.abs(v))} ${v > 0 ? 'voordelig' : 'nadelig'}.`);
  }
  const n = k.tekortjaren.length;
  const tot = k.raming.at(-1)?.jaar ?? '';
  if (k.saldoLopend != null) {
    if (k.saldoLopend >= 0) {
      if (n === 1) delen.push(`De begroting ${k.lopendJaar} is sluitend, maar de gemeente raamt een tekort in ${k.eersteTekort}.`);
      else if (n > 1) delen.push(`De begroting ${k.lopendJaar} is sluitend, maar de gemeente raamt ${telwoord(n)} tekortjaren, het eerste in ${k.eersteTekort}.`);
      else if (tot && tot > k.lopendJaar) delen.push(`De begroting ${k.lopendJaar} is sluitend, en het meerjarenbeeld tot en met ${tot} ook.`);
      else delen.push(`De begroting ${k.lopendJaar} is sluitend.`);
    } else {
      const verder = k.tekortjaren.filter((j) => j !== k.lopendJaar).length;
      delen.push(`De begroting ${k.lopendJaar} is niet sluitend: er is een tekort van ${bedragLeesbaar(Math.abs(k.saldoLopend))} geraamd`
        + (verder ? `, en in het meerjarenbeeld tot en met ${tot} ${meervoud(verder, 'volgt', 'volgen')} nog ${telwoord(verder)} ${meervoud(verder, 'tekortjaar', 'tekortjaren')}.` : '.'));
    }
  } else if (k.raming.length) {
    delen.push(n
      ? `Het meerjarenbeeld tot en met ${tot} kent ${telwoord(n)} ${meervoud(n, 'tekortjaar', 'tekortjaren')}, het eerste in ${k.eersteTekort}.`
      : `Het meerjarenbeeld tot en met ${tot} is sluitend.`);
  }
  return delen.join(' ');
}

/** De ondertitel uit de data in plaats van uit manifest.bron: die tekst wordt
 *  met de hand bijgehouden en liep achter op de reeks (Woudenberg: "Jaarstukken
 *  2022-2025" boven een grafiek die bij 2021 begon). */
export function financienPeriode(k: FinKern | null): string {
  if (!k) return '';
  const span = (r: Jaarbedrag[]) => (r.length > 1 ? `${r[0].jaar}–${r.at(-1)!.jaar}` : r[0]?.jaar ?? '');
  const delen: string[] = [];
  if (k.realisatie.length) delen.push(`${k.realisatie.length > 1 ? 'jaarrekeningen' : 'jaarrekening'} ${span(k.realisatie)}`);
  if (k.raming.length) delen.push(`${k.raming.length > 1 ? 'ramingen' : 'raming'} ${span(k.raming)}`);
  return delen.join(', ');
}

/** Hoort het saldo uit de reeks BASE_FIN.saldo bij dit boekwerk en jaar?
 *  De reeks is één rij zonder onderscheid: t/m de laatste jaarrekening staat
 *  er het rekeningresultaat, daarna de raming uit de begroting (zie
 *  financienKern). Begroting & Rekening zette hem tot 12-12-2026 onder elke
 *  tabel als "Gerapporteerd saldo", ook onder de primitieve begroting van een
 *  jaar dat al een rekening had: bij Woudenberg stond onder de begroting
 *  2025 (programma's samen € 1,7 mln) het rekeningresultaat van € 3,6 mln,
 *  met een brug van € 2,0 mln die geen reservemutatie was. De begroting na
 *  wijziging heeft geen eigen saldo in de reeks en dus nooit een brug. */
export function saldoReeksGeldt(basefin: BaseFinLite | null | undefined,
  boek: 'begroting' | 'begrotingNW' | 'jaarrekening', jaar: string): boolean {
  if (typeof basefin?.saldo?.[jaar] !== 'number') return false;
  const heeftRekening = jaar in (basefin.jaarrekening ?? {});
  if (boek === 'jaarrekening') return heeftRekening;
  if (boek === 'begroting') return !heeftRekening;
  return false;
}

// ── Gemeentefonds ─────────────────────────────────────────────────────────

export interface GfRaming { label: string; jaren: Record<string, number> }
export interface GfInvoer { ramingen: GfRaming[]; realisatie: Record<string, number> }
export interface GfKern {
  /** Index in ramingen van de laatste vastgestelde begroting, of null. */
  begroting: number | null;
  /** Index van de laatste raming ná die begroting (een latere circulaire of
   *  bijstelling), of null als de begroting zelf de laatste stand is. */
  laatste: number | null;
  zin: string;
}

// Een begrotingsraming heet "Begroting 2026 (…)" of "Programmabegroting
// 2026-2029 (…)": het woord met een jaartal erachter. "Begroting na wijziging"
// is een bijstelling, geen nieuwe begroting.
const IS_BEGROTING = /^(programma)?begroting \d{4}/i;
const eersteJaar = (r: GfRaming) => Object.keys(r.jaren).sort()[0] ?? null;

/** Wat de Gemeentefonds-pagina bovenaan zegt, en welke twee ramingen in de
 *  grafiek kleur krijgen. De ramingen staan in de data in de volgorde waarin
 *  ze verschenen; daar leunt dit op.
 *
 *  De zin heeft twee delen, elk alleen als de data het draagt:
 *  1. het laatste gerealiseerde jaar tegen de raming waarmee dat jaar begon
 *     (de raming waarvan het eerste jaar dat jaar is);
 *  2. de laatste raming tegen de laatste begroting, in het eerste jaar van
 *     die laatste raming (bij Woudenberg: de meicirculaire 2026 tegen de
 *     begroting 2026, voor 2026).
 *  Bedragen × € 1.000, zoals GF_DATA. */
export function gemeentefondsKern(naam: string, gf: GfInvoer | null | undefined): GfKern | null {
  if (!gf?.ramingen?.length) return null;
  const r = gf.ramingen;
  let begroting: number | null = null;
  r.forEach((x, i) => { if (IS_BEGROTING.test(x.label.trim())) begroting = i; });
  // De laatste raming ná de begroting die nog over het begrotingsjaar of later
  // gaat. Een terugblik zoals Woerdens "Begroting na wijziging (eindstand
  // jaarstukken)", met alleen jaren vóór de begroting, is geen nieuwe stand.
  let laatste: number | null = null;
  if (begroting != null) {
    const vanaf = eersteJaar(r[begroting]) ?? '';
    r.forEach((x, i) => {
      if (i > begroting! && Object.keys(x.jaren).some((j) => j >= vanaf)) laatste = i;
    });
  }

  const delen: string[] = [];
  const realJaar = Object.keys(gf.realisatie ?? {}).sort().at(-1);
  if (realJaar) {
    const real = gf.realisatie[realJaar];
    const start = r.find((x) => eersteJaar(x) === realJaar && typeof x.jaren[realJaar] === 'number');
    const verschil = start ? real - start.jaren[realJaar] : null;
    delen.push(`In ${realJaar} ontving ${naam} ${bedragLeesbaar(real)} uit het gemeentefonds`
      + (verschil == null ? '.'
        : Math.abs(verschil) < 1 ? ', precies zoveel als bij de start van dat jaar geraamd.'
          : `, ${bedragLeesbaar(Math.abs(verschil))} ${verschil > 0 ? 'meer' : 'minder'} dan bij de start van dat jaar geraamd.`));
  }
  if (begroting != null && laatste != null) {
    const b = r[begroting];
    const l = r[laatste];
    const jaar = eersteJaar(l);
    if (jaar && typeof b.jaren[jaar] === 'number') {
      const v = l.jaren[jaar] - b.jaren[jaar];
      delen.push(Math.abs(v) < 1
        ? `De laatste raming, ${l.label}, verandert ${jaar} niet ten opzichte van de begroting.`
        : `Volgens de laatste raming, ${l.label}, valt ${jaar} ${bedragLeesbaar(Math.abs(v))} ${v > 0 ? 'hoger' : 'lager'} uit dan begroot.`);
    }
  }
  return { begroting, laatste, zin: delen.join(' ') };
}

// ── Jeugd ─────────────────────────────────────────────────────────────────

export interface JeugdKern {
  periode: Periode;
  /** Leeg bij definitieve cijfers, anders "voorlopig" of "nader voorlopig". */
  voorlopig: string;
  geen: number | null;
  geenN: number | null;
  trajecten: number | null;
  geenRegio: number | null;
  geenNl: number | null;
  regioNaam: string;
  eerste: { periode: Periode; geen: number | null } | null;
  zin: string;
}

/**
 * De kop van Lokaal opvangen: werkt het? — het aandeel trajecten zonder
 * verwijzer in het laatste jaar met cijfers, naast de jeugdzorgregio en
 * Nederland. Zelfde reeks als Jeugdlokaal.vue: alleen hele jaren, en alleen
 * jaren waarin de gemeente trajecten heeft.
 *
 * Bewust geen status: de streefwaarden op die pagina zijn een voorstel en geen
 * vastgesteld beleid, en een hoger of lager aandeel is geen oordeel. Het CBS
 * zegt er zelf bij dat verschillen deels uit de organisatie van de zorg komen.
 */
export function jeugdKern(t: TrajectData | null | undefined, code: string | null, regioCode: string | null): JeugdKern | null {
  if (!t || !code) return null;
  const cel = (c: string | null, p: string) => (c ? t.gebieden[c]?.reeks[p] : undefined) ?? null;
  const reeks = jaren(t.metadata.perioden ?? [])
    .map((p) => {
      const e = cel(code, p.code);
      const a = verwijzerAandelen(e);
      return {
        periode: p,
        trajecten: e?.totaal.trajecten ?? null,
        geenN: e?.verwijzers.geen?.trajecten ?? null,
        geen: a.geen ?? null,
        geenRegio: verwijzerAandelen(cel(regioCode, p.code)).geen ?? null,
        geenNl: verwijzerAandelen(cel(NEDERLAND, p.code)).geen ?? null,
      };
    })
    .filter((r) => r.trajecten != null);
  const laatste = reeks.at(-1);
  if (!laatste) return null;
  const eerste = reeks.length > 1 ? reeks[0] : null;
  const regioNaam = t.gebieden[regioCode ?? '']?.naam ?? 'Jeugdzorgregio';

  // Vergelijken op de afgeronde waarden die de lezer ziet: "34% tegen 34%"
  // mag niet als "hoger" in de zin staan.
  const r = (v: number | null) => (v == null ? null : Math.round(v));
  const eigen = r(laatste.geen);
  const regio = r(laatste.geenRegio);
  const vergelijk = eigen == null || regio == null ? ''
    : eigen > regio ? `, meer dan in de jeugdzorgregio (${pct0(regio)})`
    : eigen < regio ? `, minder dan in de jeugdzorgregio (${pct0(regio)})`
    : `, net als in de jeugdzorgregio`;
  const zin = eigen == null ? ''
    : `In ${laatste.periode.label} had ${pct0(eigen)} van de jeugdhulptrajecten geen verwijzer${vergelijk}. `
      + 'Dat is meestal hulp van het lokale team zelf.';

  return {
    periode: laatste.periode,
    voorlopig: laatste.periode.status !== 'definitief' ? STATUS_LABEL[laatste.periode.status] : '',
    geen: laatste.geen, geenN: laatste.geenN, trajecten: laatste.trajecten,
    geenRegio: laatste.geenRegio, geenNl: laatste.geenNl, regioNaam,
    eerste: eerste ? { periode: eerste.periode, geen: eerste.geen } : null,
    zin,
  };
}

/** De CBS-code en jeugdzorgregio bij een dashboard-slug, zoals
 *  gebruikJeugdKeuze() die afleidt. Null als de gemeente buiten de selectie
 *  van de jeugdcijfers valt — dan hoort er geen kaart te staan. */
export function jeugdCodes(regios: RegioData | null | undefined, slug: string): { code: string; regioCode: string | null } | null {
  const code = codeVanSlug(regios, slug);
  if (!code) return null;
  return { code, regioCode: regios?.gemeenten[code]?.jeugdregio ?? null };
}

// ── Opvang & nieuwkomers ──────────────────────────────────────────────────

export interface OpvangKern {
  statushouders: {
    peildatum: string; periode: string;
    taakstellingIncl: number; gerealiseerd: number; saldo: number;
    pct: number | null; oordeel: Oordeel; status: Status;
  } | null;
  oekraine: { peildatum: string; totaal: number; per1000: number; nlPer1000: number | null } | null;
  zin: string;
}

/** Het oordeel van huisvestingsOordeel() in een woord. De reden die erbij
 *  hoort komt letterlijk uit opvang.ts, net als op Huisvesting.vue. */
const OORDEEL_WOORD: Record<Kleur, string> = {
  pos: 'Opgave gehaald', mid: 'Binnen de marge', neg: 'Achterstand', grijs: 'Geen opgave',
};

/**
 * Twee cijfers, nooit opgeteld: de taakstelling statushouders (woningen, uit
 * het BZK-overzicht) en de ingeschreven Oekraïense ontheemden (CBS). Het zijn
 * andere mensen onder andere regels met elk een eigen peildatum; de kaart
 * toont ze daarom elk met hun eigen datum. Null als de gemeente in geen van
 * beide bronnen staat.
 */
export function opvangKern(huis: HuisvestingData | null | undefined, oek: OekraineData | null | undefined,
  slug: string, naam: string): OpvangKern | null {
  const p = laatstePeiling(huis?.peilingen);
  const rij = p?.gemeenten[slug] ?? null;
  const op = laatstePeiling(oek?.peilingen);
  const cel = op?.gemeenten[slug] ?? null;
  if (!rij && !cel) return null;

  let statushouders: OpvangKern['statushouders'] = null;
  if (p && rij) {
    const oordeel = huisvestingsOordeel(rij);
    statushouders = {
      peildatum: p.peildatum, periode: p.periode.label,
      taakstellingIncl: rij.taakstelling_incl, gerealiseerd: rij.realisatie_tot_peildatum,
      saldo: rij.saldo, pct: realisatiePct(rij), oordeel,
      status: { kleur: oordeel.kleur, tekst: OORDEEL_WOORD[oordeel.kleur] },
    };
  }
  const oekraine = op && cel
    ? { peildatum: op.peildatum, totaal: cel.totaal, per1000: cel.per_1000, nlPer1000: op.nederland?.per_1000 ?? null }
    : null;

  let zin = '';
  if (statushouders) {
    const s = statushouders;
    zin = s.taakstellingIncl <= 0
      ? `${naam} heeft dit halfjaar geen opgave voor statushouders.`
      : s.saldo >= 0
        ? `${naam} heeft de opgave voor statushouders van dit halfjaar gehaald: ${getal(s.gerealiseerd)} ${meervoud(s.gerealiseerd, 'persoon', 'personen')} gehuisvest bij een opgave van ${getal(s.taakstellingIncl)}.`
        : `${naam} heeft ${getal(s.gerealiseerd)} van de ${getal(s.taakstellingIncl)} statushouders van dit halfjaar gehuisvest; er zijn er nog ${getal(-s.saldo)} te gaan.`;
  } else if (oekraine) {
    zin = `In ${naam} staan ${getal(oekraine.totaal)} Oekraïense ontheemden ingeschreven.`;
  }
  return { statushouders, oekraine, zin };
}

export const saldoTekst = metTeken;

// ── Participatie en inkomen ───────────────────────────────────────────────

/** De taakvelden van "Wat er nu omgaat" op Participatie.vue. */
export const WERK_TAAKVELDEN = ['6.3', '6.4', '6.5'] as const;

export interface WerkKern {
  jaar: string;
  lasten: number; baten: number;
  /** Lasten − baten: netto-uitgaven, dus positief is geld dat de gemeente
   *  uitgeeft. Let op het teken: elders is saldo baten − lasten. */
  netto: number;
  rijk: { bedrag: number; verschil: number } | null;
  buig: { restant: number; rijksbijdrage: number; besteed: number } | null;
  zin: string;
  /** Waar de taakveldcijfers vandaan komen. Alleen gezet door werkKernUit();
   *  werkKern() zelf weet niet uit welk bestand zijn invoer kwam. */
  bron?: WerkBron;
}

/** De Iv3-afleiding in financien.json, geschreven door
 *  scripts/genereer_werk_iv3.mjs voor gemeenten zonder eigen taakveldbijlage. */
export interface WerkIv3 {
  bron: {
    sleutel: string; naam: string; instantie: string; gemeentecode: string;
    verslagsoort: string;
    tabellen: Record<string, string | null>; urls: Record<string, string | null>;
    plaatsing: Record<string, number | null>; opgehaald: Record<string, string | null>;
    bestand: string;
  };
  duiding: { wat: string; hoe: string; peildatum: string; bron: string; eenheid: string; let_op?: string };
  kolommen: Record<string, number>;
  taakvelden: Record<string, TvRij>;
}

/** De bron van de werk-en-inkomencijfers, zoals hij op de kaart en de pagina
 *  staat. Altijd een tekst, en een link waar er een is. */
export interface WerkBron {
  soort: 'jaarstukken' | 'iv3';
  /** Kort, voor de voet van de kaart. */
  tekst: string;
  /** Een externe link naar de bron (CBS-tabel); null bij de eigen jaarstukken,
   *  die geen vast adres hebben. */
  url: string | null;
  /** Alleen bij Iv3: de duiding voor <Cijferuitleg map="iv3">. */
  duiding?: WerkIv3['duiding'];
}

export interface WerkInvoer { tvData: Record<string, TvRij>; kol: TvKolommen; bron: WerkBron }

const isObject = (x: unknown): x is Record<string, unknown> => !!x && typeof x === 'object';

/**
 * Welke taakveldcijfers werk en inkomen voeden, in deze volgorde:
 *  1. TV_DATA uit de eigen jaarstukken, als een van 6.3–6.5 er staat én
 *     TV_KOLOM een rekeningkolom heeft. Het cijfer zoals de gemeente het zelf
 *     publiceerde, en dus het herkenbaarst.
 *  2. WERK_IV3: dezelfde taakvelden uit de Iv3-levering aan het CBS. Alleen
 *     voor gemeenten zonder (1); het script schrijft het niet bij de andere.
 *  3. Anders null: geen kaart, en de pagina zegt "Nog geen gegevens". Nooit
 *     cijfers van een andere gemeente.
 * Dezelfde volgorde als Financien.vue (eigenBron) voor de Iv3-benchmark.
 */
export function werkInvoer(fin: Record<string, unknown> | null | undefined): WerkInvoer | null {
  if (!fin) return null;
  const eigen = isObject(fin.TV_DATA) ? fin.TV_DATA as Record<string, TvRij> : null;
  const eigenKol = tvKolommen(isObject(fin.TV_KOLOM) ? fin.TV_KOLOM as Record<string, number> : null);
  if (eigen && eigenKol && WERK_TAAKVELDEN.some((id) => eigen[id])) {
    return { tvData: eigen, kol: eigenKol,
      bron: { soort: 'jaarstukken', tekst: 'eigen jaarstukken (taakveldenoverzicht)', url: null } };
  }
  const iv3 = isObject(fin.WERK_IV3) ? fin.WERK_IV3 as unknown as WerkIv3 : null;
  if (!iv3 || !isObject(iv3.taakvelden) || !isObject(iv3.kolommen)) return null;
  const kol = tvKolommen(iv3.kolommen);
  if (!kol || !WERK_TAAKVELDEN.some((id) => iv3.taakvelden[id])) return null;
  const tabel = iv3.bron?.tabellen?.[kol.jaar];
  const plaatsing = iv3.bron?.plaatsing?.[kol.jaar];
  return {
    tvData: iv3.taakvelden, kol,
    bron: {
      soort: 'iv3',
      tekst: `CBS, Iv3-levering jaarrekening ${kol.jaar}`
        + (plaatsing ? ` (${plaatsing}e plaatsing${tabel ? `, tabel ${tabel}` : ''})` : (tabel ? ` (tabel ${tabel})` : '')),
      url: iv3.bron?.urls?.[kol.jaar] ?? null,
      duiding: iv3.duiding,
    },
  };
}

/** werkKern() op financien.json als geheel, met de bron erbij. Het Dashboard
 *  en de dagstart roepen dit aan, zodat ze dezelfde bronkeuze maken. */
export function werkKernUit(fin: Record<string, unknown> | null | undefined): WerkKern | null {
  const inv = werkInvoer(fin);
  if (!inv) return null;
  const k = werkKern(inv.tvData, inv.kol, fin!.GF_DATA as Gf | undefined, fin!.SPUK_DATA as Spuk[] | undefined);
  return k ? { ...k, bron: inv.bron } : null;
}

interface Gf { clusters?: { naam: string; rijk2026?: number }[] }
interface Spuk { code?: string; restant?: number | null; rijksbijdrage?: number | null; besteed?: number | null }

/**
 * Netto-uitgaven werk en inkomen uit de rekening, tegenover de rijksverdeling
 * van het cluster Participatie, en het BUIG-resultaat. Dezelfde regels als
 * Participatie.vue: de rekeningkolom uit tvKolommen() — de aanroeper geeft die
 * mee, zodat TV_KOLOM nergens anders gelezen wordt — nooit geraden, want dan
 * zou een begroting als rekening kunnen staan; en BUIG alleen als de SiSa-regel
 * G2 een restant én een rijksbijdrage heeft.
 */
export function werkKern(tvData: Record<string, TvRij> | null | undefined,
  kol: TvKolommen | null,
  gf: Gf | null | undefined, spuk: Spuk[] | null | undefined): WerkKern | null {
  if (!tvData || !kol) return null;
  const rijen = WERK_TAAKVELDEN.map((id) => tvData[id]).filter(Boolean);
  if (!rijen.length) return null;
  const lasten = rijen.reduce((s, r) => s + (r.l?.[kol.rek] ?? 0), 0);
  const baten = rijen.reduce((s, r) => s + (r.b?.[kol.rek] ?? 0), 0);
  const netto = lasten - baten;

  const cluster = gf?.clusters?.find((c) => /participatie/i.test(c.naam));
  const rijk = cluster && typeof cluster.rijk2026 === 'number'
    ? { bedrag: cluster.rijk2026, verschil: netto - cluster.rijk2026 } : null;
  const g2 = spuk?.find((r) => r.code === 'G2');
  const buig = g2 && g2.restant != null && g2.rijksbijdrage != null
    ? { restant: g2.restant, rijksbijdrage: g2.rijksbijdrage, besteed: g2.besteed ?? 0 } : null;

  let zin = `De gemeente gaf in ${kol.jaar} per saldo ${bedragLeesbaar(netto)} uit aan werk en inkomen`;
  if (rijk) {
    zin += Math.round(rijk.verschil) === 0
      ? ', gelijk aan wat het Rijk daarvoor verdeelt.'
      : `, ${bedragLeesbaar(Math.abs(rijk.verschil))} ${rijk.verschil > 0 ? 'meer' : 'minder'} dan wat het Rijk daarvoor verdeelt.`;
  } else zin += '.';
  if (buig && Math.round(buig.restant) !== 0) {
    zin += ` Op de bijstand (BUIG) ${buig.restant < 0 ? 'legde de gemeente' : 'hield de gemeente'} ${bedragLeesbaarEuro(Math.abs(buig.restant))} ${buig.restant < 0 ? 'toe' : 'over'}.`;
  }
  return { jaar: kol.jaar, lasten, baten, netto, rijk, buig, zin };
}

// ── Landelijk gebied ──────────────────────────────────────────────────────

export interface StikstofKern {
  /** Raakt de gemeente zelf aan een Natura 2000-gebied? Zo niet, dan telt de
   *  kaart — net als Stikstof.vue — over alle gebieden in de dataset. */
  eigenGebied: boolean;
  totaal: number; boven: number; sterk: number;
  gebied: {
    naam: string; kdw: number; jaar: number | null; depositie: number | null; versie: string | null;
    overschrijding: number | null; klasse: Klasse; label: string;
  } | null;
  status: Status;
  zin: string;
}

/**
 * De telling uit de filterbalk van Stikstof.vue ("x van de y gebieden boven
 * de KDW, waarvan z sterk") en de kop-KPI's van het gebied dat die pagina als
 * eerste toont. Twee regels uit die pagina, bewust allebei overgenomen:
 *  - de telling neemt per gebied het laatste niet-prognosepunt;
 *  - de kop-KPI neemt het laatste punt uit de monitorversie, met terugval op
 *    alle niet-prognosepunten.
 */
export function stikstofKern(d: DepositieData | null | undefined, slug: string): StikstofKern | null {
  const alle = (d?.gebieden ?? []).filter((g) => inOmgeving(g, slug));
  if (!alle.length) return null;
  const eigen = alle.filter((g) => g.gemeenten.includes(slug));
  const lijst = eigen.length ? eigen : alle;
  const met = lijst.map((g) => {
    const p = [...g.depositie.filter((x) => !x.prognose)].sort((a, b) => a.jaar - b.jaar).at(-1);
    return klasse(p?.waarde, g.kdw);
  });
  const boven = met.filter((k) => k !== 'onder' && k !== 'onbekend').length;
  const sterk = met.filter((k) => k === 'sterk').length;

  const g = lijst[0];
  const punten = g.depositie.filter((p) => !p.prognose);
  const monitor = d?.metadata.monitorversie;
  const hoofd = monitor ? punten.filter((p) => p.versie === monitor) : [];
  const laatste = [...(hoofd.length ? hoofd : punten)].sort((a, b) => a.jaar - b.jaar).at(-1) ?? null;
  const k = klasse(laatste?.waarde, g.kdw);

  const status: Status = boven === 0
    ? { kleur: 'pos', tekst: 'Alle gebieden onder de KDW' }
    : { kleur: sterk ? 'neg' : 'mid', tekst: `${boven} van ${lijst.length} boven de KDW` };
  const waar = eigen.length ? 'die de gemeente raken' : 'in de omgeving';
  const hoofdletter = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
  const zin = boven === 0
    ? `Alle ${lijst.length} Natura 2000-gebieden ${waar} blijven onder de kritische depositiewaarde.`
    : `${hoofdletter(telwoord(boven))} van de ${lijst.length} Natura 2000-gebieden ${waar} `
      + `${boven === 1 ? 'krijgt' : 'krijgen'} meer stikstof dan de kritische depositiewaarde`
      + (sterk ? `; bij ${telwoord(sterk)} is dat meer dan de helft erboven.` : '.');

  return {
    eigenGebied: eigen.length > 0,
    totaal: lijst.length, boven, sterk,
    gebied: {
      naam: g.naam, kdw: g.kdw, jaar: laatste?.jaar ?? null, depositie: laatste?.waarde ?? null,
      versie: laatste?.versie ?? null,
      overschrijding: laatste ? overschrijding(laatste.waarde, g.kdw) : null,
      klasse: k, label: KLASSE_LABEL[k],
    },
    status, zin,
  };
}

/** Landelijk gebied zoals de gemeente het kan beïnvloeden (10-12-2026). De
 *  stikstofdepositie op Natura 2000 in de omgeving is een rijks- en
 *  provinciezaak; wat bij de gemeente ligt, is haar eigen grond: de
 *  landbouwbedrijven die er werken en de landbouwgrond waar het provinciale
 *  programma natuur wil (Natuurnetwerk en groene contour). Daar faciliteert de
 *  gemeente het gebiedsproces. Geen oordeel, dus geen kleur. */
export interface GebiedKern {
  bedrijven: { aantal: number; jaar: string; van: number | null } | null;
  melkkoeien: { aantal: number; jaar: string; van: number | null } | null;
  /** Hectare landbouwgrond in NNN of groene contour, van het totaal. */
  opgave: { ha: number; van: number; programma: string } | null;
  status: Status;
  zin: string;
}

const NATUURLAGEN = ['nnn', 'groene_contour'];

export function gebiedKern(landbouw: IndicatorData | null | undefined, uplg: UplgData | null | undefined,
  slug: string, natura: boolean | null): GebiedKern | null {
  const t = landbouw?.gebieden[slug]?.tijdreeksen as Record<string, Record<string, number | null>> | undefined;
  const reeks = (k: string) => {
    const r = t?.[k];
    if (!r) return null;
    const jaar = Object.keys(r).filter((j) => r[j] != null).sort().at(-1);
    return jaar ? { aantal: r[jaar]!, jaar, van: r['2019'] ?? null } : null;
  };
  const bedrijven = reeks('bedrijven');
  const melkkoeien = reeks('melkkoeien');
  const lagen = (uplg?.lagen ?? []).filter((l) => NATUURLAGEN.includes(l.laag));
  const opgave = uplg && lagen.length
    ? { ha: Math.round(lagen.reduce((s, l) => s + (l.ha_landbouw ?? 0), 0)), van: Math.round(uplg.landbouwgrond_ha),
      programma: uplg.metadata.programma ?? 'UPLG' }
    : null;
  if (!bedrijven && !opgave) return null;

  const delen: string[] = [];
  if (bedrijven) {
    delen.push(`In de gemeente werken ${getal(bedrijven.aantal)} landbouwbedrijven`
      + (bedrijven.van != null && bedrijven.van !== bedrijven.aantal ? ` (2019: ${getal(bedrijven.van)})` : '') + '.');
  }
  if (opgave) {
    delen.push(opgave.ha > 0
      ? `${getal(opgave.ha)} van de ${getal(opgave.van)} ha landbouwgrond ligt in het Natuurnetwerk of de groene `
        + `contour: daar wil het ${opgave.programma} natuur, en faciliteert de gemeente het gebiedsproces.`
      : `Geen landbouwgrond in het Natuurnetwerk of de groene contour van het ${opgave.programma}.`);
  }
  const status: Status = natura == null
    ? { kleur: 'grijs', tekst: 'Gebiedsproces' }
    : { kleur: 'grijs', tekst: natura ? 'Natura 2000 in de gemeente' : 'Geen Natura 2000 in de gemeente' };
  return { bedrijven, melkkoeien, opgave, status, zin: delen.join(' ') };
}
