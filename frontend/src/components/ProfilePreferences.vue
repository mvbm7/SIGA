<script setup lang="ts">
import { ref, watch } from 'vue'
import { activityColumns, favoriteModules, profileCharts, preferenceDefaults, useProfilePreferences, type ProfilePreferences } from '../stores/profilePreferences'
import { useSession } from '../stores/session'
const preferences = useProfilePreferences()
const session = useSession()
const draft = ref<ProfilePreferences>(preferenceDefaults())
const busy = ref(false)
const error = ref('')
const notice = ref('')
const modules = Object.entries(favoriteModules).filter(([path]) => path !== '/auditoria' || session.user?.perfil === 'TITULAR')
watch(() => preferences.values, value => { draft.value = JSON.parse(JSON.stringify(value)) }, { immediate: true })

function moveColumn(index: number, step: number) {
  const columns = [...draft.value.colunas]
  const target = index + step
  if (target < 0 || target >= columns.length) return
  ;[columns[index], columns[target]] = [columns[target], columns[index]]
  draft.value.colunas = columns
}
async function save(reset = false) {
  busy.value = true
  error.value = notice.value = ''
  try { await preferences.save(reset ? preferenceDefaults() : draft.value); notice.value = reset ? 'Preferências restauradas.' : 'Preferências salvas.' }
  catch (issue) { error.value = (issue as Error).message }
  finally { busy.value = false }
}
async function reload() {
  if (!session.user) return
  try { await preferences.load(session.user.id); error.value = ''; notice.value = 'Preferências recarregadas.' }
  catch (issue) { error.value = (issue as Error).message }
}
</script>

<template>
  <form class="panel stack" @submit.prevent="save()">
    <h2>Aparência e navegação</h2>
    <div class="form-grid">
      <label>Tema<select v-model="draft.tema"><option value="automatico">Automático</option><option value="claro">Claro</option><option value="escuro">Escuro</option></select></label>
      <label>Densidade<select v-model="draft.densidade"><option value="confortavel">Confortável</option><option value="compacta">Compacta</option></select></label>
      <label>Página inicial<select v-model="draft.pagina_inicial"><option v-for="[path, label] in modules" :key="path" :value="path">{{ label }}</option></select></label>
      <label>Registros por página em Atividades<select v-model="draft.linhas"><option v-for="size in [10,20,50]" :key="size" :value="size">{{ size }}</option></select></label>
      <label>Ordem em Atividades<select v-model="draft.ordem"><option value="recentes">Mais recentes</option><option value="antigas">Mais antigas</option></select></label>
    </div>
    <label class="audit-checkbox"><input v-model="draft.reduzir_movimento" type="checkbox"> Reduzir animações</label>
    <label class="audit-checkbox"><input v-model="draft.menu_recolhido" type="checkbox"> Iniciar com menu lateral recolhido</label>
    <label class="audit-checkbox"><input v-model="draft.legenda" type="checkbox"> Mostrar legendas dos gráficos</label>
    <fieldset class="stack"><legend>Módulos favoritos</legend>
      <label v-for="[path, label] in modules" :key="path" class="audit-checkbox"><input v-model="draft.favoritos" type="checkbox" :value="path"> {{ label }}</label>
    </fieldset>
    <fieldset class="stack"><legend>Colunas da tabela de atividades</legend>
      <label v-for="(label, key) in activityColumns" :key="key" class="audit-checkbox">
        <input v-model="draft.colunas" type="checkbox" :value="key" :disabled="draft.colunas.length === 1 && draft.colunas.includes(key)"> {{ label }}
      </label>
      <ol class="stack"><li v-for="(key, index) in draft.colunas" :key="key" class="actions">
        <span>{{ activityColumns[key] }}</span>
        <button type="button" class="button secondary" :disabled="index === 0" :aria-label="'Mover ' + activityColumns[key] + ' para cima'" @click="moveColumn(index, -1)">Subir</button>
        <button type="button" class="button secondary" :disabled="index === draft.colunas.length - 1" :aria-label="'Mover ' + activityColumns[key] + ' para baixo'" @click="moveColumn(index, 1)">Descer</button>
      </li></ol>
    </fieldset>
    <fieldset class="stack"><legend>Gráficos favoritos do perfil</legend>
      <label v-for="(label, key) in profileCharts" :key="key" class="audit-checkbox">
        <input v-model="draft.graficos" type="checkbox" :value="key"> {{ label }}
      </label>
    </fieldset>
    <h2>Notificações</h2>
    <label class="audit-checkbox"><input v-model="draft.avisos_estoque" type="checkbox"> Receber avisos informativos de estoque</label>
    <p>Alertas de segurança e pendências operacionais permanecem disponíveis.</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="notice" role="status">{{ notice }}</p>
    <div class="actions">
      <button class="button primary" :disabled="busy">Salvar preferências</button>
      <button class="button secondary" type="button" :disabled="busy" @click="save(true)">Restaurar padrões</button>
      <button v-if="error" class="button secondary" type="button" :disabled="busy" @click="reload">Recarregar preferências</button>
    </div>
  </form>
</template>
