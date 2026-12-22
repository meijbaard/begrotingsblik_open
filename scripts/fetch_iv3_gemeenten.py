#!/usr/bin/env python3
"""
ETL: CBS onbewerkte Iv3-data per gemeente → data/iv3/

Lasten en baten per Iv3-taakveld, per gemeente, per jaar, voor begroting én
jaarrekening — zoals de gemeente ze zelf aan het CBS leverde.

    python3 scripts/fetch_iv3_gemeenten.py                     # Utrecht + buren, alle jaren
    python3 scripts/fetch_iv3_gemeenten.py --toon              # eerst kijken, niet schrijven
    python3 scripts/fetch_iv3_gemeenten.py --provincie Utrecht --gemeente Ede
    python3 scripts/fetch_iv3_gemeenten.py --jaren 2026 --ververs   # één jaar opnieuw
    python3 scripts/fetch_iv3_gemeenten.py --alleen regio:holland-rijnland   # alleen die leden erbij
    python3 scripts/fetch_iv3_gemeenten.py --zelftest
    python3 scripts/fetch_iv3_gemeenten.py --offline --toon    # fixture, niet schrijven
    python3 scripts/fetch_iv3_gemeenten.py \
        --vergelijk-swing scripts/fixtures/iv3/findo_utrecht_begroting_woudenberg.csv

--JAREN VULT AAN, HET VERVANGT NIET
    Een run met --jaren schrijft alleen de opgehaalde jaren opnieuw; wat er al
    lag blijft staan, inclusief gemeenten die in dat jaar niet meer bestaan
    (Vianen levert tot en met 2018). Dat is bewust: `schrijf()` vervangt elk
    bestand volledig, dus zonder samenvoegen zou `--jaren 2026` negen jaargangen
    uit 32 bestanden wissen — stil, want de validator vindt het resultaat dan
    intern nog steeds consistent. Wil je wél opnieuw beginnen: --vervang.

    De klassieke indeling van 53 taakvelden is om dezelfde reden niet uit één
    jaar af te leiden — sinds 2025 kent de dimensie er 47. Ze komt daarom uit
    taakvelden.json van de vorige run, samengevoegd met wat deze run ziet.

WAAROM CBS EN NIET FINDO — LEES DIT EERST
    Findo (findo.nl, BZK) toont dezelfde cijfers in een Swing-viewer, maar
    heeft geen open API: de Open Data Service-endpoints geven 404, en wat
    overblijft is een handmatige export waarvan de kopregel het taakveld niet
    eens noemt. Het CBS publiceert de onderliggende leveringen zelf als open
    data (CC BY 4.0): "Gemeenten <jaar> onbewerkte Iv3-data" op
    dataderden.cbs.nl, één tabel per verslagjaar, alle gemeenten, alle
    verslagsoorten. Die tabellen zijn hier de bron. De Findo-export is
    alleen een controle achteraf (--vergelijk-swing): voor Woudenberg 2024
    komen alle 53 taakvelden op de euro overeen zodra de sub-taakvelden van
    de BBV-splitsing 2023 worden opgeteld.

WAT DE CIJFERS WEL EN NIET ZIJN
    * Begroting is de PRIMITIEVE begroting: de levering vóór 15 november
      voorafgaand aan het jaar. Niet de begroting na wijziging. Vergelijk hem
      dus niet met het geautoriseerde budget uit de eigen jaarstukken.
    * Jaarrekening is de levering vóór 15 juli na afloop van het jaar.
    * Het CBS bewerkt niets ("onbewerkt") en neemt geen verantwoordelijkheid
      voor de kwaliteit. Een afwijking van de eigen jaarstukken is meestal een
      toerekeningsverschil, geen fout — maar het blijft de eigen levering.
    * Er zijn geen totaalcategorieën: lasten per taakveld is de som van alle
      L-categorieën, baten de som van alle B-categorieën. Balansposten en
      de standen Primo/Ultimo doen niet mee.
    * Het CBS plaatst elke levering twee keer: de 1e plaatsing 10 dagen na de
      inzendtermijn, de 2e plaatsing 70 dagen later met correcties. Dit
      script neemt per verslagsoort de 2e plaatsing als die er is, anders de
      1e, en mengt de twee nooit binnen één levering.
    * Sub-taakvelden (6.71a…6.82b, vanaf verslagjaar 2023) worden opgeslagen
      zoals geleverd, naast de oudercodes die in de tabel blijven bestaan.
      De klassieke 53-indeling is ouder + kinderen; die optelling doet de
      schil (app/src/lib/iv3.ts), zodat er één waarheid in de data staat.
    * Herindelingen worden niet teruggerekend: de CBS-tabel van een jaar kent
      de gemeenten van dat jaar. Vianen (GM0620) stopt in 2018 en
      Vijfheerenlanden (GM1961) begint in 2019; de reeks toont dat.

PER CATEGORIE: data/iv3/categorie/<code>.json
    Naast het bedrag per taakveld bewaart de pijplijn sinds 4 november 2026
    ook de uitsplitsing naar Iv3-categorie (L1.1 salarissen, L3.4.1 inhuur,
    L4.3.x bijdragen aan anderen, enzovoort; de namen komen uit de
    CBS-dimensie). Daarmee is een verschil tussen gemeenten op één taakveld
    terug te voeren op de soort uitgave. Apart bestand, zodat wie alleen
    taakvelden nodig heeft niet de volle uitsplitsing laadt. Per taakveld
    moeten de categorieën op de euro optellen tot het taakveldbedrag; zo
    niet, dan stopt het script (controleer_categorieen).

DE DATA STAAT BUITEN data/gemeenten/ — BEWUST
    data/gemeenten/<slug>/ gaat over één gemeente. Deze laag beschrijft álle
    gemeenten, en een vergelijking heeft juist de buren nodig.

Alleen de standaardbibliotheek.
"""
import argparse
import csv
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "iv3"
FIXTURES = WORTEL / "scripts" / "fixtures" / "iv3"
FIXTURE_RIJEN = FIXTURES / "45067NED_GM0351_2024X000_selectie.json"
FIXTURE_XML = FIXTURES / "findo_werkruimte.xml"
FIXTURE_CSV = FIXTURES / "findo_utrecht_begroting_woudenberg.csv"
CACHE = WORTEL / "scripts" / ".cache" / "iv3"
GEMEENTEN_INDEX = WORTEL / "data" / "gemeenten" / "index.json"
VERGELIJKING = UITVOER / "vergelijking.json"
# De index van --alles. Een eigen bestand: data/iv3/index.json is de lijst waar
# de andere ophaalscripts hun vergelijkingsgemeenten uit halen, en die hoort niet
# mee te groeien als hier heel Nederland binnenkomt.
LANDELIJK = WORTEL / "data" / "landelijk" / "index.json"

DATADERDEN = "https://dataderden.cbs.nl/ODataApi/OData"
DATADERDEN_CATALOGUS = "https://dataderden.cbs.nl/ODataCatalog/Tables"
STATLINE = "https://opendata.cbs.nl/ODataApi/odata"
STATLINE_CATALOGUS = "https://opendata.cbs.nl/ODataCatalog/Tables"
BEVOLKING = "70072ned"            # regionale kerncijfers: inwoners per gemeente per jaar
# Stedelijkheid per gemeente: Kerncijfers wijken en buurten 2024.
# Eén peiljaar, geen reeks: de klasse verschuift zelden, en de vergelijking
# kiest er alleen een groep mee.
KWB = "85984NED"
KWB_JAAR = 2024
STEDELIJKHEID_LABELS = {1: "zeer sterk stedelijk", 2: "sterk stedelijk", 3: "matig stedelijk",
                        4: "weinig stedelijk", 5: "niet stedelijk"}
GEBIEDEN_TITEL = "Gebieden in Nederland"
EERSTE_JAAR = 2017                # vóór 2017 leverden gemeenten op functies, niet op taakvelden

# De standaardselectie: alle gemeenten van de provincie plus de buren die de
# regio's van het dashboard compleet maken (Regio Amersfoort: Nijkerk;
# Foodvalley: Ede, Wageningen, Barneveld, Scherpenzeel). Namen, geen codes:
# de code wordt per jaar bij CBS opgezocht, zoals in de stikstofpijplijnen.
# Daarnaast gaan altijd mee: elke gemeente uit data/gemeenten/index.json
# (selecteer) en elk lid van een samenwerkingsregio in data/iv3/vergelijking.json
# (regioleden). Een nieuwe gemeente buiten Utrecht krijgt zo haar
# vergelijkingsgroep zonder dat die hier hard in staat.
PROVINCIES = ["Utrecht"]
EXTRA_GEMEENTEN = ["Ede", "Wageningen", "Barneveld", "Nijkerk", "Scherpenzeel"]

# Herindelingen binnen de selectie. CBS rekent niet terug, wij ook niet; dit
# zegt alleen welke reeks in welke overgaat, zodat de index dat kan tonen.
HERINDELINGEN = {
    "GM1961": ["GM0620", "GM0545", "GM0707"],   # Vijfheerenlanden ← Vianen, Leerdam, Zederik (2019)
}

HOOFDGROEPEN = {
    "0": "Bestuur en ondersteuning",
    "1": "Veiligheid",
    "2": "Verkeer, vervoer en waterstaat",
    "3": "Economie",
    "4": "Onderwijs",
    "5": "Sport, cultuur en recreatie",
    "6": "Sociaal domein",
    "7": "Volksgezondheid en milieu",
    "8": "Volkshuisvesting, ruimtelijke ordening en stedelijke vernieuwing",
}

# Indeling 2025: het BBV heeft het sociaal domein opnieuw ingedeeld. 6.2
# (wijkteams) en 6.6 (maatwerkvoorziening) vervallen, de zorgtaakvelden
# krijgen driecijferige codes en er komen twee nieuwe voor coördinatie en
# beleid. Voor een reeks over de jaren heen worden ze op de klassieke 53
# afgebeeld. Twee keuzes zijn een oordeel en geen feit: 6.91 en 6.92
# (coördinatie en beleid WMO/Jeugd) gaan naar 6.71 en 6.72, omdat die
# uitvoeringskosten vóór 2025 grotendeels binnen maatwerkdienstverlening
# zaten. Vergelijk daarom binnen hoofdgroep 6 over 2024/2025 alleen het
# totaal, niet de losse taakvelden; dat staat ook in de duiding.
OUDER_2025 = {
    "6.21": "6.2", "6.22": "6.2", "6.23": "6.2",
    "6.60": "6.6",
    "6.711": "6.71", "6.712": "6.71", "6.713": "6.71", "6.714": "6.71",
    "6.791": "6.71", "6.91": "6.71",
    "6.751": "6.72", "6.752": "6.72", "6.753": "6.72",
    "6.761": "6.72", "6.762": "6.72", "6.763": "6.72",
    "6.792": "6.72", "6.92": "6.72",
    "6.811": "6.81", "6.812": "6.81",
    "6.821": "6.82", "6.822": "6.82",
}

# De CBS-dimensie kort namen af op ~40 tekens ("Algemene uitkeringen en
# overige ui.."). Voor de afgekapte codes staat hier de volledige naam uit de
# BBV-taakveldenlijst; een afgekapte naam zonder regel hier wordt gemeld.
NAMEN_VOLUIT = {
    "0.7": "Algemene uitkeringen en overige uitkeringen gemeentefonds",
    "0.11": "Resultaat van de rekening van baten en lasten",
    "5.3": "Cultuurpresentatie, cultuurproductie en cultuurparticipatie",
    "5.7": "Openbaar groen en (openlucht) recreatie",
    "8.2": "Grondexploitatie (niet-bedrijventerreinen)",
    "6.71d": "Overige maatwerkarrangementen (WMO)",
    "6.74a": "Jeugd behandeling GGZ zonder verblijf",
    "6.74b": "Jeugdhulp crisis/LTA/GGZ-verblijf",
    "6.81b": "Maatschappelijke- en vrouwenopvang",
    "6.21": "Toegang en eerstelijnsvoorzieningen WMO",
    "6.22": "Toegang en eerstelijnsvoorzieningen Jeugd",
    "6.23": "Toegang en eerstelijnsvoorzieningen Integraal",
    "6.714": "Overige maatwerkarrangementen (WMO)",
    "6.812": "Maatschappelijke- en vrouwenopvang",
}

NEGATIEF_STRUCTUREEL = {"0.5", "0.8", "0.9", "0.10", "0.11"}
# Tabel-id's en dimensiesleutels komen bij CBS vandaan en worden onderdeel
# van een URL en van een cachepad. Dat is een vertrouwde bron, maar een pad
# hoort nooit uit een ongetoetste tekst te ontstaan — ook niet uit eigen data.
SLEUTEL_RE = re.compile(r"^[0-9A-Za-z_.-]{1,40}$")
TAAKVELD_RE = re.compile(r"^\d\.\d+[a-d]?$")
BALANS_RE = re.compile(r"^[AP]\d+[a-z]?$")
GM_RE = re.compile(r"^GM\d{4}$")
UA = {"User-Agent": "begrotingsblik/1.0 (iv3-pijplijn)"}
VERSLAGSOORTEN = ("begroting", "jaarrekening")

