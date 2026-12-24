#!/usr/bin/env python3
"""
ETL: capaciteitsraming Spreidingswet (Staatscourant) → data/opvang/spreidingswet.json

De provinciale opvangopgave en de indicatieve verdeling van asielopvangplaatsen
per gemeente, zoals de minister van Asiel en Migratie die in de Staatscourant
bekendmaakt.

    python3 scripts/fetch_opvang_spreiding.py --stcrt 2026-9053
    python3 scripts/fetch_opvang_spreiding.py --url https://zoek.officielebekendmakingen.nl/stcrt-2026-9053.pdf
    python3 scripts/fetch_opvang_spreiding.py --zelftest
    python3 scripts/fetch_opvang_spreiding.py --offline

EEN OPVANGPLAATS IS GEEN TE HUISVESTEN PERSOON
    Dit bestand telt bedden voor asielzoekers die nog in procedure zijn. Het
    huisvestingsoverzicht (huisvesting.json) telt mensen met een status die
    een woning moeten krijgen. Woudenberg staat hier voor 88 plaatsen en daar
    voor 12 personen; die twee optellen levert een getal op dat nergens over
    gaat. De validator weigert daarom sleutels die over de bestandsgrens heen
    wijzen.

INDICATIEF IS GEEN OPGAVE
    Tabel 2 is een verdeling 'op basis van de huidige situatie'. De echte
    verdeling maken de gemeenten zelf aan de provinciale regietafel; pas als
    die er niet uitkomen, stelt de minister haar vast. Het veld
    `besluit.status` draagt dat onderscheid, en de pagina toont het als badge.
    Zet die status niet op 'vastgesteld' zonder verdeelbesluit.

Alleen de standaardbibliotheek, plus pdftotext (poppler) op het pad.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from hashlib import sha1
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from adressen import gemeente_bij  # noqa: E402

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "opvang" / "spreidingswet.json"
FIXTURE = WORTEL / "scripts" / "fixtures" / "opvang" / "spreiding_stcrt_2026-9053.txt"
CACHE = WORTEL / "scripts" / ".cache" / "opvang"
GEMEENTEN_INDEX = WORTEL / "data" / "gemeenten" / "index.json"

BEKENDMAKING = "https://zoek.officielebekendmakingen.nl"
# De twaalf provincies. Een vaste lijst is hier verantwoord: ze veranderen
# niet, en de tabellen moeten er precies twaalf hebben.
PROVINCIES = ["Drenthe", "Flevoland", "Fryslân", "Gelderland", "Groningen",
              "Limburg", "Noord-Brabant", "Noord-Holland", "Overijssel",
              "Utrecht", "Zeeland", "Zuid-Holland"]


def _slug(tekst: str) -> str:
    uit = "".join(c.lower() if c.isalnum() else "-" for c in tekst)
    while "--" in uit:
        uit = uit.replace("--", "-")
    return uit.strip("-")


def gebiedsslug(naam: str) -> str:
    """'De Bilt' → 'de-bilt'. Zelfde regel als de stikstofpijplijnen."""
    if g := gemeente_bij(naam):
        return g["adres"]
    return _slug(naam.split("(")[0].strip())


def sluggen(namen: list[str]) -> dict[str, str]:
    """Naam → slug, met de toevoeging erbij zodra die nodig is.

    Nederland heeft twee gemeenten Bergen: Bergen (L.) in Limburg en
    Bergen (NH.) in Noord-Holland. De gewone slugregel gooit de toevoeging weg
    en maakt van allebei 'bergen' — dan overschrijft de ene de andere en klopt
    de landelijke som ineens niet meer. Daarom: de kale naam waar dat kan, de
    volledige naam waar het moet, en dat besluit valt op de hele lijst tegelijk
    zodat dezelfde gemeente altijd dezelfde sleutel krijgt.
    """
    kaal: dict[str, list[str]] = {}
    for naam in namen:
        kaal.setdefault(gebiedsslug(naam), []).append(naam)
    uit = {}
    for slug, groep in kaal.items():
        for naam in groep:
            uit[naam] = slug if len(groep) == 1 else _slug(naam)
    return uit


def haal_op(url: str) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    pad = CACHE / f"spreiding-{sha1(url.encode()).hexdigest()[:16]}.pdf"
    if pad.exists():
        return pad.read_bytes()
    req = urllib.request.Request(url, headers={"User-Agent": "begrotingsblik/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        rauw = r.read()
    if not rauw.startswith(b"%PDF"):
        raise SystemExit(f"{url} levert geen PDF op.")
    pad.write_bytes(rauw)
    return rauw


def naar_tekst(pdf: bytes) -> str:
    exe = shutil.which("pdftotext")
    if not exe:
        raise SystemExit("pdftotext niet gevonden. Installeer poppler.")
    with tempfile.TemporaryDirectory() as tmp:
        bron = Path(tmp) / "bron.pdf"
        bron.write_bytes(pdf)
        uit = Path(tmp) / "bron.txt"
        subprocess.run([exe, "-layout", "-enc", "UTF-8", str(bron), str(uit)],
                       check=True, capture_output=True)
        return uit.read_text(encoding="utf-8")


def getal(tekst: str, waar: str) -> int | None:
    """'7.542' → 7542. Een streepje betekent 'geen', niet nul: een provincie
    die genoeg plekken heeft, heeft geen resterende opgave."""
    t = tekst.strip()
    if t in {"–", "-", "—", ""}:
        return None
    if "." in t and not re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        raise SystemExit(f"{waar}: '{tekst}' is geen getal dat deze tabel kent")
    t = t.replace(".", "")
    if not t.isdigit():
        raise SystemExit(f"{waar}: '{tekst}' is geen getal")
    return int(t)


def lees_tabel1(tekst: str) -> dict:
    """Provincie → opgave, al beschikbaar, nog benodigd."""
    kop = tekst.find("Tabel 1")
    grens = tekst.find("Tabel 2")
    if kop < 0 or grens < 0:
        raise SystemExit(
            "Tabel 1 of Tabel 2 niet gevonden. Is dit de capaciteitsraming?")
    rij = re.compile(r"^\s{2,}(?P<naam>[^\d]*?[^\s\d])\s{2,}(?P<a>[\d.]+)"
                     r"\s{2,}(?P<b>[\d.]+)\s{2,}(?P<c>[\d.]+|[–—-])\s*$")
    uit: dict[str, dict] = {}
    for regel in tekst[kop:grens].splitlines():
        m = rij.match(regel)
        if not m:
            continue
        naam = m.group("naam").strip()
        if naam not in PROVINCIES:
            continue
        uit[gebiedsslug(naam)] = {
            "naam": naam,
            "opgave": getal(m.group("a"), naam),
            "al_beschikbaar": getal(m.group("b"), naam),
            "nog_benodigd": getal(m.group("c"), naam) or 0,
        }
    ontbreekt = [p for p in PROVINCIES if gebiedsslug(p) not in uit]
    if ontbreekt:
        raise SystemExit(f"Tabel 1 mist provincies: {', '.join(ontbreekt)}")
    return uit


def lees_tabel2(tekst: str) -> dict:
    """Gemeente → plaatsen, waarvan geschikt voor amv's."""
    grens = tekst.find("Tabel 2")
    # Naam mag beginnen met een aanhalingsteken ('s-Gravenhage) en spaties,
    # koppeltekens en haakjes dragen (Bergen (NH.), Wijk bij Duurstede).
    rij = re.compile(r"^\s{2,}(?P<naam>[^\d]*?[^\s\d])\s{2,}(?P<a>[\d.]+)"
                     r"\s{2,}(?P<b>[\d.]+)\s*$")
    gelezen: list[tuple[str, int, int]] = []
    for regel in tekst[grens:].splitlines():
        m = rij.match(regel)
        if not m:
            continue
        naam = m.group("naam").strip()
        if naam.lower().startswith(("gemeente", "provincie", "staatscourant")):
            continue
        plaatsen = getal(m.group("a"), naam)
        amv = getal(m.group("b"), naam)
        if plaatsen is None or amv is None:
            raise SystemExit(f"{naam}: lege cel in tabel 2.")
        if amv > plaatsen:
            raise SystemExit(
                f"{naam}: {amv} amv-plaatsen op {plaatsen} plaatsen totaal — de "
                "amv-kolom is een deelverzameling, dus dit kan niet.")
        gelezen.append((naam, plaatsen, amv))

    slugs = sluggen([n for n, _, _ in gelezen])
    uit: dict[str, dict] = {}
    for naam, plaatsen, amv in gelezen:
        slug = slugs[naam]
        if slug in uit:
            raise SystemExit(f"Gemeente '{naam}' staat twee keer in tabel 2.")
        uit[slug] = {"naam": naam, "plaatsen": plaatsen, "waarvan_amv": amv}
    if len(uit) < 300:
        raise SystemExit(
            f"Slechts {len(uit)} gemeenten gelezen uit tabel 2; Nederland heeft er "
            "ruim driehonderd. Waarschijnlijk is de tabelopmaak veranderd.")
    return uit


