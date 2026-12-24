// Loader voor de UWV/CBS-arbeidsmarktdata. De bron is het gegenereerde
// data/uwv_arbeidsmarkt.js; de schil parseert de JSON achter het vaste
// voorvoegsel.

import { landelijkeProvincie } from './landelijk';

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
const cache = new Map<string, Promise<UwvData>>();

export function laadUwv(): Promise<UwvData> {
  const pv = landelijkeProvincie();
  const pad = pv ? `/data/landelijk/provincie/${pv}/uwv.json` : '/data/uwv_arbeidsmarkt.js';
  if (!cache.has(pad)) {
    const belofte = (async () => {
      const r = await fetch(pad, { cache: 'no-cache' });
      if (!r.ok) throw new Error('Arbeidsmarktdata niet gevonden');
      if (pv) return r.json() as Promise<UwvData>;
      const tekst = await r.text();
      const start = tekst.indexOf(VOORVOEGSEL);
      if (start < 0) throw new Error('Onverwacht formaat van uwv_arbeidsmarkt.js');
      return JSON.parse(tekst.slice(start + VOORVOEGSEL.length).trim().replace(/;$/, ''));
    })();
    cache.set(pad, belofte);
    belofte.catch(() => cache.delete(pad));
  }
  return cache.get(pad)!;
}
