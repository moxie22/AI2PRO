<template>
  <div v-if="modelValue" class="ui-modal-mask" @click.self="onMask">
    <div class="ui-modal" :class="sizeClass" role="dialog" aria-modal="true" :aria-label="title">
      <header class="ui-modal-head">
        <div class="ui-modal-title-box">
          <slot name="title"><h3>{{ title }}</h3></slot>
          <p v-if="subtitle">{{ subtitle }}</p>
        </div>
        <div class="ui-modal-head-actions">
          <slot name="head-actions" />
          <button v-if="closable" class="ui-close-btn" title="关闭" aria-label="关闭" @click="close">×</button>
        </div>
      </header>
      <slot name="after-head" />
      <div class="ui-modal-body"><slot /></div>
      <footer v-if="$slots.footer" class="ui-modal-foot"><slot name="footer" /></footer>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  width: { type: String, default: 'default' },
  closable: { type: Boolean, default: true },
  maskClose: { type: Boolean, default: true }
})
const emit = defineEmits(['update:modelValue'])
const sizeClass = computed(() => ({
  narrow: 'ui-modal-narrow', wide: 'ui-modal-wide'
})[props.width] || '')
function close() { emit('update:modelValue', false) }
function onMask() { if (props.maskClose) close() }
</script>
