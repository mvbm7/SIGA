<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, query } from '../services/api'
import { useSession } from '../stores/session'
import type { AssetInput, References } from '../types'

type RecordView = AssetInput & { id: number }
interface Pair {
  id: number; assinatura: string; status: string; confianca: string; criterio: string; motivos: string[]
  identificada_em: string; bens: [RecordView, RecordView]
}
interface Review { id: number; acao: string; autor: string | null; ocorrido_em: string; justificativa: string; evidencia: { bem_id?: number; versao?: number } }
const statuses: Record<string, string> = {
  PENDENTE: 'Pendente', CONFIRMADA: 'Confirmada', DISTINTOS: 'Bens distintos',
  CORRIGIDA: 'Corrigida', SEM_EVIDENCIA: 'Sem evidência após edição', REAVALIADA: 'Reavaliada',
}
const criteria: Record<string, string> = {
  SERIE_IGUAL: 'Série idêntica', SERIE_PROXIMA: 'Série semelhante', DADOS_COINCIDENTES: 'Dados coincidentes',
}
const confidence: Record<string, string> = { ALTA: 'Alta', MEDIA: 'Média', BAIXA: 'Baixa' }
const fields = {
  nome: 'Nome', numero_patrimonio: 'Número patrimonial', descricao: 'Descrição', fabricante: 'Fabricante', modelo: 'Modelo',
  numero_serie: 'Número de série', categoria_id: 'Categoria', data_aquisicao: 'Data de aquisição',
  valor_aquisicao: 'Valor de aquisição', predio_id: 'Prédio', setor_id: 'Setor', sala_id: 'Sala',
} satisfies Partial<Record<keyof AssetInput, string>>
const keys = Object.keys(fields) as (keyof typeof fields)[]
const route = useRoute()
const router = useRouter()
const session = useSession()
const filters = ref({ q: '', status: '', confianca: '', criterio: '', lote: '' })
const pairs = ref<Pair[]>([])
const current = ref<Pair & { revisoes: Review[] }>()
const references = ref<References>()
const page = ref(1)
const total = ref(0)
const error = ref('')
const busy = ref(false)
const notes = ref('')
const action = ref('CONFIRMADA')
let request = 0
const format = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Fortaleza' })

function display(record: RecordView, key: keyof typeof fields) {
  const value = record[key]
  if (value == null || value === '') return 'Não informado'
  if (key === 'categoria_id' || key === 'predio_id' || key === 'setor_id' || key === 'sala_id')
    return references.value?.[key].find(item => item.id === value)?.nome ?? String(value)
  return String(value)
}
async function load(next = 1) {
  const generation = ++request
  busy.value = true
  error.value = ''
  try {
    const id = typeof route.query.suspeita === 'string' ? route.query.suspeita : ''
    if (id) {
      const result = await api<Pair & { revisoes: Review[] }>('/duplicidades/' + encodeURIComponent(id))
      if (generation !== request) return
      current.value = result
      action.value = result.status === 'CONFIRMADA' ? 'DISTINTOS' : 'CONFIRMADA'
      references.value ??= await api<References>('/referencias')
      return
    }
    current.value = undefined
    const data = await api<{ itens: Pair[]; total: number }>('/duplicidades?' + query({ ...filters.value, pagina: next }))
    if (generation !== request) return
    page.value = next
    pairs.value = data.itens
    total.value = data.total
  } catch (issue) {
    if (generation === request) error.value = (issue as Error).message
  } finally { if (generation === request) busy.value = false }
}
watch(() => route.query, () => {
  for (const key of Object.keys(filters.value) as (keyof typeof filters.value)[]) {
    const value = route.query[key]
    filters.value[key] = typeof value === 'string' ? value : ''
  }
  notes.value = ''
  void load()
}, { immediate: true })
async function applyFilters() {
  const target = { name: 'duplicates', query: { ...filters.value } }
  if (router.resolve(target).fullPath === route.fullPath) await load()
  else await router.replace(target)
}
async function review() {
  if (!current.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    await api('/duplicidades/' + current.value.id, {
      method: 'PUT', body: JSON.stringify({ decisao: action.value, justificativa: notes.value.trim(), assinatura: current.value.assinatura }),
    })
    notes.value = ''
    await load()
  } catch (issue) { error.value = (issue as Error).message }
  finally { busy.value = false }
}
</script>

