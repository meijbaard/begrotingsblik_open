<script setup lang="ts">
// Wegvouwbare toelichting: de kern staat altijd in beeld, de uitleg zit
// erachter. Bedoeld om lappen tekst te vermijden zonder de uitleg te
// schrappen — een dashboard moet in één oogopslag te lezen zijn, maar de
// onderbouwing moet wel na te lezen zijn.
//
// Bewust <details> en geen eigen open-dicht-logica: dat werkt zonder
// JavaScript, is toetsenbord- en schermlezervriendelijk, en de browser
// vindt de inhoud terug bij zoeken op de pagina.
defineProps<{
  /** De regel die altijd zichtbaar is. Formuleer hem als vraag of als
   *  conclusie, niet als "meer informatie". */
  kop: string;
}>();
</script>

<template>
  <details class="toelichting">
    <summary>
      <span class="pijl" aria-hidden="true"></span>
      <span>{{ kop }}</span>
    </summary>
    <div class="body"><slot /></div>
  </details>
</template>

<style scoped>
.toelichting { border-top: 1px solid var(--border); margin-top: 10px; }
summary {
  display: flex; align-items: baseline; gap: 8px;
  padding: 9px 0; cursor: pointer;
  font-size: var(--letter-klein); font-weight: 600; color: var(--text-muted);
  list-style: none;
}
summary::-webkit-details-marker { display: none; }
summary:hover { color: var(--text); }
.pijl {
  width: 0; height: 0; flex: none; transform: translateY(-1px);
  border-left: 4px solid currentColor;
  border-top: 3.5px solid transparent;
  border-bottom: 3.5px solid transparent;
  transition: transform .15s ease;
}
details[open] .pijl { transform: translateY(-1px) rotate(90deg); }
.body { padding: 0 0 12px; font-size: var(--letter-klein); line-height: var(--regel-ruim); color: var(--text-muted); }
.body :deep(p) { margin: 0 0 10px; max-width: var(--maat); text-wrap: pretty; }
.body :deep(p:last-child) { margin-bottom: 0; }
.body :deep(strong) { color: var(--text); font-weight: 600; }
</style>
