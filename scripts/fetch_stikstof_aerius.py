#!/usr/bin/env python3
"""
ETL: AERIUS + PDOK → data/stikstof/depositie.json en gebieden.geojson

Rekent de stikstofdepositie per hexagoon terug naar cijfers per Natura
2000-gebied: op oppervlakte gewogen gemiddelde depositie, de laagste KDW van
het gebied, en het aandeel overbelast areaal.

    python3 scripts/fetch_stikstof_aerius.py --jaar 2023 --versie M25
    python3 scripts/fetch_stikstof_aerius.py --jaar 2023 --versie M25 --gemeente kaag-en-braassem
    python3 scripts/fetch_stikstof_aerius.py --velden        # wat biedt de bron?
    python3 scripts/fetch_stikstof_aerius.py --capabilities  # welke lagen zijn er?
    python3 scripts/fetch_stikstof_aerius.py --offline --uit /tmp/proef   # fixtures, nooit in data/

DE VORM VAN DE BRON
    AERIUS levert genormaliseerd, over twee lagen:

      depositions:depositions
        { year, receptor_id, zoom_level, total_deposition }

      base_geometries:hexagons_to_relevant_habitats
        { receptor_id, zoom_level, natura2000_area_id, natura2000_area_name,
          habitat_type_id, habitat_type_name, habitat_type_description,
          critical_deposition, surface, coverage }

    De tweede laag draagt gebiedsnaam, KDW én oppervlakte, dus een join op
    (receptor_id, zoom_level) is genoeg. Elke rij is één habitatvlak binnen
    één hexagoon; een hexagoon kan meerdere habitattypen dragen, elk met een
    eigen KDW.

WAAROM OP OPPERVLAKTE GEWOGEN EN NIET PER HEXAGOON GETELD
    Hexagonen tellen geeft elk hexagoon hetzelfde gewicht, ook als er maar
    een paar vierkante meter gevoelige natuur in ligt. `surface` zegt hoeveel
    habitatareaal het werkelijk betreft, en dat is ook wat "aandeel
    overbelast areaal" hoort te betekenen.

WAAROM DE LAAGNAMEN NIET HARDGECODEERD ZIJN
    De laagnamen wijzigen per jaargang, en PDOK hernoemde zijn Natura
    2000-service in 2025. Een verouderde naam levert geen foutmelding op maar
    een lége run die op een geslaagde run lijkt. Dit script leest daarom
    GetCapabilities en kiest op patroon; vindt het niets, dan stopt het met
    de lijst van wél beschikbare lagen.

PER GEMEENTE (--gemeente)
    Zonder --gemeente rekent het script over het vaste kader rond provincie
    Utrecht (BBOX_RD), zoals altijd. Met --gemeente kiest het de Natura
    2000-gebieden waarvan het vlak (PDOK) binnen MARGE_KM van de gemeente ligt
    — gemeten vanaf de rechthoek om de gemeentegrens — en haalt de hexagonen
    op over de vólle omtrek van die gebieden, zodat een gebied op de rand
    niet half wordt meegeteld. De marge is een selectie voor de pagina ('in
    de omgeving'), geen norm: de vergunningverlening kent haar eigen
    rekenafstanden en die worden hier niet nagebootst.

    In die stand blijft elk gebied dat al in depositie.json staat
    ongemoeid: het krijgt alleen de gemeente erbij in 'omgeving'. Alleen
    gebieden die er nog niet waren komen erbij, met hun vlak in
    gebieden.geojson. Zo verandert een nieuwe gemeente niets aan de cijfers
    van de andere.

    'omgeving' zegt voor welke dashboardgemeenten een gebied in de omgeving
    ligt; de pagina toont een gemeente zonder eigen gebied alleen die
    gebieden (anders zag Woudenberg de duinen bij Katwijk). Gebieden uit
    de provinciale run krijgen de dashboardgemeenten in die provincie.

WAT ER NIET IN ZIT
    De herkomstverdeling per sector zit niet in deze lagen. Die komt later
    uit AERIUS Monitor of het CLO; het veld blijft zolang leeg en de pagina
    verbergt dat blok vanzelf.

Alleen de standaardbibliotheek.
"""
import argparse
import hashlib
import json
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "stikstof"
CACHE = WORTEL / "scripts" / ".cache" / "stikstof"
FIXTURES = WORTEL / "scripts" / "fixtures" / "stikstof"

WFS_AERIUS = "https://connect.aerius.nl/opendata/wfs"
WFS_PDOK = "https://service.pdok.nl/rvo/beschermde-gebieden/natura2000/wfs/v2_0"

# Patronen om de juiste laag te herkennen. Volgorde telt: de eerste treffer
# wint, dus het specifieke patroon staat vóór het algemene ("hexagons" zou
# anders "hexagons_to_relevant_habitats" wegkapen).
PATROON_DEPOSITIE = ["depositions:depositions", "deposition"]
PATROON_HABITAT = ["hexagons_to_relevant_habitats", "relevant_habitats"]
PATROON_N2000 = ["protectedsite", "natura2000", "beschermdegebieden"]

PROVINCIE = "Utrecht"
# Met --gemeente: Natura 2000-gebieden binnen deze afstand van de gemeente
# (rechthoek om de grens) horen bij haar omgeving. Zelfde orde als de
# 'Natura 2000 in de buurt' van fetch_natuurdoelen.py.
MARGE_KM = 15
# Ruime bbox rond provincie Utrecht in RD (EPSG:28992). Gebieden die net over
# de provinciegrens liggen maar wel op Utrechts grondgebied neerslaan (Veluwe,
# Rijntakken) vallen hier bewust binnen.
# Let op: een gebied dat over dit kader heen ligt (Veluwe, Rijntakken) telt dan maar voor
# een deel mee. fetch_buitengebied.py rekent met heel Nederland; landelijk.test.mjs
# controleert dat beide hetzelfde cijfer geven.
BBOX_RD = (120000, 440000, 180000, 480000)

