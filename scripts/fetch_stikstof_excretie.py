#!/usr/bin/env python3
"""
ETL: CBS StatLine 83982NED + 80781ned → data/stikstof/excretie.json

Stikstof- en fosfaatuitscheiding van de veestapel, zoals CBS die publiceert,
plus het aandeel van elke gemeente in de veestapel van haar provincie.

    python3 scripts/fetch_stikstof_excretie.py
    python3 scripts/fetch_stikstof_excretie.py --velden     # wat biedt CBS?
    python3 scripts/fetch_stikstof_excretie.py --zelftest
    python3 scripts/fetch_stikstof_excretie.py --offline    # fixture, fictief

WAAROM HIER GEEN EXCRETIE PER GEMEENTE STAAT — LEES DIT EERST
    De verleiding is groot en de fout is onzichtbaar. 83982NED geeft
    uitscheiding per diercategorie per PROVINCIE; 80781ned geeft dieraantallen
    per GEMEENTE. Je kunt daar een factor uit terugrekenen (uitscheiding
    gedeeld door dieren) en die op een gemeente loslaten. Het resultaat is een
    net getal in kilogrammen dat eruitziet als een meting.

    Dat is onderzocht en afgewezen (02-09-2026). De teruggerekende factor is
    geen landelijke constante. Spreiding tussen de twaalf provincies, gemeten
    als (max − min) ÷ mediaan, met provincies onder 2% van de landelijke
    veestapel weggelaten omdat daar de afronding van de uitscheiding op 10 ton
    de uitkomst regeert:

        melkkoeien              5,0% (2023)  tot  11,7% (2019)
        jongvee melkveehouderij 9,2%         tot  11,7%
        melkvee als geheel     10,8%         tot  15,8%
        geiten                  7,2%         tot  19,6%
        schapen                11,4%         tot  17,8%
        vleesvarkens            2,1% (2023)  tot  52,4% (2022)
        vleeskuikens           13,1%         tot  33,4%
        vleeskalveren          25,3%         tot  37,4%
        leghennen              20,5%         tot  40,3%
        vleeskuikenouderdieren 32,5%         tot  77,3%
        kalkoenen              25,9%         tot 113,0%

    Melkvee is de stabielste categorie en haalt in het slechtste jaar nog
    altijd 15,8%. En dat is spreiding TUSSEN provincies, gebruikt als proxy
    voor spreiding BINNEN een provincie, die we niet kunnen meten en die bij
    minder bedrijven eerder groter dan kleiner is. Twee gestapelde aannames
    onder een cijfer dat een meting lijkt: precies de fout die deze pijplijn
    al twee keer heeft gemaakt in een andere vorm (zie de kop van
    fetch_stikstof_landbouw.py).

    Wat hier dus wél staat:
      A. de uitscheiding zoals CBS die publiceert, per provincie, letterlijk
         overgenomen, zonder omrekening;
      B. het aandeel van de gemeente in de veestapel van haar provincie,
         volledig bínnen 80781ned berekend — zelfde tabel, zelfde definitie,
         zelfde peildatum.

    A en B staan naast elkaar en worden NERGENS met elkaar vermenigvuldigd.
    Doe dat ook niet in de app. De lezer legt het verband zelf, en houdt
    zicht op wat gemeten is en wat niet.

DE TWEEDE VALKUIL: 83982NED KENT GEEN GEMEENTEN
    Als CBS ze ooit toevoegt, wordt bovenstaande overbodig en kan de echte
    reeks erin. Het script controleert daarom bij elke run of er GM-codes zijn
    opgedoken en zegt het als dat zo is.

Alleen de standaardbibliotheek.
"""
import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "stikstof" / "excretie.json"
FIXTURE = WORTEL / "scripts" / "fixtures" / "stikstof" / "excretie_cbs.json"

MEST = "83982NED"          # uitscheiding per diercategorie per regio
TELLING = "80781ned"       # landbouwtelling per gemeente
# De referentietabel die zegt in welke provincie een gemeente ligt. De code
# ervan wordt bij CBS opgezocht en niet hier vastgelegd: er komt elk jaar een
# nieuwe ('Gebieden in Nederland 2026'), en een verlopen code zou hier geen
# foutmelding geven maar een overgeslagen controle.
GEBIEDEN_TITEL = "Gebieden in Nederland"
CBS_GEEN_DATA = {-99995, -99997, -99999}

# De provincies waar de gemeenten van dit dashboard in liggen, plus Nederland
# als schaalreeks. Regio Amersfoort ligt in Utrecht op Nijkerk na; Foodvalley
# ligt deels in Gelderland. Zie fetch_stikstof_landbouw.py voor de gemeenten.
REGIOS = {
    "PV26": ("provincie-utrecht", "Utrecht (PV)", "provincie"),
    "PV25": ("provincie-gelderland", "Gelderland (PV)", "provincie"),
    "NL01": ("nederland", "Nederland", "land"),
}
# Welke gemeente hoort bij welke provincie, voor het aandeel. Namen, geen
# codes — de code wordt bij CBS zelf opgezocht, net als in de landbouwpijplijn.
GEMEENTEN = {
    "PV26": ["Woudenberg", "Leusden", "Amersfoort", "Baarn",
             "Bunschoten", "Eemnes", "Soest", "Renswoude", "Rhenen", "Veenendaal"],
    "PV25": ["Nijkerk", "Barneveld", "Scherpenzeel"],
}


