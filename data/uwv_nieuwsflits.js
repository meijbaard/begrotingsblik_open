// UWV Regionale Nieuwsflits Arbeidsmarkt, per arbeidsmarktregio (aliassen
// als in uwv_arbeidsmarkt.js). Cijfers met de hand gecontroleerd uit de
// bijlage-I-tabellen; de flitsen staan op een vaste URL per regio:
//   https://cdn-extern.uwv.nl/assets/nieuwsflits/regionale-nieuwsflits-arbeidsmarkt-<regio>.pdf
// Verversen: PDF ophalen, tabellen naast dit bestand leggen (somcontrole:
// gemeentestanden = regiototaal), maand bijwerken. Bron: UWV, vrij te
// gebruiken met bronvermelding.
window.UWV_FLITS = {
 "amersfoort-regio": {
  "metadata": {
   "bron": "UWV Regionale Nieuwsflits Arbeidsmarkt, regio Amersfoort",
   "maand": "2026-10",
   "maand_label": "oktober 2026",
   "publicatie": "Nieuwsflits arbeidsmarkt Amersfoort, oktober 2026",
   "toelichting": "WW-cijfers betreffen uitkeringen (niet personen); het WW-percentage is t.o.v. de beroepsbevolking en is niet het CBS-werkloosheidspercentage. Sinds januari 2026 zijn de UWV-cijfers opnieuw vastgesteld; deze editie geeft daarom geen vergelijking met een jaar eerder."
  },
  "regio": {
   "naam": "Arbeidsmarktregio Amersfoort",
   "stand": 3764,
   "vorige_maand": 3743,
   "maandmutatie_pct": 0.6,
   "ww_pct": 1.8
  },
  "nederland": {
   "stand": 199032,
   "vorige_maand": 197108,
   "maandmutatie_pct": 1,
   "ww_pct": 1.9
  },
  "gemeenten": {
   "amersfoort": {
    "naam": "Amersfoort",
    "stand": 1955,
    "vorige_maand": 1950,
    "maandmutatie_pct": 0.3,
    "ww_pct": 2
   },
   "baarn": {
    "naam": "Baarn",
    "stand": 313,
    "vorige_maand": 316,
    "maandmutatie_pct": -0.9,
    "ww_pct": 2.4
   },
   "bunschoten": {
    "naam": "Bunschoten",
    "stand": 157,
    "vorige_maand": 164,
    "maandmutatie_pct": -4.3,
    "ww_pct": 1.2
   },
   "leusden": {
    "naam": "Leusden",
    "stand": 332,
    "vorige_maand": 337,
    "maandmutatie_pct": -1.5,
    "ww_pct": 1.9
   },
   "nijkerk": {
    "naam": "Nijkerk",
    "stand": 390,
    "vorige_maand": 368,
    "maandmutatie_pct": 6,
    "ww_pct": 1.5
   },
   "soest": {
    "naam": "Soest",
    "stand": 502,
    "vorige_maand": 500,
    "maandmutatie_pct": 0.4,
    "ww_pct": 1.9
   },
   "woudenberg": {
    "naam": "Woudenberg",
    "stand": 115,
    "vorige_maand": 108,
    "maandmutatie_pct": 6.5,
    "ww_pct": 1.4
   }
  },
  "sectoren": [
   {
    "naam": "Landbouw, groenvoorziening, visserij",
    "stand": 14,
    "vorige_maand": 12,
    "maandmutatie_pct": 16.7
   },
   {
    "naam": "Chemische industrie",
    "stand": 32,
    "vorige_maand": 27,
    "maandmutatie_pct": 18.5
   },
   {
    "naam": "Metaalindustrie, installatie, voertuigen",
    "stand": 272,
    "vorige_maand": 260,
    "maandmutatie_pct": 4.6
   },
   {
    "naam": "Voeding- en genotmiddelenindustrie",
    "stand": 92,
    "vorige_maand": 94,
    "maandmutatie_pct": -2.1
   },
   {
    "naam": "Overige industrie",
    "stand": 77,
    "vorige_maand": 71,
    "maandmutatie_pct": 8.5
   },
   {
    "naam": "Bouw",
    "stand": 40,
    "vorige_maand": 40,
    "maandmutatie_pct": 0
   },
   {
    "naam": "Vervoer en logistiek",
    "stand": 96,
    "vorige_maand": 100,
    "maandmutatie_pct": -4
   },
   {
    "naam": "Detailhandel",
    "stand": 304,
    "vorige_maand": 319,
    "maandmutatie_pct": -4.7
   },
   {
    "naam": "Groothandel",
    "stand": 345,
    "vorige_maand": 333,
    "maandmutatie_pct": 3.6
   },
   {
    "naam": "Horeca en catering",
    "stand": 122,
    "vorige_maand": 112,
    "maandmutatie_pct": 8.9
   },
   {
    "naam": "Bank- en verzekeringswezen",
    "stand": 89,
    "vorige_maand": 94,
    "maandmutatie_pct": -5.3
   },
   {
    "naam": "Uitzendbedrijven",
    "stand": 251,
    "vorige_maand": 254,
    "maandmutatie_pct": -1.2
   },
   {
    "naam": "Schoonmaak",
    "stand": 32,
    "vorige_maand": 34,
    "maandmutatie_pct": -5.9
   },
   {
    "naam": "Overige commerciële dienstverlening",
    "stand": 1071,
    "vorige_maand": 1075,
    "maandmutatie_pct": -0.4
   },
   {
    "naam": "Onderwijs",
    "stand": 185,
    "vorige_maand": 192,
    "maandmutatie_pct": -3.6
   },
   {
    "naam": "Overheid",
    "stand": 61,
    "vorige_maand": 58,
    "maandmutatie_pct": 5.2
   },
   {
    "naam": "Zorg en welzijn",
    "stand": 554,
    "vorige_maand": 546,
    "maandmutatie_pct": 1.5
   },
   {
    "naam": "Cultuur",
    "stand": 73,
    "vorige_maand": 74,
    "maandmutatie_pct": -1.4
   },
   {
    "naam": "Overig",
    "stand": 49,
    "vorige_maand": 42,
    "maandmutatie_pct": 16.7
   }
  ],
  "kansrijk": {
   "toelichting": "Ruim 300 beroepen gelden als kansrijk in en rond de regio (UWV-lijst kansrijke beroepen, editie 16 juli). Nieuw dit jaar:",
   "nieuw": [
    "Adviseurs en consulenten werk en inkomen",
    "Medewerkers personeelsadministratie",
    "Onderwijskundigen en specialisten onderwijsmethoden",
    "Sporttrainers en zweminstructeurs"
   ],
   "onder_druk": "Sommige administratieve en creatieve functies staan onder druk."
  }
 },
 "midden-utrecht": {
  "metadata": {
   "bron": "UWV Regionale Nieuwsflits Arbeidsmarkt, regio Midden-Utrecht",
   "maand": "2026-10",
   "maand_label": "oktober 2026",
   "publicatie": "Nieuwsflits arbeidsmarkt Midden-Utrecht, oktober 2026",
   "toelichting": "WW-cijfers betreffen uitkeringen (niet personen); het WW-percentage is t.o.v. de beroepsbevolking en is niet het CBS-werkloosheidspercentage. Sinds januari 2026 zijn de UWV-cijfers opnieuw vastgesteld; deze editie geeft daarom geen vergelijking met een jaar eerder."
  },
  "regio": {
   "naam": "Arbeidsmarktregio Midden-Utrecht",
   "stand": 9751,
   "vorige_maand": 9727,
   "maandmutatie_pct": 0.2,
   "ww_pct": 1.8
  },
  "nederland": {
   "stand": 199032,
   "vorige_maand": 197108,
   "maandmutatie_pct": 1,
   "ww_pct": 1.9
  },
  "gemeenten": {
   "bunnik": {
    "naam": "Bunnik",
    "stand": 139,
    "vorige_maand": 133,
    "maandmutatie_pct": 4.5,
    "ww_pct": 1.5
   },
   "de-bilt": {
    "naam": "De Bilt",
    "stand": 440,
    "vorige_maand": 450,
    "maandmutatie_pct": -2.2,
    "ww_pct": 1.9
   },
   "houten": {
    "naam": "Houten",
    "stand": 517,
    "vorige_maand": 536,
    "maandmutatie_pct": -3.5,
    "ww_pct": 1.7
   },
   "ijsselstein": {
    "naam": "IJsselstein",
    "stand": 330,
    "vorige_maand": 333,
    "maandmutatie_pct": -0.9,
    "ww_pct": 1.7
   },
   "lopik": {
    "naam": "Lopik",
    "stand": 109,
    "vorige_maand": 108,
    "maandmutatie_pct": 0.9,
    "ww_pct": 1.2
   },
   "montfoort": {
    "naam": "Montfoort",
    "stand": 110,
    "vorige_maand": 109,
    "maandmutatie_pct": 0.9,
    "ww_pct": 1.4
   },
   "nieuwegein": {
    "naam": "Nieuwegein",
    "stand": 782,
    "vorige_maand": 763,
    "maandmutatie_pct": 2.5,
    "ww_pct": 2
   },
   "oudewater": {
    "naam": "Oudewater",
    "stand": 82,
    "vorige_maand": 80,
    "maandmutatie_pct": 2.5,
    "ww_pct": 1.4
   },
   "stichtse-vecht": {
    "naam": "Stichtse Vecht",
    "stand": 712,
    "vorige_maand": 701,
    "maandmutatie_pct": 1.6,
    "ww_pct": 1.9
   },
   "utrecht": {
    "naam": "Utrecht",
    "stand": 4736,
    "vorige_maand": 4721,
    "maandmutatie_pct": 0.3,
    "ww_pct": 2
   },
   "utrechtse-heuvelrug": {
    "naam": "Utrechtse Heuvelrug",
    "stand": 464,
    "vorige_maand": 458,
    "maandmutatie_pct": 1.3,
    "ww_pct": 1.8
   },
   "wijk-bij-duurstede": {
    "naam": "Wijk bij Duurstede",
    "stand": 190,
    "vorige_maand": 204,
    "maandmutatie_pct": -6.9,
    "ww_pct": 1.4
   },
   "woerden": {
    "naam": "Woerden",
    "stand": 483,
    "vorige_maand": 477,
    "maandmutatie_pct": 1.3,
    "ww_pct": 1.6
   },
   "zeist": {
    "naam": "Zeist",
    "stand": 657,
    "vorige_maand": 654,
    "maandmutatie_pct": 0.5,
    "ww_pct": 1.8
   }
  },
  "sectoren": [
   {
    "naam": "Landbouw, groenvoorziening, visserij",
    "stand": 35,
    "vorige_maand": 37,
    "maandmutatie_pct": -5.4
   },
   {
    "naam": "Chemische industrie",
    "stand": 79,
    "vorige_maand": 75,
    "maandmutatie_pct": 5.3
   },
   {
    "naam": "Metaalindustrie, installatie, voertuigen",
    "stand": 485,
    "vorige_maand": 486,
    "maandmutatie_pct": -0.2
   },
   {
    "naam": "Voeding- en genotmiddelenindustrie",
    "stand": 171,
    "vorige_maand": 172,
    "maandmutatie_pct": -0.6
   },
   {
    "naam": "Overige industrie",
    "stand": 95,
    "vorige_maand": 102,
    "maandmutatie_pct": -6.9
   },
   {
    "naam": "Bouw",
    "stand": 125,
    "vorige_maand": 123,
    "maandmutatie_pct": 1.6
   },
   {
    "naam": "Vervoer en logistiek",
    "stand": 279,
    "vorige_maand": 263,
    "maandmutatie_pct": 6.1
   },
   {
    "naam": "Detailhandel",
    "stand": 668,
    "vorige_maand": 660,
    "maandmutatie_pct": 1.2
   },
   {
    "naam": "Groothandel",
    "stand": 793,
    "vorige_maand": 779,
    "maandmutatie_pct": 1.8
   },
   {
    "naam": "Horeca en catering",
    "stand": 338,
    "vorige_maand": 326,
    "maandmutatie_pct": 3.7
   },
   {
    "naam": "Bank- en verzekeringswezen",
    "stand": 313,
    "vorige_maand": 303,
    "maandmutatie_pct": 3.3
   },
   {
    "naam": "Uitzendbedrijven",
    "stand": 681,
    "vorige_maand": 680,
    "maandmutatie_pct": 0.1
   },
   {
    "naam": "Schoonmaak",
    "stand": 106,
    "vorige_maand": 102,
    "maandmutatie_pct": 3.9
   },
   {
    "naam": "Overige commerciële dienstverlening",
    "stand": 2909,
    "vorige_maand": 2916,
    "maandmutatie_pct": -0.2
   },
   {
    "naam": "Onderwijs",
    "stand": 671,
    "vorige_maand": 692,
    "maandmutatie_pct": -3
   },
   {
    "naam": "Overheid",
    "stand": 221,
    "vorige_maand": 222,
    "maandmutatie_pct": -0.5
   },
   {
    "naam": "Zorg en welzijn",
    "stand": 1455,
    "vorige_maand": 1447,
    "maandmutatie_pct": 0.6
   },
   {
    "naam": "Cultuur",
    "stand": 187,
    "vorige_maand": 197,
    "maandmutatie_pct": -5.1
   },
   {
    "naam": "Overig",
    "stand": 118,
    "vorige_maand": 121,
    "maandmutatie_pct": -2.5
   },
   {
    "naam": "Onbekend",
    "stand": 22,
    "vorige_maand": 24,
    "maandmutatie_pct": -8.3
   }
  ],
  "kansrijk": {
   "toelichting": "Bijna 300 beroepen gelden als kansrijk in en rond Midden-Utrecht (UWV-lijst kansrijke beroepen). Nieuw dit jaar:",
   "nieuw": [
    "Medewerkers personeelsadministratie",
    "Penitentiaire inrichtingswerkers",
    "Onderwijsbegeleiders"
   ]
  }
 }
};