# Attribuutnamen, meest waarschijnlijke eerst. Alles loopt via veld(), zodat
# een hernoeming bij de bron één regel is en geen speurtocht.
VELD_RECEPTOR = ("receptor_id", "receptorid", "hexagon_id")
VELD_ZOOM = ("zoom_level", "zoomlevel")
VELD_DEPOSITIE = ("total_deposition", "deposition", "depositie", "totale_depositie")
VELD_JAAR = ("year", "jaar")
VELD_GEBIED = ("natura2000_area_name", "natura2000_area", "area_name", "gebied")
VELD_KDW = ("critical_deposition", "kdw", "critical_load")
VELD_HABITAT = ("habitat_type_description", "habitat_type_name", "habitattype")
VELD_OPPERVLAK = ("surface", "oppervlakte", "area")
VELD_PDOK_NAAM = (
    "sitenameGeographicalnameSpellingSpellingofnameText",  # INSPIRE, sinds 2025
    "naamN2K", "naam", "sitename", "siteName",
)


# ── Netwerk ───────────────────────────────────────────────────────────────

# Wordt gezet door --ververs: dan negeert haal() de cache één run lang.
NEGEER_CACHE = False


def haal(url: str, params: dict, naam: str, offline: bool) -> bytes:
    """Haalt een WFS-antwoord op, met een cache op schijf. Een herhaalde run
    belast de dienst dus niet opnieuw — zelfde afspraak als de regio-pijplijn.

    De cachesleutel bevat een hash van de volledige aanvraag, niet alleen een
    naam. Dat is geen netheid maar noodzaak: toen srsName van Rijksdriehoek
    naar graden ging, bleef een naam-only cache het oude antwoord serveren en
    kreeg je een kaart die leeg was om een reden die niet meer in de code
    stond. Verandert de aanvraag, dan is het een ander bestand.
    """
    if offline:
        fixture = FIXTURES / f"{naam}.json"
        if fixture.exists():
            return fixture.read_bytes()
        raise SystemExit(f"Offline, maar fixture ontbreekt: {fixture}")
    CACHE.mkdir(parents=True, exist_ok=True)
    volledig = f"{url}?{urllib.parse.urlencode(params)}"
    vinger = hashlib.sha1(volledig.encode("utf-8")).hexdigest()[:10]
    pad = CACHE / f"{naam}-{vinger}.bin"
    if pad.exists() and not NEGEER_CACHE:
        return pad.read_bytes()
    with urllib.request.urlopen(volledig, timeout=300) as r:
        data = r.read()
    pad.write_bytes(data)
    return data


def lagen_van(url: str, offline: bool, naam: str) -> list[str]:
    """De namen van alle feature types die deze WFS aanbiedt."""
    xml = haal(url, {"service": "WFS", "request": "GetCapabilities"}, f"caps-{naam}", offline)
    wortel = ET.fromstring(xml)
    namen = []
    for el in wortel.iter():
        if el.tag.endswith("}FeatureType") or el.tag == "FeatureType":
            for kind in el:
                if (kind.tag.endswith("}Name") or kind.tag == "Name") and kind.text:
                    namen.append(kind.text.strip())
    return namen


def kies_laag(namen: list[str], patronen: list[str], dienst: str) -> str:
    """De eerste laag die op een patroon past. Geen match is een harde stop:
    stil doorgaan levert een lege dataset op die op een geslaagde run lijkt."""
    for p in patronen:
        for n in namen:
            if p in n.lower():
                return n
    raise SystemExit(
        f"Geen laag gevonden in {dienst} voor {patronen}.\n"
        f"Beschikbaar:\n  " + "\n  ".join(namen or ["(geen)"]) +
        "\n\nPas de PATROON_*-lijsten bovenin dit script aan."
    )


def features(url: str, laag: str, naam: str, offline: bool, bbox=None, count=None,
             srs="EPSG:28992") -> list[dict]:
    """Haalt features op. `srs` is de projectie van de UITVOER; het bbox-filter
    blijft in RD, want daarin is de regio-afbakening leesbaar.

    Let op de standaard: voor de AERIUS-lagen doet de projectie er niet toe
    (we gebruiken alleen de attributen), maar geometrie die op de kaart komt
    MOET in EPSG:4326 — Leaflet rekent in graden. Zie normaliseer_geometrie.
    """
    params = {
        "service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeNames": laag, "outputFormat": "application/json", "srsName": srs,
    }
    if bbox:
        params["bbox"] = ",".join(str(int(v)) for v in bbox) + ",EPSG:28992"
    if count:
        params["count"] = str(count)
    return json.loads(haal(url, params, naam, offline)).get("features", [])


def normaliseer_geometrie(geometrie: dict) -> dict:
    """Zorgt dat de coördinaten lengte/breedte in graden zijn, zoals GeoJSON
    en Leaflet ze verwachten.

    Twee dingen kunnen misgaan bij een WFS, en beide leveren een lege kaart op
    zonder foutmelding — vandaar dat ze hier hard worden afgevangen:

    1. De dienst levert een geprojecteerd stelsel (Rijksdriehoek: waarden in
       de honderdduizenden). Leaflet zet die ergens in de leegte neer. Dat is
       hier één keer echt gebeurd.
    2. De dienst levert breedte/lengte in plaats van lengte/breedte. Voor
       Nederland is dat te herkennen: breedte ligt rond de 51-53, lengte rond
       de 3-7, dus een paar dat begint met 52 hoort omgedraaid.
    """
    def punt(c):
        x, y = c[0], c[1]
        if abs(x) > 180 or abs(y) > 90:
            raise SystemExit(
                f"Gebiedsgrenzen staan in een geprojecteerd stelsel ({x:.0f}, {y:.0f}) "
                "in plaats van in graden. Vraag de WFS om srsName=EPSG:4326; "
                "Leaflet kan met Rijksdriehoek niets en toont een lege kaart."
            )
        # Nederland: lengte 3-7,5 en breedte 50,5-54. Alleen omdraaien als het
        # paar in die omgedraaide vorm past én in de normale vorm niet.
        if 50 <= x <= 54 and 3 <= y <= 8:
            return [y, x]
        return [x, y]

    soort = geometrie.get("type")
    coords = geometrie.get("coordinates", [])
    if soort == "Polygon":
        return {"type": soort, "coordinates": [[punt(c) for c in ring] for ring in coords]}
    if soort == "MultiPolygon":
        return {"type": soort,
                "coordinates": [[[punt(c) for c in ring] for ring in poly] for poly in coords]}
    return geometrie


