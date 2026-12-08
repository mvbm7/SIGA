<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowDown, ArrowUp } from '@lucide/vue'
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

const columnOrder = computed(() => [
  ...draft.value.colunas,
  ...(Object.keys(activityColumns) as (keyof typeof activityColumns)[]).filter(key => !draft.value.colunas.includes(key)),
])

function moveColumn(index: number, step: number) {
  const columns = [...draft.value.colunas]
  const target = index + step
  if (index < 0 || target < 0 || target >= columns.length) return
  ;[columns[index], columns[target]] = [columns[target], columns[index]]
  draft.value.colunas = columns
}
async function save(reset = false) {
  if (busy.value) return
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
  <form class="panel stack preferences-form" @submit.prevent="save()">
    <h2>Aparência e navegação</h2>
    <div class="form-grid">
      <label>Tema<select v-model="draft.tema"><option value="automatico">Automático</option><option value="claro">Claro</option><option value="escuro">Escuro</option></select></label>
      <label>Densidade<select v-model="draft.densidade"><option value="confortavel">Confortável</option><option value="compacta">Compacta</option></select></label>
      <label>Página inicial<select v-model="draft.pagina_inicial"><option v-for="[path, label] in modules" :key="path" :value="path">{{ label }}</option></select></label>
      <label>Registros por página em Atividades<select v-model="draft.linhas"><option v-for="size in [10,20,50]" :key="size" :value="size">{{ size }}</option></select></label>
      <label>Ordem em Atividades<select v-model="draft.ordem"><option value="recentes">Mais recentes</option><option value="antigas">Mais antigas</option></select></label>
    </div>
    <div class="preference-options">
      <label class="audit-checkbox"><input v-model="draft.reduzir_movimento" type="checkbox"> Reduzir animações</label>
      <label class="audit-checkbox"><input v-model="draft.menu_recolhido" type="checkbox"> Iniciar com menu lateral recolhido</label>
      <label class="audit-checkbox"><input v-model="draft.legenda" type="checkbox"> Mostrar legendas dos gráficos</label>
    </div>
    <fieldset class="preference-group"><legend>Módulos favoritos</legend>
      <div class="preference-options">
        <label v-for="[path, label] in modules" :key="path" class="audit-checkbox"><input v-model="draft.favoritos" type="checkbox" :value="path"> {{ label }}</label>
      </div>
    </fieldset>
    <fieldset class="preference-group"><legend>Colunas da tabela de atividades</legend>
      <p class="muted">Selecione as colunas visíveis e use as setas para mudar a ordem.</p>
      <ul class="preference-columns">
        <li v-for="(key, index) in columnOrder" :key="key">
          <label class="audit-checkbox">
            <input v-model="draft.colunas" type="checkbox" :value="key" :disabled="draft.colunas.length === 1 && index === 0">
            {{ activityColumns[key] }}
          </label>
          <div v-if="index < draft.colunas.length" class="column-controls">
            <button type="button" class="button secondary" :disabled="index === 0"
              :aria-label="'Mover ' + activityColumns[key] + ' para cima'" title="Subir" @click="moveColumn(index, -1)">
              <ArrowUp :size="16" aria-hidden="true" />
            </button>
            <button type="button" class="button secondary" :disabled="index === draft.colunas.length - 1"
              :aria-label="'Mover ' + activityColumns[key] + ' para baixo'" title="Descer" @click="moveColumn(index, 1)">
              <ArrowDown :size="16" aria-hidden="true" />
            </button>
          </div>
        </li>
      </ul>
    </fieldset>
    <fieldset class="preference-group"><legend>Gráficos favoritos do perfil</legend>
      <div class="preference-options">
        <label v-for="(label, key) in profileCharts" :key="key" class="audit-checkbox">
          <input v-model="draft.graficos" type="checkbox" :value="key"> {{ label }}
        </label>
      </div>
    </fieldset>
    <fieldset class="preference-group"><legend>Notificações</legend>
      <label class="audit-checkbox"><input v-model="draft.avisos_estoque" type="checkbox"> Receber avisos informativos de estoque</label>
      <p class="muted">Alertas de segurança e pendências operacionais permanecem disponíveis.</p>
    </fieldset>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="notice" role="status">{{ notice }}</p>
    <div class="actions">
      <button class="button primary" :disabled="busy">Salvar preferências</button>
      <button class="button secondary" type="button" :disabled="busy" @click="save(true)">Restaurar padrões</button>
      <button v-if="error" class="button secondary" type="button" :disabled="busy" @click="reload">Recarregar preferências</button>
    </div>
  </form>
</template>


<style scoped>
.preferences-form { max-inline-size: 64rem; }
.preference-group {
  min-inline-size: 0;
  border: 1px solid var(--border);
  border-radius: var(--small-radius);
  padding: 8px 16px 12px;
}
.preference-group legend { padding-inline: 4px; font-weight: 650; }
.preference-options {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
  gap: 8px;
}
.preference-columns { display: grid; gap: 4px; max-inline-size: 28rem; margin-top: 8px; }
.preference-columns li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.column-controls { display: flex; gap: 8px; }
.column-controls .button { inline-size: 44px; min-block-size: 44px; padding: 0; }
@media (forced-colors: none) {
  .audit-checkbox {
    padding: 6px 10px;
    border-radius: var(--small-radius);
  }
  .preference-options .audit-checkbox {
    border: 1px solid var(--border);
    background: var(--panel);
  }
  .audit-checkbox:has(input:checked) { background: var(--subtle); }
  .preference-options .audit-checkbox:has(input:checked) {
    border-color: color-mix(in srgb, var(--brand) 48%, var(--border));
  }
  .audit-checkbox input {
    appearance: none;
    display: grid;
    place-items: center;
    padding: 0;
    block-size: 20px;
    border-radius: 6px;
    cursor: inherit;
  }
  .audit-checkbox input:checked {
    background: var(--brand);
    border-color: var(--brand);
  }
  .audit-checkbox input:checked::after {
    content: '';
    inline-size: 5px;
    block-size: 10px;
    border: solid var(--on-brand);
    border-width: 0 2px 2px 0;
    transform: translateY(-1px) rotate(45deg);
  }
  .audit-checkbox:has(input:disabled) { cursor: default; }
  .audit-checkbox input:disabled { opacity: .7; }
  @media (hover: hover) {
    .audit-checkbox:hover:has(input:enabled) { box-shadow: inset 0 0 0 1px var(--brand); }
  }
}
</style>
