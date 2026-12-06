<script setup lang="ts">
import { Archive, Banknote, Building2, Layers3 } from '@lucide/vue'
import { money, number } from '../services/format'
import type { Dashboard } from '../types'

defineProps<{
  data: Pick<Dashboard, 'total' | 'valor_aquisicao' | 'sem_valor' | 'categorias' | 'setores'>
}>()
</script>

<template>
  <div class="cards">
    <article class="panel metric">
      <span class="metric-icon"><Archive :size="19" aria-hidden="true" /></span>
      <h2>Total de patrimônios</h2><strong>{{ number.format(data.total) }}</strong>
    </article>
    <article class="panel metric">
      <span class="metric-icon"><Banknote :size="20" aria-hidden="true" /></span>
      <h2>Valor de aquisição</h2><strong>{{ money(data.valor_aquisicao) }}</strong>
      <p>{{ number.format(data.sem_valor) }} {{ data.sem_valor === 1 ? 'bem' : 'bens' }} sem valor informado</p>
    </article>
    <article class="panel metric">
      <span class="metric-icon"><Layers3 :size="20" aria-hidden="true" /></span>
      <h2>Categorias</h2><strong>{{ number.format(data.categorias) }}</strong><p>Com bens cadastrados</p>
    </article>
    <article class="panel metric">
      <span class="metric-icon"><Building2 :size="19" aria-hidden="true" /></span>
      <h2>Setores</h2><strong>{{ number.format(data.setores) }}</strong><p>Com bens cadastrados</p>
    </article>
  </div>
</template>
