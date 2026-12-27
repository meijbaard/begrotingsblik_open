<script setup lang="ts">
// De kaart van het landelijk gebied, als één onderdeel voor drie pagina's:
// Gebiedskaart (landbouw voorop), Kansrijke gebieden (de opgaven) en Natuurdoelen
// (natuur voorop). Welke lagen aan staan, kiest de pagina; de rest kan de
// lezer zelf aanzetten.
//
// Lagen
//   landbouw  percelen (BRP), bestemmingen en bouwvlakken (WMS PDOK, live),
//             landbouwbedrijven per buurt (CBS)
//   natuur    huidig natuurbeheer en ambitie (Natuurbeheerplan 2027),
//             leefgebieden dooradering, zoekgebied bos, Natura 2000
//   uplg      alle UPLG-kaarten die rond de gemeente voorkomen
//   kans      de vier gebiedstypen uit de brief van Van Essen, en waar ze over
//             elkaar liggen; deze lagen zijn er voor elke gemeente
//
// DE GRENS
//   Klikken geeft wat er op díe plek ligt en welke doelen daar gelden voor dat
//   soort grond. Nooit wie de grond gebruikt of welk bedrijf iets moet: die
//   koppeling bestaat in de data niet, en hoort op een dashboard met brede
//   toegang ook niet te ontstaan. Zie de kop van pages/Landbouwkaart.vue.
//
// Opbouw en opruiming van Leaflet zoals in Stikstof.vue: eerst de waarnemer en
// de klok, dan de kaart, en de variabele op null.
import { laadProvincieBestand, laadProvincieProfiel, type ProvincieProfiel } from '@/lib/provincie';
import { ref, computed, watch, onBeforeUnmount } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import {
  laadStikstof, puntInGeometrie,
  type PercelenData, type DoelenData, type Doel, type BeleidItem,
  type UplgData, type UplgLaag, type NatuurData, type Bron, type Bronnen, type KansgebiedenData, type KansType,
} from '@/lib/stikstof';

const props = withDefaults(defineProps<{
  /** Lagen die bij het openen aan staan. */
  standaard?: string[];
  /** Volgorde van de lagengroepen in de kiezer. */
  volgorde?: Array<'kans' | 'landbouw' | 'natuur' | 'uplg'>;
  hoogte?: number;
  /** Voor een afdruk: geen hectares van de hele gemeente in de legenda en geen klikuitleg. */
  compact?: boolean;
}>(), {
  standaard: () => ['percelen', 'natura'],
  volgorde: () => ['landbouw', 'natuur', 'uplg', 'kans'],
  hoogte: 520,
});

const gemeente = useGemeente();
const samenvatting = ref<PercelenData | null>(null);
const percelen = ref<GeoJSON.FeatureCollection | null>(null);
const natura = ref<GeoJSON.FeatureCollection | null>(null);
const doelen = ref<DoelenData | null>(null);
const uplg = ref<UplgData | null>(null);
const uplgGeo = ref<GeoJSON.FeatureCollection | null>(null);
const natuur = ref<NatuurData | null>(null);
const natuurGeo = ref<GeoJSON.FeatureCollection | null>(null);
const geladen = ref(false);
const bronnen = ref<Bron[]>([]);
const kans = ref<KansgebiedenData | null>(null);
const kansGeo = ref<GeoJSON.FeatureCollection | null>(null);
const burenBezig = ref(false);

const toon = ref<Record<string, boolean>>({});
const keuze = ref<{
  lon: number; lat: number;
  perceel: { categorie: string; gewas: string; ha: number } | null;
  kans: { naam: string; type: KansType }[]; uplg: string[]; huidig: string | null; ambitie: string | null; leefgebieden: string[]; deelgebied: string;
} | null>(null);

// ── Tokens en labels ──────────────────────────────────────────────────────
const CATEGORIE_TOKEN: Record<string, string> = {
  Grasland: '--serie-3', Bouwland: '--serie-4', Natuurterrein: '--serie-6',
  Braakland: '--serie-7', Landschapselement: '--serie-1', Overige: '--border',
};
const UPLG_TOKEN: Record<string, string> = {
  nnn: '--serie-6', groene_contour: '--serie-7', essentieel: '--serie-5', essentieel_schadeloos: '--serie-5',
  kansen_vhr: '--serie-4', verdroging: '--serie-8', weidevogel: '--serie-4',
  stikstofreductiezone: '--red', stikstofexclusie: '--red', n2000_gevoelig: '--serie-6', n2000_overig: '--serie-6',
  krw_beken: '--serie-1', toestroom: '--serie-1', waterberging: '--serie-1', grondwaterbescherming: '--serie-2',
  landschap: '--text-muted', deelgebied: '--text',
};
const KANS_TOKEN: Record<KansType, string> = {
  natura2000: '--serie-6', beekdal: '--serie-1', grondwater: '--serie-7', veenweide: '--serie-4',
};
const NATUUR_LAGEN = [
  { sleutel: 'natuur_huidig', laag: 'huidig', label: 'Huidig natuurbeheer (beheertypen)', token: '--serie-6' },
  { sleutel: 'natuur_ambitie', laag: 'ambitie', label: 'Ambitie: het natuurdoel per plek', token: '--serie-5' },
  { sleutel: 'natuur_leefgebied', laag: 'leefgebied', label: 'Leefgebied agrarisch natuurbeheer', token: '--serie-4' },
  { sleutel: 'natuur_zoekgebied_bos', laag: 'zoekgebied_bos', label: 'Zoekgebied nieuw bos', token: '--serie-3' },
];
const STATUS_LABEL: Record<BeleidItem['status'], string> = {
  vastgesteld: 'Vastgesteld', voorgenomen: 'Voorgenomen', in_onderhandeling: 'In onderhandeling', vervallen: 'Vervallen',
};
const STATUS_KLASSE: Record<BeleidItem['status'], string> = {
  vastgesteld: 'badge-green', voorgenomen: 'badge-orange', in_onderhandeling: 'badge-rood', vervallen: 'badge-grijs',
};
// Het provinciale spoor heet naar het programma van de eigen provincie (prog, verderop).
const spoorLabel = (s: BeleidItem['spoor']) => ({ rijk: 'Rijk', provincie: prog.value, europa: 'Europa', rechter: 'Rechter' })[s];
const NIVEAU_LABEL: Record<Doel['niveau'], string> = { sector: 'voor de hele sector', bedrijf: 'per bedrijf', gebied: 'per gebied' };

