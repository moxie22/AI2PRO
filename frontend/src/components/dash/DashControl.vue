<template>
  <div class="dash-ctrl" ref="rootEl" :class="['t-' + type, 'sz-' + size, { dragging, editing }]"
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

    <div class="dc-body">
      <!-- 指标：数字 + 标签 -->
      <div v-if="type === 'metric'" class="c-metric">
        <div class="cm-val" :class="tone">{{ value }}</div>
        <div v-if="label" class="cm-label">{{ label }}</div>
        <div v-if="target" class="cm-target">{{ target }}</div>
      </div>

      <!-- 折线：近 30 天活跃趋势 -->
      <div v-else-if="type === 'line'" class="c-line">
        <div v-if="points.length" class="c-line-plot" @mousemove="onLineHover" @mouseleave="hoverIdx = -1">
          <svg viewBox="0 0 320 92" preserveAspectRatio="none">
            <defs>
              <linearGradient :id="gid" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stop-color="var(--color-primary)" stop-opacity="0.32" />
                <stop offset="100%" stop-color="var(--color-primary)" stop-opacity="0" />
              </linearGradient>
              <linearGradient :id="gid + 's'" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stop-color="var(--color-primary)" />
                <stop offset="100%" stop-color="#7c5cff" />
              </linearGradient>
            </defs>
            <g class="cl-grid">
              <line v-for="gy in [8, 32, 56, 80]" :key="gy" x1="0" :y1="gy" x2="320" :y2="gy"
                vector-effect="non-scaling-stroke" />
            </g>
            <path :d="area" :fill="'url(#' + gid + ')'" />
            <path :d="smoothLine" fill="none" :stroke="'url(#' + gid + 's)'" stroke-width="2.2"
              stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" class="cl-curve" />
            <line v-if="hoverIdx >= 0" class="cl-guide" :x1="points[hoverIdx].x" y1="4"
              :x2="points[hoverIdx].x" y2="86" vector-effect="non-scaling-stroke" />
          </svg>
          <span v-for="(pt, i) in points" :key="'p' + i"
            :class="['cl-dot', { 'is-last': i === points.length - 1, 'is-hover': i === hoverIdx }]"
            :style="{ left: (Number(pt.x) / 320 * 100) + '%', top: (Number(pt.y) / 92 * 100) + '%' }"></span>
          <div v-if="hoverIdx >= 0" class="cl-tip"
            :style="{ left: 'clamp(64px, ' + (Number(points[hoverIdx].x) / 320 * 100) + '%, calc(100% - 64px))',
                      top: (Number(points[hoverIdx].y) / 92 * 100) + '%' }">
            <b>{{ points[hoverIdx].date }}</b><span>{{ points[hoverIdx].v }} 位访客</span>
          </div>
          <span v-for="(pt, i) in labelPoints" :key="'v' + i" class="c-line-val"
            :style="{ left: (Number(pt.x) / 320 * 100) + '%', top: (Number(pt.y) / 92 * 100) + '%' }">{{ pt.v }}</span>
          <span v-for="(pt, i) in axisPoints" :key="'d' + i" class="c-line-date"
            :style="{ left: (Number(pt.x) / 320 * 100) + '%' }">{{ pt.date }}</span>
        </div>
        <span v-else class="ui-muted">暂无数据</span>
      </div>

      <!-- 多折线：近 30 天更新频率（按用户分线 + 总线） -->
      <div v-else-if="type === 'multiline'" class="c-multi">
        <div class="cml-legend">
          <span v-for="s in multiSeries" :key="s.name" class="cml-item">
            <i :style="{ background: s.color }"></i>{{ s.name }}<b>{{ s.total }}</b>
          </span>
        </div>
        <div v-if="multiSeries.length" class="cml-plot" @mousemove="onMultiHover" @mouseleave="hoverIdx = -1">
          <svg viewBox="0 0 320 84" preserveAspectRatio="none">
            <g class="cl-grid">
              <line v-for="gy in [8, 32, 56, 80]" :key="gy" x1="0" :y1="gy" x2="320" :y2="gy"
                vector-effect="non-scaling-stroke" />
            </g>
            <path v-for="s in multiSeries" :key="s.name" :d="s.path" fill="none" :stroke="s.color"
              stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" />
            <line v-if="hoverIdx >= 0" class="cl-guide" :x1="multiX(hoverIdx)" y1="4"
              :x2="multiX(hoverIdx)" y2="80" vector-effect="non-scaling-stroke" />
          </svg>
          <div v-if="hoverIdx >= 0" class="cl-tip cml-tip"
            :style="{ left: 'clamp(88px, ' + (multiX(hoverIdx) / 320 * 100) + '%, calc(100% - 88px))', top: '6%' }">
            <b>{{ multiDates[hoverIdx] }}</b>
            <span v-for="s in multiSeries" :key="s.name"><i :style="{ background: s.color }"></i>{{ s.name }} {{ s.values[hoverIdx] }}</span>
          </div>
          <span v-for="(pt, i) in multiAxis" :key="'m' + i" class="c-line-date"
            :style="{ left: (multiX(i) / 320 * 100) + '%' }">{{ pt }}</span>
        </div>
        <span v-else class="ui-muted">暂无数据</span>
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
        <span v-if="!items.length" class="ui-muted">暂无数据</span>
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
  series: { type: Array, default: () => [] },
  percent: { type: Number, default: null },
  grade: { type: String, default: '' },
  stroke: { type: String, default: 'var(--color-primary)' },
  display: { type: String, default: '' },
  items: { type: Array, default: () => [] },
  on: { type: Boolean, default: false },
  rows: { type: Array, default: () => [] },
  pos: { type: Object, required: true },         // { x, y, w, h }
  baseH: { type: Number, default: LAYOUT_BASE.h },
  fluid: { type: Boolean, default: false },      // 新版布局：纵向按画布实际高度自适应
  dragging: { type: Boolean, default: false },
  editing: { type: Boolean, default: false },
  goto: { type: String, default: '' },           // 点击穿透目标，空则不穿透
  suppressClick: { type: Function, default: () => false }
})
const emit = defineEmits(['move', 'resize', 'navigate', 'delete'])

