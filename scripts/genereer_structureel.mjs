// Structureel tekort of structurele ruimte: de sectie STRUCTUREEL voor de pagina
// "Structureel saldo" (app/src/pages/Structureel.vue).
//
//   node scripts/genereer_structureel.mjs --patch        schrijft data/gemeenten/<slug>/
//   node scripts/genereer_structureel.mjs --controleer   faalt als die achterlopen
//   node scripts/genereer_structureel.mjs --zelftest     de afleiding op vaste invoer
//   node scripts/genereer_structureel.mjs --toon <slug>  de sectie op stdout
//
// DE VRAAG
//   "De gemeente heeft al jaren een structureel tekort", hoor je vaak. Klopt dat?
//   Een begroting kan op drie manieren 'tekort' laten zien, en ze zeggen elk iets
//   anders:
//     1. de kaderbrief en de meerjarenraming tonen tekorten in de latere jaren;
//     2. de primitieve begroting sluit nipt;
//     3. de jaarrekening valt (fors) positief uit.
//   Wie alleen 1 en 2 ziet, ziet een gemeente die elk jaar moet bezuinigen. Wie 3
//   ziet, ziet een gemeente die elk jaar overhoudt. De vraag is wat daarvan
//   structureel is. Deze sectie zet de drie naast elkaar, haalt het incidentele
//   eruit waar de stukken dat zelf doen, en laat per taakveld en per kostensoort
//   zien wat de begroting elk jaar opnieuw te laag of te hoog raamt.
//
// TWEE SOORTEN INVOER, BEIDE OPENBAAR
//   - data/iv3/: de Iv3-levering aan het CBS, primitieve begroting en jaarrekening
//     per taakveld en per categorie, 2017 tot nu. Dat deel is een rekenregel en
//     wordt hier afgeleid, niet met de hand.
//   - data/structureel/<slug>.json: wat alleen in de P&C-stukken zelf staat (saldo
//     na wijziging, het overzicht incidentele baten en lasten, de meerjarensaldi van
//     elke kaderbrief en begroting). Met de hand overgenomen uit de openbare P&C-stukken, met per getal het bestand en de regel.
//   Sinds 10-12-2026 krijgt elke gemeente in data/iv3/index.json de sectie en de
//   capability 'structureel'. Zonder register alleen het afgeleide deel
//   (handwerk: false); het register vult de keten uit de stukken en de conclusies aan.
//
// WAT HET SCRIPT NIET DOET
//   - Geen oordeel van de gemeente vervangen: het structurele begrotingssaldo is wat
//     de gemeente zelf rapporteert. Waar dit script iets uitrekent (structureel
//     rekeningresultaat waar de jaarstukken alleen de totalen incidenteel geven,
//     het patroon per taakveld) staat dat er met `berekend: true` en een `hoe` bij.
//   - Geen 6.x-taakvelden los vergelijken over de herindelingen van 2023 en 2025
//     heen: het sociaal domein gaat in clusters die over die grenzen heen stabiel
//     zijn (jeugd = 6.72 + 6.82, Wmo = 6.6 + 6.71 + 6.81, enz.).
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
import { leesExport, nieuwePatch, voegToe, schrijfPatch, meld } from './findata_pijp.mjs';

const WORTEL = fileURLToPath(new URL('../', import.meta.url));
export const CAPABILITY = 'structureel';
export const SECTIE = 'STRUCTUREEL';
export const AU_BRON = 'data/gf/au_reeks.json';

/** Een jaar telt als patroonjaar als het verschil met de primitieve begroting
 *  groter is dan deze drempel (× € 1.000) én dan dit deel van de netto lasten. */
export const DREMPEL_ABS = 75;
export const DREMPEL_REL = 0.03;
/** Zoveel van de patroonjaren moeten dezelfde kant op wijzen voor "structureel". */
export const MIN_AANDEEL = 0.7;

// ── Clusters ──────────────────────────────────────────────────────────────
//   Stabiel over de herindelingen heen. De volgorde is die van de pagina:
//   eerst de dekkingsmiddelen, dan de taakvelden van de begroting.
export const CLUSTERS = [
  { id: 'au', naam: 'Algemene uitkering gemeentefonds', codes: ['0.7'], dekking: true },
  { id: 'belasting', naam: 'OZB en overige belastingen', codes: ['0.61', '0.62', '0.63', '0.64'], dekking: true },
  { id: 'treasury', naam: 'Treasury, overige dekking, Vpb', codes: ['0.5', '0.8', '0.9'], dekking: true },
  { id: 'bestuur', naam: 'Bestuur en burgerzaken', codes: ['0.1', '0.2'] },
  { id: 'overhead', naam: 'Overhead', codes: ['0.4'] },
  { id: 'vastgoed', naam: 'Overige gebouwen en gronden', codes: ['0.3'] },
  { id: 'veiligheid', naam: 'Veiligheid (incl. VRU)', codes: ['1.1', '1.2'] },
  { id: 'verkeer', naam: 'Verkeer, wegen en openbaar vervoer', codes: ['2.1', '2.2', '2.3', '2.4', '2.5'] },
  { id: 'economie', naam: 'Economie', codes: ['3.1', '3.2', '3.3', '3.4'] },
  { id: 'onderwijs', naam: 'Onderwijs (incl. huisvesting)', codes: ['4.1', '4.2', '4.3'] },
  { id: 'sport', naam: 'Sport, cultuur, recreatie en groen', codes: ['5.1', '5.2', '5.3', '5.4', '5.5', '5.6', '5.7'] },
  { id: 'toegang', naam: 'Samenkracht, toegang en wijkteam', codes: ['6.1', '6.2'] },
  { id: 'inkomen', naam: 'Inkomen, participatie en WSW', codes: ['6.3', '6.4', '6.5'] },
  { id: 'wmo', naam: 'Wmo (incl. beschermd wonen)', codes: ['6.6', '6.71', '6.81'] },
  { id: 'jeugd', naam: 'Jeugd (jeugdhulp en jeugdbescherming)', codes: ['6.72', '6.82'] },
  { id: 'gezondheid', naam: 'Volksgezondheid', codes: ['7.1'] },
  { id: 'riool_afval', naam: 'Riolering en afval', codes: ['7.2', '7.3'] },
  { id: 'milieu', naam: 'Milieu en begraafplaatsen', codes: ['7.4', '7.5'] },
  { id: 'ruimte', naam: 'Ruimtelijke ordening, wonen en bouwen', codes: ['8.1', '8.3'] },
  { id: 'grex', naam: 'Grondexploitatie', codes: ['8.2'] },
];
const RESERVES = new Set(['0.10', '0.11']);

