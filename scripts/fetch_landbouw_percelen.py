#!/usr/bin/env python3
"""
ETL: BRP-gewaspercelen + CBS-buurten → data/stikstof/percelen/<slug>.geojson
                                       data/stikstof/percelen/<slug>.json

De kaartlagen van de pagina Landbouwkaart: welke grond er in de gemeente
ligt, perceel voor perceel, en hoeveel landbouwbedrijven er per buurt zijn.

    python3 scripts/fetch_landbouw_percelen.py                 # alle gemeenten + buren
    python3 scripts/fetch_landbouw_percelen.py --gemeente de-bilt
    python3 scripts/fetch_landbouw_percelen.py --gemeente de-bilt --zonder-buren
    python3 scripts/fetch_landbouw_percelen.py --buren         # alleen de burenlijst
    python3 scripts/fetch_landbouw_percelen.py --jaar 2025     # ander BRP-jaar
    python3 scripts/fetch_landbouw_percelen.py --velden        # wat PDOK levert

WAT ER WEL EN NIET IN ZIT
    Uit de Basisregistratie Percelen (BRP, RVO, via PDOK) komen per perceel
    alleen de omtrek, het gewas, de gewascategorie en het jaar. Er zit GEEN
    gebruiker, KvK-nummer, relatienummer of adres in — PDOK publiceert die
    niet, en dit script haalt ze ook nergens anders vandaan. Een perceel is
    hiermee een stuk grond met een teelt, geen bedrijf.

    De bedrijven zelf staan er alleen als AANTAL PER BUURT in, uit de
    CBS-kerncijfers wijken en buurten. CBS rondt die af op vijftallen; dat
    blijft zo. Er wordt nergens een bedrijfslocatie afgeleid: niet uit het
    perceel, niet uit de buurt en niet uit de combinatie.

    De agrarische bouwvlakken op de kaart komen NIET uit dit script. Dat is
    de WMS-laag van Ruimtelijke plannen (PDOK), die de browser zelf als
    plaatje ophaalt: de bron blijft de bron, er wordt niets van gekopieerd.

WAAROM HET ZWAARTEPUNT EN NIET DE DOORSNIJDING
    Een perceel hoort bij de gemeente waarin zijn zwaartepunt ligt. Percelen
    afknippen op de gemeentegrens zou halve percelen opleveren met een
    oppervlakte die niet in de BRP staat. De oppervlakten tellen daarom niet
    exact op tot de CBS-cultuurgrond van de gemeente — die telt per BEDRIJF
    naar vestigingsgemeente, deze per PERCEEL naar ligging. De pagina zegt
    dat erbij; de twee worden niet met elkaar vergeleken.

GEEN SCHIJNPRECISIE
    Coördinaten worden op vijf decimalen afgerond (ruim een meter): dat is de
    nauwkeurigheid die bij een kaart op gemeenteschaal past en houdt het
    bestand klein. De oppervlakte per perceel wordt uit de ONafgeronde
    omtrek berekend, in een lokale vlakke projectie; op de schaal van één
    gemeente scheelt dat minder dan een promille met de officiële waarde.

Alleen de standaardbibliotheek.
"""
import argparse
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "stikstof" / "percelen"

PDOK = "https://api.pdok.nl"
BRP = f"{PDOK}/rvo/gewaspercelen/ogc/v1/collections/brpgewas/items"
GRENS = f"{PDOK}/kadaster/bestuurlijkegebieden/ogc/v1/collections/gemeentegebied/items"
BUURTEN = f"{PDOK}/cbs/wijken-en-buurten-2024/ogc/v1/collections/buurten/items"

UA = "Begrotingsblik-datapijplijn/1.0 (gemeentelijk dashboard; begrotingsblik.nl)"
PAUZE = 0.5
PAGINA = 1000

