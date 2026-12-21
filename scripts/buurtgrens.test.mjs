// node --test scripts/buurtgrens.test.mjs
//
// Kleine buurten krijgen geen cijfers. Bij minder dan 200 inwoners gaat een
// telling als "20 bijstandsontvangers" over herkenbare mensen. Deze toets
// houdt beide soorten gepubliceerde buurtbestanden eraan:
//   - data/gemeenten/<slug>/buurtcijfers.json
//   - data/gemeenten/<slug>/<slug>_cbs.js
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import vm from 'node:vm';

const WORTEL = new URL('../', import.meta.url);
const lees = (p) => readFileSync(new URL(p, WORTEL), 'utf8');
const GRENS = 200;
const slugs = readdirSync(new URL('data/gemeenten/', WORTEL), { withFileTypes: true })
  .filter((d) => d.isDirectory()).map((d) => d.name);

test('<slug>_cbs.js: geen cijfers in een jaar onder de grens', () => {
  let bestanden = 0;
  for (const slug of slugs) {
    const pad = `data/gemeenten/${slug}/${slug}_cbs.js`;
    if (!existsSync(new URL(pad, WORTEL))) continue;
    bestanden++;
    const ctx = { window: {} };
    vm.runInNewContext(lees(pad), ctx);
    for (const [code, b] of Object.entries(ctx.window.CBS_WB.buurten)) {
      for (const [jaar, n] of Object.entries(b.tijdreeksen.aantal_inwoners ?? {})) {
        if (n == null || n >= GRENS) continue;
        for (const [sleutel, reeks] of Object.entries(b.tijdreeksen)) {
          if (sleutel === 'aantal_inwoners') continue;
          assert.equal(reeks[jaar] ?? null, null, `${pad} ${code} ${jaar} (${n} inwoners): ${sleutel}`);
        }
      }
    }
  }
  assert.ok(bestanden >= 1);
});

test('buurtcijfers.json: kleine buurten zonder waarden', () => {
  let bestanden = 0;
  for (const slug of slugs) {
    const pad = `data/gemeenten/${slug}/buurtcijfers.json`;
    if (!existsSync(new URL(pad, WORTEL))) continue;
    bestanden++;
    for (const f of JSON.parse(lees(pad)).features) {
      const n = f.properties.inwoners;
      if (n == null || n >= GRENS) continue;
      assert.deepEqual(f.properties.w, {}, `${pad} ${f.properties.code} (${n} inwoners)`);
    }
  }
  assert.ok(bestanden >= 1);
});
