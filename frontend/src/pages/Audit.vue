<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, query } from '../services/api'
import { sectorLabel } from '../services/format'
import { useSession } from '../stores/session'
import type { Asset, References } from '../types'

interface Session { id: number; titulo: string; status: string; titular_id: number; encerrada_em: string | null }
interface Approval { autor_id: number; aprovada_em: string }
interface Item { bem_id: number; numero: string; nome: string; status: string; divergencia: string | null; observacao: string | null }
const labels: Record<string, string> = { ABERTA: 'Aberta', CONCLUIDA: 'Concluída', INCOMPLETO: 'Incompleto', PENDENTE: 'Pendente', ENCONTRADO: 'Encontrado', NAO_ENCONTRADO: 'Não encontrado' }
const user = useSession()
const route = useRoute()
const list = ref<Session[]>([])
const total = ref(0)
const page = ref(1)
const current = ref<(Session & { itens: Item[]; inspecao: Approval | null })>()
const detailTarget = ref<number>()
const setup = ref(false)
const title = ref('')
const references = ref<References>()
const filters = ref({ q: '', predio_id: '', setor_id: '' })
const appliedFilters = ref({ ...filters.value })
const assetPage = ref(1)
const assetTotal = ref(0)
const assetLimit = 30
const assets = ref<Asset[]>([])
const selected = ref<Asset[]>([])
const editing = ref<Item>()
const result = ref('ENCONTRADO')
const divergence = ref('')
const notes = ref('')
const incomplete = ref(false)
const busy = ref(false)
const error = ref('')
const auditTones: Record<string, string> = {
  ENCONTRADO: 'success', NAO_ENCONTRADO: 'danger', CONCLUIDA: 'success',
  PENDENTE: 'warning', INCOMPLETO: 'warning', ABERTA: 'info',
}
const pending = computed(() => current.value?.itens.some(item => item.status === 'PENDENTE'))
async function run(operation: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try { await operation() } catch (issue) { error.value = (issue as Error).message }
  finally { busy.value = false }
}
async function load(next = 1) {
  await run(async () => {
    const data = await api<{ itens: Session[]; total: number }>('/auditorias?' + query({ pagina: next }))
    list.value = data.itens
    total.value = data.total
    page.value = next
    current.value = undefined
    detailTarget.value = undefined
    setup.value = false
    editing.value = undefined
  })
}
async function detail(id: number) {
  detailTarget.value = id
  setup.value = false
  current.value = undefined
  current.value = await api('/auditorias/' + id)
  detailTarget.value = undefined
  editing.value = undefined
  incomplete.value = false
}
async function retryDetail() {
  if (detailTarget.value !== undefined) await detail(detailTarget.value)
}
async function find(next = 1, apply = true) {
  const requested = apply ? { ...filters.value } : appliedFilters.value
  const data = await api<{ itens: Asset[]; total: number }>('/bens?' + query({
    ...requested, pagina: next, limite: assetLimit,
  }))
  appliedFilters.value = requested
  assets.value = data.itens
  assetTotal.value = data.total
  assetPage.value = next
}
async function startSetup() {
  references.value ??= await api<References>('/referencias')
  await find()
  setup.value = true
}
function toggle(asset: Asset) {
  if (selected.value.some(item => item.id === asset.id)) selected.value = selected.value.filter(item => item.id !== asset.id)
  else selected.value = [...selected.value, asset]
}
async function open() {
  const session = await api<Session>('/auditorias', {
    method: 'POST', body: JSON.stringify({ titulo: title.value, bens: selected.value.map(item => item.id) }),
  })
  setup.value = false
  selected.value = []
  title.value = ''
  await detail(session.id)
}
function edit(item: Item) {
  editing.value = item
  result.value = item.status === 'NAO_ENCONTRADO' ? item.status : 'ENCONTRADO'
  divergence.value = item.divergencia ?? ''
  notes.value = item.observacao ?? ''
}
async function save() {
  if (!current.value || !editing.value) return
  await api('/auditorias/' + current.value.id + '/itens/' + editing.value.bem_id, {
    method: 'PUT', body: JSON.stringify({ status: result.value, divergencia: divergence.value || null, observacao: notes.value || null }),
  })
  await detail(current.value.id)
}
async function close() {
  if (!current.value) return
  await api('/auditorias/' + current.value.id + '/encerrar', {
    method: 'POST', body: JSON.stringify({ incompleto: incomplete.value }),
  })
  await detail(current.value.id)
}
async function actOnResult(action: 'reabrir' | 'inspecao/aprovar') {
  if (!current.value?.encerrada_em) return
  await api(`/auditorias/${current.value.id}/${action}`, {
    method: 'POST', body: JSON.stringify({ encerrada_em: current.value.encerrada_em }),
  })
  await detail(current.value.id)
}
const inspectionDate = computed(() => current.value?.inspecao
  ? new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
    .format(new Date(current.value.inspecao.aprovada_em))
  : '')
