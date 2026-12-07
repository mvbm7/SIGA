<script setup lang="ts">
import { onMounted, ref } from 'vue'
import ChartPanel from './ChartPanel.vue'
import { api } from '../services/api'

interface Metrics {
  pendentes: number; alta: number; revisadas: number; corrigidas: number; confirmadas: number; bens: number
  periodo_dias: number; criterios: { chave: string; total: number }[]
  identificacoes: Record<string, number>; correcoes: Record<string, number>
}
const metrics = ref<Metrics>()
const error = ref('')
const criteria: Record<string, string> = { SERIE_IGUAL: 'Série idêntica', SERIE_PROXIMA: 'Série semelhante', DADOS_COINCIDENTES: 'Dados coincidentes' }
const cards = [
  { key: 'pendentes', label: 'Suspeitas pendentes', query: { status: 'ATIVAS' } },
  { key: 'alta', label: 'Alta confiança', query: { status: 'ATIVAS', confianca: 'ALTA' } },
  { key: 'revisadas', label: 'Suspeitas revisadas', query: { status: 'REVISADAS' } },
  { key: 'corrigidas', label: 'Duplicidades corrigidas', query: { status: 'CORRIGIDA' } },
] as const
async function load() {
  try { metrics.value = await api<Metrics>('/duplicidades/indicadores') }
  catch (issue) { error.value = (issue as Error).message }
}
onMounted(load)
</script>

<template>
  <section class="panel stack duplicate-monitor" aria-labelledby="duplicates-heading">
    <div class="global-panel-heading"><h2 id="duplicates-heading">Monitoramento de duplicidades</h2>
      <RouterLink class="button secondary" :to="{ name: 'duplicates' }">Revisar suspeitas</RouterLink>
    </div>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-else-if="!metrics" role="status">Carregando indicadores…</p>
    <template v-else>
      <div class="cards">
        <RouterLink v-for="card in cards" :key="card.key" class="panel metric"
          :to="{ name: 'duplicates', query: card.query }"><h3>{{ card.label }}</h3><strong>{{ metrics[card.key] }}</strong></RouterLink>
      </div>
      <p>Bens envolvidos nas suspeitas ativas {{ metrics.bens }} · Duplicidades confirmadas em tratamento {{ metrics.confirmadas }}</p>
      <div class="charts-grid" v-if="metrics.criterios.length || Object.keys(metrics.identificacoes).length > 1 || Object.keys(metrics.correcoes).length > 1">
        <ChartPanel v-if="metrics.criterios.length" title="Suspeitas por critério" subtitle="Suspeitas ativas por evidência principal"
          kind="horizontal" unit="suspeitas" :points="metrics.criterios.map(item => ({ ...item, nome: criteria[item.chave] }))">
          <template #group="{ point }"><RouterLink :to="{ name: 'duplicates', query: { status: 'ATIVAS', criterio: point.chave } }">{{ point.nome }}</RouterLink></template>
        </ChartPanel>
        <ChartPanel v-if="Object.keys(metrics.identificacoes).length > 1" title="Identificações recentes"
          :subtitle="'Últimos ' + metrics.periodo_dias + ' dias'" kind="line" unit="suspeitas"
          :points="Object.entries(metrics.identificacoes).sort().map(([nome, total]) => ({ nome, total }))" />
        <ChartPanel v-if="Object.keys(metrics.correcoes).length > 1" title="Correções recentes"
          :subtitle="'Últimos ' + metrics.periodo_dias + ' dias'" kind="line" unit="correções"
          :points="Object.entries(metrics.correcoes).sort().map(([nome, total]) => ({ nome, total }))" />
      </div>
    </template>
  </section>
</template>
