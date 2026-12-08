<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref } from 'vue'
import { Archive, MessageSquare, Paperclip, Pin, Plus, Send, Sparkles, Square, Trash2 } from '@lucide/vue'
import IntelligenceProposals from '../components/IntelligenceProposals.vue'
import { api, query } from '../services/api'
import { money, number } from '../services/format'

interface Fact { rotulo: string; valor: number | string | null; unidade: string; destino?: string }
interface FileInfo { id: string; nome: string; formato: string; tamanho: number; resumo: { nota?: string } }
const ChartPanel = defineAsyncComponent(() => import('../components/ChartPanel.vue'))

interface Conversation { id: string; titulo: string; fixada: boolean; arquivada: boolean; atualizada_em: string }
interface Answer {
  texto: string; dados?: Fact[]; destaques?: Fact[]; escopo?: string[]; aviso?: string; modelo?: string
  fontes?: { rotulo: string; destino: string }[]
  referencias?: { arquivo: string; localizador: string; trecho: string; anexo_id: string }[]
  artefatos?: { rotulo: string; destino: string }[]
}
interface Message { id: number; chave: string; pergunta: string; modo: string; estado: string; resposta: Answer | null; avaliacao: boolean | null }
interface Details extends Conversation { mensagens: Message[]; anexos: FileInfo[]; anteriores: number | null }
interface State { configurado: boolean; provedor: string; modelo: string | null; limite_anexo: number; ferramentas: { id: string; rotulo: string }[] }
interface EventData { evento: string; titulo?: string; mensagem?: Message; dados?: Fact[]; escopo?: string[] }
const options = { automatico: 'Automático', consulta: 'Consulta ao SIGA', documentos: 'Análise de documentos',
  planilhas: 'Análise de planilhas', relatorios: 'Geração de relatórios', tarefas: 'Execução de tarefas' }
const examples = [
  'Qual é o total de patrimônios?', 'Qual é a distribuição por setor?',
  'Quantos bens estão descartados?', 'Quais campos estão faltando?', 'Como está o estoque disponível?',
]
const state = ref<State>()
const conversations = ref<Conversation[]>([])
const active = ref<Details>()
const question = ref('')
const mode = ref<keyof typeof options>('automatico')
const tool = ref('')
const term = ref('')
const assetId = ref<number>()
const search = ref('')
const archived = ref(false)
const more = ref(false)
const page = ref(1)
const title = ref('')
const editing = ref(false)
const deleting = ref(false)
const changing = ref(false)
const notice = ref('')
const busy = ref(false)
const listing = ref(true)
const listError = ref('')
const problem = ref('')
const waiting = ref('')
const preview = ref<Fact[]>([])
const input = ref<HTMLInputElement>()
const files = ref<File[]>([])
const chosen = ref<string[]>([])
const charts = ref<number[]>([])
const pendingKey = ref('')
const pendingConversation = ref('')
let conversationRequest = 0
let listRequest = 0
let controller: AbortController | undefined
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeZone: 'America/Fortaleza' })
const grouped = computed(() => {
  const groups = new Map<string, Conversation[]>()
  for (const row of conversations.value) {
    const label = row.fixada ? 'Fixadas' : date.format(new Date(row.atualizada_em))
    if (groups.has(label)) groups.get(label)?.push(row)
    else groups.set(label, [row])
  }
  return [...groups]
})
const root = (id: string) => '/analise/conversas/' + id
const payload = (value: object, method = 'POST') => ({ method, body: JSON.stringify(value) })

