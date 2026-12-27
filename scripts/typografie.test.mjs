// node --test scripts/typografie.test.mjs
//
// De letter heeft één basislijn, en die staat in base.css.
//
// WAAROM DIT ER IS
//   De ontwerptaal Grafiet legde kleur, hoeken en helderheidstreden vast, maar
//   niet de typografie. Dat was te zien en het viel steeds opnieuw op zonder
//   dat iemand de oorzaak aanwees.
//
//   Twee dingen ontbraken in base.css, allebei één regel:
//
//   1. `body` had geen line-height. Alles wat geen eigen regel had, erfde dus
//      de browserstandaard `normal` — een waarde die per lettertype en per
//      element verschilt. Op één scherm stonden 168 elementen zonder basislijn,
//      met 80 handmatige uitzonderingen eroverheen: tien verschillende waarden
//      (1.6 veertig keer, 1.5 zestien keer, en dan 1.65, 1.55, 1.7, 1.45, 1.4,
//      1.35, 1.3, 1.1). Dat zijn geen keuzes maar tien keer dezelfde bedoeling,
//      met de hand geraden.
//
//   2. Formuliervelden erven de letter niet. `input`, `textarea`, `select` en
//      `button` krijgen van de browser hun eigen lettertype en 13.33px,
//      ongeacht wat er op body staat. De codebase repareerde dat per geval —
//      tien losse `font-family: inherit` — en waar iemand het vergat stond de
//      browserstandaard midden in het ontwerp.
//
// WAT DEZE TOETS BEWAAKT
//   Dat die twee regels blijven staan, en dat er geen nieuwe monospace-stack
//   of losse `font-family: inherit` bij komt. De bestaande line-heights in de
//   componenten zijn hiermee nog niet opgeruimd.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const wortel = new URL('../', import.meta.url);
const base = readFileSync(new URL('app/src/assets/base.css', wortel), 'utf8');

const vueBestanden = [];
(function loop(map) {
  for (const naam of readdirSync(new URL(map, wortel), { withFileTypes: true })) {
    if (naam.isDirectory()) loop(`${map}${naam.name}/`);
    else if (naam.name.endsWith('.vue')) vueBestanden.push(`${map}${naam.name}`);
  }
})('app/src/');

test('formuliervelden erven de letter van het ontwerp', () => {
  assert.match(base, /input,\s*textarea,\s*select,\s*button\s*\{[^}]*font:\s*inherit/,
    'base.css mist `input, textarea, select, button { font: inherit; }`. Zonder die regel '
    + 'geeft de browser elk invoerveld zijn eigen lettertype en 13.33px, en dan staat er een '
    + 'vreemde letter midden in het ontwerp — precies de fout die dit project drie keer heeft '
    + 'gehad. Let op `font:` en niet `font-family:`: alleen dan komt de lettergrootte mee.');
});

test('er is één basislijn voor de regelafstand', () => {
  assert.match(base, /--regel:\s*[\d.]+/, 'base.css mist het token --regel');
  assert.match(base, /body\s*\{[^}]*line-height:\s*var\(--regel\)/s,
    'body zet geen line-height uit het token. Zonder basislijn erft alles wat geen eigen regel '
    + 'heeft de browserstandaard `normal`, en die verschilt per element — dat is de oorzaak van '
    + 'het rommelige tekstbeeld, niet de losse componenten.');
  for (const naam of ['--regel-cijfer', '--regel-strak', '--regel-ruim']) {
    assert.match(base, new RegExp(`${naam}:\\s*[\\d.]+`), `base.css mist het token ${naam}`);
  }
});

test('geen component zet zelf een regelafstand', () => {
  // De opruiming die hierop volgde: 80 declaraties met tien verschillende
  // waarden, waarvan 61 gewoon de standaard herhaalden en dus konden vervallen.
  // De overige 19 gingen naar een token.
  //
  // Deze toets kwam er bewust pas ná die opruiming. Ervóór zou hij tachtig keer
  // gefaald hebben op werk dat nog moest gebeuren, en een toets die je moet
  // negeren is geen toets.
  const fouten = [];
  for (const pad of vueBestanden) {
    const bron = readFileSync(new URL(pad, wortel), 'utf8');
    for (const m of bron.matchAll(/line-height:\s*([^;}]+)/g)) {
      const waarde = m[1].trim();
      if (waarde.startsWith('var(--regel')) continue;
      fouten.push(`${pad}: line-height: ${waarde}`);
    }
  }
  assert.deepEqual(fouten, [],
    'deze componenten zetten zelf een regelafstand in plaats van een token te gebruiken. '
    + 'Kies --regel-cijfer (grote getallen), --regel-strak (koppen en tabellen), '
    + '--regel-ruim (lange leestekst), of laat de regel weg — dan erft het element de '
    + 'basislijn van body:\n  ' + fouten.join('\n  '));
});

test('geen component schrijft een lettertype-stack opnieuw uit', () => {
  // Monospace hoort via --mono te gaan. Twee plekken hebben hem echt nodig
  // (de CSV-invoer in Beheer, de code-voorbeelden in de hulpteksten); de stack
  // twee keer uitschrijven levert twee plekken op die uiteen kunnen lopen.
  const fouten = [];
  for (const pad of vueBestanden) {
    const bron = readFileSync(new URL(pad, wortel), 'utf8');
    for (const m of bron.matchAll(/font-family:\s*([^;]+);/g)) {
      const waarde = m[1].trim();
      if (waarde.startsWith('var(--')) continue;
      fouten.push(`${pad}: font-family: ${waarde}`);
    }
  }
  assert.deepEqual(fouten, [],
    'deze componenten zetten zelf een lettertype. Monospace hoort via var(--mono); '
    + '`font-family: inherit` is sinds de globale regel in base.css overbodig:\n  '
    + fouten.join('\n  '));
});

test('elke lettermaat komt uit de letterschaal', () => {
  // clamp() is er voor de koppen van de voorpagina. VoorpaginaLens tekent in een
  // svg, waar een maat meeschaalt met de tekening.
  const fouten = [];
  for (const pad of [...vueBestanden, 'app/src/assets/base.css']) {
    if (pad.endsWith('VoorpaginaLens.vue')) continue;
    const bron = readFileSync(new URL(pad, wortel), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
    for (const m of bron.matchAll(/font-size:\s*([^;}"]+)/g)) {
      if (!/^(var\(--letter-|clamp\(|inherit|[\d.]+em)/.test(m[1].trim())) fouten.push(`${pad}: ${m[1].trim()}`);
    }
  }
  assert.deepEqual(fouten, [], 'kies een --letter-token uit base.css; zie docs/stijl.md');
  const maten = [...base.matchAll(/--letter-[a-z]+:\s*(\d+)px/g)].map((m) => Number(m[1]));
  assert.equal(maten.length, 7);
  assert.ok(Math.min(...maten) >= 12, 'kleiner dan 12px is op een telefoon niet te lezen');
});
