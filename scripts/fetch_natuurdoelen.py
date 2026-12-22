#!/usr/bin/env python3
"""
ETL: Natuurbeheerplan en natuurbeleid (provincie) → data/stikstof/natuur/<slug>.json
                                                    data/stikstof/natuur/<slug>.geojson

Utrecht en Zuid-Holland; de provincie volgt uit de gemeente (Kadaster). Voor
Zuid-Holland komen beheertypen, ambitie en het zoekgebied agrarisch
natuurbeheer uit de open geodata van de provincie (Natuurbeheerplan 2027,
geodata.zuid-holland.nl) en de Natura 2000-gebieden uit PDOK (RVO). Wat de
Zuid-Hollandse bron niet heeft (prioriteiten per deelgebied, zoekgebied bos,
ANLb-openstelling, groenblauwe dooradering per gemeente) staat op null of
leeg, met de reden in metadata.niet_in_bron — niet geschat.

De natuurdoelen op het grondgebied van een gemeente: wat er nu aan natuur
ligt (beheertypenkaart), wat het moet worden (ambitiekaart, met de
prioriteiten van de provincie), de leefgebieden voor agrarisch natuurbeheer,
het zoekgebied voor nieuw bos, de groenblauwe dooradering, en de Natura
2000-gebieden in de buurt.

    python3 scripts/fetch_natuurdoelen.py
    python3 scripts/fetch_natuurdoelen.py --gemeente de-bilt

BRON
    Open ArcGIS-diensten van de provincie:
      Opendata/Natuurbeheerplan_2027   — beheertypen, ambitiekaart, leefgebieden
      Opendata/n01_2_natuur_landschap  — groenblauwe dooradering per gemeente
      Opendata/n01_2_2_natuur_beleid   — Natura 2000-gebieden
    Laagnamen worden bij elke run gecontroleerd, net als in fetch_uplg_kaarten.py.

NAMEN VAN BEHEERTYPEN
    Komen uit de legenda van de dienst zelf, niet uit dit script. Een code
    zonder naam in de legenda blijft zonder naam: een verzonnen omschrijving
    van een natuurdoel is erger dan een code.

OPPERVLAKTE
    Een vlak telt mee voor de gemeente als zijn zwaartepunt erin ligt; de
    oppervlakte komt uit de omtrek (zelfde rekenwijze als de percelen). Huidig
    beheer en ambitie zijn twee kaarten van dezelfde grond: het verschil per
    beheertype is wat de ambitie vraagt, niet een optelling.

Alleen de standaardbibliotheek.
"""
import argparse
import json
import math
import re
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_landbouw_percelen import (  # noqa: E402
    dashboardgemeenten, gemeente_pdok, haal, ringen, in_vlak, zwaartepunt, bbox, rond_af, oppervlak_ha,
    projecteer, UPLG_PROVINCIE,
)

WORTEL = Path(__file__).parent.parent
UITVOER = WORTEL / "data" / "stikstof" / "natuur"
GIS = "https://gis.provincie-utrecht.nl/server/rest/services"
NBP = f"{GIS}/Opendata/Natuurbeheerplan_2027/MapServer"
LANDSCHAP = f"{GIS}/Opendata/n01_2_natuur_landschap/MapServer"
BELEID = f"{GIS}/Opendata/n01_2_2_natuur_beleid/MapServer"

# sleutel: (dienst, laag, verwachte naam (begin), label)
LAGEN = {
    "huidig_natuur": (NBP, 4, "Natuurbeheerplan 2027 Kaart 02: Natuurbeheertypen", "Huidig natuurbeheer"),
    "huidig_landschap": (NBP, 5, "Natuurbeheerplan 2027 Kaart 02: Landschapsbeheertypen", "Huidig landschapsbeheer"),
    "ambitie": (NBP, 9, "Natuurbeheerplan 2027 Kaart 04 Ambitiekaart natuur", "Ambitie: natuurdoel"),
    "zoekgebied_bos": (NBP, 2, "Natuurbeheerplan 2027 Kaart 01: Zoekgebied bos", "Zoekgebied bos buiten NNN"),
    "dooradering": (NBP, None, "", "Leefgebied dooradering (ANLb)"),
}
DOORADERING = [22, 23, 24, 25, 26, 27, 28]   # Kaart 08: leefgebieden dooradering
WEIDEVOGEL = [16, 17, 18]                     # Kaart 07: leefgebied open grasland
ANLB = 36                                      # Kaart 11: gebieden openstelling ANLb


