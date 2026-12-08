<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, query } from '../services/api'
import { profileCharts, useProfilePreferences } from '../stores/profilePreferences'
import { number, sectorLabel } from '../services/format'
import type { Point, References } from '../types'
import ChartPanel from './ChartPanel.vue'

interface Metrics {
  inicio: string; fim: string; patrimonio: Record<string, number>; origens: Record<string, Record<string, number>>
  bens_estoque: number; operacoes: number; anterior: number; evolucao: Point[]; evolucao_estoque: Point[]
  distribuicoes: Record<string, Point[]>; contribuicoes: { tipo: string; situacao: string; total: number }[]
}
defineProps<{ overview?: boolean }>()
const prefs = useProfilePreferences()
const route = useRoute()
const result = ref<Metrics>()
const references = ref<References>()
const periods = { hoje: 'Hoje', semana: 'Esta semana', mes: 'Este mês', '30': 'Últimos 30 dias',
  '90': 'Últimos 90 dias', ano: 'Este ano', personalizado: 'Personalizado' }
const filters = ref({ periodo: 'mes', inicio: '', fim: '', categoria_id: '', setor_id: '', predio_id: '', tipo: '', situacao: '' })
const applied = ref({ ...filters.value })
const savedName = ref('')
const busy = ref(false)
const error = ref('')
const notice = ref('')
const patrimony = { cadastrados: 'Bens cadastrados', atualizados: 'Bens atualizados', categorias: 'Categorias trabalhadas', setores: 'Setores atendidos' }
const metrics = computed(() => {
  const data = result.value
  if (!data) return []
  return [
    ...Object.entries(patrimony).map(([key, nome]) => ({ nome, total: data.patrimonio[key] ?? 0,
      source: 'patrimonio', action: key === 'cadastrados' ? 'INCLUSAO' : key === 'atualizados' ? 'EDICAO' : '' })),
    ...Object.entries({ ENTRADA: 'Entradas registradas', SAIDA: 'Saídas registradas', RESERVA: 'Reservas solicitadas',
      CONFIRMAR: 'Operações de estoque confirmadas' }).map(([action, nome]) => ({
      nome, total: data.origens.estoque[action] ?? 0, source: 'estoque', action,
    })),
    { nome: 'Bens em operações de estoque', total: data.bens_estoque, source: 'estoque', action: '' },
    ...Object.entries({ CONFIRMADA: 'Duplicidades confirmadas', CORRIGIDA: 'Duplicidades corrigidas' }).map(([action, nome]) => ({
      nome, total: data.origens.duplicidades[action] ?? 0, source: 'duplicidades', action,
    })),
    ...(data.origens.auditoria ? [
      { nome: 'Auditorias concluídas', total: data.origens.auditoria.CONCLUSAO ?? 0, source: 'auditoria', action: 'CONCLUSAO' },
      { nome: 'Auditorias abertas', total: data.origens.auditoria.ABERTURA ?? 0, source: 'auditoria', action: 'ABERTURA' },
      { nome: 'Conferências de auditoria', total: data.origens.auditoria.CONFERENCIA ?? 0, source: 'auditoria', action: 'CONFERENCIA' },
    ] : []),
  ]
})
const contributions = computed(() => (result.value?.contribuicoes ?? []).map(item => ({
  nome: (item.tipo === 'COMPLEMENTACAO' ? 'Complementação' : 'Cadastro completo') + ' · ' + item.situacao.toLowerCase(),
  total: item.total,
})))
const labelDate = (value: string) => value.split('-').reverse().join('/')

async function load() {
  busy.value = true
  error.value = ''
  try {
    references.value ??= await api<References>('/referencias')
    const requested = { ...filters.value }
    result.value = await api('/usuarios/me/desempenho?' + query(requested))
    applied.value = requested
  } catch (issue) { error.value = (issue as Error).message }
  finally { busy.value = false }
}
async function saveFilter() {
  const form = filters.value
  if (!savedName.value.trim()) return
  try {
    await prefs.save({ ...prefs.values, filtros: [...prefs.values.filtros, {
      id: Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join(''),
      nome: savedName.value.trim(), periodo: form.periodo,
      inicio: form.periodo === 'personalizado' ? form.inicio || null : null,
      fim: form.periodo === 'personalizado' ? form.fim || null : null,
      tipo: form.tipo || null, situacao: form.situacao || null,
      categoria_id: Number(form.categoria_id) || null, predio_id: Number(form.predio_id) || null,
      setor_id: Number(form.setor_id) || null,
    }] })
    savedName.value = ''
    notice.value = 'Filtro guardado.'
  } catch (issue) { error.value = (issue as Error).message }
}
async function removeFilter(id: string) {
  try { await prefs.save({ ...prefs.values, filtros: prefs.values.filtros.filter(item => item.id !== id) }) }
  catch (issue) { error.value = (issue as Error).message }
}
function applyFilter(id: string) {
  const item = prefs.values.filtros.find(filter => filter.id === id)
  if (!item) return
  filters.value = { periodo: item.periodo, inicio: item.inicio ?? '', fim: item.fim ?? '', categoria_id: String(item.categoria_id ?? ''),
    predio_id: String(item.predio_id ?? ''), setor_id: String(item.setor_id ?? ''), tipo: item.tipo ?? '', situacao: item.situacao ?? '' }
  void load()
}
onMounted(load)
</script>

