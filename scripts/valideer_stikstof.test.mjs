// node --test scripts/valideer_stikstof.test.mjs
// Faalt zodra een databestand van de sectie Landelijk gebied een cijfer
// zonder verantwoording, een dode bronverwijzing of een inconsistente reeks
// bevat. Bewust zonder uitzonderingslijst: de verantwoording bij een cijfer
// schrijf je zelf, dus een gat daarin is nooit "bekend en verklaard".
import test from 'node:test';
import assert from 'node:assert/strict';
import { bevindingen } from './valideer_stikstof.mjs';

test('de stikstofdata is intern consistent en volledig verantwoord', () => {
  const uitleg = bevindingen.map((b) => `${b.bestand} · ${b.waar}: ${b.detail}`).join('\n  ');
  assert.equal(bevindingen.length, 0, bevindingen.length ? `\n  ${uitleg}\n` : '');
});
