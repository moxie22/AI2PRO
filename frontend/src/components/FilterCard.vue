<template>
  <div class="ui-filter-card">
    <div class="ui-filter-card-head"><h4>{{ title }}</h4><slot name="head" /></div>
    <div class="ui-filter-row"><slot /></div>
  </div>
</template>

<script setup>
defineProps({ title: { type: String, default: '筛选条件' } })
</script>
