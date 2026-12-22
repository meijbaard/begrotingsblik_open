#!/usr/bin/env python3
"""
ETL: dash:nitro → zichtjaren en ruimte tot de KDW

Twee dingen uit één laag:

  1. ZICHTJAREN in data/stikstof/depositie.json — de doorgerekende jaren
     (2030, 2035, …) naast de gerealiseerde reeks, als prognosepunten.
  2. RUIMTE TOT DE KDW in data/stikstof/ontwikkelruimte.json — op welk deel
     van het areaal de depositie nog ónder de kritische depositiewaarde ligt,
     en hoeveel marge daar is.

    python3 scripts/fetch_stikstof_zichtjaren.py --verken
    python3 scripts/fetch_stikstof_zichtjaren.py --scenario 22
    python3 scripts/fetch_stikstof_zichtjaren.py --offline

SCENARIO'S NOOIT DOOR ELKAAR
    Elke rij draagt een `scenario_id`. Twee scenario's zijn twee verschillende
    aannames over beleid, en hun uitkomsten voor hetzelfde jaar door elkaar
    middelen levert een getal op dat bij geen enkel scenario hoort. Vindt dit
    script meer dan één scenario, dan stopt het en vraagt om --scenario. Dat
    is dezelfde regel als bij de AERIUS-monitorversies: liever niets dan een
    gemengd getal.

WAAROM DE ZICHTJAREN EEN EIGEN LIJN KRIJGEN
    De gerealiseerde reeks komt uit AERIUS Monitor, de zichtjaren uit het
    RIVM-dashboard. Andere aggregatie, ander product. Ze krijgen daarom een
    eigen `versie` ("dashboard-s<scenario>"), waardoor reeksSegmenten() ze
    als aparte lijn tekent in plaats van er één doorgetrokken verhaal van te
    maken. Een sprong tussen die twee is een productverschil, geen
    ontwikkeling.

RUIMTE TOT DE KDW IS GEEN VERGUNBARE RUIMTE
    `distance_to_kdw` is negatief waar de depositie onder de KDW ligt; dat is
    ecologische marge. Het is NIET de stikstofruimte uit AERIUS Register, en
    al helemaal geen toestemming: voor een vergunning geldt daarnaast de
    ecologische toets en het additionaliteitsvereiste. De pagina zegt dat er
    met zoveel woorden bij.

TWEE KDW'S IN EEN LAAG — EN DE STRENGSTE LEIDT
    `kdw_class` is geen ja/nee maar een bandenschaal van de overschrijding in
    mol: "Geen overschrijding", "0 - 250", "250 - 500", "500 - 750",
    "750 - 1000", "Meer dan 1000", met `kdw_class_id` als volgorde.

    Die schaal en `distance_to_kdw` rekenen tegen VERSCHILLENDE KDW'S. Dat is
    met --kdwcontrole nagerekend op de hele dataset en niet aangenomen:

      * `distance_to_kdw` = depositie - KDW, met één KDW per receptor. Die is
        per receptor constant over jaren en scenario's heen — Geuldal-receptor
        300731 levert in 2023 en in 2030 exact dezelfde 1398,8.
      * De band eist een LAGERE KDW. Bij diezelfde receptor moet die tussen
        1088 en 1211 liggen: minstens 188 mol strenger.
      * Daardoor staan er rijen met een negatieve afstand (dus "onder de KDW")
        én een band die een overschrijding aangeeft. Landelijk gaat dat om
        ruim 7% van het areaal.

    De ruimere KDW past bij één habitattype, de strengere bij het gevoeligste
    dat er voorkomt. Onder de Wnb telt dat gevoeligste type, en de
    AERIUS-pijplijn in dit project past diezelfde regel al toe ("de laagste
    KDW wint"). Daarom leidt de classificatie: `aandeel_geen_overschrijding`
    komt uit `kdw_class` en niet uit `distance_to_kdw`. Dat is tegelijk de
    voorzichtige kant — bij "kunnen we bouwen" is de marge overschatten de
    schadelijke fout.

    De afleiding uit `distance_to_kdw` gaat niet verloren maar staat onder
    `controle`, zodat het verschil in het bestand vastligt. De mediane marge
    komt er nog steeds uit, en de pagina zegt erbij dat die tegen de ruimere
    KDW is gerekend.

Alleen de standaardbibliotheek.
"""
import argparse
import hashlib
import json
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).parent.parent
UIT = WORTEL / "data" / "stikstof"
DEPOSITIE = UIT / "depositie.json"
RUIMTE = UIT / "ontwikkelruimte.json"
CACHE = WORTEL / "scripts" / ".cache" / "stikstof"
FIXTURES = WORTEL / "scripts" / "fixtures" / "stikstof"

WFS_RIVM = "https://data.rivm.nl/geo/wfs"
LAAG = "dash:nitro"

VELD_GEBIED = ("natura2000_area_name", "natura2000_name", "gebied")
VELD_JAAR = ("year", "jaar")
VELD_SCENARIO = ("scenario_id", "scenario")
VELD_DEPOSITIE = ("deposition", "depositie")
VELD_MARGE = ("distance_to_kdw", "afstand_tot_kdw")
VELD_KLASSE = ("kdw_class", "kdw_klasse")
VELD_OPPERVLAK = ("cartographic_surface", "surface", "oppervlakte")

NEGEER_CACHE = False

# Waaraan een klasse te herkennen is als "hier wordt de KDW niet overschreden".
# De bron schrijft "Geen overschrijding"; op de kleine letters vergelijken
# zodat een andere schrijfwijze niet stil buiten de telling valt.
GEEN_OVERSCHRIJDING = "geen overschrijding"

VELD_KLASSE_ID = ("kdw_class_id", "kdw_klasse_id")
VELD_RECEPTOR = ("receptor_id", "receptorid")


