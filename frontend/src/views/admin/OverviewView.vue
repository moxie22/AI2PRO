<template>
  <section id="view-overview" class="view active dash-screen">
    <ActionBar showClock :actions="barActions" @action="onBarAction">
      <template v-if="editing"><span class="ab-editing">编辑中</span></template>
    </ActionBar>

    <div class="board">
      <!-- 系统用户看板 -->
      <div class="board-card" :style="boardStyle('users')" :class="{ 'board-editing': editing }">
        <h4 class="board-title" :class="{ 'bt-movable': editing }" @pointerdown="onBoardPointer($event,'users','move')">
          系统用户
          <span v-if="editing" class="board-grip">⠿</span>
        </h4>
        <div class="board-canvas" :ref="el => setBoard('users', el)">
          <template v-if="editing"><span v-for="(x,i) in boards.users.snap.v" :key="'v'+i" class="snap-line snap-v" :style="{ left: x + 'px' }"></span><span v-for="(y,i) in boards.users.snap.h" :key="'h'+i" class="snap-line snap-h" :style="{ top: y + 'px' }"></span></template>
          <template v-for="c in usersControls" :key="c.id">
            <DashControl v-if="!boards.users.removed.includes(c.id)" v-bind="c.props" :pos="pos.users[c.id]"
              :dragging="dragging === 'users:' + c.id"
              :editing="editing"
              :suppress-click="shouldSuppressClick"
              @move="e => onPointerDown(e, 'users', c.id, 'move', c.min)"
              @resize="e => onPointerDown(e, 'users', c.id, 'resize', c.min)"
              @delete="boards.users.remove(c.id)"
              @navigate="goto" />
          </template>
        </div>
        <div v-if="editing" class="board-resize" @pointerdown="onBoardPointer($event,'users','resize')" title="拖动调整看板尺寸"><svg viewBox="0 0 12 12"><path d="M11 1 L11 4 L4 11 L1 11 L1 8 Z" fill="currentColor"/></svg></div>
      </div>

      <!-- 客服中心看板 -->
      <div class="board-card" :style="boardStyle('service')" :class="{ 'board-editing': editing }">
        <h4 class="board-title" :class="{ 'bt-movable': editing }" @pointerdown="onBoardPointer($event,'service','move')">
          客服中心
          <span v-if="editing" class="board-grip">⠿</span>
        </h4>
        <div class="board-canvas" :ref="el => setBoard('service', el)">
          <template v-if="editing"><span v-for="(x,i) in boards.service.snap.v" :key="'v'+i" class="snap-line snap-v" :style="{ left: x + 'px' }"></span><span v-for="(y,i) in boards.service.snap.h" :key="'h'+i" class="snap-line snap-h" :style="{ top: y + 'px' }"></span></template>
          <template v-for="c in serviceControls" :key="c.id">
            <DashControl v-if="!boards.service.removed.includes(c.id)" v-bind="c.props" :pos="pos.service[c.id]"
              :dragging="dragging === 'service:' + c.id"
              :editing="editing"
              :suppress-click="shouldSuppressClick"
              @move="e => onPointerDown(e, 'service', c.id, 'move', c.min)"
              @resize="e => onPointerDown(e, 'service', c.id, 'resize', c.min)"
              @delete="boards.service.remove(c.id)"
              @navigate="goto" />
          </template>
        </div>
        <div v-if="editing" class="board-resize" @pointerdown="onBoardPointer($event,'service','resize')" title="拖动调整看板尺寸"><svg viewBox="0 0 12 12"><path d="M11 1 L11 4 L4 11 L1 11 L1 8 Z" fill="currentColor"/></svg></div>
      </div>

      <!-- 商品中心看板 -->
      <div class="board-card" :style="boardStyle('products')" :class="{ 'board-editing': editing }">
        <h4 class="board-title" :class="{ 'bt-movable': editing }" @pointerdown="onBoardPointer($event,'products','move')">
          商品中心
          <span v-if="editing" class="board-grip">⠿</span>
        </h4>
        <div class="board-canvas" :ref="el => setBoard('products', el)">
          <template v-if="editing"><span v-for="(x,i) in boards.products.snap.v" :key="'v'+i" class="snap-line snap-v" :style="{ left: x + 'px' }"></span><span v-for="(y,i) in boards.products.snap.h" :key="'h'+i" class="snap-line snap-h" :style="{ top: y + 'px' }"></span></template>
          <template v-for="c in productsControls" :key="c.id">
            <DashControl v-if="!boards.products.removed.includes(c.id)" v-bind="c.props" :pos="pos.products[c.id]"
              :dragging="dragging === 'products:' + c.id"
              :editing="editing"
              :suppress-click="shouldSuppressClick"
              @move="e => onPointerDown(e, 'products', c.id, 'move', c.min)"
              @resize="e => onPointerDown(e, 'products', c.id, 'resize', c.min)"
              @delete="boards.products.remove(c.id)"
              @navigate="goto" />
          </template>
        </div>
        <div v-if="editing" class="board-resize" @pointerdown="onBoardPointer($event,'products','resize')" title="拖动调整看板尺寸"><svg viewBox="0 0 12 12"><path d="M11 1 L11 4 L4 11 L1 11 L1 8 Z" fill="currentColor"/></svg></div>
      </div>

      <!-- 编排中心看板 -->
      <div class="board-card" :style="boardStyle('orch')" :class="{ 'board-editing': editing }">
        <h4 class="board-title" :class="{ 'bt-movable': editing }" @pointerdown="onBoardPointer($event,'orch','move')">
          编排中心
          <span v-if="editing" class="board-grip">⠿</span>
        </h4>
        <div class="board-canvas" :ref="el => setBoard('orch', el)">
          <template v-if="editing"><span v-for="(x,i) in boards.orch.snap.v" :key="'v'+i" class="snap-line snap-v" :style="{ left: x + 'px' }"></span><span v-for="(y,i) in boards.orch.snap.h" :key="'h'+i" class="snap-line snap-h" :style="{ top: y + 'px' }"></span></template>
          <template v-for="c in orchControls" :key="c.id">
            <DashControl v-if="!boards.orch.removed.includes(c.id)" v-bind="c.props" :pos="pos.orch[c.id]"
              :dragging="dragging === 'orch:' + c.id"
              :editing="editing"
              :suppress-click="shouldSuppressClick"
              @move="e => onPointerDown(e, 'orch', c.id, 'move', c.min)"
              @resize="e => onPointerDown(e, 'orch', c.id, 'resize', c.min)"
              @delete="boards.orch.remove(c.id)"
              @navigate="goto" />
          </template>
        </div>
        <div v-if="editing" class="board-resize" @pointerdown="onBoardPointer($event,'orch','resize')" title="拖动调整看板尺寸"><svg viewBox="0 0 12 12"><path d="M11 1 L11 4 L4 11 L1 11 L1 8 Z" fill="currentColor"/></svg></div>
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
import { api } from '../../api'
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

