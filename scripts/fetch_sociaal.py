#!/usr/bin/env python3
"""
ETL: vier sociale domeinen uit open data → data/sociaal/ en de buurtbestanden

Wmo, afval, inclusie en gezondheid, allemaal uit openbare bronnen die elke
Nederlandse gemeente dekken. Hetzelfde contract als de jeugdcijfers: per
gebied een reeks per indicator, per indicator een duiding (wat, hoe,
peildatum, bron, eenheid, let_op), en een lege CBS-cel blijft null.

    python3 scripts/fetch_sociaal.py             alles ophalen en schrijven
    python3 scripts/fetch_sociaal.py --toon      ophalen, niets schrijven
    python3 scripts/fetch_sociaal.py --alleen wmo,afval
    python3 scripts/fetch_sociaal.py --alleen buurten --gemeente kaag-en-braassem
    python3 scripts/fetch_sociaal.py --zelftest  de rekenregels, zonder netwerk

WAT ER UITKOMT
  data/sociaal/wmo.json         CBS 85896NED (cliënten per type en leeftijd),
                                86051NED (stand, instroom, uitstroom),
                                84580NED (uitgaven per type)
  data/sociaal/afval.json       CBS 83452NED (kg per inwoner per afvalsoort)
  data/sociaal/inclusie.json    RIVM/GGD 50142NED (Gezondheidsmonitor 2024:
                                eenzaamheid, beperkingen, regie, mantelzorg,
                                vrijwilligerswerk) en 50150NED (de reeks
                                2012–2024); CBS 86202NED (laag inkomen)
  data/sociaal/gezondheid.json  RIVM/GGD 50142NED en 50150NED (gezondheid en
                                leefstijl); CBS 80305ned (afstand tot zorg)
  data/sociaal/gemeenten.json   de grenzen van de vergelijkingsgemeenten
                                (PDOK, CBS-gebiedsindelingen 2025,
                                gegeneraliseerd) voor de regiokaart
  data/gemeenten/<slug>/buurtcijfers.json
                                per dashboardgemeente de buurten (PDOK,
                                wijk- en buurtkaart 2024) met KWB 2024
                                (85984NED), Gezondheid per buurt 2024
                                (50150NED) en Nabijheid 2024 (86134NED)

WAAROM DE BUURTBESTANDEN IN DE MAP VAN DE GEMEENTE STAAN
  Alles wat over één gemeente gaat, staat onder data/gemeenten/<slug>/.
  data/sociaal/ bevat alleen
  bestanden over álle vergelijkingsgemeenten tegelijk, net als data/jeugd/.

TWEE GGD-BRONNEN, NIET DOOR ELKAAR
  50142NED is de enquête zelf (2024, met 95%-interval, ook per GGD-regio).
  50150NED is de modelschatting van het RIVM per wijk en buurt, met een reeks
  vanaf 2012. Ze geven voor dezelfde gemeente een iets ander getal. De pagina's
  tonen de enquête als kerncijfer en de modelschatting alleen als verloop en
  op de buurtkaart, en zeggen dat erbij. Ze worden nooit in één lijn gemengd.

WAT ER NIET IN ZIT
  Wachttijden Wmo, cliëntervaringsonderzoek en de VN-toegankelijkheidsagenda bestaan niet als uniforme open
  data per gemeente. Ze staan hier niet, ook niet geschat. De
  afvalstoffenheffing per huishouden staat er ook niet: de
  Atlas van de lokale lasten van COELO is geen open data. Herkomst per buurt
  staat bewust niet op de inclusiekaart: een kaart die buurten op herkomst
  inkleurt, zegt niets over meedoen en nodigt uit tot het verkeerde gesprek.

Alleen de standaardbibliotheek.
"""
import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_jeugd_cbs import alle_rijen, get_json, iv3_gemeenten, naar_tekst, schoon  # noqa: E402

WORTEL = Path(__file__).parent.parent
UIT = WORTEL / "data" / "sociaal"
GEMEENTEN_DIR = WORTEL / "data" / "gemeenten"
SIGNALEN = WORTEL / "data" / "jeugd" / "signalen.json"

ODATA = "https://opendata.cbs.nl/ODataApi/odata"
DERDEN = "https://dataderden.cbs.nl/ODataApi/odata"
PDOK_GEMEENTEN = ("https://service.pdok.nl/cbs/gebiedsindelingen/2025/wfs/v1_0?request=GetFeature"
                  "&service=WFS&version=2.0.0&typeNames=gebiedsindelingen:gemeente_gegeneraliseerd"
                  "&outputFormat=application/json&srsName=EPSG:4326")
PDOK_BUURTEN = ("https://service.pdok.nl/cbs/wijkenbuurten/2024/wfs/v1_0?request=GetFeature"
                "&service=WFS&version=2.0.0&typeNames=wijkenbuurten:buurten"
                "&outputFormat=application/json&srsName=EPSG:4326&filter=")

NL = "NL01"
PROVINCIES = {"Utrecht": "PV26", "Gelderland": "PV25", "Zuid-Holland": "PV28", "Noord-Holland": "PV27"}
VANDAAG = date.today().isoformat()

# ── Duiding ──────────────────────────────────────────────────────────────────

def duiding(wat, hoe, eenheid, peildatum, bron, let_op=None):
    d = {"wat": wat, "hoe": hoe, "peildatum": peildatum, "bron": bron, "eenheid": eenheid}
    if let_op:
        d["let_op"] = let_op
    return d


GGD_HOE = ("Gezondheidsmonitor Volwassenen en Ouderen van de GGD'en, CBS en RIVM: een vragenlijst "
           "onder een steekproef van inwoners van 18 jaar en ouder, gewogen naar de bevolking.")
GGD_LET_OP = ("Een steekproef: bij een kleine gemeente is het 95%-interval breed. Een verschil met de "
              "regio dat binnen dat interval valt, is geen aantoonbaar verschil.")
RIVM_HOE = ("Modelschatting van het RIVM per gemeente, wijk en buurt op basis van de "
            "Gezondheidsmonitor en registerkenmerken van de bewoners.")
RIVM_LET_OP = ("Een schatting, geen meting in die buurt. Geeft voor de gemeente een iets ander getal "
               "dan de enquête zelf; vergelijk buurten onderling, niet met het kerncijfer.")


# ── Rekenregels (getoetst in --zelftest) ─────────────────────────────────────

def per_jaar(code: str) -> bool:
    return code.endswith("JJ00")


def deel(a, b, schaal=100.0, cijfers=1):
    """a/b × schaal, afgerond; None bij een gat of een noemer nul."""
    if a is None or b in (None, 0):
        return None
    return round(a / b * schaal, cijfers)


def som(*waarden):
    """Som van wat er is; None als álles ontbreekt. Een ontbrekende fractie is
    bij afval meestal 'niet apart ingezameld', geen gat in de telling."""
    er = [w for w in waarden if w is not None]
    return round(sum(er), 1) if er else None


def gescheiden_pct(totaal, rest, grof):
    """Aandeel van het huishoudelijk afval dat niet als (grof) restafval is
    ingezameld. Dezelfde gedachte als het scheidingspercentage van
    Rijkswaterstaat, maar zonder diens correcties voor nascheiding."""
    if totaal in (None, 0) or rest is None:
        return None
    return round(100 * (1 - (rest + (grof or 0)) / totaal), 1)


def _afstand_punt_lijn(p, a, b):
    if a == b:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def vereenvoudig(ring, tol):
    """Douglas-Peucker op één ring, iteratief (geen recursielimiet bij grote
    gemeenten). Een ring houdt minstens vier punten, anders is hij geen vlak."""
    if len(ring) <= 4:
        return ring
    houd = [False] * len(ring)
    houd[0] = houd[-1] = True
    stapel = [(0, len(ring) - 1)]
    while stapel:
        i, j = stapel.pop()
        verst, idx = 0.0, None
        for k in range(i + 1, j):
            d = _afstand_punt_lijn(ring[k], ring[i], ring[j])
            if d > verst:
                verst, idx = d, k
        if idx is not None and verst > tol:
            houd[idx] = True
            stapel += [(i, idx), (idx, j)]
    uit = [p for p, h in zip(ring, houd) if h]
    return uit if len(uit) >= 4 else ring


def vereenvoudig_geo(geom, tol, cijfers=5):
    def ring(r):
        return [[round(x, cijfers), round(y, cijfers)] for x, y in vereenvoudig(r, tol)]
    if geom["type"] == "Polygon":
        return {"type": "Polygon", "coordinates": [ring(r) for r in geom["coordinates"]]}
    if geom["type"] == "MultiPolygon":
        return {"type": "MultiPolygon",
                "coordinates": [[ring(r) for r in poly] for poly in geom["coordinates"]]}
    return geom


