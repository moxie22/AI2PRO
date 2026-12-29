<template>
  <div class="pt-wrap">
    <div class="pt-toolbar">
      <span class="pt-summary">已勾选 <b>{{ checked.size }}</b> / {{ total }} 项</span>
      <span class="pt-spacer"></span>
      <button v-if="!readonly" type="button" class="ui-btn ui-btn-other ui-btn-sm" @click="selectAll">全选全部</button>
      <button v-if="!readonly" type="button" class="ui-btn ui-btn-other ui-btn-sm" @click="clearAll">清空权限</button>
    </div>
    <div v-for="mod in modules" :key="mod.key" class="pt-mod ui-card">
      <div class="pt-mod-head">
        <h4>{{ mod.label }}</h4>
        <button v-if="!readonly" type="button" class="ui-btn ui-btn-other ui-btn-sm" @click="toggleModule(mod)">
          {{ moduleAll(mod) ? '取消本模块' : '全选本模块' }}
        </button>
      </div>
      <div class="pt-menus">
        <div v-for="m in mod.menus" :key="m.code" class="pt-menu">
          <label class="pt-menu-row">
            <input type="checkbox" :checked="checked.has(m.code)" :disabled="readonly" @change="toggle(m.code)">
            <span class="pt-menu-name">{{ m.name }}</span>
            <span class="pt-code">{{ m.code }}</span>
            <span class="pt-kind">菜单</span>
          </label>
          <div v-if="(m.buttons || []).length" class="pt-buttons">
            <label v-for="b in m.buttons" :key="b.code" class="pt-btn-item">
              <input type="checkbox" :checked="checked.has(b.code)" :disabled="readonly" @change="toggle(b.code)">
              <span>{{ b.name }}</span>
              <code>{{ b.code }}</code>
            </label>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({
  modules: { type: Array, default: () => [] },
  modelValue: { type: Array, default: () => [] },
  readonly: { type: Boolean, default: false }
})
const emit = defineEmits(['update:modelValue'])

const checked = ref(new Set())

watch(() => props.modelValue, (v) => {
  const next = new Set(v || [])
  if (next.size !== checked.value.size || Array.from(next).some(c => !checked.value.has(c))) {
    checked.value = next
  }
}, { immediate: true, deep: true })

function moduleCodes(mod) {
  return (mod.menus || []).flatMap(m => [m.code, ...((m.buttons || []).map(b => b.code))])
}
const allCodes = computed(() => (props.modules || []).flatMap(moduleCodes))
const total = computed(() => allCodes.value.length)

function moduleAll(mod) {
  const codes = moduleCodes(mod)
  return codes.length > 0 && codes.every(c => checked.value.has(c))
}
function emitChecked() {
  emit('update:modelValue', Array.from(checked.value))
}
function toggle(code) {
  if (props.readonly) return
  const s = new Set(checked.value)
  if (s.has(code)) s.delete(code)
  else s.add(code)
  checked.value = s
  emitChecked()
}
function toggleModule(mod) {
  if (props.readonly) return
  const s = new Set(checked.value)
  const codes = moduleCodes(mod)
  if (moduleAll(mod)) codes.forEach(c => s.delete(c))
  else codes.forEach(c => s.add(c))
  checked.value = s
  emitChecked()
}
function selectAll() {
  if (props.readonly) return
  checked.value = new Set(allCodes.value)
  emitChecked()
}
function clearAll() {
  if (props.readonly) return
  checked.value = new Set()
  emitChecked()
}
</script>

<style scoped>
.pt-wrap{display:flex;flex-direction:column;gap:12px}
.pt-toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.pt-summary{font-size:var(--font-size-aux);color:var(--muted)}
.pt-summary b{color:var(--color-primary);font-family:var(--font-mono)}
.pt-spacer{flex:1}
.pt-mod{padding:14px 18px}
.pt-mod-head{display:flex;align-items:center;justify-content:space-between;gap:8px;padding-bottom:10px;border-bottom:1px solid var(--color-border)}
.pt-mod-head h4{font-size:var(--font-size-body);font-weight:600;margin:0}
.pt-menus{margin-top:10px;display:flex;flex-direction:column;gap:12px}
.pt-menu-row{display:flex;align-items:center;gap:9px;cursor:pointer;font-size:var(--font-size-body)}
.pt-menu-row input,.pt-btn-item input{width:auto;accent-color:var(--color-primary);cursor:pointer}
.pt-menu-name{font-weight:600}
.pt-code{font-family:var(--font-mono);font-size:11px;color:var(--dim)}
.pt-kind{font-size:11px;color:var(--color-primary);background:var(--color-primary-bg);border-radius:4px;padding:1px 6px}
.pt-buttons{margin:8px 0 0 24px;padding:10px 12px;background:var(--color-bg-layout);border-radius:8px;display:flex;flex-wrap:wrap;gap:8px 18px}
.pt-btn-item{display:flex;align-items:center;gap:7px;font-size:var(--font-size-aux);color:var(--color-text-secondary);cursor:pointer}
.pt-btn-item code{font-family:var(--font-mono);font-size:10px;color:var(--dim)}
</style>