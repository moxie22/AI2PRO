<template>
  <table class="ui-table" :class="classes" v-bind="$attrs">
    <slot />
  </table>
</template>

<script setup>
import { computed } from 'vue'

defineOptions({ inheritAttrs: false })

const props = defineProps({
  variant: { type: String, default: 'data' }
})

const classes = computed(() => ({
  'ui-table-desc': props.variant === 'desc'
}))
</script>
