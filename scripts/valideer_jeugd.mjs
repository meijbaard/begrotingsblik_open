// Controles over de databestanden van de sectie Jeugd.
// Dezelfde opzet als valideer_opvang.mjs: een cijfer zonder verantwoording,
// met een dode bronverwijzing of met een onmogelijke verhouding verschijnt
// hier voordat een bestuurder het in een advies overneemt.
//
//   node scripts/valideer_jeugd.mjs            → rapport van alle bevindingen
//   node --test scripts/valideer_jeugd.test.mjs → faalt op elke bevinding
//
// De bron is CBS-opendata met een vast schema, dus de pijplijn
// (scripts/fetch_jeugd_cbs.py) controleert de kolommen al bij het ophalen.
// Wat hier nog nagerekend wordt, zijn de dingen die een leesfout of een
// verkeerde koppeling verraden zonder dat een kolom ontbreekt:
//
//   - een deel dat groter is dan het geheel (verblijf > jeugdhulp in natura);
//   - een aantal dat niet op vijf eindigt terwijl het CBS op vijftallen afrondt;
//   - een gemeente die nergens in een jeugdzorgregio valt, waardoor de
//     vergelijking op de pagina stil leeg blijft;
//   - perioden die niet bij de periodelijst horen.
//
// En één inhoudelijke regel: elk bestand moet in metadata.let_op zeggen dat
// verschillen tussen gemeenten deels uit de organisatie komen, en dat vormen
// niet opgeteld worden. Zonder die zin leest een benchmark als een oordeel.
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const DIR = fileURLToPath(new URL('../data/jeugd/', import.meta.url));

const bevindingen = [];
const meld = (bestand, waar, detail) => bevindingen.push({ bestand, waar, detail });
// Aandachtspunten falen niet: ze horen bij data die klopte toen hij werd
// opgehaald maar aandacht verdient (verouderd, of uit een fixture).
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

const VANDAAG = new Date();
const dagenSinds = (iso) => Math.floor((VANDAAG - new Date(iso)) / 86400000);

// ── Bronregister ──────────────────────────────────────────────────────────
const WIJZEN = new Set(['wfs', 'odata', 'download', 'handmatig']);
const bronnenBestand = lees('bronnen.json');
const bronSleutels = new Set();
if (!bronnenBestand) {
  meld('bronnen.json', 'bestand',
    'ontbreekt — zonder bronregister is geen enkele bronverwijzing te controleren');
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
    if (b.wijze && !WIJZEN.has(b.wijze)) {
      meld('bronnen.json', b.sleutel, `onbekende wijze '${b.wijze}'`);
    }
  }
}

const bronBestaat = (bestand, waar, sleutel) => {
  if (!sleutel) meld(bestand, waar, 'geen bronverwijzing');
  else if (bronSleutels.size && !bronSleutels.has(sleutel)) {
    meld(bestand, waar, `verwijst naar onbekende bron '${sleutel}'`);
  }
};

const controleerVelden = (bestand, data, verwacht) => {
  const velden = data?.metadata?.velden;
  if (!velden) { meld(bestand, 'metadata.velden', 'ontbreekt'); return; }
  for (const [sleutel, v] of Object.entries(velden)) {
    if (!v.label) meld(bestand, `velden.${sleutel}`, "veld 'label' ontbreekt");
    const d = v.duiding;
    if (!d) { meld(bestand, `velden.${sleutel}`, 'cijfer zonder duiding'); continue; }
    for (const veld of ['wat', 'hoe', 'peildatum', 'bron', 'eenheid']) {
      if (!d[veld]) meld(bestand, `velden.${sleutel}`, `duiding mist '${veld}'`);
    }
    bronBestaat(bestand, `velden.${sleutel} → duiding`, d.bron);
  }
  for (const sleutel of verwacht) {
    if (!velden[sleutel]) {
      meld(bestand, `velden.${sleutel}`, 'kolom die op een pagina staat, maar hier niet beschreven is');
    }
  }
};