# De gemeenten van het dashboard komen uit data/gemeenten/index.json, en hun
# buren uit de gemeentegrenzen van PDOK. Hier stond eerder een vaste lijst met
# alleen Woudenberg en drie buren: een tweede gemeente kreeg zo nooit
# percelen, en de buren klopten alleen voor Woudenberg.
INDEX = WORTEL / "data" / "gemeenten" / "index.json"
# Twee gemeenten zijn buren als hun grenzen over minstens zoveel hoekpunten
# samenvallen (binnen RAAK_M meter). De Kadaster-grenzen delen hun lijnen
# exact; één gedeeld punt is een hoekje, geen gemeenschappelijke grens.
RAAK_M = 15
RAAK_MIN_PUNTEN = 3
# Waar de UPLG-kaarten gelden: alleen provincie Utrecht. Een buur in een
# andere provincie krijgt wel percelen (de BRP is landelijk) maar telt in de
# analyse als 'niet gekarteerd', niet als 'geen opgave'.
UPLG_PROVINCIE = "Utrecht"


def dashboardgemeenten() -> dict[str, str]:
    """slug → naam van de gemeenten in het register (data/gemeenten/index.json)."""
    index = json.loads(INDEX.read_text(encoding="utf-8"))
    return {g["slug"]: g["naam"] for g in index.get("gemeenten", []) if g.get("slug") and g.get("naam")}


def gebiedsslug(naam: str) -> str:
    """'De Bilt' → 'de-bilt': dezelfde regel als de slugs in het register."""
    kaal = naam.split("(")[0].strip()
    uit = "".join(c.lower() if c.isalnum() else "-" for c in kaal)
    while "--" in uit:
        uit = uit.replace("--", "-")
    return uit.strip("-")


# Wat PDOK over een gemeente zegt, één keer per run opgehaald: de grens is
# groot (tienduizenden punten) en wordt door elk script in de keten gebruikt.
_GRENZEN: dict[str, dict] = {}


def gemeente_pdok(naam: str) -> dict:
    """De gemeente zoals het Kadaster hem kent: naam, GM-code, provincie en
    grens. Precies één treffer, anders een harde fout — een verkeerde of
    dubbele naam levert anders percelen van een andere gemeente op."""
    if naam not in _GRENZEN:
        treffers = [f for f in alle_items(GRENS, {"naam": naam})
                    if (f.get("properties") or {}).get("naam") == naam]
        if len(treffers) != 1:
            sys.exit(f"Gemeentegrens van {naam}: {len(treffers)} treffers in plaats van 1 — "
                     "controleer de naam in data/gemeenten/index.json.")
        p = treffers[0]["properties"]
        _GRENZEN[naam] = {
            "naam": p["naam"],
            "slug": gebiedsslug(p["naam"]),
            "code": p.get("identificatie"),
            "provincie": p.get("ligt_in_provincie_naam"),
            "polygonen": ringen(treffers[0]["geometry"]),
        }
    return _GRENZEN[naam]


