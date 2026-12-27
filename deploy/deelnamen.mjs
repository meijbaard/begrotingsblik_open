// Maakt de nginx-map met de naam van elke gemeente, voor het voorbeeld bij een
// gedeelde link. De bezoeker van zo'n link is een programma dat geen javascript
// draait, dus de naam moet al in de pagina staan.
//
//   node deploy/deelnamen.mjs data/landelijk/gemeenten.json > deelnamen.conf
//
// Alleen namen uit het bestand komen in de pagina, nooit tekst uit het adres.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

export function deelnamen(gemeenten) {
  for (const g of gemeenten) {
    if (!/^[a-z0-9-]+$/.test(g.adres)) throw new Error(`onverwacht adres: ${g.adres}`);
    if (!/^[\p{L}\p{M}0-9 .,'’()/-]+$/u.test(g.naam)) throw new Error(`onverwachte naam: ${g.naam}`);
  }
  const map = (naam, standaard, tekst) => [
    `map $deel_gemeente $${naam} {`, `    default "${standaard}";`,
    ...gemeenten.map((g) => `    ${g.adres} "${tekst(g.naam)}";`), '}'];
  return [
    '# Gemaakt door deploy/deelnamen.mjs.',
    'map_hash_bucket_size 128;',
    'map_hash_max_size 4096;',
    '# soest.begrotingsblik.nl of ?gemeente=soest',
    'map $host $deel_host {', '    default "";', '    "~^(?<deel_voor>[a-z0-9-]+)\\." $deel_voor;', '}',
    'map $arg_gemeente $deel_gemeente {', '    default $arg_gemeente;', '    "" $deel_host;', '}',
    ...map('deel_titel', 'Begrotingsblik', (n) => `${n} – Begrotingsblik`),
    ...map('deel_tekst', 'Waar gaat het geld van je gemeente naartoe?', (n) => `Waar gaat het geld van ${n} naartoe?`),
    '',
  ].join('\n');
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  process.stdout.write(deelnamen(JSON.parse(readFileSync(process.argv[2], 'utf8')).gemeenten));
}
