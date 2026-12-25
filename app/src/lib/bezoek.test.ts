// node --test app/src/lib/bezoek.test.ts
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { teller } from './bezoek.ts';

const SRC = 'https://teller.voorbeeld.nl/bezoek.js';
const ID = '00000000-0000-4000-8000-000000000000';

test('zonder instelling telt de site niets', () => {
  assert.equal(teller(undefined, undefined), null);
  assert.equal(teller('', ''), null);
  assert.equal(teller(SRC, ''), null);
  assert.equal(teller('', ID), null);
});

test('alleen een https-script met een geldig id', () => {
  assert.deepEqual(teller(SRC, ID), { src: SRC, id: ID });
  assert.equal(teller('http://teller.voorbeeld.nl/bezoek.js', ID), null);
  assert.equal(teller('javascript:alert(1)', ID), null);
  assert.equal(teller(SRC, 'geen-id'), null);
});
