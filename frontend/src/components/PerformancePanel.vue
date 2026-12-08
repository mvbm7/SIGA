<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { Medal } from '@lucide/vue'
import { useRoute } from 'vue-router'
import ChartPanel from './ChartPanel.vue'
import { api, query } from '../services/api'
import { useProfilePreferences } from '../stores/profilePreferences'
import { useConquests } from '../stores/conquests'

defineProps<{ gallery?: boolean }>()
interface Ranking { posicao: number | null; xp_proprio: number | null; inicio: string | null; itens: { nome: string; posicao: number; xp: number }[] }
interface Goal { id: number; titulo: string; descricao: string; status: string; fim: string; objetivo: number; progresso: number; minha_contribuicao: number; recompensa: number; tipo: string; minimo: number; coletivo: boolean }
interface Entry { bem_id?: number; validado_em?: string; id: number; tipo: string; xp: number; ocorrido_em: string; regra: string; motivo: string | null; status: string; origem: string; contribuicao_id: number | null }
const kinds: Record<string, string> = { CADASTRO: 'Cadastro completo', COMPLEMENTACAO: 'Ficha complementada', RECOMPENSA: 'Meta ou desafio' }
const store = useConquests()
const profilePrefs = useProfilePreferences()
const route = useRoute()
const heading = ref<HTMLElement>()
watch([() => route.query.aba, () => store.profile], async ([tab, profile], previous) => {
  if (tab === 'conquistas' && profile && (!previous?.[1] || previous[0] !== tab)) {
    await nextTick()
    heading.value?.focus()
  }
}, { immediate: true })
const prefs = ref({ participar: false, ranking: false, avisos: true })
const page = ref(1)
const filter = ref('')
const statusFilter = ref('')
const from = ref('')
const to = ref('')
const badgeFilter = ref('')
const badgeKind = ref('')
const period = ref<'semanal' | 'mensal' | 'geral'>('mensal')
const ranking = ref<Ranking>()
const goals = ref<Goal[]>([])
const goalPage = ref(1)
const goalTotal = ref(0)
const badges = computed(() => (store.profile?.medalhas ?? []).filter(badge =>
  (!badgeKind.value || badge.tipo === badgeKind.value)
    && (!badgeFilter.value || Boolean(badge.desbloqueada_em) === (badgeFilter.value === 'obtidas'))))
let historyRequest = 0
let rankingRequest = 0
async function loadRanking() {
  if (!store.active) return
  const request = ++rankingRequest
  try {
    const result = await api<Ranking>('/conquistas/ranking?' + query({ periodo: period.value }))
    if (request === rankingRequest) ranking.value = result
  } catch (issue) { if (request === rankingRequest) error.value = (issue as Error).message }
}
async function loadGoals(next = 1) {
  if (!store.active) return
  try {
    const result = await api<{ itens: Goal[]; total: number }>('/conquistas/desafios?pagina=' + next)
    goals.value = result.itens
    goalTotal.value = result.total
    goalPage.value = next
  } catch (issue) { error.value = (issue as Error).message }
}
watch([() => store.active, period], loadRanking, { immediate: true })
watch(() => store.active, () => loadGoals(), { immediate: true })
const rows = ref<Entry[]>([])
const total = ref(0)
const error = ref('')
const saved = ref(false)
const busy = ref(false)
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Fortaleza' })
watch(() => store.profile, profile => {
  if (profile) prefs.value = { participar: profile.participar, ranking: profile.ranking, avisos: profile.avisos }
}, { immediate: true })
async function history(next = 1) {
  if (!store.active || !store.profile) return
  const request = ++historyRequest
  try {
    const data = await api<{ itens: Entry[]; total: number }>('/conquistas/historico?' + query({
      pagina: next, tipo: filter.value, situacao: statusFilter.value, inicio: from.value, fim: to.value,
    }))
    if (request !== historyRequest) return
    rows.value = data.itens
    total.value = data.total
    page.value = next
  } catch (issue) { error.value = (issue as Error).message }
}
watch([() => Boolean(store.profile), filter, statusFilter, from, to], () => history(), { immediate: true })
async function featureBadge(code: string) {
  const selection = profilePrefs.values.medalhas
  const medals = selection.includes(code) ? selection.filter(item => item !== code) : [...selection, code]
  busy.value = true
  error.value = ''
  try { await profilePrefs.save({ ...profilePrefs.values, medalhas: medals }) }
  catch (issue) { error.value = (issue as Error).message }
  finally { busy.value = false }
}
async function save() {
  busy.value = true
  error.value = ''
  saved.value = false
  try {
    await api('/conquistas/preferencias', { method: 'PUT', body: JSON.stringify(prefs.value) })
    await store.load(true)
    await history()
    saved.value = true
  } catch (issue) { error.value = (issue as Error).message }
  finally { busy.value = false }
}
const points = computed(() => Object.entries(store.profile?.contribuicoes ?? {})
  .map(([kind, count]) => ({ nome: kinds[kind] ?? kind, total: count })))
