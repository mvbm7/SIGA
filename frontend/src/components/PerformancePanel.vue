<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import ChartPanel from './ChartPanel.vue'
import { api, query } from '../services/api'
import { useConquests } from '../stores/conquests'

interface Entry { id: number; tipo: string; xp: number; ocorrido_em: string; regra: string; motivo: string | null; status: string; origem: string; contribuicao_id: number | null }
const kinds: Record<string, string> = { CADASTRO: 'Cadastro completo', COMPLEMENTACAO: 'Ficha complementada', RECOMPENSA: 'Meta ou desafio' }
const store = useConquests()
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
const rows = ref<Entry[]>([])
const total = ref(0)
const error = ref('')
const saved = ref(false)
const busy = ref(false)
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeZone: 'America/Fortaleza' })
watch(() => store.profile, profile => {
  if (profile) prefs.value = { participar: profile.participar, ranking: profile.ranking, avisos: profile.avisos }
}, { immediate: true })
async function history(next = 1) {
  if (!store.active || !store.profile) return
  try {
    const data = await api<{ itens: Entry[]; total: number }>('/conquistas/historico?' + query({ pagina: next, tipo: filter.value }))
    rows.value = data.itens
    total.value = data.total
    page.value = next
  } catch (issue) { error.value = (issue as Error).message }
}
watch([() => Boolean(store.profile), filter], () => history(), { immediate: true })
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
    <h3>Conquistas</h3>
    <ul class="stack">
      <li v-for="badge in store.profile.medalhas" :key="badge.codigo">
        <strong>{{ badge.nome }}</strong> · {{ badge.progresso }} de {{ badge.meta }} · {{ kinds[badge.tipo] }}
        <small>{{ badge.desbloqueada_em ? 'Desbloqueada em ' + date.format(new Date(badge.desbloqueada_em)) : 'Ainda bloqueada' }}</small>
      </li>
    </ul>
    <ChartPanel v-if="points.length" title="Contribuições validadas" subtitle="Atividades que geraram experiência"
      :points="points" kind="horizontal" unit="contribuições" />
    <ChartPanel v-if="store.profile.evolucao.length > 1" title="Evolução do XP" subtitle="Últimos 12 meses"
      :points="store.profile.evolucao" kind="line" unit="XP" />
    <ChartPanel v-if="store.profile.categorias_xp.length" title="XP por categoria" subtitle="Saldo por tipo de contribuição"
      :points="store.profile.categorias_xp.map(point => ({ ...point, nome: kinds[point.nome] ?? point.nome }))" kind="horizontal" unit="XP" />
    <h3 v-if="store.profile.niveis_alcancados.length">Níveis alcançados</h3>
    <ul v-if="store.profile.niveis_alcancados.length"><li v-for="item in store.profile.niveis_alcancados" :key="item.nivel">
      Nível {{ item.nivel }} · {{ date.format(new Date(item.ocorrido_em)) }}
    </li></ul>
    <h3>Histórico de XP</h3>
    <label>Tipo<select v-model="filter"><option value="">Todos</option><option v-for="(label, key) in kinds" :key="key" :value="key">{{ label }}</option></select></label>
    <p v-if="!rows.length">Nenhum lançamento no período.</p>
    <div v-else class="table-wrap"><table><thead><tr>
      <th scope="col">Data</th><th scope="col">Contribuição</th><th scope="col">XP</th><th scope="col">Estado</th><th scope="col">Regra e motivo</th>
    </tr></thead><tbody><tr v-for="row in rows" :key="row.origem + row.id">
      <td>{{ date.format(new Date(row.ocorrido_em)) }}</td><td>{{ kinds[row.tipo] ?? row.tipo }}</td>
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
