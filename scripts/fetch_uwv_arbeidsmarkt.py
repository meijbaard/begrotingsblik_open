#!/usr/bin/env python3
"""
ETL: arbeidsmarkt-/uitkeringscijfers -> data/uwv_arbeidsmarkt.js

Drie CBS StatLine-tabellen (de UWV-site zelf biedt geen open data-API; de
UWV-cijfers lopen via CBS):
  80794ned  "Personen met een uitkering; uitkeringsontvangers per regio"
            (maandelijks; WW, bijstand, arbeidsongeschiktheid per gemeente,
            arbeidsmarktregio en Nederland — bron UWV/SZW-registraties)
  85554NED  "Personen met WW-uitkering, seizoengecorrigeerd; persoonskenmerken
            en regio" (maandelijks per arbeidsmarktregio — de reeks achter de
            UWV-Nieuwsflits per regio)
  Gebieden in Nederland <jaar>
            de arbeidsmarktregio van elke gemeente (groep 'Arbeidsmarktregio's')

Welke gemeenten: elke gemeente in data/gemeenten/index.json (de gemeenten van
het dashboard), met de GM-code uit data/iv3/index.json. Er staat hier dus geen
eigen lijst meer. Die stond er wel, en Bunschoten viel er daardoor buiten: de
gemeente stond in het dashboard maar kreeg nooit een reeks.

Welke arbeidsmarktregio: uit de CBS-tabel 'Gebieden in Nederland' van het
lopende jaar, niet uit een tabel hier. Een gemeente die bij een nieuwe regio
hoort, krijgt zo vanzelf de goede seizoengecorrigeerde reeks.

  python3 scripts/fetch_uwv_arbeidsmarkt.py            ophalen en schrijven
  python3 scripts/fetch_uwv_arbeidsmarkt.py --zelftest de afleidingen, zonder netwerk

Alleen stdlib; output volgt het window.*-patroon van de andere databestanden
(werkt ook op file://).
"""
import argparse
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).resolve().parent.parent
OUTPUT_PATH = WORTEL / "data" / "uwv_arbeidsmarkt.js"
GEMEENTEN_INDEX = WORTEL / "data" / "gemeenten" / "index.json"
IV3_INDEX = WORTEL / "data" / "iv3" / "index.json"
VANAF_JAAR = 2019

STATLINE = "https://opendata.cbs.nl/ODataApi/odata"
CATALOGUS = "https://opendata.cbs.nl/ODataCatalog/Tables"
# De leesbare StatLine-pagina van een tabel: die komt op de pagina als
# bronlink. De OData-adressen hierboven zijn voor machines.
STATLINE_TABEL = "https://opendata.cbs.nl/statline/#/CBS/nl/dataset/{tabel}/table"
UITKERINGEN_TABEL = "80794ned"
WW_SEIZOEN_TABEL = "85554NED"
GEBIEDEN_TITEL = "Gebieden in Nederland"
# De groep in 'Gebieden in Nederland' die de regio draagt. Exact op naam: er
# is ook een groep "RegioPlus-arbeidsmarktregio's", en die is iets anders.
AM_GROEP = "Arbeidsmarktregio's"

# De aliassen van de regio's die al bestonden, vast. Ze zijn sleutels in
# data/uwv_nieuwsflits.js (handwerk); een
# alias die verandert, laat de nieuwsflits stil wegvallen. Een regio die hier
# niet staat, krijgt een alias uit de CBS-naam (zie alias_uit_naam).
VASTE_AM_ALIASSEN = {
    "AM14": "amersfoort-regio",
    "AM13": "midden-utrecht",
    "AM12": "gooi-en-vechtstreek",
}

# metingen uit 80794ned: veldnaam -> alias in de output
METINGEN = {
    "Werkloosheid_4": "ww",
    "BijstandTotDeAOWLeeftijd_7": "bijstand",
    "ArbeidsongeschiktheidTotaal_8": "ao",
    "UitkeringsontvangersTotaal_1": "totaal",
}

GM_RE = re.compile(r"^GM\d{4}$")
AM_RE = re.compile(r"^AM\d{2}$")


def fetch_json(url):
    # Een generieke naam: het script draait voor alle gemeenten, en de naam van
    # één gemeente in elk verzoek aan het CBS zei iets wat niet klopte.
    req = urllib.request.Request(url, headers={"User-Agent": "begrotingsblik-etl"})
    # De verbinding naar het CBS valt af en toe halverwege weg; drie pogingen
    # met een korte pauze, en daarna eerlijk falen.
    for poging in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if poging == 2:
                raise
            time.sleep(3 * (poging + 1))
    raise AssertionError("onbereikbaar")