// ── Kostensoorten (Iv3-categorieën, alleen lasten) ────────────────────────
//   Treasury (0.5) blijft buiten: daar staan de interne verrekeningen van rente
//   en kapitaallasten, die elders als lasten terugkomen.
export const KOSTENSOORTEN = [
  { id: 'personeel', naam: 'Eigen personeel (salarissen)', cats: ['L1.1'] },
  { id: 'inhuur', naam: 'Inhuur (ingeleend personeel)', cats: ['L3.5.1'] },
  { id: 'goederen', naam: 'Goederen en diensten', cats: ['L3.2', 'L3.8'] },
  { id: 'afschrijving', naam: 'Afschrijvingen', cats: ['L7.3'] },
  { id: 'zorg', naam: 'Zorg in natura (Wmo en jeugd)', cats: ['L3.4.1'] },
  { id: 'uitkering', naam: 'Uitkeringen in geld', cats: ['L4.1.1'] },
  { id: 'subsidie', naam: 'Subsidies', cats: ['L4.2'] },
  { id: 'gr', naam: 'Bijdragen gemeenschappelijke regelingen', cats: ['L4.3.3'] },
  { id: 'voorziening', naam: 'Toevoeging aan voorzieningen', cats: ['L7.2'] },
  // Personeel en inhuur samen: een onvervulde vacature is een meevaller op
  // salarissen en een tegenvaller op inhuur. Pas samen zeggen ze iets.
  { id: 'personeel_inhuur', naam: 'Personeel en inhuur samen', cats: ['L1.1', 'L3.5.1'], samen: true },
];
// Grond (L3.1) staat er bewust niet bij: daar staan in de grondexploitatie baten
// tegenover, en alleen de lastenkant tonen suggereert een tekort dat er niet is.

// ── Pure afleiding ────────────────────────────────────────────────────────

/** Het klassieke taakveld bij een code (6.71a → 6.71, 6.751 → 6.72). */
export function klassiek(code, namen) {
  return namen?.[code]?.ouder ?? code;
}

/** Netto lasten (lasten − baten) per cluster voor één levering, of null. */
export function nettoPerCluster(taakvelden, namen) {
  if (!taakvelden) return null;
  const naarCluster = new Map(CLUSTERS.flatMap((c) => c.codes.map((k) => [k, c.id])));
  const uit = Object.fromEntries(CLUSTERS.map((c) => [c.id, 0]));
  const onbekend = [];
  for (const [code, v] of Object.entries(taakvelden)) {
    const k = klassiek(code, namen);
    if (RESERVES.has(k)) continue;
    const id = naarCluster.get(k);
    if (!id) { onbekend.push(code); continue; }
    uit[id] += (v.l ?? 0) - (v.b ?? 0);
  }
  if (onbekend.length) throw new Error(`taakveld(en) zonder cluster: ${onbekend.join(', ')}`);
  return uit;
}

/** Het saldo uit een levering: vóór bestemming (baten − lasten zonder 0.10 en
 *  0.11) en na bestemming (0.11: lasten = overschot, baten = tekort). */
export function saldi(taakvelden) {
  if (!taakvelden) return null;
  let l = 0; let b = 0;
  for (const [code, v] of Object.entries(taakvelden)) {
    if (RESERVES.has(code)) continue;
    l += v.l ?? 0; b += v.b ?? 0;
  }
  const r = taakvelden['0.11'];
  const res = taakvelden['0.10'];
  return {
    voor_bestemming: b - l,
    reserves: res ? (res.b ?? 0) - (res.l ?? 0) : 0,
    na_bestemming: r ? (r.l ?? 0) - (r.b ?? 0) : null,
  };
}

/** Lasten per kostensoort voor één categorie-levering (taakveld → categorie). */
export function lastenPerSoort(levering) {
  if (!levering) return null;
  const uit = Object.fromEntries(KOSTENSOORTEN.map((k) => [k.id, 0]));
  for (const [tv, cats] of Object.entries(levering)) {
    if (RESERVES.has(tv) || tv === '0.5') continue;
    for (const [cat, v] of Object.entries(cats)) {
      // Een categorie telt bij elke soort waar hij in staat: de gewone soorten
      // overlappen niet, de 'samen'-rij telt er bewust een paar op.
      for (const k of KOSTENSOORTEN) if (k.cats.includes(cat)) uit[k.id] += v;
    }
  }
  return uit;
}

/** Het patroon in een reeks verschillen (rekening − primitieve begroting, in
 *  netto lasten: + = duurder uitgevallen dan geraamd). `basis` is per jaar de
 *  omvang waartegen de relatieve drempel geldt. */
export function patroon(verschil, basis, drempelAbs = DREMPEL_ABS) {
  const jaren = Object.keys(verschil).sort();
  const telt = jaren.filter((j) => Math.abs(verschil[j]) > Math.max(drempelAbs, DREMPEL_REL * Math.abs(basis[j] ?? 0)));
  const boven = telt.filter((j) => verschil[j] > 0).length;
  const onder = telt.filter((j) => verschil[j] < 0).length;
  const n = jaren.length;
  const gem = n ? Math.round(jaren.reduce((s, j) => s + verschil[j], 0) / n) : 0;
  const laatste4 = jaren.slice(-4);
  const gem4 = laatste4.length ? Math.round(laatste4.reduce((s, j) => s + verschil[j], 0) / laatste4.length) : 0;
  let soort = 'geen';
  if (boven >= Math.ceil(MIN_AANDEEL * n)) soort = 'te_laag_geraamd';
  else if (onder >= Math.ceil(MIN_AANDEEL * n)) soort = 'te_hoog_geraamd';
  else if (boven + onder >= Math.ceil(n / 2)) soort = 'wisselend';
  return { soort, jaren_boven: boven, jaren_onder: onder, jaren: n, gemiddeld: gem, gemiddeld_laatste4: gem4 };
}

/** De jaren waarin zowel een primitieve begroting als een jaarrekening geleverd is. */
export function vergelijkjaren(iv3) {
  return Object.keys(iv3?.jaren ?? {})
    .filter((j) => iv3.jaren[j]?.begroting?.taakvelden && iv3.jaren[j]?.jaarrekening?.taakvelden)
    .sort();
}

/** Het Iv3-deel van de sectie. `vanaf` laat de vroegste jaren weg waar de
 *  toerekening aantoonbaar anders was (zie register.iv3_vanaf). */
