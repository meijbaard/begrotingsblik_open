#!/usr/bin/env python3
"""
ETL: vroege signalen rond jeugd uit CBS-opendata → data/jeugd/signalen.json

Openbare cijfers die per gemeente iets zeggen over de omgeving waarin
kinderen opgroeien, vóórdat er jeugdzorg aan te pas komt. Drie CBS-tabellen:

  86454NED  Armoede van kinderen; regio
            → aandeel kinderen in armoede, en langdurig in armoede
  84780NED  Voortijdig schoolverlaters; woonregio
            → aandeel jongeren dat zonder startkwalificatie het onderwijs verlaat
  85655NED  Verdachten; delict, leeftijd, geslacht en woongemeente
            → verdachten van misdrijven per 10.000 leeftijdgenoten, 12-18 en 18-23 jaar

DUO, Verzuim per gemeente (open onderwijsdata, csv per schooljaar), met de
provincie- en landelijke bestanden (xlsx) ernaast:
            → relatief en absoluut verzuim per 1.000 leerplichtigen. De noemer is
              DUO's eigen kolom 'Gemeenteopgave leer- en kwalificatieplichtige
              leerlingen'; er wordt geen eigen noemer bedacht.
            Langdurig relatief verzuim staat er bewust niet in: per gemeente
            springt het tussen nul en enkele (Amersfoort 6, 0, 0, 5, 0), dat
            zegt meer over de registratie dan over de leerlingen.

GGD'en en RIVM, Gezondheidsmonitor (derden-StatLine van het CBS):
  20381NED  Jeugd 2023, leerlingen klas 2 en 4 van het voortgezet onderwijs
  50140NED  Jongvolwassenen 2024, 16 tot 26 jaar
            → zes indicatoren, elk met het 95%-betrouwbaarheidsinterval. Het is
              een steekproef: bij een kleine gemeente is dat interval breed, en
              de pagina toont het erbij.

    python3 scripts/fetch_jeugd_signalen.py --toon
    python3 scripts/fetch_jeugd_signalen.py --zelftest
    python3 scripts/fetch_jeugd_signalen.py --offline
    python3 scripts/fetch_jeugd_signalen.py --bewaar-fixtures

SIGNALEN, GEEN OORZAKEN
    Deze cijfers staan naast de jeugdzorgcijfers, niet erin. Een gemeente met
    weinig kinderarmoede kan veel jeugdzorg hebben en andersom; het verband is
    op gemeenteniveau zwak en loopt via veel andere factoren. De pagina toont
    ze als context voor het gesprek, niet als verklaring.

KLEINE AANTALLEN
    Het CBS rondt af en laat kleine cellen leeg; een lege cel blijft null.
    Bij een kleine gemeente verspringt een percentage al door enkele jongeren.

WAT ER NIET IN ZIT, OMDAT HET NIET OPENBAAR PER GEMEENTE BESTAAT
    Thuiszitters, het bereik van de jeugdgezondheidszorg, aanvragen voor
    diagnostiek en de instroom per school. Die zijn hier bewust niet benaderd
    of geschat.

Gebieden: de gemeenten van de Iv3-laag, hun provincies (CBS en DUO; afgeleid
uit de provincie per gemeente in data/iv3/index.json),
de GGD-regio van elke gemeente (GGD-monitor) en Nederland. Voor Regio
Amersfoort en voor gemeenten van dezelfde omvang bestaat geen eigen cijfer; de
pagina toont daarvoor de mediaan van de leden. Alleen de standaardbibliotheek.
"""
import argparse
import copy
import csv
import io
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_jeugd_cbs import (ODATA, alle_rijen, duiding, get_json, iv3_gemeenten,  # noqa: E402
                             naar_tekst, perioden_meta, schoon)

WORTEL = Path(__file__).parent.parent
UIT = WORTEL / "data" / "jeugd" / "signalen.json"
FIX = WORTEL / "scripts" / "fixtures" / "jeugd" / "signalen"
FIXTURE_GEBIEDEN = ["GM0351", "GM0307", "PV26", "NL01"]
# Alle provincies; welke er meegaan volgt uit de gemeenten van de Iv3-laag
# (provincies_van), zodat een gemeente buiten Utrecht haar eigen provincie
# als vergelijking krijgt.
ALLE_PROVINCIES = {"Groningen": "PV20", "Fryslân": "PV21", "Drenthe": "PV22", "Overijssel": "PV23",
                   "Flevoland": "PV24", "Gelderland": "PV25", "Utrecht": "PV26",
                   "Noord-Holland": "PV27", "Zuid-Holland": "PV28", "Zeeland": "PV29",
                   "Noord-Brabant": "PV30", "Limburg": "PV31"}


def provincies_van(gemeenten: list[dict]) -> dict[str, str]:
    """PV-code → 'Provincie X' voor elke provincie met een gemeente in de selectie."""
    uit = {}
    for g in gemeenten:
        code = ALLE_PROVINCIES.get(g.get("provincie") or "")
        if code:
            uit[code] = f"Provincie {g['provincie']}"
    return dict(sorted(uit.items()))

# Per tabel: de naam van de regiodimensie (die verschilt), het filter dat één
# rij per gebied en periode overlaat, en welke kolom welke indicator wordt.
TABELLEN = {
    "86454NED": dict(
        geo="RegioS", filter="PersoonsEnHuishoudenskenmerken eq 'T009002'",
        indicatoren={"armoede": "KinderenArmRelatief_4",
                     "armoede_langdurig": "KinderenLangdurigArmRelatief_5"}),
    "84780NED": dict(
        geo="Regiokenmerken", filter="Geslacht eq 'T001038'",
        indicatoren={"vsv": "VoortijdigSchoolverlatersPercentage_4",
                     "vsv_aantal": "VoortijdigSchoolverlaters_2"}),
    "85655NED": dict(
        geo="Woongemeente",
        filter="startswith(Geslacht,'T001038') and (startswith(Leeftijd,'52020') "
               "or startswith(Leeftijd,'53103'))",
        # Per leeftijdsgroep een eigen indicator; zie verwerk().
        indicatoren={"verdachten": "TotaalVerdachtenVanMisdrijven_8"},
        splits=("Leeftijd", {"52020": "verdachten_12_18", "53103": "verdachten_18_23"})),
}
PROCENTEN = {"armoede", "armoede_langdurig", "vsv"}

