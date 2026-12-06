import { defineStore } from 'pinia'

export const useTheme = defineStore('theme', {
  state: () => ({ dark: localStorage.getItem('siga-theme') === 'dark' }),
  actions: {
    apply() { document.documentElement.dataset.theme = this.dark ? 'dark' : 'light' },
    toggle() {
      this.dark = !this.dark
      localStorage.setItem('siga-theme', this.dark ? 'dark' : 'light')
      this.apply()
    },
  },
})
