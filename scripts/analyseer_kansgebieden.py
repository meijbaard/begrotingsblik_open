#!/usr/bin/env python3
"""
Analyse: waar liggen de opgaven uit de brief van Van Essen op landbouwgrond?
    → data/stikstof/kansgebieden/<gemeente>.json en .geojson, voor elke gemeente

Eén landelijke regel. De minister van LVVN (Van Essen) noemt vier kwetsbare
gebiedstypen waar landbouw, natuur en water samen een opgave hebben. De
begrenzing volgt de Verdiepingsbijlage Hoofdlijn 3 bij de Kamerbrief van 26 juni
2026 (https://open.overheid.nl/documenten/2e734a5f-b020-4557-b563-c477649de62c):

  natura2000   de zone in en rond 120 stikstofgevoelige Natura 2000-gebieden:
               500 meter vanaf de rand, bij 15 gebieden 1000 meter (bijlage 1)
  beekdal      65 beken met een landbouwopgave (bijlage 2). Voor 17 daarvan
               noemt de brief een zone van 250 meter aan weerszijden. Voor de
               andere 48 komt er een uitwerking per beek; daar tekent dit script
               dezelfde 250 meter, en de uitvoer zegt dat erbij (vaste_zone).
  grondwater   26 grondwaterbeschermingsgebieden (bijlage 2)
  veenweide    de brief geeft geen lijst en geen kaart. Hier: grasland op
               veengrond volgens de Bodemkaart van Nederland.

Westduinpark & Wapendal staat ook in bijlage 1, maar valt in de brief zelf af:
daar is geen landbouw in de buurt.

    python3 scripts/haal_krw.py <map>/krw --onderwerp 2 --jaar 2025 --nederland
    python3 scripts/analyseer_kansgebieden.py --haal <map>    (ruim 3 GB)
    python3 scripts/analyseer_kansgebieden.py --zelftest

WAT ER GETELD WORDT
    Hectares landbouwgrond uit de BRP-gewaspercelen (grasland, bouwland en
    braakland; geen natuurterrein en landschapselementen) die in zo'n gebied
    liggen, op de meter gesneden. Er is geen ondergrens: ook een klein gebied
    staat erin. Alles hier is openbaar en door iedereen na te rekenen. Alleen
    wat op 0,0 hectare afrondt, valt weg.

WAT HET IS EN WAT NIET
    De lijsten zijn voorlopig: het kabinet maakt de definitieve selectie begin
    2027 bekend, en provincies trekken de grens op perceelniveau. Een gemeente
    zonder een van deze gebieden krijgt een leeg lijstje, geen verzonnen gebied.

Rekenen vraagt shapely (pip install shapely==2.2.0). De zelftest niet.
"""
import argparse
import json
import math
import re
import sqlite3
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "stikstof" / "kansgebieden"
GEMEENTEN = WORTEL / "data" / "landelijk" / "gemeenten.json"
UA = "begrotingsblik/1.0"

BRIEF = "https://open.overheid.nl/documenten/2e734a5f-b020-4557-b563-c477649de62c"
TYPEN = {
    "natura2000": "Zone rond Natura 2000",
    "beekdal": "Beekdal",
    "grondwater": "Grondwaterbescherming",
    "veenweide": "Veenweide",
}
LANDBOUW = {"Grasland", "Bouwland", "Braakland"}
BEEK_M = 250
GRENS_M = 50       # zoveel gedeelde grens maakt twee gemeenten buren
# Het Kadaster heeft Wijdemeren nog als eigen gemeente; sinds 2026 is het Hilversum.
OPGEGAAN = {"GM1696": "GM0402"}

