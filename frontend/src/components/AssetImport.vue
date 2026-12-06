<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, query } from '../services/api'
import type { References } from '../types'

interface Preview {
  itens: { linha: number; numero: string; nome: string }[]
  erros: { linha: number; mensagem: string }[]
  importados: number
}
const props = defineProps<{ references: References | null; initialSector?: string }>()
const defaults = ref({ categoria_id: '', predio_id: '', setor_id: props.initialSector ?? '' })
const file = ref<File>()
const result = ref<Preview>()
const columns = ref<string[]>([])
const mapping = ref<string[]>([])
const destinations = {
  numero_patrimonio: 'Número patrimonial', nome: 'Nome', descricao: 'Descrição', fabricante: 'Fabricante',
  modelo: 'Modelo', numero_serie: 'Número de série', data_aquisicao: 'Data de aquisição',
  valor_aquisicao: 'Valor de aquisição', estado_conservacao: 'Conservação', responsavel: 'Responsável', situacao: 'Situação',
}
const validMapping = computed(() => {
  const fields = mapping.value.filter(Boolean)
  return fields.includes('numero_patrimonio') && fields.includes('nome') && new Set(fields).size === fields.length
})
const errorReport = computed(() => 'data:text/csv;charset=utf-8,' + encodeURIComponent('linha;mensagem\n' +
  (result.value?.erros ?? []).map(issue => issue.linha + ';"' + issue.mensagem.replaceAll('"', '""') + '"').join('\n')))
const busy = ref(false)
const error = ref('')
const count = ref(0)
const ready = computed(() => Object.values(defaults.value).every(Boolean))
const fields = { categoria_id: 'Categoria', predio_id: 'Prédio', setor_id: 'Setor' }
const keys = Object.keys(fields) as (keyof typeof fields)[]
const template = 'data:text/csv;charset=utf-8,' + encodeURIComponent('numero_patrimonio;nome;descricao;fabricante;modelo;numero_serie;data_aquisicao;valor_aquisicao;estado_conservacao;responsavel;situacao\n')
function resetMapping() {
  columns.value = []
  mapping.value = []
  result.value = undefined
}
watch(defaults, () => { file.value = undefined; resetMapping(); error.value = ''; count.value = 0 }, { deep: true })
watch(mapping, () => { result.value = undefined }, { deep: true })
function choose(event: Event) {
  const input = event.target as HTMLInputElement
  file.value = input.files?.[0]
  resetMapping()
  count.value = 0
  error.value = ''
  input.value = ''
}
async function send(mode: 'columns' | 'preview' | 'confirm') {
  if (!file.value || !ready.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const params = query({ ...defaults.value, formato: file.value.name.split('.').pop()?.toLowerCase() ?? '',
      confirmar: String(mode === 'confirm'), colunas: String(mode === 'columns'),
      mapeamento: mode === 'columns' ? null : JSON.stringify(mapping.value) })
    const path = '/importacoes/bens?' + params
    const options = { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file.value }
    if (mode === 'columns') {
      const header = await api<{ colunas: string[]; mapeamento: string[] }>(path, options)
      columns.value = header.colunas
      mapping.value = header.mapeamento
      return
    }
    result.value = await api<Preview>(path, options)
    if (mode === 'confirm') {
      count.value = result.value.importados
      file.value = undefined
      resetMapping()
    }
  } catch (issue) {
    error.value = (issue as Error).message
    if (mode === 'confirm') result.value = undefined
  } finally { busy.value = false }
}
</script>

<template>
  <section class="panel stack" aria-labelledby="import-title">
    <h2 id="import-title">Importar planilha</h2>
    <p>Selecione a categoria, o prédio e o setor que serão usados para todos os bens do arquivo.</p>
    <div class="form-grid">
      <label v-for="key in keys" :key="key">{{ fields[key] }}
        <select v-model="defaults[key]" :disabled="busy">
          <option value="">Selecione</option>
          <option v-for="entry in references?.[key]" :key="entry.id" :value="String(entry.id)">{{ entry.nome }}</option>
        </select>
      </label>
    </div>
    <p v-if="references && keys.some(key => !references?.[key].length)" class="notice">O upload precisa de pelo menos uma categoria, um prédio e um setor cadastrados.</p>
    <p><a :href="template" download="modelo-patrimonios.csv">Baixar modelo CSV</a> · XLSX ou CSV, até 2 MB e 500 linhas. Formate o número patrimonial como texto para preservar zeros à esquerda.</p>
    <label>Arquivo da planilha<input type="file" accept=".xlsx,.csv" :disabled="!ready || busy" @change="choose"></label>
    <p v-if="file">{{ file.name }}</p>
    <button v-if="!columns.length" class="button secondary" type="button" :disabled="!file || !ready || busy" @click="send('columns')">Ler colunas</button>
    <fieldset v-else class="stack">
      <legend>Mapeamento de colunas</legend>
      <p>Associe cada coluna ao campo da ficha. Número patrimonial e nome são obrigatórios.</p>
      <div class="form-grid">
        <label v-for="(column, index) in columns" :key="index" v-show="column">{{ column }} (coluna {{ index + 1 }})
          <select v-model="mapping[index]" :disabled="busy">
            <option value="">Ignorar esta coluna</option>
            <option v-for="(label, field) in destinations" :key="field" :value="field">{{ label }}</option>
          </select>
        </label>
      </div>
      <button class="button secondary" type="button" :disabled="!validMapping || busy" @click="send('preview')">Gerar prévia</button>
    </fieldset>
    <p v-if="busy" role="status">Processando planilha…</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="count" class="notice" role="status">{{ count }} bens cadastrados com histórico.</p>
    <template v-if="result">
      <p>{{ result.itens.length }} bens válidos · {{ result.erros.length }} linhas com erro</p>
      <p v-if="result.erros.length"><a :href="errorReport" download="erros-importacao.csv">Baixar relatório de erros</a></p>
      <ul v-if="result.erros.length" class="error"><li v-for="issue in result.erros" :key="issue.linha">Linha {{ issue.linha }} · {{ issue.mensagem }}</li></ul>
      <div v-if="result.itens.length" class="table-wrap"><table><thead><tr><th scope="col">Linha</th><th scope="col">Patrimônio</th><th scope="col">Nome</th></tr></thead>
        <tbody><tr v-for="item in result.itens" :key="item.linha"><td>{{ item.linha }}</td><td>{{ item.numero }}</td><td>{{ item.nome }}</td></tr></tbody></table></div>
      <button class="button primary" type="button" :disabled="busy || !!result.erros.length" @click="send('confirm')">Confirmar importação</button>
    </template>
  </section>
</template>
