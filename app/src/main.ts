import { createApp } from 'vue';
import { createPinia } from 'pinia';
import App from './App.vue';
import { router } from './router';
import { laadfout } from './lib/laadfout';
import { startTeller, teller } from './lib/bezoek';
import './assets/base.css';

// Een opgeslagen keuze voor licht of donker gaat voor op die van het systeem.
const thema = localStorage.getItem('theme');
if (thema === 'light' || thema === 'dark') {
  document.documentElement.dataset.theme = thema;
}

const app = createApp(App);

// Een onafgevangen fout laat Vue met een half opgebouwde pagina achter. Toon hem
// dan op het scherm (App.vue), met de melding, in plaats van een leeg vlak.
app.config.errorHandler = (fout, _instantie, info) => {
  // eslint-disable-next-line no-console
  console.error('[Begrotingsblik] fout in een component:', info, fout);
  laadfout.value = {
    soort: 'stuk',
    pad: window.location.pathname,
    melding: fout instanceof Error ? fout.message : String(fout),
  };
};

app.use(createPinia()).use(router).mount('#app');
startTeller(teller(import.meta.env.VITE_STATISTIEK_SCRIPT, import.meta.env.VITE_STATISTIEK_ID));
