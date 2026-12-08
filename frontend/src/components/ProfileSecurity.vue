<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PasswordField from './PasswordField.vue'
import { api } from '../services/api'
import { useSession } from '../stores/session'

interface DeviceSession {
  id: string; dispositivo: string | null; inicio: string | null; atividade: string | null; expira_em: string; atual: boolean
}
interface Security {
  fator_disponivel: boolean; fator_ativo: boolean; codigos_restantes: number
  sessoes: DeviceSession[]; eventos: { id: number; acao: string; dispositivo: string | null; data: string }[]
  mais_eventos: boolean
}
const actions: Record<string, string> = {
  LOGIN: 'Entrada na conta', LOGIN_REJEITADO: 'Login rejeitado', LOGOUT: 'Saída da conta',
  SESSAO_EXPIRADA: 'Sessão expirada', SESSAO_REVOGADA: 'Sessão revogada', SENHA: 'Senha alterada',
  FATOR_ATIVADO: 'Segundo fator ativado', FATOR_DESATIVADO: 'Segundo fator desativado',
  FATOR_REJEITADO: 'Segundo fator rejeitado', CODIGOS_GERADOS: 'Códigos de recuperação renovados',
  RECUPERACAO_USADA: 'Código de recuperação usado', DADOS_ALTERADOS: 'Dados da conta alterados',
  PERFIL_EDITADO: 'Nome de exibição alterado', FOTO_ATUALIZADA: 'Foto atualizada', FOTO_REMOVIDA: 'Foto removida',
  REAUTENTICACAO_REJEITADA: 'Confirmação de senha rejeitada',
}
const root = '/usuarios/me/seguranca'
const state = ref<Security>()
const error = ref('')
const notice = ref('')
const busy = ref(false)
const page = ref(1)
const senha = ref('')
const nova = ref('')
const confirmation = ref('')
const proof = ref('')
const code = ref('')
const setup = ref<{ chave: string; qr: string }>()
const codes = ref<string[]>([])
const clipboard = navigator.clipboard
const pending = ref<DeviceSession | 'others'>()
const router = useRouter()
const session = useSession()
const format = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Fortaleza' })
const localDate = (value: string | null) => value ? format.format(new Date(value)) : 'Indisponível'
const post = <T,>(path: string, body: object, method = 'POST') => api<T>(root + path, { method, body: JSON.stringify(body) })

