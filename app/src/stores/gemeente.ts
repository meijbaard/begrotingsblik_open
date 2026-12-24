import { defineStore } from 'pinia';
import { adresVoor, opBasis, voorvoegsel } from '@/lib/adres';
import { zetProvincie } from '@/lib/landelijk';

// De actieve gemeente: elke pagina leest haar gegevens via deze store.
//
// Twee lijsten. `lijst` zijn de gemeenten waarvan de jaarstukken verwerkt zijn
// (data/gemeenten/index.json): die hebben alle pagina's. `alle` is heel Nederland
// (data/landelijk/gemeenten.json): de rest heeft de pagina's met landelijke
// cijfers (lib/paginas.ts, LANDELIJKE_PAGINAS).
//
// De keuze staat in het adres: als subdomein waar de site dat heeft
// (lib/adres.ts), anders als ?gemeente=. Zonder subdomein onthoudt localStorage
// haar ook.

const BASIS = (import.meta.env.VITE_BASISDOMEIN ?? '').toLowerCase();

export interface GemeenteInfo {
  slug: string;
  naam: string;
  inwoners?: number;
  kleur?: string;
  regios?: string[];
  /** CBS-code; ontbreekt alleen als de landelijke lijst niet te laden was. */
  code?: string;
  provincie?: string;
  /** Een gangbare andere naam, om op te zoeken. */
  ook?: string;
  /** Zijn de jaarstukken verwerkt? */
  volledig?: boolean;
}
interface Landelijk { code: string; adres: string; adres_ook?: string; naam: string; provincie: string; ook?: string }

/** Heel Nederland, met bij de verwerkte gemeenten wat het register ervan weet. */
export function voegSamen(lijst: readonly GemeenteInfo[], landelijk: readonly Landelijk[]): GemeenteInfo[] {
  const vol = new Map(lijst.map((g) => [g.slug, g]));
  const uit = landelijk.map((l) => {
    const g = vol.get(l.adres);
    vol.delete(l.adres);
    return { slug: l.adres, naam: l.naam, code: l.code, provincie: l.provincie, ook: l.ook, ...g, volledig: !!g };
  });
  return [...uit, ...[...vol.values()].map((g) => ({ ...g, volledig: true }))];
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

/** Zet de keuze in het adres, zonder een stap in de geschiedenis. Op een
 *  subdomein staat ze er al. */
export function zetInAdres(slug: string) {
  if (opBasis(window.location.hostname, BASIS)) return;
  const u = new URL(window.location.href);
  if (!slug || u.searchParams.get('gemeente') === slug) return;
  u.searchParams.set('gemeente', slug);
  window.history.replaceState(window.history.state, '', u);
}

async function haal<T>(pad: string): Promise<T> {
  const r = await fetch(pad, { cache: 'no-cache' });
  if (!r.ok) throw new Error(`status ${r.status}`);
  return r.json() as Promise<T>;
}

export const useGemeente = defineStore('gemeente', {
  state: () => ({
    lijst: [] as GemeenteInfo[],
    alle: [] as GemeenteInfo[],
    actief: '',
    /** Een subdomein dat geen gemeente is. */
    onbekend: '',
    geladen: false,
    fout: '',
  }),
  actions: {
    async laad() {
      try {
        const [vol, nl] = await Promise.all([
          haal<{ gemeenten: GemeenteInfo[] }>('/data/gemeenten/index.json'),
          // Zonder deze lijst werken de verwerkte gemeenten gewoon.
          haal<{ gemeenten: Landelijk[] }>('/data/landelijk/gemeenten.json').catch(() => ({ gemeenten: [] })),
        ]);
        this.lijst = vol.gemeenten;
        this.alle = voegSamen(vol.gemeenten, nl.gemeenten);
        const slugs = this.alle.map((g) => g.slug);
        const vraag = new URLSearchParams(window.location.search).get('gemeente');
        const host = voorvoegsel(window.location.hostname, BASIS);
        // 's-gravenhage.… en den-haag.… zijn dezelfde gemeente.
        const echt = (s: string | null) => nl.gemeenten.find((g) => g.adres_ook === s)?.adres ?? s;
        if (opBasis(window.location.hostname, BASIS)) {
          const gevraagd = echt(host || vraag) ?? '';
          if (gevraagd && slugs.includes(gevraagd)) {
            if (gevraagd !== host) { window.location.replace(adresVoor(gevraagd, window.location.href, BASIS)); return; }
            this.actief = gevraagd;
          } else this.onbekend = host;
        } else {
          this.actief = beginGemeente(slugs, echt(vraag), lees());
          if (this.actief) { schrijf(this.actief); zetInAdres(this.actief); }
        }
      } catch {
        this.fout = 'De lijst met gemeenten kon niet worden geladen. Probeer het straks opnieuw.';
      }
      this.zetBereik();
      this.geladen = true;
    },
    /** Waar de loaders lezen: in de map van de provincie, of in de gewone. */
    zetBereik() {
      zetProvincie(this.landelijk ? this.huidige?.provincie : null);
    },
    kies(slug: string) {
      if (slug === this.actief || !this.alle.some((g) => g.slug === slug)) return;
      if (opBasis(window.location.hostname, BASIS)) {
        window.location.assign(adresVoor(slug, window.location.href, BASIS));
        return;
      }
      this.actief = slug;
      this.zetBereik();
      schrijf(slug);
      zetInAdres(slug);
    },
  },
  getters: {
    huidige: (s) => s.alle.find((g) => g.slug === s.actief) ?? null,
    /** Alleen de landelijke cijfers, geen verwerkte jaarstukken. */
    landelijk: (s) => !!s.actief && !s.lijst.some((g) => g.slug === s.actief),
    /** De gemeenten waarmee een pagina vergelijkt: die van het dashboard, en voor een
     *  landelijke gemeente die van haar provincie. */
    vergelijkers: (s) => {
      if (!s.actief || s.lijst.some((g) => g.slug === s.actief)) return s.lijst;
      const provincie = s.alle.find((g) => g.slug === s.actief)?.provincie;
      return s.alle.filter((g) => g.provincie === provincie).map((g) => ({ ...g, regios: undefined }));
    },
    moetKiezen: (s) => !s.actief && s.alle.length > 1,
  },
});