const rootEl = ref(null)
const size = ref('md')
const C = 2 * Math.PI * 36
const gid = 'g' + Math.random().toString(36).slice(2, 8)

// 控件四周各留 GAP，相邻控件之间形成 2*GAP 的间距；边缘也不贴画布
// 经典布局纵向按固定基准换算成 px，与看板容器高度解耦；新版布局纵向直接按画布实际高度百分比定位。
const posStyle = computed(() => {
  const p = props.pos
  if (props.fluid) {
    return {
      left: `calc(${p.x}% + ${CTRL_GAP}px)`,
      top: `calc(${p.y}% + ${CTRL_GAP}px)`,
      width: `calc(${p.w}% - ${CTRL_GAP * 2}px)`,
      height: `calc(${p.h}% - ${CTRL_GAP * 2}px)`
    }
  }
  return {
    left: `calc(${p.x}% + ${CTRL_GAP}px)`,
    top: `${p.y / 100 * props.baseH + CTRL_GAP}px`,
    width: `calc(${p.w}% - ${CTRL_GAP * 2}px)`,
    height: `${p.h / 100 * props.baseH - CTRL_GAP * 2}px`
  }
})
const offset = computed(() => props.percent == null ? C : C * (1 - Math.max(0, Math.min(100, props.percent)) / 100))

const hoverIdx = ref(-1)
const axisPoints = computed(() => props.points.filter(p => p.axis))
const labelPoints = computed(() => props.points.filter((p, i) => p.peak || i === props.points.length - 1))

