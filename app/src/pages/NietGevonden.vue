<script setup lang="ts">
// In-app 404 voor een onbekende route binnen de schil. Voorheen stuurde de
// catch-all zo'n adres stil door naar het dashboard — verwarrend, want dan
// lijkt je typefout gewoon te "werken". Nu een nette pagina met de weg terug.
// (De nginx-404 dekt onbekende hosts en ontbrekende bestanden; deze dekt
// getypte SPA-routes.)
import { useGemeente } from '@/stores/gemeente';
const gemeente = useGemeente();
</script>

<template>
  <div class="leeg">
    <div class="merk">Begrotingsblik</div>
    <h1>Deze pagina bestaat niet</h1>
    <p>
      Het adres klopt niet of de pagina is verplaatst. Kies links een pagina uit
      het menu, of ga terug naar de startpagina.
    </p>
    <RouterLink class="btn" :to="{ name: 'start' }">
      Naar Vandaag{{ gemeente.huidige ? ` van ${gemeente.huidige.naam}` : '' }} →
    </RouterLink>
  </div>
</template>

<style scoped>
.leeg { max-width: 480px; margin: 12vh auto 0; text-align: center; padding: 0 20px; }
.merk { font-size: var(--letter-gewoon); letter-spacing: 2px; text-transform: uppercase;
  color: var(--accent-light); font-weight: 600; }
h1 { font-size: var(--letter-cijfer); font-weight: 700; margin: 12px 0 8px; color: var(--text); }
p { color: var(--text-muted); font-size: var(--letter-basis); margin: 0 0 20px; }
/* Alleen de onderstreping weg: de knop is hier een RouterLink. De display komt
   uit base.css en moet inline-flex blijven, anders doen gap en align-items niets
   zodra er een icoon in de knop komt. */
.btn { text-decoration: none; }
</style>
