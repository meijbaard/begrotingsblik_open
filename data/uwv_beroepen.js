// UWV Regio in Beeld, per arbeidsmarktregio (aliassen als in
// uwv_arbeidsmarkt.js en uwv_nieuwsflits.js). Twee tabellen, met de hand
// overgenomen en nagelezen:
//   - spanning: de UWV-spanningsindicator per beroepsrichting (afbeelding 2.4,
//     tweede kwartaal 2026) — openstaande vacatures gedeeld door het aantal
//     WW-uitkeringen korter dan zes maanden;
//   - krapte_2030: krapte in 2024 en de verwachte ontwikkeling tot 2030 per
//     beroepssegment voor de vier grootste beroepsrichtingen (afbeelding 4.3,
//     ROA/UWV).
// Regio in Beeld verschijnt één keer per jaar (rond oktober). Verversen: PDF
// van de regiopagina op uwv.nl halen, beide tabellen naast dit bestand
// leggen, of de PDF uploaden op Documenten (soort "UWV Regio in Beeld") en
// het concept hier overnemen. Bron: UWV, vrij te gebruiken met bronvermelding.
window.UWV_BEROEPEN = {
 "amersfoort-regio": {
  "metadata": {
   "bron": "UWV, Regio in Beeld 2026-2027 Amersfoort",
   "peildatum": "tweede kwartaal 2026",
   "editie": "2026-2027",
   "url": "https://www.uwv.nl/nl/arbeidsmarktinformatie/regio/amersfoort/regio-in-beeld-2026"
  },
  "vacatures": 9750,
  "ww_kort": 2200,
  "totaal": { "spanning": 4.5, "typering": "zeer krap" },
  "nederland": { "spanning": 3.3 },
  "spanning": [
   { "beroepsrichting": "Openbaar bestuur", "spanning": 12.1, "typering": "zeer krap" },
   { "beroepsrichting": "Zorg en welzijn", "spanning": 9.1, "typering": "zeer krap" },
   { "beroepsrichting": "Technisch", "spanning": 9.0, "typering": "zeer krap" },
   { "beroepsrichting": "Dienstverlenend", "spanning": 8.2, "typering": "zeer krap" },
   { "beroepsrichting": "ICT", "spanning": 7.8, "typering": "zeer krap" },
   { "beroepsrichting": "Pedagogisch", "spanning": 7.0, "typering": "zeer krap" },
   { "beroepsrichting": "Transport en logistiek", "spanning": 5.8, "typering": "zeer krap" },
   { "beroepsrichting": "Commercieel", "spanning": 5.1, "typering": "zeer krap" },
   { "beroepsrichting": "Economisch en administratief", "spanning": 4.6, "typering": "zeer krap" },
   { "beroepsrichting": "Managers", "spanning": 2.3, "typering": "krap" },
   { "beroepsrichting": "Creatief en taalkundig", "spanning": 1.8, "typering": "krap" }
  ],
  "gevraagd": [
   "juristen en juridisch specialisten",
   "medewerkers burgerzaken en vergunningverlening",
   "BOA's",
   "verzorgende IG",
   "groeps- en woonbegeleiders",
   "medisch specialisten",
   "koks",
   "schoonmakers"
  ],
  "krapte_2030": [
   { "segment": "Metaalarbeiders, machinemonteurs", "niveau": 2, "werkenden": 2400, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Bouwarbeiders", "niveau": 2, "werkenden": 3600, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Vakspecialisten natuur en techniek", "niveau": 3, "werkenden": 3300, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Verkopers", "niveau": 2, "werkenden": 12200, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Verzorgenden", "niveau": null, "werkenden": 4300, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Vakspecialisten gezondheidszorg", "niveau": 3, "werkenden": 4800, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Artsen, therapeuten en gespecialiseerd verpleegkundigen", "niveau": 4, "werkenden": 9200, "krapte_2024": "zeer krap", "ontwikkeling": "blijft krap" },
   { "segment": "Ingenieurs en onderzoekers wis-, natuur- en technische wetenschappen", "niveau": 4, "werkenden": 6200, "krapte_2024": "zeer krap", "ontwikkeling": "blijft krap" },
   { "segment": "Administratief personeel", "niveau": 2, "werkenden": 15500, "krapte_2024": "zeer krap", "ontwikkeling": "blijft krap" },
   { "segment": "Specialisten bedrijfsbeheer en administratie", "niveau": 4, "werkenden": 17100, "krapte_2024": "zeer krap", "ontwikkeling": "(iets) minder krap" },
   { "segment": "Sociaal werkers, groeps- en woonbegeleiders", "niveau": 3, "werkenden": 5700, "krapte_2024": "zeer krap", "ontwikkeling": "(iets) minder krap" },
   { "segment": "Vakspecialisten bedrijfsbeheer en administratie", "niveau": 3, "werkenden": 9000, "krapte_2024": "zeer krap", "ontwikkeling": "(iets) minder krap" },
   { "segment": "Specialisten op maatschappelijk gebied", "niveau": 4, "werkenden": 4700, "krapte_2024": "zeer krap", "ontwikkeling": "(iets) minder krap" },
   { "segment": "Adviseurs marketing, public relations en sales", "niveau": 4, "werkenden": 6600, "krapte_2024": "zeer krap", "ontwikkeling": "(iets) minder krap" }
  ]
 },
 "midden-utrecht": {
  "metadata": {
   "bron": "UWV, Regio in Beeld 2026-2027 Midden-Utrecht",
   "peildatum": "tweede kwartaal 2026",
   "editie": "2026-2027",
   "url": "https://www.uwv.nl/nl/arbeidsmarktinformatie/regio/midden-utrecht/regio-in-beeld-2026"
  },
  "vacatures": 25700,
  "ww_kort": 5888,
  "totaal": { "spanning": 4.4, "typering": "zeer krap" },
  "nederland": { "spanning": 3.3 },
  "spanning": [
   { "beroepsrichting": "Dienstverlenend", "spanning": 10.0, "typering": "zeer krap" },
   { "beroepsrichting": "ICT", "spanning": 8.3, "typering": "zeer krap" },
   { "beroepsrichting": "Zorg en welzijn", "spanning": 8.2, "typering": "zeer krap" },
   { "beroepsrichting": "Openbaar bestuur", "spanning": 8.0, "typering": "zeer krap" },
   { "beroepsrichting": "Technisch", "spanning": 7.7, "typering": "zeer krap" },
   { "beroepsrichting": "Pedagogisch", "spanning": 7.6, "typering": "zeer krap" },
   { "beroepsrichting": "Transport en logistiek", "spanning": 6.3, "typering": "zeer krap" },
   { "beroepsrichting": "Economisch en administratief", "spanning": 4.3, "typering": "zeer krap" },
   { "beroepsrichting": "Commercieel", "spanning": 4.1, "typering": "zeer krap" },
   { "beroepsrichting": "Managers", "spanning": 2.7, "typering": "krap" },
   { "beroepsrichting": "Creatief en taalkundig", "spanning": 1.7, "typering": "krap" }
  ],
  "gevraagd": [
   "koks",
   "schoonmakers",
   "databank- en netwerkspecialisten",
   "verzorgende IG",
   "groeps- en woonbegeleiders",
   "medisch specialisten",
   "juristen en juridisch specialisten",
   "medewerkers burgerzaken en vergunningverlening",
   "BOA's"
  ],
  "krapte_2030": [
   { "segment": "Vakspecialisten natuur en techniek", "niveau": 3, "werkenden": 8400, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Bouwarbeiders", "niveau": 2, "werkenden": 7900, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Metaalarbeiders, machinemonteurs", "niveau": 2, "werkenden": 5000, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Elektriciens en elektronicamonteurs", "niveau": 2, "werkenden": 4200, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Voedselverwerkende beroepen en overige ambachten", "niveau": 2, "werkenden": 3900, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Productiemachinebedieners en assemblagemedewerkers", "niveau": 2, "werkenden": 2800, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Vakspecialisten gezondheidszorg", "niveau": 3, "werkenden": 13200, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Verzorgenden", "niveau": 2, "werkenden": 8600, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Verkopers", "niveau": 2, "werkenden": 24600, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" },
   { "segment": "Administratief personeel", "niveau": 2, "werkenden": 34700, "krapte_2024": "zeer krap", "ontwikkeling": "nog krapper" }
  ]
 }
};
