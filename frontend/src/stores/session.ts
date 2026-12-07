import { defineStore } from 'pinia'
import { ApiError, advanceSessionGeneration, api } from '../services/api'
import type { User } from '../types'

export const useSession = defineStore('session', {
  state: () => ({ user: null as User | null, checked: false }),
  actions: {
    async restore() {
      try { this.user = await api<User>('/auth/me') }
      catch (error) {
        if (!(error instanceof ApiError && error.status === 401)) throw error
        this.user = null
      }
      this.checked = true
    },
    async signIn(email: string, senha: string) {
      const result = await api<User | { segundo_fator: true; desafio: string }>('/auth/login', {
        method: 'POST', body: JSON.stringify({ email, senha }),
      })
      if ('segundo_fator' in result) return result.desafio
      advanceSessionGeneration()
      this.user = result
      this.checked = true
    },
    async confirmFactor(desafio: string, codigo: string) {
      const user = await api<User>('/auth/login/segundo-fator', { method: 'POST', body: JSON.stringify({ desafio, codigo }) })
      advanceSessionGeneration()
      this.user = user
      this.checked = true
    },
    async signOut() {
      advanceSessionGeneration()
      await api('/auth/logout', { method: 'POST' })
      advanceSessionGeneration()
      this.user = null
      this.checked = true
    },
  },
})
