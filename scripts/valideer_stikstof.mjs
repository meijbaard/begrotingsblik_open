// Controles over de databestanden van de sectie Landelijk gebied. Bedoeld
// als vangnet: een cijfer dat zonder verantwoording of met een dode
// bronverwijzing in het dashboard belandt, verschijnt hier voordat een
// bestuurder het in een advies overneemt.
//
// Draait op twee manieren:
//   node scripts/valideer_stikstof.mjs         → rapport van alle bevindingen
//   node --test scripts/valideer_stikstof.test.mjs → faalt op elke bevinding
//
// Anders dan valideer_findata.mjs is er géén uitzonderingslijst. Daar gaat
// het om somverschillen die uit de bron zelf komen en die je moet kunnen
// billijken; hier gaat het om verantwoording die je zelf schrijft. Een
// ontbrekende Duiding is nooit "bekend en verklaard", die vul je aan.
import { readFileSync, existsSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const DIR = fileURLToPath(new URL('../data/stikstof/', import.meta.url));

const bevindingen = [];
const meld = (bestand, waar, detail) => bevindingen.push({ bestand, waar, detail });
// Aandachtspunten falen niet: ze horen bij data die klopte toen hij werd
// opgehaald maar aandacht verdient — verouderd, bijvoorbeeld. Een harde faal
// zou elke commit blokkeren tot iemand de pijplijn draait, en dan wordt de
// wachter weggewerkt in plaats van gehoord.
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

// ── Bronregister: de spil waar alle verwijzingen op uitkomen ──────────────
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
    if (b.url && !/^https:\/\//.test(b.url)) {
      meld('bronnen.json', b.sleutel, `url is niet https: ${b.url}`);
    }
  }
}

const bronBestaat = (bestand, waar, sleutel) => {
  if (!sleutel) meld(bestand, waar, 'geen bronverwijzing');
  else if (bronSleutels.size && !bronSleutels.has(sleutel)) {
    meld(bestand, waar, `verwijst naar onbekende bron '${sleutel}'`);
  }
};

/** Elk cijfer draagt zijn eigen verantwoording. Dit is de belangrijkste
 *  controle van het hele bestand: zonder wat/hoe/peildatum/bron/eenheid is
 *  een getal in deze sectie niet te plaatsen. */
