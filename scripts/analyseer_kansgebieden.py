#!/usr/bin/env python3
"""
Analyse: waar vallen UPLG-opgaven samen op landbouwgrond?
    → data/stikstof/kansgebieden/<slug>.json en <slug>.geojson

De eerste vraag bij een gebiedsproces is niet "welke opgaven zijn er" maar
"waar beginnen we". Dit script legt een raster van 500 bij 500 meter over de
gemeente en haar buren en telt per cel hoeveel verschillende opgaven er op of
tegen landbouwgrond liggen. Aaneengesloten cellen met drie of meer opgaven
vormen samen een kansrijk gebied. Levert dat in een gemeente geen gebied op dat
groot genoeg is om te tonen, dan rekent het script daar met twee opgaven; de
gebruikte drempel staat in de uitvoer.

    python3 scripts/analyseer_kansgebieden.py
    python3 scripts/analyseer_kansgebieden.py --gemeente de-bilt

Eerst draaien: scripts/fetch_landbouw_percelen.py (ook voor de buren).

WAT ER GETELD WORDT
    Zes opgaven uit de UPLG-kaarten van de provincie:
      beekdal            zoekgebied waterberging / natuurlijke laagte
      nnn                Natuurnetwerk Nederland
      groene_contour     groene contour
      essentieel         essentiële percelen natuur (met en zonder schadeloosstelling)
      verdroging         verdrogingsgevoelige natuur
      drinkwater         waterwingebied en grondwaterbeschermingsgebied
    Een opgave telt in een cel als de kaartlaag minstens 4% van de cel beslaat
    (één van 25 steekpunten). Een cel doet alleen mee met minstens 2 hectare
    landbouwgrond: zonder landbouw is er geen gesprek met een boer te voeren.

    NIET meegeteld: het toestroomgebied van de beken (dat is vrijwel alles) en
    de kansenkaart VHR (vier vlakken van duizenden hectares). Een laag die
    overal ligt, onderscheidt niets.

WAT HET IS EN WAT NIET
    Een rekenregel om het gesprek te richten, geen beleid en geen begrenzing.
    De provincie heeft deze gebieden niet aangewezen; de drempels (500 m, drie
    opgaven, 2 ha) zijn keuzes van dit script en staan in de uitvoer. Buiten
    de provincie Utrecht (bijvoorbeeld een buur in Gelderland of Noord-Holland)
    bestaan de UPLG-kaarten niet: daar
    telt het raster nul opgaven, en dat betekent "niet gekarteerd", niet
    "geen opgave". De uitvoer zegt dat erbij.

    Er komt geen bedrijf of eigenaar in voor: alleen hectares per soort grond
    per cel, opgeteld uit de open BRP.

HET RASTER: VAST, IN RIJKSDRIEHOEKSMETING
    De cellen liggen in RD New (EPSG:28992) op veelvouden van 500 meter, met
    de oorsprong in RD 0,0: cel (i, j) is x van 500·i tot 500·(i+1) en y van
    500·j tot 500·(j+1). Dat raster hangt niet af van de regio. Tot 29-11-2026
    begon het raster op de hoek van de percelen in de regio, en schoof het mee
    zodra er een buur bijkwam (zo viel Voskuilen in Woudenberg af). Nu is
    dezelfde cel in elke gemeente-analyse dezelfde plek, en ligt elke cel
    precies 500 bij 500 meter op de grond.

    De data is WGS84 (lon/lat). De omrekening RD ↔ WGS84 gebruikt de
    benaderingsreeksen van Schreutelkamp en Strang van Hees (nauwkeurig tot
    ongeveer een meter, ruim genoeg voor cellen van 500 m). --zelftest toetst
    ze tegen het Amersfoort-referentiepunt en vier adressen waarvan de PDOK
    Locatieserver beide coördinaten geeft, en toetst dat het raster niet
    verschuift als de regio groter wordt.

    python3 scripts/analyseer_kansgebieden.py --zelftest

Alleen de standaardbibliotheek.
"""
import argparse
import json
import math
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_landbouw_percelen import (  # noqa: E402
    dashboardgemeenten, gemeente_pdok, buren_van, haal, ringen, in_vlak, zwaartepunt, UPLG_PROVINCIE,
)
from fetch_uplg_kaarten import (  # noqa: E402
    DIENST, LAGEN, PROGRAMMAS, ZH_OGC, ZH_LAGEN, controleer_lagen, controleer_zh, ogc_items, eigenschap,
)

WORTEL = Path(__file__).parent.parent
PERCELEN = WORTEL / "data" / "stikstof" / "percelen"
UITVOER = WORTEL / "data" / "stikstof" / "kansgebieden"

