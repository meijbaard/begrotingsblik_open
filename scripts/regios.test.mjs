// Het regioregister (data/regios.json) is de bron voor "wie hoort bij de
// omgeving van een gemeente": eerst de provincie, dan de regio. Deze toets
// houdt de andere plekken waar regio's staan er gelijk mee, zodat een nieuwe
// gemeente niet opnieuw de Utrechtse organen of buren te zien
// krijgt.
//
//   node --test scripts/regios.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const lees = (pad) => JSON.parse(readFileSync(new URL(`../${pad}`, import.meta.url), 'utf8'));
const register = lees('data/regios.json');
const index = lees('data/gemeenten/index.json');
const vergelijking = lees('data/iv3/vergelijking.json');
const iv3 = lees('data/iv3/index.json');


test('elke dashboardgemeente staat in het register, met dezelfde regio\'s als in index.json', () => {
  for (const g of index.gemeenten) {
    const r = register.gemeenten[g.naam];
    assert.ok(r, `${g.naam} staat niet in data/regios.json`);
    assert.ok(r.provincie, `${g.naam} heeft geen provincie in het register`);
    for (const id of g.regios ?? []) {
      assert.ok(r.regios.includes(id), `${g.naam}: regio ${id} uit index.json ontbreekt in het register`);
    }
  }
});

test('elk regiolabel in index.json is een regio in het register, met dezelfde naam', () => {
  for (const [id, naam] of Object.entries(index.regio_labels ?? {})) {
    assert.ok(register.regios[id], `regio ${id} staat niet in het register`);
    assert.equal(register.regios[id].naam, naam, `regio ${id} heet anders in het register`);
  }
});

test('de regio\'s in data/iv3/vergelijking.json zijn volledig en gelijk aan het register', () => {
  for (const [id, r] of Object.entries(vergelijking.regios ?? {})) {
    const reg = register.regios[id];
    assert.ok(reg, `regio ${id} uit vergelijking.json staat niet in het register`);
    assert.equal(reg.volledig, true, `regio ${id} wordt als vergelijkingsgroep gebruikt maar heet onvolledig`);
    assert.deepEqual([...r.gemeenten].sort(), [...reg.leden].sort(), `de leden van ${id} lopen uiteen`);
  }
});

test('het register is in zichzelf consistent: lidmaatschap twee kanten op', () => {
  for (const [naam, g] of Object.entries(register.gemeenten)) {
    for (const id of g.regios) {
      assert.ok(register.regios[id]?.leden.includes(naam), `${naam} noemt ${id}, maar ${id} noemt ${naam} niet`);
    }
  }
  for (const [id, r] of Object.entries(register.regios)) {
    for (const lid of r.leden) {
      assert.ok(register.gemeenten[lid]?.regios.includes(id), `${id} noemt ${lid}, maar ${lid} noemt ${id} niet`);
    }
  }
});

test('de provincie in het register is die van het CBS (Iv3-index)', () => {
  const cbs = Object.fromEntries(iv3.gemeenten.map((g) => [g.naam.replace(/ \(gemeente\)$/, ''), g.provincie]));
  for (const [naam, g] of Object.entries(register.gemeenten)) {
    if (cbs[naam]) assert.equal(g.provincie, cbs[naam], `${naam}: provincie wijkt af van het CBS`);
  }
});

test('de buren in het register zijn die uit de PDOK-grenzen (kansgebieden/<slug>.json)', () => {
  for (const g of index.gemeenten) {
    let k;
    try { k = lees(`data/stikstof/kansgebieden/${g.slug}.json`); } catch { continue; }
    const pdok = [...new Set((k.regio ?? []).map((b) => b.naam).filter((n) => n && n !== g.naam))].sort();
    assert.deepEqual([...(register.gemeenten[g.naam].buren ?? [])].sort(), pdok,
      `${g.naam}: de buren lopen uiteen met de PDOK-grenzen; werk data/regios.json bij`);
  }
});