def ontleed(tekst: str) -> dict:
    provincies = lees_tabel1(tekst)
    gemeenten = lees_tabel2(tekst)

    landelijk_opgave = sum(p["opgave"] for p in provincies.values())
    som_gemeenten = sum(g["plaatsen"] for g in gemeenten.values())
    if som_gemeenten != landelijk_opgave:
        raise SystemExit(
            f"De gemeenten tellen op tot {som_gemeenten} plaatsen, de provincies "
            f"tot {landelijk_opgave}. Er is een rij gemist of dubbel gelezen.")

    datum = None
    m = re.search(r"(\d{1,2}) (\w+) (\d{4})\s*$", tekst[:tekst.find("Tabel 1")],
                  re.MULTILINE)
    maanden = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
               "augustus", "september", "oktober", "november", "december"]
    if m and m.group(2).lower() in maanden:
        datum = (f"{m.group(3)}-{maanden.index(m.group(2).lower()) + 1:02d}"
                 f"-{int(m.group(1)):02d}")

    nummer = None
    n = re.search(r"Staatscourant (\d{4}) nr\. (\d+)", tekst)
    if n:
        nummer = f"{n.group(1)}-{n.group(2)}"

    return {
        "landelijk": {
            "opvangplaatsen": landelijk_opgave,
            "waarvan_amv": sum(g["waarvan_amv"] for g in gemeenten.values()),
        },
        "provincies": provincies,
        "gemeenten": gemeenten,
        "nummer": nummer,
        "datum": datum,
    }


