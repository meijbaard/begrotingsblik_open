#!/usr/bin/env python3
"""
ETL: Overzicht huisvesting vergunninghouders (BZK) → data/opvang/huisvesting.json

De maandelijkse stand van de taakstelling huisvesting vergunninghouders per
gemeente: hoeveel personen de gemeente dit halfjaar moet huisvesten, hoeveel
er tot de peildatum zijn gehuisvest, en hoeveel achterstand of voorsprong dat
oplevert.

    python3 scripts/fetch_opvang_huisvesting.py --zoek 2026-07
    python3 scripts/fetch_opvang_huisvesting.py --url https://open.overheid.nl/... --toon
    python3 scripts/fetch_opvang_huisvesting.py --zelftest
    python3 scripts/fetch_opvang_huisvesting.py --offline     # uit de fixture

DRIE POPULATIES, DRIE BESTANDEN — LEES DIT EERST
    Dit bestand gaat over VERGUNNINGHOUDERS: mensen met een verblijfsstatus
    die een woning moeten krijgen. Dat is iets anders dan asielzoekers, die
    een opvangplek nodig hebben (spreidingswet.json), en iets anders dan
    Oekraïense ontheemden, die onder een eigen richtlijn vallen
    (oekraine.json).

    Die drie worden nergens bij elkaar opgeteld. Woudenberg heeft op
    01-07-2026 een taakstelling van 12 personen en een indicatieve opgave van
    88 opvangplaatsen. "100 nieuwkomers" is geen getal dat bestaat: het telt
    een persoon bij een bed op. De validator (scripts/valideer_opvang.mjs)
    weigert daarom sleutels die over de bestandsgrens heen wijzen.

DE BRON IS EEN PDF, EN DAT IS DE ZWAKKE PLEK
    BZK publiceert dit als opgemaakte tabel, niet als open data. Er is geen
    API en geen CSV. Deze pijplijn leest de PDF via `pdftotext -layout` en
    controleert daarna of de tabel nog is wat hij was:

      * de kolomkoppen moeten in de verwachte volgorde staan (ankerwoorden);
      * elke rij moet exact 11 + <aantal maanden> getallen hebben;
      * de somrelaties moeten kloppen (zie controleer_rij);
      * de provincieregel moet gelijk zijn aan de som van haar gemeenten.

    Bij elke afwijking stopt het script met een foutmelding en de betrokken
    regel erbij. Nooit stil doorgaan: een kolom die één plek opschuift levert
    geen fout op maar een verkeerd getal met de juiste vorm, en dat is precies
    het soort cijfer waar in een raadsvergadering uit wordt geciteerd.

WELKE PROVINCIES
    De publicatie heeft per provincie een eigen overzicht (bij Zuid-Holland
    over twee pagina's). De pijplijn leest elke provincie waarin een gemeente
    van het dashboard ligt; de provincie per gemeente komt uit
    data/iv3/index.json (CBS-gebiedsindeling), met --provincie als
    handmatige keuze. Per peiling staat elke provincieregel onder
    `provincies` en draagt elke gemeente haar `provincie`.

Alleen de standaardbibliotheek, plus pdftotext (poppler) op het pad.
"""
import argparse
import calendar
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from datetime import date, datetime, timezone
from hashlib import sha1
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from adressen import gemeente_bij, tabel  # noqa: E402

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "opvang" / "huisvesting.json"
FIXTURE = WORTEL / "scripts" / "fixtures" / "opvang" / "huisvesting_utrecht_2026-07.txt"
CACHE = WORTEL / "scripts" / ".cache" / "opvang"
GEMEENTEN_INDEX = WORTEL / "data" / "gemeenten" / "index.json"
IV3_INDEX = WORTEL / "data" / "iv3" / "index.json"

# Terugval als data/iv3/index.json geen provincie voor de gemeenten geeft.
PROVINCIE = "Utrecht"
PUBLICATIE_BASIS = "https://www.rijksoverheid.nl/documenten/publicaties"
MAANDNAMEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
              "augustus", "september", "oktober", "november", "december"]
MAAND_AFK = ["jan", "feb", "mrt", "apr", "mei", "juni", "juli", "aug",
             "sep", "okt", "nov", "dec"]

# De kolommen links van de maandkolommen, in de volgorde waarin ze in de PDF
# staan. De sleutels zijn de veldnamen in het contract.
VOOR = ["vorige_stand_begin", "vorige_taakstelling", "vorige_realisatie",
        "stand_begin", "taakstelling", "correcties", "taakstelling_incl"]
# Direct rechts van de maandkolommen, altijd gevuld.
NA_VAST = ["realisatie_tot_peildatum", "tekort"]
# En daarachter twee kolommen die elkaar uitsluiten: bij een gemeente is er
# precies één van gevuld, en welke dat is blijkt alléén uit de positie op de
# regel. Bij de provincieregel zijn ze allebei gevuld — daar zijn het sommen
# over gemeenten met achterstand respectievelijk met voorsprong.

# De kop staat over vier regels en is KOLOMSGEWIJS gebroken: de bovenste regel
# draagt het eerste woord van elke kolomkop, de tweede het tweede woord, enz.
# Een lineaire volgordetoets over de samengevoegde kop werkt daarom niet.
# Wat wél werkt: de bovenste regel draagt de kolomlabels in de juiste volgorde,
# en de rest van de kop moet een paar losse woorden bevatten.
KOP_VOLGORDE = ["stand", "taak-", "realisatie", "stand", "taak-", "taak-"]
KOP_AANWEZIG = ["correcties", "inclusief", "achter/voor", "achterstand", "voorsprong"]


