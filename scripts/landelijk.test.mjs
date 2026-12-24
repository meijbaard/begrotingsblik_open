// De lijsten over heel Nederland (data/landelijk/) kloppen met de rest.
//
//   node --test scripts/landelijk.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { LANDELIJKE_PAGINAS, PAGINAS } from '../app/src/lib/paginas.ts';

const wortel = new URL('../', import.meta.url);
const lees = (p) => JSON.parse(readFileSync(new URL(p, wortel), 'utf8'));
const { gemeenten } = lees('data/landelijk/gemeenten.json');
const index = lees('data/landelijk/index.json');
const netto = lees('data/landelijk/netto.json');
const codes = new Set(gemeenten.map((g) => g.code));

test('elk adres is uniek en kan een subdomein zijn', () => {
  const adressen = gemeenten.flatMap((g) => [g.adres, g.adres_ook]).filter(Boolean);
  assert.equal(new Set(adressen).size, adressen.length);
  const vast = new Set(['www', 'mail', 'beheer', 'demo', 'api']);
  assert.deepEqual(adressen.filter((a) => !/^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/.test(a) || vast.has(a)), []);
});

test('de lijst is heel Nederland, met elke verwerkte gemeente op haar eigen adres', () => {
  assert.ok(gemeenten.length >= 300, `maar ${gemeenten.length} gemeenten`);
  const adres = new Map(gemeenten.map((g) => [g.adres, g.naam]));
  for (const g of lees('data/gemeenten/index.json').gemeenten) assert.equal(adres.get(g.slug), g.naam, g.slug);
  const nu = Math.max(...index.selectie.jaren);
  assert.deepEqual(index.gemeenten.filter((g) => g.jaren.includes(nu) && !codes.has(g.code)).map((g) => g.naam), []);
});

test('netto.json is na te rekenen uit de gemeentebestanden', () => {
  const { taakvelden } = lees('data/iv3/taakvelden.json');
  const mis = [];
  for (const [code, jaren] of Object.entries(netto.gemeenten)) {
    const g = lees(`data/iv3/gemeente/${code}.json`);
    for (const [jaar, rij] of Object.entries(jaren)) {
      const som = {};
      for (const [c, d] of Object.entries(g.jaren[jaar]?.jaarrekening?.taakvelden ?? {})) {
        const k = taakvelden[c]?.ouder ?? c;
        som[k] = (som[k] ?? 0) + d.l - d.b;
      }
      const goed = netto.taakvelden.map((c) => som[c] ?? 0);
      if (JSON.stringify(goed) !== JSON.stringify(rij)) mis.push(`${code} ${jaar}`);
    }
  }
  assert.deepEqual(mis, []);
});

