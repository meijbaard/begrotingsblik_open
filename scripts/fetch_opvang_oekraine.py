#!/usr/bin/env python3
"""
ETL: Oekraïense ontheemden → data/opvang/oekraine.json

Twee bronnen die elkaar aanvullen en elkaar niet vervangen:

  1. CBS-maatwerk 'Oekraïense vluchtelingen' (xlsx, halfjaarlijks): het aantal
     ingeschreven personen met de Oekraïense nationaliteit per woongemeente,
     met leeftijd, type adresbewoning en huisvesting.
  2. Rijksoverheid, cijfers opvang vluchtelingen uit Oekraïne (csv, ongeveer
     maandelijks): landelijk het aantal ingeschrevenen, de bedden in gebruik
     en de beschikbare bedden.

    python3 scripts/fetch_opvang_oekraine.py --xlsx <url> --peildatum 2025-11-01
    python3 scripts/fetch_opvang_oekraine.py --csv <url>
    python3 scripts/fetch_opvang_oekraine.py --zoek-csv
    python3 scripts/fetch_opvang_oekraine.py --zelftest
    python3 scripts/fetch_opvang_oekraine.py --offline

INSCHRIJVING IS GEEN OPVANGBEZETTING
    Het CBS telt mensen die bij een gemeente in de basisregistratie staan.
    Dat zegt niet of iemand in de gemeentelijke opvang zit, bij particulieren
    woont of zelfstandig huurt — de kolom 'type adresbewoning' benadert dat,
    meer niet. Het landelijke beddencijfer van JenV gaat wél over opvang, maar
    bestaat alleen landelijk. Die twee staan daarom in aparte blokken en
    worden nooit van elkaar afgetrokken.

EN ZEKER GEEN ASIEL
    Oekraïense ontheemden vallen onder de Richtlijn Tijdelijke Bescherming.
    Ze doen geen asielaanvraag, tellen niet mee in de taakstelling huisvesting
    vergunninghouders en niet in de opgave uit de Spreidingswet. Optellen bij
    een van die twee levert een getal op dat niet bestaat.

KLEINE AANTALLEN
    Het CBS publiceert deze tabel zonder onderdrukking, dus er staan cellen
    met 1 of 2 personen in. Die komen niet in ons bestand: per gemeente staan er
    alleen grove groepen, en een uitsplitsing waarin nog een groep van 1 tot en
    met 4 personen zou overblijven, vervalt helemaal (zie `bescherm`). Eén vakje
    leeglaten helpt niet, want dat is terug te rekenen uit het totaal. Bij
    minder dan tien ingeschrevenen stopt dit script zonder iets te schrijven.

Alleen de standaardbibliotheek.
"""
import argparse
import csv
import io
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timezone
from hashlib import sha1
from pathlib import Path

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "opvang" / "oekraine.json"
FIX_XLSX = WORTEL / "scripts" / "fixtures" / "opvang" / "oekraine_cbs_2025-11-01.xlsx"
FIX_CSV = WORTEL / "scripts" / "fixtures" / "opvang" / "oekraine_landelijk_2026-06-30.csv"
CACHE = WORTEL / "scripts" / ".cache" / "opvang"
GEMEENTEN_INDEX = WORTEL / "data" / "gemeenten" / "index.json"

CIJFERPAGINA = ("https://www.rijksoverheid.nl/onderwerpen/opvang-vluchtelingen-"
                "uit-oekraine/cijfers-opvang-vluchtelingen-uit-oekraine-in-nederland")
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

# Onder dit aantal ingeschrevenen toont de pagina geen uitsplitsing. Zie de
# kop; het getal staat hier zodat de app en de validator het kunnen lezen.
KLEIN = 10

# De kleinste groep die per gemeente in het bestand mag staan. Nul mag wel: dat
# gaat over niemand.
MIN_GROEP = 5

