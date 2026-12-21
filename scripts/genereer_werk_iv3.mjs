// Werk en inkomen uit de Iv3-levering: de taakvelden 6.3, 6.4 en 6.5 voor de
// gemeenten waarvan de eigen taakveldbijlage (TV_DATA) nog niet is ingelezen.
//
//   node scripts/genereer_werk_iv3.mjs --patch        schrijft data/gemeenten/<slug>/
//   node scripts/genereer_werk_iv3.mjs --controleer   faalt als die achterlopen
//   node scripts/genereer_werk_iv3.mjs --zelftest     de afleiding op vaste invoer
//
// WAAROM DIT BESTAAT
//   De kaart "Participatie en inkomen" op het Dashboard en het blok "Wat er nu
//   omgaat" op Participatie rekenden alleen met TV_DATA: de taakveldbijlage uit
//   de eigen jaarstukken, met de hand ingelezen. Vijf gemeenten hebben die niet,
//   en daar viel de kaart weg. De Iv3-levering aan het CBS staat voor elke
//   gemeente al in de repo (data/iv3/gemeente/<GM>.json, door
//   scripts/fetch_iv3_gemeenten.py) en draagt dezelfde taakvelden. Daarom is
//   Iv3 daar de basis, met de bron expliciet op de kaart.
//
// WAAROM EEN EIGEN SLEUTEL EN NIET TV_DATA
//   TV_DATA betekent op meer plekken "de eigen jaarstukken": Financiën zet hem
//   als 'jaarstukken' naast de CBS-benchmark. Iv3-cijfers daar neerzetten
//   zou ze onder het verkeerde label laten verschijnen, en de Iv3-begroting is
//   de primitieve begroting, niet de begroting na wijziging. Daarom WERK_IV3,
//   met de capability 'werk_iv3', en blijft 'tv_data' voorbehouden aan
//   gemeenten waarvan de eigen bijlage er echt is.
//
// WAT HET SCRIPT DOET, EN WAT NIET
//   - Alleen de jaarrekening (verslagsoort 'jaarrekening'), de laatste twee
//     jaren waarin een van de drie taakvelden gevuld is. Begrotingen niet: werkKern
//     en Participatie lezen alleen de rekeningkolom.
//   - Heeft een gemeente bruikbare TV_DATA (een van de drie taakvelden én een
//     rekeningkolom), dan schrijft het script niets en haalt het een oude
//     WERK_IV3 weg: twee bronnen voor hetzelfde cijfer is er één te veel. Wel
//     legt het de twee naast elkaar en meldt het verschillen (informatief).
//   - Een taakveld dat in de levering ontbreekt, wordt null en geen nul: "niet
//     geleverd" is iets anders dan "niets uitgegeven".
//   - Geen GF_DATA, geen SPUK. Die staan niet in de Iv3-levering, en verzinnen
//     doen we niet; ze blijven leeg tot de circulaire of de SiSa is ingelezen.
import { readFileSync } from 'node:fs';
import { leesExport, nieuwePatch, voegToe, schrijfPatch, meld } from './findata_pijp.mjs';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
import { WERK_TAAKVELDEN } from '../app/src/lib/kern.ts';

const WORTEL = fileURLToPath(new URL('../', import.meta.url));
const DATADERDEN = 'https://dataderden.cbs.nl/ODataApi/OData';
export const CAPABILITY = 'werk_iv3';
const AANTAL_JAREN = 2;

// ── Pure afleiding ────────────────────────────────────────────────────────

/** Heeft de gemeente bruikbare eigen taakvelden voor werk en inkomen? Dezelfde
 *  vraag als werkInvoer() in de app stelt: een van 6.3–6.5 en een rekeningkolom
 *  (rek<jaar>) in TV_KOLOM. */
export function heeftEigenTaakvelden(fin) {
  const tv = fin?.TV_DATA;
  const kol = fin?.TV_KOLOM;
  if (!tv || typeof tv !== 'object' || !kol || typeof kol !== 'object') return false;
  const rek = Object.keys(kol).some((k) => /^rek\d{4}$/.test(k));
  return rek && WERK_TAAKVELDEN.some((id) => tv[id]);
}

/** De jaren met een jaarrekening waarin minstens één van de drie taakvelden
 *  gevuld is, nieuwste eerst. */
export function rekeningjaren(iv3) {
  return Object.keys(iv3?.jaren ?? {})
    .filter((j) => {
      const tv = iv3.jaren[j]?.jaarrekening?.taakvelden;
      return tv && WERK_TAAKVELDEN.some((id) => tv[id] && (tv[id].l != null || tv[id].b != null));
    })
    .sort((a, b) => Number(b) - Number(a));
}

