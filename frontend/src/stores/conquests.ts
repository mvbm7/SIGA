import { defineStore } from 'pinia'
import { api } from '../services/api'

export interface Performance {
  xp: number; nivel: number; titulo: string; proximo: number | null; faltam: number; progresso: number
  xp_mensal: number; xp_semanal: number; xp_pendente: number; participar: boolean; ranking: boolean; avisos: boolean
  pendentes: number; posicoes: Record<string, number | null>; contribuicoes: Record<string, number>
  evolucao: { nome: string; total: number }[]
  categorias_xp: { nome: string; total: number }[]
  niveis_alcancados: { nivel: number; ocorrido_em: string }[]
  medalhas: { codigo: string; nome: string; tipo: string; meta: number; progresso: number; desbloqueada_em: string | null }[]
}

export const useConquests = defineStore('conquests', {
  state: () => ({
    active: false, admin: false, checked: false, profile: null as Performance | null, generation: 0,
  }),
  actions: {
    reset() {
      this.generation++
      this.active = this.admin = this.checked = false
      this.profile = null
    },
    async load(intern: boolean) {
      const generation = this.generation
      try {
        if (!this.checked) {
          const state = await api<{ ativo: boolean; administracao: boolean }>('/conquistas/estado')
          if (generation !== this.generation) return
          this.active = state.ativo
          this.admin = state.administracao
          this.checked = true
        }
        if (this.active && intern) {
          const profile = await api<Performance>('/conquistas/me')
          if (generation === this.generation) this.profile = profile
        }
      } catch {
        // A indisponibilidade da gamificação não bloqueia a navegação patrimonial.
      }
    },
  },
})
