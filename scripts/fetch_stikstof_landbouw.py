#!/usr/bin/env python3
"""
ETL: CBS StatLine 80781ned → data/stikstof/landbouw.json

De landbouwtelling per gemeente: bedrijven, dieraantallen en grondgebruik.
Peildatum dieren 1 april, gewassen 15 mei. Dit is een telling en geen
steekproef — daarmee de stevigste dataset van de sectie Landelijk gebied.

    python3 scripts/fetch_stikstof_landbouw.py
    python3 scripts/fetch_stikstof_landbouw.py --velden     # wat biedt CBS?
    python3 scripts/fetch_stikstof_landbouw.py --offline    # fixture, fictief

DE VALKUIL VAN DEZE TABEL — LEES DIT VOORDAT JE EEN INDICATOR TOEVOEGT
    80781ned zet elk onderwerp TWEE KEER neer: eerst de OMVANG (hectares of
    dieren), daarna het AANTAL BEDRIJVEN mét dat gewas of dier. De
    omschrijving is identiek, alleen het volgnummer verschilt:

        Cultuurgrond_3            are cultuurgrond          (Oppervlakte)
        Cultuurgrond_6            aantal bedrijven met cultuurgrond
        MelkEnKalfkoeien2Jaar_88  aantal melkkoeien         (Aantal dieren)
        MelkEnKalfkoeien2Jaar_107 aantal bedrijven met melkkoeien

    Zoeken op omschrijving levert dus twee treffers, en de verkeerde pakken
    geeft het aantal bedrijven onder het label "dieren" — een getal dat klopt
    als getal en onzin is als cijfer.

    DAT IS HIER TWEE KEER MISGEGAAN. De tweede keer (hersteld 02-09-2026)
    stond het zelfs hierboven verkeerd om beschreven, en op die omgekeerde
    aanname leunde de terugval ("neem de láátste treffer"). Alle negen
    dier- en oppervlaktereeksen wezen daardoor naar de bedrijvenkolom:
    Nederland stond op 1.765 kippen in plaats van 87,7 miljoen, en Baarn op
    0 geiten in plaats van 1.682.

    Daarom is de groep nu een HARDE EIS en geen diagnose meer. Elke indicator
    noemt hieronder naast de exacte CBS-sleutel ook de onderwerpgroep waarin
    die moet vallen ('Aantal dieren' of 'Oppervlakte'). Klopt de groep niet,
    dan breekt het script af — ook wanneer de sleutel gewoon bestaat. De
    terugval bij hernummering zoekt binnen diezelfde groep en nergens anders.
    De gekozen sleutel én groep gaan mee het databestand in (metadata.
    herkomst), zodat een verkeerde kolom zichtbaar wordt in een diff.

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
UITVOER = WORTEL / "data" / "stikstof" / "landbouw.json"
FIXTURE = WORTEL / "scripts" / "fixtures" / "stikstof" / "landbouw_cbs.json"

DATASET = "80781ned"
BASE = f"https://opendata.cbs.nl/ODataApi/odata/{DATASET}"
CBS_GEEN_DATA = {-99995, -99997, -99999}

# De gebieden bij náám, niet bij CBS-code. De code wordt bij CBS zelf
# opgezocht (zie zoek_regios): codes uit het hoofd invullen is precies hoe de
# vorige fout in dit script ontstond, en een verkeerde code levert geen fout
# op maar een ontbrekende reeks. Een gemeente toevoegen is nu één naam.
#
# Regio Amersfoort volgt de samenwerkingsregio en niet de provinciegrens —
# Nijkerk hoort erbij en ligt in Gelderland.
REGIO_AMERSFOORT = [
    "Woudenberg", "Leusden", "Amersfoort", "Nijkerk",
    "Baarn", "Bunschoten", "Eemnes", "Soest",
]
# Regio Foodvalley grenst aan Woudenberg en is agrarisch de zwaarste buur:
# Barneveld alleen al houdt meer kippen dan heel provincie Utrecht. Zonder die
# maatstaf leest de Woudenbergse reeks als een absolute omvang in plaats van
# een positie. Dit zijn vergelijkingsgebieden, geen gemeenten van het
# dashboard: ze staan bewust níét in data/gemeenten/index.json, want zonder
# manifest en financiën levert dat een keuzemenu-ingang op die op een muur
# van terugvalkaarten uitkomt. Nijkerk doet het al jaren zo.
#
# Alleen de landbouwtelling reikt zo ver: die is landelijk. Depositie, water
# en bodem en ontwikkelruimte komen uit Utrechtse provinciale bronnen, en
# Barneveld en Scherpenzeel liggen in Gelderland.
FOODVALLEY = ["Barneveld", "Scherpenzeel", "Renswoude", "Rhenen", "Veenendaal"]


def dashboardgemeenten() -> list[str]:
    """De namen van alle gemeenten van het dashboard, uit data/gemeenten/index.json.

    Waarom uit index.json en niet met de hand: Bunnik, De Bilt en Woerden
    kwamen erbij en ontbraken hier maandenlang, omdat deze lijst alleen de
    vergelijkingsregio kende. Elke gemeente die een keuzemenu-ingang heeft,
    moet ook een landbouwreeks kunnen krijgen; anders blijft Landelijk gebied
    voor haar leeg terwijl de bron er gewoon is.
    """
    index = json.loads((WORTEL / "data" / "gemeenten" / "index.json").read_text(encoding="utf-8"))
    return [g["naam"] for g in index.get("gemeenten", []) if g.get("naam")]


def vergelijking_per_gemeente() -> dict[str, list[str]]:
    """Per dashboardgemeente (slug) de namen waarmee ze zich vergelijkt: de
    leden van haar regio (data/iv3/vergelijking.json) en haar buurgemeenten
    (de 'regio' uit data/stikstof/kansgebieden/<slug>.json, de gemeenten die
    aan haar grenzen), ook over de provinciegrens.

    WAAROM
      Bij Kaag en Braassem stonden hier eerst alleen Utrechtse gemeenten, en
      die zijn daar geen zinnige vergelijking. Nu krijgt elke
      gemeente haar eigen groep in de metadata, en de pagina toont die.
    """
    regios = {}
    try:
        v = json.loads((WORTEL / "data" / "iv3" / "vergelijking.json").read_text(encoding="utf-8"))
        regios = v.get("regios", {})
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    uit: dict[str, list[str]] = {}
    index = json.loads((WORTEL / "data" / "gemeenten" / "index.json").read_text(encoding="utf-8"))
    for g in index.get("gemeenten", []):
        naam, slug = g.get("naam"), g.get("slug")
        if not naam or not slug:
            continue
        namen = [n for r in regios.values() if naam in r.get("gemeenten", []) for n in r["gemeenten"]]
        try:
            k = json.loads((WORTEL / "data" / "stikstof" / "kansgebieden" / f"{slug}.json").read_text(encoding="utf-8"))
            namen += [b.get("naam") for b in k.get("regio", []) if b.get("naam")]
        except (FileNotFoundError, json.JSONDecodeError):
            pass
        namen += EXTRA_VERGELIJKING.get(slug, [])
        uit[slug] = [n for n in dict.fromkeys(namen) if n != naam]
    return uit


# Bewuste extra's bovenop regio en buren. Woudenberg vergelijkt zich sinds het
# begin ook met heel Foodvalley (zie FOODVALLEY hierboven): de agrarisch
# zwaarste buur, ook waar die niet direct aan de grens ligt.
EXTRA_VERGELIJKING = {"woudenberg": FOODVALLEY}
VERGELIJKING = vergelijking_per_gemeente()


# Volgorde: eerst de vergelijkingsregio's (zoals altijd), daarna de
# dashboardgemeenten die daar niet in staan, en dan de vergelijkingsgroepen
# per gemeente (regio en buren). Dubbelen vallen weg.
GEMEENTEN = list(dict.fromkeys(REGIO_AMERSFOORT + FOODVALLEY + dashboardgemeenten()
                               + [n for namen in VERGELIJKING.values() for n in namen]))
# Vergelijkingsreeksen. Die staan qua omvang mijlenver van een gemeente af,
# dus de pagina toont ze alleen geïndexeerd — zie IndicatorReeks.vue.
REFERENTIES = ["Utrecht (PV)", "Nederland"]


def provincies_erbij(regios: list[dict]) -> list[str]:
    """Zet de provincie van elke dashboardgemeente bij de vergelijkingsreeksen.

    Utrecht staat er vast in; een gemeente in een andere provincie (Kaag en
    Braassem, Zuid-Holland) hoort haar eigen provincie als schaalreeks te
    krijgen, niet die van Utrecht. De provincie komt uit de recentste
    CBS-gebiedsindeling, dezelfde bevestiging als in de excretiepijplijn —
    nooit uit een aanname. Geeft de toegevoegde namen terug.
    """
    from fetch_stikstof_excretie import officiele_indeling  # noqa: E402 (zelfde map)
    per_titel = {(r.get("Title") or "").strip().lower(): (r.get("Key") or "").strip() for r in regios}
    officieel = officiele_indeling()[1]
    erbij = []
    for naam in dashboardgemeenten():
        pv = officieel.get(per_titel.get(naam.strip().lower(), ""))
        ref = f"{pv[1]} (PV)" if pv else None
        if ref and ref not in REFERENTIES:
            REFERENTIES.insert(len(REFERENTIES) - 1, ref)   # Nederland blijft achteraan
            erbij.append(ref)
            print(f"  Vergelijkingsreeks {ref} erbij voor {naam}, volgens CBS.")
    return erbij

# De twee onderwerpgroepen die de omvangkolommen dragen. 'groep' hieronder is
# een deel van het groepspad dat CBS zelf aan een onderwerp hangt; het script
# eist dat het erin voorkomt. De lege string betekent: dit onderwerp hoort
# helemaal bovenin te staan, zonder groep (dat geldt alleen voor het aantal
# bedrijven, want dát is hier wél het gezochte getal).
DIEREN = "Aantal dieren"
OPPERVLAKTE = "Oppervlakte"

# sleutel → CBS-sleutel (exact), verwachte onderwerpgroep, exacte CBS-titel
# (terugval bij hernummering), label, eenheid, categorie, hoog_is_slecht,
# wat-zin voor de duiding, en factor om de broneenheid om te rekenen.
# CBS levert oppervlakten in ARE; de pagina rekent in hectare, vandaar 0.01.
INDICATOREN = {
    "bedrijven": dict(
        key="AantalLandbouwbedrijvenTotaal_1", groep="", titel="aantal landbouwbedrijven, totaal",
        label="Landbouwbedrijven", eenheid="bedrijven", categorie="Structuur",
        afronding=dict(vanaf=2024, op=10),
        wat="Het aantal landbouwbedrijven met een vestiging in dit gebied."),
    "cultuurgrond": dict(
        key="Cultuurgrond_3", groep=OPPERVLAKTE, titel="cultuurgrond", factor=0.01,
        label="Cultuurgrond", eenheid="hectare", categorie="Grond",
        wat="De oppervlakte cultuurgrond in gebruik bij landbouwbedrijven."),
    "grasland": dict(
        key="GraslandTotaal_73", groep=OPPERVLAKTE, titel="grasland, totaal", factor=0.01,
        label="Grasland", eenheid="hectare", categorie="Grond",
        wat="De oppervlakte grasland, blijvend en tijdelijk samen."),
    "rundvee": dict(
        key="RundveeTotaal_84", groep=DIEREN, titel="rundvee, totaal",
        label="Rundvee totaal", eenheid="dieren", categorie="Dieren", hoog_is_slecht=True,
        wat="Het totale aantal runderen, inclusief jongvee en vleeskalveren."),
    "melkkoeien": dict(
        key="MelkEnKalfkoeien2Jaar_88", groep=DIEREN, titel="melk- en kalfkoeien (>= 2 jaar)",
        label="Melk- en kalfkoeien (≥ 2 jaar)", eenheid="dieren", categorie="Dieren",
        hoog_is_slecht=True,
        wat="Het aantal melk- en kalfkoeien van twee jaar en ouder."),
    "jongvee": dict(
        key="JongveeVoorDeMelkveehouderij_85", groep=DIEREN,
        titel="jongvee voor de melkveehouderij",
        label="Jongvee melkveehouderij", eenheid="dieren", categorie="Dieren",
        hoog_is_slecht=True,
        wat="Het aantal stuks jongvee voor de melkveehouderij."),
    "varkens": dict(
        key="VarkensTotaal_121", groep=DIEREN, titel="varkens, totaal",
        label="Varkens", eenheid="dieren", categorie="Dieren", hoog_is_slecht=True,
        wat="Het totale aantal varkens, inclusief biggen en fokvarkens."),
    "kippen": dict(
        key="KippenTotaal_125", groep=DIEREN, titel="kippen, totaal",
        label="Kippen", eenheid="dieren", categorie="Dieren", hoog_is_slecht=True,
        wat="Het totale aantal kippen, inclusief leghennen en vleeskuikens."),
    "schapen": dict(
        key="Schapen_95", groep=DIEREN, titel="schapen",
        label="Schapen", eenheid="dieren", categorie="Dieren", hoog_is_slecht=True,
        wat="Het aantal schapen."),
    "geiten": dict(
        key="GeitenTotaal_96", groep=DIEREN, titel="geiten, totaal",
        label="Geiten", eenheid="dieren", categorie="Dieren", hoog_is_slecht=True,
        wat="Het totale aantal geiten, inclusief melkgeiten."),
    # Melkgeiten apart, omdat het beleidsgesprek — geitenmoratorium, de
    # afstandsnorm rond woonkernen — over bedrijfsmatige melkgeiten gaat en
    # niet over de hobbygeit. Het verschil is groot: van Baarns 1.682 geiten
    # zijn er 1.195 melkgeit, van Woudenbergs 26 geen enkele.
    "melkgeiten": dict(
        key="Melkgeiten_97", groep=DIEREN, titel="melkgeiten",
        label="Melkgeiten", eenheid="dieren", categorie="Dieren", hoog_is_slecht=True,
        wat="Het aantal melkgeiten: geiten die bedrijfsmatig voor de melk worden gehouden."),
}

# De dieraantallen over 2026 (voorlopig) levert CBS op tientallen afgerond,
# zoals de bedrijven al vanaf 2024. Vastgesteld op 28-11-2026: in de eerste
# run met 2026 erin was vrijwel elke dierwaarde een tienvoud, ook Nederland
# (89.621.440 kippen), en eerder niet; valideer_stikstof.mjs vond die omslag.
# Leg het vast bij elke dierreeks, zodat de pagina het erbij zet en een sprong
# van 26 naar 30 geiten niet als groei leest.
for _spec in INDICATOREN.values():
    if _spec["groep"] == DIEREN:
        _spec.setdefault("afronding", dict(vanaf=2026, op=10))

# ── Dichtheid: dieren per hectare cultuurgrond ────────────────────────────
#
# BEWUST GEEN GVE OF LSU. Een samengesteld dichtheidscijfer ("grootvee-
# eenheden per hectare") is onderzocht en afgewezen op 03-09-2026, om twee
# redenen die elk op zichzelf al genoeg zijn.
#
# 1. De uitkomst hangt volledig aan een onzichtbare keuze: welke dieren tel
#    je mee? Nagerekend op de telling van 2025, met de coëfficiënten uit
#    Verordening (EU) 2018/1091 Annex I:
#
#                       alleen melkvee    alle diersoorten    factor
#        Barneveld            1,16              15,64          13,4×
#        Woudenberg           1,98               7,92           4,0×
#        Leusden              1,76               2,63           1,5×
#
#    Barneveld houdt 2,9 miljoen kippen en komt onder de melkveedefinitie
#    lager uit dan Leusden. Eén term, twee getallen die een factor dertien
#    schelen, en geen bron die zegt welke de goede is: CBS publiceert geen
#    GVE per gemeente en het woord 'veedichtheid' komt in geen van de 5.956
#    StatLine-tabellen voor.
#
# 2. De term botst met een geldende norm. De grondgebondenheidsnormen (1,5 en
#    2,6 GVE per hectare) tellen alléén melkvee, rekenen op fosfaat en gelden
#    PER BEDRIJF. Woudenberg op '7,92 GVE/ha' naast een norm van 2,6 leest als
#    een driewerf overschrijding, terwijl het onder die norm op 1,98 staat en
#    er ruim onder blijft. Een screenshot in een commissievergadering reist
#    zonder de voetnoot mee.
#
# Wat hier dus wél staat: het aantal dieren van één soort per hectare
# cultuurgrond. Geen coëfficiënt, geen reikwijdtekeuze, geen normbotsing.
# Twee reeksen uit dezelfde tabel en hetzelfde peiljaar op elkaar gedeeld.
# Soorten worden nooit bij elkaar opgeteld — kippen en koeien zijn niet
# optelbaar, en juist dat optellen produceert de misleiding.
DICHTHEID = {
    "rundvee": "Rundvee",
    "melkkoeien": "Melk- en kalfkoeien (≥ 2 jaar)",
    "varkens": "Varkens",
    "kippen": "Kippen",
    "schapen": "Schapen",
    "geiten": "Geiten",
}
NOEMER = "cultuurgrond"


def get_json(url: str, pogingen: int = 3) -> dict:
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
    if waarde is None:
        return None
    try:
        v = float(waarde)
        return None if int(v) in CBS_GEEN_DATA else round(v, 1)
    except (TypeError, ValueError):
        return None


def groepspad(props: list[dict]) -> dict[str, str]:
    """Onderwerpsleutel → volledige groepsnaam ('Dieren > Rundvee').

    De groep is wat de twee gelijknamige blokken uit elkaar houdt. Hij wordt
    bij elke run afgedrukt, zodat zichtbaar is welk van de twee is gekozen.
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


