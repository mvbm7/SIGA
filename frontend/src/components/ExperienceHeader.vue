<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { Award } from '@lucide/vue'
import { number } from '../services/format'
import { useConquests } from '../stores/conquests'
import { useSession } from '../stores/session'

const emit = defineEmits<{ opened: [] }>()
const state = useConquests()
const session = useSession()
const open = ref(false)
const trigger = ref<HTMLButtonElement>()
const panel = ref<HTMLElement>()
let timer: ReturnType<typeof setInterval>
function close(restore = false) {
  if (!open.value) return
  open.value = false
  if (restore) trigger.value?.focus()
}
defineExpose({ close })
function refresh() {
  if (!document.hidden && session.user) void state.load(session.user.perfil === 'ESTAGIARIO')
}
async function toggle() {
  if (open.value) { close(true); return }
  emit('opened')
  open.value = true
  refresh()
  await nextTick()
  panel.value?.focus()
}
function outside(event: PointerEvent) {
  if (event.target instanceof Node && !trigger.value?.contains(event.target) && !panel.value?.contains(event.target)) close()
}
onMounted(() => {
  refresh()
  timer = setInterval(refresh, 30_000)
  document.addEventListener('visibilitychange', refresh)
  document.addEventListener('pointerdown', outside)
})
onUnmounted(() => {
  clearInterval(timer)
  document.removeEventListener('visibilitychange', refresh)
  document.removeEventListener('pointerdown', outside)
})
</script>

<template>
  <button v-if="state.profile?.participar" ref="trigger" class="button secondary xp-trigger" type="button"
    :aria-expanded="open" :aria-controls="open ? 'siga-xp' : undefined" :aria-label="'Ver experiência: ' + number.format(state.profile.xp) + ' XP'"
    @click="toggle">
    <Award :size="14" aria-hidden="true" />
    <span class="xp-level">Nível {{ state.profile.nivel }}</span><span>{{ number.format(state.profile.xp) }} XP</span>
    <progress class="xp-meter xp-progress" max="100" :value="state.profile.progresso" aria-label="Progresso de nível" />
  </button>
  <RouterLink v-else-if="state.active && session.user?.perfil === 'ESTAGIARIO'" class="button secondary xp-trigger"
    :to="{ name: 'profile', query: { aba: 'conquistas' } }" aria-label="Participar do programa Conquistas">
    <Award :size="14" aria-hidden="true" />
    <span>Ativar XP</span>
  </RouterLink>
  <section v-if="open && state.profile?.participar" id="siga-xp" ref="panel" tabindex="-1" class="panel stack inbox-panel"
    aria-labelledby="xp-heading" @keydown.esc.stop="close(true)">
    <div class="global-panel-heading"><h2 id="xp-heading">Meu desempenho</h2>
      <button type="button" class="button secondary" @click="close(true)">Fechar</button>
    </div>
    <p>Nível {{ state.profile.nivel }} · {{ state.profile.titulo }} · {{ state.profile.xp }} XP</p>
    <p>{{ state.profile.proximo === null ? 'Nível máximo' : state.profile.faltam + ' XP para o próximo nível' }}</p>
    <progress class="xp-meter" max="100" :value="state.profile.progresso" aria-label="Progresso de nível" />
    <p>Posição mensal {{ state.profile.posicoes.mensal ?? 'indisponível' }}</p>
    <p>{{ state.profile.medalhas.filter(item => item.desbloqueada_em).length }} conquistas desbloqueadas</p>
    <RouterLink class="button secondary" :to="{ name: 'profile', query: { aba: 'conquistas' } }" @click="close()">Minhas conquistas</RouterLink>
  </section>
</template>
