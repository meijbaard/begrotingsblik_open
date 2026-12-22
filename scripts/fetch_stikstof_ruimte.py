#!/usr/bin/env python3
"""
ETL: AERIUS Register → data/stikstof/ontwikkelruimte.json

De stand van de stikstofbanken: per hexagoon hoeveel depositieruimte er
gereserveerd is (voorgenomen besluiten én verleende vergunningen) en hoeveel
er nog beschikbaar is, in mol/ha/jaar. De bron synchroniseert wekelijks met
Register.

    python3 scripts/fetch_stikstof_ruimte.py --diensten   # welke dienst heeft het?
    python3 scripts/fetch_stikstof_ruimte.py --velden     # attribuutnamen
    python3 scripts/fetch_stikstof_ruimte.py
    python3 scripts/fetch_stikstof_ruimte.py --offline    # fixture, fictief

WAAROM ER GEEN TOTAAL UIT KOMT
    Stikstofruimte staat in mol per hectare per jaar. Zulke waarden over
    hexagonen optellen levert een getal met een eenheid die niet bestaat, en
    het leest als "zoveel ruimte hebben we" — precies de conclusie die je niet
    mag trekken. Dit script levert daarom een verdeling: hoeveel hexagonen er
    zijn, op hoeveel daarvan ruimte staat, en de mediaan, de p90 en het
    maximum.

    Die verdeling rekent in HONDERDSTEN van een mol en niet in hele mollen.
    Dat is geen detail: 64% van alle positieve waarden ligt onder 1 mol/ha/j,
    dus afronden op gehele getallen maakte de hele tabel nul. Kolland &
    Overlangbroek heeft een mediaan van 1,23 en de Veluwe van 0,68 — als 1 en
    0 zeggen die niets. Onder 0,01 mol ligt maar 0,2% van de waarden, dus
    twee decimalen is precies genoeg en geen schijnprecisie.

WAAROM ER PER NATURA 2000-GEBIED WORDT GERAPPORTEERD EN NIET PER GEMEENTE
    De banken liggen op stikstofgevoelige Natura 2000-natuur. Woudenberg heeft
    daar nul hexagonen van: de gemeente ligt er niet op. Een gemeentelijke
    uitsnede levert dus voor het grootste deel van Nederland een lege kaart op,
    terwijl de vraag "kan mijn project een vergunning krijgen" wél een antwoord
    heeft — namelijk op de gebieden waar dat project tegenaan loopt. Dat is
    dezelfde eenheid als de depositiepagina hanteert, en de gebiedenlijst wordt
    daarom uit depositie.json gelezen in plaats van hier herhaald.

WELKE DIENST HET LEVERT (gevonden 03-09-2026)
    De banksaldi zitten in een APARTE GeoServer, niet in de opendata-WFS die
    de depositiepijplijn gebruikt:

        register-opendata.aerius.nl  →  register_opendata:balance_information
            de saldi per hexagoon per bank, dagelijks ververst, CC0
        connect.aerius.nl/opendata   →  base_geometries:hexagons_to_relevant_habitats
            de koppeltabel hexagoon → Natura 2000-gebied

    Dat de zoektocht eerder leeg uitkwam, kwam doordat alleen
    connect.aerius.nl werd geprobeerd: /register/wfs is de AFGESCHERMDE
    toepassing voor bevoegd gezag (en gaf 503), en /opendata/wfs antwoordt wel
    maar levert hexagonenraster en habitats, geen saldi. --diensten tast de
    kandidaten nog steeds af en laat dat verschil zien.

    De koppeling loopt op receptor_id en is dus een zuivere sleutelkoppeling;
    er wordt nergens geometrie gerekend.

Alleen de standaardbibliotheek.
"""
import argparse
import csv
import hashlib
import json
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "stikstof" / "ontwikkelruimte.json"
CACHE = WORTEL / "scripts" / ".cache" / "stikstof"
FIXTURES = WORTEL / "scripts" / "fixtures" / "stikstof"

