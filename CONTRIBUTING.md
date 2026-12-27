# Bijdragen

Fouten in de cijfers, verbeteringen aan de site en ideeën zijn welkom. Een
kwetsbaarheid meld je niet hier, maar volgens [SECURITY.md](SECURITY.md).

## Een cijfer verbeteren

Een cijfer wijzigt alleen via een pull request, met de bron en de reden erbij.
Zo kan iedereen nagaan waarom een bedrag veranderde.

1. Pas het bedrag aan in `data/gemeenten/<slug>/`, meestal in
   `rapportages.json` of `financien.json`.
2. Zet de wijziging in `data/gemeenten/<slug>/wijzigingen.json`. Bestaat dat
   bestand nog niet, maak het dan aan:

   ```json
   {
    "schema": "wijzigingen/1",
    "wijzigingen": [
     {
      "datum": "2027-01-15",
      "jaar": 2025,
      "soort": "jaarrekening",
      "programma": "p3",
      "veld": "lasten",
      "oud": 12345,
      "nieuw": 12354,
      "reden": "Twee cijfers waren verwisseld bij het overnemen.",
      "bron": "Jaarstukken 2025, p. 48, https://…"
     }
    ]
   }
   ```

3. Draai de toetsen: `bash scripts/test.sh` (eenmalig vooraf: `npm ci` in `app/`). Een somcontrole die faalt, betekent
   dat de cijfers niet meer optellen. Zoek dan eerst de oorzaak. Een nieuwe
   uitzondering in `scripts/lib/valideer.mjs` kan alleen als het verschil in het
   bronstuk zelf zit, met die uitleg erbij.
4. Noem in de pull request het document, de pagina en de link.

Zet geen naam van een persoon in de reden, de bron of de cijfers.

### Afgeleide cijfers

Sommige onderdelen worden berekend en pas je dus nooit met de hand aan. Wijzig
de brongegevens en draai daarna het script:

| Onderdeel | Script |
|---|---|
| Werk en inkomen uit Iv3 (`WERK_IV3`) | `node scripts/genereer_werk_iv3.mjs --patch` |
| Cluster Participatie (`GF_DATA`) | `node scripts/genereer_werk_gf.mjs --patch` |
| Rijksbudget bijstand (`SPUK_DATA`, regel G2) | `node scripts/genereer_buig.mjs --patch` |
| Structureel saldo (`STRUCTUREEL`) | `node scripts/genereer_structureel.mjs --patch` |
| Vergelijking tussen gemeenten | `node scripts/genereer_benchmark.mjs` |

Draai de laatste ook na elke wijziging in de cijfers van een gemeente. De toetsen
falen als een van deze onderdelen achterloopt.

### Open data verversen

De bestanden met open data maak je opnieuw met een script. Ze vragen Python 3.12
of nieuwer en geen extra pakketten; alleen de scripts die een PDF lezen, hebben
`pdftotext` nodig (pakket `poppler-utils`). Boven in elk script staat wat het doet,
welke bron het leest en welke opties er zijn.