def fetch_alle_rijen(url):
    rijen = []
    while url:
        data = fetch_json(url)
        rijen += data.get("value", [])
        url = data.get("odata.nextLink")
    return rijen


def periode_naar_maand(p):
    """CBS-periodesleutel '2026MM02' -> '2026-02'; jaartotalen ('JJ00') overslaan."""
    if "MM" not in p:
        return None
    jaar, maand = p.split("MM")
    return f"{jaar}-{maand}"


# ── Welke gemeenten ───────────────────────────────────────────────────────

def dashboardgemeenten(gemeenten_index: dict, iv3_index: dict) -> dict[str, str]:
    """slug -> GM-code voor elke gemeente van het dashboard.

    De GM-code staat niet in data/gemeenten/index.json maar wel in
    data/iv3/index.json (uit de CBS-gebiedsindeling). Een gemeente zonder code
    is een fout en geen stille weglating: dan ontbreekt ze op de pagina
    Arbeidsmarkt, en precies dat was het probleem met Bunschoten."""
    codes = {g["slug"]: g["code"] for g in iv3_index.get("gemeenten", []) if g.get("slug")}
    uit = {}
    for g in gemeenten_index.get("gemeenten", []):
        slug = g["slug"]
        code = codes.get(slug)
        if not code or not GM_RE.match(code):
            raise SystemExit(f"FOUT: geen GM-code voor '{slug}' in data/iv3/index.json — "
                             "draai eerst scripts/fetch_iv3_gemeenten.py.")
        uit[slug] = code
    if not uit:
        raise SystemExit("FOUT: data/gemeenten/index.json noemt geen gemeenten.")
    return uit


def alias_uit_naam(naam: str) -> str:
    """'Gooi en Vechtstreek' -> 'gooi-en-vechtstreek'. Alleen voor een regio die
    nog geen vaste alias heeft."""
    kaal = unicodedata.normalize("NFKD", naam).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", kaal.lower()).strip("-")


def am_alias(code: str, naam: str) -> str:
    return VASTE_AM_ALIASSEN.get(code) or alias_uit_naam(naam)


# ── De arbeidsmarktregio per gemeente (CBS 'Gebieden in Nederland') ─────────

def kies_gebiedentabel(tabellen: dict[int, str], jaar: int) -> tuple[int, str]:
    """De tabel van het lopende jaar, of anders de laatste vóór dat jaar. Een
    tabel van volgend jaar bestaat al vroeg (de indeling per 1 januari), maar
    de uitkeringsreeksen gaan over nu."""
    kandidaten = [j for j in tabellen if j <= jaar]
    if not kandidaten:
        raise SystemExit(f"Geen '{GEBIEDEN_TITEL}'-tabel tot en met {jaar} in de CBS-catalogus.")
    j = max(kandidaten)
    return j, tabellen[j]


def gebiedentabellen() -> dict[int, str]:
    filt = urllib.parse.quote(f"substringof('{GEBIEDEN_TITEL}',Title)")
    rijen = fetch_alle_rijen(f"{CATALOGUS}?$format=json&$select=Identifier,Title&$filter={filt}")
    uit = {}
    for r in rijen:
        m = re.fullmatch(rf"{GEBIEDEN_TITEL} (\d{{4}})", (r.get("Title") or "").strip())
        if m:
            uit[int(m.group(1))] = r["Identifier"]
    return uit


def am_velden(props: list[dict]) -> tuple[str, str]:
    """De sleutels van Code en Naam binnen de groep 'Arbeidsmarktregio's'. Op de
    groep gezocht, want de nummering (Code_4, Naam_5) schuift per jaartabel."""
    groep = next((p["ID"] for p in props
                  if p.get("Type") == "TopicGroup" and (p.get("Title") or "").strip() == AM_GROEP), None)
    if groep is None:
        raise SystemExit(f"De groep '{AM_GROEP}' staat niet in de gebiedentabel.")
    code = naam = None
    for p in props:
        if p.get("Type") == "Topic" and p.get("ParentID") == groep:
            titel = (p.get("Title") or "").strip().lower()
            if titel == "code":
                code = p["Key"]
            elif titel == "naam":
                naam = p["Key"]
    if not code or not naam:
        raise SystemExit(f"Code en Naam onder '{AM_GROEP}' niet gevonden.")
    return code, naam


