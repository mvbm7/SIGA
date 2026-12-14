<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { Download, FileSpreadsheet, Search } from '@lucide/vue'
import { useRoute } from 'vue-router'
import { api, query } from '../services/api'
import { spreadsheetLimitBytes, spreadsheetLimitMB } from '../services/spreadsheets'

interface Deposit { id: number; nome: string; localizacao: string | null; ativo: boolean }
interface Group { id: number; nome: string; deposito_id: number; minimo: number; ativo: boolean; disponiveis: number }
interface Asset { id: number; nome: string; numero_patrimonio: string }
interface Item { bem_id: number; grupo_id: number; disponivel: boolean; reserva_id: number | null; numero: string; nome: string; grupo: string; deposito: string }
type Kind = 'ENTRADA' | 'SAIDA' | 'RESERVA' | 'CONFERENCIA'
interface RecordRow { id: number; tipo: Kind; estado: string; dados: { grupo_id: number; bem_ids: number[]; ausentes?: number[]; excedentes?: number[] } }
interface Stock { depositos: Deposit[]; grupos: Group[]; bens: Item[]; registros: RecordRow[] }
interface StockSnapshot {
  nome?: string; localizacao?: string | null; ativo?: boolean; deposito_id?: number; minimo?: number
  tipo?: Kind; estado?: string; grupo_id?: number; disponivel?: boolean
  dados?: RecordRow['dados']
  bens?: Record<string, Pick<Item, 'grupo_id' | 'disponivel'> | null>
}
interface EventRow {
  id: number; acao: string; autor: string; ocorrido_em: string; antes: StockSnapshot | null
  depois: StockSnapshot; justificativa: string | null; registro_id: number | null
  recurso_id: number; compensa_id: number | null
}
interface HistoryPage { eventos: EventRow[]; proximo: number | null }
interface ImportPreview { itens: Asset[]; erros: { linha: number; mensagem: string }[] }
interface Action { path: string; method: 'POST' | 'PUT'; body: Record<string, unknown>; label: string; note?: boolean }

const route = useRoute()
const stock = ref<Stock>({ depositos: [], grupos: [], bens: [], registros: [] })
const history = ref<HistoryPage>({ eventos: [], proximo: null })
const error = ref('')
const status = ref('')
const busy = ref(false)
const loaded = ref(false)
const deposit = ref<Deposit>({ id: 0, nome: '', localizacao: '', ativo: true })
const group = ref<Group>({ id: 0, nome: '', deposito_id: 0, minimo: 0, ativo: true, disponiveis: 0 })
const kind = ref<Kind>('ENTRADA')
const selectedGroup = ref(0)
const selectedAssets = ref<Asset[]>([])
const search = ref('')
const candidates = ref<Asset[]>([])
const searched = ref(false)
const spreadsheet = ref<File>()
const importPreview = ref<ImportPreview>()
const inputKey = ref(0)
const action = ref<Action | null>(null)
const note = ref('')
const dialog = ref<HTMLDialogElement>()
const retryKeys = new Map<string, string>()
const activeDeposits = computed(() => stock.value.depositos.filter(item => item.ativo))
const activeGroups = computed(() => stock.value.grupos.filter(item => item.ativo))
const shortages = computed(() => activeGroups.value.filter(item => item.disponiveis < item.minimo))
const available = computed(() => stock.value.bens.filter(item => item.disponivel && !item.reserva_id).length)
const labels: Record<string, string> = {
  ENTRADA: 'Entrada', SAIDA: 'Saída', RESERVA: 'Reserva', CONFERENCIA: 'Conferência',
  PENDENTE: 'Pendente', APROVADO: 'Aprovado', CONFIRMADO: 'Confirmado', CANCELADO: 'Cancelado',
  REJEITADO: 'Rejeitado', TRATADO: 'Tratado', CONFIRMAR: 'Confirmar', APROVAR: 'Aprovar',
  CANCELAR: 'Cancelar', REJEITAR: 'Rejeitar', TRATAR: 'Registrar tratamento',
  DISPONIBILIDADE: 'Disponibilidade', COMPENSAR: 'Compensação', DEPOSITO: 'Depósito', GRUPO: 'Grupo',
}