def zelftest():
    assert hoort_bij("6.71a", "6.71", {}) and not hoort_bij("6.710", "6.71", {}) and not hoort_bij("6.7", "6.71", {})
    assert hoort_bij("6.711", "6.71", {"6.711": "6.71"}) and not hoort_bij("6.751", "6.71", {"6.751": "6.72"})
    assert hoort_bij("6.60", "6.6", {"6.60": "6.6"}) and not hoort_bij("6.60", "6.6", {})
    assert iv3_som({"7.3": {"l": 5, "b": 4}, "7.1": {"l": 9, "b": 0}}, ["7.3"], "l") == 5
    assert iv3_som({"7.1": {"l": 9}}, ["7.3"], "l") is None
    assert deel(5, 0) is None and deel(None, 3) is None and deel(1, 4) == 25.0
    assert som(None, None) is None and som(1.0, None, 2.0) == 3.0
    assert gescheiden_pct(500, 150, 50) == 60.0
    assert gescheiden_pct(0, 1, 1) is None and gescheiden_pct(500, None, 1) is None
    vierkant = [[0, 0], [0.5, 0.0001], [1, 0], [1, 1], [0, 1], [0, 0]]
    assert len(vereenvoudig(vierkant, 0.01)) == 5, "het bijna-rechte punt hoort weg te vallen"
    assert vereenvoudig(vierkant[:4], 0.5) == vierkant[:4], "een kleine ring blijft heel"
    g = vereenvoudig_geo({"type": "MultiPolygon", "coordinates": [[vierkant]]}, 0.01, 2)
    assert g["coordinates"][0][0][0] == [0, 0]
    rijen = [{"RegioS": "GM0351    ", "Perioden": "2024JJ00", "X_1": 3.0},
             {"RegioS": "GM0351    ", "Perioden": "2024HJ01", "X_1": 9.0}]
    uit = {}
    zet_reeks(uit, rijen, "RegioS", {"x": "X_1"}, {"GM0351": "Woudenberg"})
    assert uit["GM0351"]["reeks"]["x"] == {"2024JJ00": 3.0}, "halfjaren tellen niet mee"
    print("zelftest fetch_sociaal: in orde")


# ── Ophalen ──────────────────────────────────────────────────────────────────

def regiofilter(veld, codes):
    # startswith en niet eq: de sleutels dragen opvulspaties ('NL01  ',
    # 'GM0351    '), en niet elke tabel even veel.
    return "(" + " or ".join(f"startswith({veld},'{c}')" for c in codes) + ")"


def haal(base, tabel, filt, kolommen=None):
    """Alle rijen van een tabel met een filter. Bij veel gebieden in stukken,
    want de CBS-api weigert een te lange URL."""
    sel = f"&$select={','.join(kolommen)}" if kolommen else ""
    return alle_rijen(f"{base}/{tabel}/TypedDataSet?$format=json&$filter={filt}{sel}")


def haal_regios(base, tabel, veld, codes, extra, kolommen=None):
    rijen = []
    for i in range(0, len(codes), 12):
        stuk = codes[i:i + 12]
        rijen += haal(base, tabel, f"{regiofilter(veld, stuk)} and {extra}", kolommen)
    return rijen


def perioden_van(base, tabel):
    return {p["Key"].strip(): p["Title"] for p in get_json(f"{base}/{tabel}/Perioden?$format=json")["value"]}


def gebied(uit, code, namen):
    if code not in uit:
        soort = ("land" if code.startswith("NL") else "provincie" if code.startswith("PV")
                 else "ggd" if code.startswith("GG") else "gemeente")
        uit[code] = {"naam": namen.get(code, code), "soort": soort, "reeks": {}}
    return uit[code]


def zet_reeks(uit, rijen, geo, kolommen, namen, splits=None, alleen_jaar=True, sleutel="reeks"):
    """Rijen → uit[code][sleutel][indicator][periode]. `splits` = (dimensie,
    {code: indicator-achtervoegsel}) voor tabellen met een extra dimensie."""
    for r in rijen:
        code = r[geo].strip()
        p = r.get("Perioden", "2024JJ00").strip() if "Perioden" in r else "2024JJ00"
        if alleen_jaar and not per_jaar(p):
            continue
        g = gebied(uit, code, namen)
        for ind, kol in kolommen.items():
            naam = ind
            if splits:
                dim, kaart = splits
                v = kaart.get(r[dim].strip())
                if v is None:
                    continue
                naam = f"{ind}_{v}" if v else ind
            g.setdefault(sleutel, {}).setdefault(naam, {})[p] = schoon(r.get(kol))


def zet_interval(uit, rijen, geo, kolommen, namen, periode="2024JJ00"):
    """Waarde en 95%-interval uit tabellen met een Marges-dimensie."""
    per = {}
    for r in rijen:
        per.setdefault((r[geo].strip(), r.get("Perioden", periode).strip()), {})[r["Marges"].strip()] = r
    for (code, p), m in per.items():
        if "MW00000" not in m:
            continue
        g = gebied(uit, code, namen)
        for ind, kol in kolommen.items():
            g["reeks"].setdefault(ind, {})[p] = schoon(m["MW00000"].get(kol))
            lo, hi = (m.get("MOG0095") or {}).get(kol), (m.get("MBG0095") or {}).get(kol)
            if lo is not None and hi is not None:
                g.setdefault("interval", {}).setdefault(ind, {})[p] = [lo, hi]


def perioden_meta(uit, titels):
    """Per indicator de perioden met minstens één waarde, oud naar nieuw."""
    per = {}
    for g in uit.values():
        for bak in ("reeks", "trend"):
            for ind, r in g.get(bak, {}).items():
                sleutel = ind if bak == "reeks" else f"{ind}@trend"
                per.setdefault(sleutel, set()).update(p for p, v in r.items() if v is not None)
    return {ind: [{"code": p, "label": titels.get(p, p[:4])} for p in sorted(ps)] for ind, ps in per.items()}


# ── De gebieden ──────────────────────────────────────────────────────────────

def vergelijkingsgebieden():
    gem = iv3_gemeenten()
    namen = {g["code"]: g["naam"] for g in gem}
    namen[NL] = "Nederland"
    provincies = sorted({PROVINCIES[g["provincie"]] for g in gem if g.get("provincie") in PROVINCIES})
    for naam, code in PROVINCIES.items():
        namen[code] = f"Provincie {naam}"
    ggd = {}
    try:
        sig = json.loads(SIGNALEN.read_text(encoding="utf-8"))["gebieden"]
        ggd = {c: g["ggdregio"] for c, g in sig.items() if g.get("ggdregio")}
        for c, g in sig.items():
            if g.get("soort") == "ggd":
                namen[c] = g["naam"]
    except (OSError, KeyError, ValueError):
        print("  [waarschuwing] geen GGD-indeling uit data/jeugd/signalen.json; GGD-regio valt weg")
    return gem, namen, provincies, ggd


def basis_uit(gem, ggd):
    uit = {}
    for g in gem:
        uit[g["code"]] = {"naam": g["naam"], "soort": "gemeente", "provincie": g.get("provincie"),
                          "slug": g.get("slug"), "reeks": {}}
        if g["code"] in ggd:
            uit[g["code"]]["ggdregio"] = ggd[g["code"]]
    return uit


def opgeschoond(uit):
    """Een gebied zonder één waarde valt weg; lege reeksen ook."""
    schoon_uit = {}
    for c, g in uit.items():
        for bak in ("reeks", "trend", "interval"):
            if bak in g:
                g[bak] = {i: r for i, r in g[bak].items() if any(v is not None for v in r.values())}
                if not g[bak]:
                    del g[bak]
        if g.get("reeks") or g.get("trend"):
            schoon_uit[c] = {k: v for k, v in g.items() if v is not None}
    return schoon_uit


def metadata(domein, bron, toelichting, let_op, velden, perioden):
    return {"schema": "sociaal-cijfers/1",
            "metadata": {"gegenereerd_op": VANDAAG, "domein": domein, "bron": bron,
                         "herkomst": "https://opendata.cbs.nl/ODataApi/odata",
                         "toelichting": toelichting, "let_op": let_op,
                         "velden": velden, "perioden": perioden}}


def veld(label, eenheid, richting, d, groep=None):
    v = {"label": label, "eenheid": eenheid, "richting": richting, "duiding": d}
    if groep:
        v["groep"] = groep
    return v


# ── Iv3: kosten per inwoner, uit de lokale Iv3-laag ──────────────────────────
#
# De kosten komen niet van het CBS-OData maar uit data/iv3/ (die laag vult
# scripts/fetch_iv3_gemeenten.py). Hier alleen omgerekend naar euro's per
# inwoner, zodat ze op dezelfde kaart en in dezelfde vergelijking passen als de
# andere cijfers. Een lettervariant (6.71a) telt mee bij zijn taakveld, net
# als naarKlassiek() in app/src/lib/iv3.ts.

