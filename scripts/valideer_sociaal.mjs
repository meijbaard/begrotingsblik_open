// Controles over de databestanden van Wmo, Afval, Inclusie, Gezondheid,
// Onderwijs, Vrije tijd, Wonen en Buitenruimte.
// Dezelfde opzet als valideer_jeugd.mjs: een cijfer zonder verantwoording, met
// een dode bronverwijzing of op de verkeerde plek verschijnt hier voordat een
// bestuurder het in een advies overneemt.
//
//   node scripts/valideer_sociaal.mjs            → rapport van alle bevindingen
//   node --test scripts/valideer_sociaal.test.mjs → faalt op elke bevinding
//
// Wat er getoetst wordt:
//   - elk veld heeft een volledige duiding (wat, hoe, peildatum, bron, eenheid)
//     en de bron bestaat in data/sociaal/bronnen.json;
//   - elke reeks in een gebied hoort bij een veld, en elke periode staat in de
//     periodelijst (anders kiest de pagina een jaar dat niet bestaat);
//   - een percentage ligt tussen 0 en 100, een interval omsluit zijn waarde;
//   - een spreiding (waar studenten studeren) gaat alleen over gemeenten die
//     in de cijfers staan, met hele aantallen, en de plaatsen tellen op tot
//     het totaal;
//   - elke dashboardgemeente staat in de cijfers, en heeft een buurtbestand in
//     haar EIGEN map (data/gemeenten/<slug>/), nooit los onder data/sociaal/;
//   - de basisscholen per gemeente staan in haar eigen map, met haar eigen
//     code, en de scholen tellen op tot het totaal;
//   - geen bestand in data/sociaal/ heeft een gemeenteslug in zijn naam (H5:
//     wat over één gemeente gaat, hoort achter de gemeentecheck).
import { readFileSync, existsSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const WORTEL = fileURLToPath(new URL('../', import.meta.url));
const DIR = `${WORTEL}data/sociaal/`;
const DOMEINEN = ['wmo', 'afval', 'inclusie', 'gezondheid', 'onderwijs', 'vrijetijd', 'wonen', 'buitenruimte'];

const bevindingen = [];
const aandachtspunten = [];
const meld = (bestand, waar, detail) => bevindingen.push({ bestand, waar, detail });
const let_op = (bestand, waar, detail) => aandachtspunten.push({ bestand, waar, detail });

const lees = (pad) => {
  if (!existsSync(pad)) return null;
  try { return JSON.parse(readFileSync(pad, 'utf8')); } catch (e) { meld(pad, 'json', String(e)); return null; }
};

const bronnen = new Set((lees(`${DIR}bronnen.json`)?.bronnen ?? []).map((b) => b.sleutel));
if (!bronnen.size) meld('bronnen.json', 'bestand', 'ontbreekt of is leeg');
const begrippen = lees(`${DIR}begrippen.json`);
for (const [k, b] of Object.entries(begrippen?.begrippen ?? {})) {
  if (b.bron && !bronnen.has(b.bron)) meld('begrippen.json', k, `bron '${b.bron}' staat niet in bronnen.json`);
}

function duidingOk(bestand, waar, d) {
  if (!d) return meld(bestand, waar, 'geen duiding');
  for (const k of ['wat', 'hoe', 'peildatum', 'bron', 'eenheid']) {
    if (!d[k] || typeof d[k] !== 'string') meld(bestand, waar, `duiding zonder '${k}'`);
  }
  if (d.bron && !bronnen.has(d.bron)) meld(bestand, waar, `bron '${d.bron}' staat niet in bronnen.json`);
}

const index = lees(`${WORTEL}data/gemeenten/index.json`);
const slugs = (index?.gemeenten ?? []).map((g) => g.slug);
const iv3 = lees(`${WORTEL}data/iv3/index.json`);
const codeVan = Object.fromEntries((iv3?.gemeenten ?? []).filter((g) => g.slug).map((g) => [g.slug, g.code]));

for (const domein of DOMEINEN) {
  const bestand = `${domein}.json`;
  const d = lees(`${DIR}${bestand}`);
  if (!d) { let_op(bestand, 'bestand', 'nog niet opgehaald: python3 scripts/fetch_sociaal.py'); continue; }
  if (d.schema !== 'sociaal-cijfers/1') meld(bestand, 'schema', `onbekend schema '${d.schema}'`);
  if (d.metadata?.domein !== domein) meld(bestand, 'metadata.domein', `'${d.metadata?.domein}' hoort '${domein}' te zijn`);
  const velden = d.metadata?.velden ?? {};
  for (const [k, v] of Object.entries(velden)) {
    duidingOk(bestand, `veld ${k}`, v.duiding);
    if (v.trend) duidingOk(bestand, `veld ${k} (verloop)`, v.trend);
    if (!['hoger', 'lager', null].includes(v.richting)) meld(bestand, `veld ${k}`, `richting '${v.richting}' is geen hoger, lager of null`);
  }
  const perioden = d.metadata?.perioden ?? {};
  for (const [code, g] of Object.entries(d.gebieden ?? {})) {
    for (const bak of ['reeks', 'trend']) {
      for (const [ind, r] of Object.entries(g[bak] ?? {})) {
        if (!velden[ind]) { meld(bestand, `${code}.${bak}.${ind}`, 'geen veld in metadata.velden'); continue; }
        const lijst = new Set((perioden[bak === 'trend' ? `${ind}@trend` : ind] ?? []).map((p) => p.code));
        for (const [p, w] of Object.entries(r)) {
          if (w != null && !lijst.has(p)) meld(bestand, `${code}.${ind}`, `periode ${p} staat niet in de periodelijst`);
          if (w != null && velden[ind].eenheid === '%' && (w < 0 || w > 100)) meld(bestand, `${code}.${ind}.${p}`, `percentage ${w} buiten 0–100`);
          if (w != null && typeof w !== 'number') meld(bestand, `${code}.${ind}.${p}`, `waarde is geen getal: ${w}`);
        }
      }
    }
    for (const [ind, r] of Object.entries(g.interval ?? {})) {
      for (const [p, iv] of Object.entries(r)) {
        const w = g.reeks?.[ind]?.[p];
        if (w != null && (iv[0] > w || iv[1] < w)) meld(bestand, `${code}.${ind}.${p}`, `interval ${iv} omsluit ${w} niet`);
      }
    }
  }
  for (const slug of slugs) {
    const c = codeVan[slug];
    if (c && !d.gebieden?.[c]) meld(bestand, slug, `dashboardgemeente ${c} ontbreekt in de cijfers`);
  }
  for (const [soort, sp] of Object.entries(d.spreiding ?? {})) {
    const waar = `spreiding.${soort}`;
    if (!bronnen.has(sp.bron)) meld(bestand, waar, `bron '${sp.bron}' staat niet in bronnen.json`);
    if (!sp.toelichting) meld(bestand, waar, 'geen toelichting');
    for (const [code, g] of Object.entries(sp.gemeenten ?? {})) {
      if (!d.gebieden?.[code]) meld(bestand, `${waar}.${code}`, 'gemeente staat niet in de cijfers');
      for (const j of sp.jaren ?? []) {
        const som = (g.bestemmingen ?? []).reduce((t, b) => t + (b.reeks?.[j] ?? 0), 0);
        if (som !== g.totaal?.[j]) meld(bestand, `${waar}.${code}.${j}`, `plaatsen tellen op tot ${som}, totaal is ${g.totaal?.[j]}`);
        for (const b of g.bestemmingen ?? []) {
          const n = b.reeks?.[j];
          if (!Number.isInteger(n) || n < 0) meld(bestand, `${waar}.${code}.${b.plaats}.${j}`, `geen heel aantal: ${n}`);
        }
      }
    }
  }
}

const grenzen = lees(`${DIR}gemeenten.json`);
if (!grenzen) let_op('gemeenten.json', 'bestand', 'nog niet opgehaald: de regiokaarten blijven leeg');
else {
  for (const slug of slugs) {
    const c = codeVan[slug];
    if (c && !grenzen.features.some((f) => f.properties?.code === c)) meld('gemeenten.json', slug, `geen grens voor ${c}`);
  }
}

// H5: niets per gemeente in data/sociaal/.
for (const naam of readdirSync(DIR)) {
  if (slugs.some((s) => naam.includes(s))) meld(naam, 'bestandsnaam', 'een bestand over één gemeente hoort in data/gemeenten/<slug>/, achter de gemeentecheck');
  if (!/^(wmo|afval|inclusie|gezondheid|onderwijs|vrijetijd|wonen|buitenruimte|gemeenten|bronnen|begrippen)\.json$/.test(naam)) meld(naam, 'bestandsnaam', 'onverwacht bestand in data/sociaal/');
}

for (const slug of slugs) {
  const bestand = `gemeenten/${slug}/buurtcijfers.json`;
  const b = lees(`${WORTEL}data/${bestand}`);
  if (!b) { let_op(bestand, 'bestand', 'geen buurtcijfers: de buurtkaarten tonen een terugvalkaart'); continue; }
  if (b.schema !== 'buurtcijfers/1') meld(bestand, 'schema', `onbekend schema '${b.schema}'`);
  if (b.gemeente?.code !== codeVan[slug]) meld(bestand, 'gemeente', `code ${b.gemeente?.code} hoort ${codeVan[slug]} te zijn`);
  for (const [k, v] of Object.entries(b.metadata?.velden ?? {})) duidingOk(bestand, `veld ${k}`, v.duiding);
  const nr = codeVan[slug]?.slice(2);
  for (const f of b.features ?? []) {
    const p = f.properties ?? {};
    if (!f.geometry) meld(bestand, p.code, 'buurt zonder geometrie');
    // Een buurt van een andere gemeente in dit bestand zou haar cijfers achter
    // de verkeerde gemeentecheck zetten.
    if (!String(p.code).startsWith(`BU${nr}`)) meld(bestand, p.code, 'buurt hoort niet bij deze gemeente');
    for (const k of Object.keys(p.w ?? {})) if (!b.metadata.velden[k]) meld(bestand, `${p.code}.${k}`, 'geen veld in metadata.velden');
  }
}

// De basisscholen per gemeente (DUO, fetch_domeinen.py --alleen basisscholen):
// in de eigen map, met de eigen code, en het totaal is de som van de scholen.
for (const slug of slugs) {
  const bestand = `gemeenten/${slug}/basisscholen.json`;
  const b = lees(`${WORTEL}data/${bestand}`);
  if (!b) { let_op(bestand, 'bestand', 'geen basisscholen: de pagina Onderwijs toont dat blok niet'); continue; }
  if (b.schema !== 'basisscholen/1') meld(bestand, 'schema', `onbekend schema '${b.schema}'`);
  if (b.gemeente?.code !== codeVan[slug]) meld(bestand, 'gemeente', `code ${b.gemeente?.code} hoort ${codeVan[slug]} te zijn`);
  if (!bronnen.has(b.metadata?.bron)) meld(bestand, 'bron', `bron '${b.metadata?.bron}' staat niet in bronnen.json`);
  for (const [bak, som] of [['reeks', 'totaal'], ['prognose', 'prognose']]) {
    for (const [j, n] of Object.entries(b[som] ?? {})) {
      const t = (b.scholen ?? []).reduce((x, s) => x + (s[bak]?.[j] ?? 0), 0);
      if (t !== n) meld(bestand, `${som}.${j}`, `scholen tellen op tot ${t}, totaal is ${n}`);
    }
  }
}

export { bevindingen, aandachtspunten };

const directAangeroepen = process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1];
if (directAangeroepen) {
  for (const b of bevindingen) console.log(`FOUT  ${b.bestand} · ${b.waar}: ${b.detail}`);
  for (const a of aandachtspunten) console.log(`LET OP ${a.bestand} · ${a.waar}: ${a.detail}`);
  console.log(`${bevindingen.length} bevindingen, ${aandachtspunten.length} aandachtspunten`);
  process.exitCode = bevindingen.length ? 1 : 0;
}
