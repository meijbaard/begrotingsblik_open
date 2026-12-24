#!/usr/bin/env python3
"""Het buitengebied voor alle gemeenten → data/landelijk/provincie/PVxx/stikstof/

Landbouw en uitscheiding (CBS), waterkwaliteit (Waterkwaliteitsportaal), depositie en
bankruimte (AERIUS) en zichtjaren en herkomst (RIVM). De scripts die data/stikstof/
vullen, draaien hier met heel Nederland als lijst, in een werkmap; de uitkomst wordt per
provincie gesplitst, in dezelfde vorm als data/stikstof/. De rekenregels staan in die
scripts, niet hier.

Het provinciale programma (UPLG en wat erop lijkt), de percelenkaart en de
natuurdoelen horen er niet bij: die bestaan alleen per provincie of per verwerkte gemeente.

    python3 scripts/fetch_buitengebied.py                   alles ophalen en schrijven
    python3 scripts/fetch_buitengebied.py --werkmap MAP     tussenstanden bewaren en hergebruiken
    python3 scripts/fetch_buitengebied.py --zelftest        de splitsing, zonder netwerk

Alleen de standaardbibliotheek. Reken op zo'n 2,5 GB aan downloads, vooral de
buitenlandse bijdrage per natuurgebied (RIVM).
"""
import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

WORTEL = Path(__file__).resolve().parent.parent
LANDELIJK = WORTEL / "data" / "landelijk"
NEDERLAND_RD = (0, 300000, 300000, 630000)
MARGE_KM = 15           # dezelfde marge als fetch_stikstof_aerius.py --gemeente
KRW = [("11", "2025"), ("13", "2023"), ("2", "2025"), ("3", "2025")]   # grondwater: laatste oordeel 2023
# De site volgt de indeling van het nieuwe jaar, het Kadaster nog niet: Wijdemeren gaat per
# 1 januari 2027 op in Hilversum (wetsvoorstel 36865).
OPGEGAAN = {"GM1696": "GM0402"}
# Een ronde begint pas als de vorige klaar is.
RONDEN = [["grenzen"], ["landbouw", "excretie", "water", "natuur"], ["herkomst", "ruimte"], ["zichtjaren"]]


def lees(pad):
    return json.loads(Path(pad).read_text(encoding="utf-8"))


def schrijf(pad, data):
    pad.parent.mkdir(parents=True, exist_ok=True)
    pad.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def gemeenten():
    return lees(LANDELIJK / "gemeenten.json")["gemeenten"]


def in_porties(regels, haal, grootte=12):
    """Een vraag aan het CBS in stukken: een filter met alle gemeenten is te lang."""
    delen = [regels[i:i + grootte] for i in range(0, len(regels), grootte)]
    with ThreadPoolExecutor(4) as pool:
        return [r for deel in pool.map(haal, delen) for r in deel]


# ── De stappen ──────────────────────────────────────────────────────────

def grenzen(w):
    """De gemeentegrenzen van het Kadaster, en wie aan wie grenst."""
    import fetch_landbouw_percelen as p
    code = {g["code"]: g["adres"] for g in gemeenten()}
    vormen = {}
    for f in p.alle_items(p.GRENS, {}):
        gm = f["properties"].get("identificatie") or ""
        gm = OPGEGAAN.get(gm, gm) if gm not in code else gm
        if gm not in code:
            raise SystemExit(f"onbekende gemeente op de kaart: {f['properties'].get('naam')}")
        delen = vormen.get(code[gm], {"coordinates": []})["coordinates"] + p.ringen(f["geometry"])
        vormen[code[gm]] = {"type": "MultiPolygon", "coordinates": delen}
    if set(vormen) != set(code.values()):
        raise SystemExit(f"geen grens voor {sorted(set(code.values()) - set(vormen))}")
    poly = {a: p.ringen(v) for a, v in vormen.items()}
    doos = {a: p.bbox(v) for a, v in poly.items()}
    buren = {a: [] for a in poly}
    for a in poly:
        for b in poly:
            x, y = doos[a], doos[b]
            if a < b and x[0] - .005 < y[2] and y[0] - .005 < x[2] and x[1] - .005 < y[3] and y[1] - .005 < x[3] \
                    and p.raakt(poly[a], poly[b]):
                buren[a].append(b)
                buren[b].append(a)
    schrijf(w / "buren.json", {a: sorted(b) for a, b in buren.items()})
    schrijf(w / "grenzen.json", vormen)


