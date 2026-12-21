// Eén plek voor bedragopmaak. Aanleiding: het dashboard had drie schalen die
// er op het scherm identiek uitzagen — "€ 12.345" betekende op de ene pagina
// hele euro's en op de andere duizendtallen — plus per pagina eigen varianten
// (kaal getal op Meerjaren, "+3.627" zonder euroteken op Grip). Een factor
// duizend verschil dat onzichtbaar is, is precies het soort fout dat in een
// raadsdebat opduikt.
//
// Afspraken:
//  - Losse bedragen (KPI's, kaarten, totaalregels) dragen het k-achtervoegsel
//    ("€ 3.627k"), ook als de blokkop al × €1.000 zegt: de kop scrolt uit
//    beeld, het getal niet. Alleen in een dichte cijfermatrix (zoals de
//    driekolomstabel op Grip) mag de eenheid in de kolomkop blijven — daar
//    zou k op elke cel het lezen juist hinderen.
//  - Hele euro's zijn "€ 12.345" zonder achtervoegsel.
//  - Negatief is "−€ 662k": het échte minteken (U+2212, geen koppelstreepje)
//    en vóór het euroteken — toLocaleString zet hem er anders achter.
//  - null/undefined is "–": geen nul suggereren waar geen cijfer is.

const nl = (v: number) => Math.abs(Math.round(v)).toLocaleString('nl-NL');
const teken = (v: number, plus: boolean) =>
  Math.round(v) < 0 ? '−' : plus && Math.round(v) > 0 ? '+' : '';

/** Bedrag in duizenden euro's: bedragK(3627) → "€ 3.627k". */
export function bedragK(v: number | null | undefined, opties: { plus?: boolean } = {}): string {
  if (v == null) return '–';
  return `${teken(v, !!opties.plus)}€ ${nl(v)}k`;
}

/** Bedrag in hele euro's: bedragEuro(12345) → "€ 12.345". */
export function bedragEuro(v: number | null | undefined, opties: { plus?: boolean } = {}): string {
  if (v == null) return '–';
  return `${teken(v, !!opties.plus)}€ ${nl(v)}`;
}

/** Een los bedrag zoals het in een zin of kerncijfer gelezen wordt, uit
 *  duizenden euro's (dezelfde invoer als bedragK):
 *  bedragLeesbaar(3627) → "€ 3,6 mln", bedragLeesbaar(275) → "€ 275.000".
 *
 *  Waarom naast bedragK en niet in plaats ervan: "€ 3.627k" is geen notatie
 *  uit gemeentelijke stukken en wordt makkelijk als 3.627 euro gelezen. Voor
 *  een kerncijfer bovenaan het dashboard, dat iemand overneemt in een mail of
 *  een raadsvraag, hoort de vorm die in een raadsvoorstel staat. bedragK
 *  blijft voor tabellen en kaarten waar de k een eenheid is die je naast
 *  andere k-bedragen leest; die worden elders gebruikt en veranderen niet.
 *
 *  Afspraken:
 *  - Vanaf een miljoen: één decimaal en "mln" ("€ 3,6 mln"), vanaf een
 *    miljard "mld". Eén decimaal is genoeg voor een bestuurlijke zin; het
 *    precieze bedrag staat op de detailpagina.
 *  - Daaronder hele euro's met punten ("€ 275.000"). Geen "€ 0,3 mln": een
 *    bedrag onder het miljoen in miljoenen schrijven verstopt de grootte.
 *  - De grens valt op het afgeronde bedrag: 999.960 euro wordt geen
 *    "€ 1,0 mln" maar blijft "€ 999.960".
 *  - Teken en "–" zoals bedragK: echt minteken vóór het euroteken.
 */
export function bedragLeesbaar(v: number | null | undefined, opties: { plus?: boolean } = {}): string {
  if (v == null || !Number.isFinite(v)) return '–';
  const euros = Math.round(v * 1000);
  const t = teken(euros, !!opties.plus);
  const abs = Math.abs(euros);
  const eenDecimaal = (x: number) =>
    x.toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  if (abs >= 1e9) return `${t}€ ${eenDecimaal(abs / 1e9)} mld`;
  if (abs >= 1e6) return `${t}€ ${eenDecimaal(abs / 1e6)} mln`;
  return `${t}€ ${abs.toLocaleString('nl-NL')}`;
}