def haal(url: str, params: dict, naam: str, offline: bool, pogingen: int = 3) -> bytes:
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
            with urllib.request.urlopen(volledig, timeout=600) as r:
                data = r.read()
            pad.write_bytes(data)
            return data
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or poging == pogingen:
                raise
            print(f"  [{exc.code}] tijdelijk niet bereikbaar, poging {poging}/{pogingen}")
            time.sleep(2 ** poging)
        except urllib.error.URLError:
            if poging == pogingen:
                raise
            time.sleep(2 ** poging)
    raise SystemExit(f"{url} bleef onbereikbaar")


def features(laag: str, naam: str, offline: bool, count=None) -> list[dict]:
    params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature",
              "typeNames": laag, "outputFormat": "application/json"}
    if count:
        params["count"] = str(count)
    return json.loads(haal(WFS_RIVM, params, naam, offline)).get("features", [])


def veld(props: dict, kandidaten, standaard=None):
    laag = {k.lower(): v for k, v in props.items()}
    for k in kandidaten:
        if k.lower() in laag and laag[k.lower()] is not None:
            return laag[k.lower()]
    return standaard


# ── Rekenkern ─────────────────────────────────────────────────────────────

def scenarios_in(rijen: list[dict]) -> dict[int, set]:
    """Welke scenario's zitten er in, en over welke jaren? Zodat een gemengde
    dataset niet stilzwijgend gemiddeld wordt."""
    uit: dict[int, set] = {}
    for f in rijen:
        p = f.get("properties", f)
        s, j = veld(p, VELD_SCENARIO), veld(p, VELD_JAAR)
        if s is None or j is None:
            continue
        uit.setdefault(int(s), set()).add(int(j))
    return uit


def vat_samen(rijen: list[dict], scenario: int | None) -> dict:
    """Per (gebied, jaar): gewogen gemiddelde depositie, aandeel areaal onder
    de KDW, mediane marge waar die er is, en de verdeling over de KDW-klassen.

    Weegt op `cartographic_surface`: een receptor met een groot oppervlak
    telt zwaarder dan een snipper. Ontbreekt het oppervlak, dan telt de rij
    met gewicht 1 mee — dan is het een gewoon gemiddelde, en dat staat in de
    duiding. Pure functie, zie --zelftest.
    """
    emmer: dict[tuple, dict] = {}
    for f in rijen:
        p = f.get("properties", f)
        s = veld(p, VELD_SCENARIO)
        if scenario is not None and s is not None and int(s) != scenario:
            continue
        naam, jaar = veld(p, VELD_GEBIED), veld(p, VELD_JAAR)
        dep = veld(p, VELD_DEPOSITIE)
        if naam is None or jaar is None or dep is None:
            continue
        opp = veld(p, VELD_OPPERVLAK)
        gewicht = float(opp) if isinstance(opp, (int, float)) and opp > 0 else 1.0
        e = emmer.setdefault((str(naam), int(jaar)), {
            "gewicht": 0.0, "dep_gewogen": 0.0, "onder": 0.0,
            "marges": [], "klassen": {}, "rang": {}, "rijen": 0, "gewogen": True,
        })
        if not (isinstance(opp, (int, float)) and opp > 0):
            e["gewogen"] = False
        e["gewicht"] += gewicht
        e["dep_gewogen"] += float(dep) * gewicht
        e["rijen"] += 1
        marge = veld(p, VELD_MARGE)
        if isinstance(marge, (int, float)):
            # Negatief = onder de KDW. De marge is dan het positieve verschil.
            if marge < 0:
                e["onder"] += gewicht
                e["marges"].append(-float(marge))
        klasse = veld(p, VELD_KLASSE)
        if klasse:
            # De volgorde uit de bron bewaren: kdw_class is een bandenschaal
            # ("Geen overschrijding" tot "Meer dan 1000") en die op omvang
            # sorteren maakt er een zak met labels van in plaats van een
            # schaal. `kdw_class_id` geeft de rangorde; ontbreekt hij, dan
            # leidt de ondergrens van de band.
            nr = veld(p, VELD_KLASSE_ID)
            if not isinstance(nr, (int, float)):
                grenzen = band(str(klasse))
                nr = grenzen[0] if grenzen else 0
            e["klassen"][str(klasse)] = e["klassen"].get(str(klasse), 0.0) + gewicht
            e["rang"][str(klasse)] = float(nr)

    uit = {}
    for (naam, jaar), e in emmer.items():
        if not e["gewicht"]:
            continue
        klassen = {k: round(v / e["gewicht"], 4) for k, v in
                   sorted(e["klassen"].items(), key=lambda kv: e["rang"].get(kv[0], 0))}
        # Het leidende cijfer komt uit de classificatie van de bron zelf.
        geen = round(sum(v for k, v in klassen.items() if GEEN_OVERSCHRIJDING in k.lower()), 4)
        # Wat er uit `distance_to_kdw` volgt gaat niet weg maar naar `controle`:
        # zolang de twee uiteenlopen is dat verschil zelf het feit dat bewaard
        # moet blijven — een pagina die alleen het gunstige cijfer laat zien
        # verliest de vraag die eronder ligt.
        uit_marge = round(e["onder"] / e["gewicht"], 4)
        uit[(naam, jaar)] = {
            "depositie": round(e["dep_gewogen"] / e["gewicht"]),
            "aandeel_geen_overschrijding": geen,
            "mediane_marge": round(statistics.median(e["marges"])) if e["marges"] else 0,
            "klassen": klassen,
            "receptoren": e["rijen"],
            "gewogen": e["gewogen"],
            "controle": {"aandeel_uit_marge": uit_marge,
                         "verschil": round(uit_marge - geen, 4)},
        }
    return uit


