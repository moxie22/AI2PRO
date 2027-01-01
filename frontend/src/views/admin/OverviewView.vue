<template>
  <section id="view-overview" class="view active dash-screen">
    <ActionBar showClock :actions="barActions" @action="onBarAction">
      <template v-if="editing"><span class="ab-editing">编辑中</span></template>
    </ActionBar>

    <div :class="layoutMode === 'new' ? 'board board-new' : 'board'">
      <div class="new-col new-left">
        <!-- 系统运行看板 -->
        <div class="ui-card board-card board-sysrun" :style="boardStyle('users')" :class="{ 'board-editing': editing && layoutMode === 'classic' }">
          <h4 class="board-title" :class="{ 'bt-movable': editing && layoutMode === 'classic' }" @pointerdown="onBoardPointer($event,'users','move')">
            系统运行
            <span v-if="editing && layoutMode === 'classic'" class="board-grip">⠿</span>
          </h4>
          <div class="board-canvas" :ref="el => setBoard('users', el)">
            <template v-if="editing && layoutMode === 'classic'"><span v-for="(x,i) in boards.users.snap.v" :key="'v'+i" class="snap-line snap-v" :style="{ left: x + 'px' }"></span><span v-for="(y,i) in boards.users.snap.h" :key="'h'+i" class="snap-line snap-h" :style="{ top: y + 'px' }"></span></template>
            <template v-for="c in activeControls('users')" :key="c.id">
              <DashControl v-if="!boards.users.removed.includes(c.id)" v-bind="c.props" :pos="pos.users[c.id]"
                :base-h="baseH('users')"
                :dragging="dragging === 'users:' + c.id"
                :editing="editing && layoutMode === 'classic'"
                :suppress-click="shouldSuppressClick"
                @move="e => onPointerDown(e, 'users', c.id, 'move', c.min)"
                @resize="e => onPointerDown(e, 'users', c.id, 'resize', c.min)"
                @delete="boards.users.remove(c.id)"
                @navigate="goto" />
            </template>
          </div>
          <div v-if="editing && layoutMode === 'classic'" class="board-resize" @pointerdown="onBoardPointer($event,'users','resize')" title="拖动调整看板尺寸"><svg viewBox="0 0 12 12"><path d="M11 1 L11 4 L4 11 L1 11 L1 8 Z" fill="currentColor"/></svg></div>
        </div>
      </div>

      <div class="new-col new-right">
        <!-- 客服中心看板 -->
        <div class="ui-card board-card" :style="boardStyle('service')" :class="{ 'board-editing': editing && layoutMode === 'classic' }">
          <h4 class="board-title" :class="{ 'bt-movable': editing && layoutMode === 'classic' }" @pointerdown="onBoardPointer($event,'service','move')">
            客服中心
            <span v-if="editing && layoutMode === 'classic'" class="board-grip">⠿</span>
          </h4>
          <div class="board-canvas" :ref="el => setBoard('service', el)">
            <template v-if="editing && layoutMode === 'classic'"><span v-for="(x,i) in boards.service.snap.v" :key="'v'+i" class="snap-line snap-v" :style="{ left: x + 'px' }"></span><span v-for="(y,i) in boards.service.snap.h" :key="'h'+i" class="snap-line snap-h" :style="{ top: y + 'px' }"></span></template>
            <template v-for="c in activeControls('service')" :key="c.id">
              <DashControl v-if="!boards.service.removed.includes(c.id)" v-bind="c.props" :pos="pos.service[c.id]"
                :base-h="baseH('service')"
                :dragging="dragging === 'service:' + c.id"
                :editing="editing && layoutMode === 'classic'"
                :suppress-click="shouldSuppressClick"
                @move="e => onPointerDown(e, 'service', c.id, 'move', c.min)"
                @resize="e => onPointerDown(e, 'service', c.id, 'resize', c.min)"
                @delete="boards.service.remove(c.id)"
                @navigate="goto" />
            </template>
          </div>
          <div v-if="editing && layoutMode === 'classic'" class="board-resize" @pointerdown="onBoardPointer($event,'service','resize')" title="拖动调整看板尺寸"><svg viewBox="0 0 12 12"><path d="M11 1 L11 4 L4 11 L1 11 L1 8 Z" fill="currentColor"/></svg></div>
        </div>

        <!-- 商品中心看板 -->
        <div class="ui-card board-card" :style="boardStyle('products')" :class="{ 'board-editing': editing && layoutMode === 'classic' }">
          <h4 class="board-title" :class="{ 'bt-movable': editing && layoutMode === 'classic' }" @pointerdown="onBoardPointer($event,'products','move')">
            商品中心
            <span v-if="editing && layoutMode === 'classic'" class="board-grip">⠿</span>
          </h4>
          <div class="board-canvas" :ref="el => setBoard('products', el)">
            <template v-if="editing && layoutMode === 'classic'"><span v-for="(x,i) in boards.products.snap.v" :key="'v'+i" class="snap-line snap-v" :style="{ left: x + 'px' }"></span><span v-for="(y,i) in boards.products.snap.h" :key="'h'+i" class="snap-line snap-h" :style="{ top: y + 'px' }"></span></template>
            <template v-for="c in activeControls('products')" :key="c.id">
              <DashControl v-if="!boards.products.removed.includes(c.id)" v-bind="c.props" :pos="pos.products[c.id]"
                :base-h="baseH('products')"
                :dragging="dragging === 'products:' + c.id"
                :editing="editing && layoutMode === 'classic'"
                :suppress-click="shouldSuppressClick"
                @move="e => onPointerDown(e, 'products', c.id, 'move', c.min)"
                @resize="e => onPointerDown(e, 'products', c.id, 'resize', c.min)"
                @delete="boards.products.remove(c.id)"
                @navigate="goto" />
            </template>
          </div>
          <div v-if="editing && layoutMode === 'classic'" class="board-resize" @pointerdown="onBoardPointer($event,'products','resize')" title="拖动调整看板尺寸"><svg viewBox="0 0 12 12"><path d="M11 1 L11 4 L4 11 L1 11 L1 8 Z" fill="currentColor"/></svg></div>
        </div>

        <!-- 编排中心看板 -->
        <div class="ui-card board-card" :style="boardStyle('orch')" :class="{ 'board-editing': editing && layoutMode === 'classic' }">
          <h4 class="board-title" :class="{ 'bt-movable': editing && layoutMode === 'classic' }" @pointerdown="onBoardPointer($event,'orch','move')">
            编排中心
            <span v-if="editing && layoutMode === 'classic'" class="board-grip">⠿</span>
          </h4>
          <div class="board-canvas" :ref="el => setBoard('orch', el)">
            <template v-if="editing && layoutMode === 'classic'"><span v-for="(x,i) in boards.orch.snap.v" :key="'v'+i" class="snap-line snap-v" :style="{ left: x + 'px' }"></span><span v-for="(y,i) in boards.orch.snap.h" :key="'h'+i" class="snap-line snap-h" :style="{ top: y + 'px' }"></span></template>
            <template v-for="c in activeControls('orch')" :key="c.id">
              <DashControl v-if="!boards.orch.removed.includes(c.id)" v-bind="c.props" :pos="pos.orch[c.id]"
                :base-h="baseH('orch')"
                :dragging="dragging === 'orch:' + c.id"
                :editing="editing && layoutMode === 'classic'"
                :suppress-click="shouldSuppressClick"
                @move="e => onPointerDown(e, 'orch', c.id, 'move', c.min)"
                @resize="e => onPointerDown(e, 'orch', c.id, 'resize', c.min)"
                @delete="boards.orch.remove(c.id)"
                @navigate="goto" />
            </template>
          </div>
          <div v-if="editing && layoutMode === 'classic'" class="board-resize" @pointerdown="onBoardPointer($event,'orch','resize')" title="拖动调整看板尺寸"><svg viewBox="0 0 12 12"><path d="M11 1 L11 4 L4 11 L1 11 L1 8 Z" fill="currentColor"/></svg></div>
        </div>
      </div>
    </div>
    <ChangelogDrawer v-model="showChangelog" />
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import DashControl from '../../components/dash/DashControl.vue'
import ActionBar from '../../components/dash/ActionBar.vue'
import ChangelogDrawer from '../../components/dash/ChangelogDrawer.vue'
import { useDragResize, LAYOUT_BASE } from '../../composables/useDragResize'
import { store, can, fmtUptime, showToast } from '../../store'

