<script setup lang="ts">
import { ref, watch } from 'vue'
import AccountAvatar from './AccountAvatar.vue'
import { api, query } from '../services/api'
import { useConquests } from '../stores/conquests'

interface Ranking { posicao: number | null; itens: { nome: string; avatar_chave?: string | null; iniciais: string; xp: number; nivel: number; posicao: number; voce: boolean }[] }
interface Challenge { id: number; titulo: string; objetivo: number; progresso: number; fim: string; recompensa: number; status: string }
const state = useConquests()
const period = ref<'semanal' | 'mensal' | 'geral'>('mensal')
const ranking = ref<Ranking>()
const goals = ref<Challenge[]>([])
const error = ref('')
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeZone: 'America/Fortaleza' })
let request = 0
async function load() {
  if (!state.active) return
  const current = ++request
  error.value = ''
  try {
    const [scores, challenges] = await Promise.all([
      api<Ranking>('/conquistas/ranking?' + query({ periodo: period.value })),
      api<{ itens: Challenge[] }>('/conquistas/desafios'),
    ])
    if (current !== request) return
    ranking.value = scores
    goals.value = challenges.itens.filter(item => item.status === 'ATIVO')
  } catch (issue) {
    if (current === request) error.value = (issue as Error).message
  }
}
watch([() => state.active, period], load, { immediate: true })
</script>

<template>
  <section v-if="state.active" class="panel stack conquest-overview" aria-labelledby="team-highlights">
    <div class="global-panel-heading"><h2 id="team-highlights">Destaques da equipe</h2>
      <RouterLink class="button secondary" :to="{ name: state.admin ? 'conquest-admin' : 'profile', query: state.admin ? {} : { aba: 'conquistas' } }">
        {{ state.admin ? 'Gerenciar desafios' : 'Meu desempenho' }}
      </RouterLink>
    </div>
    <label>Período<select v-model="period"><option value="semanal">Semanal</option><option value="mensal">Mensal</option><option value="geral">Geral</option></select></label>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else-if="!ranking" role="status">Carregando destaques…</p>
    <p v-else-if="!ranking.itens.length">Nenhum destaque no período.</p>
    <ol v-else class="stack">
      <li v-for="entry in ranking.itens" :key="entry.nome + entry.iniciais + entry.posicao + entry.voce" class="conquest-rank">
        <span class="avatar"><AccountAvatar :nome="entry.nome" :foto="entry.avatar_chave" /></span><span>{{ entry.posicao }}º · {{ entry.nome }}{{ entry.voce ? ' (você)' : '' }}</span>
        <small>Nível {{ entry.nivel }} · {{ entry.xp }} XP</small>
      </li>
    </ol>
    <p v-if="ranking?.posicao">Sua posição no período {{ ranking.posicao }}º.</p>
    <p v-if="state.profile?.participar">Meu progresso no mês {{ state.profile.xp_mensal }} XP · nível {{ state.profile.nivel }}.</p>
    <h3>Metas e desafios ativos</h3>
    <p v-if="!goals.length">Nenhuma meta ativa.</p>
    <ul v-else class="stack">
      <li v-for="goal in goals" :key="goal.id">
        <strong>{{ goal.titulo }}</strong>
        <p>{{ goal.progresso }} de {{ goal.objetivo }} · Até {{ date.format(new Date(goal.fim)) }} <span v-if="goal.recompensa">· {{ goal.recompensa }} XP</span></p>
        <progress class="xp-meter" :value="Math.min(goal.progresso, goal.objetivo)" :max="goal.objetivo" :aria-label="'Progresso de ' + goal.titulo" />
      </li>
    </ul>
  </section>
</template>