# Kandidaten, meest waarschijnlijke eerst. --diensten probeert ze allemaal en
# meldt welke antwoordt; een vaste URL die stilletjes 404 geeft levert anders
# een lege run op die op een geslaagde run lijkt.
# De eerste is de bron voor de banksaldi; die is op 03-09-2026 gevonden en
# vervangt de aanname dat er geen open bron was. De drie eronder leveren die
# saldi níét, en dat is de reden dat de zoektocht eerder leeg uitkwam:
#   connect.aerius.nl/register/wfs   503 — en sowieso de AFGESCHERMDE
#                                    Register-toepassing voor bevoegd gezag
#   connect.aerius.nl/opendata/wfs   200, maar een andere dienst: hexagonen-
#                                    raster, habitats en depositiekaart
#   data.rivm.nl/geo/wfs             200, geen laag die past
# Ze blijven staan omdat --diensten ze aftast en het verschil laat zien; haal
# ze er niet uit zonder die uitleg ergens anders neer te zetten.
KANDIDAAT_WFS = [
    "https://register-opendata.aerius.nl/geoserver/register_opendata/wfs",
    "https://connect.aerius.nl/register/wfs",
    "https://connect.aerius.nl/opendata/wfs",
    "https://data.rivm.nl/geo/wfs",
]
PATROON_RUIMTE = ["balance_information", "stikstofruimte", "depositieruimte",
                  "nitrogen_space", "register", "banken"]

# De twee lagen die er samen uit komen. LAAG_BANKEN staat op de eerste
# kandidaat hierboven, LAAG_KOPPEL op de opendata-dienst.
WFS_KOPPEL = "https://connect.aerius.nl/opendata/wfs"
LAAG_BANKEN = "register_opendata:balance_information"
LAAG_KOPPEL = "base_geometries:hexagons_to_relevant_habitats"
# zoom_level 1 is het fijnste niveau; de grovere niveaus zijn samenvattingen
# en zouden dezelfde hexagoon dubbel meetellen.
KOPPEL_ZOOM = 1

# De gebiedenlijst komt uit depositie.json, zodat de twee pagina's dezelfde
# gebieden tonen. Een gebied dat daar wordt toegevoegd en dat AERIUS niet
# kent, moet een harde melding geven en geen stille lege reeks.
DEPOSITIE = WORTEL / "data" / "stikstof" / "depositie.json"

# Attribuutnamen, meest waarschijnlijke eerst; alles loopt via veld().
VELD_RECEPTOR = ("receptor_id", "receptorid", "hexagon_id", "hexagoon")
VELD_BESCHIKBAAR = ("available_space", "beschikbare_ruimte", "beschikbaar", "available")
VELD_GERESERVEERD = ("reserved_space", "gereserveerde_ruimte", "gereserveerd", "reserved")
VELD_BANK = ("bank", "bank_name", "banknaam", "stikstofbank", "register")
VELD_GEBIED = ("natura2000_area_name", "natura2000_area", "area_name", "gebied")

BBOX_RD = (120000, 440000, 180000, 480000)
NEGEER_CACHE = False


def haal(url: str, params: dict, naam: str, offline: bool, stil: bool = False) -> bytes:
    if offline:
        fixture = FIXTURES / f"{naam}.json"
        if fixture.exists():
            return fixture.read_bytes()
        raise SystemExit(f"Offline, maar fixture ontbreekt: {fixture}")
    CACHE.mkdir(parents=True, exist_ok=True)
    volledig = f"{url}?{urllib.parse.urlencode(params)}"
    # Cachesleutel op de volledige aanvraag: anders serveert een gewijzigde
    # parameter stilzwijgend het oude antwoord.
    vinger = hashlib.sha1(volledig.encode("utf-8")).hexdigest()[:10]
    pad = CACHE / f"{naam}-{vinger}.bin"
    if pad.exists() and not NEGEER_CACHE:
        return pad.read_bytes()
    try:
        with urllib.request.urlopen(volledig, timeout=300) as r:
            data = r.read()
    except (urllib.error.URLError, urllib.error.HTTPError) as exc:
        if stil:
            raise
        raise SystemExit(f"{url} antwoordde niet: {exc}")
    pad.write_bytes(data)
    return data


def lagen_van(url: str, offline: bool, naam: str, stil: bool = False) -> list[str]:
    xml = haal(url, {"service": "WFS", "request": "GetCapabilities"}, f"caps-{naam}", offline, stil)
    namen = []
    for el in ET.fromstring(xml).iter():
        if el.tag.endswith("}FeatureType") or el.tag == "FeatureType":
            for kind in el:
                if (kind.tag.endswith("}Name") or kind.tag == "Name") and kind.text:
                    namen.append(kind.text.strip())
    return namen