async function list(next = 1) {
  const request = ++listRequest
  listing.value = true
  listError.value = ''
  try {
    const result = await api<{ itens: Conversation[]; mais: boolean }>('/analise/conversas?' + query({
      q: search.value, arquivo: String(archived.value), pagina: next,
    }))
    if (request !== listRequest) return
    conversations.value = next === 1 ? result.itens : [...conversations.value, ...result.itens]
    page.value = next
    more.value = result.mais
  } catch (issue) {
    if (request === listRequest) listError.value = (issue as Error).message
  } finally {
    if (request === listRequest) listing.value = false
  }
}
async function open(id: string, existing = false) {
  const request = ++conversationRequest
  const data = await api<Details>(root(id))
  if (request !== conversationRequest) return
  active.value = data
  title.value = data.titulo
  if (!existing) {
    files.value = []
    chosen.value = []
    editing.value = false
    deleting.value = false
    charts.value = []
  }
}
async function start() {
  const data = await api<Conversation>('/analise/conversas', payload({}))
  await open(data.id)
  await list()
  return data.id
}
async function startAndReset() {
  await start()
  question.value = ''
}
async function run(task: () => Promise<void>) {
  problem.value = ''
  try { await task() }
  catch (issue) { problem.value = (issue as Error).message }
}
function saveConversation(change: Partial<Conversation>, id = active.value?.id) {
  if (!id || busy.value || changing.value) return
  void run(async () => {
    changing.value = true
    try {
      const saved = await api<Conversation>(root(id), payload(change, 'PUT'))
      if (active.value?.id === id) { Object.assign(active.value, saved); editing.value = false }
      await list()
    } finally { changing.value = false }
  })
}
function deleteConversation() {
  const id = active.value?.id
  if (!id || busy.value || changing.value) return
  void run(async () => {
    changing.value = true
    try {
      await api(root(id), { method: 'DELETE' })
      ++conversationRequest
      active.value = undefined
      conversations.value = conversations.value.filter(row => row.id !== id)
      editing.value = deleting.value = false
      files.value = []
      chosen.value = []
      charts.value = []
      question.value = ''
      notice.value = 'Conversa excluída.'
      await list()
    } finally { changing.value = false }
  })
}
function attach(incoming: FileList | null) {
  problem.value = ''
  if (!incoming || busy.value || active.value?.arquivada) return
  const limit = state.value?.limite_anexo ?? 5 * 1024 * 1024
  const next = [...files.value]
  for (const file of Array.from(incoming)) {
    if (file.size > limit) { problem.value = 'Um dos arquivos excede o limite de tamanho.'; continue }
    if (next.length + chosen.value.length >= 5) { problem.value = 'Selecione até cinco arquivos por mensagem.'; break }
    next.push(file)
  }
  files.value = next
}
function choose(id: string) {
  if (chosen.value.includes(id)) chosen.value = chosen.value.filter(value => value !== id)
  else if (chosen.value.length + files.value.length < 5) chosen.value.push(id)
  else problem.value = 'Selecione até cinco arquivos por mensagem.'
}
async function readStream(response: Response, conversationId: string) {
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Não foi possível enviar a mensagem.')
  }
  if (!response.body) throw new Error('O navegador não disponibilizou a resposta em fluxo.')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let received = false
  function process(line: string) {
    if (!line.trim()) return
    const event: EventData = JSON.parse(line)
    if (event.titulo) {
      if (active.value?.id === conversationId) {
        active.value.titulo = event.titulo
        title.value = event.titulo
      }
      const entry = conversations.value.find(row => row.id === conversationId)
      if (entry) entry.titulo = event.titulo
    }
    if (event.evento === 'consulta') {
      preview.value = event.dados ?? []
      waiting.value = 'Indicadores calculados. Finalizando resposta…'
    }
    if (event.mensagem && active.value?.id === conversationId) {
      active.value.mensagens = [...active.value.mensagens.filter(row => row.id !== event.mensagem!.id), event.mensagem]
      received = true
    }
  }
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      if (buffer.length > 300_000) throw new Error('A resposta excedeu o limite do navegador.')
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      lines.forEach(process)
    }
    process(buffer + decoder.decode())
    if (!received) throw new Error('A resposta foi interrompida. Reabra a conversa para conferir seu estado.')
  } finally { reader.releaseLock() }
}
async function send() {
  const message = question.value.trim()
  if (busy.value || changing.value || message.length < 3 || active.value?.arquivada) return
  busy.value = true
  problem.value = ''
  waiting.value = 'Preparando mensagem…'
  preview.value = []
  try {
    const id = active.value?.id ?? await start()
    const attachments = [...chosen.value]
    for (const file of [...files.value]) {
      waiting.value = 'Processando anexo no SIGA…'
      const item = await api<FileInfo>(root(id) + '/anexos?' + query({ nome: file.name }), {
        method: 'PUT', body: file, headers: { 'Content-Type': 'application/octet-stream' },
      })
      attachments.push(item.id)
      chosen.value.push(item.id)
      files.value = files.value.filter(candidate => candidate !== file)
      active.value?.anexos.push(item)
    }
    const key = Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('')
    pendingKey.value = key
    pendingConversation.value = id
    controller = new AbortController()
    const consult = tool.value && ['automatico', 'consulta', 'relatorios'].includes(mode.value) ? {
      ferramenta: tool.value, termo: term.value.trim() || null, bem_id: assetId.value || null,
    } : null
    waiting.value = 'Consultando dados…'
    const response = await fetch('/api' + root(id) + '/mensagens', {
      ...payload({ chave: key, pergunta: message, modo: mode.value, consulta: consult, anexos: attachments }),
      headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin', signal: controller.signal,
    })
    await readStream(response, id)
    question.value = ''
    chosen.value = []
    await list()
  } catch (issue) {
    if (!(issue instanceof DOMException && issue.name === 'AbortError')) problem.value = (issue as Error).message
  } finally {
    busy.value = false
    preview.value = []
    waiting.value = ''
    pendingKey.value = pendingConversation.value = ''
    controller = undefined
  }
}
async function stop() {
  const id = pendingConversation.value
  const key = pendingKey.value
  if (!id || !key) return
  controller?.abort()
  await api(root(id) + '/mensagens/' + key + '/cancelar', payload({})).catch(() => {})
  await run(() => open(id, true))
}
async function older() {
  if (!active.value || !active.value.anteriores) return
  const id = active.value.id
  const earlier = await api<Details>(root(id) + '?antes_de=' + active.value.anteriores)
  if (active.value?.id === id) {
    active.value.mensagens = [...earlier.mensagens, ...active.value.mensagens]
    active.value.anteriores = earlier.anteriores
  }
}
async function feedback(row: Message, useful: boolean) {
  if (!active.value) return
  await api(root(active.value.id) + '/mensagens/' + row.id + '/avaliacao', payload({ util: useful }, 'PUT'))
  row.avaliacao = useful
}
function format(fact: Fact) {
  if (fact.unidade === 'BRL') return money(fact.valor === null ? null : String(fact.valor))
  if (fact.valor === null) return 'Não informado'
  return fact.unidade === 'texto' ? String(fact.valor) : number.format(Number(fact.valor)) + ' ' + fact.unidade
}
function points(answer: Answer) {
  const values = answer.dados ?? []
  const unit = values.find(value => typeof value.valor === 'number')?.unidade
  return values.filter(item => unit && item.unidade === unit && typeof item.valor === 'number')
    .map(item => ({ nome: item.rotulo, total: Number(item.valor) }))
}
onBeforeUnmount(() => controller?.abort())
onMounted(() => {
  void run(async () => { state.value = await api<State>('/analise/chat/estado') })
  void list()
})
</script>

