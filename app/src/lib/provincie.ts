// Het provincieprofiel van Landelijk gebied (data/stikstof/provincies.json):
// welk programma landelijk gebied de provincie van deze gemeente heeft (UPLG,
// ZH-PLG), en welke provinciale bestanden en bronnen erbij horen.
//
// WAAROM
//   Kaag en Braassem kreeg op Kansrijke gebieden, Natuurdoelen en de Gebiedskaart
//   het Utrechtse verhaal: 'UPLG', het juridisch advies over het UPLG, de
//   Utrechtse doelen per soort grond. Nu komt dat per provincie uit het
//   profiel. Een bestand dat voor een provincie null is, bestaat nog niet;
//   de pagina laat dat deel dan weg in plaats van het Utrechtse te tonen.
//   De provincie van de gemeente komt uit het regioregister (lib/regios.ts).
import { landelijkeProvincie } from './landelijk';
import { ref, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadRegioRegister } from '@/lib/regios';

export interface ProvincieProfiel {
  provincie: string;
  programma: { afk: string; naam: string; begrip: string | null };
  bestanden: { gebiedsproces: string | null; beleid: string | null; doelen: string | null };
  bronnen: { programma: string; kaarten: string; natuur: string; dooradering: string | null; kansgebieden: string };
}

interface Profielen { provincies: Record<string, Omit<ProvincieProfiel, 'provincie'>> }

let cache: Promise<Profielen | null> | null = null;
function laadProfielen(): Promise<Profielen | null> {
  cache ??= fetch('/data/stikstof/provincies.json', { credentials: 'same-origin' })
    .then((r) => (r.ok ? r.json() as Promise<Profielen> : null)).catch(() => null);
  return cache;
}

/** Het profiel van de provincie van deze gemeente (op naam). Zonder register
 *  of profiel: Utrecht, het gedrag van vóór Kaag en Braassem. */
export async function laadProvincieProfiel(gemeenteNaam: string): Promise<ProvincieProfiel | null> {
  if (!gemeenteNaam || landelijkeProvincie()) return null;
  const [register, profielen] = await Promise.all([laadRegioRegister(), laadProfielen()]);
  if (!profielen) return null;
  const provincie = register?.gemeenten[gemeenteNaam]?.provincie ?? 'Utrecht';
  const p = profielen.provincies[provincie];
  return p ? { provincie, ...p } : null;
}

/** Reactief profiel van de actieve gemeente. */
export function useProvincieProfiel() {
  const gemeente = useGemeente();
  const profiel = ref<ProvincieProfiel | null>(null);
  watch(() => gemeente.huidige?.naam, async (naam) => {
    profiel.value = naam ? await laadProvincieProfiel(naam) : null;
  }, { immediate: true });
  return profiel;
}

/** Een provinciaal bestand onder data/stikstof/ (gebiedsproces, beleid,
 *  doelen) voor de provincie van deze gemeente, of null als die provincie het
 *  (nog) niet heeft. Nooit het bestand van een andere provincie. */
export async function laadProvincieBestand<T>(
  gemeenteNaam: string, soort: keyof ProvincieProfiel['bestanden'],
  laad: (bestand: string) => Promise<T>,
): Promise<T | null> {
  const p = await laadProvincieProfiel(gemeenteNaam);
  const bestand = p ? p.bestanden[soort] : null;
  if (!bestand) return null;
  try { return await laad(bestand); } catch { return null; }
}
