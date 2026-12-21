// BUIG: het definitieve rijksbudget per gemeente in de SiSa-regel G2
// (SPUK_DATA) van elke gemeente, uit data/buig/budgetten.json.
//
//   node scripts/genereer_buig.mjs --patch        schrijft data/gemeenten/<slug>/
//   node scripts/genereer_buig.mjs --controleer   faalt als die achterlopen
//   node scripts/genereer_buig.mjs --zelftest     de afleiding op vaste invoer
//
// WAAROM DIT BESTAAT
//   De G2-regel (Gebundelde uitkering, BUIG) stond bij Baarn, Bunnik, De Bilt,
//   Soest en Woerden zonder rijksbijdrage, en bij Amersfoort, Bunschoten,
//   Eemnes en Leusden helemaal niet. Alleen Woudenberg had het budget, met de
//   hand uit haar jaarstukken 2025. SZW publiceert de definitieve budgetten
//   per gemeente; scripts/fetch_buig_budgetten.py haalt die van
//   open.overheid.nl en schrijft data/buig/budgetten.json (document, jaar,
//   URL, sha256).
//
// WAT HET SCRIPT DOET, EN WAT NIET
//   - rijksbijdrage = het definitieve totaalbudget (bijstand + LKS) in hele
//     euro's, met budgetjaar, een bron en een noot die zegt waar het vandaan
//     komt. Bestaande velden van de regel (prestatie, doel, een handmatige
//     noot) blijven staan; de eigen zin van dit script wordt bij een
//     volgende run vervangen, niet nog eens aangeplakt.
//   - besteed en restant blijven leeg (null). Die horen bij hetzelfde jaar
//     als het budget, en daar is online per gemeente geen bron voor: de
//     SiSa-verantwoording staat in de eigen jaarstukken, en bij uitvoering in
//     een gemeenschappelijke regeling staat het gemeentedeel daar op nul.
//     werkKern() en Participatie.vue tonen een BUIG-resultaat alleen met een
//     restant, dus er verschijnt geen verzonnen tekort of overschot.
//   - Een G2-regel die al besteed of restant heeft maar geen rijksbijdrage,
//     laat het script stoppen: dan is niet te zien of die bedragen bij
//     hetzelfde jaar horen.
//   - Handmatige regels (zonder `bron`, mét rijksbijdrage — Woudenberg, met
//     besteed en restant uit haar jaarstukken) blijven ongemoeid, maar worden
//     getoetst: rijksbijdrage moet gelijk zijn aan het definitieve budget,
//     anders stopt het script.
//   - Het jaar: het budgetjaar in data/buig/budgetten.json moet per gemeente
//     gelijk zijn aan het rekeningjaar dat werkKern gebruikt (werkInvoer →
//     tvKolommen: de hoogste rekeningkolom). Anders stopt het, in plaats van
//     een budget 2026 naast een rekening 2025 te zetten; draai dan
//     fetch_buig_budgetten.py met het juiste --jaar.
//   - Gemeenten zonder SPUK_DATA krijgen een lijst met alleen G2. Hun
//     manifest krijgt géén capability 'spuk': de pagina SPUK's blijft
//     "Nog geen SiSa-detail" tonen, want één regel zonder besteding is geen
//     SiSa-overzicht. Participatie toont het budget wel.
//   - Per gemeente alleen haar eigen rij (op slug én CBS-code
//     uit data/iv3/index.json), alleen in haar eigen financien.json.
import { readFileSync, existsSync } from 'node:fs';
import { leesExport, nieuwePatch, voegToe, schrijfPatch, meld } from './findata_pijp.mjs';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
import { werkInvoer, werkKern } from '../app/src/lib/kern.ts';
import { tvKolommen } from '../app/src/lib/taakvelden.ts';

const WORTEL = fileURLToPath(new URL('../', import.meta.url));
export const BRON = 'data/buig/budgetten.json';
const SCHEMA = 'buig-budgetten/1';
/** Het begin van de zin die dit script in de noot zet. Alles vanaf hier is
 *  van het script en wordt bij een volgende run vervangen. */
export const NOOT_BEGIN = 'Rijksbijdrage = het definitieve BUIG-budget';

// ── Pure afleiding ────────────────────────────────────────────────────────

const euro = (n) => `€ ${String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.')}`;
const datumNl = (iso) => (iso && /^\d{4}-\d{2}-\d{2}/.test(iso) ? iso.slice(0, 10).split('-').reverse().join('-') : null);

