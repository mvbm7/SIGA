<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowLeft, Pencil, Save } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import { api, ApiError } from '../services/api'
import { money, sectorLabel } from '../services/format'
import DuplicateWarnings from '../components/DuplicateWarnings.vue'
import AssetImport from '../components/AssetImport.vue'
import ReferenceForm from '../components/ReferenceForm.vue'
import { useConquests } from '../stores/conquests'
import { useSession } from '../stores/session'
import type { Asset, AssetInput, Reference, References } from '../types'

const session = useSession()
const conquests = useConquests()
const route = useRoute()
const router = useRouter()
const empty: AssetInput = {
  numero_patrimonio: '', nome: '', descricao: null, categoria_id: null, fabricante: null,
  modelo: null, numero_serie: null, data_aquisicao: null, valor_aquisicao: null, estado_conservacao: null,
  predio_id: null, setor_id: null, sala_id: null, responsavel: null, situacao: null,
}
const references = ref<References | null>(null)
const record = ref<Asset | null>(null)
const form = ref<AssetInput>({ ...empty })
const fields = {
  numero_patrimonio: 'Número de patrimônio', nome: 'Nome', descricao: 'Descrição', categoria_id: 'Categoria',
  fabricante: 'Fabricante', modelo: 'Modelo', numero_serie: 'Número de série', data_aquisicao: 'Data de aquisição',
  valor_aquisicao: 'Valor de aquisição', estado_conservacao: 'Estado de conservação', predio_id: 'Prédio',
  setor_id: 'Setor', sala_id: 'Sala', responsavel: 'Responsável', situacao: 'Situação',
} satisfies Record<keyof AssetInput, string>
const fieldKeys = Object.keys(fields) as (keyof AssetInput)[]
const simpleFields = ['fabricante', 'modelo', 'numero_serie', 'estado_conservacao', 'responsavel', 'situacao'] as const
const referenceFields = ['categoria_id', 'predio_id', 'setor_id', 'sala_id'] as const
const view = computed(() => route.name === 'detail')
const create = computed(() => route.name === 'create')
const spreadsheetMode = computed(() => create.value && route.query.modo === 'planilha')
const listQuery = computed(() => Object.fromEntries(
  ['q', 'categoria_id', 'setor_id', 'predio_id', 'estado_conservacao', 'ordem', 'direcao']
    .filter(key => typeof route.query[key] === 'string').map(key => [key, route.query[key]]),
))
const title = computed(() => create.value ? 'Cadastro de bens' : view.value ? 'Ficha patrimonial' : 'Editar patrimônio')
const initialSector = computed(() => {
  const sector = route.query.setor
  return typeof sector === 'string' && references.value?.setor_id.some(item => String(item.id) === sector) ? sector : ''
})
const loading = ref(true)
const saving = ref(false)
const experience = ref(0)
const saved = ref<{ id: number; message: string }>()
const error = ref('')
const invalid = ref<string[]>([])
const conflictingId = ref<number>()
const canWrite = computed(() => Boolean(references.value && (create.value || record.value)))
function choices(key: typeof referenceFields[number]) {
  const options = references.value?.[key] ?? []
  if (key === 'sala_id') return references.value?.sala_id.filter(room => room.predio_id === form.value.predio_id) ?? []
  if (key === 'setor_id') return references.value?.setor_id.filter(option =>
    references.value?.setores_escrita.includes(option.id) &&
    (form.value.predio_id === null || option.predio_id == null || option.predio_id === form.value.predio_id)) ?? []
  return options
}
function locationChanged(key: typeof referenceFields[number]) {
  const sector = references.value?.setor_id.find(item => item.id === form.value.setor_id)
  if (key === 'predio_id') {
    form.value.sala_id = null
    if (sector?.predio_id != null && sector.predio_id !== form.value.predio_id) form.value.setor_id = null
  } else if (key === 'setor_id' && sector?.predio_id != null && sector.predio_id !== form.value.predio_id) {
    form.value.predio_id = sector.predio_id
    form.value.sala_id = null
  }
}
function addCategory(category: Reference) {
  if (!references.value) return
  references.value.categoria_id = [...references.value.categoria_id, category]
    .sort((left, right) => left.nome.localeCompare(right.nome, 'pt-BR'))
  form.value.categoria_id = category.id
}
let request = 0
async function load() {
  const current = ++request
  loading.value = true
  error.value = ''
  invalid.value = []
  conflictingId.value = undefined
  record.value = null
  try {
    const [refs, asset] = await Promise.all([
      api<References>('/referencias'),
      create.value ? Promise.resolve(null) : api<Asset>('/bens/' + route.params.id),
    ])
    if (current !== request) return
    references.value = refs
    record.value = asset
    form.value = { ...empty }
    if (create.value && initialSector.value) {
      form.value.setor_id = Number(initialSector.value)
      locationChanged('setor_id')
    }
    if (asset) for (const key of fieldKeys) Object.assign(form.value, { [key]: asset[key] })
  } catch (issue) {
    if (current === request) error.value = (issue as Error).message
  } finally {
    if (current === request) loading.value = false
  }
}
watch(() => route.path, load, { immediate: true })
function display(key: keyof AssetInput) {
  const value = record.value?.[key]
  if (value == null || value === '') return 'Não informado'
  if (key === 'valor_aquisicao') return money(String(value))
  if (key === 'data_aquisicao') return String(value).split('-').reverse().join('/')
  if (key === 'categoria_id' || key === 'predio_id' || key === 'setor_id' || key === 'sala_id') {
    return references.value?.[key].find(item => item.id === value)?.nome ?? 'Não informado'
  }
  return value
}
async function submit() {
  if (saving.value || loading.value || !canWrite.value || view.value) return
  error.value = ''
  invalid.value = []
  conflictingId.value = undefined
  if (!form.value.nome.trim() || !form.value.numero_patrimonio.trim()) {
    error.value = 'Informe o nome e o número patrimonial.'
    return
  }
  const amount = form.value.valor_aquisicao?.trim().replace(',', '.')
  if (amount && !/^\d{1,14}(\.\d{1,2})?$/.test(amount)) {
    error.value = 'Informe um valor em reais com até duas casas decimais.'
    invalid.value = ['valor_aquisicao']
    return
  }
  const data = Object.fromEntries(Object.entries(form.value).map(([key, value]) => [
    key, typeof value === 'string' ? value.trim() || null : value,
  ]))
  data.valor_aquisicao = amount || null
  if (record.value) data.versao = record.value.versao
  saving.value = true
  try {
    const result = await api<Asset>(create.value ? '/bens' : '/bens/' + record.value?.id, {
      method: create.value ? 'POST' : 'PUT', body: JSON.stringify(data),
    })
    experience.value = result.xp_concedido ?? 0
    if (experience.value > 0 && session.user?.perfil === 'ESTAGIARIO') void conquests.load(true)
    saved.value = { id: result.id, message: create.value ? 'Patrimônio cadastrado.' : 'Alterações salvas.' }
    await router.push({ name: 'detail', params: { id: result.id }, query: listQuery.value })
  } catch (issue) {
    error.value = (issue as Error).message
    if (issue instanceof ApiError) {
      invalid.value = issue.fields
      conflictingId.value = issue.recordId
    }
  } finally { saving.value = false }
}
</script>

