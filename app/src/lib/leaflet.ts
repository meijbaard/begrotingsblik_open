// Leaflet, één keer geladen, gedeeld door de kaarten van de sociale domeinen.
//
// Dezelfde gevendorde map als de andere kaartpagina's (vendor/leaflet/), en hetzelfde gedrag: staat window.L er al,
// dan wordt hij hergebruikt. Bewust geen npm-pakket: de andere kaarten laden
// hem ook zo, en twee Leaflets naast elkaar botsen op window.L.
let belofte: Promise<any> | null = null;

export function laadLeaflet(): Promise<any> {
  const w = window as any;
  if (w.L) return Promise.resolve(w.L);
  if (!belofte) {
    belofte = new Promise((klaar, faal) => {
      if (!document.querySelector('link[href*="leaflet.css"]')) {
        const css = document.createElement('link');
        css.rel = 'stylesheet'; css.href = '/vendor/leaflet/leaflet.css';
        document.head.appendChild(css);
      }
      const s = document.createElement('script');
      s.src = '/vendor/leaflet/leaflet.js';
      s.onload = () => klaar(w.L);
      s.onerror = () => { belofte = null; faal(new Error('Leaflet niet gevonden')); };
      document.head.appendChild(s);
    });
  }
  return belofte;
}

/** De achtergrondkaart van PDOK (grijs), zoals op de andere kaartpagina's. */
export const ACHTERGROND = 'https://service.pdok.nl/brt/achtergrondkaart/wmts/v2_0/grijs/EPSG:3857/{z}/{x}/{y}.png';

/** Leaflet zet tooltiptekst als HTML neer: altijd escapen. */
export const esc = (v: unknown) => String(v ?? '').replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!));

const hex = (h: string) => {
  const m = h.trim().replace('#', '');
  const v = m.length === 3 ? m.split('').map((c) => c + c).join('') : m;
  return [0, 2, 4].map((i) => parseInt(v.slice(i, i + 2), 16));
};

/** Een opeenvolgende kleurschaal van `aantal` stappen tussen twee tokens, uit
 *  de actuele thema-waarden: in donkere modus loopt hij dus van donker naar
 *  blauw in plaats van van wit naar blauw. */
export function schaalKleuren(aantal: number, van = '--surface2', naar = '--serie-1'): string[] {
  const css = getComputedStyle(document.documentElement);
  const a = hex(css.getPropertyValue(van) || '#eef1f5');
  const b = hex(css.getPropertyValue(naar) || '#3987e5');
  if (aantal <= 1) return [`rgb(${b.join(',')})`];
  return Array.from({ length: aantal }, (_, i) => {
    const f = 0.15 + (0.85 * i) / (aantal - 1);
    return `rgb(${a.map((x, j) => Math.round(x + (b[j] - x) * f)).join(',')})`;
  });
}
