#!/usr/bin/env python3
"""
ETL: vier domeinen uit open data → data/sociaal/

Onderwijs, Vrije tijd, Wonen en Buitenruimte kregen een domein omdat ze in de
begroting groot zijn. Hun pagina begint met het
geld (Iv3, lib/domeinkosten.ts); dit script levert wat er in het domein
gebeurt, per gemeente naast de provincie en Nederland. Hetzelfde contract als
fetch_sociaal.py (schema sociaal-cijfers/1): per gebied een reeks per
indicator, per indicator een duiding, en een lege CBS-cel blijft null.

    python3 scripts/fetch_domeinen.py             alles ophalen en schrijven
    python3 scripts/fetch_domeinen.py --toon      ophalen, niets schrijven
    python3 scripts/fetch_domeinen.py --alleen wonen,onderwijs
    python3 scripts/fetch_domeinen.py --zelftest  de rekenregels, zonder netwerk

WAT ER UITKOMT
  data/sociaal/wonen.json         CBS 81955NED (voorraad en nieuwbouw per jaar),
                                  86286NED (eigendom: koop, corporatie),
                                  85036NED (gemiddelde WOZ-waarde)
  data/sociaal/onderwijs.json     CBS 85701NED (leerlingen en studenten naar
                                  woongemeente), 80305ned (afstand tot school);
                                  DUO: mbo-studenten naar woongemeente en
                                  plaats van de instelling (spreiding.mbo)
  data/sociaal/vrijetijd.json     CBS 80305ned (afstand tot zwembad,
                                  bibliotheek, podium); sporten en bewegen uit
                                  data/sociaal/gezondheid.json (GGD 2024)
  data/sociaal/buitenruimte.json  CBS 85005NED (zonnepanelen op woningen),
                                  restafval en scheiding uit
                                  data/sociaal/afval.json
  data/gemeenten/<slug>/basisscholen.json
                                  DUO: per basisschool in de gemeente de
                                  leerlingen sinds 2015 en de prognose tot 2040;
                                  alleen dashboardgemeenten
                                  (--alleen basisscholen)

WAT ER NIET IN ZIT
  Verkeersongevallen (BRON, Rijkswaterstaat) staan hier niet, ook niet geschat.
  Waar vo-leerlingen naar school gaan, publiceert DUO alleen tot 2015; waar
  hbo- en wo-studenten studeren, publiceert DUO niet naar woongemeente. Het
  aantal staat er wel (CBS 85701NED), de plaats niet.
  Afstand tot station, snelweg en sportterrein zijn weggelaten: de gemeente
  stuurt er niet op, of de CBS-reeks stopt (sportterrein, 2017).
  De rioolheffing per huishouden staat in de Atlas van de lokale lasten van
  COELO. Dat is geen open data; daarom staat zij hier niet.

WAAROM IN data/sociaal/
  Zelfde vorm, zelfde vergelijkingsgemeenten, zelfde bronregister; ook afval
  staat er al, terwijl dat bij het fysiek domein hoort. Een eigen map zou een
  tweede register en een tweede route opleveren voor hetzelfde soort bestand.

Alleen de standaardbibliotheek.
"""
import argparse
import csv
import io
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_jeugd_cbs import naar_tekst  # noqa: E402
from fetch_sociaal import (  # noqa: E402
    NL, ODATA, UIT, WORTEL, basis_uit, deel, duiding, gebied, haal_regios, metadata,
    opgeschoond, perioden_meta, perioden_van, vergelijkingsgebieden, veld, zet_reeks,
)


# ── Rekenregels (getoetst in zelftest) ───────────────────────────────────────

def per_duizend(a, b):
    """a per 1.000 b, op één decimaal."""
    return deel(a, b, 1000.0, 1)


def per_jaar_van(reeks, f):
    """Een afgeleide reeks: per periode f(periode); None blijft None."""
    return {p: f(p) for p in sorted(reeks)}


def duo_aantal(w):
    """Een DUO-cel: -1 betekent 1 tot 4 (afgeschermd), leeg is 0. Een
    afgeschermde cel telt niet mee; hoeveel er zo wegvallen, telt apart."""
    try:
        n = int(w)
    except (TypeError, ValueError):
        return 0, False
    return (0, True) if n < 0 else (n, False)