def band(label: str) -> tuple[float, float] | None:
    """De overschrijding die een klasselabel toestaat, in mol N/ha/jaar.

    De bron levert een bandenschaal: "Geen overschrijding", "0 - 250",
    "250 - 500", "500 - 750", "750 - 1000", "Meer dan 1000". Teruggegeven
    wordt (ondergrens, bovengrens); "geen overschrijding" is alles tot en met
    nul, "meer dan" heeft geen bovengrens.

    Pure functie, zie --zelftest.
    """
    tekst = str(label).strip().lower()
    if GEEN_OVERSCHRIJDING in tekst:
        return (float("-inf"), 0.0)
    getallen = []
    getal = ""
    for teken in tekst:
        if teken.isdigit():
            getal += teken
        elif getal:
            getallen.append(float(getal))
            getal = ""
    if getal:
        getallen.append(float(getal))
    if len(getallen) == 2:
        return (getallen[0], getallen[1])
    if len(getallen) == 1 and ("meer" in tekst or ">" in tekst):
        return (getallen[0], float("inf"))
    return None


def kdw_uit_band(depositie: float, grenzen: tuple[float, float]) -> tuple[float, float]:
    """Welke KDW moet de bron gebruikt hebben om deze band op te leveren?

    De band is de overschrijding, dus KDW = depositie - overschrijding. Een
    hogere overschrijding hoort bij een lagere KDW, vandaar dat de grenzen
    omklappen. Teruggegeven als [ondergrens, bovengrens).

    Pure functie, zie --zelftest.
    """
    lo, hi = grenzen
    return (depositie - hi, depositie - lo)


def kruistabel(rijen: list[dict], scenario: int | None) -> dict:
    """Kruist `kdw_class` met het teken van `distance_to_kdw`, op oppervlak.

    Dit is de toets die uitmaakt wat die twee velden nu eigenlijk zeggen.
    Vallen ze samen, dan hoort elke klasse "geen overschrijding" bij een
    negatieve afstand en niets anders. Zo niet, dan zit het verschil in de
    strijdige vakken, en de voorbeeldrijen daaruit lezen de definitie voor.

    Pure functie, zie --zelftest.
    """
    tabel: dict[tuple, dict] = {}
    for f in rijen:
        p = f.get("properties", f)
        s = veld(p, VELD_SCENARIO)
        if scenario is not None and s is not None and int(s) != scenario:
            continue
        klasse = str(veld(p, VELD_KLASSE) or "(leeg)")
        marge = veld(p, VELD_MARGE)
        if not isinstance(marge, (int, float)):
            teken = "ontbreekt"
        elif marge < 0:
            teken = "< 0 (onder de KDW)"
        elif marge > 0:
            teken = "> 0 (boven de KDW)"
        else:
            teken = "= 0 (precies op de KDW)"
        opp = veld(p, VELD_OPPERVLAK)
        gewicht = float(opp) if isinstance(opp, (int, float)) and opp > 0 else 1.0
        vak = tabel.setdefault((klasse, teken), {"rijen": 0, "gewicht": 0.0, "voorbeelden": []})
        vak["rijen"] += 1
        vak["gewicht"] += gewicht
        if len(vak["voorbeelden"]) < 2:
            vak["voorbeelden"].append(p)
    return tabel


def is_doorrekening(jaren, nu: int) -> bool:
    """Is dit scenario een doorrekening of historie?

    De bron zegt het niet met zoveel woorden — er is alleen een scenario_id.
    De regel hier: bevat een scenario ook maar één jaar dat nog moet komen,
    dan is het een doorrekening en zijn ál zijn punten een beleidsaanname,
    ook de jaren die inmiddels voorbij zijn. Ligt alles in het verleden, dan
    is het historie.

    Dat is een keuze en geen natuurwet, maar wel de juiste kant om op te
    vergissen: een doorrekening die per ongeluk voor een meting doorgaat is
    schadelijker dan andersom. In de praktijk scheidt hij scenario 20
    (2020, 2023 — historie) netjes van scenario 22 (2025–2040 — doorrekening).

    Pure functie, zie --zelftest.
    """
    return any(int(j) > nu for j in jaren)


def voeg_zichtjaren_toe(depositie: dict, samenvatting: dict, scenario: int,
                        prognose: bool) -> tuple[dict, int]:
    """Schrijft de dashboardjaren bij als eigen reeks.

    Ze krijgen `versie = dashboard-s<scenario>`, waardoor reeksSegmenten() ze
    als losse lijn tekent: de gerealiseerde reeks komt uit AERIUS Monitor en
    dit uit het RIVM-dashboard, en een sprong tussen twee producten is geen
    ontwikkeling. Elk scenario is zo per constructie zijn eigen lijn — mengen
    kán niet meer, in plaats van dat het script erop moet stoppen.

    Jaren die al in deze versie staan worden vervangen, niet verdubbeld.
    Pure functie, zie --zelftest.
    """
    versie = f"dashboard-s{scenario}"
    per_naam = {g["naam"].lower(): g for g in depositie.get("gebieden", [])}
    geraakt = 0
    for (naam, jaar), cijfers in sorted(samenvatting.items()):
        gebied = per_naam.get(naam.lower())
        if gebied is None:
            continue
        reeks = [p for p in gebied.get("depositie", [])
                 if not (p.get("versie") == versie and p.get("jaar") == jaar)]
        # Bij een doorrekening krijgen ÁLLE punten de prognosevlag, ook die
        # over een jaar dat al voorbij is: het blijven aannames onder een
        # scenario. Zonder die markering kaapt een doorgerekend 2025 de KPI
        # "Depositie" van de gerealiseerde AERIUS-waarde — een scenario dat
        # zich voordoet als meting. Historie krijgt hem juist niet, anders
        # zou 2020 ten onrechte als beleidsaanname wegvallen.
        punt = {"jaar": jaar, "waarde": cijfers["depositie"], "versie": versie}
        if prognose:
            punt["prognose"] = True
        reeks.append(punt)
        gebied["depositie"] = sorted(reeks, key=lambda p: (p["jaar"], p.get("versie", "")))
        geraakt += 1
    return depositie, geraakt


