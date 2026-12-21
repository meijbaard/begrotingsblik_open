// De cijferbestanden in data/gemeenten/: compleet, met bronvermelding, en
// gelijk aan wat de pijplijnen uit de open data berekenen. En de regels voor
// het bijwerken: een patch raakt alleen afgeleide secties, alles of niets.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, readFileSync, readdirSync, writeFileSync, existsSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { hashVan } from './lib/afgeleid.mjs';
import { exportUitBestanden, gemeentenMap, leesJson, pasPatchOpBestandenToe, registerSlugs } from './findata_bestand.mjs';
import { benchmarkPad, benchmarkUitBestanden } from './genereer_benchmark.mjs';

const REPO = fileURLToPath(new URL('..', import.meta.url));

/** Een data/gemeenten met twee proefgemeenten; opgeruimd na de toets. */
function proefmap(t) {
  const wortel = mkdtempSync(path.join(tmpdir(), 'cijfers-'));
  t.after(() => rmSync(wortel, { recursive: true, force: true }));
  const map = path.join(wortel, 'gemeenten');
  const zet = (rel, o, n = 1) => {
    mkdirSync(path.dirname(path.join(map, rel)), { recursive: true });
    writeFileSync(path.join(map, rel), `${JSON.stringify(o, null, n)}\n`);
  };
  zet('index.json', { gemeenten: [{ slug: 'aa' }, { slug: 'bb' }] });
  for (const slug of ['aa', 'bb']) {
    zet(`${slug}/manifest.json`, { schema: 'findata/1', slug, bron: 'Jaarstukken 2024', capabilities: ['basefin'] }, 2);
    zet(`${slug}/financien.json`, { PROGRAMMAS: [], RESERVE_DATA: { jaren: { 2024: { bestemmingsreserves: 10 } } } }, 2);
  }
  return map;
}
const tekst = (map, rel) => readFileSync(path.join(map, rel), 'utf8');
const patchVoor = (gemeenten) => ({ schema: 'afgeleid/1', door: 'genereer_proef', reden: 'toets van de patch op bestanden', gemeenten });

