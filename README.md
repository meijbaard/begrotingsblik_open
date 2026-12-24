<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/merk-licht.svg">
    <img src="assets/logo/merk.svg" width="150" alt="Logo van Begrotingsblik">
  </picture>
</p>

<h1 align="center">Begrotingsblik</h1>

<p align="center"><strong>Grip op gemeentelijke financiën.</strong><br>
<a href="https://begrotingsblik.nl">begrotingsblik.nl</a> ·
<a href="https://begrotingsblik.nl/over">het verhaal</a> ·
<a href="CONTRIBUTING.md">meedoen</a></p>

<p align="center">
  <a href="https://begrotingsblik.nl">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/beeld/voorpagina-donker.png">
      <img src=".github/beeld/voorpagina.png" width="820" alt="De voorpagina: een zoekveld voor je gemeente, met daaronder de begroting van Woudenberg als ring">
    </picture>
  </a>
</p>

Woudenberg begroot voor 2026 € 44,9 miljoen aan lasten. Ruim de helft daarvan gaat naar het programma Samenleving.

Dat staat in de begroting, voor iedereen te lezen. Je moet alleen weten waar je moet kijken. En wil je weten hoe een andere
gemeente het doet, dan begin je opnieuw.

Begrotingsblik zet die cijfers naast elkaar, zodat je ze ook zonder financiële achtergrond kunt volgen. Niet om het beter te
weten, maar om het goede gesprek te voeren.

## 🔍 Wat je kunt zien

- 💶 **Waar het geld naartoe gaat**, in totaal en per inwoner.
- 📊 **Hoe andere gemeenten het doen**, naast vergelijkbare gemeenten of een groep die je zelf kiest.
- 🚨 **Waar het telkens afwijkt**: waar de rekening elk jaar boven de begroting uitkomt, en waar steeds geld overblijft.
- 🧮 **De structurele ruimte**: is er elk jaar geld over of een tekort?
- 🧩 **Wat er speelt in tien domeinen**: werk, jeugd, Wmo, gezondheid, opvang, onderwijs, vrije tijd, wonen, buitenruimte en
  landelijk gebied.

Bij de cijfers staat de bron. Zo kun je het nagaan.

<p align="center"><img src=".github/beeld/vergelijken.png" width="820" alt="De vergelijkingspagina van Soest"></p>

## 🏘 Voor welke gemeenten

**Alle 341 gemeenten** staan erin, met de cijfers die ze zelf aan het CBS leveren (Iv3). Daarmee zie je waar het geld naartoe
gaat, waar het afwijkt en hoe dat is naast andere gemeenten. Ook jeugd, Wmo, gezondheid, werk, opvang, wonen, afval,
onderwijs, het landelijk gebied en de buurten zijn er voor elke gemeente. Die cijfers komen van onder meer het CBS, het
RIVM, DUO en het Waterkwaliteitsportaal.

In de eigen stukken van een gemeente staat meer: de verwachting voor de komende jaren, de reserves en de uitleg bij de
verschillen. Die lezen we per gemeente in. Dat is nu gedaan voor deze **elf gemeenten**:

<table>
  <tr>
    <td align="center"><a href="https://amersfoort.begrotingsblik.nl"><img src="assets/wapens/GM0307.png" height="56" alt=""><br>Amersfoort</a></td>
    <td align="center"><a href="https://baarn.begrotingsblik.nl"><img src="assets/wapens/GM0308.png" height="56" alt=""><br>Baarn</a></td>
    <td align="center"><a href="https://bunnik.begrotingsblik.nl"><img src="assets/wapens/GM0312.png" height="56" alt=""><br>Bunnik</a></td>
    <td align="center"><a href="https://bunschoten.begrotingsblik.nl"><img src="assets/wapens/GM0313.png" height="56" alt=""><br>Bunschoten</a></td>
  </tr>
  <tr>
    <td align="center"><a href="https://de-bilt.begrotingsblik.nl"><img src="assets/wapens/GM0310.png" height="56" alt=""><br>De Bilt</a></td>
    <td align="center"><a href="https://eemnes.begrotingsblik.nl"><img src="assets/wapens/GM0317.png" height="56" alt=""><br>Eemnes</a></td>
    <td align="center"><a href="https://kaag-en-braassem.begrotingsblik.nl"><img src="assets/wapens/GM1884.png" height="56" alt=""><br>Kaag en Braassem</a></td>
    <td align="center"><a href="https://leusden.begrotingsblik.nl"><img src="assets/wapens/GM0327.png" height="56" alt=""><br>Leusden</a></td>
  </tr>
  <tr>
    <td align="center"><a href="https://soest.begrotingsblik.nl"><img src="assets/wapens/GM0342.png" height="56" alt=""><br>Soest</a></td>
    <td align="center"><a href="https://woerden.begrotingsblik.nl"><img src="assets/wapens/GM0632.png" height="56" alt=""><br>Woerden</a></td>
    <td align="center"><a href="https://woudenberg.begrotingsblik.nl"><img src="assets/wapens/GM0351.png" height="56" alt=""><br>Woudenberg</a></td>
  </tr>
</table>