// ── Begrippen ─────────────────────────────────────────────────────────────
const KERNBEGRIPPEN = ['jeugdzorg', 'jeugdhulp', 'in_natura', 'pgb', 'verblijf', 'wijkteam',
  'jeugdbescherming', 'jeugdreclassering', 'traject', 'verwijzer', 'woonplaatsbeginsel',
  'jeugdzorgregio', 'grootteklasse', 'voorlopig', 'afronding'];
const begrippen = lees('begrippen.json');
if (!begrippen) {
  meld('begrippen.json', 'bestand', 'ontbreekt — de pagina\'s verwijzen ernaar');
} else {
  const lijst = begrippen.begrippen ?? {};
  for (const [sleutel, b] of Object.entries(lijst)) {
    if (!b.term) meld('begrippen.json', sleutel, "veld 'term' ontbreekt");
    if (!b.uitleg) meld('begrippen.json', sleutel, "veld 'uitleg' ontbreekt");
    if (b.bron) bronBestaat('begrippen.json', sleutel, b.bron);
  }
  for (const sleutel of KERNBEGRIPPEN) {
    if (!lijst[sleutel]) let_op('begrippen.json', sleutel, 'kernbegrip van deze sectie ontbreekt in de lijst');
  }
}

// ── Regio's: de spil van elke vergelijking ────────────────────────────────
const regios = lees('regios.json');
const GROOTTEKLASSEN = new Set(['A007397', 'A007398', 'A007399', 'A007402', 'A007403', 'A007404']);
if (!regios) {
  meld('regios.json', 'bestand', 'ontbreekt — zonder regio\'s heeft geen pagina een vergelijking');
} else {
  for (const [code, g] of Object.entries(regios.gemeenten ?? {})) {
    if (!/^GM\d{4}$/.test(code)) meld('regios.json', code, 'geen gemeentecode');
    if (!regios.jeugdregios?.[g.jeugdregio]) {
      meld('regios.json', code, `jeugdzorgregio '${g.jeugdregio}' staat niet in jeugdregios`);
    } else if (!regios.jeugdregios[g.jeugdregio].leden.includes(g.naam)) {
      meld('regios.json', code, `${g.naam} staat niet bij de leden van ${g.jeugdregio}`);
    }
    if (g.grootteklasse && !GROOTTEKLASSEN.has(g.grootteklasse)) {
      meld('regios.json', code, `onbekende grootteklasse '${g.grootteklasse}'`);
    }
    const k = regios.grootteklassen?.[g.grootteklasse];
    if (k && g.inwoners != null && (g.inwoners < k.van || (k.tot != null && g.inwoners >= k.tot))) {
      meld('regios.json', code, `${g.inwoners} inwoners past niet in ${k.naam}`);
    }
  }
}

// ── De vier CBS-bestanden ─────────────────────────────────────────────────
const LETOP = /organis/i;
const NIET_OPTELLEN = /optellen|opgeteld/i;

const controleerMetadata = (bestand, d) => {
  const m = d.metadata ?? {};
  if (!LETOP.test(m.let_op ?? '')) {
    meld(bestand, 'metadata.let_op', 'zegt niet dat verschillen deels uit de organisatie van de '
      + 'jeugdzorg komen; zonder die zin leest een vergelijking als een oordeel');
  }
  if (!NIET_OPTELLEN.test(m.let_op ?? '')) {
    meld(bestand, 'metadata.let_op', 'zegt niet dat vormen niet bij elkaar opgeteld worden');
  }
  if (m.afronding !== 5) meld(bestand, 'metadata.afronding', 'hoort 5 te zijn (CBS rondt af op vijftallen)');
  const perioden = m.perioden ?? [];
  if (!perioden.length) meld(bestand, 'metadata.perioden', 'ontbreekt');
  const codes = perioden.map((p) => p.code);
  const gesorteerd = [...codes].sort();
  if (codes.join() !== gesorteerd.join()) meld(bestand, 'metadata.perioden', 'niet oplopend');
  for (const p of perioden) {
    if (!['definitief', 'nader_voorlopig', 'voorlopig'].includes(p.status)) {
      meld(bestand, `metadata.perioden.${p.code}`, `onbekende status '${p.status}'`);
    }
  }
  const herkomst = String(m.herkomst ?? '');
  if (/fixture/i.test(herkomst)) {
    let_op(bestand, 'metadata.herkomst', 'komt uit de fixtures en niet uit de echte publicatie; '
      + 'draai python3 scripts/fetch_jeugd_cbs.py');
  }
  if (m.gegenereerd_op && dagenSinds(m.gegenereerd_op) > 200) {
    let_op(bestand, 'metadata.gegenereerd_op', `${dagenSinds(m.gegenereerd_op)} dagen oud; het CBS `
      + 'publiceert elk halfjaar nieuwe cijfers');
  }
  return new Set(codes);
};