/** De noot van dit script, voor een bestaande (SiSa-)regel of een nieuwe. */
export function maakNoot(rij, meta, bestaand) {
  const pub = datumNl(meta.openbaarmakingsdatum);
  return `${NOOT_BEGIN} ${meta.jaar} volgens SZW ("${meta.pdf?.titel ?? meta.titel}"`
    + `${pub ? `, gepubliceerd ${pub}` : ''}), waarvan ${euro(rij.lks)} loonkostensubsidie.`
    + ` Besteed en restant over ${meta.jaar} blijven leeg: die staan per gemeente alleen in de`
    + ' SiSa-bijlage van de eigen jaarstukken, en bij uitvoering via een gemeenschappelijke regeling'
    + ' staat het gemeentedeel daar op nul.'
    + (bestaand ? ' De overige gegevens van deze regel komen uit die SiSa-bijlage en kunnen over een ander jaar gaan.' : '');
}

/** De handmatige noot zonder de zin van dit script. */
export function handNoot(noot) {
  if (typeof noot !== 'string') return '';
  const i = noot.indexOf(NOOT_BEGIN);
  return (i >= 0 ? noot.slice(0, i) : noot).trim();
}

export function maakBron(rij, meta, regel) {
  return {
    // 'toegevoegd': de regel komt helemaal van dit script; 'aangevuld': een
    // SiSa-regel uit de eigen jaarstukken waarin alleen het budget is gezet.
    regel,
    document: meta.titel, uitgever: meta.uitgever, jaar: meta.jaar,
    url: meta.url, pagina: meta.pid, document_id: meta.document_id,
    pdf: meta.pdf ? { titel: meta.pdf.titel, url: meta.pdf.url, sha256: meta.pdf.sha256 } : null,
    uitgegeven: meta.openbaarmakingsdatum, blad: meta.blad, rij: rij.rij, gemeentecode: rij.code,
    totaal_exact: rij.totaal_exact, lks: rij.lks, overig: rij.overig,
    sha256: meta.sha256, opgehaald: meta.opgehaald,
    script: 'scripts/fetch_buig_budgetten.py + scripts/genereer_buig.mjs',
  };
}

/** Een nieuwe G2-regel, in dezelfde vorm als bij Bunnik, De Bilt en Soest. */
export function nieuweG2(rij, meta) {
  return {
    code: 'G2', dept: 'SZW', type: 'budget', looptijd: 'jaarlijks',
    naam: 'Gebundelde uitkering (BUIG)',
    doel: 'Bijstandsuitkeringen, IOAW, IOAZ, Bbz-levensonderhoud en loonkostensubsidie',
    thema: 'participatie',
    rijksbijdrage: rij.totaal, besteed: null, cumulatief: null, restant: null,
    eind: 'nvt', budgetjaar: meta.jaar,
    noot: maakNoot(rij, meta, false),
    bron: maakBron(rij, meta, 'toegevoegd'),
  };
}

/** Past de financiën van één gemeente aan. Geeft {fin, actie}. Muteert niet. */
export function pasToe(fin, rij, meta) {
  const f = structuredClone(fin);
  const lijst = Array.isArray(f.SPUK_DATA) ? f.SPUK_DATA : null;
  const i = lijst ? lijst.findIndex((r) => r.code === 'G2') : -1;
  if (lijst && lijst.filter((r) => r.code === 'G2').length > 1) throw new Error(`${rij.code}: meer dan één G2-regel`);
  const oud = i >= 0 ? lijst[i] : null;

  if (oud && !oud.bron && oud.rijksbijdrage != null) {
    // Met de hand ingevuld (Woudenberg): niet overschrijven, wel toetsen.
    if (oud.rijksbijdrage !== rij.totaal) {
      throw new Error(`${rij.code}: handmatige G2 heeft rijksbijdrage ${oud.rijksbijdrage}, `
        + `maar ${meta.titel} zegt ${rij.totaal} (rij ${rij.rij}). Eerst uitzoeken welke klopt.`);
    }
    return { fin: f, actie: `handmatige G2 getoetst: rijksbijdrage ${oud.rijksbijdrage} = ${meta.titel}` };
  }
  if (oud && !oud.bron && (oud.besteed != null || oud.restant != null)) {
    throw new Error(`${rij.code}: G2 heeft besteed/restant (${oud.besteed}/${oud.restant}) maar geen rijksbijdrage; `
      + `onbekend of die bij ${meta.jaar} horen. Met de hand nakijken.`);
  }

  if (!oud) {
    const nieuw = nieuweG2(rij, meta);
    f.SPUK_DATA = [...(lijst ?? []), nieuw];
    return { fin: f, actie: `G2 toegevoegd: rijksbijdrage ${rij.totaal}` };
  }
  const regel = oud.bron?.regel === 'toegevoegd' ? 'toegevoegd' : 'aangevuld';
  const hand = handNoot(oud.noot);
  const noot = [hand, maakNoot(rij, meta, regel === 'aangevuld')].filter(Boolean).join(' ');
  lijst[i] = {
    ...oud, rijksbijdrage: rij.totaal, besteed: oud.besteed ?? null, restant: null,
    budgetjaar: meta.jaar, noot, bron: maakBron(rij, meta, regel),
  };
  return { fin: f, actie: `G2 bijgewerkt: rijksbijdrage ${rij.totaal}` };
}