IV3 = WORTEL / "data" / "iv3"


def _ouders():
    """Code → oude taakveld, uit data/iv3/taakvelden.json. Vanaf 2023 kregen
    taakvelden lettervarianten (6.71a) en vanaf 2025 nieuwe nummers (6.711,
    6.60, 6.811); elk daarvan wijst met 'ouder' naar het taakveld van vóór de
    splitsing. Zo tellen we over de indelingen heen hetzelfde."""
    try:
        tv = json.loads((IV3 / "taakvelden.json").read_text(encoding="utf-8"))["taakvelden"]
        return {c: v.get("ouder") for c, v in tv.items() if v.get("ouder")}
    except (OSError, KeyError, ValueError):
        return {}


OUDER = None


def hoort_bij(code, tv, ouders=None):
    if code == tv:
        return True
    o = (ouders if ouders is not None else OUDER or {}).get(code)
    if o:
        return o == tv
    return code.startswith(tv) and len(code) == len(tv) + 1 and code[-1].isalpha()


def iv3_som(taakvelden, codes, maat):
    global OUDER
    if OUDER is None:
        OUDER = _ouders()
    gevonden = [d.get(maat) or 0 for c, d in taakvelden.items() if any(hoort_bij(c, t) for t in codes)]
    return sum(gevonden) if gevonden else None


def iv3_kosten(uit, indicatoren):
    """indicatoren: sleutel → (taakvelden, verslagsoort, 'per_inwoner' | 'dekking')."""
    index = json.loads((IV3 / "index.json").read_text(encoding="utf-8"))
    for g in index["gemeenten"]:
        if g["code"] not in uit:
            continue
        try:
            d = json.loads((IV3 / g["bestand"]).read_text(encoding="utf-8"))
        except OSError:
            continue
        for sleutel, (codes, soort, wijze) in indicatoren.items():
            reeks = {}
            for jaar, blok in sorted(d["jaren"].items()):
                tv = (blok.get(soort) or {}).get("taakvelden")
                if not tv:
                    continue
                if wijze == "dekking":
                    l, b = iv3_som(tv, codes, "l"), iv3_som(tv, codes, "b")
                    reeks[f"{jaar}JJ00"] = deel(b, l, 100, 1)
                else:
                    maat = "b" if wijze == "baten" else "l"
                    reeks[f"{jaar}JJ00"] = deel(iv3_som(tv, codes, maat), g["inwoners"].get(jaar), 1000, 0)
            if any(v is not None for v in reeks.values()):
                uit[g["code"]]["reeks"][sleutel] = reeks


def iv3_veld(label, codes, soort, wijze, let_op=None):
    tv = ", ".join(codes)
    if wijze == "dekking":
        d = duiding(f"Baten als percentage van de lasten op taakveld {tv}.",
                    f"Uit de Iv3-{soort} die de gemeente aan het CBS leverde (data/iv3/).", "% van de lasten",
                    "2017–2026", "cbs_iv3_gemeenten", let_op)
        # Een eigen eenheid en geen '%': een dekking kan boven 100 liggen, een aandeel niet.
        return veld(label, "% van de lasten", None, d, groep="kosten")
    d = duiding(f"Lasten op taakveld {tv} per inwoner, uit de {soort}.",
                f"Uit de Iv3-{soort} die de gemeente aan het CBS leverde (data/iv3/), gedeeld door het "
                "aantal inwoners in dat jaar.", "euro per inwoner", "2017–2026", "cbs_iv3_gemeenten",
                let_op or "Toerekening verschilt per gemeente: wat de ene op dit taakveld boekt, staat bij "
                "de andere onder overhead of een ander taakveld.")
    return veld(label, "euro per inwoner", None, d, groep="kosten")


# ── Wmo ──────────────────────────────────────────────────────────────────────

WMO_TYPEN = {"T001024": "", "A019506": "thuis", "A019507": "hbh", "A019509": "hulpmiddelen",
             "A019508": "verblijf"}
WMO_TYPE_LABEL = {"": "Wmo-cliënten", "thuis": "Ondersteuning thuis (begeleiding, dagbesteding)",
                  "hbh": "Hulp bij het huishouden", "hulpmiddelen": "Hulpmiddelen en diensten",
                  "verblijf": "Verblijf en opvang"}
WMO_LEEFTIJD = {"T009002": "", "21600": "75plus", "80202": "60_75", "53630": "30_45"}


