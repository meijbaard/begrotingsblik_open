// node --test scripts/router.test.mjs
//
// De router vangt een release op die tijdens je sessie langskomt.
//
// DE STORING DIE DIT BEWAAKT
//   Elke zwaardere pagina wordt lui geladen. Bij het klikken haalt de browser
//   een chunk op waarvan de bestandsnaam in de bundel staat die je NU draait.
//   Komt er intussen een nieuwe release, dan hebben alle chunks een nieuwe hash
//   en bestaat die naam niet meer. De import faalt, de navigatie gaat niet door,
//   en je ziet niets: geen melding, geen lege staat, alleen de vorige pagina.
//
// WAAROM DIT EEN TOETS IS EN GEEN OPMERKING
//   De reparatie hangt volledig aan één regex over een foutmelding. Die
//   meldingen verschillen per browser en zijn geen afspraak waar iemand zich
//   aan gecommitteerd heeft. Een tikfout erin levert exact de storing op die
//   hij moest voorkomen, en wel op de stilste manier: er gebeurt gewoon niets.
//   Vandaar dat deze toets de echte teksten van de drie motoren erdoorheen
//   haalt in plaats van te controleren dát er een regex staat.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const bron = readFileSync(new URL('../app/src/router/index.ts', import.meta.url), 'utf8');

/** De regex zoals hij in de router staat, echt uitgelezen en niet nagetypt.
 *  Een kopie hier zou toetsen dat mijn kopie klopt, niet dat de router klopt. */
function chunkRegex() {
  const m = bron.match(/const CHUNK_FOUT = (\/.+\/[a-z]*);/);
  assert.ok(m, 'CHUNK_FOUT is niet meer te vinden in de router');
  const laatste = m[1].lastIndexOf('/');
  return new RegExp(m[1].slice(1, laatste), m[1].slice(laatste + 1));
}

test('de drie browsers melden een verdwenen chunk elk anders, en alle drie worden herkend', () => {
  const regex = chunkRegex();
  // Letterlijke meldingen. Chrome en Edge plakken de URL erachter, Firefox en
  // Safari niet — vandaar dat de regex op een deel van de zin matcht en niet
  // op het geheel.
  const meldingen = {
    'Chrome / Edge': 'Failed to fetch dynamically imported module: https://begrotingsblik.nl/schil/Projecten-CEbU-tXB.js',
    Firefox: 'error loading dynamically imported module',
    Safari: 'Importing a module script failed.',
  };
  for (const [motor, melding] of Object.entries(meldingen)) {
    assert.ok(regex.test(melding), `${motor} wordt niet herkend: "${melding}"`);
  }
});

test('een gewone navigatiefout leidt niet tot een herlaad', () => {
  // Het tegenvoorbeeld, en dat telt hier zwaarder dan de treffers: een regex
  // die op álles matcht maakt van elke routefout een herlaad, en dan verdwijnt
  // een échte fout in een pagina die zichzelf steeds ververst.
  const regex = chunkRegex();
  for (const melding of [
    'Navigation aborted from "/" to "/dossiers" via a navigation guard.',
    'Network request failed',
    'TypeError: Cannot read properties of undefined',
    'Redirected when going from "/" to "/regio" via a navigation guard.',
  ]) {
    assert.ok(!regex.test(melding), `dit hoort géén herlaad te worden: "${melding}"`);
  }
});

test('de herlaadlus is afgeschermd en gaat naar het doelpad', () => {
  const start = bron.indexOf('router.onError(');
  assert.notEqual(start, -1, 'de onError-afhandeling is weg');
  const blok = bron.slice(start);

  // Zonder markering herlaadt een werkelijk verdwenen chunk eindeloos.
  assert.match(blok, /sessionStorage\.getItem/, 'de lusbescherming is weg');
  assert.match(blok, /sessionStorage\.setItem/, 'de lusbescherming wordt niet gezet');
  // Per doelpad, niet één vlag voor alles: anders herstelt de tweede kapotte
  // pagina in dezelfde sessie zichzelf niet meer.
  assert.match(blok, /naar\.fullPath\}/, 'de markering staat niet per doelpad');
  // assign en niet reload: je was op weg naar een ándere pagina, en die hoor je
  // te krijgen — anders klik je na de herlaad nog een keer.
  assert.match(blok, /location\.assign\(naar\.fullPath\)/,
    'de herlaad gaat niet naar het doelpad');
  assert.doesNotMatch(blok, /location\.reload\(\)/,
    'reload() brengt je terug op de pagina waar je wegging');
});