const controleerDuiding = (bestand, waar, duiding) => {
  if (!duiding) { meld(bestand, waar, 'cijfer zonder duiding'); return; }
  for (const veld of ['wat', 'hoe', 'peildatum', 'bron', 'eenheid']) {
    if (!duiding[veld]) meld(bestand, waar, `duiding mist '${veld}'`);
  }
  bronBestaat(bestand, `${waar} → duiding`, duiding.bron);
  const o = duiding.onzekerheid;
  if (o && !(typeof o.onder === 'number' && typeof o.boven === 'number' && o.onder <= o.boven)) {
    meld(bestand, waar, 'onzekerheidsband is niet oplopend of niet numeriek');
  }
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

// ── Beleid ────────────────────────────────────────────────────────────────
const STATUSSEN = new Set(['vastgesteld', 'voorgenomen', 'in_onderhandeling', 'vervallen']);
const SPOREN = new Set(['rijk', 'provincie', 'europa', 'rechter']);
const CONTROLES = new Set(['brontekst', 'samenvatting']);

function controleerBeleid(B, beleid) {
  const ids = new Set();
  for (const i of beleid.items ?? []) {
    const waar = i.id ?? '(zonder id)';
    if (!i.id) meld(B, waar, 'item zonder id');
    else if (ids.has(i.id)) meld(B, waar, 'dubbel id');
    ids.add(i.id);
    if (!STATUSSEN.has(i.status)) meld(B, waar, `onbekende status '${i.status}'`);
    if (!SPOREN.has(i.spoor)) meld(B, waar, `onbekend spoor '${i.spoor}'`);
    // Zonder deze markering is niet te zien of een item uit het originele
    // stuk komt of uit berichtgeving erover — precies het onderscheid dat
    // deze pagina moet bewaken.
    if (!CONTROLES.has(i.controle)) meld(B, waar, `veld 'controle' ontbreekt of is onbekend`);
    if (!i.titel) meld(B, waar, 'geen titel');
    if (!i.samenvatting) meld(B, waar, 'geen samenvatting');
    if (Number.isNaN(Date.parse(i.datum))) meld(B, waar, `onleesbare datum '${i.datum}'`);
    bronBestaat(B, waar, i.bron);
    if (i.url && !/^https:\/\//.test(i.url)) meld(B, waar, `url is niet https: ${i.url}`);
  }
  for (const m of beleid.middelen ?? []) {
    if (!STATUSSEN.has(m.status)) meld(B, `middel ${m.regeling}`, `onbekende status '${m.status}'`);
    bronBestaat(B, `middel ${m.regeling}`, m.bron);
  }
  // De uitleg in gewone taal: elke vraag een antwoord en een bron, anders is
  // het een mening in de vorm van een feitenblok.
  for (const [n, v] of (beleid.uitleg?.vragen ?? []).entries()) {
    const waar = `uitleg ${n + 1}`;
    if (!v.vraag || !v.antwoord) meld(B, waar, 'vraag of antwoord ontbreekt');
    bronBestaat(B, waar, v.bron);
  }
}
const beleid = lees('beleid.json');
if (beleid) controleerBeleid('beleid.json', beleid);

// ── Doelen per soort grond (Landbouwkaart) ────────────────────────────────
// Een doel zonder status is hier gevaarlijker dan elders: op de kaart staat
// het naast een concreet perceel, en dan leest 'voorgenomen' al snel als
// 'geldt hier'. De status is daarom verplicht, net als in beleid.json.
const GRONDEN = new Set(['Grasland', 'Bouwland', 'Natuurterrein', 'Braakland', 'Landschapselement', 'Overige']);
// De kaartlagen die de UPLG-pijplijn per gemeente heeft opgeleverd. Een doel
// of kans die naar een andere laag verwijst, zou op de kaart nooit oplichten.
const UPLG_LAGEN = new Set();
if (existsSync(`${DIR}uplg/`)) {
  for (const f of readdirSync(`${DIR}uplg/`)) {
    if (!f.endsWith('.json')) continue;
    for (const l of lees(`uplg/${f}`)?.lagen ?? []) UPLG_LAGEN.add(l.laag);
  }
}
function controleerDoelen(B, doelen, beleid) {
  const ids = new Set();
  const beleidIds = new Set((beleid?.items ?? []).map((i) => i.id));
  const typen = new Set(Object.keys(doelen.bedrijfstypen ?? {}));
  for (const d of doelen.doelen ?? []) {
    const waar = d.id ?? '(zonder id)';
    if (!d.id) meld(B, waar, 'doel zonder id');
    else if (ids.has(d.id)) meld(B, waar, 'dubbel id');
    ids.add(d.id);
    if (!d.wat) meld(B, waar, "veld 'wat' ontbreekt");
    if (!STATUSSEN.has(d.status)) meld(B, waar, `onbekende status '${d.status}'`);
    if (!SPOREN.has(d.spoor)) meld(B, waar, `onbekend spoor '${d.spoor}'`);
    if (!CONTROLES.has(d.controle)) meld(B, waar, "veld 'controle' ontbreekt of is onbekend");
    for (const g of d.grond ?? []) if (!GRONDEN.has(g)) meld(B, waar, `onbekende grondsoort '${g}'`);
    for (const t of d.bedrijven ?? []) if (!typen.has(t)) meld(B, waar, `onbekend bedrijfstype '${t}'`);
    if (d.beleid && !beleidIds.has(d.beleid)) meld(B, waar, `verwijst naar beleidsitem '${d.beleid}' dat niet bestaat`);
    if (d.kaartlaag && !UPLG_LAGEN.has(d.kaartlaag)) meld(B, waar, `kaartlaag '${d.kaartlaag}' bestaat niet in data/stikstof/uplg/`);
    bronBestaat(B, waar, d.bron);
  }
}
const doelen = lees('doelen.json');
if (doelen) controleerDoelen('doelen.json', doelen, beleid);

// ── Natuurdoelen ──────────────────────────────────────────────────────────
// Zelfde witte-lijstgedachte als bij de percelen: in de natuurkaart hoort
// alleen de laag en de code, nooit een eigenaar of beheerder.
const NATUUR_VELDEN = new Set(['laag', 'code']);
if (existsSync(`${DIR}natuur/`)) {
  for (const naam of readdirSync(`${DIR}natuur/`)) {
    const bestand = `natuur/${naam}`;
    const d = lees(bestand);
    if (!d) continue;
    if (naam.endsWith('.geojson')) {
      const vreemd = new Set();
      for (const f of d.features ?? []) for (const k of Object.keys(f.properties ?? {})) if (!NATUUR_VELDEN.has(k)) vreemd.add(k);
      if (vreemd.size) meld(bestand, 'properties', `velden buiten de witte lijst: ${[...vreemd].join(', ')}`);
    } else {
      if (!Array.isArray(d.beheertypen)) meld(bestand, 'beheertypen', 'ontbreekt');
      for (const r of d.beheertypen ?? []) {
        if (r.naam === undefined) meld(bestand, r.code, "veld 'naam' ontbreekt (null mag: geen naam in de bron)");
      }
    }
  }
}

// ── Kansrijke gebieden ────────────────────────────────────────────────────
// Een eigen analyse: de uitvoer moet zeggen dat het een rekenregel is, en er
// mag niets in staan dat naar een bedrijf of eigenaar leidt.
/** Aaneengesloten rastercellen met minstens `drempel` opgaven, met hun hectares. Cellen
 *  grenzen aan elkaar als hun middens hooguit anderhalve cel uit elkaar liggen. */
function rasterGebieden(features, drempel) {
  const over = features.filter((f) => f.properties?.laag === 'samenloop' && f.properties.opgaven >= drempel).map((f) => {
    const [a, , c] = f.geometry.coordinates[0];
    return { x: (a[0] + c[0]) / 2 * 68300, y: (a[1] + c[1]) / 2 * 111250, ha: f.properties.ha };
  });
  const uit = [];
  while (over.length) {
    const groep = [over.pop()];
    for (const p of groep) {
      for (let i = over.length - 1; i >= 0; i--) {
        if (Math.abs(over[i].x - p.x) < 750 && Math.abs(over[i].y - p.y) < 750) groep.push(...over.splice(i, 1));
      }
    }
    uit.push({ ha: groep.reduce((t, p) => t + p.ha, 0) });
  }
  return uit;
}
const KANS_VELDEN = new Set(['laag', 'opgaven', 'ha', 'id', 'naam']);
if (existsSync(`${DIR}kansgebieden/`)) {
  for (const naam of readdirSync(`${DIR}kansgebieden/`)) {
    const bestand = `kansgebieden/${naam}`;
    const d = lees(bestand);
    if (!d) continue;
    if (naam.endsWith('.geojson')) {
      const vreemd = new Set();
      for (const f of d.features ?? []) for (const k of Object.keys(f.properties ?? {})) if (!KANS_VELDEN.has(k)) vreemd.add(k);
      if (vreemd.size) meld(bestand, 'properties', `velden buiten de witte lijst: ${[...vreemd].join(', ')}`);
      // Een gebied onder de 40 ha staat niet in het bestand, en is ook niet uit
      // het raster na te tekenen.
      // Met de drempel van deze gemeente, en altijd ook met de gewone van drie.
      const eigen = lees(bestand.replace('.geojson', '.json'))?.methode?.min_opgaven ?? 3;
      for (const g of [...new Set([eigen, 3])].flatMap((n) => rasterGebieden(d.features ?? [], n))) {
        if (g.ha < 40) meld(bestand, 'samenloop', `een gebied van ${g.ha.toFixed(1)} ha is uit het raster af te leiden`);
      }
    } else {
      if (!/geen beleid/.test(d.metadata?.let_op ?? '')) meld(bestand, 'metadata', "let_op moet zeggen dat dit een rekenregel is, geen beleid");
      if (!d.methode?.cel_m || !d.methode?.min_opgaven) meld(bestand, 'methode', 'drempels ontbreken');
      // Sinds 29-11-2026 een vast raster in RD New vanaf 0,0: dezelfde cel is
      // in elke gemeente-analyse dezelfde plek. Een bestand zonder die
      // vastlegging komt van het oude, meeschuivende raster.
      const r = d.methode?.raster;
      if (r?.crs !== 'EPSG:28992' || r?.oorsprong_rd?.[0] !== 0 || r?.oorsprong_rd?.[1] !== 0 || r?.cel_m !== d.methode?.cel_m) {
        meld(bestand, 'methode.raster', 'geen vast RD-raster (EPSG:28992, oorsprong 0,0): draai scripts/analyseer_kansgebieden.py opnieuw');
      }
      // Elke gemeente in dit domein hoort minstens één gebied te hebben: een lege
      // pagina Kansrijke gebieden zegt niets.
      if (!d.gebieden?.length) meld(bestand, 'gebieden', 'geen enkel gebied: kijk naar DREMPELS in scripts/analyseer_kansgebieden.py');
      for (const g of d.gebieden ?? []) {
        for (const o of g.opgaven ?? []) if (!(o in (d.methode?.opgaven ?? {}))) meld(bestand, g.id, `onbekende opgave '${o}'`);
      }
    }
  }
}

// ── Gebiedsproces ─────────────────────────────────────────────────────────
// Elke regeling, kans en bevinding draagt een bron uit het bronregister: het
// is een pagina waarmee een bestuurder een gesprek begint, dus elk feit moet
// terug te vinden zijn in een stuk.
function controleerGebiedsproces(B, gp) {
  for (const k of gp.kansen ?? []) {
    if (!UPLG_LAGEN.has(k.laag)) meld(B, `kans ${k.titel}`, `laag '${k.laag}' bestaat niet in data/stikstof/uplg/`);
    if (k.bron) bronBestaat(B, `kans ${k.titel}`, k.bron);
  }
  for (const r of gp.regelingen ?? []) bronBestaat(B, `regeling ${r.naam}`, r.bron);
  for (const sleutel of ['sociaal_bron', 'juridisch_bron']) if (gp[sleutel]) bronBestaat(B, sleutel, gp[sleutel]);
  if (gp.economie?.bron) bronBestaat(B, 'economie', gp.economie.bron);
  for (const sp of gp.hefboom?.sporen ?? []) {
    if (!sp.titel || !sp.tekst) meld(B, 'hefboom', 'spoor zonder titel of tekst');
    if (sp.bron) bronBestaat(B, `hefboom ${sp.titel}`, sp.bron);
  }
  if (!gp.stappen_let_op) meld(B, 'stappen', "geen 'stappen_let_op' — de stappen zijn een voorstel en moeten dat zeggen");
}
const gp = lees('gebiedsproces.json');
if (gp) controleerGebiedsproces('gebiedsproces.json', gp);

// Andere provincies: hun bestanden staan in provincies.json, plat in
// data/stikstof/ (<soort>-<provincie>.json). Dezelfde controles, met de beleidsitems van die
// provincie zelf.
const provincieDelen = [['gebiedsproces.json', gp], ['beleid.json', beleid], ['doelen.json', doelen]];
const provincies = lees('provincies.json');
for (const [prov, p] of Object.entries(provincies?.provincies ?? {})) {
  const b = p.bestanden ?? {};
  for (const soort of ['gebiedsproces', 'beleid', 'doelen']) {
    if (b[soort] && !existsSync(`${DIR}${b[soort]}`)) meld('provincies.json', prov, `bestand '${b[soort]}' bestaat niet`);
  }
  if (b.beleid === 'beleid.json') continue;
  const pb = b.beleid ? lees(b.beleid) : null;
  if (pb) { controleerBeleid(b.beleid, pb); provincieDelen.push([b.beleid, pb]); }
  const pd = b.doelen ? lees(b.doelen) : null;
  if (pd) { controleerDoelen(b.doelen, pd, pb); provincieDelen.push([b.doelen, pd]); }
  const pg = b.gebiedsproces ? lees(b.gebiedsproces) : null;
  if (pg) { controleerGebiedsproces(b.gebiedsproces, pg); provincieDelen.push([b.gebiedsproces, pg]); }
}

// ── Provinciaal deel en gemeentedeel ──────────────────────────────────────
// gebiedsproces.json en beleid.json zijn het PROVINCIALE deel en tonen bij
// elke gemeente met de sectie. Wat voor één gemeente geldt, staat in
// gebiedsproces/<slug>.json en beleid/<slug>.json. Daarom:
//   - het provinciale deel noemt geen gemeente uit het register;
//   - een gemeentedeel heet naar een slug uit het register, en verwijst alleen
//     naar bronnen, lagen en beleidsitems die bestaan.
const REGISTER = fileURLToPath(new URL('../data/gemeenten/index.json', import.meta.url));
let registerGemeenten = [];
try { registerGemeenten = JSON.parse(readFileSync(REGISTER, 'utf8')).gemeenten ?? []; }
catch { meld('gemeenten/index.json', 'bestand', 'register niet te lezen; de gemeentedelen zijn niet te controleren'); }
const registerSlugs = new Set(registerGemeenten.map((g) => g.slug));

for (const [bestand, inhoud] of provincieDelen) {
  if (!inhoud) continue;
  const tekst = JSON.stringify(inhoud);
  for (const g of registerGemeenten) {
    if (new RegExp(`\\b${g.naam}\\b`, 'i').test(tekst)) {
      meld(bestand, 'provinciaal deel', `noemt de gemeente ${g.naam}; dat hoort in ${bestand.replace('.json', '')}/${g.slug}.json`);
    }
  }
}

const gemeentedelen = (map) => (existsSync(`${DIR}${map}/`)
  ? readdirSync(`${DIR}${map}/`).filter((f) => f.endsWith('.json')) : []);

for (const f of gemeentedelen('gebiedsproces')) {
  const bestand = `gebiedsproces/${f}`;
  const slug = f.replace(/\.json$/, '');
  if (!registerSlugs.has(slug)) meld(bestand, 'naam', `'${slug}' is geen gemeente uit het register`);
  const d = lees(bestand);
  if (!d) continue;
  if (d.metadata?.gemeente !== slug) meld(bestand, 'metadata', `metadata.gemeente is '${d.metadata?.gemeente}', verwacht '${slug}'`);
  for (const k of d.kansen ?? []) {
    if (!UPLG_LAGEN.has(k.laag)) meld(bestand, `kans ${k.titel}`, `laag '${k.laag}' bestaat niet in data/stikstof/uplg/`);
    if (k.bron) bronBestaat(bestand, `kans ${k.titel}`, k.bron);
  }
  if (d.economie?.bron) bronBestaat(bestand, 'economie', d.economie.bron);
  if (d.gebied?.focus_bron) bronBestaat(bestand, 'gebied', d.gebied.focus_bron);
  for (const sp of d.hefboom_sporen ?? []) {
    if (!sp.titel || !sp.tekst) meld(bestand, 'hefboom', 'spoor zonder titel of tekst');
    if (sp.bron) bronBestaat(bestand, `hefboom ${sp.titel}`, sp.bron);
  }
  // Een veld dat de pagina niet kent, valt stil weg: dan denkt de schrijver
  // dat zijn tekst er staat terwijl de pagina het provinciale toont.
  for (const veld of Object.keys(d)) {
    if (!['metadata', 'gebied', 'economie', 'kansen', 'stappen', 'hefboom_sporen'].includes(veld)) {
      meld(bestand, veld, `onbekend veld '${veld}'; de pagina leest alleen gebied, economie, kansen, stappen en hefboom_sporen`);
    }
  }
}

const beleidIds = new Set((beleid?.items ?? []).map((i) => i.id));
for (const f of gemeentedelen('beleid')) {
  const bestand = `beleid/${f}`;
  const slug = f.replace(/\.json$/, '');
  if (!registerSlugs.has(slug)) meld(bestand, 'naam', `'${slug}' is geen gemeente uit het register`);
  const d = lees(bestand);
  if (!d) continue;
  if (d.metadata?.gemeente !== slug) meld(bestand, 'metadata', `metadata.gemeente is '${d.metadata?.gemeente}', verwacht '${slug}'`);
  for (const [id, tekst] of Object.entries(d.gevolg_gemeente ?? {})) {
    if (!beleidIds.has(id)) meld(bestand, id, 'verwijst naar een item dat niet in beleid.json staat');
    if (!tekst) meld(bestand, id, 'lege tekst');
  }
}

// ── Percelen en buurten (Landbouwkaart) ───────────────────────────────────
// De open BRP bevat geen gebruiker of bedrijf, en dat moet zo blijven: een
// extra veld in de pijplijn is genoeg om dat ongemerkt te veranderen. Daarom
// een witte lijst van toegestane eigenschappen in plaats van een zwarte.
const PERCEEL_VELDEN = new Set(['categorie', 'gewas', 'gewascode', 'ha']);
const BUURT_VELDEN = new Set(['buurtcode', 'buurtnaam', 'bedrijven_landbouw', 'land_ha', 'per_100ha']);
const percelenDir = `${DIR}percelen/`;
if (existsSync(percelenDir)) {
  for (const naam of readdirSync(percelenDir)) {
    const bestand = `percelen/${naam}`;
    const d = lees(bestand);
    if (!d) continue;
    const features = naam.endsWith('.geojson') ? d.features : d.buurten?.features;
    const toegestaan = naam.endsWith('.geojson') ? PERCEEL_VELDEN : BUURT_VELDEN;
    if (!Array.isArray(features)) { meld(bestand, 'bestand', 'geen features'); continue; }
    const vreemd = new Set();
    for (const f of features) for (const k of Object.keys(f.properties ?? {})) if (!toegestaan.has(k)) vreemd.add(k);
    if (vreemd.size) {
      meld(bestand, 'properties', `velden buiten de witte lijst: ${[...vreemd].join(', ')} — `
        + 'controleer of er geen bedrijfs- of persoonsgegevens zijn meegekomen');
    }
    if (naam.endsWith('.json')) {
      for (const f of features) {
        const n = f.properties?.bedrijven_landbouw;
        // CBS rondt af op vijftallen; een ander getal betekent dat er iets
        // anders dan de CBS-publicatie in staat.
        if (n != null && n % 5 !== 0) meld(bestand, f.properties.buurtcode, `aantal bedrijven ${n} is geen vijftal`);
      }
      if (!d.metadata?.peiljaar_brp) meld(bestand, 'metadata', "geen 'peiljaar_brp'");
    }
  }
}

// ── Depositie ─────────────────────────────────────────────────────────────
const depositie = lees('depositie.json');
const gebiedIds = new Set();
if (depositie) {
  if (!depositie.metadata?.monitorversie) {
    meld('depositie.json', 'metadata', "geen 'monitorversie' — dan is niet vast te stellen welk model erachter zit");
  }
  for (const g of depositie.gebieden ?? []) {
    const waar = g.id ?? g.naam ?? '(zonder id)';
    if (!g.id) meld('depositie.json', waar, 'gebied zonder id');
    else if (gebiedIds.has(g.id)) meld('depositie.json', waar, 'dubbel gebied-id');
    gebiedIds.add(g.id);
    if (!(typeof g.kdw === 'number' && g.kdw > 0)) {
      meld('depositie.json', waar, `kdw ontbreekt of is niet positief (${g.kdw})`);
    }
    if (!Array.isArray(g.depositie) || !g.depositie.length) {
      meld('depositie.json', waar, 'geen depositiereeks');
    } else {
      const jaren = new Map();
      for (const p of g.depositie) {
        if (!p.versie) meld('depositie.json', `${waar} ${p.jaar}`, 'punt zonder modelversie');
        if (typeof p.waarde !== 'number' || Number.isNaN(p.waarde)) {
          meld('depositie.json', `${waar} ${p.jaar}`, 'waarde is geen getal');
        }
        // Twee waarden voor hetzelfde jaar binnen dezelfde versie is een
        // aggregatiefout in de pijplijn, geen legitieme reeks.
        const sleutel = `${p.jaar}|${p.versie}`;
        if (jaren.has(sleutel)) meld('depositie.json', `${waar} ${p.jaar}`, `twee waarden voor jaar ${p.jaar} in versie ${p.versie}`);
        jaren.set(sleutel, true);
      }
    }
    if (g.overbelast_pct) {
      controleerDuiding('depositie.json', `${waar} overbelast_pct`, g.overbelast_pct.duiding);
      const v = g.overbelast_pct.waarde;
      // Een aandeel hoort een fractie te zijn; 45 in plaats van 0,45 is een
      // eenheidsfout die in beeld een factor honderd scheelt.
      if (!(typeof v === 'number' && v >= 0 && v <= 1)) {
        meld('depositie.json', `${waar} overbelast_pct`, `aandeel buiten 0–1 (${v}) — fractie verwacht, geen procent`);
      }
    }
    if (g.buitenland) {
      const b = g.buitenland;
      controleerDuiding('depositie.json', `${waar} buitenland`, b.duiding);
      if (typeof b.totaal !== 'number' || b.totaal < 0) {
        meld('depositie.json', `${waar} buitenland`, `totaal is geen positief getal (${b.totaal})`);
      }
      for (const soort of ['per_land', 'per_sector']) {
        const groep = b[soort] ?? {};
        if (!Object.keys(groep).length) {
          meld('depositie.json', `${waar} buitenland`, `${soort} is leeg`);
          continue;
        }
        let som = 0;
        for (const [sleutel, waarde] of Object.entries(groep)) {
          if (!String(sleutel).trim()) meld('depositie.json', `${waar} buitenland`, `${soort} met een lege naam`);
          if (typeof waarde !== 'number' || waarde < 0) {
            meld('depositie.json', `${waar} buitenland ${soort} ${sleutel}`,
              `bijdrage is geen positief getal (${waarde})`);
          } else som += waarde;
        }
        // Beide uitsplitsingen beschrijven hetzelfde totaal, elk vanuit een
        // andere invalshoek. Lopen ze uiteen, dan mist er een land of een
        // sector — en dan klopt het aandeel op de pagina niet.
        if (b.totaal > 0 && Math.abs(som - b.totaal) / b.totaal > 0.02) {
          meld('depositie.json', `${waar} buitenland`,
            `${soort} telt op tot ${som.toFixed(2)}, maar totaal is ${b.totaal}`);
        }
      }
      // De buitenlandse bijdrage komt uit een ander product dan de depositie
      // zelf; zonder die vermelding is op de pagina niet te zien waar hij
      // vandaan komt of over welk jaar hij gaat.
      if (!depositie.metadata?.buitenland_bron) {
        meld('depositie.json', 'metadata', "gebieden hebben een buitenlandcijfer, maar 'buitenland_bron' ontbreekt");
      }
    }
    if (g.herkomst) {
      // Het contract kent dit veld niet meer: een volledige herkomstverdeling
      // bestaat niet in de open bronnen, alleen het buitenlandse deel.
      meld('depositie.json', waar,
        "veld 'herkomst': een volledige sectorverdeling is niet beschikbaar; gebruik 'buitenland'");
    }
  }
}

// De kaartlaag moet op de cijfers aansluiten; een feature zonder gebied is
// een vlak zonder waarde, en een gebied zonder feature valt van de kaart.
const geo = lees('gebieden.geojson');
if (geo && depositie) {
  const featureIds = new Set();
  for (const f of geo.features ?? []) {
    const id = f.properties?.id;
    if (!id) meld('gebieden.geojson', '(feature)', "feature zonder properties.id");
    else {
      featureIds.add(id);
      if (!gebiedIds.has(id)) meld('gebieden.geojson', id, 'feature zonder bijbehorend gebied in depositie.json');
    }
  }
  for (const id of gebiedIds) {
    if (!featureIds.has(id)) meld('depositie.json', id, 'gebied zonder vlak in gebieden.geojson');
  }
}

// ── Indicatorbestanden (landbouw, water en bodem) ─────────────────────────
for (const bestand of ['landbouw.json', 'waterbodem.json']) {
  const d = lees(bestand);
  if (!d) continue;
  const indicatoren = d.metadata?.indicatoren ?? {};
  // Water en bodem mag uit alleen KRW-oordelen bestaan: dat zijn toestanden
  // per waterlichaam, geen tijdreeksen. Leeg op álle fronten is wel een fout.
  if (!Object.keys(indicatoren).length && !(d.waterlichamen ?? []).length
      && !(d.grondwaterlichamen ?? []).length) {
    meld(bestand, 'metadata', 'geen indicatoren en geen waterlichamen — dit bestand doet niets');
  }
  for (const [sleutel, i] of Object.entries(indicatoren)) {
    if (!i.label) meld(bestand, sleutel, "veld 'label' ontbreekt");
    if (!i.eenheid) meld(bestand, sleutel, "veld 'eenheid' ontbreekt");
    if (!i.categorie) meld(bestand, sleutel, "veld 'categorie' ontbreekt");
    controleerDuiding(bestand, sleutel, i.duiding);
  }
  for (const [slug, g] of Object.entries(d.gebieden ?? {})) {
    if (!g.naam) meld(bestand, slug, 'gebied zonder naam');
    for (const sleutel of Object.keys(g.tijdreeksen ?? {})) {
      // Een reeks zonder beschrijving komt niet in de kiezer terecht en is
      // dus stille dode data.
      if (!indicatoren[sleutel]) meld(bestand, `${slug} → ${sleutel}`, 'reeks zonder beschreven indicator');
    }
  }
  for (const w of d.waterlichamen ?? []) {
    if (!w.eindoordeel) meld(bestand, w.id ?? w.naam, 'waterlichaam zonder eindoordeel');
    // De twee sporen mogen niet door elkaar lopen: een NLGW-code hoort bij
    // grondwater en krijgt daar géén eindoordeel, want die schaal bestaat er
    // niet. Belandt hij hier, dan draagt hij er ineens wel een.
    if (/^nlgw/i.test(w.id ?? '')) {
      meld(bestand, w.id, 'grondwaterlichaam staat bij het oppervlaktewater — '
        + 'het krijgt daar een eindoordeel op een schaal die er niet voor bestaat');
    }
  }
  // Grondwater kent chemisch en kwantitatief, elk goed of ontoereikend, en
  // die worden apart gerapporteerd. Een oordeel uit de vijfdelige ecologische
  // schaal dat daar niet in past, betekent dat de twee sporen alsnog door
  // elkaar zijn gelopen.
  const GW_TOESTAND = ['goed', 'ontoereikend', 'onbekend'];
  for (const w of d.grondwaterlichamen ?? []) {
    const waar = w.id ?? w.naam ?? '(zonder id)';
    if (!w.id) meld(bestand, waar, 'grondwaterlichaam zonder id');
    if (!w.beheerder) meld(bestand, waar, 'grondwaterlichaam zonder beheerder');
    if (w.eindoordeel !== undefined) {
      meld(bestand, waar, "veld 'eindoordeel': grondwater kent geen one-out-all-out over "
        + 'de chemische en kwantitatieve toestand heen');
    }
    if (!w.chemisch && !w.kwantitatief) {
      meld(bestand, waar, 'geen chemische en geen kwantitatieve toestand — '
        + 'controleer met --kolommen welke kolom ze bevat');
    }
    for (const [soort, label] of [['chemisch', 'chemische'], ['kwantitatief', 'kwantitatieve']]) {
      const v = w[soort];
      if (v && !GW_TOESTAND.includes(String(v).toLowerCase())) {
        meld(bestand, waar, `${label} toestand '${v}' hoort niet bij de tweedeling `
          + 'goed / ontoereikend van de KRW voor grondwater');
      }
    }
  }
}

// ── Meet dit cijfer wel het juiste ding? (landbouw) ───────────────────────
// De controles hierboven kijken of een cijfer verantwoord is. Deze kijken of
// het klopt. Dat onderscheid is duur betaald: CBS-tabel 80781ned zet elk
// onderwerp twee keer neer — de omvang én het aantal bedrijven mét dat dier —
// en de pijplijn las twee keer de verkeerde kolom. Nederland stond op 1.765
// kippen in plaats van 87,7 miljoen, Baarn op 0 geiten in plaats van 1.682.
// Alles was intern consistent, keurig verantwoord, en volstrekt onjuist. De
// validator meldde "geen bevindingen".
//
// De banden staan op de Nederland-reeks, want die is de enige die je uit je
// hoofd kunt narekenen, en ze zijn met opzet ruim (globaal ±40% rond de stand
// van 2025). Ze mogen niet zo strak staan dat een echte ontwikkeling erop
// valt; ze moeten een factor duizend vangen, niet een procent.
const LANDBOUW_BAND = {
  bedrijven: [30_000, 75_000],
  cultuurgrond: [1_400_000, 2_300_000],
  grasland: [700_000, 1_400_000],
  rundvee: [2_500_000, 5_500_000],
  melkkoeien: [1_000_000, 2_300_000],
  jongvee: [600_000, 1_500_000],
  varkens: [7_000_000, 16_000_000],
  kippen: [60_000_000, 140_000_000],
  schapen: [450_000, 1_400_000],
  geiten: [350_000, 1_000_000],
  melkgeiten: [250_000, 800_000],
};

{
  const bestand = 'landbouw.json';
  const d = lees(bestand);
  if (d) {
    const indicatoren = d.metadata?.indicatoren ?? {};
    const herkomst = d.metadata?.herkomst ?? {};
    const gebieden = d.gebieden ?? {};

    // 1. Herkomst: uit welke kolom komt de reeks? Zonder dit is de rest
    //    giswerk, en juist de kolomkeuze ging mis.
    if (!Object.keys(herkomst).length) {
      meld(bestand, 'metadata.herkomst', 'ontbreekt — dan is niet na te gaan uit welke '
        + 'CBS-kolom een reeks komt. Draai scripts/fetch_stikstof_landbouw.py opnieuw.');
    }
    for (const sleutel of Object.keys(indicatoren)) {
      const h = herkomst[sleutel];
      if (!h) {
        meld(bestand, sleutel, 'geen herkomst — onbekend uit welke CBS-kolom deze reeks komt');
        continue;
      }
      // Een afgeleide reeks komt niet uit een CBS-kolom maar uit een deling
      // van twee reeksen in dit bestand; die wordt verderop exact
      // nagerekend. Hij moet dan wél zijn formule dragen, anders is niet na
      // te gaan wat er is gedeeld.
      if (h.afgeleid) {
        if (!h.teller || !h.noemer || !h.formule) {
          meld(bestand, sleutel,
            'afgeleide reeks zonder volledige formule (teller, noemer, formule)');
        }
        continue;
      }
      if (!h.cbs_veld) meld(bestand, sleutel, "herkomst zonder 'cbs_veld'");
      // De verwachte groep is de afspraak; het groepspad is wat CBS
      // teruggaf. Lopen ze uiteen, dan is de verkeerde kolom gelezen.
      const pad = h.groepspad ?? '';
      const verwacht = h.verwachte_groep ?? '';
      const past = verwacht === '' ? pad === '' : pad.includes(verwacht);
      if (!past) {
        meld(bestand, sleutel, `herkomst: veld ${h.cbs_veld} staat in groep `
          + `'${pad || '(geen)'}' maar hoort in '${verwacht || '(geen)'}'`);
      }
      if (/aantal bedrijven/i.test(pad) && sleutel !== 'bedrijven') {
        meld(bestand, sleutel, `leest de kolom 'Aantal bedrijven' (${h.cbs_veld}) terwijl het `
          + `${indicatoren[sleutel]?.eenheid} belooft — dit is de kolomverwisseling van 80781ned`);
      }
    }

    // 2. Ordegrootte op de Nederland-reeks. Eén regel die de hele fout vangt.
    //    Twee dingen moeten hier luid falen in plaats van stil overgeslagen
    //    worden, want beide maken de controle onzichtbaar krachteloos: geen
    //    Nederland-reeks, en een indicator zonder band.
    const nl = gebieden.nederland?.tijdreeksen ?? {};
    if (!Object.keys(nl).length) {
      meld(bestand, 'nederland', 'de Nederland-reeks ontbreekt — dan valt er niets aan '
        + 'ordegrootte te toetsen en verliest deze hele controle zijn werking');
    }
    for (const [sleutel, i] of Object.entries(indicatoren)) {
      if (!LANDBOUW_BAND[sleutel] && ['dieren', 'hectare'].includes(i.eenheid)) {
        meld(bestand, sleutel, 'geen plausibele band in LANDBOUW_BAND — deze reeks wordt '
          + 'nergens op ordegrootte getoetst. Vul de band aan in valideer_stikstof.mjs');
      }
    }
    for (const [sleutel, reeks] of Object.entries(nl)) {
      const band = LANDBOUW_BAND[sleutel];
      if (!band) continue;
      for (const [jaar, waarde] of Object.entries(reeks)) {
        if (waarde < band[0] || waarde > band[1]) {
          meld(bestand, `nederland → ${sleutel} (${jaar})`,
            `${waarde.toLocaleString('nl-NL')} valt buiten de plausibele band `
            + `${band[0].toLocaleString('nl-NL')}–${band[1].toLocaleString('nl-NL')} `
            + `${indicatoren[sleutel]?.eenheid ?? ''} — vrijwel zeker de verkeerde CBS-kolom, `
            + 'anders de band bijstellen met een reden erbij');
        }
      }
    }

    // 3. Kolomsignatuur. Een bedrijventelling kan per definitie niet groter
    //    zijn dan het aantal bedrijven. Één zo'n reeks kan toeval zijn — een
    //    gemeente met vijf varkens op zestien bedrijven bestaat echt — maar
    //    álle dierreeksen tegelijk onder het aantal bedrijven is geen toeval.
    for (const [slug, g] of Object.entries(gebieden)) {
      const t = g.tijdreeksen ?? {};
      const dierreeksen = Object.keys(t).filter((s) => indicatoren[s]?.eenheid === 'dieren');
      if (dierreeksen.length < 3) continue;
      for (const jaar of Object.keys(t.bedrijven ?? {})) {
        const bedrijven = t.bedrijven[jaar];
        if (!bedrijven) continue;
        const aanwezig = dierreeksen.filter((s) => t[s]?.[jaar] != null);
        // Een gemeente zonder één dier overslaan: dan zegt de verhouding niets.
        if (aanwezig.length < 3 || aanwezig.every((s) => t[s][jaar] === 0)) continue;
        if (aanwezig.every((s) => t[s][jaar] <= bedrijven)) {
          meld(bestand, `${slug} (${jaar})`,
            `elk van de ${aanwezig.length} dierreeksen ligt op of onder het aantal bedrijven `
            + `(${bedrijven}) — dat is de signatuur van de bedrijvenkolom, niet van dieraantallen`);
        }
      }
      // Grasland is een deel van de cultuurgrond en kan er niet boven liggen.
      for (const jaar of Object.keys(t.cultuurgrond ?? {})) {
        const cg = t.cultuurgrond[jaar];
        const gl = t.grasland?.[jaar];
        if (gl != null && cg != null && gl > cg) {
          meld(bestand, `${slug} (${jaar})`,
            `grasland (${gl}) is groter dan de cultuurgrond (${cg}), en is er een deel van`);
        }
      }
    }

    // 4. Precisiesprong aan de bronkant. CBS ging de bedrijvenkolommen vanaf
    //    2024 op tientallen afronden; dat is legitiem, maar het moet
    //    opgeschreven staan, anders leest een sprong van 17 naar 20 als groei.
    const jaren = [...new Set(Object.values(gebieden)
      .flatMap((g) => Object.values(g.tijdreeksen ?? {}).flatMap((r) => Object.keys(r))))].sort();
    for (const sleutel of Object.keys(indicatoren)) {
      const perJaar = jaren.map((jaar) => {
        const w = Object.values(gebieden)
          .map((g) => g.tijdreeksen?.[sleutel]?.[jaar]).filter((v) => v != null && v !== 0);
        return { jaar, n: w.length, rond: w.filter((v) => v % 10 === 0).length };
      }).filter((x) => x.n >= 5);
      if (perJaar.length < 2) continue;
      const grof = (x) => x.rond / x.n >= 0.95;
      const eersteGrove = perJaar.findIndex(grof);
      // Alleen een omslag is nieuws: altijd grof (of nooit) hoort bij de reeks.
      if (eersteGrove <= 0 || !perJaar.slice(eersteGrove).every(grof)) continue;
      const vanaf = Number(perJaar[eersteGrove].jaar);
      const gemeld = herkomst[sleutel]?.afronding;
      if (!gemeld) {
        meld(bestand, `${sleutel} (vanaf ${vanaf})`,
          'vanaf dit jaar is vrijwel elke waarde een tienvoud terwijl dat eerder niet zo was — '
          + 'de bron is grover gaan afronden. Leg dat vast in metadata.herkomst.afronding, '
          + 'zodat de pagina het erbij kan zetten, of controleer of de verkeerde kolom is gelezen');
      } else if (Number(gemeld.vanaf) !== vanaf) {
        let_op(bestand, sleutel, `de afronding begint in ${vanaf}, `
          + `metadata.herkomst zegt ${gemeld.vanaf}`);
      }
    }
  }
}

// ── Bankruimte: geen som, geen zoekgeraakt gebied ─────────────────────────
// De stand van de stikstofbanken staat in mol per hectare per jaar. Die
// waarden over hexagonen optellen levert een getal met een eenheid die niet
// bestaat en dat leest als "zoveel ruimte hebben we" — de conclusie die deze
// pagina juist moet voorkomen. Het bestand draagt daarom een verdeling en
// nooit een totaal, en dat wordt hier bewaakt.
//
// Daarnaast: de gebieden komen uit depositie.json. Een gebied dat daar staat
// en hier in geen van beide lijsten opduikt, is stilzwijgend weggevallen —
// en dat ziet er op de pagina uit als "geen ruimte" terwijl het "niet
// gekeken" is.
{
  const bestand = 'ontwikkelruimte.json';
  const d = lees(bestand);
  const br = d?.bankruimte;
  if (d && !br) {
    let_op(bestand, 'bankruimte',
      'ontbreekt — draai python3 scripts/fetch_stikstof_ruimte.py');
  } else if (br) {
    if (!br.peildatum || Number.isNaN(Date.parse(br.peildatum))) {
      meld(bestand, 'bankruimte.peildatum', `onleesbare of ontbrekende peildatum '${br.peildatum}'`);
    }
    bronBestaat(bestand, 'bankruimte', br.bron);

    const uitDepositie = new Set((depositie?.gebieden ?? []).map((g) => g.id));
    const genoemd = new Set([
      ...(br.gebieden ?? []).map((g) => g.id),
      ...(br.zonder_ruimte ?? []).map((g) => g.id),
    ]);
    for (const id of uitDepositie) {
      if (!genoemd.has(id)) {
        meld(bestand, `bankruimte.${id}`,
          'staat in depositie.json maar in geen van beide lijsten hier — een gebied '
          + 'dat wegvalt leest als "geen ruimte" terwijl het "niet gekeken" is');
      }
    }
    for (const id of genoemd) {
      if (uitDepositie.size && !uitDepositie.has(id)) {
        meld(bestand, `bankruimte.${id}`,
          'is geen gebied uit depositie.json — de twee pagina\'s moeten dezelfde gebieden tonen');
      }
    }

    const SOMVELD = /^(totaal|som|sum|totaalruimte)$/i;
    for (const g of br.gebieden ?? []) {
      if (!g.banken?.length) {
        meld(bestand, `bankruimte.${g.id}`,
          'staat in de lijst mét ruimte maar heeft geen enkele bank — dan hoort '
          + 'hij in zonder_ruimte');
      }
      for (const b of g.banken ?? []) {
        if (!b.naam) meld(bestand, `bankruimte.${g.id}`, 'bank zonder naam');
        for (const soort of ['beschikbaar', 'gereserveerd']) {
          const v = b[soort];
          if (v == null) continue;
          for (const sleutel of Object.keys(v)) {
            if (SOMVELD.test(sleutel)) {
              meld(bestand, `bankruimte.${g.id}.${b.naam}.${soort}`,
                `draagt een somveld '${sleutel}' — mol per hectare per jaar is niet `
                + 'optelbaar over hexagonen; zie de kop van scripts/fetch_stikstof_ruimte.py');
            }
          }
          const waar = `bankruimte.${g.id}.${b.naam}.${soort}`;
          if (!(v.metRuimte <= v.hexagonen)) {
            meld(bestand, waar, `metRuimte (${v.metRuimte}) is groter dan hexagonen (${v.hexagonen})`);
          }
          if (!(v.mediaan <= v.p90 + 1e-9 && v.p90 <= v.maximum + 1e-9)) {
            meld(bestand, waar,
              `mediaan ${v.mediaan}, p90 ${v.p90} en maximum ${v.maximum} lopen niet op`);
          }
          // Alles op hele mollen is het teken dat de afronding is
          // teruggeslagen: 64% van de echte waarden ligt onder 1 mol, dus
          // dan zou de hele tabel nul worden.
          if (v.metRuimte > 0 && Number.isInteger(v.mediaan) && Number.isInteger(v.p90)
              && Number.isInteger(v.maximum) && v.maximum > 0 && v.mediaan === 0) {
            let_op(bestand, waar,
              'mediaan 0 met alleen gehele waarden — controleer of de verdeling nog '
              + 'op twee decimalen afrondt');
          }
        }
      }
    }
    if (!(br.gebieden ?? []).length && !(br.zonder_ruimte ?? []).length) {
      meld(bestand, 'bankruimte', 'bevat geen enkel gebied');
    }
  }
}

// ── Dichtheid: is de afgeleide reeks nog de deling die hij belooft? ───────
// De reeksen '<dier>_per_ha' worden niet opgehaald maar berekend uit twee
// andere reeksen in ditzelfde bestand. Daarmee zijn ze exact narekenbaar, en
// dat is een sterkere controle dan een plausibele band: elke drift tussen de
// teller, de noemer en het resultaat komt hier bovendrijven.
//
// De reden dat het géén grootvee-eenheden zijn, staat in de kop van
// scripts/fetch_stikstof_landbouw.py. Kort: een samengesteld dichtheidscijfer
// hangt aan een onzichtbare keuze welke diersoorten meetellen, en die keuze
// scheelt voor Barneveld een factor dertien.
{
  const bestand = 'landbouw.json';
  const d = lees(bestand);
  if (d) {
    const herkomst = d.metadata?.herkomst ?? {};
    const indicatoren = d.metadata?.indicatoren ?? {};
    for (const [sleutel, h] of Object.entries(herkomst)) {
      if (!h?.afgeleid) continue;
      const { teller, noemer } = h;
      if (!teller || !noemer) {
        meld(bestand, sleutel, 'afgeleide reeks noemt geen teller en noemer');
        continue;
      }
      if (!indicatoren[sleutel]) {
        meld(bestand, sleutel, 'afgeleide reeks zonder indicatorbeschrijving');
        continue;
      }
      // Een dichtheidscijfer zonder deze twee waarschuwingen wordt gelezen
      // als een norm. Dat is geen stijlkwestie: de grondgebondenheidsnormen
      // dragen dezelfde eenheid en een heel andere definitie.
      const letOp = indicatoren[sleutel].duiding?.let_op ?? '';
      if (!/mestnorm/i.test(letOp)) {
        meld(bestand, sleutel,
          'de duiding zegt niet meer dat dit geen mestnorm is — juist die '
          + 'verwarring maakt een dichtheidscijfer bestuurlijk riskant');
      }
      if (!/vestigingsadres|elders/i.test(letOp)) {
        meld(bestand, sleutel,
          'de duiding waarschuwt niet dat de noemer de grond is van bedrijven '
          + 'die hier staan ingeschreven, niet de grond van deze gemeente');
      }
      for (const [slug, g] of Object.entries(d.gebieden ?? {})) {
        const uit = g.tijdreeksen?.[sleutel] ?? {};
        const t = g.tijdreeksen?.[teller] ?? {};
        const n = g.tijdreeksen?.[noemer] ?? {};
        for (const [jaar, waarde] of Object.entries(uit)) {
          if (!(jaar in t) || !(jaar in n)) {
            meld(bestand, `${slug}.${sleutel}.${jaar}`,
              `afgeleid uit ${teller}÷${noemer}, maar een van beide reeksen heeft dat jaar niet`);
            continue;
          }
          if (!(n[jaar] > 0)) {
            meld(bestand, `${slug}.${sleutel}.${jaar}`,
              `noemer ${noemer} is ${n[jaar]} — dat hoort een gat te zijn, geen getal`);
            continue;
          }
          const verwacht = Math.round((t[jaar] / n[jaar]) * 100) / 100;
          if (Math.abs(verwacht - waarde) > 0.011) {
            meld(bestand, `${slug}.${sleutel}.${jaar}`,
              `${waarde} is niet ${teller}÷${noemer} (${t[jaar]}÷${n[jaar]} = ${verwacht})`);
          }
        }
      }
    }
  }
}

// ── Excretie: blijven de twee blokken uit elkaar? ─────────────────────────
// excretie.json zet bewust twee dingen naast elkaar die NIET met elkaar
// verrekend mogen worden: de uitscheiding die CBS per provincie publiceert, en
// het aandeel van een gemeente in de provinciale veestapel. Wie ze
// vermenigvuldigt krijgt een gemeentelijk kilogrammencijfer dat eruitziet als
// een meting en het niet is — onderzocht en afgewezen, zie de kop van
// scripts/fetch_stikstof_excretie.py.
//
// Die scheiding is een eigenschap van het bestand, dus hij hoort hier bewaakt.
// Een controle op alleen 'kloppen de getallen' zou een netjes uitgerekende
// gemeentelijke uitscheiding zonder morren doorlaten.
{
  const bestand = 'excretie.json';
  const d = lees(bestand);
  if (!d) {
    let_op(bestand, 'bestand',
      'ontbreekt — draai python3 scripts/fetch_stikstof_excretie.py');
  } else {
    if (d.schema !== 'excretie/1') {
      meld(bestand, 'schema', `onbekend schema '${d.schema}'`);
    }
    const m = d.metadata ?? {};
    for (const veld of ['bron', 'toelichting', 'let_op', 'gegenereerd_op']) {
      if (!m[veld]) meld(bestand, 'metadata', `veld '${veld}' ontbreekt`);
    }
    // De waarschuwing tegen vermenigvuldigen is de kern van dit bestand. Valt
    // hij weg, dan leest de volgende lezer twee blokken zonder te weten
    // waarom ze niet in elkaar geschoven mogen worden.
    if (m.let_op && !/vermenigvuldig/i.test(m.let_op)) {
      meld(bestand, 'metadata.let_op',
        'waarschuwt niet meer tegen het vermenigvuldigen van de twee blokken — '
        + 'dat is precies waar dit bestand voor bestaat');
    }
    for (const [naam, spec] of Object.entries(m.uitscheiding ?? {})) {
      controleerDuiding(bestand, `uitscheiding ${naam}`, spec.duiding);
      bronBestaat(bestand, `uitscheiding ${naam}`, spec.duiding?.bron);
      if (!spec.label || !spec.eenheid) {
        meld(bestand, `uitscheiding ${naam}`, 'label of eenheid ontbreekt');
      }
    }
    for (const [naam, spec] of Object.entries(m.aandeelreeksen ?? {})) {
      controleerDuiding(bestand, `aandeel ${naam}`, spec.duiding);
      bronBestaat(bestand, `aandeel ${naam}`, spec.duiding?.bron);
    }
    if (!Object.keys(m.uitscheiding ?? {}).length) {
      meld(bestand, 'metadata.uitscheiding', 'geen enkele uitscheidingsreeks beschreven');
    }

    // 1. De uitscheiding gaat over regio's die géén gemeente zijn. Duikt hier
    //    een gemeenteslug op, dan is er een gemeentelijk cijfer binnengeslopen.
    const regios = Object.keys(d.uitscheiding ?? {});
    for (const slug of regios) {
      if (!/^(provincie-|nederland$)/.test(slug)) {
        meld(bestand, `uitscheiding.${slug}`,
          'geen provincie of land — CBS publiceert deze uitscheiding niet per '
          + 'gemeente, dus een gemeentelijke reeks hier is afgeleid en hoort er niet');
      }
    }

    // 2. Andersom: een gemeente in het aandeel-blok mag alleen percentages
    //    dragen. Een reeks in ton of kg betekent dat iemand de twee blokken
    //    alsnog heeft vermenigvuldigd.
    //
    //    Dat wordt op de EENHEID getoetst en niet op de naam. Een naamfilter
    //    leek genoeg tot 'melkgeiten' erdoor viel omdat het de letters 'kg'
    //    bevat; los daarvan zou een omgerekende reeks 'melkvee_n' kunnen
    //    heten en er zo langs glippen. De eenheid liegt niet: wat geen
    //    percentage is, hoort hier niet.
    const declaratie = m.aandeelreeksen ?? {};
    for (const [naam, spec] of Object.entries(declaratie)) {
      if (spec.eenheid !== '% van de provincie') {
        meld(bestand, `metadata.aandeelreeksen.${naam}`,
          `eenheid is '${spec.eenheid}' en geen percentage — het aandeel-blok `
          + 'draagt uitsluitend verhoudingen, geen omgerekende hoeveelheden');
      }
    }
    for (const [slug, g] of Object.entries(d.aandeel ?? {})) {
      for (const reeks of Object.keys(g.reeksen ?? {})) {
        if (!declaratie[reeks]) {
          meld(bestand, `aandeel.${slug}.${reeks}`,
            'staat niet in metadata.aandeelreeksen — een reeks zonder declaratie '
            + 'draagt ook geen duiding en is dus niet te plaatsen');
        }
      }
      // 3. Een aandeel is een verhouding binnen één tabel: buiten 0–100 kan
      //    alleen als de gemeente aan de verkeerde provincie hangt.
      for (const [reeks, jaren] of Object.entries(g.reeksen ?? {})) {
        for (const [jaar, v] of Object.entries(jaren)) {
          if (typeof v !== 'number' || v < 0 || v > 100) {
            meld(bestand, `aandeel.${slug}.${reeks}.${jaar}`,
              `aandeel buiten 0–100 (${v}) — wijst op een gemeente onder de verkeerde provincie`);
          }
        }
      }
      if (g.provincie && !regios.includes(g.provincie)) {
        meld(bestand, `aandeel.${slug}`,
          `verwijst naar provincie '${g.provincie}' die niet in het uitscheidingsblok staat`);
      }
    }

    // 4. Interne samenhang van de uitscheiding zelf. CBS rondt op tientallen
    //    tonnen af, dus de marge is ruim; het gaat om een omgevallen reeks,
    //    niet om de laatste kilo.
    const MARGE = 0.02;
    for (const [slug, cats] of Object.entries(d.uitscheiding ?? {})) {
      const jaren = new Set(Object.values(cats).flatMap(
        (s) => Object.keys(s.stikstof ?? {})));
      for (const jaar of jaren) {
        const n = (cat) => cats[cat]?.stikstof?.[jaar];
        const totaal = n('totaal');
        if (typeof totaal !== 'number') continue;
        for (const cat of Object.keys(cats)) {
          const v = n(cat);
          if (cat !== 'totaal' && typeof v === 'number' && v > totaal * (1 + MARGE)) {
            meld(bestand, `uitscheiding.${slug}.${cat}.${jaar}`,
              `${v} ton N is meer dan de totale veestapel (${totaal})`);
          }
        }
        const rund = n('rundvee');
        const deel = (n('melkkoeien') ?? 0) + (n('jongvee') ?? 0);
        if (typeof rund === 'number' && deel > rund * (1 + MARGE)) {
          meld(bestand, `uitscheiding.${slug}.rundvee.${jaar}`,
            `melkkoeien plus jongvee (${deel}) is meer dan al het rundvee (${rund})`);
        }
        // Stal plus wei hoort de totale uitscheiding te zijn. Wijkt dat af,
        // dan is er een kolom verschoven.
        const st = cats.totaal?.stikstof_stal?.[jaar];
        const wei = cats.totaal?.stikstof_wei?.[jaar];
        if (typeof st === 'number' && typeof wei === 'number'
            && Math.abs(st + wei - totaal) > Math.max(totaal * MARGE, 20)) {
          meld(bestand, `uitscheiding.${slug}.totaal.${jaar}`,
            `stal (${st}) plus wei (${wei}) is niet de totale stikstofuitscheiding (${totaal})`);
        }
      }
    }

    // 5. Herkomst: welke tabellen, en is de provinciekoppeling bevestigd?
    const h = m.herkomst ?? {};
    if (!h.uitscheiding_tabel || !h.aandeel_tabel) {
      meld(bestand, 'metadata.herkomst', 'noemt niet uit welke CBS-tabellen de twee blokken komen');
    }
    if (!h.provincie_indeling_volgens) {
      let_op(bestand, 'metadata.herkomst',
        'de koppeling gemeente→provincie is niet tegen een CBS-gebiedentabel bevestigd '
        + '(alleen bij een --offline draai te verwachten)');
    }
    if (Array.isArray(h.gemeenten_in_mesttabel) && h.gemeenten_in_mesttabel.length) {
      let_op(bestand, 'metadata.herkomst',
        `${h.uitscheiding_tabel} bevat inmiddels gemeentecodes — CBS publiceert de `
        + 'uitscheiding mogelijk per gemeente; dan kan het aandeel-blok vervallen '
        + 'ten gunste van de echte reeks');
    }
  }
}

// ── Veroudering ───────────────────────────────────────────────────────────
// De AERIUS-reeks groeit alleen als de pijplijn bij elke nieuwe Monitorronde
// draait; de KRW-oordelen verversen per rapportagejaar. Zonder signaal wordt
// "even blijven staan" ongemerkt twee jaargangen achterstand.
for (const bestand of ['depositie.json', 'landbouw.json', 'waterbodem.json',
                       'ontwikkelruimte.json', 'excretie.json']) {
  const d = lees(bestand);
  const op = d?.metadata?.gegenereerd_op;
  if (!op || Number.isNaN(Date.parse(op))) continue;
  const dagen = Math.floor((Date.now() - Date.parse(op)) / 86_400_000);
  if (dagen > 366) {
    let_op(bestand, 'metadata', `voor het laatst gegenereerd op ${op} (${dagen} dagen geleden) `
      + '— draai de pijplijn opnieuw; er is vrijwel zeker een nieuwe jaargang van de bron');
  }
}

// ── Geen fictieve data in de bestanden die de server serveert ─────────────
// De clone is de webroot, dus deze bestanden gaan mee in git en komen zo op
// het dashboard terecht. Een --offline draai vult ze met verzonnen cijfers en
// zet dat in metadata.bron; dát is de grens, niet het bestand zelf negeren.
for (const bestand of ['depositie.json', 'landbouw.json', 'waterbodem.json',
                       'ontwikkelruimte.json']) {
  const d = lees(bestand);
  if (d && /fictie/i.test(d.metadata?.bron ?? '')) {
    meld(bestand, 'metadata', "bron zegt FICTIEVE TESTDATA — dit is een --offline draai. "
      + 'Draai de pijplijn tegen de echte bron voordat je commit; de server serveert dit bestand.');
  }
}

// ── Referentiedata Vogel- en Habitatrichtlijn ─────────────────────────────
// Met de hand bijgehouden, dus juist hier kan iets stil verlopen: een gebied
// dat bijkomt in de pijplijn krijgt niet vanzelf een referentiedatum, en dan
// verdwijnt die KPI zonder dat iemand het merkt.
const referentie = lees('referentie.json');
if (referentie) {
  const REGIMES = ['VR', 'HR', 'VR+HR'];
  for (const veld of ['bron', 'url', 'let_op', 'waarvoor']) {
    if (!referentie.metadata?.[veld]) meld('referentie.json', 'metadata', `'${veld}' ontbreekt`);
  }
  // Het voorbehoud is geen opsmuk: de bron zegt zelf dat de tabel informerend
  // is en dat de aanwijsbesluiten leidend blijven. Verdwijnt die zin, dan
  // staat er een juridisch ogende datum zonder disclaimer.
  if (referentie.metadata?.let_op && !/geen offici/i.test(referentie.metadata.let_op)) {
    meld('referentie.json', 'metadata',
      "'let_op' noemt niet meer dat de tabel geen officiële status heeft");
  }
  const namen = new Set();
  for (const g of referentie.gebieden ?? []) {
    const waar = g.naam ?? '(zonder naam)';
    if (!g.naam) meld('referentie.json', waar, 'gebied zonder naam');
    else if (namen.has(g.naam)) meld('referentie.json', waar, 'gebied komt dubbel voor');
    else namen.add(g.naam);
    if (!REGIMES.includes(g.regime)) {
      meld('referentie.json', waar, `regime '${g.regime}' is niet VR, HR of VR+HR`);
    }
    // Een HR-gebied hoort geen VR-datum te hebben en andersom: dan is de
    // kolom verschoven, en dat zie je aan de datum zelf niet.
    if (g.regime === 'HR' && g.datum_vr) {
      meld('referentie.json', waar, 'HR-gebied met een Vogelrichtlijndatum');
    }
    if (g.regime === 'VR' && g.datum_hr) {
      meld('referentie.json', waar, 'VR-gebied met een Habitatrichtlijndatum');
    }
    for (const veld of ['datum_vr', 'datum_hr']) {
      const d = g[veld];
      if (d === null || d === undefined) continue;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d) || Number.isNaN(Date.parse(d))) {
        meld('referentie.json', waar, `'${veld}' is geen datum in de vorm jjjj-mm-dd (${d})`);
      } else if (new Date(d) > new Date()) {
        meld('referentie.json', waar, `'${veld}' ligt in de toekomst (${d})`);
      }
    }
    if (!g.datum_vr && !g.datum_hr && !g.let_op) {
      meld('referentie.json', waar, 'geen enkele datum en geen toelichting waarom niet');
    }
  }
  // Gebieden uit de pijplijn zonder referentiedatum: die verliezen stilzwijgend
  // een KPI op de depositiepagina.
  const dep = lees('depositie.json');
  const zonder = (dep?.gebieden ?? [])
    .map((g) => g.naam)
    .filter((n) => n && ![...namen].some((m) => m.toLowerCase() === n.toLowerCase()));
  if (zonder.length) {
    meld('referentie.json', '(dekking)',
      `geen referentiedatum voor: ${zonder.join(', ')} — vul referentie.json aan `
      + 'uit het overzicht op natura2000.nl');
  }
}

