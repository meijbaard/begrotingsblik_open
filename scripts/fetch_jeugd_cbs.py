#!/usr/bin/env python3
"""
ETL: jeugdzorggebruik uit CBS-opendata → data/jeugd/*.json

Vier CBS-tabellen over jeugdzorg in natura, per gemeente en per halfjaar, plus
de indeling van gemeenten in jeugdzorgregio's:

  85099NED  Kerncijfers over jeugdzorg (jongeren en trajecten per vorm)
            → data/jeugd/gebruik.json
  85098NED  Indicatoren jeugdzorg in natura; gemeenten (percentages, met
            gemiddelden per grootteklasse van gemeenten)
            → data/jeugd/indicatoren.json
  85097NED  Jeugdhulptrajecten in natura; verwijzer, regio (gemeente)
            → data/jeugd/trajecten.json
  85094NED  Trajecten jeugdzorg in natura; regio (gemeente), op peildatum
            → data/jeugd/peildatum.json
  85755NED  Gebieden in Nederland 2024 (welke gemeente in welke jeugdzorgregio)
            → data/jeugd/regios.json

    python3 scripts/fetch_jeugd_cbs.py              # alles ophalen en schrijven
    python3 scripts/fetch_jeugd_cbs.py --toon       # idem, met een samenvatting
    python3 scripts/fetch_jeugd_cbs.py --zelftest   # toetst de verwerking op fixtures
    python3 scripts/fetch_jeugd_cbs.py --offline    # schrijft uit de fixtures
    python3 scripts/fetch_jeugd_cbs.py --bewaar-fixtures  # ververst de fixtures

WELKE GEBIEDEN
    Niet alle 342 gemeenten: de 32 gemeenten van de Iv3-laag
    (data/iv3/index.json), de jeugdzorgregio's waar die in vallen, de
    grootteklassen van het CBS en Nederland. Dat zijn dezelfde gemeenten als in
    de kostenvergelijking, zodat gebruik en kosten over dezelfde groep gaan.

AFRONDING EN ONDERDRUKKING
    Het CBS rondt aantallen af op vijftallen en laat cellen leeg die te klein
    zijn om te publiceren. Een lege cel blijft hier null en wordt nooit een
    nul: 'niet gepubliceerd' is iets anders dan 'niemand'.

WOONPLAATSBEGINSEL
    Alle cijfers gaan over jongeren die volgens het woonplaatsbeginsel van de
    Jeugdwet onder deze gemeente vallen. Dat is niet altijd waar ze wonen.

VOORLOPIG
    De laatste perioden zijn (nader) voorlopig en worden door het CBS nog
    bijgesteld. De status per periode komt uit de tabel zelf en staat in
    metadata.perioden.

Alleen de standaardbibliotheek.
"""
import argparse
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).parent.parent
UIT = WORTEL / "data" / "jeugd"
FIX = WORTEL / "scripts" / "fixtures" / "jeugd"
IV3_INDEX = WORTEL / "data" / "iv3" / "index.json"
ODATA = "https://opendata.cbs.nl/ODataApi/odata"

GEBIEDEN_TABEL = "85755NED"  # Gebieden in Nederland 2024
AFRONDING = 5

# De gebieden van de fixtures: genoeg om elke soort gebied te toetsen.
FIXTURE_GEBIEDEN = ["GM0351", "GM0307", "JZ20", "NL01", "A007397"]
FIXTURE_PERIODEN = {"2021JJ00", "2024JJ00", "2025HJ02", "2025JJ00", "2026HJ01"}

# CBS-grootteklassen zoals tabel 85098NED ze gebruikt, met hun grenzen.
GROOTTEKLASSEN = [
    ("A007397", "Minder dan 20.000 inwoners", 0, 20000),
    ("A007398", "20.000 tot 50.000 inwoners", 20000, 50000),
    ("A007399", "50.000 tot 100.000 inwoners", 50000, 100000),
    ("A007402", "100.000 tot 150.000 inwoners", 100000, 150000),
    ("A007403", "150.000 tot 250.000 inwoners", 150000, 250000),
    ("A007404", "250.000 inwoners of meer", 250000, None),
]