<template>
  <div class="page-heading"><div><h1>Revisão de duplicidades</h1><p>Compare as fichas e consulte a evidência de cada suspeita.</p></div>
    <RouterLink v-if="route.query.suspeita" class="button secondary" :to="{ name: 'duplicates', query: { ...filters } }">Voltar à lista</RouterLink>
    <RouterLink v-else class="button secondary" :to="{ name: 'assets' }">Patrimônios</RouterLink>
  </div>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-if="busy" role="status">Carregando…</p>
  <template v-if="route.query.suspeita && current">
    <section class="panel stack mb-5">
      <h2>Suspeita #{{ current.id }} · {{ statuses[current.status] }}</h2>
      <p>Confiança {{ confidence[current.confianca] }} · {{ format.format(new Date(current.identificada_em)) }}</p>
      <p>{{ current.motivos.join(' · ') }}</p>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Comparação de fichas"><table>
        <thead><tr><th scope="col">Campo</th><th v-for="bem in current.bens" :key="bem.id" scope="col">
          <RouterLink :to="{ name: 'detail', params: { id: bem.id } }">{{ bem.numero_patrimonio }}</RouterLink>
          · <RouterLink :to="{ name: 'edit', params: { id: bem.id } }">Editar</RouterLink>
        </th><th scope="col">Comparação</th></tr></thead>
        <tbody><tr v-for="key in keys" :key="key">
          <th scope="row">{{ fields[key] }}</th><td v-for="bem in current.bens" :key="bem.id">{{ display(bem, key) }}</td>
          <td :class="current.bens[0][key] === current.bens[1][key] ? 'muted' : 'duplicate-difference'">
            {{ current.bens[0][key] == null && current.bens[1][key] == null ? 'Sem dados' : current.bens[0][key] === current.bens[1][key] ? 'Igual' : 'Divergente' }}
          </td>
        </tr></tbody>
      </table></div>
      <form v-if="session.user?.perfil === 'TITULAR' && ['PENDENTE', 'CONFIRMADA'].includes(current.status)"
        class="stack" @submit.prevent="review">
        <label>Decisão<select v-model="action">
          <option value="CONFIRMADA" :disabled="current.status === 'CONFIRMADA'">Confirmar duplicidade para tratamento</option>
          <option value="DISTINTOS">Registrar que os bens são distintos</option>
        </select></label>
        <label>Justificativa<textarea v-model="notes" required minlength="5" maxlength="2000"></textarea></label>
        <button type="submit" class="button primary" :disabled="busy || action === current.status">Registrar decisão</button>
      </form>
    </section>
    <section class="panel stack">
      <h2>Histórico de revisão</h2>
      <p v-if="!current.revisoes.length">Nenhuma revisão registrada.</p>
      <ul v-else class="stack"><li v-for="revision in current.revisoes" :key="revision.id">
        <strong>{{ statuses[revision.acao] }}</strong> · {{ revision.autor ?? 'Verificação do sistema' }} · {{ format.format(new Date(revision.ocorrido_em)) }}
        <p>{{ revision.justificativa }}</p>
        <RouterLink v-if="revision.evidencia.bem_id" :to="{ name: 'history', query: { bem: revision.evidencia.bem_id } }">Ver histórico da ficha</RouterLink>
      </li></ul>
    </section>
  </template>
  <template v-else-if="!route.query.suspeita">
    <p v-if="filters.lote" class="notice">Lote de importação #{{ filters.lote }}
      · <RouterLink :to="{ name: 'duplicates' }">Ver todos os lotes</RouterLink>
    </p>
    <form class="panel filter-panel" @submit.prevent="applyFilters">
      <div class="filter-grid">
        <label>Pesquisar bem<input v-model="filters.q" maxlength="160"></label>
        <label>Status<select v-model="filters.status"><option value="">Todos</option><option value="ATIVAS">Ativas</option><option value="REVISADAS">Revisadas</option>
          <option v-for="(label, key) in statuses" v-show="key !== 'REAVALIADA'" :key="key" :value="key">{{ label }}</option>
        </select></label>
        <label>Confiança<select v-model="filters.confianca"><option value="">Todas</option>
          <option v-for="(label, key) in confidence" :key="key" :value="key">{{ label }}</option>
        </select></label>
        <label>Critério<select v-model="filters.criterio"><option value="">Todos</option>
          <option v-for="(label, key) in criteria" :key="key" :value="key">{{ label }}</option>
        </select></label>
      </div>
      <button class="button secondary" :disabled="busy">Aplicar filtros</button>
    </form>
    <section class="panel stack">
      <p v-if="!pairs.length && !busy">Nenhuma suspeita encontrada.</p>
      <ul v-if="pairs.length" class="overview-list">
        <li v-for="pair in pairs" :key="pair.id"><RouterLink class="overview-link" :to="{ name: 'duplicates', query: { ...filters, suspeita: pair.id } }">
          <span><strong>{{ pair.bens.map(bem => bem.numero_patrimonio + ' · ' + bem.nome).join(' / ') }}</strong>
            <small>{{ criteria[pair.criterio] }} · {{ confidence[pair.confianca] }} · {{ statuses[pair.status] }} · {{ format.format(new Date(pair.identificada_em)) }}</small></span>
        </RouterLink></li>
      </ul>
      <div v-if="total > 15" class="pagination">
        <button type="button" class="button secondary" :disabled="busy || page <= 1" @click="load(page - 1)">Anterior</button>
        <span>Página {{ page }}</span>
        <button type="button" class="button secondary" :disabled="busy || page * 15 >= total" @click="load(page + 1)">Próxima</button>
      </div>
    </section>
  </template>
</template>