# Bijlage 1, zone van 1000 meter
ZONE_1000 = (
    "Drents-Friese Wold & Leggelderveld", "Drentsche Aa-gebied", "Dwingelderveld",
    "Springendal & Dal van de Mosbeek", "Vecht- en Beneden-Reggegebied",
    "Ilperveld, Varkensland, Oostzanerveld & Twiske", "Nieuwkoopse Plassen & De Haeck",
    "Deurnsche Peel & Mariapeel", "Groote Peel", "Kampina & Oisterwijkse Vennen", "Kempenland-West",
    "Leenderbos, Groote Heide & De Plateaux", "Loonse en Drunense Duinen & Leemkuilen", "Maasduinen",
    "Weerter- en Budelerbergen & Ringselven",
)
# Bijlage 1, zone van 500 meter
ZONE_500 = (
    "Lieftinghsbroek", "Alde Feanen", "Bakkeveense duinen", "Duinen Ameland", "Duinen Schiermonnikoog",
    "Duinen Terschelling", "Duinen Vlieland", "Groote Wielen", "Oudegaasterbrekken, Fluessen en omgeving",
    "Rottige Meenthe & Brandemeer", "Van Oordt's Mersken", "Wijnjeterper Schar", "Bargerveen", "Drouwenerzand",
    "Elperstroomgebied", "Fochteloërveen", "Holtingerveld", "Mantingerbos", "Mantingerzand", "Norgerholt",
    "Aamsveen", "Achter de Voort, Agelerbroek & Voltherbroek", "Bergvennen & Brecklenkampse Veld", "Boetelerveld",
    "Borkeld", "Buurserzand & Haaksbergerveen", "De Wieden", "Dinkelland", "Engbertsdijksvenen",
    "Landgoederen Oldenzaal", "Lemselermaten", "Lonnekermeer", "Olde Maten & Veerslootslanden",
    "Sallandse Heuvelrug", "Uiterwaarden Zwarte Water en Vecht", "Weerribben", "Wierdense Veld", "Witte Veen",
    "Bekendelle", "De Bruuk", "Korenburgerveen", "Landgoederen Brummen", "Lingegebied & Diefdijk Zuid",
    "Loevestein, Pompveld & Kornsche Boezem", "Rijntakken", "Stelkampsveld", "Veluwe", "Willinks Weust",
    "Wooldse Veen", "Binnenveld", "Botshol", "Kolland & Overlangbroek", "Uiterwaarden Lek", "Zouweboezem",
    "Duinen Den Helder - Callantsoog", "Duinen en Lage Land Texel", "Eilandspolder", "Kennemerland-Zuid",
    "Naardermeer", "Noordhollands Duinreservaat", "Oostelijke Vechtplassen", "Polder Westzaan", "Schoorlse Duinen",
    "Wormer- en Jisperveld & Kalverpolder", "Zwanenwater & Pettemerduinen",
    "Broekvelden, Vettenbroek & Polder Stein", "Coepelduynen", "Duinen Goeree & Kwade Hoek",
    "Meijendel & Berkheide", "Solleveld & Kapittelduinen", "Voornes Duin", "Canisvliet", "Groote Gat",
    "Kop van Schouwen", "Manteling van Walcheren", "Vogelkreek", "Yerseke en Kapelse Moer", "Zwin & Kievittepolder",
    "Biesbosch", "Brabantse Wal", "Langstraat", "Oeffelter Meent", "Regte Heide & Riels Laag",
    "Strabrechtse Heide & Beuven", "Ulvenhoutse Bos", "Vlijmens Ven, Moerputten & Bossche Broek",
    "Bemelerberg & Schiepersberg", "Boschhuizerbergen", "Brunssummerheide", "Bunder- en Elslooërbos",
    "Geleenbeekdal", "Geuldal", "Grensmaas", "Kunderberg", "Leudal", "Meinweg", "Noorbeemden & Hoogbos", "Roerdal",
    "Sarsven en De Banen", "Savelsbos", "Sint Jansberg", "Sint Pietersberg & Jekerdal", "Swalmdal",
    "Zeldersche Driessen", "Witterveld",
)
# Bijlage 2, "17 beken met bufferzone 250 meter"
BEKEN_VASTE_ZONE = (
    "Beekgraaf", "Voordeldonkse Broekloop", "Sambeeksche Uitwatering", "Molengoot", "Peelkanalen",
    "Galdersche beek", "Merkske", "Bakelse Aa, Oude Aa en Kaweise Loop", "Tochtsloot", "Oploosche Molenbeek",
    "Peelse Loop", "Grote Valkse Beek", "Kleine Barneveldse Beek", "Selzerbeek", "Tungelroysebeek",
    "Vlootbeek Bovenloop", "Middelsgraaf",
)
# Bijlage 2, "48 beken: gebiedsspecifieke uitwerking"
BEKEN_UITWERKING = (
    "Wehlsebeek", "Beekse Bergen", "Hooidonksche Beek", "Kanalen Hunze / Veenkoloniën", "Kanalen Westerwolde",
    "Kanalen-DG hellend-gestuwd", "Leekstermeer", "Vechtstromen kanalen", "Achterste Plas", "Groenlose Slinge",
    "Beken Groesbeek", "Gender", "Mark en Vliet", "Zoom en Bleekloop", "Chaamse beken", "Strijbeekse beek",
    "Bijloop - Turfvaart", "Dieze", "Halsche Beek en Hooge Raam", "St Jansbeek", "Tovensche Beek",
    "Aa, Eeuwselse Loop en Kievitsloop", "Westerwoldse Aa Zuid / Ruiten Aa / Runde",
    "Aa vanaf Eeuwselse Loop tot Helmond", "Bruchterbeek", "Elsbeek", "Hierdensebeek", "Voorsterbeek",
    "Heelsumse Beek", "Oude Bornschebeek", "Glanerbeek", "Hagmolenbeek", "Hammerwetering", "Aalsbeek",
    "AEF-bovenloopjes Midden-Limburg", "AEF-bovenloopjes Noord-Limburg", "Anselderbeek", "Groote Molenbeek",
    "Tielebeek", "Vlootbeek Benedenloop", "Keutelbeek", "Kwistbeek", "Oostrumsche Beek", "Putbeek en Pepinusbeek",
    "Rode Beek Brunssum", "Roggelsebeek", "Midden- en Beneden Dommel", "Loobeek en Molenbeek",
)
# Bijlage 2, 26 grondwaterbeschermingsgebieden, met de naam zoals RIVM hem schrijft
GRONDWATER = (
    "Archemerberg", "Beegden", "Bergen", "Bergen op Zoom", "Breehei", "Craubeek", "De Dommel", "Dinxperlo",
    "Gasselte", "Grubbenvorst", "Havelterberg", "Heel", "Helvoirt", "Herikerberg", "Hooge Hexel", "Holten",
    "IJzeren Kuilen", "Manderheide en Manderveen", "Mookerheide", "Nuland", "Roodborn", "Roosendaal", "Valtherbos",
    "Vessem", "Waterval", "Wierden",
)
# Dinxperlo staat bij RIVM zonder naam; de ligging klopt met de provinciale kaart.
RIVM_ZONDER_NAAM = {182: "Dinxperlo"}


