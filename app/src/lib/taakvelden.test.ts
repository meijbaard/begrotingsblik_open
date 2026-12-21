// node --test app/src/lib/taakvelden.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { tvKolommen } from './taakvelden.ts';

test('tvKolommen leidt budget/realisatie/prev af uit TV_KOLOM', () => {
  // Woudenberg
  assert.deepEqual(tvKolommen({ rek2025: 0, defBeg2025: 1, primBeg2025: 2, rek2024: 3 }),
    { rek: 0, budget: 1, prev: 3, jaar: '2025' });
  // Baarn: prev pakt liefst de begroting van het vorige jaar
  assert.deepEqual(tvKolommen({ rek2025: 0, defBeg2025: 1, rek2024: 2, defBeg2024: 3 }),
    { rek: 0, budget: 1, prev: 3, jaar: '2025' });
  // Soest: géén begroting na wijziging
  assert.deepEqual(tvKolommen({ rek2025: 0, rek2024: 1 }),
    { rek: 0, budget: null, prev: 1, jaar: '2025' });
  // Ontbreekt TV_KOLOM
  assert.equal(tvKolommen(undefined), null);
  assert.equal(tvKolommen(null), null);
});

test('tvKolommen kiest op naam: het hoogste rekeningjaar, waar die kolom ook staat', () => {
  // TV_KOLOM staat op jaar aflopend. Komt er een begroting van een
  // later jaar bij, dan staat die op index 0 — en een lezer die positie 0 nam,
  // toonde begrotingsbedragen als rekening. Hier staat die begroting vooraan en
  // lopen de sleutels door elkaar.
  assert.deepEqual(tvKolommen({ primBeg2026: 0, rek2024: 1, rek2025: 2, defBeg2025: 3 }),
    { rek: 2, budget: 3, prev: 1, jaar: '2025' });
});

test('geen pagina of component leest TV_KOLOM buiten tvKolommen() om, of een kolom op positie', () => {
  // De kolomvolgorde verschilt per gemeente en per jaar. Elke regel die TV_KOLOM
  // noemt, geeft hem aan tvKolommen(), of staat hieronder met een reden.
  // Per regel en niet per bestand: een vrijstelling voor heel Financien.vue zou
  // ook een nieuwe positionele lezing daar stil laten passeren.
  const OP_NAAM = [
    { pad: 'pages/Financien.vue', fragment: 'fin.TV_KOLOM ?? {}',
      reden: 'zoekt de rekeningkolom van het CBS-jaar op naam: kolommen[`rek${iv3Jaar}`]' },
  ];
  const wortel = new URL('../', import.meta.url);
  const bestanden: string[] = [];
  for (const map of ['pages/', 'components/']) {
    for (const naam of readdirSync(new URL(map, wortel)).filter((n) => n.endsWith('.vue'))) {
      bestanden.push(map + naam);
    }
  }
  assert.ok(bestanden.length > 20, `maar ${bestanden.length} bestanden gevonden`);

  const fout: string[] = [];
  const gebruikt = new Set<string>();
  for (const pad of bestanden) {
    readFileSync(new URL(pad, wortel), 'utf8').split('\n').forEach((regel, i) => {
      if (/^\s*(\/\/|\*|<!--)/.test(regel)) return;
      if (/\.(l|b)\??\.?\[\s*\d+\s*\]/.test(regel)) {
        fout.push(`${pad}:${i + 1}  een kolom op positie: ${regel.trim()}`);
      }
      if (regel.includes('TV_KOLOM') && !regel.includes('tvKolommen(')) {
        const vrij = OP_NAAM.find((u) => u.pad === pad && regel.includes(u.fragment));
        if (vrij) gebruikt.add(vrij.pad + vrij.fragment);
        else fout.push(`${pad}:${i + 1}  TV_KOLOM buiten tvKolommen() om: ${regel.trim()}`);
      }
    });
  }
  assert.deepEqual(fout, [],
    'deze regels lezen een taakveldkolom niet via tvKolommen():\n  ' + fout.join('\n  '));
  assert.deepEqual(OP_NAAM.filter((u) => !gebruikt.has(u.pad + u.fragment)).map((u) => u.pad), [],
    'deze vrijstellingen dekken niets meer en kunnen weg');
});