def zelftest() -> int:
    fouten = []
    rij = lambda **kw: {"properties": kw}

    rijen = [
        # Groot oppervlak, ruim onder de KDW.
        rij(natura2000_area_name="X", year=2030, scenario_id=22, deposition=900,
            distance_to_kdw=-600, kdw_class="Geen overschrijding", kdw_class_id=1,
            receptor_id=1, cartographic_surface=3000),
        # Klein oppervlak, boven de KDW. Mag het gemiddelde niet domineren.
        rij(natura2000_area_name="X", year=2030, scenario_id=22, deposition=2100,
            distance_to_kdw=600, kdw_class="250 - 500", kdw_class_id=3,
            receptor_id=2, cartographic_surface=1000),
        # Ander scenario: moet worden overgeslagen.
        rij(natura2000_area_name="X", year=2030, scenario_id=99, deposition=5000,
            distance_to_kdw=3000, kdw_class="Meer dan 1000", kdw_class_id=6,
            receptor_id=3, cartographic_surface=9000),
    ]
    s = vat_samen(rijen, 22)[("X", 2030)]
    # (900*3000 + 2100*1000) / 4000 = 1200
    if s["depositie"] != 1200:
        fouten.append(f"gewogen gemiddelde {s['depositie']} != 1200")
    if s["aandeel_geen_overschrijding"] != 0.75:
        fouten.append(f"aandeel zonder overschrijding {s['aandeel_geen_overschrijding']} != 0.75")
    if s["mediane_marge"] != 600:
        fouten.append(f"mediane marge {s['mediane_marge']} != 600")
    if s["klassen"] != {"Geen overschrijding": 0.75, "250 - 500": 0.25}:
        fouten.append(f"klassen kloppen niet: {s['klassen']}")
    # De bandenschaal moet op ernst staan en niet op omvang: anders leest een
    # oplopende reeks als een willekeurige zak labels.
    if list(s["klassen"]) != ["Geen overschrijding", "250 - 500"]:
        fouten.append(f"klassen staan niet op ernst: {list(s['klassen'])}")
    op_omvang = vat_samen([
        rij(natura2000_area_name="Z", year=2030, scenario_id=22, deposition=2100,
            distance_to_kdw=600, kdw_class="Meer dan 1000", kdw_class_id=6,
            receptor_id=9, cartographic_surface=9000),
        rij(natura2000_area_name="Z", year=2030, scenario_id=22, deposition=900,
            distance_to_kdw=-600, kdw_class="0 - 250", kdw_class_id=2,
            receptor_id=8, cartographic_surface=1000),
    ], 22)[("Z", 2030)]
    if list(op_omvang["klassen"]) != ["0 - 250", "Meer dan 1000"]:
        fouten.append(f"de grootste klasse dringt voor: {list(op_omvang['klassen'])}")
    if s["receptoren"] != 2:
        fouten.append("het andere scenario telde mee")
    # Lopen ze niet uiteen, dan hoort het verschil nul te zijn.
    if s["controle"] != {"aandeel_uit_marge": 0.75, "verschil": 0.0}:
        fouten.append(f"controle klopt niet bij gelijklopende velden: {s['controle']}")

    # Het echte geval: de bron zegt "overschrijding" terwijl de afstand
    # negatief is. Dan moet het bron-aandeel leidend zijn en het verschil
    # vastgelegd — niet stilzwijgend het gunstigste cijfer.
    strijdig = [
        rij(natura2000_area_name="Y", year=2030, scenario_id=22, deposition=900,
            distance_to_kdw=-600, kdw_class="0 - 250", kdw_class_id=2,
            receptor_id=4, cartographic_surface=3000),
        rij(natura2000_area_name="Y", year=2030, scenario_id=22, deposition=2100,
            distance_to_kdw=600, kdw_class="0 - 250", kdw_class_id=2,
            receptor_id=5, cartographic_surface=1000),
    ]
    t = vat_samen(strijdig, 22)[("Y", 2030)]
    if t["aandeel_geen_overschrijding"] != 0.0:
        fouten.append(f"de afleiding kaapt het bron-aandeel: {t['aandeel_geen_overschrijding']}")
    if t["controle"] != {"aandeel_uit_marge": 0.75, "verschil": 0.75}:
        fouten.append(f"het verschil is niet vastgelegd: {t['controle']}")
    # De mediane marge blijft uit distance_to_kdw komen; die staat als
    # afgeleid op de pagina en mag niet meeschuiven met de klasse.
    if t["mediane_marge"] != 600:
        fouten.append(f"mediane marge veranderde mee met de klasse: {t['mediane_marge']}")

    # De kruistabel moet het strijdige vak aanwijzen.
    kt = kruistabel(strijdig, 22)
    if set(kt) != {("0 - 250", "< 0 (onder de KDW)"),
                   ("0 - 250", "> 0 (boven de KDW)")}:
        fouten.append(f"kruistabel maakt de verkeerde vakken: {sorted(kt)}")
    elif kt[("0 - 250", "< 0 (onder de KDW)")]["gewicht"] != 3000:
        fouten.append("kruistabel weegt niet op oppervlak")

    # De bandenschaal en het KDW-venster dat eruit volgt.
    if band("Geen overschrijding") != (float("-inf"), 0.0):
        fouten.append("de klasse zonder overschrijding wordt niet herkend")
    if band("250 - 500") != (250.0, 500.0) or band("0 - 250") != (0.0, 250.0):
        fouten.append("een band met twee grenzen wordt niet herkend")
    if band("Meer dan 1000") != (1000.0, float("inf")):
        fouten.append("de bovenste band wordt niet herkend")
    if band("iets anders") is not None:
        fouten.append("band() verzint grenzen")
    # Een overschrijding van 250 tot 500 bij depositie 1500 kan alleen bij een
    # KDW tussen 1000 en 1250.
    if kdw_uit_band(1500.0, (250.0, 500.0)) != (1000.0, 1250.0):
        fouten.append("het KDW-venster uit een band klopt niet")

    # De toets die de twee velden uit elkaar houdt: dezelfde receptor in twee
    # jaren, met een vaste ruime KDW van 1400 en een strengere van 1100.
    twee_kdw = [
        rij(natura2000_area_name="Q", year=2025, scenario_id=22, receptor_id=77,
            deposition=1300, distance_to_kdw=-100, kdw_class="0 - 250", kdw_class_id=2),
        rij(natura2000_area_name="Q", year=2030, scenario_id=22, receptor_id=77,
            deposition=1200, distance_to_kdw=-200, kdw_class="0 - 250", kdw_class_id=2),
    ]
    r = kdw_per_receptor(twee_kdw)[77]
    if r["afstand_kdw"] != {1400.0}:
        fouten.append(f"de KDW achter distance_to_kdw is niet constant: {r['afstand_kdw']}")
    # Vensters [1050,1300) en [950,1200) snijden op [1050,1200).
    if (r["onder"], r["boven"]) != (1050.0, 1200.0):
        fouten.append(f"de vensters uit de banden snijden niet: {r['onder']}-{r['boven']}")
    if r["boven"] >= max(r["afstand_kdw"]):
        fouten.append("de klasse eist geen strengere KDW terwijl dat wel zo is")
    if kruistabel(rijen, 22).get(("Geen overschrijding", "= 0 (precies op de KDW)")):
        fouten.append("kruistabel verzint een vak")

    sc = scenarios_in(rijen)
    if sc != {22: {2030}, 99: {2030}}:
        fouten.append(f"scenarios_in klopt niet: {sc}")

    # Historie tegenover doorrekening: de regel die 2020/2023 uit scenario 20
    # scheidt van 2025-2040 uit scenario 22.
    if is_doorrekening([2020, 2023], 2026):
        fouten.append("een scenario met alleen verleden jaren geldt als doorrekening")
    if not is_doorrekening([2025, 2030, 2035], 2026):
        fouten.append("een scenario met een toekomstig jaar geldt niet als doorrekening")
    if not is_doorrekening([2040], 2026) or is_doorrekening([], 2026):
        fouten.append("randgevallen van is_doorrekening kloppen niet")

    # Historie krijgt géén prognosevlag; anders valt 2020 ten onrechte weg
    # als beleidsaanname.
    hist, _ = voeg_zichtjaren_toe(
        {"gebieden": [{"naam": "X", "depositie": []}]},
        {("X", 2020): {"depositie": 1700}, ("X", 2023): {"depositie": 1600}}, 20, False)
    if any(p.get("prognose") for p in hist["gebieden"][0]["depositie"]):
        fouten.append("historie kreeg ten onrechte een prognosevlag")
    if {p["versie"] for p in hist["gebieden"][0]["depositie"]} != {"dashboard-s20"}:
        fouten.append("historie kreeg de verkeerde versie")

    # Zichtjaren als eigen reeks, zonder de bestaande te raken.
    dep = {"gebieden": [{"id": "x", "naam": "X", "kdw": 1400,
                         "depositie": [{"jaar": 2023, "waarde": 1500, "versie": "M25"}]}]}
    uit, geraakt = voeg_zichtjaren_toe(dep, {("X", 2030): {"depositie": 1200}}, 22, True)
    reeks = uit["gebieden"][0]["depositie"]
    if len(reeks) != 2 or geraakt != 1:
        fouten.append(f"zichtjaar niet toegevoegd: {reeks}")
    m25 = [p for p in reeks if p["versie"] == "M25"]
    if m25 != [{"jaar": 2023, "waarde": 1500, "versie": "M25"}]:
        fouten.append("de bestaande reeks is aangetast")
    zicht = [p for p in reeks if p["versie"] == "dashboard-s22"][0]
    if not zicht.get("prognose"):
        fouten.append("een zichtjaar is niet als prognose gemarkeerd")
    # Binnen een doorrekenscenario blijft ook een jaar dat al voorbij is een
    # aanname; zonder die markering kaapt het de KPI van de gemeten waarde.
    verleden, _ = voeg_zichtjaren_toe(
        {"gebieden": [{"naam": "X", "depositie": []}]}, {("X", 2025): {"depositie": 1}}, 22, True)
    if not verleden["gebieden"][0]["depositie"][0].get("prognose"):
        fouten.append("een doorgerekend verleden jaar is niet als prognose gemarkeerd")
    # Nog een keer draaien mag niet verdubbelen.
    uit, _ = voeg_zichtjaren_toe(uit, {("X", 2030): {"depositie": 1150}}, 22, True)
    zichtjaren = [p for p in uit["gebieden"][0]["depositie"] if p["versie"] == "dashboard-s22"]
    if len(zichtjaren) != 1 or zichtjaren[0]["waarde"] != 1150:
        fouten.append(f"herhaalde run verdubbelt of vervangt niet: {zichtjaren}")

    for f in fouten:
        print("  FOUT:", f)
    print("Zelftest zichtjaren:", "geslaagd" if not fouten else f"{len(fouten)} fout(en)")
    return 1 if fouten else 0