def wmo():
    gem, namen, prov, ggd = vergelijkingsgebieden()
    codes = [g["code"] for g in gem] + prov + [NL]
    uit = basis_uit(gem, ggd)
    print("Wmo: 85896NED cliënten per type")
    r = haal_regios(ODATA, "85896NED", "RegioS", codes,
                    "Geslacht eq 'T001038' and KenmerkenVanPersonen eq 'T009002' and substringof('JJ',Perioden)")
    zet_reeks(uit, r, "RegioS", {"wmo_clienten": "WmoClientenPer1000Inwoners_2"}, namen,
              splits=("TypeMaatwerkvoorziening", WMO_TYPEN))
    zet_reeks(uit, r, "RegioS", {"wmo_aantal": "WmoClienten_1"}, namen,
              splits=("TypeMaatwerkvoorziening", {"T001024": ""}))
    print("Wmo: 85896NED cliënten naar leeftijd")
    r = haal_regios(ODATA, "85896NED", "RegioS", codes,
                    "Geslacht eq 'T001038' and TypeMaatwerkvoorziening eq 'T001024' and substringof('JJ',Perioden)")
    zet_reeks(uit, r, "RegioS", {"wmo_leeftijd": "WmoClientenPer1000Inwoners_2"}, namen,
              splits=("KenmerkenVanPersonen", {k: v for k, v in WMO_LEEFTIJD.items() if v}))
    print("Wmo: 86051NED stand, instroom en uitstroom")
    r = haal_regios(ODATA, "86051NED", "RegioS", codes,
                    "TypeMaatwerkvoorziening eq 'T001024' and substringof('JJ',Perioden)")
    zet_reeks(uit, r, "RegioS", {"wmo_voorz_stand": "Stand_1", "wmo_voorz_instroom": "Instroom_2",
                                 "wmo_voorz_uitstroom": "Uitstroom_3"}, namen)
    print("Wmo: 84580NED uitgaven")
    r = haal_regios(ODATA, "84580NED", "RegioS", codes, "substringof('JJ',Perioden)")
    typen = {"T001024": "", "A019506": "thuis", "A019507": "hbh", "A019509": "hulpmiddelen",
             "A019508": "verblijf"}
    zet_reeks(uit, r, "RegioS", {"wmo_uitgaven": "GerealiseerdeUitgavenPer1000Inwoners_4"}, namen,
              splits=("MaatwerkvoorzieningenType", typen))
    zet_reeks(uit, r, "RegioS", {"wmo_begroot": "BegroteUitgavenPer1000Inwoners_2",
                                 "wmo_uitgaven_totaal": "GerealiseerdeUitgaven_3"}, namen,
              splits=("MaatwerkvoorzieningenType", {"T001024": ""}))
    # Uitgaven per cliënt: totaal gerealiseerd (× €1.000) gedeeld door het
    # aantal cliënten in hetzelfde jaar. Afgeleid; staat zo in de duiding.
    for g in uit.values():
        tot, n = g["reeks"].get("wmo_uitgaven_totaal", {}), g["reeks"].get("wmo_aantal", {})
        pc = {p: deel(tot.get(p), n.get(p), 1000, 0) for p in tot}
        if any(v is not None for v in pc.values()):
            g["reeks"]["wmo_per_client"] = pc
    titels = perioden_van(ODATA, "85896NED")
    pd = "2017–2025"
    bron = "cbs_wmo"
    let_op = ("Het aantal cliënten zegt iets over het gebruik, niet over de behoefte of de "
              "kwaliteit. Een gemeente die meer algemene voorzieningen inzet (zonder indicatie), "
              "telt minder maatwerkcliënten.")
    velden = {f"wmo_clienten{'_' + t if t else ''}": veld(
        WMO_TYPE_LABEL[t] + (" per 1.000 inwoners" if not t else ""), "per 1.000 inwoners", None,
        duiding(f"Inwoners met ten minste één Wmo-maatwerkvoorziening{(' van het type ' + WMO_TYPE_LABEL[t].lower()) if t else ''}, per 1.000 inwoners.",
                "Geteld door het CBS uit de Gemeentelijke Monitor Sociaal Domein: de registratie van "
                "toegekende maatwerkvoorzieningen die gemeenten aanleveren.", "per 1.000 inwoners", pd, bron, let_op),
        groep="type" if t else None) for t in WMO_TYPEN.values()}
    velden.update({
        "wmo_aantal": veld("Wmo-cliënten (aantal)", "personen", None, duiding(
            "Aantal inwoners met ten minste één Wmo-maatwerkvoorziening.", "Geteld (CBS, GMSD).",
            "personen", pd, bron, let_op)),
        "wmo_leeftijd_75plus": veld("Cliënten per 1.000 inwoners van 75+", "per 1.000 inwoners 75+", None, duiding(
            "Wmo-cliënten van 75 jaar of ouder per 1.000 inwoners van 75 jaar of ouder.",
            "Geteld (CBS, GMSD), gedeeld door het aantal inwoners in dezelfde leeftijdsgroep.",
            "per 1.000 inwoners 75+", pd, bron,
            "Het grootste deel van de Wmo gaat naar ouderen. Een vergrijzende gemeente heeft "
            "daardoor vanzelf meer cliënten per 1.000 inwoners; dit cijfer haalt dat effect eruit."),
            groep="leeftijd"),
        "wmo_leeftijd_60_75": veld("Cliënten per 1.000 inwoners van 60–75", "per 1.000 inwoners", None, duiding(
            "Wmo-cliënten van 60 tot 75 jaar per 1.000 inwoners in die leeftijd.", "Geteld (CBS, GMSD).",
            "per 1.000 inwoners", pd, bron), groep="leeftijd"),
        "wmo_leeftijd_30_45": veld("Cliënten per 1.000 inwoners van 30–45", "per 1.000 inwoners", None, duiding(
            "Wmo-cliënten van 30 tot 45 jaar per 1.000 inwoners in die leeftijd.", "Geteld (CBS, GMSD).",
            "per 1.000 inwoners", pd, bron), groep="leeftijd"),
        "wmo_voorz_stand": veld("Lopende maatwerkvoorzieningen", "voorzieningen", None, duiding(
            "Aantal Wmo-maatwerkvoorzieningen dat aan het eind van de periode liep.",
            "Geteld (CBS, GMSD, 86051NED).", "voorzieningen", pd, bron,
            "Een cliënt kan meer voorzieningen hebben; dit telt voorzieningen, geen personen.")),
        "wmo_voorz_instroom": veld("Nieuwe voorzieningen in het jaar", "voorzieningen", None, duiding(
            "Maatwerkvoorzieningen die in het jaar zijn gestart.", "Geteld (CBS, GMSD, 86051NED).",
            "voorzieningen", pd, bron)),
        "wmo_voorz_uitstroom": veld("Beëindigde voorzieningen in het jaar", "voorzieningen", None, duiding(
            "Maatwerkvoorzieningen die in het jaar zijn beëindigd.", "Geteld (CBS, GMSD, 86051NED).",
            "voorzieningen", pd, bron)),
        "wmo_begroot": veld("Begrote Wmo-uitgaven per inwoner", "euro per inwoner", None, duiding(
            "Begrote uitgaven aan Wmo-maatwerkvoorzieningen, per inwoner.",
            "Door de gemeente aan het CBS opgegeven (GMSD, 84580NED).", "euro per inwoner", pd, "cbs_wmo_uitgaven")),
        "wmo_uitgaven_totaal": veld("Gerealiseerde Wmo-uitgaven", "× €1.000", None, duiding(
            "Gerealiseerde uitgaven aan Wmo-maatwerkvoorzieningen.", "Door de gemeente opgegeven (84580NED).",
            "× €1.000", pd, "cbs_wmo_uitgaven")),
        "wmo_per_client": veld("Uitgaven per cliënt", "euro per cliënt", None, duiding(
            "Gerealiseerde uitgaven aan maatwerkvoorzieningen gedeeld door het aantal cliënten in hetzelfde jaar.",
            "Afgeleid: 84580NED gedeeld door 85896NED.", "euro per cliënt", pd, "cbs_wmo_uitgaven",
            "Een gemiddelde over heel verschillende voorzieningen: een traplift en beschermd wonen tellen "
            "allebei als één cliënt. Geen kostprijs.")),
    })
    for t in typen.values():
        velden[f"wmo_uitgaven{'_' + t if t else ''}"] = veld(
            ("Gerealiseerde Wmo-uitgaven per inwoner" if not t else WMO_TYPE_LABEL[t]), "euro per inwoner", None,
            duiding(f"Gerealiseerde uitgaven aan {'alle Wmo-maatwerkvoorzieningen' if not t else WMO_TYPE_LABEL[t].lower()}, per inwoner.",
                    "Door de gemeente aan het CBS opgegeven in de Gemeentelijke Monitor Sociaal Domein (84580NED).",
                    "euro per inwoner", pd, "cbs_wmo_uitgaven",
                    "De opgave aan het CBS, niet de jaarrekening: toerekening en volledigheid verschillen "
                    "per gemeente. Voor de jaarrekening zie de Iv3-cijfers op dezelfde pagina."),
            groep="uitgaven_type" if t else None)
    iv3 = {"iv3_wmo": (["6.6", "6.71", "6.81"], "jaarrekening", "per_inwoner"),
           "iv3_wmo_begroot": (["6.6", "6.71", "6.81"], "begroting", "per_inwoner")}
    iv3_kosten(uit, iv3)
    velden["iv3_wmo"] = iv3_veld("Lasten Wmo per inwoner (jaarrekening)", ["6.6", "6.71", "6.81"], "jaarrekening", "per_inwoner",
                                 "Taakveld 6.6 (maatwerkvoorzieningen), 6.71 (maatwerkdienstverlening 18+) en 6.81 "
                                 "(geëscaleerde zorg 18+, waaronder beschermd wonen bij een centrumgemeente). "
                                 "Een centrumgemeente draagt daardoor lasten voor de hele regio. Vanaf 2025 telt de "
                                 "nieuwe indeling mee via het oude taakveld (6.60, 6.711–6.714, 6.791 pgb, 6.91 "
                                 "coördinatie en beleid, 6.811–6.812); de toegang (6.21) niet.")
    velden["iv3_wmo_begroot"] = iv3_veld("Lasten Wmo per inwoner (begroting)", ["6.6", "6.71", "6.81"], "begroting", "per_inwoner")
    titels |= {f"{j}JJ00": str(j) for j in range(2017, 2027)}
    uit = opgeschoond(uit)
    return metadata("wmo", "CBS: Wmo-cliënten (85896NED), Wmo-voorzieningen (86051NED), "
                    "Wmo-uitgaven (84580NED), uit de Gemeentelijke Monitor Sociaal Domein",
                    "Gebruik van en uitgaven aan Wmo-maatwerkvoorzieningen per gemeente, naast de "
                    "provincie en Nederland.", let_op, velden, perioden_meta(uit, titels)) | {"gebieden": uit}


# ── Afval ────────────────────────────────────────────────────────────────────

AFVAL = {"A025448": "totaal", "A025450": "rest", "A025451": "grofrest", "A025454": "gft",
         "A025455": "papier", "A025457": "glas", "A025456": "textiel", "A025458": "kunststof",
         "A025459": "drankenkartons", "A025460": "blik", "A025461": "pmdfractie"}