export function iv3Deel(iv3, cat, namen, vanaf, toelichting = null) {
  const jaren = vergelijkjaren(iv3).filter((j) => !vanaf || j >= vanaf);
  const alle = Object.keys(iv3?.jaren ?? {}).sort().filter((j) => !vanaf || j >= vanaf);
  const lev = (j, s) => iv3.jaren[j]?.[s]?.taakvelden ?? null;

  const ketting = {};
  for (const j of alle) {
    const p = saldi(lev(j, 'begroting'));
    const r = saldi(lev(j, 'jaarrekening'));
    ketting[j] = {
      prim: p?.na_bestemming ?? null,
      prim_voor_bestemming: p?.voor_bestemming ?? null,
      rek: r?.na_bestemming ?? null,
      rek_voor_bestemming: r?.voor_bestemming ?? null,
      rek_reserves: r?.reserves ?? null,
    };
  }

  const clusters = CLUSTERS.map((c) => {
    const prim = {}; const rek = {}; const verschil = {};
    for (const j of alle) {
      const p = nettoPerCluster(lev(j, 'begroting'), namen);
      const r = nettoPerCluster(lev(j, 'jaarrekening'), namen);
      if (p) prim[j] = p[c.id];
      if (r) rek[j] = r[c.id];
      if (p && r) verschil[j] = r[c.id] - p[c.id];
    }
    return { id: c.id, naam: c.naam, codes: c.codes, dekking: !!c.dekking, prim, rek, verschil,
      patroon: patroon(Object.fromEntries(jaren.map((j) => [j, verschil[j]])), rek),
      toelichting: toelichting?.[c.id] ?? null };
  });

  const kostensoorten = cat ? KOSTENSOORTEN.map((k) => {
    const prim = {}; const rek = {}; const verschil = {};
    for (const j of Object.keys(cat.jaren ?? {}).sort().filter((x) => !vanaf || x >= vanaf)) {
      const p = lastenPerSoort(cat.jaren[j]?.begroting);
      const r = lastenPerSoort(cat.jaren[j]?.jaarrekening);
      if (p) prim[j] = p[k.id];
      if (r) rek[j] = r[k.id];
      if (p && r) verschil[j] = r[k.id] - p[k.id];
    }
    return { id: k.id, naam: k.naam, categorieen: k.cats, samen: !!k.samen, prim, rek, verschil,
      patroon: patroon(verschil, rek), toelichting: toelichting?.[k.id] ?? null };
  }) : [];

  return { jaren, ketting, clusters, kostensoorten };
}

// ── Vergelijking: met de rijksverdeling en met andere gemeenten ───────────
//
//   Drie vragen, alle drie uit openbare bronnen die voor elke gemeente gelijk
//   zijn (Iv3 bij het CBS, het rekenmodel van BZK), zodat de vergelijking eerlijk
//   is:
//     1. Geeft de gemeente per cluster meer of minder uit dan het rekenmodel van
//        de algemene uitkering ervoor rekent? En de vergelijkbare gemeenten?
//     2. Raamt de gemeente vaker te laag dan anderen, of doet iedereen dat?
//     3. Welk deel van de netto lasten wordt gedekt door specifieke
//        rijksbijdragen (SPUK, BUIG, Oekraïne), die een doel hebben?

/** De clusters van het verdeelmodel gemeentefonds (vanaf 2023), met de
 *  Iv3-taakvelden die erbij horen. Dezelfde indeling als de handmatige
 *  vergelijking op de pagina Gemeentefonds (GF_DATA.clusters), die er op deze
 *  taakvelden op uitkomt. Niet vergeleken: de dekkingsmiddelen (0.5–0.9, 0.7),
 *  de reserves en de grondexploitatie (8.2, incidenteel van aard). */
export const AU_CLUSTERS = [
  { id: 'sociaal', naam: 'Sociale basisvoorzieningen', codes: ['6.1', '6.2', '7.1'] },
  { id: 'participatie', naam: 'Participatie', codes: ['6.3', '6.4', '6.5'] },
  { id: 'wmo', naam: 'Individuele voorzieningen Wmo', codes: ['6.6', '6.71', '6.81'] },
  { id: 'jeugd', naam: 'Individuele voorzieningen Jeugd', codes: ['6.72', '6.82'] },
  { id: 'bestuur', naam: 'Bestuur en ondersteuning', codes: ['0.1', '0.2', '0.3', '0.4'] },
  { id: 'veiligheid', naam: 'Orde en veiligheid', codes: ['1.1', '1.2'] },
  { id: 'onderwijs', naam: 'Onderwijs', codes: ['4.1', '4.2', '4.3'] },
  { id: 'sport', naam: 'Sport, cultuur en recreatie', codes: ['5.1', '5.2', '5.3', '5.4', '5.5', '5.6', '5.7'] },
  { id: 'irm', naam: 'Infrastructuur, ruimte en milieu',
    codes: ['2.1', '2.2', '2.3', '2.4', '2.5', '3.1', '3.2', '3.3', '3.4', '7.2', '7.3', '7.4', '7.5', '8.1', '8.3'] },
];
const AU_BUITEN = new Set(['0.5', '0.61', '0.62', '0.63', '0.64', '0.7', '0.8', '0.9', '0.10', '0.11', '8.2']);
/** De categorie voor specifieke rijksbijdragen: inkomensoverdrachten van het
 *  Rijk. Op taakveld 0.7 staat daarmee de algemene uitkering; die telt hier niet. */
export const RIJK = 'B4.3.1';
/** Vergelijkbare omvang, zoals op Benchmark regio (app/src/lib/buren.ts). */
export const OMVANG = [0.6, 1.4];
/** Drempel voor een patroon per inwoner: € 5, de € 75.000 bij 15.000 inwoners. */
export const DREMPEL_PI = 5;

/** Netto lasten per AU-cluster voor één levering, of null. Een taakveld dat
 *  nergens bij hoort, is een fout. */
export function auNetto(taakvelden, namen) {
  if (!taakvelden) return null;
  const naar = new Map(AU_CLUSTERS.flatMap((c) => c.codes.map((k) => [k, c.id])));
  const uit = Object.fromEntries(AU_CLUSTERS.map((c) => [c.id, 0]));
  const onbekend = [];
  for (const [code, v] of Object.entries(taakvelden)) {
    const k = klassiek(code, namen);
    if (AU_BUITEN.has(k)) continue;
    const id = naar.get(k);
    if (!id) { onbekend.push(code); continue; }
    uit[id] += (v.l ?? 0) - (v.b ?? 0);
  }
  if (onbekend.length) throw new Error(`taakveld(en) zonder AU-cluster: ${onbekend.join(', ')}`);
  return uit;
}

/** Specifieke rijksbijdragen (B4.3.1 buiten 0.7) per klassiek taakveld. */
export function rijkPerTaakveld(levering, namen) {
  if (!levering) return null;
  const uit = {};
  for (const [code, cats] of Object.entries(levering)) {
    const k = klassiek(code, namen);
    if (k === '0.7' || RESERVES.has(k) || !cats[RIJK]) continue;
    uit[k] = (uit[k] ?? 0) + cats[RIJK];
  }
  return uit;
}

/** Kwartielen en mediaan van een rij getallen (lineair geïnterpoleerd). */
export function kwartielen(rij) {
  const x = rij.filter((v) => v != null && Number.isFinite(v)).sort((a, b) => a - b);
  if (!x.length) return null;
  const q = (p) => { const i = (x.length - 1) * p; const lo = Math.floor(i); return x[lo] + (x[Math.ceil(i)] - x[lo]) * (i - lo); };
  return { p25: q(0.25), mediaan: q(0.5), p75: q(0.75), n: x.length };
}

/** Het laatste jaar met een gemeten (niet doorgetrokken) inwonertal. */
export function peiljaar(info) {
  const j = Object.keys(info.inwoners ?? {}).filter((x) => !(info.inwoners_geschat ?? []).includes(x)).map(Number);
  return j.length ? String(Math.max(...j)) : null;
}