def kdw_per_receptor(rijen: list[dict]) -> dict:
    """Vergelijkt de KDW achter `distance_to_kdw` met die achter `kdw_class`.

    Twee dingen per receptor. Ten eerste `depositie - distance_to_kdw`: als
    dat over jaren en scenario's heen dezelfde waarde geeft, dan rekent dat
    veld tegen één vaste KDW per receptor. Ten tweede de doorsnede van de
    KDW-vensters die de klassebanden eisen. Ligt die doorsnede stelselmatig
    LAGER, dan gebruiken de twee velden aantoonbaar verschillende KDW's — en
    is de classificatie de strengste van de twee.

    Pure functie, zie --zelftest.
    """
    per: dict = {}
    for f in rijen:
        p = f.get("properties", f)
        rid = veld(p, VELD_RECEPTOR)
        dep, dist = veld(p, VELD_DEPOSITIE), veld(p, VELD_MARGE)
        if rid is None or not isinstance(dep, (int, float)) or not isinstance(dist, (int, float)):
            continue
        e = per.setdefault(rid, {"afstand_kdw": set(), "onder": float("-inf"),
                                 "boven": float("inf"), "rijen": 0})
        e["rijen"] += 1
        e["afstand_kdw"].add(round(float(dep) - float(dist), 1))
        grenzen = band(veld(p, VELD_KLASSE) or "")
        if grenzen:
            lo, hi = kdw_uit_band(float(dep), grenzen)
            e["onder"] = max(e["onder"], lo)
            e["boven"] = min(e["boven"], hi)
    return per