| Script in `scripts/` | Schrijft |
|---|---|
| `fetch_iv3_gemeenten.py` | `data/iv3/`: lasten en baten per taakveld (CBS) |
| `fetch_iv3_gemeenten.py --alles`, dan `maak_landelijk.py` | Hetzelfde voor heel Nederland, en `data/landelijk/`. De eerste keer duurt dit enkele uren; daarna leest het uit de cache |
| `fetch_wapens.py` | `assets/wapens/` en `data/landelijk/wapens.json` (Wikimedia Commons; vraagt een contactadres in `WAPENS_CONTACT`) |
| `fetch_iv3_data.py` | `data/benchmark_iv3.js`: gemiddelden per grootteklasse (CBS) |
| `fetch_gf_clusters.py`, `fetch_au_reeks.py`, `fetch_iu_participatie.py` | `data/gf/`: verdeling van het gemeentefonds (BZK) |
| `fetch_buig_budgetten.py --jaar 2025` | `data/buig/`: rijksbudget bijstand (SZW) |
| `fetch_sociaal.py`, `fetch_domeinen.py` | `data/sociaal/` en de schoolbestanden per gemeente (CBS, RIVM/GGD, DUO) |
| `fetch_jeugd_cbs.py`, `fetch_jeugd_signalen.py` | `data/jeugd/` (CBS, DUO) |
| `fetch_buurten.py` | `data/buurten/`: de buurtcijfers van alle gemeenten (CBS, RIVM, PDOK); duurt anderhalve minuut |
| `fetch_per_provincie.py` | `data/landelijk/provincie/` en `data/landelijk/basisscholen/`: dezelfde cijfers over jeugd, Wmo, gezondheid, wonen, onderwijs, afval en werk voor alle gemeenten |
| `fetch_buitengebied.py` | `data/landelijk/provincie/PVxx/stikstof/`: landbouw, water, stikstof en ontwikkelruimte voor alle gemeenten; haalt zo'n 2,5 GB op |
| `fetch_uwv_arbeidsmarkt.py` | `data/uwv_arbeidsmarkt.js` (CBS) |
| `fetch_opvang_spreiding.py`, `lees_verdeelbesluit.py`, `fetch_opvang_huisvesting.py`, `fetch_opvang_oekraine.py` | `data/opvang/` (JenV, BZK, CBS) |
| `fetch_stikstof_aerius.py`, dan `fetch_stikstof_zichtjaren.py`, `fetch_stikstof_herkomst.py` en `koppel_n2000_gemeenten.py` | `data/stikstof/depositie.json` en `gebieden.geojson` (AERIUS, RIVM) |
| `fetch_stikstof_ruimte.py`, `fetch_stikstof_landbouw.py`, `fetch_stikstof_excretie.py` | `data/stikstof/`: ontwikkelruimte, landbouwtelling, mestproductie |
| `fetch_landbouw_percelen.py`, `fetch_uplg_kaarten.py`, `fetch_natuurdoelen.py`, daarna `analyseer_kansgebieden.py` | De kaartlagen per gemeente (PDOK en de provincies) |
| `haal_krw.py`, `importeer_krw.py`, `importeer_krw_geometrie.py`, `krw_aanvullen.py` | `data/stikstof/waterbodem.json` en `waterlichamen.geojson` (Waterkwaliteitsportaal) |

Zo ga je te werk:

1. Draai het script en bekijk met `git diff` wat er verandert. Meestal is dat
   alleen de datum en een enkel bijgesteld cijfer.
2. Raakt het een afgeleid cijfer, draai dan ook het script uit de tabel hierboven.
3. Draai `bash scripts/test.sh`.
4. Heb je het script zelf gewijzigd, draai dan ook `bash scripts/zelftest.sh`.

Gebruik `--offline` nooit om `data/` te vullen: dan komen er voorbeeldcijfers in
te staan, en die zijn soms verzonnen. `--toon` laat bij de meeste scripts alleen
zien wat er zou veranderen, maar de scripts voor opvang en jeugd schrijven dan ook.

De scripts laten bewust een paar dingen weg: cijfers van buurten met minder dan
200 inwoners, en kansgebieden die zo klein zijn dat ze over één of twee bedrijven
kunnen gaan. Houd dat zo.

## Wat er niet in hoort

Alles in deze repo is openbaar en blijft in de geschiedenis staan. Neem daarom
alleen gegevens op die:

- uit een openbaar stuk of een open dataset komen, met een bron die een ander
  kan openen;
- hergebruikt mogen worden volgens de voorwaarden van die bron;
- niet over herkenbare personen gaan, ook niet indirect door kleine aantallen.

Bij twijfel: niet opnemen, en het eerst vragen in een issue.

## Code

- De site blijft statisch: geen aanroep naar een server-kant en geen scripts,
  lettertypen of tellers van een andere host. `scripts/openbaar.test.mjs` bewaakt dat.
- Rekenwerk staat in `app/src/lib/`, met een toets ernaast. Een pagina toont
  alleen uitkomsten.
- Kleur, letters en knoppen volgen [docs/stijl.md](docs/stijl.md).
- Bij elk cijfer op het scherm staat de bron en het jaar.
- Schrijf teksten in gewoon Nederlands, en zeg het erbij als iets een schatting
  of een afgeleide is.
- Pakketten en images krijgen een vaste versie, nooit `latest`.

Met een bijdrage aan de code ga je akkoord met publicatie onder de
[EUPL-1.2](LICENSE).