const getal = (v: number, cijfers = 0) =>
  v.toLocaleString('nl-NL', { minimumFractionDigits: cijfers, maximumFractionDigits: cijfers });
const kleurVan = (naam: string) => getComputedStyle(document.documentElement).getPropertyValue(naam).trim();
// Leaflet zet tooltiptekst als HTML neer: altijd escapen.
const esc = (v: unknown) => String(v ?? '').replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!));
const beheerNaam = (code: string | null) => {
  if (!code) return '';
  const n = natuur.value?.beheertypen.find((b) => b.code === code)?.naam;
  return n ? `${code} ${n}` : `${code} (geen omschrijving in de bron)`;
};
const uplgLabel = (s: string) => uplg.value?.lagen.find((l) => l.laag === s)?.label ?? s;
const typen = (d: Doel) => d.bedrijven.map((t) => doelen.value?.bedrijfstypen[t] ?? t).join(', ');

// ── Bronnen ───────────────────────────────────────────────────────────────
// Elke laag op de kaart wijst naar een sleutel in bronnen.json, zodat onder
// de kaart staat waar wat je ziet vandaan komt, met peil- en ophaaldatum.
// De WMS-laag wordt live opgehaald; daar is de ophaaldatum 'nu'.
const LAAG_BRON: Record<string, string> = {
  percelen: 'brp_gewaspercelen', bestemmingen: 'ruimtelijke_plannen', buurten: 'cbs_kwb',
  natura: 'pdok_n2000', buren: 'brp_gewaspercelen', gestapeld: 'kansgebieden_analyse',
  kans_natura2000: 'kansgebieden_analyse', kans_beekdal: 'kansgebieden_analyse',
  kans_grondwater: 'kansgebieden_analyse', kans_veenweide: 'kansgebieden_analyse',
  natuur_huidig: 'natuurbeheerplan', natuur_ambitie: 'natuurbeheerplan',
  natuur_leefgebied: 'natuurbeheerplan', natuur_zoekgebied_bos: 'natuurbeheerplan',
};
// De provinciale kaarten en het natuurbeheerplan noemen hun eigen bron
// (metadata.bron_sleutel): Utrecht het UPLG, Zuid-Holland het ZH-PLG.
const uplgBron = () => uplg.value?.metadata.bron_sleutel ?? 'uplg_kaarten';
const natuurBron = () => natuur.value?.metadata.bron_sleutel ?? 'natuurbeheerplan';
const bronVoorLaag = (sleutel: string) => (sleutel.startsWith('uplg_') ? uplgBron()
  : LAAG_BRON[sleutel] === 'natuurbeheerplan' ? natuurBron() : LAAG_BRON[sleutel]);
const datumNL = (d?: string) => (d ? new Date(d).toLocaleDateString('nl-NL') : '');
/** Per bron: welke aangezette lagen eruit komen, en wanneer opgehaald. */
const actieveBronnen = computed(() => {
  const per = new Map<string, { bron: Bron | null; sleutel: string; lagen: string[]; peil: string }>();
  for (const g of groepen.value) for (const o of g.opties) {
    if (!toon.value[o.sleutel]) continue;
    const sleutel = bronVoorLaag(o.sleutel); if (!sleutel) continue;
    const rij = per.get(sleutel) ?? { bron: bronnen.value.find((b) => b.sleutel === sleutel) ?? null, sleutel, lagen: [], peil: '' };
    rij.lagen.push(o.label);
    rij.peil = peilVan(sleutel);
    per.set(sleutel, rij);
  }
  return [...per.values()];
});
function peilVan(sleutel: string): string {
  if (sleutel === 'brp_gewaspercelen' && samenvatting.value)
    return `peiljaar ${samenvatting.value.metadata.peiljaar_brp}, opgehaald ${datumNL(samenvatting.value.metadata.gegenereerd_op)}`;
  if (sleutel === 'cbs_kwb' && samenvatting.value)
    return `${samenvatting.value.metadata.peiljaar_buurten}, opgehaald ${datumNL(samenvatting.value.metadata.gegenereerd_op)}`;
  if (sleutel === uplgBron() && uplg.value) return `opgehaald ${datumNL(uplg.value.metadata.gegenereerd_op)}`;
  if (sleutel === natuurBron() && natuur.value) return `opgehaald ${datumNL(natuur.value.metadata.gegenereerd_op)}`;
  if (sleutel === 'ruimtelijke_plannen') return 'live opgehaald bij het bekijken';
  if (sleutel === 'kansgebieden_analyse' && kans.value) return `berekend ${datumNL(kans.value.metadata.gegenereerd_op)}`;
  return '';
}
const bronNaam = (sleutel: string) => bronnen.value.find((b) => b.sleutel === sleutel)?.naam ?? sleutel;