# De kolommen per tabblad, op hun letter. Positioneel lezen kan niet: lege
# cellen worden in het xlsx-formaat overgeslagen, dus de derde cel in een rij
# is lang niet altijd kolom C.
TABELLEN = {
    "Tabel 3": {
        "wat": "leeftijd",
        "kolommen": {"C": "inwoners", "D": "per_1000", "E": "totaal",
                     "F": "0 tot 4 jaar", "G": "4 tot 12 jaar",
                     "H": "12 tot 18 jaar", "I": "18 tot 25 jaar",
                     "J": "25 tot 45 jaar", "K": "45 tot 65 jaar",
                     "L": "65 jaar of ouder"},
    },
    "Tabel 5": {
        "wat": "adresbewoning",
        "kolommen": {"D": "totaal", "E": "zelfstandig", "F": "inwonend",
                     "G": "overig"},
    },
    "Tabel 6": {
        "wat": "huisvesting",
        "kolommen": {"C": "totaal", "D": "voorheen_onbewoond",
                     "E": "voorheen_bewoond"},
    },
}
LEEFTIJDEN = ["0 tot 4 jaar", "4 tot 12 jaar", "12 tot 18 jaar", "18 tot 25 jaar",
              "25 tot 45 jaar", "45 tot 65 jaar", "65 jaar of ouder"]


def gebiedsslug(naam: str) -> str:
    kaal = naam.split("(")[0].strip()
    uit = "".join(c.lower() if c.isalnum() else "-" for c in kaal)
    while "--" in uit:
        uit = uit.replace("--", "-")
    return uit.strip("-")


def registergemeenten() -> dict[str, str]:
    """Slug → naam van de gemeenten die dit dashboard bedient."""
    if not GEMEENTEN_INDEX.exists():
        return {}
    data = json.loads(GEMEENTEN_INDEX.read_text(encoding="utf-8"))
    rijen = data.get("gemeenten", data if isinstance(data, list) else [])
    return {g["slug"]: g.get("naam", g["slug"]) for g in rijen if g.get("slug")}