# 85099NED: welke vormen van jeugdzorg, onder welke sleutel. De rest van de
# 34 vormen blijft weg; die is per gemeente bijna overal onderdrukt.
VORMEN = {
    "jeugdzorg": ("A045561", "Jeugdzorg totaal"),
    "jeugdhulp": ("A045560", "Jeugdhulp totaal"),
    "pgb": ("A045553", "Jeugdhulp met pgb"),
    "natura": ("A042502", "Jeugdhulp in natura"),
    "zonder_verblijf": ("A042503", "Jeugdhulp zonder verblijf"),
    "wijkteam": ("A017916", "Uitgevoerd door het wijkteam"),
    "niet_wijkteam": ("A027917", "Niet uitgevoerd door het wijkteam"),
    "met_verblijf": ("A027918", "Jeugdhulp met verblijf"),
    "pleegzorg": ("A045530", "Pleegzorg"),
    "jeugdbescherming": ("A027919", "Jeugdbescherming"),
    "jeugdreclassering": ("A027920", "Jeugdreclassering"),
}
# Welke vorm een deel is van welke andere. Een jongere telt per vorm één keer,
# dus de som van de delen mag groter zijn dan het geheel — maar één deel nooit.
DEEL_VAN = {
    "jeugdhulp": "jeugdzorg", "pgb": "jeugdhulp", "natura": "jeugdhulp",
    "zonder_verblijf": "natura", "met_verblijf": "natura",
    "wijkteam": "zonder_verblijf", "niet_wijkteam": "zonder_verblijf",
    "pleegzorg": "met_verblijf", "jeugdbescherming": "jeugdzorg",
    "jeugdreclassering": "jeugdzorg",
}
GEBRUIK_MATEN = {"n": "JongerenMetJeugdzorg_1", "pct": "JongerenMetJeugdzorgRelatief_2",
                 "trajecten": "Jeugdzorgtrajecten_3"}

INDICATOREN = {
    "jeugdhulp_natura": "JongerenMetJeugdhulpInNatura_1",
    "verblijf_aandeel": "JongerenMetJeugdhMetVerblInNat_2",
    "jeugdbescherming": "JongerenMetJeugdbescherming_3",
    "jb_met_verblijf": "JeugdbeschEnJeugdhMetVerblInNat_4",
    "jeugdreclassering": "JongerenMetJeugdreclassering_5",
}

VERWIJZERS = {
    "T001376": "totaal", "A044132": "gemeente", "A044133": "huisarts",
    "A044134": "jeugdarts", "A044135": "gecertificeerde_instelling",
    "A044136": "medisch_specialist", "A044137": "rechter_ovj",
    "A044138": "geen", "A044139": "onbekend",
}
TRAJECT_MATEN = {
    "trajecten": "TotaalJeugdhulptrajectenInNatura_1",
    "begonnen": "TotaalBegonnenTrajecten_2",
    "nieuw": "NieuwTraject_3",
    "herhaald": "HerhaaldBeroep_4",
    "crisis": "GestartMetCrisis_5",
    "beeindigd": "TotaalBeeindigdeTrajecten_7",
    "duur_0_3m": "k_0Tot3Maanden_8",
    "duur_3_6m": "k_3Tot6Maanden_9",
    "duur_6_12m": "k_6MaandenTot1Jaar_10",
    "duur_1_2j": "k_1Tot2Jaar_11",
    "duur_2_3j": "k_2Tot3Jaar_12",
    "duur_3_4j": "k_3Tot4Jaar_13",
    "duur_4j_plus": "k_4JaarOfLanger_14",
    "gemiddelde_duur": "GemiddeldeDuur_15",
    "volgens_plan": "BeeindigdVolgensPlan_16",
    "voortijdig": "TotaalVoortijdigAfgesloten_17",
    "voortijdig_overeenstemming": "InOvereenstemming_18",
    "voortijdig_client": "EenzijdigDoorDeClient_19",
    "voortijdig_aanbieder": "EenzijdigDoorDeAanbieder_20",
    "voortijdig_extern": "WegensExterneOmstandigheden_21",
    "voortijdig_onbekend": "Onbekend_22",
}

PEIL_MATEN = {
    "jeugdzorg": "TotaalJeugdzorgtrajectenInNatura_1",
    "jeugdhulp": "TotaalJeugdhulptrajectenInNatura_2",
    "zonder_verblijf": "TotaalJeugdhulpZonderVerblijf_3",
    "wijkteam": "UitgevoerdDoorHetWijkOfBuurtteam_4",
    "ambulant_aanbieder": "AmbulanteJeugdhulpOpLocatieAanbieder_6",
    "daghulp": "DaghulpOpLocatieVanDeAanbieder_7",
    "netwerk": "JeugdhulpInHetNetwerkVanDeJongere_8",
    "met_verblijf": "TotaalJeugdhulpMetVerblijf_9",
    "pleegzorg": "Pleegzorg_10",
    "gezinsgericht": "Gezinsgericht_11",
    "gesloten": "GeslotenPlaatsing_12",
    "ander_verblijf": "AnderVerblijfBijJeugdhulpaanbieder_13",
    "jeugdbescherming": "TotaalJeugdbeschermingstrajecten_14",
    "ondertoezichtstelling": "TotaalOndertoezichtstelling_15",
    "voogdij": "TotaalVoogdij_18",
    "jeugdreclassering": "TotaalJeugdreclasseringstrajecten_22",
}

LET_OP = (
    "Verschillen tussen gemeenten komen volgens het CBS deels voort uit hoe een "
    "gemeente de jeugdzorg organiseert: wat het wijkteam zelf doet, telt bij de ene "
    "gemeente wel en bij de andere niet als traject. Een hoger percentage is dus niet "
    "vanzelf meer zorg of slechter beleid. Vormen niet bij elkaar optellen: een "
    "jongere met twee vormen telt bij elk één keer, en de som van de delen is daarom "
    "groter dan het totaal. Aantallen zijn afgerond op vijftallen; een lege cel is "
    "niet gepubliceerd en betekent niet nul."
)