</script>

<template>
  <section v-if="store.active && store.profile" class="panel stack performance-panel" aria-labelledby="performance-heading">
    <h2 id="performance-heading" ref="heading" tabindex="-1">Meu desempenho</h2>
    <form class="stack" @submit.prevent="save">
      <label class="audit-checkbox"><input v-model="prefs.participar" type="checkbox"> Participar do programa Conquistas</label>
      <label class="audit-checkbox"><input v-model="prefs.ranking" type="checkbox" :disabled="!prefs.participar"> Mostrar meu nome no ranking</label>
      <label class="audit-checkbox"><input v-model="prefs.avisos" type="checkbox"> Receber avisos de conquistas e desafios</label>
      <div><button type="submit" class="button secondary" :disabled="busy">Salvar preferências</button></div>
    </form>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="saved" role="status">Preferências salvas.</p>
    <p>Nível {{ store.profile.nivel }} · {{ store.profile.titulo }} · {{ store.profile.xp }} XP válidos</p>
    <progress :value="store.profile.progresso" max="100" aria-label="Progresso do nível" />
    <p>{{ store.profile.proximo === null ? 'Nível máximo' : store.profile.faltam + ' XP para o próximo nível' }} · {{ store.profile.pendentes }} contribuições pendentes</p>
    <p>Posição semanal {{ store.profile.posicoes.semanal ?? '—' }} · Mensal {{ store.profile.posicoes.mensal ?? '—' }} · Geral {{ store.profile.posicoes.geral ?? '—' }}</p>
    <p>{{ store.profile.xp_semanal }} XP na semana · {{ store.profile.xp_mensal }} XP no mês · {{ store.profile.xp_pendente }} XP pendentes</p>
    <h3 v-if="gallery">Conquistas</h3>
    <div v-if="gallery" class="form-grid">
      <label>Estado da medalha<select v-model="badgeFilter"><option value="">Todas</option><option value="obtidas">Obtidas</option><option value="bloqueadas">Bloqueadas</option></select></label>
      <label>Categoria da medalha<select v-model="badgeKind"><option value="">Todas</option><option v-for="(label, key) in kinds" :key="key" :value="key">{{ label }}</option></select></label>
    </div>
    <p v-if="gallery && !badges.length">Nenhuma medalha nesta seleção.</p>
    <ul v-if="gallery && badges.length" class="stack">
      <li v-for="badge in badges" :key="badge.codigo">
        <Medal :size="18" aria-hidden="true" /> <strong>{{ badge.nome }}</strong> · {{ badge.progresso }} de {{ badge.meta }} · {{ kinds[badge.tipo] }}
        <small>{{ badge.desbloqueada_em ? 'Desbloqueada em ' + date.format(new Date(badge.desbloqueada_em)) : 'Ainda bloqueada' }}</small>
        <button v-if="gallery && badge.desbloqueada_em" type="button" class="button secondary"
          :aria-pressed="profilePrefs.values.medalhas.includes(badge.codigo)"
          :disabled="busy || (profilePrefs.values.medalhas.length >= 3 && !profilePrefs.values.medalhas.includes(badge.codigo))"
          @click="featureBadge(badge.codigo)">{{ profilePrefs.values.medalhas.includes(badge.codigo) ? 'Remover destaque' : 'Destacar no perfil' }}</button>
      </li>
    </ul>
    <ChartPanel v-if="!gallery && points.length" title="Contribuições validadas" subtitle="Atividades que geraram experiência"
      :points="points" kind="horizontal" unit="contribuições" />
    <ChartPanel v-if="!gallery && store.profile.evolucao.length > 1" title="Evolução do XP" subtitle="Últimos 12 meses"
      :points="store.profile.evolucao" kind="line" unit="XP" />
    <ChartPanel v-if="!gallery && store.profile.categorias_xp.length" title="XP por categoria" subtitle="Saldo por tipo de contribuição"
      :points="store.profile.categorias_xp.map(point => ({ ...point, nome: kinds[point.nome] ?? point.nome }))" kind="horizontal" unit="XP" />
    <h3 v-if="store.profile.niveis_alcancados.length">Níveis alcançados</h3>
    <ul v-if="store.profile.niveis_alcancados.length"><li v-for="item in store.profile.niveis_alcancados" :key="item.nivel">
      Nível {{ item.nivel }} · {{ date.format(new Date(item.ocorrido_em)) }}
    </li></ul>
    <template v-if="gallery">
      <h3>Ranking da equipe</h3>
      <label>Período do ranking<select v-model="period"><option value="semanal">Semanal</option><option value="mensal">Mensal</option><option value="geral">Geral</option></select></label>
      <p v-if="ranking?.posicao">Sua posição {{ ranking.posicao }}º · {{ ranking.xp_proprio }} XP válidos</p>
      <p v-if="ranking?.inicio">Período iniciado em {{ date.format(new Date(ranking.inicio)) }}</p>
      <ol v-if="ranking?.itens.length"><li v-for="(item, index) in ranking.itens" :key="index">{{ item.posicao }}º · {{ item.nome }} · {{ item.xp }} XP</li></ol>
      <p v-else>Nenhuma posição disponível neste período.</p>
      <h3>Desafios e metas coletivas</h3>
      <p v-if="!goals.length">Nenhum desafio disponível.</p>
      <details v-for="goal in goals" :key="goal.id">
        <summary>{{ goal.titulo }} · {{ goal.status.toLowerCase() }}</summary>
        <p>{{ goal.descricao }}</p>
        <p>Critério {{ kinds[goal.tipo] ?? goal.tipo }}<span v-if="goal.coletivo"> · Mínimo individual {{ goal.minimo }}</span></p>
        <p>{{ goal.coletivo ? 'Progresso coletivo' : 'Progresso individual' }} {{ goal.progresso }} de {{ goal.objetivo }} · Sua contribuição {{ goal.minha_contribuicao }}</p>
        <p>Prazo {{ date.format(new Date(goal.fim)) }}<span v-if="goal.recompensa"> · {{ goal.recompensa }} XP previstos</span></p>
      </details>
      <div v-if="goalTotal > 15" class="actions">
        <button class="button secondary" :disabled="goalPage === 1" @click="loadGoals(goalPage - 1)">Desafios anteriores</button>
        <button class="button secondary" :disabled="goalPage * 15 >= goalTotal" @click="loadGoals(goalPage + 1)">Próximos desafios</button>
      </div>
    </template>
    <h3>Histórico de XP</h3>
    <label>Tipo<select v-model="filter"><option value="">Todos</option><option v-for="(label, key) in kinds" :key="key" :value="key">{{ label }}</option></select></label>
    <div class="form-grid">
      <label>Desde<input v-model="from" type="date"></label><label>Até<input v-model="to" type="date"></label>
      <label>Situação<select v-model="statusFilter"><option value="">Todas</option>
        <option v-for="status in ['VALIDADA','PENDENTE','REJEITADA','INVALIDADA']" :key="status" :value="status">{{ status.toLowerCase() }}</option>
      </select></label>
    </div>
    <p v-if="!rows.length">Nenhum lançamento no período.</p>
    <div v-else class="table-wrap" tabindex="0" role="region" aria-label="Contribuições registradas"><table><thead><tr>
      <th scope="col">Data</th><th scope="col">Contribuição</th><th scope="col">XP</th><th scope="col">Estado</th><th scope="col">Regra e motivo</th>
    </tr></thead><tbody><tr v-for="row in rows" :key="row.origem + row.id">
      <td>{{ date.format(new Date(row.ocorrido_em)) }}
        <small v-if="row.validado_em"> · Validada em {{ date.format(new Date(row.validado_em)) }}</small></td>
      <td>{{ kinds[row.tipo] ?? row.tipo }}<small v-if="row.xp < 0"> · Estorno</small>
        <RouterLink v-if="row.bem_id" :to="{ name: 'detail', params: { id: row.bem_id } }"> · Bem #{{ row.bem_id }}</RouterLink></td>
      <td>{{ row.xp }}</td><td>{{ { VALIDADA: 'Validada', INVALIDADA: 'Invalidada', REJEITADA: 'Rejeitada', PENDENTE: 'Pendente' }[row.status] }}
        <small v-if="row.contribuicao_id"> · #{{ row.contribuicao_id }}</small></td><td>{{ row.regra }}<small v-if="row.motivo"> · {{ row.motivo }}</small></td>
    </tr></tbody></table></div>
    <div v-if="total > 20" class="pagination">
      <button class="button secondary" :disabled="page <= 1" @click="history(page - 1)">Anterior</button>
      <span>Página {{ page }}</span>
      <button class="button secondary" :disabled="page * 20 >= total" @click="history(page + 1)">Próxima</button>
    </div>
  </section>
</template>