def spreiding(rijen, jaren, drempel=10):
    """Rijen (woongemeente, plaats, instelling, {jaar: cel}) → per woongemeente
    het totaal per jaar en de plaatsen waar ze studeren. Een plaats met in het
    laatste jaar minder dan `drempel` studenten gaat op in 'Elders'."""
    per = {}
    for wg, plaats, inst, cellen in rijen:
        g = per.setdefault(wg, {"totaal": {j: 0 for j in jaren}, "afgeschermd": {j: 0 for j in jaren}, "plaatsen": {}})
        pl = g["plaatsen"].setdefault(plaats, {"instellingen": set(), "reeks": {j: 0 for j in jaren}})
        for j in jaren:
            n, weg = duo_aantal(cellen.get(j))
            g["totaal"][j] += n
            g["afgeschermd"][j] += weg
            pl["reeks"][j] += n
            if n:
                pl["instellingen"].add(inst)
    laatste = jaren[-1]
    uit = {}
    for wg, g in per.items():
        groot, elders = [], {j: 0 for j in jaren}
        for plaats, pl in g["plaatsen"].items():
            if pl["reeks"][laatste] >= drempel:
                groot.append({"plaats": plaats, "instellingen": sorted(pl["instellingen"]), "reeks": pl["reeks"]})
            else:
                for j in jaren:
                    elders[j] += pl["reeks"][j]
        groot.sort(key=lambda b: (-b["reeks"][laatste], b["plaats"]))
        if any(elders.values()):
            groot.append({"plaats": "Elders", "instellingen": [], "reeks": elders})
        uit[wg] = {"totaal": g["totaal"], "afgeschermd": g["afgeschermd"], "bestemmingen": groot}
    return uit


def plaatsnaam(t):
    """ROTTERDAM → Rotterdam, 'S-HERTOGENBOSCH → 's-Hertogenbosch, DEN HAAG → Den Haag."""
    delen = []
    for w in t.strip().lower().split(" "):
        delen.append("-".join(x if x.startswith("'") else x[:1].upper() + x[1:] for x in w.split("-")))
    return " ".join(delen)


def scholen_per_gemeente(vestigingen, leerlingen, prognoses, nummers, vanaf=2015):
    """Basisscholen per gemeente, met leerlingen per jaar en de DUO-prognose.

    vestigingen: rijen uit vestigingenbo.csv (VESTIGINGSCODE is daar BRIN6);
    leerlingen:  rijen uit brin6_totaal.csv (INSTELLINGSCODE + VESTIGINGSCODE);
    prognoses:   rijen uit brin6_prognosespo.csv;
    nummers:     {'0351': 'GM0351', ...}: alleen deze gemeenten.
    Een school telt bij de gemeente waar ze staat, niet waar de leerlingen wonen."""
    scholen = {}
    for r in vestigingen:
        code = nummers.get((r.get("GEMEENTENUMMER") or "").strip())
        if code:
            scholen[r["VESTIGINGSCODE"].strip()] = {
                "gemeente": code, "naam": r["VESTIGINGSNAAM"].strip(),
                "denominatie": (r.get("DENOMINATIE") or "").strip(), "reeks": {}, "prognose": {}}
    for r in leerlingen:
        s = scholen.get(r["INSTELLINGSCODE"].strip() + r["VESTIGINGSCODE"].strip())
        jaar = (r.get("PEILJAAR") or "").strip()
        if s and jaar.isdigit() and int(jaar) >= vanaf:
            n, weg = duo_aantal(r.get("AANTAL_LEERLINGEN"))
            if not weg and n:
                s["reeks"][jaar] = s["reeks"].get(jaar, 0) + n
    for r in prognoses:
        s = scholen.get(r["INSTELLINGSCODE"].strip() + r["VESTIGINGSCODE"].strip())
        try:
            w = round(float(r["PROGNOSEAANTALLEN"]))
        except (TypeError, ValueError, KeyError):
            continue
        if s:
            s["prognose"][r["JAAR"].strip()] = s["prognose"].get(r["JAAR"].strip(), 0) + w
    uit = {}
    for brin, s in sorted(scholen.items(), key=lambda x: x[1]["naam"]):
        if not s["reeks"] and not s["prognose"]:
            continue
        g = uit.setdefault(s["gemeente"], {"scholen": [], "totaal": {}, "prognose": {}})
        g["scholen"].append({"code": brin, "naam": s["naam"], "denominatie": s["denominatie"],
                             "reeks": dict(sorted(s["reeks"].items())), "prognose": dict(sorted(s["prognose"].items()))})
        for bak in ("reeks", "prognose"):
            doel = g["totaal" if bak == "reeks" else "prognose"]
            for j, n in s[bak].items():
                doel[j] = doel.get(j, 0) + n
    for g in uit.values():
        g["totaal"] = dict(sorted(g["totaal"].items()))
        g["prognose"] = dict(sorted(g["prognose"].items()))
    return uit


