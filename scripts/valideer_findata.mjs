// Somcontroles over de gegenereerde FinData, op de bestanden. Bedoeld als
// vangnet in CI: een dataset die niet intern optelt, verschijnt hier voordat een
// bestuurder er een verkeerd getal uit leest.
//
// Draait op twee manieren:
//   node scripts/valideer_findata.mjs           → rapport van alle afwijkingen
//   node --test scripts/valideer_findata.mjs    → faalt op afwijkingen buiten
//                                                  de gedocumenteerde uitzonderingen
//
// De controles zelf staan in scripts/lib/valideer.mjs, omdat ook de pijplijnen
// ze draaien vóór ze schrijven.
//
// De uitzonderingslijst (UITGEZONDERD) legt vast welke afwijkingen bekend en
// verklaard zijn, met reden. Nieuwe afwijkingen zijn dus altijd een signaal,
// bekende ruis niet.
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { valideer, isUitgezonderd, UITGEZONDERD } from './lib/valideer.mjs';

const DIR = fileURLToPath(new URL('../data/gemeenten/', import.meta.url));
const slugs = readdirSync(DIR, { withFileTypes: true })
  .filter((d) => d.isDirectory()).map((d) => d.name);

/** Eén bron per gemeentemap. `lees` geeft null bij zowel "bestaat niet" als
 *  "is stuk"; `bestaat` maakt dat onderscheid weer, want voor reserves.json is
 *  het wezenlijk — zie de controle in valideerlib. */
const bronnen = slugs.map((slug) => ({
  slug,
  lees: (bestand) => {
    try { return JSON.parse(readFileSync(`${DIR}${slug}/${bestand}`, 'utf8')); }
    catch { return null; }
  },
  bestaat: (bestand) => existsSync(`${DIR}${slug}/${bestand}`),
}));

const { bevindingen, signalen } = valideer(bronnen);

export { bevindingen, signalen, isUitgezonderd, UITGEZONDERD };

// Als direct uitgevoerd: rapport printen.
if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const echt = bevindingen.filter((b) => !isUitgezonderd(b));
  console.log(`SOMFOUTEN: ${bevindingen.length} totaal, ${echt.length} niet-uitgezonderd`);
  for (const b of bevindingen) {
    console.log(`  ${isUitgezonderd(b) ? '·' : '✗'} ${b.slug} ${b.waar}: ${b.verschil}  (${b.detail})`);
  }
  console.log(`\nSIGNALEN (informatief): ${signalen.length}`);
  const perSlug = {};
  for (const s of signalen) (perSlug[s.slug] ??= []).push(s);
  for (const [slug, lijst] of Object.entries(perSlug)) {
    console.log(`  ${slug}: ${lijst.map((x) => x.waar.replace('TV ', '').replace(' codewisseling', '')).join(', ')}`);
  }
}
