// EEN PAGINA MET DELEN
//
//   Pagina's die dezelfde vraag vanuit twee kanten beantwoorden, staan samen
//   (Stikstof en Ontwikkelruimte, Gebiedskaart en
//   Natuurdoelen, ...). De opgenomen pagina blijft in het register staan met
//   `deelVan`: haar vraag in vragen.ts en haar domein blijven gelden. Ze staat alleen niet meer in het menu; de pagina
//   waar ze in opgaat toont haar als deel (pages/DomeinDelen.vue, ?deel=<id>).
//
//   De gastpagina geeft het id van het getoonde deel door. PaginaUitleg leest
//   daaruit de vraag en het domein, DomeinNav laat zich alleen in de kop van de
//   gastpagina zien en niet nog eens in het deel.
import type { InjectionKey, Ref } from 'vue';

export const DEEL: InjectionKey<Ref<string>> = Symbol('deel');
