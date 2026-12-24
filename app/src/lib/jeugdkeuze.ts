// De gemeente en de vergelijkingsgroep die de drie jeugdpagina's delen.
//
// Apart van lib/jeugd.ts omdat dit Vue en de gemeentestore nodig heeft; de
// rekenregels daar blijven zo toetsbaar met node --test.
//
// De gekozen groep is per pagina, niet gedeeld: wie op Kosten naar de
// grootteklasse kijkt en dan naar Gebruik gaat, begint weer bij de
// jeugdzorgregio. Dat is de standaard, en een vergelijking die je niet zelf koos hoort zichtbaar te zijn.
import { ref, computed, watch } from 'vue';
import { useGemeente } from '@/stores/gemeente';
import { laadOpenData } from '@/lib/opendata';
import {
  laadRegios, codeVanSlug, vergelijkingsgroepen, OntbrekendeData,
  type RegioData, type Groep, type GroepSoort,
} from '@/lib/jeugd';

interface Vergelijking { regios: Record<string, { naam: string; gemeenten: string[] }> }

export function gebruikJeugdKeuze() {
  const gemeente = useGemeente();
  const regios = ref<RegioData | null>(null);
  const samenwerking = ref<Vergelijking['regios']>({});
  const ontbreekt = ref(false);
  const fout = ref('');

  const code = computed(() => codeVanSlug(regios.value, gemeente.actief));
  const eigen = computed(() => (code.value ? regios.value?.gemeenten[code.value] ?? null : null));
  const groepen = computed<Groep[]>(() =>
    (regios.value && code.value ? vergelijkingsgroepen(regios.value, code.value, samenwerking.value) : [])
      // Het bestand van een landelijke gemeente gaat over haar provincie.
      .map((g) => (gemeente.landelijk && g.soort === 'omvang' ? { ...g, naam: `${g.naam} in en rond ${gemeente.huidige?.provincie}` } : g)));
  const soort = ref<GroepSoort>('jeugdregio');
  const groep = computed(() => groepen.value.find((g) => g.soort === soort.value) ?? groepen.value[0] ?? null);
  // Bij een andere gemeente terug naar de standaard.
  watch(() => gemeente.actief, () => { soort.value = 'jeugdregio'; });

  const naamVan = (c: string) => regios.value?.gemeenten[c]?.naam ?? c;

  async function laad() {
    try {
      regios.value = await laadRegios();
    } catch (e) {
      if (e instanceof OntbrekendeData) ontbreekt.value = true;
      else fout.value = e instanceof Error ? e.message : String(e);
      return;
    }
    // Zonder vergelijking.json valt alleen de keuze Regio Amersfoort weg.
    try {
      samenwerking.value = (await laadOpenData<Vergelijking>('iv3', 'vergelijking.json')).regios ?? {};
    } catch { /* geen samenwerkingsregio's: de andere twee keuzes blijven */ }
  }

  return { gemeente, regios, code, eigen, groepen, soort, groep, naamVan, ontbreekt, fout, laad };
}
