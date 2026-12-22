#!/usr/bin/env python3
"""
BUIG: de definitieve budgetten bijstand en loonkostensubsidie per gemeente,
uit de specificatie van SZW op open.overheid.nl → data/buig/budgetten.json

    python3 -I scripts/fetch_buig_budgetten.py --jaar 2025          # zoek, download, schrijf
    python3 -I scripts/fetch_buig_budgetten.py --jaar 2025 --toon   # kijken, niet schrijven
    python3 -I scripts/fetch_buig_budgetten.py --jaar 2025 --document-id ID
                                     # handmatige keuze van de specificatie (terugval);
                                     # staat dan als keuze "handmatig" in de metadata
    python3 -I scripts/fetch_buig_budgetten.py --zelftest           # zonder netwerk

WAAROM
    De SiSa-regel G2 (Gebundelde uitkering, BUIG) stond bij de meeste gemeenten
    zonder rijksbijdrage, en bij vier gemeenten helemaal niet. SZW publiceerde
    de definitieve budgetten 2025 per gemeente op rijksoverheid.nl, maar die
    documentpagina is op 30-09-2026 overschreven met de budgetten 2026. Dezelfde publicatie staat
    op open.overheid.nl (de Woo-index), met een vaste document-id. Dit
    script zoekt die daar op.

WELK JAAR
    --jaar is verplicht: het rekeningjaar dat werkKern gebruikt (de hoogste
    rekeningkolom, tvKolommen in app/src/lib/taakvelden.ts — nu 2025). Dit
    script raadt dat niet; scripts/genereer_buig.mjs toetst per gemeente dat
    het jaar in data/buig/budgetten.json gelijk is aan dat rekeningjaar, en
    stopt anders. Zo komt er nooit een budget 2026 naast een rekening 2025.

WELK DOCUMENT
    De zoek-api van open.overheid.nl (ZOEK hieronder), met als zoektekst de
    titel. Precies één resultaat moet aan alles voldoen: uitgever "ministerie
    van Sociale Zaken en Werkgelegenheid", titel exact "Specificatie
    definitieve budgetten bijstand en LKS <jaar>", bestandstype zip. Nul of
    meer dan één: een fout met de reden, geen gok en geen stille terugval op
    een ander jaar of een ander document. De pdf "Definitieve budgetten
    <jaar>" (zelfde uitgever) wordt ook opgezocht en gedownload, alleen voor
    de bronvermelding (id, URL, sha256); de cijfers komen uit de xlsx. Is er
    niet precies één pdf, dan staat dat op stderr en is pdf null in de
    metadata — de cijfers veranderen daar niet door.

DE BRON
    De zip bevat één .xlsx (het specificatie-hulpmiddel van SZW). Het
    verborgen blad "Data" heeft per gemeente een rij met onder meer ZP_nr
    (de CBS-code), Zakenpartner (naam), def_bijstand_<jaar> (overig budget),
    def_LKS_<jaar> (LKS-budget) en def_totaal_<jaar> (totaal). De pdf rondt
    dezelfde getallen af op hele euro's; dit script doet dat ook (en bewaart
    het onafgeronde totaal). Woudenberg (351): € 2.197.897, gelijk aan de
    rijksbijdrage in haar eigen G2-regel en haar jaarstukken 2025.

    Gelezen met zipfile en ElementTree (alleen de standaardbibliotheek); de
    download is onvertrouwde invoer, dus met maxima op de grootte. Alleen de
    gemeenten uit data/gemeenten/index.json worden weggeschreven, met hun
    CBS-code uit data/iv3/index.json en een naamcontrole op de rij.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import urllib.parse
import urllib.request
import zipfile
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

WORTEL = Path(__file__).resolve().parent.parent
GEMEENTEN_INDEX = WORTEL / "data" / "gemeenten" / "index.json"
IV3_INDEX = WORTEL / "data" / "iv3" / "index.json"
UIT = WORTEL / "data" / "buig" / "budgetten.json"

SITE = "https://open.overheid.nl"
ZOEK = SITE + "/overheid/openbaarmakingen/api/v0/zoek"
DOCUMENT = SITE + "/documenten/{id}/{soort}"
UITGEVER = "ministerie van Sociale Zaken en Werkgelegenheid"
TITEL_SPEC = "Specificatie definitieve budgetten bijstand en LKS {jaar}"
TITEL_PDF = "Definitieve budgetten {jaar}"
UA = {"User-Agent": "begrotingsblik/1.0 (buig-pijplijn)"}

MAX_DOWNLOAD = 50 << 20     # 50 MB; de zip is 0,6 MB
MAX_LID = 50 << 20          # per bestand in een zip, uitgepakt
BLAD = "Data"


class ZoekFout(RuntimeError):
    """Het vinden of lezen van de bron liep vast. Nooit stil opvangen."""


# ── Zoeken op open.overheid.nl ────────────────────────────────────────────

def zoek_url(zoektekst: str) -> str:
    return ZOEK + "?" + urllib.parse.urlencode({"zoektekst": zoektekst, "aantalResultaten": 50})


def treffers(antwoord: dict, titel: str, bestandstype: str) -> list[dict]:
    """De resultaten die precies passen: uitgever, titel en bestandstype."""
    if not isinstance(antwoord, dict) or not isinstance(antwoord.get("resultaten"), list):
        raise ZoekFout("antwoord van de zoek-api heeft geen lijst 'resultaten' — is de api veranderd?")
    uit = []
    for r in antwoord["resultaten"]:
        d = r.get("document") or {}
        if (d.get("publisher") == UITGEVER and (d.get("titel") or "").strip() == titel
                and r.get("bestandsType") == bestandstype and d.get("id")):
            uit.append({"id": d["id"], "titel": d["titel"].strip(), "publisher": d["publisher"],
                        "openbaarmakingsdatum": d.get("openbaarmakingsdatum"),
                        "mutatiedatumtijd": d.get("mutatiedatumtijd"), "pid": d.get("pid"),
                        "bestandstype": bestandstype})
    return uit


def _geldig_id(doc_id: str) -> str:
    if not re.fullmatch(r"[0-9A-Za-z_.-]{8,120}", doc_id):
        raise ZoekFout(f"ongeldige document-id: {doc_id!r}")
    return doc_id


def kies(haal_json, jaar: int, document_id: str | None = None,
         meld=lambda t: print(t, file=sys.stderr)) -> dict:
    """Bepaal specificatie (verplicht) en pdf (alleen bronvermelding).
    haal_json(url) → dict en meld(tekst) zijn injecteerbaar voor de zelftest."""
    titel = TITEL_SPEC.format(jaar=jaar)
    if document_id:
        spec = {"id": _geldig_id(document_id), "titel": titel, "publisher": UITGEVER,
                "openbaarmakingsdatum": None, "mutatiedatumtijd": None, "pid": None,
                "bestandstype": "application/zip"}
        keuze = "handmatig"
    else:
        lijst = treffers(haal_json(zoek_url(titel)), titel, "application/zip")
        if len(lijst) != 1:
            raise ZoekFout(f"verwachtte precies één '{titel}' van {UITGEVER} (zip) op open.overheid.nl, "
                           f"vond {len(lijst)}: {[x['id'] for x in lijst]} — nog niet gepubliceerd, "
                           "een tweede versie, of is de titel veranderd? Kies eventueel met --document-id")
        spec, keuze = lijst[0], "zoek-api"
    spec["url"] = DOCUMENT.format(id=spec["id"], soort="zip")

    titel_pdf = TITEL_PDF.format(jaar=jaar)
    pdfs = treffers(haal_json(zoek_url(titel_pdf)), titel_pdf, "application/pdf")
    pdf = None
    if len(pdfs) == 1:
        pdf = {**pdfs[0], "url": DOCUMENT.format(id=pdfs[0]["id"], soort="pdf")}
    else:
        meld(f"'{titel_pdf}' (pdf): {len(pdfs)} treffers, geen pdf in de bronvermelding "
             "(de cijfers komen uit de specificatie)")
    return {"jaar": jaar, "keuze": keuze, "spec": spec, "pdf": pdf}


def haal_json(url: str) -> dict:
    try:
        return json.loads(haal_bytes(url).decode("utf-8"))
    except ValueError as e:
        raise ZoekFout(f"{url}: geen json ({e})") from e


def haal_bytes(url: str) -> bytes:
    if not url.startswith(SITE + "/"):
        raise ZoekFout(f"alleen {SITE}: {url}")
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            # urllib volgt doorverwijzingen zelf: ook het eindadres moet op
            # open.overheid.nl liggen, anders lezen we niets.
            eind = r.geturl()
            if not eind.startswith(SITE + "/"):
                raise ZoekFout(f"{url}: doorverwezen buiten {SITE} ({eind})")
            data = r.read(MAX_DOWNLOAD + 1)
    except OSError as e:
        raise ZoekFout(f"{url}: {e}") from e
    if len(data) > MAX_DOWNLOAD:
        raise ZoekFout(f"{url}: groter dan {MAX_DOWNLOAD >> 20} MB")
    return data


# ── xlsx lezen (alleen stdlib) ────────────────────────────────────────────

M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PR = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def _lees_lid(z: zipfile.ZipFile, naam: str) -> bytes:
    info = z.getinfo(naam)
    if info.file_size > MAX_LID:
        raise ZoekFout(f"{naam}: uitgepakt {info.file_size} bytes, te groot")
    return z.read(naam)


def xlsx_uit_zip(inhoud: bytes) -> tuple[str, bytes]:
    """De zip van open.overheid.nl bevat precies één .xlsx."""
    if not inhoud.startswith(b"PK"):
        raise ZoekFout("download is geen zip (een HTML-foutpagina?)")
    with zipfile.ZipFile(io.BytesIO(inhoud)) as z:
        namen = [n for n in z.namelist() if n.lower().endswith(".xlsx")]
        if len(namen) != 1:
            raise ZoekFout(f"verwachtte precies één .xlsx in de zip, vond {namen}")
        return namen[0], _lees_lid(z, namen[0])


def _kolomindex(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    i = 0
    for c in letters:
        i = i * 26 + (ord(c) - 64)
    return i - 1


def lees_blad(xlsx: bytes, bladnaam: str) -> list[tuple[int, list]]:
    """(rijnummer, waarden) van één blad. Getallen als float, tekst als str."""
    with zipfile.ZipFile(io.BytesIO(xlsx)) as z:
        wb = ET.fromstring(_lees_lid(z, "xl/workbook.xml"))
        rid = next((s.get(R + "id") for s in wb.iter(M + "sheet") if s.get("name") == bladnaam), None)
        if rid is None:
            raise ZoekFout(f"blad '{bladnaam}' ontbreekt in de xlsx")
        rels = ET.fromstring(_lees_lid(z, "xl/_rels/workbook.xml.rels"))
        doel = next((r.get("Target") for r in rels.iter(PR + "Relationship") if r.get("Id") == rid), None)
        if not doel:
            raise ZoekFout(f"blad '{bladnaam}': geen relatie {rid}")
        pad = doel.lstrip("/") if doel.startswith("/") else "xl/" + doel
        gedeeld = []
        if "xl/sharedStrings.xml" in z.namelist():
            gedeeld = ["".join(si.itertext()) for si in
                       ET.fromstring(_lees_lid(z, "xl/sharedStrings.xml")).iter(M + "si")]
        blad = ET.fromstring(_lees_lid(z, pad))
    rijen = []
    for row in blad.iter(M + "row"):
        waarden: list = []
        for c in row.iter(M + "c"):
            i = _kolomindex(c.get("r"))
            t, v = c.get("t"), c.find(M + "v")
            if t == "s" and v is not None:
                w = gedeeld[int(v.text)]
            elif t == "inlineStr":
                w = "".join(c.find(M + "is").itertext())
            elif t in ("str", "e"):
                w = v.text if v is not None else None
            elif v is not None and v.text is not None:
                w = float(v.text)
            else:
                w = None
            waarden.extend([None] * (i + 1 - len(waarden)))
            waarden[i] = w
        rijen.append((int(row.get("r")), waarden))
    return rijen


def budgetten_uit_blad(rijen: list[tuple[int, list]], jaar: int) -> dict[int, dict]:
    """Alle gemeenten in het blad: CBS-code → {naam, rij, totaal, lks, overig}."""
    nodig = {"code": "ZP_nr", "naam": "Zakenpartner", "overig": f"def_bijstand_{jaar}",
             "lks": f"def_LKS_{jaar}", "totaal": f"def_totaal_{jaar}"}
    kop = next(((nr, r) for nr, r in rijen if "ZP_nr" in r and "Zakenpartner" in r), None)
    if kop is None:
        raise ZoekFout(f"blad '{BLAD}': geen kopregel met ZP_nr en Zakenpartner")
    kopnr, koprij = kop
    ontbreekt = [k for k in nodig.values() if k not in koprij]
    if ontbreekt:
        andere = sorted({m.group(1) for k in koprij if isinstance(k, str)
                         for m in [re.match(r"def_totaal_(\d{4})$", k)] if m})
        raise ZoekFout(f"blad '{BLAD}': kolommen {ontbreekt} ontbreken"
                       + (f" (wel definitief totaal voor {andere})" if andere else "")
                       + " — is dit de specificatie van een ander jaar?")
    k = {veld: koprij.index(kol) for veld, kol in nodig.items()}
    uit: dict[int, dict] = {}
    for nr, r in rijen:
        if nr <= kopnr:
            continue
        w = lambda veld: r[k[veld]] if k[veld] < len(r) else None
        code = w("code")
        if code is None and not any(x is not None for x in r):
            continue
        if not isinstance(code, float) or code != int(code):
            continue                    # voetregels, totalen
        code = int(code)
        bedragen = {veld: w(veld) for veld in ("totaal", "lks", "overig")}
        for veld, v in bedragen.items():
            if not isinstance(v, float):
                raise ZoekFout(f"rij {nr} (code {code}): {nodig[veld]} is geen getal ({v!r})")
            if v < 0:
                raise ZoekFout(f"rij {nr} (code {code}): {nodig[veld]} is negatief ({v})")
        if abs(bedragen["lks"] + bedragen["overig"] - bedragen["totaal"]) > 0.5:
            raise ZoekFout(f"rij {nr} (code {code}): LKS + overig ≠ totaal")
        if code in uit:
            raise ZoekFout(f"code {code} staat twee keer in het blad (rijen {uit[code]['rij']} en {nr})")
        uit[code] = {"naam": str(w("naam") or "").strip(), "rij": nr,
                     "totaal_exact": round(bedragen["totaal"], 6),
                     "totaal": round(bedragen["totaal"]), "lks": round(bedragen["lks"]),
                     "overig": round(bedragen["overig"])}
    if len(uit) < 100:
        raise ZoekFout(f"blad '{BLAD}': maar {len(uit)} gemeenten — dit is niet de landelijke specificatie")
    return uit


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


def _naam_past(slug: str, naam: str) -> bool:
    # SZW schrijft "Groningen (gemeente)", "Bergen (L.)"; onze gemeenten niet,
    # maar een toevoeging tussen haakjes mag geen valse fout geven.
    kaal = re.sub(r"\s*\(.*\)$", "", naam).strip().lower()
    return kaal == slug.replace("-", " ").lower()


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def bouw(zip_inhoud: bytes, pdf_inhoud: bytes | None, codes: dict[str, int], bron: dict,
         opgehaald: str) -> dict:
    jaar = bron["jaar"]
    xlsx_naam, xlsx = xlsx_uit_zip(zip_inhoud)
    alle = budgetten_uit_blad(lees_blad(xlsx, BLAD), jaar)
    gem = {}
    for slug, code in codes.items():
        if code not in alle:
            raise ZoekFout(f"{slug}: CBS-code {code} staat niet in de specificatie {jaar}")
        r = alle[code]
        if not _naam_past(slug, r["naam"]):
            raise ZoekFout(f"{slug}: rij {r['rij']} (code {code}) heet '{r['naam']}'")
        gem[slug] = {"code": f"GM{code:04d}", **r}
    spec = bron["spec"]
    pdf = None
    if bron["pdf"]:
        p = bron["pdf"]
        pdf = {"id": p["id"], "titel": p["titel"], "url": p["url"], "pid": p["pid"],
               "openbaarmakingsdatum": p["openbaarmakingsdatum"],
               "sha256": sha256(pdf_inhoud) if pdf_inhoud else None}
    return {
        "schema": "buig-budgetten/1",
        "metadata": {
            "jaar": jaar, "soort": "definitief", "keuze": bron["keuze"],
            "titel": spec["titel"], "uitgever": UITGEVER,
            "document_id": spec["id"], "url": spec["url"], "pid": spec["pid"],
            "openbaarmakingsdatum": spec["openbaarmakingsdatum"],
            "mutatiedatumtijd": spec["mutatiedatumtijd"],
            "sha256": sha256(zip_inhoud), "xlsx": xlsx_naam, "xlsx_sha256": sha256(xlsx),
            "blad": BLAD,
            "kolommen": {"totaal": f"def_totaal_{jaar}", "lks": f"def_LKS_{jaar}",
                         "overig": f"def_bijstand_{jaar}"},
            "pdf": pdf, "zoek_api": ZOEK, "opgehaald": opgehaald, "eenheid": "euro",
            "toelichting": "Definitief budget gebundelde uitkering (BUIG: bijstand, IOAW, IOAZ, "
                           "Bbz-levensonderhoud en loonkostensubsidie) per gemeente, zoals SZW het "
                           "vaststelde. Bedragen afgerond op hele euro's, zoals in de pdf; "
                           "totaal_exact is het onafgeronde totaal uit de specificatie.",
            "script": "scripts/fetch_buig_budgetten.py",
        },
        "gemeenten": gem,
    }


# ── Zelftest ──────────────────────────────────────────────────────────────

def _maak_xlsx(rijen: list[list], bladnaam: str = BLAD) -> bytes:
    """Een minimale xlsx zoals die van SZW: workbook, rels, sharedStrings en
    een blad met zowel gedeelde als inline tekst."""
    gedeeld: list[str] = []
    def cel(ref, v):
        if v is None:
            return ""
        if isinstance(v, (int, float)):
            return f'<c r="{ref}"><v>{v}</v></c>'
        if v.startswith("inline:"):
            return f'<c r="{ref}" t="inlineStr"><is><t>{v[7:]}</t></is></c>'
        gedeeld.append(v)
        return f'<c r="{ref}" t="s"><v>{len(gedeeld) - 1}</v></c>'
    xml_rijen = ""
    for i, r in enumerate(rijen, start=1):
        xml_rijen += f'<row r="{i}">' + "".join(cel(f"{chr(65 + j)}{i}", v) for j, v in enumerate(r)) + "</row>"
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" ' \
         'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns}><sheets><sheet name="Start" sheetId="1" r:id="rId1"/>'
                   f'<sheet name="{bladnaam}" sheetId="3" state="hidden" r:id="rId4"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId4" Target="worksheets/sheet4.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData/></worksheet>')
        z.writestr("xl/worksheets/sheet4.xml", f'<worksheet {ns}><sheetData>{xml_rijen}</sheetData></worksheet>')
        z.writestr("xl/sharedStrings.xml", f'<sst {ns}>' + "".join(f"<si><t>{s}</t></si>" for s in gedeeld) + "</sst>")
    return b.getvalue()


def _maak_zip(xlsx: bytes, naam: str = "Specificatie definitieve budgetten bijstand en LKS 2025.xlsx") -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(naam, xlsx)
    return b.getvalue()


def _faalt(f, tekst=""):
    try:
        f()
    except ZoekFout as e:
        assert tekst in str(e), e
    else:
        raise AssertionError(f"moest falen ({tekst})")


def zelftest() -> None:
    kop = ["ZP_nr", "Zakenpartner", "budgetaandeel_bijstand", "def_bijstand_2025", "def_LKS_2025",
           "def_totaal_2025", "ZP_nr"]
    # Vulling tot boven de 100 gemeenten (de ondergrens voor 'landelijk').
    vul = [[1000 + i, f"Gemeente {i}", 0.001, 10.0, 5.0, 15.0, 1000 + i] for i in range(100)]
    rijen = [[1, 2, 3, 4, 5, 6, 7], kop,
             [351, "Woudenberg", 0.0003, 1947704.1356080223, 250192.4215681341, 2197896.5571761564, 351],
             [313, "inline:Bunschoten", 0.0004, 3000000.4, 200000.4, 3200000.8, 313],
             [310, "De Bilt", 0.001, 7000000.0, 500000.0, 7500000.0, 310],
             [14, "Groningen (gemeente)", 0.02, 189211281.8, 10397311.8, 199608593.6, 14],
             *vul, [None, "Totaal", None, 1.0, 1.0, 2.0]]
    alle = budgetten_uit_blad(lees_blad(_maak_xlsx(rijen), BLAD), 2025)
    w = alle[351]
    # Afronden zoals de pdf: Woudenberg € 2.197.897 = 1.947.704 + 250.192.
    assert (w["totaal"], w["lks"], w["overig"], w["rij"]) == (2197897, 250192, 1947704, 3), w
    assert alle[313]["naam"] == "Bunschoten", alle[313]          # inline tekst
    assert 14 in alle and len(alle) == 104, len(alle)              # de totaalregel telt niet mee
    assert _naam_past("de-bilt", "De Bilt") and _naam_past("groningen", "Groningen (gemeente)")
    assert not _naam_past("baarn", "Barneveld")

    # Een ander jaar dan gevraagd: stoppen, met het jaar dat er wél staat.
    _faalt(lambda: budgetten_uit_blad(lees_blad(_maak_xlsx(rijen), BLAD), 2026), "wel definitief totaal voor ['2025']")
    # Blad ontbreekt.
    _faalt(lambda: lees_blad(_maak_xlsx(rijen, "Anders"), BLAD), "blad 'Data' ontbreekt")
    # Twee keer dezelfde code.
    _faalt(lambda: budgetten_uit_blad(lees_blad(_maak_xlsx(rijen + [rijen[2]]), BLAD), 2025), "twee keer")
    # LKS + overig ≠ totaal.
    kapot = [r[:] for r in rijen]; kapot[2][5] = 2297896.0
    _faalt(lambda: budgetten_uit_blad(lees_blad(_maak_xlsx(kapot), BLAD), 2025), "LKS + overig")
    # Een lege cel waar een bedrag hoort.
    kapot = [r[:] for r in rijen]; kapot[2][4] = None
    _faalt(lambda: budgetten_uit_blad(lees_blad(_maak_xlsx(kapot), BLAD), 2025), "geen getal")
    # Te weinig gemeenten: een verkeerd blad of een uittreksel.
    _faalt(lambda: budgetten_uit_blad(lees_blad(_maak_xlsx(rijen[:4]), BLAD), 2025), "niet de landelijke")
    # De zip: geen zip, of niet precies één xlsx.
    _faalt(lambda: xlsx_uit_zip(b"<html>onderhoud</html>"), "geen zip")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("a.xlsx", b"x"); z.writestr("b.xlsx", b"y")
    _faalt(lambda: xlsx_uit_zip(b.getvalue()), "precies één .xlsx")

    # bouw(): alleen de eigen gemeenten, op CBS-code én naam.
    zipb = _maak_zip(_maak_xlsx(rijen))
    bron = {"jaar": 2025, "keuze": "zoek-api",
            "spec": {"id": "491b", "titel": "Specificatie definitieve budgetten bijstand en LKS 2025",
                     "url": "u", "pid": "p", "openbaarmakingsdatum": "2026-09-30", "mutatiedatumtijd": "m"},
            "pdf": None}
    d = bouw(zipb, None, {"woudenberg": 351, "de-bilt": 310}, bron, "2026-11-29")
    assert list(d["gemeenten"]) == ["woudenberg", "de-bilt"], d["gemeenten"]
    assert d["gemeenten"]["woudenberg"]["code"] == "GM0351" and d["metadata"]["sha256"] == sha256(zipb)
    assert d["metadata"]["pdf"] is None and d["metadata"]["jaar"] == 2025
    _faalt(lambda: bouw(zipb, None, {"baarn": 351}, bron, "x"), "heet 'Woudenberg'")
    _faalt(lambda: bouw(zipb, None, {"x": 999}, bron, "x"), "staat niet in de specificatie")

    _zelftest_kies()
    print("fetch_buig_budgetten.py --zelftest: ok")


def _zelftest_kies() -> None:
    """De keuze op nagemaakte antwoorden van de zoek-api (vorm zoals
    open.overheid.nl op 29-11-2026)."""
    def res(id_, titel, soort="application/zip", uitgever=UITGEVER):
        return {"bestandsType": soort, "document": {"id": id_, "titel": titel, "publisher": uitgever,
                "openbaarmakingsdatum": "2026-09-30", "mutatiedatumtijd": "2026-09-30T08:59:54.812Z",
                "pid": f"{SITE}/documenten/{id_}"}}
    spec, pdf = TITEL_SPEC.format(jaar=2025), TITEL_PDF.format(jaar=2025)
    antwoorden = {
        zoek_url(spec): {"resultaten": [
            res("491b147d-a9e5-433f-bca2-aead03f5fec6", spec),
            res("80c9975c_1", "Onderzoeksrapport evaluatie financieringssystematiek van loonkostensubsidie (LKS)", "application/pdf"),
            res("aaaaaaaa-2024", TITEL_SPEC.format(jaar=2024)),
            res("bbbbbbbb-bzk", spec, uitgever="ministerie van Binnenlandse Zaken en Koninkrijksrelaties")]},
        zoek_url(pdf): {"resultaten": [res("823f2922-1077-42f1-8015-6d676963a8dc", pdf, "application/pdf"),
                                       res("e3673be1", "Toelichting definitief macrobudget 2025", "application/pdf")]},
    }
    haal = lambda url: antwoorden[url]
    k = kies(haal, 2025)
    assert k["spec"]["id"] == "491b147d-a9e5-433f-bca2-aead03f5fec6" and k["keuze"] == "zoek-api", k
    assert k["spec"]["url"] == f"{SITE}/documenten/491b147d-a9e5-433f-bca2-aead03f5fec6/zip", k
    assert k["pdf"]["url"] == f"{SITE}/documenten/823f2922-1077-42f1-8015-6d676963a8dc/pdf", k
    # Geen specificatie voor 2026 (nog niet gepubliceerd): stoppen, niet 2025 nemen.
    antwoorden[zoek_url(TITEL_SPEC.format(jaar=2026))] = antwoorden[zoek_url(spec)]
    _faalt(lambda: kies(haal, 2026), "vond 0")
    # Twee versies met dezelfde titel: niet raden.
    antwoorden[zoek_url(spec)]["resultaten"].append(res("ccc-tweede-versie", spec))
    _faalt(lambda: kies(haal, 2025), "vond 2")
    # Handmatig: die ene id, zo vastgelegd; een rare id wordt geweigerd.
    h = kies(haal, 2025, "491b147d-a9e5-433f-bca2-aead03f5fec6", meld=lambda t: None)
    assert h["keuze"] == "handmatig" and h["spec"]["url"].endswith("/491b147d-a9e5-433f-bca2-aead03f5fec6/zip")
    _faalt(lambda: kies(haal, 2025, "../../x"), "ongeldige document-id")
    # Geen pdf: gemeld, pdf null, de keuze van de specificatie blijft staan.
    antwoorden[zoek_url(pdf)] = {"resultaten": []}
    meldingen = []
    h = kies(haal, 2025, "491b147d-a9e5-433f-bca2-aead03f5fec6", meld=meldingen.append)
    assert h["pdf"] is None and len(meldingen) == 1 and "0 treffers" in meldingen[0], meldingen
    # Een veranderde api: fout, geen lege lijst.
    _faalt(lambda: treffers({"hits": []}, spec, "application/zip"), "is de api veranderd")
    # Alleen open.overheid.nl.
    _faalt(lambda: haal_bytes("https://example.org/x"), "alleen")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jaar", type=int, help="het rekeningjaar (verplicht, behalve bij --zelftest)")
    ap.add_argument("--document-id", help="handmatige keuze van de specificatie (terugval)")
    ap.add_argument("--toon", action="store_true", help="niet schrijven")
    ap.add_argument("--zelftest", action="store_true")
    a = ap.parse_args()
    if a.zelftest:
        zelftest()
        return 0
    if not a.jaar or not 2015 <= a.jaar <= 2100:
        ap.error("--jaar <rekeningjaar> is verplicht (nu 2025; zie de kop van dit script)")
    codes = codes_uit_register()
    try:
        bron = kies(haal_json, a.jaar, a.document_id)
        print(f"specificatie: {bron['spec']['titel']} ({bron['keuze']}, {bron['spec']['url']})", file=sys.stderr)
        zip_inhoud = haal_bytes(bron["spec"]["url"])
        pdf_inhoud = haal_bytes(bron["pdf"]["url"]) if bron["pdf"] else None
        if pdf_inhoud is not None and not pdf_inhoud.startswith(b"%PDF"):
            raise ZoekFout(f"{bron['pdf']['url']}: geen pdf")
        data = bouw(zip_inhoud, pdf_inhoud, codes, bron, date.today().isoformat())
    except ZoekFout as e:
        print(f"fetch_buig_budgetten.py: {e}", file=sys.stderr)
        print("Niets geschreven.", file=sys.stderr)
        return 2
    for slug, g in data["gemeenten"].items():
        e = lambda x: f"{x:,}".replace(",", ".")
        print(f"{slug:12} {g['code']} rij {g['rij']:>4}  BUIG {a.jaar} € {e(g['totaal']):>12}"
              f"  (LKS € {e(g['lks'])}; overig € {e(g['overig'])})")
    if a.toon:
        return 0
    UIT.parent.mkdir(parents=True, exist_ok=True)
    UIT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"geschreven: {UIT.relative_to(WORTEL)} (sha256 zip {data['metadata']['sha256']})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