def landbouw(w):
    import fetch_stikstof_landbouw as m
    per = {g["code"]: g for g in gemeenten()}
    haal = m.alle_rijen

    def alle_rijen(url):
        if "TypedDataSet" not in url:
            return haal(url)
        return in_porties(list(codes), lambda deel: haal(f"{m.BASE}/TypedDataSet?$filter=" + m.urllib.parse.quote(
            "(" + " or ".join(f"RegioS eq '{c}'" for c in deel) + ")")))

    codes = {}

    def zoek_regios(regios):
        for r in regios:
            c, titel = r["Key"].strip(), r["Title"].strip()
            if c in per:
                codes[r["Key"]] = (per[c]["adres"], per[c]["naam"], "gemeente")
            elif c.startswith("PV"):
                codes[r["Key"]] = (f"provincie-{m.gebiedsslug(titel)}", titel, "provincie")
            elif c.startswith("NL"):
                codes[r["Key"]] = ("nederland", "Nederland", "land")
        ontbreekt = set(per) - {k.strip() for k in codes}
        if ontbreekt:
            print(f"niet in de landbouwtelling: {sorted(ontbreekt)}")
        return codes

    m.alle_rijen, m.zoek_regios, m.provincies_erbij = alle_rijen, zoek_regios, lambda regios: []
    m.VERGELIJKING, m.UITVOER, sys.argv = {}, w / "landbouw.json", ["landbouw"]
    m.main()
    d = lees(m.UITVOER)
    d["metadata"]["vergelijking"] = {a: b for a, b in lees(w / "buren.json").items() if a in d["gebieden"]}
    d["metadata"]["toelichting"] = ("Landbouwtelling voor alle gemeenten van Nederland, met per gemeente de "
                                    "buurgemeenten als vergelijking en de provincie en Nederland als schaalreeks.")
    schrijf(m.UITVOER, d)


def excretie(w):
    import fetch_stikstof_excretie as m
    per = {g["code"]: g for g in gemeenten()}
    haal = m.alle_rijen

    def alle_rijen(url):
        if m.TELLING not in url or "TypedDataSet" not in url:
            return haal(url)
        kop, filt = url.split("&$filter=")
        delen = filt.strip("()").split(" or ")
        return in_porties(delen, lambda deel: haal(f"{kop}&$filter=({' or '.join(deel)})"))

    for code, naam in {tuple(v) for v in m.officiele_indeling()[1].values()}:
        m.REGIOS[code] = m.provincieregio(code, naam)
    m.zoek_gemeentecodes = lambda regios: {per[r["Key"].strip()]["naam"]: (r["Key"].strip(), per[r["Key"].strip()]["adres"], "")
                                           for r in regios if r["Key"].strip() in per}
    m.alle_rijen, m.breid_regios_uit = alle_rijen, lambda: []
    m.UITVOER, sys.argv = w / "excretie.json", ["excretie"]
    m.main()


def haal_krw(w):
    def een(paar):
        onderwerp, jaar = paar
        doel = w / "krw" / onderwerp
        if not (doel.exists() and any(doel.iterdir())):
            subprocess.run([sys.executable, str(WORTEL / "scripts/haal_krw.py"), str(doel), "--onderwerp", onderwerp,
                            "--jaar", jaar, "--nederland"], check=True)
        return str(doel)
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(een, KRW))


def _raakt_wie(taak):
    """Welke gemeenten een waterlichaam of natuurgebied raakt (voor de procespool)."""
    from importeer_krw_geometrie import omhullende, raakt
    vorm, grof, dozen = taak
    doos = omhullende(vorm["coordinates"])
    return [a for a in grof if raakt(vorm, grof[a], doos, dozen[a])]


def koppel(vormen, grens):
    """Per vorm de adressen van de gemeenten die hij raakt."""
    from importeer_krw_geometrie import dozen_raken, omhullende, vereenvoudig_geometrie
    grof = {a: vereenvoudig_geometrie(v, 0.0002) for a, v in grens.items()}
    dozen = {a: omhullende(v["coordinates"]) for a, v in grof.items()}
    taken = []
    for v in vormen:
        v = vereenvoudig_geometrie(v, 0.0002)
        dicht = [a for a in grof if dozen_raken(omhullende(v["coordinates"]), dozen[a])]
        taken.append((v, {a: grof[a] for a in dicht}, {a: dozen[a] for a in dicht}))
    with ProcessPoolExecutor() as pool:
        return list(pool.map(_raakt_wie, taken))


