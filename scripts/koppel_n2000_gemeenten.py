#!/usr/bin/env python3
"""
Koppeling: welk Natura 2000-gebied raakt welke gemeente?
           data/stikstof/gebieden.geojson × PDOK-gemeentegrenzen
           → het veld 'gemeenten' in data/stikstof/depositie.json

    python3 scripts/koppel_n2000_gemeenten.py --zelftest
    python3 scripts/koppel_n2000_gemeenten.py
    python3 scripts/koppel_n2000_gemeenten.py --toon    # alleen tonen, niet schrijven

WAAROM DIT ER IS
    depositie.json draagt bij elk gebied een veld 'gemeenten', en dat stond bij
    alle negen op een lege lijst. Daardoor is `geenEigenGebied` in
    app/src/pages/Stikstof.vue altijd waar en doet de knop "alleen mijn
    gebieden" voor niemand iets. Het veld is nooit gevuld omdat de AERIUS-bron
    geen gemeenten kent — precies hetzelfde gat als bij de waterlichamen, en
    dat is met dezelfde methode gedicht (zie importeer_krw_geometrie.py).

WAT "RAAKT" HIER BETEKENT
    Een gemeente hoort bij een gebied als hun vlakken elkaar raken: overlap of
    aangrenzend. Niet: "ligt binnen zoveel kilometer". Die verleiding is er
    wel, want voor het stikstofgesprek is nabijheid relevanter dan de
    administratieve grens — maar elke straal die je kiest is een eigen norm,
    en dit dashboard hoort geen normen te verzinnen. Wie de 25 km-rekenafstand
    uit de vergunningverlening wil gebruiken, moet die als zodanig benoemen en
    apart tonen; dat is een ander cijfer dan "hier ligt natuur".

    Gevolg, en dat is de normale toestand: veel gemeenten krijgen geen enkel
    gebied. Natura 2000 ligt nu eenmaal niet overal. De pagina vangt dat al af
    met een eigen tekst in plaats van een leeg scherm.

DE KOPPELING IS BENADEREND, EN DAT STAAT ERBIJ
    Vlakken worden vóór het snijden vereenvoudigd tot ongeveer 20 meter, want
    anders loopt de vergelijking in de tientallen miljoenen bewerkingen. Een
    gemeente die een gebied over een strook van enkele meters raakt, kan
    daardoor wegvallen. Voor de vraag "hoort dit gebied bij mijn gemeente" is
    dat ruim genoeg; voor een kadastrale uitspraak niet, en zo is het ook niet
    bedoeld.

Alleen de standaardbibliotheek. De geometrie komt uit importeer_krw_geometrie:
dezelfde drie proeven, dezelfde vereenvoudiging, dezelfde PDOK-laag — dat
tweemaal onderhouden is vragen om twee verschillende antwoorden op dezelfde
vraag.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from importeer_krw_geometrie import (  # noqa: E402
    PATROON_GEMEENTE, gemeentevlakken, normaliseer, omhullende, pdok_lagen,
    raakt, vereenvoudig_geometrie,
)

WORTEL = Path(__file__).parent.parent
GEBIEDEN = WORTEL / "data" / "stikstof" / "gebieden.geojson"
DEPOSITIE = WORTEL / "data" / "stikstof" / "depositie.json"
GEMEENTEN = WORTEL / "data" / "gemeenten"

# Zelfde tolerantie als de waterkoppeling: ongeveer 20 meter.
TOLERANTIE = 0.0002


def zelftest() -> int:
    """Toetst de koppelregel op vierkanten waarvan het antwoord vaststaat."""
    fouten = []

    def vlak(x1, y1, x2, y2):
        return {"type": "Polygon", "coordinates": [[
            [x1, y1], [x2, y1], [x2, y2], [x1, y2], [x1, y1]]]}

    a = vlak(0, 0, 2, 2)
    if not raakt(a, vlak(1, 1, 3, 3)):
        fouten.append("overlappende vlakken raken elkaar niet")
    if not raakt(a, vlak(0.5, 0.5, 1.5, 1.5)):
        fouten.append("een vlak binnen een ander raakt niet")
    if not raakt(vlak(0.5, 0.5, 1.5, 1.5), a):
        fouten.append("omgekeerd omvatten wordt niet gezien")
    if raakt(a, vlak(5, 5, 6, 6)):
        fouten.append("losse vlakken raken elkaar wel")

    # De kern van dit script: een gebied zonder enkele gemeente is een geldige
    # uitkomst en mag geen fout worden. Andersom is een gemeente die álle
    # gebieden raakt een teken dat de omhullende is verwisseld.
    if koppel({"x": vlak(9, 9, 10, 10)}, {"g": vlak(0, 0, 1, 1)}) != {"g": []}:
        fouten.append("een gebied zonder gemeente levert geen lege lijst")
    twee = koppel({"a": vlak(0, 0, 2, 2), "b": vlak(1, 1, 3, 3)}, {"g": vlak(0, 0, 5, 5)})
    if twee != {"g": ["a", "b"]}:
        fouten.append(f"twee rakende gemeenten leveren {twee}")

    for f in fouten:
        print("  FOUT:", f)
    print("Zelftest N2000-koppeling:", "geslaagd" if not fouten else f"{len(fouten)} fout(en)")
    return 1 if fouten else 0


def koppel(gemeentevormen: dict[str, dict], gebiedsvormen: dict[str, dict]) -> dict[str, list[str]]:
    """Gebied-id → de slugs van de gemeenten die het raakt, alfabetisch.

    Pure functie op geometrieën, zie --zelftest. De omhullenden worden één
    keer per vorm berekend; dat scheelt in een lus over honderden paren een
    veelvoud aan werk.
    """
    dozen_g = {s: omhullende(v["coordinates"]) for s, v in gemeentevormen.items()}
    uit: dict[str, list[str]] = {}
    for gid, vorm in gebiedsvormen.items():
        doos = omhullende(vorm["coordinates"])
        uit[gid] = sorted(
            slug for slug, gv in gemeentevormen.items()
            if raakt(vorm, gv, doos, dozen_g[slug])
        )
    return uit


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zelftest", action="store_true", help="toets de koppelregel en stop")
    ap.add_argument("--toon", action="store_true", help="toon de uitkomst zonder te schrijven")
    args = ap.parse_args()

    if args.zelftest:
        return zelftest()

    if not GEBIEDEN.exists():
        raise SystemExit(
            f"{GEBIEDEN} ontbreekt — die maakt scripts/fetch_stikstof_aerius.py. "
            "Zonder de gebiedsvlakken is er niets te snijden.")
    if not DEPOSITIE.exists():
        raise SystemExit(f"{DEPOSITIE} ontbreekt; draai eerst scripts/fetch_stikstof_aerius.py.")

    vlakken_gebied = {}
    for f in json.loads(GEBIEDEN.read_text(encoding="utf-8"))["features"]:
        gid = f["properties"].get("id")
        if gid and f.get("geometry"):
            vlakken_gebied[gid] = normaliseer(f["geometry"])
    if not vlakken_gebied:
        raise SystemExit(f"Geen gebiedsvlakken met een id in {GEBIEDEN}.")
    print(f"{len(vlakken_gebied)} gebiedsvlakken gelezen")

    # De gemeenten uit het register (index.json), plus mappen die er (nog) niet
    # in staan: een nieuwe gemeente staat eerst in het register en krijgt
    # haar map pas later.
    slugs = {p.name for p in GEMEENTEN.iterdir() if p.is_dir()} if GEMEENTEN.exists() else set()
    try:
        slugs |= {g["slug"] for g in json.loads((GEMEENTEN / "index.json").read_text(encoding="utf-8"))
                  .get("gemeenten", []) if g.get("slug")}
    except (OSError, ValueError):
        pass
    if not slugs:
        raise SystemExit("Geen gemeenten in data/gemeenten/.")

    namen = pdok_lagen()
    laag = next((n for n in namen if any(p in n.lower() for p in PATROON_GEMEENTE)), None)
    if not laag:
        raise SystemExit(
            "Geen gemeentelaag gevonden bij PDOK. Beschikbaar:\n  " + "\n  ".join(namen))
    print(f"Gemeentegrenzen uit {laag} — ophalen…")
    doos = omhullende([v["coordinates"] for v in vlakken_gebied.values()])
    vlakken_gem = {s: normaliseer(g) for s, g in gemeentevlakken(laag, slugs, doos).items()}
    ontbreekt = slugs - set(vlakken_gem)
    if ontbreekt:
        # Een gemeente buiten de omhullende van de gebieden is normaal; een
        # gemeente die er wél in ligt en toch ontbreekt, is een naamprobleem.
        print(f"  Geen grens opgehaald voor: {', '.join(sorted(ontbreekt))} "
              "(buiten het gebiedsvenster, of de naam wijkt af bij PDOK)")
    if not vlakken_gem:
        raise SystemExit("Geen enkele gemeentegrens herkend; de koppeling zou alles leegmaken.")

    grof_gem = {s: vereenvoudig_geometrie(v, TOLERANTIE) for s, v in vlakken_gem.items()}
    grof_geb = {g: vereenvoudig_geometrie(v, TOLERANTIE) for g, v in vlakken_gebied.items()}
    print(f"Snijden: {len(grof_geb)} gebieden × {len(grof_gem)} gemeenten (~20 m)…")
    per_gebied = koppel(grof_gem, grof_geb)

    d = json.loads(DEPOSITIE.read_text(encoding="utf-8"))
    print()
    gewijzigd = 0
    for g in d.get("gebieden", []):
        nieuw = per_gebied.get(g["id"])
        if nieuw is None:
            print(f"  {g['naam']:26} geen vlak in gebieden.geojson — ongemoeid gelaten")
            continue
        oud = g.get("gemeenten") or []
        if oud != nieuw:
            gewijzigd += 1
        g["gemeenten"] = nieuw
        print(f"  {g['naam']:26} {', '.join(nieuw) if nieuw else '— geen enkele gemeente'}")

    zonder = [g["naam"] for g in d.get("gebieden", []) if not g.get("gemeenten")]
    gemeenten_met = sorted({s for v in per_gebied.values() for s in v})
    print(f"\n{len(gemeenten_met)} van de {len(slugs)} gemeenten raakt minstens één gebied: "
          + (", ".join(gemeenten_met) or "geen"))
    if zonder:
        print(f"{len(zonder)} gebied(en) zonder gemeente: {', '.join(zonder)}")

    if args.toon:
        print("\n--toon: niets weggeschreven.")
        return 0

    DEPOSITIE.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nGeschreven: {DEPOSITIE} ({gewijzigd} gebied(en) gewijzigd)")
    print("Draai hierna: node scripts/valideer_stikstof.mjs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