<template>
  <div class="page-heading"><div><h1>SIGA Inteligência</h1><p>Consulte o patrimônio, analise documentos e prepare tarefas.</p></div><Sparkles :size="24" aria-hidden="true" /></div>
  <p v-if="problem" class="error" role="alert">{{ problem }}</p>
  <p v-if="notice" class="notice" role="status" data-signal="success">{{ notice }}</p>
  <div class="intelligence-layout">
    <aside class="panel stack" aria-label="Minhas conversas">
      <button class="button primary" :disabled="busy || changing" @click="run(startAndReset)"><Plus :size="16" aria-hidden="true" /> Nova conversa</button>
      <form class="stack" @submit.prevent="run(() => list())">
        <label>Pesquisar conversas<input v-model.trim="search" maxlength="120" /></label>
        <label class="audit-checkbox"><input v-model="archived" type="checkbox" @change="run(() => list())" /> Arquivadas</label>
        <button class="button secondary">Pesquisar</button>
      </form>
      <p v-if="listing" class="muted" role="status">Carregando conversas…</p>
      <p v-else-if="listError" class="error" role="alert">{{ listError }}</p>
      <p v-else-if="!grouped.length" class="muted">Nenhuma conversa neste recorte.</p>
      <section v-for="[label, entries] in grouped" :key="label" class="chat-conversation-group">
        <h2>{{ label }}</h2>
        <div v-for="entry in entries" :key="entry.id" class="chat-conversation-row">
          <button class="button secondary chat-conversation" type="button"
            :aria-current="active?.id === entry.id ? 'page' : undefined" :disabled="busy || changing" @click="run(() => open(entry.id))">
            <MessageSquare :size="15" aria-hidden="true" /><span>{{ entry.titulo }}</span>
          </button>
          <button type="button" class="icon-button chat-pin" :aria-pressed="entry.fixada" :disabled="busy || changing"
            :aria-label="'Fixar conversa ' + entry.titulo" :title="entry.fixada ? 'Desafixar' : 'Fixar no topo'"
            @click="saveConversation({ fixada: !entry.fixada }, entry.id)"><Pin :size="16" aria-hidden="true" /></button>
        </div>
      </section>
      <button v-if="more" class="button secondary" :disabled="listing" @click="run(() => list(page + 1))">Mais conversas</button>
    </aside>

    <div class="stack chat-workspace">
      <section v-if="active" class="panel stack">
        <div class="chat-heading">
          <h2>{{ active.titulo }}</h2>
          <div class="report-actions">
            <button type="button" class="button secondary" :disabled="busy" @click="editing = !editing">Renomear</button>
            <button type="button" class="button secondary" :disabled="busy || changing" @click="saveConversation({ fixada: !active.fixada })"><Pin :size="15" aria-hidden="true" /> {{ active.fixada ? 'Desafixar' : 'Fixar' }}</button>
            <button type="button" class="button secondary" :disabled="busy || changing" @click="saveConversation({ arquivada: !active.arquivada })"><Archive :size="15" aria-hidden="true" /> {{ active.arquivada ? 'Restaurar' : 'Arquivar' }}</button>
            <button class="button secondary" type="button" :disabled="busy || changing" :aria-expanded="deleting"
              @click="deleting = !deleting"><Trash2 :size="15" aria-hidden="true" /> Excluir conversa</button>
          </div>
        </div>
        <div v-if="deleting" class="notice stack" data-signal="warning">
          <p>Excluir esta conversa da sua lista? Suas mensagens e anexos deixarão de estar acessíveis.</p>
          <div class="report-actions">
            <button type="button" class="button danger" :disabled="changing" @click="deleteConversation">Confirmar exclusão</button>
            <button type="button" class="button secondary" :disabled="changing" @click="deleting = false">Cancelar</button>
          </div>
        </div>
        <form v-if="editing" class="actions" @submit.prevent="saveConversation({ titulo: title })">
          <label>Novo título<input v-model.trim="title" maxlength="160" required /></label>
          <button class="button primary">Salvar título</button>
        </form>
        <button v-if="active.anteriores" class="button secondary" @click="run(older)">Carregar mensagens anteriores</button>
        <article v-for="row in active.mensagens" :key="row.id" class="stack chat-turn">
          <p class="chat-question">{{ row.pergunta }}</p>
          <section v-if="row.resposta" class="stack chat-answer">
            <p>{{ row.resposta.texto }}</p>
            <p v-if="row.resposta.aviso" class="notice">{{ row.resposta.aviso }}</p>
            <p v-if="row.resposta.escopo?.length" class="muted">{{ row.resposta.escopo.join(' · ') }}</p>
            <div v-if="row.resposta.destaques?.length">
              <h3>Destaques selecionados por {{ row.resposta.modelo }}</h3>
              <ul><li v-for="(fact, index) in row.resposta.destaques" :key="index">{{ fact.rotulo }} · {{ format(fact) }}</li></ul>
            </div>
            <div v-if="row.resposta.dados?.length" class="table-wrap" tabindex="0" role="region" aria-label="Resultados da consulta"><table>
              <thead><tr><th scope="col">Indicador calculado pelo SIGA</th><th scope="col">Resultado</th></tr></thead>
              <tbody><tr v-for="(fact, index) in row.resposta.dados" :key="index">
                <td><RouterLink v-if="fact.destino" :to="fact.destino">{{ fact.rotulo }}</RouterLink><template v-else>{{ fact.rotulo }}</template></td>
                <td>{{ format(fact) }}</td>
              </tr></tbody>
            </table></div>
            <button v-if="points(row.resposta).length >= 2" class="button secondary" type="button"
              :aria-expanded="charts.includes(row.id)" @click="charts = charts.includes(row.id) ? charts.filter(id => id !== row.id) : [...charts, row.id]">Alternar gráfico</button>
            <ChartPanel v-if="charts.includes(row.id)" title="Resultado da consulta" subtitle="Indicadores da mesma unidade"
              kind="horizontal" :points="points(row.resposta)" />
            <details v-for="(ref, index) in row.resposta.referencias" :key="index">
              <summary>{{ ref.arquivo }} · {{ ref.localizador }}</summary>
              <blockquote>{{ ref.trecho }}</blockquote>
              <a :href="'/api' + root(active.id) + '/anexos/' + ref.anexo_id">Baixar anexo de origem</a>
            </details>
            <details v-if="row.resposta.dados?.length">
              <summary>Exportar resultado</summary>
              <div class="report-actions">
                <a v-for="kind in ['xlsx','csv','txt','md']" :key="kind" class="button secondary"
                  :href="'/api' + root(active.id) + '/mensagens/' + row.id + '/artefato/' + kind">{{ kind.toUpperCase() }}</a>
              </div>
            </details>
            <div class="report-actions">
              <RouterLink v-for="source in row.resposta.fontes" :key="source.destino" :to="source.destino" class="button secondary">{{ source.rotulo }}</RouterLink>
              <a v-for="file in row.resposta.artefatos" :key="file.destino" class="button secondary" :href="file.destino">{{ file.rotulo }}</a>
            </div>
            <div v-if="row.estado === 'CONCLUIDA'" class="report-actions">
              <button class="button secondary" :aria-pressed="row.avaliacao === true" @click="run(() => feedback(row, true))">Útil</button>
              <button class="button secondary" :aria-pressed="row.avaliacao === false" @click="run(() => feedback(row, false))">Pouco útil</button>
            </div>
          </section>
          <p v-else class="muted">{{ row.estado === 'CANCELADA' ? 'Resposta cancelada.' : row.estado === 'FALHOU' ? 'Falha no processamento.' : 'Em processamento.' }}</p>
          <button v-if="['CANCELADA','FALHOU'].includes(row.estado)" class="button secondary" :disabled="busy"
            @click="question = row.pergunta">Reutilizar pergunta</button>
        </article>
        <p v-if="!active.mensagens.length && !busy" class="muted">Comece com uma pergunta ou selecione um modo.</p>
      </section>
      <section v-else class="panel stack">
        <h2>Como posso ajudar?</h2>
        <div class="report-actions">
          <button v-for="example in examples" :key="example" type="button" class="button secondary" @click="question = example">{{ example }}</button>
        </div>
      </section>
      <p v-if="waiting" class="notice" role="status">{{ waiting }}</p>
      <ul v-if="preview.length" class="panel">
        <li v-for="(value, index) in preview" :key="index">{{ value.rotulo }} · {{ format(value) }}</li>
      </ul>
      <p v-if="active?.arquivada" class="notice">Restaure a conversa para continuar.</p>
      <form v-else class="panel stack" aria-label="Enviar mensagem" @submit.prevent="send" @dragover.prevent @drop.prevent="attach($event.dataTransfer?.files ?? null)">
        <div class="form-grid">
          <label>Modo<select v-model="mode" :disabled="busy"><option v-for="(label, key) in options" :key="key" :value="key">{{ label }}</option></select></label>
          <label v-if="mode === 'consulta'">Ferramenta<select v-model="tool" :disabled="busy">
            <option value="">Inferir pela pergunta</option><option v-for="item in state?.ferramentas" :key="item.id" :value="item.id">{{ item.rotulo }}</option>
          </select></label>
          <label v-if="mode === 'consulta' && ['patrimonios','estoque'].includes(tool)">Termo opcional<input v-model.trim="term" maxlength="160" /></label>
          <label v-if="mode === 'consulta' && ['ficha','historico'].includes(tool)">Identificador da ficha<input v-model.number="assetId" type="number" min="1" /></label>
        </div>
        <label v-if="mode !== 'tarefas'">Sua pergunta<textarea v-model="question" rows="3" maxlength="6000" required :disabled="busy"
          @keydown.enter.exact.prevent="!$event.isComposing && send()" /></label>
        <input ref="input" type="file" accept=".pdf,.docx,.xlsx,.csv,.txt,.md,.json,.png,.jpg,.jpeg,.webp" multiple hidden
          @change="attach(($event.target as HTMLInputElement).files); ($event.target as HTMLInputElement).value = ''" />
        <ul v-if="files.length || active?.anexos.length" class="stack chat-files">
          <li v-for="(file, index) in files" :key="index">
            <span>{{ file.name }}</span><button class="button secondary" type="button" :disabled="busy" @click="files.splice(index, 1)">Remover</button>
          </li>
          <li v-for="file in active?.anexos" :key="file.id">
            <a :href="'/api' + root(active!.id) + '/anexos/' + file.id">{{ file.nome }}</a>
            <button class="button secondary" type="button" :aria-pressed="chosen.includes(file.id)" :disabled="busy" @click="choose(file.id)">
              {{ chosen.includes(file.id) ? 'Remover da mensagem' : 'Usar neste envio' }}
            </button>
            <small v-if="file.resumo.nota">{{ file.resumo.nota }}</small>
          </li>
        </ul>
        <div v-if="mode !== 'tarefas'" class="report-actions">
          <button type="button" class="button secondary" :disabled="busy" @click="input?.click()"><Paperclip :size="17" aria-hidden="true" /> Anexar</button>
          <button class="button primary" :disabled="busy || question.trim().length < 3"><Send :size="17" aria-hidden="true" /> Enviar</button>
          <button v-if="pendingKey" type="button" class="button secondary" @click="stop"><Square :size="15" aria-hidden="true" /> Cancelar resposta</button>
        </div>
        <button v-else-if="!active" class="button primary" type="button" @click="run(startAndReset)">Criar conversa para propor uma tarefa</button>
      </form>
      <IntelligenceProposals v-if="mode === 'tarefas' && active && !active.arquivada" :key="active.id" :conversation="active.id" />
      <p v-if="state?.provedor === 'gemini'" class="muted">{{ state.configurado
        ? 'Gemini configurado para homologação com dados fictícios. As consultas do SIGA são processadas localmente.'
        : 'Consultas locais disponíveis. Homologação do Gemini ainda sem configuração.' }}</p>
      <p v-else-if="state && !state.configurado" class="muted">Consultas e análises locais disponíveis.</p>
    </div>
  </div>
</template>

<style scoped>
.intelligence-layout { display: grid; grid-template-columns: minmax(185px, 245px) minmax(0, 1fr); gap: var(--space-gap); align-items: start; }
.chat-heading, .chat-files li { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.chat-conversation-group { display: grid; gap: 4px; }
.chat-conversation-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px; align-items: center; }
.chat-pin[aria-pressed="true"] { color: var(--brand); background: var(--subtle); }
.chat-conversation { justify-content: start; width: 100%; text-align: start; }
.chat-conversation svg { flex: none; }
.chat-conversation span, .chat-workspace { overflow-wrap: anywhere; min-width: 0; }
.chat-turn + .chat-turn { border-block-start: 1px solid var(--border); padding-block-start: var(--space-gap); }
.chat-question { padding: 12px; border-radius: var(--small-radius); background: var(--subtle); margin-inline-start: min(8%, 48px); white-space: pre-wrap; }
.chat-answer blockquote { color: var(--muted); white-space: pre-wrap; border-inline-start: 3px solid var(--border); padding-inline-start: 12px; }
@media (max-width: 760px) { .intelligence-layout { grid-template-columns: minmax(0, 1fr); } }
</style>