test('een patch zet alleen zijn sectie en capabilities, in de bestaande inspringing', (t) => {
  const map = proefmap(t);
  const bb = tekst(map, 'bb/financien.json');
  const geschreven = pasPatchOpBestandenToe(patchVoor({ aa: {
    secties: { WERK_IV3: { x: 1 } }, voor: { WERK_IV3: 'geen' },
    capabilities: ['basefin', 'werk'], voorCapabilities: hashVan(['basefin']) } }), map);
  assert.deepEqual(geschreven, ['aa/financien.json', 'aa/manifest.json']);
  assert.deepEqual(leesJson(path.join(map, 'aa/financien.json')).WERK_IV3, { x: 1 });
  assert.match(tekst(map, 'aa/financien.json'), /^\{\n {2}"PROGRAMMAS"/);
  assert.equal(tekst(map, 'bb/financien.json'), bb);
});

test('één fout in de patch: geen enkel bestand verandert', (t) => {
  const goed = { secties: { GF_DATA: { y: 2 } }, voor: { GF_DATA: 'geen' } };
  for (const [fout, wat] of [
    [{ secties: { GF_DATA: { y: 2 } }, voor: { GF_DATA: 'oud' } }, /gewijzigd sinds/],
    [{ secties: { PROGRAMMAS: [] }, voor: { PROGRAMMAS: 'geen' } }, /geen afgeleide sectie/],
    [{ capabilities: ['x'], voorCapabilities: 'oud' }, /capabilities zijn gewijzigd/],
  ]) {
    const map = proefmap(t);
    const voor = tekst(map, 'aa/financien.json');
    assert.throws(() => pasPatchOpBestandenToe(patchVoor({ aa: goed, bb: fout }), map), wat);
    assert.equal(tekst(map, 'aa/financien.json'), voor);
  }
  const map = proefmap(t);
  assert.throws(() => pasPatchOpBestandenToe(patchVoor({ zz: goed }), map), /niet in het register/);
});

test('een gemeente uit het register zonder cijfers is een fout, geen overgeslagen regel', (t) => {
  const map = proefmap(t);
  rmSync(path.join(map, 'bb/financien.json'));
  assert.throws(() => exportUitBestanden(map), /bb: financien\.json ontbreekt/);
});

// ── Over de echte bestanden ─────────────────────────────────────────────────

test('elke gemeente uit het register heeft cijfers, met een bronvermelding', () => {
  const { gemeenten } = exportUitBestanden();
  assert.ok(Object.keys(gemeenten).length >= 11);
  const zonder = [];
  const heeft = (b) => typeof b === 'string' && b.trim().length > 0;
  for (const [slug, g] of Object.entries(gemeenten)) {
    if (!heeft(g.manifest.bron)) zonder.push(`${slug}/manifest.json`);
    if (g.reserves && !heeft(g.reserves.bron)) zonder.push(`${slug}/reserves.json`);
    for (const [jaar, perSoort] of Object.entries(g.rapportages ?? {})) {
      for (const [soort, r] of Object.entries(perSoort)) {
        if (!heeft(r?.bron)) zonder.push(`${slug}/rapportages.json ${jaar} ${soort}`);
      }
    }
  }
  assert.deepEqual(zonder, []);
});

/** Bestanden die per gemeente mogen bestaan. Een nieuw soort bestand is een
 *  bewuste keuze: alleen openbare cijfers, en geen namen van personen. */
const TOEGESTAAN = [/^manifest\.json$/, /^financien\.json$/, /^reserves\.json$/, /^rapportages\.json$/,
  /^wijzigingen\.json$/, /^buurtcijfers\.json$/, /^basisscholen\.json$/, /^opvang_beleid\.json$/,
  /^[a-z-]+_cbs\.js$/, /^[a-z-]+_buurten\.js$/];

test('per gemeente staan er alleen bekende soorten cijferbestanden', () => {
  const vreemd = [];
  for (const m of readdirSync(gemeentenMap(), { withFileTypes: true })) {
    if (!m.isDirectory()) { if (m.name !== 'index.json') vreemd.push(m.name); continue; }
    for (const n of readdirSync(path.join(gemeentenMap(), m.name))) {
      if (!TOEGESTAAN.some((r) => r.test(n))) vreemd.push(`${m.name}/${n}`);
    }
  }
  assert.deepEqual(vreemd, []);
});

/** Vanaf deze datum hoort ook de bron bij elke wijziging (CONTRIBUTING.md). */
const BRON_VERPLICHT = '2026-12-21';

test('wijzigingen.json: elke wijziging met datum, reden en bron, zonder persoon', () => {
  for (const slug of registerSlugs()) {
    const pad = path.join(gemeentenMap(), slug, 'wijzigingen.json');
    if (!existsSync(pad)) continue;
    const doc = leesJson(pad);
    assert.equal(doc.schema, 'wijzigingen/1');
    for (const { bron, ...w } of doc.wijzigingen) {
      assert.deepEqual(Object.keys(w).sort(), ['datum', 'jaar', 'nieuw', 'oud', 'programma', 'reden', 'soort', 'veld'], slug);
      assert.match(w.datum, /^\d{4}-\d{2}-\d{2}$/);
      assert.ok(w.reden.trim().length >= 10, `${slug}: een reden is een zin`);
      if (w.datum > BRON_VERPLICHT) assert.ok(bron?.trim(), `${slug}: noem het document en de pagina`);
    }
  }
});

test('benchmark_publiek.json is actueel', () => {
  assert.deepEqual(leesJson(benchmarkPad()), benchmarkUitBestanden(),
    'draai node scripts/genereer_benchmark.mjs');
});

for (const naam of ['werk_iv3', 'werk_gf', 'buig', 'structureel']) {
  test(`de bestanden zijn gelijk aan wat genereer_${naam}.mjs uit de open data berekent`, () => {
    const r = spawnSync(process.execPath, [`scripts/genereer_${naam}.mjs`, '--controleer'],
      { cwd: REPO, encoding: 'utf8' });
    assert.equal(r.status, 0, r.stderr);
  });
}