function nameOfGroup(id: number) {
  const row = stock.value.grupos.find(item => item.id === id)
  const parent = stock.value.depositos.find(item => item.id === row?.deposito_id)
  return row && parent ? `${parent.nome} / ${row.nome}` : `Grupo ${id}`
}

function nameOfDeposit(id: number) {
  return stock.value.depositos.find(item => item.id === id)?.nome ?? `Depósito #${id}`
}

function availabilityLabel(available: boolean) {
  return available ? 'Disponível' : 'Indisponível'
}

function assetReferences(ids: number[]) {
  return ids.length ? ids.map(id => stock.value.bens.find(item => item.bem_id === id)?.numero ?? `Bem #${id}`).join(', ') : 'Nenhum'
}

function historyDetails(event: EventRow) {
  const rows: { field: string; before: string; after: string }[] = []
  const before = event.antes
  const after = event.depois
  function add(field: string, previous?: string | number | null, next?: string | number | null) {
    if (previous === undefined && next === undefined) return
    rows.push({ field, before: String(previous ?? '—'), after: String(next ?? '—') })
  }
  function activeLabel(active?: boolean) {
    return active === undefined ? undefined : active ? 'Ativo' : 'Inativo'
  }
  add('Nome', before?.nome, after.nome)
  add('Localização', before?.localizacao, after.localizacao)
  add('Depósito', before?.deposito_id ? nameOfDeposit(before.deposito_id) : undefined,
    after.deposito_id ? nameOfDeposit(after.deposito_id) : undefined)
  add('Situação', before?.estado ? labels[before.estado] : activeLabel(before?.ativo),
    after.estado ? labels[after.estado] : activeLabel(after.ativo))
  add('Estoque mínimo', before?.minimo, after.minimo)

  const previousGroup = before?.dados?.grupo_id ?? before?.grupo_id
  const nextGroup = after.dados?.grupo_id ?? after.grupo_id
  add('Grupo', previousGroup ? nameOfGroup(previousGroup) : undefined, nextGroup ? nameOfGroup(nextGroup) : undefined)
  add('Disponibilidade', before?.disponivel === undefined ? undefined : availabilityLabel(before.disponivel),
    after.disponivel === undefined ? undefined : availabilityLabel(after.disponivel))
  if (after.dados) {
    add('Bens da operação', before?.dados && assetReferences(before.dados.bem_ids), assetReferences(after.dados.bem_ids))
    for (const [key, label] of [['ausentes', 'Bens ausentes'], ['excedentes', 'Bens excedentes']] as const) {
      const previous = before?.dados?.[key]
      const next = after.dados[key]
      add(label, previous && assetReferences(previous), next && assetReferences(next))
    }
  }
  const items = new Set([...Object.keys(before?.bens ?? {}), ...Object.keys(after.bens ?? {})])
  function stockLabel(item: NonNullable<StockSnapshot['bens']>[string] | undefined) {
    if (item === null) return 'Sem vínculo com o estoque'
    return item && `${nameOfGroup(item.grupo_id)} · ${availabilityLabel(item.disponivel)}`
  }
  for (const id of items) {
    const asset = stock.value.bens.find(item => item.bem_id === Number(id))
    add(asset ? `Patrimônio ${asset.numero}` : `Bem #${id}`, stockLabel(before?.bens?.[id]), stockLabel(after.bens?.[id]))
  }
  return rows
}

const historyRows = computed(() => history.value.eventos.map(event => ({ event, details: historyDetails(event) })))

