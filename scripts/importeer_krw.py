#!/usr/bin/env python3
"""
Import: KRW-toestandsbeoordeling → data/stikstof/waterbodem.json

Zet een export uit het Waterkwaliteitsportaal om naar het datacontract van de
pagina Water & bodem: per waterlichaam de oordelen per kwaliteitselement en
het eindoordeel.

    python3 scripts/importeer_krw.py --kolommen krw.csv   # wat staat erin?
    python3 scripts/importeer_krw.py krw.csv
    python3 scripts/importeer_krw.py --offline            # fixture, fictief

WAAROM DIT EEN IMPORT IS EN GEEN FETCH
    Het Waterkwaliteitsportaal biedt zijn data via een downloadmodule
    (GeoPackage en CSV), niet via een stabiele API-URL waar een script
    betrouwbaar op kan mikken. Een scraper die op een sessie-URL leunt breekt
    stil. Haal het bestand dus zelf op via
    https://www.waterkwaliteitsportaal.nl/download-data (KRW-toestand,
    CSV) en wijs dit script erop. Dezelfde afspraak als bij de P&C-stukken:
    aanleveren doet een mens, verwerken doet het script.

OPPERVLAKTEWATER EN GRONDWATER ZIJN TWEE SPOREN
    De KRW beoordeelt oppervlaktewater op een vijfdelige ecologische schaal
    (slecht … zeer goed) en grondwater op twee toestanden — chemisch en
    kwantitatief — elk met een eigen tweedeling (goed / ontoereikend). Die
    door elkaar halen levert een cijfer op dat in de richtlijn niet bestaat.
    Dit script houdt ze daarom gescheiden en splitst op INHOUD: KRW-codes van
    grondwaterlichamen beginnen met NLGW. De bestandsnaam is hooguit
    bevestiging — die is hier al eens misleidend geweest.

ONE-OUT-ALL-OUT
    De Kaderrichtlijn beoordeelt volgens one-out-all-out: het slechtst
    scorende kwaliteitselement bepaalt het eindoordeel van het hele
    waterlichaam. Staat er in de bron geen eindoordeel, dan leidt dit script
    het daaruit af — nooit als gemiddelde, want dat bestaat niet in de KRW.

Alleen de standaardbibliotheek.
"""
import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "stikstof" / "waterbodem.json"
FIXTURE = WORTEL / "scripts" / "fixtures" / "stikstof" / "krw.csv"

# Het portaal levert per beheerder drie soorten bestand. Alleen de beknopte
# toestandsoordelen bevatten wat deze pagina nodig heeft: één regel per
# waterlichaam per kwaliteitselement met een classificatie. De volledige
# variant (42 kolommen) bevat de onderliggende meetwaarden — veel dieper dan
# hier nodig — en de motiveringsbestanden bevatten alleen toelichtende tekst
# en zijn vaak leeg.
# Op losse woorden matchen en niet op één string: de OW-export heet
# "toestandsoordelen-beknopt" met streepjes, de GW-export
# "toestandsoordelen GW beknopt" met spaties. Op de letterlijke naam zoeken
# liet de GW-variant erdoorheen glippen, waarna het script terugviel op "lees
# alles" — dat ging alleen goed omdat de andere bestanden leeg waren.
BESTANDSSOORT = ("toestandsoordelen", "beknopt")


def is_beknopt(naam: str) -> bool:
    """Is dit een beknopt toestandsoordelenbestand? Pure functie, zie --zelftest."""
    plat = naam.lower().replace("-", " ").replace("_", " ")
    return all(woord in plat for woord in BESTANDSSOORT)

# Kolomnamen zoals het Waterkwaliteitsportaal ze levert, met oudere en
# generieke varianten als terugval.
KOL_ID = ("waterlichaamcode", "krw_code", "code", "identificatie", "eu_code")
KOL_NAAM = ("waterlichaamnaam", "waterlichaam_naam", "naam_waterlichaam", "naam", "gebiedsnaam")
KOL_BEHEERDER = ("waterbeheerdernaam", "beheerder", "waterbeheerder", "organisatie")
KOL_ELEMENT = ("krwkwaliteitselementomschrijving", "kwaliteitselement", "element", "maatlat")
KOL_OORDEEL = ("classificatie", "oordeel", "toestand", "klasse", "beoordeling")
# De beheerder mag de berekende klasse onderbouwd bijstellen. In de
# uitgebreide export staat de bijgestelde klasse zelf; in de beknopte staat
# alleen een ja/nee-vlag dát er een beheerdersoordeel is toegepast.
#
# Die twee zien er in een kolomlijst hetzelfde uit en dat is hier één keer
# misgegaan: 'Beheerdersoordeel' werd als klasse gelezen en overschreef elke
# classificatie met "ja" of "nee". Daarom kiest het script niet op naam maar
# op INHOUD — zie lijkt_op_klassen().
#
# Blijft de vraag of de beknopte `Classificatie` de berekende of de bijgestelde
# klasse is. Dat is met --vergelijk nagerekend tegen de uitgebreide export: van
# de 857 regels waar de twee uiteenlopen volgt de beknopte in álle 857 de
# BIJGESTELDE klasse. De vlag is dus informatief en de klasse is al bijgesteld.
KOL_OORDEEL_BEHEERDER = ("classificatiebeheerder", "beheerdersoordeel")
KOL_BEHEERDERSVLAG = ("beheerdersoordeel",)
KOL_EINDOORDEEL = ("eindoordeel", "totaaloordeel", "ekr_eindoordeel")
KOL_JAAR = ("rapportagejaar", "peiljaar", "jaar", "toestandsjaar")
KOL_GEMEENTEN = ("gemeenten", "gemeente")
# De provincie waarvoor de export is opgehaald. Dat is iets anders dan de
# waterbeheerder: een grondwaterlichaam loopt over provinciegrenzen heen, en
# de export noemt dan de trekkende beheerder — die in een Utrechtse download
# zomaar Noord-Brabant kan zijn. Zonder dit veld lijkt de tabel over de
# verkeerde regio te gaan.
KOL_PROVINCIE = ("provincienaam", "provincie")

