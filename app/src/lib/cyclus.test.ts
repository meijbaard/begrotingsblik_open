// node --test app/src/lib/cyclus.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { cyclus, cyclusVenster, type Stukken } from './cyclus.ts';

// Woudenberg zoals in de repo op 10-12-2026: de stukkenlijst uit
// de lijst P&C-stukken (vanaf 2025), plus de cijfers.
const woudenberg = (): Stukken => ({
  pc: [
    { soort: 'kadernota', jaar: 2025 }, { soort: 'kadernota', jaar: 2026 },
    { soort: 'jaarstukken', jaar: 2025 },
    { soort: 'voorjaarsnota', jaar: 2025 }, { soort: 'voorjaarsnota', jaar: 2026 },
    { soort: 'begroting', jaar: 2026 }, { soort: 'begroting', jaar: 2027 },
    { soort: 'najaarsnota', jaar: 2025 }, { soort: 'najaarsnota', jaar: 2026 },
  ],
  rekeningen: ['2021', '2022', '2023', '2024', '2025'],
  begrotingen: ['2022', '2023', '2024', '2025', '2026', '2027', '2028', '2029', '2030'],
  rapportages: { 2025: ['voorjaar', 'najaar'], 2026: ['voorjaar', 'najaar'] },
});
const met = (s: Stukken, soort: string, jaar: number) => ({ ...s, pc: [...s.pc!, { soort, jaar }] });

test('december na de najaarsnota: richting jaarrekening, voorjaarsnota en kadernota', () => {
  const c = cyclus('2026-12-10', met(woudenberg(), 'kadernota', 2027));
  assert.equal(c.laatste?.naam, 'Najaarsnota 2026');
  assert.equal(c.volgende?.naam, 'Jaarrekening 2026');
  assert.match(c.zin, /bijna rond/);
  assert.match(c.zin, /juni\/juli 2027 komen jaarrekening 2026, voorjaarsnota 2027 en kadernota 2028, vaak tegelijk/);
  assert.deepEqual(c.achter, []);
  assert.deepEqual(cyclusVenster(c).map((s) => s.naam),
    ['Begroting 2027', 'Najaarsnota 2026', 'Jaarrekening 2026', 'Voorjaarsnota 2027', 'Kadernota 2028']);
});

test('een kadernota die in de zomer ontbrak, staat in december als achter', () => {
  // Zo staat Woudenberg er in de repo bij: er is geen kadernota 2027 ingelezen.
  const c = cyclus('2026-12-10', woudenberg());
  assert.deepEqual(c.achter.map((s) => s.naam), ['Kadernota 2027']);
  assert.equal(c.laatste?.naam, 'Najaarsnota 2026');
  assert.ok(cyclusVenster(c).some((s) => s.naam === 'Kadernota 2027'));
});

test('de kadernota is de opmaat naar de begroting', () => {
  const s = met(woudenberg(), 'kadernota', 2027);
  s.pc = s.pc!.filter((p) => !(p.jaar === 2027 && p.soort === 'begroting'));
  s.pc = s.pc.filter((p) => !(p.jaar === 2026 && p.soort === 'najaarsnota'));
  s.rapportages = { 2026: ['voorjaar'] };
  s.begrotingen = s.begrotingen.filter((j) => j !== '2027');
  const c = cyclus('2026-08-20', s);
  assert.equal(c.laatste?.naam, 'Kadernota 2027');
  assert.match(c.zin, /opmaat naar de begroting 2027/);
  assert.match(c.zin, /oktober\/november 2026 komen begroting 2027 en najaarsnota 2026/);
});

test('meerjarenraming telt vóór september niet als de nieuwe begroting', () => {
  const s: Stukken = { pc: null, rekeningen: ['2025'], begrotingen: ['2026', '2027', '2028'],
    rapportages: { 2026: ['voorjaar'] } };
  const c = cyclus('2026-07-15', s);
  assert.equal(c.stappen.find((x) => x.naam === 'Begroting 2027')?.ingelezen, false);
  assert.equal(c.laatste?.naam, 'Voorjaarsnota 2026');
  assert.equal(c.volgende?.naam, 'Begroting 2027');
});

test('najaarsnota in november is nog niet te laat', () => {
  const s = woudenberg();
  s.pc = s.pc!.filter((p) => !(p.jaar === 2026 && p.soort === 'najaarsnota'));
  s.rapportages = { 2026: ['voorjaar'] };
  const c = cyclus('2026-11-20', s);
  assert.equal(c.volgende?.naam, 'Najaarsnota 2026');
  assert.ok(!c.achter.some((x) => x.soort === 'najaarsnota'));
});

test('een ontbrekende jaarrekening na de zomer is achter', () => {
  const s = met(woudenberg(), 'kadernota', 2027);
  s.pc = s.pc!.filter((p) => p.soort !== 'jaarstukken');
  s.rekeningen = s.rekeningen.filter((j) => j !== '2025');
  const c = cyclus('2026-12-10', s);
  assert.deepEqual(c.achter.map((x) => x.naam), ['Jaarrekening 2025']);
});

test('zonder stukkenlijst geen kadernota; zonder rapportages ook geen voor- en najaarsnota', () => {
  const s: Stukken = { pc: null, rekeningen: ['2025'], begrotingen: ['2026', '2027'], rapportages: null };
  const c = cyclus('2026-12-10', s);
  assert.ok(c.stappen.every((x) => x.soort === 'jaarstukken' || x.soort === 'begroting'));
  assert.equal(c.laatste?.naam, 'Begroting 2027');
  assert.equal(c.volgende?.naam, 'Jaarrekening 2026');
  assert.deepEqual(c.achter, []);
});

test('zonder enig stuk een eerlijke zin en geen vraag', () => {
  const c = cyclus('2026-12-10', { pc: null, rekeningen: [], begrotingen: [], rapportages: null });
  assert.equal(c.laatste, null);
  assert.equal(c.vraag, '');
  assert.match(c.zin, /nog geen recente/);
});
