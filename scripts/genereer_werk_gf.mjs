// Werk en inkomen tegenover de rijksverdeling: het cluster Participatie uit
// het rekenmodel van de circulaire gemeentefonds, in GF_DATA.clusters van elke
// gemeente.
//
//   node scripts/genereer_werk_gf.mjs --patch        schrijft data/gemeenten/<slug>/
//   node scripts/genereer_werk_gf.mjs --controleer   faalt als die achterlopen
//   node scripts/genereer_werk_gf.mjs --zelftest     de afleiding op vaste invoer
//
// WAAROM DIT BESTAAT
//   werkKern() en Participatie.vue zetten de netto-
//   uitgaven werk en inkomen naast de rijksverdeling van het cluster
//   Participatie: GF_DATA.clusters[naam ~ /participatie/].rijk2026, × € 1.000.
//   Alleen Woudenberg had dat getal, met de hand uit het rekenmodel
//   meicirculaire 2026. data/gf/clusters.json bevat hetzelfde bedrag voor
//   elke gemeente uit de laatste circulaire; welke circulaire dat is, staat in de
//   metadata daarvan (naam, datum, URL, sha256).
//
// WAT HET SCRIPT DOET, EN WAT NIET
//   - rijk2026 = het bedrag van het cluster Participatie in euro's uit het
//     rekenmodel, afgerond op € 1.000. Dezelfde definitie als Woudenbergs
//     handmatige clusters (zonder `bron`). Die laat het script ongemoeid, maar
//     het TOETST ze allemaal, niet alleen Participatie: elk handmatig cluster
//     moet gelijk zijn aan hetzelfde blad van dezelfde circulaire. Wijkt er één
//     af, dan stopt het — dan is er een nieuwere circulaire (neem Woudenbergs
//     clusters over uit data/gf/clusters.json) of is de definitie veranderd.
//   - Het veld heet rijk2026: een circulaire met een ander uitkeringsjaar
//     (de meicirculaire 2027) laat het script stoppen in plaats van stil een
//     ander jaar onder die naam te zetten. Dan eerst het veld algemeen maken.
//   - inzet<jaar> = netto lasten min baten op de taakvelden 6.3–6.5 in elke
//     rekeningkolom, uit dezelfde bron die werkKern kiest (werkInvoer: eerst de
//     eigen jaarstukken, anders WERK_IV3). Zo is de Gemeentefonds-tabel gelijk
//     aan de kaart; bij Woudenberg is dat ook precies zijn inzet2025 (1620).
//   - Alleen het cluster Participatie. De andere clusters vragen een eigen
//     toewijzing van taakvelden aan clusters, en die maken we niet hier.
//   - Geen ramingen, geen realisatie, geen capability 'gf': de pagina
//     Gemeentefonds blijft "Nog geen gemeentefonds-detail" tonen bij een
//     gemeente waarvan de circulaire-reeksen niet zijn ingelezen.
//   - Geen BUIG. Het definitieve BUIG-budget per gemeente komt uit
//     scripts/fetch_buig_budgetten.py (SZW op open.overheid.nl) en
//     scripts/genereer_buig.mjs, in SPUK_DATA G2.
//   - Per gemeente alleen haar eigen rij (op slug én CBS-code),
//     alleen in haar eigen financien.json.
import { readFileSync } from 'node:fs';
import { leesExport, nieuwePatch, voegToe, schrijfPatch, meld } from './findata_pijp.mjs';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
import { WERK_TAAKVELDEN, werkInvoer } from '../app/src/lib/kern.ts';

const WORTEL = fileURLToPath(new URL('../', import.meta.url));
export const BRON = 'data/gf/clusters.json';
const SCHEMA = 'gf-clusters/2';
const UITKERINGSJAAR = 2026;   // het jaar in de veldnaam rijk2026
const CLUSTER = 'Participatie';

// ── Pure afleiding ────────────────────────────────────────────────────────

const rond = (x) => Math.round(x * 1000) / 1000;

/** Netto inzet op 6.3–6.5 per rekeningjaar, uit de bron die werkKern kiest.
 *  Null als werkKern zelf geen cijfers heeft. */