// ── Kiezer ────────────────────────────────────────────────────────────────
const GROEP_NAAM: Record<UplgLaag['groep'], string> = { natuur: 'natuur', water: 'water', stikstof: 'stikstof', gebied: 'gebiedsindeling' };
const uplgGroep = (g: UplgLaag['groep']) => `${prog.value} — ${GROEP_NAAM[g]}`;
type Optie = { sleutel: string; label: string; token?: string; rand?: boolean; uitleg?: string };
const groepen = computed(() => {
  const uit: Array<{ kop: string; opties: Optie[] }> = [];
  for (const g of props.volgorde) {
    if (g === 'kans' && kans.value) {
      const opties: Optie[] = (Object.entries(kans.value.methode.typen) as [KansType, string][])
        .filter(([t]) => kans.value!.gebieden.some((x) => x.type === t))
        .map(([t, label]) => ({ sleutel: `kans_${t}`, label, token: KANS_TOKEN[t] }));
      if (kans.value.gestapeld_ha > 0) opties.push({ sleutel: 'gestapeld', label: 'Meer dan één opgave', token: '--serie-8',
        uitleg: 'Landbouwgrond die in meer dan één van de vier gebiedstypen ligt' });
      if (opties.length) uit.push({ kop: 'Kansrijke gebieden', opties });
    }
    if (g === 'landbouw' && percelen.value) {
      uit.push({ kop: 'Landbouw', opties: [
        { sleutel: 'percelen', label: 'Percelen naar soort grond', token: '--serie-3' },
        { sleutel: 'bestemmingen', label: 'Bestemmingen en agrarische bouwvlakken', uitleg: 'Live van PDOK, zichtbaar vanaf 1:50.000' },
        { sleutel: 'buurten', label: 'Landbouwbedrijven per buurt', token: '--serie-2' },
        ...(buurNamen.value ? [{ sleutel: 'buren', label: `Percelen buurgemeenten (${buurNamen.value})`, token: '--serie-3' }] : []),
      ] });
    }
    if (g === 'natuur') {
      const opties: Optie[] = NATUUR_LAGEN
        .filter((n) => natuurGeo.value?.features.some((f) => (f.properties as any)?.laag === n.laag))
        .map((n) => ({ sleutel: n.sleutel, label: n.label, token: n.token }));
      if (natura.value) opties.push({ sleutel: 'natura', label: 'Natura 2000-grens', token: '--serie-6', rand: true });
      if (opties.length) uit.push({ kop: 'Natuur', opties });
    }
    if (g === 'uplg') {
      for (const groep of ['natuur', 'water', 'stikstof', 'gebied'] as const) {
        const opties = (uplg.value?.lagen ?? []).filter((l) => l.groep === groep && l.features > 0)
          .map((l) => ({ sleutel: `uplg_${l.laag}`, label: l.label, token: UPLG_TOKEN[l.laag], rand: groep === 'gebied', uitleg: l.uitleg }));
        if (opties.length) uit.push({ kop: uplgGroep(groep), opties });
      }
    }
  }
  return uit;
});

const buurNamen = computed(() => (kans.value?.regio ?? []).filter((g) => g.slug !== gemeente.actief).map((g) => g.naam).join(', '));

// ── Klik: wat ligt hier ───────────────────────────────────────────────────
function opPunt(lon: number, lat: number) {
  const perceelF = (percelen.value?.features ?? []).find((f) => puntInGeometrie(lon, lat, f.geometry as any));
  const uplgHits = new Set<string>(); let deelgebied = '';
  for (const f of uplgGeo.value?.features ?? []) {
    const p = f.properties as any;
    if (!puntInGeometrie(lon, lat, f.geometry as any)) continue;
    uplgHits.add(p.laag);
    if (p.laag === 'deelgebied' && p.onderverdeling) deelgebied = p.onderverdeling;
  }
  let huidig: string | null = null; let ambitie: string | null = null; const leef = new Set<string>();
  for (const f of natuurGeo.value?.features ?? []) {
    const p = f.properties as any;
    if (!puntInGeometrie(lon, lat, f.geometry as any)) continue;
    if (p.laag === 'huidig' && !huidig) huidig = p.code;
    if (p.laag === 'ambitie' && !ambitie) ambitie = p.code;
    if (p.laag === 'leefgebied' && p.code) leef.add(p.code);
  }
  const pp = perceelF?.properties as any;
  keuze.value = {
    lon, lat, perceel: pp ? { categorie: pp.categorie, gewas: pp.gewas, ha: pp.ha } : null,
    kans: (kansGeo.value?.features ?? []).map((f) => ({ p: f.properties as any, g: f.geometry as any }))
      .filter((f) => f.p.laag === 'kansgebied' && puntInGeometrie(lon, lat, f.g)).map((f) => ({ naam: f.p.naam, type: f.p.type })),
    uplg: [...uplgHits], huidig, ambitie, leefgebieden: [...leef], deelgebied,
  };
}
const keuzeUplg = computed(() => (keuze.value?.uplg ?? [])
  .map((s) => uplg.value?.lagen.find((l) => l.laag === s))
  .filter((l): l is UplgLaag => !!l && l.groep !== 'gebied'));
/** Doelen op deze plek: de soort grond van het perceel (of natuurterrein
 *  als er natuurbeheer ligt), en een kaartlaag alleen als het punt erin ligt. */
const keuzeDoelen = computed(() => {
  const k = keuze.value; if (!k) return [];
  const grond = k.perceel?.categorie ?? (k.huidig ? 'Natuurterrein' : null);
  if (!grond) return [];
  const orde = ['vastgesteld', 'voorgenomen', 'in_onderhandeling', 'vervallen'];
  return (doelen.value?.doelen ?? [])
    .filter((d) => d.grond.includes(grond) && (!d.kaartlaag || k.uplg.includes(d.kaartlaag)))
    .sort((a, b) => orde.indexOf(a.status) - orde.indexOf(b.status));
});