def past_in_groep(verwacht: str, pad: str) -> bool:
    """Hoort een onderwerp met dit groepspad bij de verwachte groep?

    De lege verwachting betekent 'zonder groep, bovenin de tabel'. Voor de
    rest is het een deelstring: 'Aantal dieren' matcht ook
    'Graasdieren > Aantal dieren > Geiten'.
    """
    return pad == "" if verwacht == "" else verwacht in pad


def zoek_velden(props: list[dict], specs: dict | None = None) -> dict[str, tuple[str, str]]:
    """Koppelt onze sleutels aan CBS-velden en bewaakt de onderwerpgroep.

    Levert per sleutel (cbs_key, groepsnaam). Een sleutel die bestaat maar in
    de verkeerde groep zit is een harde fout: dat is precies de vorm die de
    twee eerdere fouten in dit script hadden — een bestaand veld, een net
    getal, en de verkeerde betekenis. Zie de kop.

    `specs` beperkt de toets tot een deel van INDICATOREN; alleen --zelftest
    gebruikt dat, met een miniatuurtabel.
    """
    paden = groepspad(props)
    onderwerpen = [p for p in props if p.get("Type") == "Topic"]
    per_key = {p["Key"]: p for p in onderwerpen}
    gevonden: dict[str, tuple[str, str]] = {}
    fouten: list[str] = []

    for sleutel, spec in (specs if specs is not None else INDICATOREN).items():
        verwacht = spec["groep"]
        if spec["key"] in per_key:
            pad = paden.get(spec["key"], "")
            if past_in_groep(verwacht, pad):
                gevonden[sleutel] = (spec["key"], pad)
                continue
            fouten.append(
                f"'{sleutel}': {spec['key']} staat in de groep '{pad or '(geen)'}' "
                f"maar hoort in '{verwacht or '(geen)'}'. CBS zet elk onderwerp twee keer "
                "neer — dit is vrijwel zeker de bedrijvenkolom onder een omvanglabel.")
            continue

        # Terugval: CBS heeft hernummerd. Zoek op de exacte titel én binnen de
        # verwachte groep. Nooit 'de eerste' of 'de laatste' treffer: de
        # volgorde van de twee blokken is geen afspraak waar je op mag leunen,
        # en juist die aanname veroorzaakte de fout van 02-09-2026.
        treffers = [p for p in onderwerpen
                    if (p.get("Title") or "").strip().lower() == spec["titel"]
                    and past_in_groep(verwacht, paden.get(p["Key"], ""))]
        if len(treffers) == 1:
            keuze = treffers[0]
            print(f"  [terugval] '{sleutel}': {spec['key']} bestaat niet meer, "
                  f"gekozen {keuze['Key']} ({paden.get(keuze['Key'], '?')}) "
                  f"op titel binnen groep '{verwacht or '(geen)'}'")
            gevonden[sleutel] = (keuze["Key"], paden.get(keuze["Key"], ""))
        elif treffers:
            fouten.append(
                f"'{sleutel}': {len(treffers)} onderwerpen heten '{spec['titel']}' binnen "
                f"'{verwacht}' ({', '.join(p['Key'] for p in treffers)}) — kies met de hand.")
        else:
            # Toon wat er wél lijkt te passen, zodat de correctie één blik kost.
            woord = spec["titel"].split(",")[0].split()[0]
            buren = [f"{p['Key']} [{paden.get(p['Key'], '')}]" for p in onderwerpen
                     if woord in (p.get("Title") or "").lower()][:6]
            fouten.append(f"'{sleutel}': geen onderwerp '{spec['titel']}' in groep "
                          f"'{verwacht or '(geen)'}'."
                          + ("\n     lijkt op: " + "; ".join(buren) if buren else ""))

    if fouten:
        raise SystemExit(
            "De koppeling met CBS klopt niet meer:\n  - "
            + "\n  - ".join(fouten)
            + f"\n\nDraai 'python3 {Path(__file__).name} --velden' om te zien welke "
              "onderwerpen de tabel aanbiedt en in welke groep ze staan.")
    return gevonden