LET_OP = (
    "Opvangplaatsen voor asielzoekers. Niet optellen bij de taakstelling "
    "huisvesting vergunninghouders of bij de Oekraïense ontheemden: dat zijn "
    "andere mensen onder andere regels, en verrekenen levert een getal op dat "
    "niet bestaat."
)

VELDEN = {
    "plaatsen": {
        "label": "Indicatief aantal opvangplaatsen",
        "duiding": {
            "wat": "Het aantal asielopvangplaatsen dat volgens de indicatieve "
                   "verdeling in deze gemeente zou moeten komen.",
            "hoe": "Berekend door het ministerie op basis van inwonertal en "
                   "sociaaleconomische kenmerken, en verminderd met wat er al is.",
            "peildatum": "2026-02-27",
            "bron": "stcrt_spreidingswet_2026",
            "eenheid": "opvangplaatsen",
            "let_op": "Indicatief. De werkelijke verdeling maken gemeenten aan de "
                      "provinciale regietafel; pas als dat niet lukt, stelt de "
                      "minister haar vast.",
        },
    },
    "waarvan_amv": {
        "label": "Waarvan voor alleenstaande minderjarigen",
        "duiding": {
            "wat": "Het deel van de plaatsen dat geschikt moet zijn voor "
                   "alleenstaande minderjarige vreemdelingen.",
            "hoe": "Vast aandeel van de opgave, berekend door het ministerie.",
            "peildatum": "2026-02-27",
            "bron": "stcrt_spreidingswet_2026",
            "eenheid": "opvangplaatsen",
            "let_op": "Deelverzameling van de plaatsen, niet iets wat erbij komt.",
        },
    },
    "opgave": {
        "label": "Provinciale opgave",
        "duiding": {
            "wat": "Het aantal opvangplaatsen dat in deze provincie moet komen.",
            "hoe": "Vastgesteld door de minister van Asiel en Migratie.",
            "peildatum": "2026-02-27",
            "bron": "stcrt_spreidingswet_2026",
            "eenheid": "opvangplaatsen",
        },
    },
    "al_beschikbaar": {
        "label": "Al beschikbaar",
        "duiding": {
            "wat": "Plaatsen die op grond van een bestuursovereenkomst op "
                   "31 december 2028 beschikbaar zijn.",
            "hoe": "Telling door het COA, inclusief openingen in de realisatie- "
                   "of planvormingsfase met een onzekerheidsmarge.",
            "peildatum": "2026-02-01",
            "bron": "stcrt_spreidingswet_2026",
            "eenheid": "opvangplaatsen",
            "let_op": "Andere peildatum dan de opgave, en deels een verwachting.",
        },
    },
    "nog_benodigd": {
        "label": "Nog benodigd",
        "duiding": {
            "wat": "Het verschil tussen de provinciale opgave en wat er al is.",
            "hoe": "Opgave min al beschikbaar; nul als de provincie genoeg heeft.",
            "peildatum": "2026-02-27",
            "bron": "stcrt_spreidingswet_2026",
            "eenheid": "opvangplaatsen",
        },
    },
}


