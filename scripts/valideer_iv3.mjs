// Controles over data/iv3/: de Iv3-cijfers per gemeente uit de CBS-leveringen.
// Vangnet met dezelfde opzet als valideer_stikstof.mjs en valideer_opvang.mjs:
// een cijfer dat zonder verantwoording, met een dode bronverwijzing of met een
// onmogelijke som in het dashboard belandt, verschijnt hier voordat een
// bestuurder het in een advies overneemt.
//
//   node scripts/valideer_iv3.mjs            → rapport van alle bevindingen
//   node --test scripts/valideer_iv3.test.mjs → faalt op elke bevinding
//
// Wat hier zwaarder weegt dan bij de andere lagen: de bron is een cube van
// ruim negenduizend cellen per levering, en de pijplijn telt die zelf op tot
// lasten en baten per taakveld. Een verkeerde categorie in de optelling of
// een verschoven jaar levert een getal met de juiste vorm. Daarom toetst deze
// validator niet alleen de verantwoording maar ook of de cijfers het juiste
// ding meten: het aantal taakvelden per jaar moet kloppen met de dimensie,
// de algemene uitkering (0.7) moet de grootste baat zijn, lasten en baten
// moeten in de buurt van elkaar liggen, en lasten per inwoner moeten binnen
// een ruime band vallen.
import { readFileSync, existsSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const DIR = fileURLToPath(new URL('../data/iv3/', import.meta.url));
const REGISTER = fileURLToPath(new URL('../data/gemeenten/index.json', import.meta.url));

const bevindingen = [];
const meld = (bestand, waar, detail) => bevindingen.push({ bestand, waar, detail });
// Aandachtspunten falen niet: ze horen bij data die klopte toen hij werd
// opgehaald maar aandacht verdient. Een harde faal zou elke commit blokkeren
// tot iemand de pijplijn draait, en dan wordt de wachter weggewerkt in plaats
// van gehoord.
const aandachtspunten = [];
const let_op = (bestand, waar, detail) => aandachtspunten.push({ bestand, waar, detail });

const lees = (bestand) => {
  const pad = `${DIR}${bestand}`;
  if (!existsSync(pad)) return null;
  try {
    return JSON.parse(readFileSync(pad, 'utf8'));
  } catch (e) {
    meld(bestand, 'bestand', `geen geldige JSON: ${e.message}`);
    return null;
  }
};

const VERSLAGSOORTEN = ['begroting', 'jaarrekening'];
// Negatief is hier structureel: treasury, overige baten en lasten, VPB,
// mutaties reserves en het resultaat. Elders is het een correctie.
const NEGATIEF_STRUCTUREEL = new Set(['0.5', '0.8', '0.9', '0.10', '0.11']);
// Ruime band voor lasten per inwoner per jaar, bedoeld om een factor duizend
// of een verkeerde kolom te vangen, niet een procent.
const LASTEN_PER_INWONER = [1500, 15000];

// ── Bronregister: de spil waar alle verwijzingen op uitkomen ──────────────
const VERPLICHTE_BRONNEN = ['cbs_iv3_gemeenten', 'cbs_bevolking', 'cbs_gebieden', 'findo'];
const bronnenBestand = lees('bronnen.json');
const bronSleutels = new Set();
if (!bronnenBestand) {
  meld('bronnen.json', 'bestand', 'ontbreekt — zonder bronregister is geen enkele bronverwijzing te controleren');
} else {
  for (const b of bronnenBestand.bronnen ?? []) {
    if (bronSleutels.has(b.sleutel)) meld('bronnen.json', b.sleutel, 'dubbele sleutel');
    bronSleutels.add(b.sleutel);
    for (const veld of ['naam', 'instantie', 'url', 'wijze', 'licentie']) {
      if (!b[veld]) meld('bronnen.json', b.sleutel, `veld '${veld}' ontbreekt`);
    }
    if (b.url && !/^https:\/\//.test(b.url)) meld('bronnen.json', b.sleutel, `url is niet https: ${b.url}`);
  }
  for (const s of VERPLICHTE_BRONNEN) {
    if (!bronSleutels.has(s)) meld('bronnen.json', s, 'verplichte bron ontbreekt');
  }
}

const bronBestaat = (bestand, waar, sleutel) => {
  if (!sleutel) meld(bestand, waar, 'geen bronverwijzing');
  else if (bronSleutels.size && !bronSleutels.has(sleutel)) {
    meld(bestand, waar, `verwijst naar onbekende bron '${sleutel}'`);
  }
};

/** Elk cijfer draagt zijn eigen verantwoording. */
const controleerDuiding = (bestand, waar, duiding) => {
  if (!duiding) { meld(bestand, waar, 'cijfer zonder duiding'); return; }
  for (const veld of ['wat', 'hoe', 'peildatum', 'bron', 'eenheid']) {
    if (!duiding[veld]) meld(bestand, waar, `duiding mist '${veld}'`);
  }
  bronBestaat(bestand, `${waar} → duiding`, duiding.bron);
};

const controleerMetadata = (bestand, metadata) => {
  if (!metadata) { meld(bestand, 'metadata', 'ontbreekt'); return; }
  for (const veld of ['gegenereerd_op', 'bron', 'toelichting']) {
    if (!metadata[veld]) meld(bestand, 'metadata', `veld '${veld}' ontbreekt`);
  }
  if (metadata.bron && bronSleutels.has(metadata.bron)) { /* sleutel */ }
  else if (metadata.bron && !/^Handmatig/.test(metadata.bron)) bronBestaat(bestand, 'metadata', metadata.bron);
  const leeftijd = (Date.now() - Date.parse(metadata.gegenereerd_op)) / 86400000;
  if (Number.isNaN(leeftijd)) meld(bestand, 'metadata', `onleesbare gegenereerd_op '${metadata.gegenereerd_op}'`);
  else if (leeftijd > 400) let_op(bestand, 'metadata', `${Math.round(leeftijd)} dagen oud; er is vast een nieuwe plaatsing of een nieuw verslagjaar`);
};

// ── Begrippen ─────────────────────────────────────────────────────────────
const begrippen = lees('begrippen.json');
if (begrippen) {
  for (const [sleutel, b] of Object.entries(begrippen.begrippen ?? {})) {
    if (!b.term) meld('begrippen.json', sleutel, "veld 'term' ontbreekt");
    if (!b.uitleg) meld('begrippen.json', sleutel, "veld 'uitleg' ontbreekt");
    if (b.bron) bronBestaat('begrippen.json', sleutel, b.bron);
  }
}

// ── Taakvelden: de sleutel waar elk cijfer aan hangt ──────────────────────
const tv = lees('taakvelden.json');
const hoofdgroepen = new Set(Object.keys(tv?.hoofdgroepen ?? {}));
const codeGeldig = (code, jaar) => {
  const t = tv?.taakvelden?.[code];
  if (!t) return false;
  if (t.geldig_vanaf && jaar < t.geldig_vanaf) return false;
  if (t.geldig_tot && jaar > t.geldig_tot) return false;
  return true;
};
if (tv) {
  if (tv.schema !== 'iv3-taakvelden/1') meld('taakvelden.json', 'schema', `onbekend schema '${tv.schema}'`);
  controleerMetadata('taakvelden.json', tv.metadata);
  const klassiek = tv.klassiek ?? [];
  if (klassiek.length !== 53) meld('taakvelden.json', 'klassiek', `${klassiek.length} klassieke taakvelden, verwacht 53`);
  if (new Set(klassiek).size !== klassiek.length) meld('taakvelden.json', 'klassiek', 'dubbele codes');
  for (const code of klassiek) {
    if (!tv.taakvelden?.[code]) meld('taakvelden.json', code, 'klassiek taakveld zonder definitie');
  }
  for (const [code, t] of Object.entries(tv.taakvelden ?? {})) {
    if (!t.naam) meld('taakvelden.json', code, 'geen naam');
    if (t.naam && /\.\.$/.test(t.naam)) let_op('taakvelden.json', code, `naam is afgekapt ('${t.naam}'); vul NAMEN_VOLUIT aan in de pijplijn`);
    if (t.hoofdgroep !== code[0] || !hoofdgroepen.has(t.hoofdgroep)) {
      meld('taakvelden.json', code, `hoofdgroep '${t.hoofdgroep}' past niet bij de code`);
    }
    // Klassiek is de lijst van 53; alles daarbuiten (lettercodes van 2023,
    // nieuwe codes van 2025) moet naar een klassiek taakveld wijzen, anders
    // telt de schil dat bedrag nergens bij op.
    if (klassiek.includes(code) && t.ouder) meld('taakvelden.json', code, 'een klassiek taakveld heeft geen ouder');
    if (!klassiek.includes(code) && !t.ouder) meld('taakvelden.json', code, 'taakveld buiten de klassieke 53 zonder ouder — dan telt de schil dit bedrag nergens bij op');
    if (t.ouder && !klassiek.includes(t.ouder)) meld('taakvelden.json', code, `ouder '${t.ouder}' is geen klassiek taakveld`);
    if (t.ouder) {
      const o = tv.taakvelden[t.ouder];
      if (!o) meld('taakvelden.json', code, `ouder '${t.ouder}' bestaat niet`);
      else if (o.ouder) meld('taakvelden.json', code, `ouder '${t.ouder}' heeft zelf een ouder`);
      else if (o.hoofdgroep !== t.hoofdgroep) meld('taakvelden.json', code, 'ouder ligt in een andere hoofdgroep');
    }
    if (t.geldig_vanaf && t.geldig_tot && t.geldig_vanaf > t.geldig_tot) {
      meld('taakvelden.json', code, 'geldig_vanaf ligt na geldig_tot');
    }
  }
  if (!tv.metadata?.per_jaar || !Object.keys(tv.metadata.per_jaar).length) {
    meld('taakvelden.json', 'metadata.per_jaar', 'ontbreekt — zonder verwacht aantal per jaar is een halve levering niet te herkennen');
  }
}

/** Ouder plus kinderen: de klassieke 53. */
const naarKlassiek = (taakvelden) => {
  const uit = {};
  for (const [code, d] of Object.entries(taakvelden)) {
    const doel = tv?.taakvelden?.[code]?.ouder ?? code;
    uit[doel] ??= { l: 0, b: 0 };
    uit[doel].l += d.l ?? 0;
    uit[doel].b += d.b ?? 0;
  }
  return uit;
};

// ── Index: welke gemeenten, welke jaren, hoeveel inwoners ─────────────────
// Twee lijsten over dezelfde gemeentebestanden: data/iv3/index.json (de gemeenten
// van het dashboard en hun regio's) en data/landelijk/index.json (heel Nederland).
const LANDELIJK = '../landelijk/index.json';
const index = lees('index.json');
const landelijk = lees(LANDELIJK);
let dashboardgemeenten = [];
try { dashboardgemeenten = JSON.parse(readFileSync(REGISTER, 'utf8')).gemeenten ?? []; } catch { /* geen register: dan geen registertoets */ }
const codes = new Set();
const perCode = new Map();
function controleerIndex(naam, lijst) {
  if (lijst.schema !== 'iv3-index/1') meld(naam, 'schema', `onbekend schema '${lijst.schema}'`);
  controleerMetadata(naam, lijst.metadata);
  controleerDuiding(naam, 'inwoners_duiding', lijst.inwoners_duiding);
  const jaren = lijst.selectie?.jaren ?? [];
  if (!jaren.length || !jaren.every((j) => Number.isInteger(j))) meld(naam, 'selectie.jaren', 'geen jaren');
  const hier = new Set();
  const slugs = new Map();
  for (const g of lijst.gemeenten ?? []) {
    const waar = g.code ?? g.naam ?? '(zonder code)';
    if (!/^GM\d{4}$/.test(g.code ?? '')) meld(naam, waar, `code '${g.code}' is geen GM-code`);
    if (hier.has(g.code)) meld(naam, waar, 'dubbele code');
    hier.add(g.code);
    codes.add(g.code);
    perCode.set(g.code, g);
    if (!g.naam) meld(naam, waar, 'geen naam');
    if (!g.provincie) meld(naam, waar, 'geen provincie');
    if (g.bestand !== `gemeente/${g.code}.json`) meld(naam, waar, `bestand '${g.bestand}' volgt de code niet`);
    else if (!existsSync(`${DIR}${g.bestand}`)) meld(naam, waar, `bestand ${g.bestand} ontbreekt`);
    if (!Array.isArray(g.jaren) || !g.jaren.length) meld(naam, waar, 'geen jaren');
    for (const j of g.jaren ?? []) {
      if (!jaren.includes(j)) meld(naam, waar, `jaar ${j} valt buiten de selectie`);
      const n = g.inwoners?.[String(j)];
      if (!(Number.isInteger(n) && n > 0)) meld(naam, waar, `geen inwonertal voor ${j}`);
    }
    for (const j of g.inwoners_geschat ?? []) {
      if (!(g.jaren ?? []).includes(Number(j))) meld(naam, waar, `inwoners_geschat noemt ${j}, geen jaar van deze gemeente`);
    }
    if ((g.inwoners_geschat ?? []).length) let_op(naam, waar, `inwoners voor ${g.inwoners_geschat.join(', ')} zijn het laatst bekende jaar`);
    if (g.slug) {
      if (slugs.has(g.slug)) meld(naam, waar, `slug '${g.slug}' komt ook voor bij ${slugs.get(g.slug)}`);
      slugs.set(g.slug, g.code);
      if (dashboardgemeenten.length && !dashboardgemeenten.some((t) => t.slug === g.slug)) meld(naam, waar, `slug '${g.slug}' staat niet in data/gemeenten/index.json`);
    }
  }
  for (const g of lijst.gemeenten ?? []) {
    for (const v of g.voorgangers ?? []) if (!hier.has(v)) meld(naam, g.code, `voorganger ${v} staat niet in de index`);
    if (g.opgevolgd_door && !hier.has(g.opgevolgd_door)) meld(naam, g.code, `opvolger ${g.opgevolgd_door} staat niet in de index`);
  }
  for (const t of dashboardgemeenten) {
    if (!slugs.has(t.slug)) meld(naam, t.slug, 'gemeente van het dashboard ontbreekt in de Iv3-index');
  }
}
if (landelijk) controleerIndex(LANDELIJK, landelijk);
if (!index) meld('index.json', 'bestand', 'ontbreekt — de pijplijn (scripts/fetch_iv3_gemeenten.py) heeft nog niet gedraaid');
else controleerIndex('index.json', index);

// ── Gemeentebestanden ─────────────────────────────────────────────────────
const map = `${DIR}gemeente/`;
const bestanden = existsSync(map) ? readdirSync(map).filter((f) => f.endsWith('.json')) : [];
for (const f of bestanden) {
  if (!codes.has(f.replace(/\.json$/, ''))) meld(`gemeente/${f}`, 'bestand', 'staat in geen van beide indexen (wees van een eerdere selectie?)');
}

for (const [code, rij] of perCode) {
  const bestand = `gemeente/${code}.json`;
  const g = lees(bestand);
  if (!g) continue;
  if (g.schema !== 'iv3/1') meld(bestand, 'schema', `onbekend schema '${g.schema}'`);
  controleerMetadata(bestand, g.metadata);
  controleerDuiding(bestand, 'duiding', g.duiding);
  if (g.gemeente?.code !== code) meld(bestand, 'gemeente.code', `'${g.gemeente?.code}' is niet ${code}`);
  if (g.gemeente?.naam !== rij.naam) meld(bestand, 'gemeente.naam', `'${g.gemeente?.naam}' is niet '${rij.naam}' uit de index`);
  if ((g.gemeente?.slug ?? null) !== (rij.slug ?? null)) meld(bestand, 'gemeente.slug', 'slug verschilt van de index');

  const ontbrekend = g.metadata?.ontbrekend ?? [];
  for (const o of ontbrekend) {
    if (!(rij.jaren ?? []).includes(o.jaar) || !VERSLAGSOORTEN.includes(o.verslagsoort)) {
      meld(bestand, 'metadata.ontbrekend', `${o.jaar} ${o.verslagsoort} is geen jaar/verslagsoort van deze gemeente`);
    } else if (g.jaren?.[String(o.jaar)]?.[o.verslagsoort]) {
      meld(bestand, `${o.jaar} ${o.verslagsoort}`, 'staat als ontbrekend vermeld maar is aanwezig');
    }
  }
  for (const jaarTekst of Object.keys(g.jaren ?? {})) {
    if (!(rij.jaren ?? []).includes(Number(jaarTekst))) meld(bestand, jaarTekst, 'jaar staat niet in de index');
  }
  for (const jaar of rij.jaren ?? []) {
    const blok = g.jaren?.[String(jaar)];
    if (!blok) { meld(bestand, String(jaar), 'jaar uit de index ontbreekt in het bestand'); continue; }
    const verwacht = tv?.metadata?.per_jaar?.[String(jaar)];
    const inwoners = rij.inwoners?.[String(jaar)];
    for (const soort of VERSLAGSOORTEN) {
      const waar = `${jaar} ${soort}`;
      const lev = blok[soort];
      if (!lev) {
        if (!ontbrekend.some((o) => o.jaar === jaar && o.verslagsoort === soort)) {
          meld(bestand, waar, 'ontbreekt zonder vermelding in metadata.ontbrekend');
        }
        continue;
      }
      if (![1, 2].includes(lev.plaatsing)) meld(bestand, waar, `plaatsing '${lev.plaatsing}' is geen 1 of 2`);
      if (!(lev.cellen_gevuld > 0)) meld(bestand, waar, 'geen gevulde cellen');
      if (lev.cellen_alleen_andere_plaatsing > 0) {
        let_op(bestand, waar, `${lev.cellen_alleen_andere_plaatsing} cellen hadden alleen in de andere plaatsing een waarde`);
      }
      const taakvelden = lev.taakvelden ?? {};
      const codesHier = Object.keys(taakvelden);
      if (verwacht && codesHier.length !== verwacht) {
        meld(bestand, waar, `${codesHier.length} taakvelden, de dimensie van ${jaar} heeft er ${verwacht}`);
      }
      let somL = 0;
      let somB = 0;
      for (const [c, d] of Object.entries(taakvelden)) {
        if (!codeGeldig(c, jaar)) meld(bestand, `${waar} ${c}`, 'taakveld onbekend of niet geldig in dit jaar');
        if (!Number.isInteger(d?.l) || !Number.isInteger(d?.b)) { meld(bestand, `${waar} ${c}`, 'l en b horen gehele getallen (× €1.000) te zijn'); continue; }
        somL += d.l;
        somB += d.b;
        if ((d.l < 0 || d.b < 0) && !NEGATIEF_STRUCTUREEL.has(tv?.taakvelden?.[c]?.ouder ?? c)) {
          let_op(bestand, `${waar} ${c}`, `negatief bedrag (l=${d.l}, b=${d.b})`);
        }
      }
      if (!(somL > 0)) meld(bestand, waar, `totale lasten ${somL}; een geleverde ${soort} zonder lasten bestaat niet`);
      // Meet het cijfer het juiste ding? De algemene uitkering is bij elke
      // gemeente de grootste baat; is 0.7 leeg, dan zijn de kolommen verwisseld
      // of is de levering half.
      const klassiek = naarKlassiek(taakvelden);
      const b07 = klassiek['0.7']?.b ?? 0;
      const grootsteB = Math.max(...Object.values(klassiek).map((d) => d.b));
      if (b07 <= 0) meld(bestand, waar, 'taakveld 0.7 (algemene uitkering) heeft geen baten');
      else if (b07 < grootsteB) let_op(bestand, waar, `de algemene uitkering (${b07}) is niet de grootste baat (${grootsteB})`);
      if (somL > 0 && Math.abs(somB - somL) / somL > 0.01) {
        let_op(bestand, waar, `lasten (${somL}) en baten (${somB}) verschillen meer dan 1%; een Iv3-levering sluit normaal op het resultaat`);
      }
      if (inwoners) {
        const perInw = (somL * 1000) / inwoners;
        if (perInw < LASTEN_PER_INWONER[0] || perInw > LASTEN_PER_INWONER[1]) {
          let_op(bestand, waar, `€ ${Math.round(perInw)} lasten per inwoner valt buiten de band ${LASTEN_PER_INWONER.join('–')}`);
        }
      }
    }
  }
}

// ── Categoriebestanden ────────────────────────────────────────────────────
// Per taakveld de uitsplitsing naar Iv3-categorie. Dezelfde levering als het
// gemeentebestand, dus per taakveld moeten de L-categorieën optellen tot l en
// de B-categorieën tot b — op de euro. Een categoriebestand is optioneel per
// gemeente (oudere uitvoer kent het niet), maar wat er staat moet kloppen.
const catMap = `${DIR}categorie/`;
const catBestanden = existsSync(catMap) ? readdirSync(catMap).filter((f) => f.endsWith('.json')) : [];
const CATEGORIE = /^[LB]\d+(\.\d+)*$/;
for (const f of catBestanden) {
  const code = f.replace(/\.json$/, '');
  const bestand = `categorie/${f}`;
  if (!codes.has(code)) { meld(bestand, 'bestand', 'staat in geen van beide indexen (wees van een eerdere selectie?)'); continue; }
  const c = lees(bestand);
  const g = lees(`gemeente/${code}.json`);
  if (!c || !g) continue;
  if (c.schema !== 'iv3-categorie/1') meld(bestand, 'schema', `onbekend schema '${c.schema}'`);
  controleerMetadata(bestand, c.metadata);
  controleerDuiding(bestand, 'duiding', c.duiding);
  if (c.gemeente?.code !== code) meld(bestand, 'gemeente.code', `'${c.gemeente?.code}' is niet ${code}`);
  const namen = c.categorieen ?? {};
  for (const [jaar, blok] of Object.entries(c.jaren ?? {})) {
    for (const [soort, taakvelden] of Object.entries(blok ?? {})) {
      const waar = `${jaar} ${soort}`;
      const lev = g.jaren?.[jaar]?.[soort];
      if (!lev) { meld(bestand, waar, 'levering staat niet in het gemeentebestand'); continue; }
      for (const [tvCode, d] of Object.entries(lev.taakvelden ?? {})) {
        let l = 0;
        let b = 0;
        for (const [k, v] of Object.entries(taakvelden?.[tvCode] ?? {})) {
          if (!CATEGORIE.test(k)) { meld(bestand, `${waar} ${tvCode}`, `'${k}' is geen Iv3-categorie`); continue; }
          if (!(k in namen)) meld(bestand, `${waar} ${tvCode}`, `categorie ${k} heeft geen naam in 'categorieen'`);
          if (!Number.isInteger(v) || v === 0) meld(bestand, `${waar} ${tvCode} ${k}`, 'bedrag hoort een geheel getal ongelijk aan nul te zijn');
          if (k.startsWith('L')) l += v; else b += v;
        }
        if (l !== d.l || b !== d.b) {
          meld(bestand, `${waar} ${tvCode}`, `categorieën tellen op tot l=${l}, b=${b}; het gemeentebestand zegt l=${d.l}, b=${d.b}`);
        }
      }
      for (const tvCode of Object.keys(taakvelden ?? {})) {
        if (!(tvCode in (lev.taakvelden ?? {}))) meld(bestand, `${waar} ${tvCode}`, 'taakveld staat niet in het gemeentebestand');
      }
    }
  }
}

// ── Vaste buren (vergelijking.json, met de hand) ──────────────────────────
// Een naam die niet in de index staat, valt in de schil stil weg uit de
// vergelijking (hij wordt daar wel gemeld). Hier is het een bevinding: een
// tikfout hoort niet pas in het dashboard op te vallen.
if (existsSync(`${DIR}vergelijking.json`)) {
  const v = lees('vergelijking.json');
  if (v && v.schema !== 'iv3-vergelijking/1') meld('vergelijking.json', 'schema', `onbekend schema '${v.schema}'`);
  const namen = new Set((index?.gemeenten ?? []).map((g) => g.naam.toLowerCase()));
  const slugs = new Set((existsSync(REGISTER) ? JSON.parse(readFileSync(REGISTER, 'utf8')).gemeenten ?? [] : []).map((t) => t.slug));
  for (const [id, r] of Object.entries(v?.regios ?? {})) {
    if (!r?.naam || !Array.isArray(r.gemeenten) || r.gemeenten.length < 2) {
      meld('vergelijking.json', `regios.${id}`, 'hoort een naam en minstens twee gemeenten te hebben');
      continue;
    }
    for (const naam of r.gemeenten) {
      if (!namen.has(String(naam).toLowerCase())) meld('vergelijking.json', `regios.${id}: ${naam}`, 'staat niet in index.json');
    }
  }
  for (const [slug, lijst] of Object.entries(v?.buren ?? {})) {
    if (!slugs.has(slug)) meld('vergelijking.json', slug, 'is geen gemeente van het dashboard');
    if (!Array.isArray(lijst) || !lijst.length) { meld('vergelijking.json', slug, 'hoort een niet-lege lijst namen te zijn'); continue; }
    for (const naam of lijst) {
      if (!namen.has(String(naam).toLowerCase())) meld('vergelijking.json', `${slug}: ${naam}`, 'staat niet in index.json');
    }
  }
}

// ── Rapport ───────────────────────────────────────────────────────────────
export { bevindingen, aandachtspunten };

const directAangeroepen = process.argv[1]
  && fileURLToPath(import.meta.url) === process.argv[1];

if (directAangeroepen) {
  const toon = (lijst, kop) => {
    if (!lijst.length) return;
    console.log(`\n${kop}`);
    const per = new Map();
    for (const b of lijst) {
      if (!per.has(b.bestand)) per.set(b.bestand, []);
      per.get(b.bestand).push(b);
    }
    for (const [bestand, rijen] of per) {
      console.log(`\n  ${bestand}`);
      for (const r of rijen) console.log(`    ${r.waar}: ${r.detail}`);
    }
  };
  toon(bevindingen, `${bevindingen.length} bevinding(en) — dit hoort een commit tegen te houden:`);
  toon(aandachtspunten, `${aandachtspunten.length} aandachtspunt(en):`);
  if (!bevindingen.length) {
    console.log(`\nGeen bevindingen. ${aandachtspunten.length} aandachtspunt(en).`);
  }
  process.exit(bevindingen.length ? 1 : 0);
}
