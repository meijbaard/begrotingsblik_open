<script setup lang="ts">
// Eén meldingscomponent voor gelukt/mislukt. Voorheen deelden succes en
// fout per pagina één tekst-ref met één vaste kleur: op vijf pagina's
// verschenen foutmeldingen in het gróén ("Opslaan mislukt."), op drie
// verschenen bevestigingen als waarschuwing. En omdat er nergens een
// aria-live-region was, hoorde een schermlezergebruiker geen van beide.
//
// De soort bepaalt kleur én rol: een fout is role="alert" (onderbreekt de
// schermlezer), een bevestiging role="status" (komt na de lopende zin).
import { X } from '@lucide/vue';

export interface MeldingInhoud { tekst: string; fout?: boolean }

defineProps<{ inhoud: MeldingInhoud | null }>();
const emit = defineEmits<{ sluit: [] }>();
</script>

<template>
  <p v-if="inhoud" class="melding" :class="inhoud.fout ? 'mis' : 'raak'"
     :role="inhoud.fout ? 'alert' : 'status'">
    {{ inhoud.tekst }}
    <button class="dicht" aria-label="Melding sluiten" @click="emit('sluit')">
      <X :size="15" :stroke-width="1.75" aria-hidden="true" />
    </button>
  </p>
</template>

<style scoped>
.melding {
  display: flex; align-items: baseline; gap: 10px;
  font-size: var(--letter-gewoon);
  padding: 8px 12px; border-radius: var(--hoek); margin: 10px 0;
  max-width: var(--maat);
}
.raak { color: var(--green); background: color-mix(in srgb, var(--green) 12%, transparent); }
.mis { color: var(--red); background: color-mix(in srgb, var(--red) 12%, transparent); }
.dicht {
  margin-left: auto; border: 0; background: none; cursor: pointer;
  color: inherit; font-size: var(--letter-klein); padding: 2px 4px;
}
</style>