def sleutel(naam: str) -> str:
    """Namen in de brief en op de kaart verschillen in streepjes, trema's en 'ij'."""
    n = naam.lower().replace("ë", "e").replace("ij", "y").replace("sch", "s")
    return re.sub(r"[^a-z0-9]", "", n)


def slug(naam: str) -> str:
    n = naam.lower().replace("ë", "e").replace("û", "u").replace("â", "a")
    return re.sub(r"[^a-z0-9]+", "-", n).strip("-")


# ── RD New → WGS84 ──────────────────────────────────────────────────────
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


# ── Bronnen ophalen ─────────────────────────────────────────────────────
BRONBESTANDEN = {
    "gemeenten.json": "https://service.pdok.nl/kadaster/bestuurlijkegebieden/wfs/v1_0?service=WFS&version=2.0.0"
                      "&request=GetFeature&typeNames=bestuurlijkegebieden:Gemeentegebied&outputFormat=application/json&count=1000",
    "natura2000.json": "https://service.pdok.nl/rvo/natura2000/wfs/v1_0?service=WFS&version=2.0.0&request=GetFeature"
                       "&typeNames=natura2000:natura2000&outputFormat=application/json&count=1000",
    "grondwater.json": "https://data.rivm.nl/geo/ank/wfs?service=WFS&version=2.0.0&request=GetFeature"
                       "&typeNames=ank:rivm_r79_rg_grondwaterbeschermingsgebiedendrinkwater&outputFormat=application/json",
    "bodem.gpkg": "https://service.pdok.nl/tno/bro-bodemkaart/atom/downloads/BRO_DownloadBodemkaart.gpkg",
    "percelen.gpkg": "https://service.pdok.nl/rvo/gewaspercelen/atom/downloads/brpgewaspercelen_definitief_2025.gpkg",
}
PEILJAAR_BRP = 2025


