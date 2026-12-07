<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { ApiError, api } from '../services/api'

const emit = defineEmits<{ changed: [key: string | null] }>()
const props = defineProps<{ photo?: string | null; maxBytes?: number }>()
const image = ref<HTMLImageElement>()
const preview = ref('')
const zoom = ref(1)
const x = ref(0)
const y = ref(0)
const error = ref('')
const busy = ref(false)
const size = computed(() => zoom.value * 100)
const previewStyle = computed(() => ({ backgroundImage: 'url("' + preview.value + '")',
  backgroundSize: image.value && image.value.naturalWidth >= image.value.naturalHeight ? 'auto ' + size.value + '%' : size.value + '% auto',
  backgroundPosition: ((x.value + 100) / 2) + '% ' + ((y.value + 100) / 2) + '%' }))
function clear() {
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
  image.value = undefined
  zoom.value = 1
  x.value = y.value = 0
}
function select(event: Event) {
  const field = event.target as HTMLInputElement
  const file = field.files?.[0]
  field.value = ''
  clear()
  error.value = ''
  if (!file) return
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) { error.value = 'Selecione uma imagem JPEG, PNG ou WebP.'; return }
  const maximum = props.maxBytes ?? 5 * 1024 * 1024
  if (file.size > maximum) {
    error.value = 'Selecione uma imagem de até ' + new Intl.NumberFormat('pt-BR').format(maximum / 1024 / 1024) + ' MB.'
    return
  }
  preview.value = URL.createObjectURL(file)
  const source = preview.value
  const decoded = new Image()
  decoded.onload = () => {
    if (preview.value !== source) return
    if (Math.min(decoded.naturalWidth, decoded.naturalHeight) < 32 || Math.max(decoded.naturalWidth, decoded.naturalHeight) > 6000
      || decoded.naturalWidth * decoded.naturalHeight > 18_000_000) {
      clear()
      error.value = 'Dimensões inválidas para a foto.'
      return
    }
    image.value = decoded
  }
  decoded.onerror = () => { if (preview.value === source) { clear(); error.value = 'Não foi possível abrir a imagem.' } }
  decoded.src = source
}
async function save(remove = false) {
  const active = image.value
  if (!remove && !active) return
  busy.value = true
  error.value = ''
  try {
    let result: { avatar_chave: string | null }
    if (remove) result = await api('/usuarios/me/avatar', { method: 'DELETE' })
    else {
      if (!active) return
      const canvas = document.createElement('canvas')
      canvas.width = canvas.height = 512
      const crop = Math.min(active.naturalWidth, active.naturalHeight) / zoom.value
      const context = canvas.getContext('2d')
      if (!context) throw new Error('O navegador não conseguiu recortar a foto.')
      context.fillStyle = '#fff'
      context.fillRect(0, 0, 512, 512)
      context.drawImage(active, (active.naturalWidth - crop) * (x.value + 100) / 200,
        (active.naturalHeight - crop) * (y.value + 100) / 200, crop, crop, 0, 0, 512, 512)
      const file = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/webp', .9))
      if (!file) throw new Error('O navegador não conseguiu preparar a foto.')
      result = await api('/usuarios/me/avatar', { method: 'PUT', body: file, headers: { 'Content-Type': file.type } })
    }
    emit('changed', result.avatar_chave)
    clear()
  } catch (issue) { error.value = issue instanceof ApiError || issue instanceof Error ? issue.message : 'Não foi possível atualizar a foto.' }
  finally { busy.value = false }
}
onBeforeUnmount(clear)
</script>

<template>
  <section class="panel stack">
    <h2>Foto de perfil</h2>
    <label>Selecionar imagem<input type="file" accept="image/jpeg,image/png,image/webp" :disabled="busy" @change="select"></label>
    <template v-if="image">
      <div class="avatar-preview" :style="previewStyle" role="img" aria-label="Prévia do recorte quadrado"></div>
      <div class="form-grid">
        <label>Zoom<input v-model.number="zoom" type="range" min="1" max="3" step=".05"></label>
        <label>Posição horizontal<input v-model.number="x" type="range" min="-100" max="100"></label>
        <label>Posição vertical<input v-model.number="y" type="range" min="-100" max="100"></label>
      </div>
    </template>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <div class="actions">
      <button v-if="image" class="button primary" type="button" :disabled="busy" @click="save()">Salvar foto</button>
      <button v-if="preview" class="button secondary" type="button" :disabled="busy" @click="clear">Cancelar prévia</button>
      <button v-if="photo" class="button secondary" type="button" :disabled="busy" @click="save(true)">Remover foto</button>
    </div>
  </section>
</template>

<style scoped>
.avatar-preview { width: min(100%, 220px); aspect-ratio: 1; border-radius: var(--small-radius); background-repeat: no-repeat; background-color: var(--subtle); }
</style>