/** Het rekeningjaar van werkKern moet het budgetjaar zijn. */
export function toetsJaar(slug, fin, meta) {
  const inv = werkInvoer(fin);
  if (!inv) throw new Error(`${slug}: werkKern heeft geen rekeningjaar (geen taakvelden 6.3–6.5); niet te toetsen`);
  if (inv.kol.jaar !== String(meta.jaar)) {
    throw new Error(`${slug}: werkKern rekent met ${inv.kol.jaar} (${inv.bron.tekst}), maar ${BRON} gaat over `
      + `${meta.jaar}. Draai python3 -I scripts/fetch_buig_budgetten.py --jaar ${inv.kol.jaar}.`);
  }
}

// ── Lezen en schrijven ────────────────────────────────────────────────────

function leesJson(pad) {
  return JSON.parse(readFileSync(WORTEL + pad, 'utf8'));
}

function maakPatch(exp) {
  if (!existsSync(WORTEL + BRON)) throw new Error(`${BRON} ontbreekt — draai python3 -I scripts/fetch_buig_budgetten.py --jaar <rekeningjaar>`);
  const buig = leesJson(BRON);
  if (buig.schema !== SCHEMA) throw new Error(`${BRON}: schema ${buig.schema}, verwacht ${SCHEMA}`);
  const meta = buig.metadata;
  meld(`bron: ${meta.titel} (${meta.keuze}, ${meta.openbaarmakingsdatum}), sha256 ${meta.sha256.slice(0, 12)}…`);
  const iv3Index = leesJson('data/iv3/index.json');
  const codes = Object.fromEntries(iv3Index.gemeenten.filter((g) => g.slug).map((g) => [g.slug, g.code]));
  const patch = nieuwePatch('genereer_buig',
    `BUIG-budget (SiSa G2) uit ${meta.titel} (${BRON}, sha256 ${meta.sha256.slice(0, 12)})`);
  for (const [slug, { manifest, fin }] of Object.entries(exp.gemeenten)) {
    const rij = buig.gemeenten[slug];
    if (!rij) throw new Error(`${slug}: staat niet in ${BRON} — draai scripts/fetch_buig_budgetten.py`);
    // Twee sleutels moeten kloppen: slug én CBS-code. Anders liever stoppen
    // dan het budget van een andere gemeente hier neerzetten.
    if (!codes[slug] || rij.code !== codes[slug]) {
      throw new Error(`${slug}: code ${rij.code} in ${BRON} ≠ ${codes[slug]} in data/iv3/index.json`);
    }
    toetsJaar(slug, fin, meta);
    const { fin: nieuw, actie } = pasToe(fin, rij, meta);
    meld(`${slug}: ${actie}`);
    voegToe(patch, slug, { fin, manifest }, { fin: nieuw, manifest });
  }
  return patch;
}

// ── Zelftest ──────────────────────────────────────────────────────────────