def dashboardgemeenten() -> list[str]:
    """De namen van alle gemeenten van het dashboard, uit data/gemeenten/index.json.

    Bunnik, De Bilt en Woerden ontbraken hierboven, omdat de lijst met de hand
    werd bijgehouden. Wie in index.json staat, krijgt nu altijd een aandeel.
    De provincie van zo'n extra gemeente wordt NIET verondersteld maar bij CBS
    opgezocht (zie vul_provincies_aan): een gemeente aan de verkeerde
    provincie hangen levert een net, fout getal op.
    """
    index = json.loads((WORTEL / "data" / "gemeenten" / "index.json").read_text(encoding="utf-8"))
    return [g["naam"] for g in index.get("gemeenten", []) if g.get("naam")]


def extra_gemeenten() -> list[str]:
    """Dashboardgemeenten die nog niet in GEMEENTEN staan."""
    bekend = {n for namen in GEMEENTEN.values() for n in namen}
    return [n for n in dashboardgemeenten() if n not in bekend]

# BLOK A — wat CBS publiceert, letterlijk. Sleutel → (CBS-veld, label, eenheid).
# De eenheid staat er zoals CBS hem levert; 1 000 kg wordt hier naar ton
# vertaald omdat dat hetzelfde getal is met een leesbare naam.
UITSCHEIDING = {
    "stikstof": dict(
        veld="TotaalStikstofuitscheiding_5", label="Stikstofuitscheiding (N)",
        eenheid="ton N",
        wat="De hoeveelheid stikstof in de mest die de veestapel in een jaar "
            "produceert, vóór gasvormige verliezen in stal en opslag."),
    "stikstof_stal": dict(
        veld="StikstofuitscheidingInDeStal_6", label="Waarvan in de stal",
        eenheid="ton N",
        wat="Het deel van de stikstofuitscheiding dat in de stal terechtkomt."),
    "stikstof_wei": dict(
        veld="StikstofuitscheidingInDeWei_7", label="Waarvan in de wei",
        eenheid="ton N",
        wat="Het deel van de stikstofuitscheiding dat tijdens beweiding in de "
            "wei terechtkomt."),
    "ammoniak": dict(
        veld="AmmoniakemissieN_9", label="Ammoniakemissie (N)", eenheid="ton N",
        wat="De stikstof die als ammoniak vervluchtigt uit stal en opslag. Dit "
            "is de emissiekant; waar het neerslaat staat op Stikstof & natuur."),
    "fosfaat": dict(
        veld="TotaalFosfaatuitscheiding_13", label="Fosfaatuitscheiding (P₂O₅)",
        eenheid="ton P₂O₅",
        wat="De hoeveelheid fosfaat in de mest die de veestapel in een jaar "
            "produceert."),
}
# CBS levert in duizenden kilogrammen; 1 000 kg is precies één ton.
TON_PER_EENHEID = 1.0

# De diercategorieën van de mesttabel. 'telling' noemt de reeks in de
# landbouwtelling die hetzelfde dier beschrijft — puur beschrijvend, om de
# twee blokken naast elkaar leesbaar te maken. Er wordt NIETS mee gerekend;
# zie de kop. Laat dat zo: zodra hier een berekening op leunt, is de koppeling
# tussen twee tabellen met verschillende peildatums een stille foutenbron.
DIERCATEGORIEEN = {
    "A028972": dict(sleutel="rundvee", label="Rundvee", telling="rundvee"),
    "A028975": dict(sleutel="melkkoeien", label="Melk- en kalfkoeien (≥ 2 jaar)",
                    telling="melkkoeien"),
    "A028977": dict(sleutel="jongvee", label="Jongvee melkveehouderij",
                    telling="jongvee"),
    "A028979": dict(sleutel="vleeskalveren", label="Vleeskalveren", telling=None),
    "A028984": dict(sleutel="schapen", label="Schapen", telling="schapen"),
    "A028985": dict(sleutel="geiten", label="Geiten", telling="geiten"),
    "A028988": dict(sleutel="paarden", label="Paarden en pony's", telling=None),
    "A028991": dict(sleutel="varkens", label="Varkens", telling="varkens"),
    "A028995": dict(sleutel="pluimvee", label="Pluimvee", telling=None),
    "A028997": dict(sleutel="leghennen", label="Leghennen", telling=None),
    "A028999": dict(sleutel="vleeskuikens", label="Vleeskuikens", telling=None),
    "T001264": dict(sleutel="totaal", label="Totale veestapel", telling=None),
}

# BLOK B — het aandeel. Volledig binnen 80781ned: gemeente gedeeld door
# provincie, zelfde tabel en zelfde peildatum (dieren 1 april). Deze velden
# staan in de groep 'Aantal dieren' respectievelijk 'Oppervlakte'; de
# groepsbewaking hieronder eist dat, om dezelfde reden als in de
# landbouwpijplijn.
DIEREN = "Aantal dieren"
OPPERVLAKTE = "Oppervlakte"
AANDEEL = {
    "rundvee": dict(veld="RundveeTotaal_84", groep=DIEREN, label="Rundvee"),
    "melkkoeien": dict(veld="MelkEnKalfkoeien2Jaar_88", groep=DIEREN,
                       label="Melk- en kalfkoeien (≥ 2 jaar)"),
    "jongvee": dict(veld="JongveeVoorDeMelkveehouderij_85", groep=DIEREN,
                    label="Jongvee melkveehouderij"),
    "varkens": dict(veld="VarkensTotaal_121", groep=DIEREN, label="Varkens"),
    "kippen": dict(veld="KippenTotaal_125", groep=DIEREN, label="Kippen"),
    "schapen": dict(veld="Schapen_95", groep=DIEREN, label="Schapen"),
    "geiten": dict(veld="GeitenTotaal_96", groep=DIEREN, label="Geiten"),
    "melkgeiten": dict(veld="Melkgeiten_97", groep=DIEREN, label="Melkgeiten"),
    "cultuurgrond": dict(veld="Cultuurgrond_3", groep=OPPERVLAKTE,
                         label="Cultuurgrond"),
}


