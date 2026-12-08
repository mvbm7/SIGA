<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, query } from '../services/api'
import { activityColumns, useProfilePreferences } from '../stores/profilePreferences'
import { useSession } from '../stores/session'

interface Event { id: number; origem: string; titulo: string; acao: string; referencia: number | null; bem: number | null; data: string; situacao: string | null }
const names: Record<string, string> = {
  patrimonio: 'Cadastro patrimonial', estoque: 'Estoque patrimonial', auditoria: 'Auditoria patrimonial',
  conquistas: 'Conquistas', duplicidades: 'Duplicidades', planilhas: 'Planilhas',
}
const props = defineProps<{ recent?: boolean; source?: string; action?: string; context?: Record<string, string> }>()
const preferences = useProfilePreferences()
const session = useSession()
const filters = ref({ origem: props.source ?? '', q: '', ordem: preferences.values.ordem })
const view = ref<'linha' | 'tabela'>('linha')
const page = ref(1)
const data = ref<{ itens: Event[]; mais: boolean }>()
const detail = ref<Event>()
const loading = ref(false)
const error = ref('')
let generation = 0
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeZone: 'America/Fortaleza' })
const hour = new Intl.DateTimeFormat('pt-BR', { timeStyle: 'short', timeZone: 'America/Fortaleza' })
const groups = computed(() => {
  const days = new Map<string, Event[]>()
  for (const event of data.value?.itens ?? []) {
    const day = date.format(new Date(event.data))
    const entries = days.get(day)
    if (entries) entries.push(event)
    else days.set(day, [event])
  }
  return [...days]
})
const allowed = computed(() => Object.entries(names).filter(([name]) => name !== 'auditoria' || session.user?.perfil === 'TITULAR'))

function link(event: Event) {
  if (event.origem === 'patrimonio' && event.bem) return '/patrimonios/' + event.bem
  if (event.origem === 'duplicidades') return '/patrimonios/duplicidades?suspeita=' + event.referencia
  if (event.origem === 'estoque') return '/estoque'
  if (event.origem === 'planilhas') return event.acao === 'IMPORTACAO' ? '/historico?lote=' + event.referencia : '/planilhas'
  if (event.origem === 'conquistas') return '/perfil?aba=conquistas'
  return null
}
async function load(next = 1) {
  const request = ++generation
  loading.value = true
  error.value = ''
  detail.value = undefined
  try {
    const result = await api<{ itens: Event[]; mais: boolean }>('/usuarios/me/atividades?' + query({
      ...props.context, ...filters.value, acao: props.action ?? '', pagina: next, limite: props.recent ? 10 : preferences.values.linhas,
    }))
    if (request === generation) { data.value = result; page.value = next }
  } catch (issue) { if (request === generation) error.value = (issue as Error).message }
  finally { if (request === generation) loading.value = false }
}
watch(() => [props.source, props.action, props.context, preferences.values.linhas], () => {
  filters.value.origem = props.source ?? ''
  void load()
}, { immediate: true })
</script>

<template>
  <section class="panel stack">
    <h2>{{ recent ? 'Minha atividade recente' : 'Minhas atividades' }}</h2>
    <form v-if="!recent" class="stack" @submit.prevent="load(1)">
      <div class="form-grid">
        <label>Pesquisar ação ou identificador<input v-model="filters.q" maxlength="100"></label>
        <label>Módulo<select v-model="filters.origem"><option value="">Todos</option><option v-for="[key, name] in allowed" :key="key" :value="key">{{ name }}</option></select></label>
        <label>Ordem<select v-model="filters.ordem"><option value="recentes">Mais recentes</option><option value="antigas">Mais antigas</option></select></label>
        <label>Visualização<select v-model="view"><option value="linha">Linha do tempo</option><option value="tabela">Tabela</option></select></label>
      </div>
      <div><button class="button secondary" :disabled="loading">Buscar atividades</button></div>
    </form>
    <p v-if="loading" role="status">Carregando atividades…</p>
    <p v-else-if="error" role="alert" class="error">{{ error }}</p>
    <p v-else-if="!data?.itens.length">Nenhuma atividade no recorte.</p>
    <template v-else>
      <section v-for="[day, events] in view === 'linha' ? groups : []" :key="day" class="stack">
        <h3>{{ day }}</h3>
        <ul class="profile-activity">
          <li v-for="event in events" :key="event.origem + event.id">
            <strong>{{ event.titulo }}</strong>
            <span>{{ names[event.origem] }} · {{ hour.format(new Date(event.data)) }}</span>
            <div><button type="button" class="button secondary" @click="detail = event">Ver atividade</button></div>
          </li>
        </ul>
      </section>
      <div v-if="view === 'tabela'" class="table-wrap" tabindex="0" role="region" aria-label="Atividades da conta"><table>
        <thead><tr><th v-for="key in preferences.values.colunas" :key="key" scope="col">{{ activityColumns[key] }}</th><th scope="col">Detalhes</th></tr></thead>
        <tbody><tr v-for="event in data.itens" :key="event.origem + event.id">
          <td v-for="key in preferences.values.colunas" :key="key">
            {{ key === 'data' ? date.format(new Date(event.data)) + ' · ' + hour.format(new Date(event.data))
              : key === 'modulo' ? names[event.origem] : event.titulo }}
          </td>
          <td><button class="button secondary" @click="detail = event">Ver atividade</button></td>
        </tr></tbody>
      </table></div>
      <div v-if="detail" class="notice stack" role="region" aria-label="Detalhes da atividade">
        <strong>{{ detail.titulo }}</strong>
        <span>{{ names[detail.origem] }} · {{ date.format(new Date(detail.data)) }} {{ hour.format(new Date(detail.data)) }}</span>
        <span v-if="detail.referencia != null">Registro #{{ detail.referencia }}</span>
        <span v-if="detail.situacao">Situação {{ detail.situacao.toLowerCase() }}</span>
        <div class="actions"><RouterLink v-if="link(detail)" class="button secondary" :to="link(detail)!">Abrir módulo de origem</RouterLink>
          <button class="button secondary" @click="detail = undefined">Fechar detalhes</button></div>
      </div>
      <div v-if="!recent && (page > 1 || data.mais)" class="actions">
        <button class="button secondary" :disabled="page <= 1" @click="load(page - 1)">Anterior</button>
        <button class="button secondary" :disabled="!data.mais" @click="load(page + 1)">Próxima</button>
      </div>
    </template>
  </section>
</template>