aandachtspunten: list[str] = []


def let_op(tekst: str) -> None:
    aandachtspunten.append(tekst)


# ── Netwerk ───────────────────────────────────────────────────────────────

def get_json(url: str, pogingen: int = 5) -> dict:
    for poging in range(1, pogingen + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        # IncompleteRead en ConnectionError: de verbinding valt halverwege een
        # antwoord weg. Gebeurde op 4 november 2026 na 124 van de 620
        # leveringen; zonder deze twee stopte de hele run op één hapering.
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError,
                http.client.IncompleteRead, ConnectionError) as exc:
            if poging == pogingen:
                raise SystemExit(f"CBS antwoordt niet op\n  {url}\n  {exc}")
            time.sleep(3 * poging)
    raise AssertionError("onbereikbaar")


def alle_rijen(url: str) -> list[dict]:
    """Volgt de OData-paginering (odata.nextLink) tot alles binnen is."""
    rijen: list[dict] = []
    while url:
        data = get_json(url)
        rijen += data.get("value", [])
        url = data.get("odata.nextLink")
    return rijen


def q(filter_: str) -> str:
    return urllib.parse.quote(filter_)


def cachedatum(pad: Path) -> str:
    """De UTC-datum waarop het cachebestand is geschreven: dát is het moment
    van ophalen, niet de dag waarop een latere run het uit de cache las."""
    return datetime.fromtimestamp(pad.stat().st_mtime, timezone.utc).date().isoformat()


def cacheleeftijd_dagen(pad: Path) -> float:
    return (time.time() - pad.stat().st_mtime) / 86_400


# Een levering met alleen een 1e plaatsing krijgt van het CBS ~70 dagen later
# een 2e, gecorrigeerde plaatsing. De schijfcache verloopt verder nooit, dus
# zonder deze grens bleef de eerste plaatsing staan tot iemand --ververs gaf.
# Een 2e plaatsing is definitief en blijft gewoon gecachet.
MAX_LEEFTIJD_1E_PLAATSING_DAGEN = 30


