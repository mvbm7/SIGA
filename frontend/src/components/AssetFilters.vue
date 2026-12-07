<script setup lang="ts">
import { sectorLabel } from '../services/format'
import type { References } from '../types'
defineProps<{ references: References | null; hideSector?: boolean }>()
const filters = defineModel<{ categoria_id: string; setor_id: string; predio_id: string; estado_conservacao: string }>({ required: true })
</script>

<template>
  <div class="filter-grid">
    <label>Categoria<select v-model="filters.categoria_id"><option value="">Todas</option><option v-for="item in references?.categoria_id" :key="item.id" :value="String(item.id)">{{ item.nome }}</option></select></label>
    <label v-if="!hideSector">Setor<select v-model="filters.setor_id"><option value="">Todos</option><option v-for="item in references?.setor_id" :key="item.id" :value="String(item.id)">{{ sectorLabel(item, references?.predio_id) }}</option></select></label>
    <label>Prédio<select v-model="filters.predio_id"><option value="">Todos</option><option v-for="item in references?.predio_id" :key="item.id" :value="String(item.id)">{{ item.nome }}</option></select></label>
    <label>Conservação<select v-model="filters.estado_conservacao"><option value="">Todos os estados</option><option v-for="item in references?.estados" :key="item">{{ item }}</option></select></label>
  </div>
</template>
