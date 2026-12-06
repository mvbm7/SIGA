<script setup lang="ts">
import PasswordField from '../components/PasswordField.vue'
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, Moon, Sun } from '@lucide/vue'
import Brand from '../components/Brand.vue'
import { useSession } from '../stores/session'
import { useTheme } from '../stores/theme'

const email = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)
const session = useSession()
const theme = useTheme()
const route = useRoute()
const router = useRouter()

async function submit() {
  loading.value = true
  error.value = ''
  try {
    await session.signIn(email.value, password.value)
    await router.replace('/')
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
      <p v-if="route.query.expirada" class="notice" role="status">Sua sessão expirou. Entre novamente.</p>
      <p v-if="route.query.indisponivel" class="notice" role="status">O serviço está temporariamente indisponível.</p>
      <form class="stack" @submit.prevent="submit">
        <label>E-mail<input v-model="email" type="email" autocomplete="username" spellcheck="false" required maxlength="254"></label>
        <PasswordField id="login-password" v-model="password" label="Senha" autocomplete="current-password" required maxlength="256" />
        <p v-if="error" role="alert" class="error">{{ error }}</p>
        <button class="button primary" :disabled="loading">{{ loading ? 'Entrando…' : 'Entrar' }} <ArrowRight :size="18" /></button>
      </form>
      <p class="mt-4">Não tem conta? <RouterLink class="underline" :to="{ name: 'account-access' }">Como se cadastrar</RouterLink></p>
    </section>
  </main>
</template>