def afval():
    gem, namen, prov, ggd = vergelijkingsgebieden()
    codes = [g["code"] for g in gem] + prov + [NL]
    uit = basis_uit(gem, ggd)
    print("Afval: 83452NED kg per inwoner")
    filt = "(" + " or ".join(f"Afvalsoort eq '{k}'" for k in AFVAL) + ")"
    r = haal_regios(ODATA, "83452NED", "RegioS", codes, filt)
    tijdelijk = {}
    zet_reeks(tijdelijk, r, "RegioS", {"kg": "HoeveelheidHuishoudelijkAfval_1"}, namen,
              splits=("Afvalsoort", AFVAL))
    for code, t in tijdelijk.items():
        g = gebied(uit, code, namen)
        rs = t["reeks"]
        jaren = sorted({p for s in rs.values() for p in s})
        k = lambda s, p: rs.get(f"kg_{s}", {}).get(p)  # noqa: E731
        for s in ("totaal", "rest", "grofrest", "gft", "papier", "glas", "textiel"):
            g["reeks"][f"afval_{s}"] = {p: k(s, p) for p in jaren}
        # PMD wordt deels als één fractie en deels per soort ingezameld. Samen
        # opgeteld is het vergelijkbaar tussen gemeenten met een ander systeem.
        g["reeks"]["afval_pmd"] = {p: som(k("kunststof", p), k("drankenkartons", p), k("blik", p), k("pmdfractie", p))
                                   for p in jaren}
        g["reeks"]["afval_restafval"] = {p: som(k("rest", p), k("grofrest", p)) if k("rest", p) is not None else None
                                         for p in jaren}
        g["reeks"]["afval_gescheiden"] = {p: gescheiden_pct(k("totaal", p), k("rest", p), k("grofrest", p))
                                          for p in jaren}
    titels = perioden_van(ODATA, "83452NED")
    pd, bron = "2001–2025", "cbs_afval"
    hoe = ("Door de gemeente aan het CBS opgegeven ingezamelde hoeveelheden huishoudelijk afval, "
           "gedeeld door het aantal inwoners op 1 januari.")
    kg = "kg per inwoner"
    toerisme = ("Gemeenten met veel toerisme, recreatiewoningen of bedrijfsafval dat via de "
                "huishoudelijke inzameling loopt, tellen meer kilo per inwoner.")
    velden = {
        "afval_restafval": veld("Restafval (fijn en grof)", kg, "lager", duiding(
            "Huishoudelijk restafval plus grof restafval, per inwoner: wat niet gescheiden is ingezameld.",
            hoe, kg, pd, bron, "Het landelijke VANG-streefdoel (100 kg in 2020, 30 kg in 2025) is een "
            "ambitie, geen wettelijke norm. " + toerisme)),
        "afval_gescheiden": veld("Gescheiden ingezameld", "%", "hoger", duiding(
            "Aandeel van het huishoudelijk afval dat niet als (grof) restafval is ingezameld.",
            "Afgeleid: 1 − (restafval + grof restafval) / totaal huishoudelijk afval.", "%", pd, bron,
            "Benadert het scheidingspercentage van Rijkswaterstaat, maar zonder correctie voor "
            "nascheiding en voor bouw- en sloopafval. Niet één op één vergelijken met die cijfers.")),
        "afval_totaal": veld("Huishoudelijk afval totaal", kg, "lager", duiding(
            "Alle huishoudelijk afval dat de gemeente inzamelde, per inwoner.", hoe, kg, pd, bron, toerisme)),
        "afval_rest": veld("Fijn restafval", kg, "lager", duiding(
            "Huishoudelijk restafval (de grijze container of ondergrondse container), per inwoner.", hoe, kg, pd, bron),
            groep="fractie"),
        "afval_grofrest": veld("Grof restafval", kg, "lager", duiding(
            "Grof huishoudelijk restafval (milieustraat, grofvuil), per inwoner.", hoe, kg, pd, bron), groep="fractie"),
        "afval_gft": veld("GFT", kg, "hoger", duiding(
            "Groente-, fruit- en tuinafval, per inwoner.", hoe, kg, pd, bron,
            "Hoger is beter zolang het uit het restafval komt; een gemeente met veel tuinen haalt "
            "vanzelf meer gft op."), groep="fractie"),
        "afval_papier": veld("Oud papier en karton", kg, "hoger", duiding(
            "Gescheiden ingezameld papier en karton, per inwoner.", hoe, kg, pd, bron), groep="fractie"),
        "afval_glas": veld("Verpakkingsglas", kg, "hoger", duiding(
            "Gescheiden ingezameld verpakkingsglas, per inwoner.", hoe, kg, pd, bron), groep="fractie"),
        "afval_pmd": veld("Plastic, metaal en drankenkartons", kg, "hoger", duiding(
            "Kunststof verpakkingen, blik en drankenkartons, per inwoner.",
            "Opgeteld uit de PMD-fractie en de afzonderlijk ingezamelde soorten, zodat gemeenten met "
            "een ander inzamelsysteem vergelijkbaar zijn.", kg, pd, bron,
            "Bij nascheiding komt PMD uit het restafval en staat het hier niet apart."), groep="fractie"),
        "afval_textiel": veld("Textiel", kg, "hoger", duiding(
            "Gescheiden ingezameld textiel, per inwoner.", hoe, kg, pd, bron), groep="fractie"),
    }
    iv3_kosten(uit, {"iv3_afval_lasten": (["7.3"], "jaarrekening", "per_inwoner"),
                     "iv3_afval_baten_pi": (["7.3"], "jaarrekening", "baten"),
                     "iv3_afval_dekking": (["7.3"], "jaarrekening", "dekking")})
    titels |= {f"{j}JJ00": str(j) for j in range(2017, 2027)}
    velden["iv3_afval_lasten"] = iv3_veld("Lasten afval per inwoner", ["7.3"], "jaarrekening", "per_inwoner")
    velden["iv3_afval_baten_pi"] = iv3_veld("Baten afval per inwoner", ["7.3"], "jaarrekening", "per_inwoner",
                                            "Vooral de afvalstoffenheffing en vergoedingen voor ingezamelde grondstoffen.")
    velden["iv3_afval_baten_pi"]["duiding"]["wat"] = "Baten op taakveld 7.3 per inwoner, uit de jaarrekening."
    velden["iv3_afval_dekking"] = iv3_veld("Kostendekking afval", ["7.3"], "jaarrekening", "dekking",
                                           "Boven of onder 100% zegt niet direct of de heffing te hoog of te laag is: "
                                           "overhead, btw en kwijtschelding staan vaak op andere taakvelden. De toets "
                                           "van art. 229b Gemeentewet hoort in de paragraaf lokale heffingen, niet hier.")
    uit = opgeschoond(uit)
    for g in uit.values():
        g.get("reeks", {}).pop("kg", None)
    return metadata("afval", "CBS: Huishoudelijk afval per gemeente per inwoner (83452NED)",
                    "Ingezameld huishoudelijk afval per inwoner per soort, en het aandeel dat gescheiden "
                    "is ingezameld, naast de provincie en Nederland.", toerisme, velden,
                    perioden_meta(uit, titels)) | {"gebieden": uit}


# ── GGD (inclusie en gezondheid) ─────────────────────────────────────────────

GGD_INCLUSIE = {
    # sleutel: (kolom 50142NED, kolom 50150NED of None, label, richting, wat)
    "eenzaam": ("Eenzaam_23", "Eenzaam_25", "Eenzaam", "lager", "Aandeel 18+ dat zich matig of sterk eenzaam voelt."),
    "sterk_eenzaam": ("SterkEenzaam_24", "SterkEenzaam_26", "Sterk eenzaam", "lager", "Aandeel 18+ dat zich sterk eenzaam voelt."),
    "sociaal_eenzaam": ("SociaalEenzaam_26", "SociaalEenzaam_28", "Sociaal eenzaam", "lager", "Aandeel 18+ dat een breder netwerk mist."),
    "langdurig_beperkt": ("LangdurigBeperkt_3", "LangdurigBeperkt_6", "Langdurig beperkt door gezondheid", "lager",
                          "Aandeel 18+ dat al minstens zes maanden beperkt is in gewone activiteiten door gezondheidsproblemen."),
    "lich_beperking": ("EenOfMeerLichamelijkeBeperkingen_7", "EenOfMeerLichamelijkeBeperkingen_9",
                       "Eén of meer lichamelijke beperkingen", None, "Aandeel 18+ met een beperking in horen, zien of bewegen."),
    "beperking_horen": ("BeperkingInHoren_8", "BeperkingInHoren_10", "Beperking in horen", None, "Aandeel 18+ met een beperking in horen."),
    "beperking_zien": ("BeperkingInZien_9", "BeperkingInZien_11", "Beperking in zien", None, "Aandeel 18+ met een beperking in zien."),
    "beperking_bewegen": ("BeperkingInBewegen_10", "BeperkingInBewegen_12", "Beperking in bewegen", None, "Aandeel 18+ met een beperking in bewegen."),
    "regie": ("MatigVeelRegieOverEigenLeven_22", "MatigVeelRegieOverHetEigenLeven_24", "Regie over het eigen leven", "hoger",
              "Aandeel 18+ met matig tot veel regie over het eigen leven."),
    "sociale_steun": ("SocialeSteun_27", "KrijgtSteunVanAnderen_29", "Krijgt steun van anderen", "hoger",
                      "Aandeel 18+ dat voldoende steun van anderen ervaart."),
    "mantelzorger": ("Mantelzorger_45", "Mantelzorger_30", "Geeft mantelzorg", None,
                     "Aandeel 18+ dat de afgelopen twaalf maanden mantelzorg gaf."),
    "zwaar_mantelzorger": ("ZwaarBelasteMantelzorger_47", None, "Zwaar belaste mantelzorger", "lager",
                           "Aandeel 18+ dat mantelzorg geeft en zich daardoor zwaar of overbelast voelt."),
    "vrijwilligerswerk": ("Vrijwilligerswerk_48", "Vrijwilligerswerk_31", "Doet vrijwilligerswerk", "hoger",
                          "Aandeel 18+ dat vrijwilligerswerk doet."),
    "stress_geld": ("StressDoorGeldzaken_18", None, "Stress door geldzaken", "lager",
                    "Aandeel 18+ dat stress ervaart door geldzaken."),
    "moeite_rondkomen": (None, "MoeiteMetRondkomen_32", "Moeite met rondkomen", "lager",
                         "Aandeel 18+ dat moeite heeft om rond te komen van het huishoudinkomen."),
}
GGD_GEZONDHEID = {
    "goed_ervaren": ("GoedErvarenGezondheid_1", "GoedErvarenGezondheid_4", "Ervaart gezondheid als (zeer) goed", "hoger",
                     "Aandeel 18+ dat de eigen gezondheid goed of zeer goed noemt."),
    "aandoening": ("EenOfMeerLangdurigeAandoeningen_2", "EenOfMeerLangdurigeAandoeningen_5", "Eén of meer langdurige aandoeningen", None,
                   "Aandeel 18+ met minstens één langdurige ziekte of aandoening."),
    "angst_depressie": ("HoogRisicoAngststoornisOfDepressie_15", "HoogRisicoAngststoornisOfDepressie_14",
                        "Hoog risico op angststoornis of depressie", "lager",
                        "Aandeel 18+ met een hoog risico op een angststoornis of depressie (Kessler-10)."),
    "stress": ("HeelVeelStressAfg4Weken_19", "HeelVeelStressAfg4Weken_17", "(Heel) veel stress", "lager",
               "Aandeel 18+ dat de afgelopen vier weken (heel) veel stress ervoer."),
    "overgewicht": ("Overgewicht_28", "Overgewicht_33", "Overgewicht", "lager", "Aandeel 18+ met een BMI van 25 of hoger."),
    "obesitas": ("ErnstigOvergewicht_29", "ErnstigOvergewichtObesitas_34", "Ernstig overgewicht (obesitas)", "lager",
                 "Aandeel 18+ met een BMI van 30 of hoger."),
    "roken": ("RooktTabaksproducten_33", "RooktTabak_35", "Rookt", "lager", "Aandeel 18+ dat rookt."),
    "overmatig_drinken": ("OvermatigeDrinker_37", "OvermatigDrinken_37", "Overmatige drinker", "lager",
                          "Aandeel 18+ dat per week meer dan 14 (vrouwen) of 21 (mannen) glazen drinkt."),
    "beweegrichtlijn": ("VoldoetAanBeweegrichtlijn_42", "VoldoetAanDeBeweegrichtlijn_40", "Voldoet aan de beweegrichtlijn", "hoger",
                        "Aandeel 18+ dat voldoet aan de Beweegrichtlijnen 2017 van de Gezondheidsraad."),
    "sporter": ("WekelijkseSporter_43", "WekelijksSporten_41", "Sport wekelijks", "hoger", "Aandeel 18+ dat minstens wekelijks sport."),
    "langdurig_beperkt": GGD_INCLUSIE["langdurig_beperkt"],
}


