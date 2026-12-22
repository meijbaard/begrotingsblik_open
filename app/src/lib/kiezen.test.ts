// node --test app/src/lib/kiezen.test.ts: het adres van een gemeente en het zoekveld.
import test from 'node:test';
import assert from 'node:assert/strict';
import { voorvoegsel, opBasis, adresVoor } from './adres.ts';
import { zoekGemeenten } from './zoekgemeente.ts';

test('de gemeente staat in de hostnaam', () => {
  const b = 'begrotingsblik.nl';
  assert.equal(voorvoegsel('Soest.begrotingsblik.nl', b), 'soest');
  for (const h of ['begrotingsblik.nl', 'www.begrotingsblik.nl', 'localhost', 'a.b.begrotingsblik.nl', 'soest.nepbegrotingsblik.nl']) {
    assert.equal(voorvoegsel(h, b), '', h);
  }
  assert.equal(voorvoegsel('soest.begrotingsblik.nl', ''), '');
  assert.equal(opBasis('www.begrotingsblik.nl', b), true);
  assert.equal(opBasis('nepbegrotingsblik.nl', b), false);
  assert.equal(opBasis('localhost', ''), false);
});

test('een andere gemeente houdt de pagina en de rest van het adres, met poort', () => {
  assert.equal(adresVoor('soest', 'https://begrotingsblik.nl/benchmark?gemeente=soest&vergelijk=provincie#x', 'begrotingsblik.nl'),
    'https://soest.begrotingsblik.nl/benchmark?vergelijk=provincie#x');
  assert.equal(adresVoor('soest', 'http://baarn.localhost:8080/', 'localhost'), 'http://soest.localhost:8080/');
  assert.equal(adresVoor('', 'https://soest.begrotingsblik.nl/', 'begrotingsblik.nl'), 'https://begrotingsblik.nl/');
});

const lijst = [
  { slug: 'baarn', naam: 'Baarn', volledig: true }, { slug: 'barneveld', naam: 'Barneveld' },
  { slug: 'den-haag', naam: "'s-Gravenhage", ook: 'Den Haag' }, { slug: 'sudwest-fryslan', naam: 'Súdwest-Fryslân' },
  { slug: 'wijk-bij-duurstede', naam: 'Wijk bij Duurstede' }, { slug: 'oude-ijsselstreek', naam: 'Oude IJsselstreek' },
  { slug: 'ijsselstein', naam: 'IJsselstein' },
];
const vind = (v: string) => zoekGemeenten(lijst, v).map((g) => g.slug);

test('zoeken zonder accenten en leestekens, ook op de gangbare naam, begin van de naam eerst', () => {
  assert.deepEqual(vind('sudwest'), ['sudwest-fryslan']);
  assert.deepEqual(vind('Den Ha'), ['den-haag']);
  assert.deepEqual(vind('gravenhage'), ['den-haag']);
  assert.deepEqual(vind('duur'), ['wijk-bij-duurstede']);
  assert.deepEqual(vind('ijssel'), ['ijsselstein', 'oude-ijsselstreek']);
  assert.deepEqual(vind('ba'), ['baarn', 'barneveld']);
  assert.deepEqual(vind('xyz'), []);
  assert.deepEqual(vind(' '), ['baarn'], 'leeg: de gemeenten met alle pagina\'s');
});
