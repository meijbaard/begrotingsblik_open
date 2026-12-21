// node --test app/src/lib/bedrag.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { bedragK, bedragEuro, bedragLeesbaarEuro, leesInvoerBedrag } from './bedrag.ts';

test('duizendtallen dragen altijd het k-achtervoegsel', () => {
  assert.equal(bedragK(3627), '€ 3.627k');
  assert.equal(bedragK(-662), '−€ 662k');
  assert.equal(bedragK(0), '€ 0k');
  assert.equal(bedragK(null), '–');
});

test('hele euro\'s zonder achtervoegsel, minteken vóór het euroteken', () => {
  assert.equal(bedragEuro(12345), '€ 12.345');
  assert.equal(bedragEuro(-5765), '−€ 5.765');
  assert.equal(bedragEuro(undefined), '–');
});

test('plus alleen op verzoek, en nooit op nul', () => {
  assert.equal(bedragK(3627, { plus: true }), '+€ 3.627k');
  assert.equal(bedragK(-3627, { plus: true }), '−€ 3.627k');
  assert.equal(bedragK(0, { plus: true }), '€ 0k');
});

test('afronding gebeurt vóór de tekenkeuze', () => {
  // −0,4 rondt naar −0 → geen minteken op "€ 0k"
  assert.equal(bedragK(-0.4), '€ 0k');
});

test('bedragLeesbaar: miljoenen met één decimaal, daaronder hele euro\'s', async () => {
  const { bedragLeesbaar } = await import('./bedrag.ts');
  assert.equal(bedragLeesbaar(3627), '€ 3,6 mln');
  assert.equal(bedragLeesbaar(275), '€ 275.000');
  assert.equal(bedragLeesbaar(-58), '−€ 58.000');
  assert.equal(bedragLeesbaar(-113), '−€ 113.000');
  assert.equal(bedragLeesbaar(1042), '€ 1,0 mln');
  assert.equal(bedragLeesbaar(-223.764), '−€ 223.764');
  assert.equal(bedragLeesbaar(2_500_000), '€ 2,5 mld');
  assert.equal(bedragLeesbaar(0), '€ 0');
  assert.equal(bedragLeesbaar(null), '–');
  assert.equal(bedragLeesbaar(Number.NaN), '–');
});

test('bedragLeesbaar: de mln-grens valt op het afgeronde bedrag, plus op verzoek', async () => {
  const { bedragLeesbaar } = await import('./bedrag.ts');
  assert.equal(bedragLeesbaar(999.96), '€ 999.960');
  assert.equal(bedragLeesbaar(1000), '€ 1,0 mln');
  assert.equal(bedragLeesbaar(153, { plus: true }), '+€ 153.000');
  assert.equal(bedragLeesbaar(-0.0004), '€ 0');
});

test("bedragLeesbaarEuro: hele euro's eerst naar duizenden, zoals de rest van het dashboard", () => {
  // De BUIG-cijfers uit de SiSa staan tot op de euro. Op het dashboard stond
  // daardoor "−€ 223.764" naast "€ 129.000".
  assert.equal(bedragLeesbaarEuro(-223764), '−€ 224.000');
  assert.equal(bedragLeesbaarEuro(2197897), '€ 2,2 mln');
  assert.equal(bedragLeesbaarEuro(400), '€ 0');
  assert.equal(bedragLeesbaarEuro(-501), '−€ 1.000');
  assert.equal(bedragLeesbaarEuro(1500, { plus: true }), '+€ 2.000');
  assert.equal(bedragLeesbaarEuro(null), '–');
});

test('leesInvoerBedrag: Nederlandse notatie, en wat niet te lezen is wordt een fout', () => {
  // De drie gevallen die eerder stil een lege cel of een factor duizend gaven.
  assert.deepEqual(leesInvoerBedrag('1.234,50'), { waarde: 1234.5 });
  assert.deepEqual(leesInvoerBedrag('€ 500'), { waarde: 500 });
  assert.deepEqual(leesInvoerBedrag('1.234'), { waarde: 1234 });
  assert.deepEqual(leesInvoerBedrag('1234'), { waarde: 1234 });
  assert.deepEqual(leesInvoerBedrag('12,5'), { waarde: 12.5 });
  assert.deepEqual(leesInvoerBedrag('-662'), { waarde: -662 });
  assert.deepEqual(leesInvoerBedrag('−€ 1.000'), { waarde: -1000 });
  // Alleen leeg betekent "leegmaken".
  assert.deepEqual(leesInvoerBedrag(''), { waarde: null });
  assert.deepEqual(leesInvoerBedrag('   '), { waarde: null });
  // Fouten, nooit NaN (dat werd via JSON null, dus een gewiste cel).
  for (const t of ['abc', '1.5', '1,234.50', '1e3', 'Infinity', '12,3,4', '€', '--5']) {
    const r = leesInvoerBedrag(t);
    assert.ok(r.fout, `"${t}" hoort een fout te geven, kreeg ${JSON.stringify(r)}`);
    assert.equal('waarde' in r, false);
  }
});