/** De vergelijkbare gemeenten: een vaste lijst als die er is (data/iv3/
 *  vergelijking.json), anders de gemeenten van 0,6 tot 1,4 keer de omvang. Zelfde
 *  regel als kiesBuren() in app/src/lib/buren.ts. */
export function kiesGroep(index, eigen, vast = null) {
  const jaar = peiljaar(eigen);
  const inwoners = jaar ? eigen.inwoners[jaar] : null;
  const kandidaten = index.gemeenten.filter((g) => g.code !== eigen.code && !g.opgevolgd_door);
  if (vast?.length) {
    const opNaam = new Map(kandidaten.map((g) => [g.naam.toLowerCase(), g]));
    return { regel: 'vast', jaar, inwoners, gemeenten: vast.map((n) => opNaam.get(n.trim().toLowerCase())).filter(Boolean) };
  }
  const gemeenten = inwoners == null ? [] : kandidaten
    .filter((g) => { const n = g.inwoners?.[jaar]; return n != null && n >= inwoners * OMVANG[0] && n <= inwoners * OMVANG[1]; })
    .sort((a, b) => a.naam.localeCompare(b.naam, 'nl'));
  return { regel: 'omvang', jaar, inwoners, gemeenten };
}

const rond = (v, d = 0) => (v == null ? null : Math.round(v * 10 ** d) / 10 ** d);
const stat = (rij, d = 0) => {
  const k = kwartielen(rij);
  return k && { p25: rond(k.p25, d), mediaan: rond(k.mediaan, d), p75: rond(k.p75, d), n: k.n };
};
/** Plaats van `waarde` in `rij`, 1 = hoogste. */
const rang = (waarde, rij) => (waarde == null ? null : 1 + rij.filter((v) => v != null && v > waarde).length);

/** Alles per gemeente wat de vergelijking nodig heeft, voor één gemeente. */
export function gemeenteCijfers(info, iv3, cat, au, namen, vanaf) {
  const inw = (j) => info.inwoners?.[j] ?? null;
  // 1. Netto lasten tegen de AU per cluster: rekening per jaar, plus de
  //    laatste begroting waar nog geen rekening is.
  const auJaren = {};
  for (const j of Object.keys(au?.jaren ?? {}).sort()) {
    const blad = au.jaren[j].gemeenten[info.code];
    const rek = iv3?.jaren?.[j]?.jaarrekening?.taakvelden;
    const beg = iv3?.jaren?.[j]?.begroting?.taakvelden;
    const soort = rek ? 'jaarrekening' : beg ? 'begroting' : null;
    if (!blad || !soort || !inw(j)) continue;
    const netto = auNetto(rek ?? beg, namen);
    const rijk = rijkPerTaakveld(cat?.jaren?.[j]?.[soort], namen) ?? {};
    auJaren[j] = { soort, inwoners: inw(j), clusters: {} };
    for (const c of AU_CLUSTERS) {
      const a = (blad.clusters[c.naam] ?? 0) / 1000;
      const r = c.codes.reduce((t, k) => t + (rijk[k] ?? 0), 0);
      auJaren[j].clusters[c.id] = { netto: netto[c.id], au: rond(a), rijk: r };
    }
  }
  // 2. Ramingsdiscipline per cluster van de pagina, per inwoner.
  const raming = {};
  const jaren = vergelijkjaren(iv3).filter((j) => !vanaf || j >= vanaf).filter((j) => inw(j));
  for (const c of CLUSTERS) {
    const verschil = {}; const basis = {};
    for (const j of jaren) {
      const p = nettoPerCluster(iv3.jaren[j].begroting.taakvelden, namen);
      const r = nettoPerCluster(iv3.jaren[j].jaarrekening.taakvelden, namen);
      verschil[j] = ((r[c.id] - p[c.id]) * 1000) / inw(j);
      basis[j] = (r[c.id] * 1000) / inw(j);
    }
    const p = patroon(verschil, basis, DREMPEL_PI);
    const laatste4 = Object.keys(verschil).sort().slice(-4);
    raming[c.id] = { soort: p.soort, jaren: p.jaren,
      pi: laatste4.length ? laatste4.reduce((t, j) => t + verschil[j], 0) / laatste4.length : null };
  }
  // 3. Personeel en inhuur (fase 6): de lasten salarissen (L1.1) en inhuur
  //    (L3.5.1) uit de jaarrekening, per jaar. Alleen rekeningjaren: een
  //    begroting raamt inhuur structureel te laag (zie het patroon), dus een
  //    begroting naast een rekening zetten zou een gemeente gunstiger tonen.
  const personeel = {};
  for (const j of Object.keys(cat?.jaren ?? {}).sort()) {
    const lev = cat.jaren[j]?.jaarrekening;
    if (!lev || !inw(j) || (vanaf && j < vanaf)) continue;
    const s = lastenPerSoort(lev);
    if (!(s.personeel + s.inhuur > 0)) continue;
    personeel[j] = { personeel: s.personeel, inhuur: s.inhuur, inwoners: inw(j) };
  }
  return { code: info.code, naam: info.naam, auJaren, raming, ramingJaren: jaren, personeel };
}

/** Onder dit bedrag per inwoner (hele euro's) aan eigen personeel plus inhuur
 *  zit het ambtelijk apparaat grotendeels elders: in een werkorganisatie of
 *  gemeenschappelijke regeling, en dan staan de loonkosten in Iv3 als bijdrage
 *  aan die regeling (L4.3.3), niet als salaris. In 2025 geldt dat voor onder
 *  meer Oudewater (€ 194) en Eemnes (€ 178), tegen een mediaan van € 847.
 *  Zulke gemeenten gaan niet mee in de kwartielen; de pagina noemt ze apart. */
export const PERSONEEL_ELDERS_PI = 400;

/** Kerngetallen personeel voor één jaar van één gemeente: totaal per inwoner
 *  (hele euro's) en het inhuurpercentage, inhuur als deel van personeel plus
 *  inhuur. Dat percentage is het gangbare getal in raad en rekenkamer. */
export function personeelCijfers(x) {
  if (!x) return null;
  const totaal = x.personeel + x.inhuur;
  return {
    personeel: x.personeel, inhuur: x.inhuur, totaal,
    totaal_pi: rond((totaal * 1000) / x.inwoners),
    inhuur_pct: totaal > 0 ? rond((x.inhuur / totaal) * 100, 1) : null,
    elders: (totaal * 1000) / x.inwoners < PERSONEEL_ELDERS_PI,
  };
}

/** Het vergelijkingsdeel van de sectie. `alle` is een lijst gemeenteCijfers()
 *  inclusief de eigen gemeente; `groep` de codes van de vergelijkbare gemeenten. */
