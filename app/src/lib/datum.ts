// De Nederlandse dag, voor de schil.
//
// Waarom het niet `new Date().toISOString().slice(0, 10)` mag zijn: dat geeft
// de UTC-dag. Tussen middernacht en 01:00 (zomertijd 02:00) is die een dag
// vroeger dan de Nederlandse.

/** De dag in Nederland, als 'JJJJ-MM-DD'. */
export function vandaagAmsterdam(nu: Date = new Date()): string {
  const delen = new Intl.DateTimeFormat('nl-NL', {
    timeZone: 'Europe/Amsterdam', year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(nu);
  const deel = (soort: string) => delen.find((d) => d.type === soort)?.value ?? '';
  return `${deel('year')}-${deel('month')}-${deel('day')}`;
}
