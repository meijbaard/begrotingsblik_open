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
- Bij elk cijfer op het scherm staat de bron en het jaar.
- Schrijf teksten in gewoon Nederlands, en zeg het erbij als iets een schatting
  of een afgeleide is.
- Pakketten en images krijgen een vaste versie, nooit `latest`.

Met een bijdrage aan de code ga je akkoord met publicatie onder de
[EUPL-1.2](LICENSE).
