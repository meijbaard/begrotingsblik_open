import test from 'node:test';
import assert from 'node:assert/strict';
import { alsGetal, bestandsnaam, csvCel, maakCsv, type Cel } from './csv.ts';

const cel = (tekst: string, getal = false, breed = 1, hoog = 1): Cel => ({ tekst, getal, breed, hoog });
const regels = (r: Cel[][]) => maakCsv(r).replace('\ufeff', '').trimEnd().split('\r\n');

test('bedragen worden gewone getallen', () => {
  assert.equal(alsGetal('€ 21.971k'), '21971000');
  assert.equal(alsGetal('−€ 14.820k'), '-14820000');
  assert.equal(alsGetal('€ -1.234'), '-1234');
  assert.equal(alsGetal('+€\u00a05,6 mln'), '5600000');
  assert.equal(alsGetal('€ 1,25 mld'), '1250000000');
  assert.equal(alsGetal('12,5'), '12,5');
  assert.equal(alsGetal('2025'), '2025');
});

test('wat geen getal is, blijft tekst', () => {
  for (const t of ['6.71', '0.10', '12%', '40 ha', '2024–2025', 'k', '', '+-3']) assert.equal(alsGetal(t), null, t);
});

test('een getal in een tekstkolom blijft zoals het is', () => {
  assert.equal(csvCel('1.234'), '1.234');
  assert.equal(csvCel('1.234', true), '1234');
  assert.equal(csvCel('–', true), '');
});

test('scheidingstekens en formules kunnen geen kwaad', () => {
  assert.equal(csvCel('a; "b"'), '"a; ""b"""');
  assert.equal(csvCel('=1+1'), "'=1+1");
  assert.equal(csvCel('+3,2%', true), '+3,2%');
});

test('samengevoegde cellen houden de kolommen recht', () => {
  assert.deepEqual(regels([
    [cel('Jaar', false, 1, 2), cel('Bedrag', false, 2)],
    [cel('raming'), cel('realisatie')],
    [cel('2025'), cel('€ 1k', true), cel('€ 2k', true)],
  ]), ['Jaar;Bedrag;', ';raming;realisatie', '2025;1000;2000']);
});

test('de bestandsnaam is overal bruikbaar', () => {
  assert.equal(bestandsnaam('Súdwest-Fryslân', 'Lasten & baten × €1.000'), 'sudwest-fryslan-lasten-baten-1-000.csv');
  assert.equal(bestandsnaam(''), 'tabel.csv');
});
