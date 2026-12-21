// node --test app/src/lib/iconen.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { ICONEN, icoonVan } from './iconen.ts';
import { PAGINAS } from './paginas.ts';

test('elk icoon in de lijst is een echte component', () => {
  // Vangt een naam die wel in ICONEN staat maar niet is geïmporteerd: die is
  // dan undefined en zou als leeg vlak in het menu belanden.
  for (const [naam, icoon] of Object.entries(ICONEN)) {
    assert.ok(icoon, `${naam} staat in ICONEN maar is niet geïmporteerd`);
  }
});

test('elke pagina verwijst naar een bestaand icoon', () => {
  for (const p of PAGINAS) {
    assert.ok(Object.hasOwn(ICONEN, p.icoon), `${p.id} verwijst naar onbekend icoon ${p.icoon}`);
  }
});

test('een onbekende naam valt terug op het mapje en pakt niets van de prototype', () => {
  // Zonder Object.hasOwn zou ICONEN['constructor'] de geërfde Object opleveren,
  // en die gaat dan als component naar <component :is>.
  const mapje = icoonVan('bestaat-niet');
  for (const sleutel of ['constructor', '__proto__', 'toString', 'valueOf', 'hasOwnProperty']) {
    assert.equal(icoonVan(sleutel), mapje, `icoonVan('${sleutel}') mag niets van de prototype geven`);
  }
});

test('een bekende naam geeft niet het mapje', () => {
  const mapje = icoonVan('bestaat-niet');
  assert.notEqual(icoonVan('House'), mapje);
  assert.notEqual(icoonVan('Volleyball'), mapje);
});