def veld(props: dict, kandidaten, standaard=None):
    """Eerste sleutel die bestaat, hoofdletterongevoelig. Attribuutnamen
    verschillen per dienst en per jaargang; dit houdt dat op één plek."""
    laag = {k.lower(): v for k, v in props.items()}
    for k in kandidaten:
        if k.lower() in laag and laag[k.lower()] is not None:
            return laag[k.lower()]
    return standaard


# ── De join ───────────────────────────────────────────────────────────────

def koppel(deposities: list[dict], habitatrijen: list[dict], jaar: int | None) -> dict:
    """Koppelt depositie aan habitatvlakken en vat samen per Natura 2000-gebied.

    Elke habitatrij is één habitatvlak binnen één hexagoon, met een eigen KDW
    en eigen oppervlakte. De depositie hoort bij het hexagoon, dus alle
    habitatvlakken in datzelfde hexagoon krijgen dezelfde depositiewaarde —
    maar worden wél apart tegen hún eigen KDW gelegd. Zo bepaalt het meest
    gevoelige habitattype waar de overschrijding zit, en telt een groot
    habitatvlak zwaarder dan een klein.

    Pure functie: geen netwerk, geen bestanden. Zie --zelftest.
    """
    per_hexagoon: dict[tuple, float] = {}
    jaren = set()
    for f in deposities:
        p = f.get("properties", f)
        j = veld(p, VELD_JAAR)
        if j is not None:
            jaren.add(j)
        if jaar is not None and j is not None and int(j) != int(jaar):
            continue
        rid = veld(p, VELD_RECEPTOR)
        dep = veld(p, VELD_DEPOSITIE)
        if rid is None or dep is None:
            continue
        per_hexagoon[(rid, veld(p, VELD_ZOOM))] = float(dep)

    gebieden: dict[str, dict] = {}
    gekoppeld = 0
    for f in habitatrijen:
        p = f.get("properties", f)
        sleutel = (veld(p, VELD_RECEPTOR), veld(p, VELD_ZOOM))
        if sleutel[0] is None or sleutel not in per_hexagoon:
            continue
        naam = veld(p, VELD_GEBIED)
        kdw = veld(p, VELD_KDW)
        if naam is None or kdw is None:
            continue
        dep = per_hexagoon[sleutel]
        # Oppervlakte ontbreekt soms; dan telt de rij mee met gewicht 0 en
        # valt de weging verderop terug op tellen.
        opp = float(veld(p, VELD_OPPERVLAK, 0) or 0)
        g = gebieden.setdefault(naam, {
            "opp_totaal": 0.0, "opp_boven": 0.0, "dep_gewogen": 0.0,
            "deposities": [], "kdw_min": None, "habitattype": None,
            "receptoren": set(), "vlakken": 0, "boven_vlakken": 0,
        })
        g["opp_totaal"] += opp
        g["dep_gewogen"] += dep * opp
        g["deposities"].append(dep)
        g["receptoren"].add(sleutel[0])
        g["vlakken"] += 1
        if dep > float(kdw):
            g["opp_boven"] += opp
            g["boven_vlakken"] += 1
        # De laagste KDW in het gebied bepaalt het beeld; het bijbehorende
        # habitattype hoort erbij, anders is de KDW een kaal getal.
        if g["kdw_min"] is None or float(kdw) < g["kdw_min"]:
            g["kdw_min"] = float(kdw)
            g["habitattype"] = veld(p, VELD_HABITAT)
        gekoppeld += 1

    uit = {}
    for naam, g in gebieden.items():
        gewogen = g["opp_totaal"] > 0
        uit[naam] = {
            "gemiddelde": round(g["dep_gewogen"] / g["opp_totaal"]) if gewogen
                          else round(sum(g["deposities"]) / len(g["deposities"])),
            "kdw": round(g["kdw_min"]),
            "habitattype": g["habitattype"],
            "overbelast": (g["opp_boven"] / g["opp_totaal"]) if gewogen
                          else (g["boven_vlakken"] / g["vlakken"]),
            "gewogen": gewogen,
            "hexagonen": len(g["receptoren"]),
            "vlakken": g["vlakken"],
            "hectare": round(g["opp_totaal"] / 10000, 1),
        }
    return {"gebieden": uit, "gekoppeld": gekoppeld, "jaren": sorted(jaren)}


def afronden(geometrie: dict, decimalen: int = 5) -> dict:
    """Coördinaten op vijf decimalen: ongeveer één meter.

    PDOK levert er zeven — landmeterswerk op een kaart waar één beeldpunt
    tientallen meters is. De extra cijfers zijn puur bytes, en dit bestand
    gaat mee in git en wordt door elke bezoeker geladen: op de echte negen
    vlakken halveert dit het bestand. Pure functie, zie --zelftest.
    """
    def loop(c):
        if isinstance(c, list) and c and isinstance(c[0], (int, float)):
            return [round(c[0], decimalen), round(c[1], decimalen)]
        return [loop(d) for d in c]
    return {"type": geometrie.get("type"), "coordinates": loop(geometrie.get("coordinates", []))}


def vereenvoudig(geometrie: dict, stap: int) -> dict:
    """Dunt een polygoon uit door elk n-de punt te houden. Bewust geen
    Douglas-Peucker zoals in importeer_krw_geometrie.py: dit script blijft op
    zichzelf staan, en voor een overzichtskaart op provincieschaal is elk n-de
    punt ruim genoeg. Korte ringen blijven ongemoeid, anders ontstaat er een
    ongeldige polygoon."""
    if stap <= 1:
        return geometrie

    def ring(punten):
        if len(punten) <= 6:
            return punten
        uitgedund = punten[::stap]
        if uitgedund[-1] != punten[-1]:
            uitgedund.append(punten[-1])
        return uitgedund if len(uitgedund) >= 4 else punten

    soort = geometrie.get("type")
    coords = geometrie.get("coordinates", [])
    if soort == "Polygon":
        return {"type": soort, "coordinates": [ring(r) for r in coords]}
    if soort == "MultiPolygon":
        return {"type": soort, "coordinates": [[ring(r) for r in poly] for poly in coords]}
    return geometrie


