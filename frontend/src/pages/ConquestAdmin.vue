<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, query } from '../services/api'
import type { References } from '../types'

interface Challenge {
  id: number; titulo: string; descricao: string; tipo: string; objetivo: number; minimo: number
  recompensa: number; coletivo: boolean; inicio: string; fim: string; setor_id: number | null
  participantes: number[]; estado: string; status: string; progresso: number
}
interface Review { id: number; bem_id: number; tipo: string; motivo: string; ocorrido_em: string }
const defaultForm = () => ({
  titulo: '', descricao: '', tipo: 'CADASTRO', coletivo: true, objetivo: 1, minimo: 1, recompensa: 0,
  inicio: '', fim: '', setor_id: null as number | null, participantes: [] as number[],
})
const form = ref(defaultForm())
const draft = ref<number>()
const items = ref<Challenge[]>([])
const reviews = ref<Review[]>([])
const participants = ref<{ id: number; nome: string }[]>([])
const references = ref<References>()
const participantSearch = ref('')
const editing = ref(false)
const reviewed = ref<Review>()
const reviewId = ref<number>()
const selected = ref<Challenge>()
const reason = ref('')
const page = ref(1)
const total = ref(0)
const error = ref('')
const busy = ref(false)
const notice = ref('')
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Fortaleza' })