def gecachet(pad: Path, maak, ververs: bool = False):
    if pad.exists() and not ververs:
        try:
            return json.loads(pad.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            # Een afgebroken schrijfactie laat een half bestand achter. Niet
            # stil doorgaan en niet crashen: opnieuw ophalen en het zeggen.
            print(f"  [cache] {pad.name} was onleesbaar en wordt opnieuw opgehaald")
    data = maak()
    pad.parent.mkdir(parents=True, exist_ok=True)
    pad.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


# ── Hulpfuncties ──────────────────────────────────────────────────────────

def gebiedsslug(naam: str) -> str:
    """'De Bilt' → 'de-bilt'. Zelfde regel als de stikstof- en opvangpijplijnen."""
    kaal = naam.split("(")[0].strip()
    uit = "".join(c.lower() if c.isalnum() else "-" for c in kaal)
    while "--" in uit:
        uit = uit.replace("--", "-")
    return uit.strip("-")


def registergemeenten() -> dict[str, dict]:
    """slug → registerregel van de gemeenten die dit dashboard bedient."""
    if not GEMEENTEN_INDEX.exists():
        return {}
    data = json.loads(GEMEENTEN_INDEX.read_text(encoding="utf-8"))
    rijen = data.get("gemeenten", data if isinstance(data, list) else [])
    return {g["slug"]: g for g in rijen if g.get("slug")}


def regioleden() -> dict[str, list[str]]:
    """regiosleutel → leden op naam, uit data/iv3/vergelijking.json (met de
    hand). Die leden horen in de Iv3-selectie, anders valt de regiokeuze op
    Benchmark regio en Jeugd terug op een lege vergelijking."""
    if not VERGELIJKING.exists():
        return {}
    data = json.loads(VERGELIJKING.read_text(encoding="utf-8"))
    return {k: [str(n) for n in (r.get("gemeenten") or [])]
            for k, r in (data.get("regios") or {}).items()}


def zonder_dubbel(namen: list[str]) -> list[str]:
    gezien: set[str] = set()
    uit = []
    for n in namen:
        if n.strip().lower() not in gezien:
            gezien.add(n.strip().lower())
            uit.append(n)
    return uit


def ouder_van(code: str) -> str | None:
    """Sub-taakveld → klassiek taakveld: de lettercodes van de BBV-splitsing
    2023 en de nieuwe codes van de indeling 2025 (OUDER_2025); None voor een
    klassieke code. Een letter zonder regel hier is een harde stop, en een
    nieuwe code zonder regel valt bij het bouwen van taakvelden.json door
    de telling van 53: dan heeft het BBV opnieuw ingedeeld en moet de
    optelling bewust worden uitgebreid, niet stil verkeerd gaan."""
    if code in OUDER_2025:
        return OUDER_2025[code]
    if not code[-1].isalpha():
        return None
    stam = code[:-1]
    if stam == "6.71":
        return "6.71"
    if stam in ("6.72", "6.73", "6.74"):
        return "6.72"
    if stam == "6.81":
        return "6.81"
    if stam == "6.82":
        return "6.82"
    raise SystemExit(
        f"Sub-taakveld {code} heeft geen ouder in ouder_van(). Het BBV heeft "
        "kennelijk opnieuw gesplitst; leg vast bij welk klassiek taakveld dit "
        "hoort en breid de functie uit. Niet omzeilen: zonder koppeling telt de "
        "schil dit bedrag nergens bij op.")


# De rangorde van de klassieke taakvelden zoals de CBS-dimensie ze zet. Het
# BBV nummert niet consequent: 0.61 t/m 0.64 staan tussen 0.5 en 0.7, maar
# 0.10 en 0.11 staan ná 0.9. Een numerieke sortering krijgt dat nooit goed,
# de dimensie wel. Wordt gevuld door zet_volgorde() zodra de tabellen bekend
# zijn; daarvóór (zelftest) geldt de natuurlijke volgorde als terugval.
RANG_KLASSIEK: dict[str, int] = {}


def zet_volgorde(dims: dict[int, dict], bestaand: list[str] | None = None) -> None:
    """Voegt de dimensievolgordes van alle jaartabellen samen tot één
    rangorde van de klassieke codes, met behoud van de onderlinge volgorde
    per tabel.

    `bestaand` is de klassieke lijst uit een eerdere run. Die telt mee omdat
    een deelrun maar één dimensie kent: 6.2, 6.6, 6.71, 6.72, 6.81 en 6.82
    bestaan sinds 2025 niet meer, en zonder deze basis zouden ze bij een run
    over 2026 achteraan in de lijst belanden in plaats van op hun plek."""
    volgorde: list[str] = list(bestaand or [])
    for jaar in sorted(dims):
        vorige = -1
        for code in dims[jaar]["taakvelden"]:
            if ouder_van(code):
                continue
            if code in volgorde:
                vorige = volgorde.index(code)
            else:
                vorige += 1
                volgorde.insert(vorige, code)
    RANG_KLASSIEK.clear()
    RANG_KLASSIEK.update({code: i for i, code in enumerate(volgorde)})


def _natuurlijk(code: str) -> tuple:
    hoofd, rest = code.split(".", 1)
    m = re.fullmatch(r"(\d+)([a-d]?)", rest)
    if not m:
        raise SystemExit(f"{code!r} is geen taakveldcode")
    return (int(hoofd), int(m.group(1)), m.group(2))


def sorteersleutel(code: str) -> tuple:
    """Klassiek taakveld in dimensievolgorde, daarbinnen de ouder vóór haar
    kinderen; zonder bekende dimensie de natuurlijke volgorde (0.9 vóór 0.10)."""
    doel = ouder_van(code) or code
    return (RANG_KLASSIEK.get(doel, 10 ** 6), *_natuurlijk(doel), 0 if code == doel else 1, *_natuurlijk(code))


def naar_klassiek(taakvelden: dict[str, dict]) -> dict[str, dict]:
    """De 53 klassieke taakvelden: oudercode plus haar sub-taakvelden."""
    uit: dict[str, dict] = {}
    for code, d in taakvelden.items():
        doel = ouder_van(code) or code
        k = uit.setdefault(doel, {"l": 0, "b": 0})
        k["l"] += d.get("l") or 0
        k["b"] += d.get("b") or 0
    return uit


def naam_uit(item: dict) -> str:
    """'0.7 Algemene uitkeringen en overige ui..' → volledige naam."""
    code = item["Key"].strip()
    if code in NAMEN_VOLUIT:
        return NAMEN_VOLUIT[code]
    titel = (item.get("Title") or "").strip()
    if titel.startswith(code):
        titel = titel[len(code):].strip()
    if titel.endswith(".."):
        let_op(f"taakveld {code}: naam is afgekapt in de CBS-dimensie ('{titel}'); "
               "voeg de volledige naam toe aan NAMEN_VOLUIT")
        return titel.rstrip(".")
    return titel


def classificeer_categorieen(items: list[dict]) -> tuple[set[str], set[str]]:
    """Categoriesleutels → (lasten, baten). Alles wat geen L*, B*, Primo of
    Ultimo is, is een onbekende vorm en dus een stop."""
    lasten: set[str] = set()
    baten: set[str] = set()
    for c in items:
        k = c["Key"].strip()
        if re.match(r"^L\d", k):
            lasten.add(k)
        elif re.match(r"^B\d", k):
            baten.add(k)
        elif k in ("Primo", "Ultimo"):
            continue
        else:
            raise SystemExit(
                f"Onbekende categorie {k!r} in de CBS-tabel. De indeling L*/B*/"
                "Primo/Ultimo is veranderd; controleer de tabel voordat er "
                "gesommeerd wordt.")
    if not lasten or not baten:
        raise SystemExit("De categoriedimensie bevat geen lasten- of geen batencategorieën.")
    return lasten, baten


def categorie_sleutel(k: str) -> tuple:
    """L vóór B, daarbinnen numeriek: L1.1, L3.4.1, L4.3.10."""
    return (0 if k.startswith("L") else 1, [int(x) for x in re.findall(r"\d+", k)], k)


def categorie_naam(item: dict) -> str:
    """De omschrijving van een Iv3-categorie zonder de sleutel ervoor, zoals
    de CBS-dimensie hem geeft. Geen eigen vertaling: de naam is de bron.
    De Title is afgekapt ('Inkomensoverdrachten - gemeensc..'); de
    Description draagt de volle naam als 'Lasten - 4.3.3 - <naam>'."""
    k = item["Key"].strip()
    m = re.fullmatch(r"(?:Lasten|Baten)\s+-\s+[\d.]+\s+-\s+(.+)", (item.get("Description") or "").strip())
    if m:
        return m.group(1).strip()
    titel = (item.get("Title") or "").strip()
    if titel.startswith(k):
        titel = titel[len(k):].strip()
    return titel or k


# ── CBS: catalogus en dimensies ───────────────────────────────────────────

def catalogus_tabellen() -> dict[int, str]:
    """jaar → tabel-id van 'Gemeenten <jaar> onbewerkte Iv3-data'."""
    filt = q("substringof('Gemeenten ',Title)")
    url = f"{DATADERDEN_CATALOGUS}?$format=json&$select=Identifier,Title&$filter={filt}"
    uit: dict[int, str] = {}
    for r in alle_rijen(url):
        m = re.fullmatch(r"Gemeenten (\d{4}) onbewerkte Iv3-data", (r.get("Title") or "").strip())
        if not m:
            continue
        jaar = int(m.group(1))
        if not SLEUTEL_RE.match(r.get("Identifier") or ""):
            raise SystemExit(f"Onverwachte tabel-id {r.get('Identifier')!r} in de catalogus.")
        if jaar in uit:
            raise SystemExit(f"Twee tabellen voor verslagjaar {jaar} in de catalogus: "
                             f"{uit[jaar]} en {r['Identifier']}.")
        uit[jaar] = r["Identifier"]
    if not uit:
        raise SystemExit("Geen 'Gemeenten <jaar> onbewerkte Iv3-data'-tabellen gevonden op "
                         "dataderden.cbs.nl. Is de catalogus verhuisd?")
    return uit


def categorieveld(props: list[dict], tabel: str) -> str:
    """De naam van de categoriedimensie: 'Categorie' tot en met verslagjaar
    2026, 'Categorieen' in de tabel van 2027."""
    namen = [p["Key"] for p in props
             if p.get("Type") == "Dimension" and p["Key"] in ("Categorie", "Categorieen")]
    if len(namen) != 1:
        raise SystemExit(f"{tabel}: verwachtte één categoriedimensie, vond {namen}.")
    return namen[0]


def met_categorie(rijen: list[dict], veld: str) -> list[dict]:
    """De rijen met de categorie altijd onder 'Categorie', wat de tabel ook zegt."""
    if veld == "Categorie":
        return rijen
    return [{("Categorie" if k == veld else k): w for k, w in rij.items()} for rij in rijen]


def dimensies(tabel: str) -> dict:
    """Alles wat het script van één jaartabel moet weten, op titel opgezocht."""
    basis = f"{DATADERDEN}/{tabel}"
    props = get_json(f"{basis}/DataProperties?$format=json")["value"]
    topics = {(p.get("Title") or "").strip().lower(): p["Key"]
              for p in props if p.get("Type") == "Topic"}
    kcat = categorieveld(props, tabel)
    k1, k2 = topics.get("1e plaatsing"), topics.get("2e plaatsing")
    if not k1 or not k2:
        raise SystemExit(f"{tabel}: de onderwerpen '1e plaatsing' en '2e plaatsing' "
                         f"ontbreken; gevonden: {sorted(topics)}")
    verslag = {(v.get("Title") or "").strip().lower(): v["Key"]
               for v in get_json(f"{basis}/Verslagsoort?$format=json")["value"]}
    for soort in VERSLAGSOORTEN:
        if soort not in verslag:
            raise SystemExit(f"{tabel}: verslagsoort '{soort}' niet gevonden; "
                             f"beschikbaar: {sorted(verslag)}")
        if not SLEUTEL_RE.match(verslag[soort]):
            raise SystemExit(f"{tabel}: onverwachte sleutel {verslag[soort]!r} voor '{soort}'.")
    taakvelden: dict[str, str] = {}
    for t in get_json(f"{basis}/TaakveldBalanspost?$format=json")["value"]:
        code = t["Key"].strip()
        if TAAKVELD_RE.match(code):
            ouder_van(code)              # stopt op een onbekende splitsing
            taakvelden[code] = naam_uit(t)
        elif not BALANS_RE.match(code):
            raise SystemExit(f"{tabel}: {code!r} is geen taakveld en geen balanspost.")
    cat_items = get_json(f"{basis}/{kcat}?$format=json")["value"]
    lasten, baten = classificeer_categorieen(cat_items)
    categorie_namen = {c["Key"].strip(): categorie_naam(c) for c in cat_items
                       if c["Key"].strip() in lasten | baten}
    gemeenten = {g["Key"].strip(): {"sleutel": g["Key"], "naam": (g.get("Title") or "").strip()}
                 for g in get_json(f"{basis}/Gemeenten?$format=json")["value"]}
    return {
        "tabel": tabel, "k1": k1, "k2": k2, "kcat": kcat,
        "verslagsoort": {soort: verslag[soort] for soort in VERSLAGSOORTEN},
        "taakvelden": taakvelden, "lasten": lasten, "baten": baten,
        "categorie_namen": categorie_namen, "gemeenten": gemeenten,
    }


# ── CBS: leveringen ───────────────────────────────────────────────────────

class TeGroot(Exception):
    """De CBS-API weigert een query die 10.000 rijen of meer zou opleveren."""


def haal_rijen_of_te_groot(url: str) -> list[dict]:
    try:
        return alle_rijen(url)
    except SystemExit as exc:
        if "less than 10000 records" in str(exc):
            raise TeGroot() from exc
        raise


def haal_levering(dim: dict, code: str, soort: str, ververs: bool = False) -> tuple[list[dict], str]:
    """Alle rijen van één gemeente en verslagsoort.

    De API weigert antwoorden van 10.000 rijen of meer, en één levering zit
    daar sinds 2025 net boven (69 taakvelden en 66 balansposten × 78
    categorieën). Daarom in twee delen: lasten (L*) en baten (B*). Groeit de
    tabel verder, dan gaat elk deel nog eens per hoofdgroep van het taakveld
    — liever meer verzoeken dan een stille truncatie."""
    sleutel = dim["gemeenten"][code]["sleutel"]        # mét de spaties van CBS
    vs = dim["verslagsoort"][soort]
    pad = CACHE / dim["tabel"] / f"{code}_{vs}.json"
    basis = (f"{DATADERDEN}/{dim['tabel']}/TypedDataSet?$format=json"
             f"&$select=TaakveldBalanspost,{dim['kcat']},{dim['k1']},{dim['k2']}&$filter=")
    kern = f"Gemeenten eq '{sleutel}' and Verslagsoort eq '{vs}'"

    def maak() -> list[dict]:
        rijen: list[dict] = []
        for kant in ("L", "B"):
            deel = f"{kern} and startswith({dim['kcat']},'{kant}')"
            try:
                rijen += haal_rijen_of_te_groot(basis + q(deel))
            except TeGroot:
                for hoofdgroep in "012345678":
                    rijen += haal_rijen_of_te_groot(
                        basis + q(f"{deel} and startswith(TaakveldBalanspost,'{hoofdgroep}.')"))
        return met_categorie(rijen, dim["kcat"])
    return levering_uit_cache(pad, maak, ververs, dim["k1"], dim["k2"])


def levering_uit_cache(pad: Path, maak, ververs: bool, k1: str, k2: str) -> tuple[list[dict], str]:
    """De rijen plus de datum waarop ze werkelijk zijn opgehaald (zie
    cachedatum). Een gecachete 1e plaatsing ouder dan
    MAX_LEEFTIJD_1E_PLAATSING_DAGEN wordt opnieuw opgehaald: misschien staat de
    2e er inmiddels."""
    rijen = gecachet(pad, maak, ververs)
    if (not ververs and kies_plaatsing(rijen, k1, k2) == 1
            and cacheleeftijd_dagen(pad) > MAX_LEEFTIJD_1E_PLAATSING_DAGEN):
        print(f"  [cache] {pad.name}: 1e plaatsing van {cachedatum(pad)}, "
              f"ouder dan {MAX_LEEFTIJD_1E_PLAATSING_DAGEN} dagen; opnieuw ophalen")
        rijen = gecachet(pad, maak, True)
    return rijen, cachedatum(pad)


def kies_plaatsing(rijen: list[dict], k1: str, k2: str) -> int | None:
    """2 als er ergens een tweede plaatsing staat, 1 als alleen een eerste,
    None als de verslagsoort niet geleverd is."""
    if any(r.get(k2) is not None for r in rijen):
        return 2
    if any(r.get(k1) is not None for r in rijen):
        return 1
    return None


def sommeer(rijen: list[dict], dim: dict, plaatsing: int) -> tuple[dict, int, int]:
    """Per taakveld de som van de lasten- en batencategorieën, uit één
    plaatsingskolom. Geeft ook het aantal gevulde cellen en het aantal cellen
    dat alléén in de andere plaatsing een waarde had."""
    veld, ander = (dim["k2"], dim["k1"]) if plaatsing == 2 else (dim["k1"], dim["k2"])
    som: dict[str, dict] = {}
    gevuld = alleen_ander = 0
    for r in rijen:
        code = r["TaakveldBalanspost"].strip()
        if code not in dim["taakvelden"]:
            continue                                     # balanspost
        cat = r["Categorie"].strip()
        kant = "l" if cat in dim["lasten"] else "b" if cat in dim["baten"] else None
        d = som.setdefault(code, {"l": 0, "b": 0})
        if kant is None:
            continue                                     # Primo/Ultimo op een taakveld
        w = r.get(veld)
        if w is None:
            if r.get(ander) is not None:
                alleen_ander += 1
            continue
        gevuld += 1
        d[kant] += int(round(w))
    return som, gevuld, alleen_ander


def per_categorie(rijen: list[dict], dim: dict, plaatsing: int) -> dict[str, dict[str, int]]:
    """Per taakveld de bedragen per categorie (L* en B*), uit dezelfde
    plaatsingskolom en met dezelfde afronding als sommeer(). Alleen cellen
    met een bedrag ongelijk aan nul: een levering telt ruim 5.000 cellen,
    waarvan het merendeel leeg of nul is.

    Hier staat de verklaring achter een taakveldbedrag: salarissen, inhuur,
    kapitaallasten, bijdragen aan een gemeenschappelijke regeling. De som per
    taakveld moet op de euro gelijk zijn aan sommeer(); dat toetst
    controleer_categorieen()."""
    veld = dim["k2"] if plaatsing == 2 else dim["k1"]
    uit: dict[str, dict[str, int]] = {}
    for r in rijen:
        code = r["TaakveldBalanspost"].strip()
        cat = r["Categorie"].strip()
        if code not in dim["taakvelden"] or (cat not in dim["lasten"] and cat not in dim["baten"]):
            continue
        w = r.get(veld)
        if w is None:
            continue
        bedrag = int(round(w))
        if bedrag:
            d = uit.setdefault(code, {})
            d[cat] = d.get(cat, 0) + bedrag
    return {c: dict(sorted(uit[c].items(), key=lambda kv: categorie_sleutel(kv[0])))
            for c in sorted(uit, key=sorteersleutel)}


def controleer_categorieen(waar: str, cats: dict, som: dict, dim: dict) -> None:
    """De categorieën moeten per taakveld optellen tot het taakveldbedrag.
    Wijkt één taakveld af, dan is de splitsing niet te vertrouwen: stop."""
    for code, d in som.items():
        c = cats.get(code, {})
        l = sum(v for k, v in c.items() if k in dim["lasten"])
        b = sum(v for k, v in c.items() if k in dim["baten"])
        if l != d["l"] or b != d["b"]:
            raise SystemExit(f"{waar} {code}: categorieën tellen op tot l={l}, b={b}, "
                             f"het taakveld zegt l={d['l']}, b={d['b']}.")


class OnbruikbareLevering(Exception):
    """De bron heeft wel cellen, maar geen begroting of rekening."""


# Onder dit bedrag aan lasten per inwoner is een levering half gevuld: de
# goedkoopste gemeente van Nederland zit ruim boven de € 2.000.
MINIMUM_PER_INWONER = 1000


def half_gevuld(lasten_k: int, inwoners: int | None) -> bool:
    return bool(inwoners) and lasten_k * 1000 / inwoners < MINIMUM_PER_INWONER


def controleer_levering(waar: str, som: dict, verwacht: dict) -> None:
    """Harde stops op wat een verschoven of half binnengekomen levering
    verraadt; aandachtspunten voor wat kán maar opvalt."""
    ontbreekt = sorted(set(verwacht) - set(som))
    extra = sorted(set(som) - set(verwacht))
    if ontbreekt or extra:
        raise SystemExit(f"{waar}: taakvelden kloppen niet met de dimensie "
                         f"(ontbreekt {ontbreekt}, onbekend {extra}).")
    totaal_l = sum(d["l"] for d in som.values())
    if totaal_l <= 0:
        # Gezien bij Lisse, begroting 2027: een handvol losse posten. Dat is een
        # halve levering van één gemeente en geen reden om de rest te laten staan.
        raise OnbruikbareLevering(f"totale lasten zijn {totaal_l} (× €1.000): half geleverd in de bron")
    # Negatief is structureel op treasury (0.5), overige baten en lasten (0.8),
    # vennootschapsbelasting (0.9), mutaties reserves (0.10) en het resultaat
    # (0.11); elders is het een correctie of een verkeerd teken en verdient het
    # een blik.
    negatief = [f"{c} {'l' if d['l'] < 0 else 'b'}={d['l'] if d['l'] < 0 else d['b']}"
                for c, d in sorted(som.items(), key=lambda kv: sorteersleutel(kv[0]))
                if (d["l"] < 0 or d["b"] < 0) and c not in NEGATIEF_STRUCTUREEL]
    if negatief:
        let_op(f"{waar}: negatieve bedragen op {', '.join(negatief)} (correctie of "
               "verkeerd teken in de levering; niet aangepast)")


# ── CBS: gebieden en inwoners ─────────────────────────────────────────────

def gebiedentabellen() -> dict[int, str]:
    filt = q(f"substringof('{GEBIEDEN_TITEL}',Title)")
    url = f"{STATLINE_CATALOGUS}?$format=json&$select=Identifier,Title&$filter={filt}"
    uit: dict[int, str] = {}
    for r in alle_rijen(url):
        m = re.fullmatch(rf"{GEBIEDEN_TITEL} (\d{{4}})", (r.get("Title") or "").strip())
        if m and SLEUTEL_RE.match(r.get("Identifier") or ""):
            uit[int(m.group(1))] = r["Identifier"]
    if not uit:
        raise SystemExit(f"Geen '{GEBIEDEN_TITEL}'-tabellen gevonden in de CBS-catalogus; "
                         "zonder die tabel is provincie en naam per gemeente niet te bepalen.")
    return uit


def groepspad(props: list[dict]) -> dict[str, str]:
    groepen = {p["ID"]: p for p in props if p.get("Type") == "TopicGroup"}
    uit = {}
    for p in props:
        if p.get("Type") != "Topic":
            continue
        pad, g = [], p.get("ParentID")
        while g is not None and g in groepen:
            pad.append(groepen[g]["Title"])
            g = groepen[g].get("ParentID")
        uit[p["Key"]] = " > ".join(reversed(pad))
    return uit


def gebieden(jaar: int, tabel: str, ververs: bool = False) -> dict[str, dict]:
    """GM-code → {naam, provincie_code, provincie} volgens CBS voor dat jaar.
    De kolom wordt op haar groepspad gezocht ('… > Provincies'), want de
    nummering in deze tabellen schuift elk jaar."""
    def maak():
        props = get_json(f"{STATLINE}/{tabel}/DataProperties?$format=json")["value"]
        paden = groepspad(props)
        codeveld = naamveld = None
        for p in props:
            if p.get("Type") != "Topic" or "Provincies" not in paden.get(p["Key"], ""):
                continue
            titel = (p.get("Title") or "").strip().lower()
            if titel == "code":
                codeveld = p["Key"]
            elif titel == "naam":
                naamveld = p["Key"]
        if not codeveld or not naamveld:
            raise SystemExit(f"{tabel}: de groep 'Provincies' met Code en Naam is niet gevonden.")
        namen = {r["Key"].strip(): (r.get("Title") or "").strip()
                 for r in get_json(f"{STATLINE}/{tabel}/RegioS?$format=json")["value"]}
        rijen = alle_rijen(f"{STATLINE}/{tabel}/TypedDataSet?$format=json"
                           f"&$select=RegioS,{codeveld},{naamveld}")
        uit = {}
        for r in rijen:
            gm = (r.get("RegioS") or "").strip()
            if GM_RE.match(gm):
                uit[gm] = {"naam": namen.get(gm, gm),
                           "provincie_code": (r.get(codeveld) or "").strip(),
                           "provincie": (r.get(naamveld) or "").strip()}
        if len(uit) < 300:
            raise SystemExit(f"{tabel}: maar {len(uit)} gemeenten gevonden; dat is geen "
                             "volledige gebiedsindeling.")
        return uit
    return gecachet(CACHE / "gebieden" / f"{jaar}_{tabel}.json", maak, ververs)


def inwonersveld() -> str:
    props = get_json(f"{STATLINE}/{BEVOLKING}/DataProperties?$format=json")["value"]
    for p in props:
        if p.get("Type") == "Topic" and (p.get("Title") or "").strip().lower() == "totale bevolking":
            return p["Key"]
    raise SystemExit(f"{BEVOLKING}: onderwerp 'Totale bevolking' niet gevonden.")


def inwoners(code: str, veld: str, ververs: bool = False) -> dict[int, int]:
    """jaar → inwoners op 1 januari, uit de regionale kerncijfers."""
    def maak():
        filt = q(f"RegioS eq '{code}'")
        rijen = alle_rijen(f"{STATLINE}/{BEVOLKING}/TypedDataSet?$format=json"
                           f"&$select=Perioden,{veld}&$filter={filt}")
        return {r["Perioden"][:4]: int(r[veld]) for r in rijen
                if r.get(veld) is not None and r["Perioden"].endswith("JJ00")}
    return {int(j): n for j, n in gecachet(CACHE / "inwoners" / f"{code}.json", maak, ververs).items()}


def stedelijkheid(ververs: bool = False) -> dict[str, dict]:
    """GM-code → {"klasse", "oad"} uit de KWB, voor alle gemeenten in één keer.

    De klasse (1 zeer sterk tot 5 niet stedelijk) volgt uit de
    omgevingsadressendichtheid (oad: adressen per km² in een cirkel van een
    kilometer); beide komen zo van het CBS.
    """
    def maak():
        props = get_json(f"{STATLINE}/{KWB}/DataProperties?$format=json")["value"]
        sleutel = {p.get("Key", "").rsplit("_", 1)[0]: p["Key"] for p in props if p.get("Key")}
        klasse, oad = sleutel.get("MateVanStedelijkheid"), sleutel.get("Omgevingsadressendichtheid")
        if not klasse or not oad:
            raise SystemExit(f"{KWB}: kolommen voor stedelijkheid niet gevonden.")
        filt = q("startswith(WijkenEnBuurten,'GM')")
        rijen = alle_rijen(f"{STATLINE}/{KWB}/TypedDataSet?$format=json"
                           f"&$select=WijkenEnBuurten,{klasse},{oad}&$filter={filt}")
        return {r["WijkenEnBuurten"].strip(): {"klasse": r[klasse], "oad": r[oad]} for r in rijen
                if r.get(klasse) is not None}
    return gecachet(CACHE / "stedelijkheid" / f"{KWB}.json", maak, ververs)


def voeg_stedelijkheid_toe(index: dict, ververs: bool = False) -> int:
    """Zet per gemeente in de index haar stedelijkheidsklasse; geeft het aantal."""
    per_code = stedelijkheid(ververs)
    n = 0
    for g in index["gemeenten"]:
        s_ = per_code.get(g["code"])
        if s_ and int(s_["klasse"]) in STEDELIJKHEID_LABELS:
            g["stedelijkheid"] = {"klasse": int(s_["klasse"]), "oad": s_["oad"]}
            n += 1
        else:
            g.pop("stedelijkheid", None)
    index["stedelijkheid_duiding"] = {
        "wat": "Mate van stedelijkheid van de gemeente, van 1 (zeer sterk stedelijk) tot 5 (niet stedelijk).",
        "hoe": f"Ingedeeld door het CBS (Kerncijfers wijken en buurten {KWB_JAAR}, {KWB}) op de "
               "omgevingsadressendichtheid: het gemiddelde aantal adressen per km² binnen een cirkel "
               "van een kilometer. 1 is 2.500 of meer, 2 is 1.500 tot 2.500, 3 is 1.000 tot 1.500, "
               "4 is 500 tot 1.000, 5 is minder dan 500.",
        "peildatum": str(KWB_JAAR),
        "bron": "cbs_kwb",
        "labels": {str(k): v for k, v in STEDELIJKHEID_LABELS.items()},
        "let_op": "Eén peiljaar voor alle jaren: de klasse van een gemeente verandert zelden, maar een "
                  "herindeelde gemeente krijgt de klasse van de nieuwe gemeente. Opgeheven gemeenten "
                  "hebben geen klasse.",
    }
    return n


# ── Selectie ──────────────────────────────────────────────────────────────

def selecteer(jaren: list[int], gebieden_per_jaar: dict[int, dict], provincies: list[str],
              extra: list[str], gemeenteregister: dict[str, dict]) -> dict[str, dict]:
    """code → {naam, provincie, jaren, slug?}: de gemeenten die meegaan, per
    jaar bepaald uit de gebiedsindeling van dat jaar."""
    extra_laag = {e.strip().lower() for e in extra}
    keuze: dict[str, dict] = {}
    gevonden_extra: set[str] = set()
    gevonden_eigen: set[str] = set()
    for jaar in jaren:
        for code, g in gebieden_per_jaar[jaar].items():
            slug = gebiedsslug(g["naam"])
            is_extra = g["naam"].lower() in extra_laag or code.lower() in extra_laag
            in_register = slug in gemeenteregister
            if not (g["provincie"] in provincies or is_extra or in_register):
                continue
            if is_extra:
                gevonden_extra.add(g["naam"].lower()); gevonden_extra.add(code.lower())
            if in_register:
                gevonden_eigen.add(slug)
            k = keuze.setdefault(code, {"naam": g["naam"], "provincie": g["provincie"],
                                        "provincie_code": g["provincie_code"], "jaren": []})
            k["jaren"].append(jaar)
            k["naam"], k["provincie"] = g["naam"], g["provincie"]   # nieuwste naam wint
            if in_register:
                k["slug"] = slug
    weg = [e for e in extra if e.strip().lower() not in gevonden_extra]
    if weg:
        raise SystemExit(f"Extra gemeente(n) niet gevonden in de CBS-gebiedsindeling: {weg}. "
                         "Controleer de schrijfwijze (CBS: 'Ede', 'Nijkerk', …) of geef de GM-code.")
    weg = sorted(set(gemeenteregister) - gevonden_eigen)
    if weg:
        raise SystemExit(f"Gemeente(n) uit data/gemeenten/index.json niet gevonden bij CBS: {weg}. "
                         "Een gemeente van het dashboard mag hier niet stil buiten vallen.")
    for code, k in keuze.items():
        ontbrekend = sorted(set(jaren) - set(k["jaren"]))
        verklaard = code in HERINDELINGEN or any(code in v for v in HERINDELINGEN.values())
        if ontbrekend and not verklaard:
            let_op(f"{k['naam']} ({code}) bestaat niet in {ontbrekend}; geen herindeling "
                   "bekend in HERINDELINGEN")
    return keuze


def parse_jaren(tekst: str | None, beschikbaar: list[int]) -> list[int]:
    kandidaten = [j for j in beschikbaar if j >= EERSTE_JAAR]
    if not tekst:
        return sorted(kandidaten)
    m = re.fullmatch(r"(\d{4})(?:-(\d{4}))?", tekst.strip())
    if not m:
        raise SystemExit(f"--jaren verwacht '2024' of '2017-2026', niet {tekst!r}")
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    uit = [j for j in kandidaten if a <= j <= b]
    if not uit:
        raise SystemExit(f"Geen tabellen voor {tekst}; beschikbaar: {kandidaten}")
    return sorted(uit)


# ── Schrijven ─────────────────────────────────────────────────────────────

def vandaag() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def lees_bestaand(pad: Path) -> dict | None:
    """De vorige uitvoer, of None. Nodig om een deelrun (--jaren) te laten
    aanvullen in plaats van overschrijven: `schrijf()` vervangt een bestand
    volledig, dus zonder samenvoegen zou `--jaren 2026` alle eerdere jaren uit
    elk gemeentebestand wissen — stil, want de validator vindt het resultaat
    intern nog steeds consistent."""
    if not pad.exists():
        return None
    try:
        return json.loads(pad.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{pad} is geen geldige JSON ({exc}). Repareer of verwijder het "
                         "bestand; blind overschrijven zou eerdere jaren stil weggooien.")


def bouw_taakvelden(dims: dict[int, dict], bestaand: dict | None = None) -> dict:
    """taakvelden.json: codes en namen over alle bekende jaren, met geldigheid
    en de ouder-koppeling van sub-taakvelden.

    De jaren per code staan in het bestand zelf ('jaren'). Dat is niet alleen
    documentatie: bij een deelrun (--jaren 2026) kent deze run maar één
    dimensie, en zonder die lijst zou de klassieke indeling opnieuw worden
    afgeleid uit één jaar. Sinds de herindeling van 2025 telt dat er 47 in
    plaats van 53, en dan breekt de controle hieronder af op een run die
    inhoudelijk niets fout doet."""
    codes: dict[str, dict] = {}
    # Eerst wat er al lag: die jaren zijn nu niet opgehaald maar blijven waar.
    # Bestanden van vóór dit veld dragen geen 'jaren' per code; die worden
    # afgeleid uit geldig_vanaf/geldig_tot en de jaren die metadata kent, zodat
    # een oude uitvoer niet eerst weggegooid hoeft te worden.
    bekend = sorted(int(j) for j in ((bestaand or {}).get("metadata", {}).get("per_jaar") or {}))
    for code, c in ((bestaand or {}).get("taakvelden") or {}).items():
        jaren = list(c.get("jaren") or [])
        if not jaren and bekend:
            vanaf = c.get("geldig_vanaf", bekend[0])
            tot = c.get("geldig_tot", bekend[-1])
            jaren = [j for j in bekend if vanaf <= j <= tot]
        codes[code] = {"naam": c.get("naam", code), "hoofdgroep": c.get("hoofdgroep", code[0]),
                       "jaren": jaren}
    for jaar in sorted(dims):
        for code, naam in dims[jaar]["taakvelden"].items():
            c = codes.setdefault(code, {"naam": naam, "hoofdgroep": code[0], "jaren": []})
            c["naam"] = naam            # de nieuwste dimensie wint op de naam
            if jaar not in c["jaren"]:
                c["jaren"].append(jaar)
    # Codes zonder enig bekend jaar zijn resten van een eerder schema.
    codes = {c: v for c, v in codes.items() if v["jaren"]}
    alle_jaren = sorted({j for c in codes.values() for j in c["jaren"]})
    uit: dict[str, dict] = {}
    for code, c in codes.items():
        jaren = sorted(c["jaren"])
        d = {"naam": c["naam"], "hoofdgroep": c["hoofdgroep"]}
        ouder = ouder_van(code)
        if ouder:
            d["ouder"] = ouder
            d["indeling"] = 2025 if code in OUDER_2025 else 2023
        if min(jaren) > min(alle_jaren):
            d["geldig_vanaf"] = min(jaren)
        if max(jaren) < max(alle_jaren):
            d["geldig_tot"] = max(jaren)
        d["jaren"] = jaren
        uit[code] = d
    # De klassieke lijst komt uit álle bekende jaren, niet alleen de opgehaalde:
    # een oudercode die uit de dimensie verdwijnt (zoals 6.71 en 6.72 in 2025)
    # blijft het doel van haar sub-taakvelden.
    klassiek = sorted((c for c in codes if not ouder_van(c)), key=sorteersleutel)
    if len(klassiek) != 53:
        raise SystemExit(
            f"{len(klassiek)} klassieke taakvelden over {min(alle_jaren)}-{max(alle_jaren)}, "
            f"verwacht 53: {klassiek}\n\nDraai zonder --jaren als data/iv3/taakvelden.json "
            "ontbreekt: de klassieke indeling is alleen over de volle reeks af te leiden.")
    for code in uit:
        if uit[code].get("ouder") and uit[code]["ouder"] not in uit:
            raise SystemExit(f"ouder {uit[code]['ouder']} van {code} staat niet in de dimensie.")
    return {
        "schema": "iv3-taakvelden/1",
        "metadata": {
            "gegenereerd_op": vandaag(),
            "bron": "cbs_iv3_gemeenten",
            "toelichting": "Codes en namen uit de dimensie TaakveldBalanspost van de CBS-tabellen "
                           "'Gemeenten <jaar> onbewerkte Iv3-data'. Sub-taakvelden (letters) "
                           "verwijzen met 'ouder' naar het klassieke taakveld waar ze bij horen; "
                           "de klassieke 53-indeling is ouder plus kinderen.",
            "let_op": "Twee herindelingen van het sociaal domein. 2023: de zorgtaakvelden krijgen "
                      "lettercodes (6.71a…6.82b) naast de oudercodes, die zelf een bedrag kunnen "
                      "dragen — tel altijd ouder én kinderen. 2025: 6.2 en 6.6 vervallen en de "
                      "zorgtaakvelden krijgen nieuwe codes (6.21…6.92, 'indeling': 2025), hier op "
                      "de klassieke 53 afgebeeld. Daarbij is 6.91/6.92 (coördinatie en beleid "
                      "WMO/Jeugd) naar 6.71/6.72 gerekend: een keuze, geen feit. Vergelijk binnen "
                      "hoofdgroep 6 over 2024/2025 alleen het totaal, niet de losse taakvelden.",
            "tabellen": {**((bestaand or {}).get("metadata", {}).get("tabellen") or {}),
                         **{str(j): dims[j]["tabel"] for j in sorted(dims)}},
            "per_jaar": {**((bestaand or {}).get("metadata", {}).get("per_jaar") or {}),
                         **{str(j): len(dims[j]["taakvelden"]) for j in sorted(dims)}},
        },
        "hoofdgroepen": HOOFDGROEPEN,
        "klassiek": klassiek,
        "taakvelden": uit,
    }


def bouw_gemeente(code: str, info: dict, leveringen: dict, tabellen: dict[int, str],
                  ontbrekend: list[dict], bestaand: dict | None = None) -> dict:
    # Jaren uit een eerdere run blijven staan; deze run vervangt alleen de
    # jaren die hij zelf heeft opgehaald. Zonder dit maakt `--jaren 2026` van
    # een bestand met tien jaargangen een bestand met één.
    jaren = dict((bestaand or {}).get("jaren") or {})
    for jaar in sorted(leveringen):
        jaren[str(jaar)] = {soort: leveringen[jaar][soort] for soort in VERSLAGSOORTEN
                            if soort in leveringen[jaar]}
    jaren = {j: jaren[j] for j in sorted(jaren, key=int)}
    # Idem voor de meldingen over niet-geleverde verslagsoorten: die van de
    # opgehaalde jaren vervangen, de rest bewaren.
    gedraaid = {int(j) for j in leveringen}
    ontbrekend = [o for o in ((bestaand or {}).get("metadata", {}).get("ontbrekend") or [])
                  if o.get("jaar") not in gedraaid] + ontbrekend
    ontbrekend.sort(key=lambda o: (o.get("jaar", 0), o.get("verslagsoort", "")))
    gem = {"code": code, "naam": info["naam"], "provincie": info["provincie"]}
    if info.get("slug"):
        gem["slug"] = info["slug"]
    return {
        "schema": "iv3/1",
        "metadata": {
            "gegenereerd_op": vandaag(),
            "bron": "cbs_iv3_gemeenten",
            "toelichting": "Onbewerkte Iv3-levering van de gemeente aan het CBS, per taakveld "
                           "gesommeerd over alle lastencategorieën (L*) en batencategorieën (B*). "
                           "Balansposten weggelaten. Bedragen × €1.000.",
            "let_op": "Begroting is de primitieve begroting (levering vóór 15 november "
                      "voorafgaand aan het jaar), niet de begroting na wijziging. Jaarrekening "
                      "is de levering vóór 15 juli na afloop van het jaar. Toerekening kan "
                      "afwijken van de eigen jaarstukken.",
            "tabellen": {**((bestaand or {}).get("metadata", {}).get("tabellen") or {}),
                         **{str(j): tabellen[j] for j in sorted(leveringen)}},
            "ontbrekend": ontbrekend,
        },
        "gemeente": gem,
        "duiding": {
            "wat": "Lasten en baten per Iv3-taakveld zoals de gemeente ze aan het CBS leverde, "
                   "voor begroting en jaarrekening.",
            "hoe": "Geteld: som van alle categorieën per taakveld uit de CBS-tabel van het "
                   "verslagjaar; tweede plaatsing (gecorrigeerde levering) boven eerste.",
            "peildatum": f"{min(jaren, key=int)}–{max(jaren, key=int)}" if jaren else "",
            "bron": "cbs_iv3_gemeenten",
            "eenheid": "× €1.000",
            "let_op": "Begroting ≠ jaarrekening en begroting ≠ begroting na wijziging. Een verschil "
                      "met de eigen jaarstukken is meestal een toerekeningsverschil, geen fout.",
        },
        "jaren": jaren,
    }


def bouw_categorie(code: str, info: dict, per_jaar: dict, dims: dict[int, dict],
                   tabellen: dict[int, str], bestaand: dict | None = None) -> dict:
    """data/iv3/categorie/<code>.json: per jaar en verslagsoort, per taakveld
    de bedragen per Iv3-categorie. Een apart bestand naast gemeente/<code>.json,
    zodat de pagina's die alleen taakvelden nodig hebben niet zwaarder worden.
    Vult aan zoals bouw_gemeente(): jaren uit een eerdere run blijven staan."""
    jaren = dict((bestaand or {}).get("jaren") or {})
    for jaar in sorted(per_jaar):
        jaren[str(jaar)] = per_jaar[jaar]
    jaren = {j: jaren[j] for j in sorted(jaren, key=int)}
    namen = dict((bestaand or {}).get("categorieen") or {})
    for jaar in sorted(dims):
        for k, naam in dims[jaar]["categorie_namen"].items():
            if not naam:
                continue
            namen[k] = naam             # de nieuwste dimensie wint op de naam
    gebruikt = {k for j in jaren.values() for lev in j.values() for t in lev.values() for k in t}
    namen = {k: namen.get(k, k) for k in sorted(gebruikt, key=categorie_sleutel)}
    gem = {"code": code, "naam": info["naam"], "provincie": info["provincie"]}
    if info.get("slug"):
        gem["slug"] = info["slug"]
    return {
        "schema": "iv3-categorie/1",
        "metadata": {
            "gegenereerd_op": vandaag(),
            "bron": "cbs_iv3_gemeenten",
            "toelichting": "Dezelfde leveringen als gemeente/<code>.json, per taakveld uitgesplitst "
                           "naar Iv3-categorie: L* zijn lasten, B* baten. Alleen bedragen ongelijk "
                           "aan nul. Per taakveld tellen de categorieën op tot het bedrag in "
                           "gemeente/<code>.json. Bedragen × €1.000.",
            "let_op": "De categorie zegt waaraan het geld opging (salarissen, inhuur, kapitaallasten, "
                      "bijdragen aan anderen), niet waarom. Gemeenten verschillen in hoe ze "
                      "personeel toerekenen aan taakvelden en aan overhead (0.4).",
            "tabellen": {**((bestaand or {}).get("metadata", {}).get("tabellen") or {}),
                         **{str(j): tabellen[j] for j in sorted(per_jaar)}},
        },
        "gemeente": gem,
        "duiding": {
            "wat": "Lasten en baten per Iv3-taakveld en per Iv3-categorie, zoals de gemeente ze "
                   "aan het CBS leverde.",
            "hoe": "Geteld: bedrag per cel uit de CBS-tabel van het verslagjaar, tweede plaatsing "
                   "boven eerste, afgerond op duizenden euro's.",
            "peildatum": f"{min(jaren, key=int)}–{max(jaren, key=int)}" if jaren else "",
            "bron": "cbs_iv3_gemeenten",
            "eenheid": "× €1.000",
            "let_op": "Begroting is de primitieve begroting. Een categorie zegt waaraan, niet waarom.",
        },
        "categorieen": namen,
        "jaren": jaren,
    }


def bouw_index(keuze: dict[str, dict], jaren: list[int], provincies: list[str], extra: list[str],
               inwoners_per_code: dict[str, dict[int, int]], bestaand: dict | None = None) -> dict:
    vorige = {g["code"]: g for g in ((bestaand or {}).get("gemeenten") or [])}
    # Gemeenten die in de opgehaalde jaren niet bestaan, maar wel in eerdere:
    # Vianen levert tot en met 2018 en komt in de gebiedsindeling van 2026
    # niet meer voor. Een deelrun over 2026 zou haar zonder dit uit de index
    # gooien terwijl haar bestand met tien jaargangen blijft staan — een wees
    # die de validator terecht als bevinding meldt.
    behouden = {c: r for c, r in vorige.items()
                if c not in keuze and (UITVOER / f"gemeente/{c}.json").exists()}
    if behouden:
        print(f"  gemeenten uit een eerdere run blijven in de index: "
              f"{', '.join(sorted(r['naam'] for r in behouden.values()))}")
    bekend = set(keuze) | set(behouden)
    gemeenten = [dict(r) for r in behouden.values()]
    for code in sorted(keuze, key=lambda c: keuze[c]["naam"]):
        k = keuze[code]
        oud_rij = vorige.get(code, {})
        # De jaren van een eerdere run tellen mee: het gemeentebestand draagt
        # ze nog, dus de index moet ze ook noemen — anders wijst de index naar
        # minder jaren dan er in de bestanden staan en meldt de validator dat.
        alle = sorted(set(k["jaren"]) | set(oud_rij.get("jaren") or []))
        inw = {**{int(j): n for j, n in (oud_rij.get("inwoners") or {}).items()},
               **inwoners_per_code.get(code, {})}
        geschat = [j for j in (oud_rij.get("inwoners_geschat") or []) if int(j) not in k["jaren"]]
        reeks: dict[str, int] = {}
        laatst = None
        for jaar in alle:
            if jaar in inw:
                laatst = inw[jaar]
                reeks[str(jaar)] = laatst
            elif laatst is not None:
                reeks[str(jaar)] = laatst
                geschat.append(str(jaar))
        rij = {"code": code, "naam": k["naam"], "provincie": k["provincie"], "jaren": alle,
               "inwoners": reeks, "inwoners_geschat": sorted(set(geschat)),
               "bestand": f"gemeente/{code}.json"}
        if k.get("slug"):
            rij["slug"] = k["slug"]
        if code in HERINDELINGEN:
            rij["voorgangers"] = [v for v in HERINDELINGEN[code] if v in bekend]
        opvolger = next((o for o, vs in HERINDELINGEN.items() if code in vs and o in bekend), None)
        if opvolger:
            rij["opgevolgd_door"] = opvolger
        gemeenten.append(rij)
    gemeenten.sort(key=lambda r: r["naam"])
    return {
        "schema": "iv3-index/1",
        "metadata": {
            "gegenereerd_op": vandaag(),
            "bron": "cbs_gebieden",
            "toelichting": "Welke gemeenten zijn opgehaald, met naam en provincie volgens de "
                           "CBS-gebiedsindeling van elk jaar en inwoners per jaar voor de "
                           "omrekening naar euro per inwoner.",
            "let_op": "Vergelijkingsgemeenten staan hier en bewust niet in data/gemeenten/index.json: "
                      "zonder manifest en financiën levert dat een keuzemenu op met louter "
                      "terugvalkaarten. Herindelingen worden niet teruggerekend; een reeks stopt "
                      "of begint en 'voorgangers'/'opgevolgd_door' zeggen welke.",
        },
        "selectie": {"provincies": provincies, "extra": extra,
                     "jaren": sorted(set(jaren) | set(((bestaand or {}).get("selectie") or {}).get("jaren") or []))},
        "inwoners_duiding": {
            "wat": "Inwoners van de gemeente op 1 januari van het jaar.",
            "hoe": f"Geteld: CBS StatLine {BEVOLKING}, regionale kerncijfers Nederland.",
            "peildatum": "1 januari per jaar",
            "bron": "cbs_bevolking",
            "eenheid": "personen",
            "let_op": "Voor een jaar waarvoor CBS nog geen inwonertal heeft, geldt het laatst "
                      "bekende jaar; die jaren staan per gemeente in 'inwoners_geschat'.",
        },
        "gemeenten": gemeenten,
    }


def schrijf(pad: Path, data: dict, compact: bool = False) -> None:
    """compact: zonder inspringing, voor de bestanden per gemeente. Met heel
    Nederland scheelt dat de helft van de omvang."""
    pad.parent.mkdir(parents=True, exist_ok=True)
    opmaak = {"separators": (",", ":")} if compact else {"indent": 1}
    pad.write_text(json.dumps(data, ensure_ascii=False, **opmaak) + "\n", encoding="utf-8")


# ── Tonen ─────────────────────────────────────────────────────────────────

def toon_levering(kop: str, som: dict, taakvelden: dict[str, str]) -> None:
    klassiek = naar_klassiek(som)
    print(f"\n{kop}")
    print(f"  {'taakveld':46} {'lasten':>10} {'baten':>10}")
    for code in sorted(klassiek, key=sorteersleutel):
        d = klassiek[code]
        if d["l"] or d["b"]:
            print(f"  {code:6} {taakvelden.get(code, '')[:39]:39} {d['l']:>10,} {d['b']:>10,}".replace(",", "."))
    tl, tb = sum(d["l"] for d in klassiek.values()), sum(d["b"] for d in klassiek.values())
    print(f"  {'totaal':46} {tl:>10,} {tb:>10,}".replace(",", "."))


# ── Findo-controle ────────────────────────────────────────────────────────

SWING_BLOKKEN = ["Begroting - Baten", "Baten totaal per inwoner",
                 "Begroting - Lasten", "Lasten totaal per inwoner"]


def decodeer_swing(csv_pad: Path, xml_pad: Path) -> dict:
    """De Findo-export: XML geeft de taakveldvolgorde, de CSV de cijfers.

    De kopregel noemt alleen variabele en jaar; welk taakveld een kolom is,
    volgt uitsluitend uit de positie. Daarom wordt de kop hier streng
    gecontroleerd: één kolom opgeschoven is een verkeerd getal met de juiste
    vorm."""
    xml = xml_pad.read_text(encoding="utf-8")
    codes = [f"{a}.{b}" for a, b in re.findall(r"<C>dnc_iv3_gem_taakveld_d53_(\d+)_(\d+)</C>", xml)]
    if len(codes) != 53:
        raise SystemExit(f"{xml_pad.name}: {len(codes)} taakvelden in de werkruimte, verwacht 53.")
    with open(csv_pad, encoding="utf-8-sig", newline="") as h:
        proef = h.read(4096); h.seek(0)
        scheider = ";" if proef.count(";") >= proef.count(",") else ","
        rijen = list(csv.reader(h, delimiter=scheider))
    kop = rijen[0]
    jaren = []
    for cel in kop[1:9]:
        m = re.search(r"\|(\d{4})$", cel)
        if not m:
            raise SystemExit(f"{csv_pad.name}: kopcel {cel!r} eindigt niet op '|jaar'.")
        jaren.append(int(m.group(1)))
    nj = len(jaren)
    per_blok = 53 * nj
    verwacht = 1 + len(SWING_BLOKKEN) * per_blok + 2 * nj
    if len(kop) != verwacht:
        raise SystemExit(f"{csv_pad.name}: {len(kop)} kolommen, verwacht {verwacht} "
                         f"(1 + 4 × 53 × {nj} + 2 × {nj}).")
    for b, label in enumerate(SWING_BLOKKEN):
        for t in range(53):
            for j, jaar in enumerate(jaren):
                cel = kop[1 + b * per_blok + t * nj + j]
                if label.lower() not in cel.lower() or not cel.endswith(f"|{jaar}"):
                    raise SystemExit(f"{csv_pad.name}: kolom {1 + b * per_blok + t * nj + j} is "
                                     f"{cel!r}, verwacht '{label}…|{jaar}'. De export is anders "
                                     "opgebouwd dan de werkruimte belooft.")

    def getal(cel: str) -> float | None:
        t = cel.strip()
        if not t:
            return None
        if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", t):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", ".")
        return float(t)

    gemeenten = {}
    for rij in rijen[1:]:
        if len(rij) != len(kop):
            raise SystemExit(f"{csv_pad.name}: rij {rij[0]!r} heeft {len(rij)} kolommen, kop {len(kop)}.")
        naam = rij[0].split(": ", 1)[-1].strip()
        waarden = {}
        for b in range(len(SWING_BLOKKEN)):
            for t, code in enumerate(codes):
                for j, jaar in enumerate(jaren):
                    waarden[(b, code, jaar)] = getal(rij[1 + b * per_blok + t * nj + j])
        extra = [getal(rij[1 + 4 * per_blok + j]) for j in range(nj)]
        gemeenten[naam] = {"waarden": waarden, "sport_lasten": dict(zip(jaren, extra))}
    return {"codes": codes, "jaren": jaren, "gemeenten": gemeenten}