# De vijf klassen van de ecologische toestand, van slecht naar goed. Alleen
# oordelen uit déze schaal bepalen het eindoordeel.
#
# De chemische toestand kent een eigen tweedeling (voldoet / voldoet niet) en
# wordt onder de KRW apart gerapporteerd, niet met de ecologie tot één cijfer
# samengevoegd. Dit script doet dat dus ook niet: wat buiten de schaal valt
# blijft in de tabel staan, maar telt niet mee in het eindoordeel — en het
# script meldt hoeveel dat er zijn, zodat het geen stille weglating is.
RANG = ["slecht", "ontoereikend", "matig", "goed", "zeer goed"]

# Grondwaterlichamen dragen een KRW-code die met NLGW begint; oppervlakte-
# waterlichamen niet. Splitsen op die code en niet op de bestandsnaam: naam
# en kolomkop zijn in dit script al twee keer misleidend gebleken, de code is
# de inhoud zelf.
CODE_GRONDWATER = "nlgw"

# Welk element welke toestand van een grondwaterlichaam beschrijft. Op de
# omschrijving matchen en niet op een vaste lijst, want die verschilt per
# beheerder; wat nergens op past blijft gewoon bij de elementen staan.
GW_TOESTANDEN = (("chemisch", "chemisch", "chemische"),
                 ("kwantitatief", "kwantitat", "kwantitatieve"))

# Het oordeel per stof, in beide woordenschatten die het portaal gebruikt. De
# oppervlaktewaterexport schrijft voldoet/voldoet niet, de grondwaterexport de
# tweedeling goed/ontoereikend van de KRW voor grondwater. Op één ervan mikken
# leverde nul afgeleide toestanden op terwijl er 351 stoffen per lichaam in
# stonden — vandaar dat ze hier allebei staan, en dat het script meldt welke
# waarden het werkelijk aantrof.
STOF_VOLDOET = ("voldoet", "goed", "zeer goed")
STOF_VOLDOET_NIET = ("voldoet niet", "niet voldoet", "ontoereikend", "slecht", "matig")


def stofoordeel(waarde: str) -> bool | None:
    """Voldoet deze stof aan de norm? None als het oordeel niets zegt.

    'Niet toetsbaar', 'niet van toepassing' en 'niet beoordeeld' zijn geen
    oordeel en tellen nergens in mee. Pure functie, zie --zelftest.
    """
    tekst = str(waarde or "").strip().lower()
    if not tekst:
        return None
    if any(t in tekst for t in STOF_VOLDOET_NIET):
        return False
    if tekst in STOF_VOLDOET:
        return True
    return None


def is_grondwater(code: str) -> bool:
    """Hoort deze KRW-code bij een grondwaterlichaam? Pure functie, zie --zelftest."""
    return str(code or "").strip().lower().startswith(CODE_GRONDWATER)


def kolom(kop: list[str], kandidaten, gebruikt=()) -> str | None:
    """Eerste kolom die op een kandidaat past, hoofdletter- en spatie-ongevoelig.

    `gebruikt` sluit al toegewezen kolommen uit. Dat is geen luxe: 'Waterlichaam
    naam' en 'Waterlichaamcode' lijken genoeg op elkaar dat de bevat-ronde de
    code als naam koos, en dan staan er codes in beeld waar namen horen. Wie
    eerst wordt opgezocht, wint — vandaar dat de id-kolom als eerste gaat.
    """
    genormaliseerd = {k.strip().lower().replace(" ", "_"): k
                      for k in kop if k not in gebruikt}
    # Exacte treffer gaat altijd voor een deeltreffer, ook over kandidaten heen.
    for kandidaat in kandidaten:
        if kandidaat in genormaliseerd:
            return genormaliseerd[kandidaat]
    # Tweede ronde: bevat-match, want exports plakken er soms een jaartal aan.
    for kandidaat in kandidaten:
        for genormaliseerd_naam, echt in genormaliseerd.items():
            if kandidaat in genormaliseerd_naam:
                return echt
    return None


def lijkt_op_klassen(waarden) -> bool:
    """Bevat deze kolom oordelen, of iets anders?

    Een kolom die 'Beheerdersoordeel' heet kan de bijgestelde klasse bevatten
    óf alleen ja/nee. Op de naam afgaan ging mis; op de inhoud niet: als de
    ingevulde waarden overwegend in de vijfdelige schaal zitten, is het een
    klassekolom. Zo niet, dan laat het script hem met rust en meldt dat.

    Pure functie, zie --zelftest.
    """
    gevuld = [str(w).strip().lower() for w in waarden if str(w or "").strip()]
    if not gevuld:
        return False
    raak = sum(1 for w in gevuld if w in RANG)
    return raak / len(gevuld) > 0.5


def slechtste(oordelen: list[str]) -> str | None:
    """One-out-all-out: het slechtst scorende element wint.

    Onbekende oordelen tellen niet mee — die naar 'slecht' rekenen zou een
    waterlichaam ten onrechte afkeuren, en naar 'goed' zou het ten onrechte
    goedkeuren. Pure functie, zie --zelftest.
    """
    bekend = [o for o in (x.strip().lower() for x in oordelen if x) if o in RANG]
    if not bekend:
        return None
    return min(bekend, key=RANG.index)