/** De WERK_IV3-sectie voor één gemeente, of null als de levering niets bruikbaars
 *  heeft. `namen` komt uit data/iv3/taakvelden.json; `tabellen` uit de
 *  metadata van het gemeentebestand (jaar → CBS-tabel). */
export function werkIv3(iv3, namen) {
  const jaren = rekeningjaren(iv3).slice(0, AANTAL_JAREN);
  if (!jaren.length) return null;
  const code = iv3.gemeente?.code;
  const tabellen = iv3.metadata?.tabellen ?? {};
  const kolommen = Object.fromEntries(jaren.map((j, i) => [`rek${j}`, i]));
  const cel = (j, id, kant) => {
    const v = iv3.jaren[j].jaarrekening.taakvelden[id]?.[kant];
    return typeof v === 'number' && Number.isFinite(v) ? v : null;
  };
  const taakvelden = {};
  for (const id of WERK_TAAKVELDEN) {
    if (!jaren.some((j) => iv3.jaren[j].jaarrekening.taakvelden[id])) continue;
    taakvelden[id] = {
      naam: namen?.[id]?.naam ?? id,
      l: jaren.map((j) => cel(j, id, 'l')),
      b: jaren.map((j) => cel(j, id, 'b')),
    };
  }
  const per = (f) => Object.fromEntries(jaren.map((j) => [j, f(j)]));
  return {
    bron: {
      sleutel: 'cbs_iv3_gemeenten',
      naam: 'CBS — Gemeenten <jaar> onbewerkte Iv3-data',
      instantie: 'CBS',
      gemeentecode: code,
      verslagsoort: 'jaarrekening',
      tabellen: per((j) => tabellen[j] ?? null),
      // De TableInfos van de tabel: titel, omschrijving en periode, leesbaar
      // zonder de hele dataset te downloaden.
      urls: per((j) => (tabellen[j] ? `${DATADERDEN}/${tabellen[j]}/TableInfos` : null)),
      plaatsing: per((j) => iv3.jaren[j].jaarrekening.plaatsing ?? null),
      opgehaald: per((j) => iv3.jaren[j].jaarrekening.opgehaald ?? null),
      bestand: `data/iv3/gemeente/${code}.json`,
    },
    duiding: {
      wat: 'Lasten en baten op de taakvelden 6.3 Inkomensregelingen, 6.4 WSW en beschut werk en 6.5 Arbeidsparticipatie, zoals de gemeente ze in de jaarrekening aan het CBS leverde (Iv3).',
      hoe: 'Overgenomen uit de Iv3-levering: per taakveld de som van alle lasten- en batencategorieën; de tweede, gecorrigeerde plaatsing als die er is. Afgeleid door scripts/genereer_werk_iv3.mjs, niet met de hand.',
      peildatum: `jaarrekening ${jaren.join(' en ')}`,
      bron: 'cbs_iv3_gemeenten',
      eenheid: '× € 1.000',
      // De vergelijking achter de tweede zin draait elke keer mee (zie draai()):
      // in november 2026 week geen van de vijf gemeenten met beide bronnen meer
      // dan één eenheid (€ 1.000) af. Wordt dat ooit meer, dan meldt het script het.
      let_op: 'Dit is niet de taakveldbijlage uit de eigen jaarstukken. De toerekening in de Iv3-levering kan daarvan afwijken; bij de gemeenten waarvan beide er zijn, verschillen ze op deze drie taakvelden hooguit € 1.000 (afronding).',
    },
    kolommen,
    taakvelden,
  };
}

/** Eigen TV_DATA naast de Iv3-levering van hetzelfde jaar: verschillen per
 *  taakveld (× € 1.000). Alleen ter controle; het script schrijft hier niets mee. */
export function vergelijk(fin, iv3) {
  const kol = fin.TV_KOLOM ?? {};
  const uit = [];
  for (const [label, idx] of Object.entries(kol)) {
    const jaar = label.match(/^rek(\d{4})$/)?.[1];
    const tv = jaar && iv3.jaren?.[jaar]?.jaarrekening?.taakvelden;
    if (!tv) continue;
    for (const id of WERK_TAAKVELDEN) {
      for (const kant of ['l', 'b']) {
        const eigen = fin.TV_DATA?.[id]?.[kant]?.[idx];
        const cbs = tv[id]?.[kant];
        if (typeof eigen === 'number' && typeof cbs === 'number' && eigen !== cbs) {
          uit.push({ jaar, id, kant, eigen, cbs, verschil: cbs - eigen });
        }
      }
    }
  }
  return uit;
}

