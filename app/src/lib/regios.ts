// Het regioregister (data/regios.json): per gemeente de provincie en de
// regio's, per regio de leden. Eén bron voor de vraag "wie hoort bij de
// omgeving van deze gemeente", zodat een pagina niet meer bij Kaag en Braassem
// de Utrechtse organen laat zien.
//
// DE REGEL: EERST DE PROVINCIE, DAN DE REGIO, DAN DE BUREN
//   Een gemeente hoort bij de omgeving als ze in dezelfde provincie ligt, als
//   ze in een van de regio's van de eigen gemeente zit (Regio Amersfoort
//   reikt tot Barneveld en Nijkerk in Gelderland), of als ze aan de eigen
//   gemeente grenst (Scherpenzeel bij Woudenberg; Aalsmeer, Haarlemmermeer en
//   Uithoorn bij Kaag en Braassem). De buren komen uit de PDOK-grenzen
//   (kansgebieden/<slug>.json). Een provincie of
//   waterschap hoort erbij als het de eigen provincie bestrijkt.
//   Staat de eigen gemeente niet in het register, dan valt er niets te
//   beslissen en hoort alles erbij (zoals voorheen) — liever te veel dan een
//   lege pagina; regios.test.mjs zorgt dat elke dashboardgemeente erin staat.

export interface RegioRegister {
  regios: Record<string, { naam: string; leden: string[]; volledig: boolean }>;
  gemeenten: Record<string, { provincie: string; regios: string[]; buren?: string[] }>;
  bestuursorganen: Record<string, { soort: string; provincies: string[] }>;
}

let cache: Promise<RegioRegister | null> | null = null;

/** Het register, één keer per sessie geladen. Null als het er niet is. */
export function laadRegioRegister(): Promise<RegioRegister | null> {
  cache ??= fetch('/data/regios.json', { credentials: 'same-origin' })
    .then((r) => (r.ok ? r.json() as Promise<RegioRegister> : null))
    .catch(() => null);
  return cache;
}

/** Hoort dit bestuursorgaan (een gemeente, provincie of waterschap, op naam)
 *  bij de omgeving van de eigen gemeente? Puur, zie regios.test.ts. */
export function inOmgeving(orgaan: string, eigen: string, register: RegioRegister | null): boolean {
  if (!register || orgaan === eigen) return true;
  const ik = register.gemeenten[eigen];
  if (!ik) return true;
  if (ik.buren?.includes(orgaan)) return true;
  const ander = register.gemeenten[orgaan];
  if (ander) {
    if (ander.provincie === ik.provincie) return true;
    return ik.regios.some((r) => register.regios[r]?.leden.includes(orgaan));
  }
  const bo = register.bestuursorganen[orgaan];
  if (bo) return bo.provincies.includes(ik.provincie);
  // Onbekend orgaan: niet tonen bij een gemeente die wél in het register
  // staat. Een orgaan hoort eerst in het register; regios.test.mjs meldt het.
  return false;
}
