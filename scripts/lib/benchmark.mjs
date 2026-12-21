// Het overzicht over alle gemeenten (data/benchmark_publiek.json): de saldi, de
// lasten en baten per programma van de laatste jaarrekening en vier
// BBV-kengetallen. De vorm spiegelt het stukje FinData dat Benchmark.vue leest.

export const BENCHMARK_SCHEMA = 'benchmark/1';
export const KENGETAL_IDS = ['schuldquote', 'solvabiliteit', 'structureel', 'belastingcap'];

/** Eén gemeente, uitgekleed tot de openbare velden.
 *  @param info  de regel uit data/gemeenten/index.json
 *  @param fin   de FinData-fin */
export function benchmarkGemeente(info, fin) {
  const bf = fin.BASE_FIN || {};
  const jrJaren = Object.keys(bf.jaarrekening || {});
  const laatste = jrJaren.length ? String(Math.max(...jrJaren.map(Number))) : null;
  return {
    info: {
      slug: info.slug, naam: info.naam, inwoners: info.inwoners,
      kleur: info.kleur, regios: info.regios ?? [],
    },
    manifest: { inwoners: info.inwoners },
    fin: {
      BASE_FIN: {
        saldo: bf.saldo || {},
        // Alleen de laatste jaarrekening (voor de lasten/baten-staaf); de
        // saldoreeks hierboven draagt de meerjarenlijn.
        jaarrekening: laatste ? { [laatste]: bf.jaarrekening[laatste] } : {},
      },
      PROGRAMMAS: (fin.PROGRAMMAS || []).map((p) => ({ id: p.id })),
      KENGETALLEN: (fin.KENGETALLEN || [])
        .filter((k) => KENGETAL_IDS.includes(k.id))
        .map((k) => ({ id: k.id, naam: k.naam, eenheid: k.eenheid,
          richting: k.richting, grens: k.grens, realisatie: k.realisatie })),
    },
  };
}

/** Het hele overzicht, in de volgorde van het register. Een gemeente zonder
 *  cijfers valt weg.
 *  @param register   data/gemeenten/index.json
 *  @param finVan     slug → fin, of undefined */
export function benchmarkUit(register, finVan) {
  const gemeenten = [];
  for (const info of register.gemeenten ?? []) {
    const fin = finVan(info.slug);
    if (fin) gemeenten.push(benchmarkGemeente(info, fin));
  }
  return { schema: BENCHMARK_SCHEMA, regio_labels: register.regio_labels || {}, gemeenten };
}