export function inzetPerJaar(fin) {
  const inv = werkInvoer(fin);
  if (!inv) return null;
  const kolommen = inv.bron.soort === 'jaarstukken' ? fin.TV_KOLOM : fin.WERK_IV3.kolommen;
  const uit = {};
  const jaren = Object.keys(kolommen).map((k) => k.match(/^rek(\d{4})$/)?.[1]).filter(Boolean).sort().reverse();
  for (const j of jaren) {
    const c = kolommen[`rek${j}`];
    const rijen = WERK_TAAKVELDEN.map((id) => inv.tvData[id]).filter(Boolean);
    uit[j] = rond(rijen.reduce((s, r) => s + (r.l?.[c] ?? 0) - (r.b?.[c] ?? 0), 0));
  }
  return { jaren: uit, soort: inv.bron.soort, tekst: inv.bron.tekst };
}

const duizend = (euro) => Math.round(euro / 1000);

/** Het cluster zoals het in GF_DATA komt. */
export function maakCluster(gfGemeente, meta, inzet) {
  const euro = gfGemeente.clusters[CLUSTER];
  assert.equal(typeof euro, 'number', `${gfGemeente.code}: geen bedrag voor ${CLUSTER}`);
  const c = { naam: CLUSTER, rijk2026: duizend(euro) };
  for (const [j, v] of Object.entries(inzet?.jaren ?? {})) c[`inzet${j}`] = v;
  c.duiding = `Rijksverdeling volgens het rekenmodel bij de ${meta.naam.toLowerCase().replace(' gemeentefonds', '')}`
    + ` (uitkeringsjaar ${meta.uitkeringsjaar}); inzet = netto lasten min baten op de taakvelden 6.3–6.5`
    + (inzet ? `, volgens ${inzet.tekst}` : '');
  c.bron = {
    // De titel zoals rijksoverheid.nl hem geeft, met de versie (de september-
    // circulaire 2026 kwam opnieuw uit als versie 23-9-2026).
    document: meta.titel ?? `Rekenmodel ${meta.naam.replace(' gemeentefonds', '')} — uitkeringsjaar ${meta.uitkeringsjaar} en verder`,
    url: meta.bestand, pagina: meta.pagina, uitgegeven: meta.uitgegeven,
    blad: meta.blad, rij: gfGemeente.rij, kolom: gfGemeente.kolom_participatie,
    gemeentecode: gfGemeente.code, bedrag_euro: euro, sha256: meta.sha256,
    opgehaald: meta.opgehaald, script: 'scripts/fetch_gf_clusters.py + scripts/genereer_werk_gf.mjs',
  };
  c.noot = 'De clusterverdeling is een rekenkundige verdeelsleutel binnen de algemene uitkering, '
    + 'geen geoormerkt budget. Rijk 2026 en inzet slaan op verschillende jaren.';
  return c;
}

/** Past de financiën van één gemeente aan. Geeft {fin, actie}. Muteert niet. */
export function pasToe(fin, gfGemeente, meta) {
  const f = structuredClone(fin);
  const nieuw = maakCluster(gfGemeente, meta, inzetPerJaar(f));
  const gf = f.GF_DATA ?? {};
  const clusters = Array.isArray(gf.clusters) ? gf.clusters : [];
  const i = clusters.findIndex((c) => /participatie/i.test(c.naam));
  if (i >= 0 && !clusters[i].bron) {
    // Met de hand ingevuld (Woudenberg): niet overschrijven, wel toetsen —
    // álle handmatige clusters, tegen hetzelfde blad van dezelfde circulaire.
    toetsHandmatig(clusters, gfGemeente, meta);
    return { fin: f, actie: `handmatige clusters getoetst tegen ${meta.circulaire} (Participatie ${nieuw.rijk2026})` };
  }
  if (i >= 0) clusters[i] = nieuw; else clusters.push(nieuw);
  f.GF_DATA = { ...gf, clusters };
  return { fin: f, actie: `Participatie ${nieuw.rijk2026}` };
}

/** Elk handmatig cluster (zonder bron) = bedrag uit de circulaire, × € 1.000.
 *  Noemt alle afwijkingen tegelijk, zodat overnemen in één keer kan. */