def bereken_dichtheid(gebieden: dict[str, dict]) -> int:
    """Voegt de reeksen '<dier>_per_ha' toe. Levert het aantal nieuwe punten.

    Twee reeksen uit ditzelfde bestand op elkaar gedeeld, per gebied en per
    jaar. Een jaar zonder cultuurgrond levert géén nul maar een gat: delen
    door nul kan niet, en 'nul dieren op nul hectare' is geen dichtheid van
    nul maar een onbekende. Een nul die een gat hoort te zijn, is precies de
    fout waar deze pijplijn gevoelig voor is gebleken.
    """
    punten = 0
    for g in gebieden.values():
        reeksen = g["tijdreeksen"]
        grond = reeksen.get(NOEMER, {})
        for sleutel in DICHTHEID:
            dieren_reeks = reeksen.get(sleutel)
            if not dieren_reeks:
                continue
            for jaar, dieren in dieren_reeks.items():
                ha = grond.get(jaar)
                if dieren is None or ha is None or ha <= 0:
                    continue
                reeksen.setdefault(f"{sleutel}_per_ha", {})[jaar] = round(dieren / ha, 2)
                punten += 1
    return punten


def zelftest() -> int:
    """Toetst de groepsbewaking — de regel die de kolomfout moet tegenhouden.

    Twee eerdere fouten in dit script hadden dezelfde vorm: een bestaande
    CBS-sleutel uit de bedrijvenkolom onder een label dat dieren of hectares
    belooft. Alleen een groepscontrole vangt dat, en alleen als hij hard is.
    """
    fouten = []
    # Een miniatuur-DataProperties met beide blokken, zoals CBS ze aanbiedt:
    # de omvang eerst, de bedrijven daarna.
    props = [
        dict(Type="TopicGroup", ID=10, ParentID=None, Key="", Title="Graasdieren"),
        dict(Type="TopicGroup", ID=11, ParentID=10, Key="", Title="Aantal dieren"),
        dict(Type="TopicGroup", ID=12, ParentID=11, Key="", Title="Geiten"),
        dict(Type="TopicGroup", ID=13, ParentID=10, Key="", Title="Aantal bedrijven"),
        dict(Type="TopicGroup", ID=14, ParentID=13, Key="", Title="Geiten"),
        dict(Type="Topic", ID=15, ParentID=12, Key="GeitenTotaal_96", Title="Geiten, totaal"),
        dict(Type="Topic", ID=16, ParentID=14, Key="GeitenTotaal_115", Title="Geiten, totaal"),
        dict(Type="Topic", ID=17, ParentID=None, Key="AantalLandbouwbedrijvenTotaal_1",
             Title="Aantal landbouwbedrijven, totaal"),
    ]
    paden = groepspad(props)
    if paden.get("GeitenTotaal_96") != "Graasdieren > Aantal dieren > Geiten":
        fouten.append(f"groepspad klopt niet: {paden.get('GeitenTotaal_96')!r}")
    if paden.get("AantalLandbouwbedrijvenTotaal_1") != "":
        fouten.append("een onderwerp zonder groep krijgt toch een pad")

    if not past_in_groep("Aantal dieren", "Graasdieren > Aantal dieren > Geiten"):
        fouten.append("de verwachte groep wordt niet herkend als deelpad")
    if past_in_groep("Aantal dieren", "Graasdieren > Aantal bedrijven > Geiten"):
        fouten.append("de bedrijvenkolom glipt door de groepscontrole")
    if past_in_groep("", "Graasdieren > Aantal dieren"):
        fouten.append("'zonder groep' accepteert een onderwerp mét groep")

    # De kern: dezelfde titel in twee groepen. De omvangkolom moet worden
    # gekozen, en een spec die naar de bedrijvenkolom wijst moet afbreken.
    alleen_geiten = {"geiten": dict(INDICATOREN["geiten"])}
    gevonden = zoek_velden(props, alleen_geiten)
    if gevonden.get("geiten", (None,))[0] != "GeitenTotaal_96":
        fouten.append(f"de verkeerde geitenkolom gekozen: {gevonden.get('geiten')}")

    fout_spec = {"geiten": dict(INDICATOREN["geiten"], key="GeitenTotaal_115")}
    try:
        zoek_velden(props, fout_spec)
        fouten.append("een sleutel uit de bedrijvenkolom werd geaccepteerd")
    except SystemExit:
        pass

    # Hernummering: de sleutel bestaat niet meer, dus de terugval op titel moet
    # aan de slag — en binnen de juiste groep landen, niet op volgorde.
    hernummerd = {"geiten": dict(INDICATOREN["geiten"], key="GeitenTotaal_999")}
    try:
        terug = zoek_velden(props, hernummerd)
        if terug.get("geiten", (None,))[0] != "GeitenTotaal_96":
            fouten.append(f"de terugval koos verkeerd: {terug.get('geiten')}")
    except SystemExit as exc:
        fouten.append(f"de terugval brak af terwijl er één treffer is: {exc}")

    # Are → hectare: zonder deze factor stond Nederland op 1,8 miljoen hectare
    # maal honderd.
    for sleutel in ("cultuurgrond", "grasland"):
        if INDICATOREN[sleutel].get("factor") != 0.01:
            fouten.append(f"'{sleutel}' rekent are niet om naar hectare")
    for sleutel, spec in INDICATOREN.items():
        if spec["eenheid"] == "dieren" and spec["groep"] != DIEREN:
            fouten.append(f"'{sleutel}' belooft dieren maar eist groep '{spec['groep']}'")
        if spec["eenheid"] == "hectare" and spec["groep"] != OPPERVLAKTE:
            fouten.append(f"'{sleutel}' belooft hectare maar eist groep '{spec['groep']}'")

    # De sentinels blijven een gat en worden nooit een nul.
    if schoon(-99997) is not None or schoon(".") is not None:
        fouten.append("een onderdrukte cel wordt niet als ontbrekend behandeld")
    if schoon(0) != 0.0:
        fouten.append("een echte nul verdwijnt")

    # De dichtheid: een deling die op de randgevallen een gat moet laten en
    # geen nul, en die nooit soorten bij elkaar mag optellen.
    proef = {"x": {"naam": "X", "soort": "gemeente", "tijdreeksen": {
        "cultuurgrond": {"2024": 200.0, "2025": 0.0, "2026": 100.0},
        "kippen": {"2024": 50000.0, "2025": 1000.0, "2027": 900.0},
        "geiten": {"2024": 0.0, "2026": 50.0},
    }}}
    nieuw = bereken_dichtheid(proef)
    reeksen = proef["x"]["tijdreeksen"]
    if reeksen.get("kippen_per_ha", {}).get("2024") != 250.0:
        fouten.append(f"dichtheid rekent verkeerd: {reeksen.get('kippen_per_ha')}")
    if "2025" in reeksen.get("kippen_per_ha", {}):
        fouten.append("nul hectare levert een dichtheid op in plaats van een gat")
    if "2027" in reeksen.get("kippen_per_ha", {}):
        fouten.append("een jaar zonder cultuurgrond levert toch een dichtheid op")
    if reeksen.get("geiten_per_ha", {}).get("2024") != 0.0:
        fouten.append("nul dieren op echte hectares hoort een echte nul te zijn")
    if nieuw != 3:
        fouten.append(f"dichtheid telde {nieuw} punten in plaats van 3")
    # De reeks 'melkgeiten' staat bewust niet in DICHTHEID; komt hij er toch
    # in, dan is er een dichtheid bijgezet zonder de duiding die erbij hoort.
    for sleutel in DICHTHEID:
        if sleutel not in INDICATOREN:
            fouten.append(f"dichtheidsreeks '{sleutel}' heeft geen bronreeks")
        elif INDICATOREN[sleutel]["eenheid"] != "dieren":
            fouten.append(f"dichtheidsreeks '{sleutel}' deelt geen dieren")
    if INDICATOREN[NOEMER]["eenheid"] != "hectare":
        fouten.append("de noemer van de dichtheid is niet in hectare")

    # Elke gemeente met een keuzemenu-ingang hoort in de opvraag te zitten.
    # Bunnik, De Bilt en Woerden vielen eerder buiten een vaste lijst; deze
    # toets vangt dat de volgende keer zonder netwerk.
    ontbreekt = [n for n in dashboardgemeenten() if n not in GEMEENTEN]
    if ontbreekt:
        fouten.append(f"dashboardgemeenten niet opgevraagd: {', '.join(ontbreekt)}")
    if len(GEMEENTEN) != len(set(GEMEENTEN)):
        fouten.append("een gemeente staat twee keer in de opvraag")

    for f in fouten:
        print("  FOUT:", f)
    print("Zelftest landbouw:", "geslaagd" if not fouten else f"{len(fouten)} fout(en)")
    return 1 if fouten else 0