test('elk wapen heeft een bestand en een licentie, en andersom', () => {
  const { wapens } = lees('data/landelijk/wapens.json');
  const map = new URL('assets/wapens/', wortel);
  const bestanden = existsSync(map) ? readdirSync(map) : [];
  assert.deepEqual(bestanden.sort(), Object.values(wapens).map((w) => w.bestand).sort());
  for (const [code, w] of Object.entries(wapens)) {
    assert.equal(w.bestand, `${code}.png`);
    assert.ok(codes.has(code), code);
    assert.ok(w.licentie, `${code}: licentie ontbreekt`);
    assert.equal(!!w.maker, /^(cc by|attribution)/i.test(w.licentie), `${code}: maker hoort er precies te staan als de licentie dat vraagt`);
    assert.match(w.pagina, /^https:\/\/commons\.wikimedia\.org\//, code);
  }
});

test('elke landelijke pagina is een pagina uit het register', () => {
  const ids = new Set(PAGINAS.map((p) => p.id));
  assert.deepEqual(LANDELIJKE_PAGINAS.filter((p) => !ids.has(p)), []);
});

test('elke provincie heeft alle bestanden, met al haar gemeenten erin', async () => {
  const { PER_PROVINCIE, PROVINCIE_CODE } = await import('../app/src/lib/landelijk.ts');
  const verwerkt = new Set(lees('data/gemeenten/index.json').gemeenten.map((g) => g.slug));
  const mis = [];
  for (const [naam, pv] of Object.entries(PROVINCIE_CODE)) {
    const eigen = gemeenten.filter((g) => g.provincie === naam);
    assert.ok(eigen.length, naam);
    const map = `data/landelijk/provincie/${pv}`;
    const inhoud = {};
    for (const [m, bestanden] of Object.entries(PER_PROVINCIE)) {
      for (const b of bestanden) inhoud[`${m}/${b}`] = lees(`${map}/${m}/${b}`);
    }
    const uwv = lees(`${map}/uwv.json`);
    for (const g of eigen) {
      const erin = {
        regios: inhoud['jeugd/regios.json'].gemeenten[g.code], gebruik: inhoud['jeugd/gebruik.json'].gebieden[g.code],
        wmo: inhoud['sociaal/wmo.json'].gebieden[g.code], gezondheid: inhoud['sociaal/gezondheid.json'].gebieden[g.code],
        kaart: inhoud['sociaal/gemeenten.json'].features.some((f) => f.properties.code === g.code),
        uwv: uwv.uitkeringen[g.adres], landbouw: inhoud['stikstof/landbouw.json'].gebieden[g.adres],
        excretie: inhoud['stikstof/excretie.json'].aandeel[g.adres],
        grondwater: inhoud['stikstof/waterbodem.json'].grondwaterlichamen.some((w) => w.gemeenten.includes(g.adres)),
        scholen: verwerkt.has(g.adres) || existsSync(new URL(`data/landelijk/basisscholen/${g.adres}.json`, wortel)),
      };
      for (const [k, v] of Object.entries(erin)) if (!v) mis.push(`${g.adres}: ${k}`);
    }
  }
  assert.deepEqual(mis, []);
});

test('elke gemeente staat in de opvangcijfers', () => {
  const huisvesting = lees('data/opvang/huisvesting.json').peilingen.at(-1);
  const oekraine = lees('data/opvang/oekraine.json');
  const tekst = [JSON.stringify(huisvesting), JSON.stringify(oekraine)];
  assert.deepEqual(gemeenten.filter((g) => tekst.some((t) => !t.includes(`"${g.adres}"`))).map((g) => g.adres), []);
});

test('een verwerkte gemeente heeft in de provinciebestanden dezelfde cijfers', () => {
  const oud = lees('data/sociaal/wmo.json').gebieden;
  const nieuw = lees('data/landelijk/provincie/PV26/sociaal/wmo.json').gebieden;
  const zonderNaam = ({ naam: _, slug: __, ...rest }) => rest;
  for (const g of gemeenten.filter((x) => x.provincie === 'Utrecht' && oud[x.code])) {
    assert.deepEqual(zonderNaam(nieuw[g.code]), zonderNaam(oud[g.code]), g.naam);
  }
});

test('een natuurgebied heeft in elk bestand hetzelfde cijfer', () => {
  const stand = new Map();
  const mis = [];
  const mappen = ['data/stikstof', ...readdirSync(new URL('data/landelijk/provincie/', wortel)).map((p) => `data/landelijk/provincie/${p}/stikstof`)];
  for (const m of mappen) {
    for (const g of lees(`${m}/depositie.json`).gebieden) {
      for (const p of g.depositie.filter((x) => x.versie.startsWith('opendata'))) {
        const sleutel = `${g.id} ${p.jaar} ${p.versie}`;
        const nu = JSON.stringify([p.waarde, g.kdw, g.overbelast_pct.waarde]);
        if ((stand.get(sleutel) ?? nu) !== nu) mis.push(`${m}: ${sleutel}`);
        stand.set(sleutel, nu);
      }
    }
  }
  assert.deepEqual(mis, []);
});