export function toetsHandmatig(clusters, gfGemeente, meta) {
  const fout = [];
  for (const c of clusters) {
    if (c.bron) continue;
    const euro = gfGemeente.clusters[c.naam];
    if (typeof euro !== 'number') fout.push(`'${c.naam}' staat niet in ${meta.blad}`);
    else if (c.rijk2026 !== duizend(euro)) fout.push(`${c.naam}: rijk2026 ${c.rijk2026} ≠ ${duizend(euro)}`);
  }
  if (fout.length) {
    throw new Error(`${gfGemeente.code}: handmatige clusters wijken af van ${meta.circulaire} `
      + `(${meta.blad}, rij ${gfGemeente.rij}): ${fout.join('; ')}`);
  }
}

// ── Lezen en schrijven ────────────────────────────────────────────────────

function leesJson(pad) {
  return JSON.parse(readFileSync(WORTEL + pad, 'utf8'));
}

function maakPatch(exp) {
  const gf = leesJson(BRON);
  if (gf.schema !== SCHEMA) throw new Error(`${BRON}: schema ${gf.schema}, verwacht ${SCHEMA} — draai scripts/fetch_gf_clusters.py`);
  if (gf.metadata.uitkeringsjaar !== UITKERINGSJAAR) {
    throw new Error(`${BRON}: ${gf.metadata.naam} gaat over uitkeringsjaar ${gf.metadata.uitkeringsjaar}, `
      + `maar het veld heet rijk${UITKERINGSJAAR}. Maak eerst het veld (app, cijferlib, dit script) algemeen.`);
  }
  meld(`bron: ${gf.metadata.naam} (${gf.metadata.keuze}, ${gf.metadata.uitgegeven}), sha256 ${gf.metadata.sha256.slice(0, 12)}…`);
  const iv3Index = leesJson('data/iv3/index.json');
  const codes = Object.fromEntries(iv3Index.gemeenten.filter((g) => g.slug).map((g) => [g.slug, g.code]));
  const patch = nieuwePatch('genereer_werk_gf',
    `Cluster Participatie uit ${gf.metadata.naam} (${BRON}, sha256 ${gf.metadata.sha256.slice(0, 12)})`);
  for (const [slug, { manifest, fin }] of Object.entries(exp.gemeenten)) {
    const rij = gf.gemeenten[slug];
    if (!rij) throw new Error(`${slug}: staat niet in ${BRON} — draai scripts/fetch_gf_clusters.py`);
    // Twee sleutels moeten kloppen: slug én CBS-code. Anders liever stoppen
    // dan de rijksverdeling van een andere gemeente hier neerzetten.
    if (rij.code !== codes[slug]) throw new Error(`${slug}: code ${rij.code} in data/gf ≠ ${codes[slug]} in data/iv3/index.json`);
    const { fin: nieuw, actie } = pasToe(fin, rij, gf.metadata);
    meld(`${slug}: ${actie}`);
    voegToe(patch, slug, { fin, manifest }, { fin: nieuw, manifest });
  }
  return patch;
}

// ── Zelftest ──────────────────────────────────────────────────────────────