CEL_M = 500                   # celgrootte in meters, in RD New (EPSG:28992)
RASTER_OORSPRONG_RD = (0, 0)  # cellen op veelvouden van CEL_M vanaf RD 0,0
MIN_LANDBOUW_HA = 2.0
MIN_OPGAVEN = 3
DREMPELS = (MIN_OPGAVEN, 2)    # de tweede alleen als de eerste in de gemeente geen toonbaar gebied oplevert
STEEK = 5                     # 5 × 5 steekpunten per cel
MAX_GEBIEDEN = 6
MIN_DEELBAAR_HA = 40.0        # daaronder is een gebied zo groot als een paar bedrijven: niet om buiten te delen
MIN_EIGEN_HA = 5.0            # zoveel landbouwgrond in de eigen gemeente, anders is het een gebied van de buren

# opgave → (label, [(uplg-laag, onderverdelingen of None voor alles)])
OPGAVEN = {
    "beekdal": ("Beekdal en waterberging", [("waterberging", None)]),
    "nnn": ("Natuurnetwerk (NNN)", [("nnn", None)]),
    "groene_contour": ("Groene contour", [("groene_contour", None)]),
    "essentieel": ("Essentiële percelen natuur", [("essentieel", None), ("essentieel_schadeloos", None)]),
    "verdroging": ("Verdrogingsgevoelige natuur", [("verdroging", None)]),
    "drinkwater": ("Drinkwaterbescherming", [("grondwaterbescherming", {"Waterwingebied", "Grondwaterbeschermingsgebied"})]),
}
# Per provincie de opgaven die in de telling meegaan. De drempel van drie
# opgaven is op de zes Utrechtse gezet; een andere provincie heeft andere
# kaarten (Zuid-Holland kent geen groene contour of essentiële percelen), en
# welke van die kaarten een 'opgave' zijn is een keuze die niet in dit script
# hoort te worden verzonnen. Een provincie zonder set hier krijgt geen analyse
# en dus geen bestand; de pagina zegt dan 'nog geen gegevens'.
#
# Zuid-Holland: vastgesteld op 03-12-2026. Vier
# kaarten uit de ZH-PLG-set van fetch_uplg_kaarten.py. Let op: 'NNN nog te
# verwerven of in te richten' ligt binnen het NNN, dus een cel daar telt twee
# opgaven; dat hoort bij de bevestigde set. Een provincie met een status in
# OPGAVENSET_STATUS (nog een voorstel) krijgt dat mee in de uitvoer.
OPGAVEN_ZH = {
    "nnn": ("Natuurnetwerk (NNN)", [("nnn", None)]),
    "nnn_te_verwerven": ("NNN nog te verwerven of in te richten", [("nnn_te_verwerven", None)]),
    "weidevogel": ("Belangrijk en kansrijk weidevogelgebied", [("weidevogel", None)]),
    "drinkwater": ("Drinkwaterbescherming", [("grondwaterbescherming", None)]),
}
OPGAVEN_PER_PROVINCIE = {"Utrecht": OPGAVEN, "Zuid-Holland": OPGAVEN_ZH}
NIET_MEEGETELD = {
    "Utrecht": ["Toestroomgebied beken (beslaat vrijwel alles)", "Kansenkaart VHR (te grofmazig)"],
    "Zuid-Holland": ["Zoekgebied agrarisch natuurbeheer (beslaat vrijwel alle landbouwgrond)",
                     "ZH-PLG deel- en kerngebieden (een indeling, geen opgave)",
                     "Natura 2000 stikstofgevoelig (niet in de set)"],
}
OPGAVENSET_STATUS = {
    "Utrecht": None,
    "Zuid-Holland": None,  # bevestigd 03-12-2026
}


# ── RD New ↔ WGS84 ──────────────────────────────────────────────────────
# Benaderingsreeksen van Schreutelkamp en Strang van Hees rond het
# referentiepunt Amersfoort (RD 155000, 463000 = 52.15517440 N, 5.38720621 O).
# Nauwkeurig tot ongeveer een meter binnen Nederland.
RD_X0, RD_Y0 = 155000.0, 463000.0
RD_PHI0, RD_LAM0 = 52.15517440, 5.38720621
# (p, q, coëfficiënt): dX^p · dY^q, dX en dY in eenheden van 100 km
_RD_NAAR_PHI = ((0, 1, 3235.65389), (2, 0, -32.58297), (0, 2, -0.24750), (2, 1, -0.84978),
                (0, 3, -0.06550), (2, 2, -0.01709), (1, 0, -0.00738), (4, 0, 0.00530),
                (2, 3, -0.00039), (4, 1, 0.00033), (1, 1, -0.00012))
_RD_NAAR_LAM = ((1, 0, 5260.52916), (1, 1, 105.94684), (1, 2, 2.45656), (3, 0, -0.81885),
                (1, 3, 0.05594), (3, 1, -0.05607), (0, 1, 0.01199), (3, 2, -0.00256),
                (1, 4, 0.00128), (0, 2, 0.00022), (2, 0, -0.00022), (5, 0, 0.00026))
# (p, q, coëfficiënt): dφ^p · dλ^q, dφ en dλ in eenheden van 10.000 boogseconden
_WGS_NAAR_X = ((0, 1, 190094.945), (1, 1, -11832.228), (2, 1, -114.221), (0, 3, -32.391),
               (1, 0, -0.705), (3, 1, -2.340), (1, 3, -0.608), (0, 2, -0.008), (2, 3, 0.148))