const s = computed(() => store.status || {})
const d = computed(() => s.value.dashboard || {})
const u = computed(() => d.value.users || {})
const sv = computed(() => d.value.service || {})
const p = computed(() => d.value.products || {})
const o = computed(() => d.value.orchestration || {})

function dv(v) { return (v === null || v === undefined || v === '') ? '—' : v }
function dpct(v) { return (v === null || v === undefined) ? '—' : (v + '%') }
function pctOfMax(count, list) { return (count || 0) / Math.max(1, ...(list || []).map(x => x.count || 0)) * 100 }

/* ---------- 经典布局（百分比坐标，可拖拽缩放） ---------- */
const defaults = {
  users: {
    u1: { x: 0,  y: 0,  w: 25, h: 24 },
    u2: { x: 25, y: 0,  w: 25, h: 24 },
    u3: { x: 50, y: 0,  w: 25, h: 24 },
    u4: { x: 75, y: 0,  w: 25, h: 24 },
    u5: { x: 0,  y: 26, w: 100, h: 74 },
    u6: { x: 0,  y: 26, w: 100, h: 74 }
  },
  service: {
    v1: { x: 0,  y: 0,  w: 33.3, h: 24 },
    v2: { x: 33.3, y: 0, w: 33.3, h: 24 },
    v3: { x: 66.6, y: 0, w: 33.4, h: 24 },
    v4: { x: 0,  y: 26, w: 50, h: 40 },
    v5: { x: 50, y: 26, w: 50, h: 40 },
    v6: { x: 0,  y: 68, w: 100, h: 32 }
  },
  products: {
    g1: { x: 0,  y: 0,  w: 25, h: 26 },
    g2: { x: 25, y: 0,  w: 25, h: 26 },
    g3: { x: 50, y: 0,  w: 25, h: 26 },
    g4: { x: 75, y: 0,  w: 25, h: 26 },
    g5: { x: 0,  y: 28, w: 50, h: 52 },
    g6: { x: 50, y: 28, w: 50, h: 52 }
  },
  orch: {
    o1: { x: 0, y: 0, w: 50.6403955727444, h: 39.88095238095239 },
    o2: { x: 0, y: 39.88095238095239, w: 100, h: 42.85714285714285 },
    o3: { x: 50.64039557274442, y: 0, w: 49.35960442725558, h: 39.88095238095238 },
    o4: { x: 0, y: 84, w: 50, h: 16 },
    o5: { x: 50, y: 84, w: 50, h: 16 }
  }
}
/* ---------- 新版布局（左右分屏，按控件集合预排坐标） ---------- */
const defaultsNew = {
  users: {
    u1: { x: 0,  y: 0,  w: 25, h: 16 },
    u2: { x: 25, y: 0,  w: 25, h: 16 },
    u3: { x: 50, y: 0,  w: 25, h: 16 },
    u4: { x: 75, y: 0,  w: 25, h: 16 },
    u5: { x: 0,  y: 18, w: 100, h: 34 },
    u6: { x: 0,  y: 54, w: 100, h: 46 }
  },
  service: {
    v1: { x: 0,    y: 0,  w: 33.3, h: 44 },
    v2: { x: 33.3, y: 0,  w: 33.3, h: 44 },
    v3: { x: 66.6, y: 0,  w: 33.4, h: 44 },
    v4: { x: 0,    y: 46, w: 50,   h: 54 },
    v5: { x: 50,   y: 46, w: 50,   h: 54 }
  },
  products: {
    g1: { x: 0,  y: 0,  w: 50, h: 46 },
    g2: { x: 50, y: 0,  w: 50, h: 46 },
    g3: { x: 0,  y: 48, w: 50, h: 52 },
    g4: { x: 50, y: 48, w: 50, h: 52 }
  },
  orch: {
    o1: { x: 0,  y: 0,  w: 40, h: 48 },
    o2: { x: 40, y: 0,  w: 30, h: 48 },
    o3: { x: 70, y: 0,  w: 30, h: 48 },
    o4: { x: 0,  y: 50, w: 50, h: 50 },
    o5: { x: 50, y: 50, w: 50, h: 50 }
  }
}
const BASE_NEW = { users: 640, service: 220, products: 220, orch: 220 }
const minSize = { w: 12, h: 12 }
const MODE_STORE = 'dash:layout:mode'