export function vergelijkDeel(eigen, alle, groep, au, cat, namen, toelichting = {}, vanaf = null) {
  const anderen = alle.filter((g) => g.code !== eigen.code);
  const inGroep = anderen.filter((g) => groep.gemeenten.some((x) => x.code === g.code));
  const pi = (c, j, g, veld) => {
    const x = g.auJaren[j]?.clusters[c]; const n = g.auJaren[j]?.inwoners;
    return x && n ? (x[veld] * 1000) / n : null;
  };
  const ratio = (c, j, g) => {
    const x = g.auJaren[j]?.clusters[c];
    return x && x.au > 0 ? x.netto / x.au : null;
  };
  const auJaren = Object.keys(eigen.auJaren).sort();
  const laatsteRek = [...auJaren].reverse().find((j) => eigen.auJaren[j].soort === 'jaarrekening') ?? null;
  const totaal = (j, g) => {
    const x = g.auJaren[j]; if (!x) return null;
    const netto = AU_CLUSTERS.reduce((t, c) => t + x.clusters[c.id].netto, 0);
    const a = AU_CLUSTERS.reduce((t, c) => t + x.clusters[c.id].au, 0);
    const rijk = AU_CLUSTERS.reduce((t, c) => t + x.clusters[c.id].rijk, 0);
    return { netto, au: a, rijk, inwoners: x.inwoners };
  };
  // Alleen vergelijken wat gelijk is: een begroting niet naast een rekening.
  const blok = (id, w) => {
    const waarde = (j, g) => (g.auJaren[j]?.soort === eigen.auJaren[j]?.soort ? w(j, g) : null);
    return {
    id,
    eigen: Object.fromEntries(auJaren.map((j) => {
      const x = waarde(j, eigen);
      return [j, x && { netto: x.netto, au: x.au, rijk: x.rijk,
        netto_pi: rond((x.netto * 1000) / x.inwoners), au_pi: rond((x.au * 1000) / x.inwoners),
        ratio: x.au > 0 ? rond(x.netto / x.au, 2) : null }];
    })),
    groep: Object.fromEntries(auJaren.map((j) => [j, {
      ratio: stat(inGroep.map((g) => { const x = waarde(j, g); return x && x.au > 0 ? x.netto / x.au : null; }), 2),
      netto_pi: stat(inGroep.map((g) => { const x = waarde(j, g); return x ? (x.netto * 1000) / x.inwoners : null; })),
    }])),
    alle: Object.fromEntries(auJaren.map((j) => {
      const rij = anderen.map((g) => { const x = waarde(j, g); return x && x.au > 0 ? x.netto / x.au : null; });
      const e = waarde(j, eigen);
      return [j, { ratio: stat(rij, 2), rang: rang(e && e.au > 0 ? e.netto / e.au : null, rij),
        netto_pi: stat(anderen.map((g) => { const x = waarde(j, g); return x ? (x.netto * 1000) / x.inwoners : null; })) }];
    })),
    // De vergelijkbare gemeenten in het laatste rekeningjaar, op naam.
    buren: laatsteRek ? inGroep.map((g) => {
      const x = waarde(laatsteRek, g);
      return x && { naam: g.naam, ratio: x.au > 0 ? rond(x.netto / x.au, 2) : null, netto_pi: rond((x.netto * 1000) / x.inwoners) };
    }).filter(Boolean).sort((a, b) => (b.ratio ?? 0) - (a.ratio ?? 0)) : [],
    };
  };
  const clusters = AU_CLUSTERS.map((c) => ({
    naam: c.naam, codes: c.codes, toelichting: toelichting.au?.[c.id] ?? null,
    ...blok(c.id, (j, g) => {
      const x = g.auJaren[j]; return x ? { ...x.clusters[c.id], inwoners: x.inwoners } : null;
    }),
  }));

  // Ramingsdiscipline: per cluster de gemiddelde afwijking per inwoner over de
  // laatste vier jaar, en hoeveel gemeenten hetzelfde patroon hebben.
  const raming = CLUSTERS.map((c) => {
    const tel = (lijst) => ({
      pi: stat(lijst.map((g) => g.raming[c.id]?.pi)),
      te_laag: lijst.filter((g) => g.raming[c.id]?.soort === 'te_laag_geraamd').length,
      te_hoog: lijst.filter((g) => g.raming[c.id]?.soort === 'te_hoog_geraamd').length,
      n: lijst.filter((g) => g.raming[c.id]?.jaren).length,
    });
    const e = eigen.raming[c.id];
    return { id: c.id, naam: c.naam, dekking: !!c.dekking,
      eigen: { pi: rond(e?.pi), soort: e?.soort ?? null },
      groep: tel(inGroep), alle: { ...tel(anderen), rang: rang(e?.pi, anderen.map((g) => g.raming[c.id]?.pi)) } };
  });

  // Personeel en inhuur naast de vergelijkbare gemeenten en alle andere.
  const pJaren = Object.keys(eigen.personeel ?? {}).sort();
  const pLaatste = pJaren.at(-1) ?? null;
  const personeel = {
    jaren: pJaren,
    laatste: pLaatste,
    eigen: Object.fromEntries(pJaren.map((j) => [j, personeelCijfers(eigen.personeel[j])])),
    elders_pi: PERSONEEL_ELDERS_PI,
    groep: Object.fromEntries(pJaren.map((j) => {
      const rij = inGroep.map((g) => personeelCijfers(g.personeel?.[j])).filter((x) => x && !x.elders);
      return [j, { totaal_pi: stat(rij.map((x) => x?.totaal_pi)), inhuur_pct: stat(rij.map((x) => x?.inhuur_pct), 1) }];
    })),
    alle: Object.fromEntries(pJaren.map((j) => {
      const rij = anderen.map((g) => personeelCijfers(g.personeel?.[j])).filter((x) => x && !x.elders);
      const e = personeelCijfers(eigen.personeel[j]);
      return [j, { totaal_pi: stat(rij.map((x) => x?.totaal_pi)), inhuur_pct: stat(rij.map((x) => x?.inhuur_pct), 1),
        rang_inhuur: rang(e?.inhuur_pct, rij.map((x) => x?.inhuur_pct)) }];
    })),
    buren: pLaatste ? inGroep.map((g) => {
      const x = personeelCijfers(g.personeel?.[pLaatste]);
      return x && { naam: g.naam, totaal_pi: x.totaal_pi, inhuur_pct: x.inhuur_pct, elders: x.elders };
    }).filter(Boolean).sort((a, b) => (b.inhuur_pct ?? 0) - (a.inhuur_pct ?? 0)) : [],
  };

  // Specifieke rijksbijdragen bij de eigen gemeente, per taakveld en jaar.
  const spec = {};
  for (const j of Object.keys(cat?.jaren ?? {}).sort().filter((x) => !vanaf || x >= vanaf)) {
    for (const soort of ['jaarrekening', 'begroting']) {
      const lev = cat.jaren[j]?.[soort];
      if (!lev) continue;
      if (soort === 'begroting' && cat.jaren[j]?.jaarrekening) continue;
      const rijk = rijkPerTaakveld(lev, namen);
      const nettoTv = {};
      for (const [code, cats] of Object.entries(lev)) {
        const k = klassiek(code, namen);
        for (const [cc, v] of Object.entries(cats)) {
          const n = (nettoTv[k] ??= { l: 0, b: 0 });
          if (cc.startsWith('L')) n.l += v; else n.b += v;
        }
      }
      for (const [k, r] of Object.entries(rijk)) {
        (spec[k] ??= { taakveld: k, naam: namen?.[k]?.naam ?? k, toelichting: toelichting.specifiek?.[k] ?? null, jaren: {} })
          .jaren[j] = { soort, rijk: r, lasten: nettoTv[k].l, netto: nettoTv[k].l - nettoTv[k].b };
      }
    }
  }
  const specifiek = Object.values(spec)
    .filter((t) => Math.max(...Object.values(t.jaren).map((x) => x.rijk)) >= 100)
    .sort((a, b) => a.taakveld.localeCompare(b.taakveld, 'nl', { numeric: true }));

  return {
    groep: { regel: groep.regel, jaar: groep.jaar, inwoners: groep.inwoners, omvang: OMVANG,
      gemeenten: groep.gemeenten.map((g) => g.naam) },
    aantal: anderen.length,
    au: {
      jaren: auJaren.map((j) => ({ jaar: j, soort: eigen.auJaren[j].soort, circulaire: au.jaren[j].naam,
        blad: au.jaren[j].blad, bestand: au.jaren[j].bestand })),
      laatste_rekening: laatsteRek,
      clusters,
      totaal: { naam: 'Totaal vergeleken clusters', codes: [], ...blok('totaal', totaal) },
    },
    raming: { jaren: eigen.ramingJaren, drempel_pi: DREMPEL_PI, clusters: raming },
    specifiek,
    personeel,
  };
}