_WGS_NAAR_Y = ((1, 0, 309056.544), (0, 2, 3638.893), (2, 0, 73.077), (1, 2, -157.984),
               (3, 0, 59.788), (0, 1, 0.433), (2, 2, -6.439), (1, 1, -0.032), (0, 4, 0.092),
               (1, 4, -0.054))


def rd_naar_wgs(x: float, y: float) -> tuple[float, float]:
    """RD New (x, y in meters) → (lon, lat) in graden."""
    dx, dy = (x - RD_X0) * 1e-5, (y - RD_Y0) * 1e-5
    phi = RD_PHI0 + sum(k * dx ** p * dy ** q for p, q, k in _RD_NAAR_PHI) / 3600
    lam = RD_LAM0 + sum(k * dx ** p * dy ** q for p, q, k in _RD_NAAR_LAM) / 3600
    return lam, phi


def wgs_naar_rd(lon: float, lat: float) -> tuple[float, float]:
    """(lon, lat) in graden → RD New (x, y in meters)."""
    dphi, dlam = 0.36 * (lat - RD_PHI0), 0.36 * (lon - RD_LAM0)
    x = RD_X0 + sum(k * dphi ** p * dlam ** q for p, q, k in _WGS_NAAR_X)
    y = RD_Y0 + sum(k * dphi ** p * dlam ** q for p, q, k in _WGS_NAAR_Y)
    return x, y


def cel_van(lon: float, lat: float) -> tuple[int, int]:
    """De vaste RD-cel waar een punt in valt: (i, j) met x in [500·i, 500·(i+1))."""
    x, y = wgs_naar_rd(lon, lat)
    return math.floor((x - RASTER_OORSPRONG_RD[0]) / CEL_M), math.floor((y - RASTER_OORSPRONG_RD[1]) / CEL_M)


def cel_punt(i: int, j: int, fx: float, fy: float) -> tuple[float, float]:
    """(lon, lat) van een punt in cel (i, j); fx en fy van 0 tot 1 binnen de cel."""
    return rd_naar_wgs(RASTER_OORSPRONG_RD[0] + (i + fx) * CEL_M, RASTER_OORSPRONG_RD[1] + (j + fy) * CEL_M)


def vierkant(i: int, j: int) -> list[list[float]]:
    """De cel als gesloten ring in lon/lat (linksonder, rechtsonder, rechtsboven, linksboven)."""
    hoeken = [cel_punt(i, j, fx, fy) for fx, fy in ((0, 0), (1, 0), (1, 1), (0, 1), (0, 0))]
    return [[round(a, 5), round(b, 5)] for a, b in hoeken]


def indeel(punten: list[tuple]) -> tuple[list[tuple[int, int]], tuple[float, float, float, float]]:
    """De vaste RD-cel van elk punt (lon, lat, ...), en het omhullende vlak
    (lon/lat) voor de UPLG-lagen: alle cellen met een punt, plus één cel marge.
    De cel van een punt hangt alleen van dat punt af, niet van de rest van de regio."""
    ks = [cel_van(p[0], p[1]) for p in punten]
    i0, j0 = min(k[0] for k in ks) - 1, min(k[1] for k in ks) - 1
    i1, j1 = max(k[0] for k in ks) + 1, max(k[1] for k in ks) + 1
    hoeken = [cel_punt(i, j, 0, 0) for i in (i0, i1 + 1) for j in (j0, j1 + 1)]
    env = (min(h[0] for h in hoeken), min(h[1] for h in hoeken), max(h[0] for h in hoeken), max(h[1] for h in hoeken))
    return ks, env


def haal_laag(lid: int, env: tuple) -> list[dict]:
    q = {
        "where": "1=1", "geometry": ",".join(f"{v:.5f}" for v in env),
        "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
        "outFields": "onderverdeling", "returnGeometry": "true", "outSR": 4326,
        "maxAllowableOffset": 0.00005, "geometryPrecision": 5, "f": "geojson",
    }
    uit, offset = [], 0
    while True:
        d = haal(f"{DIENST}/{lid}/query?{urllib.parse.urlencode({**q, 'resultOffset': offset, 'resultRecordCount': 1000})}")
        feats = d.get("features", [])
        uit += feats
        meer = d.get("exceededTransferLimit") or (d.get("properties") or {}).get("exceededTransferLimit")
        if not meer or not feats:
            return uit
        offset += len(feats)


class Vlakken:
    """Polygonen met hun omhullende, zodat een punt niet tegen elk vlak hoeft."""
    def __init__(self):
        self.items: list[tuple[tuple, list]] = []

    def voeg(self, geom: dict):
        for poly in ringen(geom):
            if not poly:
                continue
            xs = [p[0] for p in poly[0]]; ys = [p[1] for p in poly[0]]
            self.items.append(((min(xs), min(ys), max(xs), max(ys)), [poly]))

    def bevat(self, x: float, y: float) -> bool:
        for (x0, y0, x1, y1), poly in self.items:
            if x0 <= x <= x1 and y0 <= y <= y1 and in_vlak(x, y, poly):
                return True
        return False


