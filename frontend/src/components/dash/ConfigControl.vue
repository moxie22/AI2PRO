<template>
  <div class="cfg-ctrl" :class="{ editing, dragging }" :style="posStyle"
       @pointerdown.self="startMove">
    <div class="cc-head" :class="{ 'cc-movable': editing }" @pointerdown.stop="startMove">
      <span v-if="editing" class="cc-grip" aria-hidden="true">⠿</span>
      <h4 class="cc-title">{{ title }}</h4>
      <span v-if="sub" class="cc-sub">{{ sub }}</span>
    </div>
    <div class="cc-body" ref="bodyEl">
      <slot />
    </div>
    <div v-if="editing" class="cc-resize" @pointerdown.stop="startResize" title="拖动调整尺寸">
      <svg viewBox="0 0 12 12"><path d="M11 1 L11 4 L4 11 L1 11 L1 8 Z" fill="currentColor" /></svg>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, onMounted, onBeforeUnmount, watch } from 'vue'

const props = defineProps({
  title: { type: String, default: '' },
  sub: { type: String, default: '' },
  pos: { type: Object, required: true },
  dragging: { type: Boolean, default: false },
  editing: { type: Boolean, default: false }
})
const emit = defineEmits(['move', 'resize'])

// 与 useDragResize 的 CTRL_GAP 保持一致；客服配置画布用负边距吸收此偏移，保证贴边卡片与页面左边界对齐
const GAP = 6
const posStyle = computed(() => ({
  left: `calc(${props.pos.x}% + ${GAP}px)`,
  top: `calc(${props.pos.y}% + ${GAP}px)`,
  width: `calc(${props.pos.w}% - ${GAP * 2}px)`,
  height: `calc(${props.pos.h}% - ${GAP * 2}px)`
}))

function startMove(e) { if (props.editing) emit('move', e) }
function startResize(e) { if (props.editing) emit('resize', e) }

// 内部自适应：按控件尺寸切换紧凑档，字段区滚动不裁切
const bodyEl = ref(null)
const size = ref('md')
let ro = null
function measure() {
  const el = bodyEl.value
  if (!el) return
  const host = el.parentElement
  const w = host ? host.clientWidth : el.clientWidth
  const h = el.clientHeight
  size.value = (h < 90 || w < 220) ? 'sm' : (h > 220 && w > 520) ? 'lg' : 'md'
  el.dataset.size = size.value
}
onMounted(() => {
  ro = new ResizeObserver(measure)
  if (bodyEl.value) ro.observe(bodyEl.value)
  measure()
})
onBeforeUnmount(() => { if (ro) ro.disconnect() })
watch(() => props.pos, () => requestAnimationFrame(measure), { deep: true })
</script>

<style scoped>
.cfg-ctrl{position:absolute;display:flex;flex-direction:column;min-width:0;min-height:0;overflow:hidden;
  background:var(--color-bg);border:1px solid var(--color-border);border-radius:var(--radius-lg);
  box-shadow:var(--shadow-card);transition:box-shadow .15s,border-color .15s}
.cfg-ctrl.editing{border-style:dashed;border-color:var(--color-primary)}
.cfg-ctrl.dragging{border-color:var(--color-primary);border-style:solid;box-shadow:var(--shadow-pop);z-index:5}
.cc-head{flex:0 0 auto;display:flex;align-items:center;gap:6px;height:32px;padding:0 10px;
  border-bottom:1px solid var(--color-border-light);user-select:none}
.cc-head.cc-movable{cursor:grab}
.cfg-ctrl.dragging .cc-head{cursor:grabbing}
.cc-grip{color:var(--color-text-tertiary);font-size:var(--font-size-aux);line-height:1}
.cc-title{font-size:var(--font-size-aux);font-weight:600;color:var(--color-text);
  margin:0;line-height:1.4;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cc-sub{font-size:var(--font-size-aux);color:var(--color-text-tertiary);margin-left:auto;white-space:nowrap}
.cc-body{flex:1;min-height:0;min-width:0;padding:8px 10px;overflow:auto}
.cc-body[data-size="sm"]{padding:5px 7px}
.cc-resize{position:absolute;right:0;bottom:0;width:16px;height:16px;display:flex;
  align-items:flex-end;justify-content:flex-end;padding:2px;color:var(--color-text-tertiary);
  cursor:nwse-resize;user-select:none;opacity:.55}
.cc-resize:hover{color:var(--color-primary);opacity:1}
.cc-resize svg{width:10px;height:10px}
</style>
