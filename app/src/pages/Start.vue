<script setup lang="ts">
// Vandaag, de openbare startpagina: één zin over de financiële stand, de stand in
// vier tegels (lib/stand.ts), per domein de kern (DomeinKaarten.vue) en
// ingeklapt een lijst met alle pagina's. Vier tegels en niet meer: elke tegel is
// een link naar de pagina waar het cijfer vandaan komt.
import { computed, defineAsyncComponent, ref, watch } from 'vue';
import PaginaUitleg from '@/components/PaginaUitleg.vue';
import { useGemeente } from '@/stores/gemeente';
import {
  PAGINAS, SECTIES, beschikbaar, toonInMenu, zichtbareDomeinen, type Pagina,
} from '@/lib/paginas';
import { icoonVan, type IcoonNaam } from '@/lib/iconen';
import { laadFinData, laadRapportages, heeft, type Manifest } from '@/lib/findata';
import { vandaagAmsterdam } from '@/lib/datum';
import { cyclus, type Cyclus } from '@/lib/cyclus';
import { standTegels, type Tegel } from '@/lib/stand';
import { financienKern, financienZin } from '@/lib/kern';
import type { Structureel } from '@/lib/structureel';

const gemeente = useGemeente();

// ── De kop ───────────────────────────────────────────────────────────────────
// De datum in Nederlandse tijd, niet in die van de laptop.
const AMSTERDAM = 'Europe/Amsterdam';
const nu = new Date();
const datumTekst = (() => {
  const t = nu.toLocaleDateString('nl-NL', {
    timeZone: AMSTERDAM, weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
  });
  return t.charAt(0).toUpperCase() + t.slice(1);
})();
// ── De stand: zin en vier tegels ─────────────────────────────────────────────
const zin = ref('');
const tegels = ref<Tegel[]>([]);
const cyc = ref<Cyclus | null>(null);
watch(() => gemeente.actief, async (slug) => {
  zin.value = ''; tegels.value = []; cyc.value = null;
  if (!slug) return;
  try {
    const [d, rap] = await Promise.all([laadFinData(slug),
      laadRapportages(slug).catch(() => null)]);
    if (gemeente.actief !== slug) return;
    const b = d.fin.BASE_FIN;
    zin.value = financienZin(gemeente.huidige?.naam ?? d.manifest.naam, financienKern(b, String(new Date().getFullYear())));
    const c = cyclus(vandaagAmsterdam(), {
      pc: null,
      rekeningen: Object.keys(b?.jaarrekening ?? {}),
      begrotingen: Object.keys(b?.begroting ?? {}),
      rapportages: rap ? Object.fromEntries(Object.entries(rap).map(([j, r]) => [j, Object.keys(r)])) : null,
    });
    cyc.value = c.laatste ? c : null;
    const s = heeft(d.manifest, 'structureel')
      ? (d.fin.STRUCTUREEL as Structureel | undefined) ?? null : null;
    tegels.value = standTegels(cyc.value, s);
  } catch { /* geen cijfers: dan geen zin en geen tegels, de rest van de pagina staat */ }
}, { immediate: true });

/** Houdt een bedrag in lopende tekst bij elkaar: op een telefoon brak de regel
 *  anders tussen het euroteken en het getal. Alleen voor weergave. */
const bijeen = (t: string) => t.replace(/€ /g, '€\u00a0');

const DomeinKaarten = defineAsyncComponent(() => import('@/components/DomeinKaarten.vue'));

// ── De tegelwand ─────────────────────────────────────────────────────────────
// Zelfde manifest-laad als de kop; laadFinData deelt zijn cache, dus dit kost
// geen extra verkeer.
const manifest = ref<Manifest | null>(null);
watch(() => gemeente.actief, async (slug) => {
  manifest.value = null;
  if (!slug) return;
  try { manifest.value = (await laadFinData(slug)).manifest; }
  catch { manifest.value = null; }
}, { immediate: true });

const gedimd = (p: Pagina) => !beschikbaar(p.id, manifest.value);

interface Groep {
  domein: { naam: string; icoon: IcoonNaam; cluster: string } | null;
  /** Binnen Financiën: de groep uit FINANCIEN_GROEPEN, als kop. */
  kop?: string;
  paginas: Pagina[];
}
interface Sectie { naam: string; aantal: number; groepen: Groep[] }