// ── Ontwikkelruimte ───────────────────────────────────────────────────────
const ruimte = lees('ontwikkelruimte.json');
if (ruimte) {
  for (const b of ruimte.banken ?? []) {
    if (!b.naam) meld('ontwikkelruimte.json', '(bank)', 'bank zonder naam');
    if (!b.peildatum) meld('ontwikkelruimte.json', b.naam, 'bank zonder peildatum');
    bronBestaat('ontwikkelruimte.json', `bank ${b.naam}`, b.bron);
    // Stikstofruimte staat per hectare en is niet optelbaar; er hoort dus een
    // verdeling te staan en geen totaal. Een teruggekeerd totaalveld is een
    // regressie die je aan het getal niet ziet.
    for (const oud of ['beschikbaar_mol', 'gereserveerd_mol', 'totaal']) {
      if (b[oud] !== undefined) {
        meld('ontwikkelruimte.json', b.naam,
          `veld '${oud}': stikstofruimte is een hoeveelheid per hectare en mag niet als totaal worden getoond`);
      }
    }
    for (const soort of ['beschikbaar', 'gereserveerd']) {
      const v = b[soort];
      if (v === undefined || v === null) continue;
      for (const veld of ['hexagonen', 'metRuimte', 'mediaan', 'maximum']) {
        if (typeof v[veld] !== 'number') meld('ontwikkelruimte.json', `${b.naam} ${soort}`, `'${veld}' is geen getal`);
      }
      if (v.metRuimte > v.hexagonen) {
        meld('ontwikkelruimte.json', `${b.naam} ${soort}`,
          `metRuimte (${v.metRuimte}) is groter dan hexagonen (${v.hexagonen})`);
      }
      if (v.mediaan > v.maximum) {
        meld('ontwikkelruimte.json', `${b.naam} ${soort}`,
          `mediaan (${v.mediaan}) is groter dan maximum (${v.maximum})`);
      }
    }
  }
  for (const [sleutel, c] of Object.entries(ruimte.pasmelders ?? {})) {
    controleerDuiding('ontwikkelruimte.json', `pasmelders ${sleutel}`, c.duiding);
  }
  const kr = ruimte.kdw_ruimte;
  if (kr) {
    controleerDuiding('ontwikkelruimte.json', 'kdw_ruimte', kr.duiding);
    if (!kr.scenario) {
      // Zonder scenario is een doorgerekend jaar niet te plaatsen: twee
      // scenario's zijn twee aannames over beleid.
      meld('ontwikkelruimte.json', 'kdw_ruimte', 'geen scenario vermeld bij een doorgerekend jaar');
    }
    const jaren = kr.jaren ?? [];
    if (!jaren.length) meld('ontwikkelruimte.json', 'kdw_ruimte', 'geen jaren');
    const gezien = new Set();
    const alle = [];
    for (const j of jaren) {
      if (typeof j.jaar !== 'number') meld('ontwikkelruimte.json', 'kdw_ruimte', 'jaar is geen getal');
      // Twee blokken voor hetzelfde jaar: dan toont de jaarkiezer er één en
      // verdwijnt de ander stilzwijgend.
      else if (gezien.has(j.jaar)) meld('ontwikkelruimte.json', 'kdw_ruimte', `jaar ${j.jaar} komt dubbel voor`);
      else gezien.add(j.jaar);
      if (!(j.gebieden ?? []).length) {
        meld('ontwikkelruimte.json', `kdw_ruimte ${j.jaar}`, 'jaar zonder gebieden');
      }
      alle.push(...(j.gebieden ?? []));
    }
    for (const g of alle) {
      const waar = `kdw_ruimte ${g.jaar ?? '?'} ${g.gebied ?? '(zonder naam)'}`;
      const a = g.aandeel_geen_overschrijding;
      if (!(typeof a === 'number' && a >= 0 && a <= 1)) {
        meld('ontwikkelruimte.json', waar, `aandeel buiten 0–1 (${a}) — fractie verwacht, geen procent`);
      }
      if (typeof g.mediane_marge !== 'number' || g.mediane_marge < 0) {
        meld('ontwikkelruimte.json', waar, `mediane marge is geen positief getal (${g.mediane_marge})`);
      }
      // Het oude veld leidde zijn aandeel af uit distance_to_kdw, en dat
      // sprak de classificatie van de bron systematisch tegen. Duikt de naam
      // weer op, dan is dat een regressie die je aan het getal niet ziet.
      if (g.aandeel_onder_kdw !== undefined) {
        meld('ontwikkelruimte.json', waar,
          "veld 'aandeel_onder_kdw': dit aandeel komt uit de classificatie van de bron "
          + "(aandeel_geen_overschrijding), niet uit distance_to_kdw");
      }
      // De klassen verdelen hetzelfde areaal; tellen ze niet op tot 1, dan
      // mist er een klasse en klopt het beeld op de pagina niet.
      const som = Object.values(g.klassen ?? {}).reduce((n, v) => n + (typeof v === 'number' ? v : 0), 0);
      if (Object.keys(g.klassen ?? {}).length && Math.abs(som - 1) > 0.02) {
        meld('ontwikkelruimte.json', waar, `de KDW-klassen tellen op tot ${som.toFixed(3)} in plaats van 1`);
      }
      // Definitietoets, geen uitspraak over de bron: het aandeel ís de som van
      // de klassen die op 'geen overschrijding' matchen. Lopen die uiteen, dan
      // is er onderweg iets anders geteld dan getoond.
      const geen = Object.entries(g.klassen ?? {})
        .filter(([k]) => /geen overschrijding/i.test(k))
        .reduce((n, [, v]) => n + v, 0);
      if (Object.keys(g.klassen ?? {}).length && typeof a === 'number' && Math.abs(geen - a) > 0.005) {
        meld('ontwikkelruimte.json', waar,
          `aandeel (${a}) is niet de som van de klassen 'geen overschrijding' (${geen})`);
      }
      // Het verschil met de afleiding uit distance_to_kdw is een vastgelegd
      // feit en geen fout — zolang het maar klopt en niet stilletjes wegvalt.
      const c = g.controle;
      if (c !== undefined) {
        const u = c.aandeel_uit_marge;
        if (!(typeof u === 'number' && u >= 0 && u <= 1)) {
          meld('ontwikkelruimte.json', waar, `controle.aandeel_uit_marge buiten 0–1 (${u})`);
        } else if (typeof a === 'number' && Math.abs((u - a) - c.verschil) > 0.005) {
          meld('ontwikkelruimte.json', waar,
            `controle.verschil (${c.verschil}) is niet aandeel_uit_marge min aandeel (${(u - a).toFixed(4)})`);
        }
      }
    }
  }
}

