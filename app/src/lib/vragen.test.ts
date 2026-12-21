// node --test app/src/lib/vragen.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { VRAGEN, vraagVan } from './vragen.ts';
import { PAGINAS } from './paginas.ts';

test('elke pagina van Financiën en Domeinen heeft een vraag en een gespreksvraag', () => {
  const zonder = PAGINAS.filter((p) => (p.sectie === 'Financiën' || p.sectie === 'Domeinen') && !VRAGEN[p.id]).map((p) => p.id);
  assert.deepEqual(zonder, [], `pagina's zonder vraag in lib/vragen.ts: ${zonder.join(', ')}`);
});

test('geen vraag voor een pagina die niet bestaat', () => {
  const vreemd = Object.keys(VRAGEN).filter((id) => !PAGINAS.some((p) => p.id === id));
  assert.deepEqual(vreemd, []);
});

test('beide zijn een vraag, kort genoeg voor één blik', () => {
  for (const [id, v] of Object.entries(VRAGEN)) {
    assert.ok(v.vraag.endsWith('?'), `${id}: de vraag eindigt niet op een vraagteken`);
    assert.ok(v.gesprek.endsWith('?'), `${id}: de gespreksvraag eindigt niet op een vraagteken`);
    assert.ok(v.vraag.length <= 90, `${id}: de vraag is langer dan 90 tekens`);
    assert.ok(v.gesprek.length <= 140, `${id}: de gespreksvraag is langer dan 140 tekens`);
  }
});

test('vraagVan: null zonder pagina of zonder vraag', () => {
  assert.equal(vraagVan('structureel')?.vraag, 'Is er structureel ruimte of een tekort?');
  assert.equal(vraagVan('start'), null);
  assert.equal(vraagVan(null), null);
});