def slug(naam: str) -> str:
    uit = "".join(c.lower() if c.isalnum() else "-" for c in naam)
    while "--" in uit:
        uit = uit.replace("--", "-")
    return uit.strip("-")


def normaliseer(naam: str) -> str:
    """Voor het koppelen van AERIUS-gebiedsnamen aan PDOK-sitenamen: die
    verschillen in leestekens en hoofdletters ('Kolland & Overlangbroek')."""
    return "".join(c for c in naam.lower() if c.isalnum())


# ── Zelftest van de join ──────────────────────────────────────────────────

def zelftest() -> int:
    def rij(**kw):
        return {"properties": kw}

    rond = afronden({"type": "Polygon", "coordinates": [[[5.1234567, 52.7654321]]]})
    if rond["coordinates"] != [[[5.12346, 52.76543]]]:
        print("  FOUT: afronden klopt niet:", rond["coordinates"])
        return 1

    dep = [
        rij(year=2023, receptor_id=1, zoom_level=1, total_deposition=1500.0),
        rij(year=2023, receptor_id=2, zoom_level=1, total_deposition=1000.0),
        rij(year=2022, receptor_id=1, zoom_level=1, total_deposition=9999.0),  # ander jaar
    ]
    hab = [
        # Hexagoon 1: twee habitattypen, het gevoeligste (1200) wordt
        # overschreden door 1500, het robuuste (1600) niet.
        rij(receptor_id=1, zoom_level=1, natura2000_area_name="Testgebied",
            critical_deposition=1200, habitat_type_description="Gevoelig", surface=10000),
        rij(receptor_id=1, zoom_level=1, natura2000_area_name="Testgebied",
            critical_deposition=1600, habitat_type_description="Robuust", surface=10000),
        # Hexagoon 2: onder beide.
        rij(receptor_id=2, zoom_level=1, natura2000_area_name="Testgebied",
            critical_deposition=1200, habitat_type_description="Gevoelig", surface=20000),
        # Geen depositie bekend: mag niet meetellen.
        rij(receptor_id=99, zoom_level=1, natura2000_area_name="Testgebied",
            critical_deposition=1200, habitat_type_description="Gevoelig", surface=99999),
    ]
    r = koppel(dep, hab, 2023)
    g = r["gebieden"]["Testgebied"]
    fouten = []
    # Gewogen gemiddelde: (1500*10000 + 1500*10000 + 1000*20000) / 40000 = 1250
    if g["gemiddelde"] != 1250:
        fouten.append(f"gemiddelde {g['gemiddelde']} != 1250")
    if g["kdw"] != 1200:
        fouten.append(f"kdw {g['kdw']} != 1200")
    if g["habitattype"] != "Gevoelig":
        fouten.append(f"habitattype {g['habitattype']!r} != 'Gevoelig'")
    # Overbelast areaal: alleen het gevoelige vlak in hexagoon 1 → 10000/40000
    if abs(g["overbelast"] - 0.25) > 1e-9:
        fouten.append(f"overbelast {g['overbelast']} != 0.25")
    if g["hexagonen"] != 2:
        fouten.append(f"hexagonen {g['hexagonen']} != 2")
    if r["gekoppeld"] != 3:
        fouten.append(f"gekoppeld {r['gekoppeld']} != 3")
    # Zonder oppervlakte moet hij terugvallen op tellen in plaats van delen
    # door nul.
    kaal = koppel(
        [rij(year=2023, receptor_id=1, zoom_level=1, total_deposition=1500.0)],
        [rij(receptor_id=1, zoom_level=1, natura2000_area_name="X", critical_deposition=1200)],
        2023)["gebieden"]["X"]
    if kaal["gewogen"] or kaal["overbelast"] != 1.0 or kaal["gemiddelde"] != 1500:
        fouten.append(f"terugval zonder oppervlakte klopt niet: {kaal}")

    # ── Coordinaten: de lege-kaart-bug van 24-08-2026 ──
    graden = {"type": "Polygon", "coordinates": [[[5.3, 52.1], [5.4, 52.1], [5.4, 52.2], [5.3, 52.1]]]}
    if normaliseer_geometrie(graden) != graden:
        fouten.append("lengte/breedte werd onnodig omgedraaid")
    omgedraaid = {"type": "Polygon", "coordinates": [[[52.1, 5.3], [52.1, 5.4], [52.2, 5.4], [52.1, 5.3]]]}
    if normaliseer_geometrie(omgedraaid) != graden:
        fouten.append("breedte/lengte werd niet teruggedraaid")

    vlakken: dict = {}
    vlak = lambda n, x: {"properties": {"gmlId": n}, "geometry": {"type": "Polygon", "coordinates": [[[x, 0], [x, 1], [x + 1, 1], [x, 0]]]}}
    for f_ in (vlak("a", 0), vlak("b", 5), vlak("a", 0)):
        voeg_vlak(vlakken, "veluwe", f_)
    if len(vlakken["veluwe"]["geometry"]["coordinates"]) != 2:
        fouten.append("een gebied uit twee vlakken verliest er een, of telt er een dubbel")

    for f in fouten:
        print("  FOUT:", f)
    # Een --gemeente-run raakt bestaande gebieden niet: alleen 'omgeving'
    # groeit, en een nieuw gebied komt erbij met zijn eigen omgeving.
    oud = {"gebieden": [{"id": "a", "naam": "A", "kdw": 1, "depositie": [{"jaar": 2023, "waarde": 9, "versie": "M25"}],
                         "omgeving": ["woudenberg"]}]}
    nieuw = [{"id": "a", "naam": "A", "kdw": 2, "depositie": [{"jaar": 2023, "waarde": 1, "versie": "M25"}]},
             {"id": "b", "naam": "B", "kdw": 3, "depositie": []}]
    samen, erbij, verrijkt = voeg_samen_per_gemeente(oud, nieuw, {"a": ["kaag-en-braassem"], "b": ["kaag-en-braassem"]})
    a = next(g for g in samen["gebieden"] if g["id"] == "a")
    if a["kdw"] != 1 or a["depositie"][0]["waarde"] != 9:
        fouten.append("een --gemeente-run overschrijft de cijfers van een bestaand gebied")
    if a["omgeving"] != ["kaag-en-braassem", "woudenberg"] or verrijkt != ["a"]:
        fouten.append("de omgeving van een bestaand gebied wordt niet aangevuld")
    if erbij != ["b"] or oud["gebieden"][0]["omgeving"] != ["woudenberg"]:
        fouten.append("nieuw gebied niet toegevoegd, of het oude bestand is in het geheugen gewijzigd")

    # --offline mag nooit in data/stikstof/ schrijven.
    for uit in (None, str(UITVOER), str(UITVOER / "sub")):
        try:
            uitvoermap(True, uit)
            fouten.append(f"--offline met --uit {uit} wordt niet geweigerd")
        except SystemExit:
            pass
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        if uitvoermap(True, tmp) != Path(tmp).resolve():
            fouten.append("--offline met een eigen map schrijft niet naar die map")
    if uitvoermap(False, None) != UITVOER:
        fouten.append("zonder --offline is de uitvoer niet data/stikstof/")

    print("Zelftest van de join:", "geslaagd" if not fouten else f"{len(fouten)} fout(en)")
    return 1 if fouten else 0