const isVijftal = (v) => v == null || (Number.isInteger(v) && v % 5 === 0);
const isPct = (v) => v == null || (typeof v === 'number' && v >= 0 && v <= 100);

const controleerGebieden = (bestand, d, perioden, perCel) => {
  const gebieden = d.gebieden ?? {};
  if (!Object.keys(gebieden).length) { meld(bestand, 'gebieden', 'leeg'); return; }
  if (!gebieden.NL01) meld(bestand, 'gebieden.NL01', 'Nederland ontbreekt; elke pagina vergelijkt ermee');
  for (const code of Object.keys(regios?.gemeenten ?? {})) {
    if (!gebieden[code]) meld(bestand, `gebieden.${code}`, 'gemeente uit regios.json zonder cijfers');
  }
  for (const code of Object.keys(regios?.jeugdregios ?? {})) {
    if (!gebieden[code]) meld(bestand, `gebieden.${code}`, 'jeugdzorgregio zonder cijfers');
  }
  for (const [code, g] of Object.entries(gebieden)) {
    if (!g.naam) meld(bestand, code, 'gebied zonder naam');
    for (const [periode, cel] of Object.entries(g.reeks ?? {})) {
      if (!perioden.has(periode)) meld(bestand, `${code}.${periode}`, 'periode staat niet in metadata.perioden');
      perCel(`${code}.${periode}`, cel);
    }
  }
};

// gebruik.json — aantallen op vijftallen, percentages 0–100, deel ≤ geheel
const gebruik = lees('gebruik.json');
if (!gebruik) meld('gebruik.json', 'bestand', 'ontbreekt');
else {
  const per = controleerMetadata('gebruik.json', gebruik);
  controleerVelden('gebruik.json', gebruik, ['n', 'pct', 'trajecten']);
  const vormen = gebruik.metadata?.vormen ?? {};
  controleerGebieden('gebruik.json', gebruik, per, (waar, cel) => {
    for (const [vorm, c] of Object.entries(cel)) {
      if (!vormen[vorm]) { meld('gebruik.json', `${waar}.${vorm}`, 'onbekende vorm'); continue; }
      if (!isVijftal(c.n)) meld('gebruik.json', `${waar}.${vorm}.n`, `${c.n} is geen vijftal`);
      if (!isVijftal(c.trajecten)) meld('gebruik.json', `${waar}.${vorm}.trajecten`, `${c.trajecten} is geen vijftal`);
      if (!isPct(c.pct)) meld('gebruik.json', `${waar}.${vorm}.pct`, `${c.pct}% kan niet`);
      const geheel = vormen[vorm].deel_van;
      if (geheel && c.n != null && cel[geheel]?.n != null && c.n > cel[geheel].n) {
        meld('gebruik.json', `${waar}.${vorm}`, `${c.n} jongeren is meer dan de ${cel[geheel].n} van ${geheel}`);
      }
    }
  });
}

