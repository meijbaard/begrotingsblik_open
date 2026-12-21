// Landelijk gebied is provincie-afhankelijk. Het programma (UPLG, ZH-PLG),
// het provinciale verhaal en de doelen komen uit data/stikstof/provincies.json
// via lib/provincie.ts. Deze toets houdt dat zo:
//   - geen vaste tekst 'UPLG' of 'Utrechtse' in de templates van de pagina's
//     (ook niet op de beleidspagina, pagina-id uplg: sinds 3-12-2026 per provincie);
//   - geen rechtstreekse lading van een provinciaal bestand
//     (gebiedsproces.json, doelen.json, beleid.json) buiten het profiel om;
//   - elke provincie van een gemeente met landelijk gebied heeft een profiel;
//   - de bestanden van elke andere provincie hebben het schema van die van
//     Utrecht, en elke bron-sleutel erin staat in bronnen.json;
//   - een link naar /uplg alleen samen met de capability uplg.
//
//   node --test scripts/provincie.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const lees = (pad) => readFileSync(new URL(`../${pad}`, import.meta.url), 'utf8');
const BESTANDEN = [
  'app/src/pages/Uplg.vue', 'app/src/pages/Gebiedsproces.vue', 'app/src/pages/Natuurdoelen.vue', 'app/src/pages/Landbouwkaart.vue',
  'app/src/pages/Waterbodem.vue', 'app/src/pages/Ontwikkelruimte.vue', 'app/src/pages/Stikstof.vue',
  'app/src/pages/Landbouw.vue', 'app/src/components/GebiedKaart.vue', 'app/src/components/StikstofHefboom.vue',
];
const template = (bron) => {
  const i = bron.indexOf('<template>');
  return (i < 0 ? '' : bron.slice(i)).replace(/<!--[\s\S]*?-->/g, '');
};

test('geen vaste UPLG- of Utrechtse tekst in de pagina\'s van Landelijk gebied', () => {
  for (const f of BESTANDEN) {
    const t = template(lees(f));
    for (const woord of ['UPLG', 'Utrechtse', 'provincie Utrecht']) {
      const regels = t.split('\n').filter((r) => r.includes(woord) && !/UPLG_TOKEN/.test(r));
      assert.deepEqual(regels, [], `${f} noemt '${woord}' vast; gebruik het provincieprofiel (lib/provincie.ts)`);
    }
  }
});

