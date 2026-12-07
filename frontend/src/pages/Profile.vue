<script setup lang="ts">
import { onMounted, ref } from 'vue'
import PerformancePanel from '../components/PerformancePanel.vue'
import PasswordField from '../components/PasswordField.vue'
import { api } from '../services/api'
import { useSession } from '../stores/session'

interface Profile { nome: string; email: string | null; perfil: 'TITULAR' | 'ESTAGIARIO' }
interface Activity { ocorrido_em: string; acao: string; referencia_id: number; evento_id: number }

const actions: Record<string, string> = {
  INCLUSAO: 'Cadastro de bem', EDICAO: 'Edição de bem', IMPORTACAO: 'Importação de bens',
  PLANILHA: 'Envio de planilha', ABERTURA: 'Abertura de auditoria', CONFERENCIA: 'Conferência em auditoria',
  REABERTURA: 'Reabertura de auditoria', APROVACAO: 'Aprovação de inspeção',
}
const session = useSession()
const profile = ref<Profile>()
const activities = ref<Activity[]>()
const name = ref('')
const email = ref('')
const currentPassword = ref('')
const newPassword = ref('')
const confirmation = ref('')
const loading = ref(true)
const saving = ref(false)
const loadError = ref('')
const error = ref('')
const saved = ref(false)
const date = new Intl.DateTimeFormat('pt-BR', {
  dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Fortaleza',
})

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [account, activity] = await Promise.all([
      api<Profile>('/usuarios/me'), api<{ itens: Activity[] }>('/usuarios/me/atividade'),
    ])
    profile.value = account
    name.value = account.nome
    email.value = account.email ?? ''
    activities.value = activity.itens
  } catch (issue) {
    loadError.value = (issue as Error).message
  } finally {
    loading.value = false
  }
}

async function save() {
  if (saving.value) return
  error.value = ''
  saved.value = false
  if (newPassword.value !== confirmation.value) {
    error.value = 'A confirmação precisa ser igual à nova senha.'
    return
  }
  saving.value = true
  try {
    const account = await api<Profile>('/usuarios/me', {
      method: 'PUT',
      body: JSON.stringify({
        nome: name.value.trim(), email: email.value.trim(), senha_atual: currentPassword.value,
        nova_senha: newPassword.value || null,
      }),
    })
    profile.value = account
    name.value = account.nome
    email.value = account.email ?? ''
    if (session.user) session.user.nome = account.nome
    currentPassword.value = newPassword.value = confirmation.value = ''
    saved.value = true
  } catch (issue) {
    error.value = (issue as Error).message
  } finally {
    saving.value = false
  }
}
onMounted(load)
</script>

<template>
  <div class="page-heading"><div><h1>Meu perfil</h1><p>Gerencie sua conta e consulte sua atividade recente.</p></div></div>
  <p v-if="loading" class="panel empty" role="status">Carregando perfil…</p>
  <section v-else-if="loadError" class="panel stack">
    <p class="error" role="alert">{{ loadError }}</p>
    <button type="button" class="button secondary" @click="load">Tentar novamente</button>
  </section>
  <div v-else-if="profile" class="overview-layout">
    <section class="panel stack" aria-labelledby="credentials-title">
      <h2 id="credentials-title">Dados da conta</h2>
      <p>Perfil {{ profile.perfil === 'TITULAR' ? 'Titular' : 'Estagiário' }}</p>
      <form class="stack" @submit.prevent="save">
        <div class="form-grid">
          <label>Nome completo<input v-model="name" autocomplete="name" maxlength="160" required></label>
          <label>E-mail<input v-model="email" type="email" autocomplete="username" maxlength="254" required></label>
          <PasswordField id="profile-current-password" v-model="currentPassword" label="Senha atual"
            toggle-label="senha atual" autocomplete="current-password" maxlength="256" required />
          <div class="full"><p>Preencha os campos de nova senha apenas se quiser alterá-la.</p></div>
          <PasswordField id="profile-new-password" v-model="newPassword" label="Nova senha"
            toggle-label="nova senha" autocomplete="new-password" minlength="8" maxlength="256" />
          <PasswordField id="profile-confirmation" v-model="confirmation" label="Confirmar nova senha"
            toggle-label="confirmação da nova senha" autocomplete="new-password" minlength="8" maxlength="256" />
        </div>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p v-if="saved" class="notice" role="status">Dados da conta atualizados.</p>
        <div><button class="button primary" :disabled="saving">{{ saving ? 'Salvando…' : 'Salvar alterações' }}</button></div>
      </form>
    </section>
    <section class="panel stack" aria-labelledby="activity-title">
      <h2 id="activity-title">Minha atividade recente</h2>
      <ul v-if="activities?.length" class="profile-activity">
        <li v-for="item in activities" :key="item.acao + ':' + item.evento_id">
          <strong>{{ actions[item.acao] ?? item.acao }}</strong>
          <RouterLink v-if="item.acao === 'INCLUSAO' || item.acao === 'EDICAO'"
            :to="{ name: 'detail', params: { id: item.referencia_id } }">Ver ficha do bem #{{ item.referencia_id }}</RouterLink>
          <time :datetime="item.ocorrido_em">{{ date.format(new Date(item.ocorrido_em)) }}</time>
        </li>
      </ul>
      <p v-else>Nenhuma atividade registrada para sua conta.</p>
    </section>
  </div>
  <PerformancePanel id="conquistas" />
</template>
