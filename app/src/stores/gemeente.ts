import { defineStore } from 'pinia';

// De actieve gemeente: elke pagina leest haar gegevens via deze store. De lijst
// komt uit data/gemeenten/index.json en is voor iedereen gelijk. De keuze staat
// in het adres (?gemeente=, zodat een link te delen is) en in localStorage.

export interface GemeenteInfo {
  slug: string;
  naam: string;
  inwoners?: number;
  kleur?: string;
  regios?: string[];
}

/** De lijst met de gekozen gemeente vooraan. */
export function eigenEerst<T extends { slug: string }>(lijst: T[], slug: string): T[] {
  return [...lijst].sort((a, b) => Number(b.slug === slug) - Number(a.slug === slug));
}

/** Welke gemeente bij het openen: die uit het adres, anders de vorige keuze,
 *  anders geen (dan vraagt App.vue erom). Een onbekende naam telt niet mee. */
export function beginGemeente(slugs: readonly string[], uitAdres: string | null, bewaard: string | null): string {
  for (const s of [uitAdres, bewaard]) if (s && slugs.includes(s)) return s;
  return slugs.length === 1 ? slugs[0] : '';
}

function lees(): string | null {
  try { return localStorage.getItem('gemeente'); } catch { return null; }
}
function schrijf(slug: string) {
  try { localStorage.setItem('gemeente', slug); } catch { /* opslag geblokkeerd: de keuze staat in het adres */ }
}

/** Zet de keuze in het adres, zonder een stap in de geschiedenis. */
export function zetInAdres(slug: string) {
  const u = new URL(window.location.href);
  if (!slug || u.searchParams.get('gemeente') === slug) return;
  u.searchParams.set('gemeente', slug);
  window.history.replaceState(window.history.state, '', u);
}

export const useGemeente = defineStore('gemeente', {
  state: () => ({
    lijst: [] as GemeenteInfo[],
    actief: '',
    geladen: false,
    fout: '',
  }),
  actions: {
    async laad() {
      try {
        const r = await fetch('/data/gemeenten/index.json', { cache: 'no-cache' });
        if (!r.ok) throw new Error(`status ${r.status}`);
        this.lijst = ((await r.json()) as { gemeenten: GemeenteInfo[] }).gemeenten;
        const uitAdres = new URLSearchParams(window.location.search).get('gemeente');
        this.actief = beginGemeente(this.lijst.map((g) => g.slug), uitAdres, lees());
        if (this.actief) { schrijf(this.actief); zetInAdres(this.actief); }
      } catch {
        this.fout = 'De lijst met gemeenten kon niet worden geladen. Probeer het straks opnieuw.';
      }
      this.geladen = true;
    },
    kies(slug: string) {
      if (!this.lijst.some((g) => g.slug === slug)) return;
      this.actief = slug;
      schrijf(slug);
      zetInAdres(slug);
    },
  },
  getters: {
    huidige: (s) => s.lijst.find((g) => g.slug === s.actief) ?? null,
    opVolgorde: (s) => eigenEerst(s.lijst, s.actief),
    moetKiezen: (s) => !s.actief && s.lijst.length > 1,
  },
});
