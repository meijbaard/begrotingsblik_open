#!/usr/bin/env python3
"""
Gemeentefonds: de verdeling van de algemene uitkering per cluster, per
gemeente, uit het rekenmodel bij de LAATSTE circulaire → data/gf/clusters.json

    python3 scripts/fetch_gf_clusters.py                 # zoek de laatste, download, schrijf
    python3 scripts/fetch_gf_clusters.py --toon          # kijken, niet schrijven
    python3 scripts/fetch_gf_clusters.py --circulaire URL
                                     # handmatige keuze: de documentpagina van één
                                     # circulaire op rijksoverheid.nl (terugval)
    python3 scripts/fetch_gf_clusters.py --ods PAD       # een al gedownload rekenmodel;
                                     # de circulaire wordt wel online bepaald, en de
                                     # metadata zegt dat het bestand lokaal was
    python3 scripts/fetch_gf_clusters.py --zelftest      # zonder netwerk

WAAROM
    De kaart "Participatie en inkomen" (werkKern) en de pagina Participatie
    zetten de netto-uitgaven werk en inkomen naast de rijksverdeling van het
    cluster Participatie. Tot 29-11-2026 had alleen Woudenberg dat getal, met
    de hand overgenomen uit het rekenmodel meicirculaire 2026. Nu
    komt het voor elke gemeente online uit de laatste circulaire.

WELKE CIRCULAIRE: ALTIJD DE LAATSTE
    1. De overzichtspagina "Circulaires gemeentefonds" op rijksoverheid.nl
       (OVERZICHT hieronder) noemt elke circulaire als
       /documenten/<jjjj>/<mm>/<dd>/<soort>circulaire-gemeentefonds-<jaar>.
       Volgorde: een nieuwer jaar gaat voor; binnen een jaar
       mei < september < december.
    2. Van nieuw naar oud: de documentpagina van de circulaire moet een
       rekenmodel noemen (rekenmodel-<soort>circulaire-<jaar>…, niet de
       variant "in constante prijzen"). De decembercirculaires hebben geen
       rekenmodel (zo in 2024 en 2025); zo'n circulaire wordt overgeslagen,
       op stderr gemeld en in metadata.overgeslagen vastgelegd. Alleen
       december mag zo worden overgeslagen: een mei- of septembercirculaire
       zonder herkenbaar rekenmodel is een fout (nog niet gepubliceerd of
       andere paginanaam), geen reden om op de vorige terug te vallen. Een pagina
       zonder rekenmodel én zonder de circulaire-PDF is geen circulaire die we
       begrijpen: dan stopt het script, want dan is de pagina veranderd.
    3. De pagina van het rekenmodel moet precies één .ods noemen.
    Faalt een stap, dan een fout met de reden — geen stille terugval op een
    oudere circulaire. De handmatige terugval is --circulaire URL; die staat
    dan als keuze "handmatig" in de metadata.

DE BRON
    Het rekenmodel (OpenDocument-rekenblad), blad "AU per cluster <jaar>":
    per gemeente (CBS-code) de algemene uitkering per cluster in euro's. Dat
    is ook de bron van Woudenbergs handmatige clusters (rijk2026, × € 1.000);
    scripts/genereer_werk_gf.mjs toetst bij elke run dat die gelijk zijn aan
    dit bestand. Een nieuwe circulaire = dit script draaien, en dan Woudenbergs
    clusters overnemen tot die toets weer slaagt.

    Het rekenmodel gaat over álle gemeenten en is een rijkspublicatie; daarom
    staat het in data/gf/, net als data/iv3/, en niet
    onder één gemeente. Het script schrijft alleen de gemeenten uit
    data/gemeenten/index.json weg, met hun CBS-code uit data/iv3/index.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import urllib.request
import zipfile
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

WORTEL = Path(__file__).resolve().parent.parent
GEMEENTEN_INDEX = WORTEL / "data" / "gemeenten" / "index.json"
IV3_INDEX = WORTEL / "data" / "iv3" / "index.json"
UIT = WORTEL / "data" / "gf" / "clusters.json"

SITE = "https://www.rijksoverheid.nl"
OVERZICHT = (SITE + "/themas/overheid-en-democratie/financien-gemeenten-en-provincies/"
             "gemeentefonds/circulaires-gemeentefonds")
SOORTEN = {"mei": 1, "september": 2, "december": 3}
UA = {"User-Agent": "begrotingsblik/1.0 (gf-pijplijn)"}


class ZoekFout(RuntimeError):
    """Het zoeken naar de laatste circulaire liep vast. Nooit stil opvangen."""


# ── De laatste circulaire zoeken ──────────────────────────────────────────

_CIRC = re.compile(r'href="(?:https://www\.rijksoverheid\.nl)?'
                   r'(/documenten/(\d{4})/(\d{2})/(\d{2})/(mei|september|december)circulaire-gemeentefonds-(\d{4}))"')


def circulaires_uit_overzicht(html: str) -> list[dict]:
    """Alle mei-, september- en decembercirculaires op de overzichtspagina,
    nieuwste eerst."""
    gezien = {}
    for pad, j, m, d, soort, jaar in _CIRC.findall(html):
        gezien[pad] = {"soort": soort, "jaar": int(jaar), "datum": f"{j}-{m}-{d}",
                       "sleutel": f"{soort}circulaire-{jaar}", "pagina": SITE + pad}
    if not gezien:
        raise ZoekFout(f"geen enkele circulaire gemeentefonds gevonden op {OVERZICHT}")
    return sorted(gezien.values(), key=lambda c: (c["jaar"], SOORTEN[c["soort"]], c["datum"]), reverse=True)


def rekenmodel_uit_circulaire(html: str, circ: dict) -> str | None:
    """De pagina van het rekenmodel (lopende prijzen) bij één circulaire, of
    None als de circulaire er aantoonbaar geen heeft."""
    patroon = re.compile(r'href="(?:https://www\.rijksoverheid\.nl)?(/documenten/\d{4}/\d{2}/\d{2}/rekenmodel-'
                         + re.escape(circ["sleutel"]) + r'[^"#?]*)"')
    paden = sorted({p for p in patroon.findall(html) if "constante-prijzen" not in p})
    if len(paden) > 1:
        raise ZoekFout(f"{circ['sleutel']}: meer dan één rekenmodel: {paden}")
    if paden:
        return SITE + paden[0]
    # Geen rekenmodel. Alleen accepteren als de pagina wel de circulaire zelf
    # draagt (de PDF); anders is de pagina veranderd en weten we het niet.
    if not heeft_circulaire_pdf(html, circ):
        raise ZoekFout(f"{circ['sleutel']}: geen rekenmodel en geen circulaire-PDF op {circ['pagina']}"
                       " — is de pagina veranderd?")
    return None


def heeft_circulaire_pdf(html: str, circ: dict) -> bool:
    """Draagt de documentpagina de circulaire zelf (de PDF)? Zo ja, dan is een
    ontbrekende bijlage een echte afwezigheid en geen veranderde pagina. Ook
    gebruikt door scripts/fetch_iu_participatie.py."""
    slug = circ["pagina"].rsplit("/", 1)[1]          # <soort>circulaire-gemeentefonds-<jaar>
    if re.search(r'href="[^"]*/binaries/[^"]*/' + re.escape(slug) + r'/[^"]*\.pdf"', html, re.I):
        return True
    # Sinds de decembercirculaire 2026 kan de download ook op open.overheid.nl
    # staan: een link "Download <soort>circulaire gemeentefonds <jaar>".
    naam = re.escape(slug.replace("-", " "))
    return any(re.search(r'href="https://open\.overheid\.nl/documenten/[0-9a-f-]{36}"', a)
               and re.search(r'aria-label="Download ' + naam + r'\b', a, re.I)
               for a in re.findall(r"<a [^>]*>", html))


def ods_uit_rekenmodel(html: str, pagina: str) -> dict:
    """Bestand, titel en publicatiemoment van de rekenmodelpagina."""
    ods = sorted(set(re.findall(r'href="(https://www\.rijksoverheid\.nl/site/binaries/[^"]+\.ods)"', html)))
    if len(ods) != 1:
        raise ZoekFout(f"{pagina}: verwachtte precies één .ods, vond {len(ods)}")
    m = re.search(r"<title>([^<|]+)", html)
    titel = m.group(1).strip() if m else None
    if not titel:
        raise ZoekFout(f"{pagina}: geen titel")
    pub = re.search(r'"datePublished":"([^"]+)"', html)
    return {"bestand": ods[0], "titel": titel, "gepubliceerd": pub.group(1) if pub else None}


def kandidaten_van(haal, circulaire_url: str | None = None) -> tuple[list[dict], str]:
    """De circulaires om langs te lopen, nieuwste eerst, en hoe ze gekozen zijn:
    ("laatste") alles van de overzichtspagina, of ("handmatig") alleen de ene
    documentpagina van --circulaire. Ook gebruikt door
    scripts/fetch_iu_participatie.py."""
    if circulaire_url:
        if not _CIRC.search(f'href="{circulaire_url}"'):
            raise ZoekFout(f"--circulaire: geen documentpagina van een mei-, september- of "
                           f"decembercirculaire gemeentefonds: {circulaire_url}")
        return circulaires_uit_overzicht(f'href="{circulaire_url}"'), "handmatig"
    return circulaires_uit_overzicht(haal(OVERZICHT)), "laatste"


def kies(haal, circulaire_url: str | None = None, meld=lambda t: print(t, file=sys.stderr)) -> dict:
    """Bepaal de circulaire. haal(url) → html en meld(tekst) zijn injecteerbaar
    voor de zelftest."""
    kandidaten, keuze = kandidaten_van(haal, circulaire_url)
    overgeslagen = []
    for circ in kandidaten:
        rm = rekenmodel_uit_circulaire(haal(circ["pagina"]), circ)
        if rm is None and circ["soort"] != "december":
            # Mei- en septembercirculaires hebben altijd een rekenmodel. Ontbreekt
            # het (nog niet gepubliceerd, andere paginanaam), dan niet stil terug
            # naar een oudere circulaire: dat is precies wat "laatste" uitsluit.
            raise ZoekFout(f"{circ['sleutel']}: geen rekenmodel gevonden op {circ['pagina']} — "
                           "nog niet gepubliceerd of is de pagina veranderd? Kies eventueel "
                           "handmatig met --circulaire")
        if rm is None:
            meld(f"{circ['sleutel']}: geen rekenmodel bij deze circulaire, overgeslagen")
            overgeslagen.append(circ["sleutel"])
            continue
        info = ods_uit_rekenmodel(haal(rm), rm)
        m = re.search(r"uitkeringsjaar (\d{4})", info["titel"])
        versie = re.search(r"\(versie ([^)]+)\)", info["titel"])
        return {
            **circ, "keuze": keuze, "overgeslagen": overgeslagen,
            "naam": f"{circ['soort'].capitalize()}circulaire gemeentefonds {circ['jaar']}",
            "rekenmodel_pagina": rm, "rekenmodel_titel": info["titel"],
            "versie": versie.group(1) if versie else None,
            "gepubliceerd": info["gepubliceerd"], "bestand": info["bestand"],
            "uitkeringsjaar": int(m.group(1)) if m else circ["jaar"],
        }
    raise ZoekFout("geen circulaire met rekenmodel gevonden"
                   + (f" (overgeslagen: {', '.join(overgeslagen)})" if overgeslagen else ""))


def haal_html(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8", "replace")
    except OSError as e:
        raise ZoekFout(f"{url}: {e}") from e


NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
T = "{%s}" % NS["table"]
O = "{%s}" % NS["office"]
X = "{%s}" % NS["text"]


# ── ODS lezen (alleen stdlib) ─────────────────────────────────────────────

def _celwaarde(cel: ET.Element):
    soort = cel.get(O + "value-type")
    if soort in ("float", "currency", "percentage"):
        return float(cel.get(O + "value"))
    tekst = "".join("".join(p.itertext()) for p in cel.iter(X + "p"))
    return tekst if tekst else None


def lees_blad(ods: Path, bladnaam: str, max_kolommen: int = 64) -> list[list]:
    """Alle rijen van één blad, als lijsten (1-gebaseerde rijnummers = index+1).
    Herhaalde lege rijen aan het eind worden niet uitgevouwen."""
    rijen: list[list] = []
    in_blad = False
    with zipfile.ZipFile(ods) as z, z.open("content.xml") as f:
        for ev, el in ET.iterparse(f, events=("start", "end")):
            if el.tag == T + "table":
                if ev == "start":
                    in_blad = el.get(T + "name") == bladnaam
                elif in_blad:
                    break
                else:
                    el.clear()
                continue
            if not in_blad or ev != "end" or el.tag != T + "table-row":
                continue
            rij: list = []
            for cel in el:
                if cel.tag not in (T + "table-cell", T + "covered-table-cell"):
                    continue
                n = int(cel.get(T + "number-columns-repeated", "1"))
                w = _celwaarde(cel)
                rij.extend([w] * min(n, max_kolommen - len(rij)))
                if len(rij) >= max_kolommen:
                    break
            while rij and rij[-1] is None:
                rij.pop()
            herhaal = int(el.get(T + "number-rows-repeated", "1"))
            # Lege rijen tellen mee voor de rijnummering; alleen de enorme
            # herhaling waarmee een blad eindigt (1.048.576 rijen) niet.
            if not rij and herhaal > 1000:
                herhaal = 1
            rijen.extend([rij] * herhaal)
            el.clear()
    if not in_blad and not rijen:
        raise ValueError(f"blad '{bladnaam}' niet gevonden in {ods.name}")
    return rijen


def clusters_uit_blad(rijen: list[list], codes: dict[str, int]) -> dict:
    """codes: slug → CBS-nummer. Geeft per slug {code, naam, rij, clusters}."""
    kop_i = next((i for i, r in enumerate(rijen) if len(r) > 2 and r[0] == "CBS" and r[1] == "Naam"), None)
    if kop_i is None:
        raise ValueError("geen kopregel 'CBS | Naam' in het blad")
    kop = rijen[kop_i]
    if "Participatie" not in kop:
        raise ValueError("kolom 'Participatie' ontbreekt in de kopregel")
    per_code = {}
    for i, r in enumerate(rijen[kop_i + 1:], start=kop_i + 2):
        if r and isinstance(r[0], float) and r[0] == int(r[0]):
            per_code[int(r[0])] = (i, r)
    uit = {}
    for slug, code in codes.items():
        if code not in per_code:
            raise ValueError(f"{slug}: CBS-code {code} staat niet in het blad")
        rijnr, r = per_code[code]
        cl = {}
        for k in range(3, len(kop)):
            naam = kop[k]
            if not isinstance(naam, str) or naam == "Totaal":
                continue
            v = r[k] if k < len(r) else None
            if not isinstance(v, float):
                raise ValueError(f"{slug}: cluster '{naam}' is geen getal ({v!r})")
            cl[naam] = round(v, 2)
        uit[slug] = {
            "code": f"GM{code:04d}", "naam": r[1], "rij": rijnr,
            "kolom_participatie": _kolomletter(kop.index("Participatie")),
            "clusters": cl,
            "totaal": round(r[kop.index("Totaal")], 2) if "Totaal" in kop else None,
        }
    return uit


def _kolomletter(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, m = divmod(i - 1, 26)
        s = chr(65 + m) + s
    return s


# ── Register ──────────────────────────────────────────────────────────────

def codes_uit_register() -> dict[str, int]:
    reg = json.loads(GEMEENTEN_INDEX.read_text(encoding="utf-8"))
    iv3 = json.loads(IV3_INDEX.read_text(encoding="utf-8"))
    gm = {g["slug"]: g["code"] for g in iv3["gemeenten"] if g.get("slug")}
    uit = {}
    for g in reg["gemeenten"]:
        if g["slug"] not in gm:
            raise ValueError(f"{g['slug']}: geen GM-code in data/iv3/index.json")
        uit[g["slug"]] = int(gm[g["slug"]][2:])
    return uit


def download(url: str, doel: Path) -> None:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r, open(doel, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def bouw(ods: Path, codes: dict[str, int], circ: dict, opgehaald: str, lokaal: bool = False) -> dict:
    blad = f"AU per cluster {circ['uitkeringsjaar']}"
    gem = clusters_uit_blad(lees_blad(ods, blad), codes)
    for slug, g in gem.items():
        # Naam als controle op de koppeling code → gemeente.
        verwacht = slug.replace("-", " ").lower()
        if g["naam"].lower() != verwacht:
            raise ValueError(f"{slug}: rij {g['rij']} heet '{g['naam']}'")
    return {
        "schema": "gf-clusters/2",
        "metadata": {
            "circulaire": circ["sleutel"], "naam": circ["naam"], "keuze": circ["keuze"],
            "uitgegeven": circ["datum"], "uitkeringsjaar": circ["uitkeringsjaar"],
            "circulaire_pagina": circ["pagina"], "overzicht": OVERZICHT,
            "overgeslagen": circ["overgeslagen"],
            "pagina": circ["rekenmodel_pagina"], "titel": circ["rekenmodel_titel"],
            "versie": circ["versie"], "gepubliceerd": circ["gepubliceerd"],
            "bestand": circ["bestand"], "bestand_lokaal": lokaal,
            "sha256": sha256(ods), "blad": blad, "opgehaald": opgehaald,
            "eenheid": "euro",
            "toelichting": "Algemene uitkering per cluster per gemeente volgens het rekenmodel "
                           "van BZK bij de laatste circulaire met rekenmodel. Een rekenkundige "
                           "verdeelsleutel, geen geoormerkt budget.",
            "script": "scripts/fetch_gf_clusters.py",
        },
        "gemeenten": gem,
    }


# ── Zelftest ──────────────────────────────────────────────────────────────

def _maak_ods(pad: Path) -> None:
    def cel(v):
        if v is None:
            return '<table:table-cell/>'
        if isinstance(v, (int, float)):
            return f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
        return f'<table:table-cell office:value-type="string"><text:p>{v}</text:p></table:table-cell>'
    def rij(*vs, herhaal=1):
        a = f' table:number-rows-repeated="{herhaal}"' if herhaal > 1 else ''
        return f'<table:table-row{a}>' + "".join(cel(v) for v in vs) + '</table:table-row>'
    blad2 = ('<table:table table:name="AU per cluster 2026">'
             + rij(1, 2, 3) + rij(herhaal=2) + rij(None, None, None, "AU per cluster 2026")
             + rij("CBS", "Naam", "Prov", "Sociale basisvoorzieningen", "Participatie", "Totaal")
             + rij(351, "Woudenberg", 6, 3446275.76, 1490609.30084514, 4936885.06)
             + '<table:table-row><table:table-cell office:value-type="float" office:value="313"/>'
               '<table:table-cell office:value-type="string"><text:p>Bunschoten</text:p></table:table-cell>'
               '<table:table-cell table:number-columns-repeated="2" office:value-type="float" office:value="6"/>'
               '<table:table-cell office:value-type="float" office:value="2519247.26"/>'
               '<table:table-cell office:value-type="float" office:value="1"/></table:table-row>'
             + '</table:table>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?><office:document-content '
           f'xmlns:office="{NS["office"]}" xmlns:table="{NS["table"]}" xmlns:text="{NS["text"]}">'
           '<office:body><office:spreadsheet>'
           '<table:table table:name="Toelichting">' + rij("x") + '</table:table>'
           + blad2 + '</office:spreadsheet></office:body></office:document-content>')
    with zipfile.ZipFile(pad, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("content.xml", xml)


def zelftest() -> None:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.ods"
        _maak_ods(p)
        rijen = lees_blad(p, "AU per cluster 2026")
        # Rijnummers volgen het blad: kop op rij 5, Woudenberg op 6.
        assert rijen[4][:2] == ["CBS", "Naam"], rijen[4]
        uit = clusters_uit_blad(rijen, {"woudenberg": 351, "bunschoten": 313})
        w = uit["woudenberg"]
        assert w["rij"] == 6 and w["code"] == "GM0351" and w["kolom_participatie"] == "E", w
        assert w["clusters"]["Participatie"] == 1490609.3, w
        assert round(w["clusters"]["Participatie"] / 1000) == 1491
        # Herhaalde kolommen worden uitgevouwen: Prov(6) en Sociale bv(6).
        b = uit["bunschoten"]
        assert b["clusters"] == {"Sociale basisvoorzieningen": 6.0, "Participatie": 2519247.26}, b
        # Een onbekende code is een fout, geen stille nul.
        try:
            clusters_uit_blad(rijen, {"x": 999})
        except ValueError:
            pass
        else:
            raise AssertionError("onbekende code moest falen")
        # Een ontbrekend blad ook.
        try:
            lees_blad(p, "AU per cluster 2099")
        except ValueError:
            pass
        else:
            raise AssertionError("ontbrekend blad moest falen")
    _zelftest_kies()
    print("fetch_gf_clusters.py --zelftest: ok")


def _zelftest_kies() -> None:
    """De keuze van de laatste circulaire, op nagemaakte pagina's (vorm zoals
    rijksoverheid.nl op 29-11-2026)."""
    D = "/documenten/"
    B = SITE + "/site/binaries/site-content/collections/documents/"
    overzicht = "".join(f'<a href="{D}{p}">x</a>' for p in [
        "2025/05/28/meicirculaire-gemeentefonds-2025", "2025/12/16/decembercirculaire-gemeentefonds-2025",
        "2026/09/15/septembercirculaire-gemeentefonds-2026", "2026/05/29/meicirculaire-gemeentefonds-2026",
        "2025/09/16/septembercirculaire-gemeentefonds-2025", "2022/04/06/maartbrief-2022-aan-gemeenten-en-provincies",
        "2026/12/15/decembercirculaire-gemeentefonds-2026"])
    lijst = circulaires_uit_overzicht(overzicht)
    # Nieuwer jaar gaat voor; binnen het jaar mei < september < december.
    assert [c["sleutel"] for c in lijst] == [
        "decembercirculaire-2026", "septembercirculaire-2026", "meicirculaire-2026",
        "decembercirculaire-2025", "septembercirculaire-2025", "meicirculaire-2025"], lijst

    # Zoals de echte decembercirculaire 2025: map = paginanaam, bestand met plussen.
    pdf = lambda sl, d: f'<a href="{B}{d}/{sl}/{sl.replace("-", "+").capitalize()}.pdf">pdf</a>'
    paginas = {
        OVERZICHT: overzicht,
        SITE + D + "2026/12/15/decembercirculaire-gemeentefonds-2026":
            pdf("decembercirculaire-gemeentefonds-2026", "2026/12/15") + f'<a href="{D}2026/12/15/taakmutatie-2026-december-2026">t</a>',
        SITE + D + "2026/09/15/septembercirculaire-gemeentefonds-2026":
            f'<a href="{D}2026/09/15/rekenmodel-septembercirculaire-2026">r</a>'
            f'<a href="{D}2026/09/15/rekenmodel-septembercirculaire-2026-uitkeringsjaar-2028-en-verder-in-constante-prijzen">c</a>',
        SITE + D + "2026/09/15/rekenmodel-septembercirculaire-2026":
            '<title>Rekenmodel septembercirculaire 2026 – uitkeringsjaar 2026 en verder (versie 23-9-2026) | Rijksoverheid.nl</title>'
            '"datePublished":"2026-09-15T16:10:27.343Z"'
            f'<a href="{B}2026/09/15/rekenmodel-septembercirculaire-2026/rm.ods">ods</a>',
    }
    dec = {"pagina": SITE + D + "2026/12/16/decembercirculaire-gemeentefonds-2026"}
    extern = ('<a aria-label="Download {} (externe website)" rel="external" '
              'href="https://open.overheid.nl/documenten/bfc0cc25-a4b1-4be5-b979-7228948c08b7">')
    assert heeft_circulaire_pdf(extern.format("decembercirculaire gemeentefonds 2026"), dec)
    assert not heeft_circulaire_pdf(extern.format("decembercirculaire gemeentefonds 2025"), dec)
    assert not heeft_circulaire_pdf('<a href="/documenten/2026/12/16/taakmutatie-2026-december-2026">', dec)

    gehaald = []
    def haal(url):
        gehaald.append(url)
        if url not in paginas:
            raise ZoekFout(f"404 {url}")
        return paginas[url]
    meldingen = []
    c = kies(haal, meld=meldingen.append)
    assert meldingen == ["decembercirculaire-2026: geen rekenmodel bij deze circulaire, overgeslagen"], meldingen
    # December heeft geen rekenmodel: overgeslagen en vastgelegd, september gekozen.
    assert c["sleutel"] == "septembercirculaire-2026" and c["keuze"] == "laatste", c
    assert c["overgeslagen"] == ["decembercirculaire-2026"], c
    assert c["uitkeringsjaar"] == 2026 and c["versie"] == "23-9-2026", c
    assert c["bestand"].endswith("/rm.ods") and c["gepubliceerd"].startswith("2026-09-15"), c
    assert c["naam"] == "Septembercirculaire gemeentefonds 2026", c
    # De meicirculaire is niet eens bekeken: zodra er een is, stopt het zoeken.
    assert not any("meicirculaire" in u for u in gehaald), gehaald

    def faalt(f, *args, tekst=""):
        try:
            f(*args)
        except ZoekFout as e:
            assert tekst in str(e), e
        else:
            raise AssertionError(f"moest falen: {f.__name__}")
    # Een mei-/septembercirculaire zonder (herkenbaar) rekenmodel: stoppen, niet
    # terugvallen op de vorige circulaire.
    sept = SITE + D + "2026/09/15/septembercirculaire-gemeentefonds-2026"
    bewaard = paginas[sept]
    paginas[sept] = pdf("septembercirculaire-gemeentefonds-2026", "2026/09/15")
    faalt(lambda: kies(haal, meld=lambda t: None), tekst="septembercirculaire-2026: geen rekenmodel gevonden")
    paginas[sept] = bewaard
    # Een pagina zonder rekenmodel én zonder PDF: veranderd, dus stoppen.
    paginas[SITE + D + "2026/12/15/decembercirculaire-gemeentefonds-2026"] = "<p>leeg</p>"
    faalt(kies, haal, tekst="is de pagina veranderd")
    # Een overzicht zonder circulaires: fout, geen terugval.
    faalt(circulaires_uit_overzicht, "<p>onderhoud</p>", tekst="geen enkele circulaire")
    # Twee .ods-bestanden op de rekenmodelpagina: niet raden.
    faalt(ods_uit_rekenmodel, f'<title>t</title><a href="{B}a.ods"></a><a href="{B}b.ods"></a>', "p", tekst="precies één")
    # Handmatige keuze: alleen die ene circulaire, en zo vastgelegd.
    h = kies(haal, SITE + D + "2026/09/15/septembercirculaire-gemeentefonds-2026")
    assert h["keuze"] == "handmatig" and h["sleutel"] == "septembercirculaire-2026", h
    faalt(kies, haal, "https://example.org/x", tekst="--circulaire")
    # Zonder titelvermelding van het uitkeringsjaar: het jaar van de circulaire.
    paginas[SITE + D + "2026/09/15/rekenmodel-septembercirculaire-2026"] = (
        f'<title>Rekenmodel septembercirculaire 2026 | Rijksoverheid.nl</title><a href="{B}x/rm.ods"></a>')
    assert kies(haal, SITE + D + "2026/09/15/septembercirculaire-gemeentefonds-2026")["uitkeringsjaar"] == 2026


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--circulaire", help="handmatige keuze: documentpagina van één circulaire (terugval)")
    ap.add_argument("--ods", type=Path, help="een al gedownload rekenmodel (.ods)")
    ap.add_argument("--toon", action="store_true", help="niet schrijven")
    ap.add_argument("--zelftest", action="store_true")
    a = ap.parse_args()
    if a.zelftest:
        zelftest()
        return 0
    codes = codes_uit_register()
    try:
        circ = kies(haal_html, a.circulaire)
    except ZoekFout as e:
        print(f"fetch_gf_clusters.py: de circulaire kon niet bepaald worden: {e}", file=sys.stderr)
        print("Niets geschreven. Handmatig kiezen kan met --circulaire <documentpagina>.", file=sys.stderr)
        return 2
    print(f"circulaire: {circ['naam']} ({circ['keuze']}, {circ['datum']}) — {circ['rekenmodel_titel']}",
          file=sys.stderr)
    with tempfile.TemporaryDirectory() as d:
        ods = a.ods
        if ods is None:
            ods = Path(d) / "rekenmodel.ods"
            print(f"download {circ['bestand']}", file=sys.stderr)
            download(circ["bestand"], ods)
        data = bouw(ods, codes, circ, date.today().isoformat(), lokaal=a.ods is not None)
    for slug, g in data["gemeenten"].items():
        print(f"{slug:12} {g['code']} rij {g['rij']:>4}  Participatie € {g['clusters']['Participatie']:>14,.2f}")
    if a.toon:
        return 0
    UIT.parent.mkdir(parents=True, exist_ok=True)
    UIT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"geschreven: {UIT.relative_to(WORTEL)} (sha256 rekenmodel {data['metadata']['sha256']})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
