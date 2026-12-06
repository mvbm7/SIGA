<script setup lang="ts">
import { ref } from 'vue'
import { Plus } from '@lucide/vue'
import { api } from '../services/api'
import type { Reference } from '../types'

const props = defineProps<{ kind: 'setor' | 'categoria' }>()
const emit = defineEmits<{ created: [reference: Reference] }>()
const name = ref('')
const busy = ref(false)
const error = ref('')
const message = ref('')

async function create() {
  if (busy.value) return
  error.value = ''
  message.value = ''
  if (!name.value.trim()) {
    error.value = 'Informe um nome.'
    return
  }
  busy.value = true
  try {
    const item = await api<Reference>(props.kind === 'setor' ? '/setores' : '/categorias', { method: 'POST', body: JSON.stringify({ nome: name.value.trim() }) })
    emit('created', item)
    name.value = ''
    message.value = props.kind === 'setor' ? 'Setor cadastrado. Use o card para acessar seus bens.'
      : 'Categoria criada e selecionada. Salve a ficha para vinculá-la ao bem.'
  } catch (issue) {
    error.value = (issue as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form class="panel stack mb-5" :aria-label="'Cadastrar ' + kind" @submit.prevent="create">
    <h2>Cadastrar {{ kind }}</h2>
    <div class="sector-form-controls">
      <label>Nome {{ kind === 'setor' ? 'do setor' : 'da categoria' }}<input v-model="name" maxlength="160" required></label>
      <button class="button secondary" :disabled="busy"><Plus :size="16" /> {{ busy ? 'Cadastrando…' : 'Cadastrar ' + kind }}</button>
    </div>
    <p v-if="message" class="notice" role="status">{{ message }}</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
  </form>
</template>
