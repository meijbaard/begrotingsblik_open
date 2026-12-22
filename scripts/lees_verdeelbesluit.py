#!/usr/bin/env python3
"""
ETL: verdeelbesluit Spreidingswet (per provincie) → data/opvang/spreidingswet.json

Het verdeelbesluit van de minister van Asiel en Migratie verdeelt de
provinciale opvangopgave over de gemeenten van één provincie. Waar de
capaciteitsraming (fetch_opvang_spreiding.py) een INDICATIEVE verdeling geeft,
is dit de VASTGESTELDE: gemeenten met een aantal in het besluit hebben een
wettelijke taak om die plaatsen mogelijk te maken.

    python3 scripts/lees_verdeelbesluit.py --pdf Verdeelbesluit_Utrecht_2026.pdf --url https://...
    python3 scripts/lees_verdeelbesluit.py --tekst scripts/fixtures/opvang/verdeelbesluit_utrecht_2026.txt
    python3 scripts/lees_verdeelbesluit.py --zelftest

AMV TELT HIER ERBIJ, NIET ERIN
    In de capaciteitsraming is de amv-kolom een deelverzameling ('waarvan
    amv'). In het verdeelbesluit staan reguliere plaatsen en amv-plaatsen
    náást elkaar en is het totaal hun som. Daarom heten de velden hier
    `regulier`, `amv` en `totaal`, en nooit `waarvan_amv`: wie de twee
    tabellen naast elkaar zet, moet niet per ongeluk het ene amv-getal van het
    andere aftrekken.

EEN BESLUIT PER PROVINCIE
    De minister neemt twaalf besluiten. Elk komt onder
    `verdeelbesluiten.<provincie>`; een provincie zonder besluit in dit bestand
    houdt op de pagina de indicatieve verdeling. De status van de raming
    (`besluit.status`) blijft 'indicatief': dat is wat die bekendmaking is.

Alleen de standaardbibliotheek, plus pdftotext (poppler) op het pad voor --pdf.
"""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from fetch_opvang_spreiding import gebiedsslug, naar_tekst, PROVINCIES

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "opvang" / "spreidingswet.json"
FIXTURE = WORTEL / "scripts" / "fixtures" / "opvang" / "verdeelbesluit_utrecht_2026.txt"

MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
           "augustus", "september", "oktober", "november", "december"]

# Redenen van uitsluiting bij de restopgave, zoals de toelichting ze noemt
# (Beleidsregel verdeelbesluiten, artikel 3). De sleutel is wat de pagina leest.
REDENEN = {
    "indicatieve_verdeling": "bood aan de regietafel minstens haar indicatieve verdeling aan",
    "historisch_asiel": "leverde de afgelopen tien jaar gemiddeld meer asielopvang dan haar "
                        "indicatieve verdeling",
    "historisch_oekraine": "vangt sinds 2023 gemiddeld meer dan twee keer haar indicatieve "
                           "verdeling aan Oekraïense ontheemden op",
}


def getal(t: str, waar: str) -> int:
    t = t.strip()
    if not re.fullmatch(r"\d{1,3}(\.\d{3})*", t):
        raise SystemExit(f"{waar}: '{t}' is geen getal")
    return int(t.replace(".", ""))


def iso(dag: str, maand: str, jaar: str) -> str:
    return f"{jaar}-{MAANDEN.index(maand.lower()) + 1:02d}-{int(dag):02d}"


def plat(tekst: str) -> str:
    """Alles op één regel, zonder paginavoeten: de zinnen in de toelichting
    lopen over regel- en paginagrenzen heen."""
    zonder = re.sub(r"Pagina \d+ van \d+", " ", tekst)
    return re.sub(r"\s+", " ", zonder)


def namenlijst(stuk: str) -> list[str]:
    """'Baarn, De Bilt en Zeist' → ['Baarn', 'De Bilt', 'Zeist']."""
    stuk = re.sub(r"^\s*Gemeenten?\s+", "", stuk.strip().rstrip("."))
    delen = re.split(r",\s*|\s+en\s+", stuk)
    return [d.strip() for d in delen if d.strip()]


