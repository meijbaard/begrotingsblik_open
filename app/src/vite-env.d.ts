/// <reference types="vite/client" />

declare const __APP_VERSIE__: string;

interface ImportMetaEnv {
  /** Het domein waaronder elke gemeente een subdomein heeft; leeg zonder subdomeinen. */
  readonly VITE_BASISDOMEIN?: string;
}
