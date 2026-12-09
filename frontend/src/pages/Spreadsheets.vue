<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Download, FileSpreadsheet, Search, Upload } from '@lucide/vue'
import { api, query } from '../services/api'
import { number } from '../services/format'
import { spreadsheetLimitBytes, spreadsheetLimitMB } from '../services/spreadsheets'

interface Spreadsheet { id: number; processo: string; arquivo: string; autor: string; enviada_em: string; tamanho: number }
const records = ref<{ itens: Spreadsheet[]; total: number }>({ itens: [], total: 0 })
const process = ref('')
const file = ref<File>()
const input = ref<HTMLInputElement>()
const search = ref('')
const appliedSearch = ref('')
const page = ref(1)
const loading = ref(false)
const uploading = ref(false)
const error = ref('')
const listError = ref('')
const message = ref('')
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Fortaleza' })

let listRequest = 0
async function load(next = 1, apply = false) {
  const current = ++listRequest
  const requested = apply ? search.value.trim() : appliedSearch.value
  loading.value = true
  listError.value = ''
  try {
    const data = await api<typeof records.value>('/planilhas?' + query({ q: requested, pagina: next }))
    if (current !== listRequest) return
    appliedSearch.value = requested
    records.value = data
    page.value = next
  } catch (issue) {
    if (current === listRequest) listError.value = (issue as Error).message
  } finally {
    if (current === listRequest) loading.value = false
  }
}
function choose(event: Event) {
  file.value = (event.target as HTMLInputElement).files?.[0]
}
async function upload() {
  if (uploading.value || !file.value || !process.value.trim()) return
  error.value = ''
  message.value = ''
  if (!file.value.name.toLowerCase().endsWith('.xlsx') || file.value.size > spreadsheetLimitBytes) {
    error.value = 'Selecione uma planilha Excel XLSX de até ' + spreadsheetLimitMB + ' MB.'
    return
  }
  uploading.value = true
  try {
    await api('/planilhas?' + query({ processo: process.value.trim(), arquivo: file.value.name }), {
      method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file.value,
    })
    message.value = 'Planilha enviada.'
    process.value = ''
    file.value = undefined
    if (input.value) input.value.value = ''
    search.value = ''
    await load(1, true)
  } catch (issue) {
    error.value = (issue as Error).message
  } finally {
    uploading.value = false
  }
}

onMounted(() => load())
</script>

<template>
  <div class="page-heading"><div><h1>Planilhas</h1><p>Arquivos Excel de equipamentos destinados a processos.</p></div></div>
  <form class="panel stack mb-5" @submit.prevent="upload">
    <h2>Enviar planilha</h2>
    <div class="form-grid">
      <label>Nome ou número do processo<input v-model="process" maxlength="160" :disabled="uploading" required></label>
      <label>Arquivo Excel<input ref="input" type="file" accept=".xlsx" :disabled="uploading" required @change="choose"><small>Formato XLSX, até {{ spreadsheetLimitMB }} MB.</small></label>
    </div>
    <div><button class="button primary" :disabled="uploading || !file || !process.trim()"><Upload :size="17" aria-hidden="true" /> {{ uploading ? 'Enviando…' : 'Enviar planilha' }}</button></div>
  </form>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-if="message" class="notice" role="status">{{ message }}</p>
  <section class="panel stack" aria-labelledby="files-heading">
    <h2 id="files-heading">Planilhas enviadas</h2>
    <form class="sector-form-controls" @submit.prevent="load(1, true)">
      <label>Buscar por processo ou arquivo<input v-model="search" maxlength="160"></label>
      <button class="button secondary" :disabled="loading"><Search :size="17" aria-hidden="true" /> Buscar</button>
    </form>
    <p v-if="loading" class="empty" role="status">Carregando planilhas…</p>
    <p v-else-if="listError" class="error" role="alert">{{ listError }}</p>
    <p v-else-if="!records.itens.length" class="empty">{{ appliedSearch ? 'Nenhuma planilha corresponde à busca.' : 'Nenhuma planilha enviada.' }}</p>
    <div v-else class="table-wrap" tabindex="0" role="region" aria-label="Planilhas enviadas">
      <table><thead><tr><th scope="col">Processo</th><th scope="col">Arquivo</th><th scope="col">Enviado por</th><th scope="col">Data e hora</th><th scope="col">Download</th></tr></thead>
        <tbody><tr v-for="record in records.itens" :key="record.id">
          <td>{{ record.processo }}</td>
          <td><span class="back-link"><FileSpreadsheet :size="16" aria-hidden="true" /> {{ record.arquivo }}</span><small> · {{ number.format(Math.ceil(record.tamanho / 1024)) }} KB</small></td>
          <td>{{ record.autor }}</td><td>{{ date.format(new Date(record.enviada_em)) }}</td>
          <td><a class="button secondary" :href="'/api/planilhas/' + record.id + '/arquivo'" :aria-label="'Baixar ' + record.arquivo"><Download :size="16" aria-hidden="true" /> Baixar</a></td>
        </tr></tbody>
      </table>
    </div>
    <div v-if="records.total > 20" class="pagination">
      <button class="button secondary" :disabled="loading || page <= 1" @click="load(page - 1)">Anterior</button><span>Página {{ page }}</span>
      <button class="button secondary" :disabled="loading || page * 20 >= records.total" @click="load(page + 1)">Próxima</button>
    </div>
  </section>
</template>
