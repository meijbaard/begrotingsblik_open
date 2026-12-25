/// <reference types="vite/client" />

declare const __APP_VERSIE__: string;

interface ImportMetaEnv {
  /** Het domein waaronder elke gemeente een subdomein heeft; leeg zonder subdomeinen. */
  readonly VITE_BASISDOMEIN?: string;
  /** Het script en het website-id van de bezoekteller (lib/bezoek.ts); leeg is niet tellen. */
  readonly VITE_STATISTIEK_SCRIPT?: string;
  readonly VITE_STATISTIEK_ID?: string;
}
