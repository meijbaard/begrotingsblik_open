# De stijl

Voor wie iets aan het uiterlijk wil veranderen. De waarden staan in
`app/src/assets/base.css`, met de reden erbij; bij verschil geldt dat bestand.

**De regel waar alles uit volgt: het scherm is grijs, zodat de cijfers kleur mogen
hebben.**

## Kleur

- Menu, knoppen en kaarten zijn grijs. Of iets gekozen is, zie je aan lichter of
  donkerder grijs, met een rand erbij.
- Kleur is er voor cijfers: `--green`, `--red` en `--orange` voor een oordeel,
  `--serie-1` tot en met `--serie-8` voor grafieken, `--krw-*` voor waterkwaliteit.
- Kleur is nooit de enige aanwijzing. Er staat altijd een woord, streep of vorm bij.
- Goud (`--goud`) hoort bij het beeldmerk en staat alleen op de voorpagina, in vlakken
  en iconen. Als tekstkleur is het te licht.
- Een nieuwe kleur komt als token in `base.css`, voor licht én donker.

## Leesbaarheid

- Tekst haalt een contrast van minstens 4,5:1.
- Maak tekst nooit doorzichtig om te laten zien dat iets leeg of minder belangrijk is.
  Gebruik `--text-muted`, een stippelrand of cursief, en zeg het erbij.
- `--text-muted` mag niet op `--hover` of `--kies` staan.

## Letters

De site gebruikt de letter van je eigen apparaat. Er zijn zeven maten:

| Token | Maat | Voor |
|---|---|---|
| `--letter-klein` | 12px | labels, bijschriften, bronnen |
| `--letter-gewoon` | 13px | tabellen, knoppen, uitleg |
| `--letter-basis` | 14px | lopende tekst |
| `--letter-groot` | 16px | kernzinnen, velden op een telefoon |
| `--letter-kop` | 20px | paginakoppen |
| `--letter-cijfer` | 24px | kerncijfers |
| `--letter-titel` | 32px | grote titel |

Kleiner dan 12px komt niet voor. Leestekst is hooguit 72 tekens breed (`--maat`).
Tabellen, kaarten en grafieken gebruiken de volle breedte.

## Telefoon

- Knoppen en velden zijn 44px hoog, in lijsten en tabellen minstens 32px.
- Velden hebben een letter van 16px. Bij een kleinere letter zoomt een iPhone in.
- Alleen een tabel of een rij tabbladen mag opzij schuiven, in een eigen kader. Zet
  een tabel daarom altijd in `<div class="tabel-wrap">`.
- Een raster met een minimale breedte krijgt `minmax(min(320px, 100%), 1fr)`.

## Vorm en beweging

- Vier hoeken: `--hoek-xs`, `--hoek-sm`, `--hoek` en `--hoek-lg`.
- Vlakken zijn plat. Alleen wat boven de pagina zweeft, zoals het zoekvenster, heeft
  een schaduw.
- Beweging is kort en staat uit voor wie dat op zijn apparaat heeft ingesteld.
- Iconen komen uit Lucide. Geen emoji.

## Delen en downloaden

- `assets/deelbeeld.png` (1200 bij 630) is het beeld bij een gedeelde link. De naam van
  de gemeente zet de webserver erbij, zie `deploy/deelnamen.mjs`.
- Onderaan elke pagina met tabellen staat "Tabellen downloaden (csv)". Dat werkt
  vanzelf als een tabel een kop erboven heeft en bedragen in een cel met `class="num"`.

## Wat dit bewaakt

`scripts/typografie.test.mjs` (letters), `scripts/kleuren.test.mjs` (contrast en
tabelkaders) en `scripts/deelnamen.test.mjs` (gedeelde links) draaien mee met
`bash scripts/test.sh`.