const boards = {
  users: useDragResize('users'),
  service: useDragResize('service'),
  products: useDragResize('products'),
  orch: useDragResize('orch')
}
const pos = reactive({ users: boards.users.layout, service: boards.service.layout, products: boards.products.layout, orch: boards.orch.layout })
const layoutMode = ref('classic')
function applyDefaults(map) { Object.keys(boards).forEach(k => boards[k].loadLayout(map[k])) }
applyDefaults(defaults)

const dragging = computed(() => {
  for (const k of Object.keys(boards)) {
    if (boards[k].dragging.value) return k + ':' + boards[k].dragging.value
  }
  return null
})
const suppressFns = Object.fromEntries(Object.keys(boards).map(k => [k, boards[k].shouldSuppressClick]))
function shouldSuppressClick() { return Object.values(suppressFns).some(fn => fn()) }

const editing = ref(false)
function setBoard(key, el) { if (el) boards[key].setBoard(el) }
function onPointerDown(e, key, id, mode, min) {
  if (!editing.value || layoutMode.value !== 'classic') return
  boards[key].onPointerDown(e, id, mode, min || minSize)
}
function baseH(key) { return layoutMode.value === 'new' ? BASE_NEW[key] : LAYOUT_BASE.h }
function setLayoutMode(mode) {
  layoutMode.value = mode
  try { localStorage.setItem(MODE_STORE, mode) } catch (e) {}
  applyDefaults(mode === 'new' ? defaultsNew : defaults)
  Object.assign(boardSizes, JSON.parse(JSON.stringify(BOARD_DEFAULT)))
  saveBoardSizes()
  Object.keys(boards).forEach(k => {
    const removed = boards[k].removed.slice()
    removed.forEach(id => boards[k].remove(id))
  })
}
function resetAll() {
  Object.keys(boards).forEach(k => boards[k].resetLayout((layoutMode.value === 'new' ? defaultsNew : defaults)[k]))
  Object.assign(boardSizes, JSON.parse(JSON.stringify(BOARD_DEFAULT)))
  saveBoardSizes()
}