def controleer(dienst: str, verwacht: dict[int, str]) -> dict[int, str]:
    d = haal(f"{dienst}/layers?f=json")
    namen = {l["id"]: l["name"] for l in d.get("layers", [])}
    for lid, begin in verwacht.items():
        if begin and not namen.get(lid, "").lower().startswith(begin.lower()):
            sys.exit(f"{dienst} laag {lid} heet '{namen.get(lid)}', verwacht '{begin}…' — dienst hernummerd?")
    return namen


def legenda_namen() -> dict[str, str]:
    d = haal(f"{NBP}/legend?f=json")
    namen = {}
    for l in d.get("layers", []):
        for e in l.get("legend", []):
            m = re.match(r"\s*([NL]\d\d\.\d\d)\s*[-:]?\s*(.+)", e.get("label", ""))
            if m:
                namen[m.group(1)] = m.group(2).strip()
    return namen


def query(dienst: str, lid: int, env: tuple, velden: str, grof: bool = False, where: str = "1=1") -> list[dict]:
    q = {
        "where": where, "geometry": ",".join(f"{v:.5f}" for v in env),
        "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
        "outFields": velden, "returnGeometry": "true", "outSR": 4326,
        "maxAllowableOffset": 0.0002 if grof else 0.00003, "geometryPrecision": 5, "f": "geojson",
    }
    uit, offset = [], 0
    while True:
        d = haal(f"{dienst}/{lid}/query?{urllib.parse.urlencode({**q, 'resultOffset': offset, 'resultRecordCount': 1000})}")
        feats = d.get("features", [])
        uit += feats
        meer = d.get("exceededTransferLimit") or (d.get("properties") or {}).get("exceededTransferLimit")
        if not meer or not feats:
            return uit
        offset += len(feats)


def binnen(feats: list[dict], polys: list) -> list[dict]:
    uit = []
    for f in feats:
        if not f.get("geometry"):
            continue
        zp = zwaartepunt(f["geometry"])
        if zp and in_vlak(zp[0], zp[1], polys):
            uit.append(f)
    return uit


def afstand_km(polys_a: list, polys_b: list) -> float:
    """Kleinste afstand tussen de hoekpunten van twee vlakken, in km. Grof
    (hoekpunt tot hoekpunt) maar ruim goed genoeg voor 'op 6 km'."""
    lat0 = polys_a[0][0][0][1]
    a = [projecteer(x, y, lat0) for p in polys_a for x, y in p[0][::3]]
    b = [projecteer(x, y, lat0) for p in polys_b for x, y in p[0][::3]]
    return min(math.dist(p, q) for p in a for q in b) / 1000


# ── Zuid-Holland ──────────────────────────────────────────────────────────
# Collecties en velden uit de catalogus opendata.zuid-holland.nl (metadata en
# featurecatalogi, opgezocht 01-12-2026).
ZH_NBP = {
    "huidig": ("landelijk_gebied:NBP_2027_BEHEERGEBIED", "beheerType", "BeheerTypeOmsch"),
    "ambitie": ("landelijk_gebied:NBP_2027_BEHEERGEBIEDAMBITIE", "beheerType", "BeheerTypeOmsch"),
    "leefgebied": ("landelijk_gebied:NBP_2027_AGRARISCH_ZOEKGEBIED", "agrarischNatuurType", "agrarischNatuurTypeOmsch"),
}
ZH_NIET_IN_BRON = {
    "prioriteiten": "De Zuid-Hollandse ambitiekaart draagt geen prioriteiten per deelgebied.",
    "zoekgebied_bos_ha": "Geen zoekgebied bos buiten het NNN in de open geodata van Zuid-Holland.",
    "anlb_gebieden": "Geen kaart met de openstelling ANLb per gebied in de open geodata van Zuid-Holland.",
    "groenblauwe_dooradering": "Geen percentage groenblauwe dooradering per gemeente in de open geodata van Zuid-Holland.",
}


