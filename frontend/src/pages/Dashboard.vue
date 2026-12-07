<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { SlidersHorizontal } from '@lucide/vue'
import AssetFilters from '../components/AssetFilters.vue'
import ChartPanel from '../components/ChartPanel.vue'
import PatrimonySummary from '../components/PatrimonySummary.vue'
import { money, number, sectorLabel } from '../services/format'
import { api, query } from '../services/api'
import type { Dashboard, Point, References, TeamMonth } from '../types'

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
const conservationColors = new Map<string, Point['cor']>([
  ['bom', 'conservacao-bom'],
  ['regular', 'conservacao-regular'],
  ['ruim', 'conservacao-ruim'],
  ['não informado', 'conservacao-ausente'],
])
const conservationOrder = [...conservationColors.values()]
function conservationPosition(color: Point['cor']) {
  const position = conservationOrder.indexOf(color)
  return position === -1 ? conservationOrder.length : position
}
const distributions = computed(() => {
  const groups = data.value?.distribuicoes
  if (!groups) return undefined
  return {
    ...groups,
    conservacao: groups.conservacao.map(point => ({
      ...point,
      cor: point.ausente ? 'conservacao-ausente' : conservationColors.get(point.nome.trim().toLocaleLowerCase('pt-BR')),
    })).sort((first, second) => conservationPosition(first.cor) - conservationPosition(second.cor)),
  }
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
type Metric = 'total' | 'value' | 'categories' | 'sectors'
type DetailKey = Metric | typeof groups[number]['key'] | 'evolution' | 'disposal' | 'activity'
interface Detail {
  title: string
  method: string
  facts?: [string, string][]
  points?: Point[]
  field?: string
  column?: string
  unit?: string
}
const openKey = ref<DetailKey>()
const dialog = ref<HTMLDialogElement>()
let trigger: HTMLElement | null = null
const detail = computed<Detail | null>(() => {
  const current = data.value
  const key = openKey.value
  if (!current || !key) return null
  const total = number.format(current.total)
  const group = groups.find(item => item.key === key)
  if (group) return { title: group.title,
    method: 'O percentual de cada grupo usa o total de bens do recorte, incluindo os registros sem classificação.',
    points: distributions.value?.[group.key], field: group.field }
  switch (key) {
    case 'total':
      return { title: 'Total de patrimônios', method: 'Conta as fichas patrimoniais que correspondem aos filtros aplicados.',
        facts: [['Bens no recorte', total], ['Descartados na ficha atual', number.format(current.descartados)],
          ['Demais situações', number.format(current.total - current.descartados)]], points: disposalPoints.value, column: 'Situação' }
    case 'value':
      return { title: 'Valor de aquisição', method: 'Soma os valores de aquisição informados nas fichas do recorte.',
        facts: [['Valor de aquisição', money(current.valor_aquisicao)], ['Bens com valor', number.format(current.total - current.sem_valor)],
          ['Bens sem valor', number.format(current.sem_valor)], ['Bens no recorte', total]] }
    case 'categories':
    case 'sectors': {
      const isCategory = key === 'categories'
      return { title: isCategory ? 'Categorias' : 'Setores',
        method: isCategory ? 'Conta as categorias com pelo menos um bem no recorte.' : 'Conta os setores com pelo menos um bem no recorte.',
        facts: [[isCategory ? 'Categorias com bens' : 'Setores com bens', number.format(isCategory ? current.categorias : current.setores)],
          [isCategory ? 'Bens sem categoria' : 'Bens sem setor',
            number.format(current.distribuicoes[isCategory ? 'categorias' : 'setores'].find(point => point.ausente)?.total ?? 0)]],
        points: current.distribuicoes[isCategory ? 'categorias' : 'setores'], field: isCategory ? 'categoria_id' : 'setor_id' }
    }
    case 'evolution':
      return { title: 'Evolução dos cadastros', method: 'Agrupa as fichas do recorte pelo mês de criação, no horário de Fortaleza.',
        column: 'Mês', points: current.evolucao }
    case 'disposal':
      return { title: 'Situação de descarte', method: 'Classifica o bem pela situação cadastrada na ficha atual.',
        column: 'Situação', points: disposalPoints.value }
    case 'activity':
      return { title: 'Atividade da equipe · ' + activityMetrics[activityMetric.value],
        method: 'Agrupa os registros mensais da equipe em todos os setores, no horário de Fortaleza.',
        column: 'Mês', points: activityPoints.value, unit: 'Registros' }
  }
  return null
})
const hasPercent = computed(() => detail.value?.points?.some(point => point.percentual !== undefined))
const scope = computed(() => {
  const current = applied.value
  const sector = references.value?.setor_id.find(item => String(item.id) === current.setor_id)
  return [
    references.value?.categoria_id.find(item => String(item.id) === current.categoria_id)?.nome,
    sector && sectorLabel(sector, references.value?.predio_id),
    references.value?.predio_id.find(item => String(item.id) === current.predio_id)?.nome,
    current.estado_conservacao,
  ].filter(Boolean).join(' · ')
})
function pointName(field: string | undefined, point: Point) {
  const sector = field === 'setor_id' && references.value?.setor_id.find(item => item.id === point.chave)
  return sector ? sectorLabel(sector, references.value?.predio_id) : point.nome
}
async function showDetail(key: DetailKey, element: HTMLElement) {
  trigger = element
  openKey.value = key
  await nextTick()
  if (dialog.value && !dialog.value.open) dialog.value.showModal()
}
function afterClose() {
  openKey.value = undefined
  trigger?.focus()
  trigger = null
}
onMounted(load)
</script>

<template>
  <div class="page-heading"><div><h1>Relatórios e indicadores</h1><p>Indicadores do patrimônio institucional.</p></div>
    <div v-if="data && !loading" class="report-actions">
      <a class="button secondary" :href="'/api/relatorios/patrimonio/pdf?' + reportQuery">Baixar PDF</a>
      <a class="button primary" :href="'/api/relatorios/patrimonio/xlsx?' + reportQuery">Baixar Excel</a>
    </div>
  </div>
  <form class="panel filter-panel" @submit.prevent="load">
    <AssetFilters v-model="filters" :references="references" />
    <button class="button secondary" :disabled="loading"><SlidersHorizontal :size="16" /> Aplicar filtros</button>
  </form>
  <p v-if="loading" class="panel empty" role="status">Carregando indicadores…</p>
  <p v-else-if="error" class="panel error" role="alert">{{ error }}</p>
  <template v-if="data">
    <PatrimonySummary :data="data" interactive @details="(key, event) => showDetail(key, event.currentTarget as HTMLElement)" />
    <div class="charts-grid">
      <ChartPanel v-for="group in groups" :key="group.key" :title="group.title" :subtitle="group.subtitle"
        :points="distributions?.[group.key] ?? []" :kind="group.kind" modal-details @details="showDetail(group.key, $event)" />
      <ChartPanel title="Evolução dos cadastros" subtitle="Bens cadastrados por mês" :points="data.evolucao" kind="line"
        modal-details @details="showDetail('evolution', $event)" />
      <ChartPanel title="Situação de descarte" subtitle="Bens com situação Descartado na ficha atual" :points="disposalPoints" kind="pie"
        modal-details @details="showDetail('disposal', $event)" />
      <section class="activity-panel">
        <div class="activity-tabs" aria-label="Indicador de atividade">
          <button v-for="(label, key) in activityMetrics" :key="key" type="button" class="button secondary"
            :aria-pressed="activityMetric === key" @click="activityMetric = key">{{ label }}</button>
        </div>
        <ChartPanel :title="'Atividade da equipe · ' + activityMetrics[activityMetric]" subtitle="Totais mensais da equipe em todos os setores" :points="activityPoints" kind="line" unit="registros"
          modal-details @details="showDetail('activity', $event)" />
      </section>
      <article class="panel methodology">
        <h2>Metodologia</h2>
        <p>As contagens usam as fichas no recorte selecionado. Os percentuais têm como denominador o total de bens, incluindo fichas sem classificação.</p>
        <p>O valor de aquisição soma os valores informados na ficha. Valores ausentes são contabilizados à parte. As séries mensais usam o horário de Fortaleza. O descarte representa a situação cadastral atual. A atividade considera toda a equipe. As planilhas são contadas a partir do início do registro de lotes.</p>
      </article>
    </div>
  </template>
  <Teleport to="body">
    <dialog ref="dialog" class="panel report-dialog" aria-labelledby="report-detail-title" @close="afterClose">
      <div v-if="detail" class="stack">
        <header class="report-detail-header">
          <h2 id="report-detail-title">{{ detail.title }}</h2>
          <button type="button" class="button secondary" autofocus @click="dialog?.close()">Fechar</button>
        </header>
        <p>{{ detail.method }}</p>
        <p class="muted">{{ openKey === 'activity' ? 'Recorte: toda a equipe' : 'Recorte: ' + (scope || 'todos os patrimônios') }}</p>
        <dl v-if="detail.facts" class="report-facts">
          <div v-for="[label, value] in detail.facts" :key="label"><dt>{{ label }}</dt><dd>{{ value }}</dd></div>
        </dl>
        <p v-if="detail.points && !detail.points.length">Sem dados para este recorte.</p>
        <div v-else-if="detail.points" class="table-wrap" tabindex="0" aria-label="Dados detalhados">
          <table>
            <thead><tr><th scope="col">{{ detail.column ?? 'Grupo' }}</th><th scope="col">{{ detail.unit ?? 'Bens' }}</th>
              <th v-if="hasPercent" scope="col">Percentual</th></tr></thead>
            <tbody>
              <tr v-for="point in detail.points" :key="point.chave ?? point.nome">
                <th scope="row">
                  <RouterLink v-if="detail.field && point.chave != null" :to="assetsFor(detail.field, point)"
                    @click="dialog?.close()">{{ pointName(detail.field, point) }}</RouterLink>
                  <template v-else>{{ pointName(detail.field, point) }}</template>
                </th>
                <td>{{ number.format(point.total) }}</td>
                <td v-if="hasPercent">{{ point.percentual === undefined ? '—' : number.format(point.percentual) + '%' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </dialog>
  </Teleport>
</template>


<style scoped>
.report-dialog { width: min(calc(100% - 2rem), 46rem); max-height: 85dvh; margin: auto; overflow: auto; color: var(--ink); }
.report-dialog::backdrop { background: rgb(15 23 42 / 68%); }
.report-detail-header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: .75rem; }
.report-facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 10rem), 1fr)); gap: .75rem; }
.report-facts div { border: 1px solid var(--border); border-radius: var(--small-radius); padding: .75rem; }
.report-facts dt { color: var(--muted); }
.report-facts dd { font-size: 1.125rem; font-weight: 700; overflow-wrap: anywhere; }
</style>
