// De levenscyclus van een grafiek, op één plek.
//
// WAT HIER WEGGAAT
//   Veertien bestanden hielden zelf bij welke grafieken ze hadden gemaakt, en
//   deden dat alle veertien hetzelfde:
//
//     let charts: Chart[] = [];
//     function teken() {
//       charts.forEach((c) => c.destroy());
//       charts = [];
//       charts.push(new Chart(canvas.value, { … }));
//     }
//     onBeforeUnmount(() => charts.forEach((c) => c.destroy()));
//
//   Dat is geen ingewikkelde code, maar het is wel veertien keer dezelfde code
//   met veertien kansen om één regel te vergeten. En die regel is niet
//   vrijblijvend: een Chart die niet wordt vernietigd houdt zijn canvas, zijn
//   waarnemers en zijn data vast. Op een pagina die bij elke gemeentewissel
//   opnieuw tekent, is dat een lek dat pas opvalt als het dashboard traag wordt.
//
//   `Benchmark.vue` en `Financien.vue` hadden drie `destroy()`-aanroepen tegen
//   drie grafieken, de andere twaalf hadden er twee — precies het soort
//   verschil dat ontstaat als iedereen zijn eigen versie onderhoudt.
//
// WAAROM GEEN vue-chartjs
//   Dat pakket lost hetzelfde op, maar vraagt dat elke pagina zijn grafiek
//   declaratief opbouwt: een `computed` configuratie die je aan een component
//   doorgeeft. De veertien `teken()`-functies hier zijn imperatief en zitten vol
//   voorwaarden — welke reeksen er zijn hangt af van de gekozen gemeente, het
//   jaar en de filters. Die omzetten is geen wrapper eromheen zetten maar
//   veertien pagina's herschrijven, en er is geen toets die vangt wat daarbij
//   misgaat.
//
//   Dit haalt dezelfde boilerplate weg met een mechanische wijziging: `new
//   Chart(` wordt `maak(`, de destroy-lus wordt `wis()`, en de onBeforeUnmount
//   vervalt.
import { onBeforeUnmount } from 'vue';
import type { ChartConfiguration } from 'chart.js';
import { Chart } from '@/lib/chartthema';

export interface Grafieken {
  /** Maakt een grafiek en onthoudt hem, zodat wis() hem opruimt.
   *  Geeft null terug als het canvas er nog niet is — dan hoeft de aanroeper
   *  niet zelf te controleren of de ref al gevuld is. */
  maak(canvas: HTMLCanvasElement | undefined, config: ChartConfiguration): Chart | null;
  /** Vernietigt alles wat er staat. Aanroepen aan het begin van een hertekening. */
  wis(): void;
}

export function gebruikGrafieken(): Grafieken {
  const grafieken: Chart[] = [];

  const wis = () => {
    for (const g of grafieken) g.destroy();
    grafieken.length = 0;
  };

  // Opruimen bij het verlaten van de pagina hoeft de aanroeper niet meer zelf te
  // regelen — dat was de regel die het makkelijkst te vergeten was.
  onBeforeUnmount(wis);

  return {
    maak(canvas, config) {
      if (!canvas) return null;
      const g = new Chart(canvas, config);
      grafieken.push(g);
      return g;
    },
    wis,
  };
}
