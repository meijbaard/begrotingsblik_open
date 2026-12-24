#!/usr/bin/env python3
"""De domeincijfers voor alle gemeenten → data/landelijk/provincie/PVxx/

De ophaalscripts voor Jeugd, Wmo, Gezondheid, Afval, Onderwijs, Wonen, Vrije tijd,
Buitenruimte en Arbeidsmarkt halen standaard de gemeenten van data/iv3/index.json op.
Dit script draait dezelfde scripts met heel Nederland als lijst, in een werkmap, en
splitst de uitkomst per provincie. Er staat hier dus geen rekenregel: die staan in de
scripts zelf.

    data/landelijk/provincie/PV21/jeugd/gebruik.json    zelfde vorm als data/jeugd/gebruik.json
    data/landelijk/provincie/PV21/sociaal/wmo.json      zelfde vorm als data/sociaal/wmo.json
    data/landelijk/provincie/PV21/uwv.json              zelfde vorm als data/uwv_arbeidsmarkt.js
    data/landelijk/basisscholen/<adres>.json

Per provincie, omdat een pagina de gemeente vergelijkt met haar provincie en haar
jeugdzorgregio: heel Nederland in één bestand is te zwaar voor een telefoon. Leden van
een jeugdzorgregio die over de provinciegrens liggen, gaan mee. Nederland, de
provincies, de GGD-regio's en de grootteklassen staan in elk bestand.

    python3 scripts/fetch_per_provincie.py                    alles ophalen en schrijven
    python3 scripts/fetch_per_provincie.py --werkmap MAP      antwoorden bewaren en hergebruiken
    python3 scripts/fetch_per_provincie.py --zelftest         de splitsing, zonder netwerk

Alleen de standaardbibliotheek.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

WORTEL = Path(__file__).resolve().parent.parent
LANDELIJK = WORTEL / "data" / "landelijk"
SOCIAAL = ["wmo", "afval", "inclusie", "gezondheid", "kaart"]
DOMEINEN = ["wonen", "onderwijs", "vrijetijd", "buitenruimte", "basisscholen"]
# Een ronde begint pas als de vorige klaar is: signalen levert de GGD-indeling, en
# vrijetijd en buitenruimte nemen cijfers over van gezondheid en afval.
RONDEN = [["jeugd", "signalen", "uwv"], [*SOCIAAL, "wonen", "onderwijs", "basisscholen"],
          ["vrijetijd", "buitenruimte"]]


def lees(pad):
    return json.loads(Path(pad).read_text(encoding="utf-8"))


# ── De werkmap: dezelfde indeling als de repo, met heel Nederland als lijst ──

def lijst(index, gemeenten):
    """De Iv3-index met alleen de gemeenten van nu, met hun naam en adres op de site."""
    per = {g["code"]: g for g in index["gemeenten"]}
    return {**index, "gemeenten": [{**per[g["code"]], "naam": g["naam"], "slug": g["adres"]} for g in gemeenten]}


def zet_werkmap(w):
    for m in ("iv3", "jeugd", "sociaal", "gemeenten"):
        (w / "data" / m).mkdir(parents=True, exist_ok=True)
    gem = lees(LANDELIJK / "gemeenten.json")["gemeenten"]
    index = lijst(lees(LANDELIJK / "index.json"), gem)
    (w / "data/iv3/index.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    (w / "data/gemeenten/index.json").write_text(
        json.dumps({"gemeenten": [{"slug": g["adres"], "naam": g["naam"]} for g in gem]}), encoding="utf-8")
    for naam in ("gemeente", "taakvelden.json"):
        link = w / "data/iv3" / naam
        if not link.exists():
            link.symlink_to(WORTEL / "data/iv3" / naam)


def stap(naam, w):
    """Eén bestaand script, met zijn paden naar de werkmap gewezen."""
    import fetch_jeugd_cbs as jeugd
    jeugd.WORTEL, jeugd.UIT, jeugd.IV3_INDEX = w, w / "data/jeugd", w / "data/iv3/index.json"
    if naam == "jeugd":
        module, argv = jeugd, []
    elif naam == "signalen":
        import fetch_jeugd_signalen as module
        module.WORTEL, module.UIT, argv = w, w / "data/jeugd/signalen.json", []
    elif naam == "uwv":
        import fetch_uwv_arbeidsmarkt as module
        module.OUTPUT_PATH = w / "data/uwv_arbeidsmarkt.js"
        module.GEMEENTEN_INDEX, module.IV3_INDEX = w / "data/gemeenten/index.json", w / "data/iv3/index.json"
        module.main()
        return
    else:
        import fetch_sociaal as module
        module.WORTEL, module.UIT, module.IV3 = w, w / "data/sociaal", w / "data/iv3"
        module.SIGNALEN = w / "data/jeugd/signalen.json"
        if naam in DOMEINEN:
            import fetch_domeinen as module
            module.WORTEL, module.UIT, module.GEMEENTEN_DIR = w, w / "data/sociaal", w / "data/gemeenten"
        argv = ["--alleen", naam]
    sys.argv = [naam, *argv]
    module.main()


def klaar(naam, w):
    if naam == "basisscholen":
        return any((w / "data/gemeenten").glob("*/basisscholen.json"))
    pad = {"jeugd": "jeugd/regios.json", "signalen": "jeugd/signalen.json", "uwv": "uwv_arbeidsmarkt.js",
           "kaart": "sociaal/gemeenten.json"}.get(naam, f"sociaal/{naam}.json")
    return (w / "data" / pad).exists()


def haal(w):
    def een(naam):
        if klaar(naam, w):
            return f"{naam}: al in de werkmap"
        log = w / f"{naam}.log"
        with log.open("w", encoding="utf-8") as f:
            r = subprocess.run([sys.executable, "-u", __file__, "--stap", naam, "--werkmap", str(w)],
                               stdout=f, stderr=subprocess.STDOUT)
        if r.returncode:
            raise SystemExit(f"{naam} mislukt:\n{log.read_text(encoding='utf-8')[-1500:]}")
        return f"{naam}: opgehaald"
    # Vier tegelijk: het CBS verdraagt dat, en meer versnelt het niet.
    with ThreadPoolExecutor(4) as pool:
        for ronde in RONDEN:
            for regel in pool.map(een, ronde):
                print(regel, flush=True)


# ── Splitsen ────────────────────────────────────────────────────────────

def leden_van(provincie, regios):
    """De gemeenten van een provincie, plus wie in dezelfde jeugdzorgregio's zit."""
    eigen = {c for c, p in regios["provincie"].items() if p == provincie}
    jz = {regios["gemeenten"][c]["jeugdregio"] for c in eigen if c in regios["gemeenten"]}
    return eigen | {c for c, g in regios["gemeenten"].items() if g["jeugdregio"] in jz}