def vergelijk_swing(csv_pad: Path, xml_pad: Path, tolerantie: int = 1) -> int:
    swing = decodeer_swing(csv_pad, xml_pad)
    index = json.loads((UITVOER / "index.json").read_text(encoding="utf-8"))
    per_slug = {gebiedsslug(g["naam"]): g for g in index["gemeenten"]}
    taakvelden = json.loads((UITVOER / "taakvelden.json").read_text(encoding="utf-8"))
    telling = {"gelijk": 0, "tolerantie": 0, "afwijkend": 0, "leeg_bron": 0, "geen_cbs": 0}
    per_jaar: dict[int, dict] = {j: {"gelijk": 0, "totaal": 0} for j in swing["jaren"]}
    afwijkingen = []
    inwoners_rapport = []
    niet_gevonden = []
    for naam, s in swing["gemeenten"].items():
        g = per_slug.get(gebiedsslug(naam))
        if not g:
            niet_gevonden.append(naam)
            continue
        bestand = json.loads((UITVOER / g["bestand"]).read_text(encoding="utf-8"))
        for jaar in swing["jaren"]:
            lev = bestand["jaren"].get(str(jaar), {}).get("begroting")
            klassiek = naar_klassiek(lev["taakvelden"]) if lev else None
            for code in swing["codes"]:
                for blok, kant in ((0, "b"), (2, "l")):
                    findo = s["waarden"][(blok, code, jaar)]
                    if findo is None:
                        telling["leeg_bron"] += 1
                        continue
                    if klassiek is None:
                        telling["geen_cbs"] += 1
                        continue
                    cbs = klassiek.get(code, {"l": 0, "b": 0})[kant]
                    per_jaar[jaar]["totaal"] += 1
                    verschil = abs(cbs - findo)
                    if verschil == 0:
                        telling["gelijk"] += 1; per_jaar[jaar]["gelijk"] += 1
                    elif verschil <= tolerantie:
                        telling["tolerantie"] += 1; per_jaar[jaar]["gelijk"] += 1
                    else:
                        telling["afwijkend"] += 1
                        afwijkingen.append((verschil, naam, code, kant, jaar, cbs, findo))
            # De sport/cultuur-somkolom bewijst de decodering zelf.
            som5 = s["sport_lasten"].get(jaar)
            if som5 is not None:
                eigen = sum(s["waarden"][(2, c, jaar)] or 0 for c in swing["codes"] if c.startswith("5."))
                if abs(eigen - som5) > tolerantie:
                    raise SystemExit(f"{naam} {jaar}: de somkolom sport/cultuur ({som5}) is niet de "
                                     f"som van de 5.x-lasten ({eigen}); de kolomdecodering klopt niet.")
            # Impliciet inwonertal: baten 0.7 absoluut / baten 0.7 per inwoner.
            abs_, pinw = s["waarden"][(0, "0.7", jaar)], s["waarden"][(1, "0.7", jaar)]
            if abs_ and pinw:
                cbs_inw = g["inwoners"].get(str(jaar))
                inwoners_rapport.append((naam, jaar, round(abs_ * 1000 / pinw), cbs_inw))

    totaal = telling["gelijk"] + telling["tolerantie"] + telling["afwijkend"]
    aandeel = (telling["gelijk"] + telling["tolerantie"]) / totaal if totaal else 0
    print(f"Findo-export vergeleken met data/iv3/ (begroting, tolerantie ±{tolerantie} × €1.000)")
    print(f"  cellen vergeleken: {totaal} | exact gelijk: {telling['gelijk']} | binnen tolerantie: "
          f"{telling['tolerantie']} | afwijkend: {telling['afwijkend']}")
    print(f"  leeg in Findo: {telling['leeg_bron']} | niet geleverd bij CBS: {telling['geen_cbs']}")
    print("  per jaar: " + ", ".join(f"{j} {d['gelijk']}/{d['totaal']}" for j, d in per_jaar.items()))
    if niet_gevonden:
        print(f"  niet in data/iv3/index.json: {niet_gevonden}")
    for verschil, naam, code, kant, jaar, cbs, findo in sorted(afwijkingen, reverse=True)[:20]:
        print(f"  afwijking {naam} {code} {kant} {jaar}: CBS {cbs} vs Findo {findo:.0f}")
    grootste = max(inwoners_rapport, key=lambda r: abs(r[2] - (r[3] or r[2])), default=None)
    if grootste:
        naam, jaar, findo_inw, cbs_inw = grootste
        print(f"  inwoners: grootste verschil {naam} {jaar}: Findo impliceert {findo_inw}, "
              f"CBS {BEVOLKING} zegt {cbs_inw}")
    print(f"  overeenkomst: {aandeel:.2%}")
    return 0 if aandeel >= 0.99 else 1