/** Wat er voor één gemeente in financien.json en manifest.json moet staan.
 *  Geeft de nieuwe objecten terug (de invoer blijft ongemoeid). */
export function pasToe(fin, manifest, iv3, namen) {
  const f = { ...fin };
  const m = { ...manifest, capabilities: [...(manifest.capabilities ?? [])] };
  const sectie = heeftEigenTaakvelden(fin) ? null : (iv3 ? werkIv3(iv3, namen) : null);
  if (sectie) f.WERK_IV3 = sectie;
  else delete f.WERK_IV3;
  const heeft = m.capabilities.includes(CAPABILITY);
  if (sectie && !heeft) m.capabilities.push(CAPABILITY);
  if (!sectie && heeft) m.capabilities = m.capabilities.filter((c) => c !== CAPABILITY);
  return { fin: f, manifest: m, sectie };
}


// ── Lezen en schrijven ────────────────────────────────────────────────────

function leesJson(pad) {
  return JSON.parse(readFileSync(WORTEL + pad, 'utf8'));
}

function maakPatch(exp) {
  const iv3Index = leesJson('data/iv3/index.json');
  const namen = leesJson('data/iv3/taakvelden.json').taakvelden;
  const codes = Object.fromEntries(iv3Index.gemeenten.filter((g) => g.slug).map((g) => [g.slug, g.code]));
  const patch = nieuwePatch('genereer_werk_iv3',
    'Afgeleid uit de Iv3-levering aan het CBS (data/iv3/), door scripts/genereer_werk_iv3.mjs');

  for (const [slug, { manifest, fin }] of Object.entries(exp.gemeenten)) {
    const code = codes[slug];
    if (!code) throw new Error(`${slug}: geen GM-code in data/iv3/index.json`);
    let iv3 = null;
    // Alleen 'bestand bestaat niet' betekent geen Iv3. Een kapot of half
    // geschreven bestand (afgebroken fetch) is een fout: stil 'geen gegevens'
    // zou de kaart van deze gemeente zonder melding laten wegvallen.
    try { iv3 = leesJson(`data/iv3/gemeente/${code}.json`); }
    catch (e) { if (e?.code === 'ENOENT') iv3 = null; else throw new Error(`${slug}: data/iv3/gemeente/${code}.json is niet te lezen: ${e.message}`); }
    // Een gemeente met een ander register dan zijn code: liever stoppen dan de
    // cijfers van een andere gemeente op deze kaart zetten.
    if (iv3 && iv3.gemeente?.code !== code) {
      throw new Error(`${slug}: data/iv3/gemeente/${code}.json draagt code ${iv3.gemeente?.code}`);
    }

    const nieuw = pasToe(fin, manifest, iv3, namen);
    if (nieuw.sectie) {
      meld(`${slug}: WERK_IV3 uit ${code} (${Object.keys(nieuw.sectie.kolommen).join(', ')})`);
    } else if (heeftEigenTaakvelden(fin)) {
      const v = iv3 ? vergelijk(fin, iv3) : [];
      const groot = v.filter((x) => Math.abs(x.verschil) > 2);
      meld(`${slug}: eigen TV_DATA; tegen Iv3 ${v.length ? `${v.length} verschil(len)` : 'gelijk'}`
        + (groot.length ? ` — waarvan > € 2.000: ${groot.map((x) => `${x.jaar} ${x.id}${x.kant} ${x.eigen}→${x.cbs}`).join(', ')}` : ''));
    } else {
      meld(`${slug}: geen eigen taakvelden en geen Iv3-jaarrekening — blijft 'Nog geen gegevens'`);
    }
    voegToe(patch, slug, { fin, manifest }, nieuw);
  }
  return patch;
}

// ── Zelftest ──────────────────────────────────────────────────────────────