def jaar_van(periode: str) -> str:
    """CBS-perioden zien er uit als '2023JJ00'; wij willen '2023'."""
    return periode[:4]


def gebiedsslug(naam: str) -> str:
    """'De Bilt' → 'de-bilt'. Moet overeenkomen met de gemeenteslug van het
    dashboard, want de pagina zoekt de reeks op de actieve gemeente."""
    kaal = naam.split("(")[0].strip()
    uit = "".join(c.lower() if c.isalnum() else "-" for c in kaal)
    while "--" in uit:
        uit = uit.replace("--", "-")
    return uit.strip("-")


def soort_van(code: str) -> str:
    """De CBS-code zegt wat voor gebied het is: GM0351, PV26, NL01."""
    c = code.strip().upper()
    if c.startswith("GM"):
        return "gemeente"
    if c.startswith("PV"):
        return "provincie"
    return "land"


def zoek_regios(regios: list[dict]) -> dict[str, tuple[str, str, str]]:
    """Naam → (cbs_code, weergavenaam, soort), opgezocht in de tabel zelf.

    Exacte titeltreffer gaat voor; anders de titel die met de naam begint
    ('Utrecht (PV)' voor 'Utrecht'). Een naam die nergens op past is een
    harde melding: stil overslaan levert een ontbrekende reeks op die op een
    lege bron lijkt.
    """
    per_titel = {(r.get("Title") or "").strip().lower(): r for r in regios}
    gevonden: dict[str, tuple[str, str, str]] = {}
    for naam in GEMEENTEN + REFERENTIES:
        laag = naam.strip().lower()
        r = per_titel.get(laag)
        if r is None:
            kandidaten = [x for t, x in per_titel.items() if t.startswith(laag)]
            r = kandidaten[0] if len(kandidaten) == 1 else None
            if r is None and kandidaten:
                print(f"  [waarschuwing] '{naam}' past op meerdere regio's: "
                      + ", ".join(x.get("Title", "?") for x in kandidaten[:5]))
        if r is None:
            print(f"  [waarschuwing] regio '{naam}' niet gevonden in {DATASET}")
            continue
        code = r["Key"]
        soort = soort_van(code)
        # 'Utrecht (PV)' zou anders de slug 'utrecht' krijgen en botsen met de
        # gemeente Utrecht zodra die erbij komt.
        slug = gebiedsslug(naam)
        if soort == "provincie":
            slug = f"provincie-{slug}"
        gevonden[code] = (slug, r.get("Title", naam).strip(), soort)
    return gevonden


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vanaf", type=int, default=2019,
                    help="eerste peiljaar (standaard 2019, het referentiejaar van de emissiedoelen)")
    ap.add_argument("--velden", action="store_true",
                    help="toon alle onderwerpen van de tabel met hun groep en stop")
    ap.add_argument("--regios", action="store_true",
                    help="toon de regio's die de tabel kent (zoekterm optioneel) en stop")
    ap.add_argument("--zoek", default="", help="filter voor --regios")
    ap.add_argument("--offline", action="store_true", help="draai op de fixture (fictieve cijfers)")
    ap.add_argument("--zelftest", action="store_true",
                    help="toets de groepsbewaking en de omrekening, en stop")
    args = ap.parse_args()

    if args.zelftest:
        return zelftest()

    if args.velden:
        props = alle_rijen(f"{BASE}/DataProperties")
        paden = groepspad(props)
        for p in props:
            if p.get("Type") == "Topic":
                print(f"{paden.get(p['Key'], ''):<46} | {p['Key']:<38} | {p.get('Title')}")
        return 0

    if args.regios:
        for r in alle_rijen(f"{BASE}/RegioS"):
            titel = (r.get("Title") or "")
            if args.zoek.lower() in titel.lower():
                print(f"{r['Key']:<10} | {titel}")
        return 0

    if args.offline:
        print("Offline: fictieve fixture, niet voor bestuurlijk gebruik.")
        rauw = json.loads(FIXTURE.read_text(encoding="utf-8"))
        # De fixture draagt de echte groepspaden, zodat de offline-run door
        # dezelfde bewaking gaat als de echte. Stond hier eerder de letterlijke
        # tekst "fixture", en dan glipt een kolomfout er offline moeiteloos
        # doorheen — wat precies is gebeurd.
        groepen = rauw.get("groepen", {})
        velden = {}
        for sleutel, key in rauw["velden"].items():
            verwacht = INDICATOREN[sleutel]["groep"]
            pad = groepen.get(key, "")
            if not past_in_groep(verwacht, pad):
                raise SystemExit(
                    f"Fixture: '{sleutel}' wijst naar {key} in groep '{pad or '(geen)'}' "
                    f"maar hoort in '{verwacht or '(geen)'}'.")
            velden[sleutel] = (key, pad)
        gebieden_per_code = {c: tuple(v) for c, v in rauw["regios"].items()}
        voorlopig = []
        rijen = rauw["rijen"]
    else:
        velden = zoek_velden(alle_rijen(f"{BASE}/DataProperties"))
        if not velden:
            raise SystemExit(f"Geen enkel CBS-veld herkend — bestaat tabel {DATASET} nog? "
                             "Draai --velden om te zien wat de tabel aanbiedt.")
        print("Gekozen velden:")
        for sleutel, (key, groep) in velden.items():
            print(f"  {sleutel:<14} {key:<38} {groep}")

        regios = alle_rijen(f"{BASE}/RegioS")
        provincies_erbij(regios)
        gebieden_per_code = zoek_regios(regios)
        if not gebieden_per_code:
            raise SystemExit("Geen enkele regio herkend. Draai --regios --zoek <naam> "
                             "om te zien hoe de tabel ze noemt.")
        print("Gekozen regio's:")
        for code, (slug, naam, soort) in gebieden_per_code.items():
            print(f"  {slug:<18} {code:<10} {naam} ({soort})")

        # Welke jaren CBS nog voorlopig noemt: dat hoort bij het cijfer en niet
        # alleen in StatLine, anders leest een voorlopig getal als definitief.
        voorlopig = sorted(jaar_van(p["Key"]) for p in alle_rijen(f"{BASE}/Perioden")
                           if (p.get("Status") or "").lower() != "definitief")
        codes = " or ".join(f"RegioS eq '{c}'" for c in gebieden_per_code)
        filt = urllib.parse.quote(f"({codes})")
        rijen = alle_rijen(f"{BASE}/TypedDataSet?$filter={filt}")

    gebieden: dict[str, dict] = {}
    punten = 0
    # Onderdrukte en onleesbare cellen worden een gat in de reeks, en een gat
    # ziet er op de pagina uit als "niet opgehaald". Tel ze dus, en zeg het
    # hardop: bij kleine gemeenten past CBS onthullingsbescherming toe, en dan
    # hoort zichtbaar te zijn hoeveel er wegvalt.
    overgeslagen: dict[str, int] = {}
    for rij in rijen:
        code = rij.get("RegioS", "")
        if code not in gebieden_per_code:
            continue
        slug, naam, soort = gebieden_per_code[code]
        jaar = jaar_van(str(rij.get("Perioden", "")))
        if not jaar.isdigit() or int(jaar) < args.vanaf:
            continue
        g = gebieden.setdefault(slug, {"naam": naam, "soort": soort, "tijdreeksen": {}})
        # De provincie bij elke gemeente, uit de officiële CBS-indeling: de
        # pagina toont gemeenten uit de eigen provincie (zie IndicatorReeks).
        if soort == "gemeente" and "provincie" not in g and not args.offline:
            from fetch_stikstof_excretie import officiele_indeling  # noqa: E402 (zelfde map)
            pv = officiele_indeling()[1].get(code)
            if pv:
                g["provincie"] = pv[1]
        for sleutel, (veld, _groep) in velden.items():
            waarde = schoon(rij.get(veld))
            if waarde is None:
                overgeslagen[sleutel] = overgeslagen.get(sleutel, 0) + 1
                continue
            # De omrekening staat hier en niet in schoon(): die moet een pure
            # zeef blijven voor de CBS-sentinels, anders wordt een onderdrukte
            # cel ineens een omgerekende nul.
            factor = INDICATOREN[sleutel].get("factor")
            if factor:
                waarde = round(waarde * factor, 1)
            g["tijdreeksen"].setdefault(sleutel, {})[jaar] = waarde
            punten += 1

    punten += bereken_dichtheid(gebieden)

    if not punten:
        raise SystemExit("Geen datapunten overgehouden — een leeg bestand wegschrijven "
                         "zou de pagina stilletjes leegmaken. Controleer --vanaf en de regiocodes.")

    if overgeslagen:
        totaal = sum(overgeslagen.values())
        print(f"Overgeslagen cellen (onderdrukt of onleesbaar): {totaal} — "
              + ", ".join(f"{s}×{n}" for s, n in sorted(overgeslagen.items())))
        print("  Die worden een gat in de reeks; de pagina toont daar een streepje.")

    # Alleen indicatoren beschrijven die er ook echt zijn: een beschreven
    # indicator zonder reeks levert een lege grafiek in de kiezer op.
    aanwezig = {s for g in gebieden.values() for s in g["tijdreeksen"]}
    indicatoren = {}
    herkomst = {}
    for sleutel, spec in INDICATOREN.items():
        if sleutel not in aanwezig:
            continue
        peildatum = {"dieren": "1 april", "hectare": "15 mei"}.get(spec["eenheid"], "peiljaar")
        veld, groep = velden[sleutel]
        let_op = ("Cijfers per gemeente gaan over bedrijven met een vestiging daar; "
                  "grond en dieren kunnen deels elders liggen. Uitstoot hier is niet "
                  "hetzelfde als depositie hier.")
        # De afronding aan de bronkant hoort bij het cijfer, niet in een
        # voetnoot elders: zonder deze zin leest een sprong van 17 naar 20
        # bedrijven als groei.
        if spec.get("afronding"):
            a = spec["afronding"]
            let_op += (f" CBS rondt dit aantal vanaf {a['vanaf']} af op {a['op']}-tallen; "
                       f"een verschil van minder dan {a['op']} tussen die jaren onderling "
                       "is daarom niet betekenisvol.")
        if voorlopig:
            let_op += (f" De cijfers over {', '.join(voorlopig)} zijn volgens CBS voorlopig "
                       "en kunnen nog wijzigen.")
        omgerekend = (f" Bron levert in are; omgerekend naar hectare (× {spec['factor']})."
                      if spec.get("factor") else "")
        ind = {
            "label": spec["label"], "eenheid": spec["eenheid"], "categorie": spec["categorie"],
            "duiding": {
                "wat": spec["wat"],
                "hoe": ("Geteld in de CBS-landbouwtelling; alle bedrijven boven de "
                        f"ondergrens doen mee. Geen steekproef, geen model. CBS-veld "
                        f"{veld}, onderwerpgroep '{groep or 'geen'}'.{omgerekend}"),
                "peildatum": peildatum,
                "bron": "cbs_landbouw",
                "eenheid": spec["eenheid"],
                "let_op": let_op,
            },
        }
        if spec.get("hoog_is_slecht") is not None:
            ind["hoog_is_slecht"] = spec["hoog_is_slecht"]
        indicatoren[sleutel] = ind
        # De herkomst reist mee het bestand in, zodat de validator offline kan
        # nagaan uit welke kolom een reeks komt. Een verkeerde kolom wordt dan
        # zichtbaar in de diff in plaats van een net getal met de verkeerde
        # betekenis — de vorm die hier twee keer is misgegaan.
        herkomst[sleutel] = {
            "cbs_veld": veld,
            "groepspad": groep,
            "verwachte_groep": spec["groep"],
            "factor": spec.get("factor", 1),
            "afronding": spec.get("afronding"),
        }

    # De dichtheidsreeksen krijgen hun eigen verantwoording. Die moet drie
    # dingen zeggen die de lezer anders zelf invult, en verkeerd invult:
    # het is onze berekening en geen CBS-cijfer, het is geen mestnorm, en de
    # noemer is de grond van de híer ingeschreven bedrijven.
    for sleutel, dierlabel in DICHTHEID.items():
        afgeleid = f"{sleutel}_per_ha"
        if afgeleid not in aanwezig:
            continue
        indicatoren[afgeleid] = {
            "label": f"{dierlabel} per hectare",
            "eenheid": "dieren per hectare",
            "categorie": "Dichtheid",
            "hoog_is_slecht": True,
            "duiding": {
                "wat": (f"Het aantal dieren in de reeks '{dierlabel}' per hectare "
                        "cultuurgrond van de landbouwbedrijven in dit gebied."),
                "hoe": ("Eigen berekening: de reeks gedeeld door de reeks "
                        f"'{INDICATOREN[NOEMER]['label']}', beide uit dezelfde "
                        "CBS-landbouwtelling en hetzelfde peiljaar. CBS publiceert "
                        "zelf geen dichtheidscijfer per gemeente. Bewust géén "
                        "grootvee-eenheden: die vragen een keuze welke diersoorten "
                        "meetellen, en die keuze scheelt voor Barneveld een factor "
                        "dertien. Soorten worden hier daarom nooit opgeteld."),
                "peildatum": "1 april",
                "bron": "cbs_landbouw",
                "eenheid": "dieren per hectare",
                "let_op": (
                    "Dit is geen mestnorm en zegt niets over hoeveel mest op deze "
                    "grond mag of terechtkomt: mest wordt afgevoerd, verwerkt en "
                    "geëxporteerd. Vergelijk het ook niet met de 1,5 of 2,6 "
                    "grootvee-eenheden per hectare uit het grondgebondenheids"
                    "dossier — die tellen alleen melkvee en gelden per bedrijf, "
                    "niet per gemeente. En de landbouwtelling deelt bedrijven in "
                    "naar hun vestigingsadres: grond die een hier ingeschreven "
                    "bedrijf elders gebruikt, telt hier mee."),
            },
        }
        herkomst[afgeleid] = {
            "afgeleid": True,
            "formule": f"{sleutel} ÷ {NOEMER}",
            "teller": sleutel,
            "noemer": NOEMER,
        }

    uit = {
        "metadata": {
            "gegenereerd_op": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "bron": ("FICTIEVE TESTDATA — niet voor bestuurlijk gebruik" if args.offline
                     else f"CBS StatLine {DATASET} — landbouw; gewassen, dieren en grondgebruik naar gemeente"),
            "toelichting": (f"Landbouwtelling vanaf {args.vanaf} voor de gemeenten van het "
                            f"dashboard, met per gemeente de eigen regio en de buurgemeenten als "
                            f"vergelijking (voor Woudenberg regio Amersfoort en regio Foodvalley), met "
                            + " en ".join(f"provincie {r.removesuffix(' (PV)')}" for r in REFERENTIES if r.endswith("(PV)"))
                            + " en Nederland als schaalreeks. De Foodvalley-gemeenten staan alleen "
                            "in deze landbouwreeks: de landbouwtelling is landelijk, terwijl "
                            "depositie, water en bodem en ontwikkelruimte per gemeente uit "
                            "provinciale en regionale bronnen komen — en Barneveld en Scherpenzeel liggen "
                            "in Gelderland."),
            "let_op": ("Een dalend aantal bedrijven betekent niet automatisch minder dieren of "
                       "minder emissie: bij beëindiging worden dieren en grond vaak overgenomen. "
                       "Kijk naar de dieraantallen naast het aantal bedrijven."),
            "indicatoren": indicatoren,
            # Per dashboardgemeente de slugs waarmee ze zich vergelijkt (regio
            # en buren); zie vergelijking_per_gemeente().
            "vergelijking": {d: [gebiedsslug(n) for n in namen if gebiedsslug(n) in gebieden]
                             for d, namen in VERGELIJKING.items()},
            "herkomst": herkomst,
            "voorlopige_jaren": voorlopig,
        },
        "gebieden": gebieden,
    }

    UITVOER.parent.mkdir(parents=True, exist_ok=True)
    UITVOER.write_text(json.dumps(uit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Geschreven: {UITVOER} ({len(gebieden)} gebieden, {len(indicatoren)} indicatoren, "
          f"{punten} datapunten)")
    print("Draai hierna: node scripts/valideer_stikstof.mjs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
