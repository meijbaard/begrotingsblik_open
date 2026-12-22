#!/usr/bin/env python3
"""
Import: KRW-geometrie (GeoPackage) → data/stikstof/waterlichamen.geojson
        en de koppeling waterlichaam → gemeenten in waterbodem.json

    python3 scripts/importeer_krw_geometrie.py --zelftest
    python3 scripts/importeer_krw_geometrie.py <map met de .gpkg-bestanden>
    python3 scripts/importeer_krw_geometrie.py <map> --lagen

WAAROM DIT ER IS
    De oordelenexport van het Waterkwaliteitsportaal bevat geen gemeenten, en
    daardoor staat het filter op de pagina Water & bodem uit. De geometrie
    bevat ze evenmin — maar met de vlakken en lijnen erbij valt de koppeling
    zélf te maken: welk waterlichaam raakt welke gemeente. Dat is de enige
    weg naar dat filter, en meteen de weg naar een kaart.

RIJKSDRIEHOEK IS GEEN GRADEN
    Het portaal levert alles in EPSG:28992. Leaflet en GeoJSON verwachten
    lengte en breedte in graden; Rijksdriehoekcoördinaten zet Leaflet ergens
    in de leegte neer, zonder foutmelding. Dat is in dit project al een keer
    gebeurd. Omrekenen gebeurt hier met de gangbare benaderingsformule
    (Schreutelkamp & Van Hees), nauwkeurig tot enkele centimeters — ruim
    genoeg voor een kaart en voor de vraag of een watergang een gemeente raakt.

DE KOPPELING IS BENADEREND, EN DAT STAAT ERBIJ
    Een waterlichaam hoort bij een gemeente als hun geometrieën elkaar raken.
    Dat wordt hier getoetst met drie proeven: ligt een punt van het
    waterlichaam in de gemeente, ligt een punt van de gemeente in het
    waterlichaam, of kruisen twee lijnstukken elkaar. Dat is exact voor
    lijnen en vlakken zoals ze in het bestand staan — maar het bestand is zelf
    een vereenvoudiging van de werkelijkheid, en een waterlichaam dat een
    gemeente over enkele meters schampt kan zo net binnen of buiten vallen.
    De pagina zegt dat de koppeling is afgeleid en niet uit de bron komt.

Alleen de standaardbibliotheek.
"""
import argparse
import json
import math
import sqlite3
import struct
import sys
import urllib.parse
import urllib.request
from pathlib import Path

WORTEL = Path(__file__).parent.parent
UIT = WORTEL / "data" / "stikstof"
VLAKKEN = UIT / "waterlichamen.geojson"
OORDELEN = UIT / "waterbodem.json"
GEMEENTEN = WORTEL / "data" / "gemeenten"

# Gemeentegrenzen komen van PDOK. De laagnaam is niet hardgecodeerd: --lagen
# toont wat de dienst aanbiedt, want laagnamen verhuizen per jaargang en een
# vaste naam die stil 404 geeft levert een lege run op die op een geslaagde
# run lijkt.
WFS_PDOK = "https://service.pdok.nl/kadaster/bestuurlijkegebieden/wfs/v1_0"
PATROON_GEMEENTE = ["gemeentegebied", "gemeente"]

KOL_CODE = ("waterlichaamcode", "owmident", "code")
KOL_NAAM = ("naam", "owmnaam", "waterlichaamnaam")


# ── Rijksdriehoek → WGS84 ─────────────────────────────────────────────────
# De benaderingsformule van Schreutelkamp & Van Hees. De oorsprong is de
# Onze-Lieve-Vrouwetoren in Amersfoort; die is meteen de scherpste zelftest,
# want daar moet de uitkomst exact op vallen.
RD_X0, RD_Y0 = 155000.0, 463000.0
RD_PHI0, RD_LAM0 = 52.15517440, 5.38720621
RD_K = [(0, 1, 3235.65389), (2, 0, -32.58297), (0, 2, -0.24750), (2, 1, -0.84978),
        (0, 3, -0.06550), (2, 2, -0.01709), (1, 0, -0.00738), (4, 0, 0.00530),
        (2, 3, -0.00039), (4, 1, 0.00033), (1, 1, -0.00012)]
RD_L = [(1, 0, 5260.52916), (1, 1, 105.94684), (1, 2, 2.45656), (3, 0, -0.81885),
        (1, 3, 0.05594), (3, 1, -0.05607), (0, 1, 0.01199), (3, 2, -0.00256),
        (1, 4, 0.00128), (0, 2, 0.00022), (2, 0, -0.00022), (5, 0, 0.00026)]


def rd_naar_wgs84(x: float, y: float) -> tuple[float, float]:
    """Rijksdriehoek naar (lengte, breedte) in graden. Pure functie, zie --zelftest."""
    dx, dy = (x - RD_X0) * 1e-5, (y - RD_Y0) * 1e-5
    phi = RD_PHI0 + sum(k * dx ** p * dy ** q for p, q, k in RD_K) / 3600
    lam = RD_LAM0 + sum(l * dx ** p * dy ** q for p, q, l in RD_L) / 3600
    return (round(lam, 7), round(phi, 7))


# ── GeoPackage: catalogus en geometrie ────────────────────────────────────

