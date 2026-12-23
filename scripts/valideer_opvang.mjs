// Controles over de databestanden van de sectie Opvang & nieuwkomers.
// Vangnet met dezelfde opzet als valideer_stikstof.mjs: een cijfer dat zonder
// verantwoording, met een dode bronverwijzing of met een onmogelijke som in
// het dashboard belandt, verschijnt hier voordat een bestuurder het in een
// advies overneemt.
//
//   node scripts/valideer_opvang.mjs            → rapport van alle bevindingen
//   node --test scripts/valideer_opvang.test.mjs → faalt op elke bevinding
//
// Twee dingen maken deze validator zwaarder dan die van de stikstofsectie.
//
// Eén: de bronnen zijn PDF's en een Excel-bestand. Er is geen schema dat de
// bronhouder garandeert, dus de somrelaties worden hier onafhankelijk van de
// pijplijn nagerekend. Als de parser een kolom verschuift, klopt de som niet
// meer — en dat is de enige manier waarop dat aan het licht komt, want een
// verschoven kolom levert een getal met de juiste vorm.
//
// Twee: de scheidingsregel (zie hieronder). Drie populaties die niets met
// elkaar te maken hebben, en die in het debat één woord dragen.
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const DIR = fileURLToPath(new URL('../data/opvang/', import.meta.url));
const GEMEENTEN = fileURLToPath(new URL('../data/gemeenten/index.json', import.meta.url));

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

const VANDAAG = new Date();
const dagenSinds = (iso) => Math.floor((VANDAAG - new Date(iso)) / 86400000);
const isDatum = (v) => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v)
  && !Number.isNaN(new Date(v).getTime());

// ── Bronregister: de spil waar alle verwijzingen op uitkomen ──────────────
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

/** Elk cijfer draagt zijn eigen verantwoording. Zonder wat/hoe/peildatum/
 *  bron/eenheid is een getal in deze sectie niet te plaatsen — en juist hier
 *  gaat het bestuurlijk debat mis op de herkomst en niet op het getal. */
const controleerDuiding = (bestand, waar, duiding) => {
  if (!duiding) { meld(bestand, waar, 'cijfer zonder duiding'); return; }
  for (const veld of ['wat', 'hoe', 'peildatum', 'bron', 'eenheid']) {
    if (!duiding[veld]) meld(bestand, waar, `duiding mist '${veld}'`);
  }
  bronBestaat(bestand, `${waar} → duiding`, duiding.bron);
};

/** De kolommen die de pagina's tonen moeten alle vijf, respectievelijk zes,
 *  een beschreven veld hebben. Anders staat er een cijfer op een kaart
 *  waarvan de herkomst niet uit te klappen is. */
const controleerVelden = (bestand, data, verwacht) => {
  const velden = data?.metadata?.velden;
  if (!velden) { meld(bestand, 'metadata.velden', 'ontbreekt'); return; }
  for (const [sleutel, v] of Object.entries(velden)) {
    if (!v.label) meld(bestand, `velden.${sleutel}`, "veld 'label' ontbreekt");
    controleerDuiding(bestand, `velden.${sleutel}`, v.duiding);
  }
  for (const sleutel of verwacht) {
    if (!velden[sleutel]) {
      meld(bestand, `velden.${sleutel}`,
        'kolom die op een pagina staat, maar hier niet beschreven is');
    }
  }
};

// ── Begrippen ─────────────────────────────────────────────────────────────
const KERNBEGRIPPEN = ['vergunninghouder', 'taakstelling', 'asielzoeker', 'opvangplek',
  'amv', 'ontheemde', 'spreidingswet', 'achterstand'];
const begrippen = lees('begrippen.json');
if (begrippen) {
  const lijst = begrippen.begrippen ?? {};
  for (const [sleutel, b] of Object.entries(lijst)) {
    if (!b.term) meld('begrippen.json', sleutel, "veld 'term' ontbreekt");
    if (!b.uitleg) meld('begrippen.json', sleutel, "veld 'uitleg' ontbreekt");
    if (b.bron) bronBestaat('begrippen.json', sleutel, b.bron);
  }
  for (const sleutel of KERNBEGRIPPEN) {
    if (!lijst[sleutel]) {
      let_op('begrippen.json', sleutel,
        'kernbegrip van deze sectie ontbreekt in de lijst');
    }
  }
}

// ── Beleid ────────────────────────────────────────────────────────────────
const STATUSSEN = new Set(['vastgesteld', 'voorgenomen', 'in_onderhandeling', 'vervallen']);
const SPOREN = new Set(['rijk', 'provincie', 'europa', 'rechter']);
const CONTROLES = new Set(['brontekst', 'samenvatting']);