def zelftest():
    v = [{"GEMEENTENUMMER": "0351", "VESTIGINGSCODE": "10AH00", "VESTIGINGSNAAM": "B", "DENOMINATIE": "Openbaar"},
         {"GEMEENTENUMMER": "0351", "VESTIGINGSCODE": "24DW00", "VESTIGINGSNAAM": "A", "DENOMINATIE": ""},
         {"GEMEENTENUMMER": "0279", "VESTIGINGSCODE": "10SO01", "VESTIGINGSNAAM": "Elders", "DENOMINATIE": ""}]
    ll = [{"INSTELLINGSCODE": "10AH", "VESTIGINGSCODE": "00", "PEILJAAR": "2025", "AANTAL_LEERLINGEN": "251"},
          {"INSTELLINGSCODE": "10AH", "VESTIGINGSCODE": "00", "PEILJAAR": "2010", "AANTAL_LEERLINGEN": "300"},
          {"INSTELLINGSCODE": "24DW", "VESTIGINGSCODE": "00", "PEILJAAR": "2025", "AANTAL_LEERLINGEN": "-1"},
          {"INSTELLINGSCODE": "10SO", "VESTIGINGSCODE": "01", "PEILJAAR": "2025", "AANTAL_LEERLINGEN": "161"}]
    pr = [{"INSTELLINGSCODE": "10AH", "VESTIGINGSCODE": "00", "JAAR": "2030", "PROGNOSEAANTALLEN": "292.04"},
          {"INSTELLINGSCODE": "24DW", "VESTIGINGSCODE": "00", "JAAR": "2030", "PROGNOSEAANTALLEN": "315.6"}]
    r = scholen_per_gemeente(v, ll, pr, {"0351": "GM0351"})
    assert list(r) == ["GM0351"]
    w = r["GM0351"]
    assert [s["naam"] for s in w["scholen"]] == ["A", "B"]
    assert w["scholen"][1]["reeks"] == {"2025": 251}  # 2010 valt voor 'vanaf'
    assert w["scholen"][0]["reeks"] == {}  # afgeschermd telt niet
    assert w["totaal"] == {"2025": 251} and w["prognose"] == {"2030": 608}
    assert duo_aantal("-1") == (0, True) and duo_aantal("12") == (12, False) and duo_aantal("") == (0, False)
    r = spreiding([("A", "X", "i1", {"2024": "30", "2025": "-1"}),
                   ("A", "X", "i2", {"2024": "0", "2025": "12"}),
                   ("A", "Y", "i3", {"2024": "8", "2025": "3"})], ["2024", "2025"])
    a = r["A"]
    assert a["totaal"] == {"2024": 38, "2025": 15} and a["afgeschermd"] == {"2024": 0, "2025": 1}
    assert [b["plaats"] for b in a["bestemmingen"]] == ["X", "Elders"]
    assert a["bestemmingen"][0]["instellingen"] == ["i1", "i2"]
    assert a["bestemmingen"][1]["reeks"] == {"2024": 8, "2025": 3}
    assert plaatsnaam("'S-HERTOGENBOSCH") == "'s-Hertogenbosch" and plaatsnaam("DEN HAAG") == "Den Haag"
    assert per_duizend(25, 5000) == 5.0
    assert per_duizend(None, 5000) is None
    assert per_duizend(3, 0) is None
    assert deel(1500, 6000) == 25.0
    r = per_jaar_van({"2023JJ00": 1, "2022JJ00": 2}, lambda p: p[:4])
    assert list(r) == ["2022JJ00", "2023JJ00"] and r["2023JJ00"] == "2023"
    print("zelftest fetch_domeinen: in orde")


def gebieden():
    gem, namen, prov, ggd = vergelijkingsgebieden()
    return gem, namen, [g["code"] for g in gem] + prov + [NL], basis_uit(gem, ggd)


def jaren(code_filter="JJ00"):
    return f"substringof('{code_filter}',Perioden)"


# ── Wonen ────────────────────────────────────────────────────────────────────

