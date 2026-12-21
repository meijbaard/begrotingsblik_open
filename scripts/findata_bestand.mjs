// De cijferbestanden in data/gemeenten/<slug>/ lezen en bijwerken.
//
// ALLES OF NIETS
//   Eerst wordt elke gemeente uitgerekend en gecontroleerd, dan pas geschreven.
//   Eén fout, dan verandert er geen enkel bestand.
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { EXPORT_SCHEMA, hashVan, patchFouten } from './lib/afgeleid.mjs';
import { valideer, isUitgezonderd } from './lib/valideer.mjs';

/** De map met gemeenten; DATA_DIR wijst naar een andere data/ (toetsen, export). */
export const gemeentenMap = () => path.join(
  process.env.DATA_DIR || fileURLToPath(new URL('../data', import.meta.url)), 'gemeenten');

export const leesJson = (pad) => JSON.parse(readFileSync(pad, 'utf8'));

/** De slugs uit het register, in die volgorde. */
export const registerSlugs = (map = gemeentenMap()) =>
  leesJson(path.join(map, 'index.json')).gemeenten.map((g) => g.slug);

/** Welk bestand bij welk deel van de export hoort. */
export const DELEN = Object.freeze({
  manifest: 'manifest.json', fin: 'financien.json',
  reserves: 'reserves.json', rapportages: 'rapportages.json',
});

/** Alle cijferbestanden in één object. Elke
 *  gemeente uit het register moet er zijn; overslaan zou een gat verbergen. */
export function exportUitBestanden(map = gemeentenMap()) {
  const gemeenten = {};
  for (const slug of registerSlugs(map)) {
    const deel = {};
    for (const [naam, bestand] of Object.entries(DELEN)) {
      const pad = path.join(map, slug, bestand);
      if (existsSync(pad)) deel[naam] = leesJson(pad);
      else if (naam === 'manifest' || naam === 'fin') throw new Error(`${slug}: ${bestand} ontbreekt`);
      else deel[naam] = null;
    }
    gemeenten[slug] = deel;
  }
  return { schema: EXPORT_SCHEMA, gemeenten };
}

/** JSON in de inspringing die het bestand al had, zodat een gewijzigd getal
 *  één regel diff geeft. Een nieuw bestand krijgt één spatie. */
export function schrijfJson(pad, waarde) {
  const oud = existsSync(pad) ? readFileSync(pad, 'utf8') : '';
  const inspringing = /^( +)\S/m.exec(oud)?.[1].length ?? 1;
  const nieuw = `${JSON.stringify(waarde, null, inspringing)}\n`;
  if (nieuw === oud) return false;
  writeFileSync(pad, nieuw);
  return true;
}

/** De somfouten van één gemeente, met `fin` in plaats van wat er op schijf staat. */
function somfouten(map, slug, fin) {
  const pad = (bestand) => path.join(map, slug, bestand);
  const { bevindingen } = valideer([{
    slug,
    lees: (b) => (b === 'financien.json' ? fin : existsSync(pad(b)) ? leesJson(pad(b)) : null),
    bestaat: (b) => existsSync(pad(b)),
  }]);
  return bevindingen.filter((b) => !isUitgezonderd(b)).map((b) => b.waar);
}

/** Past een patch (afgeleid/1) toe op de bestanden. Alleen afgeleide secties en capabilities,
 *  de hash van de oude waarde moet kloppen, en geen nieuwe somfout.
 *  @returns {string[]} de geschreven bestanden, relatief aan de map */
export function pasPatchOpBestandenToe(patch, map = gemeentenMap()) {
  const fouten = patchFouten(patch);
  const bekend = new Set(registerSlugs(map));
  const klaar = [];
  for (const [slug, g] of fouten.length ? [] : Object.entries(patch.gemeenten)) {
    if (!bekend.has(slug)) { fouten.push(`${slug}: staat niet in het register`); continue; }
    const finPad = path.join(map, slug, 'financien.json');
    const manPad = path.join(map, slug, 'manifest.json');
    const fin = leesJson(finPad);
    const manifest = leesJson(manPad);
    const somVoor = new Set(somfouten(map, slug, fin));
    for (const [naam, waarde] of Object.entries(g.secties ?? {})) {
      if (hashVan(fin[naam]) !== g.voor[naam]) fouten.push(`${slug}: ${naam} is gewijzigd sinds de pijplijn las`);
      if (waarde === null) delete fin[naam]; else fin[naam] = waarde;
    }
    if (g.capabilities !== undefined) {
      if (hashVan(manifest.capabilities ?? []) !== g.voorCapabilities) {
        fouten.push(`${slug}: de capabilities zijn gewijzigd sinds de pijplijn las`);
      }
      manifest.capabilities = g.capabilities;
    }
    const nieuw = somfouten(map, slug, fin).filter((w) => !somVoor.has(w));
    if (nieuw.length) fouten.push(`${slug}: nieuwe somfout: ${nieuw.join(', ')}`);
    klaar.push([finPad, fin], [manPad, manifest]);
  }
  if (fouten.length) throw new Error(`niets geschreven: ${fouten.join('; ')}`);
  return klaar.filter(([pad, waarde]) => schrijfJson(pad, waarde)).map(([pad]) => path.relative(map, pad));
}