/* ---------- 看板自身尺寸（经典布局：宽度% + 高度px） ---------- */
const BOARD_DEFAULT = {
  users: { w: 50, h: 400 }, service: { w: 50, h: 400 },
  products: { w: 49.99951046084649, h: 351 }, orch: { w: 50.00048953915351, h: 350 }
}
const BOARD_STORE = 'dash:board-size'
const boardSizes = reactive(JSON.parse(JSON.stringify(BOARD_DEFAULT)))
function loadBoardSizes() {
  try {
    const saved = JSON.parse(localStorage.getItem(BOARD_STORE) || '{}')
    Object.keys(BOARD_DEFAULT).forEach(k => {
      const v = saved[k]
      if (v && typeof v.w === 'number' && typeof v.h === 'number') boardSizes[k] = { w: v.w, h: v.h }
    })
  } catch (e) {}
}
function saveBoardSizes() { try { localStorage.setItem(BOARD_STORE, JSON.stringify(boardSizes)) } catch (e) {} }
const BOARD_CHROME = 72
function minBoardHeight(key) {
  const visible = Object.keys(pos[key])
    .filter(id => !boards[key].removed.includes(id) && activeIds(key).includes(id))
    .map(id => pos[key][id])
  const maxBottom = Math.max(0, ...visible.map(c => c.y + c.h))
  return Math.max(160, Math.ceil(baseH(key) * maxBottom / 100) + BOARD_CHROME)
}
function boardStyle(key) {
  if (layoutMode.value === 'new') return { width: '100%', height: '100%', minWidth: 0 }
  return { width: `calc(${boardSizes[key].w}% - 8px)`,
    height: Math.max(boardSizes[key].h, minBoardHeight(key)) + 'px', minWidth: 0 }
}
function onBoardPointer(e, key, mode) {
  if (!editing.value || layoutMode.value !== 'classic' || e.button !== 0) return
  const card = e.currentTarget.closest('.board-card')
  if (!card) return
  e.preventDefault()
  const startX = e.clientX, startY = e.clientY
  const origin = { w: boardSizes[key].w, h: boardSizes[key].h }
  const grid = card.parentElement
  const gridW = grid ? grid.clientWidth : card.clientWidth
  const move = ev => {
    const dxPct = (ev.clientX - startX) / gridW * 100
    if (mode === 'move' || mode === 'resize') {
      boardSizes[key].w = clamp(origin.w + dxPct, 25, 100)
    }
    if (mode === 'resize') {
      boardSizes[key].h = clamp(origin.h + (ev.clientY - startY), minBoardHeight(key), 900)
    }
  }
  const up = () => {
    window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up)
    saveBoardSizes()
  }
  window.addEventListener('pointermove', move); window.addEventListener('pointerup', up)
}
function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)) }