/* ---------- 默认布局（百分比坐标） ---------- */
const defaults = {
  users: {
    u1: { x: 0,  y: 0,  w: 25, h: 24 },
    u2: { x: 25, y: 0,  w: 25, h: 24 },
    u3: { x: 50, y: 0,  w: 25, h: 24 },
    u4: { x: 75, y: 0,  w: 25, h: 24 },
    u5: { x: 0,  y: 26, w: 100, h: 74 }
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
    o3: { x: 50.64039557274442, y: 0, w: 49.35960442725558, h: 39.88095238095238 }
  }
}
const minSize = { w: 12, h: 12 }

/* 四套布局实例，共用同一套拖拽逻辑 */
const boards = {
  users: useDragResize('users'),
  service: useDragResize('service'),
  products: useDragResize('products'),
  orch: useDragResize('orch')
}
const pos = reactive({ users: boards.users.layout, service: boards.service.layout, products: boards.products.layout, orch: boards.orch.layout })
Object.keys(boards).forEach(k => boards[k].loadLayout(defaults[k]))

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
  if (!editing.value) return
  boards[key].onPointerDown(e, id, mode, min || minSize)
}
function resetAll() {
  Object.keys(boards).forEach(k => boards[k].resetLayout(defaults[k]))
  Object.assign(boardSizes, JSON.parse(JSON.stringify(BOARD_DEFAULT)))
  saveBoardSizes()
}

