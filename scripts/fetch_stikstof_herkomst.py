#!/usr/bin/env python3
"""
ETL: RIVM-stikstofdashboard → buitenlandse bijdrage en bevoegd gezag

Vult per Natura 2000-gebied in data/stikstof/depositie.json:
  - `buitenland`     de buitenlandse bijdrage, per land en per sector
  - `bevoegd_gezag`  wie over dit gebied gaat

    python3 scripts/fetch_stikstof_herkomst.py --verken
    python3 scripts/fetch_stikstof_herkomst.py
    python3 scripts/fetch_stikstof_herkomst.py --offline

WAAROM ER GEEN VOLLEDIGE HERKOMSTVERDELING IN ZIT
    De oorspronkelijke opzet was een verdeling over álle sectoren: hoeveel
    van de depositie op dit gebied komt van landbouw, verkeer, industrie. Die
    bestaat in deze open lagen niet. `dash:nitro` levert alleen de tótale
    depositie per receptor (met KDW-klasse en zichtjaar), zonder
    sectorkolommen. Alleen de BUITENLANDSE bijdrage is uitgesplitst, in
    `dash:…_abroadn2k_<id>_…`: agri, indu, road en othe, per bronland.

    Dit script levert dus wat er is, en de pagina zegt erbij wat het niet is.
    Een binnenlandse restpost uitrekenen (totale depositie min buitenland)
    doet dit script bewust NIET: die twee cijfers komen uit verschillende
    aggregaties — AERIUS weegt op habitatoppervlak, het dashboard middelt
    over de receptoren van het gebied — en het verschil van twee ongelijk
    geaggregeerde getallen is geen cijfer maar een suggestie.

WAAROM AVG EN NIET SUM
    Elke rij is de bijdrage van één buitenlandse broncel aan dit gebied.
    `avg_*` is het gemiddelde over de receptoren van het gebied; `sum_*` de
    som daarover. Optellen over BRONNEN mag (bijdragen van verschillende
    bronnen tellen op tot de totale bijdrage); optellen over RECEPTOREN niet,
    want mol per hectare per jaar is geen optelbare grootheid. Dit script
    telt daarom de `avg_*`-waarden over de bronnen op.

Alleen de standaardbibliotheek.
"""
import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).parent.parent
DEPOSITIE = WORTEL / "data" / "stikstof" / "depositie.json"
CACHE = WORTEL / "scripts" / ".cache" / "stikstof"
FIXTURES = WORTEL / "scripts" / "fixtures" / "stikstof"

WFS_RIVM = "https://data.rivm.nl/geo/wfs"
LAAG_GEBIEDEN = "dash:n2k_areas"

# Lagen die --verken bekijkt.
VERKEN_LAGEN = [
    "dash:nitro", "dash:n2k_areas", "dash:be_emissie_n", "dash:de_emissie_n",
    "dash:prov_grid_24", "dash:rivm_20260731_dashview_provinces_2025",
    "dash:abroad_n2k_id_10", "dash:rivm_20260731_dashview_abroadn2k_10_2025",
]

# De sectorafkortingen van het dashboard. Alleen deze vier bestaan; wat er
# niet in staat komt niet in beeld, want een getal onder een verzonnen label
# is erger dan een ontbrekende sector.
SECTOR_LABEL = {
    "agri": "Landbouw",
    "indu": "Industrie",
    "road": "Wegverkeer",
    "othe": "Overig",
}

VELD_GEBIED_ID = ("natura2000_area_id", "n2k_id", "area_id")
VELD_GEBIED_NAAM = ("natura2000_area_name", "natura2000_name", "n2k_naam", "naam")
VELD_GEZAG = ("authority_name", "bevoegd_gezag", "authority")
VELD_GEVOELIG = ("contains_sensitive_nature", "sensitive_nature", "stikstofgevoelig")
VELD_LAND = ("land", "country", "landnaam")

NEGEER_CACHE = False


# ── Netwerk ───────────────────────────────────────────────────────────────

