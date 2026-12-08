<script setup lang="ts">
import { Archive, Banknote, Building2, Layers3 } from '@lucide/vue'
import { money, number } from '../services/format'
import type { Dashboard } from '../types'

defineProps<{
  interactive?: boolean
  data: Pick<Dashboard, 'total' | 'valor_aquisicao' | 'sem_valor' | 'categorias' | 'setores'>
}>()
const emit = defineEmits<{ details: [metric: 'total' | 'value' | 'categories' | 'sectors', trigger: MouseEvent] }>()
</script>

<template>
  <div class="cards">
    <article class="panel metric" data-tone="blue">
      <span class="metric-icon"><Archive :size="19" aria-hidden="true" /></span>
      <h2><button v-if="interactive" type="button" class="metric-details" aria-haspopup="dialog"
        @click="emit('details', 'total', $event)">Total de patrimônios</button><template v-else>Total de patrimônios</template></h2><strong>{{ number.format(data.total) }}</strong>
    </article>
    <article class="panel metric metric-currency" data-tone="teal">
      <span class="metric-icon"><Banknote :size="20" aria-hidden="true" /></span>
      <h2><button v-if="interactive" type="button" class="metric-details" aria-haspopup="dialog"
        @click="emit('details', 'value', $event)">Valor de aquisição</button><template v-else>Valor de aquisição</template></h2><strong>{{ money(data.valor_aquisicao) }}</strong>
      <p>{{ number.format(data.sem_valor) }} {{ data.sem_valor === 1 ? 'bem' : 'bens' }} sem valor informado</p>
    </article>
    <article class="panel metric" data-tone="violet">
      <span class="metric-icon"><Layers3 :size="20" aria-hidden="true" /></span>
      <h2><button v-if="interactive" type="button" class="metric-details" aria-haspopup="dialog"
        @click="emit('details', 'categories', $event)">Categorias</button><template v-else>Categorias</template></h2><strong>{{ number.format(data.categorias) }}</strong><p>Com bens cadastrados</p>
    </article>
    <article class="panel metric" data-tone="slate">
      <span class="metric-icon"><Building2 :size="19" aria-hidden="true" /></span>
      <h2><button v-if="interactive" type="button" class="metric-details" aria-haspopup="dialog"
        @click="emit('details', 'sectors', $event)">Setores</button><template v-else>Setores</template></h2><strong>{{ number.format(data.setores) }}</strong><p>Com bens cadastrados</p>
    </article>
  </div>
</template>


<style scoped>
.metric { position: relative; }
.metric-currency { container-type: inline-size; }
.metric-currency strong { font-size: clamp(16px, 11cqi, 26px); }
.metric-details { color: inherit; font: inherit; background: transparent; border: 0; padding: 0; text-align: start; }
.metric-details::after { content: ''; position: absolute; inset: 0; border-radius: var(--radius); }
.metric-details:focus-visible::after { outline: 2px solid var(--brand); outline-offset: 3px; }
</style>