def gebiedsslug(naam: str) -> str:
    """'De Bilt' → 'de-bilt'. Zelfde regel als de stikstofpijplijnen.

    BZK kort af waar het CBS dat niet doet: 'Alphen a/d Rijn' is Alphen aan
    den Rijn, en moet dezelfde slug krijgen als in de rest van het dashboard."""
    if g := gemeente_bij(naam):
        return g["adres"]
    kaal = naam.split("(")[0].strip()
    kaal = re.sub(r"\ba/d\b", "aan den", kaal)
    uit = "".join(c.lower() if c.isalnum() else "-" for c in kaal)
    while "--" in uit:
        uit = uit.replace("--", "-")
    return uit.strip("-")


def gemeenteslugs() -> list[str]:
    """De gemeenten die dit dashboard bedient, uit hun eigen register.

    Niet hier vastleggen: een gemeente die erbij komt hoort niet stil buiten
    de controle te vallen.
    """
    if not GEMEENTEN_INDEX.exists():
        return []
    data = json.loads(GEMEENTEN_INDEX.read_text(encoding="utf-8"))
    rijen = data.get("gemeenten", data if isinstance(data, list) else [])
    return [g["slug"] for g in rijen if g.get("slug")]


def gemeenteprovincies() -> list[str]:
    """Alle provincies, volgens data/landelijk/gemeenten.json."""
    return sorted({g["provincie"] for g in tabel().values()})