// ── Per gemeente: percelen, UPLG, natuur en kansgebieden ──────────────────
// Sinds 28-11-2026 maakt de keten (fetch_landbouw_percelen.py →
// fetch_uplg_kaarten.py → fetch_natuurdoelen.py → analyseer_kansgebieden.py)
// bestanden voor elke gemeente uit het register, met buren uit de
// Kadaster-grenzen. Drie dingen kunnen daarbij stil misgaan, en die vangen we
// hier:
//   1. een gemeente krijgt de sectie (capability 'landelijk_gebied') zonder
//      dat haar bestanden er zijn: dan opent ze pagina's die leeg blijven of,
//      erger, nooit de bedoelde gegevens tonen;
//   2. een bestand staat onder een slug maar gaat over een andere gemeente
//      (metadata.gemeente): dan ziet gemeente X de kaart van Y;
//   3. een kansgebiedenanalyse wijst buren aan zonder percelenbestand, of zegt
//      'UPLG gekarteerd' voor een buur buiten Utrecht — dan leest 'geen opgave'
//      waar 'niet gekarteerd' bedoeld is.
const registerNaam = new Map(registerGemeenten.map((g) => [g.slug, g.naam]));
const slugVan = (naam) => String(naam ?? '').split('(')[0].trim().toLowerCase()
  .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