def water(w):
    import importeer_krw as oordelen
    import importeer_krw_geometrie as vlakken
    mappen = haal_krw(w)
    oordelen.UITVOER, sys.argv = w / "waterbodem.json", ["krw", *mappen[:2]]
    oordelen.main()
    vlakken.VLAKKEN, vlakken.OORDELEN = w / "waterlichamen.geojson", w / "waterbodem.json"
    sys.argv = ["geo", *mappen[2:], "--geenkoppeling"]
    vlakken.main()
    lagen = lees(vlakken.VLAKKEN)["features"]
    per = {}
    for f, wie in zip(lagen, koppel([f["geometry"] for f in lagen], lees(w / "grenzen.json"))):
        per.setdefault(f["properties"]["id"], set()).update(wie)
    d = lees(vlakken.OORDELEN)
    for x in d["waterlichamen"] + d["grondwaterlichamen"]:
        x["gemeenten"] = sorted(per.get(x["id"], []))
    los = [x["naam"] for x in d["waterlichamen"] if not x["gemeenten"]]
    print(f"zonder gemeente: {len(los)} {los[:10]}")
    schrijf(vlakken.OORDELEN, d)


def natuur(w):
    """Depositie per Natura 2000-gebied, met de gemeenten die het raken en die erbij in de buurt liggen."""
    import fetch_stikstof_aerius as m
    from importeer_krw_geometrie import normaliseer, omhullende, raakt
    m.BBOX_RD, haal = NEDERLAND_RD, m.features

    def features(url, laag, naam, offline, bbox=None, count=None, srs="EPSG:28992"):
        # Eigen cachenaam: het kader zit wel in de vraag, niet in de bestandsnaam.
        return haal(url, laag, f"nl-{naam}", offline, bbox, count, srs)

    m.features = features
    nu = datetime.now()
    sys.argv = ["natuur", "--uit", str(w), "--jaar", str(nu.year - 2), "--versie", f"opendata-{nu:%Y-%m}"]
    m.main()
    provincie = {g["adres"]: g["provincie"] for g in gemeenten()}
    grens = {a: normaliseer(v) for a, v in lees(w / "grenzen.json").items()}
    lagen = lees(w / "gebieden.geojson")["features"]
    raken = dict(zip([f["properties"]["id"] for f in lagen], koppel([f["geometry"] for f in lagen], grens)))
    kader = {}
    for a, v in grens.items():
        x0, y0, x1, y1 = omhullende(v["coordinates"])
        dy, dx = MARGE_KM / 111.2, MARGE_KM / 68.0
        x0, y0, x1, y1 = x0 - dx, y0 - dy, x1 + dx, y1 + dy
        kader[a] = {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
    dichtbij = {f["properties"]["id"]: {a for a, k in kader.items() if raakt(f["geometry"], k)} for f in lagen}
    d = lees(w / "depositie.json")
    for g in d["gebieden"]:
        g["gemeenten"] = sorted(raken.get(g["id"], []))
        g["omgeving"] = sorted(dichtbij.get(g["id"], set()) | set(g["gemeenten"]))
        g["provincies"] = sorted({provincie[a] for a in g["gemeenten"] or g["omgeving"]})
    print("zonder gemeente in de buurt:", [g["naam"] for g in d["gebieden"] if not g["omgeving"]])
    schrijf(w / "depositie.json", d)


def herkomst(w):
    import fetch_stikstof_herkomst as m
    haal = m.haal

    def zuinig(url, params, naam, offline, pogingen=3):
        # De buitenlandlagen zijn 16 MB per gebied: na het lezen weg uit de cache.
        data = haal(url, params, naam, offline, pogingen)
        if naam.startswith("abroad-"):
            for p in m.CACHE.glob(f"{naam}-*.bin"):
                p.unlink()
        return data

    # Vier tegelijk vooruit: de lagen samenvatten en alleen de samenvatting houden.
    d = lees(w / "depositie.json")
    m.haal, m.DEPOSITIE = zuinig, w / "depositie-herkomst.json"
    schrijf(m.DEPOSITIE, d)
    register = {str(m.veld(f["properties"], m.VELD_GEBIED_NAAM)).lower(): int(m.veld(f["properties"], m.VELD_GEBIED_ID))
                for f in m.features(m.WFS_RIVM, m.LAAG_GEBIEDEN, "n2k-areas", False)}
    namen = m.lagen_van(m.WFS_RIVM, False)
    ids = [i for g in d["gebieden"] if (i := register.get(g["naam"].lower())) and m.kies_abroadlaag(namen, i)]
    schoon = {}
    ophalen = m.features

    def vooruit(i):
        rijen = ophalen(m.WFS_RIVM, m.kies_abroadlaag(namen, i), f"abroad-{i}", False)
        schoon[f"abroad-{i}"] = [{"properties": {k: v for k, v in f["properties"].items()
                                                 if k.startswith("avg_") or k.lower() in m.VELD_LAND}} for f in rijen]
        print(f"  buitenland {i}: {len(rijen)} broncellen", flush=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(vooruit, ids))
    m.features = lambda url, laag, naam, *a, **k: schoon[naam] if naam in schoon else ophalen(url, laag, naam, *a, **k)
    sys.argv = ["herkomst"]
    m.main()


def ruimte(w):
    import fetch_stikstof_aerius as aerius
    import fetch_stikstof_ruimte as m
    # De koppeling hexagoon → gebied is dezelfde laag die `natuur` al ophaalde.
    laag = aerius.kies_laag(aerius.lagen_van(aerius.WFS_AERIUS, False, "aerius"), aerius.PATROON_HABITAT, "AERIUS")
    if laag != m.LAAG_KOPPEL:
        raise SystemExit(f"de koppellaag heet nu {laag}")
    rijen = aerius.features(aerius.WFS_AERIUS, laag, "nl-habitats", False, NEDERLAND_RD)

    def receptoren(gebieden, offline):
        id_van, uit = {n: i for i, n in gebieden}, {}
        for f in rijen:
            p = f["properties"]
            gid = id_van.get(p["natura2000_area_name"])
            if gid and p["zoom_level"] == m.KOPPEL_ZOOM:
                uit.setdefault(int(p["receptor_id"]), set()).add(gid)
        return uit

    m.receptoren_per_gebied = receptoren
    m.DEPOSITIE, m.UITVOER, sys.argv = w / "depositie.json", w / "ontwikkelruimte.json", ["ruimte"]
    m.main()


def zichtjaren(w):
    import fetch_stikstof_zichtjaren as m
    m.UIT, m.DEPOSITIE, m.RUIMTE = w, w / "depositie-herkomst.json", w / "ontwikkelruimte.json"
    sys.argv = ["zichtjaren"]
    m.main()
    (w / "zichtjaren.klaar").touch()


KLAAR = {"grenzen": "grenzen.json", "landbouw": "landbouw.json", "excretie": "excretie.json", "water": "water.klaar",
         "natuur": "natuur.klaar", "herkomst": "herkomst.klaar", "ruimte": "ruimte.klaar", "zichtjaren": "zichtjaren.klaar"}


def haal(w):
    def een(naam):
        if (w / KLAAR[naam]).exists():
            return f"{naam}: al in de werkmap"
        log = w / f"{naam}.log"
        with log.open("w", encoding="utf-8") as f:
            r = subprocess.run([sys.executable, "-u", __file__, "--stap", naam, "--werkmap", str(w)],
                               stdout=f, stderr=subprocess.STDOUT)
        if r.returncode:
            raise SystemExit(f"{naam} mislukt:\n{log.read_text(encoding='utf-8')[-1500:]}")
        (w / KLAAR[naam]).touch()
        return f"{naam}: opgehaald"
    with ThreadPoolExecutor(4) as pool:
        for ronde in RONDEN:
            for regel in pool.map(een, ronde):
                print(regel, flush=True)


# ── Splitsen ────────────────────────────────────────────────────────────

def deel(naam, d, eigen, buren, pv_naam):
    """Eén bestand, met alleen wat de gemeenten van deze provincie nodig hebben."""
    def hier(g):
        return bool(eigen & {*(g.get("omgeving") or []), *(g.get("gemeenten") or [])})
    if naam == "landbouw":
        nodig = eigen | {b for a in eigen for b in buren.get(a, [])}
        return {"metadata": {**d["metadata"], "vergelijking": {a: b for a, b in d["metadata"]["vergelijking"].items() if a in eigen}},
                "gebieden": {s: g for s, g in d["gebieden"].items() if s in nodig or g["soort"] == "land"
                             or (g["soort"] == "provincie" and g["naam"].startswith(pv_naam))}}
    if naam == "excretie":
        aandeel = {s: g for s, g in d["aandeel"].items() if s in eigen}
        provincies = {g["provincie"] for g in aandeel.values()} | {"nederland"}
        return {**d, "aandeel": aandeel, "uitscheiding": {s: g for s, g in d["uitscheiding"].items() if s in provincies}}
    if naam == "waterbodem":
        return {**d, "waterlichamen": [x for x in d["waterlichamen"] if hier(x)],
                "grondwaterlichamen": [x for x in d["grondwaterlichamen"] if hier(x)]}
    if naam == "depositie":
        return {**d, "gebieden": [g for g in d["gebieden"] if hier(g)]}
    b, k = d["bankruimte"], d["kdw_ruimte"]
    return {**d, "bankruimte": {**b, "gebieden": [g for g in b["gebieden"] if hier(g)],
                                "zonder_ruimte": [g for g in b["zonder_ruimte"] if hier(g)]},
            "kdw_ruimte": {**k, "jaren": [{**j, "gebieden": [g for g in j["gebieden"] if hier(g)]} for j in k["jaren"]]}}


def splits(w):
    from fetch_jeugd_signalen import ALLE_PROVINCIES
    per_provincie = {}
    for g in gemeenten():
        per_provincie.setdefault(g["provincie"], set()).add(g["adres"])
    buren = lees(w / "buren.json")
    bron = {n: lees(w / f"{b}.json") for n, b in (("landbouw", "landbouw"), ("excretie", "excretie"), ("waterbodem", "waterbodem"),
                                                 ("depositie", "depositie-herkomst"), ("ontwikkelruimte", "ontwikkelruimte"))}
    vlakken = {"waterlichamen": lees(w / "waterlichamen.geojson")["features"], "gebieden": lees(w / "gebieden.geojson")["features"]}
    totaal = 0
    for naam, eigen in per_provincie.items():
        pv = ALLE_PROVINCIES[naam]
        doel = LANDELIJK / "provincie" / pv / "stikstof"
        # Het CBS schrijft Friesland als 'Fryslân'.
        uit = {n: deel(n, d, eigen, buren, "Frysl" if naam == "Friesland" else naam) for n, d in bron.items()}
        ids = {"waterlichamen": {x["id"] for x in uit["waterbodem"]["waterlichamen"]},
               "gebieden": {x["id"] for x in uit["depositie"]["gebieden"]}}
        for n, d in uit.items():
            schrijf(doel / f"{n}.json", d)
        for n, fs in vlakken.items():
            schrijf(doel / f"{n}.geojson", {"type": "FeatureCollection", "features": [f for f in fs if f["properties"]["id"] in ids[n]]})
        maat = sum(p.stat().st_size for p in doel.iterdir())
        totaal += maat
        print(f"  {pv} {naam}: {len(eigen)} gemeenten, {len(ids['waterlichamen'])} waterlichamen, "
              f"{len(ids['gebieden'])} natuurgebieden, {maat / 1e6:.1f} MB")
    print(f"geschreven: {totaal / 1e6:.1f} MB")


def zelftest():
    eigen, buren = {"a"}, {"a": ["b"]}
    l = {"metadata": {"vergelijking": {"a": ["b"], "c": []}},
         "gebieden": {"a": {"soort": "gemeente"}, "b": {"soort": "gemeente"}, "c": {"soort": "gemeente"},
                      "nederland": {"soort": "land"}, "provincie-x": {"soort": "provincie", "naam": "X (PV)"},
                      "provincie-y": {"soort": "provincie", "naam": "Y (PV)"}}}
    r = deel("landbouw", l, eigen, buren, "X")
    assert set(r["gebieden"]) == {"a", "b", "nederland", "provincie-x"} and set(r["metadata"]["vergelijking"]) == {"a"}
    e = {"aandeel": {"a": {"provincie": "provincie-x"}, "c": {"provincie": "provincie-y"}},
         "uitscheiding": {"provincie-x": 1, "provincie-y": 2, "nederland": 3}}
    r = deel("excretie", e, eigen, buren, "X")
    assert set(r["aandeel"]) == {"a"} and set(r["uitscheiding"]) == {"provincie-x", "nederland"}
    g = [{"id": "1", "omgeving": ["a", "z"], "gemeenten": []}, {"id": "2", "omgeving": ["z"], "gemeenten": []}]
    assert [x["id"] for x in deel("depositie", {"gebieden": g}, eigen, buren, "X")["gebieden"]] == ["1"]
    w = [{"id": "1", "gemeenten": ["a"]}, {"id": "2", "gemeenten": ["z"]}]
    assert [x["id"] for x in deel("waterbodem", {"waterlichamen": w, "grondwaterlichamen": w}, eigen, buren, "X")["waterlichamen"]] == ["1"]
    assert in_porties(list(range(30)), lambda d: d) == list(range(30))
    print("zelftest ok")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--werkmap", type=Path)
    p.add_argument("--stap", choices=list(KLAAR), help=argparse.SUPPRESS)
    p.add_argument("--zelftest", action="store_true")
    a = p.parse_args()
    if a.zelftest:
        return zelftest()
    if a.stap:
        return globals()[a.stap](a.werkmap.resolve())
    with tempfile.TemporaryDirectory() as t:
        w = (a.werkmap or Path(t)).resolve()
        w.mkdir(parents=True, exist_ok=True)
        haal(w)
        splits(w)


if __name__ == "__main__":
    main()