async function load(next = page.value) {
  state.value = await api<Security>(root + '?pagina=' + next)
  page.value = next
}
async function run(task: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = notice.value = ''
  try { await task() }
  catch (issue) { error.value = (issue as Error).message }
  finally { busy.value = false }
}
function changePassword() {
  void run(async () => {
    if (nova.value !== confirmation.value) throw new Error('A confirmação precisa ser igual à nova senha.')
    await post('/senha', { senha_atual: senha.value, nova_senha: nova.value, confirmacao: confirmation.value }, 'PUT')
    senha.value = nova.value = confirmation.value = ''
    notice.value = 'Senha alterada. As outras sessões foram encerradas.'
    await load(1)
  })
}
function start() {
  void run(async () => {
    setup.value = await post('/fator/iniciar', { senha_atual: proof.value })
    proof.value = ''
  })
}
function factorAction(action: 'confirmar' | 'codigos' | 'desativar') {
  void run(async () => {
    const request = action === 'confirmar' ? { codigo: code.value } : { codigo: code.value, senha_atual: proof.value }
    const result = await post<{ codigos: string[] }>('/fator/' + action, request)
    codes.value = result.codigos
    setup.value = undefined
    proof.value = code.value = ''
    await load(1)
    notice.value = action === 'desativar' ? 'Segundo fator desativado.' : 'Guarde os códigos de recuperação.'
  })
}
function revoke() {
  void run(async () => {
    const selection = pending.value
    if (!selection) return
    if (selection === 'others') await post('/sessoes/revogar-outras', {})
    else await api(root + '/sessoes/' + selection.id, { method: 'DELETE' })
    pending.value = undefined
    if (selection !== 'others' && selection.atual) {
      session.user = null
      await router.replace('/entrar')
      return
    }
    await load(1)
    notice.value = 'Sessões encerradas.'
  })
}
function download() {
  const url = URL.createObjectURL(new Blob([codes.value.join('\n') + '\n'], { type: 'text/plain' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'siga-codigos-de-recuperacao.txt'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
onMounted(() => run(() => load()))
</script>

<template>
  <div class="stack">
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="notice" role="status" class="notice">{{ notice }}</p>
    <p v-if="!state && busy" role="status">Carregando segurança…</p>
    <button v-else-if="!state" type="button" class="button secondary" @click="run(() => load())">Recarregar segurança</button>
    <template v-if="state">
      <form class="panel stack" @submit.prevent="changePassword">
        <h2>Alterar senha</h2>
        <div class="form-grid">
          <PasswordField id="profile-current-password" v-model="senha" label="Senha atual" autocomplete="current-password" required maxlength="256" />
          <PasswordField id="profile-new-password" v-model="nova" label="Nova senha" autocomplete="new-password" required minlength="8" maxlength="256" />
          <PasswordField id="profile-confirmation" v-model="confirmation" label="Confirmar nova senha" autocomplete="new-password" required minlength="8" maxlength="256" />
        </div>
        <p>Use pelo menos 8 caracteres.</p>
        <div><button class="button primary" :disabled="busy">Alterar senha</button></div>
      </form>

      <section class="panel stack">
        <h2>Autenticação em dois fatores</h2>
        <p>{{ state.fator_ativo ? 'Ativa' : state.fator_disponivel ? 'Desativada' : 'Indisponível nesta instalação' }}</p>
        <form v-if="state.fator_disponivel && !state.fator_ativo && !setup" class="stack" @submit.prevent="start">
          <PasswordField id="factor-current-password" v-model="proof" label="Senha atual" autocomplete="current-password" required maxlength="256" />
          <div><button class="button secondary" :disabled="busy">Configurar autenticador</button></div>
        </form>
        <form v-if="setup" class="stack" @submit.prevent="factorAction('confirmar')">
          <img :src="setup.qr" alt="QR Code de configuração do autenticador" width="168" height="168">
          <p>Chave manual <code>{{ setup.chave }}</code></p>
          <label>Código do aplicativo<input v-model.trim="code" inputmode="numeric" autocomplete="one-time-code" required pattern="[0-9]{6}"></label>
          <div><button class="button primary" :disabled="busy">Ativar segundo fator</button></div>
        </form>
        <form v-if="state.fator_ativo && state.fator_disponivel" class="stack" @submit.prevent="factorAction('codigos')">
          <p>{{ state.codigos_restantes }} códigos de recuperação restantes.</p>
          <PasswordField id="factor-active-password" v-model="proof" label="Senha atual" autocomplete="current-password" required maxlength="256" />
          <label>Código do autenticador ou de recuperação<input v-model.trim="code" autocomplete="one-time-code" required maxlength="64"></label>
          <div class="actions">
            <button class="button secondary" :disabled="busy || !proof || code.length < 6">Gerar novos códigos</button>
            <button type="button" class="button danger" :disabled="busy || !proof || code.length < 6"
              @click="factorAction('desativar')">Desativar segundo fator</button>
          </div>
        </form>
        <section v-if="codes.length" class="stack">
          <h3>Códigos de recuperação</h3>
          <ul><li v-for="item in codes" :key="item"><code>{{ item }}</code></li></ul>
          <div class="actions">
            <button v-if="clipboard" type="button" class="button secondary"
              @click="run(async () => { await clipboard?.writeText(codes.join('\n')); notice = 'Códigos copiados.' })">Copiar</button>
            <button type="button" class="button secondary" @click="download">Baixar códigos</button>
            <button type="button" class="button secondary" @click="codes = []">Ocultar códigos</button>
          </div>
        </section>
      </section>

      <section class="panel stack">
        <h2>Sessões ativas</h2>
        <p>O navegador e o sistema são estimados pelo dispositivo que acessou sua conta.</p>
        <div class="table-wrap" tabindex="0" role="region" aria-label="Eventos de segurança"><table>
          <thead><tr><th scope="col">Dispositivo</th><th scope="col">Início</th><th scope="col">Atividade</th><th scope="col">Expiração</th><th scope="col">Ação</th></tr></thead>
          <tbody><tr v-for="item in state.sessoes" :key="item.id">
            <td>{{ item.dispositivo ?? 'Dispositivo desconhecido' }}{{ item.atual ? ' · Sessão atual' : '' }}<br><small>{{ item.id }}</small></td>
            <td>{{ localDate(item.inicio) }}</td><td>{{ localDate(item.atividade) }}</td><td>{{ localDate(item.expira_em) }}</td>
            <td><button class="button secondary" :disabled="busy" @click="pending = item">Encerrar</button></td>
          </tr></tbody>
        </table></div>
        <div v-if="state.sessoes.some(item => !item.atual)">
          <button class="button secondary" :disabled="busy" @click="pending = 'others'">Encerrar outras sessões</button>
        </div>
        <div v-if="pending" class="notice stack">
          <p>{{ pending === 'others' ? 'Encerrar todas as outras sessões?' : 'Encerrar a sessão selecionada?' }}</p>
          <div class="actions">
            <button class="button danger" :disabled="busy" @click="revoke">Confirmar encerramento</button>
            <button class="button secondary" :disabled="busy" @click="pending = undefined">Cancelar</button>
          </div>
        </div>
      </section>
      <section class="panel stack">
        <h2>Histórico de segurança</h2>
        <p>Eventos dos últimos 90 dias. Alertas essenciais também aparecem na caixa de entrada.</p>
        <ul v-if="state.eventos.length" class="profile-activity">
          <li v-for="event in state.eventos" :key="event.id"><strong>{{ actions[event.acao] ?? event.acao }}</strong>
            <time :datetime="event.data">{{ localDate(event.data) }}</time><span v-if="event.dispositivo">{{ event.dispositivo }}</span></li>
        </ul>
        <p v-else>Nenhum evento no período.</p>
        <div class="actions">
          <button class="button secondary" :disabled="busy || page === 1" @click="run(() => load(page - 1))">Anterior</button>
          <button class="button secondary" :disabled="busy || !state.mais_eventos" @click="run(() => load(page + 1))">Próxima</button>
        </div>
      </section>
    </template>
  </div>
</template>