def haal(url: str, params: dict, naam: str, offline: bool, pogingen: int = 3) -> bytes:
    """Ophalen met schijfcache. De cachesleutel bevat de volledige aanvraag:
    een gewijzigde parameter mag nooit het oude antwoord blijven serveren.

    Een 503 betekent 'tijdelijk niet bereikbaar' en is iets anders dan een
    404; die krijgt een paar pogingen met oplopende wachttijd."""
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
    for poging in range(1, pogingen + 1):
        try:
            with urllib.request.urlopen(volledig, timeout=300) as r:
                data = r.read()
            pad.write_bytes(data)
            return data
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or poging == pogingen:
                raise
            wacht = 2 ** poging
            print(f"  [{exc.code}] tijdelijk niet bereikbaar, poging {poging}/{pogingen}; {wacht}s")
            time.sleep(wacht)
        except urllib.error.URLError:
            if poging == pogingen:
                raise
            time.sleep(2 ** poging)
    raise SystemExit(f"{url} bleef onbereikbaar")


def lagen_van(url: str, offline: bool) -> list[str]:
    xml = haal(url, {"service": "WFS", "request": "GetCapabilities"}, "caps-rivm", offline)
    namen = []
    for el in ET.fromstring(xml).iter():
        if el.tag.endswith("}FeatureType") or el.tag == "FeatureType":
            for kind in el:
                if (kind.tag.endswith("}Name") or kind.tag == "Name") and kind.text:
                    namen.append(kind.text.strip())
    return namen


def features(url: str, laag: str, naam: str, offline: bool, count=None) -> list[dict]:
    params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature",
              "typeNames": laag, "outputFormat": "application/json"}
    if count:
        params["count"] = str(count)
    return json.loads(haal(url, params, naam, offline)).get("features", [])


def veld(props: dict, kandidaten, standaard=None):
    laag = {k.lower(): v for k, v in props.items()}
    for k in kandidaten:
        if k.lower() in laag and laag[k.lower()] is not None:
            return laag[k.lower()]
    return standaard


# ── Rekenkern ─────────────────────────────────────────────────────────────

def kies_abroadlaag(namen: list[str], gebied_id: int) -> str | None:
    """De buitenlandlaag voor één gebied.

    Er bestaan twee vormen naast elkaar: `dash:abroad_n2k_id_<id>` en de
    gedateerde `dash:rivm_<datum>_dashview_abroadn2k_<id>_<jaar>`. De
    gedateerde is de actuele — die sluit aan op dezelfde broncellen als de
    emissielagen — dus die wint, en bij meerdere de nieuwste datum.

    Pure functie, zie --zelftest.
    """
    gedateerd = []
    kaal = None
    for n in namen:
        m = re.search(rf"dashview_abroadn2k_{gebied_id}_(\d+)$", n)
        if m:
            datum = re.search(r"rivm_(\d{8})_", n)
            gedateerd.append(((datum.group(1) if datum else ""), m.group(1), n))
        elif re.search(rf"abroad_n2k_id_{gebied_id}$", n):
            kaal = n
    if gedateerd:
        gedateerd.sort()
        return gedateerd[-1][2]
    return kaal


def buitenland_van(rijen: list[dict]) -> dict | None:
    """Vat de buitenlandse bijdrage aan één gebied samen.

    Elke rij is één buitenlandse broncel. De `avg_*`-waarden zijn gemiddelden
    over de receptoren van het gebied; die tellen we op over de BRONNEN, wat
    mag — bijdragen van verschillende bronnen tellen op. Optellen over
    receptoren zou niet mogen; dat doen we hier dus ook niet.

    Pure functie, zie --zelftest.
    """
    per_land: dict[str, float] = {}
    per_sector: dict[str, float] = {}
    totaal = 0.0
    gemeld = 0.0
    for f in rijen:
        p = f.get("properties", f)
        land = str(veld(p, VELD_LAND, "onbekend"))
        rij_totaal = 0.0
        for code, label in SECTOR_LABEL.items():
            waarde = p.get(f"avg_{code}")
            if not isinstance(waarde, (int, float)) or isinstance(waarde, bool):
                continue
            per_sector[label] = per_sector.get(label, 0.0) + float(waarde)
            rij_totaal += float(waarde)
        per_land[land] = per_land.get(land, 0.0) + rij_totaal
        totaal += rij_totaal
        alles = p.get("avg_deposition_all")
        if isinstance(alles, (int, float)):
            gemeld += float(alles)
    if not totaal:
        return None
    return {
        "totaal": totaal,
        "per_land": per_land,
        "per_sector": per_sector,
        # De bron levert ook een eigen totaal. Wijkt dat af van de som van de
        # vier sectoren, dan mist er een sector of telt er iets dubbel — dat
        # hoort te blijken en niet weggemiddeld te worden.
        "gemeld_totaal": gemeld,
    }