async function refresh() {
  const [overview, events] = await Promise.all([api<Stock>('/estoque'), api<HistoryPage>('/estoque/historico')])
  stock.value = overview
  history.value = events
  if (!loaded.value) {
    loaded.value = true
    if (route.hash.startsWith('#estoque-')) {
      await nextTick()
      document.getElementById(route.hash.slice(1))?.scrollIntoView?.()
    }
  }
}
async function run(task: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  status.value = ''
  try { await task() }
  catch (failure) { error.value = failure instanceof Error ? failure.message : 'Não foi possível concluir a operação.' }
  finally { busy.value = false }
}
async function execute(command: Action) {
  const path = '/estoque' + command.path
  const payload = JSON.stringify(command.body)
  const retry = `${command.method}:${path}:${payload}`
  const key = retryKeys.get(retry) ?? Array.from(
    crypto.getRandomValues(new Uint8Array(16)), value => value.toString(16).padStart(2, '0'),
  ).join('')
  retryKeys.set(retry, key)
  await api(path, { method: command.method, body: JSON.stringify({ ...command.body, chave: key }) })
  retryKeys.delete(retry)
  closeDialog()
  status.value = 'Operação registrada.'
  try { await refresh() }
  catch { error.value = 'A operação foi registrada. Recarregue os dados para ver a alteração.' }
}
function resetDeposit() {
  deposit.value = { id: 0, nome: '', localizacao: '', ativo: true }
}
function resetGroup() {
  group.value = { id: 0, nome: '', deposito_id: 0, minimo: 0, ativo: true, disponiveis: 0 }
}
function saveDeposit() {
  const { id, nome, localizacao, ativo } = deposit.value
  void run(async () => {
    await execute({ path: id ? `/depositos/${id}` : '/depositos', method: id ? 'PUT' : 'POST',
      body: { nome, localizacao: localizacao?.trim() || null, ativo }, label: 'Salvar depósito' })
    resetDeposit()
  })
}
function saveGroup() {
  const { id, nome, deposito_id, minimo, ativo } = group.value
  void run(async () => {
    await execute({ path: id ? `/grupos/${id}` : '/grupos', method: id ? 'PUT' : 'POST',
      body: { nome, deposito_id, minimo, ativo }, label: 'Salvar grupo' })
    resetGroup()
  })
}
function changeScope() {
  selectedAssets.value = []
  candidates.value = []
  searched.value = false
  spreadsheet.value = undefined
  importPreview.value = undefined
  inputKey.value++
}
function findAssets() {
  void run(async () => {
    const result = await api<{ itens: Asset[] }>('/bens?' + query({ q: search.value, limite: 25 }))
    candidates.value = result.itens.filter(asset => kind.value === 'ENTRADA'
      ? !stock.value.bens.some(item => item.bem_id === asset.id)
      : kind.value === 'CONFERENCIA' || stock.value.bens.some(item => item.bem_id === asset.id && item.grupo_id === selectedGroup.value))
    searched.value = true
  })
}
function selectAsset(asset: Asset) {
  if (selectedAssets.value.length < 500 && !selectedAssets.value.some(item => item.id === asset.id)) selectedAssets.value.push(asset)
}
function chooseSpreadsheet(event: Event) {
  const input = event.target as HTMLInputElement
  spreadsheet.value = input.files?.[0]
  importPreview.value = undefined
}

function previewSpreadsheet() {
  const file = spreadsheet.value
  if (!file || !selectedGroup.value || kind.value !== 'ENTRADA') return
  const format = file.name.split('.').pop()?.toLowerCase()
  void run(async () => {
    importPreview.value = undefined
    if (!format || !['xlsx', 'csv'].includes(format) || file.size > spreadsheetLimitBytes) {
      throw new Error(`Escolha um XLSX ou CSV de até ${spreadsheetLimitMB} MB.`)
    }
    importPreview.value = await api<ImportPreview>('/estoque/importacao/previa?' + query({
      grupo_id: selectedGroup.value, formato: format,
    }), { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file })
  })
}

function useImportedAssets() {
  if (busy.value || !importPreview.value?.itens.length || importPreview.value.erros.length) return
  const items = importPreview.value.itens
  changeScope()
  selectedAssets.value = items
}

function saveRecord() {
  void run(async () => {
    await execute({ path: '/registros', method: 'POST', body: { tipo: kind.value,
      grupo_id: selectedGroup.value, bem_ids: selectedAssets.value.map(item => item.id) }, label: 'Registrar operação' })
    changeScope()
  })
}
function ask(command: Action) {
  error.value = ''
  action.value = command
  note.value = ''
  void nextTick(() => dialog.value?.showModal())
}
function closeDialog() {
  dialog.value?.close()
  action.value = null
  note.value = ''
}
function transition(row: RecordRow, state: string) {
  ask({ path: `/registros/${row.id}/estado`, method: 'PUT', body: { acao: state }, label: labels[state],
    note: ['CANCELAR', 'REJEITAR', 'TRATAR'].includes(state) })
}
function confirm() {
  const command = action.value
  if (command) void run(() => execute({ ...command, body: { ...command.body, justificativa: note.value.trim() || null } }))
}
function loadMore() {
  void run(async () => {
    const result = await api<HistoryPage>('/estoque/historico?' + query({ antes_de: history.value.proximo }))
    history.value = { eventos: [...history.value.eventos, ...result.eventos], proximo: result.proximo }
  })
}
const timestamp = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Fortaleza' })
onMounted(() => run(refresh))
</script>

