// node --test app/src/lib/paginas.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { LANDELIJKE_PAGINAS, menuVoor, PAGINAS, SECTIES, DOMEINEN, DOMEIN_CLUSTERS, FINANCIEN_GROEPEN, beschikbaar, toonInMenu, zichtbareDomeinen, delenVan, type Pagina } from './paginas.ts';

const pagina = (id: string) => PAGINAS.find((p) => p.id === id)!;
const manifest = (...caps: string[]) => ({ capabilities: caps });
// De groepnaam afleiden in plaats van intypen: dan blijft deze toets over
// een hernoeming heen werken en gaat hij nog steeds over wat hij bedoelt —
// de samenhang van de groep, niet de spelling van de kop.
//
// Sinds 28-11-2026 staan Jeugd, Opvang, Participatie en Landelijk gebied als
// domein onder de ene sectie Domeinen. De groep is dan het domein: een toets
// over "de sectie Jeugd" gaat nu over het domein Jeugd, met dezelfde inhoud.
const sectieVan = (id: string) => pagina(id).domein ?? pagina(id).sectie;
const inSectie = (id: string) => PAGINAS.filter((p) => (p.domein ?? p.sectie) === sectieVan(id));

test('de sectie Landelijk gebied hangt aan één capability; UPLG & beleid ook aan uplg', () => {
  const sectie = inSectie('stikstof');
  assert.equal(sectie.length, 8);
  for (const p of sectie) {
    assert.equal(p.verbergZonderData, true, `${p.id} moet zich verbergen zonder data`);
    assert.equal(beschikbaar(p.id, manifest('landelijk_gebied', 'uplg')), true);
    // Kansrijke gebieden volgen een landelijke regel en zijn er voor elke gemeente.
    assert.equal(beschikbaar(p.id, manifest('basefin')), p.id === 'kansgebieden', p.id);
  }
  // Het Utrechtse programma alleen met 'uplg': Kaag en
  // Braassem heeft landelijk gebied, maar geen UPLG.
  assert.equal(beschikbaar('uplg', manifest('landelijk_gebied')), false);
  assert.equal(beschikbaar('uplg', manifest('uplg')), false);
  for (const p of sectie.filter((x) => x.id !== 'uplg')) {
    assert.equal(beschikbaar(p.id, manifest('landelijk_gebied')), true, p.id);
  }
});

test('zonder de capability staan alleen de kansrijke gebieden in het menu', () => {
  const m = manifest('basefin', 'tv_data', 'bestuur');
  assert.deepEqual(inSectie('stikstof').filter((p) => toonInMenu(p, m)).map((p) => p.id), ['kansgebieden']);
  assert.ok(LANDELIJKE_PAGINAS.includes('kansgebieden'));
});

test('met de capability staat de sectie er wel', () => {
  const m = manifest('basefin', 'landelijk_gebied', 'uplg');
  // Een deel (deelVan) staat niet in het menu maar op zijn gastpagina.
  assert.equal(inSectie('stikstof').filter((p) => !p.deelVan).every((p) => toonInMenu(p, m)), true);
  // Buiten Utrecht: alles behalve UPLG & beleid.
  const zh = manifest('basefin', 'landelijk_gebied');
  assert.deepEqual(inSectie('stikstof').filter((p) => !p.deelVan && !toonInMenu(p, zh)).map((p) => p.id), ['uplg']);
});

test('een nog niet geladen manifest verbergt de sectie, en dimt hem niet', () => {
  // beschikbaar() geeft bij een ontbrekend manifest bewust true (liever een
  // terugvalkaart dan een onterecht gedimd menu). Voor verbergZonderData
  // moet het omgekeerde gelden, anders flitst de sectie bij elke gemeente op.
  assert.equal(beschikbaar('stikstof', null), true);
  assert.equal(toonInMenu(pagina('stikstof'), null), false);
  assert.equal(toonInMenu(pagina('stikstof'), undefined), false);
});

test('gewone pagina\'s blijven staan, ook zonder manifest', () => {
  assert.equal(toonInMenu(pagina('financien'), null), true);
  // Arbeidsmarkt dimt wél, maar verdwijnt niet: die hoort bij elke gemeente te bestaan.
  assert.equal(toonInMenu(pagina('arbeidsmarkt'), manifest('basefin')), true);
  assert.equal(beschikbaar('arbeidsmarkt', manifest('basefin')), false);
  // De buurtcijfers zijn er voor heel Nederland.
  assert.equal(beschikbaar('buurten', manifest('basefin')), true);
  assert.deepEqual(menuVoor(true, null).map((p) => p.id), LANDELIJKE_PAGINAS.filter((id) => !pagina(id).deelVan).sort((a, b) =>
    PAGINAS.findIndex((p) => p.id === a) - PAGINAS.findIndex((p) => p.id === b)));
});

