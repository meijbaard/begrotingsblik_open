import test from 'node:test';
import assert from 'node:assert/strict';
import { PROVINCIE_CODE, landelijkeProvincie, padVoor, zetProvincie } from './landelijk.ts';

test('een verwerkte gemeente leest de gewone bestanden', () => {
  zetProvincie(null);
  assert.equal(padVoor('jeugd', 'gebruik.json'), 'jeugd/gebruik.json');
  assert.equal(landelijkeProvincie(), null);
});

test('een landelijke gemeente leest de cijfers van haar provincie', () => {
  zetProvincie('Friesland');
  assert.equal(padVoor('sociaal', 'wmo.json'), 'landelijk/provincie/PV21/sociaal/wmo.json');
  // Wat voor heel Nederland hetzelfde is, blijft waar het staat.
  assert.equal(padVoor('sociaal', 'begrippen.json'), 'sociaal/begrippen.json');
  assert.equal(padVoor('iv3', 'taakvelden.json'), 'iv3/taakvelden.json');
  zetProvincie('Bestaat niet');
  assert.equal(landelijkeProvincie(), null);
  zetProvincie(null);
});

test('twaalf provincies, twaalf codes', () => {
  assert.equal(new Set(Object.values(PROVINCIE_CODE)).size, 12);
});
