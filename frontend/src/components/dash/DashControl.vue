<template>
  <div class="dash-ctrl" :class="['t-' + type, 'sz-' + size, { dragging, editing }]"
       :style="posStyle"
       @pointerdown.self="startMove"
       @click="onClick">
    <div class="dc-head">
      <span class="dc-fields" :class="{ 'dc-movable': editing }" @pointerdown.stop="startMove">
        <span v-if="editing" class="dc-grip" aria-hidden="true">⠿</span>
        <h4 class="dc-title">{{ title }}</h4>
      </span>
      <span v-if="sub" class="dc-sub">{{ sub }}</span>
      <button v-if="editing" class="dc-del" title="删除控件" @pointerdown.stop @click.stop="$emit('delete')">×</button>
    </div>

    <div class="dc-body" ref="bodyEl">
      <!-- 指标：数字 + 标签 -->
      <div v-if="type === 'metric'" class="c-metric">
        <div class="cm-val" :class="tone">{{ value }}</div>
        <div v-if="label" class="cm-label">{{ label }}</div>
        <div v-if="target" class="cm-target">{{ target }}</div>
      </div>

      <!-- 折线：活跃趋势 -->
      <div v-else-if="type === 'line'" class="c-line">
        <div v-if="points.length" class="c-line-plot">
          <svg viewBox="0 0 320 92" preserveAspectRatio="none">
            <defs>
              <linearGradient :id="gid" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stop-color="var(--color-primary)" stop-opacity="0.16" />
                <stop offset="100%" stop-color="var(--color-primary)" stop-opacity="0" />
              </linearGradient>
            </defs>
            <path :d="area" :fill="'url(#' + gid + ')'" />
            <path :d="line" fill="none" stroke="var(--color-primary)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
            <circle v-for="(pt, i) in points" :key="i" :cx="pt.x" :cy="pt.y" r="3" fill="var(--color-bg)" stroke="var(--color-primary)" stroke-width="1.8" />
          </svg>
          <span v-for="(pt, i) in points" :key="'v' + i" class="c-line-val"
            :style="{ left: (Number(pt.x) / 320 * 100) + '%', top: (Number(pt.y) / 92 * 100) + '%' }">{{ pt.v }}</span>
          <span v-for="(pt, i) in points" :key="'d' + i" class="c-line-date"
            :style="{ left: (Number(pt.x) / 320 * 100) + '%' }">{{ pt.date }}</span>
        </div>
        <span v-else class="c-empty">暂无数据</span>
      </div>

      <!-- 环形：命中率 / 覆盖率 -->
      <div v-else-if="type === 'ring'" class="c-ring">
        <div class="cr-box">
          <svg class="cr-svg" viewBox="0 0 100 100">
            <circle class="cr-track" cx="50" cy="50" r="36" />
            <circle class="cr-seg" :class="grade" cx="50" cy="50" r="36" :stroke="stroke"
              :stroke-dasharray="C" :stroke-dashoffset="offset" transform="rotate(-90 50 50)" />
          </svg>
          <div class="cr-center" :class="grade">{{ display }}</div>
        </div>
      </div>

      <!-- 条形列表：入口分布 / 工具调用 -->
      <div v-else-if="type === 'bar'" class="c-bar">
        <div class="cb-row" v-for="it in items" :key="it.name">
          <span class="cb-name">{{ it.name }}</span>
          <div class="cb-track"><div class="cb-fill" :style="{ width: it.pct + '%', background: it.color || 'var(--color-primary)' }"></div></div>
          <span class="cb-val">{{ it.value }}</span>
        </div>
        <span v-if="!items.length" class="c-empty">暂无数据</span>
      </div>

      <!-- 状态球 -->
      <div v-else-if="type === 'status'" class="c-status">
        <div class="cs-orb" :class="on ? 'on' : 'off'">
          <div class="cs-core"><b>{{ on ? '在线' : '待命' }}</b><span v-if="label">{{ label }}</span></div>
        </div>
        <div class="cs-meta">
          <div class="cs-row" v-for="r in rows" :key="r.label" :class="{ 'csr-goto': r.goto }" @click.stop="onCellClick(r.goto)">
            <span class="csr-label">{{ r.label }}</span>
            <span class="csr-val" :class="r.tone || ''">{{ r.value }}</span>
          </div>
        </div>
      </div>

      <!-- 资产格 -->
      <div v-else-if="type === 'assets'" class="c-assets">
        <div class="ca-cell" v-for="it in items" :key="it.name"
             :class="{ 'ca-goto': it.goto }" @click.stop="onCellClick(it.goto)">
          <span class="ca-ico">{{ it.ico }}</span>
          <span class="ca-label">{{ it.name }}</span>
          <b>{{ it.value }}</b>
        </div>
      </div>
    </div>

    <!-- 缩放把手：仅编辑模式显示 -->
    <div v-if="editing" class="dc-resize" @pointerdown.stop="startResize" title="拖动调整尺寸">
      <svg viewBox="0 0 12 12"><path d="M11 1 L11 4 L4 11 L1 11 L1 8 Z" fill="currentColor" /></svg>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { LAYOUT_BASE, CTRL_GAP } from '../../composables/useDragResize'

