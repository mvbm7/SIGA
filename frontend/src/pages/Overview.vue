<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Archive, ArrowRight, ChartNoAxesCombined, FileSpreadsheet, History, Sparkles } from '@lucide/vue'
import { api } from '../services/api'
import ConquestOverview from '../components/ConquestOverview.vue'
import DuplicateMonitor from '../components/DuplicateMonitor.vue'
import PatrimonySummary from '../components/PatrimonySummary.vue'
import type { Asset, Dashboard } from '../types'

const shortcuts = [
  { label: 'Planilhas', description: 'Consultar e enviar planilhas de processos', icon: FileSpreadsheet, to: { name: 'spreadsheets' } },
  { label: 'Análise inteligente', description: 'Explorar os indicadores em linguagem natural', icon: Sparkles, to: { name: 'intelligence' } },
  { label: 'Histórico cadastral', description: 'Consultar alterações nas fichas', icon: History, to: { name: 'history' } },
  { label: 'Relatórios e indicadores', description: 'Analisar dados e exportar relatórios', icon: ChartNoAxesCombined, to: { name: 'reports' } },
]
const recent = ref<{ itens: Asset[] }>()
const summary = ref<Dashboard>()
const summaryError = ref('')
const error = ref('')
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeZone: 'America/Fortaleza' })
async function load() {
  error.value = ''
  try {
    recent.value = await api('/bens?ordem=criado_em&direcao=desc&limite=6')
  } catch (issue) {
    error.value = (issue as Error).message
  }
}
async function loadSummary() {
  summaryError.value = ''
  try {
    summary.value = await api<Dashboard>('/dashboard')
  } catch (issue) {
    summaryError.value = (issue as Error).message
  }
}
onMounted(() => {
  void loadSummary()
  void load()
})
</script>

<template>
  <div class="page-heading">
    <div><h1>Visão geral</h1><p>Acesse as rotinas do patrimônio e acompanhe os cadastros recentes.</p></div>
    <RouterLink class="button secondary" :to="{ name: 'assets' }"><Archive :size="18" aria-hidden="true" /> Ver patrimônios</RouterLink>
  </div>
  <PatrimonySummary v-if="summary" :data="summary" />
  <div v-else-if="summaryError" class="panel stack mb-5">
    <p class="error" role="alert">{{ summaryError }}</p>
    <button class="button secondary" type="button" @click="loadSummary">Recarregar resumo</button>
  </div>
  <p v-else class="panel empty mb-5" role="status">Carregando resumo patrimonial…</p>
  <DuplicateMonitor />
  <div class="overview-layout">
    <section class="panel stack" aria-labelledby="recent-title">
      <h2 id="recent-title">Bens cadastrados recentemente</h2>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button v-if="error" class="button secondary" type="button" @click="load">Tentar novamente</button>
      <p v-else-if="!recent" role="status">Carregando cadastros…</p>
      <template v-else>
        <ul v-if="recent.itens.length" class="overview-list">
          <li v-for="asset in recent.itens" :key="asset.id">
            <RouterLink class="overview-link" :to="{ name: 'detail', params: { id: asset.id } }">
              <span><strong>{{ asset.nome }}</strong><small>{{ asset.numero_patrimonio }}</small></span>
              <time :datetime="asset.criado_em">{{ date.format(new Date(asset.criado_em)) }}</time>
            </RouterLink>
          </li>
        </ul>
        <p v-else>Nenhum bem cadastrado.</p>
      </template>
    </section>
    <section class="panel stack" aria-labelledby="shortcuts-title">
      <h2 id="shortcuts-title">Acesso rápido</h2>
      <ul class="overview-list">
        <li v-for="item in shortcuts" :key="item.label">
          <RouterLink class="overview-link" :to="item.to">
            <component :is="item.icon" :size="20" aria-hidden="true" />
            <span><strong>{{ item.label }}</strong><small>{{ item.description }}</small></span>
            <ArrowRight :size="18" aria-hidden="true" />
          </RouterLink>
        </li>
      </ul>
    </section>
  </div>
  <ConquestOverview />
</template>