function zelftest() {
  const meta = {
    circulaire: 'septembercirculaire-2026', naam: 'Septembercirculaire gemeentefonds 2026', uitkeringsjaar: 2026,
    uitgegeven: '2026-09-15', blad: 'AU per cluster 2026', bestand: 'https://x/rekenmodel.ods',
    pagina: 'https://x/', sha256: 'abc', opgehaald: '2026-11-29',
  };
  const rij = (euro, overig = {}) => ({ code: 'GM0351', rij: 146, kolom_participatie: 'E', clusters: { Participatie: euro, ...overig } });
  const eigen = {
    TV_DATA: { '6.3': { l: [2400, 2300], b: [1100, 1000] }, '6.4': { l: [200, 150], b: [0, 0] }, '6.5': { l: [120, 80], b: [0, 0] } },
    TV_KOLOM: { rek2025: 0, rek2024: 1 },
  };

  // 1. Inzet = netto 6.3–6.5 per rekeningjaar, nieuwste eerst.
  assert.deepEqual(inzetPerJaar(eigen).jaren, { 2025: 1620, 2024: 1530 });
  // 2. Geen GF_DATA: alleen clusters, géén ramingen/realisatie.
  const r1 = pasToe(eigen, rij(1490609.3), meta);
  assert.deepEqual(Object.keys(r1.fin.GF_DATA), ['clusters']);
  const c = r1.fin.GF_DATA.clusters[0];
  assert.equal(c.rijk2026, 1491);
  assert.equal(c.inzet2025, 1620);
  assert.equal(c.bron.rij, 146);
  assert.equal(c.bron.bedrag_euro, 1490609.3);
  assert.equal('GF_DATA' in eigen, false, 'de invoer hoort ongemoeid te blijven');
  // 3. Bestaande GF_DATA met lege clusters: alleen het cluster erbij.
  const r2 = pasToe({ ...eigen, GF_DATA: { ramingen: [], realisatie: {}, clusters: [] } }, rij(4008574.33), meta);
  assert.deepEqual(Object.keys(r2.fin.GF_DATA), ['ramingen', 'realisatie', 'clusters']);
  assert.equal(r2.fin.GF_DATA.clusters.length, 1);
  // 4. Twee keer draaien = hetzelfde (geen tweede cluster).
  const r3 = pasToe(r2.fin, rij(4008574.33), meta);
  assert.deepEqual(r3.fin, r2.fin);
  // 5. Handmatige clusters (Woudenberg): getoetst, niet overschreven — alle,
  //    niet alleen Participatie.
  const hand = { ...eigen, GF_DATA: { clusters: [
    { naam: 'Onderwijs', rijk2026: 2065, inzet2025: 1326 },
    { naam: 'Participatie', rijk2026: 1551, inzet2025: 1620, duiding: 'x' }] } };
  assert.deepEqual(pasToe(hand, rij(1550749.69, { Onderwijs: 2065112.67 }), meta).fin, hand);
  assert.throws(() => pasToe(hand, rij(1490609.3, { Onderwijs: 2065112.67 }), meta), /Participatie: rijk2026 1551 ≠ 1491/);
  // Participatie klopt, een ander cluster niet (oude circulaire): ook stoppen.
  assert.throws(() => pasToe(hand, rij(1550749.69, { Onderwijs: 1944145.64 }), meta), /Onderwijs: rijk2026 2065 ≠ 1944/);
  // Een handmatig cluster dat niet in het blad staat: stoppen, niet overslaan.
  assert.throws(() => pasToe(hand, rij(1550749.69), meta), /'Onderwijs' staat niet in/);
  // 6. Zonder werk-cijfers: wel de rijksverdeling, geen inzet.
  const r4 = pasToe({}, rij(1119985.55), meta);
  assert.equal(r4.fin.GF_DATA.clusters[0].rijk2026, 1120);
  assert.equal('inzet2025' in r4.fin.GF_DATA.clusters[0], false);
  // 7. Iv3 als bron als er geen eigen taakvelden zijn.
  const iv3 = { WERK_IV3: { kolommen: { rek2025: 0 }, taakvelden: { '6.3': { l: [10], b: [4] } }, bron: {} } };
  const i3 = inzetPerJaar(iv3);
  assert.equal(i3.soort, 'iv3');
  assert.deepEqual(i3.jaren, { 2025: 6 });
  console.log('zelftest geslaagd');
}

// ── Ingang ────────────────────────────────────────────────────────────────

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const arg = process.argv.slice(2);
  if (arg.includes('--zelftest')) {
    zelftest();
  } else if (arg.includes('--patch') || arg.includes('--controleer')) {
    const patch = maakPatch(await leesExport());
    const n = Object.keys(patch.gemeenten).length;
    if (arg.includes('--controleer')) {
      meld(n ? `Niet actueel: ${Object.keys(patch.gemeenten).join(', ')}` : 'GF_DATA (cluster Participatie) is actueel.');
      if (n) process.exitCode = 1;
    } else {
      meld(n ? `Patch voor ${n} gemeente(n).` : 'Alles actueel; lege patch.');
      schrijfPatch(patch);
    }
  } else {
    meld('Gebruik: --patch, --controleer of --zelftest.');
    process.exitCode = 2;
  }
}