test('elke pagina-id is uniek', () => {
  const ids = PAGINAS.map((p: Pagina) => p.id);
  assert.equal(new Set(ids).size, ids.length);
});

test('elke sectie staat als één blok in de lijst', () => {
  // De zijbalk en de startpagina groeperen op eerste voorkomen van de
  // sectienaam. Een pagina die per ongeluk onderaan belandt schuift daardoor
  // stilzwijgend naar boven, naar haar sectie — het menu klopt, het bestand
  // niet meer, en niets faalt. Dan is dit register geen leesbare bron meer.
  const volgorde = PAGINAS.map((p) => p.sectie);
  const blokken = volgorde.filter((s, i) => s !== volgorde[i - 1]);
  assert.deepEqual(blokken, [...new Set(blokken)],
    'een sectie komt op twee losse plekken voor; zet de pagina bij haar eigen blok');
});

test('geen twee pagina\'s met dezelfde titel', () => {
  // Twee identieke labels in de zijbalk zijn niet uit elkaar te houden.
  const titels = PAGINAS.map((p) => p.titel);
  assert.equal(new Set(titels).size, titels.length);
});

test('de sectie Jeugd bestaat voor elke gemeente, in zes pagina\'s', () => {
  // Zelfde redenering als Opvang hieronder: CBS-opendata en Iv3 dekken elke
  // gemeente, dus geen capability-poort.
  const sectie = inSectie('jeugdzorg');
  assert.deepEqual(sectie.map((p) => p.id), ['jeugdlokaal', 'jeugdzorg', 'jeugdtrajecten', 'jeugdzwaar', 'jeugdkosten', 'jeugdsignalen']);
  for (const p of sectie) {
    assert.equal(p.verbergZonderData, undefined, `${p.id} hoort niet te verdwijnen`);
    assert.equal(beschikbaar(p.id, manifest('basefin')), true);
    assert.equal(toonInMenu(p, null), !p.deelVan);
  }
  assert.notEqual(sectieVan('jeugdzorg'), sectieVan('participatie'));
});

test('de sectie Opvang & nieuwkomers bestaat voor elke gemeente', () => {
  // Bewuste afwijking van Landelijk gebied hierboven: de bronnen achter deze
  // sectie zijn rijkspublicaties die álle Nederlandse gemeenten dekken, dus
  // er is niets per gemeente aan of uit te zetten. Deze toets legt dat vast,
  // zodat er niet ongemerkt een capability-poort voor wordt gezet.
  const sectie = inSectie('huisvesting');
  assert.equal(sectie.length, 4);
  for (const p of sectie) {
    assert.equal(p.verbergZonderData, undefined, `${p.id} hoort niet te verdwijnen`);
    assert.equal(beschikbaar(p.id, manifest('basefin')), true, `${p.id} hoort beschikbaar te zijn`);
    assert.equal(toonInMenu(p, manifest('basefin')), true);
    assert.equal(toonInMenu(p, null), true);
  }
});

test('de sociale domeinen bestaan voor elke gemeente', () => {
  // Wmo, Afval, Inclusie en Gezondheid lezen CBS-, RIVM- en Iv3-data die elke
  // gemeente dekt; net als Jeugd en Opvang hoort er geen capability-poort voor.
  const ids = ['wmogebruik', 'wmokosten', 'wmowijk', 'afval', 'afvalkosten', 'inclusie', 'inclusiewijk',
    'gezondheid', 'gezondheidwijk', 'zorgnabij'];
  for (const id of ids) {
    const p = PAGINAS.find((x) => x.id === id);
    assert.ok(p, `${id} ontbreekt in het register`);
    assert.equal(p!.verbergZonderData, undefined, `${id} hoort niet te verdwijnen`);
    assert.equal(toonInMenu(p!, null), !p!.deelVan);
    assert.equal(beschikbaar(id, manifest('basefin')), true);
  }
});

test('de domeinen staan per cluster aaneen: eerst sociaal, dan fysiek', () => {
  // De
  // tabrij zet een scheiding waar het cluster wisselt; dat werkt alleen als
  // elk cluster één aaneengesloten blok is, in de volgorde van DOMEIN_CLUSTERS.
  const reeks = DOMEINEN.map((d) => d.cluster);
  const blokken = reeks.filter((c, i) => i === 0 || reeks[i - 1] !== c);
  assert.deepEqual(blokken, [...DOMEIN_CLUSTERS], `clusters door elkaar: ${reeks.join(', ')}`);
  const fysiek = DOMEINEN.filter((d) => d.cluster === 'Fysiek domein').map((d) => d.naam);
  assert.deepEqual(fysiek, ['Wonen', 'Buitenruimte', 'Landelijk gebied']);
});