const secties = computed<Sectie[]>(() => {
  const per = new Map<string, Pagina[]>();
  for (const p of PAGINAS) {
    if (p.id === 'start') continue;   // geen tegel naar de pagina zelf
    if (!toonInMenu(p, manifest.value)) continue;
    if (!per.has(p.sectie)) per.set(p.sectie, []);
    per.get(p.sectie)!.push(p);
  }
  const volgorde = SECTIES.map((s) => s.naam);
  return volgorde.filter((naam) => per.has(naam)).map((naam) => {
    const paginas = per.get(naam)!;
    // Binnen Domeinen één groep per domein, met de domeinnaam als tussenkop:
    // tweeëntwintig tegels zonder indeling is precies de muur die hier weg moest.
    // Binnen Financiën een groep per FINANCIEN_GROEPEN, met de groep als kop.
    const groepen: Groep[] = paginas.some((p) => p.domein)
      ? zichtbareDomeinen(paginas).map((d) => ({ domein: d, paginas: paginas.filter((p) => p.domein === d.naam) }))
      : paginas.some((p) => p.groep)
        ? [...new Set(paginas.map((p) => p.groep))].map((k) => ({ domein: null, kop: k, paginas: paginas.filter((p) => p.groep === k) }))
        : [{ domein: null, paginas }];
    return { naam, aantal: paginas.length, groepen };
  });
});

// Welke secties ingeklapt staan is een persoonlijke voorkeur die je maar één
// keer wilt zetten. Binnen "Alle pagina's" staat standaard alles open: wie de
// lijst openklapt, zoekt iets.
//
const dicht = ref<Set<string>>(new Set());
try {
  dicht.value = new Set(JSON.parse(localStorage.getItem('start-dicht') || '[]') as string[]);
} catch { /* onleesbare opslag: alles open */ }

function wissel(sectie: string, open: boolean) {
  if (open) dicht.value.delete(sectie);
  else dicht.value.add(sectie);
  try { localStorage.setItem('start-dicht', JSON.stringify([...dicht.value])); }
  catch { /* opslag vol of geblokkeerd: voorkeur geldt alleen deze sessie */ }
}

const aantalPaginas = computed(() => secties.value.reduce((n, s) => n + s.aantal, 0));
</script>