// indicatoren.json — percentages
const indicatoren = lees('indicatoren.json');
if (!indicatoren) meld('indicatoren.json', 'bestand', 'ontbreekt');
else {
  const per = controleerMetadata('indicatoren.json', indicatoren);
  controleerVelden('indicatoren.json', indicatoren,
    ['jeugdhulp_natura', 'verblijf_aandeel', 'jeugdbescherming', 'jb_met_verblijf', 'jeugdreclassering']);
  controleerGebieden('indicatoren.json', indicatoren, per, (waar, cel) => {
    for (const [s, v] of Object.entries(cel)) {
      if (!isPct(v)) meld('indicatoren.json', `${waar}.${s}`, `${v}% kan niet`);
    }
  });
  for (const k of GROOTTEKLASSEN) {
    if (!indicatoren.gebieden?.[k]) meld('indicatoren.json', `gebieden.${k}`, 'grootteklasse ontbreekt');
  }
}

// trajecten.json — vijftallen; begonnen en beëindigd ≤ totaal; verwijzers ≤ totaal
const trajecten = lees('trajecten.json');
if (!trajecten) meld('trajecten.json', 'bestand', 'ontbreekt');
else {
  const per = controleerMetadata('trajecten.json', trajecten);
  controleerVelden('trajecten.json', trajecten, ['verwijzer', 'duur', 'reden']);
  controleerGebieden('trajecten.json', trajecten, per, (waar, cel) => {
    const t = cel.totaal ?? {};
    for (const [s, v] of Object.entries(t)) {
      if (s !== 'gemiddelde_duur' && !isVijftal(v)) meld('trajecten.json', `${waar}.totaal.${s}`, `${v} is geen vijftal`);
    }
    for (const s of ['begonnen', 'beeindigd']) {
      if (t[s] != null && t.trajecten != null && t[s] > t.trajecten) {
        meld('trajecten.json', `${waar}.totaal.${s}`, `${t[s]} is meer dan de ${t.trajecten} trajecten`);
      }
    }
    if (t.volgens_plan != null && t.beeindigd != null && t.volgens_plan > t.beeindigd) {
      meld('trajecten.json', `${waar}.totaal.volgens_plan`, 'meer dan het aantal beëindigde trajecten');
    }
    for (const [v, c] of Object.entries(cel.verwijzers ?? {})) {
      if (!isVijftal(c.trajecten)) meld('trajecten.json', `${waar}.verwijzers.${v}`, `${c.trajecten} is geen vijftal`);
      if (c.trajecten != null && t.trajecten != null && c.trajecten > t.trajecten) {
        meld('trajecten.json', `${waar}.verwijzers.${v}`, 'meer trajecten dan het totaal');
      }
    }
  });
}

// peildatum.json — vijftallen; delen ≤ totaal
const peildatum = lees('peildatum.json');
const PEIL_DEEL = {
  jeugdhulp: 'jeugdzorg', jeugdbescherming: 'jeugdzorg', jeugdreclassering: 'jeugdzorg',
  zonder_verblijf: 'jeugdhulp', met_verblijf: 'jeugdhulp', wijkteam: 'zonder_verblijf',
  pleegzorg: 'met_verblijf', ondertoezichtstelling: 'jeugdbescherming', voogdij: 'jeugdbescherming',
};
if (!peildatum) meld('peildatum.json', 'bestand', 'ontbreekt');
else {
  const per = controleerMetadata('peildatum.json', peildatum);
  controleerVelden('peildatum.json', peildatum, ['stand']);
  controleerGebieden('peildatum.json', peildatum, per, (waar, cel) => {
    for (const [s, v] of Object.entries(cel)) {
      if (!isVijftal(v)) meld('peildatum.json', `${waar}.${s}`, `${v} is geen vijftal`);
      const geheel = PEIL_DEEL[s];
      if (geheel && v != null && cel[geheel] != null && v > cel[geheel]) {
        meld('peildatum.json', `${waar}.${s}`, `${v} is meer dan de ${cel[geheel]} van ${geheel}`);
      }
    }
  });
}