# ── Zelftest ──────────────────────────────────────────────────────────────

def fixture_dim() -> tuple[dict, list[dict]]:
    fx = json.loads(FIXTURE_RIJEN.read_text(encoding="utf-8"))
    rijen = fx["value"]
    cats = sorted({r["Categorie"].strip() for r in rijen})
    lasten = {c for c in cats if c.startswith("L")}
    baten = {c for c in cats if c.startswith("B")}
    codes = sorted({r["TaakveldBalanspost"].strip() for r in rijen})
    dim = {"tabel": fx["tabel"], "k1": "k_1ePlaatsing_1", "k2": "k_2ePlaatsing_2",
           "verslagsoort": {"begroting": fx["verslagsoort"], "jaarrekening": "?"},
           "taakvelden": {c: c for c in codes}, "lasten": lasten, "baten": baten,
           "gemeenten": {"GM0351": {"sleutel": fx["gemeente"], "naam": "Woudenberg"}}}
    return dim, rijen


def zelftest() -> int:
    fouten: list[str] = []

    def eis(voorwaarde: bool, tekst: str) -> None:
        if not voorwaarde:
            fouten.append(tekst)

    dim, rijen = fixture_dim()
    # 1. Sommeren op echte CBS-rijen reproduceert de Findo-export.
    eis(kies_plaatsing(rijen, dim["k1"], dim["k2"]) == 2, "de fixture heeft een 2e plaatsing, die hoort gekozen")
    som, gevuld, ander = sommeer(rijen, dim, 2)
    eis(som["0.7"]["b"] == 23234, f"0.7 baten begroting 2024 = {som['0.7']['b']}, verwacht 23234")
    eis(som["5.7"]["l"] == 1546, f"5.7 lasten = {som['5.7']['l']}, verwacht 1546")
    eis(sum(d["l"] for c, d in som.items() if c.startswith("5.")) == 2443, "som lasten 5.x ≠ 2443")
    eis(ander == 0, f"{ander} cellen alleen in de 1e plaatsing; de fixture hoort er geen te hebben")
    controleer_levering("fixture", som, dim["taakvelden"])
    leeg = {c: {"l": 0, "b": 0} for c in dim["taakvelden"]}
    try:
        controleer_levering("half", leeg, dim["taakvelden"])
        raise SystemExit("zelftest: een levering zonder lasten is niet geweigerd")
    except OnbruikbareLevering:
        pass
    assert half_gevuld(6000, 15000) and not half_gevuld(60000, 15000) and not half_gevuld(1, None)
    # 1b. De uitsplitsing naar categorie telt op tot het taakveld, zonder nullen.
    cats = per_categorie(rijen, dim, 2)
    try:
        controleer_categorieen("fixture", cats, som, dim)
    except SystemExit as exc:
        fouten.append(f"categorieën tellen niet op: {exc}")
    eis(sum(v for k, v in cats.get("0.7", {}).items() if k.startswith("B")) == 23234,
        "0.7 baten per categorie tellen niet op tot 23234")
    eis(all(v != 0 for t in cats.values() for v in t.values()), "per_categorie bewaart nullen")
    eis(categorie_naam({"Key": "L4.3.3  ", "Title": "L4.3.3 Inkomensoverdrachten - gemeensc..",
                        "Description": "Lasten - 4.3.3 - Inkomensoverdrachten - gemeenschappelijke regelingen"})
        == "Inkomensoverdrachten - gemeenschappelijke regelingen", "categorie_naam gebruikt de Description niet")
    eis(categorie_naam({"Key": "L1.1", "Title": "L1.1 Salarissen en sociale lasten"}) == "Salarissen en sociale lasten",
        "categorie_naam zonder Description")
    eis(set(cats) <= set(som), "per_categorie kent een taakveld dat sommeer niet kent")
    scheef = {**cats, "5.7": {**cats.get("5.7", {}), "L1.1": cats.get("5.7", {}).get("L1.1", 0) + 1}}
    try:
        controleer_categorieen("fixture", scheef, som, dim)
        fouten.append("een categorie die niet optelt hoort een stop te geven")
    except SystemExit:
        pass
    # 2. Plaatsingkeuze en het verbod op mengen.
    alleen1 = [{"k_1ePlaatsing_1": 5.0, "k_2ePlaatsing_2": None}]
    eis(kies_plaatsing(alleen1, "k_1ePlaatsing_1", "k_2ePlaatsing_2") == 1, "alleen 1e plaatsing → 1")
    eis(kies_plaatsing([{"k_1ePlaatsing_1": None, "k_2ePlaatsing_2": None}], "k_1ePlaatsing_1", "k_2ePlaatsing_2") is None,
        "alles leeg → niet geleverd")
    gemengd = [{"TaakveldBalanspost": "0.7", "Categorie": "B4.3.1", "k_1ePlaatsing_1": 100.0, "k_2ePlaatsing_2": None},
               {"TaakveldBalanspost": "0.7", "Categorie": "B4.3.2", "k_1ePlaatsing_1": None, "k_2ePlaatsing_2": 7.0}]
    som2, _, ander2 = sommeer(gemengd, {**dim, "taakvelden": {"0.7": "x"}, "lasten": set(), "baten": {"B4.3.1", "B4.3.2"}}, 2)
    eis(som2["0.7"]["b"] == 7 and ander2 == 1, "bij plaatsing 2 mag de 1e-plaatsingcel niet meetellen, wel geteld worden")
    # 3. De ouder-koppeling dekt precies de bekende splitsing.
    for code, ouder in (("6.71a", "6.71"), ("6.72d", "6.72"), ("6.73a", "6.72"), ("6.74c", "6.72"),
                        ("6.81b", "6.81"), ("6.82a", "6.82")):
        eis(ouder_van(code) == ouder, f"ouder_van({code}) ≠ {ouder}")
    eis(ouder_van("0.7") is None and ouder_van("0.10") is None and ouder_van("0.61") is None,
        "een klassieke code heeft geen ouder")
    for code, ouder in (("6.21", "6.2"), ("6.60", "6.6"), ("6.711", "6.71"), ("6.791", "6.71"),
                        ("6.91", "6.71"), ("6.753", "6.72"), ("6.762", "6.72"), ("6.792", "6.72"),
                        ("6.92", "6.72"), ("6.812", "6.81"), ("6.822", "6.82")):
        eis(ouder_van(code) == ouder, f"indeling 2025: ouder_van({code}) ≠ {ouder}")
    eis(naam_uit({"Key": "6.21  ", "Title": "6.21 Toegang en eerstelijnsvoorz. WMO"}) == NAMEN_VOLUIT["6.21"],
        "naam_uit past NAMEN_VOLUIT ook toe op afkortingen zonder '..'")
    try:
        ouder_van("6.75a"); fouten.append("6.75a hoort een stop te geven")
    except SystemExit:
        pass
    k = naar_klassiek({"6.71": {"l": 0, "b": 0}, "6.71a": {"l": 862, "b": 76}, "6.71b": {"l": 270, "b": 0},
                       "6.71c": {"l": 149, "b": 0}, "6.71d": {"l": 344, "b": 1}, "0.7": {"l": 0, "b": 23234}})
    eis(k["6.71"] == {"l": 1625, "b": 77} and k["0.7"]["b"] == 23234, f"naar_klassiek rekent verkeerd: {k}")
    # 4. Categorieën: de dimensie heet per tabel anders, en een onbekende vorm stopt.
    for naam in ("Categorie", "Categorieen"):
        eis(categorieveld([{"Type": "Dimension", "Key": "Gemeenten"}, {"Type": "Dimension", "Key": naam}], "t") == naam,
            f"de dimensie {naam} hoort herkend te worden")
    eis(met_categorie([{"Categorieen": "L1.1", "k": 1}], "Categorieen") == [{"Categorie": "L1.1", "k": 1}],
        "de categorie hoort altijd onder 'Categorie' te staan")
    try:
        classificeer_categorieen([{"Key": "L1.1"}, {"Key": "B2.2.1"}, {"Key": "X9"}])
        fouten.append("categorie X9 hoort een stop te geven")
    except SystemExit:
        pass
    # 5. De Findo-decodering.
    sw = decodeer_swing(FIXTURE_CSV, FIXTURE_XML)
    w = sw["gemeenten"]["Woudenberg"]
    eis(sw["jaren"] == list(range(2017, 2025)), f"jaren {sw['jaren']}")
    eis(w["waarden"][(0, "0.7", 2024)] == 23234, "Findo 0.7 baten 2024 ≠ 23234")
    eis(w["waarden"][(2, "5.7", 2024)] == 1546, "Findo 5.7 lasten 2024 ≠ 1546")
    eis(w["sport_lasten"][2024] == 2443, "Findo somkolom sport/cultuur 2024 ≠ 2443")
    eis(w["waarden"][(1, "0.7", 2024)] == 1587, "Findo 0.7 baten per inwoner 2024 ≠ 1587")
    # 6b. Sleutels die een pad worden, moeten door de toets.
    eis(bool(SLEUTEL_RE.match("45067NED")) and bool(SLEUTEL_RE.match("2024X000")) and not SLEUTEL_RE.match("../x"),
        "SLEUTEL_RE laat een padtruc door of weigert een echte sleutel")
    # 6. Slug en jaarparser.
    eis(gebiedsslug("De Bilt") == "de-bilt" and gebiedsslug("Utrecht (gemeente)") == "utrecht", "gebiedsslug")
    eis(parse_jaren("2019-2021", [2015, 2017, 2018, 2019, 2020, 2021, 2024]) == [2019, 2020, 2021], "parse_jaren bereik")
    eis(parse_jaren(None, [2015, 2016, 2017, 2024]) == [2017, 2024], "parse_jaren standaard begint bij 2017")
    # 7. Sorteervolgorde van codes: 0.9 vóór 0.10, ouder vóór kind, 6.71d vóór 6.72,
    #    en mét dimensie 0.61 vóór 0.7 en de nieuwe 2025-codes achter hun ouder.
    RANG_KLASSIEK.clear()
    eis(sorted(["6.72", "0.10", "6.71a", "0.9", "6.71", "6.71d"], key=sorteersleutel)
        == ["0.9", "0.10", "6.71", "6.71a", "6.71d", "6.72"], "sorteersleutel zonder dimensie")
    zet_volgorde({2017: {"taakvelden": {c: c for c in ["0.5", "0.61", "0.7", "0.9", "0.10", "6.71", "6.72"]}},
                  2025: {"taakvelden": {c: c for c in ["0.5", "0.61", "0.7", "0.9", "0.10", "6.711", "6.92"]}}})
    eis(sorted(["0.10", "6.92", "0.7", "6.711", "0.61", "6.72", "0.9", "6.71"], key=sorteersleutel)
        == ["0.61", "0.7", "0.9", "0.10", "6.71", "6.711", "6.72", "6.92"], "sorteersleutel met dimensie")
    # Een deelrun kent één dimensie; de bestaande lijst houdt de volgorde heel.
    zet_volgorde({2026: {"taakvelden": {c: c for c in ["0.5", "0.7", "6.3"]}}},
                 ["0.5", "0.61", "0.7", "6.2", "6.3"])
    eis(sorted(["6.3", "0.7", "6.2", "0.61", "0.5"], key=sorteersleutel)
        == ["0.5", "0.61", "0.7", "6.2", "6.3"],
        "een deelrun mag de volgorde van verdwenen codes niet omgooien")
    RANG_KLASSIEK.clear()
    # 8. naam_uit haalt de code eraf en vult afgekapte namen aan.
    eis(naam_uit({"Key": "0.7   ", "Title": "0.7 Algemene uitkeringen en overige ui.."}) == NAMEN_VOLUIT["0.7"], "naam_uit afgekapt")
    eis(naam_uit({"Key": "0.1   ", "Title": "0.1 Bestuur"}) == "Bestuur", "naam_uit gewoon")

    # 9. De cache: 'opgehaald' is de datum van het cachebestand, en een oude
    #    1e plaatsing wordt opnieuw opgehaald, een oude 2e niet.
    import os
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        k1, k2 = "k_1ePlaatsing_1", "k_2ePlaatsing_2"
        alleen1 = [{k1: 5, k2: None}]
        met2 = [{k1: 5, k2: 6}]
        oud = time.time() - 40 * 86_400
        oude_datum = datetime.fromtimestamp(oud, timezone.utc).date().isoformat()
        for naam, in_cache, verwacht_opnieuw in (("p1.json", alleen1, True), ("p2.json", met2, False)):
            pad = Path(tmp) / naam
            pad.write_text(json.dumps(in_cache), encoding="utf-8")
            os.utime(pad, (oud, oud))
            opgehaald_vers: list[int] = []
            def maak():
                opgehaald_vers.append(1)
                return met2
            r, datum = levering_uit_cache(pad, maak, False, k1, k2)
            eis(bool(opgehaald_vers) == verwacht_opnieuw,
                f"cache {naam}: opnieuw ophalen {bool(opgehaald_vers)}, verwacht {verwacht_opnieuw}")
            eis(datum == (vandaag() if verwacht_opnieuw else oude_datum),
                f"cache {naam}: opgehaald {datum}; hoort de datum van het cachebestand te zijn")
        # Jong genoeg: ook een 1e plaatsing blijft dan uit de cache komen.
        pad = Path(tmp) / "p1-jong.json"
        pad.write_text(json.dumps(alleen1), encoding="utf-8")
        r, _ = levering_uit_cache(pad, lambda: met2, False, k1, k2)
        eis(r == alleen1, "een jonge 1e plaatsing hoort uit de cache te komen")

    if fouten:
        print("ZELFTEST FAALT:\n  " + "\n  ".join(fouten))
        return 1
    print("zelftest geslaagd (sommatie, uitsplitsing per categorie, plaatsing, ouder-koppeling, "
          "categorieën, Findo-decodering)")
    return 0


