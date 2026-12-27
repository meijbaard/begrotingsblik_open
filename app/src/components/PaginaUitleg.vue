<script setup lang="ts">
// De uitleg bij een pagina: wat vind je hier, wat betekenen de getallen en waar
// komen ze vandaan. Achter een knop, niet in de leesrichting.
//
// In ruststand staat er alleen een knop; opengeklapt neemt de tekst een leeskolom.
//
// WAAROM <details> EN GEEN EIGEN OPEN-DICHT
//   Zelfde reden als bij Toelichting.vue: het werkt zonder JavaScript, is
//   toetsenbord- en schermlezervriendelijk, en de browser vindt de inhoud terug
//   bij zoeken op de pagina (Ctrl-F opent het blok). Dat laatste telt hier
//   zwaarder dan bij een gewone uitklap: deze tekst legt uit waar de cijfers
//   vandaan komen, en dat is precies wat iemand zoekt als hij een getal niet
//   vertrouwt.
//
// DE VRAAG BOVENAAN
//   Boven de knop staat, als de pagina er een heeft, de vraag die de pagina
//   beantwoordt en wat je er de organisatie over vraagt (lib/vragen.ts). Hier
//   en niet in elke pagina: elke pagina heeft precies één PaginaUitleg, direct
//   onder de kop, dus zo staat de vraag overal op dezelfde plek zonder dat
//   een pagina het zelf hoeft te regelen. Gewone tekst over de volle breedte,
//   geen kader: dat gaf een blok met een lege rechterhelft.
import { computed, inject } from 'vue';
import { useRoute } from 'vue-router';
import { DEEL } from '@/lib/deel';
import { Info } from '@lucide/vue';
import { vraagVan } from '@/lib/vragen';
import { PAGINAS } from '@/lib/paginas';
import DomeinGeld from '@/components/DomeinGeld.vue';

const route = useRoute();
// Op een pagina met delen (lib/deel.ts) gaan de vraag en het domein over het
// getoonde deel, niet over de gastpagina.
const deel = inject(DEEL, null);
const id = computed(() => deel?.value ?? (typeof route.name === 'string' ? route.name : null));
const v = computed(() => vraagVan(id.value));
// Op een domeinpagina: het geld van dat domein (DomeinGeld.vue).
const domein = computed(() => PAGINAS.find((p) => p.id === id.value)?.domein ?? null);
</script>

<template>
  <p v-if="v" class="pagina-vraag">
    <strong>{{ v.vraag }}</strong>
    <span class="gesprek"><span class="label">Om te bespreken:</span> {{ v.gesprek }}</span>
  </p>
  <DomeinGeld v-if="domein" :domein="domein" />
  <details class="pagina-uitleg">
    <summary>
      <Info :size="14" :stroke-width="1.75" aria-hidden="true" />
      <span>Over deze pagina</span>
    </summary>
    <p><slot /></p>
  </details>
</template>

<style scoped>
.pagina-uitleg { margin: 0 0 18px; }

/* De vraag: de kop beantwoordt "waar ben ik", deze regel "waarom kijk ik
   hier". Eén regel op een laptop, twee op een telefoon; de vraag vet, de
   gespreksvraag gewoon en iets gedempt, zodat het oog eerst de vraag pakt. */
.pagina-vraag { max-width: var(--maat); margin: 2px 0 10px; font-size: var(--letter-basis); line-height: var(--regel-ruim); text-wrap: pretty; }
.pagina-vraag strong { font-weight: 600; margin-right: 6px; }
.gesprek { color: var(--text-muted); }
.gesprek .label { font-weight: 600; }

/* De knop: klein en grijs, want hij hoort bij het gereedschap en niet bij de
   inhoud. Geen kader — een omlijnde knop op elke pagina zou net zo goed ruimte
   opeisen als het blok dat hij vervangt. */
summary {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 7px; margin-left: -7px;
  border-radius: var(--hoek-sm);
  color: var(--text-muted); font-size: var(--letter-klein);
  cursor: pointer; list-style: none; user-select: none;
}
/* Het standaard driehoekje weg in beide motoren; de infoletter is de aanwijzing. */
summary::-webkit-details-marker { display: none; }
summary::marker { content: ''; }

summary:hover { background: var(--surface2); color: var(--text); }
summary:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }

.pagina-uitleg[open] summary { color: var(--text); }

.pagina-uitleg p {
  margin: 10px 0 0;
  font-size: var(--letter-gewoon);
  color: var(--text-muted);
  /* Uitgevuld over de volle breedte, zoals alle lopende tekst — zie de regel
     in base.css. Hier geen bovengrens: juist deze alinea liet de lege
     rechterhelft zien waar het om begonnen was. */
  text-align: justify;
  hyphens: auto;
  text-wrap: pretty;
}
</style>