def zelftest() -> int:
    fouten = []
    if slechtste(["goed", "ontoereikend", "matig"]) != "ontoereikend":
        fouten.append("one-out-all-out kiest niet het slechtste element")
    if slechtste(["zeer goed", "goed"]) != "goed":
        fouten.append("de rangorde klopt niet aan de bovenkant")
    if slechtste([]) is not None or slechtste(["", None]) is not None:
        fouten.append("leeg levert geen None")
    # Een onbekende klasse mag het oordeel niet naar beneden of boven trekken.
    if slechtste(["goed", "onbekend"]) != "goed":
        fouten.append("onbekende klasse telt ten onrechte mee")
    # De chemische toestand kent een eigen tweedeling en wordt onder de KRW
    # apart gerapporteerd; die mag het ecologische eindoordeel niet bepalen.
    if slechtste(["goed", "voldoet niet"]) != "goed":
        fouten.append("een chemisch oordeel bepaalt ten onrechte de ecologische toestand")
    if slechtste(["voldoet niet"]) is not None:
        fouten.append("alleen chemische oordelen leveren geen None")
    if kolom(["Waterlichaam naam", "Oordeel 2023"], KOL_NAAM) != "Waterlichaam naam":
        fouten.append("kolomherkenning met spaties werkt niet")
    # De echte valkuil: 'Waterlichaamcode' bevat 'waterlichaam' en kaapte de
    # naamkolom, waardoor er codes in beeld kwamen waar namen horen.
    kop_echt = ["Waterlichaamcode", "Waterlichaam naam"]
    id_kol = kolom(kop_echt, KOL_ID)
    if id_kol != "Waterlichaamcode":
        fouten.append(f"id-kolom fout herkend: {id_kol}")
    if kolom(kop_echt, KOL_NAAM, [id_kol]) != "Waterlichaam naam":
        fouten.append("naamkolom wordt nog steeds door de codekolom gekaapt")
    if kolom(["Oordeel 2023"], KOL_OORDEEL) != "Oordeel 2023":
        fouten.append("kolomherkenning met jaartal werkt niet")
    if kolom(["Iets anders"], KOL_NAAM) is not None:
        fouten.append("kolomherkenning verzint een kolom")
    # De duurste fout tot nu toe: 'Beheerdersoordeel' bevat in de beknopte
    # export ja/nee en werd als klassekolom gelezen. Elke classificatie werd
    # daarmee overschreven met "ja" of "nee" en elk eindoordeel werd
    # 'onbekend'. Kiezen op inhoud vangt dat af.
    if lijkt_op_klassen(["ja", "nee", "nee", "ja", "nee"]):
        fouten.append("een ja/nee-vlag wordt nog steeds als klassekolom gelezen")
    if not lijkt_op_klassen(["goed", "matig", "ontoereikend", ""]):
        fouten.append("een echte klassekolom wordt niet herkend")
    if lijkt_op_klassen([]) or lijkt_op_klassen(["", None, "  "]):
        fouten.append("een lege kolom wordt als klassekolom gelezen")
    # Een klassekolom met een enkele afwijkende waarde blijft een klassekolom.
    if not lijkt_op_klassen(["goed", "goed", "goed", "nee"]):
        fouten.append("een enkele vreemde waarde diskwalificeert een klassekolom")
    # De echte bestandsnamen van het portaal: streepjes bij OW, spaties bij GW.
    if not is_beknopt("WKP_KRW-toestandsoordelen-beknopt_Provincie Utrecht_2025.csv"):
        fouten.append("de OW-export wordt niet als beknopt herkend")
    if not is_beknopt("WKP_KRW-toestandsoordelen GW beknopt_Provincie Utrecht_2023.csv"):
        fouten.append("de GW-export wordt niet als beknopt herkend")
    if is_beknopt("WKP_KRW-toestandbeoordeling-motivering_Provincie Utrecht_2023.csv"):
        fouten.append("een motiveringsbestand gaat door voor beknopt")
    if not is_uitgebreid("WKP_KRW-toestandsoordelen_Provincie Utrecht_2025.csv"):
        fouten.append("de uitgebreide export wordt niet herkend")
    if is_uitgebreid("WKP_KRW-toestandsoordelen-beknopt_Provincie Utrecht_2025.csv"):
        fouten.append("de beknopte export gaat door voor uitgebreid")
    if is_uitgebreid("WKP_KRW-toestandbeoordeling-motivering_Provincie Utrecht_2023.csv"):
        fouten.append("een motiveringsbestand gaat door voor uitgebreid")

    # Het oordeel per stof, in beide woordenschatten van het portaal. Op één
    # ervan mikken leverde nul afgeleide toestanden op terwijl er honderden
    # stoffen in stonden.
    if stofoordeel("voldoet") is not True or stofoordeel("goed") is not True:
        fouten.append("een stof die voldoet wordt niet als voldoend gelezen")
    if stofoordeel("voldoet niet") is not False or stofoordeel("ontoereikend") is not False:
        fouten.append("een stof die niet voldoet wordt niet als falend gelezen")
    for geen in ("niet toetsbaar", "niet van toepassing", "niet beoordeeld", "", None):
        if stofoordeel(geen) is not None:
            fouten.append(f"'{geen}' wordt ten onrechte als oordeel gelezen")
    # 'voldoet niet' bevat 'voldoet'; de volgorde van de toetsen moet dat aankunnen.
    if stofoordeel("Voldoet niet") is not False:
        fouten.append("'voldoet niet' wordt als voldoend gelezen")

    # De scheiding tussen de twee sporen. Belandt een grondwaterlichaam bij het
    # oppervlaktewater, dan krijgt het een eindoordeel op een schaal die er
    # niet voor bestaat — en dat leest als een cijfer.
    if not is_grondwater("NLGW0003") or not is_grondwater("nlgw0011"):
        fouten.append("een NLGW-code wordt niet als grondwater herkend")
    if is_grondwater("NL99_FIX_01") or is_grondwater("") or is_grondwater(None):
        fouten.append("een oppervlaktewatercode wordt als grondwater gelezen")
    # De grondwatertoestanden kennen alleen goed/ontoereikend en horen nooit
    # door one-out-all-out te gaan; 'ontoereikend' en 'goed' zitten wél in de
    # vijfdelige schaal, dus dat gebeurt alleen als de splitsing faalt.
    if slechtste(["goed", "ontoereikend"]) != "ontoereikend":
        fouten.append("de rangorde is stuk")

    for f in fouten:
        print("  FOUT:", f)
    print("Zelftest KRW:", "geslaagd" if not fouten else f"{len(fouten)} fout(en)")
    return 1 if fouten else 0


