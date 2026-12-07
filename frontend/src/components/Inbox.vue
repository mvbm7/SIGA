<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Award, Bell, ClipboardCheck, FileSpreadsheet, TriangleAlert, Warehouse, ShieldCheck } from '@lucide/vue'
import { api, query } from '../services/api'

interface Entry { id: number; tipo: string; titulo: string; mensagem: string; criada_em: string; lida?: boolean; destino: string }
const emit = defineEmits<{ opened: [] }>()
const router = useRouter()
const trigger = ref<HTMLButtonElement>()
const panel = ref<HTMLElement>()
const count = ref(0)
const open = ref(false)
const items = ref<Entry[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const acting = ref(false)
const error = ref('')
const tab = ref<'Todas' | 'Não lidas' | 'Pendências'>('Todas')
let request = 0
let timer: ReturnType<typeof setInterval>
const pollInterval = Math.max(5000, Math.min(120000, Number(import.meta.env.VITE_SIGA_INBOX_POLL_MS) || 30000))
const relative = new Intl.RelativeTimeFormat('pt-BR', { numeric: 'auto' })
const full = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Fortaleza' })

function time(value: string) {
  const minutes = Math.round((Date.parse(value) - Date.now()) / 60_000)
  if (Math.abs(minutes) < 60) return relative.format(minutes, 'minute')
  const hours = Math.round(minutes / 60)
  return Math.abs(hours) < 24 ? relative.format(hours, 'hour') : relative.format(Math.round(hours / 24), 'day')
}
async function refreshCount() {
  if (document.hidden) return
  try { count.value = (await api<{ total: number }>('/notificacoes/nao-lidas')).total }
  catch { /* A abertura do painel permite consultar o erro. */ }
}
async function load(next = 1, quiet = false) {
  const generation = ++request
  if (!quiet) loading.value = true
  error.value = ''
  const endpoint = tab.value === 'Pendências' ? '/notificacoes/pendencias' : '/notificacoes'
  try {
    const data = await api<{ itens: Entry[]; total: number }>(endpoint + '?' + query({
      pagina: next, nao_lidas: tab.value === 'Não lidas' ? 'true' : '',
    }))
    if (generation !== request) return
    if (!data.itens.length && next > 1) { await load(next - 1, quiet); return }
    items.value = data.itens
    total.value = data.total
    page.value = next
  } catch (issue) {
    if (generation === request) error.value = (issue as Error).message
  } finally {
    if (generation === request) loading.value = false
  }
}
function close(restore = false) {
  if (!open.value) return
  open.value = false
  request++
  loading.value = false
  if (restore) trigger.value?.focus()
}
defineExpose({ close })
async function toggle() {
  if (open.value) { close(true); return }
  emit('opened')
  open.value = true
  await nextTick()
  panel.value?.focus()
  void refreshCount()
  await load()
}
function outside(event: PointerEvent) {
  if (event.target instanceof Node && !trigger.value?.contains(event.target) && !panel.value?.contains(event.target)) close()
}
function refresh() {
  if (document.hidden) return
  void refreshCount()
  if (open.value && !loading.value && !acting.value) void load(page.value, true)
}
onMounted(() => {
  document.addEventListener('pointerdown', outside)
  document.addEventListener('visibilitychange', refresh)
  window.addEventListener('focus', refresh)
  refresh()
  timer = setInterval(refresh, pollInterval)
})
onUnmounted(() => {
  clearInterval(timer)
  document.removeEventListener('pointerdown', outside)
  document.removeEventListener('visibilitychange', refresh)
  window.removeEventListener('focus', refresh)
})
async function mark(path: string, lida?: boolean) {
  if (acting.value) return false
  acting.value = true
  try {
    await api(path, { method: 'PUT', body: lida === undefined ? undefined : JSON.stringify({ lida }) })
    await Promise.all([load(page.value), refreshCount()])
    return true
  } catch (issue) {
    error.value = (issue as Error).message
    return false
  } finally { acting.value = false }
}
async function visit(item: Entry) {
  if (item.lida === false && !await mark('/notificacoes/' + item.id, true)) return
  close()
  await router.push(item.destino)
}
</script>

<template>
  <button ref="trigger" type="button" class="icon-button inbox-trigger" aria-controls="siga-inbox"
    :aria-expanded="open" :aria-label="'Notificações, ' + count + ' não lidas'" @click="toggle">
    <Bell :size="20" aria-hidden="true" /><span v-if="count" aria-hidden="true">{{ count > 99 ? '99+' : count }}</span>
  </button>
  <section v-if="open" id="siga-inbox" ref="panel" class="panel stack inbox-panel" tabindex="-1"
    aria-labelledby="inbox-title" @keydown.esc.stop="close(true)">
    <div class="global-panel-heading"><h2 id="inbox-title">Caixa de entrada</h2><button type="button" class="button secondary" @click="close(true)">Fechar</button></div>
    <p>{{ count }} {{ count === 1 ? 'notificação não lida' : 'notificações não lidas' }}</p>
    <div class="heading-actions">
      <button v-for="option in (['Todas', 'Não lidas', 'Pendências'] as const)" :key="option" type="button"
        class="button secondary" :aria-pressed="tab === option" @click="tab = option; load()">{{ option }}</button>
    </div>
    <button v-if="count && tab !== 'Pendências'" type="button" class="button secondary" :disabled="acting"
      @click="mark('/notificacoes/lidas')">Marcar todas como lidas</button>
    <p v-if="loading" role="status">Carregando…</p>
    <p v-else-if="error" role="alert" class="error">{{ error }}</p>
    <p v-else-if="!items.length">Nenhum registro nesta aba.</p>
    <ul v-else class="inbox-items">
      <li v-for="item in items" :key="item.id" class="inbox-entry" :class="{ unread: item.lida === false }">
        <button type="button" class="inbox-context" :disabled="acting" @click="visit(item)">
          <component :is="item.tipo === 'SEGURANCA' ? ShieldCheck : item.tipo === 'ESTOQUE' ? Warehouse : item.tipo === 'CONQUISTA' ? Award : item.tipo === 'AUDITORIA' ? ClipboardCheck : item.tipo.startsWith('DUPLICIDADE') ? TriangleAlert : FileSpreadsheet" :size="18" aria-hidden="true" />
          <span><strong>{{ item.titulo }}</strong><small>{{ item.mensagem }}</small>
            <small>{{ item.tipo === 'SEGURANCA' ? 'Segurança' : item.tipo === 'ESTOQUE' ? 'Estoque' : item.tipo === 'CONQUISTA' ? 'Conquistas' : item.tipo === 'AUDITORIA' ? 'Auditoria' : item.tipo.startsWith('DUPLICIDADE') ? 'Duplicidade' : 'Importação' }} ·
              <time :datetime="item.criada_em" :title="full.format(new Date(item.criada_em))" :aria-label="full.format(new Date(item.criada_em))">{{ time(item.criada_em) }}</time>
              <span v-if="item.lida === false"> · Não lida</span>
            </small></span>
        </button>
        <button v-if="item.lida !== undefined" type="button" class="button secondary" :disabled="acting"
          @click="mark('/notificacoes/' + item.id, !item.lida)">{{ item.lida ? 'Marcar como não lida' : 'Marcar como lida' }}</button>
      </li>
    </ul>
    <div v-if="total > 15" class="pagination">
      <button type="button" class="button secondary" :disabled="page <= 1 || loading" @click="load(page - 1)">Anterior</button>
      <span>Página {{ page }}</span>
      <button type="button" class="button secondary" :disabled="page * 15 >= total || loading" @click="load(page + 1)">Próxima</button>
    </div>
  </section>
</template>
