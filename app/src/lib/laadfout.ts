// Waarom er geen pagina staat.
//
// DE STILTE DIE DIT WEGHAALT
//   Een lui geladen pagina komt binnen als een dynamische import. Mislukt die,
//   dan geeft `<RouterView v-slot>` een `Component` van `undefined` terug en
//   rendert Vue een leeg commentaarknoopje. Het scherm blijft dan wit: geen
//   melding, geen lege staat, niets in beeld waaraan je ziet wat er gebeurde.
//
//   Op 12 september kostte dat een halve avond zoeken, en twee keer een
//   verklaring die achteraf niet klopte. Niet omdat het ingewikkeld was, maar
//   omdat er niets te zien viel — de enige aanwijzing stond in het DOM-paneel,
//   als twee lege commentaarknopen in <main>.
//
// TWEE MANIEREN WAAROP HET MISGAAT, EN ZE ZIEN ER HETZELFDE UIT
//   1. De import FAALT. Meestal doordat er een nieuwe versie is uitgerold en
//      de gehashte bestandsnaam uit jouw bundel niet meer bestaat. Dat merkt
//      de router (`router.onError`) en dan halen we de nieuwe bundel op.
//   2. De import BLIJFT HANGEN. Dan komt er geen fout en dus ook geen
//      `onError`; de router wacht en het scherm blijft leeg tot je het opgeeft.
//      Daar is een wachthond voor nodig, want niemand komt je vertellen dat er
//      niets gebeurt.
//
//   Deze module draagt de uitkomst van allebei, zodat App.vue iets te tonen
//   heeft in plaats van een leeg <main>.
import { ref } from 'vue';

export type Laadfout = {
  /** 'weg'   = de pagina is er niet meer (nieuwe versie);
   *  'traag' = hij komt niet binnen de geduldsgrens;
   *  'stuk'  = de pagina gooide een fout tijdens het opbouwen. */
  soort: 'weg' | 'traag' | 'stuk';
  pad: string;
  /** Alleen bij 'stuk': de melding, zodat een screenshot genoeg is om het te
   *  kunnen naspelen. Zonder dit is het opnieuw "er staat niets" en begint het
   *  zoeken van voren af aan. */
  melding?: string;
};

export const laadfout = ref<Laadfout | null>(null);

/** Hoe lang een navigatie mag duren voordat we het opgeven en het zeggen.
 *
 *  Acht seconden is lang voor een chunk van een paar kilobyte, ook op een
 *  trage verbinding — en kort genoeg dat je nog niet bent gaan klikken. Liever
 *  te laat een melding dan een valse: een pagina die na zes seconden alsnog
 *  komt terwijl er "het lukt niet" staat, is erger dan zes seconden wachten. */
export const GEDULD_MS = 8000;
