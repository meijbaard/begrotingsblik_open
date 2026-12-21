// node --test scripts/valideer_opvang.test.mjs
//
// Dezelfde controles als het rapport, maar als toets: elke bevinding laat deze
// toets falen. Aandachtspunten niet — die horen bij data die klopte toen hij
// werd opgehaald maar aandacht verdient, zoals een peiling die verouderd is.
// Een harde faal daarop zou elke commit blokkeren tot iemand de pijplijn
// draait, en dan wordt de wachter weggewerkt in plaats van gehoord.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bevindingen, aandachtspunten } from './valideer_opvang.mjs';

test('de databestanden van Opvang & nieuwkomers doorstaan alle controles', () => {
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

// Het verdeelbesluit dat de opgave van Woudenberg op nul zette, gaat over één
// gemeente. Tot 28-11-2026 stond het bij elke gemeente op de pagina
// Asielopvang. De validator eist het veld 'gemeenten'; deze toets legt vast
// dat juist dít item alleen bij Woudenberg hoort, en dat elk item dat een
// gemeentenaam in de titel draagt niet stil op '*' staat.
test('beleid.json: een besluit over één gemeente staat alleen bij die gemeente', async () => {
  const { readFileSync } = await import('node:fs');
  const beleid = JSON.parse(readFileSync(new URL('../data/opvang/beleid.json', import.meta.url), 'utf8'));
  const register = JSON.parse(readFileSync(new URL('../data/gemeenten/index.json', import.meta.url), 'utf8'));
  assert.equal(beleid.items.find((i) => i.id === 'verdeelbesluit-2024-woudenberg-nul'), undefined,
    'het verdeelbesluit van Woudenberg staat weer in het algemene beleid.json');
  for (const i of beleid.items) assert.deepEqual(i.gemeenten, ['*'], `${i.id}: alleen '*' in beleid.json`);
  for (const i of beleid.items) {
    for (const g of register.gemeenten) {
      if (new RegExp(`\\b${g.naam}\\b`, 'i').test(`${i.titel} ${i.samenvatting}`)) {
        assert.ok(!i.gemeenten.includes('*'), `${i.id} noemt ${g.naam} maar staat op '*'`);
      }
    }
  }
});