def haal_op(url: str) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    pad = CACHE / f"huisvesting-{sha1(url.encode()).hexdigest()[:16]}.pdf"
    if pad.exists():
        return pad.read_bytes()
    req = urllib.request.Request(url, headers={"User-Agent": "begrotingsblik/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        rauw = r.read()
    if not rauw.startswith(b"%PDF"):
        raise SystemExit(
            f"{url} levert geen PDF op (begint met {rauw[:20]!r}). Controleer de "
            "link op de publicatiepagina van Rijksoverheid.")
    pad.write_bytes(rauw)
    return rauw


def naar_tekst(pdf: bytes) -> str:
    """PDF → tekst met behoud van de kolomuitlijning."""
    exe = shutil.which("pdftotext")
    if not exe:
        raise SystemExit(
            "pdftotext niet gevonden. Installeer poppler (brew install poppler); "
            "zonder layout-behoud is deze tabel niet betrouwbaar te lezen.")
    with tempfile.TemporaryDirectory() as tmp:
        bron = Path(tmp) / "bron.pdf"
        bron.write_bytes(pdf)
        uit = Path(tmp) / "bron.txt"
        subprocess.run([exe, "-layout", "-enc", "UTF-8", str(bron), str(uit)],
                       check=True, capture_output=True)
        return uit.read_text(encoding="utf-8")


def zoek_publicatie(maand: str) -> str:
    """Zoekt de PDF-link bij de publicatie van een maand ('2026-07').

    Best effort: Rijksoverheid zet elke maand een nieuwe pagina neer met de
    dag in de URL. Lukt het niet, dan zegt het script welke vlag wél werkt —
    liever een duidelijke stop dan een gok.
    """
    jaar, mnd = (int(x) for x in maand.split("-"))
    for dag in range(1, calendar.monthrange(jaar, mnd)[1] + 1):
        slug = f"overzicht-huisvesting-vergunninghouders-{dag}-{MAANDNAMEN[mnd - 1]}-{jaar}"
        url = f"{PUBLICATIE_BASIS}/{jaar}/{mnd:02d}/{dag:02d}/{slug}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "begrotingsblik/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                html = r.read().decode("utf-8", "replace")
        except Exception:
            continue
        for m in re.finditer(r'href="([^"]+)"', html):
            link = m.group(1)
            if "open.overheid.nl" in link or link.lower().endswith(".pdf"):
                print(f"  gevonden: {url}\n  bestand:  {link}")
                return link
    raise SystemExit(
        f"Geen publicatie gevonden voor {maand}. Zoek de maand op "
        "rijksoverheid.nl ('Overzicht huisvesting vergunninghouders') en geef de "
        "PDF-link mee met --url. Dat is de betrouwbare weg; --zoek is een "
        "hulpmiddel, geen garantie.")


def getal(tekst: str, waar: str) -> int:
    """'1.269' → 1269, '−4' → -4, '12-' → -12. Alles anders is een fout."""
    t = tekst.strip().replace("−", "-").replace("–", "-")
    negatief = t.endswith("-") and len(t) > 1
    if negatief:
        t = t[:-1]
    if t.startswith("-"):
        negatief = True
        t = t[1:]
    if "." in t:
        # Alleen als duizendtalscheiding; een los punt is een leesfout.
        if not re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
            raise SystemExit(f"{waar}: '{tekst}' is geen getal dat deze tabel kent")
        t = t.replace(".", "")
    if not t.isdigit():
        raise SystemExit(f"{waar}: '{tekst}' is geen getal")
    return -int(t) if negatief else int(t)


def lees_kop(regels: list[str], maanden: list[str]) -> None:
    """Controleert of de tabelkop nog is wat hij was.

    Het aantal maandkolommen wordt niet uit de kop geteld maar uit de
    peildatum afgeleid (zie maandsleutels): '1-jan' in de kopregel is geen
    maandkolom maar een datum, en dat verschil is met een woordzoektocht niet
    te maken. De kop dient hier als bevestiging, niet als bron.
    """
    kop = " ".join(regels).lower()
    bovenste = regels[0].lower() if regels else ""
    plek = 0
    for anker in KOP_VOLGORDE:
        volgende = bovenste.find(anker, plek)
        if volgende < 0:
            raise SystemExit(
                f"De kolomkoppen van de tabel zijn veranderd: '{anker}' staat niet "
                f"(meer) op de verwachte plek in de bovenste kopregel.\nGevonden kop:\n  "
                + "\n  ".join(r.strip() for r in regels)
                + "\n\nControleer de publicatie en pas KOP_VOLGORDE aan; niet omzeilen, "
                "want een verschoven kolom levert een verkeerd getal met de juiste vorm.")
        plek = volgende + len(anker)
    for woord in KOP_AANWEZIG:
        if woord not in kop:
            raise SystemExit(
                f"De kolomkop '{woord}' staat niet meer in de tabel.\nGevonden kop:\n  "
                + "\n  ".join(r.strip() for r in regels))
    # De maandafkortingen van de verwachte maanden moeten in de kop staan. Zo
    # merkt het script het als de publicatie over een ander tijdvak gaat dan
    # de peildatum belooft.
    for m in maanden:
        afk = MAAND_AFK[int(m.split("-")[1]) - 1]
        if not re.search(rf"\b{afk}", kop):
            raise SystemExit(
                f"Maand {m} ({afk}) staat niet in de kolomkoppen, terwijl de "
                f"peildatum hem wel verwacht.\nGevonden kop:\n  "
                + "\n  ".join(r.strip() for r in regels))


def maandsleutels(peildatum: date) -> list[str]:
    """De maanden waar de realisatiekolommen over gaan.

    De tabel toont de realisatie per maand sinds het begin van het lopende
    halfjaar. Bij peildatum 1-7-2026 zijn dat januari tot en met juni; bij
    1-1-2026 juli tot en met december; bij 1-3-2026 alleen januari en februari.
    Dat afleiden uit de datum is betrouwbaarder dan het uit de kop tellen: daar
    staat '1-jan' ook als datum in.
    """
    if peildatum.day != 1:
        raise SystemExit(
            f"Peildatum {peildatum} is niet de eerste van de maand; deze "
            "publicatie hoort dat wel te zijn.")
    if peildatum.month == 1:
        begin_jaar, begin_maand = peildatum.year - 1, 7
    elif peildatum.month <= 7:
        begin_jaar, begin_maand = peildatum.year, 1
    else:
        begin_jaar, begin_maand = peildatum.year, 7
    uit = []
    jaar, mnd = begin_jaar, begin_maand
    while (jaar, mnd) < (peildatum.year, peildatum.month):
        uit.append(f"{jaar}-{mnd:02d}")
        mnd += 1
        if mnd == 13:
            jaar, mnd = jaar + 1, 1
    if not uit:
        raise SystemExit(
            f"Peildatum {peildatum} valt op het begin van een halfjaar; dan is er "
            "nog geen realisatie om te lezen.")
    return uit


def lege_maanden(kopregels: list[str], maanden: list[str]) -> int:
    """Hoeveel maandkolommen er staan voor maanden die nog moeten komen.

    Sinds najaar 2026 zet BZK soms het hele halfjaar in de tabel, ook de maand
    die op de peildatum begint. Die kolom staat dan op nul en hoort niet in de
    reeks: een nul zou lezen als 'niemand gehuisvest'."""
    laatste = int(maanden[-1].split("-")[1])
    eind = 6 if laatste <= 6 else 12
    kop = " ".join(kopregels).lower()
    n = 0
    for m in range(laatste + 1, eind + 1):
        if not re.search(rf"(?<![-\w]){MAAND_AFK[m - 1]}[a-z]*\b", kop):
            break
        n += 1
    return n


def controleer_rij(naam: str, rij: dict, maanden: list[str], is_totaal: bool) -> None:
    """De somrelaties die de bron zelf hanteert. Elke afwijking is een stop."""
    som = sum(rij["realisatie_maand"].values())
    if som != rij["realisatie_tot_peildatum"]:
        raise SystemExit(
            f"{naam}: de maandrealisaties tellen op tot {som}, de kolom "
            f"'realisatie tot peildatum' zegt {rij['realisatie_tot_peildatum']}. "
            "Waarschijnlijk is een kolom verschoven.")
    verwacht = rij["stand_begin"] + rij["taakstelling"] + rij["correcties"]
    if verwacht != rij["taakstelling_incl"]:
        raise SystemExit(
            f"{naam}: stand ({rij['stand_begin']}) + taakstelling "
            f"({rij['taakstelling']}) + correcties ({rij['correcties']}) is "
            f"{verwacht}, maar 'taakstelling inclusief' zegt {rij['taakstelling_incl']}.")
    # De bron rekent het tekort als opgave min realisatie: positief is
    # achterstand. Het dashboard draait dat om naar een saldo waarin positief
    # voorsprong betekent, omdat een kaart met '+10' anders het omgekeerde
    # zegt van wat er staat.
    tekort = rij["taakstelling_incl"] - rij["realisatie_tot_peildatum"]
    if tekort != -rij["saldo"]:
        raise SystemExit(
            f"{naam}: de kolom achter/voor zegt {-rij['saldo']}, maar opgave min "
            f"realisatie is {tekort}.")
    if rij["achterstand"] < 0 or rij["voorsprong"] < 0:
        raise SystemExit(
            f"{naam}: achterstand ({rij['achterstand']}) of voorsprong "
            f"({rij['voorsprong']}) is negatief; die kolommen horen tellingen te zijn.")
    if rij["achterstand"] - rij["voorsprong"] != tekort:
        raise SystemExit(
            f"{naam}: achterstand {rij['achterstand']} min voorsprong "
            f"{rij['voorsprong']} is niet het tekort {tekort}.")
    if not is_totaal and rij["achterstand"] and rij["voorsprong"]:
        raise SystemExit(
            f"{naam}: achterstand én voorsprong zijn allebei gevuld. Bij een "
            "gemeente sluit dat elkaar uit; waarschijnlijk is een getal in de "
            "verkeerde kolom terechtgekomen.")
    for m in maanden:
        if m not in rij["realisatie_maand"]:
            raise SystemExit(f"{naam}: maand {m} ontbreekt.")


def kolomgrens(kopregels: list[str]) -> int:
    """De tekstkolom die 'achterstand' van 'voorsprong' scheidt.

    Nodig omdat die twee kolommen elkaar uitsluiten: bij een gemeente staat er
    één getal, en of dat een achterstand of een voorsprong is, blijkt alleen
    uit waar het op de regel staat. pdftotext lijnt de kolommen rechts uit
    onder hun kopwoord, dus het midden tussen beide kopwoorden is de grens.
    """
    for regel in kopregels:
        a, v = regel.lower().find("achterstand"), regel.lower().find("voorsprong")
        if a >= 0 and v > a:
            return (a + len("achterstand") + v) // 2
    raise SystemExit(
        "De koppen 'achterstand' en 'voorsprong' staan niet naast elkaar in de "
        "kop; zonder die twee posities is niet te bepalen in welke kolom een "
        "getal staat.")


def provinciepaginas(tekst: str, provincie: str) -> list[list[str]]:
    """De regels van het overzicht van één provincie, per pagina, vanaf de
    kop. Een grote provincie (Zuid-Holland) loopt over op de volgende pagina,
    met dezelfde kop maar zonder titel; het overzicht eindigt bij de regel
    'totaal <provincie>'."""
    paginas = tekst.split("\f")
    titel = re.compile(rf"Overzicht gemeenten van provincie {re.escape(provincie)}\s*$", re.M)
    eerste = next((i for i, p in enumerate(paginas) if titel.search(p)), None)
    if eerste is None:
        raise SystemExit(
            f"Geen pagina 'Overzicht gemeenten van provincie {provincie}' gevonden. "
            "Is dit het juiste document?")
    totaal = re.compile(rf"^\s*totaal\s+{re.escape(provincie)}\s", re.M | re.I)
    uit = []
    for i in range(eerste, len(paginas)):
        p = paginas[i]
        if i > eerste and "Overzicht gemeenten van provincie" in p:
            break
        regels = p.splitlines()
        if i == eerste:
            start = next(n for n, r in enumerate(regels) if titel.search(r))
            regels = regels[start + 1:]
        else:
            # Een vervolgpagina: vanaf de bovenste kopregel.
            kop = next((n for n, r in enumerate(regels)
                        if KOP_VOLGORDE[0] in r.lower() and KOP_VOLGORDE[1] in r.lower()), None)
            if kop is None:
                raise SystemExit(f"{provincie}: vervolgpagina {i + 1} zonder kolomkop.")
            regels = regels[kop:]
        uit.append(regels)
        if totaal.search(p):
            return uit
    raise SystemExit(f"Geen totaalregel voor {provincie} gevonden.")


def ontleed(tekst: str, peildatum_arg: str | None = None, provincie_naam: str = PROVINCIE) -> dict:
    """Het overzicht van één provincie → één peiling."""
    paginas = provinciepaginas(tekst, provincie_naam)
    # De peildatum staat boven de titel, dus op de hele eerste pagina.
    pagina = next(p for p in tekst.split("\f")
                  if re.search(rf"Overzicht gemeenten van provincie {re.escape(provincie_naam)}\s*$", p, re.M))

    if peildatum_arg:
        peildatum = date.fromisoformat(peildatum_arg)
    else:
        m = re.search(r"Peildatum:\s*(\d{1,2})-(\d{1,2})-(\d{4})", pagina)
        if not m:
            raise SystemExit(
                "Geen peildatum gevonden in de kop. Geef hem mee met --peildatum.")
        peildatum = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))

    maanden = maandsleutels(peildatum)

    # Naam: mag spaties, koppeltekens en een beginnend aanhalingsteken dragen
    # ('s-Gravenhage, Wijk bij Duurstede). Minstens twee spaties scheiden hem
    # van de cijfers.
    naamregel = re.compile(r"^\s*(?P<naam>[^\d]*?[^\s\d])\s{2,}(?=[-−]?\d)")
    getalregel = re.compile(r"[-−–]?\d[\d.]*[-−–]?")

    gemeenten: dict[str, dict] = {}
    provincie: dict | None = None
    leeg_a = leeg_v = 0
    # Per pagina een eigen kop: de kolommen staan op een vervolgpagina op
    # andere posities, dus ook de grens achterstand/voorsprong.
    regels_met_grens = []
    for regels in paginas:
        kopregels = [r for r in regels[:8] if r.strip()][:4]
        lees_kop(kopregels, maanden)
        grens_pagina = kolomgrens(kopregels)
        leeg_pagina = lege_maanden(kopregels, maanden)
        regels_met_grens += [(r, grens_pagina, leeg_pagina) for r in regels]
    for regel, grens, leeg in regels_met_grens:
        vast = len(VOOR) + len(maanden) + leeg + len(NA_VAST)
        m = naamregel.match(regel)
        if not m:
            continue
        naam = m.group("naam").strip()
        laag = naam.lower()
        if laag.startswith(("gemeente", "aantal gemeenten", "pagina", "peildatum")):
            continue
        is_totaal = laag.startswith("totaal")
        # Posities meelezen: de laatste twee kolommen sluiten elkaar uit en
        # zijn alleen uit hun plek op de regel te herkennen.
        treffers = [(x.group(), x.end()) for x in getalregel.finditer(regel, m.end())]
        if len(treffers) < vast:
            raise SystemExit(
                f"Rij '{naam}' heeft {len(treffers)} getallen, verwacht minstens "
                f"{vast} ({len(VOOR)} vaste + {len(maanden)} maanden + "
                f"{len(NA_VAST)}).\n  {regel.rstrip()}")
        if len(treffers) > vast + 2:
            raise SystemExit(
                f"Rij '{naam}' heeft {len(treffers)} getallen, verwacht er hoogstens "
                f"{vast + 2}.\n  {regel.rstrip()}")
        waarden = [getal(x[0], f"{naam}[{i}]") for i, x in enumerate(treffers[:vast])]
        # Kolommen van maanden die nog moeten komen: alleen nullen, en weg ermee.
        na = len(VOOR) + len(maanden)
        if any(waarden[na:na + leeg]):
            raise SystemExit(f"{naam}: een maand ná de peildatum heeft een realisatie "
                             f"({waarden[na:na + leeg]}); waarschijnlijk is een kolom verschoven.")
        del waarden[na:na + leeg]
        achterstand = voorsprong = 0
        for ruw, eind in treffers[vast:]:
            w = getal(ruw, f"{naam}[staart]")
            if eind <= grens:
                achterstand = w
            else:
                # De bron zet de voorsprong als negatief getal neer; het
                # dashboard bewaart hem als telling.
                voorsprong = -w
        rij = {
            "vorige": {
                "stand_begin": waarden[0],
                "taakstelling": waarden[1],
                "realisatie": waarden[2],
            },
            "stand_begin": waarden[3],
            "taakstelling": waarden[4],
            "correcties": waarden[5],
            "taakstelling_incl": waarden[6],
            "realisatie_maand": dict(zip(maanden, waarden[7:7 + len(maanden)])),
            "realisatie_tot_peildatum": waarden[7 + len(maanden)],
            "saldo": -waarden[8 + len(maanden)],
            "achterstand": achterstand,
            "voorsprong": voorsprong,
        }
        if len(treffers) == vast:
            # De bron laat beide laatste kolommen soms leeg (Altena); het saldo zegt
            # dan welke het is. De provinciesom hieronder controleert het.
            rij["achterstand"], rij["voorsprong"] = max(-rij["saldo"], 0), max(rij["saldo"], 0)
            if not is_totaal:
                leeg_a, leeg_v = leeg_a + rij["achterstand"], leeg_v + rij["voorsprong"]
        elif is_totaal and rij["achterstand"] - rij["voorsprong"] != -rij["saldo"]:
            # De totaalregel van de bron telt zo'n lege cel ook niet mee.
            rij["achterstand"], rij["voorsprong"] = rij["achterstand"] + leeg_a, rij["voorsprong"] + leeg_v
        controleer_rij(naam, rij, maanden, is_totaal)
        if is_totaal:
            provincie = rij
            break
        slug = gebiedsslug(naam)
        if slug in gemeenten:
            raise SystemExit(f"{provincie_naam}: '{naam}' staat twee keer in het overzicht.")
        gemeenten[slug] = {"naam": naam, **rij}

    if provincie is None:
        raise SystemExit(f"Geen totaalregel voor {provincie_naam} gevonden.")
    if not gemeenten:
        raise SystemExit("Geen enkele gemeenterij gelezen.")

    # De provincieregel moet de som van haar gemeenten zijn. Dit is de
    # sterkste controle die de bron zelf aanbiedt: een gemiste of dubbel
    # gelezen rij komt hier bovendrijven.
    for veld in ["stand_begin", "taakstelling", "correcties", "taakstelling_incl",
                 "realisatie_tot_peildatum", "saldo", "achterstand", "voorsprong"]:
        som = sum(g[veld] for g in gemeenten.values())
        if som != provincie[veld]:
            raise SystemExit(
                f"De gemeenten tellen voor '{veld}' op tot {som}, de provincieregel "
                f"zegt {provincie[veld]}. Er is een rij gemist of dubbel gelezen.")

    # Het halfjaar volgt uit de eerste gerapporteerde maand, niet uit de
    # peildatum: de peiling van 1 januari gaat over het tweede halfjaar van
    # het jaar ervóór.
    eerste_jaar, eerste_maand = (int(x) for x in maanden[0].split("-"))
    periode = "I" if eerste_maand <= 6 else "II"
    return {
        "peildatum": peildatum.isoformat(),
        "periode": {"label": f"{eerste_jaar}-{periode}", "maanden": maanden},
        "provincie": provincie,
        "gemeenten": gemeenten,
    }