def toon_kdwcontrole(rijen: list[dict], scenarios, gevonden: dict) -> int:
    """De kruistabel die uitmaakt wat `kdw_class` en `distance_to_kdw` zeggen.

    Vallen ze samen, dan staat alles op de diagonaal: klasse "geen
    overschrijding" bij een negatieve afstand, elke andere klasse bij een
    positieve. Elk vak daarbuiten is het verschil, en de voorbeeldrijen erbij
    lezen de definitie voor — daar staat bijvoorbeeld aan af te lezen of er
    meer dan één rij per receptor is, wat de one-out-all-out-verklaring meteen
    zou bevestigen.
    """
    keuze = sorted(set(scenarios)) if scenarios else sorted(gevonden)
    for scenario in keuze:
        tabel = kruistabel(rijen, scenario)
        totaal = sum(v["gewicht"] for v in tabel.values()) or 1.0
        print(f"\n== scenario {scenario}: kdw_class tegenover het teken van distance_to_kdw")
        print(f"{'klasse':<28} {'teken':<26} {'aandeel':>8} {'rijen':>8}")
        for (klasse, teken), v in sorted(tabel.items(), key=lambda kv: -kv[1]["gewicht"]):
            print(f"{klasse[:27]:<28} {teken:<26} {v['gewicht'] / totaal:>7.1%} {v['rijen']:>8}")

        # De vakken die er niet zouden moeten zijn als de twee velden
        # hetzelfde zeggen.
        strijdig = [(k, t, v) for (k, t), v in tabel.items()
                    if (GEEN_OVERSCHRIJDING in k.lower()) != t.startswith("< 0")
                    and t != "ontbreekt"]
        if not strijdig:
            print("  Geen strijdige vakken: de twee velden zeggen hetzelfde.")
            continue
        deel = sum(v["gewicht"] for _, _, v in strijdig) / totaal
        print(f"\n  {len(strijdig)} strijdig(e) vak(ken), samen {deel:.1%} van het areaal.")
        for klasse, teken, v in sorted(strijdig, key=lambda x: -x[2]["gewicht"])[:2]:
            print(f"\n  -- '{klasse}' met {teken} ({v['rijen']} rijen). Voorbeeldrijen:")
            for props in v["voorbeelden"]:
                for sleutel, waarde in sorted(props.items()):
                    print(f"       {sleutel}: {waarde}")
                print("       ·")

    # De toets die het uitmaakt: rekenen de twee velden tegen dezelfde KDW?
    print("\n== Welke KDW zit er achter elk van de twee velden?")
    per = kdw_per_receptor(rijen)
    if not per:
        print("  Geen receptor-id in de laag; deze toets kan niet.")
        return 0
    vast = [e for e in per.values() if len(e["afstand_kdw"]) == 1]
    print(f"  {len(per)} receptoren. Bij {len(vast)} daarvan geeft "
          "depositie - distance_to_kdw\n  over álle jaren en scenario's dezelfde waarde: "
          "dat veld rekent tegen één\n  vaste KDW per receptor.")

    beoordeeld = [e for e in per.values() if e["boven"] < float("inf") and len(e["afstand_kdw"]) == 1]
    leeg = [e for e in beoordeeld if e["onder"] >= e["boven"]]
    bruikbaar = [e for e in beoordeeld if e["onder"] < e["boven"]]
    if not bruikbaar:
        print("  Geen receptor levert een bruikbaar KDW-venster uit de klassebanden.")
        return 0
    # Hoeveel strenger is de KDW die de klasse eist? De bovengrens van het
    # venster is de mildste KDW die de band nog toelaat, dus dit is de
    # ondergrens van het verschil.
    verschillen = sorted(max(e["afstand_kdw"]) - e["boven"] for e in bruikbaar)
    mediaan = statistics.median(verschillen)
    strenger = sum(1 for v in verschillen if v > 1)
    print(f"  Bij {strenger} van de {len(bruikbaar)} receptoren eist de klassenband een "
          f"LAGERE KDW\n  dan distance_to_kdw gebruikt. Mediaan verschil: minstens "
          f"{mediaan:.0f} mol N/ha/jaar.")
    if leeg:
        print(f"  Bij {len(leeg)} receptoren spreken de banden elkaar tegen — daar klopt "
              "de\n  aanname van één vaste KDW achter de klasse niet.")
    if strenger > len(bruikbaar) / 2:
        print("\n  CONCLUSIE: de twee velden rekenen tegen verschillende KDW's. De "
              "classificatie\n  is de strengste — die past bij het gevoeligste habitattype, "
              "en dat is de\n  waarde die onder de Wnb telt. De pagina toont daarom het "
              "aandeel uit\n  kdw_class; de afleiding uit distance_to_kdw staat onder "
              "'controle'.")
    else:
        print("\n  CONCLUSIE: de banden wijzen niet op een strengere KDW. Zoek het "
              "verschil ergens\n  anders — en pas de uitleg op de pagina Ontwikkelruimte "
              "aan, want die zegt nu\n  dat het om twee KDW's gaat.")
    return 0


