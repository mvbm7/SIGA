<script setup lang="ts">
import PasswordField from '../components/PasswordField.vue'
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, Moon, Sun } from '@lucide/vue'
import Brand from '../components/Brand.vue'
import { useProfilePreferences } from '../stores/profilePreferences'
import { useSession } from '../stores/session'
import { useTheme } from '../stores/theme'

const email = ref('')
const password = ref('')
const error = ref('')
const challenge = ref('')
const code = ref('')
const loading = ref(false)
const session = useSession()
const theme = useTheme()
const route = useRoute()
const router = useRouter()

async function submit() {
  loading.value = true
  error.value = ''
  try {
    if (challenge.value) await session.confirmFactor(challenge.value, code.value.trim())
    else {
      challenge.value = await session.signIn(email.value, password.value) ?? ''
      if (challenge.value) { password.value = ''; return }
    }
    const id = session.user?.id
    const preferences = useProfilePreferences()
    if (id) {
      preferences.owner = id
      await preferences.load(id).catch(() => {})
    }
    const landing = preferences.values.pagina_inicial
    await router.replace(landing === '/auditoria' && session.user?.perfil !== 'TITULAR' ? '/' : landing)
  } catch (issue) {
    error.value = (issue as Error).message
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <main class="login-layout">
    <button class="icon-button login-theme" :aria-label="theme.dark ? 'Ativar tema claro' : 'Ativar tema escuro'" @click="theme.toggle()"><Sun v-if="theme.dark" :size="20" /><Moon v-else :size="20" /></button>
    <section class="login-panel panel">
      <Brand />
      <h1>Entrar no SIGA</h1>
      <p v-if="route.query.expirada" class="notice" data-signal="warning" role="status">Sua sessão expirou. Entre novamente.</p>
      <p v-if="route.query.indisponivel" class="notice" data-signal="warning" role="status">O serviço está temporariamente indisponível.</p>
      <form class="stack" @submit.prevent="submit">
        <template v-if="!challenge">
        <label>E-mail<input v-model="email" type="email" autocomplete="username" spellcheck="false" required maxlength="254"></label>
        <PasswordField id="login-password" v-model="password" label="Senha" autocomplete="current-password" required maxlength="256" />
        </template>
        <template v-else>
          <label>Código do autenticador ou de recuperação
            <input v-model.trim="code" autocomplete="one-time-code" required minlength="6" maxlength="64" autofocus>
          </label>
          <button type="button" class="button secondary" @click="challenge = code = error = ''">Voltar ao login</button>
        </template>
        <p v-if="error" role="alert" class="error">{{ error }}</p>
        <button class="button primary" :disabled="loading">{{ loading ? 'Entrando…' : 'Entrar' }} <ArrowRight :size="18" /></button>
      </form>
      <p class="mt-4">Não tem conta? <RouterLink class="underline" :to="{ name: 'account-access' }">Como se cadastrar</RouterLink></p>
    </section>
  </main>
</template>