def wonen():
    gem, namen, codes, uit = gebieden()
    print("Wonen: 81955NED voorraad en nieuwbouw")
    r = haal_regios(ODATA, "81955NED", "RegioS", codes, f"Gebruiksfunctie eq 'A045364' and {jaren()}",
                    ["RegioS", "Perioden", "BeginstandVoorraad_1", "Nieuwbouw_2", "EindstandVoorraad_8"])
    t = {}
    zet_reeks(t, r, "RegioS", {"begin": "BeginstandVoorraad_1", "nieuw": "Nieuwbouw_2", "eind": "EindstandVoorraad_8"}, namen)
    for code, g in t.items():
        rs = g["reeks"]
        doel = gebied(uit, code, namen)["reeks"]
        doel["wonen_voorraad"] = rs.get("eind", {})
        doel["wonen_nieuwbouw"] = rs.get("nieuw", {})
        doel["wonen_nieuwbouw_per1000"] = per_jaar_van(rs.get("nieuw", {}), lambda p, rs=rs: per_duizend(
            rs.get("nieuw", {}).get(p), rs.get("begin", {}).get(p)))
    titels = perioden_van(ODATA, "81955NED")

    print("Wonen: 86286NED eigendom")
    r = haal_regios(ODATA, "86286NED", "RegioS", codes, f"StatusVanBewoning eq 'T001742' and {jaren()}",
                    ["RegioS", "Perioden", "TotaleWoningvoorraad_1", "Koopwoningen_2", "EigendomWoningcorporaties_5"])
    t = {}
    zet_reeks(t, r, "RegioS", {"tot": "TotaleWoningvoorraad_1", "koop": "Koopwoningen_2", "corp": "EigendomWoningcorporaties_5"}, namen)
    for code, g in t.items():
        rs = g["reeks"]
        doel = gebied(uit, code, namen)["reeks"]
        tot = rs.get("tot", {})
        doel["wonen_koop_pct"] = per_jaar_van(tot, lambda p, rs=rs, tot=tot: deel(rs.get("koop", {}).get(p), tot.get(p)))
        doel["wonen_corporatie_pct"] = per_jaar_van(tot, lambda p, rs=rs, tot=tot: deel(rs.get("corp", {}).get(p), tot.get(p)))
    titels |= perioden_van(ODATA, "86286NED")

    print("Wonen: 85036NED WOZ-waarde")
    r = haal_regios(ODATA, "85036NED", "RegioS", codes, f"Eigendom eq 'T001132' and {jaren()}",
                    ["RegioS", "Perioden", "GemiddeldeWOZWaardeVanWoningen_1"])
    zet_reeks(uit, r, "RegioS", {"wonen_woz": "GemiddeldeWOZWaardeVanWoningen_1"}, namen)
    # Het CBS geeft duizenden euro's; de pagina toont euro's.
    for g in uit.values():
        w = g.get("reeks", {}).get("wonen_woz")
        if w:
            g["reeks"]["wonen_woz"] = {p: None if v is None else round(v * 1000) for p, v in w.items()}
    titels |= perioden_van(ODATA, "85036NED")

    hoe_voorraad = ("Uit de Basisregistratie Adressen en Gebouwen (BAG): woningen die de gemeente als "
                    "verblijfsobject met woonfunctie registreert.")
    velden = {
        "wonen_nieuwbouw_per1000": veld("Nieuwbouw per 1.000 woningen", "per 1.000 woningen", None, duiding(
            "Nieuw gebouwde woningen in het jaar, per 1.000 woningen in de voorraad op 1 januari.",
            hoe_voorraad + " Nieuwbouw: woningen die in dat jaar in gebruik zijn genomen.",
            "per 1.000 woningen", "2012–2024", "cbs_woningvoorraad",
            "Bouwen gaat in golven: één groot plan maakt een jaar hoog en het volgende laag. Kijk naar "
            "meerdere jaren. Transformatie (kantoor naar woning) telt hier niet mee.")),
        "wonen_nieuwbouw": veld("Nieuwbouwwoningen", "woningen", None, duiding(
            "Aantal nieuw gebouwde woningen in het jaar.", hoe_voorraad, "woningen", "2012–2024",
            "cbs_woningvoorraad"), groep="detail"),
        "wonen_voorraad": veld("Woningvoorraad", "woningen", None, duiding(
            "Aantal woningen op 31 december.", hoe_voorraad, "woningen", "2012–2024", "cbs_woningvoorraad"),
            groep="detail"),
        "wonen_corporatie_pct": veld("Huurwoningen van corporaties", "% van de woningen", None, duiding(
            "Aandeel van de woningvoorraad in eigendom van een woningcorporatie.",
            "CBS, uit de BAG en de registratie van eigendom op 1 januari.", "%", "2021–2026",
            "cbs_woningeigendom",
            "Meer of minder sociale huur is een keuze, geen oordeel. Het aandeel daalt vanzelf als er "
            "vooral koopwoningen bij komen.")),
        "wonen_koop_pct": veld("Koopwoningen", "% van de woningen", None, duiding(
            "Aandeel koopwoningen in de woningvoorraad.", "CBS, uit de BAG en de registratie van eigendom.",
            "%", "2021–2026", "cbs_woningeigendom"), groep="detail"),
        "wonen_woz": veld("Gemiddelde WOZ-waarde", "euro", None, duiding(
            "De gemiddelde WOZ-waarde van woningen op 1 januari van het jaar ervoor.",
            "Uit de Landelijke Voorziening WOZ, door het CBS gemiddeld over alle woningen.",
            "euro", "2019–2026", "cbs_woz",
            "Een hoge WOZ-waarde zegt iets over de woningmarkt en over de opbrengst van de OZB, niet "
            "over betaalbaarheid voor wie er nu wil wonen.")),
    }
    for g in uit.values():
        for k in ("begin", "nieuw", "eind", "tot", "koop", "corp"):
            g.get("reeks", {}).pop(k, None)
    uit = opgeschoond(uit)
    return metadata("wonen", "CBS: Voorraad woningen en niet-woningen (81955NED), Voorraad woningen naar "
                    "eigendom (86286NED), Gemiddelde WOZ-waarde (85036NED)",
                    "Hoeveel er gebouwd wordt, wie de woningen bezit en wat ze waard zijn, per gemeente "
                    "naast de provincie en Nederland.",
                    "De woningbouwplanning van de gemeente zelf (harde en zachte plannen) staat niet in open "
                    "data; die hoort in de begroting of de woonvisie.", velden,
                    perioden_meta(uit, titels)) | {"gebieden": uit}


