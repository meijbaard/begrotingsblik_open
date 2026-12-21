// node --test scripts/schilbedrading.test.mjs
//
// Krijgt elk .vue-bestand werkelijk wat het gebruikt?
//
// WAAROM DEZE TOETS ER IS
//   Een verdwenen import (`import { Chart }`) geeft een ReferenceError en een
//   lege grafiek, pas als iemand de pagina opent.
//
//   `vite build` slaagt gewoon. Vue
//   compileert een `<script setup>` zonder te controleren of elke naam bestaat;
//   de fout valt pas als de code loopt, op de pagina die niemand die middag
//   toevallig opende.
//
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const wortel = new URL('../app/src/', import.meta.url);

function loop(map, uit = []) {
  for (const item of readdirSync(new URL(map, wortel), { withFileTypes: true })) {
    if (item.isDirectory()) loop(`${map}${item.name}/`, uit);
    else uit.push(`${map}${item.name}`);
  }
  return uit;
}
const alle = loop('');
const lees = (p) => readFileSync(new URL(p, wortel), 'utf8');

/** Alles wat de eigen lib- en componentbestanden exporteren, met herkomst. */
const exportVan = new Map();
for (const pad of alle.filter((p) => p.endsWith('.ts'))) {
  const bron = lees(pad);
  for (const m of bron.matchAll(/^export\s+(?:async\s+)?(?:function|const|let|class)\s+([A-Za-z_$][\w$]*)/gm)) {
    exportVan.set(m[1], pad);
  }
  // Ook wat een bestand doorexporteert. chartthema.ts doet `export { Chart }`,
  // en juist die naam viel vandaag om in twee pagina's zonder dat iets het zag —
  // een patroon dat alleen naar `export function` kijkt, mist precies dat geval.
  for (const m of bron.matchAll(/^export\s*\{([^}]+)\}/gm)) {
    for (const deel of m[1].split(',')) {
      const naam = deel.trim().split(/\s+as\s+/).pop().trim();
      if (naam && !naam.startsWith('type ')) exportVan.set(naam, pad);
    }
  }
}

test('er zijn genoeg exports gevonden om iets te toetsen', () => {
  assert.ok(exportVan.size >= 20, `maar ${exportVan.size} exports gevonden; klopt de zoekopdracht nog?`);
});

test('geen .vue-bestand gebruikt een naam die het nergens vandaan haalt', () => {
  const fouten = [];
  for (const pad of alle.filter((p) => p.endsWith('.vue'))) {
    const bron = lees(pad);
    const script = bron.split('<script')[1]?.split('</script>')[0] ?? '';
    if (!script) continue;

    // Commentaar en de importregels zelf tellen niet als gebruik.
    const code = script
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/\/\/[^\n]*/g, '')
      .replace(/^\s*import [^\n]*$/gm, '');

    const binnen = new Set();
    for (const m of script.matchAll(/^\s*import\s+\{([^}]+)\}\s+from/gm)) {
      for (const deel of m[1].split(',')) binnen.add(deel.trim().split(/\s+as\s+/).pop().trim());
    }
    for (const m of script.matchAll(/^\s*import\s+([A-Za-z_$][\w$]*)\s+from/gm)) binnen.add(m[1]);
    // Eigen definities en parameters.
    for (const m of code.matchAll(/(?:function|const|let|var|class)\s+([A-Za-z_$][\w$]*)/g)) binnen.add(m[1]);

    for (const [naam, herkomst] of exportVan) {
      if (binnen.has(naam) || `/${herkomst}` === `/${pad}`) continue;
      // Alleen echt gebruik: als aanroep of als type, niet als deel van een
      // langere naam en niet als eigenschap van iets anders.
      if (new RegExp(`(?<![\\w$.])${naam}\\s*[(<]`).test(code)) {
        fouten.push(`${pad}: gebruikt '${naam}' (uit ${herkomst}) zonder het te importeren`);
      }
    }
  }
  assert.deepEqual(fouten, [],
    'deze bestanden gebruiken een naam die ze nergens vandaan halen. Dat is een ReferenceError '
    + 'zodra de code loopt, niet bij het bouwen:\n  ' + fouten.join('\n  '));
});
