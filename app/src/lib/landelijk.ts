// Een gemeente zonder verwerkte jaarstukken leest de cijfers van CBS, RIVM, DUO en
// UWV uit de map van haar provincie: data/landelijk/provincie/PVxx/. Die bestanden
// hebben dezelfde vorm als data/jeugd/, data/sociaal/
// en data/stikstof/ (scripts/fetch_per_provincie.py en fetch_buitengebied.py), dus een pagina merkt het verschil niet.
//
// De store zegt hier om welke provincie het gaat; de loaders vragen het pad op.

/** De provincies met hun CBS-code, op de naam in data/landelijk/gemeenten.json. */
export const PROVINCIE_CODE: Record<string, string> = {
  Groningen: 'PV20', Friesland: 'PV21', Drenthe: 'PV22', Overijssel: 'PV23', Flevoland: 'PV24', Gelderland: 'PV25',
  Utrecht: 'PV26', 'Noord-Holland': 'PV27', 'Zuid-Holland': 'PV28', Zeeland: 'PV29', 'Noord-Brabant': 'PV30', Limburg: 'PV31',
};

/** Per map de bestanden met cijfers per gemeente. De rest (begrippen, bronnen,
 *  streefwaarden) is voor heel Nederland hetzelfde. */
export const PER_PROVINCIE: Record<string, readonly string[]> = {
  jeugd: ['gebruik.json', 'indicatoren.json', 'peildatum.json', 'regios.json', 'signalen.json', 'trajecten.json'],
  sociaal: ['afval.json', 'buitenruimte.json', 'gemeenten.json', 'gezondheid.json', 'inclusie.json', 'onderwijs.json',
    'vrijetijd.json', 'wmo.json', 'wonen.json'],
  stikstof: ['depositie.json', 'excretie.json', 'gebieden.geojson', 'landbouw.json', 'ontwikkelruimte.json',
    'waterbodem.json', 'waterlichamen.geojson'],
};

let provincie: string | null = null;

/** De provincie van de gekozen gemeente als die landelijk is, anders null. */
export function zetProvincie(naam: string | null | undefined): void {
  provincie = (naam && PROVINCIE_CODE[naam]) || null;
}
export const landelijkeProvincie = (): string | null => provincie;

/** Het pad onder data/ van een bestand, voor de gekozen gemeente. */
export function padVoor(map: string, bestand: string): string {
  return provincie && PER_PROVINCIE[map]?.includes(bestand)
    ? `landelijk/provincie/${provincie}/${map}/${bestand}` : `${map}/${bestand}`;
}
