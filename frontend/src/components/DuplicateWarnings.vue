<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../services/api'
import type { AssetInput } from '../types'

interface Candidate {
  id: number; numero_patrimonio: string; nome: string; fabricante: string | null
  modelo: string | null; numero_serie: string | null; confianca?: string; motivos?: string[]
}
const props = defineProps<{ data: AssetInput; assetId?: number }>()
const result = ref<{ conflito: Candidate | null; suspeitas: Candidate[] }>()
const labels: Record<string, string> = { ALTA: 'Alta', MEDIA: 'Média', BAIXA: 'Baixa' }
let timer: ReturnType<typeof setTimeout>
let controller: AbortController | undefined
let request = 0
watch(() => [props.data, props.assetId], () => {
  const current = ++request
  clearTimeout(timer)
  controller?.abort()
  result.value = undefined
  const fields = props.data
  if (!fields.numero_patrimonio.trim() || !fields.nome.trim()) return
  let amount = fields.valor_aquisicao?.trim().replace(',', '.')
  if (amount && !/^\d{1,14}(\.\d{1,2})?$/.test(amount)) amount = undefined
  const data = Object.fromEntries(Object.entries(fields).map(([key, value]) => [
    key, key === 'valor_aquisicao' ? amount || null : typeof value === 'string' ? value.trim() || null : value,
  ]))
  timer = setTimeout(async () => {
    controller = new AbortController()
    try {
      const response = await api<NonNullable<typeof result.value>>('/duplicidades/verificar', {
        method: 'POST', signal: controller.signal, body: JSON.stringify({ dados: data, bem_id: props.assetId }),
      })
      if (current === request) result.value = response
    } catch {
      // A gravação continua a validar o identificador no servidor.
    }
  }, 300)
}, { deep: true, immediate: true })
onBeforeUnmount(() => { clearTimeout(timer); controller?.abort() })
</script>

<template>
  <div v-if="result?.conflito" class="error" role="alert">
    Número patrimonial já cadastrado.
    <RouterLink :to="{ name: 'detail', params: { id: result.conflito.id } }">Ver {{ result.conflito.nome }}</RouterLink>
  </div>
  <section v-if="result?.suspeitas.length" class="duplicate-warning stack" aria-label="Possíveis duplicidades">
    <h2>Possíveis duplicidades</h2>
    <ul class="stack">
      <li v-for="item in result.suspeitas" :key="item.id">
        <RouterLink :to="{ name: 'detail', params: { id: item.id } }">{{ item.numero_patrimonio }} · {{ item.nome }}</RouterLink>
        <p>Confiança {{ labels[item.confianca ?? ''] }} · {{ item.motivos?.join(' · ') }}</p>
        <small>{{ [item.fabricante, item.modelo, item.numero_serie].filter(Boolean).join(' · ') }}</small>
      </li>
    </ul>
    <p>Você pode salvar a ficha. A suspeita fica disponível para revisão.</p>
  </section>
</template>