test('geen vaste programmanaam in tekstwaarden van het script (labels, koppen)', () => {
  // Een label als 'UPLG — natuur' of spoor 'UPLG' komt via het script toch op
  // het scherm (Kaag en Braassem, 2-12-2026). Commentaar telt niet mee.
  for (const f of BESTANDEN) {
    const bron = lees(f);
    const i = bron.indexOf('<template>');
    const script = (i < 0 ? bron : bron.slice(0, i)).replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
    const fout = [...script.matchAll(/(['"`])((?:(?!\1).)*?\bUPLG\b(?:(?!\1).)*?)\1/g)].map((m) => m[2])
      .filter((t) => !/^uplg_|^UPLG_/.test(t));
    assert.deepEqual(fout, [], `${f} zet 'UPLG' vast in een tekst; gebruik prog uit het provincieprofiel`);
  }
});

test('geen vaste provinciale bronsleutel buiten de lijsten van bronnenVoorProvincie', () => {
  // 'Natuurbeheerplan 2027 provincie Utrecht' stond nog onder de kaart van
  // Kaag en Braassem: bronNaam('natuurbeheerplan') vast.
  const vast = /(bronNaam|bronVan)\('(natuurbeheerplan|uplg_kaarten|kansgebieden_analyse|gbda_provincie)'\)|bron: '(natuurbeheerplan|uplg_kaarten|kansgebieden_analyse|gbda_provincie)'/;
  for (const f of BESTANDEN) {
    const regels = lees(f).split('\n').filter((r) => vast.test(r));
    assert.deepEqual(regels, [], `${f} noemt een provinciale bron vast; neem hem uit het profiel of metadata.bron_sleutel`);
  }
});

test('provinciale bestanden alleen via het profiel', () => {
  for (const f of BESTANDEN) {
    const bron = lees(f);
    for (const bestand of ["'doelen.json'", "'gebiedsproces.json'", "'beleid.json'"]) {
      const regels = bron.split('\n').filter((r) => r.includes(`laadStikstof<`) && r.includes(bestand));
      assert.deepEqual(regels, [], `${f} laadt ${bestand} rechtstreeks; gebruik laadProvincieBestand`);
    }
  }
});

test('elke provincie van een gemeente met landelijk gebied heeft een profiel', () => {
  const profielen = JSON.parse(lees('data/stikstof/provincies.json')).provincies;
  const register = JSON.parse(lees('data/regios.json')).gemeenten;
  const index = JSON.parse(lees('data/gemeenten/index.json')).gemeenten;
  for (const g of index) {
    const m = JSON.parse(lees(`data/gemeenten/${g.slug}/manifest.json`));
    if (!m.capabilities.includes('landelijk_gebied')) continue;
    const prov = register[g.naam]?.provincie;
    assert.ok(profielen[prov], `${g.naam} (${prov}) heeft landelijk gebied maar geen provincieprofiel`);
    // De capability uplg (de pagina UPLG & beleid) vraagt een beleidsbestand. Andersom
    // niet: Zuid-Holland heeft beleid-zuid-holland.json, maar de pagina is Utrechts.
    if (m.capabilities.includes('uplg')) {
      assert.ok(profielen[prov].bestanden.beleid, `${g.naam}: capability uplg zonder beleidsbestand van ${prov}`);
    }
  }
  const bronnen = JSON.parse(lees('data/stikstof/bronnen.json'));
  const sleutels = new Set((bronnen.bronnen ?? bronnen).map((b) => b.sleutel));
  for (const [prov, p] of Object.entries(profielen)) {
    for (const s of Object.values(p.bronnen).filter(Boolean)) assert.ok(sleutels.has(s), `${prov}: bron ${s} staat niet in bronnen.json`);
    for (const f of Object.values(p.bestanden).filter(Boolean)) {
      assert.ok(readdirSync(new URL('../data/stikstof/', import.meta.url)).includes(f), `${prov}: ${f} bestaat niet`);
    }
  }
});

// Het schema van een bestand: per pad (arrays als []) de typen die voorkomen,
// en per object-pad de sleutels die in elk object staan (verplicht).
const typeVan = (v) => (v === null ? 'null' : Array.isArray(v) ? 'array' : typeof v);
function schema(v, pad = '', s = { typen: new Map(), verplicht: new Map() }) {
  if (!s.typen.has(pad)) s.typen.set(pad, new Set());
  s.typen.get(pad).add(typeVan(v));
  if (Array.isArray(v)) v.forEach((x) => schema(x, `${pad}[]`, s));
  else if (v && typeof v === 'object') {
    const keys = new Set(Object.keys(v));
    const eerder = s.verplicht.get(pad);
    s.verplicht.set(pad, eerder ? new Set([...eerder].filter((k) => keys.has(k))) : keys);
    for (const [k, x] of Object.entries(v)) schema(x, `${pad}.${k}`, s);
  }
  return s;
}
const SOORTEN = ['gebiedsproces', 'beleid', 'doelen'];
const AANVULLING = {
  beleid: {
    '.middelen[]': { regeling: 'string', bedrag_mln: 'number?', periode: 'string?', ontvanger: 'string',
      status: 'string', bron: 'string', toelichting: 'string?' },
  },
};

test('de aanvulling op het schema volgt het type in opendata.ts', () => {
  const ts = lees('app/src/lib/opendata.ts');
  const m = ts.match(/middelen\?: Array<\{([^}]*)\}>/);
  assert.ok(m, 'BeleidData.middelen niet gevonden in opendata.ts');
  const velden = [...m[1].matchAll(/(\w+)(\??):/g)].map(([, k, o]) => k + o).sort();
  const hier = Object.entries(AANVULLING.beleid['.middelen[]']).map(([k, t]) => k + (t.endsWith('?') ? '?' : '')).sort();
  assert.deepEqual(hier, velden, 'AANVULLING.beleid loopt uiteen met BeleidData.middelen in opendata.ts');
});
const leesStikstof = (f) => JSON.parse(lees(`data/stikstof/${f}`));
const andereProvincies = () => Object.entries(JSON.parse(lees('data/stikstof/provincies.json')).provincies)
  .filter(([prov]) => prov !== 'Utrecht');

test('de bestanden van andere provincies hebben het schema van die van Utrecht', () => {
  const utrecht = JSON.parse(lees('data/stikstof/provincies.json')).provincies.Utrecht.bestanden;
  for (const soort of SOORTEN) {
    const ref = schema(leesStikstof(utrecht[soort]));
    // Een lege array in Utrecht (beleid.middelen) geeft geen schema; daar geldt
    // het type uit app/src/lib/opendata.ts (BeleidData.middelen).
    for (const [pad, velden] of Object.entries(AANVULLING[soort] ?? {})) {
      if (ref.verplicht.has(pad)) continue;
      ref.typen.set(pad, new Set(['object']));
      ref.verplicht.set(pad, new Set(Object.keys(velden).filter((k) => !velden[k].endsWith('?'))));
      for (const [k, t] of Object.entries(velden)) ref.typen.set(`${pad}.${k}`, new Set([t.replace('?', '')]));
    }
    for (const [prov, p] of andereProvincies()) {
      const f = p.bestanden[soort];
      if (!f) continue;
      const zh = schema(leesStikstof(f));
      for (const [pad, typen] of zh.typen) {
        assert.ok(ref.typen.has(pad), `${prov} ${f}: veld ${pad || '(wortel)'} staat niet in ${utrecht[soort]}`);
        // Een leeg veld (null) mag waar Utrecht een waarde heeft; een ander type niet.
        for (const t of typen) {
          if (t === 'null') continue;
          assert.ok(ref.typen.get(pad).has(t), `${prov} ${f}: ${pad} is ${t}, in ${utrecht[soort]} ${[...ref.typen.get(pad)].join('/')}`);
        }
      }
      for (const [pad, verplicht] of ref.verplicht) {
        if (!zh.verplicht.has(pad)) continue; // lege array: geen objecten om te toetsen
        for (const k of verplicht) {
          assert.ok(zh.verplicht.get(pad).has(k), `${prov} ${f}: ${pad || '(wortel)'} mist het veld '${k}'`);
        }
      }
    }
  }
});

test('elke bron-sleutel in de bestanden van andere provincies staat in bronnen.json', () => {
  const bronnen = JSON.parse(lees('data/stikstof/bronnen.json'));
  const sleutels = new Set((bronnen.bronnen ?? bronnen).map((b) => b.sleutel));
  // metadata.bron is vrije tekst; elk ander veld 'bron' of '*_bron' is een sleutel.
  const verzamel = (v, pad, uit) => {
    if (Array.isArray(v)) v.forEach((x, i) => verzamel(x, `${pad}[${i}]`, uit));
    else if (v && typeof v === 'object') {
      for (const [k, x] of Object.entries(v)) {
        if (k === 'metadata') continue;
        if ((k === 'bron' || k.endsWith('_bron')) && typeof x === 'string') uit.push([`${pad}.${k}`, x]);
        else verzamel(x, `${pad}.${k}`, uit);
      }
    }
    return uit;
  };
  for (const [prov, p] of andereProvincies()) {
    for (const f of Object.values(p.bestanden).filter(Boolean)) {
      const gevonden = verzamel(leesStikstof(f), '', []);
      assert.ok(gevonden.length > 0, `${prov} ${f}: geen enkele bron`);
      for (const [pad, s] of gevonden) {
        if (s === '' && pad.endsWith('_bron')) continue; // lege sectie (bv. sociaal) zonder bron
        assert.ok(sleutels.has(s), `${prov} ${f}: ${pad} verwijst naar bron '${s}' die niet in bronnen.json staat`);
      }
    }
  }
});

test('een link naar /uplg alleen samen met de capability uplg', () => {
  // Zuid-Holland heeft een beleidsbestand maar niet de pagina UPLG & beleid.
  for (const f of BESTANDEN) {
    const t = template(lees(f));
    for (const r of t.split('\n').filter((x) => /to="\/uplg"|href="\/uplg"/.test(x))) {
      const ctx = t.slice(Math.max(0, t.indexOf(r) - 400), t.indexOf(r) + r.length);
      assert.match(ctx, /heeftBeleidspagina|capabilit/, `${f}: link naar /uplg zonder controle op de capability uplg`);
    }
  }
});