def haal_bronnen(map_: Path) -> None:
    """Alles in RD New. De beken komen van het Waterkwaliteitsportaal:
    scripts/haal_krw.py <map>/krw --onderwerp 2 --jaar 2025 --nederland"""
    map_.mkdir(parents=True, exist_ok=True)
    for naam, url in BRONBESTANDEN.items():
        doel = map_ / naam
        if doel.exists():
            continue
        print(f"  {naam}", file=sys.stderr)
        deel = doel.with_suffix(".deel")
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r, deel.open("wb") as f:
            verwacht = int(r.headers.get("Content-Length") or 0)
            while blok := r.read(1 << 20):
                f.write(blok)
        if verwacht and deel.stat().st_size != verwacht:
            sys.exit(f"{naam} is niet compleet ({deel.stat().st_size} van {verwacht} bytes)")
        deel.rename(doel)


def wkb(blob: bytes) -> bytes:
    """De WKB uit een GeoPackage-geometrie: kop van 8 bytes plus de omhullende."""
    if blob[:2] != b"GP":
        raise ValueError("geen GeoPackage-geometrie")
    return blob[8 + (0, 32, 48, 48, 64)[(blob[3] >> 1) & 7]:]


# ── Rekenregels zonder kaart ────────────────────────────────────────────
def volgorde(gebieden: list[dict]) -> list[dict]:
    """Hectares maal opgaven: grond die ook onder een andere opgave valt, telt voor elke opgave mee."""
    return sorted(gebieden, key=lambda g: (-g["landbouw_ha"] - sum(m["ha"] for m in g["samen_met"]), g["naam"]))


def rijtje(per_gemeente: dict, eigen: str, namen: dict) -> list[dict]:
    """De gemeenten in een gebied, de eigen gemeente voorop."""
    uit = [{"slug": s, "naam": namen[s], "ha": round(h, 1)} for s, h in per_gemeente.items() if round(h, 1) > 0]
    return sorted(uit, key=lambda g: (g["slug"] != eigen, -g["ha"], g["naam"]))