// ── signalen.json: kinderarmoede, schoolverlaters, jonge verdachten ───────
const signalen = lees('signalen.json');
if (signalen) {
  const B = 'signalen.json';
  if (signalen.schema !== 'jeugd-signalen/1') meld(B, 'schema', `onverwacht schema '${signalen.schema}'`);
  controleerVelden(B, signalen, ['armoede', 'armoede_langdurig', 'vsv', 'verdachten_12_18', 'verdachten_18_23',
    'verzuim_relatief', 'verzuim_absoluut', 'ggd_gezondheid', 'ggd_gepest', 'ggd_bingedrinken',
    'ggd_mentaal', 'ggd_stress', 'ggd_rondkomen']);
  const lo = signalen.metadata?.let_op ?? '';
  if (!/geen verklaring/i.test(lo)) meld(B, 'metadata.let_op', 'zegt niet dat dit signalen zijn en geen verklaring');
  if (!/optellen/i.test(lo)) meld(B, 'metadata.let_op', 'zegt niet dat de signalen niet opgeteld of samengevoegd worden');
  const per = signalen.metadata?.perioden ?? {};
  const groep = (ind) => signalen.metadata?.velden?.[ind]?.groep;
  for (const [ind, v] of Object.entries(signalen.metadata?.velden ?? {})) {
    if (!per[v.groep]) meld(B, `metadata.velden.${ind}`, `groep '${v.groep}' heeft geen periodenlijst`);
  }
  const PROCENT = /^(armoede|armoede_langdurig|vsv|ggd_.*)$/;
  if (!signalen.gebieden?.NL01) meld(B, 'gebieden.NL01', 'Nederland ontbreekt');
  for (const [code, g] of Object.entries(signalen.gebieden ?? {})) {
    if (!g.naam) meld(B, code, 'gebied zonder naam');
    if (!['gemeente', 'provincie', 'land', 'ggd'].includes(g.soort)) meld(B, code, `onbekende soort '${g.soort}'`);
    if (g.ggdregio && signalen.gebieden[g.ggdregio]?.soort !== 'ggd') meld(B, `${code}.ggdregio`, `'${g.ggdregio}' is geen GGD-regio in het bestand`);
    // Een GGD-cijfer is een steekproef: zonder interval zou de pagina een
    // verschil kunnen suggereren dat er niet is.
    for (const [ind, iv] of Object.entries(g.interval ?? {})) {
      for (const [periode, grens] of Object.entries(iv)) {
        const v = g.reeks?.[ind]?.[periode];
        if (!Array.isArray(grens) || grens.length !== 2 || v == null || !(grens[0] <= v && v <= grens[1])) {
          meld(B, `${code}.interval.${ind}.${periode}`, `interval ${JSON.stringify(grens)} past niet bij ${v}`);
        }
      }
    }
    for (const [ind, reeks] of Object.entries(g.reeks ?? {})) {
      if (!ind.startsWith('ggd_') || g.soort === 'land') continue;
      for (const [periode, v] of Object.entries(reeks)) {
        if (v != null && !g.interval?.[ind]?.[periode]) meld(B, `${code}.${ind}.${periode}`, 'GGD-cijfer zonder 95%-interval');
      }
    }
    for (const [ind, reeks] of Object.entries(g.reeks ?? {})) {
      if (!signalen.metadata?.velden?.[ind]) { meld(B, `${code}.${ind}`, 'indicator zonder beschrijving'); continue; }
      const codes = new Set((per[groep(ind)] ?? []).map((p) => p.code));
      for (const [periode, v] of Object.entries(reeks)) {
        if (!codes.has(periode)) meld(B, `${code}.${ind}.${periode}`, 'periode staat niet in metadata.perioden');
        if (v != null && (typeof v !== 'number' || v < 0)) meld(B, `${code}.${ind}.${periode}`, `${v} kan niet`);
        if (v != null && PROCENT.test(ind) && v > 100) meld(B, `${code}.${ind}.${periode}`, `${v}% kan niet`);
        if (v != null && ind.startsWith('verzuim_') && v > 1000) meld(B, `${code}.${ind}.${periode}`, `${v} per 1.000 kan niet`);
      }
    }
  }
  if (/fixture/i.test(String(signalen.metadata?.herkomst ?? ''))) {
    let_op(B, 'metadata.herkomst', 'komt uit de fixtures; draai python3 scripts/fetch_jeugd_signalen.py');
  }
}