# ── DUO: verzuim ─────────────────────────────────────────────────────────────
DUO = "https://www.duo.nl/open_onderwijsdata"
DUO_PAGINAS = {
    "gemeenten": f"{DUO}/onderwijs-algemeen/verzuim/verzuim-gemeente.jsp",
    "provincie": f"{DUO}/onderwijs-algemeen/verzuim/verzuim-provincie.jsp",
    "landelijk": f"{DUO}/onderwijs-algemeen/verzuim/verzuim-landelijk.jsp",
}
DUO_LINKS = {
    "gemeenten": re.compile(r'href="(/open_onderwijsdata/images/verzuim-per-gemeente-(\d{4}-\d{4})\.csv)"'),
    "provincie": re.compile(r'href="(/open_onderwijsdata/images/verzuim-per-provincie-(\d{4}-\d{4})\.xlsx)"'),
    "landelijk": re.compile(
        r'href="(/open_onderwijsdata/images/verzuim-landelijk-\d{4}-\d{4}-tot-en-met-(\d{4}-\d{4})\.xlsx)"'),
}
# DUO zette onder de naam van het provinciebestand 2020-2021 het gemeentebestand.
# Dat jaar slaan we voor de provincie over; elk ander afwijkend bestand stopt de run.
DUO_PROVINCIE_OVERSLAAN = {"2020-2021"}
DUO_KOLOMMEN = {
    "noemer": "Gemeenteopgave leer- en kwalificatie- plichtige leerlingen",
    "verzuim_absoluut": "Absoluut Verzuim totaal",
    "verzuim_relatief": "Relatief Verzuim totaal",
}
# DUO schrijft de provincienaam voluit; Friesland ook als 'Friesland'.
DUO_PROVINCIES = {**ALLE_PROVINCIES, "Friesland": "PV21"}

# ── GGD-monitor ──────────────────────────────────────────────────────────────
DERDEN = "https://dataderden.cbs.nl/ODataApi/odata"
GGD_TABELLEN = {
    "20381NED": dict(groep="ggd_jeugd", filter=None, indicatoren={
        "ggd_gezondheid": "ErvarenGezondheidZeerGoed_1",
        "ggd_gepest": "GepestOpSchoolMinstens1Keer_4",
        "ggd_bingedrinken": "k_5MeerDrankjes1GelegenhAfg4Wkn_7"}),
    "50140NED": dict(groep="ggd_jongvolwassenen", filter="Persoonskenmerken eq 'T009002'",
                     indicatoren={
        "ggd_mentaal": "GoedErvarenMentaleGezondheid_12",
        "ggd_stress": "HeelVaakGestrest_21",
        "ggd_rondkomen": "MoeiteMetRondkomen_1"}),
}
# Bij welke periodenlijst (metadata.perioden) een indicator hoort.
GROEPEN = {"armoede": "armoede", "armoede_langdurig": "armoede", "vsv": "vsv",
           "vsv_aantal": "vsv", "verdachten_12_18": "verdachten", "verdachten_18_23": "verdachten",
           "verzuim_relatief": "verzuim", "verzuim_absoluut": "verzuim",
           **{i: s["groep"] for s in GGD_TABELLEN.values() for i in s["indicatoren"]}}
GGD_MARGES = {"MW00000": "waarde", "MOG0095": "onder", "MBG0095": "boven"}
GEBIEDEN_TABEL = "85755NED"  # Gebieden in Nederland 2024: de GGD-regio per gemeente

LET_OP = (
    "Signalen over de omgeving waarin kinderen opgroeien, geen verklaring voor het "
    "jeugdzorggebruik. Niet optellen en niet tot één score samenvoegen: het zijn "
    "tellingen en metingen met een eigen leeftijdsgroep en een eigen jaar. Bij kleine gemeenten "
    "verspringt een cijfer door enkele jongeren; een lege cel is niet gepubliceerd en "
    "betekent niet nul."
)


def haal(tabel: str, codes: list[str]) -> dict:
    spec = TABELLEN[tabel]
    info = get_json(f"{ODATA}/{tabel}/TableInfos")["value"][0]
    perioden = get_json(f"{ODATA}/{tabel}/Perioden")["value"]
    rijen: list[dict] = []
    for i in range(0, len(codes), 10):
        regio = " or ".join(f"startswith({spec['geo']},'{c}')" for c in codes[i:i + 10])
        rijen += alle_rijen(f"{ODATA}/{tabel}/TypedDataSet?$filter=({regio}) and {spec['filter']}")
    return {"tabel": tabel,
            "info": {k: info.get(k) for k in ("Title", "Modified", "Period")},
            "perioden": [{"Key": p["Key"], "Title": p["Title"], "Status": p.get("Status")}
                         for p in perioden],
            "rijen": rijen}


# ── DUO ophalen en lezen ─────────────────────────────────────────────────────