def afrondbaar(waarde: float) -> float:
    """Buitenlandse bijdragen zijn klein. Afronden op hele mol maakt van 0,4
    een 0 en daarmee van 'weinig' een 'niets'; twee decimalen houdt het
    verschil zichtbaar zonder valse precisie te suggereren."""
    return round(waarde, 2)


def voeg_toe(depositie: dict, per_gebied: dict[str, dict]) -> tuple[dict, int, list[str]]:
    """Schrijft de gegevens bij in depositie.json zonder iets anders te raken.

    De depositiereeks is het waardevolste van dat bestand en mag door deze
    pijplijn niet veranderen. Pure functie, zie --zelftest.
    """
    per_naam = {g["naam"].lower(): g for g in depositie.get("gebieden", [])}
    geraakt, ongebruikt = 0, []
    for naam, gegevens in per_gebied.items():
        gebied = per_naam.get(naam.lower())
        if gebied is None:
            ongebruikt.append(naam)
            continue
        for sleutel, waarde in gegevens.items():
            if waarde is not None:
                gebied[sleutel] = waarde
        geraakt += 1
    return depositie, geraakt, ongebruikt


def zelftest() -> int:
    fouten = []

    namen = ["dash:abroad_n2k_id_10", "dash:abroad_n2k_id_100",
             "dash:rivm_20250101_dashview_abroadn2k_10_2024",
             "dash:rivm_20260731_dashview_abroadn2k_10_2025"]
    if kies_abroadlaag(namen, 10) != "dash:rivm_20260731_dashview_abroadn2k_10_2025":
        fouten.append("kies_abroadlaag pakt niet de nieuwste gedateerde laag")
    # Gebied 100 heeft alleen de kale vorm; die moet dan gekozen worden, en
    # id 10 mag niet meeliften op id 100 (of andersom).
    if kies_abroadlaag(namen, 100) != "dash:abroad_n2k_id_100":
        fouten.append("kies_abroadlaag valt niet terug op de kale vorm")
    if kies_abroadlaag(namen, 1) is not None:
        fouten.append("kies_abroadlaag verzint een laag voor een onbekend gebied")

    rijen = [
        {"properties": {"land": "België", "avg_agri": 1.0, "avg_indu": 0.5,
                        "avg_road": 0.25, "avg_othe": 0.25, "avg_deposition_all": 2.0}},
        {"properties": {"land": "België", "avg_agri": 1.0, "avg_indu": 0.0,
                        "avg_road": 0.0, "avg_othe": 0.0, "avg_deposition_all": 1.0}},
        {"properties": {"land": "Duitsland", "avg_agri": 2.0, "avg_indu": 0.0,
                        "avg_road": 0.0, "avg_othe": 0.0, "avg_deposition_all": 2.0}},
    ]
    b = buitenland_van(rijen)
    if b["totaal"] != 5.0:
        fouten.append(f"totaal {b['totaal']} != 5.0")
    if b["per_land"] != {"België": 3.0, "Duitsland": 2.0}:
        fouten.append(f"per_land klopt niet: {b['per_land']}")
    if b["per_sector"] != {"Landbouw": 4.0, "Industrie": 0.5, "Wegverkeer": 0.25, "Overig": 0.25}:
        fouten.append(f"per_sector klopt niet: {b['per_sector']}")
    if b["gemeld_totaal"] != 5.0:
        fouten.append("gemeld totaal wordt niet meegenomen")
    if buitenland_van([]) is not None:
        fouten.append("lege invoer levert geen None")

    dep = {"gebieden": [{"id": "x", "naam": "Testgebied", "kdw": 1400,
                         "depositie": [{"jaar": 2023, "waarde": 1500, "versie": "M25"}]}]}
    voor = json.dumps(dep["gebieden"][0]["depositie"], sort_keys=True)
    uit, geraakt, ongebruikt = voeg_toe(dep, {
        "Testgebied": {"bevoegd_gezag": "Provincie Utrecht", "buitenland": {"totaal": 5.0}},
        "Bestaat Niet": {"bevoegd_gezag": "X"}})
    if json.dumps(uit["gebieden"][0]["depositie"], sort_keys=True) != voor:
        fouten.append("voeg_toe raakte de depositiereeks aan")
    if uit["gebieden"][0]["kdw"] != 1400:
        fouten.append("voeg_toe raakte een ander veld aan")
    if uit["gebieden"][0].get("bevoegd_gezag") != "Provincie Utrecht":
        fouten.append("voeg_toe schreef het bevoegd gezag niet weg")
    if geraakt != 1 or ongebruikt != ["Bestaat Niet"]:
        fouten.append(f"voeg_toe telt verkeerd: {geraakt}, {ongebruikt}")

    if afrondbaar(0.4444) != 0.44 or afrondbaar(0.004) != 0.0:
        fouten.append("afronding klopt niet")

    for f in fouten:
        print("  FOUT:", f)
    print("Zelftest herkomst:", "geslaagd" if not fouten else f"{len(fouten)} fout(en)")
    return 1 if fouten else 0