def verken_geopackage(pad: Path) -> None:
    """Wat zit er in dit GeoPackage? Alleen kijken, niets inlezen.

    Een GeoPackage is een SQLite-bestand met een vaste catalogus, dus de
    standaardbibliotheek is genoeg — geen extra afhankelijkheid voor een
    vraag die je één keer stelt. `gpkg_contents` noemt per laag het
    coördinaatstelsel en de omhullende; aan die getallen zie je meteen of het
    Rijksdriehoek is (waarden in de honderdduizenden) of graden.
    """
    import sqlite3
    with sqlite3.connect(f"file:{pad}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        try:
            lagen = db.execute(
                "SELECT table_name, data_type, srs_id, min_x, min_y, max_x, max_y "
                "FROM gpkg_contents").fetchall()
        except sqlite3.DatabaseError as exc:
            print(f"   geen leesbaar GeoPackage: {exc}")
            return
        for laag in lagen:
            aantal = db.execute(f'SELECT count(*) FROM "{laag["table_name"]}"').fetchone()[0]
            stelsel = ("Rijksdriehoek of ander geprojecteerd stelsel"
                       if laag["min_x"] is not None and abs(laag["min_x"]) > 180 else "graden")
            print(f"   laag {laag['table_name']} ({laag['data_type']}, {aantal} objecten)")
            print(f"      EPSG:{laag['srs_id']} — {stelsel}")
            if laag["min_x"] is not None:
                print(f"      omhullende: {laag['min_x']:.1f} {laag['min_y']:.1f} "
                      f"tot {laag['max_x']:.1f} {laag['max_y']:.1f}")
            kolommen = [r["name"] for r in
                        db.execute(f'PRAGMA table_info("{laag["table_name"]}")')]
            print("      kolommen: " + ", ".join(kolommen))


def verken_geojson(pad: Path) -> None:
    """Wat zit er in dit GeoJSON? Aantallen, soorten en een voorbeeldcoördinaat."""
    d = json.loads(pad.read_text(encoding="utf-8-sig"))
    kenmerken = d.get("features", [])
    soorten = sorted({(f.get("geometry") or {}).get("type", "(geen)") for f in kenmerken})
    sleutels = sorted({k for f in kenmerken[:200] for k in (f.get("properties") or {})})
    print(f"   {len(kenmerken)} objecten, geometrie: {', '.join(soorten)}")
    print("   eigenschappen: " + ", ".join(sleutels))
    eerste = next((f for f in kenmerken if f.get("geometry")), None)
    if eerste:
        c = eerste["geometry"].get("coordinates")
        while isinstance(c, list) and c and isinstance(c[0], list):
            c = c[0]
        if isinstance(c, list) and len(c) >= 2:
            stelsel = "graden" if abs(c[0]) <= 180 and abs(c[1]) <= 90 else "geprojecteerd"
            print(f"   eerste coördinaat: {c[0]}, {c[1]} — {stelsel}")


def verken_geometrie(paden: list[Path]) -> int:
    """Kijken wat een geometriedownload bevat, vóórdat er iets mee gebeurt.

    Dezelfde afspraak als --kolommen: elke aanname over een extern formaat is
    in dit project een keer fout geweest, dus eerst laten zien wat er staat.
    """
    if not paden:
        raise SystemExit("Geef de map met de geometriedownload mee.")
    for pad in paden:
        print(f"== {pad.name}")
        achtervoegsel = pad.suffix.lower()
        if achtervoegsel == ".gpkg":
            verken_geopackage(pad)
        elif achtervoegsel in (".geojson", ".json"):
            verken_geojson(pad)
        elif achtervoegsel == ".shp":
            zijkanten = sorted(q.suffix for q in pad.parent.glob(pad.stem + ".*"))
            print(f"   shapefile, bijbehorende bestanden: {', '.join(zijkanten)}")
            print("   Shapefile lezen kost een eigen parser; is er ook een GeoPackage of "
                  "GeoJSON in de download, gebruik die dan.")
        else:
            print(f"   {achtervoegsel or 'geen achtervoegsel'} — niet herkend als geometrie")
    return 0


def is_uitgebreid(naam: str) -> bool:
    """Is dit de uitgebreide toestandsoordelenexport? Pure functie, zie --zelftest.

    Dezelfde noemer als de beknopte, maar zonder het woord "beknopt" — en
    nadrukkelijk niet de motiverings- of trendanalysebestanden, die een andere
    kop hebben.
    """
    plat = naam.lower().replace("-", " ").replace("_", " ")
    return "toestandsoordelen" in plat and "beknopt" not in plat


def lees_csv(pad: Path, scheiding=None) -> list[dict]:
    tekst = pad.read_text(encoding="utf-8-sig")
    regels = tekst.splitlines()
    eerste = regels[0] if regels else ""
    teken = scheiding or (";" if eerste.count(";") > eerste.count(",") else ",")
    return list(csv.DictReader(regels, delimiter=teken))


def vergelijk_klassen(paden: list[Path], scheiding=None) -> int:
    """Verwerkt de beknopte `Classificatie` het beheerdersoordeel al, of niet?

    Die vraag staat als aanname in dit script — en bij 93 van de 94 Utrechtse
    waterlichamen is een beheerdersoordeel toegepast, dus als het antwoord nee
    is toont de pagina daar de berekende klasse waar de bijgestelde hoort.
    De uitgebreide export draagt de bijgestelde klasse wél als kolom; deze
    toets legt de twee naast elkaar op (waterlichaam, kwaliteitselement) en
    telt hoe vaak ze samenvallen. Geen aanname meer, een uitkomst.
    """
    beknopt = [q for q in paden if is_beknopt(q.name)]
    uitgebreid = [q for q in paden if is_uitgebreid(q.name)]
    if not beknopt or not uitgebreid:
        raise SystemExit(
            "Voor deze toets zijn beide varianten nodig in dezelfde map:\n"
            f"  beknopt gevonden: {len(beknopt)}\n"
            f"  uitgebreid gevonden: {len(uitgebreid)}\n"
            "Download op het Waterkwaliteitsportaal ook de variant zónder "
            "'beknopt' in de naam."
        )

    def sleutels(rijen, kop):
        k_id = kolom(kop, KOL_ID)
        gebruikt = [k_id]
        k_el = kolom(kop, KOL_ELEMENT, gebruikt)
        gebruikt.append(k_el)
        return k_id, k_el

    kort: dict[tuple, str] = {}
    for pad in beknopt:
        rijen = lees_csv(pad, scheiding)
        if not rijen:
            continue
        kop = list(rijen[0].keys())
        k_id, k_el = sleutels(rijen, kop)
        k_kl = kolom(kop, KOL_OORDEEL, [k_id, k_el])
        for rij in rijen:
            kort[((rij.get(k_id) or "").strip(), (rij.get(k_el) or "").strip())] = \
                (rij.get(k_kl) or "").strip().lower()
    print(f"Beknopt: {len(kort)} regels over {len({k[0] for k in kort})} waterlichamen.")

    gelijk_aan_berekend = gelijk_aan_bijgesteld = beide = 0
    verschillend: list[tuple] = []
    gezien = 0
    for pad in uitgebreid:
        rijen = lees_csv(pad, scheiding)
        if not rijen:
            continue
        kop = list(rijen[0].keys())
        k_id, k_el = sleutels(rijen, kop)
        # De bijgestelde klasse: een kolom die zowel over classificatie als
        # over de beheerder gaat. Op inhoud toetsen kan hier niet, want beide
        # kolommen dragen klassen — dus wél op naam, maar dan expliciet.
        k_bij = next((k for k in kop if "classificatie" in k.lower() and "beheerder" in k.lower()), None)
        k_ber = kolom(kop, KOL_OORDEEL, [k_id, k_el] + ([k_bij] if k_bij else []))
        print(f"{pad.name}: berekend={k_ber} bijgesteld={k_bij or '(niet gevonden)'}")
        if not k_bij:
            print("  Geen kolom met de bijgestelde klasse; deze toets kan niet.")
            continue
        for rij in rijen:
            sleutel = ((rij.get(k_id) or "").strip(), (rij.get(k_el) or "").strip())
            if sleutel not in kort:
                continue
            gezien += 1
            berekend = (rij.get(k_ber) or "").strip().lower()
            bijgesteld = (rij.get(k_bij) or "").strip().lower()
            if not bijgesteld:
                continue
            if kort[sleutel] == bijgesteld:
                gelijk_aan_bijgesteld += 1
            if kort[sleutel] == berekend:
                gelijk_aan_berekend += 1
            if berekend == bijgesteld:
                beide += 1
            elif kort[sleutel] != bijgesteld and len(verschillend) < 5:
                verschillend.append((sleutel, kort[sleutel], berekend, bijgesteld))

    print(f"\n{gezien} regels uit de uitgebreide export vielen samen met de beknopte.")
    print(f"  beknopt == bijgestelde klasse : {gelijk_aan_bijgesteld}")
    print(f"  beknopt == berekende klasse   : {gelijk_aan_berekend}")
    print(f"  berekend == bijgesteld        : {beide}  (daar zegt de toets niets)")
    if verschillend:
        print("\nVoorbeelden waar de beknopte klasse níet de bijgestelde is:")
        for (code, element), k, ber, bij in verschillend:
            print(f"  {code} · {element}: beknopt '{k}', berekend '{ber}', bijgesteld '{bij}'")
    beslissend = gelijk_aan_bijgesteld + gelijk_aan_berekend - 2 * beide
    if beslissend <= 0:
        print("\nUITKOMST: berekend en bijgesteld lopen nergens uiteen waar we konden "
              "kijken — de vraag blijft onbeslist, maar het maakt dan ook niet uit.")
    elif gelijk_aan_bijgesteld > gelijk_aan_berekend:
        print("\nUITKOMST: de beknopte Classificatie is de BIJGESTELDE klasse. De pagina "
              "toont dus wat de beheerder heeft vastgesteld; de aanname klopte.")
    else:
        print("\nUITKOMST: de beknopte Classificatie is de BEREKENDE klasse, niet de "
              "bijgestelde.\nDe pagina toont dan bij elk waterlichaam met een "
              "beheerdersoordeel het verkeerde cijfer.\nDit script moet de uitgebreide "
              "export gaan gebruiken voor de klasse.")
    return 0


def verzamel(argumenten, offline: bool, alles: bool = False, soorten=()) -> list[Path]:
    """De bestanden om in te lezen: losse CSV's, of alle CSV's in een map.

    Het portaal levert per beheergebied een eigen export, dus in de praktijk
    wijs je gewoon de downloadmap aan.
    """
    if not argumenten:
        if offline:
            return [FIXTURE]
        raise SystemExit(
            "Geef een CSV of een map mee, of gebruik --offline.\n\n"
            "Dit script verwacht een export die je zelf ophaalt — het "
            "Waterkwaliteitsportaal biedt geen API waar een script op kan mikken:\n"
            "  1. Ga naar https://www.waterkwaliteitsportaal.nl/download-data\n"
            "  2. Kies KRW-toestandsoordelen OW en download als CSV\n"
            "  3. python3 scripts/importeer_krw.py --kolommen <map of bestand>\n"
            "  4. python3 scripts/importeer_krw.py <map of bestand>\n\n"
            "Even zonder download kijken hoe de pagina eruitziet: --offline."
        )
    paden: list[Path] = []
    for argument in argumenten:
        pad = Path(argument).expanduser()
        if not pad.exists():
            raise SystemExit(f"Niet gevonden: {pad}")
        if pad.is_dir():
            if soorten:
                gevonden = sorted(q for q in pad.rglob("*")
                                  if q.is_file() and q.suffix.lower() in soorten)
                if not gevonden:
                    raise SystemExit(
                        f"Geen bestanden met {', '.join(soorten)} in {pad}.\n"
                        "Wel aanwezig: "
                        + ", ".join(sorted({q.suffix.lower() or "(geen)"
                                            for q in pad.rglob("*") if q.is_file()}))
                    )
                paden.extend(gevonden)
                continue
            alle_csv = sorted(p for p in pad.rglob("*")
                              if p.is_file() and p.suffix.lower() == ".csv")
            # Uit een downloadmap alleen de beknopte toestandsoordelen: de
            # andere soorten hebben andere kolommen, en die door elkaar
            # inlezen levert precies de stille weglating waar --kolommen voor
            # waarschuwt.
            beknopt = [p for p in alle_csv if is_beknopt(p.name)]
            gevonden = beknopt if (beknopt and not alles) else alle_csv
            if beknopt and not alles and len(beknopt) < len(alle_csv):
                print(f"  {len(beknopt)} van {len(alle_csv)} bestanden gebruikt "
                      f"({' '.join(BESTANDSSOORT)}); de rest bevat meetwaarden of "
                      "motiveringen. Alles inlezen: --alle")
            if not gevonden:
                # Een map zonder CSV's is bijna altijd een nog niet uitgepakt
                # zip-bestand; dat is nuttiger om te zeggen dan "geen rijen".
                anders = sorted({p.suffix.lower() for p in pad.rglob("*") if p.is_file()})
                raise SystemExit(
                    f"Geen CSV-bestanden in {pad}.\n"
                    + (f"Wel gevonden: {', '.join(anders)}. Uitpakken?" if anders
                       else "De map is leeg.")
                )
            paden.extend(gevonden)
        else:
            paden.append(pad)
    return paden


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bestanden", nargs="*",
                    help="CSV's uit het Waterkwaliteitsportaal, of de map waar ze in staan")
    ap.add_argument("--kolommen", action="store_true", help="toon de kolomkoppen en stop")
    ap.add_argument("--vergelijk", action="store_true",
                    help="toets of de beknopte classificatie het beheerdersoordeel al verwerkt")
    ap.add_argument("--geometrie", action="store_true",
                    help="kijk wat een geometriedownload bevat (lagen, stelsel, kolommen) en stop")
    ap.add_argument("--alle", action="store_true",
                    help="lees alle CSV's in de map, niet alleen de beknopte toestandsoordelen")
    ap.add_argument("--zelftest", action="store_true", help="toets de rekenregels en stop")
    ap.add_argument("--offline", action="store_true", help="draai op de fixture (fictieve cijfers)")
    ap.add_argument("--scheiding", default=None, help="veldscheidingsteken (standaard: zelf bepalen)")
    args = ap.parse_args()

    if args.zelftest:
        return zelftest()

    if args.vergelijk:
        return vergelijk_klassen(verzamel(args.bestanden, False, True), args.scheiding)

    if args.geometrie:
        return verken_geometrie(verzamel(args.bestanden, False, True,
                                         (".gpkg", ".geojson", ".json", ".shp")))

    paden = verzamel(args.bestanden, args.offline, args.alle)
    if args.offline:
        print("Offline: fictieve fixture, niet voor bestuurlijk gebruik.")

    # Meerdere exports samenvoegen: het portaal levert per beheergebied een
    # eigen bestand, en een waterlichaam kan in meer dan één export staan.
    # Groeperen gebeurt verderop op waterlichaamcode, dus dubbelingen lossen
    # zichzelf op — als de kolommen tenminste hetzelfde heten.
    rijen: list[dict] = []
    koppen: dict[str, list[str]] = {}
    for pad in paden:
        tekst = pad.read_text(encoding="utf-8-sig")
        eerste = tekst.splitlines()[0] if tekst.splitlines() else ""
        scheiding = args.scheiding or (";" if eerste.count(";") > eerste.count(",") else ",")
        deel = list(csv.DictReader(tekst.splitlines(), delimiter=scheiding))
        koppen[pad.name] = list(deel[0].keys()) if deel else []
        rijen.extend(deel)
        if not args.kolommen:
            print(f"  {pad.name}: {len(deel)} rijen")

    if args.kolommen:
        for naam, kop in koppen.items():
            if not kop:
                # Het portaal levert bestanden die er zijn maar niets bevatten;
                # "0 kolommen" leest als een leesfout terwijl er niets te lezen ís.
                print(f"== {naam}: leeg — geen kopregel, dit bestand bevat niets")
                continue
            print(f"== {naam} ({len(kop)} kolommen)")
            for k in kop:
                print(f"   {k}")
        # Lopen de kolommen tussen exports uiteen, dan gaat samenvoegen mis
        # op een manier die je pas ziet als er reeksen ontbreken.
        beknopte = {tuple(k) for naam, k in koppen.items() if k and is_beknopt(naam)}
        if beknopte and len(beknopte) > 1:
            print("\nLet op: de beknopte exports hebben niet dezelfde kolommen. "
                  "Samenvoegen kan dan stukken data laten vallen.")
        uniek = {tuple(k) for k in koppen.values() if k}
        if len(uniek) > 1:
            print("\nLet op: de bestanden hebben niet dezelfde kolommen. "
                  "Samenvoegen kan dan stukken data laten vallen.")
        return 0

    if not rijen:
        raise SystemExit("Geen rijen in de opgegeven bestanden.")
    kop = list(rijen[0].keys())

    # Volgorde telt: elke gevonden kolom is voor de volgende uitgesloten,
    # anders kaapt een deeltreffer een kolom die al een rol heeft.
    gebruikt: list[str] = []

    def pak(kandidaten):
        gevonden = kolom(kop, kandidaten, gebruikt)
        if gevonden:
            gebruikt.append(gevonden)
        return gevonden

    k_id = pak(KOL_ID)
    k_naam = pak(KOL_NAAM)
    k_element = pak(KOL_ELEMENT)
    k_oordeel = pak(KOL_OORDEEL)
    ontbreekt = [n for n, v in (("id", k_id), ("naam", k_naam),
                                ("element", k_element), ("oordeel", k_oordeel)) if not v]
    if ontbreekt:
        raise SystemExit(
            f"Deze kolommen zijn niet herkend: {', '.join(ontbreekt)}.\n"
            f"Aanwezig: {', '.join(kop)}\n"
            "Draai --kolommen en pas de KOL_*-lijsten bovenin dit script aan."
        )
    k_beheerder = pak(KOL_BEHEERDER)
    # Kolom die de bijgestelde klasse zou kunnen bevatten — maar alleen als de
    # inhoud daar ook naar is. 'Beheerdersoordeel' bevat in de beknopte export
    # ja/nee, en die als klasse lezen overschrijft elke classificatie.
    k_bo = kolom(kop, KOL_OORDEEL_BEHEERDER, gebruikt)
    if k_bo and not lijkt_op_klassen(r.get(k_bo) for r in rijen[:500]):
        voorbeelden = sorted({str(r.get(k_bo) or "").strip().lower()
                              for r in rijen[:500] if str(r.get(k_bo) or "").strip()})[:4]
        print(f"  '{k_bo}' bevat geen oordelen maar {', '.join(voorbeelden) or '(niets)'} — "
              "gelezen als vlag, niet als klasse.")
        k_bo = None
    if k_bo:
        gebruikt.append(k_bo)
    k_vlag = pak(KOL_BEHEERDERSVLAG)
    k_eind = pak(KOL_EINDOORDEEL)
    k_jaar = pak(KOL_JAAR)
    k_prov = pak(KOL_PROVINCIE)
    k_gem = pak(KOL_GEMEENTEN)
    print(f"Kolommen: id={k_id} naam={k_naam} element={k_element} oordeel={k_oordeel} "
          f"bijgestelde klasse={k_bo or '(geen)'} beheerdersvlag={k_vlag or '(geen)'} "
          f"eindoordeel={k_eind or '(afleiden)'} jaar={k_jaar or '(onbekend)'}")

    per_lichaam: dict[str, dict] = {}
    buiten_schaal: dict[str, int] = {}
    overruled: set[str] = set()
    met_vlag: set[str] = set()
    for rij in rijen:
        code = (rij.get(k_id) or "").strip()
        if not code:
            continue
        w = per_lichaam.setdefault(code, {
            "id": code, "naam": (rij.get(k_naam) or code).strip(),
            "beheerder": (rij.get(k_beheerder) or "onbekend").strip() if k_beheerder else "onbekend",
            "gemeenten": [], "elementen": {}, "eindoordeel": None, "peiljaar": None,
            # ProvincieNaam is bij grondwater een lijst met pijpen ertussen: een
            # grondwaterlichaam ligt onder meer dan één provincie. Als één string
            # laten staan levert een onleesbare regel op — en het is bruikbare
            # informatie over hoe ver het pakket reikt.
            "provincies": [d.strip() for d in (rij.get(k_prov) or "").split("|") if d.strip()]
                          if k_prov else [],
        })
        element = (rij.get(k_element) or "").strip()
        oordeel = (rij.get(k_oordeel) or "").strip().lower()
        # Alleen een échte klassekolom mag de classificatie vervangen; de
        # ja/nee-vlag zegt hooguit dát er een beheerdersoordeel is toegepast.
        if k_bo and (rij.get(k_bo) or "").strip():
            oordeel = rij[k_bo].strip().lower()
            overruled.add(code)
        if k_vlag and (rij.get(k_vlag) or "").strip().lower() in ("ja", "j", "true", "1"):
            met_vlag.add(code)
        if element and oordeel:
            w["elementen"][element] = oordeel
            if oordeel not in RANG:
                buiten_schaal[oordeel] = buiten_schaal.get(oordeel, 0) + 1
        if k_eind and (rij.get(k_eind) or "").strip():
            w["eindoordeel"] = rij[k_eind].strip().lower()
        if k_jaar and (rij.get(k_jaar) or "").strip().isdigit():
            w["peiljaar"] = int(rij[k_jaar].strip())
        if k_gem and (rij.get(k_gem) or "").strip():
            for g in rij[k_gem].split(","):
                naam = g.strip().lower().replace(" ", "-")
                if naam and naam not in w["gemeenten"]:
                    w["gemeenten"].append(naam)

    # Twee sporen, gescheiden op de code. Alles vóór dit punt is hetzelfde
    # inleeswerk; vanaf hier krijgt grondwater zijn eigen behandeling, want de
    # vijfdelige schaal geldt daar niet.
    grondwater = {c: w for c, w in per_lichaam.items() if is_grondwater(c)}
    for code in grondwater:
        del per_lichaam[code]

    afgeleid = 0
    for w in per_lichaam.values():
        if not w["eindoordeel"]:
            w["eindoordeel"] = slechtste(list(w["elementen"].values())) or "onbekend"
            afgeleid += 1
        if w["peiljaar"] is None:
            w["peiljaar"] = datetime.now(timezone.utc).year

    chemie_afgeleid = 0
    for w in grondwater.values():
        # Chemisch en kwantitatief naast elkaar, nooit tot één cijfer
        # samengevoegd: de richtlijn rapporteert ze apart en een gemiddelde of
        # een slechtste-van-twee bestaat hier niet.
        for sleutel, term, _ in GW_TOESTANDEN:
            w[sleutel] = next((oordeel for element, oordeel in w["elementen"].items()
                               if term in element.lower()), None)
        w["elementen"] = {e: o for e, o in w["elementen"].items()
                          if not any(term in e.lower() for _, term, _ in GW_TOESTANDEN)}
        # De beknopte export noemt de toestanden niet met zoveel woorden: er
        # staat één regel per stof. De chemische toestand is dan wél af te
        # leiden, want de richtlijn definieert hem zo — goed als geen enkele
        # norm wordt overschreden. Dat is dezelfde one-out-all-out-regel als
        # bij het oppervlaktewater, alleen over stoffen in plaats van over
        # kwaliteitselementen. De kwantitatieve toestand gaat over de
        # waterbalans en staat hier niet in; die blijft leeg in plaats van dat
        # er iets voor wordt verzonnen.
        if not w["chemisch"] and w["elementen"]:
            oordelen = [stofoordeel(o) for o in w["elementen"].values()]
            if any(o is False for o in oordelen):
                w["chemisch"], w["chemisch_afgeleid"] = "ontoereikend", True
                chemie_afgeleid += 1
            elif any(o is True for o in oordelen):
                w["chemisch"], w["chemisch_afgeleid"] = "goed", True
                chemie_afgeleid += 1
        # Een eindoordeel uit de bron is voor grondwater een oppervlaktewater-
        # begrip; laten staan zou suggereren dat de twee schalen samenvallen.
        w.pop("eindoordeel", None)
        if w["peiljaar"] is None:
            w["peiljaar"] = datetime.now(timezone.utc).year

    if not per_lichaam and not grondwater:
        raise SystemExit("Geen waterlichamen overgehouden — een leeg bestand wegschrijven "
                         "zou de pagina stilletjes leegmaken.")

    uit = {
        "metadata": {
            "gegenereerd_op": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "bron": ("FICTIEVE TESTDATA — niet voor bestuurlijk gebruik" if args.offline
                     else f"Waterkwaliteitsportaal (Informatiehuis Water) — {pad.name}"),
            "toelichting": ("KRW-toestand per waterlichaam, per kwaliteitselement en als "
                            "eindoordeel; grondwater apart, met de chemische en de "
                            "kwantitatieve toestand naast elkaar."),
            "let_op": ("De KRW beoordeelt oppervlaktewater volgens one-out-all-out: het "
                       "slechtst scorende kwaliteitselement bepaalt het eindoordeel van het "
                       "hele waterlichaam. Vier keer goed en één keer ontoereikend is dus "
                       "ontoereikend, geen gemiddelde. Grondwater volgt een eigen spoor met "
                       "twee toestanden — chemisch en kwantitatief — die apart worden "
                       "gerapporteerd en nooit tot één cijfer worden samengevoegd."),
            # Reeksen komen hier later bij (grondwater, bodemdaling); de pagina
            # toont het grafiekblok pas als deze lijst gevuld is.
            "indicatoren": {},
        },
        "gebieden": {},
        "waterlichamen": sorted(per_lichaam.values(), key=lambda w: w["naam"]),
        "grondwaterlichamen": sorted(grondwater.values(), key=lambda w: w["naam"]),
    }
    # Draai je alleen de oppervlaktewaterexport, dan mag dat de grondwater-
    # sectie van een eerdere import niet wissen — en andersom net zo.
    for sleutel, gevonden in (("waterlichamen", per_lichaam), ("grondwaterlichamen", grondwater)):
        if not gevonden and UITVOER.exists():
            try:
                eerder = json.loads(UITVOER.read_text(encoding="utf-8")).get(sleutel) or []
            except json.JSONDecodeError:
                eerder = []
            if eerder:
                uit[sleutel] = eerder
                print(f"Deze export bevat geen {sleutel}; de vorige import blijft staan "
                      f"({len(eerder)} stuks).")

    # Gemeenten staan niet in de export en worden met de hand aangevuld; die
    # mogen door een volgende import niet gewist worden.
    if UITVOER.exists():
        try:
            oud_bestand = json.loads(UITVOER.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            oud_bestand = {}
        eerder = {w.get("id"): w.get("gemeenten") or []
                  for sleutel in ("waterlichamen", "grondwaterlichamen")
                  for w in oud_bestand.get(sleutel, [])}
        bewaard = 0
        for sleutel in ("waterlichamen", "grondwaterlichamen"):
            for w in uit[sleutel]:
                if not w["gemeenten"] and eerder.get(w["id"]):
                    w["gemeenten"] = eerder[w["id"]]
                    bewaard += 1
        if bewaard:
            print(f"Handmatig ingevulde gemeenten behouden bij {bewaard} waterlicha(a)m(en).")

    UITVOER.parent.mkdir(parents=True, exist_ok=True)
    UITVOER.write_text(json.dumps(uit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Tellen wat er in het bestand staat en niet wat deze export leverde: bij
    # een GW-only import bleef het oppervlaktewater staan, maar de regel meldde
    # er nul en dat las als "weg".
    print(f"Geschreven: {UITVOER} ({len(uit['waterlichamen'])} oppervlaktewaterlichamen"
          + (f", {afgeleid} eindoordeel afgeleid" if afgeleid else "")
          + f"; {len(uit['grondwaterlichamen'])} grondwaterlichamen)")
    if grondwater:
        # De twee toestanden apart tellen: staat er één op nul, dan zat die
        # kolom er niet in en is de tabel op de pagina half leeg.
        for sleutel, _, label in GW_TOESTANDEN:
            gevuld = sum(1 for w in grondwater.values() if w.get(sleutel))
            print(f"  {label} toestand gevuld bij {gevuld} van de {len(grondwater)}")
        if chemie_afgeleid:
            print(f"  Chemische toestand afgeleid uit de stoffen bij {chemie_afgeleid} "
                  "grondwaterlicha(a)m(en): goed als geen enkele norm wordt overschreden, "
                  "zoals de richtlijn hem definieert.")
        rest = {e for w in grondwater.values() for e in w["elementen"]}
        if rest:
            print(f"  {len(rest)} stoffen per grondwaterlichaam; die vullen de chemische "
                  "toestand en krijgen op de pagina geen eigen kolom.")
            # Welke woorden staan er werkelijk in? Eén keer mikken op de
            # verkeerde woordenschat leverde nul afgeleide toestanden op
            # zonder dat er iets fout leek te gaan.
            woorden: dict[str, int] = {}
            for w in grondwater.values():
                for o in w["elementen"].values():
                    woorden[o] = woorden.get(o, 0) + 1
            print("  Oordelen per stof: " + ", ".join(
                f"{k} {v}x" + ("" if stofoordeel(k) is not None else " (telt niet mee)")
                for k, v in sorted(woorden.items(), key=lambda kv: -kv[1])[:6]))
        streken = {d for w in grondwater.values() for d in w.get("provincies", [])}
        beheerders = {w["beheerder"] for w in grondwater.values()}
        if streken and beheerders - streken:
            print(f"  Deze lichamen liggen onder {len(streken)} provincie(s): "
                  + ", ".join(sorted(streken)))
            print(f"  De trekkende beheerder is soms een andere ({', '.join(sorted(beheerders))}) "
                  "— grondwaterlichamen lopen over provinciegrenzen heen, dus de pagina "
                  "groepeert niet op beheerder.")
    # De verdeling van de eindoordelen. Staat alles op 'onbekend', dan is er
    # iets mis met de oordeelkolom — dat wil je zien vóórdat de pagina open
    # gaat, niet erna.
    verdeling: dict[str, int] = {}
    for w in per_lichaam.values():
        verdeling[w["eindoordeel"]] = verdeling.get(w["eindoordeel"], 0) + 1
    print("Eindoordelen: " + ", ".join(f"{k} {v}x" for k, v in
                                       sorted(verdeling.items(), key=lambda kv: -kv[1])))
    if verdeling.get("onbekend", 0) > len(per_lichaam) / 2:
        print("  Let op: meer dan de helft is 'onbekend'. Controleer met --kolommen "
              "welke kolom de classificatie bevat.")
    if overruled:
        print(f"Bijgestelde klasse van de beheerder overgenomen bij {len(overruled)} "
              "waterlicha(a)m(en) — een onderbouwde keuze, geen rekenresultaat.")
    if met_vlag:
        print(f"Beheerdersoordeel toegepast bij {len(met_vlag)} waterlicha(a)m(en) volgens "
              "de vlag in de bron.")
        print("  De classificatie hierboven ís de bijgestelde klasse — nagerekend met "
              "--vergelijk\n  tegen de uitgebreide export: van de 857 regels waar de "
              "berekende en de\n  bijgestelde klasse uiteenlopen volgt de beknopte in "
              "álle 857 de bijgestelde.")
    if buiten_schaal:
        # Bijvoorbeeld de chemische toestand (voldoet / voldoet niet): die
        # kent een eigen tweedeling en wordt onder de KRW apart
        # gerapporteerd. Ze staan wel in de tabel, maar bepalen het
        # ecologische eindoordeel niet.
        print("Oordelen buiten de vijfdelige ecologische schaal (wel getoond, niet "
              "meegewogen in het eindoordeel):")
        for waarde, aantal in sorted(buiten_schaal.items(), key=lambda kv: -kv[1]):
            print(f"  {waarde}: {aantal}x")
    if not any(w["gemeenten"] for w in list(per_lichaam.values()) + list(grondwater.values())):
        print("Let op: geen gemeenten in de bron; vul 'gemeenten' met de hand aan, "
              "anders werkt het filter op de pagina niet.")
    print("Draai hierna: node scripts/valideer_stikstof.mjs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