# ── Onderwijs ────────────────────────────────────────────────────────────────

LEERLINGEN = {"A025280": "po", "T001345": "vo", "A025282": "so",
              "A041867": "mbo", "A025294": "hbo", "A025297": "wo"}
NABIJ_SCHOOL = {"afstand_po": ("AfstandTotSchool_56", "basisschool"),
                "afstand_vo": ("AfstandTotSchool_60", "school voor voortgezet onderwijs")}


def nabijheid(uit, codes, namen, kolommen):
    print("Nabijheid: 80305ned")
    kol = {k: v[0] for k, v in kolommen.items()}
    r = haal_regios(ODATA, "80305ned", "RegioS", codes, jaren(), ["RegioS", "Perioden", *kol.values()])
    zet_reeks(uit, r, "RegioS", kol, namen)
    return perioden_van(ODATA, "80305ned")


def nabij_veld(naam, groep=None):
    return veld(f"Afstand tot {naam}", "km", "lager", duiding(
        f"Gemiddelde afstand over de weg van alle inwoners tot de dichtstbijzijnde {naam}.",
        "Berekend door het CBS uit de adressen van inwoners en de locaties van voorzieningen.",
        "km", "2006–2025", "cbs_nabijheid",
        "Een gemiddelde: in het buitengebied wonen inwoners verder weg dan het cijfer zegt."), groep=groep)


def onderwijs():
    gem, namen, codes, uit = gebieden()
    print("Onderwijs: 85701NED leerlingen naar woongemeente")
    filt = "Geslacht eq 'T001038' and (" + " or ".join(f"Onderwijssoort eq '{k}'" for k in LEERLINGEN) + ")"
    r = haal_regios(ODATA, "85701NED", "Regiokenmerken", codes, filt,
                    ["Regiokenmerken", "Onderwijssoort", "Perioden", "LeerlingenStudenten_1"])
    zet_reeks(uit, r, "Regiokenmerken", {"leerlingen": "LeerlingenStudenten_1"}, namen,
              splits=("Onderwijssoort", LEERLINGEN), alleen_jaar=False)
    titels = perioden_van(ODATA, "85701NED")
    titels |= nabijheid(uit, codes, namen, NABIJ_SCHOOL)
    hoe = ("Leerlingen in het onderwijs op 1 oktober, naar de gemeente waar ze wonen (niet waar de "
           "school staat), uit de registers van DUO.")
    velden = {
        "leerlingen_po": veld("Leerlingen basisonderwijs", "leerlingen", None, duiding(
            "Kinderen die in de gemeente wonen en naar de basisschool gaan.", hoe, "leerlingen",
            "2011/'12–2025/'26", "cbs_leerlingen",
            "Wonen naar woongemeente: een kind dat in de buurgemeente naar school gaat, telt hier. Voor "
            "onderwijshuisvesting telt waar de school staat; dat aantal komt van DUO.")),
        "leerlingen_vo": veld("Leerlingen voortgezet onderwijs", "leerlingen", None, duiding(
            "Jongeren die in de gemeente wonen en naar het voortgezet onderwijs gaan.", hoe, "leerlingen",
            "2011/'12–2025/'26", "cbs_leerlingen",
            "Leerlingenvervoer en de afstand tot school hangen hieraan; de school staat vaak in een "
            "andere gemeente.")),
        "leerlingen_so": veld("Leerlingen (voortgezet) speciaal onderwijs", "leerlingen", None, duiding(
            "Kinderen en jongeren die in de gemeente wonen en naar het (voortgezet) speciaal onderwijs gaan.",
            hoe, "leerlingen", "2011/'12–2025/'26", "cbs_leerlingen",
            "Vaak met leerlingenvervoer, dat de gemeente betaalt."), groep="detail"),
        "leerlingen_mbo": veld("Studenten mbo", "studenten", None, duiding(
            "Jongeren en volwassenen die in de gemeente wonen en een mbo-opleiding volgen (zonder extranei).",
            hoe, "studenten", "2011/'12–2025/'26", "cbs_leerlingen",
            "Waar ze studeren, staat op deze pagina onder Waar mbo-studenten studeren (DUO).")),
        "leerlingen_hbo": veld("Studenten hbo", "studenten", None, duiding(
            "Inwoners die in het hoger beroepsonderwijs staan ingeschreven.", hoe, "studenten",
            "2011/'12–2025/'26", "cbs_leerlingen",
            "Wie op kamers gaat, verhuist vaak ook in de BRP; die telt dan in de studentenstad."),
            groep="detail"),
        "leerlingen_wo": veld("Studenten wo", "studenten", None, duiding(
            "Inwoners die aan een universiteit staan ingeschreven.", hoe, "studenten",
            "2011/'12–2025/'26", "cbs_leerlingen",
            "Wie op kamers gaat, verhuist vaak ook in de BRP; die telt dan in de studentenstad."),
            groep="detail"),
        "afstand_po": nabij_veld("basisschool"),
        "afstand_vo": nabij_veld("school voor voortgezet onderwijs", groep="detail"),
    }
    uit = opgeschoond(uit)
    mbo = mbo_spreiding(gem)
    return metadata("onderwijs", "CBS: Leerlingen en studenten naar woonregio (85701NED), Nabijheid "
                    "voorzieningen (80305ned)" + ("; DUO: Mbo-studenten per instelling" if mbo else ""),
                    "Hoeveel kinderen en jongeren naar school gaan en hoe ver de school weg is, per "
                    "gemeente naast de provincie en Nederland.",
                    "Voortijdig schoolverlaten staat bij Jeugd, onder Vroege signalen.", velden,
                    perioden_meta(uit, titels)) | {"gebieden": uit} | ({"spreiding": {"mbo": mbo}} if mbo else {})