def regio_per_gemeente(rijen: list[dict], codeveld: str, naamveld: str,
                       gemeenten: dict[str, str]) -> dict[str, dict]:
    """slug -> {code: 'AM14', naam: 'Amersfoort'} voor elke dashboardgemeente."""
    per_gm = {}
    for r in rijen:
        gm = (r.get("RegioS") or "").strip()
        am = (r.get(codeveld) or "").strip()
        if GM_RE.match(gm) and AM_RE.match(am):
            per_gm[gm] = {"code": am, "naam": (r.get(naamveld) or "").strip()}
    uit = {}
    for slug, gm in gemeenten.items():
        if gm not in per_gm:
            raise SystemExit(f"FOUT: geen arbeidsmarktregio voor {slug} ({gm}) in de gebiedentabel.")
        uit[slug] = per_gm[gm]
    return uit


# ── De uitvoer ────────────────────────────────────────────────────────────

def bouw_uitvoer(gemeenten: dict[str, str], am_per_gemeente: dict[str, dict],
                 uitkeringen: dict, ww_seizoen: dict, gebieden: tuple[int, str],
                 gegenereerd_op: str) -> dict:
    am_labels, regio_per_slug = {}, {}
    for slug, am in am_per_gemeente.items():
        alias = am_alias(am["code"], am["naam"])
        regio_per_slug[slug] = alias
        am_labels[alias] = f"Arbeidsmarktregio {am['naam']}"
    gebieden_jaar, gebieden_tabel = gebieden
    return {
        "metadata": {
            "gegenereerd_op": gegenereerd_op,
            "bron": ("CBS StatLine 80794ned (uitkeringsontvangers per regio, "
                     "UWV/SZW-registraties) en 85554NED (WW seizoengecorrigeerd "
                     "per arbeidsmarktregio)"),
            # De bronnen als links: de pagina zet ze onder de cijfers, zodat
            # iedereen kan nagaan waar een getal vandaan komt.
            "bronnen": [
                {"naam": "CBS StatLine 80794ned — Personen met een uitkering; uitkeringsontvangers per regio",
                 "url": STATLINE_TABEL.format(tabel=UITKERINGEN_TABEL)},
                {"naam": "CBS StatLine 85554NED — Personen met WW-uitkering, seizoengecorrigeerd",
                 "url": STATLINE_TABEL.format(tabel=WW_SEIZOEN_TABEL)},
                {"naam": f"CBS StatLine {gebieden_tabel} — {GEBIEDEN_TITEL} {gebieden_jaar} "
                         "(arbeidsmarktregio per gemeente)",
                 "url": STATLINE_TABEL.format(tabel=gebieden_tabel)},
            ],
            "vanaf": VANAF_JAAR,
            "regios": {**gemeenten, "nederland": "NL01"},
            "arbeidsmarktregio_per_gemeente": regio_per_slug,
            "arbeidsmarktregio_labels": am_labels,
            "metingen": {"ww": "personen met WW-uitkering",
                         "bijstand": "bijstand tot AOW-leeftijd",
                         "ao": "arbeidsongeschiktheid totaal",
                         "totaal": "uitkeringsontvangers totaal (incl. AOW)"},
        },
        "uitkeringen": uitkeringen,
        "ww_seizoengecorrigeerd": ww_seizoen,
    }