def haal_op(url: str, achtervoegsel: str) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    pad = CACHE / f"oekraine-{sha1(url.encode()).hexdigest()[:16]}{achtervoegsel}"
    if pad.exists():
        return pad.read_bytes()
    req = urllib.request.Request(url, headers={"User-Agent": "begrotingsblik/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        rauw = r.read()
    pad.write_bytes(rauw)
    return rauw


def zoek_csv() -> str:
    """De downloadlink onder de grafiek op de cijferpagina van Rijksoverheid.

    De bestandsnaam draagt de peildatum, dus hij verandert elke publicatie.
    Daarom zoeken in plaats van onthouden.
    """
    req = urllib.request.Request(CIJFERPAGINA, headers={"User-Agent": "begrotingsblik/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        html = r.read().decode("utf-8", "replace")
    links = re.findall(r'href="([^"]+\.csv)"', html)
    if not links:
        raise SystemExit(
            "Geen csv-link gevonden op de cijferpagina van Rijksoverheid. Zoek hem "
            f"met de hand op {CIJFERPAGINA} en geef hem mee met --csv.")
    print(f"  gevonden: {links[0]}")
    return links[0]


# ── xlsx lezen ────────────────────────────────────────────────────────────

def blad_rijen(z: zipfile.ZipFile, naam: str) -> list[dict[str, str]]:
    """Eén tabblad als lijst van {kolomletter: waarde}."""
    ss = [''.join(t.text or '' for t in si.iter(f'{{{NS}}}t'))
          for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall(f'{{{NS}}}si')]
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    rels = {r.get('Id'): r.get('Target')
            for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
    pad = None
    for s in wb.find(f'{{{NS}}}sheets'):
        if s.get('name') == naam:
            doel = rels[s.get(f'{{{REL}}}id')].lstrip('/')
            pad = doel if doel.startswith('xl/') else 'xl/' + doel
    if pad is None:
        raise SystemExit(
            f"Tabblad '{naam}' bestaat niet in dit bestand. Het CBS heeft de "
            "tabellenset waarschijnlijk anders ingedeeld; controleer het blad "
            "'Inhoud' en pas TABELLEN aan.")
    root = ET.fromstring(z.read(pad))
    blad = root.find(f'{{{NS}}}sheetData')
    uit = []
    for rij in (blad if blad is not None else []):
        cellen: dict[str, str] = {}
        for c in rij:
            v = c.find(f'{{{NS}}}v')
            if v is None or v.text is None:
                continue
            letter = re.match(r"[A-Z]+", c.get('r') or '')
            if not letter:
                continue
            cellen[letter.group()] = (ss[int(v.text)] if c.get('t') == 's' else v.text)
        if cellen:
            uit.append(cellen)
    return uit


def getal(tekst: str, waar: str) -> int:
    t = (tekst or "").strip().replace(".", "")
    if not t or t in {"-", "–", "."}:
        raise SystemExit(f"{waar}: lege cel waar een getal hoort")
    if not re.fullmatch(r"-?\d+", t):
        raise SystemExit(f"{waar}: '{tekst}' is geen geheel getal")
    return int(t)


def lees_tabel(z: zipfile.ZipFile, blad: str) -> dict[str, dict]:
    """Gemeentenaam → {veld: waarde} voor één tabblad, plus 'Totaal'."""
    spec = TABELLEN[blad]
    rijen = blad_rijen(z, blad)
    # De koprij is de rij waarin kolom A 'Gemeente' zegt; daaronder begint de
    # data. Het rijnummer verschilt per tabblad (tabel 6 heeft een dubbele kop).
    kop = next((i for i, r in enumerate(rijen) if r.get("A", "").strip() == "Gemeente"), None)
    if kop is None:
        raise SystemExit(f"{blad}: geen koprij met 'Gemeente' gevonden.")
    uit: dict[str, dict] = {}
    for r in rijen[kop + 1:]:
        naam = (r.get("A") or "").strip()
        if not naam:
            continue
        # Het einde van de tabel herkennen aan de gemeentecode, niet aan de
        # naam: onder de tabel staat 'Bron: CBS', en een regel die op 'bron'
        # begint sluit ook de gemeente Bronckhorst uit. Die fout kostte
        # 41 gemeenten en 16.633 personen, en gaf geen foutmelding — de
        # landelijke somcontrole verderop ving hem.
        code = (r.get("B") or "").strip()
        if naam != "Totaal" and not code.startswith("GM"):
            break
        waarden: dict[str, float] = {}
        for letter, veld in spec["kolommen"].items():
            ruw = r.get(letter)
            if ruw is None:
                raise SystemExit(
                    f"{blad}, {naam}: kolom {letter} ({veld}) is leeg. De "
                    "tabelindeling is waarschijnlijk veranderd.")
            waarden[veld] = (float(ruw) if veld == "per_1000"
                             else getal(ruw, f"{blad}/{naam}/{veld}"))
        uit[naam] = waarden
    if len(uit) < 2:
        raise SystemExit(f"{blad}: geen gemeenterijen gelezen.")
    return uit


def cel(naam: str, leeftijd: dict, adres: dict, huis: dict) -> dict:
    """De drie tabellen van één gemeente tot één blok, met de controles die
    de bron zelf mogelijk maakt."""
    totaal = int(leeftijd["totaal"])
    som_leeftijd = sum(int(leeftijd[k]) for k in LEEFTIJDEN)
    if som_leeftijd != totaal:
        raise SystemExit(
            f"{naam}: de leeftijdsgroepen tellen op tot {som_leeftijd}, het totaal "
            f"zegt {totaal}.")
    if int(adres["totaal"]) != totaal:
        raise SystemExit(
            f"{naam}: tabel 5 telt {int(adres['totaal'])} personen, tabel 3 {totaal}.")
    som_adres = int(adres["zelfstandig"]) + int(adres["inwonend"]) + int(adres["overig"])
    if som_adres != totaal:
        raise SystemExit(
            f"{naam}: de typen adresbewoning tellen op tot {som_adres}, het totaal "
            f"zegt {totaal}.")
    if int(huis["totaal"]) != totaal:
        raise SystemExit(
            f"{naam}: tabel 6 telt {int(huis['totaal'])} personen, tabel 3 {totaal}.")
    som_huis = int(huis["voorheen_onbewoond"]) + int(huis["voorheen_bewoond"])
    if som_huis != totaal:
        raise SystemExit(
            f"{naam}: voorheen onbewoond plus bewoond is {som_huis}, het totaal "
            f"zegt {totaal}.")
    return {
        "totaal": totaal,
        "leeftijd": {k: int(leeftijd[k]) for k in LEEFTIJDEN},
        "adresbewoning": {
            "zelfstandig": int(adres["zelfstandig"]),
            "inwonend": int(adres["inwonend"]),
            "overig": int(adres["overig"]),
        },
        "huisvesting": {
            "voorheen_onbewoond": int(huis["voorheen_onbewoond"]),
            "voorheen_bewoond": int(huis["voorheen_bewoond"]),
        },
    }


def bescherm(blok: dict) -> dict:
    """De uitsplitsingen van één gemeente zonder groepen van 1 tot en met 4.

    Leeftijd in drie groepen, of in twee als een van de drie te klein is. Inwonend
    telt mee bij overig: dat zijn bijna overal hooguit een paar mensen. Blijft er
    dan nog een te kleine groep over, dan is de uitsplitsing None."""
    def som(d: dict, *k: str) -> int:
        return sum(d[x] for x in k)

    def eerste(*keuzes: dict) -> dict | None:
        return next((k for k in keuzes if all(v == 0 or v >= MIN_GROEP for v in k.values())), None)

    lft, adr, huis = blok["leeftijd"], blok["adresbewoning"], blok["huisvesting"]
    jong, midden, oud = som(lft, *LEEFTIJDEN[:3]), som(lft, *LEEFTIJDEN[3:6]), lft[LEEFTIJDEN[6]]
    return {
        **blok,
        "leeftijd": eerste({"tot 18 jaar": jong, "18 tot 65 jaar": midden, "65 jaar en ouder": oud},
                           {"tot 18 jaar": jong, "18 jaar en ouder": midden + oud}),
        "adresbewoning": eerste({"zelfstandig": adr["zelfstandig"], "overig": som(adr, "inwonend", "overig")}),
        "huisvesting": eerste(huis),
    }


def lees_xlsx(rauw: bytes, peildatum: str) -> dict:
    z = zipfile.ZipFile(io.BytesIO(rauw))
    leeftijd = lees_tabel(z, "Tabel 3")
    adres = lees_tabel(z, "Tabel 5")
    huis = lees_tabel(z, "Tabel 6")

    if "Totaal" not in leeftijd:
        raise SystemExit("Geen totaalrij 'Totaal / Nederland' in tabel 3.")
    nederland = cel("Nederland", leeftijd["Totaal"], adres["Totaal"], huis["Totaal"])
    nederland["inwoners"] = int(leeftijd["Totaal"]["inwoners"])
    nederland["per_1000"] = round(leeftijd["Totaal"]["per_1000"], 1)

    namen = [n for n in leeftijd if n != "Totaal"]
    # De som over alle gemeenten hoort het landelijke totaal te zijn. Bij de
    # fixture staat maar een handvol gemeenten in het bestand, dus die toets
    # kan daar niet — dat wordt gemeld en niet stil overgeslagen.
    if len(namen) >= 300:
        som = sum(int(leeftijd[n]["totaal"]) for n in namen)
        if som != nederland["totaal"]:
            raise SystemExit(
                f"De gemeenten tellen op tot {som} personen, de landelijke rij zegt "
                f"{nederland['totaal']}. Er is een rij gemist of dubbel gelezen.")
    else:
        print(f"  [let op] {len(namen)} gemeenten in het bestand; de landelijke "
              "somcontrole is overgeslagen (bij de echte publicatie zijn het er ruim 340)")

    wil = registergemeenten()
    gemeenten: dict[str, dict] = {}
    for naam in namen:
        slug = gebiedsslug(naam)
        if slug not in wil:
            continue
        if naam not in adres or naam not in huis:
            raise SystemExit(f"{naam} staat niet in alle drie de tabellen.")
        blok = cel(naam, leeftijd[naam], adres[naam], huis[naam])
        if blok["totaal"] < KLEIN:
            raise SystemExit(
                f"{naam}: {blok['totaal']} ingeschrevenen. Onder de {KLEIN} beschrijft een "
                "uitsplitsing een gezin; die hoort niet in een openbaar bestand.")
        blok["naam"] = wil[slug]
        blok["gemeentecode"] = (leeftijd[naam].get("gemeentecode")
                                or _code(z, naam) or "")
        blok["inwoners"] = int(leeftijd[naam]["inwoners"])
        blok["per_1000"] = round(leeftijd[naam]["per_1000"], 1)
        verwacht = blok["totaal"] / blok["inwoners"] * 1000
        if abs(verwacht - blok["per_1000"]) > 0.11:
            raise SystemExit(
                f"{naam}: {blok['totaal']} op {blok['inwoners']} inwoners is "
                f"{verwacht:.1f} per 1000, de tabel zegt {blok['per_1000']}.")
        gemeenten[slug] = bescherm(blok)

    ontbreekt = [s for s in wil if s not in gemeenten]
    if ontbreekt and len(namen) >= 300:
        raise SystemExit(
            "Deze gemeenten van het dashboard staan niet in de CBS-tabel: "
            + ", ".join(ontbreekt))
    if ontbreekt:
        print(f"  [let op] niet in dit bestand: {', '.join(ontbreekt)}")

    return {"peildatum": peildatum, "nederland": nederland, "gemeenten": gemeenten}


def _code(z: zipfile.ZipFile, naam: str) -> str | None:
    """De gemeentecode staat in kolom B; die wordt apart opgehaald zodat
    TABELLEN alleen over cijferkolommen gaat."""
    for r in blad_rijen(z, "Tabel 3"):
        if (r.get("A") or "").strip() == naam:
            return (r.get("B") or "").strip() or None
    return None


# ── csv lezen ─────────────────────────────────────────────────────────────

MAAND_AFK = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep",
             "okt", "nov", "dec"]


def lees_datum(ruw: str) -> date:
    """De datumkolom van de landelijke reeks, met de rafels van de bron erbij.

    Die kolom is met de hand bijgehouden en dat is te zien: naast '3-3-2022'
    staan er '29--11-2024' (dubbele streep) en '27-dec-24' (maandafkorting,
    jaartal van twee cijfers) in. Alledrie worden gelezen, en een afwijking
    van de gewone vorm wordt gemeld — stil repareren zou een echte fout in de
    bron onzichtbaar maken, en weigeren zou de reeks onbruikbaar maken.
    """
    delen = [x for x in ruw.strip().split("-") if x != ""]
    if len(delen) != 3:
        raise SystemExit(f"'{ruw}' is geen datum die deze reeks kent.")
    afwijkend = len(delen) != len(ruw.strip().split("-"))
    dag, maand, jaar = delen
    if not maand.isdigit():
        afk = maand.lower()[:3]
        if afk not in MAAND_AFK:
            raise SystemExit(f"'{ruw}': '{maand}' is geen maand die deze reeks kent.")
        maand = str(MAAND_AFK.index(afk) + 1)
        afwijkend = True
    if len(jaar) == 2:
        jaar = f"20{jaar}"
        afwijkend = True
    if not (dag.isdigit() and maand.isdigit() and jaar.isdigit()):
        raise SystemExit(f"'{ruw}' is geen datum die deze reeks kent.")
    uit = date(int(jaar), int(maand), int(dag))
    if afwijkend:
        print(f"  [let op] datum '{ruw}' in de bron wijkt af van de gewone vorm; "
              f"gelezen als {uit.isoformat()}")
    return uit


def lees_csv(rauw: bytes) -> list[dict]:
    tekst = rauw.decode("utf-8-sig", "replace")
    rijen = list(csv.reader(io.StringIO(tekst), delimiter=";"))
    if not rijen:
        raise SystemExit("Het csv-bestand is leeg.")
    kop = [k.strip().lower() for k in rijen[0]]
    if len(kop) != 4:
        raise SystemExit(
            f"Verwacht vier kolommen in de csv, gevonden {len(kop)}: {rijen[0]}")
    # Stammen, geen hele woorden: de kop schrijft 'Beschikbare bedden'.
    for woord, plek in [("brp", 1), ("gebruik", 2), ("beschikba", 3)]:
        if woord not in kop[plek]:
            raise SystemExit(
                f"Kolom {plek + 1} heet '{rijen[0][plek]}' en draagt niet het woord "
                f"'{woord}'. De opbouw van het csv-bestand is veranderd.")
    uit = []
    vorige = None
    for rij in rijen[1:]:
        if not rij or not rij[0].strip():
            continue
        datum = lees_datum(rij[0]).isoformat()
        if vorige and datum <= vorige:
            raise SystemExit(f"De datums lopen niet op: {vorige} gevolgd door {datum}.")
        vorige = datum
        uit.append({
            "datum": datum,
            "ingeschreven": getal(rij[1], f"csv/{datum}/ingeschreven"),
            "bedden_in_gebruik": getal(rij[2], f"csv/{datum}/bedden"),
            "bedden_beschikbaar": getal(rij[3], f"csv/{datum}/beschikbaar"),
        })
    if not uit:
        raise SystemExit("Geen datarijen in het csv-bestand.")
    # Bezetting boven de capaciteit kan echt gebeuren — een locatie die
    # volloopt voordat de plekken formeel zijn geteld — maar niet structureel.
    # Bij één of twee metingen is het een bijzonderheid; bij een groot deel van
    # de reeks staan de twee kolommen omgewisseld, en dan is elk cijfer op de
    # pagina verkeerd om.
    boven = [r for r in uit if r["bedden_in_gebruik"] > r["bedden_beschikbaar"]]
    if len(boven) > len(uit) * 0.05:
        raise SystemExit(
            f"In {len(boven)} van de {len(uit)} metingen zijn er meer bedden in "
            "gebruik dan beschikbaar; de kolommen staan waarschijnlijk omgekeerd.")
    for r in boven:
        print(f"  [let op] {r['datum']}: {r['bedden_in_gebruik']} bedden in gebruik "
              f"op {r['bedden_beschikbaar']} beschikbare — zo staat het in de bron")
    return uit


# ── schrijven ─────────────────────────────────────────────────────────────

LET_OP = (
    "Oekraïense ontheemden vallen onder de Richtlijn Tijdelijke Bescherming. "
    "Niet optellen bij de taakstelling huisvesting vergunninghouders of bij de "
    "opvangplaatsen uit de Spreidingswet, en de landelijke bedden niet "
    "verrekenen met de gemeentelijke inschrijvingen: dat zijn andere tellingen."
)


def duiding(wat: str, hoe: str, eenheid: str, peildatum: str, bron: str,
            let_op: str | None = None) -> dict:
    d = {"wat": wat, "hoe": hoe, "peildatum": peildatum, "bron": bron,
         "eenheid": eenheid}
    if let_op:
        d["let_op"] = let_op
    return d


def velden(peildatum: str, csv_datum: str) -> dict:
    return {
        "totaal": {
            "label": "Ingeschreven Oekraïners",
            "duiding": duiding(
                "Het aantal mensen met de Oekraïense nationaliteit dat sinds "
                "24 februari 2022 in deze gemeente staat ingeschreven.",
                "Geteld in de Basisregistratie Personen door het CBS.",
                "personen", peildatum, "cbs_oekraine_maatwerk",
                "Inschrijving is geen opvangbezetting: wie zelfstandig huurt of "
                "bij familie woont, staat hier ook in."),
        },
        "per_1000": {
            "label": "Per 1.000 inwoners",
            "duiding": duiding(
                "Het aantal ingeschreven Oekraïners per duizend inwoners van de "
                "gemeente.",
                "Berekend door het CBS uit de inschrijvingen en het inwonertal.",
                "personen per 1.000 inwoners", peildatum, "cbs_oekraine_maatwerk"),
        },
        "adresbewoning": {
            "label": "Type adresbewoning",
            "duiding": duiding(
                "Woont iemand zelfstandig, in bij andere Oekraïners, of anders "
                "(waaronder een opvanglocatie).",
                "Afgeleid uit de adresgegevens in de Basisregistratie Personen.",
                "personen", peildatum, "cbs_oekraine_maatwerk",
                "'Overig' is geen synoniem voor gemeentelijke opvang; het bevat "
                "elk adres dat niet zelfstandig of inwonend is."),
        },
        "huisvesting": {
            "label": "Voorheen onbewoonde adressen",
            "duiding": duiding(
                "Hoeveel Oekraïners wonen op een adres dat op 1 januari 2022 "
                "leegstond, en hoeveel op een adres dat toen al bewoond was.",
                "Afgeleid door het CBS door adressen te vergelijken met 1 januari 2022.",
                "personen", peildatum, "cbs_oekraine_maatwerk",
                "Een voorheen bewoond adres betekent niet dat er iemand is "
                "verdrongen; het gaat vaak om inwoning bij bewoners."),
        },
        "bedden_in_gebruik": {
            "label": "Bedden in gebruik (landelijk)",
            "duiding": duiding(
                "Het aantal bezette opvangplekken voor ontheemden in Nederland.",
                "Opgave van gemeenten aan het ministerie van Justitie en Veiligheid.",
                "bedden", csv_datum, "rijksoverheid_oekraine_csv",
                "Alleen landelijk beschikbaar. Er bestaat geen openbare reeks per "
                "gemeente, dus dit cijfer staat nooit naast een gemeentecijfer."),
        },
        "bedden_beschikbaar": {
            "label": "Beschikbare bedden (landelijk)",
            "duiding": duiding(
                "Het aantal gerealiseerde opvangplekken voor ontheemden, bezet en "
                "onbezet samen.",
                "Opgave van gemeenten aan het ministerie van Justitie en Veiligheid.",
                "bedden", csv_datum, "rijksoverheid_oekraine_csv"),
        },
    }


def voeg_samen(bestaand: dict | None, peiling: dict | None, reeks: list[dict] | None,
               publicatie: dict, herkomst: str) -> dict:
    uit = bestaand or {}
    uit["schema"] = "opvang-oekraine/1"
    if reeks is not None:
        uit["landelijk"] = reeks
    uit.setdefault("landelijk", [])
    if peiling is not None:
        peilingen = [p for p in uit.get("peilingen", [])
                     if p.get("peildatum") != peiling["peildatum"]]
        peilingen.append({**peiling, "publicatie": publicatie})
        peilingen.sort(key=lambda p: p["peildatum"])
        uit["peilingen"] = peilingen
    uit.setdefault("peilingen", [])

    laatste_peiling = uit["peilingen"][-1]["peildatum"] if uit["peilingen"] else ""
    laatste_csv = uit["landelijk"][-1]["datum"] if uit["landelijk"] else ""
    uit["metadata"] = {
        **uit.get("metadata", {}),
        "gegenereerd_op": datetime.now(timezone.utc).date().isoformat(),
        "bron": "CBS maatwerk 'Oekraïense vluchtelingen' (per gemeente) en "
                "Rijksoverheid, cijfers opvang vluchtelingen uit Oekraïne (landelijk)",
        "herkomst": {**uit.get("metadata", {}).get("herkomst", {}),
                     **({"gemeenten": herkomst} if peiling else {}),
                     **({"landelijk": herkomst} if reeks is not None else {})},
        "toelichting": "Inschrijvingen per gemeente uit de Basisregistratie "
                       "Personen, en landelijk het aantal opvangbedden. Twee "
                       "tellingen met een eigen definitie, naast elkaar.",
        "let_op": LET_OP,
        "klein": KLEIN,
        "velden": velden(laatste_peiling, laatste_csv),
    }
    return uit


def schrijf(data: dict, toon: bool) -> None:
    if toon and data["peilingen"]:
        p = data["peilingen"][-1]
        print(f"\nPeiling {p['peildatum']}")
        print(f"{'gemeente':16} {'totaal':>7} {'/1000':>7} {'zelfst.':>8} {'overig':>7}")
        for slug, g in sorted(p["gemeenten"].items()):
            print(f"{g['naam'][:16]:16} {g['totaal']:7} {g['per_1000']:7} "
                  f"{g['adresbewoning']['zelfstandig']:8} "
                  f"{g['adresbewoning']['overig']:7}")
        n = p["nederland"]
        print(f"{'Nederland':16} {n['totaal']:7} {n['per_1000']:7}")
    if toon and data["landelijk"]:
        r = data["landelijk"][-1]
        print(f"\nlandelijk {r['datum']}: {r['ingeschreven']} ingeschreven, "
              f"{r['bedden_in_gebruik']} van {r['bedden_beschikbaar']} bedden bezet")
    UITVOER.parent.mkdir(parents=True, exist_ok=True)
    UITVOER.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
    print(f"\n{UITVOER.relative_to(WORTEL)} geschreven "
          f"({len(data['peilingen'])} peiling(en), {len(data['landelijk'])} landelijke punten)")


def zelftest() -> None:
    peiling = lees_xlsx(FIX_XLSX.read_bytes(), "2025-11-01")
    n = peiling["nederland"]
    assert n["totaal"] == 130140, n["totaal"]
    assert n["per_1000"] == 7.2, n["per_1000"]
    assert n["adresbewoning"]["zelfstandig"] == 50046, n["adresbewoning"]

    w = peiling["gemeenten"]["woudenberg"]
    assert w["totaal"] == 241, w
    assert w["per_1000"] == 16.0, w
    assert w["gemeentecode"] == "GM0351", w
    assert w["adresbewoning"] == {"zelfstandig": 37, "overig": 204}, w
    assert w["huisvesting"] == {"voorheen_onbewoond": 129, "voorheen_bewoond": 112}, w
    assert w["leeftijd"] == {"tot 18 jaar": 76, "18 tot 65 jaar": 152, "65 jaar en ouder": 13}, w["leeftijd"]

    # Kleine groepen, met verzonnen aantallen: samenvoegen, en anders weglaten.
    klein = bescherm({"totaal": 60, "leeftijd": dict(zip(LEEFTIJDEN, [1, 9, 10, 10, 20, 7, 3])),
                      "adresbewoning": {"zelfstandig": 40, "inwonend": 2, "overig": 18},
                      "huisvesting": {"voorheen_onbewoond": 4, "voorheen_bewoond": 56}})
    assert klein["leeftijd"] == {"tot 18 jaar": 20, "18 jaar en ouder": 40}, klein
    assert klein["adresbewoning"] == {"zelfstandig": 40, "overig": 20}, klein
    assert klein["huisvesting"] is None, klein
    # De naam komt uit het gemeenteregister van het dashboard, niet uit de
    # CBS-tabel: die schrijft grote steden als 'Utrecht (gemeente)'.
    assert w["naam"] == "Woudenberg"

    reeks = lees_csv(FIX_CSV.read_bytes())
    assert reeks[0]["datum"] == "2022-03-03", reeks[0]
    laatste = reeks[-1]
    assert laatste["datum"] == "2026-06-30", laatste
    assert laatste["ingeschreven"] == 138890, laatste
    assert laatste["bedden_in_gebruik"] == 96910, laatste
    assert laatste["bedden_beschikbaar"] == 97120, laatste
    assert len(reeks) == 217, len(reeks)

    # De bron draagt één meting waarin de bezetting boven de capaciteit ligt.
    # Die hoort erin te blijven staan, niet gecorrigeerd te worden.
    boven = [r for r in reeks if r["bedden_in_gebruik"] > r["bedden_beschikbaar"]]
    assert [r["datum"] for r in boven] == ["2025-03-21"], boven

    # Maar een reeks waarin dat structureel gebeurt, is een leesfout.
    regels = FIX_CSV.read_text(encoding="utf-8-sig").splitlines()
    omgedraaid = [regels[0]]
    for r in regels[1:]:
        d, a, b, c = r.split(";")
        omgedraaid.append(";".join([d, a, c, b]))
    try:
        lees_csv("\n".join(omgedraaid).encode())
    except SystemExit as e:
        assert "omgekeerd" in str(e), e
    else:
        raise AssertionError("omgekeerde beddenkolommen hadden een fout moeten geven")

    # Afwijkende datumnotaties uit de bron worden gelezen, niet geweigerd.
    assert lees_datum("27-dec-24") == date(2024, 12, 27)
    assert lees_datum("29--11-2024") == date(2024, 11, 29)
    for fout in ["3-3", "3-xyz-2024", "" ]:
        try:
            lees_datum(fout)
        except SystemExit:
            pass
        else:
            raise AssertionError(f"'{fout}' had een fout moeten geven")

    print("zelftest geslaagd")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--xlsx", help="url of pad van de CBS-tabellenset")
    p.add_argument("--peildatum", help="peildatum van de CBS-set, JJJJ-MM-DD")
    p.add_argument("--titel", help="titel van de CBS-publicatie")
    p.add_argument("--csv", help="url of pad van de landelijke reeks")
    p.add_argument("--zoek-csv", action="store_true",
                   help="zoek de csv-link op de cijferpagina van Rijksoverheid")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--zelftest", action="store_true")
    p.add_argument("--toon", action="store_true",
                   help="toon de gelezen tabel; het bestand wordt ook geschreven")
    a = p.parse_args()

    if a.zelftest:
        zelftest()
        return

    peiling = reeks = None
    publicatie: dict = {}
    herkomst = ""

    if a.offline:
        peiling = lees_xlsx(FIX_XLSX.read_bytes(), a.peildatum or "2025-11-01")
        reeks = lees_csv(FIX_CSV.read_bytes())
        herkomst = f"fixtures {FIX_XLSX.name} en {FIX_CSV.name}"
        publicatie = {"titel": "CBS maatwerk (fixture)", "url": ""}
    else:
        if a.xlsx:
            if not a.peildatum:
                raise SystemExit(
                    "Geef bij --xlsx ook --peildatum mee: de tabellenset draagt de "
                    "datum alleen in haar titel, en die willen we niet raden.")
            rauw = (haal_op(a.xlsx, ".xlsx") if a.xlsx.startswith("http")
                    else Path(a.xlsx).read_bytes())
            peiling = lees_xlsx(rauw, a.peildatum)
            herkomst = a.xlsx
            publicatie = {
                "titel": a.titel or f"CBS, Oekraïense vluchtelingen, {a.peildatum}",
                "url": a.xlsx if a.xlsx.startswith("http") else "",
            }
        if a.csv or a.zoek_csv:
            url = a.csv or zoek_csv()
            rauw = (haal_op(url, ".csv") if url.startswith("http")
                    else Path(url).read_bytes())
            reeks = lees_csv(rauw)
            herkomst = url
        if peiling is None and reeks is None:
            raise SystemExit(
                "Geef --xlsx (met --peildatum), --csv, --zoek-csv of --offline mee.")

    bestaand = json.loads(UITVOER.read_text(encoding="utf-8")) if UITVOER.exists() else None
    schrijf(voeg_samen(bestaand, peiling, reeks, publicatie, herkomst), a.toon)


if __name__ == "__main__":
    main()