Elke gemeente heeft een eigen adres, zoals [soest.begrotingsblik.nl](https://soest.begrotingsblik.nl).

## 🔒 Alleen openbare cijfers

Deze repo is de open versie van Begrotingsblik. Een statische site: geen database, geen accounts, geen cookies en geen AI in de
site. Er staan geen namen van bestuurders, raadsleden of medewerkers in. De code is wel met AI geschreven; hoe dat ging, lees je
in [het verhaal](https://begrotingsblik.nl/over).

We nemen over wat de overheid zelf publiceert. Bij Oekraïense ontheemden voegen we heel kleine groepen samen. Zie je iets wat
over één persoon gaat, [meld het dan](SECURITY.md).

## 🚀 Zelf draaien

Met Docker:

```bash
docker compose up -d --build
```

De site staat dan op <http://localhost:8080>. Kies daar een gemeente, of geef haar mee in het adres:
`/?gemeente=soest`.

Zonder Docker, voor ontwikkeling (Node 22.18 of nieuwer):

```bash
cd app && npm ci && npm run dev
```

Zelf hosten zonder container kan ook. Bouw met `npm run build` in `app/`, zet de
inhoud van `app/dist/` in de webmap en zet `data/`, `assets/` en `vendor/`
ernaast. `deploy/nginx.conf` en `deploy/headers.conf` zijn een werkend voorbeeld.
Zet voor een openbare site een reverse proxy met een certificaat voor de webserver,
of volg [Op een eigen server](deploy/vps/README.md).

## 🧪 Toetsen

```bash
(cd app && npm ci)
bash scripts/test.sh
```

De eerste regel is eenmalig. Dit draait de rekenkernen, de somcontroles over de cijfers en de toets dat de
site nergens een server-kant of een vreemde host aanroept. Alleen het kaartbeeld
komt van buiten, van PDOK.

De ophaalscripts hebben eigen zelftests, zonder netwerk: `bash scripts/zelftest.sh`
(Python 3.12 of nieuwer, geen extra pakketten).

## 🧱 Hoe het in elkaar zit

| Map | Wat |
|---|---|
| `app/` | De site: Vue 3, Vite en TypeScript. Het rekenwerk staat in `app/src/lib/`. |
| `data/gemeenten/<slug>/` | De cijfers per gemeente uit begrotingen, jaarstukken en rapportages. |
| `data/iv3`, `sociaal`, `jeugd`, `opvang`, `stikstof`, … | Open data per onderwerp, met een `bronnen.json` als er meer bronnen zijn. |
| `data/buurten/` | De cijfers en grenzen van alle buurten in Nederland, een bestand per gemeente. |
| `data/landelijk/` | De lijst van alle gemeenten, hun netto lasten per taakveld en de herkomst van de wapens. In `provincie/` staat de open data van alle gemeenten, per provincie. |
| `scripts/*.py` | Halen de open data op bij de bron en schrijven die naar `data/`. |
| `scripts/fixtures/` | Kleine voorbeeldbestanden waarmee de zelftests van die scripts werken. Een deel is verzonnen; het zijn geen cijfers om te gebruiken. |
| `scripts/genereer_*.mjs` | Berekenen de afgeleide cijfers uit de brongegevens. |
| `scripts/valideer_*.mjs` | De somcontroles en de controle op bronvermelding. |
| `deploy/` | Het Dockerfile en de nginx-instellingen; in `deploy/vps/` die voor een eigen server met https. |
| `vendor/leaflet/` | De kaartbibliotheek, versie 1.9.4. |

### Hoe de vergelijking werkt

De site vergelijkt standaard met de 15 gemeenten die qua inwonertal het dichtst
bij liggen en net zo stedelijk zijn. Zijn dat er te weinig, dan wordt de groep
ruimer en staat dat erbij. Je kunt ook kiezen voor je regio, je provincie, heel
Nederland of hooguit vijf gemeenten naar keuze. Je keuze staat in het
adres, zodat je haar kunt delen. Je ziet het verschil met de middenwaarde
en hoeveel gemeenten in de groep lager zitten. De regels staan in
`app/src/lib/vergelijkgroep.ts` en `app/src/lib/buren.ts`.

## 📌 Goed om te weten over de cijfers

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

## 📚 Bronnen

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

## 🤝 Meedoen

Klopt een bedrag niet, of mis je iets? Meld het in een [issue](https://github.com/meijbaard/begrotingsblik_open/issues) of doe
zelf een voorstel. In [CONTRIBUTING.md](CONTRIBUTING.md) staat hoe dat gaat. Je hoeft er niet voor te kunnen programmeren: een
link naar het juiste stuk en het paginanummer helpen al.

Een kwetsbaarheid gevonden? Meld die niet in een openbaar issue, maar volgens [SECURITY.md](SECURITY.md).

## 📜 Licentie

- **Code**: [EUPL-1.2](LICENSE) ([Nederlandse tekst](LICENSE.nl.txt)).
- **Gegevens** in `data/`: hiervoor gelden de voorwaarden van de bron, vaak
  CC BY 4.0. Houd de bronvermelding in stand als je ze hergebruikt. De EUPL geeft
  je geen rechten op gegevens van anderen.
- **Gemeentewapens** in `assets/wapens/`: van Wikimedia Commons, bij de laatste verversing
  allemaal rechtenvrij (publiek domein). De herkomst per wapen staat in
  [`data/landelijk/wapens.json`](data/landelijk/wapens.json) en op de site.
- **Leaflet** in `vendor/leaflet/`: [BSD-2-Clause](vendor/leaflet/LICENSE).
- **Naam en logo**: de naam Begrotingsblik en de bestanden in `assets/logo/`
  vallen niet onder de EUPL. Je mag de code gebruiken en aanpassen, maar breng
  een eigen versie uit onder een eigen naam en met een eigen logo. Naar
  Begrotingsblik verwijzen als herkomst mag altijd.