const props = defineProps({
  type: { type: String, required: true },       // metric | line | ring | bar | status | assets
  title: { type: String, default: '' },
  sub: { type: String, default: '' },
  label: { type: String, default: '' },
  value: { type: [String, Number], default: '' },
  tone: { type: String, default: '' },
  target: { type: String, default: '' },
  points: { type: Array, default: () => [] },
  percent: { type: Number, default: null },
  grade: { type: String, default: '' },
  stroke: { type: String, default: 'var(--color-primary)' },
  display: { type: String, default: '' },
  items: { type: Array, default: () => [] },
  on: { type: Boolean, default: false },
  rows: { type: Array, default: () => [] },
  pos: { type: Object, required: true },         // { x, y, w, h }
  dragging: { type: Boolean, default: false },
  editing: { type: Boolean, default: false },
  goto: { type: String, default: '' },           // 点击穿透目标，空则不穿透
  suppressClick: { type: Function, default: () => false }
})
const emit = defineEmits(['move', 'resize', 'navigate', 'delete'])

const bodyEl = ref(null)
const size = ref('md')
const C = 2 * Math.PI * 36
const gid = 'g' + Math.random().toString(36).slice(2, 8)

// 控件四周各留 GAP，相邻控件之间形成 2*GAP 的间距；边缘也不贴画布
// 纵向位置/高度按固定基准换算成 px，与看板容器高度解耦：调整看板高度时控件不变形。
// 横向仍用百分比，跟随看板宽度（同排两列此消彼长）。
const posStyle = computed(() => {
  const p = props.pos
  return {
    left: `calc(${p.x}% + ${CTRL_GAP}px)`,
    top: `${p.y / 100 * LAYOUT_BASE.h + CTRL_GAP}px`,
    width: `calc(${p.w}% - ${CTRL_GAP * 2}px)`,
    height: `${p.h / 100 * LAYOUT_BASE.h - CTRL_GAP * 2}px`
  }
})
const offset = computed(() => props.percent == null ? C : C * (1 - Math.max(0, Math.min(100, props.percent)) / 100))

const line = computed(() => props.points.map((p, i) => (i ? 'L' : 'M') + p.x + ' ' + p.y).join(' '))
const area = computed(() => {
  const p = props.points
  if (!p.length) return ''
  return 'M ' + p[0].x + ' 84 L ' + p.map(q => q.x + ' ' + q.y).join(' L ') + ' L ' + p[p.length - 1].x + ' 84 Z'
})

function startMove(e) { if (props.editing) emit('move', e) }
function startResize(e) { if (props.editing) emit('resize', e) }
function onClick() {
  if (props.suppressClick()) return
  if (props.goto) emit('navigate', props.goto)
}
function onCellClick(target) {
  if (props.suppressClick()) return
  if (target) emit('navigate', target)
}