def ontleed_provincies(tekst: str, provincies: list[str], peildatum_arg: str | None = None) -> dict:
    """Meerdere provincies uit één publicatie → één peiling, met per
    provincie haar totaalregel en per gemeente haar provincie."""
    delen = {p: ontleed(tekst, peildatum_arg, p) for p in provincies}
    eerste = next(iter(delen.values()))
    for p, d in delen.items():
        if (d["peildatum"], d["periode"]) != (eerste["peildatum"], eerste["periode"]):
            raise SystemExit(f"{p}: andere peildatum of periode dan {provincies[0]}; "
                             "dat hoort in één publicatie niet te kunnen.")
    gemeenten: dict[str, dict] = {}
    for p, d in delen.items():
        for slug, g in d["gemeenten"].items():
            if slug in gemeenten:
                raise SystemExit(f"'{g['naam']}' staat in {gemeenten[slug]['provincie']} én {p}.")
            gemeenten[slug] = {**g, "provincie": p}
    return {
        "peildatum": eerste["peildatum"],
        "periode": eerste["periode"],
        "provincies": {p: d["provincie"] for p, d in delen.items()},
        "gemeenten": dict(sorted(gemeenten.items())),
    }


def voeg_samen(bestaand: dict | None, peiling: dict, publicatie: dict,
               herkomst: str) -> dict:
    """Nieuwe peiling erbij, handmatige blokken ongemoeid."""
    uit = bestaand or {}
    uit.setdefault("schema", "opvang-huisvesting/1")
    # Vóór de meerprovincie-indeling stond de provincie in metadata.provincie.
    uit.get("metadata", {}).pop("provincie", None)
    peiling = {**peiling, "publicatie": publicatie}
    peilingen = [p for p in uit.get("peilingen", [])
                 if p.get("peildatum") != peiling["peildatum"]]
    peilingen.append(peiling)
    peilingen.sort(key=lambda p: p["peildatum"])
    uit["peilingen"] = peilingen
    # Het landelijke blok komt uit de Staatscourant en wordt met de hand
    # bijgehouden; het overleeft elke run.
    uit.setdefault("landelijk", [])
    uit["metadata"] = {
        **uit.get("metadata", {}),
        "gegenereerd_op": datetime.now(timezone.utc).date().isoformat(),
        "bron": "Overzicht huisvesting vergunninghouders (ministerie van BZK), "
                + ("provincie " if len(peiling["provincies"]) == 1 else "provincies ")
                + " en ".join(peiling["provincies"]),
        "herkomst": herkomst,
        "provincies": list(peiling["provincies"]),
        "toelichting": VELDEN_TOELICHTING,
        "let_op": LET_OP,
        "velden": VELDEN,
    }
    return uit


