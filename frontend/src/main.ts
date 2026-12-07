import { createApp } from 'vue'
import { createPinia } from 'pinia'
import '@fontsource/inter/latin-400.css'
import '@fontsource/inter/latin-500.css'
import '@fontsource/inter/latin-600.css'
import '@fontsource/inter/latin-700.css'
import './styles.css'
import './visualAccents.css'
import App from './App.vue'
import { makeRouter } from './router'
import { observeScrollReveals } from './scrollReveal'
import { useSession } from './stores/session'
import { useTheme } from './stores/theme'

const pinia = createPinia()
const app = createApp(App).use(pinia)
const router = makeRouter()
useTheme(pinia).apply()
window.addEventListener('siga:expired', () => {
  const session = useSession(pinia)
  session.user = null
  session.checked = true
  if (router.currentRoute.value.name !== 'login' && router.currentRoute.value.name !== undefined) {
    void router.replace({ name: 'login', query: { expirada: '1' } })
  }
})
const root = document.getElementById('app')!
app.use(router).mount(root)
observeScrollReveals(root)
