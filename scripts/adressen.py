"""Van een gemeentenaam zoals een bron hem schrijft naar het adres op deze site.

Bronnen schrijven dezelfde gemeente verschillend: "Alphen a/d Rijn", "'s Gravenhage",
"Utrecht (gemeente)", "Nuenen c.a.". data/landelijk/gemeenten.json (maak_landelijk.py)
zegt welke gemeenten er zijn en hoe ze op de site heten.
"""
import json
import re
from pathlib import Path

from maak_landelijk import adres_van

GEMEENTEN = Path(__file__).resolve().parent.parent / "data" / "landelijk" / "gemeenten.json"
AFKORTINGEN = [(r"\ba/d\b", "aan den"), (r"\bc\.? ?a\.?$", "gerwen en nederwetten")]

# Spelfouten in de bronnen zelf (overzicht huisvesting van BZK, december 2026).
SPELFOUTEN = {"bodegraven-reewijk": "bodegraven-reeuwijk", "nordeast-fryslan": "noardeast-fryslan",
              "nederbetuwe": "neder-betuwe", "dantumadeel": "dantumadiel", "tytjerksteradiel": "tytsjerksteradiel",
              "valkenburg-aan-den-geul": "valkenburg-aan-de-geul"}


def _sleutel(naam: str) -> str:
    for oud, nieuw in AFKORTINGEN:
        naam = re.sub(oud, nieuw, naam.strip())
    s = adres_van(naam)
    return SPELFOUTEN.get(s, s)


def tabel() -> dict[str, dict]:
    """Elke schrijfwijze → de gemeente. Twee gemeenten Bergen: die alleen met toevoeging."""
    gem = json.loads(GEMEENTEN.read_text(encoding="utf-8"))["gemeenten"]
    uit: dict[str, dict] = {}
    for g in gem:
        for s in {g["adres"], g.get("adres_ook"), _sleutel(g["naam"]), _sleutel(g.get("ook") or g["naam"])} - {None}:
            uit[s] = g
    return uit


_tabel = None


def gemeente_bij(naam: str) -> dict | None:
    """De gemeente bij een naam uit een bron; None als ze nu niet (meer) bestaat."""
    global _tabel
    if _tabel is None:
        _tabel = tabel()
    return _tabel.get(_sleutel(naam)) or _tabel.get(_sleutel(naam.split("(")[0]))
