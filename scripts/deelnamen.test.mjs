// Het voorbeeld bij een gedeelde link: de webserver vervangt twee vaste teksten in
// index.html door de naam van de gemeente. Verandert een van de twee kanten, dan
// valt de vervanging stil weg; daarom vergelijkt deze toets ze.
//
//   node --test scripts/deelnamen.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { deelnamen } from '../deploy/deelnamen.mjs';

const lees = (p) => readFileSync(new URL(`../${p}`, import.meta.url), 'utf8');
const { gemeenten } = JSON.parse(lees('data/landelijk/gemeenten.json'));

test('elke gemeente heeft een titel en een tekst', () => {
  const conf = deelnamen(gemeenten);
  assert.ok(gemeenten.length > 300);
  assert.match(conf, /^ {4}soest "Soest – Begrotingsblik";$/m);
  assert.match(conf, /^ {4}soest "Waar gaat het geld van Soest naartoe\?";$/m);
  assert.equal((conf.match(/ – Begrotingsblik";/g) ?? []).length, gemeenten.length);
});

test('een naam met tekens die de pagina kunnen breken, wordt geweigerd', () => {
  for (const naam of ['A"b', 'A<b>', 'A$b', 'A;b', 'A\nb']) {
    assert.throws(() => deelnamen([{ adres: 'a', naam }]), /onverwachte naam/);
  }
  assert.throws(() => deelnamen([{ adres: 'a b', naam: 'A' }]), /onverwacht adres/);
});

test('wat de webserver zoekt, staat precies één keer in index.html', () => {
  const zoek = [...lees('deploy/site.conf').matchAll(/sub_filter '([^']+)'/g)].map((m) => m[1]);
  assert.equal(zoek.length, 2);
  const html = lees('app/index.html');
  for (const z of zoek) assert.equal(html.split(z).length - 1, 1, z);
});