// ── Kaart ─────────────────────────────────────────────────────────────────
const kaartEl = ref<HTMLElement>();
/* eslint-disable @typescript-eslint/no-explicit-any */
let kaart: any = null;
let waarnemer: ResizeObserver | null = null;
let hermeetKlok: ReturnType<typeof setTimeout> | undefined;
const lagen: Record<string, any> = {};
const gebiedLagen: Record<string, any> = {};
const zoom = ref(0);

function ruimKaartOp() {
  clearTimeout(hermeetKlok);
  waarnemer?.disconnect();
  waarnemer = null;
  kaart?.remove();
  kaart = null;
  for (const k of Object.keys(lagen)) delete lagen[k];
  for (const k of Object.keys(gebiedLagen)) delete gebiedLagen[k];
}

async function laadLeaflet(): Promise<any> {
  const w = window as any;
  if (w.L) return w.L;
  if (!document.querySelector('link[href*="leaflet.css"]')) {
    const css = document.createElement('link');
    css.rel = 'stylesheet'; css.href = '/vendor/leaflet/leaflet.css';
    document.head.appendChild(css);
  }
  await new Promise<void>((klaar, faal) => {
    const s = document.createElement('script');
    s.src = '/vendor/leaflet/leaflet.js';
    s.onload = () => klaar();
    s.onerror = () => faal(new Error('Leaflet niet gevonden'));
    document.head.appendChild(s);
  });
  return w.L;
}

function vlakLaag(L: any, feats: any[], token: string, opties: { rand?: boolean; dekking?: number; tooltip: (p: any) => string }) {
  const kleur = kleurVan(token);
  return L.geoJSON({ type: 'FeatureCollection', features: feats } as any, {
    style: () => ({ color: kleur, weight: opties.rand ? 2 : 1.1, fillColor: kleur,
      fillOpacity: opties.rand ? 0 : (opties.dekking ?? 0.28), dashArray: opties.rand ? '8 5' : undefined }),
    onEachFeature: (f: any, lay: any) => lay.bindTooltip(opties.tooltip(f.properties ?? {}), { sticky: true }),
  });
}

function maakLagen(L: any) {
  if (percelen.value) {
    lagen.percelen = L.geoJSON(percelen.value, {
      style: (f: any) => {
        const k = kleurVan(CATEGORIE_TOKEN[f.properties.categorie] ?? '--border');
        return { color: k, weight: 0.6, fillColor: k, fillOpacity: 0.45 };
      },
      onEachFeature: (f: any, l: any) => l.bindTooltip(
        `${esc(f.properties.gewas ?? f.properties.categorie)} · ${getal(f.properties.ha, 1)} ha`, { sticky: true }),
    });
  }
  lagen.bestemmingen = L.tileLayer.wms('https://service.pdok.nl/kadaster/ruimtelijke-plannen/wms/v1_0', {
    layers: 'enkelbestemming,bouwvlak', format: 'image/png', transparent: true, version: '1.3.0',
    opacity: 0.7, attribution: 'Bestemmingen: Kadaster/Ruimtelijke plannen',
  });
  if (samenvatting.value) {
    // Kleur naar AANTAL bedrijven, niet naar dichtheid: CBS rondt af op
    // vijftallen, en een kleine buurt met "5" leek als dichtheid de
    // agrarische kern van de gemeente.
    const max = Math.max(1, ...samenvatting.value.buurten.features.map((f) => f.properties.bedrijven_landbouw ?? 0));
    lagen.buurten = L.geoJSON(samenvatting.value.buurten as any, {
      style: (f: any) => {
        const v = f.properties.bedrijven_landbouw;
        return { color: kleurVan('--text-muted'), weight: 1, dashArray: '3 3', fillColor: kleurVan('--serie-2'),
          fillOpacity: v == null ? 0 : 0.08 + 0.5 * (v / max) };
      },
      onEachFeature: (f: any, l: any) => {
        const p = f.properties;
        l.bindTooltip(p.bedrijven_landbouw == null ? `${esc(p.buurtnaam)}: geen cijfer`
          : `${esc(p.buurtnaam)}: ${esc(p.bedrijven_landbouw)} landbouwbedrijven (CBS, afgerond op vijftallen)`, { sticky: true });
      },
    });
  }
  for (const n of NATUUR_LAGEN) {
    const feats = (natuurGeo.value?.features ?? []).filter((f) => (f.properties as any)?.laag === n.laag);
    if (!feats.length) continue;
    lagen[n.sleutel] = vlakLaag(L, feats, n.token, {
      dekking: n.laag === 'leefgebied' ? 0.1 : 0.35,
      tooltip: (p) => n.laag === 'leefgebied' ? `Leefgebied: ${esc(p.code)}`
        : n.laag === 'zoekgebied_bos' ? 'Zoekgebied nieuw bos'
        : `${n.laag === 'ambitie' ? 'Ambitie' : 'Nu'}: ${esc(beheerNaam(p.code))}`,
    });
  }
  for (const l of uplg.value?.lagen ?? []) {
    const feats = (uplgGeo.value?.features ?? []).filter((f) => (f.properties as any)?.laag === l.laag);
    if (!feats.length) continue;
    lagen[`uplg_${l.laag}`] = vlakLaag(L, feats, UPLG_TOKEN[l.laag] ?? '--text-muted', {
      rand: l.groep === 'gebied' || l.laag === 'toestroom', dekking: l.laag === 'nnn' ? 0.14 : 0.28,
      tooltip: (p) => esc(l.label) + (p.onderverdeling ? ` — ${esc(p.onderverdeling)}` : ''),
    });
  }
  for (const t of Object.keys(KANS_TOKEN) as KansType[]) {
    const feats = (kansGeo.value?.features ?? []).filter((f) => (f.properties as any)?.laag === 'kansgebied' && (f.properties as any).type === t);
    if (!feats.length) continue;
    const kleur = kleurVan(KANS_TOKEN[t]);
    lagen[`kans_${t}`] = L.geoJSON({ type: 'FeatureCollection', features: feats } as any, {
      style: () => ({ color: kleur, weight: 1.4, fillColor: kleur, fillOpacity: 0.22 }),
      onEachFeature: (f: any, lay: any) => {
        gebiedLagen[f.properties.id] = lay;
        lay.bindTooltip(`${esc(kans.value?.methode.typen[t] ?? '')}: ${esc(f.properties.naam)}`, { sticky: true });
      },
    });
  }
  const dubbel = (kansGeo.value?.features ?? []).filter((f) => (f.properties as any)?.laag === 'gestapeld');
  if (dubbel.length) {
    const kleur = kleurVan('--serie-8');
    lagen.gestapeld = L.geoJSON({ type: 'FeatureCollection', features: dubbel } as any, {
      // Niet klikbaar en zonder tooltip: het gebied eronder zegt welke opgaven het zijn.
      style: () => ({ stroke: false, fillColor: kleur, fillOpacity: 0.55, interactive: false }),
    });
  }
  if (natura.value) {
    lagen.natura = vlakLaag(L, natura.value.features, '--serie-6', { rand: true, tooltip: (p) => `Natura 2000: ${esc(p.naam)}` });
  }
}