/** De STRUCTUREEL-sectie: het register (met de hand, uit de stukken) plus het
 *  Iv3-deel (afgeleid). Null zonder register. */
export function structureel(register, iv3, cat, namen, vergelijk = null) {
  if (!register) return null;
  const tabellen = iv3?.metadata?.tabellen ?? {};
  const deel = iv3 ? iv3Deel(iv3, cat, namen, register.iv3_vanaf, register.toelichting_reeksen) : null;
  return {
    schema: 'structureel/1',
    duiding: {
      wat: 'Of de begroting structureel sluit: de saldi van kaderbrief, begroting, begroting na wijziging en jaarrekening naast elkaar, het structurele saldo zoals de gemeente het rapporteert, en per taakveld en kostensoort wat de primitieve begroting jaar na jaar te laag of te hoog raamt.',
      hoe: 'Saldi en structureel saldo met de hand overgenomen uit de openbare P&C-stukken (per getal bestand en regel). Taakvelden en kostensoorten afgeleid uit de Iv3-levering aan het CBS door scripts/genereer_structureel.mjs. Een patroon heet structureel als minstens 70% van de jaren dezelfde kant op afwijkt, boven € 75.000 en boven 3% van de netto lasten.',
      peildatum: register.peildatum,
      bron: 'pc-stukken en cbs_iv3_gemeenten',
      eenheid: '× € 1.000',
      let_op: 'De Iv3-begroting is de primitieve begroting, vóór alle wijzigingen in het jaar. Een afwijking tegen de primitieve begroting is dus niet hetzelfde als een overschrijding: een deel is in het jaar zelf al bijgeraamd. Het gaat hier om de vraag wat de begroting bij de start structureel mist.',
    },
    bron: {
      register: register.bronnen ?? {},
      iv3: iv3 ? {
        sleutel: 'cbs_iv3_gemeenten',
        gemeentecode: iv3.gemeente?.code ?? null,
        tabellen,
        bestand: `data/iv3/gemeente/${iv3.gemeente?.code}.json`,
      } : null,
    },
    rekening: register.rekening ?? {},
    begrotingNW: register.begrotingNW ?? {},
    vintages: register.vintages ?? [],
    rapportages: register.rapportages ?? [],
    maatregelen: register.maatregelen ?? [],
    conclusies: register.conclusies ?? [],
    noten: register.noten ?? {},
    /** False als de saldi uit de stukken (kaderbrief → rekening) en de
     *  conclusies nog niet met de hand zijn overgenomen. */
    handwerk: !register.automatisch,
    iv3: deel,
    vergelijk,
  };
}

/** Wat er voor één gemeente in fin en manifest moet staan (nieuwe objecten). */
export function pasToe(fin, manifest, sectie) {
  const f = { ...fin };
  const m = { ...manifest, capabilities: [...(manifest?.capabilities ?? [])] };
  if (sectie) f[SECTIE] = sectie; else delete f[SECTIE];
  const heeft = m.capabilities.includes(CAPABILITY);
  if (sectie && !heeft) m.capabilities.push(CAPABILITY);
  if (!sectie && heeft) m.capabilities = m.capabilities.filter((c) => c !== CAPABILITY);
  return { fin: f, manifest: m };
}

// ── Invoer van schijf ─────────────────────────────────────────────────────

function leesJson(pad) {
  return JSON.parse(readFileSync(WORTEL + pad, 'utf8'));
}

/** Het register voor een gemeente zonder handwerk. Alleen wat afgeleid kan worden:
 *  Iv3 per taakveld, de rijksverdeling en de vergelijking met andere
 *  gemeenten. Geen saldi uit de stukken, geen conclusies; de pagina zegt dat. */
export function automatischRegister(slug, iv3) {
  return {
    gemeente: slug,
    automatisch: true,
    peildatum: `Iv3-levering aan het CBS, opgehaald ${iv3?.metadata?.gegenereerd_op ?? 'onbekend'}`,
  };
}

/** Alles wat er voor één slug van schijf nodig is. Met een register uit
 *  data/structureel/ het volledige beeld; zonder register het afgeleide deel,
 *  als de gemeente in data/iv3/index.json staat. Anders register null. */
export function leesInvoer(slug) {
  const pad = `data/structureel/${slug}.json`;
  const index = leesJson('data/iv3/index.json');
  const code = index.gemeenten.find((g) => g.slug === slug)?.code;
  const metRegister = existsSync(WORTEL + pad);
  if (!metRegister && !code) return { register: null };
  const eigenRegister = metRegister ? leesJson(pad) : null;
  if (eigenRegister && eigenRegister.gemeente !== slug) throw new Error(`${pad} draagt gemeente ${eigenRegister.gemeente}`);
  if (!code) throw new Error(`${slug}: geen GM-code in data/iv3/index.json`);
  const iv3 = leesJson(`data/iv3/gemeente/${code}.json`);
  const register = eigenRegister ?? automatischRegister(slug, iv3);
  const cat = existsSync(`${WORTEL}data/iv3/categorie/${code}.json`) ? leesJson(`data/iv3/categorie/${code}.json`) : null;
  // Liever stoppen dan de cijfers van een andere gemeente op deze pagina zetten.
  if (iv3.gemeente?.code !== code) throw new Error(`${slug}: Iv3-bestand draagt code ${iv3.gemeente?.code}`);
  if (cat && cat.gemeente?.code !== code) throw new Error(`${slug}: categoriebestand draagt code ${cat.gemeente?.code}`);
  const namen = leesJson('data/iv3/taakvelden.json').taakvelden;
  return { register, iv3, cat, namen, vergelijk: leesVergelijk(slug, code, index, register, iv3, cat, namen) };
}