# ── Hoofdprogramma ────────────────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--provincie", action="append", help="provincie(s) om volledig op te halen; standaard Utrecht")
    ap.add_argument("--gemeente", action="append", help="extra gemeente op naam of GM-code; herhaalbaar")
    ap.add_argument("--geen-extra", action="store_true", help="de standaard-buren (Foodvalley, Nijkerk) "
                    "en de regioleden uit vergelijking.json niet meenemen")
    ap.add_argument("--alleen", action="append", metavar="NAAM",
                    help="alleen deze gemeente(n) ophalen (naam, GM-code, slug, of regio:<sleutel> uit "
                         "vergelijking.json; komma's of herhalen). Geen provincies; de rest van "
                         "data/iv3/ blijft staan. Voor een nieuwe gemeente zonder de hele selectie te herhalen")
    ap.add_argument("--alles", action="store_true", help="alle Nederlandse gemeenten; schrijft data/landelijk/index.json in plaats "
                    "van data/iv3/index.json. Uren werk en ~35 MB; draai daarna maak_landelijk.py")
    ap.add_argument("--jaren", help="'2024' of '2017-2026'; standaard alles vanaf 2017")
    ap.add_argument("--ververs", action="store_true", help="schijfcache negeren")
    ap.add_argument("--vervang", action="store_true",
                    help="de vorige uitvoer niet aanvullen maar vervangen; jaren buiten deze run "
                         "verdwijnen dan uit data/iv3/")
    ap.add_argument("--offline", action="store_true", help="fixture in plaats van netwerk; alleen met --toon of --zelftest")
    ap.add_argument("--toon", action="store_true", help="tabel tonen, niets schrijven")
    ap.add_argument("--zelftest", action="store_true")
    ap.add_argument("--stedelijkheid", action="store_true",
                    help="alleen de stedelijkheidsklasse in data/iv3/index.json bijwerken")
    ap.add_argument("--vergelijk-swing", metavar="CSV", help="Findo-export vergelijken met data/iv3/")
    ap.add_argument("--swing-xml", metavar="XML", help="de Swing-werkruimte bij --vergelijk-swing")
    ap.add_argument("--rapport-alleen", action="store_true", help="bij --vergelijk-swing: exitcode altijd 0")
    args = ap.parse_args()

    if args.zelftest:
        return zelftest()
    if args.vergelijk_swing:
        xml = Path(args.swing_xml) if args.swing_xml else FIXTURE_XML
        code = vergelijk_swing(Path(args.vergelijk_swing), xml)
        return 0 if args.rapport_alleen else code
    if args.stedelijkheid:
        index = json.loads((UITVOER / "index.json").read_text(encoding="utf-8"))
        n = voeg_stedelijkheid_toe(index, args.ververs)
        print(f"  stedelijkheid voor {n} van {len(index['gemeenten'])} gemeenten")
        if args.toon:
            for g in index["gemeenten"]:
                print(f"    {g['naam']:<28} {g.get('stedelijkheid', {}).get('klasse', '–')}")
        else:
            schrijf(UITVOER / "index.json", index)
        return 0
    if args.offline:
        if not args.toon:
            raise SystemExit("--offline werkt alleen met --toon: de fixture is een selectie van acht "
                             "taakvelden en mag niet naar data/iv3/ geschreven worden.")
        dim, rijen = fixture_dim()
        pl = kies_plaatsing(rijen, dim["k1"], dim["k2"])
        som, gevuld, ander = sommeer(rijen, dim, pl)
        toon_levering(f"Woudenberg begroting 2024 (fixture, plaatsing {pl}, {gevuld} cellen)", som, dim["taakvelden"])
        return 0

    provincies = args.provincie or PROVINCIES
    regios = regioleden()
    regio_extra = [] if args.geen_extra else [n for leden in regios.values() for n in leden]
    extra = [] if args.geen_extra else list(EXTRA_GEMEENTEN)
    extra += args.gemeente or []
    register = registergemeenten()
    alleen: list[str] | None = None
    if args.alleen:
        alleen = []
        for stuk in (t.strip() for a in args.alleen for t in a.split(",")):
            if not stuk:
                continue
            if stuk.lower().startswith("regio:"):
                sleutel = stuk.split(":", 1)[1].strip()
                if sleutel not in regios:
                    raise SystemExit(f"--alleen {stuk}: regio niet in {VERGELIJKING.relative_to(WORTEL)} "
                                     f"(wel: {', '.join(sorted(regios)) or 'geen'})")
                alleen += regios[sleutel]
            elif stuk in register:
                alleen.append(register[stuk].get("naam") or stuk)
            else:
                alleen.append(stuk)
        alleen = zonder_dubbel(alleen)
        laag = {n.lower() for n in alleen}
        register = {s: g for s, g in register.items()
                    if s in laag or str(g.get("naam", "")).lower() in laag}
        provincies, extra, regio_extra = [], alleen, []

    print("Catalogus lezen…")
    tabellen = catalogus_tabellen()
    jaren = parse_jaren(args.jaren, sorted(tabellen))
    print(f"  verslagjaren {jaren[0]}-{jaren[-1]}: " + ", ".join(f"{j} {tabellen[j]}" for j in jaren))

    print("Gebiedsindeling per jaar…")
    geb_tabellen = gebiedentabellen()
    gebieden_per_jaar = {}
    for jaar in jaren:
        if jaar not in geb_tabellen:
            raise SystemExit(f"Geen '{GEBIEDEN_TITEL} {jaar}'-tabel bij CBS; zonder die tabel is de "
                             "gemeentelijst van dat jaar niet te bepalen.")
        gebieden_per_jaar[jaar] = gebieden(jaar, geb_tabellen[jaar], args.ververs)

    if args.alles:
        keuze = {}
        for jaar in jaren:
            for code, g in gebieden_per_jaar[jaar].items():
                k = keuze.setdefault(code, {"naam": g["naam"], "provincie": g["provincie"],
                                            "provincie_code": g["provincie_code"], "jaren": []})
                k["jaren"].append(jaar)
                if gebiedsslug(g["naam"]) in register:
                    k["slug"] = gebiedsslug(g["naam"])
        provincies, extra = ["alle"], []
    else:
        keuze = selecteer(jaren, gebieden_per_jaar, provincies, zonder_dubbel(extra + regio_extra), register)
        # In de index alleen de regioleden die buiten de provincies vallen:
        # wie er via Utrecht al in zat, is geen 'extra'.
        binnen = {k["naam"].lower() for k in keuze.values() if k["provincie"] in provincies}
        extra = zonder_dubbel(extra + [n for n in regio_extra if n.lower() not in binnen])
    leveringen_totaal = sum(len(k["jaren"]) for k in keuze.values()) * len(VERSLAGSOORTEN)
    print(f"  {len(keuze)} gemeenten, {leveringen_totaal} leveringen op te halen"
          + (" (cache waar mogelijk)" if not args.ververs else ""))

    print("Dimensies per tabel…")
    dims = {jaar: dimensies(tabellen[jaar]) for jaar in jaren}
    # De uitvoer van een eerdere run is hier al nodig: hij draagt de volgorde
    # van de klassieke taakvelden, die uit één jaartabel niet af te leiden is.
    oude_tv = None if args.vervang else lees_bestaand(UITVOER / "taakvelden.json")
    zet_volgorde(dims, (oude_tv or {}).get("klassiek"))
    for jaar in jaren:
        print(f"  {jaar} {tabellen[jaar]}: {len(dims[jaar]['taakvelden'])} taakvelden, "
              f"{len(dims[jaar]['lasten'])} lasten- en {len(dims[jaar]['baten'])} batencategorieën")

    print("Leveringen…")
    resultaat: dict[str, dict] = {}
    resultaat_cat: dict[str, dict] = {}
    ontbrekend: dict[str, list[dict]] = {}
    # De oudste ophaaldatum die in deze run is gebruikt; staat onderaan in de
    # uitvoer, zodat zichtbaar is hoe oud de cache was.
    oudste_cache: str | None = None
    nr = 0
    for code in sorted(keuze, key=lambda c: keuze[c]["naam"]):
        info = keuze[code]
        resultaat[code] = {}
        resultaat_cat[code] = {}
        ontbrekend[code] = []
        for jaar in info["jaren"]:
            dim = dims[jaar]
            if code not in dim["gemeenten"]:
                raise SystemExit(f"{info['naam']} ({code}) staat in de gebiedsindeling {jaar} maar niet "
                                 f"in Iv3-tabel {dim['tabel']}.")
            per_jaar = {}
            cat_jaar = {}
            for soort in VERSLAGSOORTEN:
                nr += 1
                rijen, opgehaald = haal_levering(dim, code, soort, args.ververs)
                oudste_cache = min(oudste_cache or opgehaald, opgehaald)
                pl = kies_plaatsing(rijen, dim["k1"], dim["k2"])
                if pl is None:
                    ontbrekend[code].append({"jaar": jaar, "verslagsoort": soort,
                                             "reden": "alle cellen leeg in de bron (niet of nog niet geleverd)"})
                    continue
                som, gevuld, ander = sommeer(rijen, dim, pl)
                waar = f"{info['naam']} {soort} {jaar}"
                try:
                    controleer_levering(waar, som, dim["taakvelden"])
                except OnbruikbareLevering as e:
                    ontbrekend[code].append({"jaar": jaar, "verslagsoort": soort, "reden": str(e)})
                    let_op(f"{waar}: {e}; niet meegenomen")
                    continue
                cats = per_categorie(rijen, dim, pl)
                controleer_categorieen(waar, cats, som, dim)
                cat_jaar[soort] = cats
                if ander:
                    let_op(f"{waar}: {ander} cellen hadden alleen in de {3 - pl}e plaatsing een waarde "
                           f"(niet meegeteld, plaatsing {pl} is leidend)")
                per_jaar[soort] = {"plaatsing": pl, "opgehaald": opgehaald, "cellen_gevuld": gevuld,
                                   "cellen_alleen_andere_plaatsing": ander,
                                   "taakvelden": {c: som[c] for c in sorted(som, key=sorteersleutel)}}
            resultaat[code][jaar] = per_jaar
            resultaat_cat[code][jaar] = cat_jaar
            print(f"  [{nr:>4}/{leveringen_totaal}] {info['naam']:24} {jaar}  "
                  + "  ".join(f"{s}: {'plaatsing ' + str(per_jaar[s]['plaatsing']) if s in per_jaar else 'ontbreekt'}"
                              for s in VERSLAGSOORTEN))

    if args.toon:
        for code in sorted(resultaat, key=lambda c: keuze[c]["naam"]):
            jaar = max((j for j in resultaat[code] if "begroting" in resultaat[code][j]), default=None)
            if jaar is None:
                continue
            toon_levering(f"{keuze[code]['naam']} begroting {jaar} (plaatsing "
                          f"{resultaat[code][jaar]['begroting']['plaatsing']})",
                          resultaat[code][jaar]["begroting"]["taakvelden"], dims[jaar]["taakvelden"])
        print("\n--toon: niets geschreven.")
    else:
        print("Inwoners per jaar…")
        veld = inwonersveld()
        inwoners_per_code = {code: inwoners(code, veld, args.ververs) for code in keuze}
        for code in keuze:
            zonder = [j for j in keuze[code]["jaren"] if j not in inwoners_per_code[code]]
            if zonder and zonder != [j for j in zonder if j > max(inwoners_per_code[code], default=0)]:
                let_op(f"{keuze[code]['naam']}: geen inwonertal voor {zonder} terwijl de reeks doorloopt")
        # Nu de inwonertallen er zijn: ook een positieve maar half gevulde levering
        # eruit. Als begroting van € 300 per inwoner zou ze elke mediaan vertekenen.
        for code in keuze:
            for jaar, per_jaar in resultaat[code].items():
                bekend = inwoners_per_code[code]
                inw = bekend.get(jaar) or (bekend[max(bekend)] if bekend else None)
                for soort in list(per_jaar):
                    lasten = sum(d["l"] for d in per_jaar[soort]["taakvelden"].values())
                    if half_gevuld(lasten, inw):
                        del per_jaar[soort]
                        resultaat_cat[code][jaar].pop(soort, None)
                        reden = f"totale lasten zijn {lasten} (× €1.000) op {inw} inwoners: half geleverd in de bron"
                        ontbrekend[code].append({"jaar": jaar, "verslagsoort": soort, "reden": reden})
                        let_op(f"{keuze[code]['naam']} {soort} {jaar}: {reden}; niet meegenomen")
        print("Schrijven…")
        # Een deelrun (--jaren) vult aan; hij vervangt alleen de jaren die hij
        # zelf heeft opgehaald. Met --vervang gaat de oude uitvoer eraan.
        index_pad = LANDELIJK if args.alles else UITVOER / "index.json"
        oude_index = None if args.vervang else lees_bestaand(index_pad)
        if args.vervang:
            print("  --vervang: eerdere jaren worden niet bewaard")
        elif oude_index and set(jaren) != set(oude_index.get("selectie", {}).get("jaren") or jaren):
            behouden = sorted(set(oude_index["selectie"]["jaren"]) - set(jaren))
            if behouden:
                print(f"  jaren uit de vorige run blijven staan: {behouden[0]}-{behouden[-1]}")
        schrijf(UITVOER / "taakvelden.json", bouw_taakvelden(dims, oude_tv))
        for code, info in keuze.items():
            oud_gem = None if args.vervang else lees_bestaand(UITVOER / "gemeente" / f"{code}.json")
            schrijf(UITVOER / "gemeente" / f"{code}.json",
                    bouw_gemeente(code, info, resultaat[code], tabellen, ontbrekend[code], oud_gem),
                    compact=True)
            oud_cat = None if args.vervang else lees_bestaand(UITVOER / "categorie" / f"{code}.json")
            schrijf(UITVOER / "categorie" / f"{code}.json",
                    bouw_categorie(code, info, resultaat_cat[code], dims, tabellen, oud_cat),
                    compact=True)
        if alleen is not None:
            # Een --alleen-run voegt toe aan de bestaande selectie; de
            # provincies van de volle run blijven in de index staan.
            vorige_sel = (oude_index or {}).get("selectie") or {}
            provincies = vorige_sel.get("provincies") or PROVINCIES
            extra = zonder_dubbel(list(vorige_sel.get("extra") or []) + extra)
        index = bouw_index(keuze, jaren, provincies, extra, inwoners_per_code, oude_index)
        voeg_stedelijkheid_toe(index, args.ververs)
        schrijf(index_pad, index, compact=args.alles)
        print(f"  ✓ {UITVOER}/taakvelden.json, {index_pad.relative_to(WORTEL)}, {len(keuze)} gemeentebestanden "
              f"en {len(keuze)} categoriebestanden")
        ontbrekende = sum(len(v) for v in ontbrekend.values())
        if ontbrekende:
            print(f"  {ontbrekende} verslagsoorten niet geleverd (staan per gemeente in metadata.ontbrekend)")

    if oudste_cache and oudste_cache < vandaag():
        print(f"\nOudste gebruikte cache: opgehaald op {oudste_cache} "
              f"(staat per levering in 'opgehaald'; --ververs haalt alles opnieuw).")
    if aandachtspunten:
        print(f"\nAandachtspunten ({len(aandachtspunten)}):")
        for a in aandachtspunten[:40]:
            print(f"  · {a}")
        if len(aandachtspunten) > 40:
            print(f"  … en {len(aandachtspunten) - 40} meer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
