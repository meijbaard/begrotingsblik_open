#!/usr/bin/env python3
"""Maakt de landelijke bestanden waarmee elke gemeente te kiezen en te vergelijken is.

Leest wat `fetch_iv3_gemeenten.py --alles` schreef (data/landelijk/index.json en
data/iv3/gemeente/*.json) en rekent alleen op; er gaat niets het netwerk op.

    data/landelijk/gemeenten.json   de gemeenten die nu bestaan: code, adres, naam, provincie
    data/landelijk/netto.json       netto lasten per klassiek taakveld en jaar, × €1.000

netto.json is er zodat een vergelijking met heel Nederland één verzoek is en geen
342. Een jaarrekening die een gemeente niet leverde, ontbreekt; hij is nooit nul.

    python3 scripts/maak_landelijk.py
    python3 scripts/maak_landelijk.py --zelftest
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

WORTEL = Path(__file__).parent.parent
IV3 = WORTEL / "data" / "iv3"
UIT = WORTEL / "data" / "landelijk"
REGISTER = WORTEL / "data" / "gemeenten" / "index.json"
JAREN = 6       # zoveel jaarrekeningen; de site vergelijkt over de laatste vier van een gemeente

# De officiële naam is niet hoe iemand zoekt of een adres intikt.
ANDERE_NAAM = {"GM0518": "Den Haag", "GM0796": "Den Bosch"}
# Nooit een gemeente: deze voorvoegsels zijn van de site zelf.
GERESERVEERD = {"www", "mail", "api", "data", "schil", "assets", "vendor"}
ADRES_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def adres_van(naam: str) -> str:
    """'Súdwest-Fryslân' → 'sudwest-fryslan': bruikbaar als voorvoegsel van een domein."""
    kaal = unicodedata.normalize("NFKD", naam).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", kaal).strip("-")


def zonder_toevoeging(naam: str) -> str:
    return naam.split("(")[0].strip()


def kies_lijst(index: dict, register: list[dict]) -> list[dict]:
    """De gemeenten die in het jongste jaar bestaan, met een uniek adres."""
    laatste = max(index["selectie"]["jaren"])
    nu = [g for g in index["gemeenten"] if laatste in g["jaren"]]
    kaal: dict[str, int] = {}
    for g in nu:
        kaal[zonder_toevoeging(g["naam"])] = kaal.get(zonder_toevoeging(g["naam"]), 0) + 1
    slugs = {g["slug"] for g in register}
    uit = []
    for g in nu:
        naam = zonder_toevoeging(g["naam"])
        if kaal[naam] > 1:              # Bergen (L.) en Bergen (NH.)
            naam = g["naam"]
        rij = {"code": g["code"], "adres": g.get("slug") or adres_van(naam), "naam": naam,
               "provincie": g["provincie"]}
        if g["code"] in ANDERE_NAAM:
            # Het gangbare woord wint in het adres; het officiële blijft werken.
            rij |= {"adres": adres_van(ANDERE_NAAM[g["code"]]), "adres_ook": rij["adres"], "ook": ANDERE_NAAM[g["code"]]}
        uit.append(rij)
    adressen = [r[k] for r in uit for k in ("adres", "adres_ook") if k in r]
    fout = [a for a in adressen if adressen.count(a) > 1 or a in GERESERVEERD or not ADRES_RE.match(a) or len(a) > 63]
    if fout:
        raise SystemExit(f"adres dubbel, gereserveerd of ongeldig: {sorted(set(fout))}")
    if weg := slugs - set(adressen):
        raise SystemExit(f"gemeenten uit data/gemeenten/index.json ontbreken: {sorted(weg)}")
    return sorted(uit, key=lambda r: r["naam"].lstrip("'").lower())


def netto(gemeente: dict, taakvelden: dict, codes: list[str], jaren: list[int]) -> dict[str, list[int]]:
    """jaar → netto lasten (lasten min baten) per klassiek taakveld, in de volgorde van codes."""
    uit = {}
    for jaar in jaren:
        lev = (gemeente["jaren"].get(str(jaar)) or {}).get("jaarrekening")
        if not lev:
            continue
        som = dict.fromkeys(codes, 0)
        for code, d in lev["taakvelden"].items():
            som[taakvelden[code].get("ouder") or code] += d["l"] - d["b"]
        uit[str(jaar)] = [som[c] for c in codes]
    return uit


def lees(pad: Path) -> dict:
    return json.loads(pad.read_text(encoding="utf-8"))


def schrijf(pad: Path, data: dict) -> None:
    pad.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"  {pad.relative_to(WORTEL)}: {pad.stat().st_size / 1000:.0f} kB")


def zelftest() -> int:
    assert adres_van("Súdwest-Fryslân") == "sudwest-fryslan"
    assert adres_van("'s-Gravenhage") == "s-gravenhage"
    assert adres_van("Bergen (NH.)") == "bergen-nh"
    g = lambda c, n, j, **k: {"code": c, "naam": n, "provincie": "P", "jaren": j, **k}
    index = {"selectie": {"jaren": [2025, 2026]}, "gemeenten": [
        g("GM0001", "Utrecht (gemeente)", [2025, 2026]), g("GM0002", "Bergen (L.)", [2026]),
        g("GM0003", "Bergen (NH.)", [2026]), g("GM0004", "Oud", [2025]),
        g("GM0518", "'s-Gravenhage (gemeente)", [2026]), g("GM0005", "Soest", [2026], slug="soest")]}
    r = {x["code"]: x for x in kies_lijst(index, [{"slug": "soest"}])}
    assert "GM0004" not in r, "een opgeheven gemeente is niet te kiezen"
    assert r["GM0001"]["naam"] == "Utrecht" and r["GM0001"]["adres"] == "utrecht"
    assert (r["GM0002"]["adres"], r["GM0003"]["adres"]) == ("bergen-l", "bergen-nh")
    assert (r["GM0518"]["adres"], r["GM0518"]["adres_ook"]) == ("den-haag", "s-gravenhage")
    tv = {"1.1": {}, "6.7": {}, "6.71": {"ouder": "6.7"}}
    gem = {"jaren": {"2024": {"jaarrekening": {"taakvelden": {
        "1.1": {"l": 10, "b": 4}, "6.7": {"l": 1, "b": 0}, "6.71": {"l": 5, "b": 7}}}}, "2025": {"begroting": {}}}}
    assert netto(gem, tv, ["1.1", "6.7"], [2024, 2025]) == {"2024": [6, -1]}
    print("zelftest geslaagd")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--zelftest", action="store_true")
    if ap.parse_args().zelftest:
        return zelftest()
    index, tv = lees(UIT / "index.json"), lees(IV3 / "taakvelden.json")
    lijst = kies_lijst(index, lees(REGISTER)["gemeenten"])
    bestanden = {r["code"]: lees(IV3 / "gemeente" / f"{r['code']}.json") for r in lijst}
    met = sorted({int(j) for b in bestanden.values() for j, d in b["jaren"].items() if "jaarrekening" in d})
    jaren = met[-JAREN:]
    codes = tv["klassiek"]
    per = {c: netto(b, tv["taakvelden"], codes, jaren) for c, b in bestanden.items()}
    datum = index["metadata"]["gegenereerd_op"]
    schrijf(UIT / "gemeenten.json", {"schema": "landelijk-gemeenten/1", "gegenereerd_op": datum,
                                     "bron": "cbs_gebieden", "gemeenten": lijst})
    schrijf(UIT / "netto.json", {"schema": "landelijk-netto/1", "gegenereerd_op": datum,
                                 "bron": "cbs_iv3_gemeenten", "eenheid": "× €1.000",
                                 "wat": "Netto lasten (lasten min baten) uit de jaarrekening per klassiek Iv3-taakveld.",
                                 "jaren": jaren, "taakvelden": codes, "gemeenten": per})
    for j in jaren:
        print(f"  {j}: {sum(str(j) in p for p in per.values())} van {len(lijst)} jaarrekeningen")
    return 0


if __name__ == "__main__":
    sys.exit(main())
