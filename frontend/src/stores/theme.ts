import { defineStore } from 'pinia'

const system = () => window.matchMedia?.('(prefers-color-scheme: dark)')
let media: MediaQueryList | undefined

export const useTheme = defineStore('theme', {
  state: () => ({ dark: localStorage.getItem('siga-theme') === 'dark' }),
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
      this.stopAutomatic()
      this.dark = localStorage.getItem('siga-theme') === 'dark'
      this.apply()
    },
    toggle() {
      this.stopAutomatic()
      this.dark = !this.dark
      localStorage.setItem('siga-theme', this.dark ? 'dark' : 'light')
      this.apply()
    },
  },
})
