<script setup lang="ts">
import { ref, watch } from 'vue'
import { Eye, EyeOff } from '@lucide/vue'

defineOptions({ inheritAttrs: false })
defineProps<{ label: string; id: string; toggleLabel?: string }>()
const password = defineModel<string>({ required: true })
const visible = ref(false)

watch(password, value => {
  if (!value) visible.value = false
})
</script>

<template>
  <div class="password-field">
    <label :for="id">{{ label }}</label>
    <div class="password-control">
      <input :id="id" v-model="password" v-bind="$attrs" :type="visible ? 'text' : 'password'"
        autocapitalize="none" :spellcheck="false">
      <button type="button" class="icon-button" :aria-controls="id"
        :aria-label="(visible ? 'Ocultar ' : 'Mostrar ') + (toggleLabel ?? 'senha')" @click="visible = !visible">
        <EyeOff v-if="visible" :size="18" aria-hidden="true" />
        <Eye v-else :size="18" aria-hidden="true" />
      </button>
    </div>
    <slot />
  </div>
</template>