<template>
  <div class="page-heading">
    <div><h1>Estoque patrimonial</h1><p>Consulte os bens por depósito e registre as operações do estoque.</p></div>
    <a class="button secondary" href="/api/estoque/relatorio.xlsx"><Download :size="17" /> Exportar estoque</a>
  </div>
  <p v-if="error" role="alert" class="notice error">{{ error }}</p>
  <p v-if="status" role="status" class="notice" data-signal="success">{{ status }}</p>
  <button v-if="!loaded" class="button secondary" :disabled="busy" @click="run(refresh)">{{ busy ? 'Carregando estoque…' : 'Carregar estoque' }}</button>

  <template v-if="loaded">
    <nav class="heading-actions stock-navigation" aria-label="Seções do estoque">
      <a href="#estoque-disponibilidade">Disponibilidade</a>
      <a href="#estoque-operacao">Registrar operação</a>
      <a href="#estoque-pendencias">Operações e pendências</a>
      <a href="#estoque-organizacao">Depósitos e grupos</a>
      <a href="#estoque-historico">Histórico</a>
    </nav>
    <section id="estoque-disponibilidade" tabindex="-1" class="panel stack mb-5">
      <h2>Disponibilidade</h2>
      <div class="stock-summary">
        <p><strong>{{ stock.bens.length }}</strong> bens vinculados</p>
        <p data-signal="success"><strong>{{ available }}</strong> disponíveis</p>
        <p data-signal="info"><strong>{{ stock.bens.filter(item => item.reserva_id).length }}</strong> reservados</p>
        <p :data-signal="shortages.length ? 'warning' : 'success'"><strong>{{ shortages.length }}</strong> grupos abaixo do mínimo</p>
      </div>
      <ul v-if="shortages.length">
        <li v-for="item in shortages" :key="item.id">{{ nameOfGroup(item.id) }} · {{ item.disponiveis }} de {{ item.minimo }} disponíveis</li>
      </ul>
      <div v-if="stock.bens.length" class="table-wrap" tabindex="0" role="region" aria-label="Bens em estoque">
        <table>
          <thead><tr><th>Patrimônio</th><th>Bem</th><th>Depósito e grupo</th><th>Disponibilidade</th><th>Ação</th></tr></thead>
          <tbody>
            <tr v-for="item in stock.bens" :key="item.bem_id">
              <td>{{ item.numero }}</td><td>{{ item.nome }}</td><td>{{ item.deposito }} / {{ item.grupo }}</td>
              <td><span class="status-chip" :data-signal="item.reserva_id ? 'info' : item.disponivel ? 'success' : 'warning'">{{ item.reserva_id ? 'Reservado' : item.disponivel ? 'Disponível' : 'Indisponível' }}</span></td>
              <td>
                <button v-if="!item.reserva_id" class="button secondary" type="button" :disabled="busy" @click="ask({
                  path: `/bens/${item.bem_id}/disponibilidade`, method: 'PUT', body: { disponivel: !item.disponivel },
                  label: item.disponivel ? 'Marcar como indisponível' : 'Marcar como disponível',
                })">{{ item.disponivel ? 'Marcar indisponível' : 'Marcar disponível' }}</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else>Nenhum bem vinculado ao estoque.</p>
    </section>

    <section id="estoque-operacao" tabindex="-1" class="panel stack mb-5">
      <h2>Registrar operação</h2>
      <form class="stack" @submit.prevent="saveRecord">
        <div class="form-grid">
          <label>Operação
            <select v-model="kind" :disabled="busy" @change="changeScope">
              <option v-for="type in (['ENTRADA', 'SAIDA', 'RESERVA', 'CONFERENCIA'] as const)" :key="type" :value="type">{{ labels[type] }}</option>
            </select>
          </label>
          <label>Grupo de estoque
            <select v-model.number="selectedGroup" :disabled="busy" @change="changeScope">
              <option :value="0" disabled>Selecione um grupo ativo</option>
              <option v-for="item in activeGroups" :key="item.id" :value="item.id">{{ nameOfGroup(item.id) }}</option>
            </select>
          </label>
        </div>
        <details v-if="kind === 'ENTRADA' && selectedGroup" class="stock-import">
          <summary><FileSpreadsheet :size="16" aria-hidden="true" /> Importar bens de uma planilha</summary>
          <div class="stack">
            <p>Use a coluna <strong>Número patrimonial</strong>, com os números em formato de texto. Envie até 500 bens já cadastrados no SIGA, em XLSX ou CSV de até {{ spreadsheetLimitMB }} MB.</p>
            <label>Planilha da entrada
              <input :key="inputKey" type="file" accept=".xlsx,.csv" :disabled="busy" @change="chooseSpreadsheet">
            </label>
            <button type="button" class="button secondary" :disabled="busy || !spreadsheet" @click="previewSpreadsheet">Validar planilha</button>
            <template v-if="importPreview">
              <p role="status">{{ importPreview.itens.length }} bens disponíveis para inclusão · {{ importPreview.erros.length }} linhas com erro.</p>
              <ul v-if="importPreview.erros.length" class="stock-list">
                <li v-for="issue in importPreview.erros" :key="issue.linha">Linha {{ issue.linha }} · {{ issue.mensagem }}</li>
              </ul>
              <button v-else type="button" class="button secondary" :disabled="busy || !importPreview.itens.length" @click="useImportedAssets">
                Substituir seleção pelos bens da planilha
              </button>
            </template>
          </div>
        </details>
        <label>Buscar bem pelo patrimônio ou nome<input v-model.trim="search" maxlength="160" @keydown.enter.prevent="findAssets" /></label>
        <button class="button secondary" type="button" :disabled="busy || !selectedGroup || !search" @click="findAssets"><Search :size="17" /> Buscar bens</button>
        <p v-if="searched && !candidates.length">Nenhum bem compatível nesta busca.</p>
        <ul v-if="candidates.length" class="stock-list">
          <li v-for="item in candidates" :key="item.id">
            <span>{{ item.numero_patrimonio }} · {{ item.nome }}</span>
            <button class="button secondary" type="button" :disabled="selectedAssets.length >= 500 || selectedAssets.some(x => x.id === item.id)" @click="selectAsset(item)">Selecionar</button>
          </li>
        </ul>
        <p>{{ selectedAssets.length }} bens selecionados</p>
        <ul v-if="selectedAssets.length" class="stock-list">
          <li v-for="item in selectedAssets" :key="item.id">
            <span>{{ item.numero_patrimonio }} · {{ item.nome }}</span>
            <button class="button secondary" type="button" @click="selectedAssets = selectedAssets.filter(x => x.id !== item.id)">Remover</button>
          </li>
        </ul>
        <p v-if="kind === 'CONFERENCIA'">Selecione os bens encontrados. Uma seleção vazia registra que nenhum bem foi encontrado no grupo.</p>
        <button class="button primary" :disabled="busy || !selectedGroup || (!selectedAssets.length && kind !== 'CONFERENCIA')">Registrar {{ labels[kind].toLowerCase() }}</button>
      </form>
    </section>

    <section id="estoque-pendencias" tabindex="-1" class="panel stack mb-5">
      <h2>Reservas, operações abertas e pendências</h2>
      <p v-if="!stock.registros.length">Nenhuma operação aberta.</p>
      <ul v-else class="stock-list">
        <li v-for="row in stock.registros" :key="row.id">
          <div>
            <strong>{{ labels[row.tipo] }} #{{ row.id }} · {{ labels[row.estado] }}</strong>
            <p>{{ nameOfGroup(row.dados.grupo_id) }} · {{ row.dados.bem_ids.length }} bens</p>
            <p v-if="row.tipo === 'CONFERENCIA'">Ausentes: {{ row.dados.ausentes?.length }} · Excedentes: {{ row.dados.excedentes?.length }}</p>
            <details v-if="row.dados.bem_ids.length || row.tipo === 'CONFERENCIA'">
              <summary>Ver identificadores dos bens</summary>
              <p v-if="row.dados.bem_ids.length">Registrados: {{ row.dados.bem_ids.join(', ') }}</p>
              <p v-if="row.dados.ausentes?.length">Ausentes: {{ row.dados.ausentes.join(', ') }}</p>
              <p v-if="row.dados.excedentes?.length">Excedentes: {{ row.dados.excedentes.join(', ') }}</p>
            </details>
          </div>
          <div class="stock-actions">
            <button v-if="row.estado === 'PENDENTE' && ['ENTRADA', 'SAIDA'].includes(row.tipo)" class="button primary" :disabled="busy" @click="transition(row, 'CONFIRMAR')">Confirmar</button>
            <template v-if="row.tipo === 'RESERVA' && row.estado === 'PENDENTE'">
              <button class="button primary" :disabled="busy" @click="transition(row, 'APROVAR')">Aprovar</button>
              <button class="button secondary" :disabled="busy" @click="transition(row, 'REJEITAR')">Rejeitar</button>
            </template>
            <button v-if="row.tipo === 'CONFERENCIA'" class="button secondary" :disabled="busy" @click="transition(row, 'TRATAR')">Registrar tratamento</button>
            <button v-else class="button secondary" :disabled="busy" @click="transition(row, 'CANCELAR')">Cancelar operação</button>
          </div>
        </li>
      </ul>
    </section>

    <div id="estoque-organizacao" tabindex="-1" class="stock-config mb-5">
      <section class="panel stack">
        <h2>Depósitos</h2>
        <ul class="stock-list">
          <li v-for="item in stock.depositos" :key="item.id">
            <span>{{ item.nome }} · {{ item.ativo ? 'Ativo' : 'Inativo' }}</span>
            <button class="button secondary" type="button" @click="deposit = { ...item }">Editar</button>
          </li>
        </ul>
        <form class="stack" @submit.prevent="saveDeposit">
          <h3>{{ deposit.id ? 'Editar depósito' : 'Novo depósito' }}</h3>
          <label>Nome<input id="stock-deposit-name" v-model.trim="deposit.nome" required maxlength="160" /></label>
          <label>Localização<input id="stock-deposit-location" v-model.trim="deposit.localizacao" maxlength="160" /></label>
          <label><input v-model="deposit.ativo" type="checkbox" /> Depósito ativo</label>
          <div class="stock-actions">
            <button class="button primary" :disabled="busy">Salvar depósito</button>
            <button v-if="deposit.id" class="button secondary" type="button" @click="resetDeposit">Cancelar edição</button>
          </div>
        </form>
      </section>

      <section class="panel stack">
        <h2>Grupos e limites mínimos</h2>
        <ul class="stock-list">
          <li v-for="item in stock.grupos" :key="item.id">
            <span>{{ nameOfGroup(item.id) }} · {{ item.ativo ? item.disponiveis + ' disponíveis' : 'Inativo' }} · mínimo {{ item.minimo }}</span>
            <button class="button secondary" type="button" @click="group = { ...item }">Editar</button>
          </li>
        </ul>
        <form class="stack" @submit.prevent="saveGroup">
          <h3>{{ group.id ? 'Editar grupo' : 'Novo grupo' }}</h3>
          <label>Depósito
            <select v-model.number="group.deposito_id" :disabled="!!group.id">
              <option :value="0" disabled>Selecione um depósito</option>
              <option v-for="item in stock.depositos.filter(x => x.ativo || x.id === group.deposito_id)" :key="item.id" :value="item.id">{{ item.nome }}</option>
            </select>
          </label>
          <label>Nome do grupo<input v-model.trim="group.nome" required maxlength="160" /></label>
          <label>Limite mínimo<input v-model.number="group.minimo" type="number" required min="0" max="2147483647" /></label>
          <label><input v-model="group.ativo" type="checkbox" /> Grupo ativo</label>
          <div class="stock-actions">
            <button class="button primary" :disabled="busy || !group.deposito_id">Salvar grupo</button>
            <button v-if="group.id" class="button secondary" type="button" @click="resetGroup">Cancelar edição</button>
          </div>
        </form>
      </section>
    </div>

    <section id="estoque-historico" tabindex="-1" class="panel stack">
      <div class="heading-actions stock-history-heading">
        <h2>Histórico de estoque</h2>
        <a class="button secondary" href="/api/estoque/historico.xlsx"><Download :size="17" aria-hidden="true" /> Exportar histórico em Excel</a>
      </div>
      <p v-if="!history.eventos.length">Nenhuma operação registrada.</p>
      <ul v-else class="stock-list">
        <li v-for="{ event: item, details } in historyRows" :key="item.id">
          <div>
            <strong>#{{ item.id }} · {{ labels[item.acao] ?? item.acao }}<template v-if="item.depois.tipo && item.depois.tipo !== item.acao"> · {{ labels[item.depois.tipo] }}</template></strong>
            <p>{{ item.autor }} · {{ timestamp.format(new Date(item.ocorrido_em)) }}</p>
            <p v-if="item.registro_id || item.compensa_id" class="muted">
              {{ item.compensa_id ? 'Compensa o evento #' + item.compensa_id : 'Operação #' + item.registro_id }}
            </p>
            <p v-if="item.acao === 'DISPONIBILIDADE'">
              <RouterLink :to="{ name: 'detail', params: { id: item.recurso_id } }">Ver ficha do bem</RouterLink>
            </p>
            <p v-if="item.justificativa">Justificativa · {{ item.justificativa }}</p>
            <details v-if="details.length">
              <summary>Ver estados anterior e posterior</summary>
              <div class="table-wrap stock-history-details" tabindex="0" role="region" :aria-label="'Estados do evento ' + item.id">
                <table>
                  <thead><tr><th scope="col">Informação</th><th scope="col">Antes</th><th scope="col">Depois</th></tr></thead>
                  <tbody><tr v-for="(row, index) in details" :key="index">
                    <th scope="row">{{ row.field }}</th><td>{{ row.before }}</td><td>{{ row.after }}</td>
                  </tr></tbody>
                </table>
              </div>
            </details>
          </div>
          <button v-if="item.acao === 'DISPONIBILIDADE' || (item.acao === 'CONFIRMAR' && ['ENTRADA', 'SAIDA'].includes(item.depois.tipo ?? ''))"
            class="button secondary" :disabled="busy" @click="ask({ path: `/historico/${item.id}/compensar`, method: 'POST', body: {}, label: 'Compensar operação', note: true })">Compensar</button>
        </li>
      </ul>
      <button v-if="history.proximo" class="button secondary" :disabled="busy" @click="loadMore">Carregar registros anteriores</button>
    </section>
  </template>

  <Teleport to="body">
    <dialog v-if="action" ref="dialog" class="panel modal-panel" aria-labelledby="stock-confirm" @cancel.prevent="!busy && closeDialog()">
      <form class="stack" @submit.prevent="confirm">
        <h2 id="stock-confirm">{{ action.label }}</h2>
        <p v-if="error" role="alert" class="notice error">{{ error }}</p>
        <label v-if="action.note">Justificativa<textarea v-model.trim="note" required maxlength="2000" /></label>
        <div class="stock-actions">
          <button class="button primary" :disabled="busy">Confirmar ação</button>
          <button class="button secondary" type="button" :disabled="busy" @click="closeDialog">Voltar</button>
        </div>
      </form>
    </dialog>
  </Teleport>
