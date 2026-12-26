<template>
  <table class="ui-table" :class="classes" v-bind="$attrs">
    <slot />
  </table>
</template>

<script setup>
import { computed } from 'vue'

defineOptions({ inheritAttrs: false })

const props = defineProps({
  compact: { type: Boolean, default: false },
  nowrap: { type: Boolean, default: false },
  variant: { type: String, default: 'data' }
})

const classes = computed(() => ({
  'ui-table-compact': props.compact,
  'ui-table-nowrap': props.nowrap,
  'ui-table-desc': props.variant === 'desc'
}))
</script>
