import { createRouter, createWebHistory, type RouterHistory } from 'vue-router'
import { useSession } from './stores/session'
import Dashboard from './pages/Dashboard.vue'
import Overview from './pages/Overview.vue'
import Profile from './pages/Profile.vue'
import Assets from './pages/Assets.vue'
import AssetPage from './pages/AssetPage.vue'
import Login from './pages/Login.vue'
import AccountAccess from './pages/AccountAccess.vue'
import History from './pages/History.vue'
import Audit from './pages/Audit.vue'
import Spreadsheets from './pages/Spreadsheets.vue'
import UserRegistration from './pages/UserRegistration.vue'
import Intelligence from './pages/Intelligence.vue'

export function makeRouter(history: RouterHistory = createWebHistory()) {
  const router = createRouter({
    history,
    routes: [
      { path: '/entrar', name: 'login', component: Login, meta: { public: true } },
      { path: '/cadastro', name: 'account-access', component: AccountAccess, meta: { public: true } },
      { path: '/', name: 'dashboard', component: Overview, meta: { title: 'Visão geral' } },
      { path: '/patrimonios', name: 'assets', component: Assets, meta: { title: 'Patrimônios' } },
      { path: '/patrimonios/setor/:setor', name: 'sector-assets', component: Assets, meta: { title: 'Patrimônios' } },
      { path: '/patrimonios/novo', name: 'create', component: AssetPage, meta: { title: 'Cadastro de bens' } },
      { path: '/patrimonios/:id(\\d+)', name: 'detail', component: AssetPage, meta: { title: 'Ficha patrimonial' } },
      { path: '/patrimonios/:id(\\d+)/editar', name: 'edit', component: AssetPage, meta: { title: 'Editar patrimônio' } },
      { path: '/relatorios', name: 'reports', component: Dashboard, meta: { title: 'Relatórios e indicadores' } },
      { path: '/usuarios/novo', name: 'user-registration', component: UserRegistration, meta: { title: 'Cadastro de usuários' } },
      { path: '/analise', name: 'intelligence', component: Intelligence, meta: { title: 'Análise inteligente' } },
      { path: '/planilhas', name: 'spreadsheets', component: Spreadsheets, meta: { title: 'Planilhas' } },
      { path: '/perfil', name: 'profile', component: Profile, meta: { title: 'Meu perfil' } },
      { path: '/historico', name: 'history', component: History, meta: { title: 'Histórico cadastral' } },
      { path: '/auditoria', name: 'audit', component: Audit, meta: { title: 'Auditoria patrimonial' } },
      { path: '/:pathMatch(.*)*', redirect: '/' },
    ],
  })
  router.beforeEach(async to => {
    const session = useSession()
    if (!session.checked && !to.meta.public) {
      try { await session.restore() }
      catch { return { name: 'login', query: { indisponivel: '1' } } }
    }
    if (!session.user && !to.meta.public) return { name: 'login' }
    if ((to.name === 'audit' || to.name === 'user-registration') && session.user?.perfil !== 'TITULAR') return { name: 'dashboard' }
    if (session.user && to.meta.public) return { name: 'dashboard' }
  })
  return router
}
