<script setup lang="ts">
// Het verhaal op de voorpagina: vier vragen, met bij elke vraag een beeld. Het voorbeeld
// is Lindehoeve, een verzonnen gemeente (lib/verhaal.ts), zodat het nooit over een echte
// gemeente gaat. De bedragen in de tekst staan er met de hand; scripts/voorpagina.test.mjs
// faalt zodra ze niet meer bij de beelden passen.
import { computed } from 'vue';
import { VOORBEELD, vanHonderd } from '@/lib/verhaal';

const { fin, buren } = VOORBEELD;
const delen = vanHonderd(fin, '2026');
const mln = (k: number) => (k / 1000).toLocaleString('nl-NL', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const saldi = computed(() => {
  const s = fin.BASE_FIN.saldo ?? {};
  const laatste = Object.keys(fin.BASE_FIN.jaarrekening ?? {}).sort().at(-1) ?? '';
  const jaren = Object.keys(s).filter((j) => j >= '2022' && j <= '2029').sort();
  const top = Math.max(1, ...jaren.map((j) => Math.abs(s[j])));
  return jaren.map((j) => ({ jaar: j, saldo: s[j], raming: j > laatste, hoog: Math.max(2, (100 * Math.abs(s[j])) / top) }));
});
const wonen = computed(() => {
  const r = VOORBEELD.wonen;
  const top = Math.max(1, ...r.map((x) => Math.max(x.begroot, x.werkelijk)));
  return r.map((x) => ({ ...x, hB: (100 * x.begroot) / top, hW: (100 * x.werkelijk) / top }));
});
const topBuur = Math.max(1, ...buren.map((b) => b.bedrag));
</script>

<template>
  <div class="verhaal">
    <section class="stap">
      <div class="tekst">
        <h2>Waar gaat het geld naartoe?</h2>
        <p>
          Lindehoeve begroot voor 2026 zo'n 43 miljoen euro aan uitgaven. Dat bedrag zegt weinig. Maak er 100 euro van en
          het wordt te volgen: 52 euro gaat naar Samenleving. Daar zitten de jeugdhulp en de Wmo in.
        </p>
        <p>Naar de straten, het groen en het afval gaat samen 14 euro.</p>
      </div>
      <figure class="card">
        <figcaption>Van elke 100 euro · Lindehoeve, begroting 2026</figcaption>
        <ul class="balken">
          <li v-for="(d, i) in delen" :key="d.naam">
            <span>{{ d.naam }}</span><b>€ {{ Math.round(d.euro) }}</b>
            <i :class="{ eigen: i === 0 }" :style="{ width: `${(100 * d.euro) / delen[0].euro}%` }" />
          </li>
        </ul>
      </figure>
    </section>

    <section class="stap om">
      <div class="tekst">
        <h2>Houden we geld over?</h2>
        <p>
          Vier jaar op rij hield Lindehoeve meer dan 3 miljoen euro over. Kijk je naar de jaren die komen, dan is daar bijna
          niets van terug te zien. In 2028 en 2029 staat er zelfs een klein tekort.
        </p>
        <p>
          Dat is het gesprek waard. Hebben we elk jaar ruimte die we niet zien aankomen? Of was het geld bedoeld voor iets
          dat later alsnog betaald moet worden?
        </p>
      </div>
      <figure class="card">
        <figcaption>Wat er overblijft, in miljoenen euro's · Lindehoeve</figcaption>
        <ol class="staven saldo">
          <li v-for="s in saldi" :key="s.jaar">
            <span class="vak">
              <b :class="{ min: s.saldo < 0 }">{{ s.saldo < 0 ? '−' : '' }}{{ mln(Math.abs(s.saldo)) }}</b>
              <i :class="{ raming: s.raming, tekort: s.saldo < 0 }" :style="{ height: `${s.hoog * .82}%` }" />
            </span>
            <small>{{ s.jaar }}</small>
          </li>
        </ol>
        <p class="sleutel"><i class="blokje eigen" /> jaarrekening <i class="blokje raming" /> raming <i class="blokje tekort" /> tekort</p>
      </figure>
    </section>

    <section class="stap">
      <div class="tekst">
        <h2>Waar loopt het steeds anders?</h2>
        <p>
          Een keer een tegenvaller hoort erbij. Aan wonen en bouwen gaf Lindehoeve elk jaar sinds 2017 meer uit dan in de
          begroting stond. Negen jaar achter elkaar.
        </p>
        <p>
          Er kwam ook elk jaar meer binnen dan geraamd, bijvoorbeeld uit bouwvergunningen. Het is dus geen gat in de
          begroting. Je ziet wel dat het bedrag in de begroting steeds te laag staat, en dat zie je pas als je de jaren naast
          elkaar legt.
        </p>
      </div>
      <figure class="card">
        <figcaption>Uitgaven aan wonen en bouwen, in duizenden euro's · Lindehoeve</figcaption>
        <ol class="staven paar">
          <li v-for="w in wonen" :key="w.jaar" :title="`${w.jaar}: begroot ${w.begroot}, uitgegeven ${w.werkelijk}`">
            <span class="vak"><i class="begroot" :style="{ height: `${w.hB}%` }" /><i :style="{ height: `${w.hW}%` }" /></span>
            <small>{{ w.jaar }}</small>
            <span class="onzichtbaar">begroot {{ w.begroot }}, uitgegeven {{ w.werkelijk }}</span>
          </li>
        </ol>
        <p class="sleutel"><i class="blokje begroot" /> begroot <i class="blokje eigen" /> uitgegeven</p>
      </figure>
    </section>

    <section class="stap om">
      <div class="tekst">
        <h2>Hoe doen de buren het?</h2>
        <p>
          Aan zorg, jeugd en inkomen gaf Lindehoeve in 2025 per inwoner 764 euro uit, na aftrek van wat er voor binnenkwam. In
          Heuvelburg, de stad in de buurt, was dat 1.503 euro.
        </p>
        <p>
          Dat maakt de een niet beter dan de ander. In een stad wonen andere mensen, met andere vragen. Maar zie je een gemeente
          die op de jouwe lijkt en het met minder doet, dan weet je wie je kunt bellen.
        </p>
      </div>
      <figure class="card">
        <figcaption>Sociaal domein, netto euro's per inwoner · 2025, verzonnen gemeenten</figcaption>
        <ul class="balken">
          <li v-for="b in buren" :key="b.naam">
            <span>{{ b.naam }}</span><b>€ {{ b.bedrag.toLocaleString('nl-NL') }}</b>
            <i :class="{ eigen: b.naam === 'Lindehoeve' }" :style="{ width: `${(100 * b.bedrag) / topBuur}%` }" />
          </li>
        </ul>
      </figure>
    </section>
  </div>
</template>

<style scoped>
.stap { display: grid; grid-template-columns: 1fr 1fr; gap: 28px 52px; align-items: center; max-width: 1040px; margin: 0 auto; padding: 40px 0; }
.om .tekst { order: 2; }
h2 { font-size: clamp(22px, 2.8vw, 30px); font-weight: 800; letter-spacing: -.02em; line-height: var(--regel-strak); margin: 0 0 12px; }
.tekst p { text-align: left; font-size: var(--letter-groot); line-height: var(--regel-ruim); margin: 0 0 12px; hyphens: manual; text-wrap: pretty; }
figure { margin: 0; padding: 22px; min-width: 0; }
figcaption { font-size: var(--letter-gewoon); color: var(--text-muted); margin-bottom: 16px; }
ul, ol { list-style: none; margin: 0; padding: 0; }
.balken li { display: grid; grid-template-columns: 1fr auto; gap: 3px 12px; font-size: var(--letter-basis); margin-bottom: 11px; }
.balken i { grid-column: 1 / -1; height: 10px; border-radius: 3px; background: var(--border-sterk); }
.balken b, .staven b { font-variant-numeric: tabular-nums; }
.balken i.eigen, .staven i, .blokje.eigen { background: var(--goud); }
.staven { display: flex; gap: 8px; }
.staven li { flex: 1; min-width: 0; text-align: center; }
.staven small { display: block; font-size: var(--letter-klein); color: var(--text-muted); border-top: 1px solid var(--border-sterk); padding-top: 5px; }
.vak { height: 190px; display: flex; align-items: flex-end; justify-content: center; gap: 2px; }
.saldo .vak { flex-direction: column; justify-content: flex-end; align-items: center; }
.saldo b { font-size: var(--letter-gewoon); margin-bottom: 4px; }
.staven i { display: block; width: 100%; max-width: 34px; border-radius: 3px 3px 0 0; }
.staven i.raming, .blokje.raming { background: none; box-shadow: inset 0 0 0 1.5px var(--goud); }
.staven i.tekort, .blokje.tekort { background: var(--red); box-shadow: none; }
.staven b.min { color: var(--red); }
.staven i.begroot, .blokje.begroot { background: var(--border-sterk); }
.onzichtbaar { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.staven li { position: relative; }
.sleutel { font-size: var(--letter-gewoon); color: var(--text-muted); margin: 14px 0 0; }
.blokje { display: inline-block; width: 11px; height: 11px; border-radius: 2px; margin: 0 3px 0 10px; vertical-align: -1px; }
.blokje:first-child { margin-left: 0; }
@media (max-width: 760px) {
  .stap { grid-template-columns: 1fr; padding: 28px 0; }
  .om .tekst { order: 0; }
  figure { padding: 16px; }
  .staven { gap: 5px; }
  .paar small { font-size: var(--letter-klein); }
}
</style>