async function run(operation: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  notice.value = error.value = ''
  try { await operation() }
  catch (issue) { error.value = (issue as Error).message }
  finally { busy.value = false }
}
async function itemsFor(next = 1) {
  const list = await api<{ itens: Challenge[]; total: number }>('/conquistas/desafios?' + query({ pagina: next }))
  items.value = list.itens
  total.value = list.total
  page.value = next
}
async function load() {
  await itemsFor(page.value)
  reviews.value = (await api<{ itens: Review[] }>('/conquistas/revisoes')).itens
  references.value ??= await api<References>('/referencias')
}
async function searchParticipants() {
  participants.value = (await api<{ itens: { id: number; nome: string }[] }>(
    '/conquistas/elegiveis?' + query({ q: participantSearch.value }),
  )).itens
}
function localInput(value: string) {
  const instant = new Date(value)
  return new Date(instant.getTime() - instant.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
function edit(item?: Challenge) {
  editing.value = true
  draft.value = item?.id
  form.value = item ? {
    titulo: item.titulo, descricao: item.descricao, tipo: item.tipo, coletivo: item.coletivo,
    objetivo: item.objetivo, minimo: item.minimo, recompensa: item.recompensa, setor_id: item.setor_id,
    participantes: [...item.participantes], inicio: localInput(item.inicio), fim: localInput(item.fim),
  } : defaultForm()
}
async function save() {
  await api(draft.value ? '/conquistas/desafios/' + draft.value : '/conquistas/desafios', {
    method: draft.value ? 'PUT' : 'POST',
    body: JSON.stringify({
      ...form.value, inicio: new Date(form.value.inicio).toISOString(), fim: new Date(form.value.fim).toISOString(),
    }),
  })
  editing.value = false
  await load()
  notice.value = 'Rascunho salvo.'
}
async function transition(item: Challenge, action: string) {
  await api('/conquistas/desafios/' + item.id + '/estado', {
    method: 'PUT', body: JSON.stringify({ acao: action, motivo: action === 'CANCELAR' ? reason.value : null }),
  })
  selected.value = undefined
  reason.value = ''
  await load()
  notice.value = 'Estado do desafio atualizado.'
}
async function review(id: number, decision: string) {
  await api('/conquistas/revisoes/' + id, {
    method: 'PUT', body: JSON.stringify({ decisao: decision, motivo: reason.value.trim() }),
  })
  reviewed.value = undefined
  reviewId.value = undefined
  reason.value = ''
  await load()
  notice.value = 'Decisão registrada.'
}
onMounted(() => run(load))
</script>

<template>
  <div class="page-heading"><div><h1>Administração de Conquistas</h1><p>Configure desafios e revise contribuições com justificativa.</p></div>
    <button class="button primary" type="button" :disabled="busy" @click="edit()">Novo desafio</button></div>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-if="notice" class="notice" role="status">{{ notice }}</p>
  <form v-if="editing" class="panel stack mb-5" @submit.prevent="run(save)">
    <h2>{{ draft ? 'Editar rascunho' : 'Novo desafio' }}</h2>
    <div class="form-grid">
      <label>Título<input v-model="form.titulo" maxlength="160" required></label>
      <label>Descrição<input v-model="form.descricao" maxlength="1000" required></label>
      <label>Contribuição<select v-model="form.tipo"><option value="CADASTRO">Cadastro completo</option><option value="COMPLEMENTACAO">Complementação</option></select></label>
      <label>Setor<select v-model="form.setor_id"><option :value="null">Todos</option>
        <option v-for="sector in references?.setor_id" :key="sector.id" :value="sector.id">{{ sector.nome }}</option>
      </select></label>
      <label>Objetivo<input v-model.number="form.objetivo" type="number" min="1" max="100000" required></label>
      <label>Mínimo individual<input v-model.number="form.minimo" type="number" min="1" :max="form.objetivo" required></label>
      <label>Recompensa em XP<input v-model.number="form.recompensa" type="number" min="0" required></label>
      <label class="audit-checkbox"><input v-model="form.coletivo" type="checkbox"> Meta coletiva</label>
      <label>Início (horário local)<input v-model="form.inicio" type="datetime-local" required></label>
      <label>Fim (horário local)<input v-model="form.fim" type="datetime-local" required></label>
    </div>
    <fieldset class="stack"><legend>Participantes elegíveis</legend>
      <p>Sem seleção, a meta aceita todos os estagiários participantes.</p>
      <label>Pesquisar participantes<input v-model="participantSearch" maxlength="80"></label>
      <div><button type="button" class="button secondary" :disabled="busy" @click="run(searchParticipants)">Buscar participantes</button></div>
      <label v-for="candidate in participants" :key="candidate.id" class="audit-checkbox">
        <input v-model="form.participantes" type="checkbox" :value="candidate.id"> {{ candidate.nome }}
      </label>
      <p>{{ form.participantes.length }} selecionados</p>
    </fieldset>
    <div class="actions"><button type="button" class="button secondary" @click="editing = false">Cancelar</button>
      <button type="submit" class="button primary" :disabled="busy">Salvar rascunho</button></div>
  </form>
  <section class="panel stack mb-5">
    <h2>Desafios</h2>
    <p v-if="!items.length">Nenhum desafio cadastrado.</p>
    <div v-for="item in items" :key="item.id" class="stack conquest-admin-item">
      <strong>{{ item.titulo }}</strong>
      <p>{{ item.status }} · {{ item.progresso }} de {{ item.objetivo }} · Até {{ date.format(new Date(item.fim)) }}</p>
      <div class="heading-actions">
        <button v-if="item.estado === 'RASCUNHO'" class="button secondary" type="button" @click="edit(item)">Editar</button>
        <button v-if="item.estado === 'RASCUNHO'" class="button secondary" type="button" :disabled="busy"
          @click="run(() => transition(item, 'PUBLICAR'))">Publicar</button>
        <button v-if="item.estado === 'PUBLICADO'" class="button secondary" type="button" :disabled="busy"
          @click="run(() => transition(item, 'ENCERRAR'))">Encerrar</button>
        <button v-if="['RASCUNHO','PUBLICADO'].includes(item.estado)" class="button secondary" type="button"
          @click="selected = item; reviewed = undefined; reason = ''">Cancelar desafio</button>
      </div>
    </div>
    <form v-if="selected" class="stack" @submit.prevent="run(() => transition(selected!, 'CANCELAR'))">
      <label>Justificativa para cancelar {{ selected.titulo }}<textarea v-model="reason" required minlength="5" maxlength="600" /></label>
      <button class="button danger" :disabled="busy">Confirmar cancelamento</button>
    </form>
    <div v-if="total > 15" class="pagination">
      <button class="button secondary" type="button" :disabled="page === 1 || busy" @click="run(() => itemsFor(page - 1))">Anterior</button>
      <span>Página {{ page }}</span>
      <button class="button secondary" type="button" :disabled="page * 15 >= total || busy" @click="run(() => itemsFor(page + 1))">Próxima</button>
    </div>
  </section>
  <section class="panel stack">
    <h2>Revisar contribuições</h2>
    <p v-if="!reviews.length">Nenhuma contribuição pendente.</p>
    <div v-for="item in reviews" :key="item.id" class="heading-actions">
      <RouterLink :to="{ name: 'detail', params: { id: item.bem_id } }">Bem #{{ item.bem_id }}</RouterLink>
      <span>{{ item.motivo }}</span>
      <button class="button secondary" type="button" @click="reviewed = item; selected = undefined; reason = ''">Revisar contribuição #{{ item.id }}</button>
    </div>
    <form v-if="reviewed" class="stack" @submit.prevent>
      <label>Justificativa<textarea v-model="reason" required minlength="5" maxlength="600" /></label>
      <div class="heading-actions">
        <button class="button primary" type="button" :disabled="busy || reason.trim().length < 5"
          @click="run(() => review(reviewed!.id, 'VALIDADA'))">Validar</button>
        <button class="button secondary" type="button" :disabled="busy || reason.trim().length < 5"
          @click="run(() => review(reviewed!.id, 'REJEITADA'))">Rejeitar</button>
      </div>
    </form>
    <form class="stack" @submit.prevent="reviewId && run(() => review(reviewId!, 'INVALIDADA'))">
      <h3>Invalidar contribuição validada</h3>
      <label>Identificador da contribuição<input v-model.number="reviewId" type="number" min="1" required></label>
      <label>Justificativa<textarea v-model="reason" required minlength="5" maxlength="600" /></label>
      <div><button class="button danger" :disabled="busy">Invalidar contribuição</button></div>
    </form>
  </section>
</template>
