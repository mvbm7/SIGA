import { defineStore } from 'pinia'
import { api } from '../services/api'
import { useTheme } from './theme'

export interface SavedFilter {
  id: string; nome: string; periodo: string; inicio?: string | null; fim?: string | null; tipo?: string | null; situacao?: string | null; categoria_id: number | null; predio_id: number | null; setor_id: number | null
}
export const profileCharts = {
  evolucao: 'Evolução cadastral', evolucao_estoque: 'Evolução de estoque', categorias: 'Atividade por categorias',
  setores: 'Atividade por setores', predios: 'Atividade por prédios', contribuicoes: 'Contribuições de XP',
}
export const activityColumns = { data: 'Data', modulo: 'Módulo', acao: 'Ação' }
export interface ProfilePreferences {
  tema: 'claro' | 'escuro' | 'automatico'; densidade: 'compacta' | 'confortavel'; reduzir_movimento: boolean
  menu_recolhido: boolean; pagina_inicial: string; favoritos: string[]; linhas: 10 | 20 | 50
  ordem: 'recentes' | 'antigas'; colunas: (keyof typeof activityColumns)[]; graficos: (keyof typeof profileCharts)[]; legenda: boolean; avisos_estoque: boolean; medalhas: string[]; filtros: SavedFilter[]
}
interface PreferencesResponse { versao: number; valores: ProfilePreferences }
export const preferenceDefaults = (): ProfilePreferences => ({
  tema: 'automatico', densidade: 'confortavel', reduzir_movimento: false, menu_recolhido: false,
  pagina_inicial: '/', favoritos: [], linhas: 20, ordem: 'recentes', colunas: ['data', 'modulo', 'acao'], graficos: [], legenda: true, avisos_estoque: true, medalhas: [], filtros: [],
})
export const favoriteModules = {
  '/': 'Visão geral', '/patrimonios': 'Patrimônios', '/planilhas': 'Planilhas', '/estoque': 'Estoque patrimonial',
  '/relatorios': 'Relatórios e indicadores', '/historico': 'Histórico cadastral', '/analise': 'Análise inteligente',
  '/auditoria': 'Auditoria patrimonial',
}

export const useProfilePreferences = defineStore('profilePreferences', {
  state: () => ({ values: preferenceDefaults(), version: 0, owner: null as number | null }),
  actions: {
    accept(result: PreferencesResponse) {
      this.values = { ...preferenceDefaults(), ...result.valores }
      this.version = result.versao
      this.apply()
    },
    apply() {
      if (this.version > 0) useTheme().setMode(this.values.tema)
      document.documentElement.dataset.density = this.values.densidade
      document.documentElement.dataset.motion = this.values.reduzir_movimento ? 'reduced' : 'system'
    },
    clear() {
      this.$reset()
      useTheme().restoreLocal()
      this.apply()
    },
    async load(id: number) {
      const result = await api<PreferencesResponse>('/usuarios/me/preferencias')
      if (this.owner === id && Number.isInteger(result.versao) && result.valores && result.versao >= this.version) this.accept(result)
    },
    async save(values: ProfilePreferences) {
      const owner = this.owner
      const result = await api<PreferencesResponse>('/usuarios/me/preferencias', {
        method: 'PUT', body: JSON.stringify({ versao: this.version, valores: values }),
      })
      if (owner === this.owner) this.accept(result)
    },
  },
})