def natura2000_rond(polys: list, marge_km: float = 15) -> list[dict]:
    """Natura 2000-gebieden (PDOK, RVO) binnen marge_km van de gemeente, met
    de afstand. Landelijke bron, dus ook gebieden over de provinciegrens."""
    from fetch_stikstof_aerius import (WFS_PDOK, PATROON_N2000, VELD_PDOK_NAAM, features, kies_laag,
                                       lagen_van, normaliseer_geometrie, rd_kader, veld)
    x0, y0, x1, y1 = rd_kader(p for poly in polys for p in poly[0])
    m = marge_km * 1000
    laag = kies_laag(lagen_van(WFS_PDOK, False, "pdok"), PATROON_N2000, "PDOK")
    uit: dict[str, dict] = {}
    for f in features(WFS_PDOK, laag, "n2000-natuur", False, (x0 - m, y0 - m, x1 + m, y1 + m), srs="EPSG:4326"):
        nm = veld(f.get("properties", {}), VELD_PDOK_NAAM)
        if not nm or not f.get("geometry"):
            continue
        km = round(afstand_km(polys, ringen(normaliseer_geometrie(f["geometry"]))), 1)
        if nm not in uit or km < uit[nm]["afstand_km"]:
            uit[nm] = {"naam": nm, "bescherming": None, "afstand_km": km}
    return sorted(uit.values(), key=lambda x: x["afstand_km"])


def verwerk_zh(slug: str, naam: str, gem: dict) -> None:
    from fetch_uplg_kaarten import ZH_OGC, BronOnbereikbaar, ogc_items, eigenschap
    polys = gem["polygonen"]
    env = bbox(polys)
    features: list[dict] = []
    beheer: dict[str, dict] = {}
    leef: dict[str, float] = {}
    # Alles ophalen vóór er iets geschreven wordt.
    rauw = {laag: binnen(ogc_items(ZH_OGC, col, env), polys) for laag, (col, _c, _o) in ZH_NBP.items()}
    for laag, feats in rauw.items():
        _col, codeveld, omschveld = ZH_NBP[laag]
        for f in feats:
            code = eigenschap(f.get("properties"), (codeveld,))
            omsch = eigenschap(f.get("properties"), (omschveld,)) or None
            ha = oppervlak_ha(f["geometry"])
            if laag == "leefgebied":
                soort = omsch or code or "Leefgebied"
                leef[soort] = leef.get(soort, 0) + ha
                features.append({"type": "Feature", "properties": {"laag": "leefgebied", "code": soort},
                                 "geometry": rond_af(f["geometry"], 0.00003)})
                continue
            # Namen van beheertypen uit de bron zelf (omschrijvingsveld); een
            # code zonder omschrijving blijft zonder naam.
            r = beheer.setdefault(code, {"code": code, "naam": omsch, "huidig_ha": 0.0, "ambitie_ha": 0.0})
            r["naam"] = r["naam"] or omsch
            r[f"{laag}_ha"] += ha
            features.append({"type": "Feature", "properties": {"laag": laag, "code": code},
                             "geometry": rond_af(f["geometry"], 0.00003)})
        print(f"  {laag:<18} {len(feats):>4} vlakken", file=sys.stderr)
    n2k = natura2000_rond(polys)
    schrijf(slug, naam, features, beheer, {}, leef, None, [], None, n2k, {
        "bron": "Provincie Zuid-Holland: Natuurbeheerplan 2027 (beheergebied, ambitie, agrarisch zoekgebied), "
                "open geodata; Natura 2000-begrenzing RVO via PDOK",
        "dienst": ZH_OGC, "provincie": "Zuid-Holland", "bron_sleutel": "natuurbeheerplan_zh",
        "niet_in_bron": ZH_NIET_IN_BRON, "namen_uit": "het omschrijvingsveld van de provinciale bron.",
    })