LET_OP = (
    "Deze cijfers gaan over vergunninghouders die een woning krijgen. Niet "
    "optellen bij de opvangplaatsen uit de Spreidingswet of bij de Oekraïense "
    "ontheemden: dat zijn andere mensen onder andere regels, en verrekenen "
    "levert een getal op dat niet bestaat."
)
VELDEN_TOELICHTING = (
    "Maandcijfers van BZK, gefixeerd op de eerste dag van de maand. De "
    "taakstelling is een halfjaarsopgave, verdeeld naar inwonertal; de "
    "realisatie telt personen die in die periode zijn gehuisvest."
)


def duiding(wat: str, eenheid: str, peildatum: str, let_op: str | None = None) -> dict:
    d = {
        "wat": wat,
        "hoe": "Geteld door het COA en gerapporteerd door BZK; gefixeerde stand "
               "op de eerste dag van de maand.",
        "peildatum": peildatum,
        "bron": "bzk_huisvesting",
        "eenheid": eenheid,
    }
    if let_op:
        d["let_op"] = let_op
    return d


VELDEN: dict = {}


def bouw_velden(peildatum: str) -> None:
    """De duiding per kolom. Peildatum verschuift met de publicatie mee."""
    VELDEN.clear()
    VELDEN.update({
        "taakstelling": {
            "label": "Taakstelling dit halfjaar",
            "duiding": duiding(
                "Het aantal vergunninghouders dat de gemeente in dit halfjaar "
                "moet huisvesten.", "personen", peildatum,
                "Dit is een opgave voor woningen, geen opvangplekken."),
        },
        "correcties": {
            "label": "Correcties",
            "duiding": duiding(
                "Bijstellingen van de taakstelling door BZK, bijvoorbeeld na een "
                "herberekening of een gemeentelijke herindeling.", "personen",
                peildatum),
        },
        "taakstelling_incl": {
            "label": "Taakstelling inclusief achterstand of voorsprong",
            "duiding": duiding(
                "De opgave van dit halfjaar plus het tekort of overschot waarmee "
                "de gemeente het halfjaar begon.", "personen", peildatum,
                "Een negatieve waarde betekent dat de voorsprong groter is dan de "
                "nieuwe opgave; de gemeente hoeft dit halfjaar dan niets te doen."),
        },
        "realisatie_tot_peildatum": {
            "label": "Gehuisvest tot de peildatum",
            "duiding": duiding(
                "Het aantal vergunninghouders dat sinds het begin van het halfjaar "
                "in deze gemeente is gehuisvest.", "personen", peildatum),
        },
        "saldo": {
            "label": "Saldo",
            "duiding": duiding(
                "Gehuisvest min opgave. Positief is voorsprong, negatief is "
                "achterstand.", "personen", peildatum,
                "Een achterstand zegt niets over de bereidheid van een gemeente: "
                "huisvesting hangt aan vrijkomende woningen en aan de koppeling "
                "van kandidaten door het COA."),
        },
    })


