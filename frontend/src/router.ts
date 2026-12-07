import { createRouter, createWebHistory, type RouterHistory } from 'vue-router'
import { useSession } from './stores/session'
import Duplicates from './pages/Duplicates.vue'
import Dashboard from './pages/Dashboard.vue'
import Overview from './pages/Overview.vue'
import Profile from './pages/Profile.vue'
import ConquestAdmin from './pages/ConquestAdmin.vue'
import { useConquests } from './stores/conquests'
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
      { path: '/', name: 'dashboard', component: Overview },
      { path: '/patrimonios', name: 'assets', component: Assets },
      { path: '/patrimonios/setor/:setor', name: 'sector-assets', component: Assets },
      { path: '/patrimonios/duplicidades', name: 'duplicates', component: Duplicates },
      { path: '/patrimonios/novo', name: 'create', component: AssetPage },
      { path: '/patrimonios/:id(\\d+)', name: 'detail', component: AssetPage },
      { path: '/patrimonios/:id(\\d+)/editar', name: 'edit', component: AssetPage },
      { path: '/estoque', name: 'stock', component: () => import('./pages/Stock.vue') },
      { path: '/relatorios', name: 'reports', component: Dashboard },
      { path: '/usuarios/novo', name: 'user-registration', component: UserRegistration },
      { path: '/analise', name: 'intelligence', component: Intelligence },
      { path: '/planilhas', name: 'spreadsheets', component: Spreadsheets },
      { path: '/conquistas/administracao', name: 'conquest-admin', component: ConquestAdmin },
      { path: '/perfil', name: 'profile', component: Profile },
      { path: '/historico', name: 'history', component: History },
      { path: '/auditoria', name: 'audit', component: Audit },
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
    if (to.name === 'conquest-admin') {
      if (session.user?.perfil !== 'TITULAR') return { name: 'dashboard' }
      const conquests = useConquests()
      await conquests.load(false)
      if (!conquests.admin) return { name: 'dashboard' }
    }
    if ((to.name === 'audit' || to.name === 'user-registration') && session.user?.perfil !== 'TITULAR') return { name: 'dashboard' }
    if (session.user && to.meta.public) return { name: 'dashboard' }
  })
  return router
}
