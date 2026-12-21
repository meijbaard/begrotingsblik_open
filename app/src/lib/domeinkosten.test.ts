// Toetsen voor lib/domeinkosten.ts: de kosten van een nieuw domein per taakveld.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DOMEIN_KOSTEN, domeinKosten, grootste } from './domeinkosten.ts';
import { DOMEINEN, PAGINAS } from './paginas.ts';
import { readFileSync } from 'node:fs';
import type { Iv3Gemeente } from './iv3.ts';

const tv = { taakvelden: {
  '5.1': { naam: 'Sportbeleid en activering', hoofdgroep: '5' },
  '5.2': { naam: 'Sportaccommodaties', hoofdgroep: '5' },
  '5.7': { naam: 'Openbaar groen en (openlucht) recreatie', hoofdgroep: '5' },
  '5.7a': { naam: 'Openbaar groen (splitsing)', hoofdgroep: '5', ouder: '5.7' },
} };

const lev = (t: Record<string, { l: number; b: number }>) => ({ plaatsing: 1 as const, opgehaald: '', taakvelden: t });
const g = { jaren: {
  2022: { jaarrekening: lev({ '5.1': { l: 100, b: 0 }, '5.2': { l: 900, b: 300 } }) },
  2023: { jaarrekening: lev({ '5.1': { l: 110, b: 0 }, '5.2': { l: 950, b: 300 }, '5.7': { l: 400, b: 0 } }) },
  2024: {
    begroting: lev({ '5.1': { l: 100, b: 0 }, '5.2': { l: 900, b: 300 }, '5.7': { l: 300, b: 0 } }),
    jaarrekening: lev({ '5.1': { l: 120, b: 0 }, '5.2': { l: 1000, b: 300 }, '5.7a': { l: 500, b: 50 } }),
  },
  2025: { begroting: lev({ '5.1': { l: 999, b: 0 } }) },
} } as unknown as Iv3Gemeente;

test('netto per taakveld, de splitsing bij haar ouder, alleen rekeningjaren', () => {
  const k = domeinKosten(DOMEIN_KOSTEN.vrijetijd, g, tv, { 2024: 10000 })!;
  assert.deepEqual(k.jaren, [2022, 2023, 2024]);
  assert.equal(k.laatste, 2024);
  assert.deepEqual(k.rijen.map((r) => r.code), ['5.1', '5.2', '5.7']);
  assert.equal(k.rijen[2].rekening[2024], 450);
  assert.equal(k.rijen[2].rekening[2022], 0);
  assert.equal(k.totaal.rekening[2024], 120 + 700 + 450);
  assert.equal(k.totaal.begroot, 100 + 600 + 300);
  assert.equal(k.perInwoner, Math.round((1270 * 1000) / 10000));
});

test('het grootste taakveld alleen als het minstens een kwart is', () => {
  const k = domeinKosten(DOMEIN_KOSTEN.vrijetijd, g, tv, null)!;
  assert.equal(grootste(k)?.code, '5.2');
  assert.equal(k.perInwoner, null);
});

test('zonder jaarrekening geen kosten', () => {
  assert.equal(domeinKosten(DOMEIN_KOSTEN.onderwijs, { jaren: { 2025: { begroting: lev({}) } } } as unknown as Iv3Gemeente, tv, null), null);
});

test('elke kostenpagina is een pagina van haar domein, en de taakvelden zijn die van het cluster', () => {
  const bron = readFileSync(new URL('../../../scripts/genereer_structureel.mjs', import.meta.url), 'utf8');
  const codes = (id: string) => JSON.parse(
    (new RegExp(`id: '${id}',[^\\n]*codes: (\\[[^\\]]*\\])`).exec(bron)?.[1] ?? '[]').replaceAll("'", '"')) as string[];
  const verwacht: Record<string, string[]> = {
    onderwijs: codes('onderwijs'),
    vrijetijd: codes('sport'),
    wonen: codes('ruimte'),
    buitenruimte: [...codes('verkeer'), ...codes('riool_afval'), ...codes('milieu')],
  };
  for (const [id, def] of Object.entries(DOMEIN_KOSTEN)) {
    const p = PAGINAS.find((x) => x.id === id);
    assert.equal(p?.domein, def.domein, id);
    assert.ok(DOMEINEN.some((d) => d.naam === def.domein), def.domein);
    assert.deepEqual([...def.codes].sort(), [...verwacht[id]].sort(), id);
  }
  assert.deepEqual(DOMEIN_KOSTEN.wonen.apart, codes('grex'));
});

test('wat apart staat, telt niet mee in het totaal', () => {
  const def = { domein: 'Vrije tijd', codes: ['5.1'], apart: ['5.2'], onderwerp: 'x' };
  const k = domeinKosten(def, g, tv, null)!;
  assert.equal(k.totaal.rekening[2024], 120);
  assert.deepEqual(k.apart.map((r) => [r.code, r.rekening[2024]]), [['5.2', 700]]);
});