/** Tekenvolgorde: plankaart en grote vlakken onder, percelen en grenzen boven. */
function volgordeSleutels(): string[] {
  const uplgS = (uplg.value?.lagen ?? []).map((l) => `uplg_${l.laag}`);
  return ['bestemmingen', 'buurten', 'kans_veenweide', 'kans_grondwater', 'kans_natura2000', 'kans_beekdal', 'buren', 'natuur_leefgebied', 'natuur_zoekgebied_bos', ...uplgS,
    'natuur_huidig', 'natuur_ambitie', 'percelen', 'gestapeld', 'natura'];
}

function zetLagen() {
  if (!kaart) return;
  for (const naam of volgordeSleutels()) {
    const laag = lagen[naam];
    if (!laag) continue;
    if (toon.value[naam]) { if (!kaart.hasLayer(laag)) laag.addTo(kaart); }
    else if (kaart.hasLayer(laag)) laag.remove();
  }
  // Wat later wordt aangezet, komt bovenop; de klikbare lagen er weer boven.
  for (const naam of ['percelen', 'gestapeld', 'natura']) if (toon.value[naam]) lagen[naam]?.bringToFront?.();
}

async function startKaart() {
  if (kaart || !kaartEl.value) return;
  const L = await laadLeaflet();
  if (!kaartEl.value) return;
  kaart = L.map(kaartEl.value, { scrollWheelZoom: false });
  L.tileLayer('https://service.pdok.nl/brt/achtergrondkaart/wmts/v2_0/grijs/EPSG:3857/{z}/{x}/{y}.png', {
    // Programma en provincie uit het provincieprofiel (geladen in laad()).
    attribution: `Kaart: PDOK${percelen.value ? ' · Percelen: RVO/BRP · Buurten: CBS' : ''}${profiel.value
      ? ` · ${esc(profiel.value.programma.afk)} en natuurbeheerplan: provincie ${esc(profiel.value.provincie)}` : ''}`, maxZoom: 19,
  }).addTo(kaart);
  maakLagen(L);
  const omtrek = (kansGeo.value?.features ?? []).filter((f) => (f.properties as any)?.laag === 'gemeente');
  const grens = omtrek.length ? L.geoJSON({ type: 'FeatureCollection', features: omtrek } as any, {
    // Vast donker: de achtergrondkaart is ook in het donkere thema licht.
    style: () => ({ color: '#1f2933', weight: 1.5, fill: false, interactive: false }),
  }).addTo(kaart) : null;
  zetLagen();
  const passend = () => {
    const b = (grens ?? lagen.percelen ?? lagen.buurten ?? lagen.natuur_ambitie)?.getBounds?.();
    if (b?.isValid()) kaart.fitBounds(b);
  };
  passend();
  zoom.value = kaart.getZoom();
  kaart.on('zoomend', () => { zoom.value = kaart.getZoom(); });
  kaart.on('click', (e: any) => opPunt(e.latlng.lng, e.latlng.lat));
  hermeetKlok = setTimeout(() => { if (!kaart) return; kaart.invalidateSize(); passend(); }, 400);
  waarnemer = new ResizeObserver(() => kaart?.invalidateSize());
  waarnemer.observe(kaartEl.value);
}

// De percelen van de buren zijn samen ruim een megabyte: pas ophalen als
// iemand de laag aanzet.
async function laadBuren() {
  if (lagen.buren || burenBezig.value || !kaart) return;
  burenBezig.value = true;
  const L = (window as any).L;
  const slugs = (kans.value?.regio ?? []).filter((g) => g.slug !== gemeente.actief).map((g) => g.slug);
  const sets = await Promise.all(slugs.map((s) =>
    laadStikstof<GeoJSON.FeatureCollection>(`percelen/${s}.geojson`).catch(() => null)));
  const feats = sets.flatMap((s) => s?.features ?? []);
  if (feats.length && kaart) {
    lagen.buren = L.geoJSON({ type: 'FeatureCollection', features: feats } as any, {
      style: (f: any) => {
        const k = kleurVan(CATEGORIE_TOKEN[f.properties.categorie] ?? '--border');
        return { color: k, weight: 0.5, fillColor: k, fillOpacity: 0.25 };
      },
      onEachFeature: (f: any, l: any) => l.bindTooltip(
        `${esc(f.properties.gewas ?? f.properties.categorie)} · ${getal(f.properties.ha, 1)} ha`, { sticky: true }),
    });
  }
  burenBezig.value = false;
  zetLagen();
}

