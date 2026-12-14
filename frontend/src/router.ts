import { createRouter, createWebHistory, type RouterHistory } from 'vue-router'
import { useSession } from './stores/session'
import { useConquests } from './stores/conquests'
import Login from './pages/Login.vue'

const Duplicates = () => import('./pages/Duplicates.vue')
const Dashboard = () => import('./pages/Dashboard.vue')
const Overview = () => import('./pages/Overview.vue')
const ConquestAdmin = () => import('./pages/ConquestAdmin.vue')
const Assets = () => import('./pages/Assets.vue')
const AssetPage = () => import('./pages/AssetPage.vue')
const AccountAccess = () => import('./pages/AccountAccess.vue')
const History = () => import('./pages/History.vue')
const Audit = () => import('./pages/Audit.vue')
const Spreadsheets = () => import('./pages/Spreadsheets.vue')
const UserRegistration = () => import('./pages/UserRegistration.vue')
const Intelligence = () => import('./pages/Intelligence.vue')

export function makeRouter(history: RouterHistory = createWebHistory()) {
  const router = createRouter({
    history,
    scrollBehavior(to, from, savedPosition) {
      if (savedPosition) return savedPosition
      if (to.hash) {
        const target = document.getElementById(to.hash.slice(1))
        if (target) return { el: target, top: 12 }
      }
      if (to.path !== from.path) return { top: 0 }
      return false
    },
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
      { path: '/perfil', name: 'profile', component: () => import('./pages/Profile.vue') },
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
