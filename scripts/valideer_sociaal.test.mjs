// node --test scripts/valideer_sociaal.test.mjs
//
// Dezelfde controles als het rapport, maar als toets: elke bevinding laat deze
// toets falen. Aandachtspunten (een bestand dat nog niet is opgehaald) niet;
// zie valideer_jeugd.test.mjs voor waarom.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bevindingen, aandachtspunten } from './valideer_sociaal.mjs';

test('de databestanden van de sociale en de vier nieuwe domeinen doorstaan alle controles', () => {
  const regels = bevindingen.map((b) => `${b.bestand} · ${b.waar}: ${b.detail}`);
  assert.deepEqual(regels, [], `\n${regels.join('\n')}\n`);
});

test('de aandachtspunten zijn benoemd en niet stil', () => {
  for (const a of aandachtspunten) {
    assert.equal(typeof a.bestand, 'string');
    assert.ok(a.detail?.length > 10, `aandachtspunt zonder uitleg: ${JSON.stringify(a)}`);
  }
});
