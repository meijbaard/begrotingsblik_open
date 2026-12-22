#!/usr/bin/env python3
"""Download: KRW-bestanden uit de downloadmodule van het Waterkwaliteitsportaal.

    python3 scripts/haal_krw.py --onderwerpen
    python3 scripts/haal_krw.py <lege map> --onderwerp 11 --jaar 2025 --provincie "Provincie Zuid-Holland"
    python3 scripts/haal_krw.py <lege map> --onderwerp 2 --jaar 2025 --nederland

HOE HET WERKT
    De module op wkp.rws.nl (december 2026) is een Angular-app
    boven een kleine REST-api: GET .../options/themes-and-subjects geeft de
    onderwerpen, GET .../options/filter-values?subject_id=N de jaren en
    gebieden, en POST .../download levert een zip. Geen login nodig. Dit
    script doet precies wat de knop "Download gegevens" doet, en niet meer.

    Nuttige onderwerpen (id's uit themes-and-subjects):
      11  KRW-toestandsoordelen OW      13  KRW-toestandsoordelen GW
       2  oppervlaktewaterlichamen-geometrie (.gpkg, alleen Nederland)
       3  grondwaterlichamen-geometrie (.gpkg, alleen Nederland)

    Daarna gaat het verder met importeer_krw.py en importeer_krw_geometrie.py,
    of, om alleen één gemeente aan te vullen, met krw_aanvullen.py.

DE DOWNLOAD IS ONBETROUWBARE DATA
    Hij gaat in een nieuwe, lege map (die mag nog niet bestaan), en een zip
    met een pad dat uit die map wil, wordt geweigerd.

Alleen de standaardbibliotheek.
"""
import argparse
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

API = "https://wkp.rws.nl/api/v1/data-downloads"
UA = "Begrotingsblik-datapijplijn/1.0 (gemeentelijk dashboard; begrotingsblik.nl)"


def vraag(url: str, data: bytes | None = None, timeout: int = 120) -> bytes:
    kop = {"User-Agent": UA, "Accept": "*/*"}
    if data is not None:
        kop["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=kop), timeout=timeout) as r:
        return r.read()


def veilig_uitpakken(data: bytes, map_: Path) -> list[str]:
    z = zipfile.ZipFile(io.BytesIO(data))
    wortel = map_.resolve()
    for naam in z.namelist():
        doel = (wortel / naam).resolve()
        if wortel not in doel.parents:
            raise SystemExit(f"Onveilig pad in de zip, niets uitgepakt: {naam}")
    z.extractall(wortel)
    return z.namelist()


def zelftest() -> int:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../ontsnapt.txt", "x")
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        try:
            veilig_uitpakken(buf.getvalue(), Path(t))
        except SystemExit:
            print("zelftest geslaagd")
            return 0
    print("zelftest MISLUKT: een pad buiten de map werd uitgepakt")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("map", nargs="?", help="nieuwe, lege map voor de download")
    ap.add_argument("--onderwerpen", action="store_true", help="toon de onderwerpen en stop")
    ap.add_argument("--opties", type=int, metavar="ID", help="toon jaren en gebieden van een onderwerp")
    ap.add_argument("--onderwerp", type=int)
    ap.add_argument("--jaar", type=int)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--provincie", help='bv. "Provincie Zuid-Holland"')
    g.add_argument("--waterbeheerder", help='bv. "Hoogheemraadschap van Rijnland"')
    g.add_argument("--nederland", action="store_true")
    ap.add_argument("--zelftest", action="store_true")
    a = ap.parse_args()

    if a.zelftest:
        return zelftest()
    if a.onderwerpen:
        for thema in json.loads(vraag(f"{API}/options/themes-and-subjects")):
            print(thema.get("name"))
            for o in thema.get("subjects", []):
                print(f"  {o.get('id'):>3}  {o.get('name')}")
        return 0
    if a.opties is not None:
        print(json.dumps(json.loads(vraag(f"{API}/options/filter-values?subject_id={a.opties}")),
                         ensure_ascii=False, indent=1))
        return 0
    if not (a.map and a.onderwerp and a.jaar and (a.provincie or a.waterbeheerder or a.nederland)):
        ap.error("geef een map, --onderwerp, --jaar en een gebied")

    if a.nederland:
        niveau, gebied = "nederland", "Nederland"
    elif a.provincie:
        niveau, gebied = "provincie", a.provincie
    else:
        niveau, gebied = "waterbeheerder", a.waterbeheerder
    doel = Path(a.map)
    doel.mkdir(parents=True, exist_ok=False)
    verzoek = [{"subjectId": a.onderwerp, "year": a.jaar, "areaLevel": niveau, "areaName": gebied}]
    data = vraag(f"{API}/download", json.dumps(verzoek).encode(), timeout=900)
    namen = veilig_uitpakken(data, doel)
    print(f"{doel}: {len(data)} bytes")
    for n in namen:
        print(f"  {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