def kies_laag(namen: list[str], patronen: list[str], dienst: str) -> str:
    for p in patronen:
        for n in namen:
            if p in n.lower():
                return n
    raise SystemExit(
        f"Geen ruimtelaag gevonden in {dienst} voor {patronen}.\n"
        f"Beschikbaar:\n  " + "\n  ".join(namen or ["(geen)"]) +
        "\n\nProbeer --diensten, of pas PATROON_RUIMTE bovenin dit script aan."
    )


def features(url: str, laag: str, naam: str, offline: bool, count=None) -> list[dict]:
    params = {
        "service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeNames": laag, "outputFormat": "application/json",
        "bbox": ",".join(str(int(v)) for v in BBOX_RD) + ",EPSG:28992",
    }
    if count:
        params["count"] = str(count)
    return json.loads(haal(url, params, naam, offline)).get("features", [])


def veld(props: dict, kandidaten, standaard=None):
    laag = {k.lower(): v for k, v in props.items()}
    for k in kandidaten:
        if k.lower() in laag and laag[k.lower()] is not None:
            return laag[k.lower()]
    return standaard


def verdeling(waarden: list[float]) -> dict | None:
    """Een per-hectare-grootheid samengevat zonder te sommeren.

    Pure functie, zie --zelftest. Levert None als er niets te vatten valt —
    liever geen blok dan een blok met nullen dat als 'geen ruimte' leest.

    Twee decimalen, en dat is geen smaak: 64% van de positieve waarden ligt
    onder 1 mol/ha/jaar, dus afronden op hele mollen maakte elke mediaan nul
    en de hele tabel onleesbaar. Onder 0,01 ligt 0,2%, dus verder verfijnen
    voegt niets toe.
    """
    if not waarden:
        return None
    met = sorted(w for w in waarden if w > 0)
    # p90 zegt waar de ruimte zít: de mediaan van de Veluwe is 0,68 terwijl
    # het maximum 157 is. Zonder een tussenmaat lijkt dat maximum een
    # uitschieter, terwijl een tiende van de hexagonen boven 2,43 zit.
    p90 = met[min(int(len(met) * 0.9), len(met) - 1)] if met else 0
    return {
        "hexagonen": len(waarden),
        "metRuimte": len(met),
        "mediaan": round(statistics.median(met), 2) if met else 0,
        "p90": round(p90, 2),
        "maximum": round(max(waarden), 2),
    }


def gebieden_uit_depositie() -> list[tuple[str, str]]:
    """(id, naam) van de Natura 2000-gebieden die de depositiepagina toont.

    Uit depositie.json en niet hier herhaald: zo tonen de twee pagina's
    dezelfde gebieden, en levert een gebied dat daar wordt toegevoegd hier
    ofwel data ofwel een harde melding — niet stilzwijgend niets.
    """
    if not DEPOSITIE.exists():
        raise SystemExit(
            f"{DEPOSITIE} ontbreekt; daar staan de gebieden waarvoor de bankruimte "
            "wordt opgehaald. Draai eerst scripts/fetch_stikstof_aerius.py.")
    d = json.loads(DEPOSITIE.read_text(encoding="utf-8"))
    uit = [(g["id"], g["naam"]) for g in d.get("gebieden", []) if g.get("id") and g.get("naam")]
    if not uit:
        raise SystemExit(f"Geen gebieden gevonden in {DEPOSITIE}.")
    return uit


def csv_rijen(url: str, params: dict, naam: str, offline: bool):
    """Haalt een WFS-antwoord als CSV op en levert het rij voor rij.

    Waarom CSV en niet GeoJSON: GeoServer negeert hier propertyName volledig,
    dus de geometrie gaat hoe dan ook mee. De bankenlaag is dan 96 MB als
    JSON en 67 MB als CSV. Die 67 MB gaat via de schijfcache en wordt regel
    voor regel gelezen, zodat de geometriekolom nooit in het geheugen komt.
    """
    if offline:
        fixture = FIXTURES / f"{naam}.csv"
        if not fixture.exists():
            raise SystemExit(f"Offline, maar fixture ontbreekt: {fixture}")
        with fixture.open(encoding="utf-8", newline="") as fh:
            yield from csv.DictReader(fh)
        return

    CACHE.mkdir(parents=True, exist_ok=True)
    volledig = f"{url}?{urllib.parse.urlencode(params)}"
    vinger = hashlib.sha1(volledig.encode("utf-8")).hexdigest()[:10]
    pad = CACHE / f"{naam}-{vinger}.csv"
    if not pad.exists() or NEGEER_CACHE:
        try:
            with urllib.request.urlopen(volledig, timeout=600) as r, pad.open("wb") as uit:
                while blok := r.read(1 << 20):
                    uit.write(blok)
        except (urllib.error.URLError, urllib.error.HTTPError) as exc:
            pad.unlink(missing_ok=True)
            raise SystemExit(f"{url} antwoordde niet: {exc}")
    with pad.open(encoding="utf-8", errors="replace", newline="") as fh:
        yield from csv.DictReader(fh)