test('de wachthond dekt het geval waar géén fout komt', () => {
  // HET GEVAL DAT HET LANGST ONOPGEMERKT BLEEF.
  //   Een import die FAALT komt langs router.onError. Een import die blíjft
  //   HANGEN niet: dan is er geen fout, wacht de router, en blijft <main> leeg.
  //   Op het scherm zag dat er hetzelfde uit als een mislukte import, en in het
  //   DOM-paneel was het enige spoor twee lege commentaarknopen — precies de
  //   aanwijzing waarmee dit op 12 september eindelijk te pakken was.
  //
  //   Zonder klok is dat geval onzichtbaar. Vandaar: elke navigatie zet een
  //   teller, en elke afgeronde navigatie wist hem.
  assert.match(bron, /router\.beforeEach\(/, 'de wachthond wordt nergens meer gestart');
  assert.match(bron, /setTimeout\([\s\S]{0,200}soort: 'traag'/,
    'de wachthond zet geen laadfout meer');
  assert.match(bron, /router\.afterEach\([\s\S]{0,120}clearTimeout/,
    'de wachthond wordt niet gewist na een geslaagde navigatie — dan meldt hij '
    + 'een pagina die gewoon geladen is');
  // De teller moet ook bij het stárten van een nieuwe navigatie gewist worden,
  // anders meldt de vórige navigatie zich terwijl je al ergens anders bent.
  assert.match(bron, /router\.beforeEach\([\s\S]{0,200}clearTimeout/,
    'een nieuwe navigatie wist de vorige teller niet');
});

test('een tweede mislukte poging herlaadt niet nog eens maar zegt het', () => {
  // De lusbescherming mag geen stilte opleveren. Was dat wel zo, dan is het
  // resultaat opnieuw een leeg scherm — en daar was het allemaal om begonnen.
  const start = bron.indexOf('router.onError(');
  const blok = bron.slice(start, bron.indexOf('\n\n', start));
  assert.match(blok, /if \(alGeprobeerd\)[\s\S]{0,160}soort: 'weg'/,
    'na een mislukte herlaad blijft het scherm leeg in plaats van iets te tonen');
  assert.match(blok, /return;/, 'er wordt na de melding alsnog herladen');
});

test('App.vue toont de laadfout in plaats van een leeg hoofdgebied', () => {
  const app = readFileSync(new URL('../app/src/App.vue', import.meta.url), 'utf8');
  // De kaart moet vóór de RouterView staan: erna zou hij nooit verschijnen,
  // want de RouterView-tak matcht altijd zodra de stores geladen zijn.
  const kaart = app.indexOf('v-else-if="laadfout"');
  const view = app.indexOf('<RouterView');
  assert.notEqual(kaart, -1, 'App.vue toont de laadfout niet');
  assert.ok(kaart < view,
    'de laadfoutkaart staat ná de RouterView en wordt dus nooit bereikt');
  assert.match(app, /import \{ laadfout \}/, 'App.vue haalt de laadfout nergens vandaan');
});

test('de markering wordt gewist zodra de pagina er wél is', () => {
  // DE BUG DIE DIT DICHT, en hij zat in de reparatie zelf.
  //   De lusbescherming zet een markering in sessionStorage. Zonder die weer te
  //   wissen werkt het zelfherstel precies één keer per tabblad per pad: bij de
  //   volgende release staat de markering er nog, wordt de herlaad overgeslagen,
  //   en blijft het scherm leeg. sessionStorage overleeft ook een harde refresh
  //   — die verdwijnt pas als je het tabblad sluit — dus de gebruiker kwam er
  //   met geen enkele toetscombinatie meer uit.
  //
  //   Een vangnet dat na één keer stilvalt is geen vangnet.
  const start = bron.indexOf('router.afterEach(');
  assert.notEqual(start, -1, 'de afterEach is weg');
  const blok = bron.slice(start);
  assert.match(blok, /sessionStorage\.removeItem\(`herlaad:\$\{naar\.fullPath\}`\)/,
    'de markering wordt niet gewist na een geslaagde navigatie; het zelfherstel '
    + 'werkt dan één keer per tabblad en daarna nooit meer');
});
