// De tabtitel. Die stond vast op "Begrotingsblik", waardoor twee tabbladen
// van twee gemeenten niet uit elkaar te houden waren — en dat is precies wat
// je in dit product doet: je hebt Woudenberg en Baarn naast elkaar open.
// Vorm: "Dashboard — Begrotingsblik Woudenberg". De pagina eerst, want een
// tab is smal en de browser kapt aan de rechterkant af.
import { PAGINAS } from '@/lib/paginas';

export const PRODUCT = 'Begrotingsblik';

export function zetTitel(routeNaam: unknown, gemeenteNaam?: string | null) {
  // De voorpagina heet gewoon Begrotingsblik; Over hoort bij geen gemeente.
  if (routeNaam === 'over') { document.title = `Over — ${PRODUCT}`; return; }
  if (routeNaam === 'start' && !gemeenteNaam) { document.title = `${PRODUCT} — grip op gemeentelijke financiën`; return; }
  const pagina = PAGINAS.find((p) => p.id === routeNaam)?.titel;
  const merk = gemeenteNaam ? `${PRODUCT} ${gemeenteNaam}` : PRODUCT;
  document.title = pagina ? `${pagina} — ${merk}` : merk;
}
