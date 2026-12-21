<template>
  <router-view />
  <div class="toast" :class="{ show: store.toastShow, ok: store.toastType === 'ok', err: store.toastType === 'err' }">
    {{ store.toastMsg }}
  </div>
</template>

<script setup>
import { store } from './store'
</script>

<style>
@import './styles/admin.css';
</style>
