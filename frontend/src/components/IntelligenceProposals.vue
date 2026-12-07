<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api } from '../services/api'

interface Proposal {
  id: string; operacao: string; estado: string; expira_em: string; justificativa: string
  anterior: { patrimonio?: string; valor?: string; grupo?: { nome: string }; bens?: Record<string, { patrimonio: string; nome: string }> }
  parametros: { ficha?: { numero_patrimonio: string; nome: string }; campo?: string; valor?: string; bem_ids?: number[] }
  registro_id?: number; destino?: string
}
const props = defineProps<{ conversation: string }>()
const labels: Record<string, string> = { ENTRADA: 'Registrar entrada', SAIDA: 'Registrar saída', RESERVA: 'Solicitar reserva',
  EDITAR: 'Corrigir ficha', CADASTRAR: 'Cadastrar bem', PENDENTE: 'Aguardando confirmação', CONFIRMADA: 'Executada',
  CANCELADA: 'Cancelada', OBSOLETA: 'Expirada' }
const fields: Record<string, string> = { descricao: 'Descrição', estado_conservacao: 'Conservação', fabricante: 'Fabricante',
  modelo: 'Modelo', numero_serie: 'Série' }
const records = ref<Proposal[]>([])
const selection = ref<Record<string, number[]>>({})
const operation = ref('RESERVA')
const groups = ref<{ id: number; nome: string }[]>([])
const group = ref(0)
const ids = ref('')
const asset = ref<number>()
const number = ref('')
const name = ref('')
const field = ref('descricao')
const value = ref('')
const reason = ref('')
const busy = ref(false)
const error = ref('')
const notice = ref('')
const confirmation = ref<string>()
const root = computed(() => '/analise/conversas/' + props.conversation + '/propostas')
const operational = computed(() => ['ENTRADA', 'SAIDA', 'RESERVA'].includes(operation.value))
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Fortaleza' })

async function load() {
  const paths = root.value
  busy.value = true
  error.value = ''
  try {
    const [data, stock] = await Promise.all([api<{ itens: Proposal[] }>(paths),
      api<{ grupos: { id: number; nome: string; ativo: boolean }[] }>('/estoque')])
    if (paths !== root.value) return
    records.value = data.itens
    groups.value = stock.grupos.filter(item => item.ativo)
    selection.value = Object.fromEntries(data.itens.map(row => [row.id, row.parametros.bem_ids ?? []]))
  } catch (issue) { error.value = (issue as Error).message }
  finally { busy.value = false }
}
async function run(task: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = notice.value = ''
  try { await task() }
  catch (issue) { error.value = (issue as Error).message }
  finally { busy.value = false }
}
function save() {
  void run(async () => {
    const request = { operacao: operation.value, justificativa: reason.value.trim(), ...(operational.value
      ? { grupo_id: group.value, bem_ids: ids.value.split(/[,\s]+/).filter(Boolean).map(Number) }
      : operation.value === 'EDITAR' ? { bem_id: asset.value, campo: field.value, valor: value.value.trim() }
        : { ficha: { numero_patrimonio: number.value.trim(), nome: name.value.trim() } }) }
    const row = await api<Proposal>(root.value, { method: 'POST', body: JSON.stringify(request) })
    records.value.unshift(row)
    selection.value[row.id] = row.parametros.bem_ids ?? []
    reason.value = ''
    notice.value = 'Proposta criada para revisão.'
  })
}
function change(row: Proposal, action: 'confirmar' | 'cancelar') {
  void run(async () => {
    const body = action === 'confirmar' ? {
      confirmar: true, ...(row.parametros.bem_ids ? { bens_selecionados: selection.value[row.id] } : {}),
    } : {}
    const result = await api<Proposal>(root.value + '/' + row.id + '/' + action, { method: 'POST', body: JSON.stringify(body) })
    records.value = records.value.map(item => item.id === result.id ? result : item)
    confirmation.value = undefined
    notice.value = action === 'confirmar' ? 'Operação registrada no SIGA.' : 'Proposta cancelada.'
  })
}
watch(() => props.conversation, () => { confirmation.value = undefined; void load() }, { immediate: true })
</script>