def main():
    gemeenten = dashboardgemeenten(json.loads(GEMEENTEN_INDEX.read_text(encoding="utf-8")),
                                   json.loads(IV3_INDEX.read_text(encoding="utf-8")))
    print(f"{len(gemeenten)} gemeenten uit data/gemeenten/index.json: {', '.join(gemeenten)}")

    print("Gebieden in Nederland: arbeidsmarktregio per gemeente ophalen...")
    gebieden = kies_gebiedentabel(gebiedentabellen(), datetime.now(timezone.utc).year)
    props = fetch_json(f"{STATLINE}/{gebieden[1]}/DataProperties?$format=json")["value"]
    codeveld, naamveld = am_velden(props)
    geb_rijen = fetch_alle_rijen(f"{STATLINE}/{gebieden[1]}/TypedDataSet?$format=json"
                                 f"&$select=RegioS,{codeveld},{naamveld}")
    am_per_gemeente = regio_per_gemeente(geb_rijen, codeveld, naamveld, gemeenten)
    print(f"  {gebieden[1]} ({gebieden[0]}): "
          + ", ".join(f"{s} {a['code']}" for s, a in am_per_gemeente.items()))

    # De sleutels van RegioS in deze twee tabellen zijn zes tekens breed:
    # 'GM0351' en 'AM14  '. Een verkeerde breedte faalt stil (nul rijen), en
    # daarom staat verderop de harde controle op lege reeksen.
    regio_sleutels = {code: slug for slug, code in gemeenten.items()}
    regio_sleutels["NL01  "] = "nederland"
    am_codes = sorted({a["code"] for a in am_per_gemeente.values()})
    am_sleutels = {f"{c:<6}": am_alias(c, next(a["naam"] for a in am_per_gemeente.values()
                                                if a["code"] == c)) for c in am_codes}

    print(f"{UITKERINGEN_TABEL}: uitkeringsontvangers per regio ophalen...")
    rijen = []
    sleutels = list(regio_sleutels)
    for i in range(0, len(sleutels), 20):   # in porties: een te lange url weigert het CBS
        filt = " or ".join(f"RegioS eq '{k}'" for k in sleutels[i:i + 20])
        rijen += fetch_alle_rijen(f"{STATLINE}/{UITKERINGEN_TABEL}/TypedDataSet?$filter=" + urllib.parse.quote(filt))
    print(f"  {len(rijen)} rijen")

    uitkeringen = {alias: {} for alias in regio_sleutels.values()}
    for r in rijen:
        maand = periode_naar_maand(r["Perioden"])
        if not maand or int(maand[:4]) < VANAF_JAAR:
            continue
        alias = regio_sleutels[r["RegioS"]]
        for veld, naam in METINGEN.items():
            v = r.get(veld)
            if v is not None:
                uitkeringen[alias].setdefault(naam, {})[maand] = v

    print(f"{WW_SEIZOEN_TABEL}: WW seizoengecorrigeerd (arbeidsmarktregio's) ophalen...")
    am_filter = " or ".join(f"RegioS eq '{k}'" for k in am_sleutels)
    filt2 = (f"({am_filter} or RegioS eq 'NL01  ') and Geslacht eq 'T001038' "
             "and Leeftijd eq '52052  ' and Marges eq 'MW00000'")
    url2 = (f"{STATLINE}/{WW_SEIZOEN_TABEL}/TypedDataSet?$filter=" + urllib.parse.quote(filt2))
    rijen2 = fetch_alle_rijen(url2)
    if not rijen2:  # leeftijdssleutel verschilt soms per tabelversie: totaal-groep opzoeken
        leeftijden = fetch_json(f"{STATLINE}/{WW_SEIZOEN_TABEL}/Leeftijd")["value"]
        totaal = next(v["Key"] for v in leeftijden if "otaal" in v["Title"])
        filt2 = filt2.replace("'52052  '", f"'{totaal}'")
        rijen2 = fetch_alle_rijen(f"{STATLINE}/{WW_SEIZOEN_TABEL}/TypedDataSet?$filter="
                                  + urllib.parse.quote(filt2))
    print(f"  {len(rijen2)} rijen")

    ww_seizoen = {**{alias: {} for alias in am_sleutels.values()}, "nederland": {}}
    for r in rijen2:
        maand = periode_naar_maand(r["Perioden"])
        if not maand or int(maand[:4]) < VANAF_JAAR:
            continue
        alias = am_sleutels.get(r["RegioS"], "nederland")
        v = r.get("PersonenMetEenWerkloosheidsuitkering_1")
        if v is not None:
            ww_seizoen[alias][maand] = v

    # Een verkeerde GM/AM-code faalt stil (nul rijen voor die sleutel) —
    # daarom hard controleren dat elke reeks echt gevuld is.
    for alias, reeks in uitkeringen.items():
        if not reeks:
            raise SystemExit(f"FOUT: geen uitkeringsdata voor '{alias}' — klopt de regiocode?")
    for alias, reeks in ww_seizoen.items():
        if not reeks:
            raise SystemExit(f"FOUT: geen seizoengecorrigeerde WW voor '{alias}' — klopt de regiocode?")

    out = bouw_uitvoer(gemeenten, am_per_gemeente, uitkeringen, ww_seizoen, gebieden,
                       datetime.now(timezone.utc).isoformat())
    js = ("// Gegenereerd door scripts/fetch_uwv_arbeidsmarkt.py — niet handmatig bewerken\n"
          "window.UWV_DATA = " + json.dumps(out, ensure_ascii=False) + ";\n")
    OUTPUT_PATH.write_text(js, encoding="utf-8")
    n = sum(len(m) for regio in uitkeringen.values() for m in regio.values())
    per_regio = ", ".join(f"{a}: {len(r)} mnd" for a, r in ww_seizoen.items())
    print(f"Geschreven: {OUTPUT_PATH} ({n} datapunten; seizoengecorrigeerde WW — {per_regio})")