watch(toon, () => { if (toon.value.buren) laadBuren(); zetLagen(); }, { deep: true });

/** Zet een laag aan en zoom erop in; voor 'toon op de kaart' vanaf de pagina. */
function toonLaag(sleutel: string) {
  toon.value[sleutel] = true;
  const b = lagen[sleutel]?.getBounds?.();
  if (kaart && b?.isValid()) kaart.fitBounds(b, { maxZoom: 14 });
  kaartEl.value?.scrollIntoView({ behavior: 'smooth', block: 'center' });
}
/** Zoom in op één kansrijk gebied. */
let laatsteGebied = '';
function toonGebied(id: string) {
  laatsteGebied = id;
  const type = kans.value?.gebieden.find((g) => g.id === id)?.type;
  if (type) toon.value[`kans_${type}`] = true;
  requestAnimationFrame(() => {
    const b = gebiedLagen[id]?.getBounds?.();
    if (kaart && b?.isValid()) kaart.fitBounds(b, { maxZoom: 15, padding: [30, 30] });
  });
  kaartEl.value?.scrollIntoView({ behavior: 'smooth', block: 'center' });
}
defineExpose({ toonLaag, toonGebied });

// Het programma van de eigen provincie, voor de koppen in het paneel.
const profiel = ref<ProvincieProfiel | null>(null);
const prog = computed(() => profiel.value?.programma.afk ?? 'het provinciale programma');
async function laad() {
  const naam = gemeente.huidige?.naam;
  if (!naam) return;
  ruimKaartOp();
  keuze.value = null; geladen.value = false;
  const slug = gemeente.actief;
  profiel.value = await laadProvincieProfiel(naam);
  // Elke laag is optioneel: wat ontbreekt, valt alleen uit de kiezer.
  // Een gemeente zonder verwerkte jaarstukken heeft alleen de landelijke lagen.
  const eigen = <T>(pad: string): Promise<T | null> => (gemeente.landelijk ? Promise.resolve(null) : laadStikstof<T>(pad).catch(() => null));
  const [s, p, d, n, u, ug, nt, ntg, br, kg, kgg] = await Promise.all([
    eigen<PercelenData>(`percelen/${slug}.json`),
    eigen<GeoJSON.FeatureCollection>(`percelen/${slug}.geojson`),
    // Provinciaal: zonder doelen voor deze provincie geen doelen (niet die van Utrecht).
    laadProvincieBestand(naam, 'doelen', (f) => laadStikstof<DoelenData>(f)),
    eigen<GeoJSON.FeatureCollection>('gebieden.geojson'),
    eigen<UplgData>(`uplg/${slug}.json`),
    eigen<GeoJSON.FeatureCollection>(`uplg/${slug}.geojson`),
    eigen<NatuurData>(`natuur/${slug}.json`),
    eigen<GeoJSON.FeatureCollection>(`natuur/${slug}.geojson`),
    laadStikstof<Bronnen>('bronnen.json').catch(() => null),
    laadStikstof<KansgebiedenData>(`kansgebieden/${slug}.json`).catch(() => null),
    laadStikstof<GeoJSON.FeatureCollection>(`kansgebieden/${slug}.geojson`).catch(() => null),
  ]);
  kans.value = kg; kansGeo.value = kgg;
  bronnen.value = br?.bronnen ?? [];
  samenvatting.value = s; percelen.value = p; doelen.value = d; natura.value = n;
  uplg.value = u; uplgGeo.value = ug; natuur.value = nt; natuurGeo.value = ntg;
  toon.value = Object.fromEntries(props.standaard.map((k) => [k, true]));
  geladen.value = true;
  requestAnimationFrame(startKaart);
}
watch(() => gemeente.huidige?.naam, laad, { immediate: true });
// Bij afdrukken krijgt de kaart een andere breedte; Leaflet moet dat horen
// vóór de printer het beeld pakt, anders blijft een strook leeg.
const voorPrint = () => {
  kaart?.invalidateSize();
  const b = laatsteGebied ? gebiedLagen[laatsteGebied]?.getBounds?.() : null;
  if (kaart && b?.isValid()) kaart.fitBounds(b, { maxZoom: 15, padding: [30, 30], animate: false });
};
window.addEventListener('beforeprint', voorPrint);
onBeforeUnmount(() => { window.removeEventListener('beforeprint', voorPrint); ruimKaartOp(); });

const leeg = computed(() => geladen.value && !kansGeo.value && !percelen.value && !uplgGeo.value && !natuurGeo.value);
</script>

