#!/usr/bin/env python3
"""Haalt per gemeente het gemeentewapen op, met maker en licentie.

Het wapen en niet het logo: een logo is een beschermd merk van de gemeente en zou
de site op een officiële gemeentesite laten lijken. Een wapen is bij koninklijk
besluit verleend; de tekening ervan heeft wel een maker, en die staat erbij.

Wikidata koppelt de CBS-gemeentecode (P382) aan het wapen (P94) op Wikimedia
Commons, dus er wordt nergens op naam geraden. Alleen licenties op TOEGESTAAN
komen binnen; de rest wordt gemeld en overgeslagen.

    assets/wapens/GM0351.png      verkleind, als plaatje (geen svg: dat kan code bevatten)
    data/landelijk/wapens.json    per code: bestand, maker, licentie, bronpagina

    python3 scripts/fetch_wapens.py
    python3 scripts/fetch_wapens.py --zelftest
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

WORTEL = Path(__file__).parent.parent
LIJST = WORTEL / "data" / "landelijk" / "gemeenten.json"
UIT = WORTEL / "data" / "landelijk" / "wapens.json"
MAP = WORTEL / "assets" / "wapens"
CACHE = Path(__file__).parent / ".cache" / "wapens"
# Commons weigert plaatjes aan afnemers zonder contactadres. Geef er zelf een mee:
#     WAPENS_CONTACT=... python3 scripts/fetch_wapens.py
CONTACT = os.environ.get("WAPENS_CONTACT", "").strip()
UA = {"User-Agent": f"begrotingsblik/1.0 (wapens{'; ' + CONTACT if CONTACT else ''})"}
WIKIDATA = "https://query.wikidata.org/sparql"
COMMONS = "https://commons.wikimedia.org/w/api.php"
# De host voor verkleinde plaatjes die Commons zelf opgeeft; upload.wikimedia.org
# weigert ze aan scripts.
PLAATJES = ("https://thumb.wikimedia.org/", "https://upload.wikimedia.org/")
BREEDTE = 120  # een standaardmaat van Commons
MAX_BYTES = 200_000
PNG = b"\x89PNG\r\n\x1a\n"
# Vrij, of vrij met naamsvermelding (en die staat op de site).
TOEGESTAAN = re.compile(r"^(public domain|pd\b.*|cc0.*|cc by(-sa)? \d\.\d.*|no restrictions|attribution)$", re.I)
QUERY = """SELECT ?code ?wapen WHERE { ?g wdt:P31/wdt:P279* wd:Q2039348 ; p:P382/ps:P382 ?code ; wdt:P94 ?wapen . }"""


def haal(url: str, soort: str = "application/json", pogingen: int = 10) -> bytes:
    for n in range(pogingen):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, "Accept": soort}), timeout=60) as r:
                return r.read(5_000_000)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or n == pogingen - 1:
                raise
            wacht = e.headers.get("Retry-After") or ""
            # Vraagt de bron een pauze, dan krijgt ze die helemaal.
            time.sleep(int(wacht) + 1 if wacht.isdigit() else 5 * 2 ** min(n, 5))
        except urllib.error.URLError:
            if n == pogingen - 1:
                raise
            time.sleep(5 * 2 ** min(n, 5))
    raise AssertionError


def tekst(waarde: str) -> str:
    """De maker staat op Commons als html; hier blijft alleen de tekst over."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", waarde))).strip()[:120]


def ontleed_wikidata(data: dict) -> dict[str, str]:
    uit: dict[str, str] = {}
    for r in data["results"]["bindings"]:
        code = r["code"]["value"].strip().removeprefix("GM").zfill(4)
        naam = urllib.parse.unquote(r["wapen"]["value"].rsplit("/", 1)[-1]).replace("_", " ")
        if re.fullmatch(r"\d{4}", code):
            uit.setdefault(f"GM{code}", naam)
    return uit


def ontleed_commons(data: dict) -> dict[str, dict]:
    """bestandsnaam → plaatje, maker, licentie."""
    uit = {}
    for p in data["query"]["pages"].values():
        info = (p.get("imageinfo") or [None])[0]
        if not info:
            continue
        m = info["extmetadata"]
        uit[p["title"].removeprefix("File:")] = {
            "url": info["thumburl"].split("?")[0],
            "pagina": info["descriptionurl"],
            "maker": tekst(m.get("Artist", {}).get("value", "")),
            "licentie": tekst(m.get("LicenseShortName", {}).get("value", "")),
        }
    return uit


def naamsvermelding(licentie: str) -> bool:
    return licentie.lower().startswith(("cc by", "attribution"))