def ggd(indicatoren, gem, namen, ggdmap, prov):
    codes_gm = [g["code"] for g in gem]
    ggd_codes = sorted(set(ggdmap.values()))
    uit = basis_uit(gem, ggdmap)
    kol142 = {k: v[0] for k, v in indicatoren.items() if v[0]}
    print("GGD: 50142NED Gezondheidsmonitor 2024")
    r = haal_regios(DERDEN, "50142NED", "RegioS", codes_gm + ggd_codes + [NL],
                    "Persoonskenmerken eq 'T001038'", ["RegioS", "Marges", *kol142.values()])
    zet_interval(uit, r, "RegioS", kol142, namen)
    kol150 = {k: v[1] for k, v in indicatoren.items() if v[1]}
    print("GGD: 50150NED modelschatting 2012–2024, gemeenten")
    r = haal_regios(DERDEN, "50150NED", "WijkenEnBuurten", codes_gm + [NL],
                    "Leeftijd eq '20300' and Marges eq 'MW00000'",
                    ["WijkenEnBuurten", "Perioden", *kol150.values()])
    zet_reeks(uit, r, "WijkenEnBuurten", kol150, namen, sleutel="trend")
    # Een indicator die alleen in de modelschatting bestaat (moeite met
    # rondkomen), krijgt die als kerncijfer, met de bron in de duiding.
    for k, v in indicatoren.items():
        if not v[0] and v[1]:
            for g in uit.values():
                if k in g.get("trend", {}):
                    g["reeks"][k] = dict(g["trend"].pop(k))
    titels = {"2012JJ00": "2012", "2016JJ00": "2016", "2020JJ00": "2020", "2022JJ00": "2022", "2024JJ00": "2024"}
    velden = {}
    for k, (k142, k150, label, richting, wat) in indicatoren.items():
        if k142:
            d = duiding(wat, GGD_HOE, "% van de inwoners van 18+", "2024", "rivm_ggd_2024", GGD_LET_OP)
        else:
            d = duiding(wat, RIVM_HOE, "% van de inwoners van 18+", "2012–2024", "rivm_buurt", RIVM_LET_OP)
        velden[k] = veld(label, "%", richting, d)
        if k142 and k150:
            velden[k]["trend"] = duiding(wat + " Verloop volgens de modelschatting.", RIVM_HOE,
                                         "% van de inwoners van 18+", "2012–2024", "rivm_buurt", RIVM_LET_OP)
    return uit, velden, titels


def laag_inkomen(uit, codes, namen):
    print("Inclusie: 86202NED laag inkomen")
    basis = "KenmerkenVanHuishoudens eq '1050010' and InkomensgrensHuishouden eq '1050290'"
    for duur, ind in (("A028721", "laag_inkomen"), ("A028724", "laag_inkomen_lang")):
        r = haal_regios(ODATA, "86202NED", "RegioS", codes, f"{basis} and DuurInkomenspositie eq '{duur}'",
                        ["RegioS", "Perioden", "ParticuliereHuishoudensRelatief_4"])
        zet_reeks(uit, r, "RegioS", {ind: "ParticuliereHuishoudensRelatief_4"}, namen)
    r = haal_regios(ODATA, "86202NED", "RegioS", codes,
                    "KenmerkenVanHuishoudens eq '1050010' and InkomensgrensHuishouden eq 'A043008' "
                    "and DuurInkomenspositie eq 'A028721'", ["RegioS", "Perioden", "ParticuliereHuishoudensRelatief_4"])
    zet_reeks(uit, r, "RegioS", {"sociaal_minimum_120": "ParticuliereHuishoudensRelatief_4"}, namen)


def inclusie():
    gem, namen, prov, ggdmap = vergelijkingsgebieden()
    uit, velden, titels = ggd(GGD_INCLUSIE, gem, namen, ggdmap, prov)
    laag_inkomen(uit, [g["code"] for g in gem] + prov + [NL], namen)
    titels |= {f"{j}JJ00": str(j) for j in range(2011, 2026)}
    ink = "cbs_laag_inkomen"
    velden |= {
        "laag_inkomen": veld("Huishoudens met een laag inkomen", "%", "lager", duiding(
            "Aandeel particuliere huishoudens met een inkomen onder de lage-inkomensgrens.",
            "Geteld door het CBS uit de inkomensregistraties (86202NED).", "% van de huishoudens", "2011–2024", ink,
            "Studentenhuishoudens en huishoudens met alleen een inkomen uit vermogen tellen niet mee.")),
        "laag_inkomen_lang": veld("Langdurig laag inkomen (4 jaar+)", "%", "lager", duiding(
            "Aandeel huishoudens dat vier jaar of langer onder de lage-inkomensgrens zit.",
            "Geteld door het CBS (86202NED).", "% van de huishoudens", "2011–2024", ink)),
        "sociaal_minimum_120": veld("Inkomen tot 120% van het sociaal minimum", "%", "lager", duiding(
            "Aandeel huishoudens met een inkomen tot 120% van het sociaal minimum, de grens die veel "
            "gemeenten voor minimaregelingen gebruiken.", "Geteld door het CBS (86202NED).",
            "% van de huishoudens", "2011–2024", ink,
            "De eigen gemeentelijke grens kan anders liggen (110%, 130%).")),
    }
    uit = opgeschoond(uit)
    return metadata("inclusie", "RIVM, GGD'en en CBS: Gezondheidsmonitor Volwassenen en Ouderen 2024 "
                    "(50142NED), Gezondheid per wijk en buurt 2012–2024 (50150NED); CBS: laag en langdurig "
                    "laag inkomen (86202NED)",
                    "Meedoen in de samenleving: eenzaamheid, beperkingen, regie, mantelzorg, "
                    "vrijwilligerswerk en een laag inkomen, per gemeente naast GGD-regio en Nederland.",
                    "Signalen over meedoen, geen totaalscore. Niet optellen en niet tot één index "
                    "samenvoegen.", velden, perioden_meta(uit, titels)) | {"gebieden": uit}