def get_json(url: str, pogingen: int = 3) -> dict:
    # De regiosleutels van CBS dragen spaties ("PV26  "), dus de URL moet
    # gecodeerd worden. De OData-leestekens blijven daarbij zoals ze zijn.
    url = urllib.parse.quote(url, safe=":/?&=$,'()")
    for n in range(1, pogingen + 1):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as exc:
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


def schoon(waarde):
    """CBS-sentinels blijven een gat en worden nooit een nul."""
    if waarde is None:
        return None
    try:
        v = float(waarde)
        return None if int(v) in CBS_GEEN_DATA else v
    except (TypeError, ValueError):
        return None


def groepspad(props: list[dict]) -> dict[str, str]:
    """Onderwerpsleutel → volledige groepsnaam ('Graasdieren > Aantal dieren').

    Identiek aan de landbouwpijplijn, en om dezelfde reden: 80781ned zet elk
    onderwerp twee keer neer, één keer als omvang en één keer als aantal
    bedrijven, met dezelfde titel.
    """
    groepen = {str(p.get("ID")): p for p in props if p.get("Type") == "TopicGroup"}

    def pad(gid: str, diep: int = 0) -> str:
        g = groepen.get(str(gid))
        if not g or diep > 5:
            return ""
        ouder = pad(g.get("ParentID"), diep + 1) if g.get("ParentID") is not None else ""
        titel = g.get("Title") or ""
        return f"{ouder} > {titel}".strip(" >") if ouder else titel

    return {p["Key"]: pad(p.get("ParentID")) for p in props if p.get("Type") == "Topic"}


def bewaak_groepen(props: list[dict], specs: dict | None = None) -> dict[str, str]:
    """Eist dat elk aandeelveld in de verwachte onderwerpgroep zit.

    Levert sleutel → groepspad. Een veld dat bestaat maar in de bedrijvenkolom
    zit, is een harde fout: dat levert 'Baarn heeft 12% van de Utrechtse
    geiten' op terwijl het over bedrijven gaat.
    """
    specs = specs if specs is not None else AANDEEL
    paden = groepspad(props)
    uit: dict[str, str] = {}
    for sleutel, spec in specs.items():
        veld, verwacht = spec["veld"], spec["groep"]
        if veld not in paden:
            raise SystemExit(
                f"CBS-veld '{veld}' voor '{sleutel}' bestaat niet in {TELLING}. "
                "Waarschijnlijk hernummerd; controleer met --velden.")
        pad = paden[veld]
        if verwacht not in pad:
            raise SystemExit(
                f"'{sleutel}' wijst naar '{veld}', maar dat staat in groep "
                f"'{pad}' en niet in '{verwacht}'. Dat is de kolomfout die deze "
                "pijplijn eerder twee keer heeft gemaakt — niet omzeilen, "
                "maar de juiste sleutel opzoeken met --velden.")
        uit[sleutel] = pad
    return uit


def regiofilter(sleutels: list[str]) -> str:
    """OData-filter op een reeks regiosleutels, met hun spaties en al.

    CBS weigert elke query die meer dan 10.000 rijen zou opleveren. Zonder dit
    filter valt de hele tabel eronder en breekt het script af met een
    500 — geen leeg bestand, maar ook geen data.
    """
    return "(" + " or ".join(f"RegioS eq '{s}'" for s in sleutels) + ")"


def jaar_van(periode: str) -> str:
    return str(periode)[:4]


def gebiedsslug(naam: str) -> str:
    kaal = naam.split("(")[0].strip()
    uit = "".join(c.lower() if c.isalnum() else "-" for c in kaal)
    while "--" in uit:
        uit = uit.replace("--", "-")
    return uit.strip("-")


def zoek_gemeentecodes(regios: list[dict]) -> dict[str, tuple[str, str, str]]:
    """Naam → (cbs_code, slug, provinciecode), opgezocht in de tabel zelf.

    Codes uit het hoofd invullen is precies hoe de eerdere fout in deze
    pijplijn ontstond: een verkeerde code levert geen foutmelding op maar een
    ontbrekende reeks.
    """
    per_titel = {(r.get("Title") or "").strip().lower(): r for r in regios}
    uit: dict[str, tuple[str, str, str]] = {}
    # Extra dashboardgemeenten krijgen nog geen provincie (''): die vult
    # vul_provincies_aan in uit de officiële CBS-indeling.
    paren = [(pv, n) for pv, namen in GEMEENTEN.items() for n in namen]
    paren += [("", n) for n in extra_gemeenten()]
    for pv, naam in paren:
        r = per_titel.get(naam.strip().lower())
        if r is None:
            print(f"  [waarschuwing] gemeente '{naam}' niet gevonden in {TELLING}")
            continue
        uit[naam] = (r["Key"].strip(), gebiedsslug(naam), pv)
    return uit


