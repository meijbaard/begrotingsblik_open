// Is alle tekst leesbaar, en past elke tabel op een telefoon? Zie docs/stijl.md.
//
//   node --test scripts/kleuren.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const wortel = new URL('../', import.meta.url);
const lees = (p) => readFileSync(new URL(p, wortel), 'utf8');
const loop = (map) => readdirSync(new URL(map, wortel), { withFileTypes: true })
  .flatMap((i) => (i.isDirectory() ? loop(`${map}${i.name}/`) : [`${map}${i.name}`]));
const base = lees('app/src/assets/base.css').replace(/\/\*[\s\S]*?\*\//g, '');
const vue = loop('app/src/').filter((p) => p.endsWith('.vue')).map((p) => [p, lees(p)]);

/** De tokens van het eerste blok na deze selector. */
function tokens(selector) {
  const van = base.indexOf(selector);
  assert.ok(van >= 0, `${selector} staat niet in base.css`);
  const blok = base.slice(base.indexOf('{', van) + 1, base.indexOf('}', van));
  return Object.fromEntries([...blok.matchAll(/(--[\w-]+):\s*(#[0-9a-f]{6})\b/gi)].map((m) => [m[1], m[2]]));
}
const donker = tokens(':root {');
const licht = tokens(':root[data-theme="light"]');

const helderheid = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
  .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  .reduce((s, c, i) => s + c * [0.2126, 0.7152, 0.0722][i], 0);
const contrast = (a, b) => {
  const [x, y] = [helderheid(a), helderheid(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

test('elke tekstkleur haalt 4,5:1 op elk vlak, in licht en donker', () => {
  const mis = [];
  for (const [thema, t] of [['donker', donker], ['licht', licht]]) {
    const paren = ['--text', '--text-muted', '--green', '--red', '--orange']
      .flatMap((k) => ['--bg', '--surface', '--surface2'].map((v) => [k, v]));
    paren.push(['--text', '--hover'], ['--text', '--kies'], ['--accent-contrast', '--accent']);
    for (const [k, v] of paren) {
      assert.ok(t[k] && t[v], `${thema}: ${k} of ${v} ontbreekt`);
      const c = contrast(t[k], t[v]);
      if (c < 4.5) mis.push(`${thema}: ${k} op ${v} haalt ${c.toFixed(2)}:1`);
    }
  }
  assert.deepEqual(mis, []);
});

test('het lichte thema is gelijk, gekozen of via de instelling van het apparaat', () => {
  assert.deepEqual(tokens(':root:not([data-theme="dark"])'), licht);
});

test('"geen gegevens" is geen doorzichtige tekst', () => {
  const mis = vue.flatMap(([p, t]) => [...t.matchAll(/^\s*(\.[\w.-]*\.(?:dof|gedimd|afwezig|uit|stil))\s*\{[^}]*opacity/gm)]
    .map((m) => `${p}: ${m[1]}`));
  assert.deepEqual(mis, [], 'gebruik --text-muted en een vorm in plaats van opacity op de tekst');
});

test('elke tabel staat in een kader dat zelf opzij schuift', () => {
  const mis = [];
  for (const [p, t] of vue) {
    const regels = t.split('\n');
    regels.forEach((r, i) => {
      if (!/<table[^>]*class="(?:gr-)?tabel/.test(r)) return;
      if (!/(tabel-wrap|scrollwrap)/.test(regels[i - 1] + r)) mis.push(`${p}:${i + 1}`);
    });
  }
  assert.deepEqual(mis, [], 'zet er <div class="tabel-wrap"> omheen');
});
