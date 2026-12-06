<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Archive, Banknote, Building2, Layers3, SlidersHorizontal } from '@lucide/vue'
import AssetFilters from '../components/AssetFilters.vue'
import ChartPanel from '../components/ChartPanel.vue'
import { api, query } from '../services/api'
import { money, number } from '../services/format'
import type { Dashboard, Point, References, TeamMonth } from '../types'

const route = useRoute()
const isReport = computed(() => route.name === 'reports')
const activityMetrics = {
  cadastros: 'Cadastros', edicoes: 'Edições', planilhas: 'Planilhas confirmadas',
  bens_importados: 'Bens importados', conferencias: 'Conferências',
} satisfies Record<Exclude<keyof TeamMonth, 'mes'>, string>
const activityMetric = ref<keyof typeof activityMetrics>('cadastros')
const data = ref<Dashboard | null>(null)
const references = ref<References | null>(null)
const filters = ref({ categoria_id: '', setor_id: '', predio_id: '', estado_conservacao: '' })
const applied = ref({ ...filters.value })
const reportQuery = computed(() => query(applied.value))
const activityPoints = computed(() => (data.value?.atividade ?? []).map(row => ({
  nome: row.mes, total: row[activityMetric.value],
})))
const disposalPoints = computed<Point[]>(() => {
  const total = data.value?.total ?? 0
  const discarded = data.value?.descartados ?? 0
  if (!total) return []
  return [{ nome: 'Descartado', cor: 'descarte', total: discarded, percentual: discarded / total * 100 },
    { nome: 'Demais situações', total: total - discarded, percentual: (total - discarded) / total * 100 }]
})
const loading = ref(true)
const error = ref('')
async function load() {
  loading.value = true
  error.value = ''
  try {
    references.value ??= await api<References>('/referencias')
    const requested = { ...filters.value }
    data.value = await api<Dashboard>('/dashboard?' + query(requested))
    applied.value = requested
  } catch (issue) {
    data.value = null
    error.value = (issue as Error).message
  } finally { loading.value = false }
}
const groups = [
  { key: 'categorias', field: 'categoria_id', title: 'Patrimônios por categoria', subtitle: 'Distribuição dos bens por classificação', kind: 'horizontal' },
  { key: 'conservacao', field: 'estado_conservacao', title: 'Estado de conservação', subtitle: 'Participação de cada estado no total', kind: 'pie' },
  { key: 'setores', field: 'setor_id', title: 'Patrimônios por setor', subtitle: 'Contagem por unidade organizacional', kind: 'bar' },
  { key: 'predios', field: 'predio_id', title: 'Patrimônios por prédio', subtitle: 'Contagem por localização física', kind: 'treemap' },
] as const
function assetsFor(field: string, point: Point) {
  return { name: 'assets', query: { ...applied.value, [field]: String(point.chave) } }
}
onMounted(load)
</script>

<template>
  <div class="page-heading"><div><h1>{{ isReport ? 'Relatórios e indicadores' : 'Visão geral' }}</h1><p>Indicadores do patrimônio institucional.</p></div>
    <div v-if="isReport && data && !loading" class="report-actions">
      <a class="button secondary" :href="'/api/relatorios/patrimonio/pdf?' + reportQuery">Baixar PDF</a>
      <a class="button primary" :href="'/api/relatorios/patrimonio/xlsx?' + reportQuery">Baixar Excel</a>
    </div><RouterLink v-else class="button secondary" to="/patrimonios"><Archive :size="17" /> Ver patrimônios</RouterLink></div>
  <form class="panel filter-panel" @submit.prevent="load">
    <AssetFilters v-model="filters" :references="references" />
    <button class="button secondary" :disabled="loading"><SlidersHorizontal :size="16" /> Aplicar filtros</button>
  </form>
  <p v-if="loading" class="panel empty" role="status">Carregando indicadores…</p>
  <p v-else-if="error" class="panel error" role="alert">{{ error }}</p>
  <template v-else-if="data">
    <div class="cards">
      <article class="panel metric"><span class="metric-icon"><Archive :size="19" /></span><h2>Total de patrimônios</h2><strong>{{ number.format(data.total) }}</strong><p>Bens no recorte</p></article>
      <article class="panel metric"><span class="metric-icon"><Banknote :size="20" /></span><h2>Valor de aquisição</h2><strong>{{ money(data.valor_aquisicao) }}</strong><p>{{ number.format(data.sem_valor) }} bens sem valor informado</p></article>
      <article class="panel metric"><span class="metric-icon"><Layers3 :size="20" /></span><h2>Categorias</h2><strong>{{ number.format(data.categorias) }}</strong><p>Categorias com bens no recorte</p></article>
      <article class="panel metric"><span class="metric-icon"><Building2 :size="19" /></span><h2>Setores</h2><strong>{{ number.format(data.setores) }}</strong><p>Setores com bens no recorte</p></article>
    </div>
    <div class="charts-grid">
      <ChartPanel v-for="group in groups" :key="group.key" :title="group.title" :subtitle="group.subtitle" :points="data.distribuicoes[group.key]" :kind="group.kind">
        <template #group="{ point }">
          <RouterLink v-if="point.chave != null" :to="assetsFor(group.field, point)">{{ point.nome }}</RouterLink>
          <span v-else>{{ point.nome }}</span>
        </template>
      </ChartPanel>
      <ChartPanel title="Evolução dos cadastros" subtitle="Bens cadastrados por mês" :points="data.evolucao" kind="line" />
      <ChartPanel title="Situação de descarte" subtitle="Bens com situação Descartado na ficha atual" :points="disposalPoints" kind="pie" />
      <section class="activity-panel">
        <div class="activity-tabs" aria-label="Indicador de atividade">
          <button v-for="(label, key) in activityMetrics" :key="key" type="button" class="button secondary"
            :aria-pressed="activityMetric === key" @click="activityMetric = key">{{ label }}</button>
        </div>
        <ChartPanel :title="'Atividade da equipe · ' + activityMetrics[activityMetric]" subtitle="Totais mensais da equipe em todos os setores" :points="activityPoints" kind="line" unit="registros" />
      </section>
      <article class="panel methodology">
        <h2>Metodologia</h2>
        <p>As contagens usam as fichas no recorte selecionado. Os percentuais têm como denominador o total de bens, incluindo fichas sem classificação.</p>
        <p>O valor de aquisição soma os valores informados na ficha. Valores ausentes são contabilizados à parte. As séries mensais usam o horário de Fortaleza. O descarte representa a situação cadastral atual. A atividade considera toda a equipe. As planilhas são contadas a partir do início do registro de lotes.</p>
      </article>
    </div>
  </template>
</template>