// ── streefwaarden.json: voorstel volgens een vaste regel ─────────────────
// De pagina rekent de waarden uit; dit bestand legt alleen de regel per
// indicator vast. Een fout hier geeft een stoplicht dat iets anders meet dan
// het label zegt, dus streng.
const streef = lees('streefwaarden.json');
if (streef) {
  const B = 'streefwaarden.json';
  const BEKEND = new Set(['geen_verwijzer', 'huisarts', 'verblijf', 'maatwerk', 'realisatie', 'armoede',
    'vsv', 'verdachten_12_18', 'ggd_mentaal', 'ggd_gepest']);
  if (streef.schema !== 'jeugd-streefwaarden/1') meld(B, 'schema', `onverwacht schema '${streef.schema}'`);
  const m = streef.metadata ?? {};
  if (!/voorstel/i.test(m.let_op ?? '') || !/vastgesteld/i.test(m.let_op ?? '')) {
    meld(B, 'metadata.let_op', 'zegt niet dat dit een voorstel is en geen vastgesteld beleid');
  }
  if (!Number.isInteger(m.basis_tot) || m.basis_tot < 2020) meld(B, 'metadata.basis_tot', `'${m.basis_tot}' is geen basisjaar`);
  if (!m.regel) meld(B, 'metadata.regel', 'de regel ontbreekt; zonder regel is een streefwaarde niet na te rekenen');
  if (!(m.geen_streefwaarde ?? []).some((x) => /totale aandeel/i.test(x.wat ?? ''))) {
    meld(B, 'metadata.geen_streefwaarde', 'mist de uitleg waarom het totale jeugdzorggebruik geen streefwaarde heeft');
  }
  const ids = new Set();
  for (const s of streef.indicatoren ?? []) {
    const w = `indicatoren.${s.id}`;
    if (!BEKEND.has(s.id)) meld(B, w, 'onbekende indicator: de pagina kan die niet uitrekenen');
    if (ids.has(s.id)) meld(B, w, 'dubbel');
    ids.add(s.id);
    if (!s.label || !s.waarom) meld(B, w, 'label of waarom ontbreekt');
    if (!['hoger', 'lager', 'doel'].includes(s.richting)) meld(B, w, `onbekende richting '${s.richting}'`);
    if (s.richting === 'doel' ? typeof s.doel !== 'number' : s.doel !== undefined) meld(B, w, 'doel hoort precies bij richting doel');
    if (!['jeugdregio', 'jeugdregio_mediaan', 'nederland', 'ggdregio', 'doel'].includes(s.referentie)) meld(B, w, `onbekende referentie '${s.referentie}'`);
    if ((s.referentie === 'doel') !== (s.richting === 'doel')) meld(B, w, 'referentie doel hoort bij richting doel');
    if (!['pct', 'euro', 'per10k'].includes(s.eenheid)) meld(B, w, `onbekende eenheid '${s.eenheid}'`);
    const ggd = s.id.startsWith('ggd_');
    if (ggd ? s.marge !== 'interval' : !(typeof s.marge === 'number' && s.marge > 0)) {
      meld(B, w, ggd ? 'een GGD-cijfer neemt het 95%-interval als marge' : `marge '${s.marge}' is geen positief getal`);
    }
    if (s.bron !== 'iv3') bronBestaat(B, `${w}.bron`, s.bron);
  }
  const slugs = new Set(Object.values(regios?.gemeenten ?? {}).map((g) => g.slug).filter(Boolean));
  for (const [slug, waarden] of Object.entries(streef.vast ?? {})) {
    if (slugs.size && !slugs.has(slug)) meld(B, `vast.${slug}`, 'onbekende gemeente');
    for (const [id, v] of Object.entries(waarden ?? {})) {
      if (!ids.has(id)) meld(B, `vast.${slug}.${id}`, 'vaste waarde voor een indicator die er niet is');
      if (typeof v !== 'number' || v < 0) meld(B, `vast.${slug}.${id}`, `${v} kan niet`);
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
