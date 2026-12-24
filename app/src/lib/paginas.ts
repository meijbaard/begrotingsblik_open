// Het paginaregister: één lijst waar het menu, de startpagina, het zoekpalet en
// de navigatie binnen een domein uit lezen.
//
// DIT IS EEN POSITIEVE LIJST. Een pagina bestaat alleen als ze hier staat, in
// de router (router/index.ts) een route heeft en alleen openbare bestanden uit
// /data/ leest. scripts/openbaar.test.mjs toetst dat.
import type { IcoonNaam } from './iconen';

export interface Pagina {
  id: string;
  titel: string;
  /** Een naam uit ICONEN (iconen.ts), geen vrije string. */
  icoon: IcoonNaam;
  sectie: string;
  /** Alleen bij sectie 'Domeinen': een naam uit DOMEINEN. */
  domein?: string;
  /** Alleen bij sectie 'Financiën': een naam uit FINANCIEN_GROEPEN. */
  groep?: string;
  /** Kort label voor het tabblad, als `titel` daar te lang voor is. */
  tab?: string;
  /** Zonder data niet dimmen maar weglaten: voor een domein dat voor een
   *  gemeente in zijn geheel ontbreekt. */
  verbergZonderData?: true;
  /** Opgegaan in een andere pagina van hetzelfde domein (lib/deel.ts): het id
   *  van die gastpagina. */
  deelVan?: string;
  /** Het label van dit deel in de keuze op de gastpagina. */
  deel?: string;
}

/** Het deel van het manifest dat bepaalt welke pagina's inhoud hebben. */
export interface ManifestLite { capabilities: string[]; eigen?: boolean }

// Welke pagina's per gemeente inhoud hebben. Een pagina zonder regel hier is er
// voor elke gemeente: haar bronnen (CBS, RIVM, Iv3, BZK) dekken heel Nederland.
const VEREIST: Record<string, (m: ManifestLite) => boolean> = {
  meerjaren: (m) => m.capabilities.includes('meerjaren'),
  structureel: (m) => m.capabilities.includes('structureel'),
  personeel: (m) => m.capabilities.includes('structureel'),
  // Het verloop van de algemene reserve of het weerstandsvermogen: met één van
  // beide valt er al iets te tonen.
  reserves: (m) => m.capabilities.includes('reserves') || m.capabilities.includes('weerstand'),
  gemeentefonds: (m) => m.capabilities.includes('gf'),
  spuks: (m) => m.capabilities.includes('spuk'),
  grip: (m) => m.capabilities.includes('keten'),
  // Eigen taakvelden (tv_data), of dezelfde taakvelden uit de Iv3-levering.
  participatie: (m) => m.capabilities.includes('tv_data') || m.capabilities.includes('werk_iv3'),
  arbeidsmarkt: (m) => m.capabilities.includes('arbeidsmarkt'),
  // Landelijk gebied: één capability voor het hele domein, want de pagina's
  // delen dezelfde provinciale bestanden.
  stikstof: (m) => m.capabilities.includes('landelijk_gebied'),
  waterbodem: (m) => m.capabilities.includes('landelijk_gebied'),
  landbouw: (m) => m.capabilities.includes('landelijk_gebied'),
  landbouwkaart: (m) => m.capabilities.includes('landelijk_gebied'),
  gebiedsproces: (m) => m.capabilities.includes('landelijk_gebied'),
  natuurdoelen: (m) => m.capabilities.includes('landelijk_gebied'),
  ontwikkelruimte: (m) => m.capabilities.includes('landelijk_gebied'),
  uplg: (m) => m.capabilities.includes('landelijk_gebied') && m.capabilities.includes('uplg'),
};

/** Heeft deze pagina inhoud voor deze gemeente? Zonder manifest (nog aan het
 *  laden) geldt ja: liever een terugvalkaart dan een onterecht gedimd menu. */
export function beschikbaar(paginaId: string, manifest: ManifestLite | null | undefined): boolean {
  if (!manifest) return true;
  const eis = VEREIST[paginaId];
  return eis ? eis(manifest) : true;
}

/** De pagina's die er voor elke gemeente van Nederland zijn: hun bronnen (CBS, RIVM,
 *  DUO, UWV, COA, BZK, AERIUS en het Waterkwaliteitsportaal) dekken heel Nederland. De andere pagina's hebben cijfers uit
 *  de eigen jaarstukken nodig, of een programma van de provincie. */