# ── Hoofdprogramma ────────────────────────────────────────────────────────

def toon_velden(offline: bool) -> None:
    """Eén feature per laag, met de attribuutnamen en een voorbeeldwaarde.
    Eerste stap bij elk probleem met deze pijplijn."""
    aerius = lagen_van(WFS_AERIUS, offline, "aerius")
    paren = [
        ("AERIUS depositie", WFS_AERIUS, kies_laag(aerius, PATROON_DEPOSITIE, "AERIUS"), "veld-dep"),
        ("AERIUS habitat", WFS_AERIUS, kies_laag(aerius, PATROON_HABITAT, "AERIUS"), "veld-hab"),
        ("PDOK gebieden", WFS_PDOK, kies_laag(lagen_van(WFS_PDOK, offline, "pdok"), PATROON_N2000, "PDOK"), "veld-n2000"),
    ]
    for label, url, laag, cachenaam in paren:
        print(f"\n== {label} — {laag}")
        try:
            fs = features(url, laag, cachenaam, offline, count=1)
            for k, v in (fs[0].get("properties", {}) if fs else {}).items():
                print(f"   {k:<52} {json.dumps(v, ensure_ascii=False)[:60]}")
        except Exception as exc:
            print("   FOUT:", exc)


# ── Per gemeente ──────────────────────────────────────────────────────────

def register() -> dict[str, str]:
    """slug → naam uit data/gemeenten/index.json."""
    from fetch_landbouw_percelen import dashboardgemeenten
    return dashboardgemeenten()


def provincie_van(slug_: str, naam: str) -> str | None:
    """De provincie volgens het Kadaster: uit het percelenbestand als dat er
    is (geen netwerk nodig), anders bij PDOK."""
    pad = WORTEL / "data" / "stikstof" / "percelen" / f"{slug_}.json"
    try:
        prov = json.loads(pad.read_text(encoding="utf-8")).get("metadata", {}).get("provincie")
        if prov:
            return prov
    except (OSError, ValueError):
        pass
    from fetch_landbouw_percelen import gemeente_pdok
    return gemeente_pdok(naam).get("provincie")


def gemeenten_in_provincie(provincie: str) -> list[str]:
    """De dashboardgemeenten in een provincie: de 'omgeving' van een gebied uit
    de provinciale run (BBOX_RD)."""
    return sorted(s_ for s_, n in register().items() if provincie_van(s_, n) == provincie)


def rd_kader(punten) -> tuple[float, float, float, float]:
    """Rechthoek in RD om een reeks (lon, lat)-punten."""
    from analyseer_kansgebieden import wgs_naar_rd
    xy = [wgs_naar_rd(x, y) for x, y in punten]
    return (min(p[0] for p in xy), min(p[1] for p in xy), max(p[0] for p in xy), max(p[1] for p in xy))


def punten_van(geometrie: dict, stap: int = 5):
    soort, c = geometrie.get("type"), geometrie.get("coordinates", [])
    polys = [c] if soort == "Polygon" else c if soort == "MultiPolygon" else []
    for poly in polys:
        for p in (poly[0] if poly else [])[::stap]:
            yield p[0], p[1]