test('de vier opvangpagina\'s staan naast elkaar en niet in een andere sectie', () => {
  // Drie populaties, drie pagina's, plus de geldkant. Ze horen bij elkaar in
  // het menu maar mogen nooit één pagina worden: dan gaan de cijfers over
  // vergunninghouders, asielzoekers en ontheemden op één hoop.
  const ids = inSectie('huisvesting').map((p) => p.id);
  assert.deepEqual(ids, ['huisvesting', 'asielopvang', 'oekraine', 'opvangregelingen']);
  assert.notEqual(sectieVan('huisvesting'), sectieVan('participatie'));
  assert.notEqual(sectieVan('huisvesting'), sectieVan('stikstof'));
});

test('de domeinpagina\'s volgen het afgesproken contract', () => {
  // NavKop.vue (de tabrij per domein, het mobiele menu) en DomeinNav.vue (de
  // pagina's van één domein) lezen allebei dit veld. Een domeinnaam die net
  // anders gespeld is, maakt stil een domein zonder tab: de pagina's zijn er,
  // maar niemand komt er via het menu.
  assert.deepEqual(DOMEINEN.map((d) => d.naam),
    ['Participatie en inkomen', 'Jeugd', 'Wmo', 'Gezondheid', 'Opvang & nieuwkomers',
      'Onderwijs', 'Vrije tijd', 'Wonen', 'Buitenruimte', 'Landelijk gebied']);
  const verwacht: Record<string, string[]> = {
    'Participatie en inkomen': ['participatie', 'arbeidsmarkt', 'buurten'],
    Jeugd: ['jeugdlokaal', 'jeugdzorg', 'jeugdtrajecten', 'jeugdzwaar', 'jeugdkosten', 'jeugdsignalen'],
    'Opvang & nieuwkomers': ['huisvesting', 'asielopvang', 'oekraine', 'opvangregelingen'],
    'Landelijk gebied': ['stikstof', 'waterbodem', 'landbouw', 'landbouwkaart', 'natuurdoelen', 'ontwikkelruimte', 'uplg', 'kansgebieden'],
    Wmo: ['wmogebruik', 'wmokosten', 'wmowijk'],
    Gezondheid: ['gezondheid', 'gezondheidwijk', 'zorgnabij', 'inclusie', 'inclusiewijk'],
    Onderwijs: ['onderwijs'],
    'Vrije tijd': ['vrijetijd'],
    Wonen: ['wonen'],
    Buitenruimte: ['buitenruimte', 'afval', 'afvalkosten'],
  };
  for (const d of DOMEINEN) {
    assert.deepEqual(PAGINAS.filter((p) => p.domein === d.naam).map((p) => p.id), verwacht[d.naam], d.naam);
  }
  // Een domein hoort alleen bij de sectie Domeinen, en elke pagina daar heeft er een.
  for (const p of PAGINAS) {
    assert.equal(p.sectie === 'Domeinen', p.domein !== undefined,
      `${p.id}: sectie '${p.sectie}' en domein '${p.domein}' horen samen te gaan`);
  }
});

test('een domein zonder zichtbare pagina verdwijnt, de rest blijft in volgorde', () => {
  const zonder = PAGINAS.filter((p) => p.domein !== 'Landelijk gebied' && toonInMenu(p, manifest('basefin', 'tv_data')));
  assert.deepEqual(zichtbareDomeinen(zonder).map((d) => d.naam),
    ['Participatie en inkomen', 'Jeugd', 'Wmo', 'Gezondheid', 'Opvang & nieuwkomers',
      'Onderwijs', 'Vrije tijd', 'Wonen', 'Buitenruimte']);
  const met = PAGINAS.filter((p) => toonInMenu(p, manifest('landelijk_gebied')));
  assert.deepEqual(zichtbareDomeinen(met).map((d) => d.naam), DOMEINEN.map((d) => d.naam));
  assert.deepEqual(zichtbareDomeinen([]), []);
});

