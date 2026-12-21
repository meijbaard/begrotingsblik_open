// De componenten van de delen die pages/DomeinDelen.vue kan tonen, op pagina-id.
// Lui geladen, zoals in de router: een deel dat je niet opent, kost niets.
// Elke gastpagina (een id met delen in lib/paginas.ts) en elk deel staat hier;
// paginas.test.ts toetst dat.
import type { Component } from 'vue';

export const DEEL_LADER: Record<string, () => Promise<Component>> = {
  jeugdlokaal: () => import('@/pages/Jeugdlokaal.vue'),
  jeugdtrajecten: () => import('@/pages/Jeugdtrajecten.vue'),
  gezondheid: () => import('@/pages/Gezondheid.vue'),
  inclusie: () => import('@/pages/Inclusie.vue'),
  gezondheidwijk: () => import('@/pages/Gezondheidwijk.vue'),
  inclusiewijk: () => import('@/pages/Inclusiewijk.vue'),
  wmowijk: () => import('@/pages/Wmowijk.vue'),
  stikstof: () => import('@/pages/Stikstof.vue'),
  ontwikkelruimte: () => import('@/pages/Ontwikkelruimte.vue'),
  landbouwkaart: () => import('@/pages/Landbouwkaart.vue'),
  natuurdoelen: () => import('@/pages/Natuurdoelen.vue'),
};

/** De gastpagina's: wie een of meer delen heeft. */
export const GASTEN = ['jeugdlokaal', 'gezondheid', 'gezondheidwijk', 'stikstof', 'landbouwkaart'] as const;
