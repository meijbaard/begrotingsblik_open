// node --test scripts/componentcontract.test.mjs
//
// Krijgt elke gedeelde component de props en luistert elke gebruiker naar de
// gebeurtenis die hij werkelijk uitzendt?
//
// DE BUG DIE DIT DICHT
//   Een bevestigknop verwacht een `label` en zendt `bevestigd` uit. Op drie
//   plekken stond `@bevestig` (zonder d) en werd het label als slot-inhoud
//   meegegeven — een icoon tussen de tags. Gevolg: de knop toonde een lege
//   tekst en de actie ging nóóit af. Vue meldt daar niets over: een
//   listener voor een gebeurtenis die niet bestaat is geen fout, en slot-inhoud
//   voor een component zonder slot wordt stil weggegooid.
//
// WAT DEZE TOETS WEL EN NIET DOET
//   Hij leest beide kanten als tekst: de `defineProps`/`defineEmits` van de
//   component, en elk gebruik ervan in de pagina's. Dat vangt een verkeerde
//   naam. Het bewijst niet dat de waarden kloppen — een `label` die "undefined"
//   bevat komt er gewoon doorheen.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const wortel = new URL('../app/src/', import.meta.url);

function alleBestanden(map, uit = []) {
  for (const item of readdirSync(new URL(map, wortel), { withFileTypes: true })) {
    if (item.isDirectory()) alleBestanden(`${map}${item.name}/`, uit);
    else if (item.name.endsWith('.vue')) uit.push(`${map}${item.name}`);
  }
  return uit;
}
const lees = (p) => readFileSync(new URL(p, wortel), 'utf8');
const bestanden = alleBestanden('');

/** De verplichte props van een component: de namen zonder `?` in defineProps. */
function verplichteProps(bron) {
  const start = bron.indexOf('defineProps<{');
  if (start === -1) return [];
  const blok = bron.slice(start, bron.indexOf('}>', start));
  return [...blok.matchAll(/^\s{2}([a-zA-Z_][\w]*)(\??):/gm)]
    .filter((m) => m[2] !== '?')
    .map((m) => m[1]);
}

/** De gebeurtenissen die een component uitzendt. */
function emits(bron) {
  const start = bron.indexOf('defineEmits<{');
  if (start === -1) return [];
  const blok = bron.slice(start, bron.indexOf('}>', start));
  return [...blok.matchAll(/([a-zA-Z_][\w]*)\s*:/g)].map((m) => m[1]);
}

/** Heeft de component een <slot>? Zo niet, dan is inhoud tussen de tags dood. */
const heeftSlot = (bron) => /<slot\b/.test(bron);

// De gedeelde componenten die door pagina's worden gebruikt.
const componenten = bestanden
  .filter((p) => p.startsWith('components/'))
  .map((p) => ({ naam: p.split('/').pop().replace('.vue', ''), pad: p, bron: lees(p) }))
  .filter((c) => c.bron.includes('defineProps<{') || c.bron.includes('defineEmits<{'));

test('de gedeelde componenten zijn gevonden', () => {
  assert.ok(componenten.length >= 3,
    `maar ${componenten.length} componenten met een contract gevonden — parse stuk?`);
});

test('elk gebruik luistert naar een gebeurtenis die de component uitzendt', () => {
  const fout = [];
  for (const c of componenten) {
    const uitgezonden = emits(c.bron);
    if (!uitgezonden.length) continue;
    for (const pad of bestanden) {
      if (pad === c.pad) continue;
      const bron = lees(pad);
      if (!bron.includes(`<${c.naam}`)) continue;
      // Elke @luisteraar op deze component in dit bestand.
      for (const blok of bron.matchAll(new RegExp(`<${c.naam}[\\s\\S]*?/?>`, 'g'))) {
        for (const m of blok[0].matchAll(/@([a-zA-Z-]+)=/g)) {
          const naam = m[1];
          // DOM-gebeurtenissen mogen altijd: die gaan naar het wortelelement.
          if (['click', 'submit', 'change', 'input', 'keyup', 'focus', 'blur'].includes(naam)) continue;
          if (!uitgezonden.includes(naam)) {
            fout.push(`${pad}: <${c.naam} @${naam}> — ${c.naam} zendt alleen ${uitgezonden.join(', ')} uit`);
          }
        }
      }
    }
  }
  assert.deepEqual(fout, [],
    'deze listeners gaan nooit af; Vue meldt daar niets over:\n  ' + fout.join('\n  '));
});

test('elk gebruik geeft de verplichte props mee', () => {
  const fout = [];
  for (const c of componenten) {
    const nodig = verplichteProps(c.bron);
    if (!nodig.length) continue;
    for (const pad of bestanden) {
      if (pad === c.pad) continue;
      const bron = lees(pad);
      if (!bron.includes(`<${c.naam}`)) continue;
      for (const blok of bron.matchAll(new RegExp(`<${c.naam}[\\s\\S]*?/?>`, 'g'))) {
        for (const prop of nodig) {
          const aanwezig = new RegExp(`(:|v-bind:)?${prop}\\s*=`).test(blok[0])
            || new RegExp(`v-bind=`).test(blok[0]);
          if (!aanwezig) fout.push(`${pad}: <${c.naam}> mist de verplichte prop '${prop}'`);
        }
      }
    }
  }
  assert.deepEqual(fout, [],
    'deze componenten krijgen een verplichte prop niet mee:\n  ' + fout.join('\n  '));
});

test('geen inhoud tussen de tags van een component zonder slot', () => {
  // Slot-inhoud voor een component zonder <slot> wordt stil weggegooid. Dat was
  // hoe het icoon in de verwijderknoppen verdween.
  const fout = [];
  for (const c of componenten) {
    if (heeftSlot(c.bron)) continue;
    for (const pad of bestanden) {
      if (pad === c.pad) continue;
      const bron = lees(pad);
      const open = new RegExp(`<${c.naam}[^>]*[^/]>`, 'g');
      for (const m of bron.matchAll(open)) {
        const na = bron.slice(m.index + m[0].length);
        const sluit = na.indexOf(`</${c.naam}>`);
        if (sluit > 0 && na.slice(0, sluit).trim()) {
          fout.push(`${pad}: <${c.naam}> krijgt inhoud mee, maar heeft geen <slot>`);
        }
      }
    }
  }
  assert.deepEqual(fout, [],
    'deze inhoud wordt stil weggegooid:\n  ' + fout.join('\n  '));
});