</template>

<style scoped>
.stock-navigation { margin-bottom: var(--section-gap); }
.stock-navigation a {
  display: inline-flex;
  align-items: center;
  min-height: 40px;
  padding: 6px 12px;
  border: 1px solid var(--field-border);
  border-radius: var(--small-radius);
}
.stock-navigation a:hover { background: var(--subtle); }
[id^="estoque-"] { scroll-margin-top: 12px; }
.stock-summary, .stock-actions, .stock-list li { display: flex; flex-wrap: wrap; gap: .75rem 1.25rem; align-items: center; }
.stock-summary strong { display: block; font-size: 1.45rem; }
.stock-summary p { min-width: 8rem; }
.stock-config { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr)); gap: 1rem; align-items: start; }
.stock-list { display: grid; list-style: none; padding: 0; margin: 0; }
.stock-list li { justify-content: space-between; padding: .75rem 0; border-bottom: 1px solid var(--border); }
.stock-list li > div { min-width: 0; flex: 1 1 12rem; }
.stock-import { padding: 12px; border: 1px solid var(--border); border-radius: var(--small-radius); }
.stock-import summary svg { display: inline-block; vertical-align: middle; }
.stock-import > div { margin-top: 12px; }
.stock-history-heading > .button { margin-inline-start: auto; }
.stock-history-details { margin-top: .5rem; }
.stock-history-details table { min-width: 20rem; }
.stock-history-details :is(th, td) { vertical-align: top; overflow-wrap: anywhere; }
</style>