/** De vergelijking met de rijksverdeling en de andere gemeenten. Alleen
 *  openbare bronnen (Iv3 van het CBS, rekenmodel van BZK) van alle gemeenten in
 *  data/iv3/index.json. */
function leesVergelijk(slug, code, index, register, iv3, cat, namen) {
  if (!existsSync(WORTEL + AU_BRON)) return null;
  const au = leesJson(AU_BRON);
  const vast = leesJson('data/iv3/vergelijking.json').buren?.[slug] ?? null;
  const eigenInfo = index.gemeenten.find((g) => g.code === code);
  const alle = [];
  for (const info of index.gemeenten.filter((g) => !g.opgevolgd_door)) {
    const eigen = info.code === code;
    const g = eigen ? iv3 : leesJson(`data/iv3/gemeente/${info.code}.json`);
    const c = eigen ? cat : (existsSync(`${WORTEL}data/iv3/categorie/${info.code}.json`)
      ? leesJson(`data/iv3/categorie/${info.code}.json`) : null);
    if (g.gemeente?.code !== info.code) throw new Error(`data/iv3/gemeente/${info.code}.json draagt code ${g.gemeente?.code}`);
    alle.push(gemeenteCijfers(info, g, c, au, namen, register.iv3_vanaf));
  }
  return vergelijkDeel(alle.find((g) => g.code === code), alle, kiesGroep(index, eigenInfo, vast), au, cat, namen,
    register.toelichting_vergelijk ?? {}, register.iv3_vanaf);
}

function maakPatch(exp) {
  const patch = nieuwePatch('genereer_structureel',
    'Structureel saldo: register uit de P&C-stukken (data/structureel/) plus afleiding uit Iv3 (data/iv3/)');
  for (const [slug, { manifest, fin }] of Object.entries(exp.gemeenten)) {
    const { register, iv3, cat, namen, vergelijk } = leesInvoer(slug);
    const sectie = structureel(register, iv3, cat, namen, vergelijk);
    meld(sectie ? `${slug}: STRUCTUREEL (${sectie.iv3?.jaren.at(0)}–${sectie.iv3?.jaren.at(-1)})` : `${slug}: geen register, geen sectie`);
    voegToe(patch, slug, { fin, manifest }, pasToe(fin, manifest, sectie));
  }
  return patch;
}

// ── Zelftest ──────────────────────────────────────────────────────────────