const beleid = lees('beleid.json');
if (beleid) {
  const ids = new Set();
  for (const i of beleid.items ?? []) {
    const waar = i.id ?? '(zonder id)';
    if (!i.id) meld('beleid.json', waar, 'item zonder id');
    else if (ids.has(i.id)) meld('beleid.json', waar, 'dubbel id');
    ids.add(i.id);
    if (!STATUSSEN.has(i.status)) meld('beleid.json', waar, `onbekende status '${i.status}'`);
    if (!SPOREN.has(i.spoor)) meld('beleid.json', waar, `onbekend spoor '${i.spoor}'`);
    // Zonder deze markering is niet te zien of een item uit het originele
    // stuk komt of uit berichtgeving erover — precies het onderscheid dat
    // deze sectie moet bewaken.
    if (!CONTROLES.has(i.controle)) {
      meld('beleid.json', waar, "veld 'controle' ontbreekt of is onbekend");
    }
    if (!i.titel) meld('beleid.json', waar, 'item zonder titel');
    if (!i.samenvatting) meld('beleid.json', waar, 'item zonder samenvatting');
    if (!isDatum(i.datum)) meld('beleid.json', waar, `datum '${i.datum}' is geen ISO-datum`);
    bronBestaat('beleid.json', waar, i.bron);
  }
}

// ── De gemeenten van het dashboard ────────────────────────────────────────
let dashboardgemeenten = [];
if (existsSync(GEMEENTEN)) {
  try {
    const g = JSON.parse(readFileSync(GEMEENTEN, 'utf8'));
    const rijen = g.gemeenten ?? (Array.isArray(g) ? g : []);
    dashboardgemeenten = rijen.map((r) => r.slug).filter(Boolean);
  } catch { /* het register zelf wordt elders gecontroleerd */ }
}

// Voor wie geldt een beleidsitem? Elk item draagt een lijst 'gemeenten' met
// slugs uit het register, of '*' voor alle gemeenten. De pagina's tonen een
// item zonder passende slug niet (beleidVoor in app/src/lib/opvang.ts); hier
// faalt het eerder, zodat een vergeten veld niet stil een item laat
// verdwijnen en een tikfout in een slug niet stil een besluit verstopt.
if (beleid) {
  const bekend = new Set(dashboardgemeenten);
  for (const i of beleid.items ?? []) {
    const waar = i.id ?? '(zonder id)';
    if (!Array.isArray(i.gemeenten) || !i.gemeenten.length) {
      meld('beleid.json', waar, "veld 'gemeenten' ontbreekt of is leeg (slugs, of '*' voor alle gemeenten)");
      continue;
    }
    for (const g of i.gemeenten) {
      if (g !== '*' && !bekend.has(g)) meld('beleid.json', waar, `onbekende gemeente '${g}' in 'gemeenten'`);
    }
    // Een item van één gemeente hoort in data/gemeenten/<slug>/opvang_beleid.json.
    if (!(i.gemeenten.length === 1 && i.gemeenten[0] === '*')) {
      meld('beleid.json', waar, "item voor één gemeente: zet het in data/gemeenten/<slug>/opvang_beleid.json");
    }
  }
}

// De eigen beleidsbestanden per gemeente: zelfde velden, en alleen voor die gemeente.
for (const slug of dashboardgemeenten) {
  const pad = fileURLToPath(new URL(`../data/gemeenten/${slug}/opvang_beleid.json`, import.meta.url));
  if (!existsSync(pad)) continue;
  const naam = `gemeenten/${slug}/opvang_beleid.json`;
  let d;
  try { d = JSON.parse(readFileSync(pad, 'utf8')); } catch { meld(naam, '-', 'geen geldige JSON'); continue; }
  for (const i of d.items ?? []) {
    const waar = i.id ?? '(zonder id)';
    if (!i.id || !i.titel || !i.samenvatting || !isDatum(i.datum)) meld(naam, waar, 'id, titel, samenvatting of datum ontbreekt');
    if (!STATUSSEN.has(i.status)) meld(naam, waar, `onbekende status '${i.status}'`);
    if (!SPOREN.has(i.spoor)) meld(naam, waar, `onbekend spoor '${i.spoor}'`);
    if (JSON.stringify(i.gemeenten) !== JSON.stringify([slug])) meld(naam, waar, `'gemeenten' moet precies ['${slug}'] zijn`);
    bronBestaat(naam, waar, i.bron);
  }
}

// ── Huisvesting: de somrelaties die de bron zelf hanteert ─────────────────
const som = (o) => Object.values(o ?? {}).reduce((a, b) => a + b, 0);

