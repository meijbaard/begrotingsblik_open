// node --test app/src/lib/spuk.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { spukBijleg, spukBijlegZin } from './spuk.ts';

// Woudenberg (financien.json, letterlijk overgenomen).
const WOUDENBERG = [
  { naam: 'Bekostigingsregeling opvang ontheemden', rijksbijdrage: 4053844, besteed: 3864794, restant: null, eind: 'nee' },
  { naam: 'IDO', rijksbijdrage: 13125, besteed: 13125, restant: 0, eind: 'nvt' },
  { naam: 'BUIG', rijksbijdrage: 2197897, besteed: 2421661, restant: -223764, eind: 'nvt' },
  { naam: 'Brede SPUK', rijksbijdrage: 210017, besteed: 214876, restant: 0, eind: 'nee' },
  { naam: 'OAB', rijksbijdrage: null, besteed: 160505, restant: 259035, eind: 'nee' },
  { naam: 'Inhalen COVID', rijksbijdrage: null, besteed: 33206, restant: 0, eind: 'ja' },
];

test('spukBijleg: een negatief restant is zeker, besteed boven bijdrage zonder restant is mogelijk', () => {
  const b = spukBijleg(WOUDENBERG);
  assert.deepEqual(b.zeker, [{ naam: 'BUIG', bedrag: 223764 }]);
  assert.deepEqual(b.mogelijk, []);
  assert.equal(spukBijlegZin('Woudenberg', b),
    'Bij BUIG legt Woudenberg € 224.000 zelf bij: daar is meer besteed dan het rijk vergoedt.');
});

test('spukBijleg: De Bilt, besteding boven de bijdrage zonder restant', () => {
  const b = spukBijleg([
    { naam: 'Opvang ontheemden', rijksbijdrage: 2370368, besteed: 4025656, restant: null, eind: 'nvt' },
    { naam: 'Brede SPUK', rijksbijdrage: 585422, besteed: 548235, restant: 37186, eind: 'nee' },
    { naam: 'Sport', rijksbijdrage: 52290, besteed: 351231, restant: null, eind: 'nvt' },
    { naam: 'Afgesloten', rijksbijdrage: 1, besteed: 99999, restant: null, eind: 'ja' },
  ]);
  assert.equal(b.zeker.length, 0);
  assert.deepEqual(b.mogelijk.map((m) => m.naam), ['Opvang ontheemden', 'Sport']);
  assert.equal(b.totaalMogelijk, 4025656 - 2370368 + 351231 - 52290);
  assert.match(spukBijlegZin('De Bilt', b), /^Bij 2 regelingen is .* meer besteed dan de rijksbijdrage van dat jaar; dat kan eigen geld zijn/);
});

test('spukBijleg: niets bij te leggen, en kleine verschillen onder de duizend euro tellen niet', () => {
  const b = spukBijleg([{ naam: 'X', rijksbijdrage: 1000, besteed: 1500, restant: null }, { naam: 'Y', restant: -400 }]);
  assert.equal(b.zeker.length + b.mogelijk.length, 0);
  assert.equal(spukBijlegZin('Eemnes', b), 'Bij geen van de lopende regelingen blijkt uit de verantwoording dat Eemnes zelf bijlegt.');
});
