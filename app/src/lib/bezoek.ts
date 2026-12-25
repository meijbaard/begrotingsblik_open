// De bezoekteller (Umami): staat alleen aan als de site met een script-adres en een
// website-id gebouwd is (deploy/vps/.env). Een eigen kopie van deze site telt dus niets.
//
// Wat Over daarover belooft, hangt aan de attributen hieronder: do-not-track telt een
// bezoeker met die instelling niet mee, exclude-search laat alles achter het vraagteken
// weg. Haal je er een weg, pas dan ook de tekst in Over.vue aan.

export interface Teller { src: string; id: string }

/** De instelling, of null als ze ontbreekt of niet klopt. */
export function teller(src: string | undefined, id: string | undefined): Teller | null {
  if (!src || !id || !/^https:\/\/[a-z0-9.-]+\/[\w./-]+\.js$/.test(src) || !/^[0-9a-f-]{36}$/.test(id)) return null;
  return { src, id };
}

export function startTeller(t: Teller | null): void {
  if (!t) return;
  const s = document.createElement('script');
  s.src = t.src;
  s.defer = true;
  s.dataset.websiteId = t.id;
  s.dataset.doNotTrack = 'true';
  s.dataset.excludeSearch = 'true';
  document.head.append(s);
}