# ── Verkenning ────────────────────────────────────────────────────────────

def verken(offline: bool) -> None:
    print("Verkenning van de RIVM-dashboardlagen.\n")
    beschikbaar = set()
    try:
        beschikbaar = set(lagen_van(WFS_RIVM, offline))
        print(f"{WFS_RIVM}: {len(beschikbaar)} lagen\n")
    except Exception as exc:
        print(f"GetCapabilities mislukte: {exc}\n")
    for laag in VERKEN_LAGEN:
        if beschikbaar and laag not in beschikbaar:
            print(f"== {laag}\n   (bestaat niet op deze dienst)")
            continue
        print(f"== {laag}")
        try:
            fs = features(WFS_RIVM, laag, f"verken-{laag.replace(':', '_')}", offline, count=1)
            if not fs:
                print("   (laag bestaat, maar levert geen features)")
                continue
            for k, v in fs[0].get("properties", {}).items():
                print(f"   {k:<44} {json.dumps(v, ensure_ascii=False)[:56]}")
        except Exception as exc:
            print(f"   FOUT: {type(exc).__name__}: {exc}")


# ── Hoofdprogramma ────────────────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--verken", action="store_true", help="bekijk de kandidaatlagen en stop")
    ap.add_argument("--zelftest", action="store_true", help="toets de rekenkern en stop")
    ap.add_argument("--offline", action="store_true", help="draai op de fixtures (fictieve cijfers)")
    ap.add_argument("--ververs", action="store_true", help="negeer de schijfcache")
    ap.add_argument("--peiljaar", default=None, help="peiljaar van de buitenlandse bijdrage")
    ap.add_argument("--gemeente", action="append", default=[],
                    help="alleen de gebieden in de omgeving van deze dashboardgemeente die nog "
                         "geen herkomst hebben (slug, herhaalbaar); de rest blijft ongemoeid")
    args = ap.parse_args()

    global NEGEER_CACHE
    NEGEER_CACHE = args.ververs

    if args.zelftest:
        return zelftest()
    if args.verken:
        verken(args.offline)
        return 0

    if not DEPOSITIE.exists():
        raise SystemExit(
            f"{DEPOSITIE} bestaat nog niet. Draai eerst de depositiepijplijn:\n"
            "  python3 scripts/fetch_stikstof_aerius.py --jaar 2023 --versie M25"
        )
    depositie = json.loads(DEPOSITIE.read_text(encoding="utf-8"))
    eigen = [g["naam"] for g in depositie.get("gebieden", [])]
    if args.gemeente:
        # Een nieuwe gemeente mag de herkomst van gebieden die al gevuld zijn
        # niet stilletjes vernieuwen: dan veranderen andermans cijfers mee.
        eigen = [g["naam"] for g in depositie.get("gebieden", [])
                 if set(args.gemeente) & set(g.get("omgeving") or [])
                 and "bevoegd_gezag" not in g and "buitenland" not in g]
        print(f"Alleen nog niet gevulde gebieden rond {', '.join(args.gemeente)}: {', '.join(eigen) or 'geen'}")
        if not eigen:
            return 0
    if not eigen:
        raise SystemExit("Geen gebieden in depositie.json.")
    print(f"{len(eigen)} gebieden in depositie.json")

    # 1. Het gebiedsregister: id, bevoegd gezag, en of er gevoelige natuur ligt.
    gebiedsrijen = features(WFS_RIVM, LAAG_GEBIEDEN, "n2k-areas", args.offline)
    register = {}
    for f in gebiedsrijen:
        p = f.get("properties", f)
        naam = veld(p, VELD_GEBIED_NAAM)
        gid = veld(p, VELD_GEBIED_ID)
        if naam is None or gid is None:
            continue
        register[str(naam).lower()] = {
            "id": int(gid),
            "gezag": veld(p, VELD_GEZAG),
            "gevoelig": str(veld(p, VELD_GEVOELIG, "")).lower() in ("yes", "ja", "true"),
        }
    print(f"{len(register)} gebieden in het register")

    namen_lagen = [] if args.offline else lagen_van(WFS_RIVM, False)
    peiljaar = args.peiljaar or datetime.now(timezone.utc).strftime("%Y")

    per_gebied: dict[str, dict] = {}
    zonder_laag, afwijkend = [], []
    for naam in eigen:
        info = register.get(naam.lower())
        if info is None:
            continue
        gegevens: dict = {}
        if info["gezag"]:
            gegevens["bevoegd_gezag"] = info["gezag"]

        laag = ("dash:abroad_fixture" if args.offline
                else kies_abroadlaag(namen_lagen, info["id"]))
        if laag:
            try:
                rijen = features(WFS_RIVM, laag,
                                 f"abroad-{info['id']}" if not args.offline else "abroad_fixture",
                                 args.offline)
            except Exception as exc:
                print(f"  {naam}: buitenlandlaag mislukte ({exc})")
                rijen = []
            samengevat = buitenland_van(rijen)
            if samengevat:
                verschil = abs(samengevat["totaal"] - samengevat["gemeld_totaal"])
                if samengevat["gemeld_totaal"] and verschil / samengevat["gemeld_totaal"] > 0.02:
                    afwijkend.append(f"{naam}: sectoren tellen op tot "
                                     f"{samengevat['totaal']:.2f}, bron meldt "
                                     f"{samengevat['gemeld_totaal']:.2f}")
                gegevens["buitenland"] = {
                    "totaal": afrondbaar(samengevat["totaal"]),
                    "per_land": {k: afrondbaar(v) for k, v in
                                 sorted(samengevat["per_land"].items(), key=lambda kv: -kv[1])},
                    "per_sector": {k: afrondbaar(v) for k, v in
                                   sorted(samengevat["per_sector"].items(), key=lambda kv: -kv[1])},
                    "duiding": {
                        "wat": ("De bijdrage van buitenlandse bronnen aan de stikstofdepositie op "
                                "dit gebied, uitgesplitst naar bronland en sector."),
                        "hoe": ("Berekend door het RIVM en hier opgeteld over alle buitenlandse "
                                "broncellen. Elke broncel levert een gemiddelde bijdrage over de "
                                "receptoren van dit gebied; die bijdragen tellen op. Gemodelleerd, "
                                "geen meting."),
                        "peildatum": peiljaar,
                        "bron": "clo_depositie",
                        "eenheid": "mol N/ha/jaar",
                        "let_op": ("Dit is uitsluitend het buitenlandse deel. De binnenlandse "
                                   "bijdrage is niet per sector beschikbaar in deze bron, en het "
                                   "verschil met de totale depositie is hier niet uitgerekend: die "
                                   "twee cijfers komen uit verschillende aggregaties."),
                    },
                }
        else:
            zonder_laag.append(naam)
        if gegevens:
            per_gebied[naam] = gegevens

    if not per_gebied:
        raise SystemExit(
            "Geen enkel gebied kon aan het register worden gekoppeld.\n"
            "Draai --verken en controleer de gebiedsnamen; een leeg resultaat "
            "wegschrijven zou de pagina stilletjes leegmaken."
        )

    depositie, geraakt, ongebruikt = voeg_toe(depositie, per_gebied)
    depositie["metadata"]["buitenland_bron"] = (
        "FICTIEVE TESTDATA" if args.offline else f"RIVM stikstofdashboard via {WFS_RIVM}")
    if depositie["metadata"].get("buitenland_peiljaar") not in (None, peiljaar) and args.gemeente:
        print(f"Let op: de nieuwe gebieden hebben peiljaar {peiljaar}, de rest "
              f"{depositie['metadata']['buitenland_peiljaar']}; metadata blijft op het oude.")
    else:
        depositie["metadata"]["buitenland_peiljaar"] = peiljaar
    DEPOSITIE.write_text(json.dumps(depositie, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")

    print(f"Bijgewerkt: {DEPOSITIE} ({geraakt} gebieden)")
    if zonder_laag:
        print(f"Geen buitenlandlaag voor: {', '.join(zonder_laag)}")
    if afwijkend:
        print("Let op, de sectoren tellen niet op tot het gemelde totaal:")
        for a in afwijkend:
            print(f"  - {a}")
    if ongebruikt:
        print(f"Namen die niet in depositie.json voorkomen: {', '.join(ongebruikt[:10])}")
    print("Draai hierna: node scripts/valideer_stikstof.mjs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
