<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AccountAvatar from '../components/AccountAvatar.vue'
import PerformancePanel from '../components/PerformancePanel.vue'
import PasswordField from '../components/PasswordField.vue'
import ProfileActivity from '../components/ProfileActivity.vue'
import ProfileMetrics from '../components/ProfileMetrics.vue'
import ProfilePhoto from '../components/ProfilePhoto.vue'
import ProfilePreferences from '../components/ProfilePreferences.vue'
import ProfileSecurity from '../components/ProfileSecurity.vue'
import { api } from '../services/api'
import { useConquests } from '../stores/conquests'
import { favoriteModules, profileCharts, useProfilePreferences } from '../stores/profilePreferences'
import { useSession } from '../stores/session'

interface Profile {
  nome: string; nome_exibicao: string | null; avatar_chave: string | null; email: string | null
  avatar_max_bytes: number; usuario: string | null; perfil: 'TITULAR' | 'ESTAGIARIO'; ativa: boolean; criada_em: string | null
}
const route = useRoute()
const session = useSession()
const conquests = useConquests()
const preferences = useProfilePreferences()
const profile = ref<Profile>()
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const notice = ref('')
const name = ref('')
const officialName = ref('')
const email = ref('')
const currentPassword = ref('')
const tabs = computed(() => [
  { id: 'visao-geral', label: 'Visão Geral' }, { id: 'desempenho', label: 'Desempenho' },
  ...(conquests.active ? [{ id: 'conquistas', label: 'Conquistas' }] : []),
  { id: 'atividades', label: 'Atividades' }, { id: 'minha-conta', label: 'Minha Conta' },
  { id: 'seguranca', label: 'Segurança' }, { id: 'preferencias', label: 'Preferências' },
])
const activeTab = computed(() => tabs.value.some(tab => tab.id === route.query.aba) ? route.query.aba : 'visao-geral')
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeZone: 'America/Fortaleza' })
const activityContext = computed(() => Object.fromEntries(
  ['inicio', 'fim', 'categoria_id', 'predio_id', 'setor_id'].flatMap(key =>
    typeof route.query[key] === 'string' ? [[key, route.query[key] as string]] : []),
))
const favorites = computed(() => preferences.values.favoritos.filter(path =>
  path !== '/auditoria' || session.user?.perfil === 'TITULAR'))
const highlightedBadges = computed(() => conquests.profile?.medalhas.filter(item =>
  item.desbloqueada_em && preferences.values.medalhas.includes(item.codigo)) ?? [])
const role = computed(() => profile.value?.perfil === 'TITULAR' ? 'Titular' : 'Estagiário')
function assign(account: Profile) {
  profile.value = account
  name.value = account.nome_exibicao ?? ''
  officialName.value = account.nome
  email.value = account.email ?? ''
}
async function load() {
  loading.value = true
  error.value = ''
  try { assign(await api<Profile>('/usuarios/me/dados')) }
  catch (issue) { error.value = (issue as Error).message }
  finally { loading.value = false }
}
async function save(official = false) {
  saving.value = true
  error.value = notice.value = ''
  try {
    if (official) {
      const result = await api<Pick<Profile, 'nome' | 'email' | 'perfil'>>('/usuarios/me', {
        method: 'PUT', body: JSON.stringify({ nome: officialName.value.trim(), email: email.value.trim(),
          senha_atual: currentPassword.value, nova_senha: null }),
      })
      if (profile.value) assign({ ...profile.value, ...result })
      if (session.user) session.user.nome = result.nome
      currentPassword.value = ''
      notice.value = 'Dados da conta atualizados.'
    } else {
      const result = await api<{ nome_exibicao: string | null }>('/usuarios/me/apresentacao', {
        method: 'PUT', body: JSON.stringify({ nome_exibicao: name.value.trim() || null }),
      })
      if (profile.value) profile.value.nome_exibicao = result.nome_exibicao
      if (session.user) session.user.nome_exibicao = result.nome_exibicao
      notice.value = 'Nome de exibição atualizado.'
    }
  } catch (issue) { error.value = (issue as Error).message }
  finally { saving.value = false }
}
function updateAvatar(key: string | null) {
  if (profile.value) profile.value.avatar_chave = key
  if (session.user) session.user.avatar_chave = key
}
watch(activeTab, tab => {
  if ((tab === 'conquistas' || tab === 'desempenho') && session.user && !conquests.profile) {
    void conquests.load(session.user.perfil === 'ESTAGIARIO')
  }
})
onMounted(() => {
  void load()
  void conquests.load(session.user?.perfil === 'ESTAGIARIO')
})
</script>

