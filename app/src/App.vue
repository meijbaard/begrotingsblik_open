<template>
  <div class="schil">
    <!-- Skip-link voor wie met het toetsenbord werkt; zichtbaar bij focus. -->
    <a class="skip-link" href="#inhoud">Naar de inhoud</a>
    <div class="kolom">
      <NavKop />
      <main id="inhoud" class="inhoud" tabindex="-1">
      <p v-if="!gemeente.geladen" class="laden">Laden…</p>
      <div v-else-if="gemeente.fout" class="card laadfout" role="alert">
        <h1>De gegevens zijn niet bereikbaar</h1>
        <p>{{ gemeente.fout }}</p>
      </div>
      <Over v-else-if="route.name === 'over'" />
      <Voorpagina v-else-if="gemeente.moetKiezen && route.name === 'start'" />
      <!-- Zonder gemeente zou een pagina met een lege naam laden: eerst kiezen. -->
      <div v-else-if="gemeente.moetKiezen" class="card kiezen">
        <h1>Kies een gemeente</h1>
        <p v-if="gemeente.onbekend"><strong>{{ gemeente.onbekend }}</strong> is geen gemeente die we kennen.</p>
        <p>Begrotingsblik toont waar het geld van een gemeente naartoe gaat, uit openbare cijfers. De keuze staat in
          het adres, zodat je een link kunt delen.</p>
        <GemeenteKiezer groot />
      </div>
      <!-- Een gemeente zonder verwerkte jaarstukken heeft voor deze pagina's een eigen versie. -->
      <component :is="LANDELIJK[paginaId]" v-else-if="gemeente.landelijk && LANDELIJK[paginaId]" :key="`${paginaId}-${gemeente.actief}`" />
      <div v-else-if="gemeente.landelijk && !isLandelijk(paginaId) && route.name !== 'nietgevonden'" class="card laadfout">
        <h1>Deze pagina is er nog niet voor {{ gemeente.huidige?.naam }}</h1>
        <p>Hiervoor zijn de eigen jaarstukken of plannen van de provincie nodig, en die zijn voor deze gemeente niet
          verwerkt. De cijfers van onder meer CBS, RIVM en UWV zijn er wel: ga
          <RouterLink :to="{ name: 'start' }">naar de eerste pagina</RouterLink>.</p>
      </div>
      <!-- De pagina kwam niet: zeg wat er misging in plaats van een leeg vlak. -->
      <div v-else-if="laadfout" class="card laadfout" role="alert">
        <span class="badge badge-orange">Pagina niet geladen</span>
        <h1>Deze pagina kwam niet binnen</h1>
        <p v-if="laadfout.soort === 'weg'">
          Er is zojuist een nieuwe versie uitgerold, en dit tabblad draait nog de vorige.
          Opnieuw ophalen lukte niet. Ververs de pagina met <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>R</kbd>
          (op een Mac <kbd>Cmd</kbd>+<kbd>Shift</kbd>+<kbd>R</kbd>).
        </p>
        <p v-else-if="laadfout.soort === 'traag'">
          De pagina laadt al meer dan acht seconden. Meestal is dat de verbinding;
          soms is de server bezig. Probeer het opnieuw, en blijft het hangen, meld dan
          welke pagina het betreft.
        </p>
        <p v-else>
          Er ging iets mis bij het opbouwen van deze pagina. Dat is een fout in het
          dashboard zelf, niet iets wat jij verkeerd deed. De melding hieronder is
          genoeg om hem na te kunnen spelen.
        </p>
        <p v-if="laadfout.melding" class="melding"><code>{{ laadfout.melding }}</code></p>
        <p class="tekst">Pagina: <code>{{ laadfout.pad }}</code></p>
        <button class="btn" @click="opnieuw">Opnieuw proberen</button>
      </div>
      <!-- Geen <Transition mode="out-in">: vuurt het einde van de overgang niet,
           dan blijft de inhoud leeg. -->
      <RouterView v-else v-slot="{ Component, route: r }">
        <!-- Een pagina houdt haar gegevens vast; bij een andere landelijke gemeente horen
             andere bestanden, dus dan begint ze opnieuw. -->
        <component :is="Component" :key="gemeente.landelijk ? `${r.path}-${gemeente.actief}` : r.path" />
      </RouterView>
      <TabelDownload v-if="gemeente.huidige && route.name !== 'over'" :gemeente="gemeente.huidige.naam" />
      <footer v-if="gemeente.geladen" class="voetregel">
        Alleen openbare gegevens, uit begrotingen, jaarstukken en rijksbronnen; de bron staat op elke pagina.
        Een fout gezien?
        <a href="https://github.com/meijbaard/begrotingsblik_open/issues" rel="noopener">Meld het op GitHub</a>.
        Er zijn geen accounts en geen cookies; je keuze van gemeente blijft op je eigen apparaat.
        <RouterLink :to="{ name: 'over' }">Over Begrotingsblik</RouterLink>.
        <template v-if="gemeente.huidige && voorpagina"><a :href="voorpagina">Naar de voorpagina</a>. </template>
        <template v-if="gemeente.huidige">Dit is geen site van de gemeente {{ gemeente.huidige.naam }}.</template>
        <template v-if="wapen"> Wapen: <template v-if="wapen.maker">{{ wapen.maker }}, </template>{{ wapen.licentie }}
          (<a :href="wapen.pagina" rel="noopener">Wikimedia Commons</a>).</template>
      </footer>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref, watch, type Component } from 'vue';