const smoothLine = computed(() => {
  const p = props.points
  if (!p.length) return ''
  if (p.length === 1) return 'M ' + p[0].x + ' ' + p[0].y
  const clamp = v => Math.max(0, Math.min(84, v))
  let d = 'M ' + p[0].x + ' ' + p[0].y
  for (let i = 0; i < p.length - 1; i++) {
    const p0 = p[Math.max(0, i - 1)], p1 = p[i], p2 = p[i + 1], p3 = p[Math.min(p.length - 1, i + 2)]
    const c1x = Number(p1.x) + (Number(p2.x) - Number(p0.x)) / 6
    const c1y = clamp(Number(p1.y) + (Number(p2.y) - Number(p0.y)) / 6)
    const c2x = Number(p2.x) - (Number(p3.x) - Number(p1.x)) / 6
    const c2y = clamp(Number(p2.y) - (Number(p3.y) - Number(p1.y)) / 6)
    d += ` C ${c1x.toFixed(1)} ${c1y.toFixed(1)}, ${c2x.toFixed(1)} ${c2y.toFixed(1)}, ${p2.x} ${p2.y}`
  }
  return d
})
const area = computed(() => {
  const p = props.points
  if (!p.length) return ''
  return smoothLine.value + ' L ' + p[p.length - 1].x + ' 84 L ' + p[0].x + ' 84 Z'
})
const multiDates = computed(() => props.series[0] ? (props.series[0].dates || []) : [])
const multiAxis = computed(() => multiDates.value
  .map((d, i) => ({ d, i }))
  .filter(x => x.i === 0 || x.i === multiDates.value.length - 1 || x.i % 7 === 0)
  .map(x => x.d.slice(5)))
function multiX(i) {
  const n = multiDates.value.length
  return 8 + (320 - 16) * (n <= 1 ? 0.5 : i / (n - 1))
}
const multiSeries = computed(() => {
  const n = multiDates.value.length
  if (!n) return []
  const all = props.series.flatMap(s => s.values || [])
  const mx = Math.max(1, ...all)
  return props.series.map(s => {
    const vals = (s.values || []).map(v => Number(v) || 0)
    const path = vals.map((v, i) => {
      const x = multiX(i).toFixed(1)
      const y = (8 + (84 - 16) * (1 - Math.min(v, mx) / mx)).toFixed(1)
      return (i ? 'L ' : 'M ') + x + ' ' + y
    }).join(' ')
    return { name: s.name, color: s.color, values: vals, total: vals.reduce((a, b) => a + b, 0), path }
  })
})
function onMultiHover(e) {
  const rect = e.currentTarget.getBoundingClientRect()
  const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
  const x = 8 + (320 - 16) * ratio
  let best = 0, dist = Infinity
  for (let i = 0; i < multiDates.value.length; i++) {
    const d = Math.abs(multiX(i) - x)
    if (d < dist) { dist = d; best = i }
  }
  hoverIdx.value = best
}

