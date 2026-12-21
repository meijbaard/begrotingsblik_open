// Afgeleide cijfers: wat een pijplijn uit openbare bronnen berekent en in
// financien.json van een gemeente zet.
//
// WAT EEN PIJPLIJN MAG RAKEN
//   Alleen de secties in AFGELEIDE_SECTIES en de capabilities. Een patch die
//   PROGRAMMAS of een ander overgenomen bedrag wil overschrijven, wordt
//   geweigerd: die wijzigen alleen met de hand, met bron en reden
//   (CONTRIBUTING.md).
//
// TUSSENTIJDS GEWIJZIGD = NIET SCHRIJVEN
//   De patch draagt per sectie de hash van de waarde waarop hij rekende
//   (`voor`). Wijkt het bestand daarvan af, dan wordt er niets geschreven.
import { createHash } from 'node:crypto';

export const PATCH_SCHEMA = 'afgeleid/1';
export const EXPORT_SCHEMA = 'findata-export/1';

/** De secties die een pijplijn mag schrijven. */
export const AFGELEIDE_SECTIES = new Set(['WERK_IV3', 'GF_DATA', 'SPUK_DATA', 'STRUCTUREEL']);

/** JSON met gesorteerde sleutels: dezelfde waarde geeft dezelfde tekst, in
 *  welke volgorde hij ook is opgebouwd. */
export function canoniek(waarde) {
  if (Array.isArray(waarde)) return `[${waarde.map(canoniek).join(',')}]`;
  if (waarde && typeof waarde === 'object') {
    return `{${Object.keys(waarde).sort()
      .filter((k) => waarde[k] !== undefined)
      .map((k) => `${JSON.stringify(k)}:${canoniek(waarde[k])}`).join(',')}}`;
  }
  return JSON.stringify(waarde ?? null);
}

/** De hash van een sectiewaarde; een ontbrekende sectie heeft hash 'geen'. */
export const hashVan = (waarde) => (waarde === undefined || waarde === null
  ? 'geen' : createHash('sha256').update(canoniek(waarde)).digest('hex'));

/** Wat er voor één gemeente in de patch komt: alleen wat verschilt.
 *  Puur; de pijplijnen roepen dit aan met hun oude en nieuwe fin/manifest.
 *  @returns {null | {secties: object, voor: object, capabilities?: string[]}} */
export function verschilVoorPatch({ fin, manifest }, { fin: nieuwFin, manifest: nieuwMan }) {
  const secties = {};
  const voor = {};
  for (const naam of AFGELEIDE_SECTIES) {
    const oud = fin?.[naam];
    const nieuw = nieuwFin?.[naam];
    if (hashVan(oud) === hashVan(nieuw)) continue;
    secties[naam] = nieuw === undefined ? null : nieuw;
    voor[naam] = hashVan(oud);
  }
  // Een pijplijn die iets anders dan zijn eigen secties verandert, heeft een
  // fout. Liever hier stoppen dan het in de patch laten verdwijnen.
  for (const naam of new Set([...Object.keys(fin ?? {}), ...Object.keys(nieuwFin ?? {})])) {
    if (AFGELEIDE_SECTIES.has(naam)) continue;
    if (hashVan(fin?.[naam]) !== hashVan(nieuwFin?.[naam])) {
      throw new Error(`de pijplijn wijzigt ${naam}, en dat is geen afgeleide sectie`);
    }
  }
  const uit = { secties, voor };
  const oudeCap = manifest?.capabilities ?? [];
  const nieuweCap = nieuwMan?.capabilities ?? oudeCap;
  if (canoniek(oudeCap) !== canoniek(nieuweCap)) {
    uit.capabilities = nieuweCap;
    uit.voorCapabilities = hashVan(oudeCap);
  }
  return Object.keys(secties).length || uit.capabilities ? uit : null;
}

/** Controleert de vorm van een patch, vóór er iets geschreven wordt. Puur.
 *  @returns {string[]} fouten; leeg = in orde */
export function patchFouten(patch) {
  const fouten = [];
  if (!patch || patch.schema !== PATCH_SCHEMA) return [`schema moet ${PATCH_SCHEMA} zijn`];
  if (typeof patch.door !== 'string' || !/^[a-z0-9_]{3,40}$/.test(patch.door)) fouten.push('door ontbreekt of is ongeldig');
  if (typeof patch.reden !== 'string' || patch.reden.trim().length < 10) fouten.push('reden ontbreekt (minstens 10 tekens)');
  if (!patch.gemeenten || typeof patch.gemeenten !== 'object') return [...fouten, 'gemeenten ontbreekt'];
  for (const [slug, g] of Object.entries(patch.gemeenten)) {
    if (!/^[a-z0-9-]{2,60}$/.test(slug)) { fouten.push(`ongeldige slug ${JSON.stringify(slug)}`); continue; }
    for (const naam of Object.keys(g.secties ?? {})) {
      if (!AFGELEIDE_SECTIES.has(naam)) fouten.push(`${slug}: ${naam} is geen afgeleide sectie`);
      if (typeof g.voor?.[naam] !== 'string') fouten.push(`${slug}: ${naam} zonder voor-hash`);
    }
    if (g.capabilities !== undefined) {
      if (!Array.isArray(g.capabilities) || !g.capabilities.every((c) => typeof c === 'string' && /^[a-z0-9_]{1,40}$/.test(c))) {
        fouten.push(`${slug}: capabilities is geen lijst met namen`);
      }
      if (typeof g.voorCapabilities !== 'string') fouten.push(`${slug}: capabilities zonder voor-hash`);
    }
  }
  return fouten;
}
