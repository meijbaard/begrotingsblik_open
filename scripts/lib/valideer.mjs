// De somcontroles over de FinData van een gemeente: tellen de posten op tot het
// programma, de programma's tot het totaal, en sluit de keten van begroting naar
// rekening. scripts/valideer_findata.mjs draait ze over data/gemeenten/.
//
// `valideer()` krijgt een lijst bronnen: per gemeente een slug, een
// `lees(bestand)` en een `bestaat(bestand)`. Zo toetst een pijplijn ook cijfers
// die nog niet geschreven zijn.

// Afronding: de brondata is in duizenden euro's, dus ±1 per optelling is
// afronding, geen fout. Ketens van meerdere posten mogen iets verder uiteen.
const TOL_POST = 2;    // Σ posten vs mutatie (per programma)
const TOL_KETEN = 2;   // begin + mutaties vs eind, en voorjaar→najaar

/** Draait alle somcontroles over een lijst bronnen.
 *
 *  @param {Iterable<{slug: string, lees: (bestand: string) => any,
 *                   bestaat: (bestand: string) => boolean}>} bronnen
 *  @returns {{bevindingen: object[], signalen: object[]}} */
export function valideer(bronnen) {
  const bevindingen = [];   // echte somfouten: laten de test falen
  const signalen = [];      // informatief: codewisselingen e.d., geen fout
  const meld = (slug, waar, verschil, detail) =>
    bevindingen.push({ slug, waar, verschil, detail });
  const signaal = (slug, waar, verschil, detail) =>
    signalen.push({ slug, waar, verschil, detail });

  for (const bron of bronnen) {
    const { slug } = bron;

    // ── Rapportages: posten = mutatie, reserveposten = reserve, keten sluit ──
    const rap = bron.lees('rapportages.json');
    if (rap) {
      for (const [jaar, momenten] of Object.entries(rap)) {
        if (typeof momenten !== 'object') continue;
        const volgorde = ['voorjaar', 'najaar', 'eindejaars', 'slotwijziging'];
        const aanwezig = Object.keys(momenten)
          .sort((a, b) => (volgorde.indexOf(a) + 99 * (volgorde.indexOf(a) < 0)) -
                          (volgorde.indexOf(b) + 99 * (volgorde.indexOf(b) < 0)));
        for (const moment of aanwezig) {
          const mv = momenten[moment];
          if (!mv || typeof mv !== 'object') continue;
          const progs = mv.programmas || {};
          let somMut = 0; let somReserve = 0;
          for (const [pid, pd] of Object.entries(progs)) {
            somMut += pd.mutatie ?? 0;
            somReserve += pd.reserve ?? 0;
            const sp = (pd.posten || []).reduce((s, p) => s + (p.bedrag ?? 0), 0);
            if (pd.mutatie != null && Math.abs(sp - pd.mutatie) > TOL_POST) {
              meld(slug, `${jaar}/${moment}/${pid} posten≠mutatie`, sp - pd.mutatie,
                `posten ${sp} vs mutatie ${pd.mutatie}`);
            }
            if (pd.reserveposten?.length) {
              const sr = pd.reserveposten.reduce((s, p) => s + (p.bedrag ?? 0), 0);
              if (pd.reserve != null && Math.abs(sr - pd.reserve) > TOL_POST) {
                meld(slug, `${jaar}/${moment}/${pid} reserveposten≠reserve`, sr - pd.reserve,
                  `reserveposten ${sr} vs reserve ${pd.reserve}`);
              }
            }
          }
          // De keten sluit met de reservemutaties erbij: reserves vangen op wat
          // niet in de exploitatie past. Zonder die term lijkt bijna elke
          // rapportage "niet te kloppen" terwijl ze intern consistent is.
          if (mv.saldo_begin != null && mv.saldo_eind != null) {
            const verwacht = mv.saldo_begin + somMut + somReserve;
            if (Math.abs(verwacht - mv.saldo_eind) > TOL_KETEN) {
              meld(slug, `${jaar}/${moment} begin+mutaties+reserve≠eind`, verwacht - mv.saldo_eind,
                `${mv.saldo_begin} + ${somMut} + ${somReserve} = ${verwacht}, eind = ${mv.saldo_eind}`);
            }
          }
          // De sprong tussen eind[voorjaar] en begin[najaar] is BEWUST geen
          // controle: dat verschil is wat er tussen twee rapportages door via
          // losse raadsbesluiten en circulaires is bijgesteld — precies wat de
          // Grip-pagina als "buiten de rapportages om" laat zien.
        }
      }
    }

    // ── KETEN vs BASE_FIN: dezelfde realisatie, twee bronnen in één bestand ──
    // De realisatiekolom van KETEN hoort per jaar op te tellen tot de
    // jaarrekening in BASE_FIN. Vpb en onvoorzien zitten alleen in KETEN (zie
    // KETEN_META.labels) en worden aan beide kanten weggelaten.
    const finK = bron.lees('financien.json');
    if (finK?.KETEN && finK.BASE_FIN?.jaarrekening) {
      // We vergelijken grand totals: KETEN en BASE_FIN groeperen de programma's
      // soms anders (Soest bundelt p1/p2/p3, BASE_FIN splitst naar p11…p33),
      // maar de som over alle programma's hoort gelijk te zijn. Meta-sleutels
      // tellen niet mee, en blokken die alleen in KETEN bestaan (Vpb,
      // onvoorzien — geen enkele jaarrekening-sleutel begint ermee) evenmin.
      const META = new Set(['resultaat', 'resBegNW', 'resBeg', 'au']);
      const som = (blok, negeer) => Object.entries(blok || {}).reduce((a, [pid, v]) => {
        if (META.has(pid) || negeer.has(pid) || !v || typeof v !== 'object') return a;
        return { l: a.l + (v.l ?? 0), b: a.b + (v.b ?? 0) };
      }, { l: 0, b: 0 });
      for (const [jaar, kj] of Object.entries(finK.KETEN)) {
        const bf = finK.BASE_FIN.jaarrekening[jaar];
        if (!bf || !kj.rek) continue;
        const bfKeys = Object.keys(bf).filter((k) => !META.has(k));
        const ketenOnly = new Set(Object.keys(kj.rek)
          .filter((k) => !META.has(k) && !bfKeys.some((bk) => bk === k || bk.startsWith(k))));
        const k = som(kj.rek, ketenOnly); const b = som(bf, new Set());
        if (k.l === 0 && k.b === 0) continue;   // geen realisatie in KETEN dat jaar
        if (Math.abs(k.l - b.l) > TOL_KETEN || Math.abs(k.b - b.b) > TOL_KETEN) {
          meld(slug, `${jaar} KETEN≠BASE_FIN`, (k.l - b.l) || (k.b - b.b),
            `KETEN l ${k.l}/b ${k.b} vs BASE_FIN l ${b.l}/b ${b.b}`);
        }
      }
    }

    // ── Taakvelden: realisatie > 0 met budget = 0 = codewisseling-signaal ──
    const fin = bron.lees('financien.json');
    if (fin?.TV_DATA && fin.TV_KOLOM) {
      const jaren = Object.keys(fin.TV_KOLOM)
        .map((k) => /^rek(\d{4})$/.exec(k)?.[1]).filter(Boolean).map(Number).sort((a, b) => b - a);
      const jaar = jaren[0];
      const iRek = fin.TV_KOLOM[`rek${jaar}`];
      const iBeg = fin.TV_KOLOM[`defBeg${jaar}`];
      const iPrev = jaren[1] != null
        ? (fin.TV_KOLOM[`defBeg${jaren[1]}`] ?? fin.TV_KOLOM[`rek${jaren[1]}`]) : null;
      if (iBeg != null && iPrev != null) {
        for (const [code, rij] of Object.entries(fin.TV_DATA)) {
          const r = rij.l?.[iRek] ?? 0; const b = rij.l?.[iBeg] ?? 0; const pv = rij.l?.[iPrev] ?? 0;
          if (r === 0 && b === 0 && pv !== 0) {
            signaal(slug, `TV ${code} codewisseling`, pv, `${code} leeg in ${jaar}, was ${pv} in ${jaren[1]}`);
          }
        }
      }
    }

    // ── Reserves en voorzieningen: sluit het verloop? ─────────────────────
    // Twee soorten controle, met heel verschillend gewicht.
    //
    // Binnen een jaar is `begin + storting − onttrekking = eind` een identiteit
    // die altijd opgaat; wijkt hij af, dan is er een regel verkeerd overgenomen
    // of laat de bron zelf een gat. Dat laatste komt echt voor — Baarns
    // verloopoverzicht sluit in de jaarstukken zelf al niet — en daarom is er
    // een veld `aansluitverschil` dat je met een toelichting invult. Zonder
    // toelichting telt het niet: een onverklaard gat is erger dan een gat.
    //
    // Tússen jaren ligt het anders. `eind(t) = begin(t+1)` gaat mis zodra de
    // begroting een andere beginstand hanteert dan de jaarrekening uiteindelijk
    // oplevert, en dat is bij alle zes gemeenten met reservedata het geval op
    // de overgang van realisatie naar raming. Dat is geen fout maar een
    // conventieverschil, dus: signaal wanneer er een let_op bij staat of de
    // grens realisatie→raming wordt gepasseerd, bevinding als het onverklaard
    // midden in een reeks gebeurt.
    const verloop = (rij, plus, min) =>
      (rij.begin ?? 0) + (rij[plus] ?? 0) - (rij[min] ?? 0) - (rij.vrijval ?? 0)
      + (rij.aansluitverschil ?? 0) - rij.eind;

    const keten = (waar, jarenObj, plus, min, letOp) => {
      const jaren = Object.keys(jarenObj).sort();
      for (const j of jaren) {
        const rij = jarenObj[j];
        if (rij.begin == null) continue;           // alleen een eindstand: niets te toetsen
        const d = verloop(rij, plus, min);
        if (Math.abs(d) > TOL_KETEN) {
          meld(slug, `${waar} ${j} verloop`, Math.round(d),
            `${rij.begin} + ${rij[plus] ?? 0} − ${rij[min] ?? 0} ≠ ${rij.eind}`);
        }
        if (rij.aansluitverschil != null && !rij.toelichting) {
          meld(slug, `${waar} ${j} aansluitverschil`, rij.aansluitverschil,
            'een verschil dat de bron niet sluitend krijgt hoort een toelichting te dragen');
        }
        // De resultaatbestemming is een DEEL van de storting, geen extra term.
        // Staat er meer dan de storting, dan is hij ergens dubbel geteld en
        // klopt het verloop alleen nog bij toeval.
        if (rij.resultaatbestemming != null && rij.resultaatbestemming > (rij[plus] ?? 0) + 1) {
          meld(slug, `${waar} ${j} resultaatbestemming`, rij.resultaatbestemming,
            `resultaatbestemming ${rij.resultaatbestemming} is groter dan de storting `
            + `${rij[plus] ?? 0}; hij hoort daar een deel van te zijn`);
        }
      }
      for (let i = 1; i < jaren.length; i++) {
        const vorig = jarenObj[jaren[i - 1]]; const nu = jarenObj[jaren[i]];
        if (nu.begin == null) continue;
        const d = vorig.eind - nu.begin;
        if (Math.abs(d) <= TOL_KETEN) continue;
        const grens = vorig.soort !== 'raming' && nu.soort === 'raming';
        const tekst = `stand ultimo ${jaren[i - 1]} (${vorig.eind}) ≠ beginstand ${jaren[i]} (${nu.begin})`;
        if (grens || letOp) signaal(slug, `${waar} ${jaren[i]} aansluiting`, Math.round(d), tekst);
        else meld(slug, `${waar} ${jaren[i]} aansluiting`, Math.round(d), tekst);
      }
    };

    if (fin?.RESERVE_DATA?.jaren) {
      keten('algemene reserve', fin.RESERVE_DATA.jaren, 'storting', 'onttrekking', fin.RESERVE_DATA.let_op);
    }

    // lees() geeft null bij zowel "bestaat niet" als "is stuk". Voor
    // reserves.json is dat verschil wezenlijk: ontbreken is de normale
    // toestand, maar een onleesbaar bestand ziet er op de pagina precies zo
    // uit — "nog niet overgenomen" — en blijft dan jaren onopgemerkt.
    const res = bron.lees('reserves.json');
    if (!res && bron.bestaat('reserves.json')) {
      meld(slug, 'reserves.json', 0, 'bestand bestaat maar is geen geldige JSON');
    }
    if (res) {
      // 'onbekend' hoort erbij: niet elke gemeente deelt haar voorzieningen naar
      // BBV-artikel in, en dan is 'onbekend' eerlijker dan een gok.
      const CATEGORIEEN = ['verplichtingen', 'risicos', 'egalisatie', 'vervanging',
                           'derden', 'onbekend'];
      for (const r of res.bestemmingsreserves ?? []) {
        if (!r.id || !r.naam) meld(slug, 'reserves.json', 0, 'bestemmingsreserve zonder id of naam');
        keten(`bestemmingsreserve ${r.id}`, r.jaren ?? {}, 'storting', 'onttrekking', r.let_op);
      }
      for (const v of res.voorzieningen ?? []) {
        if (!CATEGORIEEN.includes(v.categorie)) {
          meld(slug, `voorziening ${v.id}`, 0,
            `categorie '${v.categorie}' hoort niet bij BBV art. 44 (${CATEGORIEEN.join(', ')})`);
        }
        keten(`voorziening ${v.id}`, v.jaren ?? {}, 'toevoeging', 'aanwending', v.let_op);
      }
      // Het detail moet optellen tot het totaal in financien.json, anders staan
      // er twee waarheden in één dashboard — precies wat je hier niet wilt.
      for (const [j, rij] of Object.entries(fin?.RESERVE_DATA?.jaren ?? {})) {
        if (rij.bestemmingsreserves == null || !(res.bestemmingsreserves ?? []).length) continue;
        const som = res.bestemmingsreserves.reduce((s, r) => s + (r.jaren?.[j]?.eind ?? 0), 0);
        if (!som) continue;                        // dat jaar nog niet uitgewerkt
        if (Math.abs(som - rij.bestemmingsreserves) > TOL_KETEN) {
          meld(slug, `bestemmingsreserves ${j} totaal`, Math.round(som - rij.bestemmingsreserves),
            `reserves.json telt ${som}, RESERVE_DATA zegt ${rij.bestemmingsreserves}`);
        }
      }
    }

  }
  return { bevindingen, signalen };
}

