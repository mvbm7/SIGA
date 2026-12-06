<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Archive, ChartNoAxesCombined, ClipboardCheck, FileSpreadsheet, History, LayoutDashboard, LogOut, Menu, Moon, PanelLeftClose, Sparkles, Sun, Inbox, UserPlus, X } from '@lucide/vue'
import Brand from './components/Brand.vue'
import { useSession } from './stores/session'
import { useTheme } from './stores/theme'

const session = useSession()
const theme = useTheme()
const route = useRoute()
const router = useRouter()
const compact = ref(false)
const mobile = ref(false)
const menuButton = ref<HTMLButtonElement>()
const closeButton = ref<HTMLButtonElement>()
const content = ref<HTMLElement>()
let wide: MediaQueryList | undefined
function handleWidth(event: MediaQueryListEvent) {
  if (event.matches) mobile.value = false
}
onMounted(() => {
  wide = window.matchMedia('(min-width: 761px)')
  wide.addEventListener('change', handleWidth)
})
onUnmounted(() => wide?.removeEventListener('change', handleWidth))

async function openMenu() {
  mobile.value = true
  await nextTick()
  closeButton.value?.focus()
}
async function closeMenu(navigating = false) {
  if (!mobile.value) return
  mobile.value = false
  await nextTick()
  if (navigating) content.value?.focus()
  else menuButton.value?.focus()
}
function trapMenu(event: KeyboardEvent) {
  if (!mobile.value) return
  const items = (event.currentTarget as HTMLElement).querySelectorAll<HTMLElement>('.drawer-close, nav a[href]')
  const first = items[0]
  const last = items[items.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last?.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first?.focus()
  }
}
const error = ref('')
const future = [
  { icon: Inbox, label: 'Solicitações internas' },
]
async function logout() {
  error.value = ''
  try {
    await session.signOut()
    await router.replace('/entrar')
  } catch (issue) {
    error.value = (issue as Error).message
  }
}
</script>

<template>
  <RouterView v-if="!session.user || route.name === 'login'" />
  <div v-else class="shell" :class="{ compact, 'mobile-open': mobile }" @keydown.esc="closeMenu()">
    <a v-if="!mobile" class="skip-link" href="#principal">Ir para o conteúdo</a>
    <div v-if="mobile" class="drawer-overlay" aria-hidden="true" @click="closeMenu()"></div>
    <aside class="sidebar" id="menu" :role="mobile ? 'dialog' : undefined"
      :aria-modal="mobile || undefined" :aria-label="mobile ? 'Menu do SIGA' : undefined" @keydown.tab="trapMenu">
      <div class="sidebar-brand">
        <Brand />
        <button ref="closeButton" class="icon-button drawer-close" aria-label="Fechar menu" @click="closeMenu()"><X :size="20" /></button>
        <button class="icon-button collapse" :aria-expanded="!compact" aria-controls="navegacao" :aria-label="compact ? 'Expandir menu' : 'Recolher menu'" @click="compact = !compact"><PanelLeftClose :size="18" /></button>
      </div>
      <nav id="navegacao" aria-label="Menu principal">
        <RouterLink to="/" exact-active-class="active" title="Visão geral" @click="closeMenu(true)"><LayoutDashboard :size="19" /><span>Visão geral</span></RouterLink>
        <RouterLink to="/patrimonios" exact-active-class="active" title="Patrimônios" @click="closeMenu(true)"><Archive :size="19" /><span>Patrimônios</span></RouterLink>
        <RouterLink to="/planilhas" active-class="active" title="Planilhas" @click="closeMenu(true)"><FileSpreadsheet :size="19" /><span>Planilhas</span></RouterLink>
        <RouterLink to="/historico" active-class="active" title="Histórico cadastral" @click="closeMenu(true)"><History :size="19" /><span>Histórico cadastral</span></RouterLink>
        <RouterLink v-if="session.user.perfil === 'TITULAR'" to="/auditoria" active-class="active" title="Auditoria patrimonial" @click="closeMenu(true)"><ClipboardCheck :size="19" /><span>Auditoria patrimonial</span></RouterLink>
        <RouterLink to="/relatorios" active-class="active" title="Relatórios e indicadores" @click="closeMenu(true)"><ChartNoAxesCombined :size="19" /><span>Relatórios e indicadores</span></RouterLink>
        <RouterLink v-if="session.user.perfil === 'TITULAR'" to="/usuarios/novo" active-class="active" title="Cadastro de usuários" @click="closeMenu(true)"><UserPlus :size="19" /><span>Cadastro de usuários</span></RouterLink>
        <RouterLink to="/analise" active-class="active" title="Análise inteligente" @click="closeMenu(true)"><Sparkles :size="19" /><span>Análise inteligente</span></RouterLink>
        <p class="nav-caption">Em desenvolvimento</p>
        <div v-for="entry in future" :key="entry.label" class="future-link" :title="entry.label + ' — em desenvolvimento'"><component :is="entry.icon" :size="18" /><span>{{ entry.label }}</span></div>
      </nav>
      <div class="sidebar-footer"><small>v0.1.0</small></div>
    </aside>
    <div class="workspace" :inert="mobile || undefined">
      <header class="topbar">
        <button ref="menuButton" class="icon-button mobile-menu" :aria-expanded="mobile" aria-controls="menu" aria-label="Abrir menu" @click="openMenu"><Menu :size="20" /></button>
        <span class="topbar-title">SIGA</span>
        <div class="account">
          <button class="icon-button" :aria-label="theme.dark ? 'Ativar tema claro' : 'Ativar tema escuro'" @click="theme.toggle()"><Sun v-if="theme.dark" :size="19" /><Moon v-else :size="19" /></button>
          <span class="avatar" aria-hidden="true">{{ session.user.nome.slice(0, 1).toUpperCase() }}</span>
          <div class="account-name"><strong>{{ session.user.nome }}</strong><small>{{ session.user.perfil === 'TITULAR' ? 'Titular' : 'Estagiário' }}</small></div>
          <button class="icon-button" aria-label="Sair" @click="logout"><LogOut :size="18" /></button>
        </div>
      </header>
      <main id="principal" ref="content" tabindex="-1">
        <p v-if="session.user.demonstracao" class="notice">Ambiente de demonstração · Dados fictícios</p>
        <p v-if="error" role="alert" class="error">{{ error }}</p>
        <RouterView />
      </main>
    </div>
  </div>
</template>