<template>
  <div class="gebiedkaart">
    <p v-if="leeg" class="leeg">
      Voor deze gemeente zijn nog geen kaartlagen opgehaald.
    </p>
    <template v-else>
      <div class="kiezer">
        <fieldset v-for="g in groepen" :key="g.kop" class="lagen">
          <legend class="lagen-kop">{{ g.kop }}</legend>
          <label v-for="o in g.opties" :key="o.sleutel" :title="o.uitleg">
            <input v-model="toon[o.sleutel]" type="checkbox">
            <span v-if="o.token" class="vlakje" :style="{ borderColor: `var(${o.token})`,
              background: o.rand ? 'transparent' : `color-mix(in srgb, var(${o.token}) 35%, transparent)` }"></span>
            {{ o.label }}
          </label>
        </fieldset>
      </div>
      <p v-if="toon.bestemmingen && zoom && zoom < 13" class="hint" role="status">
        Zoom verder in: PDOK toont de bestemmingen en bouwvlakken pas vanaf schaal 1:50.000.
      </p>

      <div class="kaart-en-paneel">
        <div ref="kaartEl" class="kaart" :style="{ height: `${hoogte}px` }" role="img"
             :aria-label="`Kaart van het landelijk gebied van ${gemeente.huidige?.naam}`"></div>

        <aside class="paneel" aria-live="polite">
          <template v-if="keuze">
            <button type="button" class="knop-link" @click="keuze = null">← Legenda</button>
            <h3 class="paneel-kop">{{ keuze.perceel?.gewas ?? (keuze.huidig ? 'Natuurterrein' : 'Op deze plek') }}</h3>
            <p class="paneel-sub">
              <template v-if="keuze.perceel">{{ keuze.perceel.categorie }} · {{ getal(keuze.perceel.ha, 2) }} ha
                <span class="bron-klein">· {{ bronNaam('brp_gewaspercelen') }} {{ samenvatting?.metadata.peiljaar_brp }}</span></template>
              <template v-if="keuze.deelgebied"> · deelgebied {{ keuze.deelgebied }}</template>
            </p>

            <template v-if="keuze.huidig || keuze.ambitie">
              <h4 class="paneel-subkop">Natuur</h4>
              <dl class="natuur-dl">
                <template v-if="keuze.huidig"><dt>Nu</dt><dd>{{ beheerNaam(keuze.huidig) }}</dd></template>
                <template v-if="keuze.ambitie"><dt>Doel</dt><dd>{{ beheerNaam(keuze.ambitie) }}
                  <span v-if="keuze.ambitie !== keuze.huidig" class="omvorming">omvorming gevraagd</span></dd></template>
              </dl>
              <p class="bron-klein">Bron: {{ bronNaam(natuurBron()) }}</p>
            </template>
            <template v-if="keuze.leefgebieden.length">
              <h4 class="paneel-subkop">Leefgebied agrarisch natuurbeheer</h4>
              <p class="paneel-uitleg">{{ keuze.leefgebieden.join(', ') }}</p>
            </template>

            <h4 class="paneel-subkop">Kansrijke gebieden</h4>
            <ul v-if="keuze.kans.length" class="gebiedlijst">
              <li v-for="k in keuze.kans" :key="k.type + k.naam">
                <span class="vlakje" :style="{ borderColor: `var(${KANS_TOKEN[k.type]})`,
                  background: `color-mix(in srgb, var(${KANS_TOKEN[k.type]}) 35%, transparent)` }"></span>
                <span><strong>{{ k.naam }}</strong><br><span class="gebied-uitleg">{{ kans?.methode.typen[k.type] }}</span></span>
              </li>
            </ul>
            <p v-else class="paneel-uitleg">Deze plek ligt niet in een van de vier gebiedstypen uit de brief van Van Essen.</p>

            <template v-if="uplg">
            <h4 class="paneel-subkop">{{ prog }}</h4>
            <ul v-if="keuzeUplg.length" class="gebiedlijst">
              <li v-for="l in keuzeUplg" :key="l.laag">
                <span class="vlakje" :style="{ borderColor: `var(${UPLG_TOKEN[l.laag] ?? '--text-muted'})`,
                  background: `color-mix(in srgb, var(${UPLG_TOKEN[l.laag] ?? '--text-muted'}) 35%, transparent)` }"></span>
                <span><strong>{{ l.label }}</strong><br><span class="gebied-uitleg">{{ l.uitleg }}</span></span>
              </li>
            </ul>
            <p v-else class="paneel-uitleg">Geen bijzondere opgave uit het {{ prog }} op deze plek: hier geldt het generieke spoor.</p>
            <p class="bron-klein">Bron: {{ bronNaam(uplgBron()) }}</p>
            </template>

            <template v-if="keuzeDoelen.length">
              <h4 class="paneel-subkop">Doelen op deze plek</h4>
              <ul class="doellijst">
                <li v-for="d in keuzeDoelen" :key="d.id">
                  <div class="badges">
                    <span class="badge" :class="STATUS_KLASSE[d.status]">{{ STATUS_LABEL[d.status] }}</span>
                    <span class="badge badge-blue">{{ spoorLabel(d.spoor) }}</span>
                  </div>
                  <strong class="doel-wat">{{ d.wat }}</strong>
                  <span v-if="d.waarde" class="doel-waarde">{{ d.waarde }}</span>
                  <span class="doel-niveau">{{ NIVEAU_LABEL[d.niveau] }} · {{ typen(d) }}</span>
                  <span v-if="d.kaartlaag" class="doel-niveau">omdat deze plek in {{ uplgLabel(d.kaartlaag).toLowerCase() }} ligt</span>
                  <span class="bron-klein">Bron: {{ bronNaam(d.bron) }}<template v-if="d.vindplaats">, {{ d.vindplaats }}</template></span>
                </li>
              </ul>
            </template>
          </template>

          <template v-else>
            <h3 class="paneel-kop">Legenda</h3>
            <ul v-if="samenvatting && toon.percelen" class="legenda">
              <li v-for="c in samenvatting.categorieen" :key="c.categorie">
                <span class="vlak" :style="{ background: `var(${CATEGORIE_TOKEN[c.categorie] ?? '--border'})` }"></span>
                {{ c.categorie }}<span v-if="c.categorie === 'Landschapselement'" class="noot">niet op de kaart</span>
                <span v-if="!compact" class="ha">{{ getal(c.ha) }} ha</span>
              </li>
            </ul>
            <ul class="legenda">
              <template v-for="g in groepen" :key="g.kop">
                <template v-for="o in g.opties" :key="o.sleutel">
                  <li v-if="toon[o.sleutel] && o.sleutel !== 'percelen' && o.token">
                    <span class="vlakje" :style="{ borderColor: `var(${o.token})`,
                      background: o.rand ? 'transparent' : `color-mix(in srgb, var(${o.token}) 35%, transparent)` }"></span>
                    {{ o.label }}
                  </li>
                </template>
              </template>
            </ul>
            <p v-if="!compact && !percelen" class="paneel-uitleg">
              Klik ergens op de kaart: je ziet in welke gebieden de plek ligt.
            </p>
            <p v-else-if="!compact" class="paneel-uitleg">
              Klik ergens op de kaart: je ziet welke grond er ligt, welk natuurdoel er geldt, in welke
              gebieden van het {{ prog }} de plek valt en welke doelen daar gelden — met hun status. Wie de grond
              gebruikt, staat er bewust niet bij.
            </p>
          </template>
        </aside>
      </div>

      <div v-if="actieveBronnen.length" class="bronnen" aria-label="Bronnen van de kaart">
        <span class="bronnen-kop">Bronnen</span>
        <ul>
          <li v-for="b in actieveBronnen" :key="b.sleutel">
            <a v-if="b.bron?.url" :href="b.bron.url" target="_blank" rel="noopener">{{ b.bron?.naam ?? b.sleutel }}</a>
            <template v-else>{{ b.bron?.naam ?? b.sleutel }}</template>
            <span v-if="b.bron?.instantie"> — {{ b.bron.instantie }}</span>
            <span v-if="b.peil" class="peil"> · {{ b.peil }}</span>
            <span class="lagen-van"> ({{ b.lagen.join(', ') }})</span>
          </li>
        </ul>
        <p class="bron-noot">
          Achtergrondkaart: PDOK (BRT). Hectares in tooltips en panelen zijn berekend uit de omtrek; de
          bron blijft leidend.
        </p>
      </div>
    </template>
  </div>