/* ---------- 标准按钮栏 ---------- */
const showChangelog = ref(false)
const barActions = computed(() => {
  const acts = [
    ...(can('btn:overview:changelog') ? [{ key: 'changelog', label: '更新日志', kind: 'other', icon: '☰' }] : [])
  ]
  if (!editing.value) {
    acts.push({ key: 'edit', label: '编辑布局', kind: 'secondary', icon: '⠿' })
  } else {
    acts.push({ key: 'classic', label: '经典布局', kind: layoutMode.value === 'classic' ? 'primary' : 'other', icon: '▦' })
    acts.push({ key: 'new', label: '新版布局', kind: layoutMode.value === 'new' ? 'primary' : 'other', icon: '▥' })
    acts.push({ key: 'save', label: '保存布局', kind: 'secondary', icon: '✓' })
    acts.push({ key: 'reset', label: '恢复默认布局', kind: 'danger-plain', icon: '↺' })
  }
  return acts
})
async function onBarAction(key) {
  if (key === 'save') { saveBoardSizes(); editing.value = false; showToast('布局已保存', 'ok') }
  else if (key === 'edit') editing.value = true
  else if (key === 'reset') { resetAll(); showToast('已恢复默认布局', 'ok') }
  else if (key === 'classic' || key === 'new') setLayoutMode(key)
  else if (key === 'changelog') showChangelog.value = true
}

