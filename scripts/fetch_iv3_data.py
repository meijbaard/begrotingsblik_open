#!/usr/bin/env python3
"""
ETL: CBS Gemeenterekeningen per taakveldgroep -> data/benchmark_iv3.js

Bron: CBS StatLine 84413NED "Gemeenterekeningen; gemeentelijke taakvelden,
gemeentegrootteklasse, regio" (2017-2024, euro/inwoner en mln euro).
NB: er is ook een begrotingstabel (83641NED); gekozen is de
rekeningen-tabel 84413NED omdat het dashboard op jaarstukken/realisatie stuurt.
StatLine bevat geen taakveldcijfers per individuele gemeente meer — de
Woudenberg-balken in de benchmarkgrafiek komen uit de eigen jaarstukken
(TV_DATA in data/gemeenten/woudenberg/financien.json), de benchmark uit deze tabel.

Alleen stdlib; output volgt het window.*-patroon van de andere databestanden
en werkt dus ook op file://.
"""
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DATASET = "84413NED"
BASE = f"https://opendata.cbs.nl/ODataApi/odata/{DATASET}"
OUTPUT_PATH = Path(__file__).parent.parent / "data" / "benchmark_iv3.js"

# Regiokenmerken: de grootteklassen die het register nodig heeft. Woudenberg
# en Bunnik vallen in 10-20k, Baarn/Leusden/Soest/De Bilt in 20-50k,
# Woerden in 50-100k, Amersfoort in 100-150k. De schil kiest per gemeente de
# klasse op inwonertal (lib/findata.ts), dus elke klasse van een gemeente in
# het register moet hier binnenkomen.
REGIOS = {
    "A007396": "klasse10_20k",    # 10 000 tot 20 000 inwoners
    "A007398": "klasse20_50k",    # 20 000 tot 50 000 inwoners
    "A007399": "klasse50_100k",   # 50 000 tot 100 000 inwoners
    "A007402": "klasse100_150k",  # 100 000 tot 150 000 inwoners
    "NL01   ": "nederland",
}

# De negen hoofdtaakveldgroepen (BBV-hoofdtaakvelden 0 t/m 8) voor de grafiek;
# de overige (sub)groepen gaan ook mee in de output voor later gebruik.
HOOFDGROEPEN = [
    "A041550",  # Totaal bestuur en ondersteuning
    "A041596",  # Totaal veiligheid
    "A041559",  # Totaal verkeer, vervoer en waterstaat
    "A041563",  # Totaal economie
    "A041566",  # Totaal onderwijs
    "A041569",  # Totaal sport, cultuur en recreatie
    "A041577",  # Totaal sociaal domein
    "A041586",  # Totaal volksgezondheid en milieu
    "A041591",  # Totaal volkshuisvesting, RO en sted. vern.
]


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "begrotingsblik/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_alle_rijen(url):
    """Volg OData-paginering (odata.nextLink) tot alles binnen is."""
    rijen = []
    while url:
        data = fetch_json(url)
        rijen += data.get("value", [])
        url = data.get("odata.nextLink")
    return rijen


def main():
    print(f"Metadata {DATASET} ophalen...")
    taakvelden = {v["Key"].strip(): v["Title"].strip()
                  for v in fetch_json(f"{BASE}/GemeentelijkeTaakvelden")["value"]}
    regio_titels = {v["Key"]: v["Title"].strip()
                    for v in fetch_json(f"{BASE}/Regiokenmerken")["value"]}
    perioden = [v["Key"] for v in fetch_json(f"{BASE}/Perioden")["value"]]
    jaren = sorted(int(p[:4]) for p in perioden)
    print(f"  {len(taakvelden)} taakveldgroepen, jaren {jaren[0]}-{jaren[-1]}")

    filt = " or ".join(f"Regiokenmerken eq '{k}'" for k in REGIOS)
    url = f"{BASE}/TypedDataSet?$filter={urllib.parse.quote(filt)}"
    print("Data ophalen...")
    rijen = fetch_alle_rijen(url)
    print(f"  {len(rijen)} rijen")

    # regios[alias][taakveldKey][jaar] = { l: lasten €/inw, b: baten €/inw }
    regios = {alias: {} for alias in REGIOS.values()}
    for r in rijen:
        alias = REGIOS.get(r["Regiokenmerken"])
        if not alias:
            continue
        tv = r["GemeentelijkeTaakvelden"].strip()
        jaar = int(r["Perioden"][:4])
        regios[alias].setdefault(tv, {})[jaar] = {
            "l": r.get("Lasten_5"),   # euro/inwoner
            "b": r.get("Baten_4"),
        }

    for alias in REGIOS.values():
        if len(regios[alias]) != len(taakvelden):
            raise SystemExit(f"FOUT: {alias} heeft {len(regios[alias])} taakveldgroepen, verwacht {len(taakvelden)}")

    out = {
        "metadata": {
            "gegenereerd_op": datetime.now(timezone.utc).isoformat(),
            "bron": f"CBS StatLine {DATASET} — Gemeenterekeningen; gemeentelijke taakvelden, "
                    "gemeentegrootteklasse, regio (euro per inwoner)",
            "jaren": jaren,
            "regio_labels": {alias: regio_titels[key].strip() for key, alias in REGIOS.items()},
            "taakvelden": taakvelden,
            "hoofdgroepen": HOOFDGROEPEN,
        },
        "regios": regios,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write("// Gegenereerd door scripts/fetch_iv3_data.py — niet handmatig bewerken\n")
        f.write("window.IV3_WB = ")
        f.write(json.dumps(out, ensure_ascii=False))
        f.write(";\n")
    print(f"\n✓ {OUTPUT_PATH}")
    print(f"  {len(REGIOS)} regio's | {len(taakvelden)} taakveldgroepen | jaren {jaren[0]}-{jaren[-1]}")


if __name__ == "__main__":
    main()