def provinciale_laag(provincie: str, laag: str, env: tuple) -> list[dict]:
    """De features van één programmalaag van deze provincie, met de
    onderverdeling in properties['onderverdeling']."""
    if PROGRAMMAS[provincie]["soort"] == "arcgis":
        return haal_laag(LAGEN[laag][0], env)
    col, velden, *_ = ZH_LAGEN[laag]
    feats = ogc_items(ZH_OGC, col, env)
    for f in feats:
        f["properties"] = {"onderverdeling": eigenschap(f.get("properties"), velden)}
    return feats


def groepeer(kern: set) -> list[list[tuple[int, int]]]:
    """Aaneengesloten cellen (ook schuin) als groepen."""
    gezien, groepen = set(), []
    for k in kern:
        if k in gezien:
            continue
        stapel, groep = [k], []
        gezien.add(k)
        while stapel:
            i, j = stapel.pop()
            groep.append((i, j))
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (i + di, j + dj)
                    if n in kern and n not in gezien:
                        gezien.add(n); stapel.append(n)
        groepen.append(groep)
    return groepen


def kies_drempel(cellen: dict, slug: str) -> tuple[int, list, set]:
    """De drempel voor deze gemeente, haar groepen en de cellen die niet in de
    uitvoer mogen. Een groep onder MIN_DEELBAAR_HA blijft verborgen, ook als hij
    bij een lagere drempel in een groter gebied zou opgaan: een gat in dat gebied
    zou hem anders verraden, dus hij doet daar niet mee."""
    verborgen: set = set()
    eerste = None
    for drempel in DREMPELS:
        groepen = groepeer({k for k, c in cellen.items() if len(c["opgaven"]) >= drempel and k not in verborgen})
        klein = {k for g in groepen if sum(cellen[k]["ha"] for k in g) < MIN_DEELBAAR_HA for k in g}
        if any(not klein.intersection(g) and sum(cellen[k]["gem"].get(slug, 0) for k in g) >= MIN_EIGEN_HA for g in groepen):
            return drempel, groepen, verborgen | klein
        eerste = eerste or (drempel, groepen, klein)
        verborgen |= klein
    return eerste


