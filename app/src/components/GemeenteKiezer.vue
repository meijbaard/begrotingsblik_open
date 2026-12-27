<script setup lang="ts">
// Een gemeente kiezen door te typen. Een keuzelijst met ruim 340 namen is op een
// telefoon niet te doen. Het patroon is de combobox van WAI-ARIA: de focus blijft
// in het veld en aria-activedescendant wijst de gekozen regel aan.
import { computed, nextTick, ref, useId } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { zoekGemeenten } from '@/lib/zoekgemeente';

const props = withDefaults(defineProps<{ groot?: boolean }>(), { groot: false });
const gemeente = useGemeente();
const id = useId();

const open = ref(false);
const vraag = ref('');
const wijst = ref(0);
const veld = ref<HTMLInputElement | null>(null);
const lijst = ref<HTMLElement | null>(null);

const treffers = computed(() => zoekGemeenten(gemeente.alle, vraag.value));
const naam = computed(() => gemeente.huidige?.naam ?? '');

function begin() {
  if (open.value) return;
  open.value = true;
  vraag.value = '';
  wijst.value = 0;
}
function dicht() { open.value = false; vraag.value = ''; }
function kies(i: number) {
  const g = treffers.value[i];
  if (!g) return;
  dicht();
  veld.value?.blur();
  gemeente.kies(g.slug);
}
function stap(d: number) {
  if (!open.value) { begin(); return; }
  const n = treffers.value.length;
  if (!n) return;
  wijst.value = (wijst.value + d + n) % n;
  nextTick(() => lijst.value?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' }));
}
function typ(e: Event) {
  open.value = true;
  vraag.value = (e.target as HTMLInputElement).value;
  wijst.value = 0;
}
function escape(e: KeyboardEvent) {
  if (!open.value) return;
  e.stopPropagation();
  dicht();
}
</script>

<template>
  <div v-if="gemeente.alle.length > 1" class="kies" :class="{ groot: props.groot }">
    <input
      ref="veld" class="veld" type="text" role="combobox" autocomplete="off" autocapitalize="off" spellcheck="false"
      aria-label="Kies een gemeente" aria-autocomplete="list" :aria-expanded="open" :aria-controls="`${id}-lijst`"
      :aria-activedescendant="open && treffers.length ? `${id}-${wijst}` : undefined"
      :placeholder="naam || 'Typ de naam van je gemeente'" :value="open ? vraag : naam"
      @focus="begin" @click="begin" @input="typ" @blur="dicht"
      @keydown.down.prevent="stap(1)" @keydown.up.prevent="stap(-1)"
      @keydown.enter.prevent="kies(wijst)" @keydown.esc="escape"
    >
    <!-- mousedown.prevent: anders verliest het veld de focus vóór de klik. -->
    <div v-show="open" class="paneel" @mousedown.prevent>
      <p v-if="!vraag" class="tip">Typ om te zoeken in {{ gemeente.alle.length }} gemeenten, of kies er een:</p>
      <ul :id="`${id}-lijst`" ref="lijst" role="listbox" aria-label="Gemeenten">
        <li v-for="(g, i) in treffers" :id="`${id}-${i}`" :key="g.slug" role="option" :aria-selected="i === wijst"
            class="regel" :class="{ wijst: i === wijst }" @click="kies(i)" @mousemove="wijst = i">
          <span>{{ g.naam }}<template v-if="g.ook"> ({{ g.ook }})</template></span>
          <span class="bij">{{ g.provincie }}</span>
        </li>
      </ul>
      <p v-if="!treffers.length" class="tip" role="status">Geen gemeente gevonden met deze naam.</p>
    </div>
  </div>
</template>

<style scoped>
.kies { position: relative; width: 100%; }
.veld {
  width: 100%; padding: 6px 8px; font: inherit; font-size: var(--letter-klein); color: var(--text);
  background: var(--surface2); border: 1px solid var(--border); border-radius: var(--hoek-sm);
}
.veld::placeholder { color: var(--text-muted); opacity: 1; }
.groot .veld { padding: 12px 14px; font-size: var(--letter-groot); }
.paneel {
  position: absolute; z-index: 30; right: 0; top: calc(100% + 4px); width: max(100%, 280px); max-width: 92vw;
  background: var(--surface); border: 1px solid var(--border-sterk); border-radius: var(--hoek-sm);
  max-height: min(60vh, 420px); overflow-y: auto; text-align: left;
}
.groot .paneel { left: 0; right: auto; }
ul { list-style: none; margin: 0; padding: 4px; }
.regel {
  display: flex; justify-content: space-between; gap: 12px; align-items: baseline;
  padding: 8px; font-size: var(--letter-gewoon); border-radius: var(--hoek-xs); cursor: pointer;
}
.regel.wijst { background: var(--hover); }
.bij { font-size: var(--letter-klein); color: var(--text-muted); white-space: nowrap; }
.tip { margin: 0; padding: 8px 12px 2px; font-size: var(--letter-klein); color: var(--text-muted); }
@media (max-width: 768px) { .veld { font-size: var(--letter-groot); padding: 10px; } .paneel { left: 0; right: auto; width: 100%; } }
</style>
