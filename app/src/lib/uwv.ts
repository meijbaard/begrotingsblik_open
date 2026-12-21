// Loader voor de UWV/CBS-arbeidsmarktdata. De bron is het gegenereerde
// data/uwv_arbeidsmarkt.js; de schil parseert de JSON achter het vaste
// voorvoegsel.

export interface UwvData {
  metadata: {
    gegenereerd_op: string;
    bron: string;
    // De bronnen als links (naam + StatLine-adres), voor de bronregel op de
    // pagina. Optioneel: oudere gegenereerde bestanden hebben hem niet.
    bronnen?: { naam: string; url: string }[];
    vanaf: number;
    regios: Record<string, string>;
    // Slug → regio-alias in ww_seizoengecorrigeerd; elke gemeente hoort bij
    // precies één arbeidsmarktregio en krijgt alleen de eigen reeks te zien.
    arbeidsmarktregio_per_gemeente: Record<string, string>;
    arbeidsmarktregio_labels: Record<string, string>;
    metingen: Record<string, string>;
  };
  uitkeringen: Record<string, Record<'ww' | 'bijstand' | 'ao' | 'totaal', Record<string, number>>>;
  ww_seizoengecorrigeerd: Record<string, Record<string, number>>;
}

const VOORVOEGSEL = 'window.UWV_DATA = ';
let cache: Promise<UwvData> | null = null;

export function laadUwv(): Promise<UwvData> {
  if (!cache) {
    cache = (async () => {
      const r = await fetch('/data/uwv_arbeidsmarkt.js', { cache: 'no-cache' });
      if (!r.ok) throw new Error('Arbeidsmarktdata niet gevonden');
      const tekst = await r.text();
      const start = tekst.indexOf(VOORVOEGSEL);
      if (start < 0) throw new Error('Onverwacht formaat van uwv_arbeidsmarkt.js');
      return JSON.parse(tekst.slice(start + VOORVOEGSEL.length).trim().replace(/;$/, ''));
    })();
    cache.catch(() => { cache = null; });
  }
  return cache;
}