test('geen icoon twee keer, en een kop verschilt van zijn eerste pagina', () => {
  // Met de namen altijd zichtbaar is een dubbel icoon niet meer onleesbaar,
  // wel verwarrend: Handshake stond voor drie pagina's. En een sectie met
  // hetzelfde icoon als haar eerste tab gaf twee gelijke gemarkeerde iconen
  // onder elkaar.
  const iconen = PAGINAS.map((p) => p.icoon);
  const dubbel = iconen.filter((ic, i) => iconen.indexOf(ic) !== i);
  assert.deepEqual(dubbel, [], `dubbel in PAGINAS: ${dubbel.join(', ')}`);
  for (const s of SECTIES) {
    // Een eigen throw en niet assert.ok: of die assertie het type vernauwt,
    // hangt af van de typen van node:assert, en zonder die typen blijft
    // `eerste` voor de compiler mogelijk undefined (TS18048). Een throw
    // vernauwt altijd.
    const eerste = PAGINAS.find((p) => p.sectie === s.naam);
    if (!eerste) throw new Error(`sectie ${s.naam} heeft geen pagina`);
    assert.notEqual(s.icoon, eerste.icoon, `sectie ${s.naam} deelt het icoon van ${eerste.id}`);
  }
  for (const d of DOMEINEN) {
    const eerste = PAGINAS.find((p) => p.domein === d.naam);
    if (!eerste) throw new Error(`domein ${d.naam} heeft geen pagina`);
    assert.notEqual(d.icoon, eerste.icoon, `domein ${d.naam} deelt het icoon van ${eerste.id}`);
  }
});

test('Participatie staat open met eigen taakvelden of de Iv3-afleiding', () => {
  assert.equal(beschikbaar('participatie', manifest('werk_iv3')), true);
  assert.equal(beschikbaar('participatie', manifest('tv_data')), true);
  assert.equal(beschikbaar('participatie', manifest('basefin')), false);
});

test('Financiën staat in drie groepen, aaneen en in de volgorde van FINANCIEN_GROEPEN', () => {
  // De
  // tabrij zet een lijn waar de groep wisselt; dat werkt alleen als elke groep
  // één aaneengesloten blok is. Alleen Financiën heeft groepen.
  const fin = PAGINAS.filter((p) => p.sectie === 'Financiën');
  for (const p of fin) assert.ok(FINANCIEN_GROEPEN.includes(p.groep as typeof FINANCIEN_GROEPEN[number]), `${p.id} heeft geen geldige groep`);
  for (const p of PAGINAS.filter((x) => x.sectie !== 'Financiën')) assert.equal(p.groep, undefined, `${p.id} hoort geen groep te hebben`);
  const reeks = fin.map((p) => p.groep);
  const blokken = reeks.filter((g, i) => i === 0 || reeks[i - 1] !== g);
  assert.deepEqual(blokken, [...FINANCIEN_GROEPEN]);
  assert.equal(pagina('structureel').groep, 'Structureel en afwijkingen');
});

test('pagina\'s met delen: elk deel hoort bij een gastpagina in de sectie Domeinen (10-12-2026)', () => {
  const delen = PAGINAS.filter((p) => p.deelVan);
  assert.deepEqual(delen.map((p) => `${p.id}→${p.deelVan}`).sort(), [
    'inclusie→gezondheid', 'inclusiewijk→gezondheidwijk', 'jeugdtrajecten→jeugdlokaal',
    'natuurdoelen→landbouwkaart', 'ontwikkelruimte→stikstof', 'wmowijk→gezondheidwijk',
  ].sort());
  for (const d of delen) {
    const gast = PAGINAS.find((p) => p.id === d.deelVan);
    assert.ok(gast, `${d.id}: gastpagina ${d.deelVan} bestaat niet`);
    assert.equal(gast!.deelVan, undefined, `${d.id}: een gastpagina is zelf geen deel`);
    assert.equal(gast!.sectie, 'Domeinen');
    assert.ok(d.deel && gast!.deel, `${d.id}: deel en gast hebben een label voor de keuze`);
    assert.equal(toonInMenu(d, manifest('landelijk_gebied', 'uplg')), false, `${d.id} staat niet in het menu`);
  }
  assert.deepEqual(delenVan('gezondheidwijk').map((p) => p.id), ['gezondheidwijk', 'wmowijk', 'inclusiewijk']);
  assert.deepEqual(delenVan('participatie').map((p) => p.id), ['participatie']);
  assert.deepEqual(delenVan('bestaat-niet'), []);
});

test('elke gastpagina en elk deel heeft een component in pages/delen.ts', () => {
  const bron = readFileSync(new URL('../pages/delen.ts', import.meta.url), 'utf8');
  const lader = new Set([...bron.matchAll(/^  ([a-z]+): \(\) => import/gm)].map((m) => m[1]));
  const gasten = [...new Set(PAGINAS.filter((p) => p.deelVan).map((p) => p.deelVan!))];
  for (const id of [...gasten, ...PAGINAS.filter((p) => p.deelVan).map((p) => p.id)]) {
    assert.ok(lader.has(id), `${id} ontbreekt in DEEL_LADER`);
  }
  const gastLijst = /GASTEN = \[([^\]]*)\]/.exec(bron)?.[1] ?? '';
  assert.deepEqual([...gastLijst.matchAll(/'([a-z]+)'/g)].map((m) => m[1]).sort(), gasten.sort());
});
