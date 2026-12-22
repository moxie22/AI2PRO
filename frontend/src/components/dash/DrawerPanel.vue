<template>
  <teleport to="body">
    <transition name="drawer">
      <div v-if="modelValue" class="dr-mask" @click.self="close">
        <aside class="dr-panel" :style="{ width: width }">
          <header class="dr-head">
            <div class="dr-head-txt"><b>{{ title }}</b><span v-if="sub" class="dr-sub">{{ sub }}</span></div>
            <button class="dr-close" title="关闭" @click="close">×</button>
          </header>
          <div class="dr-body"><slot /></div>
          <footer class="dr-foot">
            <span class="dr-foot-tip">{{ tip }}</span>
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="close">关闭</button>
            <button class="ui-btn ui-btn-primary ui-btn-sm" @click="close">完成</button>
          </footer>
        </aside>
      </div>
    </transition>
  </teleport>
</template>

<script setup>
defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '' },
  sub: { type: String, default: '' },
  tip: { type: String, default: '' },
  width: { type: String, default: '520px' }
})
const emit = defineEmits(['update:modelValue'])
function close() { emit('update:modelValue', false) }
</script>

<style scoped>
.dr-mask{position:fixed;inset:0;z-index:200;background:rgba(0,0,0,.32);display:flex;justify-content:flex-end}
.dr-panel{height:100%;display:flex;flex-direction:column;background:var(--color-bg);
  box-shadow:-8px 0 32px rgba(0,0,0,.16);max-width:92vw}
.dr-head{flex:0 0 auto;display:flex;align-items:center;gap:8px;padding:14px 16px;border-bottom:1px solid var(--color-border-light)}
.dr-head-txt{display:flex;flex-direction:column;gap:2px;min-width:0}
.dr-head b{font-size:var(--font-size-body);color:var(--color-text)}
.dr-sub{font-size:var(--font-size-aux);color:var(--color-text-tertiary)}
.dr-close{margin-left:auto;width:28px;height:28px;border:0;background:transparent;color:var(--color-text-tertiary);
  font-size:var(--font-size-metric-sm);line-height:1;cursor:pointer;border-radius:var(--radius)}
.dr-close:hover{background:var(--color-bg-hover);color:var(--color-text)}
.dr-body{flex:1;min-height:0;overflow:auto;padding:16px}
.dr-body :deep(.f-grid label),.dr-body :deep(.full){font-size:var(--font-size-aux);color:var(--color-text-secondary)}
.dr-body :deep(input),.dr-body :deep(select),.dr-body :deep(textarea){width:100%;padding:6px 9px;border:1px solid var(--color-border);
  border-radius:var(--radius-sm);font-size:var(--font-size-aux);color:var(--color-text);background:var(--color-bg)}
.dr-foot{flex:0 0 auto;display:flex;align-items:center;gap:8px;padding:12px 16px;border-top:1px solid var(--color-border-light)}
.dr-foot-tip{flex:1;font-size:var(--font-size-aux);color:var(--color-text-tertiary)}
.drawer-enter-active,.drawer-leave-active{transition:opacity .2s ease}
.drawer-enter-active .dr-panel,.drawer-leave-active .dr-panel{transition:transform .22s ease}
.drawer-enter-from,.drawer-leave-to{opacity:0}
.drawer-enter-from .dr-panel,.drawer-leave-to .dr-panel{transform:translateX(100%)}
</style>