def ontleed(tekst: str, gemeentenamen: dict[str, str]) -> tuple[str, dict]:
    """Geeft (provincieslug, besluit). `gemeentenamen` is naam-in-kleine-
    letters → slug uit de indicatieve tabel, zodat beide tabellen dezelfde
    sleutels gebruiken (en 'Ijsselstein' gewoon 'ijsselstein' wordt)."""
    p = plat(tekst)

    m = re.search(r"van (\d{1,2}) (\w+) (\d{4}), nr\. (\d+), houdende de verdeling", p)
    if not m:
        raise SystemExit("Kop van het besluit niet gevonden. Is dit een verdeelbesluit?")
    datum, nummer = iso(m.group(1), m.group(2), m.group(3)), m.group(4)

    m = re.search(r"asielopvangvoorzieningen over de provincie ([\wâ-]+)", p)
    if not m or m.group(1) not in PROVINCIES:
        raise SystemExit("Provincie van het besluit niet gevonden.")
    provincie = m.group(1)

    m = re.search(r"wordt aangehaald als: (Verdeelbesluit [^\d]+\d{4})", p)
    titel = m.group(1).strip() if m else f"Verdeelbesluit {provincie}"

    def paar(patroon: str, wat: str) -> dict:
        m = re.search(patroon, p)
        if not m:
            raise SystemExit(f"{wat} niet gevonden in de toelichting.")
        return {"regulier": getal(m.group(1), wat), "amv": getal(m.group(2), wat)}

    opgave = paar(r"heeft een opgave van ([\d.]+) reguliere opvangplaatsen en ([\d.]+) "
                  r"amv-opvangplaatsen", "provinciale opgave")
    uit_verslag = paar(r"komt de provincie \S+ uit op ([\d.]+) reguliere opvangplaatsen en "
                       r"([\d.]+) amv-opvangplaatsen", "aantal uit het provinciaal verslag")
    restopgave = paar(r"restopgave van ([\d.]+) reguliere opvangplaatsen en ([\d.]+) "
                      r"amv-opvangplaatsen", "restopgave")

    m = re.search(r"verdeelbesluit genomen op (\d{1,2}) (\w+) (\d{4}) met nummer (\d+)", p)
    vervangt = {"datum": iso(m.group(1), m.group(2), m.group(3)), "nummer": m.group(4)} if m else None

    # ── Tabel 1 ──────────────────────────────────────────────────────────
    kop, eind = tekst.find("Tabel 1"), tekst.find("Artikel II")
    if kop < 0 or eind < 0:
        raise SystemExit("Tabel 1 niet gevonden.")
    rij = re.compile(r"^(?P<naam>[^\d\s][^\d]*?[^\s\d])\s{2,}(?P<a>[\d.]+)\s{2,}"
                     r"(?P<b>[\d.]+)\s{2,}(?P<c>[\d.]+)\s*$")
    gemeenten: dict[str, dict] = {}
    for regel in tekst[kop:eind].splitlines():
        r = rij.match(regel.strip())
        if not r:
            continue
        naam = r.group("naam").strip()
        slug = gemeentenamen.get(naam.lower())
        if not slug:
            raise SystemExit(f"'{naam}' staat niet in de indicatieve tabel; spelling of "
                             "herindeling? Voeg geen gemeente toe die daar niet bestaat.")
        if slug in gemeenten:
            raise SystemExit(f"'{naam}' staat twee keer in tabel 1.")
        reg, amv, tot = (getal(r.group(k), naam) for k in "abc")
        if reg + amv != tot:
            raise SystemExit(f"{naam}: {reg} regulier + {amv} amv is geen {tot}. In het "
                             "verdeelbesluit is het totaal de som; een kolom is verschoven.")
        gemeenten[slug] = {"naam": naam, "regulier": reg, "amv": amv, "totaal": tot}
    if len(gemeenten) < 5:
        raise SystemExit(f"Slechts {len(gemeenten)} gemeenten gelezen uit tabel 1.")

    for soort in ("regulier", "amv"):
        s = sum(g[soort] for g in gemeenten.values())
        if s != opgave[soort]:
            raise SystemExit(f"De gemeenten tellen op tot {s} {soort}, de toelichting noemt "
                             f"een opgave van {opgave[soort]}.")
        if uit_verslag[soort] + restopgave[soort] != opgave[soort]:
            raise SystemExit(f"Verslag {uit_verslag[soort]} + restopgave {restopgave[soort]} "
                             f"is niet de opgave {opgave[soort]} ({soort}).")

    def slug_van(naam: str) -> str:
        s = gemeentenamen.get(naam.lower())
        if not s or s not in gemeenten:
            raise SystemExit(f"'{naam}' uit de toelichting staat niet in tabel 1.")
        return s

    # ── Uitsluitingen bij de restopgave ──────────────────────────────────
    uitgesloten: dict[str, list[str]] = {k: [] for k in REDENEN}
    m = re.search(r"Uitsluiting vanwege realisatie aantal opvangplaatsen indicatieve "
                  r"verdeling (.+?)\. Uitsluiting", p)
    if m:
        uitgesloten["indicatieve_verdeling"] = [slug_van(n) for n in namenlijst(m.group(1))]
    m = re.search(r"Uitsluiting vanwege uitzonderlijke historische bijdrage (.+?)\. De restopgave", p)
    if m:
        for deel in m.group(1).split(";"):
            soort = "historisch_oekraine" if re.search(r"Oekra", deel) else "historisch_asiel"
            namen = re.sub(r"\(.*?\)", "", deel)
            uitgesloten[soort] += [slug_van(n) for n in namenlijst(namen)]
    if not any(uitgesloten.values()):
        raise SystemExit("Geen uitsluitingen gevonden; de opmaak van de toelichting is "
                         "veranderd. Liever stoppen dan een lege lijst die 'niemand' zegt.")

    # ── Over wie de restopgave is verdeeld ───────────────────────────────
    restopgave_over: dict[str, list[str]] = {}
    m = re.search(r"De restopgave is verdeeld over de volgende gemeenten: (.+?) De Minister", p)
    if not m:
        raise SystemExit("De lijst van gemeenten met een deel van de restopgave ontbreekt.")
    for naam, soort in re.findall(r"([^()]+?) \((regulier(?: en amv)?|amv)\)", m.group(1)):
        restopgave_over[slug_van(naam.strip())] = (
            ["regulier", "amv"] if soort == "regulier en amv" else [soort])

    # Per gemeente erbij wat de pagina wil zeggen: waarom wel of niet.
    for slug, g in gemeenten.items():
        redenen = [k for k, lijst in uitgesloten.items() if slug in lijst]
        if redenen:
            g["uitgesloten"] = redenen
        if slug in restopgave_over:
            g["restopgave"] = restopgave_over[slug]

    besluit = {
        "titel": titel,
        "nummer": nummer,
        "datum": datum,
        "status": "vastgesteld",
        "provincie": provincie,
        # Uit de aanbiedingsbrief, niet uit het besluit zelf.
        "uiterlijk": "2027-07-01",
        "opgave": {**opgave, "totaal": opgave["regulier"] + opgave["amv"]},
        "uit_verslag": uit_verslag,
        "restopgave": restopgave,
        "uitgesloten": uitgesloten,
        "gemeenten": gemeenten,
    }
    if vervangt:
        besluit["vervangt"] = vervangt
    return gebiedsslug(provincie), besluit