def wkb_naar_geojson(blob: bytes) -> dict | None:
    """De geometrie uit een GeoPackage-blob, als GeoJSON-geometrie in RD.

    Een GeoPackage-blob is een kleine kop ("GP", vlaggen, srs, omhullende)
    gevolgd door gewone WKB. Beide zijn vastgelegde formaten, dus dit kan met
    struct uit de standaardbibliotheek — een GeoPackage lezen hoeft geen
    afhankelijkheid te kosten. Pure functie, zie --zelftest.
    """
    if len(blob) < 8 or blob[:2] != b"GP":
        return None
    vlaggen = blob[3]
    if vlaggen & 0x10:  # lege geometrie
        return None
    omhullend = [0, 32, 48, 48, 64][(vlaggen >> 1) & 0x07]
    start = 8 + omhullend
    return _wkb(blob, start)[0]


def _wkb(buf: bytes, i: int):
    """Leest één WKB-object vanaf positie i. Geeft (geometrie, nieuwe positie)."""
    orde = "<" if buf[i] == 1 else ">"
    soort = struct.unpack_from(orde + "I", buf, i + 1)[0]
    i += 5
    # ISO-WKB telt er 1000 (Z), 2000 (M) of 3000 (ZM) bij op. Die extra
    # ordinaten worden gelezen en weggegooid: een kaart heeft ze niet nodig.
    extra = {0: 0, 1: 1, 2: 1, 3: 2}[soort // 1000]
    soort %= 1000
    breedte = 2 + extra

    def punten(n, j):
        uit = []
        for _ in range(n):
            waarden = struct.unpack_from(orde + "d" * breedte, buf, j)
            uit.append([waarden[0], waarden[1]])
            j += 8 * breedte
        return uit, j

    if soort == 1:
        p, i = punten(1, i)
        return {"type": "Point", "coordinates": p[0]}, i
    if soort == 2:
        n = struct.unpack_from(orde + "I", buf, i)[0]
        p, i = punten(n, i + 4)
        return {"type": "LineString", "coordinates": p}, i
    if soort == 3:
        ringen = struct.unpack_from(orde + "I", buf, i)[0]
        i += 4
        uit = []
        for _ in range(ringen):
            n = struct.unpack_from(orde + "I", buf, i)[0]
            p, i = punten(n, i + 4)
            uit.append(p)
        return {"type": "Polygon", "coordinates": uit}, i
    if soort in (4, 5, 6):
        aantal = struct.unpack_from(orde + "I", buf, i)[0]
        i += 4
        delen = []
        for _ in range(aantal):
            deel, i = _wkb(buf, i)
            delen.append(deel["coordinates"])
        naam = {4: "MultiPoint", 5: "MultiLineString", 6: "MultiPolygon"}[soort]
        return {"type": naam, "coordinates": delen}, i
    raise ValueError(f"WKB-soort {soort} wordt hier niet gelezen")


def afronden(geometrie: dict, decimalen: int) -> dict:
    """Coördinaten afronden. Vijf decimalen is ongeveer één meter.

    Pure functie, zie --zelftest.
    """
    def loop(c):
        if isinstance(c, list) and c and isinstance(c[0], (int, float)):
            return [round(c[0], decimalen), round(c[1], decimalen)]
        return [loop(d) for d in c]
    return {"type": geometrie["type"], "coordinates": loop(geometrie["coordinates"])}


def omreken(geometrie: dict) -> dict:
    """Zet elke coördinaat in een geometrie van Rijksdriehoek naar graden."""
    def loop(c):
        if isinstance(c, list) and c and isinstance(c[0], (int, float)):
            return list(rd_naar_wgs84(c[0], c[1]))
        return [loop(d) for d in c]
    return {"type": geometrie["type"], "coordinates": loop(geometrie["coordinates"])}


# ── Raakt dit waterlichaam deze gemeente? ─────────────────────────────────

def vereenvoudig(punten, tolerantie: float):
    """Douglas-Peucker: haalt punten weg die de lijn nauwelijks verleggen.

    Een gemeentegrens van PDOK telt al gauw tienduizenden punten. Elk punt van
    elk waterlichaam daartegen aan houden is een vermenigvuldiging die in de
    tientallen miljoenen loopt, en dan lijkt het script vast te zitten terwijl
    het gewoon rekent. Vereenvoudigen tot enkele tientallen meters maakt dat
    honderden keren goedkoper.

    Dat is een benadering, en het gevolg staat in de uitleg op de pagina: een
    watergang die een gemeente over enkele meters schampt kan er door dit
    vereenvoudigen net binnen of buiten vallen. Iteratief en niet recursief,
    want een ring met tienduizenden punten legt de recursiegrens om.

    Pure functie, zie --zelftest.
    """
    if len(punten) < 3:
        return list(punten)
    houden = [False] * len(punten)
    houden[0] = houden[-1] = True
    stapel = [(0, len(punten) - 1)]
    while stapel:
        begin, eind = stapel.pop()
        if eind <= begin + 1:
            continue
        x1, y1 = punten[begin][0], punten[begin][1]
        x2, y2 = punten[eind][0], punten[eind][1]
        dx, dy = x2 - x1, y2 - y1
        noemer = math.hypot(dx, dy)
        verst, afstand = -1, 0.0
        for i in range(begin + 1, eind):
            x, y = punten[i][0], punten[i][1]
            d = (abs(dy * x - dx * y + x2 * y1 - y2 * x1) / noemer if noemer
                 else math.hypot(x - x1, y - y1))
            if d > afstand:
                verst, afstand = i, d
        if afstand > tolerantie and verst > 0:
            houden[verst] = True
            stapel.append((begin, verst))
            stapel.append((verst, eind))
    return [p for p, h in zip(punten, houden) if h]


def kern(punten):
    """De vier punten die de vorm van een ring nog het beste vasthouden.

    Nodig voor ringen die onder de vier punten zakken: minder dan vier is geen
    vlak meer. De eerste versie viel dan terug op het ONGEWIJZIGDE origineel,
    en dat brak de belangrijkste eigenschap van vereenvoudigen: een grovere
    tolerantie hield ineens méér punten over, omdat er bij een grovere
    tolerantie juist meer ringen omklappen naar volle resolutie. Op de echte
    data scheelde dat 36.000 punten de verkeerde kant op.

    Wat er nu gebeurt: het beginpunt, het punt dat daar het verst vandaan
    ligt, en het punt dat het verst van de lijn tussen die twee ligt. Nooit
    meer dan het origineel, dus de eigenschap blijft staan.

    Pure functie, zie --zelftest.
    """
    if len(punten) < 4:
        return list(punten)
    p0 = punten[0]
    ver = max(punten[1:], key=lambda p: (p[0] - p0[0]) ** 2 + (p[1] - p0[1]) ** 2)
    dx, dy = ver[0] - p0[0], ver[1] - p0[1]
    noemer = math.hypot(dx, dy) or 1.0
    derde = max(punten[1:], key=lambda p:
                abs(dy * p[0] - dx * p[1] + ver[0] * p0[1] - ver[1] * p0[0]) / noemer)
    uniek = []
    for p in (p0, ver, derde):
        if p not in uniek:
            uniek.append(p)
    return uniek + [p0] if uniek[-1] != p0 else uniek


def vereenvoudig_geometrie(geometrie: dict, tolerantie: float) -> dict:
    """Hetzelfde, maar over elke lijn en ring van een geometrie."""
    def loop(c):
        if isinstance(c, list) and c and isinstance(c[0], (int, float)):
            return c
        if isinstance(c, list) and c and isinstance(c[0], list) \
                and c[0] and isinstance(c[0][0], (int, float)):
            vereenvoudigd = vereenvoudig(c, tolerantie)
            # Een ring moet een ring blijven. Zakt hij onder de vier punten,
            # dan een minimale driehoek uit het origineel — niet het origineel
            # zelf, want dan houdt een grovere tolerantie méér punten over.
            return vereenvoudigd if len(vereenvoudigd) >= 4 else kern(c)
        return [loop(d) for d in c]
    return {"type": geometrie["type"], "coordinates": loop(geometrie["coordinates"])}


def punt_in_ring(punt, ring) -> bool:
    """Ray casting. Pure functie, zie --zelftest."""
    x, y = punt
    binnen = False
    for i in range(len(ring)):
        x1, y1 = ring[i - 1][0], ring[i - 1][1]
        x2, y2 = ring[i][0], ring[i][1]
        if (y1 > y) != (y2 > y) and y2 != y1:
            snij = x1 + (y - y1) / (y2 - y1) * (x2 - x1)
            if snij > x:
                binnen = not binnen
    return binnen


def kruist(a1, a2, b1, b2) -> bool:
    """Kruisen twee lijnstukken elkaar? Pure functie, zie --zelftest."""
    def richting(p, q, r):
        w = (q[1] - p[1]) * (r[0] - q[0]) - (q[0] - p[0]) * (r[1] - q[1])
        return 0 if abs(w) < 1e-12 else (1 if w > 0 else 2)
    d1, d2 = richting(a1, a2, b1), richting(a1, a2, b2)
    d3, d4 = richting(b1, b2, a1), richting(b1, b2, a2)
    return d1 != d2 and d3 != d4


def omhullende(coords):
    """De begrenzende rechthoek van een genest coördinatenlijstje."""
    punten = list(alle_punten(coords))
    xs = [p[0] for p in punten]
    ys = [p[1] for p in punten]
    return (min(xs), min(ys), max(xs), max(ys)) if punten else None


def alle_punten(c):
    if isinstance(c, list) and c and isinstance(c[0], (int, float)):
        yield c
    elif isinstance(c, list):
        for d in c:
            yield from alle_punten(d)


def lijnstukken(c):
    """Elk opeenvolgend paar punten in elke lijn of ring van een geometrie."""
    if isinstance(c, list) and c and isinstance(c[0], (int, float)):
        return
    if isinstance(c, list) and c and isinstance(c[0], list) \
            and c[0] and isinstance(c[0][0], (int, float)):
        for i in range(len(c) - 1):
            yield c[i], c[i + 1]
        return
    for d in c or []:
        yield from lijnstukken(d)


def ringen_van(geometrie: dict):
    """De buitenringen van een (Multi)Polygon. Andere soorten hebben er geen."""
    soort, c = geometrie.get("type"), geometrie.get("coordinates")
    if soort == "Polygon":
        return [c[0]] if c else []
    if soort == "MultiPolygon":
        return [poly[0] for poly in c if poly]
    return []


def in_doos(punt, doos) -> bool:
    return doos[0] <= punt[0] <= doos[2] and doos[1] <= punt[1] <= doos[3]


def dozen_raken(a, b) -> bool:
    return not (a[0] > b[2] or b[0] > a[2] or a[1] > b[3] or b[1] > a[3])


def doos_van(p, q):
    return (min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1]))


