<script setup lang="ts">
import { ArrowLeft } from '@lucide/vue'
import Brand from '../components/Brand.vue'
</script>

<template>
  <main class="login-layout">
    <section class="login-panel panel" aria-labelledby="account-access-title">
      <Brand />
      <div class="stack">
        <h1 id="account-access-title">Cadastro de usuário</h1>
        <p>Para obter uma conta, solicite o cadastro a um titular do Setor de Patrimônio.</p>
        <div><RouterLink class="button secondary" :to="{ name: 'login' }"><ArrowLeft :size="16" aria-hidden="true" /> Voltar para o login</RouterLink></div>
      </div>
    </section>
  </main>
</template>
