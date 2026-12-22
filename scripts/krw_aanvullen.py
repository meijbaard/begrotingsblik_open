#!/usr/bin/env python3
"""Vul de KRW-data aan voor één gemeente, zonder de rest opnieuw te importeren.

    python3 scripts/krw_aanvullen.py <slug> <map met oordelen> <map met geometrie>

WAAROM NIET GEWOON importeer_krw.py OPNIEUW
    waterbodem.json is in augustus 2026 samengesteld uit Utrechtse exports van
    toen. Een herimport met de exports van nu levert iets anders op (bij de
    proef in december 2026: 60 in plaats van 94 oppervlaktewaterlichamen, en
    andere grondwateroordelen). Een nieuwe gemeente aansluiten mag de cijfers
    van de andere niet stil vervangen. Dit script draait de twee importers op
    een kopie, neemt daaruit alleen wat de nieuwe gemeente raakt en zet de
    rest terug:
      - een waterlichaam dat er nog niet was, komt erbij, met zijn vlak;
      - een waterlichaam dat er al was, houdt zijn oordelen en krijgt alleen
        de gemeente in `gemeenten` erbij.

Draai hierna: node scripts/valideer_stikstof.mjs
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WORTEL = Path(__file__).resolve().parent.parent
OORDELEN = WORTEL / "data" / "stikstof" / "waterbodem.json"
VLAKKEN = WORTEL / "data" / "stikstof" / "waterlichamen.geojson"


def inspringing(tekst: str):
    for n in (2, 1):
        if tekst.startswith("{\n" + " " * n + '"'):
            return n
    return None


def schrijf(pad: Path, obj, origineel: str) -> None:
    n = inspringing(origineel)
    tekst = json.dumps(obj, ensure_ascii=False, indent=n, separators=None if n else (",", ":"))
    pad.write_text(tekst + ("\n" if origineel.endswith("\n") else ""), encoding="utf-8")


def main() -> int:
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    slug, oordelen, geometrie = sys.argv[1], sys.argv[2], sys.argv[3]
    tekst_b, tekst_g = OORDELEN.read_text(encoding="utf-8"), VLAKKEN.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as t:
        kopie = Path(t)
        shutil.copy(OORDELEN, kopie / "waterbodem.json")
        shutil.copy(VLAKKEN, kopie / "waterlichamen.geojson")
        try:
            for opdracht in (["importeer_krw.py", oordelen], ["importeer_krw_geometrie.py", geometrie]):
                subprocess.run([sys.executable, str(WORTEL / "scripts" / opdracht[0]), opdracht[1]],
                               check=True, stdout=subprocess.DEVNULL)
            nieuw_b = json.loads(OORDELEN.read_text(encoding="utf-8"))
            nieuw_g = json.loads(VLAKKEN.read_text(encoding="utf-8"))
        finally:
            shutil.copy(kopie / "waterbodem.json", OORDELEN)
            shutil.copy(kopie / "waterlichamen.geojson", VLAKKEN)

    b, g = json.loads(tekst_b), json.loads(tekst_g)
    erbij, aangevuld = [], []
    for soort in ("waterlichamen", "grondwaterlichamen"):
        bestaand = {x["id"]: x for x in b[soort]}
        for x in nieuw_b.get(soort, []):
            if slug not in (x.get("gemeenten") or []):
                continue
            if x["id"] in bestaand:
                gm = bestaand[x["id"]].setdefault("gemeenten", [])
                if slug not in gm:
                    gm.append(slug)
                    gm.sort()
                    aangevuld.append(x["id"])
            else:
                b[soort].append({**x, "gemeenten": [slug]})
                erbij.append(x["id"])
    al = {f["properties"]["id"] for f in g["features"]}
    g["features"].extend(f for f in nieuw_g["features"]
                         if f["properties"]["id"] in set(erbij) and f["properties"]["id"] not in al)
    schrijf(OORDELEN, b, tekst_b)
    schrijf(VLAKKEN, g, tekst_g)
    print(f"{slug}: {len(erbij)} waterlichamen erbij ({', '.join(erbij) or '-'}), "
          f"{len(aangevuld)} aangevuld ({', '.join(aangevuld) or '-'})")
    print("Vul metadata.bron_aanvulling in waterbodem.json aan met de herkomst van de download.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
