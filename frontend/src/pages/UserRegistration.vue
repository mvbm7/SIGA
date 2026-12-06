<script setup lang="ts">
import { ref } from 'vue'
import { UserPlus } from '@lucide/vue'
import { api, ApiError } from '../services/api'
import type { User } from '../types'

const name = ref('')
const username = ref('')
const role = ref<User['perfil']>('ESTAGIARIO')
const password = ref('')
const confirmation = ref('')
const busy = ref(false)
const error = ref('')
const created = ref<{ nome: string; login: string }>()
const invalid = ref<string[]>([])
const fields: Record<string, string> = { nome: 'nome completo', login: 'usuário', perfil: 'perfil', senha: 'senha' }

async function submit() {
  if (busy.value) return
  error.value = ''
  invalid.value = []
  created.value = undefined
  if (!name.value.trim()) {
    error.value = 'Informe o nome completo.'
    invalid.value = ['nome']
    return
  }
  if (Array.from(password.value).length < 8) {
    error.value = 'Use pelo menos 8 caracteres na senha.'
    invalid.value = ['senha']
    return
  }
  if (password.value !== confirmation.value) {
    error.value = 'A confirmação precisa ser igual à senha.'
    invalid.value = ['confirmacao']
    return
  }
  busy.value = true
  try {
    created.value = await api<{ nome: string; login: string }>('/usuarios', {
      method: 'POST', body: JSON.stringify({
        nome: name.value.trim(), login: username.value.trim(), perfil: role.value, senha: password.value,
      }),
    })
    name.value = username.value = password.value = confirmation.value = ''
    role.value = 'ESTAGIARIO'
  } catch (issue) {
    error.value = (issue as Error).message
    if (issue instanceof ApiError) invalid.value = issue.fields
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="page-heading"><div><h1>Cadastro de usuários</h1><p>Crie contas individuais para a equipe do Setor de Patrimônio.</p></div></div>
  <p v-if="created" class="notice" role="status">Conta de {{ created.nome }} criada. Usuário: <strong>{{ created.login }}</strong>.</p>
  <form class="panel stack" autocomplete="off" @submit.prevent="submit">
    <div class="form-grid">
      <label>Nome completo<input v-model="name" :aria-invalid="invalid.includes('nome')" maxlength="160" required></label>
      <label>Usuário
        <input v-model="username" :aria-invalid="invalid.includes('login')" spellcheck="false"
          autocapitalize="none" minlength="3" maxlength="80" pattern="[A-Za-z0-9][A-Za-z0-9._\-]*" aria-describedby="login-help" required>
        <small id="login-help">Use letras, números, ponto, hífen ou sublinhado.</small>
      </label>
      <label class="full">Perfil<select v-model="role"><option value="ESTAGIARIO">Estagiário</option><option value="TITULAR">Titular</option></select></label>
      <label>Senha
        <input v-model="password" :aria-invalid="invalid.includes('senha')" type="password" autocomplete="new-password"
          minlength="8" maxlength="256" aria-describedby="password-help" required>
        <small id="password-help">Use pelo menos 8 caracteres.</small>
      </label>
      <label>Confirmar senha
        <input v-model="confirmation" :aria-invalid="invalid.includes('confirmacao')" type="password" autocomplete="new-password"
          minlength="8" maxlength="256" required>
      </label>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}<span v-if="invalid.some(field => fields[field])"> {{ invalid.filter(field => fields[field]).map(field => fields[field]).join(', ') }}.</span></p>
    <div><button class="button primary" :disabled="busy"><UserPlus :size="18" aria-hidden="true" /> {{ busy ? 'Cadastrando…' : 'Cadastrar usuário' }}</button></div>
  </form>
</template>
