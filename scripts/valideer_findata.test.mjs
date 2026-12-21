// node --test scripts/valideer_findata.test.mjs
// Faalt zodra er een somfout in de FinData opduikt die niet als bekend en
// verklaard in UITGEZONDERD staat. Zo blijft de datalaag intern consistent.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bevindingen, isUitgezonderd, UITGEZONDERD } from './valideer_findata.mjs';

test('geen onverklaarde somfouten in de FinData', () => {
  const echt = bevindingen.filter((b) => !isUitgezonderd(b));
  const uitleg = echt.map((b) => `${b.slug} ${b.waar}: ${b.detail}`).join('\n  ');
  assert.equal(echt.length, 0, echt.length ? `\n  ${uitleg}\n` : '');
});

test('elke uitzondering dekt ook echt een bestaande afwijking', () => {
  // Een uitzondering die nergens meer op slaat is dode documentatie: dan is
  // de bron gecorrigeerd en mag de regel weg.
  for (const u of UITGEZONDERD) {
    const raak = bevindingen.some((b) => b.slug === u.slug && b.waar.startsWith(u.waar));
    assert.ok(raak, `uitzondering zonder bijbehorende afwijking: ${u.slug} ${u.waar}`);
  }
});