# ── Ophalen ────────────────────────────────────────────────────────────────

def get_json(url: str, pogingen: int = 4) -> dict:
    # De regiosleutels van CBS dragen spaties ("GM0351 "), dus de URL moet
    # gecodeerd worden. De OData-leestekens blijven daarbij zoals ze zijn.
    url = urllib.parse.quote(url, safe=":/?&=$,'()")
    for n in range(1, pogingen + 1):
        try:
            req = urllib.request.Request(url, headers={
                "Accept": "application/json", "User-Agent": "begrotingsblik/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 — netwerk, opnieuw proberen
            print(f"  [waarschuwing] poging {n}/{pogingen} mislukt: {exc}")
            if n == pogingen:
                raise
            time.sleep(2 ** n)
    return {}


def alle_rijen(url: str) -> list[dict]:
    """Volgt de OData-paginering tot alles binnen is."""
    rijen: list[dict] = []
    while url:
        data = get_json(url)
        rijen.extend(data.get("value", []))
        url = data.get("odata.nextLink")
    return rijen


def regiofilter(codes: list[str]) -> str:
    # startswith en niet eq: de ene tabel schrijft 'GM0351', de andere
    # 'GM0351 ' en 'GM0351    '.
    return "(" + " or ".join(f"startswith(RegioS,'{c}')" for c in codes) + ")"


def haal_tabel(tabel: str, codes: list[str]) -> dict:
    """De ruwe bouwstenen van één tabel: rijen, perioden, regionamen, info."""
    info = get_json(f"{ODATA}/{tabel}/TableInfos")["value"][0]
    perioden = get_json(f"{ODATA}/{tabel}/Perioden")["value"]
    regios = get_json(f"{ODATA}/{tabel}/RegioS")["value"]
    rijen: list[dict] = []
    # In porties: een filter met vijftig 'or'-clausules is te lang voor één url.
    for i in range(0, len(codes), 12):
        stuk = codes[i:i + 12]
        rijen += alle_rijen(f"{ODATA}/{tabel}/TypedDataSet?$filter={regiofilter(stuk)}")
    wil = set(codes)
    return {
        "tabel": tabel,
        "info": {k: info.get(k) for k in ("Title", "Modified", "Period", "ReasonDelivery")},
        "perioden": [{"Key": p["Key"], "Title": p["Title"], "Status": p.get("Status")}
                     for p in perioden],
        "regios": [{"Key": r["Key"].strip(), "Title": r["Title"]} for r in regios
                   if r["Key"].strip() in wil],
        "rijen": rijen,
    }


def haal_gebieden() -> list[dict]:
    sel = "RegioS,Naam_2,Code_18,Naam_19"
    return alle_rijen(f"{ODATA}/{GEBIEDEN_TABEL}/TypedDataSet?$select={sel}")


# ── Verwerken (puur, zodat de zelftest erop kan) ─────────────────────────────

def schoon(v):
    """CBS-sentinels blijven een gat en worden nooit een nul."""
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer() and abs(v) > 100:
        return int(v)
    return v


def iv3_gemeenten() -> list[dict]:
    data = json.loads(IV3_INDEX.read_text(encoding="utf-8"))
    return data["gemeenten"]


def laatste_inwoners(g: dict) -> tuple[int | None, str | None]:
    geschat = set(str(j) for j in g.get("inwoners_geschat", []))
    jaren = sorted((j for j in g.get("inwoners", {}) if j not in geschat), reverse=True)
    for j in jaren:
        if g["inwoners"][j]:
            return g["inwoners"][j], j
    return None, None


def grootteklasse(inwoners: int | None) -> str | None:
    if inwoners is None:
        return None
    for code, _naam, onder, boven in GROOTTEKLASSEN:
        if inwoners >= onder and (boven is None or inwoners < boven):
            return code
    return None


def bouw_regios(gebieden_rijen: list[dict], gemeenten: list[dict]) -> dict:
    per_code = {r["RegioS"].strip(): r for r in gebieden_rijen}
    uit_gem: dict = {}
    jz: dict = {}
    for g in gemeenten:
        r = per_code.get(g["code"])
        if r is None:
            # Opgeheven gemeente (Vianen): geen jeugdcijfers vanaf 2021.
            continue
        code = (r.get("Code_18") or "").strip()
        if not code.startswith("JZ"):
            raise SystemExit(f"{g['code']} {g['naam']}: geen jeugdzorgregio in {GEBIEDEN_TABEL}")
        inw, jaar = laatste_inwoners(g)
        uit_gem[g["code"]] = {
            "naam": g["naam"].removesuffix(" (gemeente)"), "slug": g.get("slug"),
            "jeugdregio": code,
            "grootteklasse": grootteklasse(inw), "inwoners": inw,
            "inwoners_jaar": int(jaar) if jaar else None,
        }
        jz.setdefault(code, {"naam": (r.get("Naam_19") or "").strip(), "leden": []})
    for r in gebieden_rijen:
        code = (r.get("Code_18") or "").strip()
        if code in jz:
            # Het CBS schrijft 'Utrecht (gemeente)' om de stad van de provincie
            # te onderscheiden; het dashboard noemt de gemeente gewoon Utrecht.
            naam = (r.get("Naam_2") or "").strip().removesuffix(" (gemeente)")
            jz[code]["leden"].append(naam)
    for v in jz.values():
        v["leden"].sort()
    if "GM0351" in per_code and uit_gem.get("GM0351", {}).get("jeugdregio") != "JZ20":
        raise SystemExit("Woudenberg valt niet meer in JZ20 Eemland: controleer de bron")
    return {
        "gemeenten": uit_gem,
        "jeugdregios": dict(sorted(jz.items())),
        "grootteklassen": {c: {"naam": n, "van": o, "tot": b} for c, n, o, b in GROOTTEKLASSEN},
    }


def namen_van(ruw: dict, regios: dict) -> dict:
    namen = {r["Key"]: r["Title"] for r in ruw["regios"]}
    for code, g in regios["gemeenten"].items():
        namen[code] = g["naam"]
    return namen


def soort_van(code: str) -> str:
    return {"GM": "gemeente", "JZ": "jeugdregio", "NL": "land", "A0": "grootteklasse"}.get(
        code[:2], "overig")


def controleer_kolommen(ruw: dict, verwacht: list[str]) -> None:
    if not ruw["rijen"]:
        raise SystemExit(f"{ruw['tabel']}: geen rijen ontvangen")
    ontbreekt = [k for k in verwacht if k not in ruw["rijen"][0]]
    if ontbreekt:
        raise SystemExit(f"{ruw['tabel']}: kolommen ontbreken (CBS heeft de tabel "
                         f"gewijzigd?): {', '.join(ontbreekt)}")


def gebied(uit: dict, code: str, namen: dict) -> dict:
    return uit.setdefault(code, {"naam": namen.get(code, code), "soort": soort_van(code),
                                 "reeks": {}})


def verwerk_gebruik(ruw: dict, namen: dict) -> dict:
    controleer_kolommen(ruw, ["VormenVanJeugdzorg", *GEBRUIK_MATEN.values()])
    naar_sleutel = {code: s for s, (code, _l) in VORMEN.items()}
    uit: dict = {}
    for r in ruw["rijen"]:
        vorm = naar_sleutel.get(r["VormenVanJeugdzorg"].strip())
        if not vorm:
            continue
        code = r["RegioS"].strip()
        cel = {m: schoon(r[k]) for m, k in GEBRUIK_MATEN.items()}
        if cel["pct"] is not None and not 0 <= cel["pct"] <= 100:
            raise SystemExit(f"85099NED {code} {r['Perioden']} {vorm}: {cel['pct']}% kan niet")
        gebied(uit, code, namen)["reeks"].setdefault(r["Perioden"], {})[vorm] = cel
    return uit


def verwerk_indicatoren(ruw: dict, namen: dict) -> dict:
    controleer_kolommen(ruw, list(INDICATOREN.values()))
    uit: dict = {}
    for r in ruw["rijen"]:
        code = r["RegioS"].strip()
        cel = {s: schoon(r[k]) for s, k in INDICATOREN.items()}
        for s, v in cel.items():
            if v is not None and not 0 <= v <= 100:
                raise SystemExit(f"85098NED {code} {r['Perioden']} {s}: {v}% kan niet")
        gebied(uit, code, namen)["reeks"][r["Perioden"]] = cel
    return uit


def verwerk_trajecten(ruw: dict, namen: dict) -> dict:
    controleer_kolommen(ruw, ["VerwijzerJeugdzorg", *TRAJECT_MATEN.values()])
    uit: dict = {}
    for r in ruw["rijen"]:
        verwijzer = VERWIJZERS.get(r["VerwijzerJeugdzorg"].strip())
        if verwijzer is None:
            raise SystemExit(f"85097NED: onbekende verwijzer {r['VerwijzerJeugdzorg']}")
        code = r["RegioS"].strip()
        cel = gebied(uit, code, namen)["reeks"].setdefault(
            r["Perioden"], {"totaal": {}, "verwijzers": {}})
        if verwijzer == "totaal":
            cel["totaal"] = {s: schoon(r[k]) for s, k in TRAJECT_MATEN.items()}
        else:
            # Per verwijzer alleen het aantal trajecten en het begin; duur en
            # reden van beëindiging zijn per verwijzer en gemeente bijna
            # allemaal onderdrukt.
            cel["verwijzers"][verwijzer] = {
                "trajecten": schoon(r[TRAJECT_MATEN["trajecten"]]),
                "begonnen": schoon(r[TRAJECT_MATEN["begonnen"]]),
            }
    return uit


def verwerk_peildatum(ruw: dict, namen: dict) -> dict:
    controleer_kolommen(ruw, list(PEIL_MATEN.values()))
    uit: dict = {}
    for r in ruw["rijen"]:
        code = r["RegioS"].strip()
        gebied(uit, code, namen)["reeks"][r["Perioden"]] = {
            s: schoon(r[k]) for s, k in PEIL_MATEN.items()}
    return uit


def perioden_meta(ruw: dict) -> list[dict]:
    status = {"Definitief": "definitief", "NaderVoorlopig": "nader_voorlopig",
              "Voorlopig": "voorlopig"}
    return [{"code": p["Key"], "label": p["Title"],
             "status": status.get(p.get("Status") or "", "onbekend")}
            for p in ruw["perioden"]]


# ── Duiding ────────────────────────────────────────────────────────────────

def duiding(wat: str, hoe: str, eenheid: str, peildatum: str, bron: str,
            let_op: str | None = None) -> dict:
    d = {"wat": wat, "hoe": hoe, "peildatum": peildatum, "bron": bron, "eenheid": eenheid}
    if let_op:
        d["let_op"] = let_op
    return d


def velden_gebruik(pd: str) -> dict:
    b = "cbs_85099"
    return {
        "n": {"label": "Jongeren met jeugdzorg", "duiding": duiding(
            "Het aantal jongeren dat in de periode jeugdzorg kreeg, per vorm.",
            "Geteld door het CBS uit de Beleidsinformatie Jeugd die aanbieders aanleveren; "
            "een jongere telt per vorm één keer.",
            "jongeren, afgerond op vijftallen", pd, b,
            "De som van de vormen is groter dan het totaal: een jongere kan meer vormen hebben.")},
        "pct": {"label": "Aandeel van de jongeren", "duiding": duiding(
            "Het aandeel van alle jongeren in de leeftijdsgroep dat deze vorm kreeg.",
            "Jeugdzorg en jeugdhulp: van alle 0- tot 23-jarigen; jeugdbescherming: van de "
            "0- tot 18-jarigen; jeugdreclassering: van de 12- tot 23-jarigen.",
            "% van de leeftijdsgroep", pd, b)},
        "trajecten": {"label": "Trajecten in natura", "duiding": duiding(
            "Het aantal trajecten jeugdzorg in natura dat in de periode liep.",
            "Een traject is één product bij één aanbieder; een jongere kan er meer hebben.",
            "trajecten, afgerond op vijftallen", pd, b,
            "Alleen in natura. Voor pgb telt het CBS geen trajecten.")},
    }


def velden_indicatoren(pd: str) -> dict:
    b = "cbs_85098"
    return {
        "jeugdhulp_natura": {"label": "Jongeren met jeugdhulp in natura", "duiding": duiding(
            "Het aandeel jongeren tot 18 jaar met jeugdhulp in natura.",
            "Jongeren met jeugdhulp in natura gedeeld door alle jongeren tot 18 jaar op 1 januari.",
            "% van de jongeren tot 18 jaar", pd, b,
            "Teller en noemer verschillen van de kerncijfers (0–23 jaar); de twee "
            "percentages zijn niet uitwisselbaar.")},
        "verblijf_aandeel": {"label": "Jeugdhulp met verblijf", "duiding": duiding(
            "Welk deel van de jongeren met jeugdhulp verblijf kreeg: pleegzorg, gezinshuis, "
            "leefgroep of gesloten plaatsing.",
            "Jongeren met verblijf gedeeld door alle jongeren tot 18 jaar met jeugdhulp.",
            "% van de jongeren met jeugdhulp", pd, b)},
        "jeugdbescherming": {"label": "Jongeren met jeugdbescherming", "duiding": duiding(
            "Het aandeel jongeren tot 18 jaar met een door de rechter opgelegde "
            "ondertoezichtstelling of voogdij.",
            "Jongeren met jeugdbescherming gedeeld door alle jongeren tot 18 jaar.",
            "% van de jongeren tot 18 jaar", pd, b)},
        "jb_met_verblijf": {"label": "Jeugdbescherming met verblijf", "duiding": duiding(
            "Welk deel van de jongeren met jeugdbescherming ook jeugdhulp met verblijf had.",
            "Jongeren met beide gedeeld door alle jongeren tot 18 jaar met jeugdbescherming.",
            "% van de jongeren met jeugdbescherming", pd, b,
            "In een kleine gemeente gaat dit over enkele tientallen jongeren; een paar "
            "jongeren meer of minder verschuift het percentage flink.")},
        "jeugdreclassering": {"label": "Jongeren met jeugdreclassering", "duiding": duiding(
            "Het aandeel 12- tot 23-jarigen met jeugdreclassering.",
            "Jongeren met jeugdreclassering gedeeld door alle 12- tot 23-jarigen.",
            "% van de 12- tot 23-jarigen", pd, b,
            "Bij kleine gemeenten meestal niet gepubliceerd.")},
    }


def velden_trajecten(pd: str) -> dict:
    b = "cbs_85097"
    return {
        "verwijzer": {"label": "Verwijzer", "duiding": duiding(
            "Wie de jongere naar de jeugdhulp verwees: de gemeentelijke toegang, huisarts, "
            "jeugdarts, gecertificeerde instelling, medisch specialist of rechter.",
            "Opgave van de aanbieder per traject jeugdhulp in natura.",
            "trajecten, afgerond op vijftallen", pd, b,
            "'Geen verwijzer' is meestal hulp die het wijkteam zelf geeft. Of dat als "
            "traject telt, verschilt per gemeente.")},
        "duur": {"label": "Duur van beëindigde trajecten", "duiding": duiding(
            "Hoe lang de trajecten liepen die in de periode zijn beëindigd.",
            "Van begin- tot einddatum van het traject, volgens de aanbieder.",
            "trajecten, afgerond op vijftallen; gemiddelde in dagen", pd, b)},
        "reden": {"label": "Reden van beëindiging", "duiding": duiding(
            "Of een traject volgens plan eindigde of voortijdig, en zo ja waarom.",
            "Opgave van de aanbieder bij het afsluiten van het traject.",
            "trajecten, afgerond op vijftallen", pd, b)},
    }


def velden_peildatum(pd: str) -> dict:
    return {"stand": {"label": "Lopende trajecten op de peildatum", "duiding": duiding(
        "Hoeveel trajecten jeugdzorg in natura op de peildatum liepen, per vorm.",
        "Telling op de laatste dag van het halfjaar.",
        "trajecten, afgerond op vijftallen", pd, "cbs_85094",
        "Een stand op één dag, geen telling over de hele periode.")}}


def metadata(ruw: dict, toelichting: str, velden: dict, herkomst: str) -> dict:
    return {
        "gegenereerd_op": datetime.now(timezone.utc).date().isoformat(),
        "bron": f"CBS, {ruw['info']['Title']} ({ruw['tabel']})",
        "tabel": ruw["tabel"],
        "cbs_gewijzigd": (ruw["info"].get("Modified") or "")[:10],
        "herkomst": herkomst,
        "toelichting": toelichting,
        "let_op": LET_OP,
        "afronding": AFRONDING,
        "perioden": perioden_meta(ruw),
        "velden": velden,
    }


def laatste_definitief(perioden: list[dict]) -> str:
    defi = [p["label"] for p in perioden if p["status"] == "definitief"]
    return defi[-1] if defi else perioden[-1]["label"]


def bouw_alles(ruw: dict, gebieden_rijen: list[dict], gemeenten: list[dict],
               herkomst: str) -> dict:
    regios = bouw_regios(gebieden_rijen, gemeenten)
    out = {}
    r = ruw["85099NED"]
    namen = namen_van(r, regios)
    pd = laatste_definitief(perioden_meta(r))
    out["gebruik.json"] = {
        "schema": "jeugd-gebruik/1",
        "metadata": {**metadata(r, "Jongeren met jeugdzorg en trajecten in natura, per "
                                "vorm, per halfjaar en per jaar.", velden_gebruik(pd), herkomst),
                     "vormen": {s: {"code": c, "label": l, "deel_van": DEEL_VAN.get(s)}
                                for s, (c, l) in VORMEN.items()}},
        "gebieden": verwerk_gebruik(r, namen),
    }
    r = ruw["85098NED"]
    out["indicatoren.json"] = {
        "schema": "jeugd-indicatoren/1",
        "metadata": metadata(r, "Vijf indicatoren voor jeugdzorg in natura, met het "
                             "gemiddelde per grootteklasse van gemeenten.",
                             velden_indicatoren(laatste_definitief(perioden_meta(r))), herkomst),
        "gebieden": verwerk_indicatoren(r, namen_van(r, regios)),
    }
    r = ruw["85097NED"]
    out["trajecten.json"] = {
        "schema": "jeugd-trajecten/1",
        "metadata": metadata(r, "Jeugdhulptrajecten in natura naar verwijzer, duur en reden "
                             "van beëindiging.",
                             velden_trajecten(laatste_definitief(perioden_meta(r))), herkomst),
        "gebieden": verwerk_trajecten(r, namen_van(r, regios)),
    }
    r = ruw["85094NED"]
    out["peildatum.json"] = {
        "schema": "jeugd-peildatum/1",
        "metadata": metadata(r, "Lopende trajecten jeugdzorg in natura op de laatste dag "
                             "van elk halfjaar.",
                             velden_peildatum(laatste_definitief(perioden_meta(r))), herkomst),
        "gebieden": verwerk_peildatum(r, namen_van(r, regios)),
    }
    out["regios.json"] = {
        "schema": "jeugd-regios/1",
        "metadata": {
            "gegenereerd_op": datetime.now(timezone.utc).date().isoformat(),
            "bron": f"CBS, Gebieden in Nederland 2024 ({GEBIEDEN_TABEL}); inwoners uit "
                    "data/iv3/index.json",
            "herkomst": herkomst,
            "toelichting": "Per gemeente de jeugdzorgregio waarin zij volgens het CBS "
                           "valt, en de grootteklasse naar het laatst gemeten inwonertal.",
            "let_op": "De jeugdzorgregio is de indeling die het CBS gebruikt; de "
                      "inkoopsamenwerking van een gemeente kan daarvan afwijken. De "
                      "grootteklasse is hier berekend uit het inwonertal en kan op de "
                      "grens verschillen van de indeling die het CBS in een eerder jaar "
                      "gebruikte.",
        },
        **regios,
    }
    return out


# ── Uitvoer ──────────────────────────────────────────────────────────────────

def doelcodes(regios: dict) -> list[str]:
    return (sorted(regios["gemeenten"]) + sorted(regios["jeugdregios"])
            + ["NL01"] + [c for c, *_ in GROOTTEKLASSEN])


def naar_tekst(data: dict) -> str:
    """Metadata leesbaar ingesprongen, elk gebied op één regel.

    Volledig ingesprongen worden de reeksen ruim drie keer zo groot, en elke
    pagina laadt ze. Eén regel per gebied houdt een diff na een nieuwe
    CBS-levering toch per gemeente leesbaar."""
    if "gebieden" not in data:
        return json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    kop = {k: v for k, v in data.items() if k != "gebieden"}
    tekst = json.dumps(kop, ensure_ascii=False, indent=1)[:-2]
    regels = [f' {json.dumps(code)}: {json.dumps(g, ensure_ascii=False, separators=(",", ":"))}'
              for code, g in data["gebieden"].items()]
    return tekst + ',\n "gebieden": {\n' + ",\n".join(regels) + "\n }\n}\n"


def schrijf(bestanden: dict, toon: bool) -> None:
    UIT.mkdir(parents=True, exist_ok=True)
    for naam, data in bestanden.items():
        pad = UIT / naam
        tekst = naar_tekst(data)
        assert json.loads(tekst) == data
        pad.write_text(tekst, encoding="utf-8")
        print(f"{pad.relative_to(WORTEL)} geschreven ({pad.stat().st_size // 1024} kB)")
    if toon:
        g = bestanden["gebruik.json"]["gebieden"]
        print(f"\n{'gebied':28} {'periode':9} {'jongeren':>9} {'%':>6}")
        for code in ("GM0351", "JZ20", "NL01"):
            if code not in g:
                continue
            for p, cel in list(g[code]["reeks"].items())[-4:]:
                jz = cel.get("jeugdzorg", {})
                print(f"{g[code]['naam'][:28]:28} {p:9} {str(jz.get('n')):>9} "
                      f"{str(jz.get('pct')):>6}")


def lees_fixtures() -> tuple[dict, list[dict]]:
    ruw = {t: json.loads((FIX / f"{t}.json").read_text(encoding="utf-8"))
           for t in ("85099NED", "85098NED", "85097NED", "85094NED")}
    gebieden = json.loads((FIX / f"{GEBIEDEN_TABEL}.json").read_text(encoding="utf-8"))
    return ruw, gebieden


def bewaar_fixtures(ruw: dict, gebieden: list[dict]) -> None:
    FIX.mkdir(parents=True, exist_ok=True)
    wil = set(FIXTURE_GEBIEDEN)
    # Alleen de kolommen en vormen die het script leest: 85097NED alleen
    # telt er 110, en een fixture van twee megabyte leest niemand na.
    kolommen = {"RegioS", "Perioden", "VormenVanJeugdzorg", "VerwijzerJeugdzorg",
                *GEBRUIK_MATEN.values(), *INDICATOREN.values(), *TRAJECT_MATEN.values(),
                *PEIL_MATEN.values()}
    vormen = {c for c, _l in VORMEN.values()}
    for t, r in ruw.items():
        rijen = [{k: v for k, v in x.items() if k in kolommen} for x in r["rijen"]
                 if x["RegioS"].strip() in wil and x["Perioden"] in FIXTURE_PERIODEN
                 and x.get("VormenVanJeugdzorg", "A045561").strip() in vormen]
        sub = {**r, "rijen": rijen, "regios": [x for x in r["regios"] if x["Key"] in wil]}
        (FIX / f"{t}.json").write_text(json.dumps(sub, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    jz = {(x.get("Code_18") or "").strip() for x in gebieden
          if x["RegioS"].strip() in wil}
    sub = [x for x in gebieden if (x.get("Code_18") or "").strip() in jz]
    (FIX / f"{GEBIEDEN_TABEL}.json").write_text(json.dumps(sub, ensure_ascii=False) + "\n",
                                                 encoding="utf-8")
    print(f"fixtures geschreven in {FIX.relative_to(WORTEL)}")


# ── Zelftest ─────────────────────────────────────────────────────────────────

def zelftest() -> None:
    ruw, gebieden = lees_fixtures()
    gemeenten = [g for g in iv3_gemeenten() if g["code"] in FIXTURE_GEBIEDEN]
    uit = bouw_alles(ruw, gebieden, gemeenten, "fixtures")

    reg = uit["regios.json"]
    w = reg["gemeenten"]["GM0351"]
    assert w["jeugdregio"] == "JZ20", w
    assert w["grootteklasse"] == "A007397", w
    assert reg["jeugdregios"]["JZ20"]["naam"] == "Eemland", reg["jeugdregios"]
    assert reg["jeugdregios"]["JZ20"]["leden"] == [
        "Amersfoort", "Baarn", "Bunschoten", "Eemnes", "Leusden", "Soest", "Woudenberg"]
    assert reg["gemeenten"]["GM0307"]["grootteklasse"] == "A007403"

    # Harde getallen uit de publicatie van 30 oktober 2026.
    g = uit["gebruik.json"]["gebieden"]
    assert g["GM0351"]["naam"] == "Woudenberg"
    assert g["GM0351"]["reeks"]["2025JJ00"]["jeugdzorg"] == {
        "n": 505, "pct": 11.6, "trajecten": None}, g["GM0351"]["reeks"]["2025JJ00"]
    assert g["GM0351"]["reeks"]["2021JJ00"]["jeugdzorg"]["pct"] == 9.4
    assert g["GM0351"]["reeks"]["2025JJ00"]["natura"]["trajecten"] == 810
    assert g["JZ20"]["soort"] == "jeugdregio"

    i = uit["indicatoren.json"]["gebieden"]
    assert i["NL01"]["reeks"]["2025JJ00"]["jeugdhulp_natura"] == 13.9
    assert i["A007397"]["reeks"]["2025JJ00"]["jeugdhulp_natura"] == 13.3
    assert i["GM0351"]["reeks"]["2025JJ00"]["jeugdreclassering"] is None  # onderdrukt

    t = uit["trajecten.json"]["gebieden"]["GM0351"]["reeks"]["2025JJ00"]
    assert t["totaal"]["trajecten"] == 810 and t["totaal"]["gemiddelde_duur"] == 402, t
    assert t["verwijzers"]["gemeente"]["trajecten"] == 230, t["verwijzers"]
    assert t["verwijzers"]["rechter_ovj"]["trajecten"] is None  # niet nul

    p = uit["peildatum.json"]["gebieden"]["GM0351"]["reeks"]["2025HJ02"]
    assert p["jeugdzorg"] == 495 and p["wijkteam"] == 185, p

    per = uit["gebruik.json"]["metadata"]["perioden"]
    assert per[-1] == {"code": "2026HJ01", "label": "1e halfjaar 2026", "status": "voorlopig"}

    # Een verschoven of hernoemde kolom moet stoppen, niet stil een gat geven.
    kapot = json.loads(json.dumps(ruw["85098NED"]))
    for rij in kapot["rijen"]:
        rij["Jeugdhulp_1"] = rij.pop("JongerenMetJeugdhulpInNatura_1")
    try:
        verwerk_indicatoren(kapot, {})
    except SystemExit as e:
        assert "kolommen ontbreken" in str(e), e
    else:
        raise AssertionError("een ontbrekende kolom had een fout moeten geven")

    # Een percentage boven de honderd is een leesfout.
    kapot = json.loads(json.dumps(ruw["85098NED"]))
    kapot["rijen"][0]["JongerenMetJeugdbescherming_3"] = 101.0
    try:
        verwerk_indicatoren(kapot, {})
    except SystemExit:
        pass
    else:
        raise AssertionError("101% had een fout moeten geven")

    assert grootteklasse(19999) == "A007397" and grootteklasse(20000) == "A007398"
    assert grootteklasse(None) is None
    print("zelftest geslaagd")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--offline", action="store_true", help="schrijf uit de fixtures")
    p.add_argument("--zelftest", action="store_true")
    p.add_argument("--toon", action="store_true")
    p.add_argument("--bewaar-fixtures", action="store_true",
                   help="haal op en ververs ook scripts/fixtures/jeugd/")
    a = p.parse_args()

    if a.zelftest:
        zelftest()
        return

    gemeenten = iv3_gemeenten()
    if a.offline:
        ruw, gebieden = lees_fixtures()
        gemeenten = [g for g in gemeenten if g["code"] in FIXTURE_GEBIEDEN]
        herkomst = f"fixtures in {FIX.relative_to(WORTEL)}"
    else:
        print(f"{GEBIEDEN_TABEL} (jeugdzorgregio's) ophalen …")
        gebieden = haal_gebieden()
        codes = doelcodes(bouw_regios(gebieden, gemeenten))
        ruw = {}
        for t in ("85099NED", "85098NED", "85097NED", "85094NED"):
            print(f"{t} ophalen voor {len(codes)} gebieden …")
            ruw[t] = haal_tabel(t, codes)
        herkomst = ODATA
        if a.bewaar_fixtures:
            bewaar_fixtures(ruw, gebieden)
    schrijf(bouw_alles(ruw, gebieden, gemeenten, herkomst), a.toon)


if __name__ == "__main__":
    main()