const PER_GEMEENTE = ['uplg', 'natuur', 'kansgebieden'];
const MAPPEN_SECTIE = ['percelen', 'uplg', 'natuur', 'kansgebieden'];

// UPLG, natuur en kansgebieden zijn per dashboardgemeente samengesteld: een
// bestand voor een gemeente buiten het register hoort er niet.
for (const map of PER_GEMEENTE) {
  if (!existsSync(`${DIR}${map}/`)) continue;
  for (const f of readdirSync(`${DIR}${map}/`)) {
    const slug = f.split('.')[0];
    const bestand = `${map}/${f}`;
    if (registerSlugs.size && !registerSlugs.has(slug)) meld(bestand, 'naam', `'${slug}' is geen gemeente uit het register`);
    const ander = f.endsWith('.json') ? (f.replace(/\.json$/, '.geojson')) : f.replace(/\.geojson$/, '.json');
    if (!existsSync(`${DIR}${map}/${ander}`)) meld(bestand, 'paar', `${map}/${ander} ontbreekt; de pagina laadt ze samen`);
    if (!f.endsWith('.json')) continue;
    const d = lees(bestand);
    if (d && registerNaam.has(slug) && d.metadata?.gemeente !== registerNaam.get(slug)) {
      meld(bestand, 'metadata', `metadata.gemeente is '${d.metadata?.gemeente}', verwacht '${registerNaam.get(slug)}'`);
    }
  }
}