def vul_provincies_aan(codes: dict[str, tuple[str, str, str]],
                       officieel: dict[str, tuple[str, str]]) -> dict[str, tuple[str, str, str]]:
    """Geeft gemeenten zonder provincie de provincie die CBS ze geeft.

    Alleen provincies die in REGIOS staan tellen: daar halen we de noemer van.
    Een gemeente in een andere provincie zou anders een aandeel krijgen over
    een provinciereeks die we niet ophalen — die valt hier hardop weg.
    """
    uit = {}
    for naam, (code, slug, pv) in codes.items():
        if not pv:
            echt = officieel.get(code)
            if echt is None or echt[0] not in REGIOS:
                print(f"  [waarschuwing] {naam} ({code}): provincie "
                      f"{echt[0] if echt else 'onbekend'} wordt niet opgehaald; "
                      "geen aandeel.")
                continue
            pv = echt[0]
        uit[naam] = (code, slug, pv)
    return uit


def provincieregio(code: str, naam: str) -> tuple[str, str, str]:
    """De REGIOS-ingang voor een provincie zoals CBS die noemt: 'Zuid-Holland'
    → ('provincie-zuid-holland', 'Zuid-Holland (PV)', 'provincie')."""
    return (f"provincie-{gebiedsslug(naam)}", f"{naam} (PV)", "provincie")


def breid_regios_uit() -> list[str]:
    """Haalt ook de provincies op waar de extra dashboardgemeenten liggen.

    REGIOS bovenin kent Utrecht en Gelderland. Een dashboardgemeente in een
    andere provincie (Kaag en Braassem, Zuid-Holland) zou anders hardop
    wegvallen bij het aandeel — terecht, want zonder provinciereeks is er
    geen noemer. Hier komt die provinciereeks erbij, met de provincie die
    CBS zelf aan de gemeente geeft; nooit uit een aanname. Geeft de
    toegevoegde provinciecodes terug.
    """
    extra = extra_gemeenten()
    if not extra:
        return []
    regios = get_json(f"https://opendata.cbs.nl/ODataApi/odata/{TELLING}/RegioS?$format=json")
    per_titel = {(r.get("Title") or "").strip().lower(): r["Key"].strip() for r in regios.get("value", [])}
    officieel = officiele_indeling()[1]
    nieuw = []
    for naam in extra:
        echt = officieel.get(per_titel.get(naam.strip().lower(), ""))
        if echt and echt[0] not in REGIOS:
            REGIOS[echt[0]] = provincieregio(*echt)
            nieuw.append(echt[0])
            print(f"  Provincie {echt[1]} ({echt[0]}) erbij voor {naam}, volgens CBS.")
    return nieuw


def nieuwste_gebiedentabel() -> str:
    """De identifier van de recentste 'Gebieden in Nederland'-tabel."""
    rijen = alle_rijen(
        "https://opendata.cbs.nl/ODataCatalog/Tables?$format=json"
        f"&$select=Identifier,Title&$filter=substringof('{GEBIEDEN_TITEL}',Title)")
    kandidaten = []
    for r in rijen:
        staart = (r.get("Title") or "").strip().rsplit(" ", 1)[-1]
        if staart.isdigit() and r.get("Identifier"):
            kandidaten.append((int(staart), r["Identifier"]))
    if not kandidaten:
        raise SystemExit(
            f"Geen '{GEBIEDEN_TITEL}'-tabel gevonden in de CBS-catalogus. Zonder "
            "die tabel is de koppeling gemeente→provincie niet te bevestigen, en "
            "een verkeerde koppeling levert een aandeel op dat klopt als getal en "
            "over de verkeerde provincie gaat.")
    return max(kandidaten)[1]


def provincie_per_gemeente(tabel: str) -> dict[str, tuple[str, str]]:
    """Gemeentecode → (provinciecode, provincienaam), volgens CBS zelf.

    Het veld wordt op zijn groepspad gezocht ('… > Provincies') en niet op een
    onthouden sleutel: die tabel wordt elk jaar opnieuw uitgegeven en de
    nummering schuift mee.
    """
    props = get_json(f"https://opendata.cbs.nl/ODataApi/odata/{tabel}/DataProperties?$format=json")
    paden = groepspad(props.get("value", []))
    codeveld = naamveld = None
    for prop in props.get("value", []):
        if prop.get("Type") != "Topic" or "Provincies" not in paden.get(prop["Key"], ""):
            continue
        titel = (prop.get("Title") or "").strip().lower()
        if titel == "code":
            codeveld = prop["Key"]
        elif titel == "naam":
            naamveld = prop["Key"]
    if not codeveld or not naamveld:
        raise SystemExit(
            f"In {tabel} is de groep 'Provincies' niet gevonden. Controleer de "
            "tabel met --velden voordat je deze controle uitzet.")
    rijen = alle_rijen(
        f"https://opendata.cbs.nl/ODataApi/odata/{tabel}/TypedDataSet?$format=json"
        f"&$select=RegioS,{codeveld},{naamveld}")
    uit = {}
    for r in rijen:
        gm = (r.get("RegioS") or "").strip()
        code = (r.get(codeveld) or "").strip()
        naam = (r.get(naamveld) or "").strip()
        if gm.startswith("GM") and code.startswith("PV"):
            uit[gm] = (code, naam)
    return uit


_INDELING: tuple[str, dict] | None = None


def officiele_indeling() -> tuple[str, dict[str, tuple[str, str]]]:
    """De recentste CBS-gebiedsindeling, één keer per run opgehaald."""
    global _INDELING
    if _INDELING is None:
        tabel = nieuwste_gebiedentabel()
        _INDELING = (tabel, provincie_per_gemeente(tabel))
    return _INDELING