DUO = "https://onderwijsdata.duo.nl/api/3/action/package_show?id=mbo-studenten-per-instelling"


def duo_lees(url):
    """De catalogus noemt de download-url zelf; die moet bij DUO blijven.
    Een andere host (of http) is een fout, geen omleiding om te volgen."""
    if not url.startswith("https://onderwijsdata.duo.nl/"):
        raise ValueError(f"onverwachte DUO-url: {url[:80]}")
    req = urllib.request.Request(url, headers={"User-Agent": "begrotingsblik/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r:
        if not r.geturl().startswith("https://onderwijsdata.duo.nl/"):
            raise ValueError(f"DUO stuurt door naar een andere host: {r.geturl()[:80]}")
        return r.read()


def duo_bestand(pakket, kies):
    """De csv van het eerste DUO-bestand in een pakket waarvan de naam
    voldoet aan kies(naam)."""
    p = json.loads(duo_lees(f"https://onderwijsdata.duo.nl/api/3/action/package_show?id={pakket}"))["result"]
    bron = next(r for r in p["resources"] if kies(r["name"].lower()))
    return list(csv.DictReader(io.StringIO(duo_lees(bron["url"]).decode("utf-8-sig"))))


def basisscholen(gem):
    """Basisscholen in de gemeente: leerlingen per school sinds 2015 en de
    DUO-prognose tot 2040. Voor onderwijshuisvesting telt waar de school
    staat. Alleen voor dashboardgemeenten, elk in een eigen bestand in
    data/gemeenten/<slug>/: het gaat over één
    gemeente, en voor alle vergelijkingsgemeenten samen was het 800 kB."""
    print("Basisscholen: DUO leerlingen per school en prognoses")
    try:
        vest = duo_bestand("adressen_bo", lambda n: n.startswith("alle vestigingen"))
        ll = duo_bestand("poleerlingen-v1", lambda n: "per vestiging" in n)
        pr = duo_bestand("wpoprognoses", lambda n: "prognoses" in n)
    except (OSError, ValueError, KeyError, StopIteration) as e:
        print(f"  [waarschuwing] DUO niet gelezen ({e}); de basisscholen vallen weg")
        return None
    pr = [r for r in pr if (r.get("JAAR") or "").strip() <= "2040"]
    per = scholen_per_gemeente(vest, ll, pr, {g["code"][2:]: g["code"] for g in gem})
    uit = {}
    for g in gem:
        w = per.get(g["code"])
        if not w:
            print(f"  [waarschuwing] geen basisscholen voor {g['naam']}")
            continue
        uit[g["slug"]] = {
            "schema": "basisscholen/1",
            "metadata": {
                "gegenereerd_op": str(date.today()), "bron": "duo_po",
                "toelichting": "Leerlingen op 1 oktober per basisschool (en school voor speciaal basisonderwijs) "
                               "in de gemeente, naar waar de school staat, en de prognose die DUO per school maakt. "
                               "Een prognose is een rekenmodel op basis van geboorten en verhuizingen, geen belofte.",
                "jaren": sorted(w["totaal"]), "prognosejaren": sorted(w["prognose"]),
            },
            "gemeente": {"code": g["code"], "naam": g["naam"]},
        } | w
    return uit


def mbo_spreiding(gem):
    """Waar mbo-studenten uit de gemeente studeren: DUO, studenten per
    instelling naar woongemeente. Alleen de vergelijkingsgemeenten; de
    plaats is die van de instelling (de vestiging staat er niet in)."""
    print("Onderwijs: DUO mbo-studenten naar woongemeente")
    try:
        pakket = json.loads(duo_lees(DUO))["result"]
        bron = next(r for r in pakket["resources"] if "woongemeente" in r["name"].lower())
        tekst = duo_lees(bron["url"]).decode("utf-8-sig")
    except (OSError, ValueError, KeyError, StopIteration) as e:
        print(f"  [waarschuwing] DUO niet gelezen ({e}); de mbo-spreiding valt weg")
        return None
    lezer = csv.DictReader(io.StringIO(tekst))
    jaren = sorted(k[5:] for k in lezer.fieldnames if k.startswith("JAAR_") and k[5:].isdigit())
    if not jaren:
        print("  [waarschuwing] DUO-bestand zonder JAAR_-kolommen; de mbo-spreiding valt weg")
        return None
    # "Utrecht (gemeente)" heet bij DUO "Utrecht".
    code_van = {g["naam"].lower().removesuffix(" (gemeente)"): g["code"] for g in gem}
    rijen = []
    for r in lezer:
        code = code_van.get((r.get("WOONGEMEENTE") or "").strip().lower())
        if code:
            rijen.append((code, plaatsnaam(r["PLAATSNAAM INSTELLING"]), r["INSTELLINGSNAAM"].strip(),
                          {j: r.get(f"JAAR_{j}") for j in jaren}))
    per = spreiding(rijen, jaren)
    ontbreekt = sorted(g["naam"] for g in gem if g["code"] not in per)
    if ontbreekt:
        print(f"  [waarschuwing] geen DUO-rijen voor {', '.join(ontbreekt)}")
    return {
        "bron": "duo_mbo", "jaren": jaren,
        "toelichting": "Mbo-studenten (bol en bbl, op 1 oktober) die in de gemeente wonen, naar de plaats "
                       "van hun instelling. Een plaats met minder dan 10 studenten in het laatste jaar staat "
                       "onder Elders. DUO schermt aantallen van 1 tot 4 af; die tellen niet mee.",
        "gemeenten": per,
    }


# ── Vrije tijd ───────────────────────────────────────────────────────────────

# Geen sportterrein: die CBS-reeks stopt in 2017.
NABIJ_VRIJETIJD = {"afstand_zwembad": ("AfstandTotBinnenzwembad_104", "binnenzwembad"),
                   "afstand_bibliotheek": ("AfstandTotBibliotheek_103", "bibliotheek"),
                   "afstand_podium": ("AfstandTotPodiumkunstenTotaal_110", "podium (theater, concertzaal)")}


def overnemen(uit, bestand, indicatoren):
    """Indicatoren uit een ander bestand in data/sociaal/ overnemen, met hun
    veld en perioden: zo staat sporten op de pagina Vrije tijd zonder dat de
    GGD-enquête twee keer wordt opgehaald (en twee keer kan verschillen)."""
    pad = UIT / bestand
    try:
        bron = json.loads(pad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print(f"  [waarschuwing] {bestand} niet gelezen; {', '.join(indicatoren)} vallen weg")
        return {}, {}
    velden, perioden = {}, {}
    for ind in indicatoren:
        if ind not in bron["metadata"]["velden"]:
            continue
        velden[ind] = bron["metadata"]["velden"][ind]
        perioden[ind] = bron["metadata"]["perioden"].get(ind, [])
        for code, g in bron["gebieden"].items():
            if code in uit and ind in g.get("reeks", {}):
                uit[code]["reeks"][ind] = g["reeks"][ind]
    return velden, perioden


def vrijetijd():
    gem, namen, codes, uit = gebieden()
    titels = nabijheid(uit, codes, namen, NABIJ_VRIJETIJD)
    velden = {k: nabij_veld(v[1], groep=None if k == "afstand_zwembad" else "detail")
              for k, v in NABIJ_VRIJETIJD.items()}
    # Alleen gemeenten, provincies en Nederland: de GGD-regio's uit
    # gezondheid.json horen hier niet bij.
    for c in codes:
        gebied(uit, c, namen)
    extra_velden, extra_perioden = overnemen(uit, "gezondheid.json", ["sporter", "beweegrichtlijn"])
    uit = opgeschoond(uit)
    perioden = perioden_meta(uit, titels) | extra_perioden
    return metadata("vrijetijd", "CBS: Nabijheid voorzieningen (80305ned); RIVM, GGD'en en CBS: "
                    "Gezondheidsmonitor Volwassenen en Ouderen 2024 (50142NED)",
                    "Hoeveel inwoners sporten en bewegen, en hoe ver zwembad, bibliotheek en "
                    "podium weg zijn, per gemeente naast de provincie en Nederland.",
                    "Lidmaatschap van verenigingen en bezoek aan voorzieningen bestaan niet als open data "
                    "per gemeente.", extra_velden | velden, perioden) | {"gebieden": uit}


# ── Buitenruimte ─────────────────────────────────────────────────────────────

def buitenruimte():
    gem, namen, codes, uit = gebieden()
    print("Buitenruimte: 85005NED zonnepanelen op woningen")
    r = haal_regios(ODATA, "85005NED", "RegioS", codes, f"SectorEnVermogensklasse eq 'E007037' and {jaren()}",
                    ["RegioS", "Perioden", "Installaties_1", "OpgesteldVermogenVanZonnepanelen_2"])
    t = {}
    zet_reeks(t, r, "RegioS", {"inst": "Installaties_1", "kw": "OpgesteldVermogenVanZonnepanelen_2"}, namen)
    titels = perioden_van(ODATA, "85005NED")
    # De noemer: de woningvoorraad op 31 december uit 81955NED.
    rv = haal_regios(ODATA, "81955NED", "RegioS", codes, f"Gebruiksfunctie eq 'A045364' and {jaren()}",
                     ["RegioS", "Perioden", "EindstandVoorraad_8"])
    v = {}
    zet_reeks(v, rv, "RegioS", {"woningen": "EindstandVoorraad_8"}, namen)
    for code, g in t.items():
        w = v.get(code, {}).get("reeks", {}).get("woningen", {})
        inst = g["reeks"].get("inst", {})
        gebied(uit, code, namen)["reeks"]["zon_installaties_per1000"] = per_jaar_van(
            inst, lambda p, inst=inst, w=w: per_duizend(inst.get(p), w.get(p)))
    velden = {
        "zon_installaties_per1000": veld("Woningen met zonnepanelen", "per 1.000 woningen", "hoger", duiding(
            "Installaties met zonnepanelen op woningen, per 1.000 woningen.",
            "CBS, uit de registratie van installaties bij de netbeheerders, gedeeld door de woningvoorraad "
            "op 31 december (81955NED).", "per 1.000 woningen", "2019–2024", "cbs_zonnestroom",
            "Een installatie is niet altijd één woning: een appartementencomplex met één installatie "
            "telt één keer. Daardoor ligt het cijfer lager waar veel gestapeld gebouwd is.")),
    }
    extra_velden, extra_perioden = overnemen(uit, "afval.json", ["afval_restafval", "afval_gescheiden"])
    uit = opgeschoond(uit)
    perioden = perioden_meta(uit, titels) | extra_perioden
    return metadata("buitenruimte", "CBS: Zonnestroom (85005NED), Voorraad woningen (81955NED), "
                    "Huishoudelijk afval (83452NED)",
                    "Zonnepanelen op woningen en afval, per gemeente naast de provincie "
                    "en Nederland.",
                    "Verkeersongevallen, de staat van wegen en riolering en de rioolheffing staan hier nog "
                    "niet: die komen niet via het CBS.", extra_velden | velden, perioden) | {"gebieden": uit}


DOMEINEN = {"wonen": wonen, "onderwijs": onderwijs, "vrijetijd": vrijetijd, "buitenruimte": buitenruimte,
            "basisscholen": None}
GEMEENTEN_DIR = WORTEL / "data" / "gemeenten"


def dashboardgemeenten():
    """De gemeenten van het dashboard, met hun CBS-code uit de Iv3-index."""
    index = json.loads((GEMEENTEN_DIR / "index.json").read_text(encoding="utf-8"))
    gem, _, _, _ = vergelijkingsgebieden()
    codes = {g.get("slug"): g for g in gem if g.get("slug")}
    return [{"slug": g["slug"], "code": codes[g["slug"]]["code"], "naam": codes[g["slug"]]["naam"]}
            for g in index["gemeenten"] if g["slug"] in codes]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--toon", action="store_true", help="niets schrijven, alleen tonen")
    ap.add_argument("--zelftest", action="store_true")
    ap.add_argument("--alleen", default="", help="komma-lijst: " + ",".join(DOMEINEN))
    a = ap.parse_args()
    if a.zelftest:
        zelftest()
        return
    keuze = set(filter(None, a.alleen.split(","))) or set(DOMEINEN)
    onbekend = keuze - set(DOMEINEN)
    if onbekend:
        raise SystemExit(f"--alleen: onbekend {sorted(onbekend)}")
    for naam, maak in DOMEINEN.items():
        if naam not in keuze:
            continue
        if naam == "basisscholen":
            for slug, d in (basisscholen(dashboardgemeenten()) or {}).items():
                schrijf(GEMEENTEN_DIR / slug / "basisscholen.json", naar_tekst(d), a.toon)
            continue
        schrijf(UIT / f"{naam}.json", naar_tekst(maak()), a.toon)


def schrijf(pad, tekst, toon):
    kb = len(tekst.encode()) / 1024
    if toon:
        print(f"(zou schrijven) {pad.relative_to(WORTEL)}  {kb:.0f} kB")
        return
    pad.parent.mkdir(parents=True, exist_ok=True)
    pad.write_text(tekst, encoding="utf-8")
    print(f"geschreven: {pad.relative_to(WORTEL)}  {kb:.0f} kB")


if __name__ == "__main__":
    main()
