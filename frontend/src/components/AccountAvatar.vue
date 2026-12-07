<script setup lang="ts">
import { computed, ref, watch } from 'vue'
const props = defineProps<{ nome: string; foto?: string | null; curta?: boolean }>()
const failed = ref(false)
watch(() => props.foto, () => { failed.value = false })
const initials = computed(() => props.nome.trim().split(/\s+/).slice(0, props.curta ? 1 : 2)
  .map(word => Array.from(word)[0]).join('').toLocaleUpperCase('pt-BR'))
</script>

<template>
  <img v-if="foto && !failed" :src="'/api/usuarios/avatares/' + encodeURIComponent(foto)" alt=""
    class="account-avatar-image" @error="failed = true">
  <span v-else aria-hidden="true">{{ initials }}</span>
</template>

<style scoped>
.account-avatar-image { display: block; width: 100%; height: 100%; object-fit: cover; border-radius: 50%; }
</style>
