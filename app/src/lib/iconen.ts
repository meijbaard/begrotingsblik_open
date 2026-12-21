// Eén plek waar een naam of een emoji een icoon wordt.
//
// De app gebruikte emoji's als volledig icoonsysteem. Dat leest speels waar het
// bestuurlijk hoort te zijn, en het is bovendien onbetrouwbaar: elk platform
// tekent een emoji anders, sommige (🧑‍💼, 🏛️) vallen op Windows terug op een
// blokje, en ze zijn niet op kleur of formaat te sturen. Lucide is één set
// SVG-lijniconen die de tekstkleur en de opgegeven grootte volgt.
//
// Waarom expliciete imports en geen dynamische: alleen wat hier bij naam staat
// komt in de bundel. Een dynamische import van lucide zou de hele set (ruim
// duizend iconen) meenemen.
//
// Dit bestand is er voor iconen die uit gegevens komen — een paginasleutel. Staat er in een template één vast icoon, importeer dat dan
// rechtstreeks uit @lucide/vue: dat leest beter en tree-shaket net zo goed.
import type { Component } from 'vue';
import {
  Baby, BadgeInfo, Banknote, Beef, Bike, Bird, BookUser, Bot, Briefcase, Building2,
  CalendarDays, ChartColumn, Check, Circle, CircleCheck, CircleDashed,
  CircleParking, ClipboardList, Cog, Coins, Compass, Construction, Copy, Cross,
  DoorOpen, Drama, Droplets, Euro, FileSpreadsheet, FileText, Files, Flag, Folder,
  FolderTree, Gauge, Globe, HandCoins, HandHelping, Handshake,
  Heart, HeartHandshake, HeartPulse, House, IdCard, Images, Key, Landmark, Laptop,
  LayoutDashboard, LayoutGrid, Library, ListChecks, ListTodo, Lock, Mail, Map, MapPin,
  Megaphone, MessageCircle, Monitor, Network, Newspaper, NotebookPen, Palette, Paperclip,
  Pencil, PenLine, Phone, PiggyBank, Recycle, RefreshCw, Route, ScanSearch, Scroll,
  SendHorizontal, Settings, Shield, ShieldCheck, Signpost, Siren, Smartphone, Sprout,
  Stethoscope, Store, Sunrise, Sunset, Target, Tent, Ticket, Tractor, TrafficCone,
  TrendingUp, Trees, TriangleAlert, UserCog, Users, UsersRound, Volleyball,
  Vote, Wallet, Wheat, Wrench, X,
  // De sociale domeinen (Wmo, Afval, Inclusie, Gezondheid), 30-11-2026.
  Accessibility, Activity, Apple, Armchair, Calculator, Footprints, HandHeart, Hospital,
  Locate, MapPinned, PersonStanding, ReceiptText, Trash2,
  // Structureel saldo, 9-12-2026: een weegschaal, baten tegen lasten.
  Scale,
  // Personeel & inhuur, 10-12-2026: het ambtelijk apparaat.
  BriefcaseBusiness,
  // De nieuwe domeinen Onderwijs, Wonen en Buitenruimte, 10-12-2026.
  Building, GraduationCap, School, TreeDeciduous,
} from '@lucide/vue';

/** De iconen die de schil mag gebruiken, op hun lucide-naam. Bewust een vaste
 *  lijst: zo staat in één oogopslag wat er in de bundel komt, en levert een
 *  typefout in PAGINAS een compilerfout op in plaats van een leeg vlak. */
export const ICONEN = {
  Baby, BadgeInfo, Banknote, Beef, Bike, Bird, BookUser, Bot, Briefcase, Building2,
  CalendarDays, ChartColumn, Check, Circle, CircleCheck, CircleDashed,
  CircleParking, ClipboardList, Cog, Coins, Compass, Construction, Copy, Cross,
  DoorOpen, Drama, Droplets, Euro, FileSpreadsheet, FileText, Files, Flag, Folder,
  FolderTree, Gauge, Globe, HandCoins, HandHelping, Handshake,
  Heart, HeartHandshake, HeartPulse, House, IdCard, Images, Key, Landmark, Laptop,
  LayoutDashboard, LayoutGrid, Library, ListChecks, ListTodo, Lock, Mail, Map, MapPin,
  Megaphone, MessageCircle, Monitor, Network, Newspaper, NotebookPen, Palette, Paperclip,
  Pencil, PenLine, Phone, PiggyBank, Recycle, RefreshCw, Route, ScanSearch, Scroll,
  SendHorizontal, Settings, Shield, ShieldCheck, Signpost, Siren, Smartphone, Sprout,
  Stethoscope, Store, Sunrise, Sunset, Target, Tent, Ticket, Tractor, TrafficCone,
  TrendingUp, Trees, TriangleAlert, UserCog, Users, UsersRound, Volleyball,
  Vote, Wallet, Wheat, Wrench, X,
  Accessibility, Activity, Apple, Armchair, Calculator, Footprints, HandHeart, Hospital,
  Locate, MapPinned, PersonStanding, ReceiptText, Trash2,
  Scale,
  BriefcaseBusiness,
  Building, GraduationCap, School, TreeDeciduous,
} as const;

export type IcoonNaam = keyof typeof ICONEN;

/** Het icoon bij een naam. De fallback is er voor waarden die niet uit de code
 *  komen; binnen de schil vangt het type dit al af.
 *
 *  Object.hasOwn en niet gewoon ICONEN[naam]: een gewone opzoeking vindt ook
 *  wat een object van Object.prototype erft, dus 'constructor' of '__proto__'
 *  zou een waarde opleveren die geen component is en die dan aan <component
 *  :is> wordt gevoerd. Met hasOwn valt alles buiten de lijst netjes op Folder. */
export function icoonVan(naam: string): Component {
  return Object.hasOwn(ICONEN, naam) ? ICONEN[naam as IcoonNaam] : Folder;
}