def raakt(a: dict, b: dict, doos_a=None, doos_b=None) -> bool:
    """Raken twee geometrieën elkaar? Pure functie, zie --zelftest.

    Drie proeven, want geen ervan is op zichzelf genoeg: een lijn kan volledig
    binnen een vlak liggen (geen kruising), een vlak kan een ander volledig
    omvatten (geen punt van de eerste ligt in de tweede), en twee vlakken
    kunnen elkaar overlappen zonder dat een hoekpunt binnen valt.

    De omhullenden mogen worden meegegeven; die één keer per geometrie
    berekenen scheelt in een lus over honderden paren een veelvoud aan werk.
    Punten die buiten de omhullende van de ander liggen worden overgeslagen
    vóór de dure straaltoets, want dat is een vergelijking in plaats van een
    ronde langs de hele ring.
    """
    ba = doos_a or omhullende(a.get("coordinates"))
    bb = doos_b or omhullende(b.get("coordinates"))
    if not ba or not bb:
        return False
    if not dozen_raken(ba, bb):
        return False
    punten_a = [p for p in alle_punten(a.get("coordinates")) if in_doos(p, bb)]
    for ring in ringen_van(b):
        if any(punt_in_ring(p, ring) for p in punten_a):
            return True
    punten_b = [p for p in alle_punten(b.get("coordinates")) if in_doos(p, ba)]
    for ring in ringen_van(a):
        if any(punt_in_ring(p, ring) for p in punten_b):
            return True
    # Op de omhullende van de lijnstukken zelf filteren en niet op hun
    # uiteinden: twee stukken kunnen elkaar kruisen terwijl geen van de vier
    # punten in de doos van de ander ligt. Een lijn dwars door een vlak is
    # precies dat geval, en de zelftest houdt het vast.
    stukken_b = [(p, q, doos_van(p, q)) for p, q in lijnstukken(b.get("coordinates"))]
    stukken_b = [t for t in stukken_b if dozen_raken(t[2], ba)]
    for a1, a2 in lijnstukken(a.get("coordinates")):
        doos_a = doos_van(a1, a2)
        if not dozen_raken(doos_a, bb):
            continue
        for b1, b2, doos_b in stukken_b:
            if dozen_raken(doos_a, doos_b) and kruist(a1, a2, b1, b2):
                return True
    return False