const controleerRij = (bestand, waar, r, maanden, isTotaal) => {
  for (const veld of ['stand_begin', 'taakstelling', 'correcties', 'taakstelling_incl',
    'realisatie_tot_peildatum', 'saldo', 'achterstand', 'voorsprong']) {
    if (typeof r[veld] !== 'number') {
      meld(bestand, `${waar}.${veld}`, 'ontbreekt of is geen getal');
      return;
    }
  }
  const maandsom = som(r.realisatie_maand);
  if (maandsom !== r.realisatie_tot_peildatum) {
    meld(bestand, waar, `de maandrealisaties tellen op tot ${maandsom}, de stand op de `
      + `peildatum zegt ${r.realisatie_tot_peildatum}`);
  }
  const incl = r.stand_begin + r.taakstelling + r.correcties;
  if (incl !== r.taakstelling_incl) {
    meld(bestand, waar, `stand ${r.stand_begin} + taakstelling ${r.taakstelling} + correcties `
      + `${r.correcties} is ${incl}, maar 'taakstelling inclusief' zegt ${r.taakstelling_incl}`);
  }
  const saldo = r.realisatie_tot_peildatum - r.taakstelling_incl;
  if (saldo !== r.saldo) {
    meld(bestand, waar, `saldo ${r.saldo} is niet realisatie min opgave (${saldo})`);
  }
  if (r.achterstand < 0 || r.voorsprong < 0) {
    meld(bestand, waar, `achterstand ${r.achterstand} of voorsprong ${r.voorsprong} is negatief; `
      + 'die kolommen horen tellingen te zijn');
  }
  if (r.achterstand - r.voorsprong !== -saldo) {
    meld(bestand, waar, `achterstand ${r.achterstand} min voorsprong ${r.voorsprong} is niet `
      + `het tekort ${-saldo}`);
  }
  // Bij een gemeente sluiten de twee kolommen elkaar uit. Bij de
  // provincieregel niet: daar zijn het sommen over gemeenten met achterstand
  // respectievelijk met voorsprong.
  if (!isTotaal && r.achterstand && r.voorsprong) {
    meld(bestand, waar, 'achterstand én voorsprong zijn beide gevuld; bij een gemeente sluit '
      + 'dat elkaar uit');
  }
  const sleutels = Object.keys(r.realisatie_maand ?? {}).sort();
  if (maanden && (sleutels.length !== maanden.length
      || sleutels.some((m, i) => m !== maanden[i]))) {
    meld(bestand, waar, `de maandkolommen (${sleutels.join(', ')}) zijn niet de maanden van de `
      + `periode (${maanden.join(', ')})`);
  }
};

