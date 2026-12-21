// node --test scripts/valideer_jeugd.test.mjs
//
// Dezelfde controles als het rapport, maar als toets: elke bevinding laat deze
// toets falen. Aandachtspunten niet — die horen bij data die klopte toen hij
// werd opgehaald maar aandacht verdient, zoals een peiling die verouderd is.
// Een harde faal daarop zou elke commit blokkeren tot iemand de pijplijn
// draait, en dan wordt de wachter weggewerkt in plaats van gehoord.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bevindingen, aandachtspunten } from './valideer_jeugd.mjs';

test('de databestanden van Jeugd doorstaan alle controles', () => {
  const regels = bevindingen.map((b) => `${b.bestand} · ${b.waar}: ${b.detail}`);
  assert.deepEqual(regels, [], `\n${regels.join('\n')}\n`);
});

test('de aandachtspunten zijn benoemd en niet stil', () => {
  // Geen eis aan het aantal: het punt is dat ze door de validator heen komen
  // als tekst en niet als stilte. Deze toets faalt dus alleen als de vorm
  // ervan breekt.
  for (const a of aandachtspunten) {
    assert.equal(typeof a.bestand, 'string', 'aandachtspunt zonder bestand');
    assert.equal(typeof a.waar, 'string', 'aandachtspunt zonder plaats');
    assert.ok(a.detail?.length > 10, `aandachtspunt zonder uitleg: ${JSON.stringify(a)}`);
  }
});