# ── Bronnen ───────────────────────────────────────────────────────────────

def veld(rij: dict, kandidaten, standaard=None):
    laag = {k.lower(): v for k, v in rij.items()}
    for k in kandidaten:
        if k.lower() in laag and laag[k.lower()] is not None:
            return laag[k.lower()]
    return standaard


def lees_geopackage(pad: Path) -> list[dict]:
    """Alle objecten met een waterlichaamcode, als GeoJSON-features in RD."""
    uit: list[dict] = []
    with sqlite3.connect(f"file:{pad}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        try:
            lagen = db.execute("SELECT table_name FROM gpkg_contents "
                               "WHERE data_type = 'features'").fetchall()
        except sqlite3.DatabaseError:
            return []
        for laag in lagen:
            tabel = laag["table_name"]
            kolommen = [r["name"] for r in db.execute(f'PRAGMA table_info("{tabel}")')]
            if not veld({k: k for k in kolommen}, KOL_CODE):
                # Stroomgebieddistricten en dergelijke dragen geen
                # waterlichaamcode en horen hier niet bij; overslaan is beter
                # dan objecten zonder sleutel meenemen.
                continue
            for rij in db.execute(f'SELECT * FROM "{tabel}"'):
                gegevens = dict(rij)
                blob = next((v for v in gegevens.values() if isinstance(v, bytes)), None)
                if not blob:
                    continue
                meetkunde = wkb_naar_geojson(blob)
                if not meetkunde:
                    continue
                uit.append({
                    "type": "Feature",
                    "geometry": meetkunde,
                    "properties": {
                        "id": str(veld(gegevens, KOL_CODE) or "").strip(),
                        "naam": str(veld(gegevens, KOL_NAAM) or "").strip(),
                        "laag": tabel,
                    },
                })
    return uit


def haal(url: str, params: dict) -> bytes:
    volledig = f"{url}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(volledig, timeout=300) as r:
        return r.read()


def pdok_lagen() -> list[str]:
    tekst = haal(WFS_PDOK, {"service": "WFS", "version": "2.0.0",
                            "request": "GetCapabilities"}).decode("utf-8", "replace")
    namen, i = [], 0
    while True:
        i = tekst.find("<Name>", i)
        if i < 0:
            break
        j = tekst.find("</Name>", i)
        namen.append(tekst[i + 6:j].strip())
        i = j
    return namen


def gemeentevlakken(laag: str, namen: set[str], doos=None) -> dict[str, dict]:
    """De grenzen van de gemeenten die het dashboard kent, in graden.

    Met een omhullende erbij: alle 342 gemeenten van Nederland ophalen op volle
    resolutie is tientallen megabytes voor tien die we nodig hebben, en dat
    duurt lang genoeg om op vastlopen te lijken. De omhullende komt uit de
    waterlichamen die we net hebben omgerekend, dus hij past zich vanzelf aan.

    De asvolgorde van een bbox is bij WFS 2.0 een bekende voetangel: met de
    URN-vorm van EPSG:4326 gaat het breedte/lengte, met de korte vorm
    lengte/breedte. In plaats van te kiezen worden beide geprobeerd en wint
    degene die iets teruggeeft — een verkeerde gok levert anders stil nul
    gemeenten op.
    """
    basis = {"service": "WFS", "version": "2.0.0", "request": "GetFeature",
             "typeNames": laag, "outputFormat": "application/json",
             "srsName": "EPSG:4326", "count": "1000"}
    pogingen = [dict(basis)]
    if doos:
        rand = 0.05
        x1, y1, x2, y2 = doos[0] - rand, doos[1] - rand, doos[2] + rand, doos[3] + rand
        pogingen = [
            {**basis, "bbox": f"{y1},{x1},{y2},{x2},urn:ogc:def:crs:EPSG::4326"},
            {**basis, "bbox": f"{x1},{y1},{x2},{y2},EPSG:4326"},
        ] + pogingen

    for nummer, params in enumerate(pogingen, 1):
        ruw = json.loads(haal(WFS_PDOK, params))
        kenmerken = ruw.get("features", [])
        if not kenmerken:
            continue
        uit: dict[str, dict] = {}
        for f in kenmerken:
            naam = str(veld(f.get("properties", {}), ("naam", "gemeentenaam", "naam_2")) or "")
            slug = naam.strip().lower().replace(" ", "-")
            if slug in namen and f.get("geometry"):
                uit[slug] = f["geometry"]
        print(f"  {len(kenmerken)} gemeenten opgehaald"
              + (f" (poging {nummer})" if nummer > 1 else "")
              + f", {len(uit)} daarvan staan in het dashboard")
        if uit:
            return uit
    return {}


def normaliseer(geometrie: dict) -> dict:
    """Lengte vóór breedte, zoals GeoJSON en Leaflet het willen.

    Een WFS die om EPSG:4326 wordt gevraagd levert soms breedte/lengte. Voor
    Nederland is dat te herkennen: breedte ligt rond de 51-53, lengte rond de
    3-7. Hetzelfde probleem als bij de N2000-vlakken, en het levert een lege
    kaart op zonder foutmelding. Pure functie, zie --zelftest.
    """
    def punt(c):
        x, y = c[0], c[1]
        if abs(x) > 180 or abs(y) > 90:
            raise SystemExit(f"Coördinaten staan in een geprojecteerd stelsel "
                             f"({x:.0f}, {y:.0f}) in plaats van in graden.")
        if 50 <= x <= 54 and 3 <= y <= 8:
            return [y, x]
        return [x, y]

    def loop(c):
        if isinstance(c, list) and c and isinstance(c[0], (int, float)):
            return punt(c)
        return [loop(d) for d in c]
    return {"type": geometrie["type"], "coordinates": loop(geometrie["coordinates"])}


def zelftest() -> int:
    fouten = []
    # De oorsprong van het stelsel is de toren in Amersfoort; daar moet de
    # omrekening exact op vallen. Wijkt dit af, dan klopt een coëfficiënt niet.
    lam, phi = rd_naar_wgs84(RD_X0, RD_Y0)
    if abs(phi - 52.1551744) > 1e-6 or abs(lam - 5.3872062) > 1e-6:
        fouten.append(f"de oorsprong komt niet uit: {lam}, {phi}")
    # De schaal, getoetst tegen de meetkunde van de aardbol in plaats van
    # tegen een onthouden ijkpunt. Eén graad breedte is ongeveer 111,1 km en
    # één graad lengte op deze breedte ongeveer 68,3 km; wijkt de formule daar
    # meer dan een procent van af, dan klopt een coëfficiënt niet. Deze toets
    # staat los van de formule zelf, en dat is precies waarom hij hier staat:
    # een ijkpunt dat je uit je hoofd opschrijft toetst je geheugen, niet je
    # code.
    lam0, phi0 = rd_naar_wgs84(RD_X0, RD_Y0)
    lam_n, phi_n = rd_naar_wgs84(RD_X0, RD_Y0 + 1000)
    lam_o, phi_o = rd_naar_wgs84(RD_X0 + 1000, RD_Y0)
    graden_noord = (phi_n - phi0) * 111_132
    graden_oost = (lam_o - lam0) * 111_320 * math.cos(math.radians(RD_PHI0))
    if not 990 < graden_noord < 1010:
        fouten.append(f"1000 m noord levert {graden_noord:.0f} m aan breedte")
    if not 990 < graden_oost < 1010:
        fouten.append(f"1000 m oost levert {graden_oost:.0f} m aan lengte")
    # En de richting: noord hoort de breedte te verhogen, oost de lengte.
    if phi_n <= phi0 or lam_o <= lam0 or abs(lam_n - lam0) > 1e-4 or abs(phi_o - phi0) > 1e-4:
        fouten.append("noord en oost lopen door elkaar in de omrekening")
    # Een hoek van Nederland moet in Nederland uitkomen; vangt een omgedraaid
    # of ontspoord paar.
    lam, phi = rd_naar_wgs84(233000, 582000)
    if not (6.5 < lam < 7.3 and 53.0 < phi < 53.6):
        fouten.append(f"het noordoosten van Groningen komt uit op {lam}, {phi}")

    # WKB: een vierkant als polygon, little endian, zonder Z of M.
    ring = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0)]
    wkb = struct.pack("<BII", 1, 3, 1) + struct.pack("<I", len(ring))
    for x, y in ring:
        wkb += struct.pack("<dd", x, y)
    blob = b"GP" + bytes([0, 0x01]) + struct.pack("<i", 28992) + wkb
    g = wkb_naar_geojson(blob)
    if not g or g["type"] != "Polygon" or len(g["coordinates"][0]) != 5:
        fouten.append(f"een polygon wordt niet uit de blob gelezen: {g}")
    elif g["coordinates"][0][1] != [10.0, 0.0]:
        fouten.append("de coördinaten uit de blob kloppen niet")
    # Met omhullende in de kop moet het net zo goed gaan; die staat tussen de
    # kop en de WKB en werd hier bijna overgeslagen.
    met_env = b"GP" + bytes([0, 0x03]) + struct.pack("<i", 28992) \
        + struct.pack("<dddd", 0, 10, 0, 10) + wkb
    if wkb_naar_geojson(met_env) != g:
        fouten.append("een blob mét omhullende in de kop wordt fout gelezen")
    if wkb_naar_geojson(b"nietsvan") is not None:
        fouten.append("een blob zonder GP-kop wordt toch gelezen")

    vierkant = {"type": "Polygon", "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]]}
    if not punt_in_ring([5, 5], vierkant["coordinates"][0]):
        fouten.append("een punt binnen het vlak wordt niet herkend")
    if punt_in_ring([15, 5], vierkant["coordinates"][0]):
        fouten.append("een punt buiten het vlak wordt binnen gerekend")
    if not kruist([0, 0], [10, 10], [0, 10], [10, 0]):
        fouten.append("twee kruisende lijnstukken worden niet herkend")
    if kruist([0, 0], [1, 1], [5, 5], [6, 6]):
        fouten.append("twee losse lijnstukken kruisen ten onrechte")

    # De drie proeven van raakt(), elk met een geval dat de andere twee missen.
    lijn_binnen = {"type": "LineString", "coordinates": [[2, 2], [8, 8]]}
    if not raakt(lijn_binnen, vierkant):
        fouten.append("een lijn volledig binnen het vlak raakt het niet")
    lijn_door = {"type": "LineString", "coordinates": [[-5, 5], [15, 5]]}
    if not raakt(lijn_door, vierkant):
        fouten.append("een lijn dwars door het vlak raakt het niet")
    groter = {"type": "Polygon",
              "coordinates": [[[-5, -5], [15, -5], [15, 15], [-5, 15], [-5, -5]]]}
    if not raakt(vierkant, groter) or not raakt(groter, vierkant):
        fouten.append("een vlak binnen een ander vlak raakt het niet")
    ver = {"type": "LineString", "coordinates": [[100, 100], [110, 110]]}
    if raakt(ver, vierkant):
        fouten.append("een geometrie ver weg raakt het vlak toch")

    # Vereenvoudigen: punten die niets aan de lijn veranderen gaan weg, de
    # uiteinden blijven, en een vorm blijft herkenbaar dezelfde vorm.
    recht = [[0, 0], [1, 0.0001], [2, 0], [3, 0.0001], [4, 0]]
    if vereenvoudig(recht, 0.01) != [[0, 0], [4, 0]]:
        fouten.append(f"een vrijwel rechte lijn wordt niet vereenvoudigd: {vereenvoudig(recht, 0.01)}")
    knik = [[0, 0], [1, 0], [2, 5], [3, 0], [4, 0]]
    if [2, 5] not in vereenvoudig(knik, 0.01):
        fouten.append("een echte knik wordt weggegooid")
    if vereenvoudig([[0, 0], [1, 1]], 0.01) != [[0, 0], [1, 1]]:
        fouten.append("twee punten overleven het vereenvoudigen niet")
    # Een ring die te klein zou worden houdt zijn oorspronkelijke vorm: minder
    # dan vier punten is geen vlak meer.
    rond = {"type": "Polygon", "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]]}
    if len(vereenvoudig_geometrie(rond, 100)["coordinates"][0]) < 4:
        fouten.append("een vlak wordt tot een lijn vereenvoudigd")
    # DE eigenschap van vereenvoudigen: grover mag nooit méér punten opleveren.
    # Precies dat ging mis, en niet zichtbaar — het bestand werd gewoon groter
    # dan verwacht. Een veelvlak met veel kleine deelvlakken legt het bloot,
    # want die zakken als eerste onder de vier punten.
    snippers = {"type": "MultiPolygon", "coordinates": [
        [[[i, 0], [i + 0.3, 0.05], [i + 0.6, 0], [i + 0.3, -0.05], [i, 0]]] for i in range(40)
    ] + [[[[0, 0], [10, 0.01], [20, 0], [30, 0.01], [40, 0], [40, 20], [0, 20], [0, 0]]]]}
    tel = lambda g: sum(1 for _ in alle_punten(g["coordinates"]))
    reeks = [tel(vereenvoudig_geometrie(snippers, t))
             for t in (0.001, 0.01, 0.1, 0.5, 2.0)]
    if reeks != sorted(reeks, reverse=True):
        fouten.append(f"een grovere tolerantie levert méér punten op: {reeks}")
    if reeks[-1] > tel(snippers):
        fouten.append("vereenvoudigen levert meer punten dan het origineel")
    # En een ring blijft een ring: minstens vier punten, begin is eind.
    for deel in vereenvoudig_geometrie(snippers, 2.0)["coordinates"]:
        if len(deel[0]) < 4 or deel[0][0] != deel[0][-1]:
            fouten.append(f"een vereenvoudigde ring is geen ring meer: {deel[0]}")
            break

    # En vereenvoudigen mag het antwoord van raakt() niet omgooien op een
    # geometrie die er ruim in- of uitligt.
    fijn = {"type": "LineString", "coordinates": [[2 + i / 1000, 2] for i in range(2000)]}
    if not raakt(vereenvoudig_geometrie(fijn, 0.0002), rond):
        fouten.append("na vereenvoudigen raakt een lijn het vlak niet meer")

    rond = afronden({"type": "LineString", "coordinates": [[5.1234567, 52.7654321]]}, 5)
    if rond["coordinates"] != [[5.12346, 52.76543]]:
        fouten.append(f"afronden klopt niet: {rond['coordinates']}")
    if afronden({"type": "Polygon", "coordinates": [[[1.123456789, 2.987654321]]]}, 5) \
            ["coordinates"] != [[[1.12346, 2.98765]]]:
        fouten.append("afronden werkt niet door in geneste ringen")

    if normaliseer({"type": "Point", "coordinates": [52.1, 5.4]})["coordinates"] != [5.4, 52.1]:
        fouten.append("een omgedraaid paar wordt niet rechtgezet")
    if normaliseer({"type": "Point", "coordinates": [5.4, 52.1]})["coordinates"] != [5.4, 52.1]:
        fouten.append("een goed paar wordt ten onrechte omgedraaid")

    for f in fouten:
        print("  FOUT:", f)
    print("Zelftest KRW-geometrie:", "geslaagd" if not fouten else f"{len(fouten)} fout(en)")
    return 1 if fouten else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bestanden", nargs="*", help="de map met de GeoPackage-bestanden")
    ap.add_argument("--zelftest", action="store_true", help="toets de rekenkern en stop")
    ap.add_argument("--lagen", action="store_true",
                    help="toon welke lagen PDOK aanbiedt voor gemeentegrenzen en stop")
    ap.add_argument("--vol", action="store_true",
                    help="schrijf de geometrie op volle resolutie weg (groter bestand)")
    ap.add_argument("--geenkoppeling", action="store_true",
                    help="alleen de vlakken wegschrijven, gemeenten niet aanraken")
    args = ap.parse_args()

    if args.zelftest:
        return zelftest()

    if args.lagen:
        namen = pdok_lagen()
        raak = [n for n in namen if any(p in n.lower() for p in PATROON_GEMEENTE)]
        print(f"{WFS_PDOK} ({len(namen)} lagen)")
        for n in raak or namen[:20]:
            print(f"   {n}")
        return 0

    if not args.bestanden:
        raise SystemExit(
            "Geef de map met de KRW-geometrie mee.\n\n"
            "Die haal je op via https://www.waterkwaliteitsportaal.nl/download-data;\n"
            "kies de oppervlaktewaterlichamen en de grondwaterlichamen als GeoPackage.\n"
            "Kijken wat erin zit kan met:\n"
            "  python3 scripts/importeer_krw.py --geometrie <map>"
        )

    paden: list[Path] = []
    for argument in args.bestanden:
        pad = Path(argument).expanduser()
        if not pad.exists():
            raise SystemExit(f"Niet gevonden: {pad}")
        paden.extend(sorted(pad.rglob("*.gpkg")) if pad.is_dir() else [pad])
    if not paden:
        raise SystemExit("Geen .gpkg-bestanden gevonden. Levert de download alleen "
                         "shapefiles, kies dan de GeoPackage-variant.")

    kenmerken: list[dict] = []
    for pad in paden:
        deel = lees_geopackage(pad)
        print(f"  {pad.name}: {len(deel)} objecten met een waterlichaamcode")
        kenmerken.extend(deel)
    if not kenmerken:
        raise SystemExit("Geen objecten met een waterlichaamcode. Controleer met "
                         "'importeer_krw.py --geometrie <map>' welke kolommen erin zitten.")

    # Alleen de waterlichamen waar we oordelen van hebben. Het landelijke
    # bestand bevat er honderden; de rest meesturen maakt de pagina traag
    # zonder er iets aan toe te voegen.
    if not OORDELEN.exists():
        raise SystemExit(f"{OORDELEN} bestaat nog niet. Draai eerst importeer_krw.py.")
    oordelen = json.loads(OORDELEN.read_text(encoding="utf-8"))
    bekend = {w["id"] for sleutel in ("waterlichamen", "grondwaterlichamen")
              for w in oordelen.get(sleutel, [])}
    gekozen = [f for f in kenmerken if f["properties"]["id"] in bekend]
    zonder = bekend - {f["properties"]["id"] for f in gekozen}
    print(f"{len(gekozen)} van {len(kenmerken)} objecten horen bij een waterlichaam "
          f"met een oordeel ({len(bekend) - len(zonder)} van de {len(bekend)} gedekt).")
    if zonder:
        # Ongedekte waterlichamen bij naam noemen: stil verdwijnen van de kaart
        # is precies wat je niet wilt merken als iemand ernaar zoekt.
        toon = sorted(zonder)[:8]
        print(f"  Zonder geometrie: {', '.join(toon)}"
              + (f" en {len(zonder) - len(toon)} meer" if len(zonder) > len(toon) else ""))
    if not gekozen:
        raise SystemExit("Geen enkel waterlichaam uit de oordelen komt voor in de "
                         "geometrie. Horen de twee downloads bij dezelfde planperiode?")

    for f in gekozen:
        f["geometry"] = omreken(f["geometry"])
        # Het bestand gaat mee in git en wordt door elke bezoeker van de
        # pagina geladen, dus het loont om er lucht uit te halen. Twee
        # knoppen, allebei op de echte data nagemeten:
        #
        #   * Vereenvoudigen tot TIEN meter haalt er een vijfde af. Vijf meter
        #     deed niets — de bron is zelf al ongeveer zo grof — en twintig
        #     wordt zichtbaar als je op één watergang inzoomt. Tien meter is
        #     bij gemeenteschaal ongeveer één beeldpunt.
        #   * Coördinaten op de METER in plaats van op de centimeter scheelt
        #     nog eens een zesde. Zeven decimalen is landmeterswerk; op een
        #     kaart waar één beeldpunt tien meter is, is dat onzin-precisie.
        #
        # Samen ongeveer een derde van het bestand. Wie de volle resolutie
        # wil: --vol.
        if not args.vol:
            f["geometry"] = vereenvoudig_geometrie(f["geometry"], 0.0001)
            f["geometry"] = afronden(f["geometry"], 5)

    VLAKKEN.parent.mkdir(parents=True, exist_ok=True)
    VLAKKEN.write_text(json.dumps(
        {"type": "FeatureCollection", "features": gekozen}, ensure_ascii=False), encoding="utf-8")
    grootte = VLAKKEN.stat().st_size / 1_000_000
    print(f"Geschreven: {VLAKKEN} ({len(gekozen)} objecten, omgerekend naar graden, "
          f"{grootte:.1f} MB)")
    if grootte > 5:
        print("  Dat is fors voor een bestand dat elke bezoeker laadt; overweeg minder "
              "gebieden of een grovere vereenvoudiging.")

    if args.geenkoppeling:
        print("Gemeenten niet aangeraakt (--geenkoppeling).")
        return 0

    # ── De koppeling met gemeenten ───────────────────────────────────────
    # De gemeenten uit het register (index.json), plus mappen die er (nog) niet
    # in staan: een nieuwe gemeente staat eerst in het register en krijgt
    # haar map pas later.
    slugs = {p.name for p in GEMEENTEN.iterdir() if p.is_dir()} if GEMEENTEN.exists() else set()
    try:
        slugs |= {g["slug"] for g in json.loads((GEMEENTEN / "index.json").read_text(encoding="utf-8"))
                  .get("gemeenten", []) if g.get("slug")}
    except (OSError, ValueError):
        pass
    if not slugs:
        print("Geen gemeenten in data/gemeenten/; koppeling overgeslagen.")
        return 0
    namen = pdok_lagen()
    laag = next((n for n in namen if any(p in n.lower() for p in PATROON_GEMEENTE)), None)
    if not laag:
        raise SystemExit("Geen gemeentelaag gevonden bij PDOK. Draai --lagen en pas "
                         "PATROON_GEMEENTE bovenin dit script aan.")
    print(f"Gemeentegrenzen uit {laag} — ophalen…")
    doos = omhullende([f["geometry"]["coordinates"] for f in gekozen])
    vlakken = {slug: normaliseer(g)
               for slug, g in gemeentevlakken(laag, slugs, doos).items()}
    ontbreekt = slugs - set(vlakken)
    if ontbreekt:
        print(f"  Geen grens gevonden voor: {', '.join(sorted(ontbreekt))}")
    if not vlakken:
        raise SystemExit("Geen enkele gemeentegrens herkend; de koppeling zou alles leegmaken.")

    # Vereenvoudigen vóór het snijden. Zonder dit loopt de vergelijking van
    # honderden waterlichamen tegen gemeentegrenzen van tienduizenden punten in
    # de tientallen miljoenen bewerkingen, en dan lijkt het script vast te
    # zitten. Ongeveer 20 meter; het bestand dat naar de kaart gaat houdt zijn
    # volle resolutie, dit geldt alleen voor de vraag wie wie raakt.
    tolerantie = 0.0002
    grof = {slug: vereenvoudig_geometrie(g, tolerantie) for slug, g in vlakken.items()}
    dozen = {slug: omhullende(g["coordinates"]) for slug, g in grof.items()}
    print(f"Snijden met {len(grof)} gemeentegrenzen (vereenvoudigd tot ~20 m)…")

    per_code: dict[str, list[str]] = {}
    for nummer, f in enumerate(gekozen, 1):
        code = f["properties"]["id"]
        vorm = vereenvoudig_geometrie(f["geometry"], tolerantie)
        eigen_doos = omhullende(vorm["coordinates"])
        for slug, grens in grof.items():
            if slug in per_code.get(code, []):
                continue
            if raakt(vorm, grens, eigen_doos, dozen[slug]):
                per_code.setdefault(code, []).append(slug)
        if nummer % 25 == 0 or nummer == len(gekozen):
            print(f"  {nummer}/{len(gekozen)} objecten vergeleken")

    gewijzigd = 0
    for sleutel in ("waterlichamen", "grondwaterlichamen"):
        for w in oordelen.get(sleutel, []):
            gevonden = sorted(per_code.get(w["id"], []))
            if gevonden and w.get("gemeenten") != gevonden:
                w["gemeenten"] = gevonden
                gewijzigd += 1
    OORDELEN.write_text(json.dumps(oordelen, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    # Tellen wat er in het bestand staat en niet wat deze draai veranderde:
    # een tweede draai wijzigt niets en meldde daardoor "gekoppeld bij 0",
    # wat las alsof de koppeling stuk was.
    met = sum(1 for sleutel in ("waterlichamen", "grondwaterlichamen")
              for w in oordelen.get(sleutel, []) if w.get("gemeenten"))
    totaal = sum(len(oordelen.get(sleutel, []))
                 for sleutel in ("waterlichamen", "grondwaterlichamen"))
    print(f"{met} van de {totaal} waterlichamen heeft nu een gemeente"
          + (f" ({gewijzigd} gewijzigd in deze draai)" if gewijzigd
             else " (deze draai veranderde er niets aan)") + ".")
    print("Let op: die koppeling is afgeleid uit de geometrie en staat niet in de bron. "
          "De pagina zegt dat erbij.")
    print("Draai hierna: node scripts/valideer_stikstof.mjs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