// Percelen: ook voor buren, dus geen registercheck, wel: de naam in het
// bestand hoort bij de slug, en de totalen kloppen met de kaartlaag.
if (existsSync(percelenDir)) {
  for (const f of readdirSync(percelenDir).filter((x) => x.endsWith('.json'))) {
    const slug = f.replace(/\.json$/, '');
    const bestand = `percelen/${f}`;
    const d = lees(bestand);
    if (!d) continue;
    if (slugVan(d.metadata?.gemeente) !== slug) {
      meld(bestand, 'metadata', `metadata.gemeente '${d.metadata?.gemeente}' hoort niet bij de slug '${slug}'`);
    }
    // Gemeentecode en provincie komen uit de Kadaster-keten (sinds 28-11-2026).
    // Een bestand zonder die twee is uit de oude vaste burenlijst blijven
    // staan: zo rekende Woudenberg tot 29-11-2026 met drie buren in plaats
    // van zes. fetch_landbouw_percelen.py haalt zo'n bestand nu vanzelf opnieuw.
    for (const veld of ['gemeentecode', 'provincie']) {
      if (!d.metadata?.[veld]) {
        meld(bestand, `metadata.${veld}`, `ontbreekt: bestand van vóór de Kadaster-keten, draai scripts/fetch_landbouw_percelen.py opnieuw`);
      }
    }
    if (!existsSync(`${percelenDir}${slug}.geojson`)) meld(bestand, 'paar', `percelen/${slug}.geojson ontbreekt`);
    const som = (d.categorieen ?? []).reduce((n, c) => n + (c.ha ?? 0), 0);
    if (typeof d.totaal_ha !== 'number' || d.totaal_ha <= 0) meld(bestand, 'totaal_ha', 'geen positieve oppervlakte');
    else if (Math.abs(som - d.totaal_ha) > 1) meld(bestand, 'categorieen', `som ${som.toFixed(1)} ha wijkt af van totaal_ha ${d.totaal_ha}`);
    if (typeof d.percelen === 'number' && typeof d.percelen_op_kaart === 'number' && d.percelen_op_kaart > d.percelen) {
      meld(bestand, 'percelen', 'meer percelen op de kaart dan in totaal');
    }
  }
}