<template>
  <div>
    <h1 class="section-title">{{ gemeente.huidige?.naam ?? 'Begrotingsblik' }}</h1>
    <p class="section-sub">
      {{ datumTekst }}
    </p>

    <p v-if="zin" class="conclusie">{{ bijeen(zin) }}</p>

    <PaginaUitleg>
      Hier staat op één plek hoe de gemeente er financieel voor staat, uit openbare stukken. Bovenaan
      <strong>de stand in vier tegels</strong>: waar we staan in de P&amp;C-cyclus (afgeleid uit de datum en de
      jaren waarvan cijfers zijn verwerkt), of er structureel ruimte of een tekort is, waar de begroting elk
      jaar naast zit, en hoe de uitgaven zich verhouden tot wat het Rijk via het gemeentefonds verdeelt. De
      tegels zijn grijs; alleen een afwijking krijgt een <strong>woord in kleur</strong>. Elke tegel brengt je
      naar de pagina waar het cijfer vandaan komt. Daaronder een <strong>vraag om te bespreken</strong> bij het
      volgende P&amp;C-stuk, dan <strong>per domein</strong> de kern van elke pagina, en onderaan, ingeklapt,
      <strong>Alle pagina's</strong>. Een gedimde tegel betekent dat er voor de gekozen gemeente nog geen
      gegevens zijn verwerkt.
    </PaginaUitleg>

    <section v-if="tegels.length" class="stand" aria-labelledby="kop-stand">
      <h2 id="kop-stand" class="kop-sectie">De stand</h2>
      <div class="stand-tegels">
        <RouterLink v-for="t in tegels" :key="t.id" :to="t.naar" class="card stand-tegel">
          <span class="stand-titel">{{ t.titel }}</span>
          <span class="stand-waarde">{{ bijeen(t.waarde) }}</span>
          <span class="stand-sub">{{ bijeen(t.sub) }}</span>
          <span v-if="t.signaal" class="signaal">{{ t.signaal }}</span>
        </RouterLink>
      </div>
      <p v-if="cyc?.volgende && cyc.vraag" class="bespreek">
        <strong>Om te bespreken bij de {{ cyc.volgende.naam.charAt(0).toLowerCase() + cyc.volgende.naam.slice(1) }}:</strong>
        {{ cyc.vraag }}
      </p>
    </section>

    <DomeinKaarten v-if="gemeente.actief" :key="gemeente.actief" />

    <details class="alle">
      <summary class="alle-kop">
        <span class="pijl" aria-hidden="true"></span>
        <span class="alle-naam">Alle pagina's</span>
        <span class="sectie-aantal">{{ aantalPaginas }}</span>
      </summary>

      <details v-for="s in secties" :key="s.naam" class="sectie"
               :open="!dicht.has(s.naam)"
               @toggle="wissel(s.naam, ($event.target as HTMLDetailsElement).open)">
        <summary>
          <span class="pijl" aria-hidden="true"></span>
          <span class="sectie-naam">{{ s.naam }}</span>
          <span class="sectie-aantal">{{ s.aantal }}</span>
        </summary>
        <div v-for="(g, gi) in s.groepen" :key="g.domein?.naam ?? g.kop ?? '-'" class="groep">
          <!-- Het cluster (sociaal of fysiek domein) als kop boven het eerste
               domein ervan, net als in het mobiele menu. -->
          <p v-if="g.domein && (gi === 0 || s.groepen[gi - 1].domein?.cluster !== g.domein.cluster)" class="cluster">
            {{ g.domein.cluster }}
          </p>
          <p v-if="g.kop" class="cluster">{{ g.kop }}</p>
          <h3 v-if="g.domein" class="domein">
            <component :is="icoonVan(g.domein.icoon)" :size="14" :stroke-width="1.75" aria-hidden="true" />
            {{ g.domein.naam }}
          </h3>
          <div class="tegels">
            <RouterLink v-for="p in g.paginas" :key="p.id" class="card tegel"
                        :class="{ gedimd: gedimd(p) }" :to="{ name: p.id }">
              <component :is="icoonVan(p.icoon)" class="tegel-icoon" :size="22" :stroke-width="1.75" aria-hidden="true" />
              <div class="tegel-titel">{{ p.titel }}</div>
              <div v-if="gedimd(p)" class="tegel-sub">nog geen data voor deze gemeente</div>
            </RouterLink>
          </div>
        </div>
      </details>
    </details>
  </div>
</template>

<style scoped>
.conclusie { font-size: var(--letter-groot); line-height: var(--regel-ruim); max-width: 72ch; margin: 4px 0 16px; text-wrap: pretty; }
.kop-sectie { font-size: var(--letter-gewoon); font-weight: 600; text-transform: uppercase; letter-spacing: .06em; margin: 8px 0 10px; }

/* DE STAND
   Vier grijze tegels naast elkaar op een laptop, twee bij twee op een tablet,
   onder elkaar op een telefoon. Zelfde opbouw in elke tegel, zodat het oog na
   de eerste weet waar het moet kijken: vraag, antwoord, betekenis, signaal.
   Geen kleur op het antwoord zelf: alleen het signaalwoord kleurt, en dan
   oranje, want het is een reden om te vragen en geen oordeel. */
.stand { margin-bottom: 24px; }
.stand-tegels {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr));
  gap: 12px;
}
.stand-tegel {
  display: flex; flex-direction: column; gap: 4px; padding: 14px 16px;
  color: var(--text); text-decoration: none;
  transition: background-color .12s ease, border-color .12s ease;
}
.stand-tegel:hover { background: var(--hover); border-color: var(--border-sterk); }
.stand-titel { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .4px; color: var(--text-muted); }
.stand-waarde { font-size: var(--letter-kop); font-weight: 700; line-height: var(--regel-strak); font-variant-numeric: tabular-nums; text-wrap: balance; }
.stand-sub { font-size: var(--letter-gewoon); color: var(--text-muted); line-height: var(--regel-ruim); text-wrap: pretty; }
.signaal {
  align-self: flex-start; margin-top: 4px; padding: 2px 8px; border-radius: 999px;
  font-size: var(--letter-klein); font-weight: 600;
  color: var(--orange); background: color-mix(in srgb, var(--orange) 14%, transparent);
}
.bespreek { margin-top: 12px; font-size: var(--letter-gewoon); line-height: var(--regel-ruim); max-width: 80ch; text-wrap: pretty; }