function zelftest() {
  const meta = {
    jaar: 2025, titel: 'Specificatie definitieve budgetten bijstand en LKS 2025',
    uitgever: 'ministerie van Sociale Zaken en Werkgelegenheid', keuze: 'zoek-api',
    document_id: '491b', url: 'https://open.overheid.nl/documenten/491b/zip', pid: 'https://open.overheid.nl/documenten/491b',
    openbaarmakingsdatum: '2026-09-30', blad: 'Data', sha256: 'abc', opgehaald: '2026-11-29',
    pdf: { titel: 'Definitieve budgetten 2025', url: 'https://open.overheid.nl/documenten/823f/pdf', sha256: 'def' },
  };
  const rij = (totaal, code = 'GM0351') => ({ code, rij: 101, totaal, totaal_exact: totaal - 0.4, lks: 250192, overig: totaal - 250192 });

  // 1. Geen SPUK_DATA: een lijst met alleen G2, besteed/restant leeg.
  const r1 = pasToe({ BASE_FIN: {} }, rij(1592852, 'GM0317'), meta);
  assert.equal(r1.fin.SPUK_DATA.length, 1);
  const g = r1.fin.SPUK_DATA[0];
  assert.equal(g.code, 'G2');
  assert.equal(g.rijksbijdrage, 1592852);
  assert.equal(g.besteed, null);
  assert.equal(g.restant, null);
  assert.equal(g.budgetjaar, 2025);
  assert.equal(g.bron.gemeentecode, 'GM0317');
  assert.match(g.noot, /^Rijksbijdrage = het definitieve BUIG-budget 2025 volgens SZW \("Definitieve budgetten 2025", gepubliceerd 30-09-2026\), waarvan € 250\.192 loonkostensubsidie\./);
  assert.doesNotMatch(g.noot, /ander jaar/);
  // 2. Twee keer draaien = hetzelfde.
  assert.deepEqual(pasToe(r1.fin, rij(1592852, 'GM0317'), meta).fin, r1.fin);
  // 3. Bestaande SiSa-regel zonder bedragen (Baarn): rijksbijdrage erbij, de
  //    handmatige noot en de prestatie blijven, de eigen zin komt erachter.
  const sisa = { SPUK_DATA: [
    { code: 'M16', rijksbijdrage: 1, besteed: 2 },
    { code: 'G2', naam: 'Gebundelde uitkering (BUIG)', rijksbijdrage: null, besteed: null, cumulatief: null,
      restant: null, prestatie: 'Via BBS', noot: 'Gemeentedeel op nul.', eind: 'nvt' }] };
  const r3 = pasToe(sisa, rij(6814058, 'GM0308'), meta);
  const g3 = r3.fin.SPUK_DATA[1];
  assert.equal(g3.rijksbijdrage, 6814058);
  assert.equal(g3.prestatie, 'Via BBS');
  assert.ok(g3.noot.startsWith('Gemeentedeel op nul. Rijksbijdrage = het definitieve BUIG-budget 2025'), g3.noot);
  assert.match(g3.noot, /ander jaar/);
  assert.deepEqual(r3.fin.SPUK_DATA[0], sisa.SPUK_DATA[0], 'andere regelingen blijven ongemoeid');
  assert.equal(sisa.SPUK_DATA[1].rijksbijdrage, null, 'de invoer hoort ongemoeid te blijven');
  // 4. Opnieuw draaien met een ander budget: de eigen zin wordt vervangen, niet aangeplakt.
  const r4 = pasToe(r3.fin, rij(6814000, 'GM0308'), meta);
  assert.equal(r4.fin.SPUK_DATA[1].rijksbijdrage, 6814000);
  assert.equal(r4.fin.SPUK_DATA[1].noot.split(NOOT_BEGIN).length, 2, r4.fin.SPUK_DATA[1].noot);
  assert.deepEqual(pasToe(r4.fin, rij(6814058, 'GM0308'), meta).fin, r3.fin);
  // 5. Handmatige G2 (Woudenberg): getoetst, niet overschreven.
  const wb = { SPUK_DATA: [{ code: 'G2', rijksbijdrage: 2197897, besteed: 2421661, restant: -223764, noot: 'Tekort' }] };
  assert.deepEqual(pasToe(wb, rij(2197897), meta).fin, wb);
  assert.throws(() => pasToe(wb, rij(2197898), meta), /handmatige G2 heeft rijksbijdrage 2197897, maar .* zegt 2197898/);
  // 6. Besteed of restant zonder rijksbijdrage: niet raden bij welk jaar.
  assert.throws(() => pasToe({ SPUK_DATA: [{ code: 'G2', rijksbijdrage: null, besteed: 5 }] }, rij(1), meta), /met de hand/i);
  // Een nul als besteed is ook een bedrag; maar null mag.
  assert.throws(() => pasToe({ SPUK_DATA: [{ code: 'G2', rijksbijdrage: null, besteed: null, restant: 0 }] }, rij(1), meta), /besteed\/restant/);
  // 7. Twee G2-regels: stoppen.
  assert.throws(() => pasToe({ SPUK_DATA: [{ code: 'G2' }, { code: 'G2' }] }, rij(1), meta), /meer dan één G2/);
  // 8. Het jaar moet het rekeningjaar van werkKern zijn.
  const tv = { '6.3': { l: [10], b: [4] } };
  toetsJaar('x', { TV_DATA: tv, TV_KOLOM: { rek2025: 0 } }, meta);
  assert.throws(() => toetsJaar('x', { TV_DATA: tv, TV_KOLOM: { rek2026: 0 } }, meta), /rekent met 2026/);
  assert.throws(() => toetsJaar('x', { TV_DATA: tv, TV_KOLOM: { defBeg2025: 0 } }, meta), /geen rekeningjaar/);
  // Ook via Iv3 (gemeenten zonder eigen taakvelden).
  toetsJaar('x', { WERK_IV3: { kolommen: { rek2025: 0 }, taakvelden: tv, bron: {} } }, meta);
  // 9. Zonder restant toont werkKern geen BUIG-resultaat, ook niet met rijksbijdrage.
  const k = werkKern(tv, tvKolommen({ rek2025: 0 }), null, r1.fin.SPUK_DATA);
  assert.equal(k.buig, null);
  assert.doesNotMatch(k.zin, /BUIG/);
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
      meld(n ? `Niet actueel: ${Object.keys(patch.gemeenten).join(', ')}` : 'SPUK_DATA (G2, BUIG-budget) is actueel.');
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
