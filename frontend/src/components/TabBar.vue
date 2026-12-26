<template>
  <nav class="ui-tabs" :class="[`ui-tabs-${variant}`, { 'ui-tabs-surface': surface }]"
    role="tablist" :aria-label="ariaLabel">
    <button v-for="(t, idx) in normalized" :key="t.key" type="button" role="tab"
      class="ui-tab" :aria-selected="modelValue === t.key"
      :class="{ active: modelValue === t.key }"
      @click="emit('update:modelValue', t.key)">
      <slot name="tab" :tab="t" :index="idx">{{ t.label }}</slot>
    </button>
  </nav>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  modelValue: { type: [String, Number], default: '' },
  tabs: { type: Array, default: () => [] },
  variant: { type: String, default: 'line' },
  surface: { type: Boolean, default: false },
  ariaLabel: { type: String, default: '' }
})
const emit = defineEmits(['update:modelValue'])
const normalized = computed(() => props.tabs.map(t =>
  typeof t === 'string' ? { key: t, label: t } : { ...t, key: t.key ?? t.code ?? t.label }))
</script>
