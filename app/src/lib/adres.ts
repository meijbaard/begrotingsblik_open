// Elke gemeente op een eigen adres: woudenberg.begrotingsblik.nl.
//
// De site is overal dezelfde map met bestanden; alleen de naam in de adresbalk
// verschilt. Dat werkt als de site met VITE_BASISDOMEIN gebouwd is en alle
// subdomeinen bij de webserver uitkomen (deploy/vps/). Zonder basisdomein staat
// de keuze in ?gemeente=, zodat de site ook op één adres werkt.

/** De gemeente in de hostnaam: 'soest.begrotingsblik.nl' → 'soest'. Leeg voor het
 *  domein zelf, voor www en voor een host die er niet onder valt. */
export function voorvoegsel(host: string, basis: string): string {
  const h = host.toLowerCase();
  if (!basis || !h.endsWith(`.${basis}`)) return '';
  const v = h.slice(0, -basis.length - 1);
  return v === 'www' || v.includes('.') ? '' : v;
}

/** Hoort deze host bij het basisdomein? Zo niet (localhost, een proefadres), dan
 *  werkt de keuze met ?gemeente=. */
export function opBasis(host: string, basis: string): boolean {
  const h = host.toLowerCase();
  return !!basis && (h === basis || h.endsWith(`.${basis}`));
}

/** Het adres van dezelfde pagina bij een andere gemeente. Een lege slug is het
 *  domein zelf, waar je een gemeente kiest. */
export function adresVoor(slug: string, hier: string, basis: string): string {
  const u = new URL(hier);
  u.hostname = slug ? `${slug}.${basis}` : basis;
  u.searchParams.delete('gemeente');
  return u.href;
}

/** Het adres van de voorpagina, waar je een gemeente kiest. Leeg als de site geen
 *  subdomeinen heeft: dan is er maar één adres. */
export function voorpaginaAdres(hier: string, basis: string): string {
  const u = new URL(hier);
  const b = basis.toLowerCase();
  if (!opBasis(u.hostname, b)) return '';
  u.hostname = b;
  return `${u.origin}/`;
}