def get_bytes(url: str, pogingen: int = 4) -> bytes:
    for n in range(1, pogingen + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "begrotingsblik/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as exc:  # noqa: BLE001 — netwerk, opnieuw proberen
            print(f"  [waarschuwing] poging {n}/{pogingen} mislukt: {exc}")
            if n == pogingen:
                raise
            time.sleep(2 ** n)
    return b""


def duo_links(soort: str, html: str) -> dict[str, str]:
    """Schooljaar → bestands-URL, zoals de DUO-pagina ze vandaag aanbiedt."""
    links = {jaar: "https://www.duo.nl" + pad for pad, jaar in DUO_LINKS[soort].findall(html)}
    if not links:
        raise SystemExit(f"DUO {soort}: geen bestanden gevonden op {DUO_PAGINAS[soort]}; "
                         "heeft DUO de pagina omgebouwd?")
    return dict(sorted(links.items()))


def haal_duo() -> dict:
    uit: dict = {"gemeenten": {}, "provincie": {}, "landelijk": b""}
    for soort, pagina in DUO_PAGINAS.items():
        links = duo_links(soort, get_bytes(pagina).decode("utf-8", "replace"))
        if soort == "landelijk":
            uit["landelijk"] = get_bytes(links[max(links)])
            continue
        for jaar, url in links.items():
            if soort == "provincie" and jaar in DUO_PROVINCIE_OVERSLAAN:
                continue
            print(f"  DUO {soort} {jaar}")
            uit[soort][jaar] = get_bytes(url)
    return uit


NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def xlsx_rijen(rauw: bytes) -> list[dict[str, str]]:
    """Het eerste blad als lijst van {kolomletter: tekst}; lege cellen vallen weg."""
    try:
        z = zipfile.ZipFile(io.BytesIO(rauw))
    except zipfile.BadZipFile:
        raise SystemExit("DUO: bestand is geen xlsx (een foutpagina of ander formaat?)") from None
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        ss = ["".join(x.text or "" for x in si.iter(f"{NS}t"))
              for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{NS}si")]
    uit = []
    for rij in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(f"{NS}row"):
        cellen = {}
        for c in rij.iter(f"{NS}c"):
            v = c.find(f"{NS}v")
            if v is None or v.text is None:
                continue
            letter = re.match(r"[A-Z]+", c.get("r") or "")
            if letter:
                cellen[letter.group()] = (ss[int(v.text)] if c.get("t") == "s" else v.text).strip()
        if cellen:
            uit.append(cellen)
    return uit


def _kop(tekst: str) -> str:
    """DUO zet regeleinden en dubbele spaties in de kolomkoppen."""
    return re.sub(r"\s+", " ", tekst).strip()


def _telling(tekst: str, waar: str) -> int | None:
    """Een lege cel is 'kleiner dan 5' (DUO maskeert die): null, geen nul."""
    t = (tekst or "").strip()
    if t == "" or t.lower() in {"kleiner dan 5", "<5"}:
        return None
    if not re.fullmatch(r"\d+", t):
        raise SystemExit(f"DUO {waar}: '{tekst}' is geen aantal")
    return int(t)


def _schooljaar(jaar: str) -> str:
    """DUO '2024-2025' → de CBS-sleutel '2024SJ00' die vsv ook gebruikt."""
    a, b = jaar.split("-")
    if int(b) != int(a) + 1:
        raise SystemExit(f"DUO: '{jaar}' is geen schooljaar")
    return f"{a}SJ00"


def _per_duizend(teller: int | None, noemer: int, waar: str) -> float | None:
    if noemer <= 0:
        raise SystemExit(f"DUO {waar}: geen leerplichtigen ({noemer})")
    if teller is None:
        return None
    if teller > noemer:
        raise SystemExit(f"DUO {waar}: meer verzuim ({teller}) dan leerplichtigen ({noemer})")
    return round(teller / noemer * 1000, 1)


def verwerk_duo(duo: dict, codes: set[str]) -> dict[str, dict[str, dict[str, float | None]]]:
    """Per gebied en indicator: schooljaar → per 1.000 leerplichtigen."""
    uit: dict = {}

    def zet(code, naam, jaar, v):
        cel = uit.setdefault(code, {}).setdefault(naam, {})
        if jaar in cel:
            raise SystemExit(f"DUO: twee waarden voor {code} {naam} {jaar}")
        cel[jaar] = v

    for jaar, rauw in duo["gemeenten"].items():
        rijen = list(csv.reader(io.StringIO(rauw.decode("cp1252")), delimiter=";"))
        kop = [_kop(k) for k in rijen[0]]
        ontbreekt = [k for k in ("Schooljaar", "Gemeentecode", *DUO_KOLOMMEN.values()) if k not in kop]
        if ontbreekt:
            raise SystemExit(f"DUO gemeenten {jaar}: kolommen ontbreken: {', '.join(ontbreekt)}")
        i = {k: kop.index(k) for k in ("Schooljaar", "Gemeentecode", *DUO_KOLOMMEN.values())}
        for r in rijen[1:]:
            if not any(r):
                continue
            if r[i["Schooljaar"]] != jaar:
                raise SystemExit(f"DUO gemeenten {jaar}: rij met schooljaar '{r[i['Schooljaar']]}'")
            code = "GM" + r[i["Gemeentecode"]].zfill(4)
            if code not in codes:
                continue
            noemer = _telling(r[i[DUO_KOLOMMEN["noemer"]]], f"{jaar} {code} noemer")
            if noemer is None:
                raise SystemExit(f"DUO {jaar} {code}: geen aantal leerplichtigen")
            for naam in ("verzuim_relatief", "verzuim_absoluut"):
                n = _telling(r[i[DUO_KOLOMMEN[naam]]], f"{jaar} {code} {naam}")
                zet(code, naam, _schooljaar(jaar), _per_duizend(n, noemer, f"{jaar} {code}"))

    for jaar, rauw in duo["provincie"].items():
        rijen = xlsx_rijen(rauw)
        kopi = next((n for n, r in enumerate(rijen) if _kop(r.get("B", "")) == "Provincienaam"), None)
        if kopi is None:
            raise SystemExit(f"DUO provincie {jaar}: geen kolom 'Provincienaam'; is dit wel het "
                             "provinciebestand?")
        kop = {_kop(v): k for k, v in rijen[kopi].items()}
        want = {"noemer": "Gemeenteopgaven leer- en kwalificatie- plichtige leerlingen",
                "verzuim_absoluut": "Absoluut Verzuim totaal",
                "verzuim_relatief": "Relatief Verzuim totaal"}
        ontbreekt = [v for v in want.values() if v not in kop]
        if ontbreekt:
            raise SystemExit(f"DUO provincie {jaar}: kolommen ontbreken: {', '.join(ontbreekt)}")
        for r in rijen[kopi + 1:]:
            code = DUO_PROVINCIES.get(r.get("B", ""))
            if code is None or code not in codes:
                continue
            noemer = _telling(r.get(kop[want["noemer"]], ""), f"provincie {jaar} noemer")
            if noemer is None:
                raise SystemExit(f"DUO provincie {jaar}: geen aantal leerplichtigen")
            for naam in ("verzuim_relatief", "verzuim_absoluut"):
                n = _telling(r.get(kop[want[naam]], ""), f"provincie {jaar} {naam}")
                zet(code, naam, _schooljaar(jaar), _per_duizend(n, noemer, f"provincie {jaar}"))

    rijen = xlsx_rijen(duo["landelijk"])
    kop = {_kop(v): k for k, v in rijen[0].items()}
    want = {"noemer": "Gemeenteopgaven leer- en kwalificatie- plichtige leerlingen",
            "verzuim_absoluut": "Absoluut Verzuim totaal", "verzuim_relatief": "Relatief Verzuim totaal"}
    ontbreekt = [v for v in want.values() if v not in kop]
    if _kop(rijen[0].get("A", "")) != "Schooljaar" or ontbreekt:
        raise SystemExit(f"DUO landelijk: onverwachte kop ({', '.join(ontbreekt) or 'Schooljaar'})")
    for r in rijen[1:]:
        jaar = r.get("A", "")
        # Alleen de schooljaren waarvoor er ook gemeentecijfers zijn.
        if not re.fullmatch(r"\d{4}-\d{4}", jaar) or jaar not in duo["gemeenten"]:
            continue
        noemer = _telling(r.get(kop[want["noemer"]], ""), f"landelijk {jaar} noemer")
        if noemer is None:
            raise SystemExit(f"DUO landelijk {jaar}: geen aantal leerplichtigen")
        for naam in ("verzuim_relatief", "verzuim_absoluut"):
            n = _telling(r.get(kop[want[naam]], ""), f"landelijk {jaar} {naam}")
            zet("NL01", naam, _schooljaar(jaar), _per_duizend(n, noemer, f"landelijk {jaar}"))
    if "NL01" not in uit:
        raise SystemExit("DUO landelijk: geen enkel schooljaar gelezen")
    return uit


def duo_perioden(duo: dict) -> list[dict]:
    jaren = sorted({*duo["gemeenten"], *duo["provincie"]})
    return [{"code": _schooljaar(j), "label": f"{j[:4]}/'{j[7:]}", "status": "definitief"}
            for j in jaren]


# ── GGD ophalen en lezen ─────────────────────────────────────────────────────

def haal_ggd_regios(codes: list[str]) -> list[dict]:
    """Per gemeente de GGD-regio volgens het CBS (Gebieden in Nederland 2024)."""
    rijen: list[dict] = []
    for i in range(0, len(codes), 10):
        regio = " or ".join(f"startswith(RegioS,'{c}')" for c in codes[i:i + 10])
        rijen += alle_rijen(f"{ODATA}/{GEBIEDEN_TABEL}/TypedDataSet?$filter=({regio})"
                            "&$select=RegioS,Code_16,Naam_17")
    return rijen


def ggd_van(rijen: list[dict]) -> dict[str, tuple[str, str]]:
    uit = {}
    for r in rijen:
        code, naam = (r.get("Code_16") or "").strip(), (r.get("Naam_17") or "").strip()
        if not code.startswith("GG"):
            raise SystemExit(f"{GEBIEDEN_TABEL}: geen GGD-regio voor {r['RegioS'].strip()}")
        uit[r["RegioS"].strip()] = (code, naam)
    return uit


def haal_ggd(tabel: str, codes: list[str]) -> dict:
    spec = GGD_TABELLEN[tabel]
    info = get_json(f"{DERDEN}/{tabel}/TableInfos")["value"][0]
    rijen: list[dict] = []
    for i in range(0, len(codes), 10):
        regio = " or ".join(f"startswith(RegioS,'{c}')" for c in codes[i:i + 10])
        f = f"({regio})" + (f" and {spec['filter']}" if spec["filter"] else "")
        rijen += alle_rijen(f"{DERDEN}/{tabel}/TypedDataSet?$filter={f}")
    return {"tabel": tabel, "info": {k: info.get(k) for k in ("Title", "Modified", "Period")},
            "rijen": rijen}


def verwerk_ggd(ruw: dict[str, dict], codes: set[str]) -> tuple[dict, dict]:
    """(reeksen, intervallen) per gebied; één meting per editie."""
    reeks: dict = {}
    interval: dict = {}
    for tabel, spec in GGD_TABELLEN.items():
        r = ruw[tabel]
        if not r["rijen"]:
            raise SystemExit(f"{tabel}: geen rijen ontvangen")
        ontbreekt = [k for k in ("RegioS", "Marges", *spec["indicatoren"].values())
                     if k not in r["rijen"][0]]
        if ontbreekt:
            raise SystemExit(f"{tabel}: kolommen ontbreken: {', '.join(ontbreekt)}")
        periode = ggd_periode(r)
        per: dict = {}
        for rij in r["rijen"]:
            code = rij["RegioS"].strip()
            if code not in codes:
                continue
            marge = GGD_MARGES.get(rij["Marges"].strip())
            if marge is None:
                raise SystemExit(f"{tabel}: onbekende marge '{rij['Marges']}'")
            if "Perioden" in rij and rij["Perioden"] != periode:
                raise SystemExit(f"{tabel}: onverwachte periode {rij['Perioden']}")
            sleutel = (code, marge)
            if sleutel in per:
                raise SystemExit(f"{tabel}: twee rijen voor {sleutel}; het filter laat meer over")
            per[sleutel] = rij
        for (code, marge), rij in per.items():
            if marge != "waarde":
                continue
            for naam, kolom in spec["indicatoren"].items():
                v = schoon(rij[kolom])
                lo = schoon(per.get((code, "onder"), {}).get(kolom))
                hi = schoon(per.get((code, "boven"), {}).get(kolom))
                for x in (v, lo, hi):
                    if x is not None and not 0 <= x <= 100:
                        raise SystemExit(f"{tabel} {code} {naam}: {x}% kan niet")
                if v is not None and lo is not None and hi is not None and not lo <= v <= hi:
                    raise SystemExit(f"{tabel} {code} {naam}: {v} valt buiten [{lo}, {hi}]")
                reeks.setdefault(code, {}).setdefault(naam, {})[periode] = v
                if v is not None and lo is not None and hi is not None:
                    interval.setdefault(code, {}).setdefault(naam, {})[periode] = [lo, hi]
    return reeks, interval


def ggd_periode(r: dict) -> str:
    """De editie als jaarsleutel; 50140NED heeft geen periodedimensie."""
    jaren = {x["Perioden"] for x in r["rijen"] if "Perioden" in x}
    if len(jaren) > 1:
        raise SystemExit(f"{r['tabel']}: meer dan één editie ({', '.join(sorted(jaren))})")
    if jaren:
        return jaren.pop()
    p = (r["info"].get("Period") or "").strip()
    if not re.fullmatch(r"\d{4}", p):
        raise SystemExit(f"{r['tabel']}: onduidelijke periode '{p}'")
    return f"{p}JJ00"


def verwerk(ruw: dict[str, dict], namen: dict[str, str]) -> dict:
    uit: dict = {}
    for tabel in TABELLEN:
        r = ruw[tabel]
        spec = TABELLEN[tabel]
        if not r["rijen"]:
            raise SystemExit(f"{tabel}: geen rijen ontvangen")
        ontbreekt = [k for k in (spec["geo"], *spec["indicatoren"].values())
                     if k not in r["rijen"][0]]
        if ontbreekt:
            raise SystemExit(f"{tabel}: kolommen ontbreken (CBS heeft de tabel gewijzigd?): "
                             f"{', '.join(ontbreekt)}")
        gezien: set[tuple] = set()
        for rij in r["rijen"]:
            code = rij[spec["geo"]].strip()
            if code not in namen:
                continue
            for naam, kolom in spec["indicatoren"].items():
                if "splits" in spec:
                    dim, kaart = spec["splits"]
                    naam = kaart.get(rij[dim].strip())
                    if naam is None:
                        raise SystemExit(f"{tabel}: onverwachte {dim} '{rij[dim]}'")
                sleutel = (code, naam, rij["Perioden"])
                if sleutel in gezien:
                    raise SystemExit(f"{tabel}: twee rijen voor {sleutel}; het filter laat "
                                     "meer dan één rij per gebied en periode over")
                gezien.add(sleutel)
                v = schoon(rij[kolom])
                if naam in PROCENTEN and v is not None and not 0 <= v <= 100:
                    raise SystemExit(f"{tabel} {code} {rij['Perioden']} {naam}: {v}% kan niet")
                if v is not None and v < 0:
                    raise SystemExit(f"{tabel} {code} {rij['Perioden']} {naam}: negatief ({v})")
                g = uit.setdefault(code, {"naam": namen[code],
                                          "soort": {"NL": "land", "PV": "provincie"}.get(
                                              code[:2], "gemeente"),
                                          "reeks": {}})
                g["reeks"].setdefault(naam, {})[rij["Perioden"]] = v
    return uit


def velden(ruw: dict[str, dict]) -> dict:
    def pd(t):
        return ruw[t]["info"].get("Period") or ""
    return {
        "armoede": {"label": "Kinderen in armoede", "duiding": duiding(
            "Het aandeel kinderen tot 18 jaar dat opgroeit in een huishouden met een inkomen "
            "onder de armoedegrens.",
            "Berekend door het CBS uit de inkomens- en vermogensgegevens van alle huishoudens.",
            "% van de kinderen", pd("86454NED"), "cbs_86454",
            "De armoededefinitie is in 2024 herzien door CBS, SCP en Nibud; deze tabel gebruikt de "
            "nieuwe definitie voor de hele reeks.")},
        "armoede_langdurig": {"label": "Kinderen langdurig in armoede", "duiding": duiding(
            "Het aandeel kinderen dat ten minste drie jaar achtereen in armoede leeft.",
            "Als hierboven, over drie opeenvolgende jaren.",
            "% van de kinderen", pd("86454NED"), "cbs_86454",
            "Bij kleine gemeenten vaak niet gepubliceerd.")},
        "vsv": {"label": "Voortijdig schoolverlaters", "duiding": duiding(
            "Het aandeel jongeren van 12 tot 23 jaar dat in een schooljaar het onderwijs verlaat "
            "zonder startkwalificatie (havo, vwo of mbo-2).",
            "Geteld door het CBS uit de onderwijsregisters, naar de gemeente waar de jongere woont.",
            "% van de leerlingen", pd("84780NED"), "cbs_84780",
            "Het CBS rondt het percentage af op hele procenten en het aantal op tientallen; in een "
            "kleine gemeente is het verschil tussen 1% en 2% enkele jongeren.")},
        "vsv_aantal": {"label": "Voortijdig schoolverlaters (aantal)", "duiding": duiding(
            "Het aantal voortijdig schoolverlaters in het schooljaar.",
            "Als hierboven.", "jongeren, afgerond op tientallen", pd("84780NED"), "cbs_84780")},
        "verdachten_12_18": {"label": "Verdachten 12 tot 18 jaar", "duiding": duiding(
            "Het aantal jongeren van 12 tot 18 jaar dat door de politie als verdachte van een "
            "misdrijf is geregistreerd, per 10.000 leeftijdgenoten in de gemeente.",
            "Geteld uit de politieregistratie, naar woongemeente; elke jongere telt één keer per jaar.",
            "per 10.000 inwoners van 12 tot 18 jaar", pd("85655NED"), "cbs_85655",
            "Verdacht is niet veroordeeld. Het cijfer hangt ook af van de inzet en "
            "registratie van de politie.")},
        "verdachten_18_23": {"label": "Verdachten 18 tot 23 jaar", "duiding": duiding(
            "Als hierboven, voor jongvolwassenen van 18 tot 23 jaar.",
            "Geteld uit de politieregistratie, naar woongemeente.",
            "per 10.000 inwoners van 18 tot 23 jaar", pd("85655NED"), "cbs_85655",
            "Verdacht is niet veroordeeld.")},
        **velden_duo(), **velden_ggd(ruw),
    }


DUO_LET_OP = ("Dit zijn meldingen die scholen bij de leerplichtambtenaar doen en die de gemeente "
              "aan DUO doorgeeft. Een gemeente die strenger meldt of beter registreert, scoort "
              "hoger zonder dat er meer verzuimd wordt. Aantallen onder de 5 publiceert DUO niet.")


def velden_duo() -> dict:
    bron = "duo_verzuim"
    return {
        "verzuim_relatief": {"label": "Relatief verzuim", "duiding": duiding(
            "Meldingen van relatief verzuim per 1.000 leerplichtige en kwalificatieplichtige "
            "leerlingen die in de gemeente wonen: een ingeschreven leerling die ongeoorloofd "
            "afwezig is.",
            "DUO telt de meldingen in het verzuimregister en deelt door het aantal leerplichtigen "
            "dat de gemeente zelf opgeeft (DUO's eigen kolom).",
            "meldingen per 1.000 leerplichtigen", "schooljaar", bron, DUO_LET_OP)},
        "verzuim_absoluut": {"label": "Absoluut verzuim", "duiding": duiding(
            "Leerplichtige kinderen per 1.000 die nergens op school staan ingeschreven.",
            "Als hierboven.", "per 1.000 leerplichtigen", "schooljaar", bron,
            DUO_LET_OP + " Bij een kleine gemeente is dit cijfer daarom vaak leeg.")},
    }


GGD_LET_OP = ("Een vragenlijst onder een steekproef, geen telling. Bij een kleine gemeente is "
              "de onzekerheid groot: valt het cijfer van de regio of Nederland binnen het "
              "95%-interval van de gemeente, dan is er geen aantoonbaar verschil.")


def velden_ggd(ruw: dict) -> dict:
    def pd(t):
        return (ruw.get("ggd", {}).get(t, {}).get("info") or {}).get("Period") or ""
    j = ("Leerlingen in klas 2 en 4 van het voortgezet onderwijs die in de gemeente wonen, "
         "Gezondheidsmonitor Jeugd van GGD'en en RIVM. ")
    v = "Jongvolwassenen van 16 tot 26 jaar, Gezondheidsmonitor Jongvolwassenen van GGD'en en RIVM. "
    return {
        "ggd_gezondheid": {"label": "Ervaren gezondheid (zeer) goed", "duiding": duiding(
            j + "Het aandeel dat de eigen gezondheid als goed of zeer goed beoordeelt.",
            "Uit de vragenlijst, gewogen naar leeftijd, geslacht en schoolsoort door de GGD.",
            "% van de leerlingen", pd("20381NED"), "ggd_jeugd", GGD_LET_OP)},
        "ggd_gepest": {"label": "Gepest op school", "duiding": duiding(
            j + "Het aandeel dat de afgelopen drie maanden minstens één keer op school is gepest.",
            "Uit de vragenlijst, gewogen door de GGD.",
            "% van de leerlingen", pd("20381NED"), "ggd_jeugd", GGD_LET_OP)},
        "ggd_bingedrinken": {"label": "Bingedrinken", "duiding": duiding(
            j + "Het aandeel dat de afgelopen vier weken bij één gelegenheid vijf of meer "
                "drankjes heeft gedronken.",
            "Uit de vragenlijst, gewogen door de GGD.",
            "% van de leerlingen", pd("20381NED"), "ggd_jeugd", GGD_LET_OP)},
        "ggd_mentaal": {"label": "Goed ervaren mentale gezondheid", "duiding": duiding(
            v + "Het aandeel dat de eigen mentale gezondheid als goed beoordeelt.",
            "Uit de vragenlijst, gewogen door de GGD.",
            "% van de jongvolwassenen", pd("50140NED"), "ggd_jongvolwassenen", GGD_LET_OP)},
        "ggd_stress": {"label": "(Heel) vaak gestrest", "duiding": duiding(
            v + "Het aandeel dat zich de afgelopen vier weken vaak of heel vaak gestrest voelde.",
            "Uit de vragenlijst, gewogen door de GGD.",
            "% van de jongvolwassenen", pd("50140NED"), "ggd_jongvolwassenen", GGD_LET_OP)},
        "ggd_rondkomen": {"label": "Moeite met rondkomen", "duiding": duiding(
            v + "Het aandeel dat moeite heeft om met het eigen inkomen rond te komen.",
            "Uit de vragenlijst, gewogen door de GGD.",
            "% van de jongvolwassenen", pd("50140NED"), "ggd_jongvolwassenen", GGD_LET_OP)},
    }


def bouw(ruw: dict[str, dict], gemeenten: list[dict], herkomst: str) -> dict:
    namen = {g["code"]: g["naam"].removesuffix(" (gemeente)") for g in gemeenten}
    namen["NL01"] = "Nederland"
    namen.update(provincies_van(gemeenten))
    gebieden = verwerk(ruw, namen)
    ggd_regio = {k: v for k, v in ggd_van(ruw["ggdregios"]).items() if k in namen}
    ggd_namen = {c: n for c, n in ggd_regio.values()}
    alle = {**namen, **ggd_namen}

    def gebied(code):
        soort = {"NL": "land", "PV": "provincie", "GG": "ggd"}.get(code[:2], "gemeente")
        return gebieden.setdefault(code, {"naam": alle[code], "soort": soort, "reeks": {}})

    for code, reeksen in verwerk_duo(ruw["duo"], set(namen)).items():
        gebied(code)["reeks"].update(reeksen)
    reeks, interval = verwerk_ggd(ruw["ggd"], set(alle))
    for code, reeksen in reeks.items():
        gebied(code)["reeks"].update(reeksen)
    for code, iv in interval.items():
        gebied(code)["interval"] = iv
    for code, (gg, _naam) in ggd_regio.items():
        if code in gebieden and gg in gebieden:
            gebieden[code]["ggdregio"] = gg
    return {
        "schema": "jeugd-signalen/1",
        "metadata": {
            "gegenereerd_op": datetime.now(timezone.utc).date().isoformat(),
            "bron": "CBS: armoede van kinderen (86454NED), voortijdig schoolverlaters (84780NED) "
                    "en verdachten naar leeftijd (85655NED); DUO: verzuim per gemeente; GGD'en en "
                    "RIVM: Gezondheidsmonitor Jeugd 2023 (20381NED) en Jongvolwassenen 2024 "
                    "(50140NED)",
            "herkomst": herkomst,
            "toelichting": "Openbare signalen per gemeente over de omgeving waarin kinderen "
                           "opgroeien: kinderarmoede, voortijdig schoolverlaten, jonge verdachten, "
                           "schoolverzuim en de gezondheid van jongeren volgens de GGD.",
            "let_op": LET_OP,
            "cbs_gewijzigd": {t: (r["info"].get("Modified") or "")[:10]
                              for t, r in [*((t, ruw[t]) for t in TABELLEN), *ruw["ggd"].items()]},
            "perioden": {"armoede": perioden_meta(ruw["86454NED"]),
                         "vsv": perioden_meta(ruw["84780NED"]),
                         "verdachten": perioden_meta(ruw["85655NED"]),
                         "verzuim": duo_perioden(ruw["duo"]),
                         **{s["groep"]: [{"code": ggd_periode(ruw["ggd"][t]),
                                          "label": ggd_periode(ruw["ggd"][t])[:4],
                                          "status": "definitief"}]
                            for t, s in GGD_TABELLEN.items()}},
            "velden": {k: {**v, "groep": GROEPEN[k]} for k, v in velden(ruw).items()},
        },
        "gebieden": dict(sorted(gebieden.items())),
    }


def schrijf(data: dict, toon: bool) -> None:
    UIT.parent.mkdir(parents=True, exist_ok=True)
    tekst = naar_tekst(data)
    assert json.loads(tekst) == data
    UIT.write_text(tekst, encoding="utf-8")
    print(f"{UIT.relative_to(WORTEL)} geschreven ({UIT.stat().st_size // 1024} kB, "
          f"{len(data['gebieden'])} gebieden)")
    if toon:
        for code in ("GM0351", "NL01"):
            g = data["gebieden"].get(code)
            if g:
                print(g["naam"], {k: list(v.items())[-1] for k, v in g["reeks"].items()})


FIXTURE_GGD = ["GG2514"]


def lees_fixtures() -> dict:
    ruw: dict = {t: json.loads((FIX / f"{t}.json").read_text(encoding="utf-8")) for t in TABELLEN}
    ruw["ggd"] = {t: json.loads((FIX / f"{t}.json").read_text(encoding="utf-8"))
                  for t in GGD_TABELLEN}
    ruw["ggdregios"] = json.loads((FIX / f"{GEBIEDEN_TABEL}-ggd.json").read_text(encoding="utf-8"))
    d = FIX / "duo"
    ruw["duo"] = {
        "gemeenten": {f.stem.removeprefix("gemeenten-"): f.read_bytes()
                      for f in sorted(d.glob("gemeenten-*.csv"))},
        "provincie": {f.stem.removeprefix("provincie-"): f.read_bytes()
                      for f in sorted(d.glob("provincie-*.xlsx"))},
        "landelijk": (d / "landelijk.xlsx").read_bytes(),
    }
    return ruw


def bewaar_fixtures(ruw: dict) -> None:
    FIX.mkdir(parents=True, exist_ok=True)
    for t in TABELLEN:
        r = ruw[t]
        geo = TABELLEN[t]["geo"]
        sub = {**r, "rijen": [x for x in r["rijen"] if x[geo].strip() in FIXTURE_GEBIEDEN]}
        (FIX / f"{t}.json").write_text(json.dumps(sub, ensure_ascii=False) + "\n", encoding="utf-8")
    for t, r in ruw["ggd"].items():
        wil = {*FIXTURE_GEBIEDEN, *FIXTURE_GGD}
        sub = {**r, "rijen": [x for x in r["rijen"] if x["RegioS"].strip() in wil]}
        (FIX / f"{t}.json").write_text(json.dumps(sub, ensure_ascii=False) + "\n", encoding="utf-8")
    sub = [x for x in ruw["ggdregios"] if x["RegioS"].strip() in FIXTURE_GEBIEDEN]
    (FIX / f"{GEBIEDEN_TABEL}-ggd.json").write_text(json.dumps(sub, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
    d = FIX / "duo"
    d.mkdir(exist_ok=True)
    gem = {c[2:] for c in FIXTURE_GEBIEDEN if c.startswith("GM")}
    for jaar, rauw in ruw["duo"]["gemeenten"].items():
        regels = rauw.decode("cp1252").splitlines(keepends=True)
        sub = [regels[0]] + [r for r in regels[1:] if r.split(";")[2:3] and r.split(";")[2] in gem]
        (d / f"gemeenten-{jaar}.csv").write_bytes("".join(sub).encode("cp1252"))
    for jaar, rauw in ruw["duo"]["provincie"].items():
        (d / f"provincie-{jaar}.xlsx").write_bytes(rauw)
    (d / "landelijk.xlsx").write_bytes(ruw["duo"]["landelijk"])
    print(f"fixtures geschreven in {FIX.relative_to(WORTEL)}")


def zelftest() -> None:
    ruw = lees_fixtures()
    gemeenten = [g for g in iv3_gemeenten() if g["code"] in FIXTURE_GEBIEDEN]
    d = bouw(ruw, gemeenten, "fixtures")
    w = d["gebieden"]["GM0351"]["reeks"]
    # Harde getallen uit de CBS-tabellen, opgehaald op 27 november 2026.
    assert w["armoede"]["2018JJ00"] == 4.6 and w["armoede"]["2025JJ00"] == 1.1, w["armoede"]
    assert w["armoede_langdurig"]["2018JJ00"] is None      # niet gepubliceerd, geen nul
    assert w["vsv"]["2024SJ00"] == 2 and w["vsv_aantal"]["2024SJ00"] == 30, w["vsv"]
    assert w["vsv"]["2014SJ00"] is None
    assert w["verdachten_12_18"]["2024JJ00"] == 53 and w["verdachten_18_23"]["2024JJ00"] == 87
    assert d["gebieden"]["NL01"]["soort"] == "land"
    pv = d["gebieden"]["PV26"]
    assert pv["soort"] == "provincie" and pv["naam"] == "Provincie Utrecht"
    assert pv["reeks"]["armoede"]["2025JJ00"] is not None
    assert set(d["metadata"]["perioden"]) == {"armoede", "vsv", "verdachten", "verzuim",
                                              "ggd_jeugd", "ggd_jongvolwassenen"}
    assert set(d["metadata"]["velden"]) == set(GROEPEN)
    assert all(v["groep"] in d["metadata"]["perioden"] for v in d["metadata"]["velden"].values())
    # DUO: 49 meldingen relatief verzuim op 2.458 leerplichtigen (2024-2025).
    assert w["verzuim_relatief"]["2024SJ00"] == 19.9, w["verzuim_relatief"]
    assert w["verzuim_relatief"]["2020SJ00"] == 7.0       # 17 op 2.413
    assert w["verzuim_absoluut"]["2024SJ00"] is None      # < 5, gemaskeerd: geen nul
    assert w["verzuim_absoluut"]["2023SJ00"] == 0.0       # echt nul gemeld
    assert pv["reeks"]["verzuim_relatief"]["2024SJ00"] == 27.1     # 5.459 op 201.546
    assert "2020SJ00" not in pv["reeks"]["verzuim_relatief"]       # verkeerd bestand bij DUO
    nl = d["gebieden"]["NL01"]["reeks"]
    assert nl["verzuim_relatief"]["2024SJ00"] == 27.6 and nl["verzuim_absoluut"]["2024SJ00"] == 6.8
    # GGD: Woudenberg in GGD Regio Utrecht, met het 95%-interval.
    gw = d["gebieden"]["GM0351"]
    assert gw["ggdregio"] == "GG2514" and d["gebieden"]["GG2514"]["soort"] == "ggd"
    assert w["ggd_mentaal"]["2024JJ00"] == 57.2 and gw["interval"]["ggd_mentaal"]["2024JJ00"] == [49.3, 65.1]
    assert w["ggd_gezondheid"]["2023JJ00"] == 82.1 and nl["ggd_stress"]["2024JJ00"] == 43.0

    # Vangnetten: een hernoemde kolom, een dubbele rij en een onmogelijk percentage.
    kapot = copy.deepcopy(ruw)
    for rij in kapot["86454NED"]["rijen"]:
        rij["Arm_4"] = rij.pop("KinderenArmRelatief_4")
    _moet_falen(lambda: verwerk(kapot, {"GM0351": "Woudenberg"}), "kolommen ontbreken")
    kapot = copy.deepcopy(ruw)
    kapot["84780NED"]["rijen"].append(dict(kapot["84780NED"]["rijen"][0]))
    _moet_falen(lambda: verwerk(kapot, {"GM0351": "Woudenberg", "GM0307": "Amersfoort",
                                        "NL01": "Nederland"}), "twee rijen")
    kapot = copy.deepcopy(ruw)
    kapot["86454NED"]["rijen"][0]["KinderenArmRelatief_4"] = 140.0
    _moet_falen(lambda: verwerk(kapot, {"GM0351": "Woudenberg", "GM0307": "Amersfoort",
                                        "NL01": "Nederland"}), "kan niet")
    kapot = copy.deepcopy(ruw)
    kapot["ggd"]["50140NED"]["rijen"][0]["GoedErvarenMentaleGezondheid_12"] = 101.0
    _moet_falen(lambda: verwerk_ggd(kapot["ggd"], {"GM0351", "GM0307", "GG2514", "NL01"}), "kan niet")
    # Een xlsx met een andere opbouw onder de naam van het provinciebestand (zoals
    # DUO deed voor 2020-2021), en een foutpagina in plaats van een xlsx.
    duo = {**ruw["duo"], "provincie": {"2020-2021": ruw["duo"]["landelijk"]}}
    _moet_falen(lambda: verwerk_duo(duo, {"PV26"}), "Provincienaam")
    duo = {**ruw["duo"], "provincie": {"2020-2021": b"<html>niet gevonden</html>"}}
    _moet_falen(lambda: verwerk_duo(duo, {"PV26"}), "geen xlsx")
    jaar, rauw = next(iter(ruw["duo"]["gemeenten"].items()))
    duo = {**ruw["duo"], "gemeenten": {jaar: rauw.replace(b"Relatief Verzuim totaal", b"RV")}}
    _moet_falen(lambda: verwerk_duo(duo, {"GM0351"}), "kolommen ontbreken")
    assert duo_links("provincie", 'href="/open_onderwijsdata/images/verzuim-per-provincie-'
                     '2024-2025.xlsx" href="/open_onderwijsdata/images/verzuim-per-provincie-en-'
                     'laatst-gevolgd-onderwijs-2024-2025.xlsx"') == {
        "2024-2025": "https://www.duo.nl/open_onderwijsdata/images/verzuim-per-provincie-2024-2025.xlsx"}
    print("zelftest geslaagd")


def _moet_falen(fn, fragment: str) -> None:
    try:
        fn()
    except SystemExit as e:
        assert fragment in str(e), f"verkeerde fout: {e}"
    else:
        raise AssertionError(f"had moeten falen met '{fragment}'")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--offline", action="store_true", help="schrijf uit de fixtures")
    p.add_argument("--zelftest", action="store_true")
    p.add_argument("--toon", action="store_true")
    p.add_argument("--bewaar-fixtures", action="store_true")
    a = p.parse_args()
    if a.zelftest:
        zelftest()
        return
    gemeenten = iv3_gemeenten()
    if a.offline:
        ruw = lees_fixtures()
        gemeenten = [g for g in gemeenten if g["code"] in FIXTURE_GEBIEDEN]
        herkomst = f"fixtures in {FIX.relative_to(WORTEL)}"
    else:
        codes = [g["code"] for g in gemeenten] + [*provincies_van(gemeenten), "NL01"]
        ruw = {}
        for t in TABELLEN:
            print(f"{t} ophalen voor {len(codes)} gebieden …")
            ruw[t] = haal(t, codes)
        print("DUO verzuim ophalen …")
        ruw["duo"] = haal_duo()
        print(f"{GEBIEDEN_TABEL} (GGD-regio's) ophalen …")
        ruw["ggdregios"] = haal_ggd_regios([g["code"] for g in gemeenten])
        ggd = sorted({c for c, _n in ggd_van(ruw["ggdregios"]).values()})
        ruw["ggd"] = {}
        for t in GGD_TABELLEN:
            print(f"{t} (GGD) ophalen …")
            ruw["ggd"][t] = haal_ggd(t, [g["code"] for g in gemeenten] + ggd + ["NL01"])
        herkomst = ODATA
        if a.bewaar_fixtures:
            bewaar_fixtures(ruw)
    schrijf(bouw(ruw, gemeenten, herkomst), a.toon)


if __name__ == "__main__":
    main()