/* ---------- 数据 → 控件 ---------- */
const trendPts = computed(() => {
  const pts = u.value.trend_30d || u.value.trend_7d || []
  if (!pts.length) return []
  const W = 320, H = 84, PAD = 8
  const vals = pts.map(x => Number(x.count) || 0)
  const mx = Math.max(1, ...vals)
  const n = pts.length
  return vals.map((v, i) => ({
    x: (PAD + (W - 2 * PAD) * (n === 1 ? 0.5 : i / (n - 1))).toFixed(1),
    y: (PAD + (H - 2 * PAD) * (1 - v / mx)).toFixed(1),
    v, date: pts[i].date,
    axis: i === 0 || i === n - 1 || (n > 8 && i % 6 === 0),
    peak: v > 0 && v === mx
  }))
})
const trendSummary = computed(() => {
  const vals = (u.value.trend_30d || []).map(x => Number(x.count) || 0)
  if (!vals.length) return ''
  const avg = (vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(1)
  return `近 30 天 · 峰值 ${Math.max(...vals)} · 日均 ${avg}`
})
const updateSeries = computed(() => {
  const rows = u.value.update_trend_30d || []
  if (!rows.length) return []
  const dates = rows.map(x => x.date)
  return [
    { name: 'moxie22', color: '#22d3ee', dates, values: rows.map(x => Number(x.moxie22) || 0) },
    { name: 'zkk-bot', color: '#f59e0b', dates, values: rows.map(x => Number(x['zkk-bot']) || 0) },
    { name: '总线', color: '#a78bfa', dates, values: rows.map(x => Number(x.total) || 0) }
  ]
})
const toolItems = computed(() => {
  const tc = sv.value.tool_calls || {}
  const entries = Object.entries(tc.by_tool || {}).map(([k, v]) => ({ k, v }))
  return entries.map(x => ({ name: x.k, value: x.v, pct: pctOfMax(x.v, entries.map(e => ({ count: e.v }))) }))
})

const allControls = {
  users: computed(() => [
    { id: 'u1', min: minSize, props: { type: 'metric', title: '今日访客', value: dv(u.value.today_visitors) } },
    { id: 'u2', min: minSize, props: { type: 'metric', title: '累计访客', value: dv(u.value.total_visitors) } },
    { id: 'u3', min: minSize, props: { type: 'metric', title: '今日会话', value: dv(u.value.today_sessions) } },
    { id: 'u4', min: minSize, props: { type: 'metric', title: '进行中', value: dv(u.value.active_sessions), tone: 'warn' } },
    { id: 'u5', min: minSize, props: { type: 'line', title: '活跃趋势', sub: trendSummary.value, points: trendPts.value } },
    { id: 'u6', min: minSize, props: { type: 'multiline', title: '近30天更新频率', series: updateSeries.value } }
  ]),
  service: computed(() => [
    { id: 'v1', min: minSize, props: { type: 'metric', title: '今日对话', value: dv(sv.value.today_rounds) } },
    { id: 'v2', min: minSize, props: { type: 'metric', title: '累计对话', value: dv(sv.value.total_rounds) } },
    { id: 'v3', min: minSize, props: { type: 'metric', title: '未命中占比', value: dpct(sv.value.miss_rate), tone: 'warn' } },
    { id: 'v4', min: minSize, props: { type: 'ring', title: '知识命中率', sub: '目标 ≥ 90%', percent: sv.value.hit_rate, display: dpct(sv.value.hit_rate), grade: hitGrade.value,
        stroke: hitGrade.value === 'ok' ? 'var(--color-success)' : hitGrade.value === 'err' ? 'var(--color-danger)' : 'var(--color-primary)' } },
    { id: 'v5', min: minSize, props: { type: 'ring', title: '应答耗时', sub: '目标 ≤ 1 分钟', percent: msPct.value, display: msText.value, grade: msGrade.value,
        stroke: msGrade.value === 'ok' ? 'var(--color-success)' : msGrade.value === 'err' ? 'var(--color-danger)' : 'var(--color-primary)' } },
    { id: 'v6', min: minSize, props: { type: 'bar', title: '工具调用', items: toolItems.value } }
  ]),
  products: computed(() => [
    { id: 'g1', min: minSize, props: { type: 'metric', title: '商品总数', value: dv(p.value.total), goto: 'products' } },
    { id: 'g2', min: minSize, props: { type: 'metric', title: '品牌数', value: dv(p.value.brands), goto: 'products' } },
    { id: 'g3', min: minSize, props: { type: 'metric', title: '类目数', value: dv(p.value.categories), goto: 'products' } },
    { id: 'g4', min: minSize, props: { type: 'metric', title: '本体条目', value: dv(p.value.ontology_count), goto: 'category-standards' } },
    { id: 'g5', min: minSize, props: { type: 'ring', title: '图片覆盖率', percent: p.value.image_rate, display: dpct(p.value.image_rate), stroke: 'var(--color-primary)', goto: 'products' } },
    { id: 'g6', min: minSize, props: { type: 'ring', title: '向量覆盖率', percent: p.value.vector_rate, display: dpct(p.value.vector_rate), grade: 'ok', stroke: 'var(--color-success)', goto: 'products' } }
  ]),
  orch: computed(() => [
    { id: 'o1', min: minSize, props: { type: 'status', title: '服务状态', on: on.value, rows: [
        { label: '工具配置', value: toolsText.value, goto: 'tools' },
        { label: '配置就绪', value: configText.value, goto: 'service' },
        { label: '模型就绪', value: on.value ? '就绪' : '未就绪', tone: on.value ? 'ok' : 'err' }
      ] } },
    { id: 'o2', min: minSize, props: { type: 'assets', title: '知识资产', items: [
        { ico: '▤', name: '知识条目', value: dv(o.value.kb_count), goto: 'kb' },
        { ico: '▧', name: '文档总数', value: dv(o.value.doc_count), goto: 'kb' },
        { ico: '✓', name: '已解析', value: dv(o.value.doc_parsed), goto: 'kb' }
      ] } },
    { id: 'o3', min: minSize, props: { type: 'metric', title: '运行时长', value: uptimeText.value } },
    { id: 'o4', min: minSize, props: { type: 'metric', title: '技能调用', value: dv(o.value.skill_calls), goto: 'skills' } },
    { id: 'o5', min: minSize, props: { type: 'metric', title: '工具调用', value: dv(o.value.tool_calls), goto: 'tools' } }
  ])
}
const VISIBLE_IDS = {
  classic: {
    users: ['u1', 'u2', 'u3', 'u4', 'u5'],
    service: ['v1', 'v2', 'v3', 'v4', 'v5', 'v6'],
    products: ['g1', 'g2', 'g3', 'g4', 'g5', 'g6'],
    orch: ['o1', 'o2', 'o3']
  },
  new: {
    users: ['u1', 'u2', 'u3', 'u4', 'u5', 'u6'],
    service: ['v1', 'v2', 'v3', 'v4', 'v5'],
    products: ['g1', 'g2', 'g3', 'g4'],
    orch: ['o1', 'o2', 'o3', 'o4', 'o5']
  }
}
function activeIds(key) { return VISIBLE_IDS[layoutMode.value][key] }
function activeControls(key) {
  const ids = activeIds(key)
  return allControls[key].value.filter(c => ids.includes(c.id))
}
const hitGrade = computed(() => sv.value.hit_rate == null ? '' : (sv.value.hit_rate >= 90 ? 'ok' : 'err'))
const msGrade = computed(() => sv.value.avg_ms == null ? '' : (sv.value.avg_ms <= 60000 ? 'ok' : 'err'))
const msText = computed(() => {
  const ms = sv.value.avg_ms
  return ms == null ? '—' : (ms >= 60000 ? (ms / 60000).toFixed(1) + ' 分钟' : (ms / 1000).toFixed(1) + ' 秒')
})
const msPct = computed(() => sv.value.avg_ms == null ? 0 : Math.max(0, Math.min(100, sv.value.avg_ms / 60000 * 100)))
const on = computed(() => !!(s.value.ok && s.value.key_ready))
const toolsText = computed(() => (o.value.tools_enabled == null || o.value.tools_total == null) ? '—' : (o.value.tools_enabled + '/' + o.value.tools_total))
const configText = computed(() => (o.value.config_done == null || o.value.config_total == null) ? '—' : (o.value.config_done + '/' + o.value.config_total))
const uptimeText = computed(() => s.value.ok ? fmtUptime(s.value.uptime || 0) : '—')

function goto(view) { window.dispatchEvent(new CustomEvent('cs-goto', { detail: view })) }
function migrateOldLayout() {
  try {
    const key = 'dash:layout:users'
    const raw = localStorage.getItem(key)
    if (!raw) return
    const saved = JSON.parse(raw)
    if (!saved || !('u6' in saved)) return
    delete saved.u6
    localStorage.setItem(key, JSON.stringify(saved))
  } catch (e) {}
}
onMounted(() => {
  migrateOldLayout()
  loadBoardSizes()
  try {
    const saved = localStorage.getItem(MODE_STORE)
    if (saved === 'new') setLayoutMode('new')
    else if (!saved) {
      fetch('/api/site-config', { cache: 'no-store' })
        .then(r => r.json())
        .then(cfg => { if (cfg && cfg.default_layout === 'new') setLayoutMode('new') })
        .catch(() => {})
    }
  } catch (e) {}
})
</script>

<style scoped>
.dash-screen{flex:1;min-height:0;padding:var(--page-pad-top) var(--page-pad-x) var(--page-pad-bottom);overflow-y:auto;background:var(--color-bg-layout);color:var(--color-text)}
.board-toolbar{flex:0 0 auto;display:flex;align-items:center;justify-content:flex-end;gap:8px;margin-bottom:10px;min-height:26px}
.board-toolbar > *{opacity:0;pointer-events:none;transition:opacity .18s ease}
.board-toolbar:hover > *,.board-toolbar.is-editing > *{opacity:1;pointer-events:auto}
.bt-editing{font-size:var(--font-size-aux);color:var(--color-primary)}

.board{display:flex;flex-wrap:wrap;gap:16px;align-items:stretch}
.board .new-col{display:contents}
.board-card{display:flex;flex-direction:column;min-width:0;position:relative;transition:border-color .15s}
.board-card.board-editing{border-style:dashed;border-color:var(--color-primary)}
.board-title{flex:0 0 auto;display:flex;align-items:center;gap:8px;margin:0 0 10px;padding-bottom:10px;
  border-bottom:1px solid var(--color-border-light);font-size:var(--font-size-body);font-weight:600;color:var(--color-text);line-height:1.4}
.board-title.bt-movable{cursor:grab}
.board-title.bt-movable:active{cursor:grabbing}
.board-grip{margin-left:auto;color:var(--color-text-tertiary);font-size:var(--font-size-aux);line-height:1}
.board-canvas{position:relative;width:100%;flex:1;min-height:0}
.board-resize{position:absolute;right:0;bottom:0;width:18px;height:18px;display:flex;align-items:flex-end;
  justify-content:flex-end;padding:3px;color:var(--color-text-tertiary);cursor:nwse-resize;z-index:12}
.board-resize:hover{color:var(--color-primary)}
.board-resize svg{width:12px;height:12px}
.ab-editing{font-size:var(--font-size-aux);color:var(--color-primary)}

/* 新版布局：左右分屏，左侧系统运行独占，右侧上中下三中心 */
.board-new{display:grid;grid-template-columns:minmax(0,40%) minmax(0,60%);gap:16px;align-items:stretch;
  min-height:calc(100vh - 148px);flex-wrap:nowrap}
.board-new .new-col{display:flex;flex-direction:column;gap:16px;min-height:0;min-width:0}
.board-new .new-left .board-card{flex:1 1 auto}
.board-new .new-right .board-card{flex:1 1 0;min-height:220px}

@media(max-width:1100px){
  .board-card{width:100%!important}
  .board-new{grid-template-columns:1fr}
}
</style>
