<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ArrowRight, Sparkles } from '@lucide/vue'
import { api } from '../services/api'
import { money, number } from '../services/format'

interface Fact { rotulo: string; valor: number | string | null; unidade: string }
interface Analysis { mensagem: string; dados: Fact[]; destaques: Fact[]; escopo: string[]; modelo: string | null }
const state = ref<{ configurado: boolean; modelo: string | null }>()
const question = ref('')
const result = ref<Analysis>()
const busy = ref(false)
const error = ref('')
const examples = [
  'Qual é o total de patrimônios?', 'Qual é a distribuição por setor?',
  'Quantos bens estão descartados?', 'Quais campos estão faltando?', 'Como foi a atividade da equipe no mês passado?',
]
async function submit() {
  if (busy.value || !question.value.trim()) return
  error.value = ''
  result.value = undefined
  busy.value = true
  try {
    result.value = await api<Analysis>('/analise', { method: 'POST', body: JSON.stringify({ pergunta: question.value }) })
  } catch (issue) {
    error.value = (issue as Error).message
  } finally {
    busy.value = false
  }
}
function format(fact: Fact) {
  if (fact.unidade === 'BRL') return money(fact.valor === null ? null : String(fact.valor))
  return fact.valor === null ? 'Não informado' : number.format(Number(fact.valor)) + ' ' + fact.unidade
}
onMounted(async () => {
  try {
    state.value = await api('/analise/estado')
  } catch (issue) {
    error.value = (issue as Error).message
  }
})
</script>

<template>
  <div class="page-heading"><div><h1>Análise inteligente</h1><p>Pergunte sobre os indicadores patrimoniais.</p></div><Sparkles :size="24" aria-hidden="true" /></div>
  <form class="panel stack mb-5" @submit.prevent="submit">
    <label>Sua pergunta<textarea v-model="question" rows="3" maxlength="500" required :disabled="busy" /></label>
    <div class="report-actions" aria-label="Perguntas sugeridas">
      <button v-for="example in examples" :key="example" type="button" class="button secondary" :disabled="busy" @click="question = example">{{ example }}</button>
    </div>
    <p v-if="state && !state.configurado" class="notice">O Ollama está desativado neste ambiente. Os indicadores do SIGA continuam disponíveis.</p>
    <div><button class="button primary" :disabled="busy || question.trim().length < 3">{{ busy ? 'Calculando indicadores…' : 'Consultar' }} <ArrowRight :size="17" aria-hidden="true" /></button></div>
  </form>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-if="busy" role="status">Consultando dados patrimoniais…</p>
  <section v-if="result" class="panel stack" aria-labelledby="analysis-result">
    <h2 id="analysis-result">Resultado da consulta</h2>
    <p role="status">{{ result.mensagem }}</p>
    <p v-if="result.escopo.length" class="muted">{{ result.escopo.join(' · ') }}</p>
    <div v-if="result.destaques.length">
      <h3>Destaques selecionados por {{ result.modelo }}</h3>
      <ul><li v-for="fact in result.destaques" :key="fact.rotulo">{{ fact.rotulo }} · <strong>{{ format(fact) }}</strong></li></ul>
    </div>
    <div v-if="result.dados.length" class="table-wrap">
      <table><thead><tr><th scope="col">Indicador calculado pelo SIGA</th><th scope="col">Resultado</th></tr></thead>
        <tbody><tr v-for="fact in result.dados" :key="fact.rotulo"><td>{{ fact.rotulo }}</td><td>{{ format(fact) }}</td></tr></tbody>
      </table>
    </div>
  </section>
</template>
