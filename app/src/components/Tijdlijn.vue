<script setup lang="ts">
// Een reeks gedateerde beleidsfeiten, jongste bovenaan. Gebruikt door de drie
// pagina's van Opvang & nieuwkomers, elk met haar eigen selectie uit
// data/opvang/beleid.json.
//
// Twee dingen die deze component altijd toont en die geen opmaak zijn:
//
// De status, want het verschil tussen een aangekondigd en een vastgesteld
// besluit is precies waar een dashboard onjuiste besluitvorming kan
// veroorzaken. Een initiatiefwetsvoorstel tot intrekking van de Spreidingswet
// verandert niets aan de opgave van vandaag.
//
// En de markering "niet tegen de brontekst gelegd" bij een item dat op
// berichtgeving is gebaseerd. Bewust leesbare tekst en geen icoontje: het
// verschil tussen gelezen en gehoord hoort niet achter een symbool te
// verdwijnen.
import type { BeleidItem } from '@/lib/opendata';

const props = defineProps<{
  items: BeleidItem[];
  /** Jongste bovenaan (standaard) of oudste bovenaan. Bij een lopend dossier
   *  wil je de laatste stand eerst; bij een reeks regelingen die elkaar
   *  opvolgen leest de chronologische orde beter. */
  oudsteEerst?: boolean;
}>();

// b vergeleken met a is aflopend, dus jongste bovenaan; met oudsteEerst
// draait het teken dat om.
const gesorteerd = () => [...props.items].sort((a, b) =>
  (props.oudsteEerst ? -1 : 1) * b.datum.localeCompare(a.datum));

const MAANDEN = ['januari', 'februari', 'maart', 'april', 'mei', 'juni',
  'juli', 'augustus', 'september', 'oktober', 'november', 'december'];
const datumNL = (iso: string) => {
  const [j, m, d] = iso.split('-').map(Number);
  return `${d} ${MAANDEN[m - 1]} ${j}`;
};

const STATUSKLEUR: Record<BeleidItem['status'], string> = {
  vastgesteld: 'badge-green',
  voorgenomen: 'badge-orange',
  in_onderhandeling: 'badge-orange',
  vervallen: 'badge-blue',
};
const STATUSTEKST: Record<BeleidItem['status'], string> = {
  vastgesteld: 'vastgesteld',
  voorgenomen: 'aangekondigd',
  in_onderhandeling: 'in onderhandeling',
  vervallen: 'vervallen',
};
</script>

<template>
  <ol class="tijdlijn">
    <li v-for="i in gesorteerd()" :key="i.id">
      <div class="tijd-kop">
        <span class="tijd-datum">{{ datumNL(i.datum) }}</span>
        <span class="badge" :class="STATUSKLEUR[i.status]">{{ STATUSTEKST[i.status] }}</span>
        <span v-if="i.controle === 'samenvatting'" class="tijd-controle">
          niet tegen de brontekst gelegd
        </span>
      </div>
      <h4>{{ i.titel }}</h4>
      <p>{{ i.samenvatting }}</p>
      <p v-if="i.gevolg_gemeente" class="tijd-gevolg">
        <strong>Voor de gemeente:</strong> {{ i.gevolg_gemeente }}
      </p>
      <ul v-if="i.doelen?.length" class="tijd-doelen">
        <li v-for="(d, n) in i.doelen" :key="n">
          {{ d.omschrijving }}<template v-if="d.waarde">: <strong>{{ d.waarde }}</strong></template>
          <template v-if="d.jaar"> ({{ d.jaar }})</template>
        </li>
      </ul>
      <p v-if="i.url" class="tijd-bron">
        <a :href="i.url" target="_blank" rel="noopener">bekijk de bron</a>
      </p>
    </li>
  </ol>
</template>

<style scoped>
.tijdlijn { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 18px; }
.tijdlijn > li { border-left: 2px solid var(--border); padding-left: 14px; }
.tijd-kop { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 4px; }
.tijd-datum { font-size: var(--letter-klein); color: var(--text-muted); font-variant-numeric: tabular-nums; }
.tijd-controle { font-size: var(--letter-klein); color: var(--orange); }
.tijdlijn h4 { font-size: var(--letter-gewoon); font-weight: 600; margin-bottom: 4px; }
.tijdlijn p { font-size: var(--letter-gewoon); color: var(--text-muted); max-width: var(--maat); }
.tijd-gevolg { margin-top: 6px; }
.tijd-gevolg strong { color: var(--text); }
.tijd-doelen { margin: 6px 0 0 18px; font-size: var(--letter-gewoon); color: var(--text-muted); }
.tijd-bron { margin-top: 6px; font-size: var(--letter-klein); }
</style>