# ── Hoofdprogramma ────────────────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--verken", action="store_true", help="toon scenario's en jaren, en stop")
    ap.add_argument("--kdwcontrole", action="store_true",
                    help="kruis kdw_class met het teken van distance_to_kdw, en stop")
    ap.add_argument("--scenario", type=int, action="append", default=None,
                    help="beperk tot dit scenario (herhaalbaar); zonder deze vlag alle scenario's")
    ap.add_argument("--ruimtescenario", type=int, default=None,
                    help="welk scenario de ruimte tot de KDW levert (standaard: het doorrekenscenario)")
    ap.add_argument("--zelftest", action="store_true", help="toets de rekenkern en stop")
    ap.add_argument("--offline", action="store_true", help="draai op de fixture (fictieve cijfers)")
    ap.add_argument("--ververs", action="store_true", help="negeer de schijfcache")
    args = ap.parse_args()

    global NEGEER_CACHE
    NEGEER_CACHE = args.ververs

    if args.zelftest:
        return zelftest()

    rijen = features(LAAG, "nitro", args.offline)
    print(f"{len(rijen)} rijen uit {LAAG}")
    gevonden = scenarios_in(rijen)
    if not gevonden:
        raise SystemExit("Geen scenario's of jaren herkend — draai --verken en "
                         "controleer de veldnamen bovenin dit script.")

    if args.verken:
        print("\nScenario's en de jaren die erin zitten:")
        for s, jaren in sorted(gevonden.items()):
            print(f"  scenario {s}: {', '.join(str(j) for j in sorted(jaren))}")
        print("\nKies er één met --scenario <nummer>.")
        return 0

    if args.kdwcontrole:
        return toon_kdwcontrole(rijen, args.scenario, gevonden)

    gekozen = sorted(set(args.scenario)) if args.scenario else sorted(gevonden)
    onbekend = [s for s in gekozen if s not in gevonden]
    if onbekend:
        raise SystemExit(f"Scenario('s) {onbekend} zitten niet in deze laag. Beschikbaar: "
                         + ", ".join(str(s) for s in sorted(gevonden)))

    if not DEPOSITIE.exists():
        raise SystemExit(f"{DEPOSITIE} bestaat nog niet. Draai eerst "
                         "scripts/fetch_stikstof_aerius.py.")
    depositie = json.loads(DEPOSITIE.read_text(encoding="utf-8"))
    eigen = {g["naam"].lower() for g in depositie.get("gebieden", [])}
    nu = datetime.now(timezone.utc).year

    # ── 1. Elk scenario als eigen reeks
    per_scenario = {}
    for scenario in gekozen:
        samenvatting = vat_samen(rijen, scenario)
        if not samenvatting:
            print(f"  scenario {scenario}: geen bruikbare rijen, overgeslagen")
            continue
        relevant = {k: v for k, v in samenvatting.items() if k[0].lower() in eigen}
        jaren = sorted({jaar for _, jaar in samenvatting})
        prognose = is_doorrekening(jaren, nu)
        depositie, geraakt = voeg_zichtjaren_toe(depositie, relevant, scenario, prognose)
        soort = "doorrekening" if prognose else "historie"
        print(f"  scenario {scenario} ({soort}): {geraakt} punten, jaren "
              f"{', '.join(str(j) for j in jaren)}")
        per_scenario[scenario] = {"samenvatting": samenvatting, "jaren": jaren,
                                  "prognose": prognose}

    if not per_scenario:
        raise SystemExit("Geen enkel scenario leverde bruikbare rijen op.")

    # Rekent het dashboard hetzelfde jaar door als AERIUS, dan is dat een
    # kruiscontrole. Twee producten met een andere aggregatie geven niet
    # hetzelfde getal; loopt het ver uiteen, dan wil je dat weten vóórdat
    # iemand de twee lijnen naast elkaar moet uitleggen.
    monitor = depositie.get("metadata", {}).get("monitorversie")
    for g in depositie.get("gebieden", []):
        aerius = {p["jaar"]: p["waarde"] for p in g.get("depositie", [])
                  if p.get("versie") == monitor}
        for scenario, info in per_scenario.items():
            for (naam, jaar), c in info["samenvatting"].items():
                if naam.lower() != g["naam"].lower() or jaar not in aerius:
                    continue
                ref = aerius[jaar]
                if ref and abs(c["depositie"] - ref) / ref > 0.05:
                    print(f"  kruiscontrole {g['naam']} {jaar}: AERIUS {ref}, "
                          f"dashboard-s{scenario} {c['depositie']} "
                          f"({(c['depositie'] - ref) / ref:+.0%})")

    depositie["metadata"]["zichtjaren_bron"] = (
        "FICTIEVE TESTDATA" if args.offline else f"RIVM stikstofdashboard ({LAAG})")
    depositie["metadata"]["zichtjaren_scenarios"] = [str(s) for s in sorted(per_scenario)]
    depositie["metadata"].pop("zichtjaren_scenario", None)
    DEPOSITIE.write_text(json.dumps(depositie, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    print(f"Bijgewerkt: {DEPOSITIE}")

    # ── 2. Ruimte tot de KDW: het doorrekenscenario, álle jaren
    doorrekeningen = [s for s, i in per_scenario.items() if i["prognose"]]
    scenario = args.ruimtescenario or (doorrekeningen[0] if doorrekeningen
                                       else sorted(per_scenario)[0])
    if scenario not in per_scenario:
        raise SystemExit(f"Scenario {scenario} is niet geladen; kies uit "
                         + ", ".join(str(s) for s in sorted(per_scenario)))
    info = per_scenario[scenario]
    if len(doorrekeningen) > 1 and not args.ruimtescenario:
        print(f"Let op: meer dan één doorrekenscenario ({doorrekeningen}); "
              f"{scenario} gebruikt voor de ruimte. Kies met --ruimtescenario.")

    # Alle jaren meenemen in plaats van alleen het verste: voor de vraag
    # "kunnen we bouwen" is juist de dichtstbijzijnde horizon relevant, en de
    # pagina laat je kiezen.
    # De omgeving reist mee, zodat de pagina Ontwikkelruimte een gemeente
    # alleen de gebieden in haar omgeving toont (zie fetch_stikstof_aerius.py).
    omgeving = {g["naam"].lower(): g["omgeving"] for g in depositie.get("gebieden", []) if g.get("omgeving")}
    jaren_uit = []
    for jaar in info["jaren"]:
        rijen_jaar = [{
            "gebied": naam, "jaar": jaar, "scenario": str(scenario),
            "aandeel_geen_overschrijding": c["aandeel_geen_overschrijding"],
            "mediane_marge": c["mediane_marge"],
            "klassen": c["klassen"],
            "receptoren": c["receptoren"],
            "controle": c["controle"],
            **({"omgeving": omgeving[naam.lower()]} if naam.lower() in omgeving else {}),
        } for (naam, j), c in sorted(info["samenvatting"].items())
            if j == jaar and naam.lower() in eigen]
        if rijen_jaar:
            jaren_uit.append({"jaar": jaar, "gebieden": rijen_jaar})

    # Hoe ver lopen de bron en de afleiding uiteen? Dat hoort in beeld vóórdat
    # de pagina opengaat, niet pas als iemand het cijfer in een stuk gebruikt.
    afwijkend = sorted(
        (g for j in jaren_uit for g in j["gebieden"] if abs(g["controle"]["verschil"]) > 0.02),
        key=lambda g: -abs(g["controle"]["verschil"]))
    if afwijkend:
        g = afwijkend[0]
        print(f"Let op: bij {len(afwijkend)} gebied-jaar-combinatie(s) wijkt de afleiding uit "
              "distance_to_kdw meer dan 2 procentpunt af van de classificatie van de bron.")
        print(f"  Grootste: {g['gebied']} {g['jaar']} — bron "
              f"{g['aandeel_geen_overschrijding']:.1%}, afleiding "
              f"{g['controle']['aandeel_uit_marge']:.1%}.")
        print("  De bron leidt; de afleiding staat onder 'controle'. Draai --kdwcontrole "
              "om te zien waar het verschil vandaan komt.")

    bestaand = json.loads(RUIMTE.read_text(encoding="utf-8")) if RUIMTE.exists() else {}
    uit = dict(bestaand)
    uit["metadata"] = {
        "gegenereerd_op": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "bron": ("FICTIEVE TESTDATA — niet voor bestuurlijk gebruik" if args.offline
                 else f"RIVM stikstofdashboard ({LAAG}), scenario {scenario}"),
        "toelichting": (f"Ruimte tot de kritische depositiewaarde, scenario {scenario}: op welk "
                        "deel van het areaal ligt de depositie eronder, en hoeveel marge is daar. "
                        "Per doorgerekend jaar; kies het jaar op de pagina."),
        "let_op": ("Dit is ecologische marge, geen vergunbare ruimte. Het is niet de "
                   "stikstofruimte uit AERIUS Register, en het zegt niets over wat er "
                   "vergund kan worden: daarvoor gelden de ecologische toets en het "
                   "additionaliteitsvereiste per aanvraag."),
    }
    uit["kdw_ruimte"] = {
        "scenario": str(scenario),
        "jaren": jaren_uit,
        "duiding": {
            "wat": ("Het deel van het stikstofgevoelige areaal dat het RIVM classificeert als "
                    "'geen overschrijding' van de kritische depositiewaarde, met de mediane "
                    "marge daar."),
            "hoe": (f"Berekend door het RIVM voor scenario {scenario}, hier per gebied en per "
                    "doorgerekend jaar samengevat, gewogen op het oppervlak van elke receptor. "
                    "Het aandeel komt uit de classificatie van de bron zelf (kdw_class); de "
                    "mediane marge is afgeleid uit distance_to_kdw."),
            "peildatum": ", ".join(str(j["jaar"]) for j in jaren_uit),
            "bron": "rivm_open",
            "eenheid": "aandeel (0–1) en mol N/ha/jaar",
            "let_op": ("Ecologische marge, geen vergunbare ruimte — en een doorgerekend "
                       "zichtjaar is een beleidsaanname, geen stand van zaken. Let daarnaast "
                       "op dat dezelfde bron twee antwoorden op deze vraag draagt: uit "
                       "distance_to_kdw volgt een stelselmatig gunstiger aandeel dan uit de "
                       "classificatie. Waarom is niet vastgesteld, dus staat hier het "
                       "voorzichtige cijfer; het andere staat per gebied onder 'controle'."),
        },
    }
    UIT.mkdir(parents=True, exist_ok=True)
    RUIMTE.write_text(json.dumps(uit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Geschreven: {RUIMTE} (scenario {scenario}, jaren "
          + ", ".join(str(j["jaar"]) for j in jaren_uit) + ")")
    print("Draai hierna: node scripts/valideer_stikstof.mjs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