/** bedragLeesbaar voor een bedrag in hele euro's in plaats van in duizenden.
 *  De SiSa-verantwoording (BUIG) levert bedragen tot op de euro. Rechtstreeks
 *  door bedragLeesbaar stond er dan "−€ 223.764" naast kaarten met
 *  "€ 129.000": een schijnprecisie die de rest van het dashboard bewust niet
 *  heeft, omdat alle andere bronnen in duizenden rekenen. Daarom eerst naar
 *  hele duizenden, daarna dezelfde notatie. */
export function bedragLeesbaarEuro(euros: number | null | undefined, opties: { plus?: boolean } = {}): string {
  if (euros == null || !Number.isFinite(euros)) return '–';
  return bedragLeesbaar(Math.round(euros / 1000), opties);
}

/** Een bedrag zoals iemand het in een invoerveld typt, terug naar een getal.
 *  Geeft { waarde } (null bij een lege invoer: "leegmaken") of { fout }.
 *
 *  Waarom niet gewoon Number(t.replace(',', '.')): dat maakte van "1.234,50"
 *  de tekst "1.234.50", dus NaN. JSON.stringify maakt van NaN null, de api
 *  kreeg "leeg" en de cel werd zonder melding gewist. "€ 500" ging net zo, en
 *  "1.234" werd 1,234 in plaats van 1234 — een factor duizend in een tabel die
 *  al in duizenden rekent. Een invoer die we niet zeker kunnen lezen, wordt
 *  daarom een fout en geen gok.
 *
 *  Regels (Nederlandse notatie: punt = duizendtal, komma = decimaal):
 *  - € en spaties (ook harde spaties) gaan eruit; een minteken mag (- of −).
 *  - Punt én komma: de punten zijn duizendtallen, de komma is de decimaal.
 *  - Alleen een komma: die is de decimaal.
 *  - Alleen punten: alleen als duizendtallen te lezen ("1.234", "12.345.678"),
 *    anders een fout. "1.5" kan 1,5 of een typfout voor 1.500 zijn; raden
 *    zou hier precies de stille fout zijn die we weghalen.
 *  - Wat daarna geen eindig getal is, is een fout. */
export function leesInvoerBedrag(t: string): { waarde: number | null; fout?: undefined } | { fout: string } {
  // Leeg kijken we vóór het strippen: wie alleen "€" laat staan, bedoelt niet
  // "leegmaken", en dat mag dus geen stille null worden.
  if (t.replace(/[\s\u00a0\u202f]/g, '') === '') return { waarde: null };
  const kaal = t.replace(/[€\s\u00a0\u202f]/g, '').replace(/^−/, '-');
  let genormaliseerd: string;
  const punt = kaal.includes('.');
  const komma = kaal.includes(',');
  if (punt && komma) {
    // De duizendtallen moeten wel vóór de komma staan: "1,234.50" is Engelse
    // notatie en lezen we niet als 1,23450.
    if (kaal.indexOf('.') > kaal.indexOf(',')) return { fout: `"${t.trim()}" is geen bedrag: gebruik een komma voor decimalen, bijvoorbeeld 1.234,50.` };
    genormaliseerd = kaal.replace(/\./g, '').replace(',', '.');
  } else if (komma) {
    genormaliseerd = kaal.replace(',', '.');
  } else if (punt) {
    if (!/^-?\d{1,3}(\.\d{3})+$/.test(kaal)) {
      return { fout: `"${t.trim()}" is niet eenduidig: gebruik een komma voor decimalen (1,5) en een punt alleen voor duizendtallen (1.500).` };
    }
    genormaliseerd = kaal.replace(/\./g, '');
  } else {
    genormaliseerd = kaal;
  }
  // Strikter dan Number(): die accepteert ook "1e3", "0x10" en "Infinity".
  if (!/^-?\d+(\.\d+)?$/.test(genormaliseerd)) return { fout: `"${t.trim()}" is geen bedrag.` };
  const waarde = Number(genormaliseerd);
  if (!Number.isFinite(waarde)) return { fout: `"${t.trim()}" is geen bedrag.` };
  return { waarde };
}
