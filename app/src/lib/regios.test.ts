// node --test app/src/lib/regios.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { inOmgeving, type RegioRegister } from './regios.ts';

const R: RegioRegister = {
  regios: {
    'regio-amersfoort': { naam: 'Regio Amersfoort', leden: ['Woudenberg', 'Barneveld', 'Amersfoort'], volledig: true },
    'holland-rijnland': { naam: 'Holland Rijnland', leden: ['Kaag en Braassem', 'Leiden'], volledig: true },
  },
  gemeenten: {
    Woudenberg: { provincie: 'Utrecht', regios: ['regio-amersfoort'], buren: ['Scherpenzeel', 'Barneveld'] },
    Scherpenzeel: { provincie: 'Gelderland', regios: [] },
    Amersfoort: { provincie: 'Utrecht', regios: ['regio-amersfoort'] },
    Zeist: { provincie: 'Utrecht', regios: [] },
    Barneveld: { provincie: 'Gelderland', regios: ['regio-amersfoort'] },
    Ede: { provincie: 'Gelderland', regios: [] },
    'Kaag en Braassem': { provincie: 'Zuid-Holland', regios: ['holland-rijnland'] },
    Leiden: { provincie: 'Zuid-Holland', regios: ['holland-rijnland'] },
  },
  bestuursorganen: {
    'Provincie Utrecht': { soort: 'provincie', provincies: ['Utrecht'] },
    'Waterschap Vallei en Veluwe': { soort: 'waterschap', provincies: ['Utrecht', 'Gelderland'] },
  },
};

test('eerst de provincie: Kaag en Braassem ziet geen Utrechtse gemeenten of organen', () => {
  for (const o of ['Woudenberg', 'Amersfoort', 'Zeist', 'Barneveld', 'Provincie Utrecht', 'Waterschap Vallei en Veluwe']) {
    assert.equal(inOmgeving(o, 'Kaag en Braassem', R), false, o);
  }
  assert.equal(inOmgeving('Leiden', 'Kaag en Braassem', R), true);
  assert.equal(inOmgeving('Kaag en Braassem', 'Kaag en Braassem', R), true);
});

test('dan de regio: Woudenberg ziet Barneveld (Regio Amersfoort, Gelderland) maar niet Ede', () => {
  assert.equal(inOmgeving('Zeist', 'Woudenberg', R), true);
  assert.equal(inOmgeving('Barneveld', 'Woudenberg', R), true);
  assert.equal(inOmgeving('Ede', 'Woudenberg', R), false);
  assert.equal(inOmgeving('Leiden', 'Woudenberg', R), false);
  assert.equal(inOmgeving('Provincie Utrecht', 'Woudenberg', R), true);
  assert.equal(inOmgeving('Waterschap Vallei en Veluwe', 'Woudenberg', R), true);
});

test('zonder register of eigen gemeente: alles, zoals voorheen; een onbekend orgaan niet', () => {
  assert.equal(inOmgeving('Leiden', 'Woudenberg', null), true);
  assert.equal(inOmgeving('Leiden', 'Onbekend', R), true);
  assert.equal(inOmgeving('Provincie Nergens', 'Woudenberg', R), false);
});

test('dan de buren: Woudenberg ziet Scherpenzeel (Gelderland, geen regio) omdat het eraan grenst', () => {
  assert.equal(inOmgeving('Scherpenzeel', 'Woudenberg', R), true);
  // Buren werken één kant op: wie Woudenberg als buur heeft, zegt niets over Ede.
  assert.equal(inOmgeving('Ede', 'Woudenberg', R), false);
});

