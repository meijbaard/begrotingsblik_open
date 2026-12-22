import { defineStore } from 'pinia';
import { leesKeuze, schrijfKeuze, type Keuze } from '@/lib/vergelijkgroep';

// Met wie de site vergelijkt. Eén keuze voor alle pagina's, in ?vergelijk= (zodat
// een link hetzelfde beeld geeft) en in localStorage. De standaard staat er niet in.

function begin(): Keuze {
  const uitAdres = new URLSearchParams(window.location.search).get('vergelijk');
  if (uitAdres) return leesKeuze(uitAdres);
  try { return leesKeuze(localStorage.getItem('vergelijk')); } catch { return leesKeuze(null); }
}

export const useVergelijk = defineStore('vergelijk', {
  state: () => ({ keuze: begin() }),
  actions: {
    kies(k: Keuze) {
      this.keuze = k;
      try { localStorage.setItem('vergelijk', schrijfKeuze(k)); } catch { /* opslag geblokkeerd: het adres draagt de keuze */ }
      this.zetInAdres();
    },
    zetInAdres() {
      const u = new URL(window.location.href);
      const t = schrijfKeuze(this.keuze);
      if ((u.searchParams.get('vergelijk') ?? '') === t) return;
      if (t) u.searchParams.set('vergelijk', t); else u.searchParams.delete('vergelijk');
      window.history.replaceState(window.history.state, '', u);
    },
  },
});