def verwerk(slug: str, naam: str) -> None:
    eigen = gemeente_pdok(naam)
    provincie = eigen["provincie"]
    OPGAVEN = OPGAVEN_PER_PROVINCIE.get(provincie)  # noqa: N806 (schaduwt bewust de Utrechtse set)
    if not OPGAVEN or provincie not in PROGRAMMAS:
        print(f"  {naam} ligt in {provincie}: geen vastgestelde opgavenset voor die provincie "
              "(OPGAVEN_PER_PROVINCIE), geen analyse.", file=sys.stderr)
        return
    if PROGRAMMAS[provincie]["soort"] == "arcgis":
        controleer_lagen()
    else:
        controleer_zh()
    # De buren uit de Kadaster-grenzen, niet uit een vaste lijst. Hun provincie
    # bepaalt of de UPLG-kaarten er gelden: daarbuiten telt het raster nul
    # opgaven, en dat is 'niet gekarteerd', geen 'geen opgave'.
    buren = buren_van(naam)
    info = {eigen["slug"]: eigen, **{b["slug"]: b for b in buren}}
    regio = [slug] + [b["slug"] for b in buren]
    print(f"\n{naam} met {', '.join(b['naam'] for b in buren) or 'geen buren'}", file=sys.stderr)

    # Percelen van de hele regio, met de gemeente erbij. Buurten voor de naam.
    punten = []          # (lon, lat, ha, categorie, gemeente)
    buurten = []         # (naam, gemeente, polygonen)
    namen = {s: (g["naam"],) for s, g in info.items()}
    # 'uplg' in de uitvoer: gelden de programmakaarten van de eigen provincie
    # hier. Een buur in een andere provincie is 'niet gekarteerd'.
    met_uplg = {s: g["provincie"] == provincie for s, g in info.items()}
    for g in regio:
        pad = PERCELEN / f"{g}.geojson"
        if not pad.exists():
            sys.exit(f"{pad} ontbreekt — draai scripts/fetch_landbouw_percelen.py --gemeente {g}")
        for f in json.loads(pad.read_text(encoding="utf-8"))["features"]:
            zp = zwaartepunt(f["geometry"])
            if zp:
                punten.append((zp[0], zp[1], f["properties"]["ha"], f["properties"]["categorie"], g))
        for b in json.loads((PERCELEN / f"{g}.json").read_text(encoding="utf-8"))["buurten"]["features"]:
            buurten.append((b["properties"]["buurtnaam"], g, ringen(b["geometry"])))

    ks, env = indeel(punten)

    # De UPLG-lagen voor de hele regio.
    lagen: dict[str, Vlakken] = {}
    for sleutel, (_label, bronnen) in OPGAVEN.items():
        v = Vlakken()
        for laag, alleen in bronnen:
            for f in provinciale_laag(provincie, laag, env):
                if not f.get("geometry"):
                    continue
                onder = ((f.get("properties") or {}).get("onderverdeling") or "").strip()
                if alleen is None or onder in alleen:
                    v.voeg(f["geometry"])
        lagen[sleutel] = v
        print(f"  {sleutel:<16} {len(v.items):>5} vlakken", file=sys.stderr)

    # Raster: landbouwgrond per cel, en per opgave de hectares landbouwgrond
    # die er zelf in liggen (zwaartepunt van het perceel).
    cellen: dict[tuple[int, int], dict] = {}
    for (lon, lat, ha, cat, g), k in zip(punten, ks):
        c = cellen.setdefault(k, {"ha": 0.0, "gras": 0.0, "bouw": 0.0, "percelen": 0, "gem": {}, "in": {}, "pp": []})
        c["ha"] += ha; c["percelen"] += 1
        c["pp"].append((lon, lat, ha, g))
        if cat == "Grasland": c["gras"] += ha
        if cat == "Bouwland": c["bouw"] += ha
        c["gem"][g] = c["gem"].get(g, 0) + ha
        for sleutel, v in lagen.items():
            if v.bevat(lon, lat):
                c["in"][sleutel] = c["in"].get(sleutel, 0) + ha

    steek = {k: [cel_punt(k[0], k[1], (a + .5) / STEEK, (b + .5) / STEEK) for a in range(STEEK) for b in range(STEEK)]
             for k in cellen}
    for (i, j), c in cellen.items():
        c["opgaven"] = []
        if c["ha"] < MIN_LANDBOUW_HA:
            continue
        for sleutel, v in lagen.items():
            raak = any(v.bevat(*p) for p in steek[(i, j)])
            if raak:
                c["opgaven"].append(sleutel)

    # Aaneengesloten cellen met genoeg opgaven → een gebied.
    drempel, groepen, verborgen = kies_drempel(cellen, slug)

    def buurt_van(lon, lat, gemeente):
        for bn, g, polys in buurten:
            if g == gemeente and in_vlak(lon, lat, polys):
                return bn
        return None

    gebieden = []
    for groep in groepen:
        ha = sum(cellen[k]["ha"] for k in groep)
        per_opgave = {s: round(sum(cellen[k]["in"].get(s, 0) for k in groep), 1) for s in OPGAVEN}
        aanwezig = sorted({s for k in groep for s in cellen[k]["opgaven"]}, key=list(OPGAVEN).index)
        gem: dict[str, float] = {}
        for k in groep:
            for g, h in cellen[k]["gem"].items():
                gem[g] = gem.get(g, 0) + h
        # Naam: de buurten waar de meeste landbouwgrond van het gebied ligt.
        # De buurt van de eigen gemeente eerst: daar begint het gesprek.
        # Geteld per perceel (zwaartepunt in de buurt van zijn eigen gemeente),
        # niet per celmidden: een cel aan de grens heeft zijn midden soms net
        # over de grens, en dan viel de buurt van de eigen gemeente weg
        # (Voskuilen in Woudenberg, waarvan de cellen hun midden in Leusden hebben).
        per_buurt: dict[tuple, float] = {}
        for k in groep:
            for lon, lat, h, g in cellen[k]["pp"]:
                bn = buurt_van(lon, lat, g)
                if bn:
                    per_buurt[(bn, g)] = per_buurt.get((bn, g), 0) + h
        volg = sorted(per_buurt.items(), key=lambda kv: (kv[0][1] != slug, -kv[1]))
        top = [b for (b, _g), _h in volg[:2]]
        gebieden.append({
            "naam": " en ".join(top) if top else "Naamloos gebied",
            "cellen": len(groep),
            "landbouw_ha": round(ha, 1),
            "grasland_ha": round(sum(cellen[k]["gras"] for k in groep), 1),
            "bouwland_ha": round(sum(cellen[k]["bouw"] for k in groep), 1),
            # Geen aantal percelen: bij een klein gebied is dat bijna een
            # aantal bedrijven. Een gebied onder de drempel gaat om dezelfde
            # reden helemaal niet mee in de uitvoer (zie hieronder).
            "deelbaar": ha >= MIN_DEELBAAR_HA,
            "opgaven": aanwezig,
            "meeste_opgaven_in_een_cel": max(len(cellen[k]["opgaven"]) for k in groep),
            "landbouw_in_opgave_ha": per_opgave,
            "gemeenten": [{"slug": g, "naam": namen[g][0], "ha": round(h, 1)}
                          for g, h in sorted(gem.items(), key=lambda kv: -kv[1])],
            # Zwaarte: opgaven × hectares, opgeteld per cel. Alleen om te rangschikken.
            # Gerekend met de grond in de EIGEN gemeente: een gebied dat voor
            # 97% bij de buren ligt, is hun gesprek, niet het onze.
            "_zwaarte": sum(len(cellen[k]["opgaven"]) * cellen[k]["gem"].get(slug, 0) for k in groep),
            "_midden": (sum(k[0] for k in groep) / len(groep), sum(k[1] for k in groep) / len(groep)),
            "_cellen": groep,
        })
    # Alleen gebieden die (ook) in de eigen gemeente liggen, de zwaarste eerst.
    eigen = [g for g in gebieden
             if next((x["ha"] for x in g["gemeenten"] if x["slug"] == slug), 0) >= MIN_EIGEN_HA]
    eigen.sort(key=lambda g: -g["_zwaarte"])
    eigen = eigen[:MAX_GEBIEDEN]
    # Twee gebieden met dezelfde buurtnamen: de windrichting erbij.
    for g in eigen:
        zelfde = [h for h in eigen if h is not g and h["naam"] == g["naam"]]
        if zelfde:
            h = zelfde[0]
            dx, dy = g["_midden"][0] - h["_midden"][0], g["_midden"][1] - h["_midden"][1]
            g["_richting"] = ("noord" if dy > 0 else "zuid") if abs(dy) >= abs(dx) else ("oost" if dx > 0 else "west")
    for g in eigen:
        if g.get("_richting"):
            g["naam"] += f" ({g.pop('_richting')})"
        del g["_midden"]

    # De cellen van een te klein gebied staan ook niet in het raster: daaruit
    # was het gebied anders alsnog na te tekenen. Een lege cel kan net zo goed
    # te weinig landbouwgrond hebben.
    features = []
    for (i, j), c in cellen.items():
        if c["opgaven"] and (i, j) not in verborgen:
            features.append({"type": "Feature",
                             "properties": {"laag": "samenloop", "opgaven": len(c["opgaven"]), "ha": round(c["ha"], 1)},
                             "geometry": {"type": "Polygon", "coordinates": [vierkant(i, j)]}})
    for n, g in enumerate(eigen, 1):
        g["id"] = f"gebied-{n}"
        # Een klein gebied kan over één of twee herkenbare bedrijven gaan: het
        # houdt zijn nummer, maar komt niet in de bestanden.
        if not g["deelbaar"]:
            continue
        features.append({"type": "Feature", "properties": {"laag": "kansgebied", "id": g["id"], "naam": g["naam"]},
                         "geometry": {"type": "MultiPolygon", "coordinates": [[vierkant(i, j)] for i, j in g["_cellen"]]}})
        # De buitenrand apart: alleen de celranden die niet aan een andere cel
        # van hetzelfde gebied grenzen. Zo tekent de kaart één omtrek in
        # plaats van een raster van losse vakjes.
        cellenset = set(g["_cellen"])
        rand = []
        for i, j in g["_cellen"]:
            v = vierkant(i, j)
            for (di, dj), (a, b2) in (((0, -1), (0, 1)), ((1, 0), (1, 2)), ((0, 1), (2, 3)), ((-1, 0), (3, 4))):
                if (i + di, j + dj) not in cellenset:
                    rand.append([v[a], v[b2]])
        features.append({"type": "Feature", "properties": {"laag": "kansgebied_rand", "id": g["id"], "naam": g["naam"]},
                         "geometry": {"type": "MultiLineString", "coordinates": rand}})
        del g["_cellen"], g["_zwaarte"]
    eigen = [g for g in eigen if g["deelbaar"]]

    UITVOER.mkdir(parents=True, exist_ok=True)
    nu = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (UITVOER / f"{slug}.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8")
    zonder_uplg = [f"{namen[g][0]} ({info[g]['provincie']})" for g in regio if not met_uplg[g]]
    (UITVOER / f"{slug}.json").write_text(json.dumps({
        "metadata": {
            "gegenereerd_op": nu, "gemeente": naam,
            "bron": (f"Eigen analyse op de {PROGRAMMAS[provincie]['programma']}-kaarten van de provincie {provincie} "
                     "en de BRP-gewaspercelen (RVO, via PDOK)"),
            "toelichting": f"Vast raster van {CEL_M} bij {CEL_M} meter in RD New (EPSG:28992), cellen op veelvouden van "
                           f"{CEL_M} m vanaf RD 0,0, over {', '.join(namen[g][0] for g in regio)}. Per cel het "
                           f"aantal opgaven dat op of tegen landbouwgrond ligt; aaneengesloten cellen met {drempel} of meer "
                           "opgaven vormen een kansrijk gebied. "
                           + (f"Met {MIN_OPGAVEN} opgaven was er in {naam} geen gebied van {MIN_DEELBAAR_HA:.0f} ha of meer. "
                              if drempel != MIN_OPGAVEN else "") +
                           "Gerangschikt op opgaven maal hectares in de eigen gemeente.",
            "let_op": "Een rekenregel om het gesprek te richten, geen beleid: de provincie heeft deze gebieden niet aangewezen. "
                      + (f"De set opgaven voor {provincie} is een voorstel dat nog bevestigd moet worden. "
                         if OPGAVENSET_STATUS.get(provincie) else "")
                      + (f"Buiten de provincie {provincie} ({', '.join(zonder_uplg)}) bestaan de "
                         f"{PROGRAMMAS[provincie]['programma']}-kaarten niet; nul opgaven "
                         "betekent daar 'niet gekarteerd'. " if zonder_uplg else "")
                      + "Zegt niets over wie de grond gebruikt of bezit.",
        },
        "methode": {"cel_m": CEL_M,
                    "raster": {"crs": "EPSG:28992", "oorsprong_rd": list(RASTER_OORSPRONG_RD), "cel_m": CEL_M,
                               "uitleg": f"Cel (i, j) beslaat RD x {CEL_M}·i tot {CEL_M}·(i+1) en y {CEL_M}·j tot {CEL_M}·(j+1), "
                                         "onafhankelijk van de regio: dezelfde cel is in elke gemeente-analyse dezelfde plek.",
                               "omrekening": "RD ↔ WGS84 met de benaderingsreeksen van Schreutelkamp en Strang van Hees (±1 m)"},
                    "min_landbouw_ha": MIN_LANDBOUW_HA, "min_opgaven": drempel,
                    **({"min_opgaven_standaard": MIN_OPGAVEN} if drempel != MIN_OPGAVEN else {}),
                    "min_eigen_ha": MIN_EIGEN_HA, "min_deelbaar_ha": MIN_DEELBAAR_HA,
                    "opgaven": {s: lab for s, (lab, _b) in OPGAVEN.items()},
                    **({"opgavenset": {"status": "voorstel", "toelichting": OPGAVENSET_STATUS[provincie]}}
                       if OPGAVENSET_STATUS.get(provincie) else {}),
                    "niet_meegeteld": NIET_MEEGETELD[provincie]},
        "regio": [{"slug": g, "naam": namen[g][0], "uplg": met_uplg[g]} for g in regio],
        "gebieden": eigen,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  drempel {drempel} opgaven, {len(groepen)} gebieden, {len(eigen)} bewaard", file=sys.stderr)
    for g in eigen:
        print(f"   {g['id']}: {g['naam']} — {g['landbouw_ha']} ha, opgaven {g['opgaven']}", file=sys.stderr)


# Ijkpunten: (naam, RD x, RD y, lon, lat). Amersfoort is het referentiepunt
# van de reeksen zelf; de andere vier zijn adressen waarvan de PDOK
# Locatieserver (api.pdok.nl/bzk/locatieserver, opgevraagd 29-11-2026) zowel
# centroide_rd als centroide_ll geeft, verspreid over het land.
IJKPUNTEN = (
    ("Amersfoort (referentiepunt)", 155000.0, 463000.0, 5.38720621, 52.15517440),
    ("Domplein 1, Utrecht", 136827.014, 455914.573, 5.12202874, 52.09119067),
    ("Dam 1, Amsterdam", 121394.0, 487383.0, 4.8937175, 52.37329259),
    ("Grote Markt 1, Groningen", 233817.714, 581973.707, 6.56719613, 53.21856902),
    ("Markt 1, Maastricht", 176344.81, 317930.04, 5.69028342, 50.85080727),
)


def zelftest() -> None:
    fout = []

    def toets(ok: bool, wat: str):
        if not ok:
            fout.append(wat)

    # 1. De omrekening tegen de ijkpunten, beide kanten op. Een meter in
    #    breedte is 1/111.000 graad; in lengte op 52° ongeveer 1/68.000.
    for naam, x, y, lon, lat in IJKPUNTEN:
        gx, gy = wgs_naar_rd(lon, lat)
        toets(math.hypot(gx - x, gy - y) < 1.5, f"{naam}: WGS84→RD wijkt {math.hypot(gx - x, gy - y):.2f} m af")
        glon, glat = rd_naar_wgs(x, y)
        d = math.hypot((glon - lon) * 111_320 * math.cos(math.radians(lat)), (glat - lat) * 111_320)
        toets(d < 1.5, f"{naam}: RD→WGS84 wijkt {d:.2f} m af")
    lon, lat = rd_naar_wgs(155000, 463000)
    toets(abs(lon - 5.38720621) < 1e-9 and abs(lat - 52.15517440) < 1e-9, "Amersfoort: referentiepunt niet exact")
    # Heen en terug over een raster door het land: hooguit enkele centimeters.
    for x in range(20000, 280001, 20000):
        for y in range(310000, 620001, 20000):
            bx, by = wgs_naar_rd(*rd_naar_wgs(x, y))
            toets(math.hypot(bx - x, by - y) < 0.25, f"heen en terug RD {x},{y}: {math.hypot(bx - x, by - y):.2f} m")

    # 2. De cellen liggen op veelvouden van 500 m in RD en zijn 500 bij 500 m.
    i, j = cel_van(5.12202874, 52.09119067)            # Domplein: RD 136827, 455914
    toets((i, j) == (273, 911), f"Domplein valt in cel {(i, j)}, verwacht (273, 911)")
    for (a, b), (ex, ey) in zip(vierkant(i, j)[:4], ((0, 0), (1, 0), (1, 1), (0, 1))):
        x, y = wgs_naar_rd(a, b)
        toets(math.hypot(x - (i + ex) * CEL_M, y - (j + ey) * CEL_M) < 1.5,
              f"hoek van cel {(i, j)} ligt op RD {x:.1f},{y:.1f}, niet op een veelvoud van {CEL_M}")
    toets(cel_van(*rd_naar_wgs(155000.5, 463000.5)) == (310, 926), "RD 155000,463000 hoort de linkeronderhoek van cel (310, 926)")
    toets(cel_van(*rd_naar_wgs(154999.5, 462999.5)) == (309, 925), "net links-onder van RD 155000,463000 hoort cel (309, 925)")

    # 3. Het raster verschuift niet als de regio groter wordt. Een regio rond
    #    Woudenberg, en dezelfde regio met een buur erbij (ten oosten en ten
    #    zuiden, zoals Barneveld en Scherpenzeel): elk oorspronkelijk punt houdt
    #    dezelfde cel, en die cel heeft dezelfde hoeken.
    regio = [(5.38 + 0.0137 * a, 52.06 + 0.0091 * b) for a in range(12) for b in range(8)]
    buur = [(5.60 + 0.011 * a, 51.98 + 0.007 * b) for a in range(6) for b in range(6)]
    k1, env1 = indeel(regio)
    k2, env2 = indeel(regio + buur)
    toets(k1 == k2[:len(regio)], "de cellen van de regio veranderen als er een buur bijkomt")
    toets(all(vierkant(*a) == vierkant(*b) for a, b in zip(k1, k2)), "de celhoeken veranderen als er een buur bijkomt")
    toets(env2[0] <= env1[0] and env2[1] <= env1[1] and env2[2] >= env1[2] and env2[3] >= env1[3],
          "het omhullende vlak van de grotere regio omvat dat van de kleinere niet")
    # Ter vergelijking de oude indeling (vanaf de hoek van de regio): die schuift
    # wel. Zo bewijst de toets hierboven iets en is hij niet vanzelf waar.
    def oud(pp):
        x0 = min(p[0] for p in pp); y0 = min(p[1] for p in pp)
        lat0 = (y0 + max(p[1] for p in pp)) / 2
        dlat, dlon = CEL_M / 111_320, CEL_M / (111_320 * math.cos(math.radians(lat0)))
        return [(int((p[0] - x0) / dlon), int((p[1] - y0) / dlat)) for p in pp]
    toets(oud(regio) != oud(regio + buur)[:len(regio)], "de oude indeling schuift niet: de toets onderscheidt niets")

    # 4. De drempel per gemeente: drie opgaven als dat een toonbaar gebied geeft,
    #    anders twee. Een te klein gebied met drie opgaven blijft dan verborgen.
    def cel(n, ha=25.0, g="a"):
        return {"opgaven": ["x"] * n, "ha": ha, "gem": {g: ha}}
    d, gr, weg = kies_drempel({(0, 0): cel(3), (1, 0): cel(3), (5, 5): cel(2), (6, 5): cel(2)}, "a")
    toets((d, len(gr), weg) == (3, 1, set()), "drie opgaven op 50 ha hoort drempel 3 te geven")
    d, gr, weg = kies_drempel({(0, 0): cel(3), (1, 0): cel(2), (2, 0): cel(2)}, "a")
    toets(d == 2 and gr and (0, 0) in weg and all((0, 0) not in g for g in gr),
          "een klein gebied met drie opgaven hoort bij drempel 2 verborgen te blijven")
    d, gr, weg = kies_drempel({(0, 0): cel(3, g="b"), (1, 0): cel(3, g="b"), (5, 5): cel(2), (6, 5): cel(2)}, "a")
    toets(d == 2, "een gebied dat alleen bij de buren ligt, telt niet als eigen gebied")
    d, gr, weg = kies_drempel({(0, 0): cel(2)}, "a")
    toets(d == 3, "zonder toonbaar gebied blijft de standaarddrempel staan")

    if fout:
        for f in fout:
            print(f"FOUT  {f}", file=sys.stderr)
        sys.exit(1)
    print(f"analyseer_kansgebieden zelftest: ok ({len(IJKPUNTEN)} ijkpunten, vast RD-raster van {CEL_M} m)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Kansrijke gebieden: waar opgaven samenvallen")
    ap.add_argument("--gemeente", action="append", choices=sorted(dashboardgemeenten()),
                    help="gemeente uit het register (mag vaker); standaard alle")
    ap.add_argument("--zelftest", action="store_true", help="toets de RD-omrekening en het vaste raster, zonder netwerk")
    a = ap.parse_args()
    if a.zelftest:
        zelftest()
        return
    for slug, naam in dashboardgemeenten().items():
        if a.gemeente and slug not in a.gemeente:
            continue
        verwerk(slug, naam)


if __name__ == "__main__":
    main()