</template>

<style scoped>
.kiezer { display: flex; flex-direction: column; gap: 4px; margin-bottom: 8px; }
.lagen { display: flex; flex-wrap: wrap; gap: 6px 18px; border: 0; padding: 0; margin: 0 0 6px; font-size: var(--letter-gewoon); }
.lagen-kop { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); margin-bottom: 4px; }
.lagen label { display: inline-flex; gap: 6px; align-items: center; cursor: pointer; }
.hint { font-size: var(--letter-klein); color: var(--text-muted); margin-bottom: 8px; }
.kaart-en-paneel { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 16px; }
@media (max-width: 900px) { .kaart-en-paneel { grid-template-columns: 1fr; } }
.kaart { border-radius: var(--hoek); border: 1px solid var(--border); }
@media (max-width: 600px) { .kaart { height: 380px !important; } }
.paneel { font-size: var(--letter-gewoon); }
.paneel-kop { font-size: var(--letter-basis); font-weight: 600; }
.paneel-sub { color: var(--text-muted); margin: 2px 0 8px; }
.paneel-subkop { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; color: var(--text-muted); margin: 12px 0 6px; }
.paneel-uitleg { color: var(--text-muted); margin: 6px 0; }
.natuur-dl { display: grid; grid-template-columns: auto 1fr; gap: 4px 10px; margin: 0; }
.natuur-dl dt { color: var(--text-muted); }
.natuur-dl dd { margin: 0; }
.omvorming { display: inline-block; margin-left: 4px; font-size: var(--letter-klein); color: var(--accent-light); font-weight: 600; }
.gebiedlijst { list-style: none; padding: 0; margin: 0 0 8px; display: flex; flex-direction: column; gap: 8px; }
.gebiedlijst li { display: flex; gap: 8px; align-items: flex-start; }
.gebied-uitleg { font-size: var(--letter-klein); color: var(--text-muted); }
.doellijst { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 12px; }
.doellijst li { display: flex; flex-direction: column; gap: 3px; padding-top: 10px; border-top: 1px solid var(--border); }
.badges { display: flex; gap: 6px; flex-wrap: wrap; }
.doel-wat { font-weight: 600; }
.doel-waarde { display: block; font-weight: 600; font-variant-numeric: tabular-nums; }
.doel-niveau { color: var(--text-muted); font-size: var(--letter-klein); }
.legenda { list-style: none; padding: 0; margin: 8px 0; display: flex; flex-direction: column; gap: 6px; }
.legenda li { display: flex; align-items: center; gap: 8px; }
.vlak { width: 14px; height: 14px; border-radius: 3px; opacity: .75; flex: none; }
.vlakje { display: inline-block; width: 12px; height: 12px; border-radius: 3px; border: 2px solid; flex: none; vertical-align: -2px; }
.noot { font-size: var(--letter-klein); color: var(--text-muted); margin-left: 6px; }
.ha { margin-left: auto; color: var(--text-muted); font-variant-numeric: tabular-nums; }
.knop-link { background: none; border: 0; padding: 0; margin-bottom: 6px; font-size: var(--letter-klein); color: var(--text-muted);
  text-decoration: underline; cursor: pointer; }
.badge-rood { background: color-mix(in srgb, var(--red) 18%, transparent); color: var(--red); }
.badge-grijs { background: color-mix(in srgb, var(--border) 60%, transparent); color: var(--text-muted); }
.leeg { font-size: var(--letter-gewoon); color: var(--text-muted); }
.bron-klein { display: block; font-size: var(--letter-klein); color: var(--text-muted); margin-top: 2px; }
.bronnen { margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--border); font-size: var(--letter-klein); color: var(--text-muted); }
.bronnen-kop { font-size: var(--letter-klein); text-transform: uppercase; letter-spacing: .5px; }
.bronnen ul { list-style: none; padding: 0; margin: 4px 0; display: flex; flex-direction: column; gap: 3px; }
.bronnen a { color: var(--text); }
.lagen-van { margin-left: 4px; }
.bron-noot { margin-top: 4px; }
code { font-size: var(--letter-klein); background: var(--surface2); padding: 1px 5px; border-radius: var(--hoek-xs); }
</style>