export const LANDELIJKE_PAGINAS: readonly string[] = [
  'start', 'analyse', 'benchmark',
  'participatie', 'arbeidsmarkt', 'buurten',
  'jeugdlokaal', 'jeugdzorg', 'jeugdtrajecten', 'jeugdzwaar', 'jeugdkosten', 'jeugdsignalen',
  'wmogebruik', 'wmokosten', 'wmowijk',
  'gezondheid', 'gezondheidwijk', 'zorgnabij', 'inclusie', 'inclusiewijk',
  'huisvesting', 'asielopvang', 'oekraine',
  'onderwijs', 'vrijetijd', 'wonen', 'buitenruimte', 'afval', 'afvalkosten',
  'stikstof', 'waterbodem', 'landbouw', 'ontwikkelruimte',
];
export const isLandelijk = (id: string): boolean => LANDELIJKE_PAGINAS.includes(id);

/** De pagina's in het menu van een gemeente. */
export function menuVoor(landelijk: boolean, manifest: ManifestLite | null | undefined): Pagina[] {
  return PAGINAS.filter((p) => (landelijk ? isLandelijk(p.id) && !p.deelVan : toonInMenu(p, manifest)));
}

/** Hoort deze pagina in het menu? Mist een gemeente één pagina binnen een
 *  gevulde sectie, dan blijft die gedimd staan; mist ze een heel domein
 *  (verbergZonderData), dan verdwijnt het. Voor dat laatste telt een nog niet
 *  geladen manifest als "niet tonen", anders flitst het domein even op. */
export function toonInMenu(pagina: Pagina, manifest: ManifestLite | null | undefined): boolean {
  if (pagina.deelVan) return false;
  if (!pagina.verbergZonderData) return true;
  return !!manifest && beschikbaar(pagina.id, manifest);
}

/** De delen van een gastpagina: zijzelf eerst, dan wat erin opging, in de
 *  volgorde van het register. Eén deel = geen keuze. */
export function delenVan(id: string): Pagina[] {
  const gast = PAGINAS.find((p) => p.id === id);
  return gast ? [gast, ...PAGINAS.filter((p) => p.deelVan === id)] : [];
}

export const SECTIES: { naam: string; icoon: IcoonNaam }[] = [
  { naam: 'Vandaag',   icoon: 'Sunrise' },
  { naam: 'Financiën', icoon: 'Euro' },
  { naam: 'Domeinen',  icoon: 'LayoutGrid' },
];

/** De groepen binnen Financiën, in de volgorde van het verhaal: de stand, is het
 *  structureel en waar wijkt het af, wat komt er van het Rijk, en hoe verhouden
 *  we ons. De tabrij zet een lijn waar de groep wisselt. */
export const FINANCIEN_GROEPEN = ['De stand', 'Structureel en afwijkingen', 'Geld van het Rijk', 'Vergelijken en samenwerken'] as const;

/** De twee clusters waarin de domeinen staan, in deze volgorde. */
export const DOMEIN_CLUSTERS = ['Sociaal domein', 'Fysiek domein'] as const;
export type DomeinCluster = typeof DOMEIN_CLUSTERS[number];

// Binnen Domeinen toont de tabrij één tab per domein; de pagina's van een domein
// staan op de pagina zelf (DomeinNav.vue). De volgorde hier is die van het menu,
// en elk cluster staat aaneen (paginas.test.ts).
export const DOMEINEN: { naam: string; icoon: IcoonNaam; cluster: DomeinCluster; tab?: string }[] = [
  { naam: 'Participatie en inkomen', icoon: 'HandHelping', cluster: 'Sociaal domein', tab: 'Werk' },
  { naam: 'Jeugd',                   icoon: 'Baby', cluster: 'Sociaal domein' },
  { naam: 'Wmo',                     icoon: 'Accessibility', cluster: 'Sociaal domein' },
  { naam: 'Gezondheid',              icoon: 'Activity', cluster: 'Sociaal domein' },
  { naam: 'Opvang & nieuwkomers',    icoon: 'Globe', cluster: 'Sociaal domein', tab: 'Opvang' },
  { naam: 'Onderwijs',               icoon: 'GraduationCap', cluster: 'Sociaal domein' },
  { naam: 'Vrije tijd',              icoon: 'Volleyball', cluster: 'Sociaal domein' },
  { naam: 'Wonen',                   icoon: 'Key', cluster: 'Fysiek domein' },
  { naam: 'Buitenruimte',            icoon: 'TreeDeciduous', cluster: 'Fysiek domein' },
  { naam: 'Landelijk gebied',        icoon: 'Sprout', cluster: 'Fysiek domein' },
];

/** De domeinen met minstens één zichtbare pagina, in de volgorde van DOMEINEN. */
export function zichtbareDomeinen(zichtbaar: readonly Pagina[]): (typeof DOMEINEN)[number][] {
  return DOMEINEN.filter((d) => zichtbaar.some((p) => p.domein === d.naam));
}