import { useRoute } from 'vue-router';
import { useGemeente } from '@/stores/gemeente';
import { zetTitel } from '@/lib/titel';
import { laadfout } from '@/lib/laadfout';
import { laadWapens, type Wapen } from '@/lib/wapens';
import { voorpaginaAdres } from '@/lib/adres';
import { isLandelijk } from '@/lib/paginas';
import NavKop from '@/components/NavKop.vue';
import GemeenteKiezer from '@/components/GemeenteKiezer.vue';
import TabelDownload from '@/components/TabelDownload.vue';

const Voorpagina = defineAsyncComponent(() => import('@/pages/Voorpagina.vue'));
const Over = defineAsyncComponent(() => import('@/pages/Over.vue'));
const voorpagina = voorpaginaAdres(window.location.href, import.meta.env.VITE_BASISDOMEIN ?? '');

const LANDELIJK: Record<string, Component> = {
  start: defineAsyncComponent(() => import('@/pages/landelijk/Start.vue')),
  analyse: defineAsyncComponent(() => import('@/pages/landelijk/Afwijkingen.vue')),
  benchmark: defineAsyncComponent(() => import('@/pages/landelijk/Vergelijken.vue')),
};

const gemeente = useGemeente();
const route = useRoute();
const paginaId = computed(() => String(route.name ?? ''));

// Het wapen vraagt om naamsvermelding: die staat in de voet.
const wapen = ref<Wapen | null>(null);
watch(() => gemeente.huidige?.code, async (code) => {
  const w = code ? (await laadWapens())[code] ?? null : null;
  if (code === gemeente.huidige?.code) wapen.value = w;
}, { immediate: true });

/** Opnieuw proberen met een echte herlaad: als een deel van de bundel niet komt,
 *  is een verse index met verse bestandsnamen nodig. */
function opnieuw() {
  window.location.assign(route.fullPath);
}

onMounted(() => gemeente.laad());
// De router zet de titel bij elke navigatie; bij het wisselen van gemeente
// verandert de route niet, vandaar hier nog een keer.
watch(() => gemeente.huidige?.naam, (naam) => zetTitel(route.name, naam));
</script>

<style scoped>
/* De kop staat vast en de inhoud scrolt in zichzelf; op een telefoon scrolt de
   hele pagina. */
.schil {
  display: flex;
  flex-direction: column;
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
}
.kolom {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
}
.inhoud {
  flex: 1;
  padding: 28px 32px;
  max-width: 1280px;
  /* Gecentreerd: op een breed scherm plakte alles anders links met een
     grote lege rechterhelft. */
  margin-inline: auto;
  width: 100%;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.laden { color: var(--text-muted); }
.kiezen { max-width: 560px; margin: 10vh auto 0; text-align: center; }
.kiezen h1 { font-size: var(--letter-kop); margin: 0 0 8px; }
.kiezen p { color: var(--text-muted); font-size: var(--letter-basis); margin-bottom: 18px; }

@media (max-width: 768px) {
  .schil { flex-direction: column; height: auto; min-height: 100dvh; overflow: visible; }
  .inhoud { padding: 20px 16px; overflow-y: visible; }
}

/* Geen rood: er is niets kapot aan jouw kant, er is een versie langsgekomen.
   Wel opvallend genoeg om niet voor een gewone lege staat te worden aangezien. */
.laadfout { max-width: 56ch; }
.laadfout h1 { font-size: var(--letter-groot); margin: 8px 0 6px; }
.laadfout p { color: var(--text-muted); font-size: var(--letter-gewoon); line-height: var(--regel-ruim); margin: 0 0 8px; }
.laadfout .melding code {
  display: block; background: var(--surface2); border: 1px solid var(--border);
  border-radius: var(--hoek-sm); padding: 8px 10px; font-size: var(--letter-klein);
  white-space: pre-wrap; word-break: break-word;
}
.laadfout kbd {
  background: var(--surface2); border: 1px solid var(--border);
  border-radius: var(--hoek-xs); padding: 1px 5px; font-size: var(--letter-klein);
}

.voetregel {
  margin-top: 40px; padding-top: 14px; border-top: 1px solid var(--border);
  font-size: var(--letter-gewoon); color: var(--text-muted); line-height: var(--regel-ruim);
}
</style>
