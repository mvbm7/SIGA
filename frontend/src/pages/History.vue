<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, query } from '../services/api'

interface Log { id: number; bem_id: number; autor: string; acao: string; campos: string[]; numero_patrimonio: string; ocorrido_em: string }
interface Result { itens: Log[]; total: number; exportacao_disponivel: boolean }
const route = useRoute()
const result = ref<Result>()
const page = ref(1)
const loading = ref(false)
const error = ref('')
const format = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'medium', timeZone: 'America/Fortaleza' })
let request = 0
async function load(next = 1) {
  const current = ++request
  loading.value = true
  error.value = ''
  try {
    const response = await api<Result>('/historico?' + query({ pagina: next, bem_id: typeof route.query.bem === 'string' ? route.query.bem : null, lote_id: typeof route.query.lote === 'string' ? route.query.lote : null }))
    if (current !== request) return
    result.value = response
    page.value = next
  } catch (issue) {
    if (current === request) error.value = (issue as Error).message
  } finally {
    if (current === request) loading.value = false
  }
}
watch([() => route.query.bem, () => route.query.lote], () => load(), { immediate: true })
</script>

<template>
  <div class="page-heading"><div><h1>Histórico cadastral</h1><p>Registros de ontem e hoje · horário de Fortaleza.</p></div>
    <a v-if="result?.exportacao_disponivel" class="button secondary" href="/api/historico/mensal">Baixar planilha do mês anterior</a>
  </div>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-else-if="loading" class="panel empty" role="status">Carregando histórico…</p>
  <p v-else-if="!result?.itens.length" class="panel empty">Nenhuma alteração no período.</p>
  <section v-else class="panel">
    <div class="table-wrap" tabindex="0" role="region" aria-label="Alterações cadastrais"><table><thead><tr><th scope="col">Patrimônio</th><th scope="col">Quem</th><th scope="col">Ação</th><th scope="col">Data e hora</th></tr></thead>
      <tbody><tr v-for="item in result.itens" :key="item.id"><td><RouterLink :to="'/patrimonios/' + item.bem_id">{{ item.numero_patrimonio }}</RouterLink></td><td>{{ item.autor }}</td><td>{{ item.acao }}<details v-if="item.campos.length"><summary>Campos alterados</summary>{{ item.campos.map(field => field.replace(/_id$/, '').replaceAll('_', ' ')).join(', ') }}</details></td><td>{{ format.format(new Date(item.ocorrido_em)) }}</td></tr></tbody>
    </table></div>
    <div class="pagination"><button class="button secondary" :disabled="page === 1" @click="load(page - 1)">Anterior</button><span>Página {{ page }}</span><button class="button secondary" :disabled="page * 20 >= result.total" @click="load(page + 1)">Próxima</button></div>
  </section>
</template>
