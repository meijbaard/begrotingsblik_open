// De site werkt met alleen een webserver, en toont alleen wat openbaar is.
//
//   - de schil vraagt niets op buiten /data/, /assets/ en /vendor/ van de eigen
//     site: geen /api, geen inlog, geen verzoek naar een andere host;
//   - elke route hoort bij een pagina uit lib/paginas.ts, en andersom;
//   - elke link in de schil wijst naar een route die bestaat;
//   - elk databestand dat de schil bij naam noemt, staat in de repo.
//
//   node --test scripts/openbaar.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { PAGINAS } from '../app/src/lib/paginas.ts';

const wortel = new URL('../', import.meta.url);
const lees = (p) => readFileSync(new URL(p, wortel), 'utf8');
const loop = (map) => readdirSync(new URL(map, wortel), { withFileTypes: true })
  .flatMap((i) => (i.isDirectory() ? loop(`${map}${i.name}/`) : [`${map}${i.name}`]));

/** De code zonder commentaar: uitleg mag een woord noemen, code niet. */
const zonderCommentaar = (t) => t
  .replace(/<!--[\s\S]*?-->/g, '').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
const bestanden = [...loop('app/src/').filter((p) => /\.(ts|vue|css)$/.test(p) && !p.endsWith('.test.ts')), 'app/index.html'];
const code = bestanden.map((p) => [p, zonderCommentaar(lees(p))]);

const treffers = (patroon) => code.flatMap(([p, t]) =>
  [...t.matchAll(patroon)].map((m) => `${p}: ${m[0]}`));

test('er is genoeg code gevonden om iets te toetsen', () => {
  assert.ok(code.length > 80, `maar ${code.length} bestanden`);
});

test('nergens een verwijzing naar een api of een inlog', () => {
  assert.deepEqual(treffers(/["'`(=]\/api\b[^"'`]*/g), []);
  assert.deepEqual(treffers(/\b(apiFetch|useSessie|localStorage\.setItem\(['"]token|WebSocket|EventSource|XMLHttpRequest|sendBeacon)\b/g), []);
  assert.deepEqual(treffers(/type=["']password["']/g), []);
});

test('de schil laadt niets van een andere host', () => {
  // Links naar bronnen mogen; laden niet. De enige uitzondering is de
  // achtergrondkaart van PDOK, die ook in de Content-Security-Policy staat. De
  // bezoekteller staat niet in de code: die komt uit de instellingen (lib/bezoek.ts).
  assert.deepEqual(treffers(/(?:fetch|import)\(\s*["'`]https?:[^"'`]*/g), []);
  const elders = treffers(/\b(?:src|:src)=["'`]+https?:[^"'`]*|url\(\s*["']?https?:[^)]*|["'`]https?:\/\/[^"'`]*\{z\}[^"'`]*/g)
    .filter((r) => !/https:\/\/service\.pdok\.nl\//.test(r));
  assert.deepEqual(elders, []);
});

const router = zonderCommentaar(lees('app/src/router/index.ts'));
const routes = [...router.matchAll(/\{ path: '([^']+)', name: '([a-z]+)'/g)].map(([, pad, naam]) => ({ pad, naam }));
const EXTRA = new Set(['dashboard', 'over', 'nietgevonden']); // oud adres van Vandaag, het verhaal, en de 404

test('elke route is een pagina uit het register, en elke pagina heeft een route', () => {
  assert.ok(routes.length > 40, `maar ${routes.length} routes gelezen`);
  const ids = new Set(PAGINAS.map((p) => p.id));
  assert.deepEqual(routes.filter((r) => !ids.has(r.naam) && !EXTRA.has(r.naam)).map((r) => r.naam), []);
  const namen = new Set(routes.map((r) => r.naam));
  assert.deepEqual([...ids].filter((id) => !namen.has(id)), []);
});

test('elke link in de schil wijst naar een bestaande route', () => {
  const namen = new Set(routes.map((r) => r.naam));
  const paden = new Set(routes.map((r) => r.pad));
  const mis = [];
  for (const [p, t] of code) {
    if (p.endsWith('router/index.ts')) continue;
    for (const m of t.matchAll(/\bto="\{ name: '([a-z]+)'|\b(?:push|replace)\(\{ name: '([a-z]+)'/g)) {
      const naam = m[1] ?? m[2];
      if (!namen.has(naam)) mis.push(`${p}: ${naam}`);
    }
    for (const m of t.matchAll(/(?:\bto|\bhref)="(\/[a-z]*)(?:[?#][^"]*)?"|\b(?:to|route|pad|naar): '(\/[a-z]*)(?:[?#][^']*)?'/g)) {
      const pad = m[1] ?? m[2];
      if (!paden.has(pad)) mis.push(`${p}: ${pad}`);
    }
  }
  assert.deepEqual(mis, []);
});

test('elk vast genoemd bestand uit /data, /assets of /vendor staat in de repo', () => {
  const mis = [];
  for (const [p, t] of code) {
    for (const m of t.matchAll(/["'`]\/((?:data|assets|vendor)\/[A-Za-z0-9_./-]+\.[a-z]+)["'`]/g)) {
      if (!existsSync(new URL(m[1], wortel))) mis.push(`${p}: ${m[1]}`);
    }
  }
  assert.deepEqual(mis, []);
});