def voeg_vlak(vlakken: dict[str, dict], naam: str, f: dict) -> None:
    """Zet een vlak bij zijn gebied. PDOK levert een gebied dat deels onder de
    Vogelrichtlijn en deels onder de Habitatrichtlijn valt als losse vlakken die
    elkaar niet overlappen; wie alleen het eerste neemt, mist een deel van de
    Veluwe. Hetzelfde vlak twee keer (twee gemeenten, een gebied) telt een keer."""
    def delen(g):
        return [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    ident = (f.get("properties") or {}).get("gmlId") or id(f)
    oud = vlakken.get(naam)
    if oud is None:
        vlakken[naam] = {**f, "delen": {ident}}
    elif ident not in oud["delen"] and f.get("geometry"):
        oud["delen"].add(ident)
        oud["geometry"] = {"type": "MultiPolygon", "coordinates": delen(oud["geometry"]) + delen(f["geometry"])}


def selectie_rond(slugs: list[str], laag_n2000: str, marge_km: float):
    """Per gemeente de Natura 2000-gebieden binnen de marge, en het RD-kader
    waarover de hexagonen gehaald moeten worden: de volle omtrek van die
    gebieden, niet alleen het stuk binnen de marge."""
    from fetch_landbouw_percelen import gemeente_pdok
    namen = register()
    per_gemeente: dict[str, set[str]] = {}
    vlakken: dict[str, dict] = {}
    for s_ in slugs:
        gem = gemeente_pdok(namen[s_])
        x0, y0, x1, y1 = rd_kader(p for poly in gem["polygonen"] for p in poly[0])
        m = marge_km * 1000
        kader = (x0 - m, y0 - m, x1 + m, y1 + m)
        treffers = features(WFS_PDOK, laag_n2000, f"n2000-{s_}", False, kader, srs="EPSG:4326")
        per_gemeente[s_] = set()
        for f in treffers:
            naam = veld(f.get("properties", {}), VELD_PDOK_NAAM)
            if not naam or not f.get("geometry"):
                continue
            per_gemeente[s_].add(normaliseer(str(naam)))
            voeg_vlak(vlakken, normaliseer(str(naam)), f)
        print(f"{namen[s_]}: {len(per_gemeente[s_])} Natura 2000-gebied(en) binnen {marge_km:g} km")
    alle = [p for f in vlakken.values() for p in punten_van(normaliseer_geometrie(f["geometry"]))]
    if not alle:
        raise SystemExit("Geen enkel Natura 2000-vlak in de buurt gevonden — klopt de gemeente?")
    x0, y0, x1, y1 = rd_kader(alle)
    kader = (x0 - 500, y0 - 500, x1 + 500, y1 + 500)
    return per_gemeente, list(vlakken.values()), kader


def voeg_samen_per_gemeente(oud: dict, nieuw: list[dict], omgeving: dict[str, list[str]]) -> tuple[dict, list[str], list[str]]:
    """Voegt de gebieden van een --gemeente-run toe aan depositie.json zonder
    bestaande gebieden te raken: die krijgen hooguit de gemeente erbij in
    'omgeving'. Geeft (bestand, nieuwe ids, bestaande ids met nieuwe omgeving)."""
    uit = json.loads(json.dumps(oud))
    bestaand = {g["id"]: g for g in uit.get("gebieden", [])}
    erbij, verrijkt = [], []
    for g in nieuw:
        if g["id"] in bestaand:
            b = bestaand[g["id"]]
            o = sorted(set(b.get("omgeving") or []) | set(omgeving[g["id"]]))
            if o != b.get("omgeving"):
                b["omgeving"] = o
                verrijkt.append(g["id"])
            continue
        g["omgeving"] = sorted(omgeving[g["id"]])
        uit.setdefault("gebieden", []).append(g)
        erbij.append(g["id"])
    uit["gebieden"].sort(key=lambda g: g["naam"])
    return uit, erbij, verrijkt


def uitvoermap(offline: bool, uit: str | None) -> Path:
    """Waar de uitvoer heen gaat. Met --offline (fictieve fixtures) NOOIT naar
    data/stikstof/: dat gebeurde op 01-12-2026 per ongeluk en overschreef de
    echte depositie.json met testcijfers. Offline vraagt dus een eigen map
    (--uit), en die mag niet de datamap zelf zijn. Pure functie, zie --zelftest."""
    if not offline:
        return Path(uit) if uit else UITVOER
    if not uit:
        raise SystemExit("--offline schrijft fictieve cijfers en vraagt daarom --uit <map> "
                         "(bijvoorbeeld een tijdelijke map); data/stikstof/ blijft dan ongemoeid.")
    doel = Path(uit).resolve()
    if doel == UITVOER.resolve() or UITVOER.resolve() in doel.parents:
        raise SystemExit(f"--uit {uit} ligt in {UITVOER}: offline-uitvoer hoort daar niet.")
    return doel


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--uit", default=None,
                    help="schrijf naar deze map in plaats van data/stikstof/ (verplicht bij --offline)")
    ap.add_argument("--gemeente", action="append", default=[],
                    help="alleen de Natura 2000-gebieden rond deze dashboardgemeente (slug, herhaalbaar); "
                         "bestaande gebieden blijven ongemoeid")
    ap.add_argument("--marge-km", type=float, default=MARGE_KM,
                    help=f"met --gemeente: gebieden binnen deze afstand (standaard {MARGE_KM})")
    ap.add_argument("--gebied", action="append", default=[],
                    help="beperk tot dit Natura 2000-gebied (herhaalbaar)")
    ap.add_argument("--capabilities", action="store_true", help="toon de beschikbare lagen en stop")
    ap.add_argument("--velden", action="store_true", help="toon de attribuutnamen per laag en stop")
    ap.add_argument("--zelftest", action="store_true", help="toets de join op vaste voorbeelden en stop")
    ap.add_argument("--offline", action="store_true",
                    help="draai op de fixtures in scripts/fixtures/stikstof/ (fictieve cijfers)")
    ap.add_argument("--ververs", action="store_true",
                    help="negeer de schijfcache en haal alles opnieuw op")
    ap.add_argument("--versie", default=None,
                    help="AERIUS-monitorversie, bijvoorbeeld M25. Reist mee met elk datapunt.")
    ap.add_argument("--jaar", type=int, default=None, help="peiljaar van de depositie")
    ap.add_argument("--vereenvoudig", type=int, default=8,
                    help="houd elk n-de punt van een gebiedsgrens (1 = niet uitdunnen)")
    args = ap.parse_args()

    global NEGEER_CACHE
    NEGEER_CACHE = args.ververs

    if args.zelftest:
        return zelftest()
    if args.capabilities:
        for naam, url in (("AERIUS", WFS_AERIUS), ("PDOK", WFS_PDOK)):
            print(f"\n{naam} — {url}")
            for n in lagen_van(url, args.offline, naam.lower()):
                print(f"  {n}")
        return 0
    if args.velden:
        toon_velden(args.offline)
        return 0

    uitmap = uitvoermap(args.offline, args.uit)
    if uitmap != UITVOER:
        print(f"Uitvoer naar {uitmap}")
    jaar = args.jaar or datetime.now(timezone.utc).year - 3
    versie = args.versie or "onbekend"

    if args.offline:
        print("Offline: fictieve fixtures, niet voor bestuurlijk gebruik.")
        deposities = json.loads((FIXTURES / "deposities.json").read_text())["features"]
        habitatrijen = json.loads((FIXTURES / "habitats.json").read_text())["features"]
        gebiedsvlakken = json.loads((FIXTURES / "n2000.json").read_text())["features"]
        versie = args.versie or "FIXTURE"
    else:
        aerius = lagen_van(WFS_AERIUS, False, "aerius")
        laag_dep = kies_laag(aerius, PATROON_DEPOSITIE, "AERIUS")
        laag_hab = kies_laag(aerius, PATROON_HABITAT, "AERIUS")
        laag_n2000 = kies_laag(lagen_van(WFS_PDOK, False, "pdok"), PATROON_N2000, "PDOK")
        print(f"AERIUS depositie: {laag_dep}\nAERIUS habitat:   {laag_hab}\nPDOK gebieden:    {laag_n2000}")
        if args.gemeente:
            onbekend = [g for g in args.gemeente if g not in register()]
            if onbekend:
                raise SystemExit(f"Geen gemeente uit het register: {', '.join(onbekend)}")
            per_gemeente, gebiedsvlakken, kader = selectie_rond(args.gemeente, laag_n2000, args.marge_km)
            print(f"Hexagonen over RD-kader {tuple(int(v) for v in kader)}")
            sleutel = "-".join(sorted(args.gemeente))
            deposities = features(WFS_AERIUS, laag_dep, f"depositie-{jaar}-{sleutel}", False, kader)
            habitatrijen = features(WFS_AERIUS, laag_hab, f"habitats-{sleutel}", False, kader)
        else:
            deposities = features(WFS_AERIUS, laag_dep, f"depositie-{jaar}", False, BBOX_RD)
            habitatrijen = features(WFS_AERIUS, laag_hab, "habitats", False, BBOX_RD)
            # Graden, niet Rijksdriehoek: deze geometrie gaat de kaart op.
            gebiedsvlakken = features(WFS_PDOK, laag_n2000, "n2000", False, BBOX_RD,
                                      srs="EPSG:4326")

    print(f"{len(deposities)} depositiepunten, {len(habitatrijen)} habitatvlakken, "
          f"{len(gebiedsvlakken)} gebiedsvlakken")

    resultaat = koppel(deposities, habitatrijen, jaar)
    samengevat = resultaat["gebieden"]
    if not samengevat:
        beschikbaar = ", ".join(str(j) for j in resultaat["jaren"]) or "(geen year-veld gevonden)"
        raise SystemExit(
            "Geen enkel habitatvlak kon aan een depositiewaarde worden gekoppeld.\n"
            f"Gevraagd jaar: {jaar}. Jaren in de depositielaag: {beschikbaar}.\n"
            "Draai `--velden` om de attribuutnamen te zien en pas de VELD_*-lijsten aan; "
            "een leeg bestand wegschrijven zou het dashboard stilletjes leegmaken."
        )
    print(f"{resultaat['gekoppeld']} habitatvlakken gekoppeld → {len(samengevat)} gebieden")

    # Gebiedsvlakken op genormaliseerde naam, zodat leestekens niet in de weg
    # zitten bij het koppelen van AERIUS aan PDOK.
    vlak_per_naam = {}
    for f in gebiedsvlakken:
        naam = veld(f.get("properties", {}), VELD_PDOK_NAAM)
        if naam:
            voeg_vlak(vlak_per_naam, normaliseer(str(naam)), f)

    filter_namen = {n.lower() for n in args.gebied}
    gekozen = set().union(*per_gemeente.values()) if args.gemeente and not args.offline else None
    gebieden, features_uit, zonder_vlak = [], [], []
    omgeving: dict[str, list[str]] = {}
    for naam, cijfers in sorted(samengevat.items()):
        if filter_namen and naam.lower() not in filter_namen:
            continue
        # Met --gemeente: alleen de gebieden binnen de marge. Het hexagonenkader
        # is ruimer (de volle omtrek), dus daar vallen buren in die er niet
        # bij horen.
        if gekozen is not None and normaliseer(naam) not in gekozen:
            continue
        gid = slug(naam)
        if gekozen is not None:
            omgeving[gid] = [s_ for s_, ns in per_gemeente.items() if normaliseer(naam) in ns]
        maat = ("op oppervlakte gewogen" if cijfers["gewogen"] else "ongewogen (oppervlakte ontbrak)")
        gebied = {
            "id": gid,
            "naam": naam,
            # De provincie(s) van de dashboardgemeenten voor wie het gebied is
            # opgehaald — niet de provincie waarin het gebied ligt.
            "provincies": (sorted({provincie_van(s_, register()[s_]) for s_ in omgeving[gid]} - {None})
                           if gekozen is not None else [PROVINCIE]),
            "gemeenten": [],   # handmatig aan te vullen; blijft bij een volgende run staan
            "kdw": cijfers["kdw"],
            "kdw_habitattype": cijfers["habitattype"] or "meest gevoelige habitattype",
            "depositie": [{"jaar": jaar, "waarde": cijfers["gemiddelde"], "versie": versie}],
            "overbelast_pct": {
                "waarde": round(cijfers["overbelast"], 4),
                "duiding": {
                    "wat": "Aandeel van het stikstofgevoelige areaal in dit gebied waar de depositie boven de kritische depositiewaarde van het aanwezige habitattype ligt.",
                    "hoe": (f"Berekend met AERIUS ({versie}): {cijfers['vlakken']} habitatvlakken in "
                            f"{cijfers['hexagonen']} hexagonen, samen {cijfers['hectare']} ha, {maat}. "
                            "Elk habitatvlak is tegen zijn eigen KDW gelegd. Gemodelleerd, geen meting."),
                    "peildatum": str(jaar),
                    "bron": "aerius_depositie",
                    "eenheid": "aandeel (0–1)",
                    "let_op": ("Een hexagoon kan meerdere habitattypen dragen met verschillende KDW's; "
                               "het gevoeligste type bepaalt waar de overschrijding zit. Areaal buiten "
                               "stikstofgevoelige natuur telt niet mee."),
                },
            },
        }
        gebieden.append(gebied)

        vlak = vlak_per_naam.get(normaliseer(naam))
        if vlak:
            features_uit.append({
                "type": "Feature",
                "properties": {"id": gid, "naam": naam},
                "geometry": afronden(normaliseer_geometrie(
                    vereenvoudig(vlak.get("geometry") or {}, args.vereenvoudig))),
            })
        else:
            zonder_vlak.append(naam)

    nu = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    uit = {
        "metadata": {
            "gegenereerd_op": nu,
            "monitorversie": versie,
            "bron": ("FICTIEVE TESTDATA — niet voor bestuurlijk gebruik" if args.offline else
                     "RIVM/AERIUS open data (depositie en habitatvlakken) en PDOK (gebiedsgrenzen)"),
            "toelichting": (
                "Depositie per Natura 2000-gebied, samengevat uit de AERIUS-hexagonen en de "
                "habitatvlakken daarbinnen. De KDW is die van het meest gevoelige habitattype "
                "in het gebied; het aandeel overbelast areaal legt elk habitatvlak tegen zijn "
                "eigen KDW."),
            "let_op": (
                "Cijfers uit verschillende AERIUS-versies horen niet in één reeks: een nieuwe "
                "versie herrekent ook de historie. Voeg een jaar dus toe met de versie erbij, "
                "en overschrijf een bestaande reeks niet met een nieuwe jaargang."),
        },
        "gebieden": gebieden,
    }

    uitmap.mkdir(parents=True, exist_ok=True)
    doel = uitmap / "depositie.json"
    if gekozen is not None:
        oud = json.loads(doel.read_text(encoding="utf-8")) if doel.exists() else {"metadata": uit["metadata"], "gebieden": []}
        # Eenmalig: gebieden van vóór 'omgeving' komen uit de provinciale run.
        for g in oud.get("gebieden", []):
            if "omgeving" not in g:
                g["omgeving"] = gemeenten_in_provincie(PROVINCIE)
        samen, erbij, verrijkt = voeg_samen_per_gemeente(oud, gebieden, omgeving)
        doel.write_text(json.dumps(samen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Geschreven: {doel} — nieuw: {', '.join(erbij) or 'geen'}; "
              f"bestaand, alleen 'omgeving' aangevuld: {', '.join(verrijkt) or 'geen'}")
        geo = uitmap / "gebieden.geojson"
        oud_geo = json.loads(geo.read_text(encoding="utf-8")) if geo.exists() else {"type": "FeatureCollection", "features": []}
        ids = {f["properties"]["id"] for f in oud_geo["features"]}
        oud_geo["features"] += [f for f in features_uit if f["properties"]["id"] in erbij and f["properties"]["id"] not in ids]
        geo.write_text(json.dumps(oud_geo, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Geschreven: {geo} ({len(oud_geo['features'])} vlakken)")
        for n in zonder_vlak:
            print(f"Let op: {n} heeft geen vlak in PDOK en staat dus niet op de kaart.")
        print("Draai hierna: fetch_stikstof_herkomst.py, fetch_stikstof_zichtjaren.py, "
              "koppel_n2000_gemeenten.py en node scripts/valideer_stikstof.mjs")
        return 0
    # Bestaande reeksen aanvullen in plaats van overschrijven: de historie is
    # het waardevolste deel van dit bestand en een nieuwe run levert maar één
    # jaar. Per (jaar, versie) hoogstens één punt.
    if doel.exists():
        oud = json.loads(doel.read_text(encoding="utf-8"))
        bestaand = {g["id"]: g for g in oud.get("gebieden", [])}
        # Een gebied dat uit de nieuwe run wegvalt — AERIUS hernoemt weleens —
        # mag zijn historie niet stilletjes verliezen. Het blijft staan mét
        # zijn reeks, en de melding zegt wat er te controleren valt: is het
        # gebied écht verdwenen, of heet het alleen anders?
        nieuw_ids = {g["id"] for g in uit["gebieden"]}
        verdwenen = [g for g in oud.get("gebieden", []) if g["id"] not in nieuw_ids]
        if verdwenen:
            uit["gebieden"].extend(verdwenen)
            uit["gebieden"].sort(key=lambda g: g["naam"])
            print("Let op: niet meer in deze run, historie behouden: "
                  + ", ".join(g["naam"] for g in verdwenen)
                  + ". Hernoemd bij AERIUS, of echt vervallen?")
        for g in uit["gebieden"]:
            vorig = bestaand.get(g["id"])
            if not vorig:
                continue
            reeks = vorig.get("depositie", [])
            sleutels = {(p["jaar"], p.get("versie")) for p in reeks}
            for p in g["depositie"]:
                if (p["jaar"], p["versie"]) not in sleutels:
                    reeks.append(p)
            g["depositie"] = sorted(reeks, key=lambda p: (p["jaar"], p.get("versie", "")))
            # Handmatig aangevulde velden niet weggooien.
            for bewaar in ("gemeenten", "natuurdoelanalyse", "omgeving"):
                if vorig.get(bewaar):
                    g[bewaar] = vorig[bewaar]

    for g in uit["gebieden"]:
        if "omgeving" not in g:
            g["omgeving"] = gemeenten_in_provincie(PROVINCIE)
    doel.write_text(json.dumps(uit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Geschreven: {doel} ({len(gebieden)} gebieden)")
    if features_uit and (uitmap / "gebieden.geojson").exists():
        # Vlakken van gebieden buiten deze run (een --gemeente-run elders)
        # blijven staan; anders verdwijnt hun kaartlaag bij deze run.
        eigen = {f["properties"]["id"] for f in features_uit}
        oud_geo = json.loads((uitmap / "gebieden.geojson").read_text(encoding="utf-8"))
        features_uit += [f for f in oud_geo.get("features", []) if f["properties"].get("id") not in eigen]
    if features_uit:
        (uitmap / "gebieden.geojson").write_text(
            json.dumps({"type": "FeatureCollection", "features": features_uit},
                       ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Geschreven: {uitmap / 'gebieden.geojson'} ({len(features_uit)} vlakken)")
    elif (uitmap / "gebieden.geojson").exists():
        # Geen enkel vlak gekoppeld, maar er ligt nog een oud bestand. Dat
        # blijft dan staan en toont mogelijk de vorige (of een kapotte)
        # kaartlaag — zeg dat, in plaats van het stil te laten gebeuren.
        print("Let op: geen enkel gebiedsvlak gekoppeld, maar gebieden.geojson bestaat al.\n"
              "        De kaart toont dus de vórige laag. Verwijder het bestand of draai\n"
              "        met --ververs als de kaart niet klopt.")
    if zonder_vlak:
        # Expliciet melden: anders vallen deze gebieden stil van de kaart en
        # lijkt de kaart gewoon compleet.
        print(f"Let op: {len(zonder_vlak)} gebied(en) zonder vlak in PDOK, dus niet op de kaart:")
        for n in zonder_vlak:
            print(f"  - {n}")
    print("Draai hierna: node scripts/valideer_stikstof.mjs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
