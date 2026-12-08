import { defineStore } from 'pinia'

const system = () => window.matchMedia?.('(prefers-color-scheme: dark)')
let media: MediaQueryList | undefined

export const useTheme = defineStore('theme', {
  state: () => ({ dark: (localStorage.getItem('siga-theme') ?? (system()?.matches ? 'dark' : 'light')) === 'dark' }),
  actions: {
    apply() { document.documentElement.dataset.theme = this.dark ? 'dark' : 'light' },
    stopAutomatic() { if (media) media.onchange = null },
    setMode(mode: 'claro' | 'escuro' | 'automatico') {
      this.stopAutomatic()
      media = mode === 'automatico' ? system() : undefined
      this.dark = mode === 'escuro' || Boolean(media?.matches)
      if (media) media.onchange = event => { this.dark = event.matches; this.apply() }
      this.apply()
    },
    restoreLocal() {
      const saved = localStorage.getItem('siga-theme')
      this.setMode(saved === 'dark' ? 'escuro' : saved === 'light' ? 'claro' : 'automatico')
    },
    toggle() {
      this.stopAutomatic()
      this.dark = !this.dark
      localStorage.setItem('siga-theme', this.dark ? 'dark' : 'light')
      this.apply()
    },
  },
})
