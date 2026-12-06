import { defineStore } from 'pinia'
import { ApiError, api } from '../services/api'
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
      this.user = await api<User>('/auth/login', { method: 'POST', body: JSON.stringify({ email, senha }) })
      this.checked = true
    },
    async signOut() {
      await api('/auth/logout', { method: 'POST' })
      this.user = null
      this.checked = true
    },
  },
})