def schrijf(slug, naam, features, beheer, prior, leef, bos_ha, anlb, gb, n2k, extra_meta: dict) -> None:
    rijen = sorted(({**r, "huidig_ha": round(r["huidig_ha"], 1), "ambitie_ha": round(r["ambitie_ha"], 1),
                     "verschil_ha": round(r["ambitie_ha"] - r["huidig_ha"], 1)} for r in beheer.values()),
                   key=lambda r: -max(r["huidig_ha"], r["ambitie_ha"]))
    zonder_naam = sorted(r["code"] for r in rijen if not r["naam"])
    if zonder_naam:
        print(f"  [let op] codes zonder naam in de bron: {zonder_naam}", file=sys.stderr)
    UITVOER.mkdir(parents=True, exist_ok=True)
    nu = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (UITVOER / f"{slug}.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8")
    (UITVOER / f"{slug}.json").write_text(json.dumps({
        "metadata": {
            "gegenereerd_op": nu, "gemeente": naam,
            **{k: v for k, v in extra_meta.items() if k not in ("niet_in_bron", "namen_uit")},
            "toelichting": "Vlakken tellen mee als hun zwaartepunt in de gemeente ligt; oppervlakte uit de omtrek. "
                           "Huidig beheer en ambitie zijn twee kaarten van dezelfde grond. Namen van beheertypen uit "
                           + extra_meta.get("namen_uit", "de legenda van de provincie."),
            "let_op": "De ambitiekaart is het doel van de provincie, geen verplichting voor de eigenaar: omvorming "
                      "gebeurt vrijwillig, met subsidie (SNL/ANLb).",
            **({"niet_in_bron": extra_meta["niet_in_bron"]} if extra_meta.get("niet_in_bron") else {}),
        },
        "beheertypen": rijen,
        "totaal": {
            "huidig_ha": round(sum(r["huidig_ha"] for r in rijen), 1),
            "ambitie_ha": round(sum(r["ambitie_ha"] for r in rijen), 1),
        },
        "prioriteiten": prior,
        "leefgebieden": [{"soort": k, "ha": round(v, 1)} for k, v in sorted(leef.items(), key=lambda kv: -kv[1])],
        "zoekgebied_bos_ha": round(bos_ha, 1) if bos_ha is not None else None,
        "anlb_gebieden": anlb,
        "groenblauwe_dooradering": gb if gb is not None else
            {"gemeente_pct": None, "gemeente_groen_pct": None, "gemeente_blauw_pct": None},
        "natura2000": n2k[:8],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  → {UITVOER}/{slug}.* ({len(features)} vlakken)", file=sys.stderr)


def verwerk(slug: str, naam: str) -> None:
    print(f"\n{naam} ({slug})", file=sys.stderr)
    gem = gemeente_pdok(naam)
    if gem["provincie"] == "Zuid-Holland":
        verwerk_zh(slug, naam, gem)
        return
    # Een provincie zonder natuurbeheerplan hier zou een lege tabel geven die
    # leest als 'geen natuur'; dan liever geen bestand.
    if gem["provincie"] != UPLG_PROVINCIE:
        print(f"  {naam} ligt in {gem['provincie']}: geen natuurbeheerplan voor die provincie, niets geschreven.",
              file=sys.stderr)
        return
    controleer(NBP, {lid: begin for lid in (4, 5, 9, 2) for k, (_d, l, begin, _x) in LAGEN.items() if l == lid})
    controleer(LANDSCHAP, {19: "Groenblauwe dooradering - percentage per gemeente"})
    controleer(BELEID, {3: "Natura 2000 Gebieden"})
    namen = legenda_namen()
    polys = gem["polygonen"]
    x0, y0, x1, y1 = bbox(polys)
    env = (x0, y0, x1, y1)

    features: list[dict] = []
    beheer: dict[str, dict] = {}

    def tel(code: str, soort: str, ha: float):
        r = beheer.setdefault(code, {"code": code, "naam": namen.get(code), "huidig_ha": 0.0, "ambitie_ha": 0.0})
        r[f"{soort}_ha"] += ha

    for sleutel in ("huidig_natuur", "huidig_landschap", "ambitie"):
        dienst, lid, _v, _l = LAGEN[sleutel]
        feats = binnen(query(dienst, lid, env, "beheertype"), polys)
        for f in feats:
            code = (f["properties"].get("beheertype") or "").strip()
            ha = oppervlak_ha(f["geometry"])
            tel(code, "ambitie" if sleutel == "ambitie" else "huidig", ha)
            features.append({"type": "Feature",
                             "properties": {"laag": "ambitie" if sleutel == "ambitie" else "huidig", "code": code},
                             "geometry": rond_af(f["geometry"])})
        print(f"  {sleutel:<18} {len(feats):>4} vlakken", file=sys.stderr)

    # Prioriteiten per deelgebied: de ambitiekaart draagt ze per vlak, maar ze
    # zijn per deelgebied gelijk. Eén keer per deelgebied bewaren.
    prior = {}
    for f in query(NBP, 9, env, "deelgebied,prioriteit_1,prioriteit_2,prioriteit_3,prioriteit_4"):
        p = f["properties"]
        dg = (p.get("deelgebied") or "").strip()
        if dg and dg not in prior:
            prior[dg] = {f"prioriteit_{i}": [s.strip() for s in (p.get(f"prioriteit_{i}") or "").split(";") if s.strip()]
                         for i in range(1, 5)}

    leef: dict[str, float] = {}
    for lid in DOORADERING + WEIDEVOGEL:
        for f in binnen(query(NBP, lid, env, "naam"), polys):
            soort = re.sub(r"^(Gelderse Vallei|Utrechtse Heuvelrug|[A-Z][\w-]+(?: [\w-]+)?)\s+", "",
                           (f["properties"].get("naam") or "").strip())
            soort = soort.replace(" Dooradering", "").strip() or "Leefgebied"
            leef[soort] = leef.get(soort, 0) + oppervlak_ha(f["geometry"])
            features.append({"type": "Feature", "properties": {"laag": "leefgebied", "code": soort},
                             "geometry": rond_af(f["geometry"])})

    bos = binnen(query(NBP, 2, env, "beheertype", grof=True), polys)
    for f in bos:
        features.append({"type": "Feature", "properties": {"laag": "zoekgebied_bos", "code": None},
                         "geometry": rond_af(f["geometry"])})
    bos_ha = sum(oppervlak_ha(f["geometry"]) for f in bos)

    anlb = sorted({(f["properties"].get("naam") or "").strip() for f in query(NBP, ANLB, env, "naam", grof=True)} - {""})

    # Groenblauwe dooradering: het provinciecijfer per gemeente en per deelgebied.
    def gbda(lid: int, veldnaam: str) -> list[dict]:
        q = urllib.parse.urlencode({"where": f"naam = '{veldnaam}'", "outFields": "*", "returnGeometry": "false", "f": "json"})
        return [f["attributes"] for f in haal(f"{LANDSCHAP}/{lid}/query?{q}").get("features", [])]
    g_gem = gbda(19, naam)
    gb = {"gemeente_pct": g_gem[0]["pct_gbda"] if g_gem else None,
          "gemeente_groen_pct": g_gem[0].get("pct_groen") if g_gem else None,
          "gemeente_blauw_pct": g_gem[0].get("pct_blauw") if g_gem else None}

    # Natura 2000 in de buurt (15 km rondom).
    n2k = []
    pad = 0.2
    for f in query(BELEID, 3, (x0 - pad, y0 - pad * 0.6, x1 + pad, y1 + pad * 0.6), "naam_n2k,beschermin", grof=True):
        nm = (f["properties"].get("naam_n2k") or "").strip()
        if not nm or not f.get("geometry"):
            continue
        km = afstand_km(polys, ringen(f["geometry"]))
        oud = next((x for x in n2k if x["naam"] == nm), None)
        if oud:
            oud["afstand_km"] = min(oud["afstand_km"], round(km, 1))
        else:
            n2k.append({"naam": nm, "bescherming": f["properties"].get("beschermin"), "afstand_km": round(km, 1)})
    n2k.sort(key=lambda x: x["afstand_km"])

    schrijf(slug, naam, features, beheer, prior, leef, bos_ha, anlb, gb, n2k, {
        "bron": "Provincie Utrecht: Natuurbeheerplan 2027 (beheertypen, ambitiekaart, leefgebieden), "
                "groenblauwe dooradering per gemeente, Natura 2000-begrenzing",
        "dienst": NBP,
    })


def main() -> None:
    ap = argparse.ArgumentParser(description="Natuurdoelen rond een gemeente ophalen")
    ap.add_argument("--gemeente", action="append", choices=sorted(dashboardgemeenten()),
                    help="gemeente uit het register (mag vaker); standaard alle")
    a = ap.parse_args()
    from fetch_uplg_kaarten import BronOnbereikbaar
    onbereikbaar = []
    for slug, naam in dashboardgemeenten().items():
        if a.gemeente and slug not in a.gemeente:
            continue
        try:
            verwerk(slug, naam)
        except BronOnbereikbaar as exc:
            print(f"  {naam}: dienst niet bereikbaar ({exc}) — niets geschreven.", file=sys.stderr)
            onbereikbaar.append(naam)
    if onbereikbaar:
        sys.exit(f"Niet opgehaald (dienst onbereikbaar): {', '.join(onbereikbaar)}")


if __name__ == "__main__":
    main()