def beperk(data, leden, jeugdregios):
    """Alleen de gebieden die bij deze provincie horen; wat geen gemeente of
    jeugdzorgregio is (Nederland, provincie, GGD-regio, grootteklasse) blijft."""
    def mag(code):
        return code in leden if code.startswith("GM") else code in jeugdregios if code.startswith("JZ") else True
    uit = dict(data)
    if "gebieden" in data:
        uit["gebieden"] = {c: g for c, g in data["gebieden"].items() if mag(c)}
        ggd = {g.get("ggdregio") for c, g in uit["gebieden"].items() if c.startswith("GM")}
        uit["gebieden"] = {c: g for c, g in uit["gebieden"].items() if not c.startswith("GG") or c in ggd}
    if "features" in data:
        uit["features"] = [f for f in data["features"] if f["properties"]["code"] in leden]
    if "jeugdregios" in data:
        uit["gemeenten"] = {c: g for c, g in data["gemeenten"].items() if c in leden}
        uit["jeugdregios"] = {c: g for c, g in data["jeugdregios"].items() if c in jeugdregios}
    if "spreiding" in data:
        uit["spreiding"] = {s: {**v, "gemeenten": {c: g for c, g in v["gemeenten"].items() if c in leden}}
                            for s, v in data["spreiding"].items()}
    return uit


def beperk_uwv(d, adressen):
    m = d["metadata"]
    per = {s: r for s, r in m["arbeidsmarktregio_per_gemeente"].items() if s in adressen}
    regios = {*per.values(), "nederland"}
    return {"metadata": {**m, "regios": {s: c for s, c in m["regios"].items() if s in adressen or s == "nederland"},
                         "arbeidsmarktregio_per_gemeente": per,
                         "arbeidsmarktregio_labels": {a: n for a, n in m["arbeidsmarktregio_labels"].items() if a in regios}},
            "uitkeringen": {s: r for s, r in d["uitkeringen"].items() if s in adressen or s == "nederland"},
            "ww_seizoengecorrigeerd": {a: r for a, r in d["ww_seizoengecorrigeerd"].items() if a in regios}}