function zelftest() {
  const namen = { '6.71a': { ouder: '6.71' }, '6.751': { ouder: '6.72' } };
  // 1. Subtaakvelden tellen bij hun ouder; reserves tellen niet mee.
  const n = nettoPerCluster({ '6.71a': { l: 100, b: 10 }, '6.751': { l: 50, b: 0 }, '6.72': { l: 5, b: 0 },
    '0.10': { l: 999, b: 0 }, '0.7': { l: 0, b: 1000 } }, namen);
  assert.equal(n.wmo, 90);
  assert.equal(n.jeugd, 55);
  assert.equal(n.au, -1000);
  // Personeel: inhuur als deel van personeel plus inhuur, per inwoner in euro's.
  assert.deepEqual(personeelCijfers({ personeel: 9228, inhuur: 2971, inwoners: 14750 }),
    { personeel: 9228, inhuur: 2971, totaal: 12199, totaal_pi: 827, inhuur_pct: 24.4, elders: false });
  assert.equal(personeelCijfers({ personeel: 2000, inhuur: 500, inwoners: 12000 }).elders, true);
  assert.equal(personeelCijfers(null), null);
  // 2. Een onbekend taakveld is een fout, geen stille nul.
  assert.throws(() => nettoPerCluster({ '9.9': { l: 1, b: 0 } }, namen), /zonder cluster/);
  // 3. Saldo na bestemming uit 0.11: lasten = overschot, baten = tekort.
  assert.deepEqual(saldi({ '0.7': { l: 0, b: 100 }, '6.1': { l: 60, b: 0 }, '0.10': { l: 30, b: 0 }, '0.11': { l: 10, b: 0 } }),
    { voor_bestemming: 40, reserves: -30, na_bestemming: 10 });
  assert.equal(saldi({ '0.11': { l: 0, b: 7 } }).na_bestemming, -7);
  // 4. Patroon: 5 van 6 jaren boven de drempel → te laag geraamd.
  const p = patroon({ 2020: 500, 2021: 400, 2022: 300, 2023: -10, 2024: 900, 2025: 800 },
    { 2020: 4000, 2021: 4000, 2022: 4000, 2023: 4000, 2024: 6000, 2025: 7000 });
  assert.equal(p.soort, 'te_laag_geraamd');
  assert.equal(p.jaren_boven, 5);
  assert.equal(p.gemiddeld_laatste4, Math.round((300 - 10 + 900 + 800) / 4));
  // 5. Kleine verschillen onder de drempel tellen niet.
  assert.equal(patroon({ 2020: 50, 2021: 60, 2022: 70 }, { 2020: 100, 2021: 100, 2022: 100 }).soort, 'geen');
  // 6. Relatieve drempel: 200 op 10.000 netto is minder dan 3% en telt niet.
  assert.equal(patroon({ 2020: 200, 2021: 200, 2022: 200 }, { 2020: 10000, 2021: 10000, 2022: 10000 }).soort, 'geen');
  // 7. Wisselend: genoeg afwijkingen, maar niet dezelfde kant op.
  assert.equal(patroon({ 2020: 500, 2021: -500, 2022: 500, 2023: -500 }, {}).soort, 'wisselend');
  // 8. Kostensoorten: treasury en reserves blijven buiten.
  assert.deepEqual(lastenPerSoort({ '0.4': { 'L1.1': 100, 'L3.5.1': 20 }, '0.5': { 'L1.1': 999 }, '0.10': { 'L7.1': 5 } }),
    { personeel: 100, inhuur: 20, goederen: 0, afschrijving: 0, zorg: 0, uitkering: 0, subsidie: 0, gr: 0, voorziening: 0,
      personeel_inhuur: 120 });
  // 9. Zonder register geen sectie en geen capability; twee keer draaien is gelijk.
  assert.equal(structureel(null, {}, null, namen), null);
  const r0 = pasToe({ [SECTIE]: {} }, { capabilities: ['basefin', CAPABILITY] }, null);
  assert.equal(SECTIE in r0.fin, false);
  assert.deepEqual(r0.manifest.capabilities, ['basefin']);
  const iv3 = { gemeente: { code: 'GM0001' }, metadata: { tabellen: {} }, jaren: {
    2024: { begroting: { taakvelden: { '0.7': { l: 0, b: 100 }, '6.72': { l: 90, b: 0 }, '0.11': { l: 10, b: 0 } } },
      jaarrekening: { taakvelden: { '0.7': { l: 0, b: 130 }, '6.72': { l: 100, b: 0 }, '0.11': { l: 30, b: 0 } } } } } };
  const s = structureel({ gemeente: 'x', peildatum: 'p' }, iv3, null, {});
  assert.deepEqual(s.iv3.ketting['2024'], { prim: 10, prim_voor_bestemming: 10, rek: 30, rek_voor_bestemming: 30, rek_reserves: 0 });
  assert.equal(s.iv3.clusters.find((c) => c.id === 'jeugd').verschil['2024'], 10);
  assert.equal(s.iv3.clusters.find((c) => c.id === 'au').verschil['2024'], -30);
  const r1 = pasToe({}, { capabilities: ['basefin'] }, s);
  const r2 = pasToe(r1.fin, r1.manifest, s);
  assert.deepEqual(r2.manifest.capabilities, ['basefin', CAPABILITY]);

  // 10. AU-clusters: grondexploitatie, dekking en reserves tellen niet; een
  //     onbekend taakveld is een fout.
  const a = auNetto({ '6.72': { l: 100, b: 0 }, '6.751': { l: 20, b: 0 }, '7.1': { l: 30, b: 0 }, '6.1': { l: 10, b: 50 },
    '8.2': { l: 999, b: 0 }, '0.7': { l: 0, b: 999 }, '0.11': { l: 9, b: 0 } }, namen);
  assert.equal(a.jeugd, 120);
  assert.equal(a.sociaal, -10);
  assert.equal(Object.values(a).reduce((t, v) => t + v, 0), 110);
  assert.throws(() => auNetto({ '9.9': { l: 1 } }, namen), /zonder AU-cluster/);
  // 11. Specifieke rijksbijdragen: B4.3.1 buiten 0.7, per klassiek taakveld.
  assert.deepEqual(rijkPerTaakveld({ '0.7': { [RIJK]: 900 }, '6.1': { [RIJK]: 40, 'B3.8': 5 }, '6.751': { [RIJK]: 3 } }, namen),
    { '6.1': 40, '6.72': 3 });
  // 12. Kwartielen en de burenkeuze (zelfde regel als buren.ts).
  assert.deepEqual(kwartielen([4, 1, 3, 2, null]), { p25: 1.75, mediaan: 2.5, p75: 3.25, n: 4 });
  assert.equal(kwartielen([]), null);
  const idx = { gemeenten: [
    { code: 'GM1', naam: 'Eigen', inwoners: { 2025: 10000, 2026: 10000 }, inwoners_geschat: ['2026'] },
    { code: 'GM2', naam: 'Klein', inwoners: { 2025: 5000 } },
    { code: 'GM3', naam: 'Gelijk', inwoners: { 2025: 13000 } },
    { code: 'GM4', naam: 'Weg', inwoners: { 2025: 11000 }, opgevolgd_door: 'GM3' },
  ] };
  const kg = kiesGroep(idx, idx.gemeenten[0]);
  assert.equal(kg.jaar, '2025');
  assert.deepEqual(kg.gemeenten.map((g) => g.naam), ['Gelijk']);
  assert.deepEqual(kiesGroep(idx, idx.gemeenten[0], ['klein']).gemeenten.map((g) => g.naam), ['Klein']);
  // 13. De vergelijking: verhouding netto / AU, mediaan van de groep, rang.
  const au = { jaren: { 2025: { naam: 'Sept 2025', blad: 'b', bestand: 'f', gemeenten: {
    GM1: { clusters: { 'Individuele voorzieningen Jeugd': 100000 } },
    GM3: { clusters: { 'Individuele voorzieningen Jeugd': 100000 } },
    GM2: { clusters: { 'Individuele voorzieningen Jeugd': 100000 } } } } } };
  const lev = (jeugd) => ({ 2025: { begroting: { taakvelden: { '6.72': { l: jeugd - 10, b: 0 } } },
    jaarrekening: { taakvelden: { '6.72': { l: jeugd, b: 0 } } } } });
  const cijfers = [['GM1', 150], ['GM2', 50], ['GM3', 100]].map(([code, j]) =>
    gemeenteCijfers({ ...idx.gemeenten.find((g) => g.code === code), inwoners: { 2025: 10000 } },
      { jaren: lev(j) }, null, au, namen, null));
  const v = vergelijkDeel(cijfers[0], cijfers, { regel: 'omvang', gemeenten: [{ code: 'GM3' }] }, au, null, namen);
  const vj = v.au.clusters.find((c) => c.id === 'jeugd');
  assert.equal(vj.eigen['2025'].ratio, 1.5);
  assert.equal(vj.eigen['2025'].netto_pi, 15);
  assert.equal(vj.groep['2025'].ratio.mediaan, 1);
  assert.equal(vj.alle['2025'].rang, 1);
  assert.deepEqual(vj.buren, [{ naam: 'Gelijk', ratio: 1, netto_pi: 10 }]);
  assert.equal(v.au.laatste_rekening, '2025');
  // Ramingsdiscipline: alle drie 10 duurder dan geraamd = € 1 per inwoner,
  // onder de drempel van € 5: geen patroon.
  const rj = v.raming.clusters.find((c) => c.id === 'jeugd');
  assert.equal(rj.eigen.pi, 1);
  assert.equal(rj.eigen.soort, 'geen');
  assert.equal(rj.alle.n, 2);
  // 14. Zonder register: het afgeleide deel, en de pagina weet dat het handwerk ontbreekt.
  const auto = structureel(automatischRegister('x', { metadata: { gegenereerd_op: '2026-11-04' } }), null, null, {});
  assert.equal(auto.handwerk, false);
  assert.deepEqual(auto.vintages, []);
  assert.match(auto.duiding.peildatum, /2026-11-04/);
  assert.equal(structureel({ gemeente: 'x' }, null, null, {}).handwerk, true);
  console.log('zelftest geslaagd');
}

// ── Ingang ────────────────────────────────────────────────────────────────

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const arg = process.argv.slice(2);
  if (arg.includes('--zelftest')) {
    zelftest();
  } else if (arg.includes('--toon')) {
    const slug = arg[arg.indexOf('--toon') + 1];
    const { register, iv3, cat, namen, vergelijk } = leesInvoer(slug);
    process.stdout.write(JSON.stringify(structureel(register, iv3, cat, namen, vergelijk), null, 1) + '\n');
  } else if (arg.includes('--patch') || arg.includes('--controleer')) {
    const patch = maakPatch(await leesExport());
    const n = Object.keys(patch.gemeenten).length;
    if (arg.includes('--controleer')) {
      meld(n ? `Niet actueel: ${Object.keys(patch.gemeenten).join(', ')}` : 'STRUCTUREEL is actueel.');
      if (n) process.exitCode = 1;
    } else {
      meld(n ? `Patch voor ${n} gemeente(n).` : 'Alles actueel; lege patch.');
      schrijfPatch(patch);
    }
  } else {
    meld('Gebruik: --patch, --controleer, --toon <slug> of --zelftest.');
    process.exitCode = 2;
  }
}
