<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { sectorLabel } from '../services/format'
import { spreadsheetLimitBytes, spreadsheetLimitMB } from '../services/spreadsheets'
import { api, query } from '../services/api'
import type { References } from '../types'

interface ImportItem { linha: number; numero: string; nome: string; campos_vazios: number; id?: number }
interface Preview {
  itens: ImportItem[]
  erros: { linha: number; mensagem: string; id?: number }[]
  avisos_duplicidade?: { linha: number; numero: string; motivo: string; id?: number }[]
  importados: number
}
const props = defineProps<{ references: References | null; initialSector?: string }>()
const initialBuilding = props.references?.setor_id.find(item => String(item.id) === props.initialSector)?.predio_id
const defaults = ref({ categoria_id: '', predio_id: initialBuilding == null ? '' : String(initialBuilding), setor_id: props.initialSector ?? '' })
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
const imported = ref<ImportItem[]>([])
const ready = computed(() => Object.values(defaults.value).every(Boolean))
function locationChanged(key: keyof typeof fields) {
  const sector = props.references?.setor_id.find(item => String(item.id) === defaults.value.setor_id)
  if (sector?.predio_id == null) return
  const building = String(sector.predio_id)
  if (key === 'setor_id') defaults.value.predio_id = building
  if (key === 'predio_id' && building !== defaults.value.predio_id) defaults.value.setor_id = ''
}
const fields = { categoria_id: 'Categoria', predio_id: 'Prédio', setor_id: 'Setor' }
const keys = Object.keys(fields) as (keyof typeof fields)[]
const template = 'data:text/csv;charset=utf-8,' + encodeURIComponent('numero_patrimonio;nome;descricao;fabricante;modelo;numero_serie;data_aquisicao;valor_aquisicao;estado_conservacao;responsavel;situacao\n')
function resetMapping() {
  columns.value = []
  mapping.value = []
  result.value = undefined
}
watch(defaults, () => { file.value = undefined; resetMapping(); error.value = ''; imported.value = [] }, { deep: true })
watch(mapping, () => { result.value = undefined }, { deep: true })
function choose(event: Event) {
  const input = event.target as HTMLInputElement
  file.value = input.files?.[0]
  resetMapping()
  imported.value = []
  error.value = ''
  if (file.value && file.value.size > spreadsheetLimitBytes) {
    file.value = undefined
    error.value = 'A planilha deve ter até ' + spreadsheetLimitMB + ' MB.'
  }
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
      imported.value = result.value.itens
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
    <p>Envie uma planilha que você já tem. Escolha a categoria, o prédio e o setor para o lote. Os campos opcionais vazios podem ser preenchidos depois na ficha.</p>
    <div class="form-grid">
      <label v-for="key in keys" :key="key">{{ fields[key] }}
        <select v-model="defaults[key]" :disabled="busy" @change="locationChanged(key)">
          <option value="">Selecione</option>
          <option v-for="entry in references?.[key]" :key="entry.id" :value="String(entry.id)">{{ key === 'setor_id' ? sectorLabel(entry, references?.predio_id) : entry.nome }}</option>
        </select>
      </label>
    </div>
    <p v-if="references && keys.some(key => !references?.[key].length)" class="notice">O upload precisa de pelo menos uma categoria, um prédio e um setor cadastrados.</p>
    <p><a :href="template" download="modelo-patrimonios.csv">Baixar modelo CSV</a> · XLSX ou CSV, até {{ spreadsheetLimitMB }} MB e 500 linhas. Formate o número patrimonial como texto para preservar zeros à esquerda.</p>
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
    <template v-if="imported.length">
      <p class="notice" role="status">{{ imported.length }} {{ imported.length === 1 ? 'bem cadastrado' : 'bens cadastrados' }} com histórico.</p>
      <ul class="overview-list">
        <li v-for="item in imported" :key="item.id">
          <RouterLink class="overview-link" :to="{ name: 'edit', params: { id: item.id } }">
            <span><strong>{{ item.nome }}</strong><small>{{ item.numero }} · {{ item.campos_vazios }} campos em branco</small></span>
            {{ item.campos_vazios ? 'Completar ficha' : 'Editar ficha' }}
          </RouterLink>
        </li>
      </ul>
    </template>
    <template v-if="result">
      <p>{{ result.itens.length }} {{ result.itens.length === 1 ? 'bem válido' : 'bens válidos' }} · {{ result.erros.length }} {{ result.erros.length === 1 ? 'linha com erro' : 'linhas com erro' }}</p>
      <p v-if="result.erros.length"><a :href="errorReport" download="erros-importacao.csv">Baixar relatório de erros</a></p>
      <ul v-if="result.erros.length" class="error"><li v-for="issue in result.erros" :key="issue.linha">Linha {{ issue.linha }} · {{ issue.mensagem }}
        <RouterLink v-if="issue.id" :to="{ name: 'detail', params: { id: issue.id } }">Ver ficha existente</RouterLink>
      </li></ul>
      <div v-if="result.avisos_duplicidade?.length" class="duplicate-warning stack">
        <h3>Possíveis duplicidades na planilha</h3>
        <ul><li v-for="(warning, i) in result.avisos_duplicidade" :key="i">
          Linha {{ warning.linha }} · {{ warning.motivo }} ·
          <RouterLink v-if="warning.id" :to="{ name: 'detail', params: { id: warning.id } }">{{ warning.numero }}</RouterLink>
          <span v-else>{{ warning.numero }}</span>
        </li></ul>
      </div>
      <div v-if="result.itens.length" class="table-wrap" tabindex="0" role="region" aria-label="Prévia da importação"><table><thead><tr><th scope="col">Linha</th><th scope="col">Patrimônio</th><th scope="col">Nome</th><th scope="col">Campos em branco</th></tr></thead>
        <tbody><tr v-for="item in result.itens" :key="item.linha"><td>{{ item.linha }}</td><td>{{ item.numero }}</td><td>{{ item.nome }}</td><td>{{ item.campos_vazios }}</td></tr></tbody></table></div>
      <button class="button primary" type="button" :disabled="busy || !!result.erros.length" @click="send('confirm')">Confirmar importação</button>
    </template>
  </section>
</template>