VELDEN = {
    "regulier": {
        "label": "Reguliere opvangplaatsen (verdeelbesluit)",
        "duiding": {
            "wat": "Het aantal reguliere asielopvangplaatsen dat de gemeente volgens het "
                   "verdeelbesluit mogelijk moet maken.",
            "hoe": "Overgenomen uit het provinciaal verslag van de regietafel; waar dat niet "
                   "sluitend was, aangevuld door de minister met een deel van de restopgave.",
            "peildatum": "2026-12-16",
            "bron": "verdeelbesluiten_2026",
            "eenheid": "opvangplaatsen",
            "let_op": "Vastgesteld: een wettelijke taak, geen gespreksinzet.",
        },
    },
    "amv": {
        "label": "Amv-opvangplaatsen (verdeelbesluit)",
        "duiding": {
            "wat": "Het aantal opvangplaatsen voor alleenstaande minderjarige vreemdelingen dat "
                   "de gemeente volgens het verdeelbesluit mogelijk moet maken.",
            "hoe": "Als de reguliere plaatsen: uit het verslag, aangevuld met de restopgave.",
            "peildatum": "2026-12-16",
            "bron": "verdeelbesluiten_2026",
            "eenheid": "opvangplaatsen",
            "let_op": "Komt bovenop de reguliere plaatsen. In de capaciteitsraming was het "
                      "amv-aantal juist een deel van het totaal.",
        },
    },
    "totaal": {
        "label": "Totaal opvangplaatsen (verdeelbesluit)",
        "duiding": {
            "wat": "Reguliere plaatsen plus amv-plaatsen uit het verdeelbesluit.",
            "hoe": "De som van de twee kolommen, zoals het besluit hem zelf geeft.",
            "peildatum": "2026-12-16",
            "bron": "verdeelbesluiten_2026",
            "eenheid": "opvangplaatsen",
            "let_op": "Uiterlijk 1 juli 2027 mogelijk maken, volgens de aanbiedingsbrief.",
        },
    },
}


def voeg_samen(bestaand: dict, prov: str, besluit: dict, url: str, herkomst: str) -> dict:
    uit = bestaand
    besluit = {**besluit, "url": url, "herkomst": herkomst}
    uit.setdefault("verdeelbesluiten", {})[prov] = besluit
    opg = uit.get("provincies", {}).get(prov, {}).get("opgave")
    if opg is not None and opg != besluit["opgave"]["totaal"]:
        raise SystemExit(f"Het besluit verdeelt {besluit['opgave']['totaal']} plaatsen, de "
                         f"capaciteitsraming geeft provincie {prov} een opgave van {opg}.")
    md = uit.setdefault("metadata", {})
    md["velden"] = {**md.get("velden", {}), **VELDEN}
    md["verdeelbesluiten_bijgewerkt"] = datetime.now(timezone.utc).date().isoformat()
    return uit