def controleer_provinciekoppeling(codes: dict[str, tuple[str, str, str]]) -> str:
    """Toetst GEMEENTEN tegen de indeling van CBS. Afwijking is een harde fout.

    Deze lijst is met de hand ingetypt, en een gemeente aan de verkeerde
    provincie hangen levert geen zichtbare storing op: het aandeel wordt dan
    gewoon een ander, kleiner getal over de verkeerde noemer. Alleen een
    controle tegen de officiële indeling vangt dat.
    """
    tabel, officieel = officiele_indeling()
    fouten = []
    for naam, (code, _slug, pv) in sorted(codes.items()):
        echt = officieel.get(code)
        if echt is None:
            fouten.append(f"{naam} ({code}) staat niet in {tabel}")
        elif echt[0] != pv:
            fouten.append(
                f"{naam} staat hier onder {pv} ({REGIOS.get(pv, ('?', '?'))[1]}) "
                f"maar ligt volgens CBS in {echt[0]} ({echt[1]})")
    if fouten:
        raise SystemExit("Koppeling gemeente→provincie klopt niet:\n  "
                         + "\n  ".join(fouten))
    print(f"  Provinciekoppeling bevestigd tegen {tabel} "
          f"({len(codes)} gemeenten).")
    return tabel


def controleer_geen_gemeenten(regios_mest: list[dict]) -> list[str]:
    """Zijn er GM-codes opgedoken in de mesttabel?

    Zo ja, dan publiceert CBS uitscheiding voortaan per gemeente en kan de
    echte reeks de plaats innemen van het aandeel. Dat is goed nieuws en moet
    dus opvallen, niet stilletjes langsgaan.
    """
    return sorted(r["Key"].strip() for r in regios_mest
                  if r.get("Key", "").strip().upper().startswith("GM"))


def zelftest() -> int:
    """Toetst de bewakingen die een stil verkeerd cijfer moeten tegenhouden."""
    fouten = []

    # 1. De groepsbewaking op de aandeelvelden — dezelfde val als in de
    #    landbouwpijplijn: dezelfde titel in twee kolomgroepen.
    props = [
        dict(Type="TopicGroup", ID=10, ParentID=None, Key="", Title="Graasdieren"),
        dict(Type="TopicGroup", ID=11, ParentID=10, Key="", Title="Aantal dieren"),
        dict(Type="TopicGroup", ID=12, ParentID=11, Key="", Title="Geiten"),
        dict(Type="TopicGroup", ID=13, ParentID=10, Key="", Title="Aantal bedrijven"),
        dict(Type="TopicGroup", ID=14, ParentID=13, Key="", Title="Geiten"),
        dict(Type="Topic", ID=15, ParentID=12, Key="GeitenTotaal_96", Title="Geiten, totaal"),
        dict(Type="Topic", ID=16, ParentID=14, Key="GeitenTotaal_115", Title="Geiten, totaal"),
    ]
    goed = {"geiten": dict(AANDEEL["geiten"])}
    try:
        pad = bewaak_groepen(props, goed)
        if "Aantal dieren" not in pad.get("geiten", ""):
            fouten.append(f"de dierenkolom werd niet herkend: {pad.get('geiten')!r}")
    except SystemExit as exc:
        fouten.append(f"de juiste kolom werd afgewezen: {exc}")

    fout = {"geiten": dict(AANDEEL["geiten"], veld="GeitenTotaal_115")}
    try:
        bewaak_groepen(props, fout)
        fouten.append("een veld uit de bedrijvenkolom werd geaccepteerd")
    except SystemExit:
        pass

    weg = {"geiten": dict(AANDEEL["geiten"], veld="GeitenTotaal_999")}
    try:
        bewaak_groepen(props, weg)
        fouten.append("een niet-bestaand veld werd geaccepteerd")
    except SystemExit:
        pass

    # 2. Het aandeel is een verhouding binnen één tabel en mag nooit boven de
    #    honderd procent uitkomen. Doet hij dat wel, dan is er een gemeente aan
    #    de verkeerde provincie gehangen.
    if aandeel_pct(120, 100) is not None:
        fouten.append("een aandeel boven 100% wordt niet tegengehouden")
    if aandeel_pct(25, 100) != 25.0:
        fouten.append("een gewoon aandeel wordt verkeerd berekend")
    if aandeel_pct(5, 0) is not None:
        fouten.append("deling door een lege provinciereeks levert een getal op")
    if aandeel_pct(0, 100) != 0.0:
        fouten.append("een echte nul verdwijnt uit het aandeel")

    # 3. De sentinels blijven een gat.
    if schoon(-99997) is not None or schoon(".") is not None:
        fouten.append("een onderdrukte cel wordt niet als ontbrekend behandeld")
    if schoon(0) != 0.0:
        fouten.append("een echte nul verdwijnt")

    # 4. De belofte van dit bestand: geen enkele diercategorie mag een
    #    omrekening naar gemeenteniveau meedragen. Zodra iemand hier een
    #    'factor' bij zet, is de afgewezen redenering alsnog binnengeslopen.
    for code, spec in DIERCATEGORIEEN.items():
        if "factor" in spec or "excretiefactor" in spec:
            fouten.append(f"diercategorie {code} draagt een omrekenfactor — "
                          "zie de kop: dat is bewust afgewezen")

    # 5. De gemeentelijst mag geen gemeente twee keer aan een provincie hangen.
    alle = [n for namen in GEMEENTEN.values() for n in namen]
    if len(alle) != len(set(alle)):
        dubbel = sorted({n for n in alle if alle.count(n) > 1})
        fouten.append(f"gemeente in twee provincies: {', '.join(dubbel)}")

    # 6. De provincie van een extra dashboardgemeente komt van CBS, nooit uit
    #    een aanname; buiten de opgehaalde provincies valt hij hardop weg.
    proef = {"Bunnik": ("GM0312", "bunnik", ""), "Woudenberg": ("GM0351", "woudenberg", "PV26"),
             "Elders": ("GM9999", "elders", "")}
    aangevuld = vul_provincies_aan(proef, {"GM0312": ("PV26", "Utrecht"),
                                           "GM9999": ("PV28", "Zuid-Holland")})
    if aangevuld.get("Bunnik", ("", "", ""))[2] != "PV26":
        fouten.append("de provincie van een extra gemeente wordt niet uit CBS aangevuld")
    if "Elders" in aangevuld:
        fouten.append("een gemeente in een niet-opgehaalde provincie krijgt toch een aandeel")
    if aangevuld.get("Woudenberg", ("", "", ""))[2] != "PV26":
        fouten.append("een bekende koppeling wordt overschreven")

    # 6b. Een provincie die erbij komt voor een extra dashboardgemeente krijgt
    #     dezelfde vorm als de vaste: eigen slug, nooit die van een gemeente.
    if provincieregio("PV28", "Zuid-Holland") != ("provincie-zuid-holland", "Zuid-Holland (PV)", "provincie"):
        fouten.append("een toegevoegde provincie krijgt niet de vorm van REGIOS")

    # 7. Elke dashboardgemeente zit in de opvraag (vast of als extra).
    alle_namen = set(alle) | set(extra_gemeenten())
    ontbreekt = [n for n in dashboardgemeenten() if n not in alle_namen]
    if ontbreekt:
        fouten.append(f"dashboardgemeenten niet opgevraagd: {', '.join(ontbreekt)}")

    for f in fouten:
        print("  FOUT:", f)
    print("Zelftest excretie:", "geslaagd" if not fouten else f"{len(fouten)} fout(en)")
    return 1 if fouten else 0


