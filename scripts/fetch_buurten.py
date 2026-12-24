#!/usr/bin/env python3
"""De buurtcijfers van alle gemeenten, in één keer → data/buurten/.

    data/buurten/index.json          wat de cijfers betekenen, de jaren, de bronnen
    data/buurten/kaart/GMxxxx.json   de buurtgrenzen met de cijfers van 2024
    data/buurten/reeks/GMxxxx.json   de CBS-kerncijfers per buurt over tien jaar

Bronnen: CBS Kerncijfers wijken en buurten (een tabel per jaar), CBS Nabijheid
voorzieningen 2024, RIVM Gezondheid per wijk en buurt 2024, en de
gegeneraliseerde buurtgrenzen 2024 van PDOK.

    python3 scripts/fetch_buurten.py                 halen en schrijven
    python3 scripts/fetch_buurten.py --cache MAP     antwoorden bewaren en hergebruiken
    python3 scripts/fetch_buurten.py --zelftest      zonder netwerk

Drie regels bepalen wat er in komt:

- Een buurt met minder dan MIN_INWONERS inwoners (of een onbekend aantal) krijgt
  dat jaar geen cijfers, alleen het inwonertal. Het CBS publiceert ze vaak wel,
  maar bij zo weinig mensen gaat een telling over herkenbare personen.
- De indeling is die van JAAR_KAART. Meldt het CBS dat een buurt tussen twee jaren
  van grens of code veranderde, dan stopt haar reeks daar: het is een ander gebied.
- Bij een gemeente geeft het CBS dat niet voor elk jaar. Daar stopt de reeks bij een
  sprong van meer dan een tiende in het inwonertal: een samenvoeging of splitsing.

Mislukt er één verzoek, dan wordt er niets geschreven.
Alleen de standaardbibliotheek.
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_jeugd_cbs import alle_rijen, get_json, schoon  # noqa: E402
from fetch_sociaal import (BUURT_GGD, DERDEN, GGD_GEZONDHEID, GGD_INCLUSIE, MIN_INWONERS, NABIJ,  # noqa: E402
                           ODATA, VANDAAG, buurtvelden, deel)

WORTEL = Path(__file__).parent.parent
UIT = WORTEL / "data" / "buurten"
GEMEENTEN = WORTEL / "data" / "landelijk" / "gemeenten.json"
JAAR_KAART = 2024
KWB = {2017: "83765NED", 2018: "84286NED", 2019: "84583NED", 2020: "84799NED", 2021: "85039NED",
       2022: "85318NED", 2023: "85618NED", 2024: "85984NED", 2025: "86165NED", 2026: "86358NED"}
JAREN = sorted(KWB)
SPRONG = 0.10
GRENZEN = ("https://service.pdok.nl/cbs/gebiedsindelingen/2024/wfs/v1_0?request=GetFeature&service=WFS"
           "&version=2.0.0&typeNames=gebiedsindelingen:buurt_gegeneraliseerd&outputFormat=application/json"
           "&srsName=EPSG:4326&count=1000&startIndex=")
# De CBS-api geeft hooguit 10.000 rijen per verzoek; heel Nederland gaat in stukken.
STUKKEN = ["GM", *(f"BU0{i}" for i in range(10)), "BU1"]
CODE = "WijkenEnBuurten"
KAARTKOLOMMEN = ["AantalInwoners_5", "k_65JaarOfOuder_12", "HuishoudensTotaal_29", "Eenpersoonshuishoudens_30",
                 "WmoClientenRelatief_94", "PersonenPerSoortUitkeringBijstand_87", "PersonenPerSoortUitkeringAO_88",
                 "PersonenPerSoortUitkeringWW_89"]

# De kerncijfers per jaar. De kolomnaam verschilt per jaartabel; titel_zoek vindt
# haar in de titels van het CBS.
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


# ── Halen ────────────────────────────────────────────────────────────────────

def los_kolommen_op(tabel_id: str) -> dict[str, str]:
    url = f"{ODATA}/{tabel_id}/DataProperties"
    data = get_json(f"{url}?$format=json")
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


def tabel(basis: str, naam: str, kolommen: list[str], extra: str = "") -> dict[str, dict]:
    uit = {}
    for stuk in STUKKEN:
        for r in alle_rijen(f"{basis}/{naam}/TypedDataSet?$format=json&$filter=startswith({CODE},'{stuk}'){extra}"
                            f"&$select={','.join([CODE, *kolommen])}"):
            uit[r[CODE].strip()] = {k: schoon(r[k]) for k in kolommen}
    return uit


def haal_jaar(jaar: int) -> dict:
    naam = KWB[jaar]
    kolommen = los_kolommen_op(naam)
    vlag = [p["Key"] for p in get_json(f"{ODATA}/{naam}/DataProperties?$format=json")["value"]
            if p.get("Key", "").startswith("Indelingswijziging")]
    if "aantal_inwoners" not in kolommen or len(vlag) != 1:
        raise SystemExit(f"{naam} ({jaar}): inwoners of indelingswijziging niet gevonden")
    extra = [k for k in KAARTKOLOMMEN if k not in kolommen.values()] if jaar == JAAR_KAART else []
    return {"kolommen": kolommen, "vlag": vlag[0],
            "rijen": tabel(ODATA, naam, [vlag[0], *kolommen.values(), *extra])}


def haal_grenzen() -> list[dict]:
    uit, begin = [], 0
    while stuk := get_json(f"{GRENZEN}{begin}")["features"]:
        uit += [{"code": f["properties"]["statcode"], "naam": f["properties"]["statnaam"], "geometry": f["geometry"]}
                for f in stuk]
        begin += 1000
    return uit


def haal_alles(cache: Path | None) -> dict:
    ggd = [(GGD_INCLUSIE.get(k) or GGD_GEZONDHEID[k])[1] for k in BUURT_GGD]
    werk = {
        **{f"kwb{j}": (lambda j=j: haal_jaar(j)) for j in JAREN},
        "rivm": lambda: tabel(DERDEN, "50150NED", ggd,
                              f" and Leeftijd eq '20300' and Marges eq 'MW00000' and Perioden eq '{JAAR_KAART}JJ00'"),
        "nabij": lambda: tabel(ODATA, "86134NED", [v[1] for v in NABIJ.values()]),
        "grenzen": haal_grenzen,
    }

    def een(naam):
        pad = cache / f"{naam}.json" if cache else None
        if pad and pad.exists():
            return json.loads(pad.read_text(encoding="utf-8"))
        data = werk[naam]()
        if pad:
            pad.write_text(json.dumps(data), encoding="utf-8")
        print(f"  gehaald: {naam}", flush=True)
        return data

    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        return dict(zip(werk, pool.map(een, werk)))


# ── Rekenen ──────────────────────────────────────────────────────────────────

def bruikbare_jaren(code: str, tabellen: dict[int, dict]) -> set[int]:
    """De jaren waarin deze code hetzelfde gebied is als in JAAR_KAART."""
    rij = lambda j: tabellen[j]["rijen"].get(code) if j in tabellen else None

    def verbonden(jaar: int) -> bool:
        """Is het gebied in `jaar` gelijk aan dat in het jaar ervoor?"""
        nu, eerder = rij(jaar), rij(jaar - 1)
        if not nu or not eerder:
            return False
        if code.startswith("BU"):
            return str(nu[tabellen[jaar]["vlag"]]).strip() == "1"
        a, b = (r[tabellen[j]["kolommen"]["aantal_inwoners"]] for r, j in ((eerder, jaar - 1), (nu, jaar)))
        return bool(a and b) and abs(b - a) / a <= SPRONG

    if not rij(JAAR_KAART):
        return set()
    uit = {JAAR_KAART}
    j = JAAR_KAART
    while verbonden(j):
        j -= 1
        uit.add(j)
    j = JAAR_KAART + 1
    while verbonden(j):
        uit.add(j)
        j += 1
    return uit


def reeksen(code: str, tabellen: dict[int, dict]) -> dict[str, list]:
    """Per indicator een waarde per jaar; een indicator zonder waarde valt weg."""
    goed = bruikbare_jaren(code, tabellen)
    uit = {k: [] for k in INDICATOREN}
    for jaar in sorted(tabellen):
        t = tabellen[jaar]
        r = t["rijen"].get(code) if jaar in goed else None
        n = r[t["kolommen"]["aantal_inwoners"]] if r else None
        klein = code.startswith("BU") and (n is None or n < MIN_INWONERS)
        for k, reeks in uit.items():
            kolom = t["kolommen"].get(k)
            leeg = r is None or kolom is None or (klein and k != "aantal_inwoners")
            reeks.append(None if leeg else r[kolom])
    return {k: v for k, v in uit.items() if any(w is not None for w in v)}


def kaartwaarden(code: str, bron: dict) -> dict:
    k = bron[f"kwb{JAAR_KAART}"]["rijen"].get(code)
    if not k:
        return {}
    inw = k["AantalInwoners_5"]
    uit = {
        "wmo_relatief": k["WmoClientenRelatief_94"],
        "pct_65plus": deel(k["k_65JaarOfOuder_12"], inw, 100, 0),
        "pct_eenpersoons": deel(k["Eenpersoonshuishoudens_30"], k["HuishoudensTotaal_29"], 100, 0),
        "bijstand_relatief": deel(k["PersonenPerSoortUitkeringBijstand_87"], inw, 1000, 0),
        "ww_relatief": deel(k["PersonenPerSoortUitkeringWW_89"], inw, 1000, 0),
        "ao_relatief": deel(k["PersonenPerSoortUitkeringAO_88"], inw, 1000, 0),
    }
    r, n = bron["rivm"].get(code, {}), bron["nabij"].get(code, {})
    uit |= {s: r.get((GGD_INCLUSIE.get(s) or GGD_GEZONDHEID[s])[1]) for s in BUURT_GGD}
    return uit | {s: n.get(v[1]) for s, v in NABIJ.items()}


def rond(x):
    return round(x, 5) if isinstance(x, (int, float)) else [rond(y) for y in x]


def maak(bron: dict, codes: list[str]) -> dict[str, dict]:
    """Bestandsnaam → inhoud, voor de gemeenten in `codes`."""
    tabellen = {j: bron[f"kwb{j}"] for j in JAREN if f"kwb{j}" in bron}
    per: dict[str, list] = {c: [] for c in codes}
    for g in bron["grenzen"]:
        if (gm := "GM" + g["code"][2:6]) in per:
            per[gm].append(g)
    uit = {}
    for gm, buurten in per.items():
        if not buurten:
            raise SystemExit(f"{gm}: geen buurten in de indeling van {JAAR_KAART}")
        features, reeks = [], {}
        for b in sorted(buurten, key=lambda b: b["code"]):
            rij = bron[f"kwb{JAAR_KAART}"]["rijen"].get(b["code"]) or {}
            n = rij.get("AantalInwoners_5")
            klein = n is None or n < MIN_INWONERS
            p = {"code": b["code"], "naam": b["naam"], "inwoners": n,
                 "w": {} if klein else {k: v for k, v in kaartwaarden(b["code"], bron).items() if v is not None}}
            if klein:
                p["klein"] = True
            features.append({"type": "Feature", "properties": p, "geometry": {
                "type": b["geometry"]["type"], "coordinates": rond(b["geometry"]["coordinates"])}})
            if r := reeksen(b["code"], tabellen):
                reeks[b["code"]] = r
        uit[f"kaart/{gm}.json"] = {"schema": "buurtkaart/1", "gemeente": {
            "code": gm, "waarden": {k: v for k, v in kaartwaarden(gm, bron).items() if v is not None}},
            "type": "FeatureCollection", "features": features}
        uit[f"reeks/{gm}.json"] = {"schema": "buurtreeks/1", "gemeente": {"code": gm, "reeks": reeksen(gm, tabellen)},
                                   "buurten": reeks}
    return uit


def index() -> dict:
    return {"schema": "buurten/1", "metadata": {
        "gegenereerd_op": VANDAAG, "indeling": JAAR_KAART, "min_inwoners": MIN_INWONERS,
        "bron": "CBS: Kerncijfers wijken en buurten (" + ", ".join(KWB[j] for j in JAREN) + "), Nabijheid voorzieningen "
                "2024 (86134NED); RIVM: Gezondheid per wijk en buurt 2024 (50150NED); PDOK: CBS gebiedsindelingen 2024",
        "toelichting": "Openbare cijfers per buurt voor alle gemeenten, buurtindeling 2024. Een reeks stopt waar het CBS "
                       "een andere grens of code voor de buurt meldt.",
        "velden": buurtvelden()},
        "jaren": JAREN,
        "indicatoren": {k: {s: v[s] for s in ("label", "eenheid", "hoog_is_slecht")} for k, v in INDICATOREN.items()}}


def tekst(naam: str, data: dict) -> str:
    """Eén regel per buurt: klein genoeg, en leesbaar in een diff."""
    kort = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    if naam.startswith("kaart/"):
        kop = kort({k: v for k, v in data.items() if k != "features"})[:-1]
        return kop + ',"features":[\n' + ",\n".join(map(kort, data["features"])) + "\n]}\n"
    if naam.startswith("reeks/"):
        kop = kort({k: v for k, v in data.items() if k != "buurten"})[:-1]
        return kop + ',"buurten":{\n' + ",\n".join(f"{kort(c)}:{kort(r)}" for c, r in data["buurten"].items()) + "\n}}\n"
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


# ── Zelftest ─────────────────────────────────────────────────────────────────

def zelftest() -> None:
    def t(rijen):
        return {"kolommen": {"aantal_inwoners": "n", "bijstandsontvangers": "b"}, "vlag": "v",
                "rijen": {c: dict(zip("vnb", r)) for c, r in rijen.items()}}
    tab = {
        2022: t({"BU00010001": ("1", 900, 10), "BU00010002": ("1", 500, 20), "GM0001": (".", 900, 30)}),
        2023: t({"BU00010001": ("1", 950, 10), "BU00010002": ("1", 510, 20), "GM0001": (".", 1460, 30)}),
        2024: t({"BU00010001": ("1", 990, 20), "BU00010002": ("3", 700, 30), "BU00010003": ("1", 90, 10),
                 "GM0001": ("1", 1500, 60)}),
        2025: t({"BU00010001": ("1", 150, 10), "BU00010002": ("1", 710, None), "GM0001": ("3", 1510, 60)}),
    }
    assert reeksen("BU00010001", tab) == {"aantal_inwoners": [900, 950, 990, 150], "bijstandsontvangers": [10, 10, 20, None]}
    assert reeksen("BU00010002", tab)["aantal_inwoners"] == [None, None, 700, 710], "de reeks stopt bij een grenswijziging"
    assert reeksen("BU00010003", tab) == {"aantal_inwoners": [None, None, 90, None]}, "klein: alleen het inwonertal"
    assert reeksen("GM0001", tab)["aantal_inwoners"] == [None, 1460, 1500, 1510], "de reeks stopt bij een samenvoeging"
    assert reeksen("BU00019999", tab) == {}
    kol = dict.fromkeys(KAARTKOLOMMEN, 40)
    bron = {"kwb2024": {"kolommen": {"aantal_inwoners": "AantalInwoners_5"}, "vlag": "v", "rijen": {
        "BU00010001": {**kol, "v": "1", "AantalInwoners_5": 400}, "BU00010002": {**kol, "v": "1", "AantalInwoners_5": 199},
        "BU00010003": {**kol, "v": "1", "AantalInwoners_5": None}, "GM0001": {**kol, "v": "1", "AantalInwoners_5": 599}}},
        "rivm": {}, "nabij": {}, "grenzen": [
            {"code": f"BU0001000{i}", "naam": f"B{i}", "geometry": {"type": "Polygon", "coordinates": [[[5.1234567, 52.0]]]}}
            for i in (3, 1, 2)] + [{"code": "BU00020001", "naam": "Elders", "geometry": {"type": "Polygon", "coordinates": []}}]}
    uit = maak(bron, ["GM0001"])
    f = uit["kaart/GM0001.json"]["features"]
    assert [x["properties"]["code"][-1] for x in f] == ["1", "2", "3"]
    assert f[0]["properties"]["w"]["bijstand_relatief"] == 100 and f[0]["geometry"]["coordinates"] == [[[5.12346, 52.0]]]
    assert all(x["properties"]["w"] == {} and x["properties"]["klein"] for x in f[1:]), "klein of onbekend: geen cijfers"
    for naam, d in uit.items():
        assert json.loads(tekst(naam, d)) == d
    print("zelftest ok")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path, metavar="MAP", help="antwoorden hier bewaren en hergebruiken; buiten de repo")
    ap.add_argument("--zelftest", action="store_true")
    a = ap.parse_args()
    if a.zelftest:
        zelftest()
        return
    codes = [g["code"] for g in json.loads(GEMEENTEN.read_text(encoding="utf-8"))["gemeenten"]]
    bestanden = {"index.json": index(), **maak(haal_alles(a.cache), codes)}
    for naam, data in bestanden.items():
        pad = UIT / naam
        pad.parent.mkdir(parents=True, exist_ok=True)
        pad.write_text(tekst(naam, data), encoding="utf-8")
    print(f"geschreven: {len(bestanden)} bestanden in {UIT.relative_to(WORTEL)}/")


if __name__ == "__main__":
    main()