def schrijf(data: dict, toon: bool) -> None:
    if toon:
        laatste = data["peilingen"][-1]
        print(f"\nPeiling {laatste['peildatum']} — periode {laatste['periode']['label']}")
        kop = f"{'gemeente':22} {'taakst.':>8} {'incl.':>8} {'gereal.':>8} {'saldo':>8}"
        print(kop)
        print("-" * len(kop))
        for naam_p, p in laatste["provincies"].items():
            for slug, g in sorted(laatste["gemeenten"].items()):
                if g.get("provincie") != naam_p:
                    continue
                print(f"{g['naam'][:22]:22} {g['taakstelling']:8} "
                      f"{g['taakstelling_incl']:8} {g['realisatie_tot_peildatum']:8} "
                      f"{g['saldo']:8}")
            print("-" * len(kop))
            print(f"{('provincie ' + naam_p)[:22]:22} {p['taakstelling']:8} "
                  f"{p['taakstelling_incl']:8} {p['realisatie_tot_peildatum']:8} "
                  f"{p['saldo']:8}")
            print("-" * len(kop))
    UITVOER.parent.mkdir(parents=True, exist_ok=True)
    UITVOER.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
    print(f"\n{UITVOER.relative_to(WORTEL)} geschreven "
          f"({len(data['peilingen'])} peiling(en))")