def zelftest() -> None:
    tekst = FIXTURE.read_text(encoding="utf-8")
    bestaand = json.loads(UITVOER.read_text(encoding="utf-8"))
    namen = {g["naam"].lower(): s for s, g in bestaand["gemeenten"].items()}
    prov, b = ontleed(tekst, namen)
    assert prov == "utrecht", prov
    assert (b["datum"], b["nummer"]) == ("2026-12-16", "8305083"), b
    assert b["titel"] == "Verdeelbesluit Provincie Utrecht 2026", b["titel"]
    assert b["opgave"] == {"regulier": 7060, "amv": 482, "totaal": 7542}, b["opgave"]
    assert b["uit_verslag"] == {"regulier": 4791, "amv": 376}
    assert b["restopgave"] == {"regulier": 2269, "amv": 106}
    assert b["vervangt"] == {"datum": "2024-12-20", "nummer": "6015734"}
    g = b["gemeenten"]
    assert len(g) == 26, len(g)
    assert g["amersfoort"] == {"naam": "Amersfoort", "regulier": 769, "amv": 80, "totaal": 849,
                               "restopgave": ["regulier"]}, g["amersfoort"]
    assert g["utrecht"]["totaal"] == 1735
    assert g["ijsselstein"]["restopgave"] == ["regulier", "amv"]
    # Woudenberg en Renswoude: nul, en uitgesloten om de opvang van Oekraïners.
    assert g["woudenberg"]["totaal"] == 0
    assert g["woudenberg"]["uitgesloten"] == ["historisch_oekraine"], g["woudenberg"]
    assert g["renswoude"]["uitgesloten"] == ["historisch_oekraine"]
    # Zeist en de Heuvelrug: om twee redenen uitgesloten.
    assert g["zeist"]["uitgesloten"] == ["indicatieve_verdeling", "historisch_asiel"], g["zeist"]
    assert sorted(b["uitgesloten"]["indicatieve_verdeling"]) == sorted(
        ["baarn", "de-bilt", "leusden", "utrechtse-heuvelrug", "vijfheerenlanden", "woerden", "zeist"])
    assert len(b["uitgesloten"]["historisch_asiel"]) == 2
    # Oudewater staat op nul zonder dat de toelichting een reden noemt.
    assert g["oudewater"]["totaal"] == 0 and "uitgesloten" not in g["oudewater"]
    assert len([s for s in g.values() if "restopgave" in s]) == 16
    assert len([s for s in g.values() if "amv" in s.get("restopgave", [])]) == 7

    # Een verschoven kolom valt op de som.
    stuk = tekst.replace("769              80                    849",
                         "769              81                    849")
    assert stuk != tekst
    try:
        ontleed(stuk, namen)
    except SystemExit as e:
        assert "regulier" in str(e), e
    else:
        raise AssertionError("een verschoven kolom had een fout moeten geven")
    print("zelftest geslaagd")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pdf", help="het verdeelbesluit als PDF")
    p.add_argument("--tekst", help="de pdftotext -layout-uitvoer van het besluit")
    p.add_argument("--url", default="", help="vindplaats van het besluit (https)")
    p.add_argument("--zelftest", action="store_true")
    a = p.parse_args()
    if a.zelftest:
        zelftest()
        return
    if a.pdf:
        tekst, herkomst = naar_tekst(Path(a.pdf).read_bytes()), f"PDF {Path(a.pdf).name}"
    elif a.tekst:
        tekst, herkomst = Path(a.tekst).read_text(encoding="utf-8"), f"tekst {Path(a.tekst).name}"
    else:
        raise SystemExit("Geef --pdf of --tekst mee.")
    if a.url and not a.url.startswith("https://"):
        raise SystemExit("--url moet https zijn.")
    if not UITVOER.exists():
        raise SystemExit("Draai eerst fetch_opvang_spreiding.py: zonder de indicatieve tabel "
                         "zijn de gemeentesleutels niet te controleren.")
    bestaand = json.loads(UITVOER.read_text(encoding="utf-8"))
    namen = {g["naam"].lower(): s for s, g in bestaand["gemeenten"].items()}
    prov, besluit = ontleed(tekst, namen)
    uit = voeg_samen(bestaand, prov, besluit, a.url, herkomst)
    UITVOER.write_text(json.dumps(uit, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{besluit['titel']} ({besluit['datum']}): {len(besluit['gemeenten'])} gemeenten, "
          f"{besluit['opgave']['totaal']} plaatsen → {UITVOER.relative_to(WORTEL)}")


if __name__ == "__main__":
    main()