def splits(w):
    from fetch_jeugd_cbs import naar_tekst
    from fetch_jeugd_signalen import ALLE_PROVINCIES
    from fetch_sociaal import compact
    gem = lees(LANDELIJK / "gemeenten.json")["gemeenten"]
    adres = {g["code"]: g["adres"] for g in gem}
    regios = {**lees(w / "data/jeugd/regios.json"),
              "provincie": {g["code"]: ALLE_PROVINCIES[g["provincie"]] for g in gem}}
    ontbreekt = set(adres) - set(regios["gemeenten"])
    if ontbreekt:
        raise SystemExit(f"geen jeugdzorgregio voor {sorted(ontbreekt)}")
    uwv = (w / "data/uwv_arbeidsmarkt.js").read_text(encoding="utf-8")
    uwv = json.loads(uwv[uwv.index("window.UWV_DATA = ") + 18:].strip().rstrip(";"))
    bronnen = {f"{m}/{p.name}": lees(p) for m in ("jeugd", "sociaal") for p in sorted((w / "data" / m).glob("*.json"))}
    totaal = n = 0
    for pv in ALLE_PROVINCIES.values():
        leden = leden_van(pv, regios)
        jz = {regios["gemeenten"][c]["jeugdregio"] for c in leden if regios["provincie"][c] == pv}
        uit = {"uwv.json": json.dumps(beperk_uwv(uwv, {adres[c] for c in leden}), ensure_ascii=False) + "\n"}
        for pad, data in bronnen.items():
            deel = beperk(data, leden, jz)
            uit[pad] = compact(deel) if "features" in deel else naar_tekst(deel)
        for pad, tekst in uit.items():
            doel = LANDELIJK / "provincie" / pv / pad
            doel.parent.mkdir(parents=True, exist_ok=True)
            doel.write_text(tekst, encoding="utf-8")
            totaal, n = totaal + len(tekst.encode()), n + 1
    # De verwerkte gemeenten hebben hun scholen al in data/gemeenten/<slug>/.
    eigen = {g["slug"] for g in lees(WORTEL / "data/gemeenten/index.json")["gemeenten"]}
    (LANDELIJK / "basisscholen").mkdir(exist_ok=True)
    for p in sorted((w / "data/gemeenten").glob("*/basisscholen.json")):
        if p.parent.name not in eigen:
            tekst = json.dumps(lees(p), ensure_ascii=False, separators=(",", ":")) + "\n"
            (LANDELIJK / "basisscholen" / f"{p.parent.name}.json").write_text(tekst, encoding="utf-8")
            totaal, n = totaal + len(tekst.encode()), n + 1
    print(f"geschreven: {n} bestanden, {totaal / 1e6:.1f} MB")


def zelftest():
    regios = {"provincie": {"GM1": "PV1", "GM2": "PV2", "GM3": "PV2"},
              "gemeenten": {"GM1": {"jeugdregio": "JZ1"}, "GM2": {"jeugdregio": "JZ1"}, "GM3": {"jeugdregio": "JZ2"}}}
    assert leden_van("PV1", regios) == {"GM1", "GM2"}, "een regiogenoot over de grens gaat mee"
    d = {"gebieden": {"GM1": {"ggdregio": "GG1"}, "GM3": {"ggdregio": "GG2"}, "GG1": {}, "GG2": {}, "JZ1": {}, "JZ2": {},
                      "NL01": {}, "PV2": {}, "A00": {}}}
    assert set(beperk(d, {"GM1", "GM2"}, {"JZ1"})["gebieden"]) == {"GM1", "GG1", "JZ1", "NL01", "PV2", "A00"}
    u = {"metadata": {"arbeidsmarktregio_per_gemeente": {"a": "x", "b": "y"}, "arbeidsmarktregio_labels": {"x": "X", "y": "Y"},
                      "regios": {"a": "GM1", "b": "GM2", "nederland": "NL01"}},
         "uitkeringen": {"a": 1, "b": 2, "nederland": 3}, "ww_seizoengecorrigeerd": {"x": 1, "y": 2, "nederland": 3}}
    b = beperk_uwv(u, {"a"})
    assert set(b["uitkeringen"]) == {"a", "nederland"} and set(b["ww_seizoengecorrigeerd"]) == {"x", "nederland"}
    i = lijst({"gemeenten": [{"code": "GM1", "naam": "A (gemeente)"}, {"code": "GM9", "naam": "weg"}]},
              [{"code": "GM1", "naam": "A", "adres": "a"}])
    assert i["gemeenten"] == [{"code": "GM1", "naam": "A", "slug": "a"}]
    print("zelftest ok")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--werkmap", type=Path)
    p.add_argument("--stap", help=argparse.SUPPRESS)
    p.add_argument("--zelftest", action="store_true")
    a = p.parse_args()
    if a.zelftest:
        return zelftest()
    if a.stap:
        return stap(a.stap, a.werkmap.resolve())
    with tempfile.TemporaryDirectory() as t:
        w = (a.werkmap or Path(t)).resolve()
        zet_werkmap(w)
        haal(w)
        splits(w)


if __name__ == "__main__":
    main()