def raakt(polys_a: list, polys_b: list, tol_m: float = RAAK_M, minimaal: int = RAAK_MIN_PUNTEN) -> bool:
    """Delen twee gemeenten een grens? Telt de hoekpunten van A die binnen
    tol_m meter van een hoekpunt van B liggen, via een rooster in meters, zodat
    het niet elk punt tegen elk punt hoeft te zetten."""
    pa = [p for poly in polys_a for ring in poly for p in ring]
    pb = [p for poly in polys_b for ring in poly for p in ring]
    if not pa or not pb:
        return False
    lat0 = pa[0][1]
    rooster: set[tuple[int, int]] = set()
    for p in pb:
        x, y = projecteer(p[0], p[1], lat0)
        rooster.add((int(x // tol_m), int(y // tol_m)))
    raak = 0
    for p in pa:
        x, y = projecteer(p[0], p[1], lat0)
        i, j = int(x // tol_m), int(y // tol_m)
        if any((i + di, j + dj) in rooster for di in (-1, 0, 1) for dj in (-1, 0, 1)):
            raak += 1
            if raak >= minimaal:
                return True
    return False


def buren_van(naam: str) -> list[dict]:
    """De buurgemeenten volgens de Kadaster-grenzen, gesorteerd op naam."""
    eigen = gemeente_pdok(naam)
    x0, y0, x1, y1 = bbox(eigen["polygonen"])
    marge = 0.005
    kandidaten = alle_items(GRENS, {"bbox": f"{x0 - marge},{y0 - marge},{x1 + marge},{y1 + marge}"})
    uit = []
    for f in kandidaten:
        p = f.get("properties") or {}
        if p.get("naam") == naam or not f.get("geometry"):
            continue
        polys = ringen(f["geometry"])
        if raakt(eigen["polygonen"], polys):
            _GRENZEN.setdefault(p["naam"], {
                "naam": p["naam"], "slug": gebiedsslug(p["naam"]), "code": p.get("identificatie"),
                "provincie": p.get("ligt_in_provincie_naam"), "polygonen": polys,
            })
            uit.append(_GRENZEN[p["naam"]])
    return sorted(uit, key=lambda g: g["naam"])


# De gewascategorieën zoals RVO ze in het veld `category` levert. De volgorde
# is die van de legenda. Een onbekende categorie komt er onder 'Overig' bij
# en wordt bij elke run gemeld, zodat een nieuwe RVO-indeling niet stil in
# een restpost verdwijnt.
CATEGORIEEN = ["Grasland", "Bouwland", "Natuurterrein", "Braakland", "Landschapselement", "Overige"]


def haal(url: str, pogingen: int = 4) -> dict:
    """Eén verzoek met herkansing. Faalt hard na de laatste poging: een half
    perceelbestand ziet eruit als een gemeente met weinig landbouw."""
    for n in range(1, pogingen + 1):
        try:
            time.sleep(PAUZE)
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/geo+json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())
        except Exception as exc:
            print(f"  [waarschuwing] poging {n}/{pogingen}: {exc}", file=sys.stderr)
            if n == pogingen:
                raise
            time.sleep(2 ** n)
    return {}


def alle_items(basis: str, params: dict) -> list[dict]:
    """Alle features over alle pagina's, via de `next`-link van OGC API."""
    url = f"{basis}?{urllib.parse.urlencode({**params, 'f': 'json', 'limit': PAGINA})}"
    uit: list[dict] = []
    while url:
        d = haal(url)
        uit.extend(d.get("features", []))
        url = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
        print(f"  … {len(uit)} features", file=sys.stderr)
    return uit


# ── Geometrie ─────────────────────────────────────────────────────────────

def ringen(geom: dict) -> list[list[list[list[float]]]]:
    """Altijd een lijst van polygonen, elk een lijst ringen."""
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def in_ring(x: float, y: float, ring: list) -> bool:
    binnen = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            binnen = not binnen
        j = i
    return binnen


def in_vlak(x: float, y: float, polygonen: list) -> bool:
    for poly in polygonen:
        if poly and in_ring(x, y, poly[0]) and not any(in_ring(x, y, gat) for gat in poly[1:]):
            return True
    return False


def projecteer(lon: float, lat: float, lat0: float) -> tuple[float, float]:
    """Lokale vlakke projectie in meters; op gemeenteschaal ruim voldoende."""
    r = 6371008.8
    return (math.radians(lon) * r * math.cos(math.radians(lat0)), math.radians(lat) * r)


def oppervlak_ring(ring: list, lat0: float) -> float:
    pts = [projecteer(p[0], p[1], lat0) for p in ring]
    s = 0.0
    for i in range(len(pts) - 1):
        s += pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1]
    return abs(s) / 2


def oppervlak_ha(geom: dict) -> float:
    m2 = 0.0
    for poly in ringen(geom):
        if not poly:
            continue
        lat0 = poly[0][0][1]
        m2 += oppervlak_ring(poly[0], lat0) - sum(oppervlak_ring(g, lat0) for g in poly[1:])
    return m2 / 10_000


def zwaartepunt(geom: dict) -> tuple[float, float] | None:
    """Gemiddelde van de buitenring — voor het toewijzen aan een gemeente
    nauwkeurig genoeg, en voor bolle percelen gewoon het midden."""
    xs, ys = [], []
    for poly in ringen(geom):
        if poly:
            for p in poly[0]:
                xs.append(p[0]); ys.append(p[1])
    return (sum(xs) / len(xs), sum(ys) / len(ys)) if xs else None


def vereenvoudig(pts: list, tol: float) -> list:
    """Douglas-Peucker. Met tol in graden; 0,00002 is ruim een meter."""
    if len(pts) < 4 or tol <= 0:
        return pts
    def afstand(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if dx == dy == 0:
            return math.hypot(p[0] - a[0], p[1] - a[1])
        t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
        return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
    houd = [False] * len(pts)
    houd[0] = houd[-1] = True
    stapel = [(0, len(pts) - 1)]
    while stapel:
        i, j = stapel.pop()
        k, dmax = -1, tol
        for n in range(i + 1, j):
            d = afstand(pts[n], pts[i], pts[j])
            if d > dmax:
                k, dmax = n, d
        if k >= 0:
            houd[k] = True
            stapel += [(i, k), (k, j)]
    uit = [p for p, h in zip(pts, houd) if h]
    # Een ring heeft minstens vier punten (de eerste herhaald); vereenvoudigen
    # mag een klein perceel niet tot een lijn platslaan.
    return uit if len(uit) >= 4 else pts


def rond_af(geom: dict, tol: float = 0.0) -> dict:
    """Vereenvoudigen voor weergave, dan vijf decimalen en opeenvolgende
    dubbele punten eruit. De oppervlakte is dan al berekend."""
    def ring(r):
        uit = []
        for p in vereenvoudig(r, tol):
            q = [round(p[0], 5), round(p[1], 5)]
            if not uit or uit[-1] != q:
                uit.append(q)
        return uit
    if geom["type"] == "Polygon":
        return {"type": "Polygon", "coordinates": [ring(r) for r in geom["coordinates"]]}
    return {"type": "MultiPolygon", "coordinates": [[ring(r) for r in poly] for poly in geom["coordinates"]]}


def bbox(polygonen: list) -> tuple[float, float, float, float]:
    xs = [p[0] for poly in polygonen for p in poly[0]]
    ys = [p[1] for poly in polygonen for p in poly[0]]
    return min(xs), min(ys), max(xs), max(ys)


# ── Verwerking ────────────────────────────────────────────────────────────

def verwerk(naam: str, jaar: int | None) -> None:
    gem = gemeente_pdok(naam)
    slug, cbscode, polygonen = gem["slug"], gem["code"], gem["polygonen"]
    print(f"\n{naam} ({slug}, {cbscode}, provincie {gem['provincie']})", file=sys.stderr)
    x0, y0, x1, y1 = bbox(polygonen)

    params = {"bbox": f"{x0},{y0},{x1},{y1}"}
    if jaar:
        params["jaar"] = jaar
    rauw = alle_items(BRP, params)

    jaren = sorted({f["properties"].get("jaar") for f in rauw if f["properties"].get("jaar")})
    if not jaren:
        sys.exit("Geen enkel perceel met een jaar — draai --velden en kijk wat PDOK levert.")
    peiljaar = jaar or jaren[-1]
    if len(jaren) > 1 and not jaar:
        print(f"  Meerdere jaren in de bron ({jaren}); alleen {peiljaar} wordt gebruikt.", file=sys.stderr)

    percelen, onbekend = [], set()
    per_cat: dict[str, float] = {}
    per_gewas: dict[str, dict] = {}
    statussen = set()
    for f in rauw:
        p = f["properties"]
        if p.get("jaar") != peiljaar or not f.get("geometry"):
            continue
        zp = zwaartepunt(f["geometry"])
        if not zp or not in_vlak(zp[0], zp[1], polygonen):
            continue
        cat = p.get("category") or "Overige"
        if cat not in CATEGORIEEN:
            onbekend.add(cat)
            cat = "Overige"
        ha = oppervlak_ha(f["geometry"])
        statussen.add(p.get("status"))
        per_cat[cat] = per_cat.get(cat, 0) + ha
        g = per_gewas.setdefault(p.get("gewas") or "Onbekend",
                                 {"gewas": p.get("gewas") or "Onbekend", "gewascode": p.get("gewascode"),
                                  "categorie": cat, "percelen": 0, "ha": 0.0})
        g["percelen"] += 1
        g["ha"] += ha
        # Landschapselementen (sloten, houtwallen) tellen mee in de totalen
        # maar niet op de kaart: in Woudenberg zijn het er ruim tweeduizend,
        # elk een paar meter breed, en ze maken het bestand twee keer zo groot
        # zonder dat de kaart er iets van laat zien.
        if cat == "Landschapselement":
            continue
        # Alleen wat de kaart nodig heeft. Geen id uit de bron: dat zou een
        # sleutel zijn waarmee het perceel elders aan iets anders te koppelen is.
        percelen.append({
            "type": "Feature",
            "properties": {"categorie": cat, "gewas": p.get("gewas"), "gewascode": p.get("gewascode"),
                           "ha": round(ha, 2)},
            "geometry": rond_af(f["geometry"], 0.00002),
        })

    if onbekend:
        print(f"  [let op] onbekende categorie(ën) onder 'Overige' gezet: {sorted(onbekend)}", file=sys.stderr)
    if not per_gewas:
        sys.exit(f"Geen percelen binnen {naam} — klopt de grens? Er is niets geschreven.")

    buurten_rauw = alle_items(BUURTEN, {"gemeentecode": cbscode})
    buurten = []
    for b in buurten_rauw:
        p = b["properties"]
        if p.get("water") == "JA":
            continue
        land = p.get("oppervlakte_land_in_ha")
        n = p.get("aantal_bedrijven_landbouw_bosbouw_visserij")
        # CBS geheimhouding en ontbrekende waarden komen als negatief getal of
        # null; dat wordt null, nooit nul — 'geen bedrijven' is een uitspraak.
        n = n if isinstance(n, (int, float)) and n >= 0 else None
        land = land if isinstance(land, (int, float)) and land > 0 else None
        buurten.append({
            "type": "Feature",
            "properties": {
                "buurtcode": p.get("buurtcode"), "buurtnaam": p.get("buurtnaam"),
                "bedrijven_landbouw": n, "land_ha": land,
                "per_100ha": round(n / land * 100, 1) if n is not None and land else None,
            },
            "geometry": rond_af(b["geometry"], 0.0001),
        })

    totaal = sum(per_cat.values())
    UITVOER.mkdir(parents=True, exist_ok=True)
    nu = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (UITVOER / f"{slug}.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": percelen}, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8")
    samenvatting = {
        "metadata": {
            "gegenereerd_op": nu,
            "gemeente": naam,
            # Code en provincie uit het Kadaster: de analyse van kansrijke
            # gebieden leest hier of een buur onder de UPLG-kaarten valt.
            "gemeentecode": cbscode,
            "provincie": gem["provincie"],
            "bron": "RVO Basisregistratie Percelen (BRP Gewaspercelen) en CBS Kerncijfers wijken en buurten 2024, via PDOK",
            "peiljaar_brp": peiljaar,
            "status_brp": sorted(s for s in statussen if s),
            "peiljaar_buurten": 2024,
            "toelichting": "Percelen horen bij de gemeente waarin hun zwaartepunt ligt. Oppervlakten zijn berekend "
                           "uit de omtrek; ze tellen niet op tot de CBS-cultuurgrond, die per bedrijf naar "
                           "vestigingsgemeente telt. Het aantal bedrijven per buurt is door CBS afgerond op vijftallen.",
            "let_op": "Geen gebruiker, bedrijf of adres per perceel: die gegevens staan niet in de open BRP en "
                      "worden hier ook niet afgeleid.",
        },
        "totaal_ha": round(totaal, 1),
        "percelen": sum(g["percelen"] for g in per_gewas.values()),
        "percelen_op_kaart": len(percelen),
        "categorieen": [{"categorie": c, "ha": round(per_cat.get(c, 0), 1),
                         "aandeel": round(per_cat.get(c, 0) / totaal, 4) if totaal else 0}
                        for c in CATEGORIEEN if per_cat.get(c)],
        "gewassen": sorted(({**g, "ha": round(g["ha"], 1)} for g in per_gewas.values()),
                           key=lambda g: -g["ha"]),
        "buurten": {"type": "FeatureCollection", "features": buurten},
    }
    (UITVOER / f"{slug}.json").write_text(json.dumps(samenvatting, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  {len(percelen)} percelen, {totaal:.0f} ha, {len(buurten)} buurten → {UITVOER}/{slug}.*", file=sys.stderr)


# Een perceelbestand van vóór de Kadaster-keten (28-11-2026) draagt geen
# gemeentecode en geen provincie: het komt uit de vaste lijst van toen. Zo'n
# bestand mag niet als 'bestaat al' blijven staan — zo bleven de percelen van
# Woudenberg, Renswoude en Scherpenzeel uit die lijst achter terwijl de rest
# van de keten opnieuw werd gedraaid.
KETENVELDEN = ("gemeentecode", "provincie")


def bestand_actueel(pad: Path) -> bool:
    """Is dit perceelbestand door de huidige keten gemaakt? Ontbreekt het,
    is het geen geldige JSON of mist het de Kadaster-velden, dan niet."""
    try:
        meta = json.loads(pad.read_text(encoding="utf-8")).get("metadata") or {}
    except (OSError, ValueError, AttributeError):
        return False
    return all(meta.get(k) for k in KETENVELDEN)


def zelftest() -> int:
    """Toetst zonder netwerk wat de gemeente- en burenafleiding draagt."""
    fouten = []
    if gebiedsslug("De Bilt") != "de-bilt" or gebiedsslug("Bodegraven-Reeuwijk") != "bodegraven-reeuwijk":
        fouten.append("de slugregel wijkt af van die van het register")
    register = json.loads(INDEX.read_text(encoding="utf-8")).get("gemeenten", [])
    for g in register:
        if gebiedsslug(g["naam"]) != g["slug"]:
            fouten.append(f"de naam {g['naam']} geeft slug {gebiedsslug(g['naam'])}, register zegt {g['slug']}")
    if set(dashboardgemeenten()) != {g["slug"] for g in register}:
        fouten.append("dashboardgemeenten() volgt het register niet")
    # Twee vierkanten van ~1 km met een gedeelde zijde zijn buren; met een
    # gat van 100 m of met alleen een gedeeld hoekpunt niet.
    def vierkant(x0, y0, d=0.01, n=10):
        zijde = [[x0 + d * i / n, y0] for i in range(n)] + [[x0 + d, y0 + d * i / n] for i in range(n)]
        zijde += [[x0 + d - d * i / n, y0 + d] for i in range(n)] + [[x0, y0 + d - d * i / n] for i in range(n)]
        return [[zijde + [zijde[0]]]]
    a = vierkant(5.0, 52.0)
    if not raakt(a, vierkant(5.01, 52.0)):
        fouten.append("twee gemeenten met een gedeelde grens worden niet als buren herkend")
    if raakt(a, vierkant(5.0115, 52.0)):
        fouten.append("een gat van ruim 100 m telt toch als gedeelde grens")
    if raakt(a, vierkant(5.01, 52.01)):
        fouten.append("één gedeeld hoekpunt telt als gedeelde grens")
    # Een bestand uit de oude vaste lijst (zonder gemeentecode en provincie)
    # telt niet als actueel en wordt dus opnieuw opgehaald.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        oud, nieuw, kapot = Path(tmp) / "oud.json", Path(tmp) / "nieuw.json", Path(tmp) / "kapot.json"
        oud.write_text(json.dumps({"metadata": {"gemeente": "Renswoude", "gegenereerd_op": "2026-11-27"}}))
        nieuw.write_text(json.dumps({"metadata": {"gemeente": "Renswoude", "gemeentecode": "GM0339",
                                                  "provincie": "Utrecht"}}))
        kapot.write_text("{")
        if bestand_actueel(oud):
            fouten.append("een perceelbestand zonder gemeentecode en provincie telt als actueel")
        if not bestand_actueel(nieuw):
            fouten.append("een perceelbestand van de Kadaster-keten telt niet als actueel")
        if bestand_actueel(kapot) or bestand_actueel(Path(tmp) / "ontbreekt.json"):
            fouten.append("een kapot of ontbrekend perceelbestand telt als actueel")
    for f in fouten:
        print("  FOUT:", f)
    print("Zelftest percelen:", "geslaagd" if not fouten else f"{len(fouten)} fout(en)")
    return 1 if fouten else 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--gemeente", action="append", choices=sorted(dashboardgemeenten()),
                    help="gemeente uit het register (mag vaker); standaard alle")
    ap.add_argument("--zonder-buren", action="store_true",
                    help="alleen de gemeente zelf, niet haar buren")
    ap.add_argument("--ververs-buren", action="store_true",
                    help="haal ook buren opnieuw op die al een bestand hebben")
    ap.add_argument("--jaar", type=int, help="BRP-jaar; standaard het meest recente in de bron")
    ap.add_argument("--velden", action="store_true", help="toon de velden van één perceel en één buurt")
    ap.add_argument("--buren", action="store_true", help="toon de buren per gemeente en stop")
    ap.add_argument("--zelftest", action="store_true", help="toets de afleiding zonder netwerk en stop")
    a = ap.parse_args()
    if a.zelftest:
        sys.exit(zelftest())

    if a.velden:
        for naam, url in (("BRP", BRP), ("buurten", BUURTEN)):
            d = haal(f"{url}?f=json&limit=1")
            props = d["features"][0]["properties"] if d.get("features") else {}
            print(f"\n{naam}:")
            for k, v in props.items():
                print(f"   {k:<45} {json.dumps(v, ensure_ascii=False)[:50]}")
        return

    register = dashboardgemeenten()
    gekozen = a.gemeente or list(register)
    # Elke gemeente één keer, ook als ze voor twee dashboardgemeenten buur is
    # (Utrecht grenst aan De Bilt, Bunnik en Woerden).
    gedaan: set[str] = set()
    for slug in gekozen:
        namen = [register[slug]]
        if not a.zonder_buren:
            buren = buren_van(register[slug])
            print(f"{register[slug]}: buren {', '.join(b['naam'] + ' (' + str(b['provincie']) + ')' for b in buren)}",
                  file=sys.stderr)
            namen += [b["naam"] for b in buren]
        if a.buren:
            continue
        for n, naam in enumerate(namen):
            if naam in gedaan:
                continue
            # Een buur met een bestaand bestand blijft staan, tenzij gevraagd.
            # Waarom: die buur kan zelf een dashboardgemeente zijn (Woudenberg
            # is buur van Leusden), en haar UPLG-uitsnede en kansgebieden zijn
            # op dát perceelbestand berekend. Stil overschrijven zou die keten
            # uit de pas laten lopen.
            # Een bestand van vóór de Kadaster-keten telt niet als bestaand.
            bestaand = bestand_actueel(UITVOER / f"{gebiedsslug(naam)}.json")
            if n > 0 and bestaand and not a.ververs_buren:
                print(f"  {naam}: bestand bestaat al, blijft staan (--ververs-buren om te vernieuwen)",
                      file=sys.stderr)
                continue
            verwerk(naam, a.jaar)
            gedaan.add(naam)


if __name__ == "__main__":
    main()
