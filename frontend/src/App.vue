<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Archive, ChartNoAxesCombined, ClipboardCheck, FileSpreadsheet, History, LayoutDashboard, LogOut, Menu, Moon, PanelLeftClose, Sparkles, Sun, UserPlus, Warehouse, X } from '@lucide/vue'
import AccountAvatar from './components/AccountAvatar.vue'
import Brand from './components/Brand.vue'
import GlobalSearch from './components/GlobalSearch.vue'
import Inbox from './components/Inbox.vue'
import ExperienceHeader from './components/ExperienceHeader.vue'
import { useConquests } from './stores/conquests'
import { useProfilePreferences } from './stores/profilePreferences'
import { useSession } from './stores/session'
import { useTheme } from './stores/theme'

const session = useSession()
const conquests = useConquests()
watch(() => session.user?.id, () => conquests.reset(), { flush: 'sync' })
const theme = useTheme()
const route = useRoute()
const router = useRouter()
const moduleTones: Record<string, string> = {
  patrimonios: 'indigo', planilhas: 'teal', historico: 'slate', auditoria: 'violet',
  estoque: 'teal', relatorios: 'indigo', usuarios: 'slate', analise: 'violet',
  perfil: 'indigo', conquistas: 'gold',
}
function moduleTone(path: string) {
  return moduleTones[path.split('/')[1]] ?? 'blue'
}
const compact = ref(false)
const preferences = useProfilePreferences()
watch(() => session.user?.id, id => {
  preferences.clear()
  compact.value = false
  if (id) {
    preferences.owner = id
    void preferences.load(id).catch(() => {})
  }
}, { immediate: true })
watch(() => preferences.values.menu_recolhido, value => { compact.value = value })
const mobile = ref(false)
const menuButton = ref<HTMLButtonElement>()
const closeButton = ref<HTMLButtonElement>()
const content = ref<HTMLElement>()
const searchPanel = ref<InstanceType<typeof GlobalSearch>>()
const inboxPanel = ref<InstanceType<typeof Inbox>>()
const experiencePanel = ref<InstanceType<typeof ExperienceHeader>>()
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
  const items = (event.currentTarget as HTMLElement).querySelectorAll<HTMLElement>('.drawer-close, nav a[href], .sidebar-footer a[href], .sidebar-footer button:not([disabled])')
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
async function logout() {
  error.value = ''
  try {
    await session.signOut()
    mobile.value = false
    await router.replace('/entrar')
  } catch (issue) {
    error.value = (issue as Error).message
  }
}
</script>

<template>
  <RouterView v-if="!session.user || route.meta.public" />
  <div v-else class="shell" :data-tone="moduleTone(route.path)" :class="{ compact, 'mobile-open': mobile }" @keydown.esc="closeMenu()">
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
        <RouterLink to="/" :data-tone="moduleTone('/')" exact-active-class="active" title="Visão geral" @click="closeMenu(true)"><LayoutDashboard :size="19" /><span>Visão geral</span></RouterLink>
        <RouterLink to="/patrimonios" :data-tone="moduleTone('/patrimonios')" exact-active-class="active" title="Patrimônios" :class="{ active: route.path.startsWith('/patrimonios/') }" @click="closeMenu(true)"><Archive :size="19" /><span>Patrimônios</span></RouterLink>
        <RouterLink to="/planilhas" :data-tone="moduleTone('/planilhas')" active-class="active" title="Planilhas" @click="closeMenu(true)"><FileSpreadsheet :size="19" /><span>Planilhas</span></RouterLink>
        <RouterLink to="/historico" :data-tone="moduleTone('/historico')" active-class="active" title="Histórico cadastral" @click="closeMenu(true)"><History :size="19" /><span>Histórico cadastral</span></RouterLink>
        <RouterLink v-if="session.user.perfil === 'TITULAR'" to="/auditoria" :data-tone="moduleTone('/auditoria')" active-class="active" title="Auditoria patrimonial" @click="closeMenu(true)"><ClipboardCheck :size="19" /><span>Auditoria patrimonial</span></RouterLink>
        <RouterLink to="/estoque" :data-tone="moduleTone('/estoque')" active-class="active" title="Estoque patrimonial" @click="closeMenu(true)"><Warehouse :size="19" /><span>Estoque patrimonial</span></RouterLink>
        <RouterLink to="/relatorios" :data-tone="moduleTone('/relatorios')" active-class="active" title="Relatórios e indicadores" @click="closeMenu(true)"><ChartNoAxesCombined :size="19" /><span>Relatórios e indicadores</span></RouterLink>
        <RouterLink v-if="session.user.perfil === 'TITULAR'" to="/usuarios/novo" :data-tone="moduleTone('/usuarios/novo')" active-class="active" title="Cadastro de usuários" @click="closeMenu(true)"><UserPlus :size="19" /><span>Cadastro de usuários</span></RouterLink>
        <RouterLink to="/analise" :data-tone="moduleTone('/analise')" active-class="active" title="Análise inteligente" @click="closeMenu(true)"><Sparkles :size="19" /><span>Análise inteligente</span></RouterLink>
      </nav>
      <div class="sidebar-footer">
        <button type="button" class="sidebar-account-link" aria-label="Sair" title="Sair" @click="logout">
          <LogOut :size="19" aria-hidden="true" /><span class="account-name">Sair</span>
        </button>
      </div>
    </aside>
    <div class="workspace" :inert="mobile || undefined">
      <header class="topbar">
        <button ref="menuButton" class="icon-button mobile-menu" :aria-expanded="mobile" aria-controls="menu" aria-label="Abrir menu" @click="openMenu"><Menu :size="20" /></button>
        <span class="topbar-title">SIGA</span>
        <GlobalSearch ref="searchPanel" @opened="inboxPanel?.close(); experiencePanel?.close()" />
        <div class="account">
          <button class="icon-button" :aria-label="theme.dark ? 'Ativar tema claro' : 'Ativar tema escuro'" @click="theme.toggle()"><Sun v-if="theme.dark" :size="19" /><Moon v-else :size="19" /></button>
          <Inbox ref="inboxPanel" @opened="searchPanel?.close(); experiencePanel?.close()" />
          <ExperienceHeader ref="experiencePanel" @opened="searchPanel?.close(); inboxPanel?.close()" />
          <RouterLink class="avatar profile-avatar" :to="{ name: 'profile' }" title="Meu perfil" aria-label="Meu perfil">
            <AccountAvatar :nome="session.user.nome_exibicao || session.user.nome" :foto="session.user.avatar_chave" curta />
          </RouterLink>
        </div>
      </header>
      <main id="principal" ref="content" tabindex="-1">
        <div :key="route.name" class="module-accent" aria-hidden="true"></div>
        <p v-if="session.user.demonstracao" class="notice">Ambiente de demonstração · Dados fictícios</p>
        <p v-if="error" role="alert" class="error">{{ error }}</p>
        <RouterView />
      </main>
    </div>
  </div>
</template>
