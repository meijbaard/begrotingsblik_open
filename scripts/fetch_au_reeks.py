#!/usr/bin/env python3
"""
Gemeentefonds: de algemene uitkering per cluster, per gemeente, per
uitkeringsjaar sinds het nieuwe verdeelmodel (2023) → data/gf/au_reeks.json

    python3 scripts/fetch_au_reeks.py              # zoek, download, schrijf
    python3 scripts/fetch_au_reeks.py --toon       # kijken, niet schrijven
    python3 scripts/fetch_au_reeks.py --zelftest   # zonder netwerk

WAAROM
    De pagina Structureel saldo zet de netto lasten per cluster (Iv3) naast
    wat het rekenmodel van het Rijk voor dat cluster verdeelt, per jaar en
    voor alle gemeenten in data/iv3/index.json, zodat je ziet waar een
    gemeente structureel meer of minder uitgeeft dan de verdeelsleutel, en
    of de buren dat ook doen. data/gf/clusters.json heeft alleen de laatste
    circulaire en alleen de gemeenten van het register; dit bestand heeft
    een reeks, en alle Iv3-gemeenten.

WELKE CIRCULAIRE PER JAAR
    Per uitkeringsjaar de laatste circulaire van dat jaar met een rekenmodel:
    september, en zolang die er nog niet is mei. December heeft geen
    rekenmodel en wordt overgeslagen (zoals in fetch_gf_clusters.py). Latere
    circulaires (mei van het jaar erna) rekenen het jaar soms nog na, maar
    hun rekenmodel heeft geen blad meer voor dat jaar. Voor het lopende jaar
    is dit dezelfde circulaire als in data/gf/clusters.json.

WAAROM PAS VANAF 2023
    Tot en met 2022 gold het oude verdeelmodel met andere clusters (Werk en
    inkomen, Jeugd, Maatschappelijke ondersteuning, Educatie, ...). Die zijn
    niet een-op-een op de huidige clusters te leggen; een reeks over die grens
    zou een breuk tonen die niets met de gemeente te maken heeft.

DE BRON
    Het rekenmodel (OpenDocument-rekenblad), blad "AU per cluster <jaar>"
    (2025: "AU_per_cluster_2025"). Een rekenkundige verdeelsleutel, geen
    geoormerkt budget: zo staat het ook in de metadata en op de pagina.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_gf_clusters as gf  # noqa: E402

WORTEL = gf.WORTEL
IV3_INDEX = WORTEL / "data" / "iv3" / "index.json"
UIT = WORTEL / "data" / "gf" / "au_reeks.json"
EERSTE_JAAR = 2023


def bladnaam(namen: list[str], jaar: int) -> str:
    """De naam van het blad 'AU per cluster <jaar>' in dit rekenmodel; in 2025
    met lage streepjes."""
    for n in (f"AU per cluster {jaar}", f"AU_per_cluster_{jaar}"):
        if n in namen:
            return n
    raise ValueError(f"geen blad 'AU per cluster {jaar}' (bladen: {', '.join(namen[:8])}…)")


def bladen(ods: Path) -> list[str]:
    import zipfile
    from xml.etree import ElementTree as ET
    with zipfile.ZipFile(ods) as z, z.open("content.xml") as f:
        return [el.get(gf.T + "name") for _, el in ET.iterparse(f, events=("start",)) if el.tag == gf.T + "table"]


def kies_per_jaar(haal, jaren: list[int], meld=lambda t: print(t, file=sys.stderr)) -> dict[int, dict]:
    """Per uitkeringsjaar de circulaire en het rekenmodel. Een jaar zonder
    mei- of septembercirculaire met rekenmodel is een fout."""
    alle = gf.circulaires_uit_overzicht(haal(gf.OVERZICHT))
    uit = {}
    for jaar in jaren:
        kandidaten = [c for c in alle if c["jaar"] == jaar]   # al nieuwste eerst
        gekozen = None
        for circ in kandidaten:
            rm = gf.rekenmodel_uit_circulaire(haal(circ["pagina"]), circ)
            if rm is None:
                if circ["soort"] != "december":
                    raise gf.ZoekFout(f"{circ['sleutel']}: geen rekenmodel gevonden op {circ['pagina']}")
                meld(f"{circ['sleutel']}: geen rekenmodel, overgeslagen")
                continue
            info = gf.ods_uit_rekenmodel(haal(rm), rm)
            gekozen = {**circ, "rekenmodel_pagina": rm, "rekenmodel_titel": info["titel"],
                       "gepubliceerd": info["gepubliceerd"], "bestand": info["bestand"]}
            break
        if not gekozen:
            raise gf.ZoekFout(f"uitkeringsjaar {jaar}: geen circulaire met rekenmodel")
        uit[jaar] = gekozen
    return uit


def _naam(n: str) -> str:
    return n.lower().replace(" (gemeente)", "").strip()


def lees_jaar(ods: Path, jaar: int, gemeenten: list[dict]) -> tuple[str, dict]:
    """Het blad van één jaar, voor de gemeenten die er dat jaar bestonden."""
    blad = bladnaam(bladen(ods), jaar)
    rijen = gf.lees_blad(ods, blad)
    codes = {g["code"]: int(g["code"][2:]) for g in gemeenten}
    gem = gf.clusters_uit_blad(rijen, codes)
    uit = {}
    for code, g in gem.items():
        verwacht = next(x["naam"] for x in gemeenten if x["code"] == code)
        if _naam(g["naam"]) != _naam(verwacht):
            raise ValueError(f"{code}: rij {g['rij']} heet '{g['naam']}', verwacht '{verwacht}'")
        uit[code] = {"naam": g["naam"], "rij": g["rij"], "clusters": g["clusters"], "totaal": g["totaal"]}
    return blad, uit


def gemeenten_in(jaar: int) -> list[dict]:
    """De Iv3-gemeenten die in dat jaar bestonden (opgeheven: niet)."""
    idx = json.loads(IV3_INDEX.read_text(encoding="utf-8"))
    return [g for g in idx["gemeenten"] if jaar in g.get("jaren", []) or not g.get("opgevolgd_door")]


def bouw(per_jaar: dict[int, dict], odsen: dict[int, Path], opgehaald: str) -> dict:
    jaren = {}
    for jaar, circ in sorted(per_jaar.items()):
        blad, gem = lees_jaar(odsen[jaar], jaar, gemeenten_in(jaar))
        jaren[str(jaar)] = {
            "circulaire": circ["sleutel"],
            "naam": f"{circ['soort'].capitalize()}circulaire gemeentefonds {circ['jaar']}",
            "uitgegeven": circ["datum"], "circulaire_pagina": circ["pagina"],
            "pagina": circ["rekenmodel_pagina"], "titel": circ["rekenmodel_titel"],
            "gepubliceerd": circ["gepubliceerd"], "bestand": circ["bestand"],
            "sha256": gf.sha256(odsen[jaar]), "blad": blad,
            "gemeenten": gem,
        }
    return {
        "schema": "au-reeks/1",
        "metadata": {
            "opgehaald": opgehaald, "eenheid": "euro", "overzicht": gf.OVERZICHT,
            "toelichting": "Algemene uitkering per cluster per gemeente volgens het rekenmodel van BZK, "
                           "per uitkeringsjaar de laatste circulaire van dat jaar met rekenmodel. Een "
                           "rekenkundige verdeelsleutel, geen geoormerkt budget. Vanaf 2023 (nieuw verdeelmodel).",
            "script": "scripts/fetch_au_reeks.py",
        },
        "jaren": jaren,
    }


# ── Zelftest ──────────────────────────────────────────────────────────────

def zelftest() -> None:
    # 1. De bladnaam in beide schrijfwijzen; ontbreken is een fout.
    assert bladnaam(["Toelichting", "AU per cluster 2026"], 2026) == "AU per cluster 2026"
    assert bladnaam(["AU_per_cluster_2025"], 2025) == "AU_per_cluster_2025"
    try:
        bladnaam(["AU per cluster 2026"], 2025)
    except ValueError:
        pass
    else:
        raise AssertionError("ontbrekend blad moest falen")
    # 2. Een jaar lezen uit een nagemaakt rekenmodel, met naamcontrole.
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.ods"
        gf._maak_ods(p)
        blad, gem = lees_jaar(p, 2026, [{"code": "GM0351", "naam": "Woudenberg"}])
        assert blad == "AU per cluster 2026" and gem["GM0351"]["clusters"]["Participatie"] == 1490609.3, gem
        try:
            lees_jaar(p, 2026, [{"code": "GM0351", "naam": "Leusden"}])
        except ValueError:
            pass
        else:
            raise AssertionError("verkeerde naam moest falen")
    # 3. Per jaar: september boven mei, december zonder rekenmodel overgeslagen,
    #    een jaar zonder rekenmodel is een fout.
    D = "/documenten/"
    B = gf.SITE + "/site/binaries/x/"
    pdf = lambda sl: f'<a href="{B}{sl}/{sl}.pdf">pdf</a>'
    paginas = {
        gf.OVERZICHT: "".join(f'<a href="{D}{p}">x</a>' for p in [
            "2025/12/16/decembercirculaire-gemeentefonds-2025", "2025/09/16/septembercirculaire-gemeentefonds-2025",
            "2025/05/28/meicirculaire-gemeentefonds-2025", "2026/05/29/meicirculaire-gemeentefonds-2026"]),
        gf.SITE + D + "2025/12/16/decembercirculaire-gemeentefonds-2025": pdf("decembercirculaire-gemeentefonds-2025"),
        gf.SITE + D + "2025/09/16/septembercirculaire-gemeentefonds-2025":
            f'<a href="{D}2025/09/16/rekenmodel-septembercirculaire-2025">r</a>',
        gf.SITE + D + "2025/09/16/rekenmodel-septembercirculaire-2025":
            f'<title>Rekenmodel septembercirculaire 2025 | R</title><a href="{B}s25.ods">o</a>',
        gf.SITE + D + "2026/05/29/meicirculaire-gemeentefonds-2026":
            f'<a href="{D}2026/05/29/rekenmodel-meicirculaire-2026">r</a>',
        gf.SITE + D + "2026/05/29/rekenmodel-meicirculaire-2026":
            f'<title>Rekenmodel meicirculaire 2026 | R</title><a href="{B}m26.ods">o</a>',
    }
    haal = lambda u: paginas[u]
    meldingen = []
    k = kies_per_jaar(haal, [2025, 2026], meld=meldingen.append)
    assert k[2025]["sleutel"] == "septembercirculaire-2025" and k[2025]["bestand"].endswith("s25.ods"), k
    assert k[2026]["sleutel"] == "meicirculaire-2026", k
    assert meldingen == ["decembercirculaire-2025: geen rekenmodel, overgeslagen"], meldingen
    try:
        kies_per_jaar(haal, [2024])
    except gf.ZoekFout:
        pass
    else:
        raise AssertionError("jaar zonder circulaire moest falen")
    print("fetch_au_reeks.py --zelftest: ok")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--toon", action="store_true", help="niet schrijven")
    ap.add_argument("--zelftest", action="store_true")
    a = ap.parse_args()
    if a.zelftest:
        zelftest()
        return 0
    jaren = list(range(EERSTE_JAAR, date.today().year + 1))
    try:
        per_jaar = kies_per_jaar(gf.haal_html, jaren)
    except gf.ZoekFout as e:
        print(f"fetch_au_reeks.py: {e}. Niets geschreven.", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as d:
        odsen = {}
        for jaar, c in per_jaar.items():
            odsen[jaar] = Path(d) / f"{jaar}.ods"
            print(f"{jaar}: {c['sleutel']} — download {c['bestand']}", file=sys.stderr)
            gf.download(c["bestand"], odsen[jaar])
        data = bouw(per_jaar, odsen, date.today().isoformat())
    for j, v in data["jaren"].items():
        w = v["gemeenten"].get("GM0351")
        print(f"{j}: {v['circulaire']:28} {len(v['gemeenten'])} gemeenten"
              + (f"  Woudenberg jeugd € {w['clusters']['Individuele voorzieningen Jeugd']:,.0f}" if w else ""))
    if a.toon:
        return 0
    UIT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"geschreven: {UIT.relative_to(WORTEL)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