def zelftest() -> None:
    # 1. De gemeenten komen uit het register, de codes uit de Iv3-index; een
    #    gemeente zonder code is een fout, geen stille weglating.
    reg = {"gemeenten": [{"slug": "woudenberg"}, {"slug": "bunschoten"}]}
    iv3 = {"gemeenten": [{"slug": "woudenberg", "code": "GM0351"},
                         {"slug": "bunschoten", "code": "GM0313"},
                         {"code": "GM0344"}]}
    assert dashboardgemeenten(reg, iv3) == {"woudenberg": "GM0351", "bunschoten": "GM0313"}
    try:
        dashboardgemeenten({"gemeenten": [{"slug": "nergens"}]}, iv3)
    except SystemExit as e:
        assert "nergens" in str(e), e
    else:
        raise AssertionError("een gemeente zonder GM-code had een fout moeten geven")

    # 2. De echte gemeentelijst in de repo: Bunschoten hoort erbij.
    echt = dashboardgemeenten(json.loads(GEMEENTEN_INDEX.read_text(encoding="utf-8")),
                              json.loads(IV3_INDEX.read_text(encoding="utf-8")))
    assert echt.get("bunschoten") == "GM0313", echt

    # 3. De velden van de arbeidsmarktregio op de groep, niet op RegioPlus.
    props = [
        {"ID": 5, "Type": "TopicGroup", "Title": "Lokaliseringen van gemeenten"},
        {"ID": 54, "ParentID": 5, "Type": "TopicGroup", "Title": "RegioPlus-arbeidsmarktregio's"},
        {"ID": 55, "ParentID": 54, "Type": "Topic", "Key": "Code_30", "Title": "Code"},
        {"ID": 6, "ParentID": 5, "Type": "TopicGroup", "Title": "Arbeidsmarktregio's"},
        {"ID": 7, "ParentID": 6, "Type": "Topic", "Key": "Code_4", "Title": "Code"},
        {"ID": 8, "ParentID": 6, "Type": "Topic", "Key": "Naam_5", "Title": "Naam"},
    ]
    assert am_velden(props) == ("Code_4", "Naam_5")

    # 4. Regio per gemeente uit de (opgevulde) CBS-rijen.
    rijen = [{"RegioS": "GM0313    ", "Code_4": "AM14      ", "Naam_5": "Amersfoort   "},
             {"RegioS": "GM0317    ", "Code_4": "AM12      ", "Naam_5": "Gooi en Vechtstreek "},
             {"RegioS": "PV26      ", "Code_4": "", "Naam_5": ""}]
    per = regio_per_gemeente(rijen, "Code_4", "Naam_5", {"bunschoten": "GM0313", "eemnes": "GM0317"})
    assert per == {"bunschoten": {"code": "AM14", "naam": "Amersfoort"},
                   "eemnes": {"code": "AM12", "naam": "Gooi en Vechtstreek"}}, per
    try:
        regio_per_gemeente(rijen, "Code_4", "Naam_5", {"woerden": "GM0632"})
    except SystemExit:
        pass
    else:
        raise AssertionError("een gemeente zonder regio had een fout moeten geven")

    # 5. Aliassen: de bestaande blijven vast (de nieuwsflits hangt eraan), een
    #    nieuwe komt uit de naam.
    assert am_alias("AM14", "Amersfoort") == "amersfoort-regio"
    assert am_alias("AM12", "Gooi en Vechtstreek") == "gooi-en-vechtstreek"
    assert am_alias("AM99", "Zuid-Limburg") == "zuid-limburg"
    assert alias_uit_naam("Friesland ") == "friesland"

    # 6. Tabelkeuze: niet de tabel van volgend jaar.
    assert kies_gebiedentabel({2025: "86059NED", 2026: "86247NED", 2027: "86438NED"}, 2026) == (2026, "86247NED")

    # 7. De uitvoer: elke gemeente een regio-alias met label, en bronlinks.
    out = bouw_uitvoer({"bunschoten": "GM0313"}, {"bunschoten": {"code": "AM14", "naam": "Amersfoort"}},
                       {}, {}, (2026, "86247NED"), "2026-11-28T00:00:00+00:00")
    m = out["metadata"]
    assert m["arbeidsmarktregio_per_gemeente"] == {"bunschoten": "amersfoort-regio"}
    assert m["arbeidsmarktregio_labels"] == {"amersfoort-regio": "Arbeidsmarktregio Amersfoort"}
    assert m["regios"] == {"bunschoten": "GM0313", "nederland": "NL01"}
    assert all(b["url"].startswith("https://opendata.cbs.nl/") for b in m["bronnen"]), m["bronnen"]

    print("zelftest geslaagd")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--zelftest", action="store_true")
    a = p.parse_args()
    if a.zelftest:
        zelftest()
    else:
        main()