def receptoren_per_gebied(gebieden: list[tuple[str, str]], offline: bool) -> dict[int, set[str]]:
    """Hexagoon-id → de gebied-id's waar hij bij hoort, uit de AERIUS-koppeltabel.

    Eén hexagoon kan meerdere habitattypen dragen en komt dan meerdere keren
    in de tabel voor; daarom een verzameling en geen enkele waarde. Twee
    gebieden op dezelfde hexagoon komt zelden voor maar is niet onmogelijk.

    Een gebied dat nul rijen oplevert is een harde fout: dat betekent dat de
    naam in depositie.json niet is wat AERIUS hem noemt, en dan zou het gebied
    stilzwijgend uit de uitkomst verdwijnen.
    """
    per_receptor: dict[int, set[str]] = {}
    ontbreekt = []
    for gid, naam in gebieden:
        params = {
            "service": "WFS", "version": "2.0.0", "request": "GetFeature",
            "typeNames": LAAG_KOPPEL, "outputFormat": "text/csv",
            "CQL_FILTER": "natura2000_area_name='%s' AND zoom_level=%d"
                          % (naam.replace("'", "''"), KOPPEL_ZOOM),
        }
        n = 0
        for rij in csv_rijen(WFS_KOPPEL, params, f"koppel-{gid}", offline):
            rid = rij.get("receptor_id")
            if not rid:
                continue
            per_receptor.setdefault(int(rid), set()).add(gid)
            n += 1
        print(f"  {naam:<26} {n:>7} koppelrijen")
        if not n:
            ontbreekt.append(naam)
    if ontbreekt:
        raise SystemExit(
            "AERIUS kent deze gebiedsnamen niet: " + ", ".join(ontbreekt) + ".\n"
            "Zo staan ze wél in depositie.json. Een gebied zonder koppelrijen zou "
            "stilzwijgend uit de uitkomst verdwijnen, dus dit breekt af. Controleer "
            "de schrijfwijze tegen de laag " + LAAG_KOPPEL + ".")
    return per_receptor


def zelftest() -> int:
    fouten = []
    v = verdeling([0, 0, 10, 20, 30])
    if v != {"hexagonen": 5, "metRuimte": 3, "mediaan": 20, "p90": 30, "maximum": 30}:
        fouten.append(f"verdeling klopt niet: {v}")
    # De mediaan gaat over de plekken mét ruimte; nullen zouden hem anders
    # naar beneden trekken en 'er is bijna niets' suggereren waar dat niet zo is.
    if verdeling([0, 0, 0, 0, 100])["mediaan"] != 100:
        fouten.append("mediaan telt nullen mee")
    if verdeling([]) is not None:
        fouten.append("lege lijst levert geen None")
    if verdeling([0, 0])["mediaan"] != 0:
        fouten.append("alleen nullen hoort mediaan 0 te geven")

    # De precisie is de kern van de leesbaarheid: deze reeks is representatief
    # voor de echte data (64% onder 1 mol). Afgerond op hele mollen werd dit
    # allemaal nul en las de tabel als 'nergens ruimte'.
    klein = verdeling([0.04, 0.68, 0.95, 1.23, 2.43])
    if klein["mediaan"] != 0.95:
        fouten.append(f"kleine waarden worden weggerond: mediaan {klein['mediaan']}")
    if klein["maximum"] != 2.43:
        fouten.append(f"maximum wordt weggerond: {klein['maximum']}")
    # Niet verder dan twee decimalen: dat zou schijnprecisie zijn op een bron
    # die zelf op honderdsten publiceert.
    fijn = verdeling([0.123456, 0.234567])
    if fijn["mediaan"] != 0.18 or fijn["maximum"] != 0.23:
        fouten.append(f"afronding op twee decimalen klopt niet: {fijn}")

    # p90 moet tussen mediaan en maximum liggen, anders zegt hij niets over
    # waar de ruimte zit.
    scheef = verdeling([1] * 90 + [50] * 10)
    if not (scheef["mediaan"] <= scheef["p90"] <= scheef["maximum"]):
        fouten.append(f"p90 ligt niet tussen mediaan en maximum: {scheef}")
    if verdeling([5])["p90"] != 5:
        fouten.append("p90 loopt buiten de lijst bij één waarde")

    # De belofte van dit bestand: nergens een som. Wie hier een 'totaal' of
    # 'som' bij zet, heeft de eenheid mol/ha/jaar over hexagonen opgeteld.
    for sleutel in verdeling([1, 2, 3]):
        if sleutel.lower() in ("totaal", "som", "totaalruimte", "sum"):
            fouten.append(f"verdeling draagt een somveld '{sleutel}' — zie de kop")

    for f in fouten:
        print("  FOUT:", f)
    print("Zelftest verdeling:", "geslaagd" if not fouten else f"{len(fouten)} fout(en)")
    return 1 if fouten else 0