def voeg_samen(bestaand: dict | None, gelezen: dict, url: str, herkomst: str) -> dict:
    uit = bestaand or {}
    uit["schema"] = "opvang-spreiding/1"
    uit["landelijk"] = {
        **uit.get("landelijk", {}),
        **gelezen["landelijk"],
    }
    # De doeldatum staat in de begeleidende Kamerbrief, niet in de tabel; die
    # wordt met de hand bijgehouden en overleeft elke run.
    uit["landelijk"].setdefault("doeldatum", "2028-07-01")
    uit["provincies"] = gelezen["provincies"]
    uit["gemeenten"] = gelezen["gemeenten"]
    besluit = uit.get("besluit", {})
    uit["besluit"] = {
        "titel": f"Staatscourant {gelezen['nummer']}" if gelezen["nummer"]
                 else besluit.get("titel", "Staatscourant"),
        "datum": gelezen["datum"] or besluit.get("datum"),
        "url": url or besluit.get("url", ""),
        # Blijft staan wat er stond: een verdeelbesluit maakt hier
        # 'vastgesteld' van, en dat is een besluit van een mens.
        "status": besluit.get("status", "indicatief"),
    }
    uit["metadata"] = {
        **uit.get("metadata", {}),
        "gegenereerd_op": datetime.now(timezone.utc).date().isoformat(),
        "bron": "Capaciteitsraming, provinciale opvangopgave en indicatieve "
                "verdeling per gemeente (ministerie van Asiel en Migratie)",
        "herkomst": herkomst,
        "toelichting": "De opgave uit de Spreidingswet: hoeveel asielopvang"
                       "plaatsen er per provincie moeten komen en hoe die "
                       "indicatief over gemeenten zijn verdeeld.",
        "let_op": LET_OP,
        # Samenvoegen en niet vervangen: lees_verdeelbesluit.py beschrijft hier
        # ook de kolommen van de verdeelbesluiten, en die blijven bij een
        # nieuwe raming gewoon staan (net als `verdeelbesluiten` zelf).
        "velden": {**uit.get("metadata", {}).get("velden", {}), **VELDEN},
    }
    return uit


def schrijf(data: dict, toon: bool) -> None:
    if toon:
        print(f"\nlandelijk: {data['landelijk']['opvangplaatsen']} plaatsen, "
              f"waarvan {data['landelijk']['waarvan_amv']} amv")
        for slug, p in sorted(data["provincies"].items()):
            print(f"  {p['naam']:16} opgave {p['opgave']:>7} · beschikbaar "
                  f"{p['al_beschikbaar']:>7} · nog nodig {p['nog_benodigd']:>7}")
        print(f"\n{len(data['gemeenten'])} gemeenten gelezen. Enkele:")
        for slug in ["woudenberg", "baarn", "soest", "amersfoort", "den-haag"]:
            g = data["gemeenten"].get(slug)
            if g:
                print(f"  {g['naam']:22} {g['plaatsen']:>6} plaatsen "
                      f"({g['waarvan_amv']} amv)")
    UITVOER.parent.mkdir(parents=True, exist_ok=True)
    UITVOER.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
    print(f"\n{UITVOER.relative_to(WORTEL)} geschreven "
          f"({len(data['gemeenten'])} gemeenten)")