{
  const bestand = 'huisvesting.json';
  const d = lees(bestand);
  if (!d) {
    let_op(bestand, 'bestand', 'ontbreekt — draai scripts/fetch_opvang_huisvesting.py');
  } else {
    controleerVelden(bestand, d, ['taakstelling', 'correcties', 'taakstelling_incl',
      'realisatie_tot_peildatum', 'saldo']);

    const periodes = new Set();
    for (const t of d.landelijk ?? []) {
      const waar = `landelijk.${t.periode ?? '(zonder periode)'}`;
      if (!t.periode) meld(bestand, waar, 'landelijke taakstelling zonder periode');
      else if (periodes.has(t.periode)) meld(bestand, waar, 'dubbele periode');
      periodes.add(t.periode);
      if (!(t.personen > 0)) meld(bestand, waar, `personen is ${t.personen}`);
      if (!STATUSSEN.has(t.status)) meld(bestand, waar, `onbekende status '${t.status}'`);
      bronBestaat(bestand, waar, t.bron);
    }
    if (!(d.landelijk ?? []).length) {
      let_op(bestand, 'landelijk', 'geen landelijke taakstelling vastgelegd; dan mist de pagina '
        + 'het kader waaruit de gemeentelijke opgave volgt');
    }

    const peilingen = d.peilingen ?? [];
    const gezien = new Set();
    let vorige = '';
    for (const p of peilingen) {
      const waar = `peiling ${p.peildatum}`;
      if (!isDatum(p.peildatum)) {
        meld(bestand, waar, `peildatum '${p.peildatum}' is geen ISO-datum`);
        continue;
      }
      if (gezien.has(p.peildatum)) meld(bestand, waar, 'dubbele peildatum');
      gezien.add(p.peildatum);
      if (vorige && p.peildatum <= vorige) {
        meld(bestand, waar, `staat na ${vorige} en loopt dus niet op`);
      }
      vorige = p.peildatum;
      if (!p.peildatum.endsWith('-01')) {
        meld(bestand, waar, 'de publicatie geeft de stand op de eerste van de maand; deze '
          + 'peildatum doet dat niet');
      }
      const maanden = [...(p.periode?.maanden ?? [])].sort();
      if (!maanden.length) meld(bestand, waar, 'periode zonder maanden');
      if (!p.periode?.label) meld(bestand, waar, 'periode zonder label');

      const gemeenten = Object.entries(p.gemeenten ?? {});
      if (!gemeenten.length) meld(bestand, waar, 'geen enkele gemeente');
      for (const [slug, r] of gemeenten) controleerRij(bestand, `${waar} · ${slug}`, r, maanden, false);
      // Eén provincie (de oude vorm: `provincie`) of meer (`provincies`, met
      // per gemeente haar provincie). Per provincie geldt dezelfde controle.
      const provincieregels = p.provincies
        ? Object.entries(p.provincies)
        : (p.provincie ? [[null, p.provincie]] : []);
      if (!provincieregels.length) meld(bestand, waar, 'geen provincieregel');
      if (p.provincies) {
        for (const [slug, r] of gemeenten) {
          if (!r.provincie || !p.provincies[r.provincie]) {
            meld(bestand, `${waar} · ${slug}`, `provincie '${r.provincie}' heeft geen provincieregel`);
          }
        }
      }
      for (const [naam, prov] of provincieregels) {
        const label = naam ? `provincies.${naam}` : 'provincie';
        controleerRij(bestand, `${waar} · ${label}`, prov, maanden, true);
        const leden = naam ? gemeenten.filter(([, r]) => r.provincie === naam) : gemeenten;
        if (!leden.length) {
          meld(bestand, `${waar} · ${label}`, 'geen enkele gemeente in deze provincie');
          continue;
        }
        // De provincieregel is de som van haar gemeenten. Dit is de sterkste
        // controle die de bron zelf aanbiedt: een gemiste of dubbel gelezen rij
        // komt hier bovendrijven, en nergens anders.
        for (const veld of ['stand_begin', 'taakstelling', 'correcties', 'taakstelling_incl',
          'realisatie_tot_peildatum', 'saldo', 'achterstand', 'voorsprong']) {
          const s = leden.reduce((a, [, r]) => a + (r[veld] ?? 0), 0);
          if (s !== prov[veld]) {
            meld(bestand, `${waar} · ${label}.${veld}`,
              `de gemeenten tellen op tot ${s}, de provincieregel zegt ${prov[veld]}`);
          }
        }
      }
    }

    const laatste = peilingen.at(-1);
    if (laatste) {
      for (const slug of dashboardgemeenten) {
        if (!laatste.gemeenten?.[slug]) {
          meld(bestand, `peiling ${laatste.peildatum} · ${slug}`,
            'gemeente van het dashboard ontbreekt; de bron dekt alle Nederlandse gemeenten, '
            + 'dus dit is een leesfout en geen gat in de data');
        }
      }
      const oud = dagenSinds(laatste.peildatum);
      if (oud > 75) {
        let_op(bestand, `peiling ${laatste.peildatum}`,
          `${oud} dagen oud — er is vrijwel zeker een nieuwe maandpublicatie`);
      }
    }
  }
}

// ── Spreidingswet ─────────────────────────────────────────────────────────
const BESLUITSTATUS = new Set(['indicatief', 'vastgesteld', 'vervallen']);
// De dag waarop de provincies hun verdeling per gemeente opleveren. Daarna
// hoort 'indicatief' niet lang meer de stand te zijn.
const VERDEELDEADLINE = '2026-12-01';
// Een landelijke opgave buiten deze band is vrijwel zeker een leesfout: de
// raming van 2026 staat op 88.000.
const OPGAVE_BAND = [40000, 150000];

