<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Archive, Building2, Search, PanelsTopLeft } from '@lucide/vue'
import { api, query } from '../services/api'

interface Result { grupo: string; titulo: string; contexto: string; destino: string }
const emit = defineEmits<{ opened: [] }>()
const router = useRouter()
const dialog = ref<HTMLDialogElement>()
const input = ref<HTMLInputElement>()
const trigger = ref<HTMLButtonElement>()
const term = ref('')
const results = ref<Result[]>([])
const selected = ref(0)
const busy = ref(false)
const error = ref('')
const active = ref(false)
const icons = { Patrimônios: Archive, Estrutura: Building2, Navegação: PanelsTopLeft }
let generation = 0
let timer: ReturnType<typeof setTimeout>
let controller: AbortController | undefined

function cancelRequest() {
  generation++
  clearTimeout(timer)
  controller?.abort()
}

async function open() {
  if (active.value || !dialog.value || dialog.value.closest('[inert]') || dialog.value.open || document.querySelector('dialog[open]')) return
  emit('opened')
  active.value = true
  term.value = ''
  results.value = []
  error.value = ''
  busy.value = false
  selected.value = 0
  dialog.value.showModal()
  await nextTick()
  input.value?.focus()
}
function close() {
  if (!active.value) return
  active.value = false
  cancelRequest()
  dialog.value?.close()
  trigger.value?.focus()
}
function shortcut(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    void open()
  }
}
onMounted(() => window.addEventListener('keydown', shortcut))
onUnmounted(() => { window.removeEventListener('keydown', shortcut); cancelRequest() })
defineExpose({ close })
watch(term, () => {
  cancelRequest()
  const current = generation
  results.value = []
  selected.value = 0
  error.value = ''
  const value = term.value.trim()
  busy.value = active.value && value.length >= 2
  if (!busy.value) return
  timer = setTimeout(async () => {
    controller = new AbortController()
    try {
      const data = await api<{ itens: Result[] }>('/busca?' + query({ q: value }), { signal: controller.signal })
      if (current === generation) results.value = data.itens
    } catch (issue) {
      if (current === generation) error.value = (issue as Error).message
    } finally {
      if (current === generation) busy.value = false
    }
  }, 300)
})
const groups = computed(() => results.value.reduce<Record<string, { item: Result; index: number }[]>>((all, item, index) => {
  (all[item.grupo] ??= []).push({ item, index })
  return all
}, {}))
function move(delta: number) {
  const length = results.value.length
  if (!length) return
  selected.value = (selected.value + delta + length) % length
  void nextTick(() => document.getElementById('global-search-result-' + selected.value)?.scrollIntoView({ block: 'nearest' }))
}
function choose(item?: Result) {
  if (!item) return
  close()
  void router.push(item.destino)
}
function highlight(value: string) {
  const fold = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
  const normalized = fold(value)
  const parts = fold(term.value).match(/[\p{L}\p{N}]+/gu) ?? []
  const flags = Array<boolean>(value.length).fill(false)
  if (normalized.length === value.length) {
    for (const token of parts) {
      for (let index = normalized.indexOf(token); index !== -1; index = normalized.indexOf(token, index + token.length)) {
        flags.fill(true, index, index + token.length)
      }
    }
  }
  const segments: { text: string; marked: boolean }[] = []
  for (let index = 0; index < value.length; index++) {
    const last = segments.at(-1)
    if (last?.marked === flags[index]) last.text += value[index]
    else segments.push({ text: value[index], marked: flags[index] })
  }
  return segments
}
</script>

<template>
  <button ref="trigger" type="button" class="button secondary global-search-trigger" aria-label="Buscar no SIGA" @click="open">
    <Search :size="18" aria-hidden="true" /><span>Buscar no SIGA</span><kbd>Ctrl + K</kbd>
  </button>
  <Teleport to="body">
    <dialog ref="dialog" class="global-search panel" aria-labelledby="global-search-title" @cancel.prevent="close" @click.self="close">
      <div class="stack global-search-content">
        <div class="global-panel-heading"><h2 id="global-search-title">Busca global</h2><button type="button" class="button secondary" @click="close">Fechar</button></div>
        <input ref="input" v-model="term" type="search" role="combobox" aria-label="Pesquisar no SIGA"
          aria-autocomplete="list" :aria-expanded="results.length > 0" aria-controls="global-search-results"
          :aria-activedescendant="results.length ? 'global-search-result-' + selected : undefined"
          maxlength="100" placeholder="Nome, número patrimonial ou página"
          @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)" @keydown.enter.prevent="choose(results[selected])">
        <p v-if="busy" role="status">Buscando…</p>
        <p v-else-if="error" role="alert" class="error">{{ error }}</p>
        <p v-else-if="term.trim().length >= 2 && !results.length" role="status">Nenhum resultado encontrado.</p>
        <div id="global-search-results" role="listbox" aria-label="Resultados da pesquisa" class="search-results">
          <div v-for="(items, group) in groups" :key="group" role="group" :aria-label="String(group)">
            <h3>{{ group }}</h3>
            <div v-for="{ item, index } in items" :id="'global-search-result-' + index" :key="index"
              role="option" :aria-selected="selected === index" class="search-result" @mousedown.prevent @click="choose(item)">
              <component :is="icons[item.grupo as keyof typeof icons]" :size="18" aria-hidden="true" />
              <span><strong><template v-for="(part, i) in highlight(item.titulo)" :key="i"><mark v-if="part.marked">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template></strong>
                <small>{{ item.contexto }}</small></span>
            </div>
          </div>
        </div>
      </div>
    </dialog>
  </Teleport>
</template>