function onLineHover(e) {
  const rect = e.currentTarget.getBoundingClientRect()
  const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
  const x = 8 + (320 - 16) * ratio
  let best = 0, dist = Infinity
  props.points.forEach((p, i) => {
    const d = Math.abs(Number(p.x) - x)
    if (d < dist) { dist = d; best = i }
  })
  hoverIdx.value = best
}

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
  const el = rootEl.value
  if (!el) return
  // 按控件自身外框分档：外框由 posStyle 百分比决定，不受各档位 CSS（标题栏高度、内边距）影响，
  // 避免「观察内容区高度 → 切档位 → 内容区高度变化 → 再切档位」的逐帧自激振荡。
  const w = el.clientWidth
  const h = el.clientHeight
  if (h < 62) size.value = 'xxs'
  else if (h < 98 || w < 100) size.value = 'xs'
  else if (h < 124 || w < 130) size.value = 'sm'
  else if (h > 186 && w > 280) size.value = 'lg'
  else size.value = 'md'
}
onMounted(() => {
  ro = new ResizeObserver(measure)
  if (rootEl.value) ro.observe(rootEl.value)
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
.dc-body{flex:1;min-height:0;min-width:0;padding:8px 10px;display:flex;align-items:center;justify-content:center;overflow:hidden}
.dc-resize{position:absolute;right:0;bottom:0;width:16px;height:16px;display:flex;align-items:flex-end;justify-content:flex-end;
  padding:2px;color:var(--color-text-tertiary);cursor:nwse-resize;user-select:none;opacity:.55}
.dc-resize:hover{color:var(--color-primary);opacity:1}
.dc-resize svg{width:10px;height:10px}

/* 指标 */
.c-metric{display:flex;flex-direction:column;align-items:center;justify-content:center;width:100%;height:100%;gap:2px;text-align:center}
.cm-val{font-family:var(--font-mono);font-size:var(--font-size-metric);font-weight:700;line-height:1;color:var(--color-text)}
.cm-val.warn,.cm-val.hot{color:var(--color-warning)}
.cm-val.ok,.cm-val.green{color:var(--color-success)}
.cm-val.err{color:var(--color-danger)}
.cm-label{font-size:var(--font-size-aux);color:var(--color-text-secondary)}
.cm-target{font-size:var(--font-size-aux);color:var(--color-text-tertiary)}

/* 折线：近 30 天活跃趋势 */
.c-line{width:100%;height:100%;display:flex;align-items:stretch;justify-content:center}
.c-line-plot{position:relative;width:100%;height:100%}
.c-line svg{width:100%;height:100%;overflow:hidden}
.cl-grid line{stroke:var(--color-border-light);stroke-width:1;stroke-dasharray:3 5;opacity:.65}
.cl-curve{filter:drop-shadow(0 0 5px rgba(45,212,191,.3));animation:cl-in .55s ease-out}
@keyframes cl-in{from{opacity:.15}to{opacity:1}}
.cl-guide{stroke:var(--color-primary);stroke-width:1;stroke-dasharray:3 3;opacity:.55}
.cl-dot{position:absolute;width:5px;height:5px;border-radius:50%;background:var(--color-bg);border:1.5px solid var(--color-primary);transform:translate(-50%,-50%);pointer-events:none}
.cl-dot.is-last{width:8px;height:8px;background:var(--color-primary);box-shadow:0 0 0 3px rgba(45,212,191,.18),0 0 12px rgba(45,212,191,.7)}
.cl-dot.is-hover{width:9px;height:9px;background:var(--color-primary);box-shadow:0 0 0 3px rgba(45,212,191,.24);z-index:3}
.cl-tip{position:absolute;transform:translate(-50%,calc(-100% - 12px));padding:5px 9px;border-radius:6px;background:rgba(6,20,28,.96);border:1px solid rgba(45,212,191,.38);box-shadow:0 8px 24px rgba(0,0,0,.45);font-size:10px;line-height:1.5;white-space:nowrap;pointer-events:none;z-index:5;display:flex;gap:8px;align-items:center}
.cl-tip b{color:#7df9ff;font-weight:600;font-family:var(--font-mono)}
.cl-tip span{color:var(--color-text-secondary)}
.c-line-val,.c-line-date{position:absolute;transform:translateX(-50%);font-size:10px;line-height:1;white-space:nowrap;pointer-events:none;font-family:var(--font-mono)}
.c-line-val{transform:translate(-50%,calc(-100% - 8px));color:#7df9ff;font-weight:600}
.c-line-date{bottom:0;color:var(--color-text-tertiary)}

/* 多折线 */
.c-multi{width:100%;height:100%;display:flex;flex-direction:column;gap:4px;min-height:0}
.cml-legend{display:flex;align-items:center;gap:12px;flex-wrap:wrap;font-size:10px;color:var(--color-text-secondary)}
.cml-item{display:inline-flex;align-items:center;gap:4px;white-space:nowrap}
.cml-item i,.cml-tip i{display:inline-block;width:7px;height:7px;border-radius:50%;flex:none}
.cml-item b{font-family:var(--font-mono);color:var(--color-text)}
.cml-plot{position:relative;flex:1;min-height:0;width:100%}
.cml-plot svg{width:100%;height:100%;overflow:hidden}
.cml-tip{flex-direction:column;align-items:flex-start;gap:2px;top:0!important;transform:translateX(-50%)}
.cml-tip span{display:inline-flex;align-items:center;gap:4px}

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

/* 尺寸自适应档位：小尺寸下收起辅助信息，保证内容不溢出、不遮罩 */
.sz-xs .cm-val{font-size:14px;line-height:1}
.sz-xs .cm-label,.sz-xs .cm-target{display:none}
.sz-xs .dc-head{height:22px;padding:0 6px}
.sz-xs .dc-body{padding:2px 5px}
.sz-xs .c-status,.sz-sm .c-status{gap:8px}
.sz-xs .cs-orb{height:32px;width:32px}
.sz-xs .cs-core b{font-size:11px}
.sz-xs .cs-core span{display:none}
.sz-xs .cs-meta{gap:0}
.sz-xs .cs-row{font-size:9px;line-height:1.15}
.sz-xs .csr-label{width:44px;flex:0 0 44px}
.sz-xs .ca-cell,.sz-sm .ca-cell{padding:2px 2px;gap:0}
.sz-xs .ca-ico{display:none}
.sz-xs .ca-label{font-size:9px;line-height:1.15}
.sz-xs .ca-cell b{font-size:11px;line-height:1.15}
.sz-xs .cb-name{max-width:96px}
.sz-xs .cb-track{max-width:72px}
.sz-xs .c-line-date,.sz-sm .c-line-date,.sz-xs .c-line-val,.sz-sm .c-line-val{display:none}
.sz-xs .cml-legend,.sz-sm .cml-legend{gap:8px;font-size:9px}
.sz-xs .cr-track,.sz-xs .cr-seg{stroke-width:7}
.sz-xs .cr-center{font-size:var(--font-size-body)}
.sz-xs .c-bar{gap:3px}
.sz-xs .cb-row{font-size:10px}
.sz-xs .cb-track{height:4px}
.sz-sm .cm-val{font-size:var(--font-size-metric-sm)}
.sz-sm .cs-orb{height:56px;width:56px}
.sz-sm .dc-body{padding:6px 8px}
.sz-lg .cm-val{font-size:var(--font-size-metric)}
.sz-lg .ca-cell b{font-size:var(--font-size-metric-sm)}
/* 极小高度：指标卡改标题左、数值右的单行表达 */
.sz-xxs.t-metric{flex-direction:row;align-items:center}
.sz-xxs.t-metric .dc-head{height:100%;flex:1 1 auto;min-width:0;border-bottom:0}
.sz-xxs.t-metric .dc-title{font-size:10px;color:var(--color-text-secondary)}
.sz-xxs.t-metric .dc-body{flex:0 0 auto;padding:0 8px;justify-content:flex-end}
.sz-xxs.t-metric .cm-val{font-size:14px}
.sz-xxs .dc-head{height:20px;padding:0 6px}
.sz-xxs .dc-body{padding:1px 4px}
.sz-xxs .cs-orb{height:26px;width:26px}
.sz-xxs .cs-core b{font-size:10px}
.sz-xxs .cs-row{font-size:9px;line-height:1.1}
.sz-xxs .ca-cell{padding:0 2px;gap:0}
.sz-xxs .ca-label{font-size:9px;line-height:1.1}
.sz-xxs .ca-cell b{font-size:10px;line-height:1.1}
.sz-xxs .cr-center{font-size:11px}
</style>