def aandeel_pct(deel, geheel):
    """Het aandeel van een gemeente in haar provincie, in procenten.

    Levert None wanneer het niet kan of niet klopt. Een aandeel boven 100% is
    geen afrondingskwestie maar een koppelfout — een gemeente aan de verkeerde
    provincie — en die hoort een gat te worden, geen getal.
    """
    if deel is None or geheel is None or geheel <= 0:
        return None
    pct = deel / geheel * 100
    if pct > 100.0001:
        return None
    return round(pct, 2)


def haal_mest(vanaf: int) -> tuple[dict, list[str]]:
    """Blok A: de uitscheiding zoals CBS die publiceert, per provincie."""
    props = get_json(f"https://opendata.cbs.nl/ODataApi/odata/{MEST}/DataProperties?$format=json")
    bekend = {p["Key"] for p in props.get("value", []) if p.get("Type") == "Topic"}
    for sleutel, spec in UITSCHEIDING.items():
        if spec["veld"] not in bekend:
            raise SystemExit(
                f"CBS-veld '{spec['veld']}' voor '{sleutel}' bestaat niet in {MEST}. "
                "Controleer met --velden.")

    regios = get_json(f"https://opendata.cbs.nl/ODataApi/odata/{MEST}/RegioS?$format=json")
    gemeenten_in_mest = controleer_geen_gemeenten(regios.get("value", []))

    sleutels = [r["Key"] for r in regios.get("value", [])
                if r["Key"].strip() in REGIOS]
    if not sleutels:
        raise SystemExit(f"Geen van de regio's {sorted(REGIOS)} gevonden in {MEST}.")
    velden = ",".join(spec["veld"] for spec in UITSCHEIDING.values())
    rijen = alle_rijen(
        f"https://opendata.cbs.nl/ODataApi/odata/{MEST}/TypedDataSet?$format=json"
        f"&$select=Diercategorie,RegioS,Perioden,{velden}"
        f"&$filter={regiofilter(sleutels)}")

    uit: dict = {}
    for r in rijen:
        code = (r.get("RegioS") or "").strip()
        if code not in REGIOS:
            continue
        jaar = jaar_van(r.get("Perioden"))
        if not jaar.isdigit() or int(jaar) < vanaf:
            continue
        cat = (r.get("Diercategorie") or "").strip()
        if cat not in DIERCATEGORIEEN:
            continue
        slug = REGIOS[code][0]
        sleutel = DIERCATEGORIEEN[cat]["sleutel"]
        for naam, spec in UITSCHEIDING.items():
            waarde = schoon(r.get(spec["veld"]))
            if waarde is None:
                continue
            (uit.setdefault(slug, {}).setdefault(sleutel, {})
                .setdefault(naam, {})[jaar]) = round(waarde * TON_PER_EENHEID, 1)
    return uit, gemeenten_in_mest


