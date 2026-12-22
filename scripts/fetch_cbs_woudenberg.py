#!/usr/bin/env python3
"""
ETL: CBS Kerncijfers wijken en buurten → data/gemeenten/<slug>/<slug>_cbs.js

Haalt sociale indicatoren op voor alle buurten van één gemeente (standaard
Woudenberg, GM0351) via de CBS OData v3 API en schrijft het resultaat als
JS-bestand (window.CBS_WB), zodat het dashboard zonder fetch/CORS op file://
werkt. De pagina Wijken & buurten leest data/gemeenten/<slug>/<slug>_cbs.js en
<slug>_buurten.js (window.BUURTEN_WB; de globale namen zijn historisch).

Gebruik:
    python3 scripts/fetch_cbs_woudenberg.py
    python3 scripts/fetch_cbs_woudenberg.py --gedeeltelijk-toestaan
    python3 scripts/fetch_cbs_woudenberg.py --gemeente kaag-en-braassem --buurtkaart

--gemeente SLUG kiest een andere gemeente van het dashboard; de GM-code komt
uit data/iv3/index.json (CBS-gebiedsindeling), of geef hem met --code.
--buurtkaart schrijft daarnaast <slug>_buurten.js: de buurtgrenzen 2024 van
PDOK (CBS wijk- en buurtkaart), zonder waterbuurten, op vijf decimalen.
Zonder die vlag blijft een bestaand buurtbestand ongemoeid.

--alleen-ondergrens past alleen de ondergrens hieronder toe op het bestaande
uitvoerbestand, zonder iets op te halen.

Kleine buurten: in een jaar waarin een buurt minder dan MIN_INWONERS inwoners
heeft, blijven alle cijfers behalve het inwonertal leeg. Dezelfde grens als
de buurtkaarten van fetch_sociaal.py: bij een handvol inwoners gaat "20 bijstandsontvangers" over
herkenbare mensen. De pagina toont zo'n buurt grijs.

Mislukt het ophalen van één jaartabel, dan stopt het script met exitcode 1 en
blijft het bestaande uitvoerbestand staan. Eerder ging het door met nul rijen
en schreef het een reeks met een gat, zonder foutcode; dat zag niemand.
Met --gedeeltelijk-toestaan schrijft het toch, bewust, met de mislukte
tabellen in de console en in metadata.mislukte_tabellen.

Vereisten: alleen de Python-standaardbibliotheek (urllib).
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ODATA_CATALOG = "https://opendata.cbs.nl/ODataCatalog/Tables"
ODATA_BASE    = "https://opendata.cbs.nl/ODataApi/odata"

WORTEL = Path(__file__).parent.parent
IV3_INDEX = WORTEL / "data" / "iv3" / "index.json"
GEMEENTEN_INDEX = WORTEL / "data" / "gemeenten" / "index.json"
PDOK_BUURTEN = ("https://service.pdok.nl/cbs/wijkenbuurten/2024/wfs/v1_0?request=GetFeature"
                "&service=WFS&version=2.0.0&typeNames=wijkenbuurten:buurten"
                "&outputFormat=application/json&srsName=EPSG:4326&filter=")

# De standaard; --gemeente/--code zet ze om (zie kies_gemeente).
GEMEENTE_SLUG = "woudenberg"
GEMEENTE_NAAM = "Woudenberg"
GEMEENTE_CODE = "GM0351"
BUURT_PREFIX  = "BU0351"
MAX_JAREN     = 10

CBS_GEEN_DATA = {-99995, -99997, -99999}

# Zie de kop: onder dit inwonertal geen cijfers per buurt. Gelijk aan
# MIN_INWONERS in fetch_sociaal.py; scripts/buurtgrens.test.mjs houdt beide
# bestanden eraan.
MIN_INWONERS = 200


def onderdruk_klein(buurten: dict) -> int:
    """Maakt per buurt en per jaar alle cijfers behalve aantal_inwoners leeg
    als de buurt dat jaar minder dan MIN_INWONERS inwoners had. Geeft het
    aantal onderdrukte buurtjaren terug. Een onbekend inwonertal laat het
    jaar staan, zoals in fetch_sociaal.py."""
    geteld = 0
    for b in buurten.values():
        reeksen = b["tijdreeksen"]
        for jaar, n in (reeksen.get("aantal_inwoners") or {}).items():
            if n is None or n >= MIN_INWONERS:
                continue
            geraakt = False
            for sleutel, reeks in reeksen.items():
                if sleutel != "aantal_inwoners" and reeks.get(jaar) is not None:
                    reeks[jaar] = None
                    geraakt = True
            geteld += geraakt
    return geteld


def schrijf_cbs(output: dict) -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write("// Gegenereerd door scripts/fetch_cbs_woudenberg.py — niet handmatig bewerken\n")
        f.write("window.CBS_WB = ")
        json.dump(output, f, ensure_ascii=False)
        f.write(";\n")


def alleen_ondergrens() -> None:
    """De ondergrens op het bestaande bestand, zonder te downloaden."""
    tekst = OUTPUT_PATH.read_text(encoding="utf-8")
    begin = tekst.index("window.CBS_WB = ") + len("window.CBS_WB = ")
    output = json.loads(tekst[begin:].rstrip().rstrip(";"))
    n = onderdruk_klein(output["buurten"])
    output["metadata"]["min_inwoners"] = MIN_INWONERS
    schrijf_cbs(output)
    print(f"✓ {OUTPUT_PATH}: {n} buurtjaren onder {MIN_INWONERS} inwoners leeggemaakt")

# Alles wat over één gemeente gaat, staat in de map van die gemeente.
OUTPUT_PATH = WORTEL / "data" / "gemeenten" / "woudenberg" / "woudenberg_cbs.js"
BUURTEN_PATH = WORTEL / "data" / "gemeenten" / "woudenberg" / "woudenberg_buurten.js"


def kies_gemeente(slug: str, code: str | None) -> None:
    """Zet de gemeente voor deze run: slug, naam, GM-code en uitvoerpaden."""
    global GEMEENTE_SLUG, GEMEENTE_NAAM, GEMEENTE_CODE, BUURT_PREFIX, OUTPUT_PATH, BUURTEN_PATH
    if not slug or not all(c.isalnum() or c == "-" for c in slug) or slug.strip("-") != slug:
        sys.exit(f"[fout] '{slug}' is geen gemeenteslug")
    register = json.loads(GEMEENTEN_INDEX.read_text(encoding="utf-8")).get("gemeenten", [])
    rij = next((g for g in register if g.get("slug") == slug), None)
    if rij is None:
        sys.exit(f"[fout] '{slug}' staat niet in data/gemeenten/index.json")
    if code is None:
        iv3 = json.loads(IV3_INDEX.read_text(encoding="utf-8")).get("gemeenten", [])
        code = next((g["code"] for g in iv3 if g.get("slug") == slug), None)
        if code is None:
            sys.exit(f"[fout] geen GM-code voor '{slug}' in data/iv3/index.json; "
                     "draai eerst scripts/fetch_iv3_gemeenten.py of geef --code GMxxxx")
    if not (len(code) == 6 and code.startswith("GM") and code[2:].isdigit()):
        sys.exit(f"[fout] '{code}' is geen GM-code")
    GEMEENTE_SLUG, GEMEENTE_NAAM, GEMEENTE_CODE = slug, rij.get("naam", slug), code
    BUURT_PREFIX = "BU" + code[2:]
    map_ = WORTEL / "data" / "gemeenten" / slug
    OUTPUT_PATH = map_ / f"{slug}_cbs.js"
    BUURTEN_PATH = map_ / f"{slug}_buurten.js"

INDICATOREN = {
    "aantal_inwoners": {
        "titel_zoek": "aantal inwoners",
        "label": "Aantal inwoners", "eenheid": "personen",
        "categorie": "bevolking", "hoog_is_slecht": False,
        "thema": None,
    },
    "huishoudens_laag_inkomen": {
        "titel_zoek": "huishoudens met een laag inkomen",
        "label": "% Huishoudens met laag inkomen", "eenheid": "%",
        "categorie": "armoede", "hoog_is_slecht": True,
        "thema": "participatie",
    },
    "huishoudens_sociaal_minimum": {
        "titel_zoek": "huish. onder of rond sociaal minimum",
        "label": "% Huishoudens nabij sociaal minimum", "eenheid": "%",
        "categorie": "armoede", "hoog_is_slecht": True,
        "thema": "participatie",
    },
    "gem_inkomen_huishoudens": {
        "titel_zoek": "gem. gestandaardiseerd inkomen",
        "label": "Gem. gestandaardiseerd inkomen", "eenheid": "x€1.000",
        "categorie": "inkomen", "hoog_is_slecht": False,
        "thema": None,
    },
    "bijstandsontvangers": {
        "titel_zoek": "personen per soort uitkering; bijstand",
        "label": "Bijstandsontvangers", "eenheid": "personen",
        "categorie": "uitkeringen", "hoog_is_slecht": True,
        "thema": "participatie",
    },
    # Arbeidsmarkt op buurtniveau: de UWV-reeks is gemeentedekkend,
    # maar de CBS-kerncijfers leveren WW en AO wél per buurt.
    "ww_ontvangers": {
        "titel_zoek": "personen per soort uitkering; ww",
        "label": "WW-ontvangers", "eenheid": "personen",
        "categorie": "uitkeringen", "hoog_is_slecht": True,
        "thema": "participatie",
    },
    "ao_ontvangers": {
        "titel_zoek": "personen per soort uitkering; ao",
        "label": "Arbeidsongeschiktheidsontvangers", "eenheid": "personen",
        "categorie": "uitkeringen", "hoog_is_slecht": True,
        "thema": "participatie",
    },
    "arbeidsparticipatie": {
        "titel_zoek": "nettoarbeidsparticipatie",
        "label": "Netto arbeidsparticipatie", "eenheid": "%",
        "categorie": "werk", "hoog_is_slecht": False,
        "thema": "participatie",
    },
    "jongeren_jeugdzorg": {
        "titel_zoek": "percentage jongeren met jeugdzorg",
        "label": "% Jongeren met jeugdzorg", "eenheid": "%",
        "categorie": "jeugd", "hoog_is_slecht": True,
        "thema": "jeugd",
    },
    # De drie hieronder zijn AANTALLEN PERSONEN, geen percentages: het CBS
    # levert in deze tabellen het aantal inwoners per opleidingsniveau en het
    # aantal 65-plussers (Woudenberg 2024: 2420 laag opgeleid). Met eenheid
    # '%' toonde Wijken & buurten '2420 %'. Een aandeel
    # vraagt een deling door de bevolking per buurt; dat doet dit script niet.
    "opleiding_laag": {
        "titel_zoek": "basisonderwijs, vmbo, mbo1",
        "label": "Laag opgeleid (personen)", "eenheid": "personen",
        "categorie": "onderwijs", "hoog_is_slecht": True,
        "thema": "onderwijs",
    },
    "opleiding_hoog": {
        "titel_zoek": "hbo, wo",
        "label": "Hoog opgeleid (personen)", "eenheid": "personen",
        "categorie": "onderwijs", "hoog_is_slecht": False,
        "thema": "onderwijs",
    },
    "personen_65plus": {
        "titel_zoek": "65 jaar of ouder",
        "label": "65-plussers", "eenheid": "personen",
        "categorie": "bevolking", "hoog_is_slecht": False,
        "thema": "wmo",
    },
}


def get_json(url: str, params: dict | None = None, max_retries: int = 3) -> dict:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    for poging in range(1, max_retries + 1):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            print(f"  [waarschuwing] Poging {poging}/{max_retries} mislukt: {exc}")
            if poging < max_retries:
                time.sleep(2 ** poging)
            else:
                raise


def schoon_waarde(waarde):
    if waarde is None:
        return None
    try:
        v = float(waarde)
        return None if int(v) in CBS_GEEN_DATA else round(v, 2)
    except (TypeError, ValueError):
        return None


def haal_beschikbare_tabellen() -> list[dict]:
    print("CBS-catalogus raadplegen...")
    params = {
        "$filter": "startswith(Title,'Kerncijfers wijken en buurten')",
        "$select": "Identifier,Title,Period",
        "$orderby": "Period desc",
        "$format": "json",
        "$top": "25",
    }
    data = get_json(ODATA_CATALOG, params=params)
    tabellen = []
    for item in data.get("value", []):
        periode = item.get("Period", "")
        if periode and len(periode) >= 4 and periode[:4].isdigit():
            tabellen.append({"identifier": item["Identifier"], "jaar": int(periode[:4])})
    tabellen.sort(key=lambda x: x["jaar"], reverse=True)
    geselecteerd = tabellen[:MAX_JAREN]
    print(f"  Gevonden jaren: {[t['jaar'] for t in geselecteerd]}")
    return geselecteerd


def los_kolommen_op(tabel_id: str) -> dict[str, str]:
    url = f"{ODATA_BASE}/{tabel_id}/DataProperties"
    try:
        data = get_json(url, params={"$format": "json", "$top": "300"})
    except Exception as exc:
        print(f"  [waarschuwing] DataProperties niet ophaalbaar: {exc}")
        return {}
    titel_naar_col = {}
    for item in data.get("value", []):
        key, titel = item.get("Key", ""), item.get("Title", "").strip().lower()
        if key and titel:
            titel_naar_col[titel] = key
    mapping = {}
    for ind_key, ind_def in INDICATOREN.items():
        zoek = ind_def["titel_zoek"].lower()
        gevonden = titel_naar_col.get(zoek)
        if not gevonden:
            for titel, col in titel_naar_col.items():
                if titel.startswith(zoek) or zoek in titel:
                    gevonden = col
                    break
        if gevonden:
            mapping[ind_key] = gevonden
    return mapping


class TabelMislukt(Exception):
    """Eén jaartabel kon niet (volledig) worden opgehaald."""


def haal_buurtdata(tabel_id: str) -> tuple[list[dict], dict[str, str]]:
    # Geen fout meer inslikken: een lege lijst is hier niet van "dit jaar heeft
    # geen buurten" te onderscheiden, en main() schreef dan een reeks met een
    # gat weg. De aanroeper beslist (zie --gedeeltelijk-toestaan).
    kolom_mapping = los_kolommen_op(tabel_id)
    if not kolom_mapping:
        raise TabelMislukt(f"geen bruikbare kolommen in {tabel_id} (DataProperties mislukt of onbekend)")
    select = "WijkenEnBuurten," + ",".join(kolom_mapping.values())
    filter_ = (
        f"startswith(WijkenEnBuurten,'{BUURT_PREFIX}') or "
        f"startswith(WijkenEnBuurten,'{GEMEENTE_CODE}')"
    )
    url = f"{ODATA_BASE}/{tabel_id}/TypedDataSet"
    params = {"$filter": filter_, "$select": select, "$format": "json", "$top": "10000"}
    try:
        data = get_json(url, params=params)
    except Exception as exc:
        raise TabelMislukt(f"{tabel_id}: {exc}") from exc
    rijen = data.get("value", [])
    print(f"  {len(rijen)} rijen — {len(kolom_mapping)}/{len(INDICATOREN)} indicatoren")
    return rijen, kolom_mapping


def _rond(geom: dict, cijfers: int = 5) -> dict:
    def r(x):
        return [round(x[0], cijfers), round(x[1], cijfers)] if isinstance(x[0], (int, float)) else [r(y) for y in x]
    return {"type": geom["type"], "coordinates": r(geom["coordinates"])}


def schrijf_buurtkaart() -> None:
    """De buurtgrenzen 2024 van PDOK → <slug>_buurten.js (window.BUURTEN_WB)."""
    print(f"\nPDOK: buurtgrenzen 2024 voor {GEMEENTE_CODE}...")
    flt = (f"<Filter><PropertyIsEqualTo><PropertyName>gemeentecode</PropertyName>"
           f"<Literal>{GEMEENTE_CODE}</Literal></PropertyIsEqualTo></Filter>")
    data = get_json(PDOK_BUURTEN + urllib.parse.quote(flt))
    feats = []
    for f in data.get("features", []):
        p = f.get("properties", {})
        if p.get("water") == "JA" or not str(p.get("buurtcode", "")).startswith(BUURT_PREFIX):
            continue
        inw = p.get("aantalInwoners")
        feats.append({"type": "Feature",
                      "properties": {"buurtcode": p["buurtcode"], "buurtnaam": p.get("buurtnaam"),
                                     "wijkcode": p.get("wijkcode"),
                                     "aantalInwoners": inw if isinstance(inw, int) and inw >= 0 else None},
                      "geometry": _rond(f["geometry"])})
    if not feats:
        sys.exit(f"[fout] PDOK gaf geen buurten voor {GEMEENTE_CODE}; {BUURTEN_PATH} niet geschreven")
    feats.sort(key=lambda f: f["properties"]["buurtcode"])
    BUURTEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(BUURTEN_PATH, "w", encoding="utf-8") as f:
        f.write("// Bron: PDOK / CBS Wijk- en Buurtkaart 2024 — gegenereerd door "
                "scripts/fetch_cbs_woudenberg.py --buurtkaart, niet handmatig bewerken\n")
        f.write("window.BUURTEN_WB = ")
        json.dump({"type": "FeatureCollection", "features": feats}, f, ensure_ascii=False,
                  separators=(",", ":"))
        f.write(";\n")
    print(f"✓ {BUURTEN_PATH} ({len(feats)} buurten)")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    gemeente, code, buurtkaart, alleen, onbekend = None, None, False, False, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--gemeente", "--code") and i + 1 < len(argv):
            if a == "--gemeente":
                gemeente = argv[i + 1]
            else:
                code = argv[i + 1]
            i += 2
            continue
        if a == "--buurtkaart":
            buurtkaart = True
        elif a == "--alleen-ondergrens":
            alleen = True
        elif a != "--gedeeltelijk-toestaan":
            onbekend.append(a)
        i += 1
    if onbekend:
        sys.exit(f"[fout] onbekende optie(s): {' '.join(onbekend)}")
    if gemeente or code:
        kies_gemeente(gemeente or GEMEENTE_SLUG, code)
    if alleen:
        alleen_ondergrens()
        return
    gedeeltelijk_toestaan = "--gedeeltelijk-toestaan" in argv
    print("=" * 60)
    print(f"{GEMEENTE_NAAM} — CBS buurtdata ETL ({GEMEENTE_CODE})")
    print("=" * 60)
    tabellen = haal_beschikbare_tabellen()
    if not tabellen:
        sys.exit("[fout] Geen CBS-tabellen gevonden.")

    buurten: dict[str, dict] = {}
    gemeente = {k: {} for k in INDICATOREN}
    alle_jaren: set[int] = set()
    mislukt: list[dict] = []

    for tabel in tabellen:
        tabel_id, jaar = tabel["identifier"], tabel["jaar"]
        print(f"\nTabel {tabel_id} ({jaar})...")
        try:
            rijen, kolom_mapping = haal_buurtdata(tabel_id)
        except TabelMislukt as exc:
            print(f"  [fout] {exc}")
            mislukt.append({"tabel": tabel_id, "jaar": jaar, "fout": str(exc)})
            continue
        for rij in rijen:
            code = rij.get("WijkenEnBuurten", "").strip()
            if code.startswith(GEMEENTE_CODE):
                for ind_key, cbs_col in kolom_mapping.items():
                    if cbs_col in rij:
                        gemeente[ind_key][str(jaar)] = schoon_waarde(rij[cbs_col])
                alle_jaren.add(jaar)
                continue
            if not code.startswith(BUURT_PREFIX):
                continue
            buurten.setdefault(code, {"naam": code, "tijdreeksen": {k: {} for k in INDICATOREN}})
            for ind_key, cbs_col in kolom_mapping.items():
                if cbs_col in rij:
                    buurten[code]["tijdreeksen"][ind_key][str(jaar)] = schoon_waarde(rij[cbs_col])
            alle_jaren.add(jaar)

    if mislukt and not gedeeltelijk_toestaan:
        # Liever het oude, volledige bestand laten staan dan een nieuw met een
        # gat dat het dashboard als "geen data" toont.
        jaren = ", ".join(str(m["jaar"]) for m in mislukt)
        print(f"\n[fout] {len(mislukt)} jaartabel(len) mislukt ({jaren}); "
              f"{OUTPUT_PATH} is NIET bijgewerkt.", file=sys.stderr)
        print("  Opnieuw proberen, of bewust schrijven met --gedeeltelijk-toestaan.",
              file=sys.stderr)
        sys.exit(1)

    klein = onderdruk_klein(buurten)
    metadata_extra = {"mislukte_tabellen": mislukt} if mislukt else {}
    output = {
        "metadata": {
            "gegenereerd_op": datetime.now(timezone.utc).isoformat(),
            "bron": "CBS StatLine — Kerncijfers wijken en buurten (OData)",
            "gemeente": GEMEENTE_NAAM, "gemeente_code": GEMEENTE_CODE,
            "jaren": sorted(alle_jaren),
            "min_inwoners": MIN_INWONERS,
            "indicatoren": {
                k: {kk: v[kk] for kk in ("label", "eenheid", "categorie", "hoog_is_slecht", "thema")}
                for k, v in INDICATOREN.items()
            },
            **metadata_extra,
        },
        "gemeente": {"naam": GEMEENTE_NAAM, "tijdreeksen": gemeente},
        "buurten": buurten,
    }

    schrijf_cbs(output)

    print(f"\n✓ {OUTPUT_PATH} ({klein} buurtjaren onder {MIN_INWONERS} inwoners leeggemaakt)")
    if buurtkaart:
        schrijf_buurtkaart()
    print(f"  {len(buurten)} buurten | jaren {min(alle_jaren, default='–')}–{max(alle_jaren, default='–')}")
    if mislukt:
        print(f"  [let op] geschreven ZONDER {len(mislukt)} jaartabel(len): "
              f"{', '.join(str(m['jaar']) for m in mislukt)} (--gedeeltelijk-toestaan)")


if __name__ == "__main__":
    main()
