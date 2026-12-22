# Begrotingsblik (open)

Gemeentefinanciën in één blik: waar het geld van een gemeente vandaan komt, waar
het naartoe gaat en hoe de gemeente ervoor staat, naast andere gemeenten en naast
open data over onder meer jeugd, Wmo, afval, opvang en stikstof.

Deze repo bevat de **openbare variant**: een statische site met alleen openbare
cijfers. Er is geen server-kant, geen database, geen login en geen AI. Een
webserver die bestanden uitlevert is genoeg. Er staan geen namen van bestuurders,
raadsleden of medewerkers in.

Er zijn twee niveaus:

- **Alle gemeenten van Nederland**: waar het geld naartoe gaat, waar de rekening
  boven de begroting uitkomt en hoe dat is naast vergelijkbare gemeenten. Dit
  rust op de cijfers die elke gemeente aan het CBS levert (Iv3).
- **Elf gemeenten met alle pagina's**, omdat ook hun begrotingen en jaarstukken
  zijn verwerkt: Amersfoort, Baarn, Bunnik, Bunschoten, De Bilt, Eemnes, Kaag en
  Braassem, Leusden, Soest, Woerden en Woudenberg.

Kies een gemeente op de site, of geef haar mee in het adres: `/?gemeente=soest`.
Op een eigen domein kan elke gemeente ook een eigen adres krijgen, zoals
`soest.begrotingsblik.nl`; zie [Op een eigen server](deploy/vps/README.md).

### Vergelijken

De site vergelijkt standaard met de 15 gemeenten die qua inwonertal het dichtst
bij liggen en net zo stedelijk zijn. Zijn dat er te weinig, dan wordt de groep
ruimer en staat dat erbij. Je kunt ook kiezen voor je regio, je provincie, heel
Nederland of hooguit vijf gemeenten naar keuze. De keuze geldt voor de hele site en
staat in het adres. Er is geen ranglijst: je ziet het verschil met de middenwaarde
en hoeveel gemeenten in de groep lager zitten. De regels staan in
`app/src/lib/vergelijkgroep.ts` en `app/src/lib/buren.ts`.

## Draaien

Met Docker:

```bash
docker compose up -d --build
```

De site staat dan op <http://localhost:8080>.

Zonder Docker, voor ontwikkeling (Node 22.18 of nieuwer):

```bash
cd app && npm ci && npm run dev
```

Zelf hosten zonder container kan ook. Bouw met `npm run build` in `app/`, zet de
inhoud van `app/dist/` in de webmap en zet `data/`, `assets/` en `vendor/`
ernaast. `deploy/nginx.conf` en `deploy/headers.conf` zijn een werkend voorbeeld.
Zet voor een openbare site een reverse proxy met een certificaat voor de webserver,
of volg [Op een eigen server](deploy/vps/README.md).

## Toetsen

```bash
(cd app && npm ci)
bash scripts/test.sh
```

De eerste regel is eenmalig. Dit draait de rekenkernen, de somcontroles over de cijfers en de toets dat de
site nergens een server-kant of een vreemde host aanroept. Alleen het kaartbeeld
komt van buiten, van PDOK.

De ophaalscripts hebben eigen zelftests, zonder netwerk: `bash scripts/zelftest.sh`
(Python 3.12 of nieuwer, geen extra pakketten).

## Hoe het in elkaar zit

| Map | Wat |
|---|---|
| `app/` | De site: Vue 3, Vite en TypeScript. Het rekenwerk staat in `app/src/lib/`. |
| `data/gemeenten/<slug>/` | De cijfers per gemeente uit begrotingen, jaarstukken en rapportages. |
| `data/iv3`, `sociaal`, `jeugd`, `opvang`, `stikstof`, … | Open data per onderwerp, met een `bronnen.json` als er meer bronnen zijn. |
| `data/landelijk/` | De lijst van alle gemeenten, hun netto lasten per taakveld en de herkomst van de wapens. |
| `scripts/*.py` | Halen de open data op bij de bron en schrijven die naar `data/`. |
| `scripts/fixtures/` | Kleine voorbeeldbestanden waarmee de zelftests van die scripts werken. Een deel is verzonnen; het zijn geen cijfers om te gebruiken. |
| `scripts/genereer_*.mjs` | Berekenen de afgeleide cijfers uit de brongegevens. |
| `scripts/valideer_*.mjs` | De somcontroles en de controle op bronvermelding. |
| `deploy/` | Het Dockerfile en de nginx-instellingen; in `deploy/vps/` die voor een eigen server met https. |
| `vendor/leaflet/` | De kaartbibliotheek, versie 1.9.4. |

