// node --test scripts/kaartlevenscyclus.test.mjs
//
// Elke Leaflet-kaart ruimt bij het verlaten van de pagina álles op wat nog naar
// hem wijst.
//
// DE FOUT DIE DIT DICHT
//   `kaart.remove()` haalt de kaart uit het DOM. Maar twee dingen bleven daarna
//   naar diezelfde kaart wijzen: de ResizeObserver op de container, en de
//   setTimeout van 400ms die de kaart na het monteren hermeet. Allebei riepen ze
//   `invalidateSize()` aan op een kaart zonder DOM:
//
//     Uncaught TypeError: can't access property "_leaflet_pos", t is undefined
//
//   `kaart?.invalidateSize()` hielp daar niet tegen. De variabele wees na
//   `remove()` nog steeds naar het kapotte object, dus de optional chaining
//   sloeg nooit aan — hij beschermt tegen "nog niet gemaakt", niet tegen "al
//   opgeruimd".
//
//   Waarom dat meer was dan een regel in de console: een onafgevangen fout
//   tijdens het opbouwen van een pagina laat Vue met een halve boom achter. De
//   navigatie is dan afgerond, de oude pagina is weg, de nieuwe komt niet, en
//   <main> blijft leeg zonder dat er iets op het scherm verschijnt.
//
// WAAROM EEN TOETS EN GEEN OPMERKING
//   Er zijn drie kaartpagina's en ze zijn van elkaar overgeschreven. De vólgende
//   kaart wordt ook van een van deze drie overgeschreven, en dan hoort de
//   opruiming mee te komen in plaats van de fout.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

// Pagina's én onderdelen: sinds de sociale domeinen zitten twee
// kaarten in een onderdeel (RegioKaart.vue, BuurtKaart.vue) dat op tien
// pagina's terugkomt, en GebiedKaart.vue deed dat al.
const mappen = [new URL('../app/src/pages/', import.meta.url), new URL('../app/src/components/', import.meta.url)];
const paginas = mappen.flatMap((map) => readdirSync(map)
  .filter((n) => n.endsWith('.vue'))
  .map((n) => ({ naam: n, bron: readFileSync(new URL(n, map), 'utf8') })))
  // Alleen Leaflet-kaarten: de kop en DomeinNav meten zich ook met een
  // ResizeObserver, maar hebben geen kaart om op te ruimen.
  .filter((p) => p.bron.includes('laadLeaflet'))
  .filter((p) => p.bron.includes('new ResizeObserver') || p.bron.includes('invalidateSize'));

test('de kaartpagina\'s zijn gevonden', () => {
  assert.ok(paginas.length >= 3,
    `maar ${paginas.length} kaartpagina's gevonden; klopt de zoekopdracht nog?`);
});

test('elke ResizeObserver wordt losgekoppeld bij het verlaten van de pagina', () => {
  const fout = paginas
    .filter((p) => !/waarnemer\?\.disconnect\(\)/.test(p.bron))
    .map((p) => p.naam);
  assert.deepEqual(fout, [],
    'deze pagina\'s koppelen hun ResizeObserver niet los; hij blijft daarna '
    + 'invalidateSize() aanroepen op een kaart zonder DOM: ' + fout.join(', '));
});

test('de hermeet-klok wordt geannuleerd bij het verlaten van de pagina', () => {
  // Navigeer je binnen 400ms weg, dan vuurt de timeout op een opgeruimde kaart.
  const fout = paginas
    .filter((p) => !/clearTimeout\(hermeetKlok\)/.test(p.bron))
    .map((p) => p.naam);
  assert.deepEqual(fout, [],
    'deze pagina\'s annuleren hun hermeet-timeout niet: ' + fout.join(', '));
});

test('de kaartvariabele gaat na remove() op null', () => {
  // Zonder dit is elke `kaart?.`-guard in het bestand een schijnbescherming.
  const fout = paginas
    .filter((p) => !/kaart\?\.remove\(\);\s*\n\s*kaart = null;/.test(p.bron))
    .map((p) => p.naam);
  assert.deepEqual(fout, [],
    'deze pagina\'s laten `kaart` na remove() naar het opgeruimde object wijzen, '
    + 'waardoor `kaart?.` nooit aanslaat: ' + fout.join(', '));
});

test('geen enkele kaartpagina ruimt nog alleen de kaart op', () => {
  // Het patroon dat de storing veroorzaakte, letterlijk: onBeforeUnmount met
  // niets anders dan remove().
  const fout = paginas
    .filter((p) => /onBeforeUnmount\(\(\) =>\s*\{?\s*kaart\?\.remove\(\);?\s*\}?\s*\);/.test(p.bron))
    .map((p) => p.naam);
  assert.deepEqual(fout, [],
    'deze pagina\'s ruimen alleen de kaart op en laten de waarnemer en de klok '
    + 'staan: ' + fout.join(', '));
});

test('een fout in een pagina levert geen stilte meer op', () => {
  // De systeemreparatie naast de drie kaartpagina's: welke fout er ook optreedt,
  // er verschijnt iets op het scherm in plaats van een leeg <main>.
  const main = readFileSync(new URL('../app/src/main.ts', import.meta.url), 'utf8');
  assert.match(main, /app\.config\.errorHandler/,
    'er is geen globale foutafhandeling meer; dan is een fout in een component '
    + 'opnieuw een wit scherm zonder melding');
  assert.match(main, /laadfout\.value = \{[\s\S]{0,120}soort: 'stuk'/,
    'de foutafhandeling zet geen zichtbare staat');
  assert.match(main, /console\.error/,
    'de fout gaat niet meer naar de console; daar staat de stacktrace');
});