// De buren uit de analyse: elk heeft een percelenbestand, en de vlag 'uplg'
// klopt met de provincie in dat bestand (die er sinds 29-11-2026 altijd
// staat; een bestand zonder provincie is hierboven al gemeld).
if (existsSync(`${DIR}kansgebieden/`)) {
  for (const f of readdirSync(`${DIR}kansgebieden/`).filter((x) => x.endsWith('.json'))) {
    const slug = f.replace(/\.json$/, '');
    const bestand = `kansgebieden/${f}`;
    const d = lees(bestand);
    if (!d) continue;
    const regio = Array.isArray(d.regio) ? d.regio : [];
    if (regio[0]?.slug !== slug) meld(bestand, 'regio', `de eerste in 'regio' hoort de gemeente zelf te zijn (${slug})`);
    // 'uplg' betekent: de programmakaarten van de provincie van de gemeente
    // zelf gelden hier (Utrecht: UPLG, Zuid-Holland: ZH-PLG). Een buur in een
    // andere provincie is 'niet gekarteerd'.
    const eigenProv = lees(`percelen/${slug}.json`)?.metadata?.provincie;
    for (const g of regio) {
      const p = lees(`percelen/${g.slug}.json`);
      if (!p) { meld(bestand, `regio ${g.slug}`, `percelen/${g.slug}.json ontbreekt`); continue; }
      const prov = p.metadata?.provincie;
      if (prov && eigenProv && (prov === eigenProv) !== !!g.uplg) {
        meld(bestand, `regio ${g.slug}`, `uplg=${g.uplg} maar de gemeente ligt in ${prov} en ${slug} in ${eigenProv}`);
      }
    }
  }
}