<template>
  <section class="panel stack">
    <h2>Propostas de alteração</h2>
    <form class="stack" @submit.prevent="save">
      <label>Operação<select v-model="operation"><option v-for="key in ['ENTRADA','SAIDA','RESERVA','EDITAR','CADASTRAR']" :key="key" :value="key">{{ labels[key] }}</option></select></label>
      <template v-if="operational">
        <label>Grupo de estoque<select v-model.number="group"><option :value="0" disabled>Selecione</option><option v-for="item in groups" :key="item.id" :value="item.id">{{ item.nome }}</option></select></label>
        <label>Identificadores internos dos bens, separados por vírgula<input v-model="ids" maxlength="240" required /></label>
        <p>A confirmação registra a solicitação ou a operação pendente no estoque. As etapas de aprovação ou confirmação seguem as regras do módulo.</p>
      </template>
      <template v-else-if="operation === 'EDITAR'">
        <label>Identificador da ficha<input v-model.number="asset" type="number" min="1" required /></label>
        <label>Campo<select v-model="field"><option v-for="(label, key) in fields" :key="key" :value="key">{{ label }}</option></select></label>
        <label>Novo valor<input v-model.trim="value" maxlength="160" required /></label>
      </template>
      <template v-else>
        <label>Número patrimonial<input v-model.trim="number" maxlength="80" required /></label>
        <label>Nome do bem<input v-model.trim="name" maxlength="160" required /></label>
      </template>
      <label>Justificativa<textarea v-model.trim="reason" maxlength="160" rows="2" required /></label>
      <div><button class="button secondary" :disabled="busy || (operational && !group)">Preparar proposta</button></div>
    </form>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="notice" role="status">{{ notice }}</p>
    <article v-for="row in records" :key="row.id" class="panel stack">
      <h3>{{ labels[row.operacao] }} · {{ labels[row.estado] }}</h3>
      <p>{{ row.justificativa }}</p>
      <p v-if="row.estado === 'PENDENTE'">Válida até {{ date.format(new Date(row.expira_em)) }}</p>
      <p v-if="row.anterior.grupo">Grupo {{ row.anterior.grupo.nome }}</p>
      <fieldset v-if="row.anterior.bens && selection[row.id]" class="stack">
        <legend>Bens envolvidos</legend>
        <label v-for="(item, key) in row.anterior.bens" :key="key" class="audit-checkbox">
          <input v-model="selection[row.id]" type="checkbox" :value="Number(key)" :disabled="row.estado !== 'PENDENTE'">
          {{ item.patrimonio }} · {{ item.nome }}
        </label>
      </fieldset>
      <p v-if="row.parametros.campo">{{ fields[row.parametros.campo] }} · {{ row.anterior.patrimonio }}<br>
        Atual {{ row.anterior.valor || 'Sem valor' }}<br>Novo {{ row.parametros.valor }}</p>
      <p v-if="row.parametros.ficha">{{ row.parametros.ficha.numero_patrimonio }} · {{ row.parametros.ficha.nome }}</p>
      <div v-if="row.estado === 'PENDENTE'" class="actions">
        <button v-if="confirmation !== row.id" class="button primary" :disabled="busy" @click="confirmation = row.id">Revisar confirmação</button>
        <button v-else class="button primary" :disabled="busy || (row.parametros.bem_ids && !selection[row.id]?.length)"
          @click="change(row, 'confirmar')">Confirmar operação selecionada</button>
        <button class="button secondary" :disabled="busy" @click="change(row, 'cancelar')">Cancelar proposta</button>
      </div>
      <RouterLink v-if="row.destino" :to="row.destino">Abrir registro {{ row.registro_id ? '#' + row.registro_id : '' }}</RouterLink>
    </article>
  </section>
</template>