.alle { margin-top: 8px; }
.alle-kop {
  display: flex; align-items: center; gap: 10px;
  padding: 12px 0; cursor: pointer; list-style: none;
  border-top: 1px solid var(--border);
}
.alle-kop::-webkit-details-marker { display: none; }
.alle-naam { font-size: var(--letter-groot); font-weight: 600; }
.alle-kop:hover .alle-naam { color: var(--accent-light); }
.alle[open] > .alle-kop > .pijl { transform: rotate(90deg); }

.sectie { margin-bottom: 6px; }
.sectie > summary {
  display: flex; align-items: center; gap: 10px;
  padding: 12px 0 10px; cursor: pointer; list-style: none;
  border-top: 1px solid var(--border);
}
.sectie:first-of-type > summary { border-top: 0; }
.sectie > summary::-webkit-details-marker { display: none; }
.sectie-naam { font-size: var(--letter-gewoon); font-weight: 600; text-transform: uppercase; letter-spacing: .06em; }
.sectie-aantal { font-size: var(--letter-klein); color: var(--text-muted); }
.pijl {
  width: 0; height: 0; flex: none;
  border-left: 5px solid var(--text-muted);
  border-top: 4px solid transparent;
  border-bottom: 4px solid transparent;
  transition: transform .15s ease;
}
.sectie[open] > summary > .pijl { transform: rotate(90deg); }
.sectie > summary:hover .sectie-naam { color: var(--accent-light); }

.domein {
  display: flex; align-items: center; gap: 6px;
  font-size: var(--letter-klein); font-weight: 600; color: var(--text-muted);
  margin: 4px 0 8px;
}
.groep + .groep .domein { margin-top: 6px; }
.cluster {
  font-size: var(--letter-klein); font-weight: 600; letter-spacing: .06em; text-transform: uppercase;
  color: var(--text-muted); margin: 14px 0 4px;
}
.groep:first-child .cluster { margin-top: 2px; }

.tegels {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 12px;
  padding-bottom: 16px;
}
.tegel {
  text-decoration: none; color: var(--text); display: block; padding: 14px;
  transition: background-color .12s ease, border-color .12s ease;
}
/* Het hele vlak licht op en het icoon kleurt mee, in plaats van alleen een
   randkleur die je nauwelijks ziet. */
.tegel:hover { background: var(--hover); border-color: var(--border-sterk); }
/* Het icoon is gedempt in rust — rustiger dan de titel ernaast — en wordt bij
   hover pas even luid. Eerder stond hier de blauwe merkkleur, waardoor twintig
   tegels naast elkaar vooral blauw waren. */
.tegel-icoon { margin-bottom: 8px; color: var(--text-muted); transition: color .12s ease; }
.tegel:hover .tegel-icoon { color: var(--text); }
.tegel-titel { font-weight: 600; font-size: var(--letter-gewoon); }
.tegel-sub { font-size: var(--letter-klein); color: var(--text-muted); margin-top: 4px; }
/* Gedimd = geen data voor deze gemeente — zelfde betekenis als
   het gedimde menu-item in de kop. De tegel blijft klikbaar: de pagina zelf
   legt uit wat er ontbreekt en hoe het erin komt. */
.tegel.gedimd { background: none; border-style: dashed; }
.tegel.gedimd .tegel-titel { color: var(--text-muted); }
.tegel.gedimd .tegel-icoon { opacity: .55; }
.tegel.gedimd:hover { background: var(--hover); }
.tegel.gedimd:hover .tegel-titel, .tegel.gedimd:hover .tegel-sub { color: var(--text); }

/* Op een telefoon twee tegels naast elkaar in plaats van één per rij: de wand
   was daar bijna zesduizend pixels hoog, en een tegel is een naam met een icoon. */
@media (max-width: 480px) {
  .tegels { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .tegel { padding: 12px; }
}
</style>