{
  const bestand = 'spreidingswet.json';
  const d = lees(bestand);
  if (!d) {
    let_op(bestand, 'bestand', 'ontbreekt — draai scripts/fetch_opvang_spreiding.py');
  } else {
    controleerVelden(bestand, d, ['plaatsen', 'waarvan_amv', 'opgave', 'al_beschikbaar',
      'nog_benodigd']);

    const land = d.landelijk ?? {};
    if (!(land.opvangplaatsen >= OPGAVE_BAND[0] && land.opvangplaatsen <= OPGAVE_BAND[1])) {
      meld(bestand, 'landelijk.opvangplaatsen',
        `${land.opvangplaatsen} valt buiten de band ${OPGAVE_BAND[0]}–${OPGAVE_BAND[1]}; `
        + 'dat is vrijwel zeker een leesfout in de tabel');
    }
    if (!(land.waarvan_amv >= 0 && land.waarvan_amv <= land.opvangplaatsen)) {
      meld(bestand, 'landelijk.waarvan_amv',
        `${land.waarvan_amv} past niet binnen ${land.opvangplaatsen} plaatsen`);
    }

    const gemeenten = Object.entries(d.gemeenten ?? {});
    if (!gemeenten.length) meld(bestand, 'gemeenten', 'geen enkele gemeente');
    for (const [slug, g] of gemeenten) {
      if (!(g.plaatsen >= 0) || !(g.waarvan_amv >= 0)) {
        meld(bestand, `gemeenten.${slug}`, 'plaatsen of amv-plaatsen is negatief of geen getal');
        continue;
      }
      if (g.waarvan_amv > g.plaatsen) {
        meld(bestand, `gemeenten.${slug}`, `${g.waarvan_amv} amv-plaatsen op ${g.plaatsen} `
          + 'plaatsen totaal — de amv-kolom is een deelverzameling');
      }
    }
    const somPlaatsen = gemeenten.reduce((a, [, g]) => a + (g.plaatsen ?? 0), 0);
    if (gemeenten.length && somPlaatsen !== land.opvangplaatsen) {
      meld(bestand, 'gemeenten', `de gemeenten tellen op tot ${somPlaatsen} plaatsen, landelijk `
        + `staat ${land.opvangplaatsen}`);
    }
    const somAmv = gemeenten.reduce((a, [, g]) => a + (g.waarvan_amv ?? 0), 0);
    if (gemeenten.length && somAmv !== land.waarvan_amv) {
      meld(bestand, 'gemeenten', `de amv-plaatsen tellen op tot ${somAmv}, landelijk staat `
        + `${land.waarvan_amv}`);
    }

    const provincies = Object.entries(d.provincies ?? {});
    if (provincies.length !== 12) {
      meld(bestand, 'provincies', `${provincies.length} provincies gelezen; Nederland heeft er 12`);
    }
    for (const [slug, p] of provincies) {
      const verwacht = Math.max(0, (p.opgave ?? 0) - (p.al_beschikbaar ?? 0));
      if (p.nog_benodigd !== verwacht) {
        meld(bestand, `provincies.${slug}`, `nog benodigd is ${p.nog_benodigd}, maar opgave `
          + `${p.opgave} min beschikbaar ${p.al_beschikbaar} is ${verwacht}`);
      }
    }
    const somOpgave = provincies.reduce((a, [, p]) => a + (p.opgave ?? 0), 0);
    if (provincies.length && somOpgave !== land.opvangplaatsen) {
      meld(bestand, 'provincies', `de provincies tellen op tot ${somOpgave}, landelijk staat `
        + `${land.opvangplaatsen}`);
    }

    const besluit = d.besluit ?? {};
    if (!BESLUITSTATUS.has(besluit.status)) {
      meld(bestand, 'besluit.status', `onbekende status '${besluit.status}'`);
    }
    if (!isDatum(besluit.datum)) {
      meld(bestand, 'besluit.datum', `'${besluit.datum}' is geen ISO-datum`);
    }
    for (const slug of dashboardgemeenten) {
      if (!d.gemeenten?.[slug]) {
        meld(bestand, `gemeenten.${slug}`, 'gemeente van het dashboard ontbreekt; de tabel dekt '
          + 'alle Nederlandse gemeenten, dus dit is een leesfout');
      }
    }

    // ── Verdeelbesluiten: per provincie de vastgestelde verdeling ──────────
    // `besluit` hierboven is de capaciteitsraming en blijft 'indicatief'. De
    // vastgestelde aantallen staan per provincie onder `verdeelbesluiten`. Hier
    // tellen regulier en amv OP tot het totaal (in de raming is amv juist een
    // deel van de plaatsen); een verschoven kolom valt op die som.
    const VB_VELDEN = ['regulier', 'amv', 'totaal'];
    const REDENEN = new Set(['indicatieve_verdeling', 'historisch_asiel', 'historisch_oekraine']);
    const verdeel = d.verdeelbesluiten ?? {};
    const inBesluit = new Set();
    if (Object.keys(verdeel).length) controleerVelden(bestand, d, VB_VELDEN);
    for (const [prov, vb] of Object.entries(verdeel)) {
      const waar = `verdeelbesluiten.${prov}`;
      if (!d.provincies?.[prov]) meld(bestand, waar, 'onbekende provincie');
      if (vb.status !== 'vastgesteld' && vb.status !== 'vervallen') {
        meld(bestand, `${waar}.status`, `'${vb.status}': een verdeelbesluit is vastgesteld of vervallen`);
      }
      if (!vb.titel || !vb.nummer) meld(bestand, waar, 'titel of nummer ontbreekt');
      if (!isDatum(vb.datum)) meld(bestand, `${waar}.datum`, `'${vb.datum}' is geen ISO-datum`);
      if (vb.url && !/^https:\/\//.test(vb.url)) meld(bestand, `${waar}.url`, 'url is niet https');
      const opg = vb.opgave ?? {};
      if (opg.regulier + opg.amv !== opg.totaal) {
        meld(bestand, `${waar}.opgave`, `${opg.regulier} + ${opg.amv} is geen ${opg.totaal}`);
      }
      if (d.provincies?.[prov] && opg.totaal !== d.provincies[prov].opgave) {
        meld(bestand, `${waar}.opgave`, `het besluit verdeelt ${opg.totaal} plaatsen, de `
          + `capaciteitsraming geeft de provincie een opgave van ${d.provincies[prov].opgave}`);
      }
      for (const soort of ['regulier', 'amv']) {
        if ((vb.uit_verslag?.[soort] ?? 0) + (vb.restopgave?.[soort] ?? 0) !== opg[soort]) {
          meld(bestand, waar, `verslag plus restopgave is niet de opgave (${soort})`);
        }
      }
      const leden = Object.entries(vb.gemeenten ?? {});
      if (!leden.length) meld(bestand, waar, 'geen enkele gemeente');
      for (const [slug, g] of leden) {
        const hier = `${waar}.gemeenten.${slug}`;
        if (!d.gemeenten?.[slug]) meld(bestand, hier, 'staat niet in de indicatieve tabel');
        if (inBesluit.has(slug)) meld(bestand, hier, 'staat in twee verdeelbesluiten');
        inBesluit.add(slug);
        if (!VB_VELDEN.every((v) => Number.isInteger(g[v]) && g[v] >= 0)) {
          meld(bestand, hier, 'regulier, amv of totaal is geen niet-negatief geheel getal');
          continue;
        }
        if (g.regulier + g.amv !== g.totaal) {
          meld(bestand, hier, `${g.regulier} regulier + ${g.amv} amv is geen ${g.totaal}`);
        }
        for (const r of g.uitgesloten ?? []) {
          if (!REDENEN.has(r)) meld(bestand, hier, `onbekende reden van uitsluiting '${r}'`);
          if (!(vb.uitgesloten?.[r] ?? []).includes(slug)) {
            meld(bestand, hier, `uitgesloten om '${r}', maar niet in de lijst van het besluit`);
          }
        }
      }
      for (const soort of VB_VELDEN) {
        const s = leden.reduce((a, [, g]) => a + (g[soort] ?? 0), 0);
        if (s !== opg[soort]) {
          meld(bestand, `${waar}.${soort}`, `de gemeenten tellen op tot ${s}, de opgave is ${opg[soort]}`);
        }
      }
    }
    // Na de opleverdatum hoort elke gemeente van het dashboard een
    // vastgestelde opgave te hebben. Aandachtspunt, geen faal: het besluit
    // van een andere provincie moet iemand eerst aanleveren.
    if (dagenSinds(VERDEELDEADLINE) > 0) {
      for (const slug of dashboardgemeenten) {
        if (d.gemeenten?.[slug] && !inBesluit.has(slug)) {
          let_op(bestand, `gemeenten.${slug}`, 'heeft nog alleen de indicatieve verdeling, terwijl '
            + `de provincies hun verdeling op ${VERDEELDEADLINE} hebben opgeleverd; lees het `
            + 'verdeelbesluit van haar provincie in met scripts/lees_verdeelbesluit.py');
        }
      }
    }
  }
}

// ── Oekraïense ontheemden ─────────────────────────────────────────────────
// Per gemeente mag een uitsplitsing ontbreken (null): dan bleef er een groep van
// 1 tot en met 4 personen over. Zo'n groep hoort nergens in het bestand.
const controleerCel = (bestand, waar, c, { gemeente = false } = {}) => {
  if (typeof c.totaal !== 'number') {
    meld(bestand, waar, 'geen totaal');
    return;
  }
  if (gemeente) {
    for (const soort of ['leeftijd', 'adresbewoning', 'huisvesting']) {
      for (const [k, v] of Object.entries(c[soort] ?? {})) {
        if (v > 0 && v < 5) meld(bestand, waar, `${soort} '${k}' telt ${v} personen; onder de vijf hoort niet in dit bestand`);
      }
    }
  }
  const leeftijd = c.leeftijd === null && gemeente ? c.totaal : som(c.leeftijd);
  if (leeftijd !== c.totaal) {
    meld(bestand, waar, `de leeftijdsgroepen tellen op tot ${leeftijd}, het totaal zegt ${c.totaal}`);
  }
  const adres = c.adresbewoning === null && gemeente ? c.totaal : som(c.adresbewoning);
  if (adres !== c.totaal) {
    meld(bestand, waar, `de typen adresbewoning tellen op tot ${adres}, het totaal zegt ${c.totaal}`);
  }
  const huis = c.huisvesting === null && gemeente ? c.totaal : som(c.huisvesting);
  if (huis !== c.totaal) {
    meld(bestand, waar, `voorheen onbewoond plus bewoond is ${huis}, het totaal zegt ${c.totaal}`);
  }
};

{
  const bestand = 'oekraine.json';
  const d = lees(bestand);
  if (!d) {
    let_op(bestand, 'bestand', 'ontbreekt — draai scripts/fetch_opvang_oekraine.py');
  } else {
    controleerVelden(bestand, d, ['totaal', 'per_1000', 'adresbewoning', 'huisvesting',
      'bedden_in_gebruik', 'bedden_beschikbaar']);

    if (!(d.metadata?.klein >= 5)) {
      meld(bestand, 'metadata.klein', `is ${d.metadata?.klein}; onder de vijf heeft een `
        + 'ondergrens voor uitsplitsing geen zin');
    }

    for (const p of d.peilingen ?? []) {
      const waar = `peiling ${p.peildatum}`;
      if (!isDatum(p.peildatum)) meld(bestand, waar, `peildatum '${p.peildatum}' is geen ISO-datum`);
      if (p.nederland) controleerCel(bestand, `${waar} · nederland`, p.nederland);
      else meld(bestand, waar, 'geen landelijke rij');
      for (const [slug, g] of Object.entries(p.gemeenten ?? {})) {
        controleerCel(bestand, `${waar} · ${slug}`, g, { gemeente: true });
        const verwacht = g.inwoners > 0 ? (g.totaal / g.inwoners) * 1000 : null;
        if (verwacht === null) {
          meld(bestand, `${waar} · ${slug}`, `inwonertal is ${g.inwoners}`);
        } else if (Math.abs(verwacht - g.per_1000) > 0.11) {
          meld(bestand, `${waar} · ${slug}`, `${g.totaal} op ${g.inwoners} inwoners is `
            + `${verwacht.toFixed(1)} per 1000, de tabel zegt ${g.per_1000}`);
        }
      }
    }

    const laatste = d.peilingen?.at(-1);
    if (laatste) {
      for (const slug of dashboardgemeenten) {
        if (!laatste.gemeenten?.[slug]) {
          // Aandachtspunt en geen bevinding: het CBS levert deze set als
          // maatwerk, en een gemeente kan er buiten vallen zonder dat er iets
          // fout is gelezen.
          let_op(bestand, `peiling ${laatste.peildatum} · ${slug}`,
            'gemeente van het dashboard staat niet in de CBS-tabel');
        }
      }
      // Het CBS peilt halfjaarlijks (1 mei en 1 november) en publiceert met
      // drie tot vijf maanden vertraging: de set van 1 november 2025 kwam in
      // februari 2026 uit, die van 1 mei 2025 in september 2025. De jongste
      // peildatum is dus normaal al maanden oud. Pas ruim voorbij een jaar is
      // er echt een set gemist; een krappere drempel zou het hele jaar door
      // afgaan en daarmee niets meer zeggen.
      const oud = dagenSinds(laatste.peildatum);
      if (oud > 340) {
        let_op(bestand, `peiling ${laatste.peildatum}`,
          `${oud} dagen oud — het CBS peilt halfjaarlijks en publiceert drie tot vijf maanden `
          + 'later, dus er is vermoedelijk een set gemist');
      }
    }

    const reeks = d.landelijk ?? [];
    let vorige = '';
    for (const r of reeks) {
      const waar = `landelijk ${r.datum}`;
      if (!isDatum(r.datum)) { meld(bestand, waar, 'geen ISO-datum'); continue; }
      if (vorige && r.datum <= vorige) meld(bestand, waar, `staat na ${vorige} en loopt niet op`);
      vorige = r.datum;
      for (const veld of ['ingeschreven', 'bedden_in_gebruik', 'bedden_beschikbaar']) {
        if (!(r[veld] >= 0)) meld(bestand, `${waar}.${veld}`, `is ${r[veld]}`);
      }
    }
    // Bezetting boven de capaciteit kan echt gebeuren — een locatie die
    // volloopt voordat de plekken formeel zijn geteld. Structureel kan het
    // niet: dan staan de twee kolommen omgewisseld en is elk cijfer op de
    // pagina verkeerd om.
    const boven = reeks.filter((r) => r.bedden_in_gebruik > r.bedden_beschikbaar);
    if (reeks.length && boven.length > reeks.length * 0.05) {
      meld(bestand, 'landelijk', `in ${boven.length} van de ${reeks.length} metingen zijn er meer `
        + 'bedden in gebruik dan beschikbaar; de kolommen staan waarschijnlijk omgekeerd');
    } else {
      for (const r of boven) {
        let_op(bestand, `landelijk ${r.datum}`, `${r.bedden_in_gebruik} bedden in gebruik op `
          + `${r.bedden_beschikbaar} beschikbare — zo staat het in de bron`);
      }
    }
    const laatstePunt = reeks.at(-1);
    if (laatstePunt && dagenSinds(laatstePunt.datum) > 120) {
      let_op(bestand, `landelijk ${laatstePunt.datum}`,
        `${dagenSinds(laatstePunt.datum)} dagen oud — de reeks wordt ongeveer maandelijks bijgewerkt`);
    }
  }
}

// ── De scheidingsregel: het hart van deze validator ───────────────────────
//
// Drie populaties die bestuurlijk en juridisch onvergelijkbaar zijn:
// vergunninghouders krijgen een woning, asielzoekers een opvangplek, en
// Oekraïense ontheemden vallen onder een eigen richtlijn. In het debat dragen
// ze één woord, en dan gaat het mis: Woudenberg heeft 12 te huisvesten
// personen, 88 indicatieve opvangplaatsen en 241 ingeschreven Oekraïners, en
// "341 nieuwkomers" is een getal dat niets beschrijft.
//
// Een veldNAAM die over de bestandsgrens heen wijst is de eerste stap naar
// zo'n getal: als er in huisvesting.json een sleutel 'plaatsen' staat, is er
// iemand begonnen ze te mengen. Daarom een diepe sleutelwandeling en niet
// alleen het eerste niveau.
const VERBODEN = {
  'huisvesting.json': /plaatsen|opvangplaats/i,
  'spreidingswet.json': /taakstelling|realisatie|achterstand|voorsprong/i,
  'oekraine.json': /taakstelling|plaatsen|amv/i,
};
// Eén uitzondering, met opzet: het landelijke blok in huisvesting.json draagt
// amv_capaciteit_nidos. Dat is de landelijke capaciteitsbehoefte van Nidos
// voor alleenstaande minderjarigen, hoort bij de taakstellingsbekendmaking en
// is iets anders dan de amv-plaatsen uit de Spreidingswet. De naam zegt dat
// ook. Het verbod op 'plaatsen' en 'opvangplaats' blijft onverkort staan.
const TOEGESTAAN = new Set(['amv_capaciteit_nidos']);
const SOMVELD = /totaal_?nieuwkomers|som_?opvang|opvang_?totaal/i;

const wandel = (bestand, waarde, patroon, pad = '') => {
  if (Array.isArray(waarde)) {
    waarde.forEach((v, i) => wandel(bestand, v, patroon, `${pad}[${i}]`));
    return;
  }
  if (!waarde || typeof waarde !== 'object') return;
  for (const [sleutel, v] of Object.entries(waarde)) {
    const hier = pad ? `${pad}.${sleutel}` : sleutel;
    if (!TOEGESTAAN.has(sleutel)) {
      if (patroon.test(sleutel)) {
        meld(bestand, hier, `sleutel '${sleutel}' hoort bij een andere populatie; deze drie `
          + 'tellingen worden nooit met elkaar verrekend');
      }
      if (SOMVELD.test(sleutel)) {
        meld(bestand, hier, `sleutel '${sleutel}' telt populaties bij elkaar op; dat getal `
          + 'bestaat niet');
      }
    }
    wandel(bestand, v, patroon, hier);
  }
};

for (const [bestand, patroon] of Object.entries(VERBODEN)) {
  const d = lees(bestand);
  if (!d) continue;
  // De beschrijvende velden overslaan: daar staan de woorden juist in de
  // uitleg, en dat is precies de bedoeling.
  const { metadata, ...rest } = d;
  wandel(bestand, rest, patroon);
  const letop = metadata?.let_op ?? '';
  if (!/optellen|verrekend|verrekenen/i.test(letop)) {
    meld(bestand, 'metadata.let_op', 'zegt niet dat deze cijfers niet bij die van de andere twee '
      + 'populaties opgeteld of verrekend mogen worden');
  }
  const herkomst = JSON.stringify(metadata?.herkomst ?? '') + (metadata?.bron ?? '');
  if (/fictie|fictief/i.test(herkomst)) {
    meld(bestand, 'metadata', 'de data is als fictief aangemerkt en hoort niet in het dashboard');
  } else if (/fixture/i.test(herkomst)) {
    let_op(bestand, 'metadata.herkomst', 'komt uit een fixture en niet uit de echte publicatie; '
      + 'draai de pijplijn opnieuw met --url of --xlsx');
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