let ro = null
function measure() {
  const el = bodyEl.value
  if (!el) return
  // 用控件整体尺寸分档（body 受 padding 影响会偏小，导致误判为 xs）
  const host = el.parentElement
  const w = host ? host.clientWidth : el.clientWidth
  const h = host ? host.clientHeight : el.clientHeight
  // 高度优先级更高：控件太扁时内容放不下，一律降档
  if (h < 64 || w < 85) size.value = 'xs'
  else if (h < 84 || w < 105) size.value = 'sm'
  else if (h > 150 && w > 280) size.value = 'lg'
  else size.value = 'md'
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
.dash-ctrl{position:absolute;display:flex;flex-direction:column;min-width:0;min-height:0;overflow:hidden;
  background:var(--color-bg);border:1px solid var(--color-border);border-radius:var(--radius-lg);
  box-shadow:var(--shadow-card);transition:box-shadow .15s,border-color .15s}
/* 非编辑态：干净的展示卡 */
.dash-ctrl.editing{border-style:dashed;border-color:var(--color-primary)}
.dash-ctrl.dragging{border-color:var(--color-primary);border-style:solid;box-shadow:var(--shadow-pop);z-index:5}
.dc-head{flex:0 0 auto;display:flex;align-items:center;justify-content:space-between;gap:6px;
  height:30px;padding:0 10px;border-bottom:1px solid var(--color-border-light);user-select:none}
.dc-fields{display:flex;align-items:center;gap:6px;min-width:0}
.dc-fields.dc-movable{cursor:grab}
.dash-ctrl.dragging .dc-fields{cursor:grabbing}
.dc-grip{color:var(--color-text-tertiary);font-size:var(--font-size-aux);line-height:1}
.dc-title{font-size:var(--font-size-aux);font-weight:600;color:var(--color-text);
  margin:0;line-height:1.4;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dc-sub{font-size:var(--font-size-aux);color:var(--color-text-tertiary);white-space:nowrap}
.dc-del{flex:0 0 auto;margin-left:auto;width:18px;height:18px;padding:0;border:0;border-radius:var(--radius);
  background:transparent;color:var(--color-text-tertiary);font-size:var(--font-size-page);line-height:1;cursor:pointer}
.dc-del:hover{color:var(--color-danger);background:rgba(227,77,89,.08)}
.dc-body{flex:1;min-height:0;min-width:0;padding:8px 10px;display:flex;align-items:center;justify-content:center}
.dc-resize{position:absolute;right:0;bottom:0;width:16px;height:16px;display:flex;align-items:flex-end;justify-content:flex-end;
  padding:2px;color:var(--color-text-tertiary);cursor:nwse-resize;user-select:none;opacity:.55}
.dc-resize:hover{color:var(--color-primary);opacity:1}
.dc-resize svg{width:10px;height:10px}
.c-empty{font-size:var(--font-size-aux);color:var(--color-text-tertiary)}

/* 指标 */
.c-metric{display:flex;flex-direction:column;align-items:center;justify-content:center;width:100%;height:100%;gap:2px;text-align:center}
.cm-val{font-family:var(--font-mono);font-size:var(--font-size-metric);font-weight:700;line-height:1;color:var(--color-text)}
.cm-val.warn,.cm-val.hot{color:var(--color-warning)}
.cm-val.ok,.cm-val.green{color:var(--color-success)}
.cm-val.err{color:var(--color-danger)}
.cm-label{font-size:var(--font-size-aux);color:var(--color-text-secondary)}
.cm-target{font-size:var(--font-size-aux);color:var(--color-text-tertiary)}

/* 折线 */
.c-line{width:100%;height:100%;display:flex;align-items:stretch;justify-content:center}
.c-line-plot{position:relative;width:100%;height:100%}
.c-line svg{width:100%;height:100%;overflow:visible}
.c-line-val,.c-line-date{position:absolute;transform:translateX(-50%);font-size:10px;line-height:1;white-space:nowrap;pointer-events:none;font-family:var(--font-mono)}
.c-line-val{transform:translate(-50%,calc(-100% - 6px));color:var(--color-text-secondary)}
.c-line-date{bottom:0;color:var(--color-text-tertiary)}

/* 环形 */
.c-ring{width:100%;height:100%;display:flex;align-items:center;justify-content:center}
.cr-box{position:relative;height:100%;aspect-ratio:1;max-width:100%}
.cr-svg{width:100%;height:100%}
.cr-track{fill:none;stroke:var(--color-border-light);stroke-width:9}
.cr-seg{fill:none;stroke-width:9;stroke-linecap:round;transition:stroke-dashoffset .3s}
.cr-center{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
  font-family:var(--font-mono);font-weight:700;color:var(--color-text)}
.cr-center.ok{color:var(--color-success)}
.cr-center.err{color:var(--color-danger)}

/* 条形 */
.c-bar{width:100%;height:100%;display:flex;flex-direction:column;justify-content:center;gap:7px;overflow:hidden}
.cb-row{display:flex;align-items:center;justify-content:flex-start;gap:8px;font-size:var(--font-size-aux)}
.cb-name{flex:0 1 auto;min-width:0;max-width:136px;color:var(--color-text-secondary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cb-track{flex:1 1 120px;max-width:120px;height:6px;background:var(--color-border-light);border-radius:var(--radius-pill);overflow:hidden}
.cb-fill{height:100%;border-radius:var(--radius-pill);transition:width .3s}
.cb-val{width:26px;flex:0 0 26px;text-align:right;font-family:var(--font-mono);color:var(--color-text)}

/* 状态 */
.c-status{width:100%;height:100%;display:flex;align-items:center;gap:16px;justify-content:center}
.cs-orb{flex:0 0 auto;height:78px;width:78px;aspect-ratio:1;border-radius:50%;display:flex;align-items:center;justify-content:center;
  background:var(--color-primary-bg);border:1px solid var(--color-primary)}
.cs-orb.off{background:rgba(245,74,69,.08);border-color:var(--color-danger)}
.cs-core{display:flex;flex-direction:column;align-items:center;gap:2px}
.cs-core b{font-size:var(--font-size-page);color:var(--color-success)}
.cs-orb.off .cs-core b{color:var(--color-danger)}
.cs-core span{font-size:var(--font-size-aux);color:var(--color-text-secondary)}
.cs-meta{flex:1;min-width:0;display:flex;flex-direction:column;gap:9px}
.cs-row{display:flex;align-items:center;gap:8px;font-size:var(--font-size-aux)}
.csr-goto{cursor:pointer}
.csr-goto:hover .csr-label,.csr-goto:hover .csr-val{color:var(--color-primary)}
.csr-label{width:56px;flex:0 0 56px;color:var(--color-text-secondary)}
.csr-val{color:var(--color-text);font-family:var(--font-mono);text-align:right}
.csr-val.ok{color:var(--color-success)}.csr-val.err{color:var(--color-danger)}

/* 资产格 */
.c-assets{width:100%;height:100%;display:grid;grid-template-columns:repeat(3,1fr);gap:10px;align-content:center}
.ca-cell{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;padding:6px 4px;
  border:1px solid var(--color-border-light);border-radius:var(--radius);background:var(--color-bg-layout);min-width:0}
.ca-goto{cursor:pointer}
.ca-goto:hover{border-color:var(--color-primary-hover)}
.ca-ico{color:var(--color-primary);font-size:var(--font-size-section);line-height:1}
.ca-label{font-size:var(--font-size-aux);color:var(--color-text-secondary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
.ca-cell b{font-family:var(--font-mono);font-size:var(--font-size-page);color:var(--color-text)}

/* 尺寸自适应档位 */
.sz-xs .cm-val{font-size:var(--font-size-page)}
.sz-xs .dc-head{height:24px;padding:0 7px}
.sz-xs .dc-body{padding:4px 6px}
.sz-xs .cs-orb{height:54px;width:54px}
.sz-xs .cs-core b{font-size:var(--font-size-body)}
.sz-xs .ca-cell b{font-size:var(--font-size-body)}
.sz-xs .cb-name{max-width:96px}
.sz-xs .cb-track{max-width:72px}
.sz-sm .cm-val{font-size:var(--font-size-metric-sm)}
.sz-sm .cs-orb{height:64px;width:64px}
.sz-lg .cm-val{font-size:var(--font-size-metric)}
.sz-lg .ca-cell b{font-size:var(--font-size-metric-sm)}
</style>