NABIJ = {"afstand_huisarts": ("AfstandTotHuisartsenpraktijk_1", "AfstandTotHuisartsenpraktijk_5", "Huisartsenpraktijk"),
         "afstand_hap": ("AfstandTotHuisartsenpost_5", "AfstandTotHuisartsenpost_9", "Huisartsenpost"),
         "afstand_apotheek": ("AfstandTotApotheek_6", "AfstandTotApotheek_10", "Apotheek"),
         "afstand_ziekenhuis": ("AfstandTotZiekenhuis_11", "AfstandTotZiekenhuis_15", "Ziekenhuis (excl. buitenpolikliniek)")}
# Fysiotherapeut en consultatiebureau staan ook in de tabel, maar het CBS
# publiceert ze sinds 2012 en 2006 niet meer: er is geen actuele reeks.


def nabij_duiding(naam, pd):
    return duiding(f"Gemiddelde afstand over de weg van alle inwoners tot de dichtstbijzijnde {naam.lower()}.",
                   "Berekend door het CBS uit de adressen van inwoners en de locaties van voorzieningen.",
                   "km", pd, "cbs_nabijheid",
                   "Een gemiddelde: in het buitengebied wonen inwoners verder weg dan het cijfer zegt. "
                   "Afstand zegt niets over wachttijd of beschikbaarheid.")


def gezondheid():
    gem, namen, prov, ggdmap = vergelijkingsgebieden()
    uit, velden, titels = ggd(GGD_GEZONDHEID, gem, namen, ggdmap, prov)
    codes = [g["code"] for g in gem] + prov + [NL]
    print("Gezondheid: 80305ned nabijheid zorg")
    kol = {k: v[0] for k, v in NABIJ.items()}
    r = haal_regios(ODATA, "80305ned", "RegioS", codes, "substringof('JJ',Perioden)", ["RegioS", "Perioden", *kol.values()])
    zet_reeks(uit, r, "RegioS", kol, namen)
    titels |= perioden_van(ODATA, "80305ned")
    for k, v in NABIJ.items():
        velden[k] = veld(f"Afstand tot {v[2].lower()}", "km", "lager", nabij_duiding(v[2], "2006–2025"), groep="nabijheid")
    iv3_kosten(uit, {"iv3_volksgezondheid": (["7.1"], "jaarrekening", "per_inwoner")})
    velden["iv3_volksgezondheid"] = iv3_veld("Lasten volksgezondheid per inwoner", ["7.1"], "jaarrekening", "per_inwoner",
                                             "Taakveld 7.1: vooral de bijdrage aan de GGD en de jeugdgezondheidszorg. "
                                             "Zegt weinig over de zorg zelf, die niet via de gemeente loopt.")
    titels |= {f"{j}JJ00": str(j) for j in range(2017, 2027)}
    uit = opgeschoond(uit)
    return metadata("gezondheid", "RIVM, GGD'en en CBS: Gezondheidsmonitor Volwassenen en Ouderen 2024 "
                    "(50142NED), Gezondheid per wijk en buurt 2012–2024 (50150NED); CBS: Nabijheid "
                    "voorzieningen (80305ned)",
                    "Hoe gezond inwoners zich voelen en leven, en hoe ver de eerste zorg weg is, per "
                    "gemeente naast GGD-regio en Nederland.", GGD_LET_OP, velden,
                    perioden_meta(uit, titels)) | {"gebieden": uit}


# ── Geometrie ────────────────────────────────────────────────────────────────

def gemeentegrenzen():
    gem = iv3_gemeenten()
    codes = {g["code"] for g in gem}
    print("Kaart: PDOK gemeentegrenzen 2025 (gegeneraliseerd)")
    feats = []
    url = PDOK_GEMEENTEN + "&count=1000"
    d = get_json(url)
    for f in d["features"]:
        code = f["properties"]["statcode"]
        if code in codes:
            feats.append({"type": "Feature", "properties": {"code": code, "naam": f["properties"]["statnaam"]},
                          "geometry": vereenvoudig_geo(f["geometry"], 0.0008, 4)})
    ontbreekt = codes - {f["properties"]["code"] for f in feats}
    if ontbreekt:
        print(f"  [waarschuwing] geen grens voor {sorted(ontbreekt)}")
    return {"schema": "sociaal-gemeenten/1",
            "metadata": {"gegenereerd_op": VANDAAG, "bron": "pdok_gemeenten",
                         "toelichting": "Gemeentegrenzen 2025 (CBS-gebiedsindelingen via PDOK), vereenvoudigd tot ca. 90 m."},
            "type": "FeatureCollection", "features": sorted(feats, key=lambda f: f["properties"]["code"])}


# ── Buurtcijfers per dashboardgemeente ───────────────────────────────────────

# Onder dit aantal inwoners toont de buurtkaart geen cijfers (zie buurtcijfers()).
MIN_INWONERS = 200

BUURT_VELDEN = {
    # sleutel: (label, eenheid, richting, domein, bron, peildatum, wat)
    "wmo_relatief": ("Wmo-cliënten per 1.000 inwoners", "per 1.000", None, "wmo", "cbs_kwb", "2024",
                     "Inwoners met een Wmo-maatwerkvoorziening, per 1.000 inwoners van de buurt."),
    "pct_65plus": ("Inwoners van 65 jaar of ouder", "%", None, "wmo", "cbs_kwb", "2024",
                   "Aandeel inwoners van 65 jaar of ouder."),
    "pct_eenpersoons": ("Eenpersoonshuishoudens", "%", None, "inclusie", "cbs_kwb", "2024",
                        "Aandeel eenpersoonshuishoudens van alle huishoudens."),
    # Arbeidsmarkt per buurt. UWV splitst niet uit naar buurt; het
    # CBS wel, als personen met een uitkering. Per 1.000 inwoners, zodat
    # buurten van verschillende grootte naast elkaar kunnen.
    "bijstand_relatief": ("Bijstand per 1.000 inwoners", "per 1.000", None, "arbeid", "cbs_kwb", "2024",
                          "Inwoners met een bijstandsuitkering, per 1.000 inwoners van de buurt."),
    "ww_relatief": ("WW per 1.000 inwoners", "per 1.000", None, "arbeid", "cbs_kwb", "2024",
                    "Inwoners met een WW-uitkering, per 1.000 inwoners van de buurt."),
    "ao_relatief": ("Arbeidsongeschiktheid per 1.000 inwoners", "per 1.000", None, "arbeid", "cbs_kwb", "2024",
                    "Inwoners met een arbeidsongeschiktheidsuitkering (WIA, WAO, Wajong), per 1.000 inwoners van de buurt."),
}
# De uitkeringen komen als aantallen, door het CBS afgerond op tientallen.
# Per 1.000 inwoners erft die afronding: bij 400 inwoners is één tiental al 25.
UITKERING_LET_OP = ("Het CBS rondt het aantal personen met een uitkering af op tientallen; het cijfer "
                    "per 1.000 inwoners is daaruit berekend en dus grof bij kleine buurten. Kleine buurten "
                    "krijgen geen cijfer: grijs betekent onbekend, niet nul. Het gaat om uitkeringen, niet "
                    "om werkloosheid: wie geen recht heeft op een uitkering, telt niet mee.")
# Beperking in bewegen staat niet in de buurtschatting van 2024 (alle cellen leeg).
BUURT_GGD = ["eenzaam", "sterk_eenzaam", "langdurig_beperkt", "moeite_rondkomen",
             "mantelzorger", "vrijwilligerswerk", "regie", "goed_ervaren", "angst_depressie", "overgewicht",
             "roken", "beweegrichtlijn", "stress"]


def buurtvelden():
    """Label, eenheid en verantwoording per buurtcijfer; ook voor fetch_buurten.py."""
    velden = {k: {"label": v[0], "eenheid": v[1], "richting": v[2], "domein": v[3],
                  "duiding": duiding(v[6], "Geteld door het CBS (Kerncijfers wijken en buurten 2024, 85984NED).",
                                     v[1], v[5], v[4],
                                     UITKERING_LET_OP if v[3] == "arbeid" else
                                     "Kleine buurten krijgen geen cijfer: grijs betekent onbekend, niet nul.")}
              for k, v in BUURT_VELDEN.items()}
    for k in BUURT_GGD:
        _, _, label, richting, wat = GGD_INCLUSIE.get(k) or GGD_GEZONDHEID[k]
        dom = "inclusie" if k in GGD_INCLUSIE and k not in ("langdurig_beperkt",) else "gezondheid"
        if k in ("langdurig_beperkt", "eenzaam"):
            dom = "beide"
        velden[k] = {"label": label, "eenheid": "%", "richting": richting, "domein": dom,
                     "duiding": duiding(wat, RIVM_HOE, "% van de inwoners van 18+", "2024", "rivm_buurt", RIVM_LET_OP)}
    for k, v in NABIJ.items():
        velden[k] = {"label": f"Afstand tot {v[2].lower()}", "eenheid": "km", "richting": "lager",
                     "domein": "gezondheid", "duiding": nabij_duiding(v[2], "2024")}
    return velden


