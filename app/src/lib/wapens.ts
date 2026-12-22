// Het gemeentewapen per CBS-code, met de licentie en, waar die daarom vraagt,
// de maker (scripts/fetch_wapens.py).
// Zonder bestand geen wapens: de site toont dan haar eigen beeldmerk.
import { laadOpenData } from './opendata.ts';

export interface Wapen { bestand: string; maker?: string; licentie: string; pagina: string }

export async function laadWapens(): Promise<Record<string, Wapen>> {
  try { return (await laadOpenData<{ wapens: Record<string, Wapen> }>('landelijk', 'wapens.json')).wapens; }
  catch { return {}; }
}