<template>
  <section class="panel stack">
    <h2>{{ overview ? 'Minhas contribuições neste mês' : 'Desempenho individual' }}</h2>
    <form v-if="!overview" class="stack" @submit.prevent="load">
      <div class="form-grid">
        <label>Período<select v-model="filters.periodo"><option v-for="(label, id) in periods" :key="id" :value="id">{{ label }}</option></select></label>
        <template v-if="filters.periodo === 'personalizado'">
          <label>Início<input v-model="filters.inicio" type="date" required></label>
          <label>Fim<input v-model="filters.fim" type="date" required></label>
        </template>
        <label>Categoria patrimonial<select v-model="filters.categoria_id"><option value="">Todas</option><option v-for="item in references?.categoria_id" :key="item.id" :value="String(item.id)">{{ item.nome }}</option></select></label>
        <label>Prédio<select v-model="filters.predio_id"><option value="">Todos</option><option v-for="item in references?.predio_id" :key="item.id" :value="String(item.id)">{{ item.nome }}</option></select></label>
        <label>Setor<select v-model="filters.setor_id"><option value="">Todos</option><option v-for="item in references?.setor_id" :key="item.id" :value="String(item.id)">{{ sectorLabel(item, references?.predio_id) }}</option></select></label>
        <label>Evento patrimonial<select v-model="filters.tipo"><option value="">Todos</option><option value="INCLUSAO">Cadastro</option><option value="EDICAO">Edição</option></select></label>
        <label>Situação da contribuição com XP<select v-model="filters.situacao"><option value="">Todas</option><option v-for="key in ['VALIDADA','PENDENTE','REJEITADA','INVALIDADA']" :key="key" :value="key">{{ key.toLowerCase() }}</option></select></label>
      </div>
      <div><button class="button primary" :disabled="busy">Aplicar filtros</button></div>
    </form>
    <details v-if="!overview">
      <summary>Filtros salvos</summary>
      <div v-if="prefs.values.filtros.length < 12" class="actions">
        <label>Nome do filtro<input v-model.trim="savedName" maxlength="160"></label>
        <button class="button secondary" :disabled="!savedName" @click="saveFilter">Guardar filtro</button>
      </div>
      <ul>
        <li v-for="item in prefs.values.filtros" :key="item.id" class="actions">
          <button class="button secondary" @click="applyFilter(item.id)">{{ item.nome }}</button>
          <button class="button secondary" :aria-label="'Remover filtro ' + item.nome" @click="removeFilter(item.id)">Remover</button>
        </li>
      </ul>
      <p v-if="notice" role="status">{{ notice }}</p>
    </details>
    <p v-if="busy" role="status">Carregando indicadores…</p>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <template v-if="result">
      <p>Período de {{ labelDate(result.inicio) }} a {{ labelDate(result.fim) }} · horário de Fortaleza</p>
      <div class="cards">
        <RouterLink v-for="metric in metrics" :key="metric.nome" class="panel metric overview-link profile-metric"
          :title="'Consultar eventos de ' + metric.nome.toLowerCase()"
          :to="{ name: 'profile', query: { aba: 'atividades', origem: metric.source, acao: metric.action || undefined,
            inicio: result.inicio, fim: result.fim, categoria_id: applied.categoria_id || undefined,
            predio_id: applied.predio_id || undefined, setor_id: applied.setor_id || undefined } }">
          <h3>{{ metric.nome }}</h3><strong>{{ number.format(metric.total) }}</strong>
        </RouterLink>
      </div>
      <details><summary>Como os indicadores são calculados</summary>
        <p>Cadastros e atualizações contam bens distintos em cada grupo. Uma mesma ficha pode aparecer nas duas contagens. Setores e categorias usam a classificação na revisão registrada.</p>
        <p>Filtros de localização e tipo aplicam-se ao cadastro patrimonial. Estoque, revisões de duplicidades e auditoria usam o período e a autoria no módulo. A situação filtra somente as contribuições de XP.</p>
        <p>Os totais descrevem operações e bens envolvidos. Consulte as atividades para verificar os registros de origem.</p>
      </details>
      <template v-if="!overview">
        <p>{{ number.format(result.operacoes) }} operações cadastrais neste recorte · {{ number.format(result.anterior) }} no período anterior equivalente</p>
        <label>Visualização
          <select :value="String(route.query.grafico ?? '')" @change="$router.replace({ name: 'profile', query: { aba: 'desempenho', grafico: ($event.target as HTMLSelectElement).value || undefined } })">
            <option value="">Todos os gráficos</option><option v-for="(label, key) in profileCharts" :key="key" :value="key">{{ label }}</option>
          </select>
        </label>
        <div class="charts-grid">
          <ChartPanel v-if="!route.query.grafico || route.query.grafico === 'evolucao'" title="Evolução cadastral"
            subtitle="Eventos próprios por data no período" kind="line" :points="result.evolucao" unit="operações" />
          <ChartPanel v-if="!route.query.grafico || route.query.grafico === 'evolucao_estoque'" title="Evolução de estoque"
            subtitle="Registros operacionais próprios por data" kind="line" :points="result.evolucao_estoque" unit="registros" />
          <template v-for="(points, key) in result.distribuicoes" :key="key">
            <ChartPanel v-if="!route.query.grafico || route.query.grafico === key" :title="'Atividade por ' + key"
              subtitle="Classificação na revisão patrimonial" kind="horizontal" :points="points" unit="operações" />
          </template>
          <ChartPanel v-if="(contributions.length && !route.query.grafico) || route.query.grafico === 'contribuicoes'"
            title="Contribuições de XP" subtitle="Tipo e situação no programa Conquistas" kind="horizontal" :points="contributions" unit="contribuições" />
        </div>
      </template>
    </template>
  </section>
</template>

<style scoped>
.profile-metric {
  justify-content: space-between;
}
.profile-metric h3 {
  min-inline-size: 0;
}
.profile-metric strong {
  flex: 0 0 auto;
  max-inline-size: 45%;
  margin-block-start: 0;
  text-align: end;
  font-variant-numeric: tabular-nums;
}
</style>