def zelftest() -> None:
    tekst = FIXTURE.read_text(encoding="utf-8")
    peiling = ontleed(tekst)
    assert peiling["peildatum"] == "2026-07-01", peiling["peildatum"]
    assert peiling["periode"]["label"] == "2026-I", peiling["periode"]
    assert peiling["periode"]["maanden"] == [
        "2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]

    w = peiling["gemeenten"]["woudenberg"]
    assert w["naam"] == "Woudenberg"
    assert w["taakstelling"] == 12, w
    assert w["stand_begin"] == -4, w                    # negatief getal
    assert w["taakstelling_incl"] == 8, w
    assert w["realisatie_tot_peildatum"] == 18, w
    assert w["saldo"] == 10 and w["voorsprong"] == 10 and w["achterstand"] == 0, w

    # Meerwoordige naam en duizendtalpunt.
    assert "utrechtse-heuvelrug" in peiling["gemeenten"]
    assert peiling["provincie"]["taakstelling_incl"] == 1906
    assert peiling["provincie"]["realisatie_tot_peildatum"] == 1269

    # Amersfoort staat in de min: daar is de andere van de twee kolommen gevuld.
    a = peiling["gemeenten"]["amersfoort"]
    assert a["achterstand"] == 222 and a["voorsprong"] == 0, a
    assert a["saldo"] == -222, a
    # Woerden staat voor, met een negatieve stand aan het begin van het halfjaar.
    assert peiling["gemeenten"]["woerden"]["voorsprong"] == 20
    assert peiling["gemeenten"]["woerden"]["achterstand"] == 0
    # De provincieregel draagt beide kolommen: sommen, geen saldo.
    prov = peiling["provincie"]
    assert prov["achterstand"] == 707 and prov["voorsprong"] == 70, prov
    assert prov["saldo"] == -637, prov

    # Alle gemeenten uit Utrecht zitten erin (de fixture is alleen die pagina).
    try:
        iv3 = json.loads(IV3_INDEX.read_text(encoding="utf-8"))
        utrechts = {g["slug"] for g in iv3["gemeenten"] if g.get("slug") and g.get("provincie") == "Utrecht"}
    except (OSError, ValueError, KeyError):
        utrechts = set(gemeenteslugs())
    for slug in gemeenteslugs():
        if slug in utrechts:
            assert slug in peiling["gemeenten"], f"{slug} ontbreekt in de peiling"

    # Meerdere provincies: het overzicht als geheel, met de provincie per gemeente.
    samen = ontleed_provincies(tekst, ["Utrecht"])
    assert samen["provincies"]["Utrecht"] == peiling["provincie"]
    assert samen["gemeenten"]["woudenberg"]["provincie"] == "Utrecht"
    assert gebiedsslug("Alphen a/d Rijn") == "alphen-aan-den-rijn"
    assert gebiedsslug("'s Gravenhage") == "den-haag"

    # Een provincie die over twee pagina's loopt (Zuid-Holland): de tweede
    # pagina heeft dezelfde kop zonder titel, met de kolommen op andere plekken.
    regels = tekst.split("\f")[0].splitlines()
    titel = next(i for i, r in enumerate(regels) if "provincie Utrecht" in r)
    kop = [r for r in regels[titel + 1:titel + 8] if r.strip()][:4]
    eind = next(i for i, r in enumerate(regels) if r.lower().startswith("totaal"))
    tot = regels[eind]
    data = [r for r in regels[titel + 1:eind] if r[:1].strip() and re.search(r"\d", r)
            and not r.lower().startswith("gemeente")]
    knip = len(data) // 2
    twee = ("Overzicht gemeenten van provincie Utrecht\n" + "\n".join(kop) + "\n"
            + "\n".join(data[:knip]) + "\n\f    Pagina 2\n" + "\n".join("  " + r for r in kop) + "\n"
            + "\n".join("  " + r for r in data[knip:]) + "\n  " + tot + "\n")
    twee = regels[0] + "\n" + "\n".join(r for r in regels[:titel] if "Peildatum" in r) + "\n" + twee
    p2 = ontleed(twee)
    assert p2["gemeenten"] == peiling["gemeenten"], "twee pagina's lezen anders dan één"
    assert p2["provincie"] == peiling["provincie"]

    # Getalherkenning.
    assert getal("1.269", "t") == 1269
    assert getal("−4", "t") == -4
    assert getal("12-", "t") == -12
    for fout in ["1.26", "12x", "1.2345"]:
        try:
            getal(fout, "t")
        except SystemExit:
            pass
        else:
            raise AssertionError(f"'{fout}' had een fout moeten geven")

    # Een gewijzigde kop is een harde stop, geen stille verschuiving.
    for oud, nieuw, verwacht in [("Correcties", "Bijstelling", "kolomkop"),
                                 ("voorsprong", "overschot", "voorsprong")]:
        try:
            ontleed(tekst.replace(oud, nieuw))
        except SystemExit as e:
            assert verwacht in str(e), e
        else:
            raise AssertionError(f"'{oud}' → '{nieuw}' had een fout moeten geven")

    # Een verminkt getal mag niet stil worden overgeslagen: de somcontroles
    # moeten het opmerken. Hier gaat de realisatie van maart omhoog, waardoor
    # de maandkolommen niet meer op de realisatie tot de peildatum uitkomen.
    regels = tekst.splitlines()
    for i, r in enumerate(regels):
        if r.startswith("Woudenberg"):
            regels[i] = r.replace("            2       5        0       2",
                                  "            9       5        0       2")
            assert regels[i] != r, "de Woudenberg-rij is van vorm veranderd"
            break
    try:
        ontleed("\n".join(regels))
    except SystemExit as e:
        assert "tellen op tot" in str(e), e
    else:
        raise AssertionError("een onjuiste som had een fout moeten geven")

    # Een tabel met het hele halfjaar in de kop: december telt niet mee op 1 december.
    kop = ["gemeente 1-jan 1e helft 1-jul 1-jul 2e helft juli aug sept okt nov dec 1-jan"]
    tot_nov = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    assert lege_maanden(kop, tot_nov) == 1
    assert lege_maanden(kop, tot_nov + ["2026-12"]) == 0
    assert lege_maanden([kop[0].replace(" dec", "")], tot_nov) == 0

    print("zelftest geslaagd")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", help="directe link naar de PDF van de maandpublicatie")
    p.add_argument("--pdf", help="lokaal PDF-bestand")
    p.add_argument("--zoek", metavar="JJJJ-MM",
                   help="zoek de publicatie van deze maand op rijksoverheid.nl")
    p.add_argument("--peildatum", help="overschrijft de peildatum uit de kop")
    p.add_argument("--provincie", action="append",
                   help="provincie(s) om te lezen; standaard alle")
    p.add_argument("--offline", action="store_true",
                   help="lees de fixture in plaats van de bron")
    p.add_argument("--zelftest", action="store_true")
    p.add_argument("--toon", action="store_true",
                   help="toon de geparsete tabel voordat er geschreven wordt")
    a = p.parse_args()

    if a.zelftest:
        zelftest()
        return

    if a.offline:
        tekst = FIXTURE.read_text(encoding="utf-8")
        herkomst = "fixture scripts/fixtures/opvang/huisvesting_utrecht_2026-07.txt"
        url = ""
    elif a.pdf:
        tekst = naar_tekst(Path(a.pdf).read_bytes())
        herkomst = f"lokaal bestand {a.pdf}"
        url = ""
    else:
        url = a.url or (zoek_publicatie(a.zoek) if a.zoek else None)
        if not url:
            raise SystemExit(
                "Geef --url (de PDF van de maandpublicatie), --zoek JJJJ-MM, "
                "--pdf of --offline mee.")
        tekst = naar_tekst(haal_op(url))
        herkomst = url

    provincies = a.provincie or gemeenteprovincies()
    if a.offline:
        provincies = ["Utrecht"]      # de fixture is alleen de Utrechtse pagina
    print(f"Provincies: {', '.join(provincies)}")
    peiling = ontleed_provincies(tekst, provincies, a.peildatum)
    bouw_velden(peiling["peildatum"])
    bestaand = json.loads(UITVOER.read_text(encoding="utf-8")) if UITVOER.exists() else None
    # De titel draagt de peildatum in gewone taal: hij komt op de pagina in
    # de bronregel te staan, en '2026-07-01' leest daar als een systeemveld.
    dag, maand, jaar = (int(x) for x in reversed(peiling["peildatum"].split("-")))
    publicatie = {
        "titel": f"Overzicht huisvesting vergunninghouders, peildatum "
                 f"{dag} {MAANDNAMEN[maand - 1]} {jaar}",
        "url": url,
        "datum": peiling["peildatum"],
    }
    schrijf(voeg_samen(bestaand, peiling, publicatie, herkomst), a.toon)


if __name__ == "__main__":
    main()