def toon_diensten(offline: bool, zoek: str = "") -> None:
    """Welke dienst heeft de registerdata?

    Toont bewust NIET alle lagen: één van deze diensten heeft er ruim
    negenhonderd, en zo'n muur tekst is onbruikbaar in een terminal. Alleen de
    treffers, plus een telling — en met --zoek grep je er zelf doorheen.
    """
    print("Kandidaat-diensten voor de registerdata:\n")
    for url in KANDIDAAT_WFS:
        naam = hashlib.sha1(url.encode()).hexdigest()[:8]
        try:
            namen = lagen_van(url, offline, f"probe-{naam}", stil=True)
        except urllib.error.HTTPError as exc:
            # 503 is 'tijdelijk niet bereikbaar' en iets anders dan 404: die
            # dienst kan morgen wél antwoorden en verdient geen afschrijving.
            duiding = ("tijdelijk niet bereikbaar — later opnieuw proberen"
                       if exc.code in (429, 500, 502, 503, 504)
                       else "bestaat niet of geeft geen toegang")
            print(f"  ✗ {url}\n      HTTP {exc.code}: {duiding}")
            continue
        except Exception as exc:
            print(f"  ✗ {url}\n      {type(exc).__name__}: {exc}")
            continue

        raak = [n for n in namen if any(p in n.lower() for p in PATROON_RUIMTE)]
        gezocht = [n for n in namen if zoek and zoek.lower() in n.lower()]
        print(f"  ✓ {url}  ({len(namen)} lagen)")
        if raak:
            print("      kandidaten voor de registerdata:")
            for n in raak[:20]:
                print(f"        {n}")
        else:
            print("      geen laag die op de ruimtepatronen past")
        if zoek:
            print(f"      lagen met '{zoek}' ({len(gezocht)}):")
            for n in gezocht[:40]:
                print(f"        {n}")
            if len(gezocht) > 40:
                print(f"        … en {len(gezocht) - 40} meer")
    print("\nKies de juiste met --wfs <url>, of zoek verder met --zoek <term>.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wfs", default=None, help="de WFS-dienst met de registerdata")
    ap.add_argument("--diensten", action="store_true", help="probeer de kandidaat-diensten en stop")
    ap.add_argument("--zoek", default="", help="toon bij --diensten ook de lagen met deze term erin")
    ap.add_argument("--velden", action="store_true", help="toon de attribuutnamen van de ruimtelaag en stop")
    ap.add_argument("--zelftest", action="store_true", help="toets de verdeling en stop")
    ap.add_argument("--offline", action="store_true", help="draai op de fixture (fictieve cijfers)")
    ap.add_argument("--ververs", action="store_true", help="negeer de schijfcache")
    ap.add_argument("--peildatum", default=None, help="peildatum van de registerstand (ISO)")
    ap.add_argument("--gemeente", action="append", default=[],
                    help="alleen de gebieden in de omgeving van deze dashboardgemeente die hier nog "
                         "niet staan (slug, herhaalbaar); bestaande gebieden houden hun stand")
    args = ap.parse_args()

    global NEGEER_CACHE
    NEGEER_CACHE = args.ververs

    if args.zelftest:
        return zelftest()
    if args.diensten:
        toon_diensten(args.offline, args.zoek)
        return 0

    url = args.wfs or KANDIDAAT_WFS[0]

    laag = LAAG_BANKEN
    if not args.offline:
        laag = kies_laag(lagen_van(url, False, "caps-ruimte"), PATROON_RUIMTE, url)
        print(f"Ruimtelaag: {laag}")
        if args.velden:
            fs = features(url, laag, "ruimte-velden", False, count=1)
            for k, v in (fs[0].get("properties", {}) if fs else {}).items():
                print(f"   {k:<40} {json.dumps(v, ensure_ascii=False)[:60]}")
            return 0
    else:
        print("Offline: fictieve fixture, niet voor bestuurlijk gebruik.")

    gebieden = gebieden_uit_depositie()
    print(f"Gebieden uit depositie.json: {len(gebieden)}")
    omgeving = {g["id"]: g["omgeving"] for g in json.loads(DEPOSITIE.read_text(encoding="utf-8")).get("gebieden", [])
                if g.get("omgeving")}
    bestaand = json.loads(UITVOER.read_text(encoding="utf-8")) if UITVOER.exists() else {}
    if args.gemeente:
        # Een nieuwe gemeente ververst niet stilletjes de bankstand van de
        # andere: alleen gebieden die hier nog niet staan worden opgehaald,
        # en die dragen hun eigen peildatum.
        br = bestaand.get("bankruimte") or {}
        al = {g["id"] for g in (br.get("gebieden") or []) + (br.get("zonder_ruimte") or [])}
        gebieden = [(gid, n) for gid, n in gebieden
                    if gid not in al and set(args.gemeente) & set(omgeving.get(gid, []))]
        print(f"Alleen nieuwe gebieden rond {', '.join(args.gemeente)}: "
              f"{', '.join(n for _, n in gebieden) or 'geen'}")
        if not gebieden:
            return 0
    per_receptor = receptoren_per_gebied(gebieden, args.offline)
    print(f"{len(per_receptor):,} unieke hexagonen over die gebieden")

    # De bankstand erdoorheen. Alleen hexagonen die bij een van onze gebieden
    # horen blijven staan; de rest van Nederland gaat langs zonder in het
    # geheugen te belanden.
    params = {
        "service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeNames": laag, "outputFormat": "text/csv",
    }
    per_paar: dict[tuple[str, str], dict] = {}
    peil_bron = None
    gelezen = geraakt = 0
    for rij in csv_rijen(url, params, "banksaldi", args.offline):
        gelezen += 1
        rid = rij.get("receptor_id")
        if not rid:
            continue
        gebieden_hier = per_receptor.get(int(rid))
        if not gebieden_hier:
            continue
        geraakt += 1
        peil_bron = peil_bron or rij.get("export_timestamp")
        bank = (rij.get("account_name") or "Onbekende bank").strip()
        for gid in gebieden_hier:
            p = per_paar.setdefault((gid, bank), {"beschikbaar": [], "gereserveerd": []})
            if rij.get("current_value") not in (None, ""):
                p["beschikbaar"].append(float(rij["current_value"]))
            if rij.get("total_subtracted") not in (None, ""):
                p["gereserveerd"].append(float(rij["total_subtracted"]))

    print(f"{gelezen:,} bankrijen gelezen, {geraakt:,} op een van onze gebieden")
    if not per_paar:
        raise SystemExit(
            "Geen enkele bankrij viel op een van de gebieden uit depositie.json.\n"
            "Dat kan kloppen — banken liggen alleen op stikstofgevoelige natuur — maar "
            "het is ook wat je ziet bij een verkeerde laag of een gewijzigde veldnaam. "
            "Draai --velden en controleer receptor_id, account_name en current_value "
            "voordat je dit accepteert; een leeg bestand wegschrijven zou de pagina "
            "stilletjes leegmaken."
        )

    peildatum = args.peildatum or (peil_bron or "")[:10] or \
        datetime.now(timezone.utc).strftime("%Y-%m-%d")

    naam_van = dict(gebieden)
    met_ruimte = []
    for gid, gnaam in gebieden:
        banken = []
        for (g, bank), p in sorted(per_paar.items()):
            if g != gid:
                continue
            banken.append({
                "naam": bank,
                "beschikbaar": verdeling(p["beschikbaar"]),
                "gereserveerd": verdeling(p["gereserveerd"]),
            })
        if banken:
            banken.sort(key=lambda b: -(b["beschikbaar"] or {}).get("metRuimte", 0))
            met_ruimte.append({
                "id": gid,
                "naam": gnaam,
                "hexagonen": sum(1 for r, gs in per_receptor.items() if gid in gs),
                "banken": banken,
            })

    # Gebieden zonder bankruimte staan er expliciet bij. Weglaten zou lezen
    # als 'niet gekeken', terwijl 'gekeken, niets gevonden' een uitkomst is.
    zonder = [{"id": g, "naam": naam_van[g]}
              for g, _ in gebieden if g not in {x["id"] for x in met_ruimte}]

    if args.gemeente and bestaand.get("bankruimte"):
        br = json.loads(json.dumps(bestaand["bankruimte"]))
        for g in met_ruimte + zonder:
            g["peildatum"] = peildatum
        br["gebieden"] = sorted((br.get("gebieden") or []) + met_ruimte, key=lambda g: g["naam"])
        br["zonder_ruimte"] = sorted((br.get("zonder_ruimte") or []) + zonder, key=lambda g: g["naam"])
        for g in br["gebieden"] + br["zonder_ruimte"]:
            if g["id"] in omgeving:
                g["omgeving"] = omgeving[g["id"]]
        uit = dict(bestaand)
        uit["bankruimte"] = br
        UITVOER.write_text(json.dumps(uit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Bijgewerkt: {UITVOER} — erbij met ruimte: {', '.join(g['naam'] for g in met_ruimte) or 'geen'}; "
              f"zonder: {', '.join(g['naam'] for g in zonder) or 'geen'} (peildatum {peildatum}; "
              f"de rest houdt {br.get('peildatum')})")
        return 0
    for g in met_ruimte + zonder:
        if g["id"] in omgeving:
            g["omgeving"] = omgeving[g["id"]]

    uit = {
        "metadata": {
            "gegenereerd_op": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "bron": ("FICTIEVE TESTDATA — niet voor bestuurlijk gebruik" if args.offline
                     else "AERIUS Register via open data — gereserveerde en beschikbare stikstofruimte"),
            "toelichting": ("Stand van de stikstofbanken per hexagoon, gekoppeld aan de "
                            "Natura 2000-gebieden van de depositiepagina en samengevat als "
                            "verdeling. De bron ververst dagelijks."),
            "let_op": ("Waarden staan in mol per hectare per jaar en zijn niet optelbaar over "
                       "hexagonen; daarom staat er geen totaal. Beschikbaar in het register is "
                       "bovendien niet hetzelfde als vergunbaar. En dit is geen gemeentelijk "
                       "cijfer: de banken liggen op stikstofgevoelige Natura 2000-natuur, niet "
                       "binnen gemeentegrenzen."),
        },
        "bankruimte": {
            "peildatum": peildatum,
            "bron": "aerius_ruimte",
            "gebieden": met_ruimte,
            "zonder_ruimte": zonder,
        },
    }
    # Alles wat dit script NIET maakt, blijft staan. Eerder werden alleen
    # 'pasmelders' en 'projecten' bewaard, waardoor een run de kdw_ruimte uit
    # de RIVM-pijplijn zou hebben gewist — een stille dataverwoesting die pas
    # opvalt als de pagina leeg is.
    for sleutel, waarde in bestaand.items():
        if sleutel not in ("metadata", "bankruimte", "banken") and waarde:
            uit[sleutel] = waarde

    UITVOER.parent.mkdir(parents=True, exist_ok=True)
    UITVOER.write_text(json.dumps(uit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Geschreven: {UITVOER} ({len(met_ruimte)} gebied(en) met ruimte, "
          f"{len(zonder)} zonder, peildatum {peildatum})")
    for g in met_ruimte:
        for b in g["banken"]:
            v = b["beschikbaar"] or {}
            print(f"  {g['naam']:<26} {b['naam'][:40]:<42} "
                  f"{v.get('metRuimte', 0):>6} van {v.get('hexagonen', 0):>6} hex, "
                  f"mediaan {v.get('mediaan', 0)}")
    if not bestaand.get("projecten"):
        print("Tip: vul 'projecten' met de hand aan — die komen uit de eigen programmering.")
    print("Draai hierna: node scripts/valideer_stikstof.mjs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
