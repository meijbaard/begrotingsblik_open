// Gedeeld door de pijplijnen die afgeleide cijfers maken (genereer_*.mjs): alle
// FinData lezen, en alleen het verschil terugschrijven.
//
//   node scripts/<pijplijn>.mjs --patch         schrijft de bestanden
//   node scripts/<pijplijn>.mjs --controleer    faalt als ze achterlopen
import { exportUitBestanden, pasPatchOpBestandenToe } from './findata_bestand.mjs';
import { PATCH_SCHEMA, verschilVoorPatch } from './lib/afgeleid.mjs';

export const meld = (...a) => console.error(...a);

export const leesExport = () => exportUitBestanden();

/** Een lege patch voor deze pijplijn. */
export const nieuwePatch = (door, reden) => ({ schema: PATCH_SCHEMA, door, reden, gemeenten: {} });

/** Zet het verschil van één gemeente in de patch (niets als er geen is). */
export function voegToe(patch, slug, oud, nieuw) {
  const v = verschilVoorPatch(oud, nieuw);
  if (v) patch.gemeenten[slug] = v;
  return !!v;
}

export function schrijfPatch(patch) {
  const geschreven = pasPatchOpBestandenToe(patch);
  meld(geschreven.length ? `Geschreven: ${geschreven.join(', ')}` : 'Geen bestand gewijzigd.');
}