def buurtcijfers(slug, code):
    print(f"Buurten: {slug} ({code})")
    # Ongecodeerd: get_json codeert de hele URL zelf.
    flt = (f"<Filter><PropertyIsEqualTo><PropertyName>gemeentecode</PropertyName>"
           f"<Literal>{code}</Literal></PropertyIsEqualTo></Filter>")
    geo = get_json(PDOK_BUURTEN + flt)
    buurten = {}
    for f in geo["features"]:
        p = f["properties"]
        if p.get("water") == "JA":
            continue
        buurten[p["buurtcode"]] = {"type": "Feature", "geometry": vereenvoudig_geo(f["geometry"], 0.00012, 5),
                                   "properties": {"code": p["buurtcode"], "naam": p["buurtnaam"],
                                                  "inwoners": p.get("aantalInwoners") if (p.get("aantalInwoners") or 0) >= 0 else None,
                                                  "w": {}}}
    nr = code[2:]
    alle = [*buurten, code]

    def binnen(rijen, veld_):
        """Alleen rijen van deze gemeente: substringof vangt ook BU1926‘0351’."""
        return [r for r in rijen if r[veld_].strip() == code or r[veld_].strip() in buurten]

    gemeente = {}

    def zet(c, k, v):
        if c == code:
            gemeente[k] = v
        elif c in buurten:
            buurten[c]["properties"]["w"][k] = v

    r = binnen(haal(ODATA, "85984NED", f"substringof('{nr}',WijkenEnBuurten)",
                    ["WijkenEnBuurten", "AantalInwoners_5", "k_65JaarOfOuder_12", "HuishoudensTotaal_29",
                     "Eenpersoonshuishoudens_30", "WmoClientenRelatief_94",
                     "PersonenPerSoortUitkeringBijstand_87", "PersonenPerSoortUitkeringAO_88",
                     "PersonenPerSoortUitkeringWW_89"]), "WijkenEnBuurten")
    for x in r:
        c = x["WijkenEnBuurten"].strip()
        zet(c, "wmo_relatief", x["WmoClientenRelatief_94"])
        zet(c, "pct_65plus", deel(x["k_65JaarOfOuder_12"], x["AantalInwoners_5"], 100, 0))
        zet(c, "pct_eenpersoons", deel(x["Eenpersoonshuishoudens_30"], x["HuishoudensTotaal_29"], 100, 0))
        zet(c, "bijstand_relatief", deel(x["PersonenPerSoortUitkeringBijstand_87"], x["AantalInwoners_5"], 1000, 0))
        zet(c, "ww_relatief", deel(x["PersonenPerSoortUitkeringWW_89"], x["AantalInwoners_5"], 1000, 0))
        zet(c, "ao_relatief", deel(x["PersonenPerSoortUitkeringAO_88"], x["AantalInwoners_5"], 1000, 0))
    kol = {k: (GGD_INCLUSIE.get(k) or GGD_GEZONDHEID[k])[1] for k in BUURT_GGD}
    r = binnen(haal(DERDEN, "50150NED", f"substringof('{nr}',WijkenEnBuurten) and Leeftijd eq '20300' "
                    "and Marges eq 'MW00000' and Perioden eq '2024JJ00'", ["WijkenEnBuurten", *kol.values()]),
               "WijkenEnBuurten")
    for x in r:
        for k, c_ in kol.items():
            zet(x["WijkenEnBuurten"].strip(), k, x[c_])
    kol = {k: v[1] for k, v in NABIJ.items()}
    r = binnen(haal(ODATA, "86134NED", f"substringof('{nr}',WijkenEnBuurten)", ["WijkenEnBuurten", *kol.values()]),
               "WijkenEnBuurten")
    for x in r:
        for k, c_ in kol.items():
            zet(x["WijkenEnBuurten"].strip(), k, x[c_])

    velden = buurtvelden()
    # Kleine buurten: geen cijfers.
    # Het CBS en het RIVM publiceren ze, maar bij minder dan MIN_INWONERS
    # inwoners zegt "80 per 1.000" iets over een handvol herkenbare mensen.
    # De buurt blijft op de kaart staan, grijs, met de reden in de legenda.
    klein = 0
    for b in buurten.values():
        n = b["properties"].get("inwoners")
        if n is not None and n < MIN_INWONERS:
            b["properties"]["w"] = {}
            b["properties"]["klein"] = True
            klein += 1
    # Een buurt zonder geometrie (water, opgeheven) of zonder één cijfer valt
    # weg, behalve een kleine buurt: die blijft als grijs vlak zichtbaar.
    feats = [b for b in buurten.values()
             if b["properties"].get("klein") or any(v is not None for v in b["properties"]["w"].values())]
    return {"schema": "buurtcijfers/1",
            "metadata": {"gegenereerd_op": VANDAAG, "indeling": 2024, "min_inwoners": MIN_INWONERS,
                         "bron": "CBS: Kerncijfers wijken en buurten 2024 (85984NED), Nabijheid voorzieningen 2024 "
                                 "(86134NED); RIVM: Gezondheid per wijk en buurt 2024 (50150NED); "
                                 "PDOK: CBS wijk- en buurtkaart 2024",
                         "toelichting": "Openbare cijfers per buurt, buurtindeling 2024.",
                         "velden": velden},
            "gemeente": {"code": code, "waarden": gemeente},
            "type": "FeatureCollection", "features": sorted(feats, key=lambda f: f["properties"]["code"])}


# ── Schrijven ────────────────────────────────────────────────────────────────

DOMEINEN = {"wmo": wmo, "afval": afval, "inclusie": inclusie, "gezondheid": gezondheid}


def compact(data):
    """GeoJSON op één regel per feature: leesbaar in een diff, klein genoeg."""
    feats = data.pop("features")
    kop = json.dumps(data, ensure_ascii=False, indent=1)[:-2]
    regels = [" " + json.dumps(f, ensure_ascii=False, separators=(",", ":")) for f in feats]
    return kop + ',\n "features": [\n' + ",\n".join(regels) + "\n ]\n}\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--toon", action="store_true", help="niets schrijven, alleen tonen")
    ap.add_argument("--zelftest", action="store_true")
    ap.add_argument("--alleen", default="", help="komma-lijst: wmo,afval,inclusie,gezondheid,kaart,buurten")
    ap.add_argument("--gemeente", action="append", metavar="SLUG",
                    help="buurten alleen voor deze dashboardgemeente(n); de andere buurtbestanden blijven staan")
    a = ap.parse_args()
    if a.zelftest:
        zelftest()
        return
    keuze = set(filter(None, a.alleen.split(","))) or {*DOMEINEN, "kaart", "buurten"}
    bestanden = {}
    for naam, maak in DOMEINEN.items():
        if naam in keuze:
            bestanden[UIT / f"{naam}.json"] = naar_tekst(maak())
    if "kaart" in keuze:
        bestanden[UIT / "gemeenten.json"] = compact(gemeentegrenzen())
    if "buurten" in keuze:
        index = json.loads((GEMEENTEN_DIR / "index.json").read_text(encoding="utf-8"))
        codes = {g.get("slug"): g["code"] for g in iv3_gemeenten() if g.get("slug")}
        gekozen = set(a.gemeente or [])
        onbekend = gekozen - {g["slug"] for g in index["gemeenten"]}
        if onbekend:
            raise SystemExit(f"--gemeente: {sorted(onbekend)} niet in data/gemeenten/index.json")
        for g in index["gemeenten"]:
            if gekozen and g["slug"] not in gekozen:
                continue
            code = codes.get(g["slug"])
            if not code:
                print(f"  [waarschuwing] geen CBS-code voor {g['slug']}; buurten overgeslagen")
                continue
            bestanden[GEMEENTEN_DIR / g["slug"] / "buurtcijfers.json"] = compact(buurtcijfers(g["slug"], code))
    for pad, tekst in bestanden.items():
        kb = len(tekst.encode()) / 1024
        if a.toon:
            print(f"(zou schrijven) {pad.relative_to(WORTEL)}  {kb:.0f} kB")
            continue
        pad.parent.mkdir(parents=True, exist_ok=True)
        pad.write_text(tekst, encoding="utf-8")
        print(f"geschreven: {pad.relative_to(WORTEL)}  {kb:.0f} kB")


if __name__ == "__main__":
    main()