// 'omgeving' bij een Natura 2000-gebied (depositie.json, ontwikkelruimte.json)
// bepaalt welke gemeente het gebied ziet. Een slug die niet in het register
// staat, of een gebied in ontwikkelruimte.json met een andere omgeving dan in
// depositie.json, laat een gemeente gebieden van een ander zien — of niets.
{
  const dep = lees('depositie.json');
  const perId = new Map((dep?.gebieden ?? []).map((g) => [g.id, g]));
  for (const g of dep?.gebieden ?? []) {
    for (const s of g.omgeving ?? []) {
      if (registerSlugs.size && !registerSlugs.has(s)) meld('depositie.json', `${g.id}.omgeving`, `'${s}' is geen gemeente uit het register`);
    }
  }
  const ow = lees('ontwikkelruimte.json');
  const rijen = [
    ...(ow?.bankruimte?.gebieden ?? []), ...(ow?.bankruimte?.zonder_ruimte ?? []),
  ];
  for (const r of rijen) {
    const g = perId.get(r.id);
    if (g?.omgeving && JSON.stringify(r.omgeving ?? null) !== JSON.stringify(g.omgeving)) {
      meld('ontwikkelruimte.json', `bankruimte.${r.id}.omgeving`, 'wijkt af van depositie.json');
    }
  }
}

// De capability en de bestanden horen samen: aan = alle bestanden er.
for (const g of registerGemeenten) {
  const manPad = fileURLToPath(new URL(`../data/gemeenten/${g.slug}/manifest.json`, import.meta.url));
  if (!existsSync(manPad)) continue;
  let caps = [];
  try { caps = JSON.parse(readFileSync(manPad, 'utf8')).capabilities ?? []; }
  catch { meld(`gemeenten/${g.slug}/manifest.json`, 'bestand', 'geen geldige JSON'); continue; }
  if (!caps.includes('landelijk_gebied')) continue;
  for (const map of MAPPEN_SECTIE) {
    for (const ext of ['json', 'geojson']) {
      if (!existsSync(`${DIR}${map}/${g.slug}.${ext}`)) {
        meld(`gemeenten/${g.slug}/manifest.json`, 'landelijk_gebied',
          `capability staat aan maar ${map}/${g.slug}.${ext} ontbreekt`);
      }
    }
  }
}

// ── Rapport ───────────────────────────────────────────────────────────────
export { bevindingen };

// Alleen rapporteren als het bestand rechtstreeks is aangeroepen, niet als de
// toets hem importeert.
if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split('/').pop())) {
  if (!bevindingen.length) {
    console.log('Stikstofdata: geen bevindingen.');
  } else {
    console.log(`Stikstofdata: ${bevindingen.length} bevinding(en)\n`);
    for (const b of bevindingen) console.log(`  ${b.bestand} · ${b.waar}: ${b.detail}`);
    process.exitCode = 1;
  }
  if (aandachtspunten.length) {
    console.log(`\nAandachtspunten (geen fout, wel iets om te weten):`);
    for (const a of aandachtspunten) console.log(`  ${a.bestand} · ${a.waar}: ${a.detail}`);
  }
}