// Bekende, verklaarde afwijkingen — worden gerapporteerd maar laten de test
// niet falen. Match op (slug, prefix van `waar`).
export const UITGEZONDERD = [
  // Bronniveau-verschillen in de gepubliceerde rapportages zelf, niet in onze
  // extractie. Het residu blijft zichtbaar in het rapport (met een ·); de test
  // valt er niet over, maar een nieuwe of grotere afwijking wél.
  { slug: 'woerden', waar: '2022/najaar begin+mutaties+reserve≠eind',
    reden: 'najaarsrapportage 2022 Woerden: saldo_eind wijkt €99k af van begin plus de gemelde mutaties; onverklaard in de bron.' },
  { slug: 'woerden', waar: '2026/voorjaar begin+mutaties+reserve≠eind',
    reden: 'voorjaarsrapportage 2026 Woerden: €3k afronding tussen de recapitulatie en de posten.' },
  { slug: 'woudenberg', waar: '2023/najaar/p1 posten≠mutatie',
    reden: 'najaarsrapportage 2023 Woudenberg programma 1: de postenlijst telt €3k hoger dan de gemelde mutatie (afronding in de bron).' },
  { slug: 'soest', waar: '2025 KETEN≠BASE_FIN',
    reden: 'jaarstukken 2025 Soest: de recapitulatiestaat (KETEN) telt €5,576 mln lasten en €1,048 mln baten hoger dan het overzicht van baten en lasten (BASE_FIN). Verschil zit in de bron; beide reeksen zijn overgenomen zoals gepubliceerd.' },
];

export const isUitgezonderd = (b) =>
  UITGEZONDERD.some((u) => b.slug === u.slug && b.waar.startsWith(u.waar));
