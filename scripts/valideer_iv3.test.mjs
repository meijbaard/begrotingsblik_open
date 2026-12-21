// node --test scripts/valideer_iv3.test.mjs
// Faalt zodra een databestand van de Iv3-laag een cijfer zonder verantwoording,
// een dode bronverwijzing, een verkeerd aantal taakvelden of een levering
// zonder algemene uitkering bevat. Bewust zonder uitzonderingslijst: de data
// komt uit één pijplijn, en een gat daarin repareer je in de pijplijn.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bevindingen } from './valideer_iv3.mjs';

test('de Iv3-data per gemeente is intern consistent en volledig verantwoord', () => {
  const uitleg = bevindingen.map((b) => `${b.bestand} · ${b.waar}: ${b.detail}`).join('\n  ');
  assert.equal(bevindingen.length, 0, bevindingen.length ? `\n  ${uitleg}\n` : '');
});
