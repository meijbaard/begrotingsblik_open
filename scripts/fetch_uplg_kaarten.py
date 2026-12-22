#!/usr/bin/env python3
"""
ETL: provinciale programmakaarten landelijk gebied → data/stikstof/uplg/<slug>.geojson
                                                     data/stikstof/uplg/<slug>.json

Utrecht: de UPLG-kaarten. Zuid-Holland: de kaarten van het Zuid-Hollands
Programma Landelijk Gebied (ZH-PLG) en de provinciale natuur- en
omgevingsbeleidkaarten die daarbij horen (zie PROGRAMMAS onderaan de
lagenlijsten). Welke provincie geldt, volgt uit de gemeente (Kadaster); een
provincie zonder programma in PROGRAMMAS krijgt geen bestand, en de pagina
zegt dan 'nog geen gegevens'. De mapnaam uplg/ is historisch.

De kaarten van het Utrechts Programma Landelijk Gebied rond één gemeente: de
natuuropgave (NNN, groene contour, essentiële percelen natuur, kansenkaart
VHR), de stikstofzones, de wateropgave (beken, toestroomgebieden,
zoekgebieden waterberging) en de gebiedsindeling (landschap, ULG-deelgebied).
Plus per kaartlaag hoeveel BRP-landbouwgrond erin ligt — het getal waar een
gebiedsproces mee begint.

    python3 scripts/fetch_uplg_kaarten.py
    python3 scripts/fetch_uplg_kaarten.py --gemeente de-bilt
    python3 scripts/fetch_uplg_kaarten.py --lagen      # wat de dienst aanbiedt
    python3 scripts/fetch_uplg_kaarten.py --lagen --provincie Zuid-Holland

De volgorde telt: dit script leest data/stikstof/percelen/<slug>.geojson, dus
scripts/fetch_landbouw_percelen.py moet eerst gedraaid hebben.

BRON
    De open ArcGIS-dienst van de provincie,
    Opendata/Utrechts_Programma_Landelijk_Gebied/MapServer: dezelfde 41 kaarten
    als in de UPLG-viewer op gis.provincie-utrecht.nl. Laagnummers worden NIET
    blind vertrouwd: bij elke run wordt de laagnaam gecontroleerd, want een
    hernummerde dienst levert anders zonder foutmelding de verkeerde kaart.

WAT DE HECTARES WEL EN NIET ZIJN
    "Landbouwgrond in deze laag" telt BRP-percelen waarvan het zwaartepunt in
    de laag ligt — dezelfde regel als bij de toewijzing aan de gemeente. Het is
    een orde van grootte voor het gesprek, geen kadastrale oppervlakte, en het
    zegt niets over wie de grond gebruikt.

Alleen de standaardbibliotheek.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_landbouw_percelen import (  # noqa: E402
    dashboardgemeenten, gemeente_pdok, haal, ringen, in_vlak, zwaartepunt, bbox, rond_af, UPLG_PROVINCIE,
)

WORTEL = Path(__file__).parent.parent
PERCELEN = WORTEL / "data" / "stikstof" / "percelen"
UITVOER = WORTEL / "data" / "stikstof" / "uplg"
DIENST = "https://gis.provincie-utrecht.nl/server/rest/services/Opendata/Utrechts_Programma_Landelijk_Gebied/MapServer"
VIEWER = ("https://gis.provincie-utrecht.nl/Geocortex/WebViewer/?app=e691e7d6b6d348b1a331dd5d298ac85c")

# sleutel: (laagnummer, verwachte naam (begin), groep, label, uitleg)
LAGEN = {
    "nnn": (15, "Natuurnetwerk Nederland", "natuur", "Natuurnetwerk Nederland (NNN)",
            "Het netwerk van bestaande en nog te ontwikkelen natuur. Binnen het NNN gaat natuur voor; afronding van het NNN is een UPLG-opgave."),
    "groene_contour": (14, "Groene contour", "natuur", "Groene contour",
            "Gebied buiten het NNN waar nieuwe natuur kan komen, op vrijwillige basis en met eigen financiering."),
    "essentieel": (17, "Essentiële percelen Natuur", "natuur", "Essentiële percelen natuur",
            "Percelen die de provincie nodig acht voor de natuuropgave (VHR). Ze worden in beginsel vrijwillig verworven."),
    "essentieel_schadeloos": (16, "Essentiële percelen natuur - schadeloosstelling", "natuur", "Essentiële percelen natuur — met schadeloosstelling",
            "Essentiële percelen waarvoor het UPLG uitgaat van schadeloosstelling."),
    "kansen_vhr": (31, "Kansenkaart Vogel", "natuur", "Kansenkaart Vogel- en Habitatrichtlijn",
            "Waar de provincie kansen ziet om de doelen voor Vogel- en Habitatrichtlijnsoorten en -habitats te halen."),
    "verdroging": (5, "Verdrogingsgevoelige natuur", "natuur", "Verdrogingsgevoelige natuur",
            "Natuur die schade lijdt bij lage grondwaterstanden; vraagt om aanpassing van het watersysteem eromheen."),
    "weidevogel": (20, "Weidevogelkerngebied", "natuur", "Weidevogelkerngebied",
            "Kerngebied voor weidevogels; agrarisch natuurbeheer (ANLb) wordt hier verzwaard."),
    "stikstofreductiezone": (11, "Stikstofreductiezone", "stikstof", "Stikstofreductiezone (250 m)",
            "Zone van 250 m rond zes stikstofgevoelige Natura 2000-gebieden: max. 100 kg N/ha/jaar uit dierlijke mest, geen kunstmest."),
    "stikstofexclusie": (18, "Stikstofexclusiegebied", "stikstof", "Stikstofexclusiegebied",
            "Natura 2000-gebied (habitatrichtlijndeel) waarbinnen een bemestingsverbod komt."),
    "n2000_gevoelig": (12, "Natura 2000 gebied stikstofgevoelig", "stikstof", "Natura 2000 — stikstofgevoelig", ""),
    "n2000_overig": (13, "Natura 2000 gebied niet stikstofgevoelig", "stikstof", "Natura 2000 — niet stikstofgevoelig", ""),
    "krw_beken": (6, "Ligging KRW-beken", "water", "KRW-beken",
            "Beken met doelen uit de Kaderrichtlijn Water (2027). In de Gelderse Vallei is herstel van beeksystemen een speerpunt."),
    "toestroom": (7, "Toestroomgebied", "water", "Toestroomgebied beken",
            "Het gebied dat afwatert op een KRW-beek: wat hier op het land gebeurt, komt in de beek terecht."),
    "waterberging": (3, "Zoekgebieden waterberging", "water", "Zoekgebied waterberging of natuurlijke laagte (beekdal)",
            "Waar ruimte voor water wordt gezocht. Incidentele schade door waterberging wordt vergoed."),
    "grondwaterbescherming": (29, "Grondwaterbeschermingszones", "water", "Grondwaterbeschermingszones",
            "Rond drinkwaterwinningen; extra regels voor bemesting en gewasbescherming."),
    "landschap": (0, "Indeling Landschappen", "gebied", "UPLG-landschap",
            "De vijf landschappen waarin het UPLG de provincie indeelt; de opgave verschilt per landschap."),
    "deelgebied": (1, "Begrenzing ULG", "gebied", "ULG-deelgebied (gebiedsproces)",
            "De deelgebieden waarin de gebiedsprocessen lopen."),
}

# Dikke lagen (landschap, deelgebied) zijn provinciegroot: grover
# vereenvoudigen. Fijne lagen (percelen natuur) houden hun vorm.
GROF = {"landschap", "deelgebied", "toestroom"}

# ── Zuid-Holland ──────────────────────────────────────────────────────────
# De open geodata van de provincie (catalogus opendata.zuid-holland.nl, dienst
# geodata.zuid-holland.nl: GeoServer met OGC API Features). Laagnamen en
# velden komen uit de metadata en featurecatalogi van die catalogus
# (opgezocht 01-12-2026). Sleutels die hetzelfde betekenen als bij Utrecht
# (nnn, weidevogel, n2000_gevoelig, grondwaterbescherming, deelgebied) heten
# hetzelfde, zodat kaart en pagina ze herkennen. Bij elke run wordt
# gecontroleerd dat elke collectie bestaat.
ZH_OGC = "https://geodata.zuid-holland.nl/geoserver/ogc/features/v1"
ZH_CATALOGUS = "https://opendata.zuid-holland.nl/geonetwork/srv/dut/catalog.search#/home"
# sleutel: (collectie, velden voor de onderverdeling, groep, label, uitleg)
ZH_LAGEN = {
    "nnn": ("landelijk_gebied:NNN", (), "natuur", "Natuurnetwerk Nederland (NNN)",
            "Het Natuurnetwerk Nederland zoals de provincie Zuid-Holland het begrenst."),
    "nnn_te_verwerven": ("landelijk_gebied:NNN_TE_VERWERVEN_IN_TE_RICHTEN", ("klasse", "fasering"), "natuur",
                         "NNN — nog te verwerven of in te richten",
                         "Delen van het NNN die volgens de provincie nog verworven of ingericht moeten worden."),
    "weidevogel": ("omgevingsbeleid:BELANGRIJK_EN_KANSRIJK_WEIDEVOGELGEBIED", ("Onderverdeling",), "natuur",
                   "Belangrijk en kansrijk weidevogelgebied",
                   "Werkingsgebied uit het omgevingsbeleid van de provincie Zuid-Holland."),
    "agrarisch_zoekgebied": ("landelijk_gebied:NBP_2027_AGRARISCH_ZOEKGEBIED", ("agrarischNatuurTypeOmsch",), "natuur",
                             "Zoekgebied agrarisch natuurbeheer (Natuurbeheerplan 2027)",
                             "Waar agrarisch natuur- en landschapsbeheer (ANLb) volgens het Natuurbeheerplan 2027 kan."),
    "n2000_gevoelig": ("landelijk_gebied:NATURA2000_STIKSTOFGEVOELIG", ("Naam",), "stikstof",
                       "Natura 2000 — stikstofgevoelig", ""),
    "grondwaterbescherming": ("omgevingsbeleid:GRONDWATERBESCHERMINGSGEBIED", ("Onderverdeling",), "water",
                              "Grondwaterbeschermingsgebied",
                              "Werkingsgebied uit het omgevingsbeleid: rond drinkwaterwinningen gelden extra regels."),
    "deelgebied": ("grenzen:ZHPLG_DEELGEBIEDEN", ("Deelgebied",), "gebied", "ZH-PLG-deelgebied (gebiedsgerichte aanpak)",
                   "De deelgebieden van de gebiedsgerichte aanpak van het Zuid-Hollands Programma Landelijk Gebied."),
    "kerngebied": ("grenzen:ZHPLG_KERNGEBIEDEN", ("Kerngebied",), "gebied", "ZH-PLG-kerngebied",
                   "De kerngebieden van het Zuid-Hollands Programma Landelijk Gebied."),
}
ZH_GROF = {"deelgebied", "kerngebied"}

# Per provincie: het programma en waar de kaarten staan. De provincie komt
# uit de gemeente (Kadaster), niet uit een vaste lijst gemeenten.
PROGRAMMAS = {
    "Utrecht": {
        "programma": "UPLG", "soort": "arcgis", "dienst": DIENST, "viewer": VIEWER, "bron_sleutel": "uplg_kaarten",
        "bron": "Provincie Utrecht, kaarten Utrechts Programma Landelijk Gebied (open ArcGIS-dienst)",
    },
    "Zuid-Holland": {
        "programma": "ZH-PLG", "soort": "ogcapi", "dienst": ZH_OGC, "viewer": ZH_CATALOGUS, "bron_sleutel": "zhplg_kaarten",
        "bron": "Provincie Zuid-Holland, open geodata: Zuid-Hollands Programma Landelijk Gebied (deel- en "
                "kerngebieden), NNN, Natuurbeheerplan 2027 en werkingsgebieden omgevingsbeleid",
    },
}


class BronOnbereikbaar(Exception):
    """De dienst van de provincie antwoordt niet (netwerk of proxy)."""


def ogc_items(basis: str, collectie: str, env: tuple) -> list[dict]:
    """Alle features van een OGC API Features-collectie binnen een kader (CRS84)."""
    q = {"f": "application/geo+json", "bbox": ",".join(f"{v:.5f}" for v in env), "limit": 1000}
    url = f"{basis}/collections/{urllib.parse.quote(collectie, safe=':')}/items?{urllib.parse.urlencode(q)}"
    uit: list[dict] = []
    while url:
        try:
            d = haal(url)
        except (urllib.error.URLError, OSError) as exc:
            raise BronOnbereikbaar(f"{urllib.parse.urlsplit(basis).hostname}: {exc}") from exc
        uit += d.get("features", [])
        url = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
    return uit


def controleer_zh() -> set[str]:
    """Bestaat elke collectie uit ZH_LAGEN? Een hernoemde laag levert anders
    stil een lege kaart op die leest als 'geen opgave'."""
    try:
        d = haal(f"{ZH_OGC}/collections?f=application/json")
    except (urllib.error.URLError, OSError) as exc:
        raise BronOnbereikbaar(f"{urllib.parse.urlsplit(ZH_OGC).hostname}: {exc}") from exc
    ids = {c.get("id") for c in d.get("collections", [])}
    mist = [c for c, *_ in ZH_LAGEN.values() if c not in ids]
    if mist:
        sys.exit(f"Zuid-Holland: collectie(s) {', '.join(mist)} bestaan niet (meer) in {ZH_OGC} — "
                 "controleer met --lagen --provincie Zuid-Holland en pas ZH_LAGEN aan.")
    return ids


def eigenschap(props: dict, velden) -> str:
    """De eerste niet-lege waarde van een van de velden, hoofdletterongevoelig."""
    laag = {k.lower(): v for k, v in (props or {}).items()}
    for v in velden:
        w = laag.get(v.lower())
        if w not in (None, ""):
            return str(w).strip()
    return ""


def lagen_voor(provincie: str, env: tuple):
    """(sleutel, laagnummer of collectie, groep, label, uitleg, features met
    'onderverdeling', grof) per laag van het programma van deze provincie."""
    prog = PROGRAMMAS[provincie]
    if prog["soort"] == "arcgis":
        controleer_lagen()
        for sleutel, (lid, _v, groep, label, uitleg) in LAGEN.items():
            feats = haal_laag(lid, env, sleutel in GROF)
            for f in feats:
                f["properties"] = {"onderverdeling": ((f.get("properties") or {}).get("onderverdeling") or "").strip()}
            yield sleutel, lid, groep, label, uitleg, feats, sleutel in GROF
            time.sleep(0.3)
    else:
        controleer_zh()
        for sleutel, (col, velden, groep, label, uitleg) in ZH_LAGEN.items():
            feats = ogc_items(ZH_OGC, col, env)
            for f in feats:
                f["properties"] = {"onderverdeling": eigenschap(f.get("properties"), velden)}
            yield sleutel, col, groep, label, uitleg, feats, sleutel in ZH_GROF


def controleer_lagen() -> dict:
    d = haal(f"{DIENST}/layers?f=json")
    namen = {l["id"]: l["name"] for l in d.get("layers", [])}
    for sleutel, (lid, verwacht, *_rest) in LAGEN.items():
        naam = namen.get(lid, "")
        if not naam.lower().startswith(verwacht.lower()):
            sys.exit(f"Laag {lid} heet '{naam}', verwacht '{verwacht}…' ({sleutel}). "
                     "De dienst is hernummerd — controleer met --lagen en pas LAGEN aan.")
    return namen


def haal_laag(lid: int, env: tuple, grof: bool) -> list[dict]:
    q = {
        "where": "1=1", "geometry": ",".join(f"{v:.5f}" for v in env),
        "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
        "outFields": "naam_uplg,onderverdeling", "returnGeometry": "true", "outSR": 4326,
        "maxAllowableOffset": 0.0003 if grof else 0.00003, "geometryPrecision": 5, "f": "geojson",
    }
    d = haal(f"{DIENST}/{lid}/query?{urllib.parse.urlencode(q)}")
    if d.get("exceededTransferLimit") or (d.get("properties") or {}).get("exceededTransferLimit"):
        sys.exit(f"Laag {lid}: meer features dan de dienst in één keer levert — paginering nodig.")
    return d.get("features", [])


def verwerk(slug: str, naam: str) -> None:
    print(f"\n{naam} ({slug})", file=sys.stderr)
    pad = PERCELEN / f"{slug}.geojson"
    if not pad.exists():
        sys.exit(f"{pad} ontbreekt — draai eerst scripts/fetch_landbouw_percelen.py.")
    percelen = json.loads(pad.read_text(encoding="utf-8"))["features"]
    gem = gemeente_pdok(naam)
    # Een provincie zonder programma in PROGRAMMAS zou een leeg bestand
    # krijgen dat leest als 'geen opgave'; dan liever geen bestand, en op de
    # pagina 'Nog geen gegevens'.
    prog = PROGRAMMAS.get(gem["provincie"])
    if not prog:
        print(f"  {naam} ligt in {gem['provincie']}: geen programmakaarten voor die provincie "
              "in PROGRAMMAS, niets geschreven.", file=sys.stderr)
        return
    x0, y0, x1, y1 = bbox(gem["polygonen"])
    # Een paar kilometer rondom: een beek of zone net over de grens hoort in
    # hetzelfde gesprek.
    env = (x0 - 0.03, y0 - 0.02, x1 + 0.03, y1 + 0.02)

    punten = []
    for f in percelen:
        zp = zwaartepunt(f["geometry"])
        if zp:
            punten.append((zp, f["properties"]["ha"], f["properties"]["categorie"]))
    totaal = sum(p[1] for p in punten)

    features, samenvatting = [], []
    # Alles eerst ophalen en pas daarna schrijven: valt de dienst halverwege
    # weg, dan blijft een bestaand bestand heel in plaats van half.
    for sleutel, lid, groep, label, uitleg, feats, grof in list(lagen_voor(gem["provincie"], env)):
        polys_per_onderverdeling: dict[str, list] = {}
        for f in feats:
            if not f.get("geometry") or f["geometry"].get("type") not in ("Polygon", "MultiPolygon"):
                continue
            onder = f["properties"]["onderverdeling"]
            polys_per_onderverdeling.setdefault(onder, []).extend(ringen(f["geometry"]))
            features.append({
                "type": "Feature",
                "properties": {"laag": sleutel, "onderverdeling": onder or None},
                # De ArcGIS-dienst vereenvoudigt zelf; OGC API levert de volle
                # omtrek, die vereenvoudigen we hier op dezelfde orde.
                "geometry": rond_af(f["geometry"], 0 if prog["soort"] == "arcgis" else (0.0003 if grof else 0.00003)),
            })
        # Landbouwgrond binnen de laag, per onderverdeling en in totaal.
        per_onder = []
        alle_polys = [p for ps in polys_per_onderverdeling.values() for p in ps]
        ha_tot = sum(h for (x, y), h, _c in punten if alle_polys and in_vlak(x, y, alle_polys))
        for onder, polys in sorted(polys_per_onderverdeling.items()):
            ha = sum(h for (x, y), h, _c in punten if in_vlak(x, y, polys))
            per_onder.append({"onderverdeling": onder or None, "ha_landbouw": round(ha, 1)})
        in_gemeente = any(in_vlak(x, y, alle_polys) for (x, y), _h, _c in punten) if alle_polys else False
        samenvatting.append({
            "laag": sleutel, "groep": groep, "label": label, "uitleg": uitleg, "laagnummer": lid,
            "features": len(feats), "raakt_landbouwgrond": in_gemeente,
            "ha_landbouw": round(ha_tot, 1),
            "aandeel_landbouw": round(ha_tot / totaal, 4) if totaal else 0,
            "onderverdelingen": per_onder,
        })
        print(f"  {sleutel:<24} {len(feats):>4} vlakken · {ha_tot:>7.1f} ha landbouwgrond", file=sys.stderr)

    UITVOER.mkdir(parents=True, exist_ok=True)
    nu = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (UITVOER / f"{slug}.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8")
    (UITVOER / f"{slug}.json").write_text(json.dumps({
        "metadata": {
            "gegenereerd_op": nu, "gemeente": naam,
            "provincie": gem["provincie"], "programma": prog["programma"], "bron_sleutel": prog["bron_sleutel"],
            "bron": prog["bron"],
            "dienst": prog["dienst"], "viewer": prog["viewer"],
            "toelichting": f"Kaartlagen van het {prog['programma']} binnen en rond de gemeente. Hectares landbouwgrond = BRP-percelen "
                           "(peiljaar zie percelen) waarvan het zwaartepunt in de laag ligt; een orde van grootte, "
                           "geen kadastrale oppervlakte.",
            "let_op": "Zegt niets over wie de grond gebruikt of bezit.",
        },
        "landbouwgrond_ha": round(totaal, 1),
        "lagen": samenvatting,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  → {UITVOER}/{slug}.*", file=sys.stderr)


def main() -> None:
    ap = argparse.ArgumentParser(description="UPLG-kaarten rond een gemeente ophalen")
    ap.add_argument("--gemeente", action="append", choices=sorted(dashboardgemeenten()),
                    help="gemeente uit het register (mag vaker); standaard alle")
    ap.add_argument("--lagen", action="store_true", help="toon alle lagen van de dienst")
    ap.add_argument("--provincie", default="Utrecht", choices=sorted(PROGRAMMAS),
                    help="bij --lagen: welke provinciale dienst")
    a = ap.parse_args()
    if a.lagen:
        if PROGRAMMAS[a.provincie]["soort"] == "arcgis":
            for lid, naam in sorted(controleer_lagen().items()):
                print(f"{lid:>3}  {naam}")
        else:
            try:
                for c in sorted(controleer_zh()):
                    print(f"  {c}")
            except BronOnbereikbaar as exc:
                sys.exit(f"Niet bereikbaar: {exc}")
        return
    onbereikbaar = []
    for slug, naam in dashboardgemeenten().items():
        if a.gemeente and slug not in a.gemeente:
            continue
        try:
            verwerk(slug, naam)
        except BronOnbereikbaar as exc:
            # Geen bestand is hier het eerlijke antwoord: de pagina zegt dan
            # 'nog niet opgehaald' en niet 'geen opgave'.
            print(f"  {naam}: dienst niet bereikbaar ({exc}) — niets geschreven.", file=sys.stderr)
            onbereikbaar.append(naam)
    if onbereikbaar:
        sys.exit(f"Niet opgehaald (dienst onbereikbaar): {', '.join(onbereikbaar)}")


if __name__ == "__main__":
    main()
