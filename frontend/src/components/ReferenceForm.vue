<script setup lang="ts">
import { computed, ref } from 'vue'
import { Plus } from '@lucide/vue'
import { api } from '../services/api'
import type { Reference } from '../types'

const props = defineProps<{ kind: 'setor' | 'categoria' | 'prédio' | 'sala'; buildings?: Reference[] }>()
const emit = defineEmits<{ created: [reference: Reference] }>()
const name = ref('')
const building = ref<number>()
const needsBuilding = computed(() => props.kind === 'sala' || props.kind === 'setor')
const labels = { setor: 'do setor', categoria: 'da categoria', prédio: 'do prédio', sala: 'da sala' }
const endpoints = { setor: '/setores', categoria: '/categorias', prédio: '/predios', sala: '/salas' }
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
    const item = await api<Reference>(endpoints[props.kind], {
      method: 'POST', body: JSON.stringify({ nome: name.value.trim(), predio_id: needsBuilding.value ? building.value : undefined }),
    })
    emit('created', item)
    name.value = ''
    message.value = {
      setor: 'Setor cadastrado. Use o card para acessar seus bens.',
      categoria: 'Categoria criada e selecionada. Salve a ficha para vinculá-la ao bem.',
      prédio: 'Prédio cadastrado.', sala: 'Sala cadastrada.',
    }[props.kind]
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
      <label>Nome {{ labels[kind] }}<input v-model="name" maxlength="160" required></label>
      <label v-if="needsBuilding">Prédio<select v-model="building" required>
        <option :value="undefined" disabled>Selecione o prédio</option>
        <option v-for="item in buildings" :key="item.id" :value="item.id">{{ item.nome }}</option>
      </select></label>
      <button class="button secondary" :disabled="busy"><Plus :size="16" /> {{ busy ? 'Cadastrando…' : 'Cadastrar ' + kind }}</button>
    </div>
    <p v-if="message" class="notice" role="status">{{ message }}</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
  </form>
</template>