def haal_aandeel(vanaf: int) -> tuple[dict, dict]:
    """Blok B: het aandeel van elke gemeente in de veestapel van haar provincie.

    Volledig binnen 80781ned. De provinciereeks is de noemer; die komt uit
    dezelfde tabel en dezelfde peildatum als de teller, zodat het aandeel een
    exacte verhouding is en geen benadering. Dat is nagerekend: de gemeenten
    tellen tot op de eenheid op tot het landelijke totaal.
    """
    props = get_json(f"https://opendata.cbs.nl/ODataApi/odata/{TELLING}/DataProperties?$format=json")
    paden = bewaak_groepen(props.get("value", []))

    regios = get_json(f"https://opendata.cbs.nl/ODataApi/odata/{TELLING}/RegioS?$format=json")
    codes = zoek_gemeentecodes(regios.get("value", []))
    if not codes:
        raise SystemExit(f"Geen enkele gemeente teruggevonden in {TELLING}.")
    codes = vul_provincies_aan(codes, officiele_indeling()[1])

    gebiedentabel = controleer_provinciekoppeling(codes)

    # De provincie van elke gemeente is de noemer — ook een provincie die er
    # via breid_regios_uit() bij kwam en dus niet in GEMEENTEN staat.
    nodig = {c for c, _, _ in codes.values()} | {pv for _, _, pv in codes.values()}
    sleutels = [r["Key"] for r in regios.get("value", [])
                if r["Key"].strip() in nodig]
    velden = ",".join(spec["veld"] for spec in AANDEEL.values())
    rijen = alle_rijen(
        f"https://opendata.cbs.nl/ODataApi/odata/{TELLING}/TypedDataSet?$format=json"
        f"&$select=RegioS,Perioden,{velden}"
        f"&$filter={regiofilter(sleutels)}")

    ruw: dict[tuple[str, str], dict] = {}
    for r in rijen:
        code = (r.get("RegioS") or "").strip()
        if code not in nodig:
            continue
        jaar = jaar_van(r.get("Perioden"))
        if not jaar.isdigit() or int(jaar) < vanaf:
            continue
        ruw[(code, jaar)] = r

    uit: dict = {}
    for naam, (code, slug, pv) in sorted(codes.items()):
        for (c, jaar), rij in ruw.items():
            if c != code:
                continue
            prov = ruw.get((pv, jaar))
            if prov is None:
                continue
            for sleutel, spec in AANDEEL.items():
                deel = schoon(rij.get(spec["veld"]))
                geheel = schoon(prov.get(spec["veld"]))
                pct = aandeel_pct(deel, geheel)
                if pct is None:
                    continue
                g = uit.setdefault(slug, {
                    "naam": naam,
                    "provincie": REGIOS[pv][0],
                    "provincienaam": REGIOS[pv][1],
                    "reeksen": {},
                })
                g["reeksen"].setdefault(sleutel, {})[jaar] = pct

    # Een gemeente zonder enkele reeks is een stille uitval: de pagina toont
    # dan een lege kaart alsof er niets te melden valt.
    leeg = [n for n, (_c, slug, _p) in codes.items() if slug not in uit]
    for naam in leeg:
        print(f"  [waarschuwing] geen enkel aandeel berekend voor {naam}")
    return uit, {"groepspaden": paden, "gebiedentabel": gebiedentabel}


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vanaf", type=int, default=2019,
                    help="eerste peiljaar (standaard 2019, het referentiejaar van de emissiedoelen)")
    ap.add_argument("--velden", action="store_true",
                    help="toon de onderwerpen van beide tabellen met hun groep en stop")
    ap.add_argument("--offline", action="store_true",
                    help="draai op de fixture (fictieve cijfers)")
    ap.add_argument("--zelftest", action="store_true",
                    help="toets de bewakingen en stop")
    args = ap.parse_args()

    if args.zelftest:
        return zelftest()

    if args.velden:
        for tabel in (MEST, TELLING):
            props = get_json(
                f"https://opendata.cbs.nl/ODataApi/odata/{tabel}/DataProperties?$format=json")
            paden = groepspad(props.get("value", []))
            print(f"\n=== {tabel} ===")
            for p in props.get("value", []):
                if p.get("Type") != "Topic":
                    continue
                print(f"  {p['Key']:44} {str(p.get('Unit')):11} {paden.get(p['Key'], '')}")
        return 0

    if args.offline:
        if not FIXTURE.exists():
            raise SystemExit(f"Fixture ontbreekt: {FIXTURE}")
        gegevens = json.loads(FIXTURE.read_text(encoding="utf-8"))
        uitscheiding, gemeenten_in_mest = gegevens["uitscheiding"], []
        aandeel = gegevens["aandeel"]
        paden = {"groepspaden": gegevens.get("groepspaden", {}), "gebiedentabel": None}
    else:
        breid_regios_uit()
        print(f"Ophalen uitscheiding uit {MEST} …")
        uitscheiding, gemeenten_in_mest = haal_mest(args.vanaf)
        print(f"Ophalen veestapel uit {TELLING} …")
        aandeel, paden = haal_aandeel(args.vanaf)

    if not uitscheiding:
        raise SystemExit(
            "Geen uitscheidingscijfers overgehouden — een leeg bestand wegschrijven "
            "zou de pagina stilletjes leegmaken. Controleer --vanaf en de regiocodes.")
    if not aandeel:
        raise SystemExit("Geen aandeelcijfers overgehouden. Controleer de gemeentenamen.")

    if gemeenten_in_mest:
        print(f"  [let op] {MEST} bevat nu {len(gemeenten_in_mest)} gemeentecodes "
              f"({', '.join(gemeenten_in_mest[:3])}…). CBS publiceert de uitscheiding "
              "dus mogelijk per gemeente. Als dat klopt, kan het aandeel-blok "
              "vervallen en de echte reeks ervoor in de plaats — zie de kop.")

    diercategorieen = {
        spec["sleutel"]: {
            "label": spec["label"],
            "cbs_code": code,
            "komt_overeen_met": spec["telling"],
        }
        for code, spec in DIERCATEGORIEEN.items()
    }
    # Elke reeks draagt zijn eigen verantwoording, met dezelfde velden als de
    # rest van de sectie (wat/hoe/peildatum/bron/eenheid). Dat is de regel
    # waar valideer_stikstof.mjs op staat: een getal zonder duiding is in deze
    # sectie niet te plaatsen door wie het overneemt in een advies.
    niet_vermenigvuldigen = (
        "Dit is een provinciecijfer. Reken het niet om naar deze gemeente door "
        "het met een aandeel te vermenigvuldigen: dat veronderstelt dat elk "
        "dier in de provincie evenveel uitscheidt, en dat is nagerekend en "
        "onjuist. Zie de toelichting bij dit bestand.")
    uitscheidingsoorten = {
        naam: {
            "label": spec["label"],
            "eenheid": spec["eenheid"],
            "duiding": {
                "wat": spec["wat"],
                "hoe": ("Door CBS berekend uit dieraantallen en excretiefactoren "
                        f"per diercategorie. CBS-veld {spec['veld']} in tabel {MEST}. "
                        "De fijnste regio-indeling die CBS publiceert is de "
                        "provincie; per gemeente bestaat dit cijfer niet."),
                "peildatum": "peiljaar",
                "bron": "cbs_mest",
                "eenheid": spec["eenheid"],
                "let_op": niet_vermenigvuldigen,
            },
        }
        for naam, spec in UITSCHEIDING.items()
    }
    aandeelreeksen = {
        sleutel: {
            "label": spec["label"],
            "eenheid": "% van de provincie",
            "duiding": {
                "wat": (f"Het deel van de {spec['label'].lower()} in de provincie "
                        "dat bij bedrijven in deze gemeente staat."),
                "hoe": ("Gemeente gedeeld door provincie, beide uit de "
                        f"CBS-landbouwtelling {TELLING}, veld {spec['veld']}, "
                        f"onderwerpgroep '{paden.get('groepspaden', {}).get(sleutel, spec['groep'])}'. "
                        "Eén tabel, één peildatum, dus een exacte verhouding en "
                        "geen schatting: de gemeenten tellen tot op de eenheid "
                        "op tot het landelijke totaal."),
                "peildatum": "1 april" if spec["groep"] == DIEREN else "15 mei",
                "bron": "cbs_landbouw",
                "eenheid": "% van de provincie",
                "let_op": ("Het gaat om bedrijven met een vestiging in deze "
                           "gemeente; hun grond en dieren kunnen deels elders "
                           "liggen."),
            },
        }
        for sleutel, spec in AANDEEL.items()
    }

    uit = {
        "schema": "excretie/1",
        "metadata": {
            "gegenereerd_op": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "bron": ("FICTIEVE TESTDATA — niet voor bestuurlijk gebruik" if args.offline else
                     f"CBS StatLine {MEST} — dierlijke mest; productie en "
                     f"mineralenuitscheiding, diercategorie, regio; en {TELLING} — landbouwtelling"),
            "toelichting": (
                "Twee blokken die naast elkaar horen te staan en niet met elkaar "
                "verrekend mogen worden. De uitscheiding komt letterlijk uit "
                f"{MEST} en gaat over de PROVINCIE: CBS publiceert deze cijfers "
                "niet per gemeente. Het aandeel komt uit de landbouwtelling "
                f"{TELLING} en is een exacte verhouding binnen die ene tabel: "
                "het deel van de provinciale veestapel dat in deze gemeente staat."),
            "let_op": (
                "Vermenigvuldig deze twee blokken niet. Een gemeentelijke "
                "uitscheiding uitrekenen door het aandeel op het provinciecijfer "
                "los te laten, veronderstelt dat elk dier in de provincie evenveel "
                "uitscheidt. Dat is nagerekend en het klopt niet: de teruggerekende "
                "uitscheiding per dier verschilt tussen provincies van 5% "
                "(melkkoeien, 2023) tot 113% (kalkoenen, 2021). Wat er binnen een "
                "provincie tussen gemeenten aan verschil zit, weten we niet — en "
                "bij minder bedrijven is dat eerder groter dan kleiner."),
            "uitscheiding": uitscheidingsoorten,
            "diercategorieen": diercategorieen,
            "aandeelreeksen": aandeelreeksen,
            "herkomst": {
                "uitscheiding_tabel": MEST,
                "aandeel_tabel": TELLING,
                "aandeel_groepspaden": paden.get("groepspaden", {}),
                "provincie_indeling_volgens": paden.get("gebiedentabel"),
                "gemeenten_in_mesttabel": gemeenten_in_mest,
            },
        },
        "uitscheiding": uitscheiding,
        "aandeel": aandeel,
    }

    UITVOER.parent.mkdir(parents=True, exist_ok=True)
    UITVOER.write_text(json.dumps(uit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    punten = sum(len(j) for g in uitscheiding.values() for s in g.values()
                 for j in s.values())
    print(f"Geschreven: {UITVOER} ({len(uitscheiding)} regio's, {len(aandeel)} gemeenten, "
          f"{punten} uitscheidingspunten)")
    print("Draai hierna: node scripts/valideer_stikstof.mjs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