<template>
  <RouterLink class="back-link" :to="record || initialSector ? { name: 'sector-assets', params: { setor: record ? record.setor_id ?? 'sem-setor' : initialSector }, query: listQuery } : { name: 'assets' }"><ArrowLeft :size="16" /> {{ record || initialSector ? 'Voltar aos bens do setor' : 'Patrimônios' }}</RouterLink>
  <div class="page-heading"><div><h1>{{ title }}</h1><p v-if="record">{{ record.numero_patrimonio }} · {{ record.nome }}</p></div>
    <RouterLink v-if="view && canWrite && record" class="button primary" :to="{ name: 'edit', params: { id: record.id }, query: listQuery }"><Pencil :size="17" /> Editar ficha</RouterLink>
  </div>
  <nav v-if="create && references" class="actions mb-5" aria-label="Modo de cadastro">
    <RouterLink class="button" :class="spreadsheetMode ? 'secondary' : 'primary'" :aria-current="!spreadsheetMode ? 'page' : undefined"
      :to="{ name: 'create', query: { setor: initialSector || undefined } }">Preencher ficha</RouterLink>
    <RouterLink class="button" :class="spreadsheetMode ? 'primary' : 'secondary'" :aria-current="spreadsheetMode ? 'page' : undefined"
      :to="{ name: 'create', query: { setor: initialSector || undefined, modo: 'planilha' } }">Importar planilha</RouterLink>
  </nav>
  <p v-if="view && saved?.id === record?.id && saved" class="notice" data-signal="success" role="status">{{ saved.message }}</p>
  <p v-if="view && saved?.id === record?.id && saved && experience > 0" class="notice" data-tone="gold" role="status">+{{ experience }} XP por contribuição validada.</p>
  <p v-if="error" class="error" role="alert">{{ error }}<span v-if="invalid.length"> {{ invalid.map(key => fields[key as keyof AssetInput] ?? key).join(', ') }}.</span></p>
  <RouterLink v-if="conflictingId" class="back-link" :to="{ name: 'detail', params: { id: conflictingId } }">Ver patrimônio já cadastrado</RouterLink>
  <ReferenceForm kind="categoria" v-if="route.name === 'edit' && record && record.categoria_id === null && !loading && session.user?.perfil === 'TITULAR'" @created="addCategory" />
  <p v-if="loading" class="panel empty" role="status">Carregando ficha…</p>
  <dl v-else-if="view && record" class="panel form-grid detail-grid"><div v-for="key in fieldKeys" :key="key"><dt>{{ fields[key] }}</dt><dd>{{ display(key) }}</dd></div><RouterLink class="back-link" :to="{ name: 'history', query: { bem: record.id } }">Ver histórico desta ficha</RouterLink></dl>
  <form v-else-if="!view && canWrite && !spreadsheetMode" class="panel stack" @submit.prevent="submit">
    <div class="form-grid">
      <label>Número de patrimônio<input v-model="form.numero_patrimonio" required maxlength="80"></label>
      <label>Nome<input v-model="form.nome" required maxlength="160"></label>
      <label class="full">Descrição<textarea v-model="form.descricao" maxlength="4000" rows="3"></textarea></label>
      <label v-for="key in referenceFields" :key="key">{{ fields[key] }}
        <select v-model="form[key]" @change="locationChanged(key)">
          <option :value="null">Não informado</option>
          <option v-for="option in choices(key)" :key="option.id" :value="option.id">{{ key === 'setor_id' ? sectorLabel(option, references?.predio_id) : option.nome }}</option>
        </select>
      </label>
      <label v-for="key in simpleFields" :key="key">{{ fields[key] }}<input v-model="form[key]" maxlength="160"></label>
      <label>Data de aquisição<input v-model="form.data_aquisicao" type="date"></label>
      <label>Valor de aquisição (R$)<input v-model="form.valor_aquisicao" inputmode="decimal" placeholder="0,00" :aria-invalid="invalid.includes('valor_aquisicao')"></label>
    </div>
    <DuplicateWarnings :data="form" :asset-id="record?.id" />
    <div class="actions"><RouterLink class="button secondary" :to="record ? { name: 'detail', params: { id: record.id }, query: listQuery } : { name: 'assets' }">Cancelar</RouterLink><button class="button primary" :disabled="saving"><Save :size="17" /> {{ saving ? 'Salvando…' : 'Salvar patrimônio' }}</button></div>
  </form>
  <p v-else-if="!view && !error && !spreadsheetMode" class="panel empty">Escrita indisponível para este setor.</p>
  <div v-if="spreadsheetMode && references && !loading" class="mt-5"><AssetImport :references="references" :initial-sector="initialSector" /></div>
</template>