def zelftest() -> None:
    tekst = FIXTURE.read_text(encoding="utf-8")
    d = ontleed(tekst)
    assert d["landelijk"]["opvangplaatsen"] == 88000, d["landelijk"]
    assert d["landelijk"]["waarvan_amv"] == 5600, d["landelijk"]
    assert d["nummer"] == "2026-9053", d["nummer"]
    assert d["datum"] == "2026-02-27", d["datum"]

    u = d["provincies"]["utrecht"]
    assert (u["opgave"], u["al_beschikbaar"], u["nog_benodigd"]) == (7542, 4556, 2986), u
    # Een provincie met genoeg plekken heeft geen opgave meer; het streepje in
    # de tabel wordt nul en niet 'onbekend'.
    assert d["provincies"]["flevoland"]["nog_benodigd"] == 0

    assert len(d["gemeenten"]) == 342, len(d["gemeenten"])
    w = d["gemeenten"]["woudenberg"]
    assert (w["plaatsen"], w["waarvan_amv"]) == (88, 6), w
    for slug, plaatsen in [("baarn", 140), ("bunnik", 102), ("soest", 263),
                           ("de-bilt", 249), ("leusden", 190), ("amersfoort", 883),
                           ("eemnes", 59), ("woerden", 307), ("bunschoten", 129)]:
        assert d["gemeenten"][slug]["plaatsen"] == plaatsen, (slug, d["gemeenten"][slug])
    # Namen met een aanhalingsteken of een accent moeten meekomen. De slug
    # houdt het accent, net als in de stikstofpijplijnen: hij is een sleutel,
    # geen URL, en de gemeentenamen van dit dashboard dragen er geen.
    for slug in ["den-haag", "den-bosch", "sudwest-fryslan"]:
        assert slug in d["gemeenten"], f"{slug} ontbreekt"
    # Beek is uniek en houdt dus de kale slug, ook al draagt de naam een
    # toevoeging. De twee gemeenten Bergen zijn dat niet en krijgen hem wel.
    assert d["gemeenten"]["beek"]["naam"] == "Beek (L.)", d["gemeenten"].get("beek")
    assert "bergen" not in d["gemeenten"], "de twee gemeenten Bergen zijn samengevallen"
    assert d["gemeenten"]["bergen-l"]["naam"] == "Bergen (L.)"
    assert d["gemeenten"]["bergen-nh"]["naam"] == "Bergen (NH.)"

    assert getal("7.542", "t") == 7542
    assert getal("–", "t") is None
    for fout in ["7.54", "12x"]:
        try:
            getal(fout, "t")
        except SystemExit:
            pass
        else:
            raise AssertionError(f"'{fout}' had een fout moeten geven")

    # Een gemeente die meer amv-plaatsen dan plaatsen krijgt, is een leesfout.
    stuk = tekst.replace("Woudenberg                                                   88",
                         "Woudenberg                                                    6")
    if stuk != tekst:
        try:
            ontleed(stuk)
        except SystemExit as e:
            assert "amv" in str(e) or "tellen op tot" in str(e), e
        else:
            raise AssertionError("amv boven totaal had een fout moeten geven")

    print("zelftest geslaagd")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--stcrt", metavar="JJJJ-NR",
                   help="nummer van de Staatscourant, bijvoorbeeld 2026-9053")
    p.add_argument("--url", help="directe link naar de PDF")
    p.add_argument("--pdf", help="lokaal PDF-bestand")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--zelftest", action="store_true")
    p.add_argument("--toon", action="store_true",
                   help="toon de gelezen tabel; het bestand wordt ook geschreven")
    a = p.parse_args()

    if a.zelftest:
        zelftest()
        return

    url = a.url or (f"{BEKENDMAKING}/stcrt-{a.stcrt}.pdf" if a.stcrt else "")
    if a.offline:
        tekst = FIXTURE.read_text(encoding="utf-8")
        herkomst = f"fixture {FIXTURE.relative_to(WORTEL)}"
        url = ""
    elif a.pdf:
        tekst = naar_tekst(Path(a.pdf).read_bytes())
        herkomst = f"lokaal bestand {a.pdf}"
    elif url:
        tekst = naar_tekst(haal_op(url))
        herkomst = url
    else:
        raise SystemExit("Geef --stcrt JJJJ-NR, --url, --pdf of --offline mee.")

    gelezen = ontleed(tekst)
    bestaand = json.loads(UITVOER.read_text(encoding="utf-8")) if UITVOER.exists() else None
    schrijf(voeg_samen(bestaand, gelezen, url, herkomst), a.toon)


if __name__ == "__main__":
    main()