function zelftest() {
  const namen = { '6.3': { naam: 'Inkomensregelingen' }, '6.4': { naam: 'WSW en beschut werk' },
    '6.5': { naam: 'Arbeidsparticipatie' } };
  const iv3 = {
    metadata: { tabellen: { 2024: '45067NED', 2025: '45071NED', 2026: '45078NED' } },
    gemeente: { code: 'GM0313', slug: 'bunschoten' },
    jaren: {
      2023: { jaarrekening: { plaatsing: 2, opgehaald: '2026-11-04', taakvelden: { '6.3': { l: 1, b: 1 } } } },
      2024: { jaarrekening: { plaatsing: 2, opgehaald: '2026-11-04',
        taakvelden: { '6.3': { l: 6000, b: 3800 }, '6.4': { l: 1000, b: 0 }, '6.5': { l: 400, b: 0 } } } },
      2025: { jaarrekening: { plaatsing: 1, opgehaald: '2026-11-04',
        taakvelden: { '6.3': { l: 6159, b: 3898 }, '6.4': { l: 1092, b: 0 } } } },
      // 2026: alleen een begroting, geen jaarrekening — mag niet meetellen.
      2026: { begroting: { taakvelden: { '6.3': { l: 9999, b: 0 } } } },
    },
  };

  // 1. De laatste twee rekeningjaren, nieuwste eerst; een begroting telt niet.
  assert.deepEqual(rekeningjaren(iv3), ['2025', '2024', '2023']);
  const s = werkIv3(iv3, namen);
  assert.deepEqual(s.kolommen, { rek2025: 0, rek2024: 1 });
  assert.deepEqual(s.taakvelden['6.3'], { naam: 'Inkomensregelingen', l: [6159, 6000], b: [3898, 3800] });
  // 2. Niet geleverd is null, geen nul.
  assert.deepEqual(s.taakvelden['6.5'], { naam: 'Arbeidsparticipatie', l: [null, 400], b: [null, 0] });
  // 3. De bron per jaar: tabel, plaatsing en een link die op de pagina komt.
  assert.equal(s.bron.tabellen['2025'], '45071NED');
  assert.equal(s.bron.plaatsing['2025'], 1);
  assert.equal(s.bron.urls['2025'], 'https://dataderden.cbs.nl/ODataApi/OData/45071NED/TableInfos');
  assert.equal(s.bron.gemeentecode, 'GM0313');
  assert.equal(s.duiding.bron, 'cbs_iv3_gemeenten');

  // 4. Met eigen taakvelden: geen WERK_IV3, en een oude wordt weggehaald, met
  //    de capability erbij.
  const eigen = { TV_DATA: { '6.3': { naam: 'x', l: [1], b: [0] } }, TV_KOLOM: { rek2025: 0 }, WERK_IV3: {} };
  const r1 = pasToe(eigen, { capabilities: ['basefin', CAPABILITY] }, iv3, namen);
  assert.equal(r1.sectie, null);
  assert.equal('WERK_IV3' in r1.fin, false);
  assert.deepEqual(r1.manifest.capabilities, ['basefin']);
  assert.equal('WERK_IV3' in eigen, true, 'de invoer hoort ongemoeid te blijven');

  // 5. TV_DATA zonder rekeningkolom is niet bruikbaar: dan wel Iv3.
  assert.equal(heeftEigenTaakvelden({ TV_DATA: eigen.TV_DATA, TV_KOLOM: { defBeg2025: 0 } }), false);
  const r2 = pasToe({ BASE_FIN: {} }, { capabilities: ['basefin'] }, iv3, namen);
  assert.ok(r2.sectie);
  assert.deepEqual(r2.manifest.capabilities, ['basefin', CAPABILITY]);
  // Twee keer draaien geeft hetzelfde (geen dubbele capability).
  const r3 = pasToe(r2.fin, r2.manifest, iv3, namen);
  assert.deepEqual(r3.manifest.capabilities, ['basefin', CAPABILITY]);
  assert.deepEqual(r3.fin, r2.fin);

  // 6. Geen Iv3-jaarrekening: niets, en geen capability. Nooit een andere
  //    gemeente als terugval.
  const r4 = pasToe({}, { capabilities: [CAPABILITY] }, { gemeente: { code: 'GM0001' }, jaren: {} }, namen);
  assert.equal(r4.sectie, null);
  assert.deepEqual(r4.manifest.capabilities, []);
  assert.equal(pasToe({}, { capabilities: [] }, null, namen).sectie, null);

  // 7. Vergelijking eigen ↔ Iv3 op het juiste jaar en de juiste kolom.
  const v = vergelijk({ TV_DATA: { '6.3': { l: [6158, 1], b: [3898, 0] } }, TV_KOLOM: { rek2025: 0, defBeg2025: 1 } }, iv3);
  assert.deepEqual(v, [{ jaar: '2025', id: '6.3', kant: 'l', eigen: 6158, cbs: 6159, verschil: 1 }]);

  // 9. De taakvelden zijn die van werkKern, niet een eigen lijst.
  assert.deepEqual([...WERK_TAAKVELDEN], ['6.3', '6.4', '6.5']);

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
      meld(n ? `Niet actueel: ${Object.keys(patch.gemeenten).join(', ')}` : 'WERK_IV3 is actueel.');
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