/* ---------- 看板自身尺寸（宽度% + 高度px），编辑态可整体拖动/缩放 ---------- */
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
// flex 容器有 16px gap，两列各占 50% 需各扣 8px，否则 100%+gap 溢出被挤成单列
// 控件按固定基准 LAYOUT_BASE.h 渲染，与看板高度无关；看板最小高度 = 控件最低边界(px) + 标题/内边距外壳。
// 这样缩小看板只裁掉空白，不会压缩/裁切控件。
const BOARD_CHROME = 72  // 标题栏 + 上下 padding（约 37 + 26）
function minBoardHeight(key) {
  const visible = Object.keys(pos[key])
    .filter(id => !boards[key].removed.includes(id))
    .map(id => pos[key][id])
  const maxBottom = Math.max(0, ...visible.map(c => c.y + c.h))
  return Math.max(160, Math.ceil(LAYOUT_BASE.h * maxBottom / 100) + BOARD_CHROME)
}
function boardStyle(key) {
  return { width: `calc(${boardSizes[key].w}% - 8px)`,
    height: Math.max(boardSizes[key].h, minBoardHeight(key)) + 'px', minWidth: 0 }
}
function onBoardPointer(e, key, mode) {
  if (!editing.value || e.button !== 0) return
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
// 布局类操作（保存布局/恢复默认布局）仅在编辑态出现，遵守与「编辑布局」的逻辑依赖
const showChangelog = ref(false)
const rebuilding = ref(false)
const barActions = computed(() => {
  const acts = [
    ...(can('btn:products:import') ? [{ key: 'rebuild-embeddings', label: rebuilding.value ? '重建中…' : '重建商品向量', kind: 'other', icon: '⌁', disabled: rebuilding.value }] : []),
    ...(can('btn:overview:changelog') ? [{ key: 'changelog', label: '更新日志', kind: 'other', icon: '☰' }] : [])
  ]
  if (!editing.value) {
    acts.push({ key: 'edit', label: '编辑布局', kind: 'secondary', icon: '⠿' })
  } else {
    acts.push({ key: 'save', label: '保存布局', kind: 'primary', icon: '✓' })
    acts.push({ key: 'reset', label: '恢复默认布局', kind: 'danger-plain', icon: '↺' })
  }
  return acts
})
async function onBarAction(key) {
  if (key === 'save') { saveBoardSizes(); editing.value = false; showToast('布局已保存', 'ok') }
  else if (key === 'edit') editing.value = true
  else if (key === 'reset') { resetAll(); showToast('已恢复默认布局', 'ok') }
  else if (key === 'changelog') showChangelog.value = true
  else if (key === 'rebuild-embeddings') {
    if (rebuilding.value) return
    rebuilding.value = true
    try {
      const r = await api.rebuildEmbeddings('product')
      if (r.ok && r.data && r.data.ok) showToast('商品向量已重建 ' + r.data.count + ' 条', 'ok')
      else showToast((r.data && r.data.error) || '商品向量重建失败', 'err')
    } catch (e) {
      showToast('商品向量重建失败', 'err')
    } finally {
      rebuilding.value = false
    }
  }
}

/* ---------- 数据 → 控件 ---------- */
const trendPts = computed(() => {
  const pts = u.value.trend_7d || []
  if (!pts.length) return []
  const W = 320, H = 84, PAD = 8
  const vals = pts.map(x => Number(x.count) || 0)
  const mx = Math.max(1, ...vals)
  const n = pts.length
  return vals.map((v, i) => ({
    x: (PAD + (W - 2 * PAD) * (n === 1 ? 0.5 : i / (n - 1))).toFixed(1),
    y: (PAD + (H - 2 * PAD) * (1 - v / mx)).toFixed(1),
    v, date: pts[i].date
  }))
})
const toolItems = computed(() => {
  const tc = sv.value.tool_calls || {}
  const entries = Object.entries(tc.by_tool || {}).map(([k, v]) => ({ k, v }))
  return entries.map(x => ({ name: x.k, value: x.v, pct: pctOfMax(x.v, entries.map(e => ({ count: e.v }))) }))
})

const usersControls = computed(() => [
  { id: 'u1', min: minSize, props: { type: 'metric', title: '今日访客', value: dv(u.value.today_visitors) } },
  { id: 'u2', min: minSize, props: { type: 'metric', title: '累计访客', value: dv(u.value.total_visitors) } },
  { id: 'u3', min: minSize, props: { type: 'metric', title: '今日会话', value: dv(u.value.today_sessions) } },
  { id: 'u4', min: minSize, props: { type: 'metric', title: '进行中', value: dv(u.value.active_sessions), tone: 'warn' } },
  { id: 'u5', min: minSize, props: { type: 'line', title: '活跃趋势', points: trendPts.value } }
])

const hitGrade = computed(() => sv.value.hit_rate == null ? '' : (sv.value.hit_rate >= 90 ? 'ok' : 'err'))
const msGrade = computed(() => sv.value.avg_ms == null ? '' : (sv.value.avg_ms <= 60000 ? 'ok' : 'err'))
const msText = computed(() => {
  const ms = sv.value.avg_ms
  return ms == null ? '—' : (ms >= 60000 ? (ms / 60000).toFixed(1) + ' 分钟' : (ms / 1000).toFixed(1) + ' 秒')
})
const msPct = computed(() => sv.value.avg_ms == null ? 0 : Math.max(0, Math.min(100, sv.value.avg_ms / 60000 * 100)))
const serviceControls = computed(() => [
  { id: 'v1', min: minSize, props: { type: 'metric', title: '今日对话', value: dv(sv.value.today_rounds) } },
  { id: 'v2', min: minSize, props: { type: 'metric', title: '累计对话', value: dv(sv.value.total_rounds) } },
  { id: 'v3', min: minSize, props: { type: 'metric', title: '未命中占比', value: dpct(sv.value.miss_rate), tone: 'warn' } },
  { id: 'v4', min: minSize, props: { type: 'ring', title: '知识命中率', sub: '目标 ≥ 90%', percent: sv.value.hit_rate, display: dpct(sv.value.hit_rate), grade: hitGrade.value,
      stroke: hitGrade.value === 'ok' ? 'var(--color-success)' : hitGrade.value === 'err' ? 'var(--color-danger)' : 'var(--color-primary)' } },
  { id: 'v5', min: minSize, props: { type: 'ring', title: '应答耗时', sub: '目标 ≤ 1 分钟', percent: msPct.value, display: msText.value, grade: msGrade.value,
      stroke: msGrade.value === 'ok' ? 'var(--color-success)' : msGrade.value === 'err' ? 'var(--color-danger)' : 'var(--color-primary)' } },
  { id: 'v6', min: minSize, props: { type: 'bar', title: '工具调用', items: toolItems.value } }
])

const productsControls = computed(() => [
  { id: 'g1', min: minSize, props: { type: 'metric', title: '商品总数', value: dv(p.value.total), goto: 'products' } },
  { id: 'g2', min: minSize, props: { type: 'metric', title: '品牌数', value: dv(p.value.brands), goto: 'products' } },
  { id: 'g3', min: minSize, props: { type: 'metric', title: '类目数', value: dv(p.value.categories), goto: 'products' } },
  { id: 'g4', min: minSize, props: { type: 'metric', title: '本体条目', value: dv(p.value.ontology_count), goto: 'category-standards' } },
  { id: 'g5', min: minSize, props: { type: 'ring', title: '图片覆盖率', percent: p.value.image_rate, display: dpct(p.value.image_rate), stroke: 'var(--color-primary)', goto: 'products' } },
  { id: 'g6', min: minSize, props: { type: 'ring', title: '向量覆盖率', percent: p.value.vector_rate, display: dpct(p.value.vector_rate), grade: 'ok', stroke: 'var(--color-success)', goto: 'products' } }
])

const on = computed(() => !!(s.value.ok && s.value.key_ready))
const toolsText = computed(() => (o.value.tools_enabled == null || o.value.tools_total == null) ? '—' : (o.value.tools_enabled + '/' + o.value.tools_total))
const configText = computed(() => (o.value.config_done == null || o.value.config_total == null) ? '—' : (o.value.config_done + '/' + o.value.config_total))
const uptimeText = computed(() => s.value.ok ? fmtUptime(s.value.uptime || 0) : '—')
const orchControls = computed(() => [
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
  { id: 'o3', min: minSize, props: { type: 'metric', title: '运行时长', value: uptimeText.value } }
])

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
  // 画布在模板 ref 回调中已注入
  migrateOldLayout()
  loadBoardSizes()
})
</script>

