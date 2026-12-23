<template>
  <div class="action-bar">
    <button v-if="back || useEmitBack" class="ui-btn ab-back" @click="onBack">
      <span class="ab-arrow">‹</span>{{ backLabel }}
    </button>
    <div v-if="showClock" class="ab-clock">
      <span class="ab-datetime">{{ nowText }}</span>
      <span class="ab-welcome">{{ welcome }}</span>
    </div>
    <div v-else class="ab-title">
      <span class="ab-title-main">{{ title }}</span>
      <span v-if="subtitle" class="ab-title-sub">{{ subtitle }}</span>
    </div>
    <span class="ab-spacer"></span>
    <button v-for="a in actions" :key="a.key" class="ui-btn" :class="kindClass(a.kind)"
      :disabled="!!a.disabled" :title="a.title || ''" @click="$emit('action', a.key)">
      <span v-if="a.icon" class="ab-ico">{{ a.icon }}</span>{{ a.label }}
    </button>
    <slot />
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'

const props = defineProps({
  back: { type: Boolean, default: false },
  backLabel: { type: String, default: '返回上级' },
  backView: { type: String, default: 'overview' },
  useEmitBack: { type: Boolean, default: false },
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  showClock: { type: Boolean, default: false },
  welcome: { type: String, default: '欢迎进入工作台' },
  actions: { type: Array, default: () => [] }
})
const emit = defineEmits(['action', 'back'])

const nowText = ref('')
let timer = null
const WEEK = ['日', '一', '二', '三', '四', '五', '六']
function tick() {
  const d = new Date()
  const p = n => String(n).padStart(2, '0')
  nowText.value = `${d.getFullYear()}年${p(d.getMonth() + 1)}月${p(d.getDate())}日 ` +
    `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())} 星期${WEEK[d.getDay()]}`
}
onMounted(() => { tick(); timer = setInterval(tick, 1000) })
onBeforeUnmount(() => { if (timer) clearInterval(timer) })

function kindClass(kind) {
  return ({
    primary: 'ui-btn-primary', secondary: 'ui-btn-secondary', other: 'ui-btn-other',
    danger: 'ui-btn-danger-plain', text: 'ui-btn-text'
  })[kind] || 'ui-btn-other'
}
function onBack() {
  if (props.useEmitBack) emit('back')
  else window.dispatchEvent(new CustomEvent('cs-goto', { detail: props.backView }))
}
</script>

<style scoped>
.action-bar{flex:0 0 auto;display:flex;align-items:center;gap:8px;padding:8px 12px;min-height:44px;
  background:var(--color-bg);border:1px solid var(--color-border);border-radius:var(--radius-lg);
  box-shadow:var(--shadow-card);margin-bottom:12px}
.ab-back{color:var(--color-text-secondary);border-color:var(--color-border);background:var(--color-bg)}
.ab-back:hover{color:var(--color-primary);border-color:var(--color-primary)}
.ab-arrow{font-size:var(--font-size-page);line-height:0;margin-right:2px}
.ab-clock{display:flex;align-items:baseline;gap:14px;min-width:0}
.ab-datetime{font-family:var(--font-mono);font-size:var(--font-size-body);color:var(--color-text);font-weight:600;white-space:nowrap}
.ab-welcome{font-size:var(--font-size-aux);color:var(--color-text-secondary);white-space:nowrap}
.ab-title{display:flex;align-items:baseline;gap:8px;min-width:0}
.ab-title-main{font-size:var(--font-size-body);font-weight:600;color:var(--color-text)}
.ab-title-sub{font-size:var(--font-size-aux);color:var(--color-text-tertiary)}
.ab-spacer{flex:1}
.ab-ico{font-size:var(--font-size-sm);line-height:1}
</style>
