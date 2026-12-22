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