# ── De berekening ───────────────────────────────────────────────────────
def bereken(map_: Path) -> None:
    import numpy as np
    import shapely

    def features(naam):
        d = json.loads((map_ / naam).read_text(encoding="utf-8"))
        for f in d["features"]:
            yield f, shapely.make_valid(shapely.from_geojson(json.dumps(f["geometry"])))

    def vlak(g):
        """Alleen de vlakken: een snede kan ook losse lijnen en punten geven."""
        if g.geom_type in ("Polygon", "MultiPolygon"):
            return g
        return shapely.union_all([d for d in shapely.get_parts(g) if d.geom_type in ("Polygon", "MultiPolygon")])

    # Gemeenten, met de namen en adressen die de site gebruikt.
    lijst = {g["code"]: g for g in json.loads(GEMEENTEN.read_text(encoding="utf-8"))["gemeenten"]}
    namen = {g["adres"]: g["naam"] for g in lijst.values()}
    grens, los = defaultdict(list), {}
    for f, geo in features("gemeenten.json"):
        code = f["properties"]["identificatie"]
        los[f["properties"]["naam"]] = geo
        code = OPGEGAAN.get(code, code)
        if code not in lijst:
            sys.exit(f"{f['properties']['naam']} ({code}) staat niet in data/landelijk/gemeenten.json")
        grens[lijst[code]["adres"]].append(geo)
    grens = {s: shapely.union_all(g) for s, g in grens.items()}
    if set(grens) != set(namen):
        sys.exit(f"geen grens voor {sorted(set(namen) - set(grens))}")

    # De vier typen. Elke naam uit de brief moet op de kaart te vinden zijn.
    gebieden = []      # (type, naam, geometrie, extra)

    def zoek(kaart: dict, naam: str, soort: str):
        k = kaart.get(sleutel(naam))
        if not k:
            sys.exit(f"{soort} '{naam}' uit de brief staat niet op de kaart")
        return shapely.union_all(k)

    n2k = defaultdict(list)
    for f, geo in features("natura2000.json"):
        n2k[sleutel(f["properties"]["naamN2K"])].append(geo)
    for breed, lijst_ in ((1000, ZONE_1000), (500, ZONE_500)):
        for naam in lijst_:
            zone = shapely.simplify(zoek(n2k, naam, "Natura 2000-gebied"), 1).buffer(breed)
            gebieden.append(("natura2000", naam, zone, {"zone_m": breed}))
    krw = next((map_ / "krw").glob("*.gpkg"))
    beken = defaultdict(list)
    with sqlite3.connect(krw) as c:
        for laag in ("oppervlaktewaterlichamen_lijn", "oppervlaktewaterlichamen_vlak"):
            kolom = c.execute("select column_name from gpkg_geometry_columns where table_name=?", (laag,)).fetchone()[0]
            for naam, blob in c.execute(f'select naam, "{kolom}" from "{laag}"'):
                beken[sleutel(naam)].append(shapely.from_wkb(wkb(blob)))
    for vast, lijst_ in ((True, BEKEN_VASTE_ZONE), (False, BEKEN_UITWERKING)):
        for naam in lijst_:
            zone = zoek(beken, naam, "beek").buffer(BEEK_M)
            gebieden.append(("beekdal", naam, zone, {"zone_m": BEEK_M, "vaste_zone": vast}))
    gw = defaultdict(list)
    for f, geo in features("grondwater.json"):
        naam = RIVM_ZONDER_NAAM.get(f["properties"]["sid"]) or f["properties"]["pompstat"]
        if naam:
            gw[sleutel(naam)].append(geo)
    for naam in GRONDWATER:
        gebieden.append(("grondwater", naam, zoek(gw, naam, "grondwaterbeschermingsgebied"), {}))
    with sqlite3.connect(map_ / "bodem.gpkg") as c:
        kolom = c.execute("select column_name from gpkg_geometry_columns where table_name='soilarea'").fetchone()[0]
        veen = shapely.make_valid(shapely.from_wkb([wkb(b) for (b,) in c.execute(
            f'''select a."{kolom}" from soilarea a join soilarea_soilunit s on s.maparea_id = a.maparea_id
                join soil_units u on u.code = s.soilunit_code where u.mainsoilclassification = 'Veengronden' ''')]))
    print(f"  {len(gebieden)} gebieden uit de brief, {len(veen)} vlakken veengrond", file=sys.stderr)

    # De percelen, met de gemeente waar hun midden in ligt.
    with sqlite3.connect(map_ / "percelen.gpkg") as c:
        tabel, kolom = c.execute("select table_name, column_name from gpkg_geometry_columns").fetchone()
        rijen = c.execute(f'select category, "{kolom}" from "{tabel}" where category in (?, ?, ?)', sorted(LANDBOUW)).fetchall()
    cat = np.array([r[0] for r in rijen])
    perceel = shapely.from_wkb([wkb(r[1]) for r in rijen])
    del rijen
    slecht = ~shapely.is_valid(perceel)
    perceel[slecht] = shapely.make_valid(perceel[slecht])
    ha = shapely.area(perceel) / 1e4
    slugs = sorted(grens)
    boom = shapely.STRtree([grens[s] for s in slugs])
    p, g = boom.query(shapely.point_on_surface(perceel), predicate="within")
    van = np.full(len(perceel), -1)
    van[p] = g
    print(f"  {len(perceel)} percelen, {ha.sum():.0f} ha landbouwgrond, {(van < 0).sum()} buiten elke gemeente", file=sys.stderr)

    # Per perceel het deel dat in elk gebied ligt.
    boom = shapely.STRtree(perceel)
    per_perceel = defaultdict(list)     # perceel → [(type, gebied, geometrie)]
    delen = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))   # gebied → gemeente → categorie → ha

    def snijd(nr: int, soort: str, vlakken, idx, geheel) -> None:
        stuk = perceel[idx].copy()
        rand = ~geheel
        stuk[rand] = shapely.intersection(stuk[rand], vlakken if not isinstance(vlakken, np.ndarray) else vlakken[rand])
        for i, s, m2 in zip(idx, stuk, shapely.area(stuk)):
            if m2 > 0 and van[i] >= 0:
                per_perceel[i].append((soort, nr, s))
                delen[nr][slugs[van[i]]][cat[i]] += m2 / 1e4

    for nr, (soort, naam, zone, _) in enumerate(gebieden):
        shapely.prepare(zone)
        idx = boom.query(zone, predicate="intersects")
        snijd(nr, soort, zone, idx, shapely.contains(zone, perceel[idx]))
    # Veenweide: grasland op veengrond, per gemeente één gebied.
    VEEN = len(gebieden)
    veen_geo = defaultdict(list)
    shapely.prepare(veen)
    v, i = boom.query(veen, predicate="intersects")
    houd = cat[i] == "Grasland"
    v, i = v[houd], i[houd]
    orde = np.argsort(i, kind="stable")
    v, i = v[orde], i[orde]
    stuk = perceel[i].copy()
    rand = ~shapely.contains(veen[v], perceel[i])
    stuk[rand] = shapely.intersection(stuk[rand], veen[v[rand]])
    eerste = np.flatnonzero(np.r_[True, i[1:] != i[:-1]]) if len(i) else []
    for a, b in zip(eerste, [*eerste[1:], len(i)]):
        s = stuk[a] if b - a == 1 else shapely.union_all(stuk[a:b])
        if s.area > 0 and van[i[a]] >= 0:
            per_perceel[i[a]].append(("veenweide", VEEN, s))
            delen[VEEN][slugs[van[i[a]]]]["Grasland"] += s.area / 1e4
            veen_geo[slugs[van[i[a]]]].append(vlak(s))

    # Stapeling: grond die onder meer dan één van de vier typen valt.
    met = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))    # gebied → gemeente → ander type → ha
    stapel_gebied = defaultdict(lambda: defaultdict(float))
    in_opgave, gestapeld = defaultdict(float), defaultdict(float)
    per_type = defaultdict(lambda: defaultdict(float))
    stapel_geo = defaultdict(list)
    for i, stukken in per_perceel.items():
        s = slugs[van[i]]
        soorten = defaultdict(list)
        for soort, nr, geo in stukken:
            soorten[soort].append(geo)
        geheel = {t: g[0] if len(g) == 1 else shapely.union_all(g) for t, g in soorten.items()}
        for t, geo in geheel.items():
            per_type[s][t] += geo.area / 1e4
        in_opgave[s] += (next(iter(geheel.values())) if len(geheel) == 1 else shapely.union_all(list(geheel.values()))).area / 1e4
        if len(geheel) < 2:
            continue
        ts = list(geheel)
        dubbel = shapely.union_all([shapely.intersection(geheel[a], geheel[b]) for n, a in enumerate(ts) for b in ts[n + 1:]])
        if dubbel.area > 0:
            gestapeld[s] += dubbel.area / 1e4
            stapel_geo[s].append(vlak(dubbel))
        for soort, nr, geo in stukken:
            anders = [t for t in ts if t != soort]
            for t in anders:
                met[nr][s][t] += shapely.intersection(geo, geheel[t]).area / 1e4
            stapel_gebied[nr][s] += shapely.intersection(geo, shapely.union_all([geheel[t] for t in anders])).area / 1e4

    # Uitvoer per gemeente.
    register = json.loads((WORTEL / "data" / "gemeenten" / "index.json").read_text(encoding="utf-8"))["gemeenten"]
    in_register = {g["slug"]: g["naam"] for g in register}
    landbouw = defaultdict(float)
    for k, h in zip(van, ha):
        if k >= 0:
            landbouw[slugs[k]] += h
    vandaag = datetime.now(timezone.utc).date().isoformat()
    UITVOER.mkdir(parents=True, exist_ok=True)

    def ronde(x, y):
        return tuple(round(v, 5) for v in rd_naar_wgs(x, y))

    def geojson(geo, vereenvoudig=10):
        geo = shapely.make_valid(shapely.simplify(vlak(geo), vereenvoudig))
        geo = shapely.union_all([d for d in shapely.get_parts(vlak(geo)) if d.area >= 100])
        if geo.is_empty:
            return None
        polys = [geo] if geo.geom_type == "Polygon" else list(geo.geoms)
        return {"type": "MultiPolygon", "coordinates": [
            [[ronde(x, y) for x, y in ring.coords] for ring in (q.exterior, *(r for r in q.interiors if shapely.Polygon(r).area >= 2500))]
            for q in polys]}

    def samen(delen_):
        """Percelen tot één vlak, met tien meter speling voor de sloten ertussen."""
        return shapely.union_all(shapely.buffer(np.array(delen_, dtype=object), 5, quad_segs=2)).buffer(-5, quad_segs=2)

    alles = [*gebieden, ("veenweide", None, None, {})]
    for s in slugs:
        uit, feats = [], []
        for nr, (soort, naam, zone, extra) in enumerate(alles):
            c = delen[nr].get(s) if nr in delen else None
            if not c or round(sum(c.values()), 1) <= 0:
                continue
            totaal = {k: sum(x.values()) for k, x in delen[nr].items()}
            g = {
                "id": f"{soort}-{slug(naam)}" if naam else soort,
                "naam": naam or f"Veenweide in {namen[s]}", "type": soort, **extra,
                "landbouw_ha": round(sum(c.values()), 1), "grasland_ha": round(c["Grasland"], 1),
                "bouwland_ha": round(c["Bouwland"], 1),
                "gestapeld_ha": round(stapel_gebied[nr][s], 1),
                "samen_met": [{"type": t, "ha": round(met[nr][s][t], 1)} for t in TYPEN if round(met[nr][s][t], 1) > 0],
                "gemeenten": rijtje(totaal if naam else {s: totaal[s]}, s, namen),
            }
            uit.append(g)
            if naam:
                geo = shapely.intersection(zone, grens[s])
            else:
                geo = samen(veen_geo[s])
            geo = geojson(geo, 10 if naam else 15)
            if geo:
                feats.append({"type": "Feature", "properties": {"laag": "kansgebied", "id": g["id"], "naam": g["naam"], "type": soort},
                              "geometry": geo})
        uit = volgorde(uit)
        if stapel_geo[s]:
            geo = geojson(samen(stapel_geo[s]))
            if geo:
                feats.append({"type": "Feature", "properties": {"laag": "gestapeld"}, "geometry": geo})
        feats.append({"type": "Feature", "properties": {"laag": "gemeente", "naam": namen[s]}, "geometry": geojson(grens[s], 25)})
        d = {
            "metadata": {
                "gegenereerd_op": vandaag, "gemeente": namen[s],
                "bron": "Verdiepingsbijlage Hoofdlijn 3 bij de Kamerbrief van 26 juni 2026 (LVVN), met openbare kaarten "
                        "van RVO, RIVM, Informatiehuis Water en de Bodemkaart",
                "bron_url": BRIEF, "peiljaar_brp": PEILJAAR_BRP,
                "let_op": "De lijsten in de brief zijn voorlopig. Het kabinet maakt de definitieve selectie begin 2027 "
                          "bekend, en de provincie trekt de grens op perceelniveau.",
            },
            "methode": {"typen": TYPEN, "beek_m": BEEK_M},
            "landbouw_ha": round(landbouw[s], 1),
            "in_opgave_ha": round(in_opgave[s], 1),
            "gestapeld_ha": round(gestapeld[s], 1),
            "per_type_ha": {t: round(per_type[s][t], 1) for t in TYPEN},
            "gebieden": uit,
        }
        if s in in_register:
            # De buren (ook Wijdemeren, zolang de landbouwcijfers die nog los tellen):
            # de kaart en de landbouwvergelijking lezen ze hier.
            eigen = in_register[s]
            rand = shapely.boundary(los[eigen])
            buren = [n for n, geo in los.items() if n != eigen and geo.intersects(rand)
                     and shapely.intersection(shapely.boundary(geo), rand).length > GRENS_M]
            d["regio"] = [{"slug": s, "naam": eigen}] + [{"slug": slug(n), "naam": n} for n in sorted(buren)]
        (UITVOER / f"{s}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (UITVOER / f"{s}.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats},
                                                         ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    zonder = [namen[s] for s in slugs if round(in_opgave[s], 1) <= 0]
    print(f"  {len(slugs)} gemeenten; {len(zonder)} zonder gebied: {', '.join(zonder)}", file=sys.stderr)
    print(f"  landelijk {sum(in_opgave.values()):.0f} ha in een opgave, {sum(gestapeld.values()):.0f} ha gestapeld; "
          + ", ".join(f"{t} {sum(x[t] for x in per_type.values()):.0f}" for t in TYPEN), file=sys.stderr)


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

    for naam, x, y, lon, lat in IJKPUNTEN:
        gx, gy = wgs_naar_rd(lon, lat)
        toets(math.hypot(gx - x, gy - y) < 1.5, f"{naam}: WGS84→RD wijkt {math.hypot(gx - x, gy - y):.2f} m af")
        glon, glat = rd_naar_wgs(x, y)
        d = math.hypot((glon - lon) * 111_320 * math.cos(math.radians(lat)), (glat - lat) * 111_320)
        toets(d < 1.5, f"{naam}: RD→WGS84 wijkt {d:.2f} m af")
    # De aantallen die de brief zelf noemt.
    for lijst_, n, wat in ((ZONE_1000, 15, "zones van 1000 m"), (ZONE_1000 + ZONE_500, 120, "Natura 2000-gebieden"),
                           (BEKEN_VASTE_ZONE, 17, "beken met een vaste zone"), (BEKEN_UITWERKING, 48, "beken met uitwerking"),
                           (GRONDWATER, 26, "grondwaterbeschermingsgebieden")):
        toets(len({sleutel(x) for x in lijst_}) == n, f"{len(set(lijst_))} {wat}, de brief noemt er {n}")
    toets(sleutel("Peelsche Loop") == sleutel("Peelse Loop"), "sch en s horen gelijk te zijn")
    toets(wkb(b"GP\x00\x03" + b"\0" * 4 + b"\0" * 32 + b"wkb") == b"wkb", "de omhullende hoort van de geometrie af")
    toets(wkb(b"GP\x00\x01" + b"\0" * 4 + b"wkb") == b"wkb", "een geometrie zonder omhullende")
    g = lambda n, h, *m: {"naam": n, "landbouw_ha": h, "samen_met": [{"ha": x} for x in m]}  # noqa: E731
    toets([x["naam"] for x in volgorde([g("klein", 0.3, 0.3), g("groot", 90), g("stapel", 60, 40)])] == ["stapel", "groot", "klein"],
          "hectares maal opgaven bepalen de volgorde, en een klein gebied blijft staan")
    toets([x["slug"] for x in rijtje({"a": 9, "b": 2, "c": 0.01}, "b", {"a": "A", "b": "B", "c": "C"})] == ["b", "a"],
          "de eigen gemeente hoort voorop")
    if fout:
        for f in fout:
            print(f"FOUT  {f}", file=sys.stderr)
        sys.exit(1)
    print("analyseer_kansgebieden zelftest: ok")


def main() -> None:
    ap = argparse.ArgumentParser(description="Kansrijke gebieden: de opgaven uit de brief van Van Essen op landbouwgrond")
    ap.add_argument("map", nargs="?", type=Path, help="map met de bronbestanden")
    ap.add_argument("--haal", action="store_true", help="haal eerst op wat er in de map ontbreekt")
    ap.add_argument("--zelftest", action="store_true", help="toets de lijsten en de rekenregels, zonder netwerk")
    a = ap.parse_args()
    if a.zelftest:
        zelftest()
        return
    if not a.map:
        ap.error("geef de map met de bronbestanden")
    if a.haal:
        haal_bronnen(a.map)
    bereken(a.map)


if __name__ == "__main__":
    main()
