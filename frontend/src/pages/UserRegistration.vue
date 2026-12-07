<script setup lang="ts">
import PasswordField from '../components/PasswordField.vue'
import { ref } from 'vue'
import { UserPlus } from '@lucide/vue'
import { api, ApiError } from '../services/api'
import type { User } from '../types'

const name = ref('')
const email = ref('')
const role = ref<User['perfil']>('ESTAGIARIO')
const password = ref('')
const confirmation = ref('')
const busy = ref(false)
const error = ref('')
const created = ref<{ nome: string; email: string }>()
const invalid = ref<string[]>([])
const fields: Record<string, string> = { nome: 'nome completo', email: 'e-mail', perfil: 'perfil', senha: 'senha' }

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
    created.value = await api<{ nome: string; email: string }>('/usuarios', {
      method: 'POST', body: JSON.stringify({
        nome: name.value.trim(), email: email.value.trim(), perfil: role.value, senha: password.value,
      }),
    })
    name.value = email.value = password.value = confirmation.value = ''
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
  <p v-if="created" class="notice" data-signal="success" role="status">Conta de {{ created.nome }} criada. E-mail <strong>{{ created.email }}</strong>.</p>
  <form class="panel stack" autocomplete="off" @submit.prevent="submit">
    <div class="form-grid">
      <label>Nome completo<input v-model="name" :aria-invalid="invalid.includes('nome')" maxlength="160" required></label>
      <label>E-mail
        <input v-model="email" :aria-invalid="invalid.includes('email')" type="email" autocomplete="off"
          spellcheck="false" maxlength="254" required>
      </label>
      <label class="full">Perfil<select v-model="role"><option value="ESTAGIARIO">Estagiário</option><option value="TITULAR">Titular</option></select></label>
      <PasswordField id="registration-password" v-model="password" label="Senha"
        :aria-invalid="invalid.includes('senha')" autocomplete="new-password" minlength="8" maxlength="256"
        aria-describedby="password-help" required>
        <small id="password-help">Use pelo menos 8 caracteres.</small>
      </PasswordField>
      <PasswordField id="registration-confirmation" v-model="confirmation" label="Confirmar senha"
        toggle-label="confirmação da senha" :aria-invalid="invalid.includes('confirmacao')"
        autocomplete="new-password" minlength="8" maxlength="256" required />
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}<span v-if="invalid.some(field => fields[field])"> {{ invalid.filter(field => fields[field]).map(field => fields[field]).join(', ') }}.</span></p>
    <div><button class="button primary" :disabled="busy"><UserPlus :size="18" aria-hidden="true" /> {{ busy ? 'Cadastrando…' : 'Cadastrar usuário' }}</button></div>
  </form>
</template>
