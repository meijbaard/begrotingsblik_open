#!/usr/bin/env python3
"""
Integratie-uitkering Participatie: de rijksbudgetten Wsw, beschut werk en
sociale infrastructuur per gemeente, uit de internetbijlage "IU Participatie"
bij de LAATSTE circulaire gemeentefonds → data/gf/iu_participatie.json

    python3 -I scripts/fetch_iu_participatie.py              # zoek de laatste, download, schrijf
    python3 -I scripts/fetch_iu_participatie.py --toon       # kijken, niet schrijven
    python3 -I scripts/fetch_iu_participatie.py --circulaire URL
                                     # handmatige keuze: de documentpagina van één
                                     # circulaire op rijksoverheid.nl (terugval)
    python3 -I scripts/fetch_iu_participatie.py --ods PAD    # een al gedownloade bijlage;
                                     # de circulaire wordt wel online bepaald, en de
                                     # metadata zegt dat het bestand lokaal was
    python3 -I scripts/fetch_iu_participatie.py --zelftest   # zonder netwerk

WAAROM
    De rijksbijdrage voor beschut werk en sociale infrastructuur, en de
    aflopende Wsw-bijdrage, per gemeente en per jaar. De site toont ze nog
    niet; het bestand is er voor wie ermee wil rekenen.

WELKE CIRCULAIRE: ALTIJD DE LAATSTE
    Dezelfde zoektocht als scripts/fetch_gf_clusters.py, en ook dezelfde code
    (circulaires_uit_overzicht, kandidaten_van, heeft_circulaire_pdf,
    ods_uit_rekenmodel worden daaruit geïmporteerd):
    1. De overzichtspagina "Circulaires gemeentefonds" op rijksoverheid.nl.
       Een nieuwer jaar gaat voor; binnen een jaar mei < september < december.
    2. Van nieuw naar oud: de documentpagina van de circulaire moet een
       bijlage IU Participatie noemen. De paginanaam verschilt per jaar
       (iu-participatie-2026-2031-september-2026,
       iu-participatie-2025-2030-meicirculaire-2025,
       iu-participatie-2024-2029-septembercirculaire-2024); alle drie de
       vormen worden herkend, en alleen als soort en jaar bij de circulaire
       horen. Een decembercirculaire zonder die bijlage (zo in 2024 en 2025)
       wordt overgeslagen, op stderr gemeld en in metadata.overgeslagen
       vastgelegd — maar alleen als de pagina wel de circulaire-PDF draagt.
       Een mei- of septembercirculaire zonder herkenbare bijlage is een fout,
       geen reden om op de vorige terug te vallen.
    3. De pagina van de bijlage moet precies één .ods noemen.
    Faalt een stap, dan een fout met de reden — geen stille terugval.

DE BRON EN DE CONTROLES
    Blad "IU Participatie <van>-<tot>": per gemeente (CBS-code) en per jaar
    totaal, WSW, beschut werk en sociale infrastructuur, in euro's. Blad
    "Beschut werk": het aandeel in de oude en de nieuwe verdeelsleutel en het
    ingroeipad. Het script stopt als
      - de titel van het blad niet bij de gekozen circulaire hoort;
      - per jaar het totaal niet gelijk is aan WSW + beschut + infra;
      - de regel SOM niet gelijk is aan de som van de gemeenten;
      - het blad Beschut werk een ander bedrag noemt dan het hoofdblad;
      - een CBS-code ontbreekt of de naam in de rij niet bij de slug past.
    Bedragen staan er exact in, zoals in het blad.

    Het script schrijft alle gemeenten uit data/gemeenten/index.json weg (met
    hun CBS-code uit data/iv3/index.json).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import zipfile
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

# Hergebruik van de zoeklogica en de ODS-lezer van het rekenmodel. Onder
# python3 -I staat de scriptmap niet op het pad; daarom expliciet.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_gf_clusters as gf  # noqa: E402

WORTEL = gf.WORTEL
UIT = WORTEL / "data" / "gf" / "iu_participatie.json"
SCHEMA = "iu-participatie/1"
ZoekFout = gf.ZoekFout
SITE = gf.SITE
T = gf.T

# ── De bijlage bij de laatste circulaire zoeken ───────────────────────────


def iu_uit_circulaire(html: str, circ: dict) -> str | None:
    """De documentpagina van de bijlage IU Participatie bij één circulaire, of
    None als de circulaire er aantoonbaar geen heeft (alleen december)."""
    patroon = re.compile(
        r'href="(?:https://www\.rijksoverheid\.nl)?(/documenten/\d{4}/\d{2}/\d{2}/'
        r'iu-participatie-(\d{4})-(\d{4})-(mei|september|december)(?:circulaire)?-(\d{4}))"')
    paden = sorted({m[0] for m in patroon.findall(html)
                    if m[3] == circ["soort"] and int(m[4]) == circ["jaar"]})
    if len(paden) > 1:
        raise ZoekFout(f"{circ['sleutel']}: meer dan één bijlage IU Participatie: {paden}")
    if paden:
        return SITE + paden[0]
    if not gf.heeft_circulaire_pdf(html, circ):
        raise ZoekFout(f"{circ['sleutel']}: geen bijlage IU Participatie en geen circulaire-PDF op "
                       f"{circ['pagina']} — is de pagina veranderd?")
    return None


def kies(haal, circulaire_url: str | None = None, meld=lambda t: print(t, file=sys.stderr)) -> dict:
    """Bepaal de circulaire en de bijlage. haal(url) → html en meld(tekst) zijn
    injecteerbaar voor de zelftest."""
    kandidaten, keuze = gf.kandidaten_van(haal, circulaire_url)
    overgeslagen = []
    for circ in kandidaten:
        iu = iu_uit_circulaire(haal(circ["pagina"]), circ)
        if iu is None and circ["soort"] != "december":
            raise ZoekFout(f"{circ['sleutel']}: geen bijlage IU Participatie gevonden op {circ['pagina']} — "
                           "nog niet gepubliceerd of is de pagina veranderd? Kies eventueel "
                           "handmatig met --circulaire")
        if iu is None:
            meld(f"{circ['sleutel']}: geen bijlage IU Participatie bij deze circulaire, overgeslagen")
            overgeslagen.append(circ["sleutel"])
            continue
        info = gf.ods_uit_rekenmodel(haal(iu), iu)
        return {
            **circ, "keuze": keuze, "overgeslagen": overgeslagen,
            "naam": f"{circ['soort'].capitalize()}circulaire gemeentefonds {circ['jaar']}",
            "iu_pagina": iu, "iu_titel": info["titel"],
            "gepubliceerd": info["gepubliceerd"], "bestand": info["bestand"],
        }
    raise ZoekFout("geen circulaire met een bijlage IU Participatie gevonden"
                   + (f" (overgeslagen: {', '.join(overgeslagen)})" if overgeslagen else ""))


# ── De bijlage lezen ──────────────────────────────────────────────────────


def bladnamen(ods: Path) -> list[str]:
    namen = []
    with zipfile.ZipFile(ods) as z, z.open("content.xml") as f:
        for ev, el in ET.iterparse(f, events=("start",)):
            if el.tag == T + "table":
                namen.append(el.get(T + "name"))
    return namen


def _geheel(v) -> bool:
    return isinstance(v, float) and v == int(v)


def _kop(rijen: list[list], blad: str) -> int:
    i = next((i for i, r in enumerate(rijen) if len(r) > 2 and r[1] == "CBS-code" and r[2] == "Gemeente"), None)
    if i is None:
        raise ValueError(f"{blad}: geen kopregel 'CBS-code | Gemeente'")
    return i


def _gemeenterijen(rijen: list[list], vanaf: int) -> dict[int, tuple[int, list]]:
    uit = {}
    for i, r in enumerate(rijen[vanaf:], start=vanaf + 1):
        if len(r) > 2 and _geheel(r[1]) and isinstance(r[2], str):
            if int(r[1]) in uit:
                raise ValueError(f"CBS-code {int(r[1])} staat twee keer in het blad")
            uit[int(r[1])] = (i, r)
    return uit


def lees_hoofdblad(rijen: list[list], blad: str) -> dict:
    """Blad 'IU Participatie <van>-<tot>'. Geeft jaren, som en per CBS-code de
    reeksen."""
    k = _kop(rijen, blad)
    kop = rijen[k]
    # Het jaar staat boven 'Totaal budget', een paar rijen hoger.
    jaarrij = next((r for r in reversed(rijen[:k]) if any(_geheel(v) and 2000 < v < 2100 for v in r)), None)
    if jaarrij is None:
        raise ValueError(f"{blad}: geen rij met jaren boven de kopregel")
    groepen = []
    for c, naam in enumerate(kop):
        if naam != "Totaal budget":
            continue
        if kop[c + 1:c + 4] != ["WSW", "Beschut werk", "Sociale infrastructuur"]:
            raise ValueError(f"{blad}: na 'Totaal budget' in kolom {c + 1} verwachtte WSW, Beschut werk, "
                             f"Sociale infrastructuur; vond {kop[c + 1:c + 4]}")
        jaar = jaarrij[c] if c < len(jaarrij) else None
        if not _geheel(jaar):
            raise ValueError(f"{blad}: geen jaar boven 'Totaal budget' in kolom {c + 1}")
        groepen.append((int(jaar), c))
    jaren = [j for j, _ in groepen]
    if not jaren or jaren != list(range(jaren[0], jaren[0] + len(jaren))):
        raise ValueError(f"{blad}: jaren lopen niet aaneen: {jaren}")

    def reeks(r, verschuiving):
        uit = []
        for j, c in groepen:
            v = r[c + verschuiving] if c + verschuiving < len(r) else None
            if not isinstance(v, float):
                raise ValueError(f"{blad}: {r[2]!r} {j}: geen getal ({v!r})")
            uit.append(v)
        return uit

    som_i = next((i for i, r in enumerate(rijen[k + 1:], start=k + 1) if len(r) > 2 and r[2] == "SOM"), None)
    if som_i is None:
        raise ValueError(f"{blad}: geen regel SOM")
    som = {s: reeks(rijen[som_i], v) for s, v in (("totaal", 0), ("wsw", 1), ("beschut", 2), ("infra", 3))}
    per_code = {}
    for code, (rijnr, r) in _gemeenterijen(rijen, k + 1).items():
        g = {s: reeks(r, v) for s, v in (("totaal", 0), ("wsw", 1), ("beschut", 2), ("infra", 3))}
        for i, j in enumerate(jaren):
            delen = g["wsw"][i] + g["beschut"][i] + g["infra"][i]
            if abs(g["totaal"][i] - delen) > 0.01:
                raise ValueError(f"{blad}: {r[2]} {j}: totaal {g['totaal'][i]} ≠ WSW + beschut + infra {delen}")
        per_code[code] = {"rij": rijnr, "naam": r[2], **g}
    for s in som:
        for i, j in enumerate(jaren):
            opgeteld = sum(g[s][i] for g in per_code.values())
            if abs(opgeteld - som[s][i]) > 1.0:
                raise ValueError(f"{blad}: SOM {s} {j} is {som[s][i]}, de gemeenten tellen op tot {opgeteld}")
    return {"jaren": jaren, "som": som, "per_code": per_code}


def lees_beschut(rijen: list[list], blad: str, jaren: list[int]) -> dict:
    """Blad 'Beschut werk': per CBS-code het budget per jaar (ter controle),
    het aandeel oud en nieuw, en het ingroeipad."""
    k = _kop(rijen, blad)
    kop = rijen[k]
    kol = {}
    for j in jaren:
        cs = [c for c in range(3, len(kop)) if kop[c] == float(j)]
        if not cs:
            raise ValueError(f"{blad}: geen kolom {j} in de kopregel")
        kol[j] = cs[0]                                # de eerste: het budget in euro's
    # 'Oude verdeling' en 'Nieuwe verdeling' staan als label in de regel SOM.
    oud_c = nieuw_c = None
    for r in rijen[k:k + 3]:
        for c, v in enumerate(r):
            if v == "Oude verdeling":
                oud_c = c
            elif v == "Nieuwe verdeling":
                nieuw_c = c
    if oud_c is None or nieuw_c is None:
        raise ValueError(f"{blad}: kolommen 'Oude verdeling' en 'Nieuwe verdeling' niet gevonden")
    # Ingroeipad: onder de kopjes 'nieuwe verdeling' | 'oude verdeling'.
    pad = []
    for i, r in enumerate(rijen[:k]):
        if "nieuwe verdeling" in r and "oude verdeling" in r:
            cn, co = r.index("nieuwe verdeling"), r.index("oude verdeling")
            for r2 in rijen[i + 1:k]:
                if len(r2) > max(cn, co) and _geheel(r2[cn - 1]) and isinstance(r2[cn], float) and isinstance(r2[co], float):
                    pad.append({"jaar": int(r2[cn - 1]), "nieuw": r2[cn], "oud": r2[co]})
                elif pad:
                    break
            break
    if not pad:
        raise ValueError(f"{blad}: geen ingroeipad gevonden")
    for p in pad:
        if abs(p["nieuw"] + p["oud"] - 1) > 1e-9:
            raise ValueError(f"{blad}: ingroeipad {p['jaar']} telt niet op tot 1")
    per_code = {}
    for code, (rijnr, r) in _gemeenterijen(rijen, k + 1).items():
        vals = [r[kol[j]] if kol[j] < len(r) else None for j in jaren]
        oud = r[oud_c] if oud_c < len(r) else None
        nieuw = r[nieuw_c] if nieuw_c < len(r) else None
        if not all(isinstance(v, float) for v in vals + [oud, nieuw]):
            raise ValueError(f"{blad}: {r[2]}: onvolledige rij {rijnr}")
        per_code[code] = {"rij": rijnr, "beschut": vals, "aandeelOud": oud, "aandeelNieuw": nieuw}
    return {"ingroeipad": pad, "per_code": per_code}


def bouw(ods: Path, codes: dict[str, int], circ: dict, opgehaald: str, lokaal: bool = False) -> dict:
    namen = bladnamen(ods)
    hoofd = [n for n in namen if re.fullmatch(r"IU Participatie \d{4}-\d{4}", n or "")]
    if len(hoofd) != 1:
        raise ValueError(f"verwachtte precies één blad 'IU Participatie <van>-<tot>', vond {hoofd} in {namen}")
    if "Beschut werk" not in namen:
        raise ValueError(f"blad 'Beschut werk' ontbreekt ({namen})")
    rijen = gf.lees_blad(ods, hoofd[0])
    titel = next((r[0] for r in rijen[:3] if r and isinstance(r[0], str)), "")
    stand = f"{circ['soort']}circulaire {circ['jaar']}"
    if stand not in titel.lower():
        raise ValueError(f"blad '{hoofd[0]}' heet '{titel}', verwachtte de stand van de {stand}")
    h = lees_hoofdblad(rijen, hoofd[0])
    b = lees_beschut(gf.lees_blad(ods, "Beschut werk"), "Beschut werk", h["jaren"])

    gem = {}
    for slug, code in codes.items():
        if code not in h["per_code"]:
            raise ValueError(f"{slug}: CBS-code {code} staat niet in blad '{hoofd[0]}'")
        if code not in b["per_code"]:
            raise ValueError(f"{slug}: CBS-code {code} staat niet in blad 'Beschut werk'")
        g, gb = h["per_code"][code], b["per_code"][code]
        if g["naam"].lower() != slug.replace("-", " ").lower():
            raise ValueError(f"{slug}: rij {g['rij']} heet '{g['naam']}'")
        for i, j in enumerate(h["jaren"]):
            if abs(g["beschut"][i] - gb["beschut"][i]) > 0.01:
                raise ValueError(f"{slug} {j}: beschut werk {g['beschut'][i]} in '{hoofd[0]}', "
                                 f"{gb['beschut'][i]} in 'Beschut werk'")
        gem[slug] = {
            "code": f"GM{code:04d}", "naam": g["naam"], "rij": g["rij"], "rij_beschut": gb["rij"],
            "wsw": g["wsw"], "beschut": g["beschut"], "infra": g["infra"], "totaal": g["totaal"],
            "aandeelOud": gb["aandeelOud"], "aandeelNieuw": gb["aandeelNieuw"],
        }
    return {
        "schema": SCHEMA,
        "metadata": {
            "circulaire": circ["sleutel"], "naam": circ["naam"], "keuze": circ["keuze"],
            "uitgegeven": circ["datum"], "circulaire_pagina": circ["pagina"], "overzicht": gf.OVERZICHT,
            "overgeslagen": circ["overgeslagen"],
            "pagina": circ["iu_pagina"], "titel": circ["iu_titel"], "gepubliceerd": circ["gepubliceerd"],
            "bestand": circ["bestand"], "bestand_lokaal": lokaal, "sha256": gf.sha256(ods),
            "blad": hoofd[0], "blad_titel": titel, "blad_beschut": "Beschut werk",
            "jaren": h["jaren"], "opgehaald": opgehaald, "eenheid": "euro",
            "toelichting": "Integratie-uitkering Participatie per gemeente (Wsw, beschut werk, sociale "
                           "infrastructuur) volgens de internetbijlage bij de laatste circulaire "
                           "gemeentefonds die er een heeft. Bedragen exact zoals in het blad.",
            "script": "scripts/fetch_iu_participatie.py",
        },
        "macro": h["som"],
        "ingroeipad": b["ingroeipad"],
        "gemeenten": gem,
    }


# ── Zelftest ──────────────────────────────────────────────────────────────

def _maak_ods(pad: Path, titel="Participatie - Bedragen per gemeente 2026 - 2031, septembercirculaire 2026",
              beschut_wb=35062.15) -> None:
    def cel(v):
        if v is None:
            return '<table:table-cell/>'
        if isinstance(v, (int, float)):
            return f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
        return f'<table:table-cell office:value-type="string"><text:p>{v}</text:p></table:table-cell>'

    def rij(*vs):
        return '<table:table-row>' + "".join(cel(v) for v in vs) + '</table:table-row>'
    # Twee jaren, twee gemeenten; de vorm van het echte blad (september 2026).
    wb = [535764.27, 488461.06, 35062.15, 12241.06, None, 551666.49, 493804.43, 45925.19, 11936.87]
    bs = [1196863.29, 1102951.46, 74020.10, 19891.73, None, 1113079.48, 1023961.47, 67998.92, 21119.09]
    som = [round(a + b, 2) if a is not None else None for a, b in zip(wb, bs)]
    hoofd = ('<table:table table:name="IU Participatie 2026-2031">'
             + rij(titel) + rij() + rij(None, "Stand septembercirculaire 2026")
             + rij(None, None, None, 2026, None, None, None, None, 2027)
             + rij()
             + rij(None, "CBS-code", "Gemeente", "Totaal budget", "WSW", "Beschut werk", "Sociale infrastructuur",
                   None, "Totaal budget", "WSW", "Beschut werk", "Sociale infrastructuur")
             + rij(None, None, "SOM", *som)
             + rij(None, 313, "Bunschoten", *bs)
             + rij(None, 351, "Woudenberg", *wb)
             + '</table:table>')
    besch = ('<table:table table:name="Beschut werk">'
             + rij("Specificatie verdeling Rijksbijdrage beschut werk, septembercirculaire 2026")
             + rij(None, "Stand", None, "aandeel", "nieuwe verdeling", "oude verdeling")
             + rij(None, None, None, 2026, 0, 1)
             + rij(None, None, None, 2027, 1 / 3, 2 / 3)
             + rij(None, None, None, None, None, None, None, "Drempelbedrag", 16100)
             + rij(None, "CBS-code", "Gemeente", 2026, 2027, None, None, 2026)
             + rij(None, None, "SOM", 1, 2, None, "Oude verdeling", "Nieuwe verdeling")
             + rij(None, 313, "Bunschoten", 74020.10, 67998.92, None, 0.000372432178, 0.000214931271)
             + rij(None, 351, "Woudenberg", beschut_wb, 45925.19, None, 0.000176415242, 0.000295397447)
             + '</table:table>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?><office:document-content '
           f'xmlns:office="{gf.NS["office"]}" xmlns:table="{gf.NS["table"]}" xmlns:text="{gf.NS["text"]}">'
           '<office:body><office:spreadsheet>'
           '<table:table table:name="Macrobudget 2026-2031">' + rij("x") + '</table:table>'
           + hoofd + besch + '</office:spreadsheet></office:body></office:document-content>')
    with zipfile.ZipFile(pad, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("content.xml", xml)


def _faalt(f, *args, tekst="", soort=Exception):
    try:
        f(*args)
    except soort as e:
        assert tekst in str(e), e
    else:
        raise AssertionError(f"moest falen: {tekst}")


def zelftest() -> None:
    circ = {"soort": "september", "jaar": 2026, "sleutel": "septembercirculaire-2026", "datum": "2026-09-15",
            "pagina": "p", "keuze": "laatste", "overgeslagen": [], "naam": "Septembercirculaire gemeentefonds 2026",
            "iu_pagina": "i", "iu_titel": "IU Participatie 2026-2031, september 2026", "gepubliceerd": None,
            "bestand": "b.ods"}
    codes = {"woudenberg": 351, "bunschoten": 313}
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.ods"
        _maak_ods(p)
        uit = bouw(p, codes, circ, "2026-11-29")
        w = uit["gemeenten"]["woudenberg"]
        assert uit["metadata"]["jaren"] == [2026, 2027], uit["metadata"]
        assert w["code"] == "GM0351" and w["rij"] == 9 and w["rij_beschut"] == 9, w
        assert w["beschut"] == [35062.15, 45925.19] and w["infra"] == [12241.06, 11936.87], w
        assert w["wsw"] == [488461.06, 493804.43], w
        assert w["aandeelOud"] == 0.000176415242 and w["aandeelNieuw"] == 0.000295397447, w
        assert uit["ingroeipad"] == [{"jaar": 2026, "nieuw": 0.0, "oud": 1.0},
                                     {"jaar": 2027, "nieuw": 1 / 3, "oud": 2 / 3}], uit["ingroeipad"]
        assert round(uit["macro"]["beschut"][0], 2) == round(35062.15 + 74020.10, 2), uit["macro"]
        # Een onbekende code is een fout, geen stille nul.
        _faalt(bouw, p, {"woudenberg": 999}, circ, "x", tekst="999")
        # Een code die bij een andere naam hoort: de koppeling klopt niet.
        _faalt(bouw, p, {"woudenberg": 313}, circ, "x", tekst="heet 'Bunschoten'")
        # Een blad van een andere circulaire dan de gekozen: stoppen.
        _faalt(bouw, p, codes, {**circ, "soort": "mei", "sleutel": "meicirculaire-2026"}, "x",
               tekst="stand van de meicirculaire 2026")
        # Beschut werk in het specificatieblad anders dan in het hoofdblad.
        _maak_ods(p, beschut_wb=35000.0)
        _faalt(bouw, p, codes, circ, "x", tekst="'Beschut werk'")
        # Totaal ≠ som van de delen.
        _maak_ods(p)
        rijen = gf.lees_blad(p, "IU Participatie 2026-2031")
        rijen[8] = list(rijen[8]); rijen[8][3] += 5
        _faalt(lees_hoofdblad, rijen, "b", tekst="≠ WSW + beschut + infra")
        # SOM ≠ som van de gemeenten.
        rijen = gf.lees_blad(p, "IU Participatie 2026-2031")
        rijen[6] = list(rijen[6]); rijen[6][4] += 10
        _faalt(lees_hoofdblad, rijen, "b", tekst="SOM wsw 2026")
    _zelftest_kies()
    print("fetch_iu_participatie.py --zelftest: ok")


def _zelftest_kies() -> None:
    """De keuze van de bijlage bij de laatste circulaire, op nagemaakte
    pagina's (vorm zoals rijksoverheid.nl op 29-11-2026)."""
    D = "/documenten/"
    B = SITE + "/site/binaries/site-content/collections/documents/"
    O = gf.OVERZICHT
    overzicht = "".join(f'<a href="{D}{p}">x</a>' for p in [
        "2026/05/29/meicirculaire-gemeentefonds-2026", "2026/09/15/septembercirculaire-gemeentefonds-2026",
        "2025/12/16/decembercirculaire-gemeentefonds-2025", "2026/12/15/decembercirculaire-gemeentefonds-2026"])
    pdf = lambda sl, d: f'<a href="{B}{d}/{sl}/{sl}.pdf">pdf</a>'
    sept = SITE + D + "2026/09/15/septembercirculaire-gemeentefonds-2026"
    dec = SITE + D + "2026/12/15/decembercirculaire-gemeentefonds-2026"
    iu = SITE + D + "2026/09/15/iu-participatie-2026-2031-september-2026"
    paginas = {
        O: overzicht,
        dec: pdf("decembercirculaire-gemeentefonds-2026", "2026/12/15"),
        # De septemberpagina noemt ook de bijlage van een andere circulaire en
        # die van beschermd wonen: die tellen niet mee.
        sept: (f'<a href="{D}2026/09/15/iu-participatie-2026-2031-september-2026">i</a>'
               f'<a href="{D}2026/05/29/iu-participatie-2026-2031-meicirculaire-2026">m</a>'
               f'<a href="{D}2026/09/15/iu-beschermd-wonen-2026-2031-september-2026">bw</a>'),
        iu: ('<title>IU Participatie 2026-2031, september 2026 | Rijksoverheid.nl</title>'
             '"datePublished":"2026-09-15T16:14:38.947Z"'
             f'<a href="{B}2026/09/15/iu-participatie-2026-2031-september-2026/szw-iu.ods">ods</a>'),
    }
    gehaald = []

    def haal(url):
        gehaald.append(url)
        if url not in paginas:
            raise ZoekFout(f"404 {url}")
        return paginas[url]
    meldingen = []
    c = kies(haal, meld=meldingen.append)
    assert meldingen == ["decembercirculaire-2026: geen bijlage IU Participatie bij deze circulaire, overgeslagen"], meldingen
    assert c["sleutel"] == "septembercirculaire-2026" and c["keuze"] == "laatste", c
    assert c["overgeslagen"] == ["decembercirculaire-2026"], c
    assert c["iu_pagina"] == iu and c["bestand"].endswith("/szw-iu.ods"), c
    assert c["naam"] == "Septembercirculaire gemeentefonds 2026", c
    assert not any("meicirculaire" in u for u in gehaald), gehaald
    # De andere twee paginanamen van eerdere jaren worden ook herkend.
    for naam, soort, jaar in [("iu-participatie-2025-2030-meicirculaire-2025", "mei", 2025),
                              ("iu-participatie-2024-2029-septembercirculaire-2024", "september", 2024)]:
        circ = {"soort": soort, "jaar": jaar, "sleutel": f"{soort}circulaire-{jaar}", "pagina": "x"}
        assert iu_uit_circulaire(f'<a href="{D}2025/05/28/{naam}">', circ).endswith(naam)
    # Een septembercirculaire zonder bijlage: stoppen, niet terugvallen op mei.
    bewaard = paginas[sept]
    paginas[sept] = pdf("septembercirculaire-gemeentefonds-2026", "2026/09/15")
    _faalt(lambda: kies(haal, meld=lambda t: None), tekst="septembercirculaire-2026: geen bijlage", soort=ZoekFout)
    # Alleen de bijlage van een ándere circulaire op de pagina: ook stoppen.
    paginas[sept] = f'<a href="{D}2026/05/29/iu-participatie-2026-2031-meicirculaire-2026">m</a>'
    _faalt(lambda: kies(haal, meld=lambda t: None), tekst="is de pagina veranderd", soort=ZoekFout)
    paginas[sept] = bewaard
    # December zonder bijlage én zonder PDF: de pagina is veranderd.
    paginas[dec] = "<p>leeg</p>"
    _faalt(kies, haal, tekst="is de pagina veranderd", soort=ZoekFout)
    # Handmatig: alleen die ene circulaire.
    h = kies(haal, sept)
    assert h["keuze"] == "handmatig" and h["sleutel"] == "septembercirculaire-2026", h


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--circulaire", help="handmatige keuze: documentpagina van één circulaire (terugval)")
    ap.add_argument("--ods", type=Path, help="een al gedownloade bijlage IU Participatie (.ods)")
    ap.add_argument("--toon", action="store_true", help="niet schrijven")
    ap.add_argument("--zelftest", action="store_true")
    a = ap.parse_args()
    if a.zelftest:
        zelftest()
        return 0
    codes = gf.codes_uit_register()
    try:
        circ = kies(gf.haal_html, a.circulaire)
    except ZoekFout as e:
        print(f"fetch_iu_participatie.py: de circulaire kon niet bepaald worden: {e}", file=sys.stderr)
        print("Niets geschreven. Handmatig kiezen kan met --circulaire <documentpagina>.", file=sys.stderr)
        return 2
    print(f"circulaire: {circ['naam']} ({circ['keuze']}, {circ['datum']}) — {circ['iu_titel']}", file=sys.stderr)
    with tempfile.TemporaryDirectory() as d:
        ods = a.ods
        if ods is None:
            ods = Path(d) / "iu_participatie.ods"
            print(f"download {circ['bestand']}", file=sys.stderr)
            gf.download(circ["bestand"], ods)
        data = bouw(ods, codes, circ, date.today().isoformat(), lokaal=a.ods is not None)
    j0 = data["metadata"]["jaren"][0]
    for slug, g in data["gemeenten"].items():
        print(f"{slug:12} {g['code']} rij {g['rij']:>4}  {j0}: beschut € {g['beschut'][0]:>12,.2f}"
              f"  infra € {g['infra'][0]:>10,.2f}  wsw € {g['wsw'][0]:>14,.2f}")
    if a.toon:
        return 0
    UIT.parent.mkdir(parents=True, exist_ok=True)
    UIT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"geschreven: {UIT.relative_to(WORTEL)} (sha256 bijlage {data['metadata']['sha256']})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
