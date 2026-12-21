// data/benchmark_publiek.json: het overzicht over alle gemeenten, uit de
// cijferbestanden.
//
//   node scripts/genereer_benchmark.mjs                schrijft het bestand
//   node scripts/genereer_benchmark.mjs --controleer   faalt als het achterloopt
import path from 'node:path';
import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { benchmarkUit } from './lib/benchmark.mjs';
import { exportUitBestanden, gemeentenMap, leesJson, schrijfJson } from './findata_bestand.mjs';

export const benchmarkPad = (map = gemeentenMap()) => path.join(map, '..', 'benchmark_publiek.json');

export function benchmarkUitBestanden(map = gemeentenMap()) {
  const { gemeenten } = exportUitBestanden(map);
  return benchmarkUit(leesJson(path.join(map, 'index.json')), (slug) => gemeenten[slug].fin);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const pad = benchmarkPad();
  const nieuw = benchmarkUitBestanden();
  if (process.argv.includes('--controleer')) {
    const gelijk = existsSync(pad) && JSON.stringify(JSON.parse(readFileSync(pad, 'utf8'))) === JSON.stringify(nieuw);
    console.log(gelijk ? 'benchmark_publiek.json is actueel.' : 'benchmark_publiek.json loopt achter: draai node scripts/genereer_benchmark.mjs');
    if (!gelijk) process.exitCode = 1;
  } else {
    console.log(schrijfJson(pad, nieuw) ? 'benchmark_publiek.json geschreven.' : 'benchmark_publiek.json was al actueel.');
  }
}