<style scoped>
.dash-screen{flex:1;min-height:0;padding:var(--page-pad-top) var(--page-pad-x) var(--page-pad-bottom);overflow-y:auto;background:var(--color-bg-layout);color:var(--color-text)}
/* 编辑入口：默认隐藏，鼠标移入顶部工具区或编辑态时显现 */
.board-toolbar{flex:0 0 auto;display:flex;align-items:center;justify-content:flex-end;gap:8px;margin-bottom:10px;min-height:26px}
.board-toolbar > *{opacity:0;pointer-events:none;transition:opacity .18s ease}
.board-toolbar:hover > *,.board-toolbar.is-editing > *{opacity:1;pointer-events:auto}
.bt-editing{font-size:var(--font-size-aux);color:var(--color-primary);margin-right:auto}
.bt-reset,.bt-edit{font-size:var(--font-size-aux);background:var(--color-bg);border:1px solid var(--color-border);
  border-radius:var(--radius);padding:4px 12px;cursor:pointer}
.bt-reset{color:var(--color-text-secondary)}
.bt-reset:hover{border-color:var(--color-primary-hover)}
.bt-edit{color:var(--color-primary)}
.bt-edit:hover{border-color:var(--color-primary-hover)}
.bt-edit.active{background:var(--color-primary);color:#fff;border-color:var(--color-primary)}

.board{display:flex;flex-wrap:wrap;gap:16px;align-items:stretch}
.board-card{display:flex;flex-direction:column;min-width:0;background:var(--color-bg);
  border:1px solid var(--color-border);border-radius:var(--radius-lg);box-shadow:var(--shadow-card);padding:12px 14px 14px;
  position:relative;transition:border-color .15s}
.board-card.board-editing{border-style:dashed;border-color:var(--color-primary)}
.board-title{flex:0 0 auto;display:flex;align-items:center;gap:8px;margin:0 0 10px;padding-bottom:10px;
  border-bottom:1px solid var(--color-border-light);font-size:var(--font-size-aux);font-weight:600;color:var(--color-text);line-height:1.4}
.board-title.bt-movable{cursor:grab}
.board-title.bt-movable:active{cursor:grabbing}
.board-grip{margin-left:auto;color:var(--color-text-tertiary);font-size:var(--font-size-aux);line-height:1}
.board-canvas{position:relative;width:100%;flex:1;min-height:0}
.board-resize{position:absolute;right:0;bottom:0;width:18px;height:18px;display:flex;align-items:flex-end;
  justify-content:flex-end;padding:3px;color:var(--color-text-tertiary);cursor:nwse-resize;z-index:12}
.board-resize:hover{color:var(--color-primary)}
.board-resize svg{width:12px;height:12px}
/* 编辑态吸附参考线 */
.snap-line{position:absolute;pointer-events:none;z-index:8;background:var(--color-primary)}
.snap-v{top:0;bottom:0;width:1px;opacity:.7}
.snap-h{left:0;right:0;height:1px;opacity:.7}
.ab-editing{font-size:var(--font-size-aux);color:var(--color-primary)}

@media(max-width:1100px){
  .board-card{width:100%!important}
}
</style>