## De cijfers

De cijfers per gemeente zijn overgenomen uit openbare stukken: de begroting, de
jaarstukken en de tussentijdse rapportages. Elk bestand noemt zijn bron. Zie je
een fout, meld die dan of stel een verbetering voor: [CONTRIBUTING.md](CONTRIBUTING.md).

Wat je moet weten voordat je ze gebruikt:

- Dit is **geen officiële publicatie** van een gemeente. Bij verschil geldt het
  vastgestelde stuk van de gemeente.
- De cijfers zijn een momentopname. Op 22 december 2026 zijn de begrotings-,
  jaarrekening-, reserve- en rapportagecijfers van alle elf gemeenten
  vergeleken met de database waaruit ze komen: de bedragen zijn gelijk. Bewust
  weggelaten zijn enkele bedragen waarbij personen herkenbaar konden zijn, en
  eigen berekeningen bovenop de jaarstukken. De vergelijking bewijst dat het
  overzetten goed ging, niet dat elk bedrag foutloos uit het bronstuk is
  overgenomen.
- Niet elke gemeente heeft evenveel gegevens. Wat ontbreekt, blijft leeg of
  krijgt een melding; er wordt niets geschat zonder dat het erbij staat.
- Toelichtingen zijn ingekort waar één persoon herkenbaar zou zijn, zoals bij
  kleine aantallen in de zorg of een functie die maar één iemand heeft. De
  bedragen in de rapportages zijn daarbij niet veranderd.
- Vier somverschillen zijn bekend. Ze staan met hun verklaring in
  `scripts/lib/valideer.mjs`.
- Open data verandert ook met terugwerkende kracht: het CBS stelt cijfers bij. Hoe
  je de bestanden ververst, staat in
  [CONTRIBUTING.md](CONTRIBUTING.md#open-data-verversen).

### Bronnen

Onder meer CBS (StatLine en de Iv3-leveringen), PDOK en het Kadaster, RIVM en
AERIUS, de GGD'en, DUO, UWV, COA, de ministeries van BZK en SZW, Findo, BIJ12 en
de provincies Utrecht en Zuid-Holland. De volledige lijst, met de voorwaarden per
bron, staat in:

- [`data/iv3/bronnen.json`](data/iv3/bronnen.json)
- [`data/jeugd/bronnen.json`](data/jeugd/bronnen.json)
- [`data/opvang/bronnen.json`](data/opvang/bronnen.json)
- [`data/sociaal/bronnen.json`](data/sociaal/bronnen.json)
- [`data/stikstof/bronnen.json`](data/stikstof/bronnen.json)

De overige bestanden noemen hun bron in het bestand zelf. Op de site staat de
bron bij de cijfers.

## Licentie

- **Code**: [EUPL-1.2](LICENSE) ([Nederlandse tekst](LICENSE.nl.txt)).
- **Gegevens** in `data/`: hiervoor gelden de voorwaarden van de bron, vaak
  CC BY 4.0. Houd de bronvermelding in stand als je ze hergebruikt. De EUPL geeft
  je geen rechten op gegevens van anderen.
- **Gemeentewapens** in `assets/wapens/` (als ze zijn opgehaald): van Wikimedia Commons, elk met een eigen
  licentie. Die staat, met de maker waar dat nodig is, in
  [`data/landelijk/wapens.json`](data/landelijk/wapens.json) en op de site.
- **Leaflet** in `vendor/leaflet/`: [BSD-2-Clause](vendor/leaflet/LICENSE).
- **Naam en logo**: de naam Begrotingsblik en de bestanden in `assets/logo/`
  vallen niet onder de EUPL. Je mag de code gebruiken en aanpassen, maar breng
  een eigen versie uit onder een eigen naam en met een eigen logo. Naar
  Begrotingsblik verwijzen als herkomst mag altijd.

## Beveiliging

Een kwetsbaarheid gevonden? Meld die niet in een openbaar issue, maar volgens
[SECURITY.md](SECURITY.md).
