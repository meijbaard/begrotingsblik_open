// Toets voor app/src/lib/jsdata.ts: de lezer van `window.NAAM = …`-bestanden
// geeft voor elk databestand in data/ hetzelfde als uitvoeren met
// new Function(), en voert zelf nooit
// code uit.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync, existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { leesJsData, JsDataFout } from '../app/src/lib/jsdata.ts';

const WORTEL = fileURLToPath(new URL('..', import.meta.url));

function alleJs(map, uit = []) {
  if (!existsSync(map)) return uit;
  for (const n of readdirSync(map)) {
    const p = path.join(map, n);
    if (statSync(p).isDirectory()) alleJs(p, uit);
    else if (n.endsWith('.js')) uit.push(p);
  }
  return uit;
}

const bestanden = alleJs(path.join(WORTEL, 'data'))
  .filter((p) => /window\.[A-Za-z_$][\w$]*\s*=/.test(readFileSync(p, 'utf8')));

test('er zijn databestanden om te toetsen', () => {
  assert.ok(bestanden.length >= 5, `maar ${bestanden.length}`);
});

for (const p of bestanden) {
  test(`gelijk aan uitvoeren: ${path.relative(WORTEL, p)}`, () => {
    const tekst = readFileSync(p, 'utf8');
    const w = {};
    new Function('window', tekst)(w);
    assert.deepStrictEqual(JSON.parse(JSON.stringify(leesJsData(tekst))), JSON.parse(JSON.stringify(w)));
  });
}

test('letterlijke vormen van de handmatige bestanden', () => {
  const t = `// kop\nwindow.A = { a: 1, 'b': "x" + 'y', c: [1, 2,], d: -1.5e2, e: null, f: true, /* x */ g: \`z\`, };\nwindow.B=[];`;
  assert.deepEqual(leesJsData(t), { A: { a: 1, b: 'xy', c: [1, 2], d: -150, e: null, f: true, g: 'z' }, B: [] });
  assert.equal(leesJsData('window.A = "a\\u00e9\\n";').A, 'aé\n');
  assert.deepEqual(leesJsData('window.A = [1 / 3, 2 * 3, 4 /* x */];').A, [1 / 3, 6, 4]);
});

test('code wordt nooit uitgevoerd maar geweigerd', () => {
  for (const t of [
    'window.A = alert(1);',
    'window.A = { a: fetch("/x") };',
    'window.A = `${1}`;',
    'window.A = [1] .map(x=>x);',
    'document.cookie = "x";',
    'window.A = "a" + b;',
  ]) {
    assert.throws(() => leesJsData(t), JsDataFout, t);
  }
});

test('__proto__ is een gewone sleutel', () => {
  const r = leesJsData('window.A = { "__proto__": { "x": 1 } };');
  assert.equal(({}).x, undefined);
  assert.equal(Object.getPrototypeOf(r.A), Object.prototype);
  assert.deepEqual(Object.keys(r.A), ['__proto__']);
});