watch(() => route.query.sessao, value => {
  if (typeof value === 'string' && /^\d{1,10}$/.test(value)) void run(() => detail(Number(value)))
  else void load()
}, { immediate: true })
</script>

<template>
  <div class="page-heading"><div><h1>Auditoria patrimonial</h1><p>Abertura, conferência e encerramento de sessões.</p></div>
    <button v-if="!current && !setup && detailTarget === undefined" class="button primary" :disabled="busy" @click="run(startSetup)">Abrir sessão</button>
    <button v-else class="button secondary" :disabled="busy" @click="load()">Voltar às sessões</button>
  </div>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-if="busy" role="status">Processando…</p>
  <div v-if="setup" class="audit-setup">
    <form class="panel stack" @submit.prevent="run(find)">
      <label>Buscar bens para a conferência<input v-model="filters.q" :disabled="busy" maxlength="160" placeholder="Nome, patrimônio ou série"></label>
      <div class="form-grid">
        <label>Prédio<select v-model="filters.predio_id" :disabled="busy">
          <option value="">Todos os prédios</option>
          <option v-for="building in references?.predio_id" :key="building.id" :value="String(building.id)">{{ building.nome }}</option>
        </select></label>
        <label>Setor<select v-model="filters.setor_id" :disabled="busy">
          <option value="">Todos os setores</option>
          <option v-for="sector in references?.setor_id" :key="sector.id" :value="String(sector.id)">{{ sectorLabel(sector, references?.predio_id) }}</option>
        </select></label>
      </div>
      <button class="button secondary" :disabled="busy">Buscar</button>
      <div v-if="assets.length" class="audit-asset-list">
        <label v-for="asset in assets" :key="asset.id" class="audit-checkbox">
          <input type="checkbox" :checked="selected.some(item => item.id === asset.id)" @change="toggle(asset)">
          <span>{{ asset.numero_patrimonio }} · {{ asset.nome }}</span>
        </label>
      </div>
      <p v-else>Nenhum bem encontrado.</p>
      <div v-if="assetTotal > assetLimit" class="pagination">
        <button type="button" class="button secondary" :disabled="busy || assetPage === 1"
          @click="run(() => find(assetPage - 1, false))">Anterior</button>
        <span>Página {{ assetPage }} de {{ Math.ceil(assetTotal / assetLimit) }}</span>
        <button type="button" class="button secondary" :disabled="busy || assetPage * assetLimit >= assetTotal"
          @click="run(() => find(assetPage + 1, false))">Próxima</button>
      </div>
    </form>
    <form class="panel stack" @submit.prevent="run(open)">
      <label>Título da sessão<input v-model="title" maxlength="160" required></label>
      <p>{{ selected.length }} bens selecionados</p>
      <ul v-if="selected.length"><li v-for="asset in selected" :key="asset.id">{{ asset.numero_patrimonio }} · {{ asset.nome }} <button type="button" class="button secondary" @click="toggle(asset)">Remover</button></li></ul>
      <button class="button primary" :disabled="busy || !selected.length">Confirmar abertura</button>
    </form>
  </div>
  <template v-else-if="current">
    <section class="panel stack"><h2 class="status-heading">{{ current.titulo }} <span class="status-chip" :data-signal="auditTones[current.status]">{{ labels[current.status] }}</span></h2>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Bens em conferência"><table><thead><tr><th scope="col">Bem</th><th scope="col">Resultado</th><th scope="col">Divergência e observação</th><th scope="col">Ação</th></tr></thead>
        <tbody><tr v-for="item in current.itens" :key="item.bem_id"><td>{{ item.numero }} · {{ item.nome }}</td><td><span class="status-chip" :data-signal="auditTones[item.status]">{{ labels[item.status] }}</span></td><td>{{ [item.divergencia, item.observacao].filter(Boolean).join(' · ') }}</td>
          <td><button v-if="current.status === 'ABERTA'" class="button secondary" :disabled="busy" @click="edit(item)">Conferir</button></td></tr></tbody>
      </table></div>
      <form v-if="editing" class="stack" @submit.prevent="run(save)">
        <h2>Conferir {{ editing.nome }}</h2>
        <label>Resultado<select v-model="result"><option value="ENCONTRADO">Encontrado</option><option value="NAO_ENCONTRADO">Não encontrado</option></select></label>
        <label>Divergência<textarea v-model="divergence" maxlength="2000"></textarea></label>
        <label>Observação<textarea v-model="notes" maxlength="2000"></textarea></label>
        <button class="button primary" :disabled="busy">Salvar conferência</button>
      </form>
      <form v-if="current.status === 'ABERTA' && current.titular_id === user.user?.id" class="stack" @submit.prevent="run(close)">
        <label v-if="pending" class="audit-checkbox"><input type="checkbox" v-model="incomplete"> Marcar a sessão e os bens pendentes como Incompleto</label>
        <button class="button secondary" :disabled="busy || Boolean(pending && !incomplete)">Encerrar sessão</button>
      </form>
      <section v-if="current.status !== 'ABERTA' && current.titular_id === user.user?.id" class="stack">
        <h3>Inspeção do resultado</h3>
        <p v-if="current.inspecao" role="status">Resultado aprovado em {{ inspectionDate }}.</p>
        <div class="actions">
          <button v-if="!current.inspecao" type="button" class="button primary" :disabled="busy"
            @click="run(() => actOnResult('inspecao/aprovar'))">Aprovar resultado</button>
          <button v-if="current.status === 'INCOMPLETO'" type="button" class="button secondary" :disabled="busy"
            @click="run(() => actOnResult('reabrir'))">Reabrir sessão</button>
        </div>
      </section>
    </section>
  </template>
  <section v-else-if="detailTarget !== undefined" class="panel">
    <button v-if="!busy" class="button secondary" type="button" data-action="retry-audit"
      @click="run(retryDetail)">Tentar carregar sessão</button>
  </section>
  <section v-else class="panel stack">
    <p v-if="!list.length && !busy">Nenhuma sessão disponível.</p>
    <div v-for="session in list" :key="session.id" class="audit-session">
      <span class="status-heading">{{ session.titulo }} <span class="status-chip" :data-signal="auditTones[session.status]">{{ labels[session.status] }}</span></span>
      <button class="button secondary" :disabled="busy" @click="run(() => detail(session.id))">Ver sessão</button>
    </div>
    <div v-if="total > 20" class="pagination"><button class="button secondary" :disabled="busy || page === 1" @click="load(page - 1)">Anterior</button><span>Página {{ page }}</span><button class="button secondary" :disabled="busy || page * 20 >= total" @click="load(page + 1)">Próxima</button></div>
  </section>
</template>