def zelftest() -> int:
    w = ontleed_wikidata({"results": {"bindings": [
        {"code": {"value": "351"}, "wapen": {"value": "http://commons.wikimedia.org/wiki/Special:FilePath/Woudenberg%20wapen.svg"}}]}})
    assert w == {"GM0351": "Woudenberg wapen.svg"}
    c = ontleed_commons({"query": {"pages": {"1": {"title": "File:A.svg", "imageinfo": [{
        "thumburl": "https://upload.wikimedia.org/a.png", "descriptionurl": "https://commons.wikimedia.org/wiki/File:A.svg",
        "extmetadata": {"Artist": {"value": "<a href='x'>Jan&amp;Co</a>"}, "LicenseShortName": {"value": "Public domain"}}}]},
        "-1": {"title": "File:Weg.svg", "missing": ""}}}})
    assert list(c) == ["A.svg"] and c["A.svg"]["maker"] == "Jan&Co"
    assert all(TOEGESTAAN.match(x) for x in ("Public domain", "CC0", "CC BY-SA 3.0", "CC BY 4.0"))
    assert not any(TOEGESTAAN.match(x) for x in ("", "Fair use", "CC BY-NC 4.0", "Copyrighted"))
    assert naamsvermelding("CC BY-SA 3.0") and not naamsvermelding("Public domain") and not naamsvermelding("CC0")
    print("zelftest geslaagd")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--zelftest", action="store_true")
    if ap.parse_args().zelftest:
        return zelftest()
    if not CONTACT:
        raise SystemExit("Zet WAPENS_CONTACT op een contactadres; zonder weigert Wikimedia Commons de plaatjes.")
    lijst = json.loads(LIJST.read_text(encoding="utf-8"))["gemeenten"]
    vraag = urllib.parse.urlencode({"query": QUERY, "format": "json"})
    CACHE.mkdir(parents=True, exist_ok=True)
    koppeling = CACHE / f"{date.today().isoformat()}-wikidata.json"
    if not koppeling.exists():
        koppeling.write_bytes(haal(f"{WIKIDATA}?{vraag}", "application/sparql-results+json"))
    wapens = ontleed_wikidata(json.loads(koppeling.read_text(encoding="utf-8")))
    namen = sorted({wapens[g["code"]] for g in lijst if g["code"] in wapens})
    print(f"{len(namen)} wapens gekoppeld aan {len(lijst)} gemeenten")
    info: dict[str, dict] = {}
    for i in range(0, len(namen), 40):
        q = urllib.parse.urlencode({"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": BREEDTE,
                                    "titles": "|".join(f"File:{n}" for n in namen[i:i + 40])})
        # Commons begrenst het aantal verzoeken streng; bewaren maakt hervatten mogelijk.
        bewaard = CACHE / f"{date.today().isoformat()}-b{BREEDTE}-{i}.json"
        if not bewaard.exists():
            antwoord = haal(f"{COMMONS}?{q}")
            if "query" not in json.loads(antwoord):
                raise SystemExit(f"Commons gaf geen antwoord: {antwoord[:200]!r}")
            bewaard.write_bytes(antwoord)
            time.sleep(10)
        info |= ontleed_commons(json.loads(bewaard.read_text(encoding="utf-8")))
        print(f"  gegevens van {min(i + 40, len(namen))} van {len(namen)}")
    MAP.mkdir(parents=True, exist_ok=True)
    uit, zonder = {}, []
    for g in lijst:
        d = info.get(wapens.get(g["code"], ""))
        if not d:
            zonder.append(f"{g['naam']}: geen wapen gevonden")
            continue
        if not TOEGESTAAN.match(d["licentie"]):
            zonder.append(f"{g['naam']}: licentie '{d['licentie']}'")
            continue
        doel = MAP / f"{g['code']}.png"
        if not doel.exists():
            if not d["url"].startswith(PLAATJES):
                raise SystemExit(f"{g['naam']}: onverwachte host in {d['url']}")
            beeld = haal(d["url"], "image/png")
            if not beeld.startswith(PNG) or len(beeld) > MAX_BYTES:
                zonder.append(f"{g['naam']}: geen bruikbaar png ({len(beeld)} bytes)")
                continue
            doel.write_bytes(beeld)
            time.sleep(1.5)
        if naamsvermelding(d["licentie"]) and not d["maker"]:
            zonder.append(f"{g['naam']}: licentie vraagt een maker en die ontbreekt")
            doel.unlink()
            continue
        # Een naam van een persoon alleen waar de licentie erom vraagt.
        uit[g["code"]] = {"bestand": doel.name, "licentie": d["licentie"], "pagina": d["pagina"],
                          **({"maker": d["maker"]} if naamsvermelding(d["licentie"]) else {})}
    UIT.write_text(json.dumps({"schema": "landelijk-wapens/1", "gegenereerd_op": date.today().isoformat(),
                               "bron": "Wikimedia Commons, gekoppeld via Wikidata", "wapens": uit},
                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(uit)} wapens geschreven")
    for z in zonder:
        print(f"  zonder: {z}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