<template>
  <div class="page-heading"><div><h1>Meu perfil</h1></div></div>
  <p v-if="loading" class="panel empty" role="status">Carregando perfil…</p>
  <section v-else-if="!profile" class="panel stack">
    <p class="error" role="alert">{{ error }}</p><button class="button secondary" @click="load">Tentar novamente</button>
  </section>
  <div v-else class="stack">
    <header class="panel profile-hero">
      <div class="profile-image"><AccountAvatar :nome="profile.nome_exibicao || profile.nome" :foto="profile.avatar_chave" /></div>
      <div class="stack">
        <div><h2>{{ profile.nome_exibicao || profile.nome }}</h2>
          <p v-if="profile.nome_exibicao && profile.nome_exibicao !== profile.nome">{{ profile.nome }}</p>
          <p class="muted">{{ role }} · Setor de Patrimônio · {{ profile.ativa ? 'Conta ativa' : 'Conta inativa' }}</p>
        </div>
        <div v-if="conquests.profile?.participar">
          <p>Nível {{ conquests.profile.nivel }} · {{ conquests.profile.titulo }} · {{ conquests.profile.xp }} XP válidos</p>
          <progress class="xp-meter" :value="conquests.profile.progresso" max="100" aria-label="Progresso do nível" />
          <p>{{ conquests.profile.proximo === null ? 'Nível máximo' : conquests.profile.faltam + ' XP para o próximo nível' }}</p>
          <p v-if="highlightedBadges.length">{{ highlightedBadges.map(item => item.nome).join(' · ') }}</p>
        </div>
      </div>
    </header>
    <nav class="profile-tabs" aria-label="Seções do perfil">
      <RouterLink v-for="tab in tabs" :key="tab.id" class="button secondary"
        :aria-current="activeTab === tab.id ? 'page' : undefined"
        :to="{ name: 'profile', query: tab.id === 'visao-geral' ? {} : { aba: tab.id } }">{{ tab.label }}</RouterLink>
    </nav>

    <template v-if="activeTab === 'visao-geral'">
      <section v-if="favorites.length || preferences.values.graficos.length" class="panel stack">
        <h2>Meus atalhos</h2>
        <div class="actions"><RouterLink v-for="path in favorites" :key="path" class="button secondary" :to="path">
          {{ favoriteModules[path as keyof typeof favoriteModules] }}
        </RouterLink>
          <RouterLink v-for="chart in preferences.values.graficos" :key="chart" class="button secondary"
            :to="{ name: 'profile', query: { aba: 'desempenho', grafico: chart } }">{{ profileCharts[chart] }}</RouterLink>
        </div>
      </section>
      <ProfileMetrics key="overview" overview />
      <ProfileActivity recent />
    </template>
    <template v-else-if="activeTab === 'desempenho'">
      <ProfileMetrics key="metrics" />
      <PerformancePanel v-if="conquests.profile" />
    </template>
    <template v-else-if="activeTab === 'conquistas'">
      <PerformancePanel v-if="conquests.profile" id="conquistas" gallery />
      <section v-else class="panel stack">
        <h2>Conquistas</h2>
        <div v-if="conquests.admin"><RouterLink class="button secondary" :to="{ name: 'conquest-admin' }">Gerenciar desafios</RouterLink></div>
        <button v-else-if="session.user?.perfil === 'ESTAGIARIO'" class="button secondary" type="button" @click="conquests.load(true)">Carregar meu desempenho</button>
      </section>
    </template>
    <ProfileActivity v-else-if="activeTab === 'atividades'" :source="String(route.query.origem ?? '')"
      :action="String(route.query.acao ?? '')" :context="activityContext" />
    <template v-else-if="activeTab === 'minha-conta'">
      <section class="panel stack">
        <h2>Minha conta</h2>
        <dl class="form-grid">
          <div><dt>Nome completo</dt><dd>{{ profile.nome }}</dd></div>
          <div><dt>E-mail de acesso</dt><dd>{{ profile.email ?? 'Não informado' }}</dd></div>
          <div v-if="profile.usuario"><dt>Nome de usuário</dt><dd>{{ profile.usuario }}</dd></div>
          <div v-if="profile.criada_em"><dt>Criação da conta</dt><dd>{{ date.format(new Date(profile.criada_em)) }}</dd></div>
          <div><dt>Perfil</dt><dd>{{ role }}</dd></div>
          <div><dt>Setor de atuação</dt><dd>Setor de Patrimônio</dd></div>
        </dl>
        <form class="stack" @submit.prevent="save()">
          <label>Nome de exibição<input v-model.trim="name" maxlength="160" autocomplete="nickname"></label>
          <div><button class="button primary" :disabled="saving">Salvar nome de exibição</button></div>
        </form>
        <details>
          <summary>Atualizar nome completo e e-mail de acesso</summary>
          <form class="stack" @submit.prevent="save(true)">
            <label>Nome completo<input v-model.trim="officialName" autocomplete="name" maxlength="160" required></label>
            <label>E-mail de acesso<input v-model.trim="email" type="email" autocomplete="username" maxlength="254" required></label>
            <PasswordField id="profile-identity-password" v-model="currentPassword" label="Senha atual" autocomplete="current-password" maxlength="256" required />
            <div><button class="button secondary" :disabled="saving">Salvar dados da conta</button></div>
          </form>
        </details>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p v-if="notice" class="notice" data-signal="success" role="status">{{ notice }}</p>
      </section>
      <ProfilePhoto :photo="profile.avatar_chave" :max-bytes="profile.avatar_max_bytes" @changed="updateAvatar" />
    </template>
    <ProfileSecurity v-else-if="activeTab === 'seguranca'" />
    <ProfilePreferences v-else-if="activeTab === 'preferencias'" />
  </div>
</template>

<style scoped>
.profile-hero { display: flex; align-items: center; flex-wrap: wrap; gap: 16px; }
.profile-image { width: 72px; height: 72px; border-radius: 50%; background: var(--subtle); color: var(--brand); display: grid; place-items: center; font-size: 1.5rem; font-weight: 700; }
.profile-tabs { display: flex; flex-wrap: wrap; gap: 8px; }
.profile-tabs [aria-current="page"] { color: var(--brand); border-color: var(--brand); }
</style>