// De volgorde van dit register is de volgorde van het menu. Elk icoon komt hier
// één keer voor.
export const PAGINAS: Pagina[] = [
  // Vandaag
  { id: 'start',         titel: 'Vandaag',                  icoon: 'House', sectie: 'Vandaag' },
  // Financiën
  { id: 'financien',     titel: 'Begroting & Rekening', tab: 'Begroting',     icoon: 'Wallet', sectie: 'Financiën', groep: 'De stand' },
  { id: 'meerjaren',     titel: 'Meerjarenperspectief', tab: 'Meerjaren',     icoon: 'TrendingUp', sectie: 'Financiën', groep: 'De stand' },
  { id: 'reserves',      titel: 'Reserves & voorzieningen', tab: 'Reserves', icoon: 'PiggyBank', sectie: 'Financiën', groep: 'De stand' },
  { id: 'structureel',   titel: 'Structureel saldo', tab: 'Structureel',     icoon: 'Scale', sectie: 'Financiën', groep: 'Structureel en afwijkingen' },
  { id: 'analyse',       titel: 'Over- & onderschrijding', tab: 'Afwijkingen',  icoon: 'ScanSearch', sectie: 'Financiën', groep: 'Structureel en afwijkingen' },
  { id: 'personeel',     titel: 'Personeel & inhuur', tab: 'Personeel',       icoon: 'BriefcaseBusiness', sectie: 'Financiën', groep: 'Structureel en afwijkingen' },
  { id: 'grip',          titel: 'Grip op de begroting', tab: 'Grip',     icoon: 'Gauge', sectie: 'Financiën', groep: 'Structureel en afwijkingen' },
  { id: 'gemeentefonds', titel: 'Gemeentefonds',            icoon: 'HandCoins', sectie: 'Financiën', groep: 'Geld van het Rijk' },
  { id: 'spuks',         titel: "SPUK's & uitkeringen", tab: "SPUK's",     icoon: 'Target', sectie: 'Financiën', groep: 'Geld van het Rijk' },
  { id: 'benchmark',     titel: 'Benchmark regio', tab: 'Benchmark',          icoon: 'ChartColumn', sectie: 'Financiën', groep: 'Vergelijken en samenwerken' },
  { id: 'verbonden',     titel: 'GR-bijdragen', tab: "GR's", icoon: 'Network', sectie: 'Financiën', groep: 'Vergelijken en samenwerken' },
  // Domeinen
  { id: 'participatie',  titel: 'Participatie & werk', tab: 'Participatie',      icoon: 'HeartHandshake', sectie: 'Domeinen', domein: 'Participatie en inkomen' },
  { id: 'arbeidsmarkt',  titel: 'Arbeidsmarkt',             icoon: 'Briefcase', sectie: 'Domeinen', domein: 'Participatie en inkomen' },
  { id: 'buurten',       titel: 'Wijken & buurten',         icoon: 'MapPin', sectie: 'Domeinen', domein: 'Participatie en inkomen' },
  { id: 'jeugdlokaal',   titel: 'Lokaal opvangen: werkt het?', tab: 'Lokaal', icoon: 'Signpost', sectie: 'Domeinen', domein: 'Jeugd', deel: 'Werkt het?' },
  { id: 'jeugdzorg',     titel: 'Jeugdzorggebruik', tab: 'Gebruik',          icoon: 'Stethoscope', sectie: 'Domeinen', domein: 'Jeugd' },
  { id: 'jeugdtrajecten', titel: 'Trajecten & verwijzers', tab: 'Trajecten', icoon: 'Route', sectie: 'Domeinen', domein: 'Jeugd', deelVan: 'jeugdlokaal', deel: 'Trajecten & verwijzers' },
  { id: 'jeugdzwaar',    titel: 'Zware zorg: verblijf en bescherming', tab: 'Zware zorg', icoon: 'Shield', sectie: 'Domeinen', domein: 'Jeugd' },
  { id: 'jeugdkosten',   titel: 'Jeugdzorg: kosten', tab: 'Kosten',          icoon: 'Coins', sectie: 'Domeinen', domein: 'Jeugd' },
  { id: 'jeugdsignalen', titel: 'Vroege signalen', tab: 'Signalen', icoon: 'Siren', sectie: 'Domeinen', domein: 'Jeugd' },
  { id: 'wmogebruik',    titel: 'Wmo-gebruik', tab: 'Gebruik',              icoon: 'Armchair', sectie: 'Domeinen', domein: 'Wmo' },
  { id: 'wmokosten',     titel: 'Wmo: kosten', tab: 'Kosten',               icoon: 'ReceiptText', sectie: 'Domeinen', domein: 'Wmo' },
  { id: 'wmowijk',       titel: 'Wmo in de wijk', tab: 'In de wijk',        icoon: 'Footprints', sectie: 'Domeinen', domein: 'Wmo', deelVan: 'gezondheidwijk', deel: 'Wmo' },
  { id: 'gezondheid',    titel: 'Gezondheid inwoners', tab: 'Inwoners',     icoon: 'Apple', sectie: 'Domeinen', domein: 'Gezondheid', deel: 'Gezondheid' },
  { id: 'gezondheidwijk', titel: 'In de wijk', icoon: 'Locate', sectie: 'Domeinen', domein: 'Gezondheid', deel: 'Gezondheid' },
  { id: 'zorgnabij',     titel: 'Zorg dichtbij',            icoon: 'Hospital', sectie: 'Domeinen', domein: 'Gezondheid' },
  { id: 'inclusie',      titel: 'Meedoen & inclusie', tab: 'Meedoen',       icoon: 'PersonStanding', sectie: 'Domeinen', domein: 'Gezondheid', deelVan: 'gezondheid', deel: 'Meedoen' },
  { id: 'inclusiewijk',  titel: 'Inclusie in de wijk', tab: 'In de wijk',   icoon: 'MapPinned', sectie: 'Domeinen', domein: 'Gezondheid', deelVan: 'gezondheidwijk', deel: 'Meedoen' },
  { id: 'huisvesting',   titel: 'Statushouders & taakstelling', tab: 'Statushouders', icoon: 'DoorOpen', sectie: 'Domeinen', domein: 'Opvang & nieuwkomers' },
  { id: 'asielopvang',   titel: 'Asielopvang & spreidingswet', tab: 'Asielopvang', icoon: 'Tent', sectie: 'Domeinen', domein: 'Opvang & nieuwkomers' },
  { id: 'oekraine',      titel: 'Oekraïense ontheemden', tab: 'Oekraïners',     icoon: 'Flag', sectie: 'Domeinen', domein: 'Opvang & nieuwkomers' },
  { id: 'opvangregelingen', titel: 'Opvang: regelingen & geld', tab: 'Regelingen & geld', icoon: 'Banknote', sectie: 'Domeinen', domein: 'Opvang & nieuwkomers' },
  { id: 'onderwijs',     titel: 'Onderwijs: wat het kost', tab: 'Kosten', icoon: 'School', sectie: 'Domeinen', domein: 'Onderwijs' },
  { id: 'vrijetijd',     titel: 'Sport, cultuur en groen: wat het kost', tab: 'Kosten', icoon: 'Bike', sectie: 'Domeinen', domein: 'Vrije tijd' },
  { id: 'wonen',         titel: 'Wonen en bouwen: wat het kost', tab: 'Kosten', icoon: 'Building', sectie: 'Domeinen', domein: 'Wonen' },
  { id: 'buitenruimte',  titel: 'Wegen, riolering en milieu: wat het kost', tab: 'Kosten', icoon: 'TrafficCone', sectie: 'Domeinen', domein: 'Buitenruimte' },
  { id: 'afval',         titel: 'Afval & scheiding', tab: 'Afval',      icoon: 'Trash2', sectie: 'Domeinen', domein: 'Buitenruimte' },
  { id: 'afvalkosten',   titel: 'Afval: kosten', tab: 'Afvalkosten',             icoon: 'Calculator', sectie: 'Domeinen', domein: 'Buitenruimte' },
  { id: 'stikstof',      titel: 'Stikstof & natuur', tab: 'Stikstof',        icoon: 'Wheat', sectie: 'Domeinen', domein: 'Landelijk gebied', verbergZonderData: true, deel: 'De stand' },
  { id: 'waterbodem',    titel: 'Water & bodem',            icoon: 'Droplets', sectie: 'Domeinen', domein: 'Landelijk gebied', verbergZonderData: true },
  { id: 'landbouw',      titel: 'Landbouw & bedrijven', tab: 'Landbouw',     icoon: 'Tractor', sectie: 'Domeinen', domein: 'Landelijk gebied', verbergZonderData: true },
  { id: 'landbouwkaart', titel: 'Gebied & opgaven', tab: 'Gebied', icoon: 'Map', sectie: 'Domeinen', domein: 'Landelijk gebied', verbergZonderData: true, deel: 'Kaart' },
  { id: 'natuurdoelen',  titel: 'Natuurdoelen',             icoon: 'Trees', sectie: 'Domeinen', domein: 'Landelijk gebied', verbergZonderData: true, deelVan: 'landbouwkaart', deel: 'Natuurdoelen' },
  { id: 'ontwikkelruimte', titel: 'Ontwikkelruimte',        icoon: 'Construction', sectie: 'Domeinen', domein: 'Landelijk gebied', verbergZonderData: true, deelVan: 'stikstof', deel: 'Wat er nog kan' },
  { id: 'uplg',          titel: 'Programma & beleid',       icoon: 'Scroll', sectie: 'Domeinen', domein: 'Landelijk gebied', verbergZonderData: true },
  { id: 'gebiedsproces', titel: 'Gebiedsproces',            icoon: 'Handshake', sectie: 'Domeinen', domein: 'Landelijk gebied', verbergZonderData: true },
];
