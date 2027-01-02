import { reactive, ref, onBeforeUnmount } from 'vue'


// 控件四周留白（与 DashControl 定位层一致），吸附换算需扣掉它
export const CTRL_GAP = 6
// 控件布局的固定画布基准（px）：控件位置/尺寸始终按此基准换算，
// 与看板容器实际宽高解耦——调整看板高度不会让控件跟着变形。
export const LAYOUT_BASE = { w: 420, h: 336 }
const BASE_W = LAYOUT_BASE.w
const BASE_H = LAYOUT_BASE.h
const SNAP_PX = 6        // 吸附阈值：像素级对齐
const GRID_PX = 8        // 无智能目标时兜底的最小网格

/**
 * 轻量拖拽缩放布局。控件坐标/尺寸均为相对画布的百分比（0-100）。
 * - 拖主体：移动；拖右下角把手：缩放
 * - 编辑态拖动时按 PX 吸附：其他控件边缘/中线、画布边缘/中线、8px 网格
 * - 布局持久化到 localStorage，按 storageKey 区分
 * - 拖动时抑制 click，避免穿透误触
 */
export function useDragResize(storageKey) {
  const layout = reactive({})          // { [ctrlId]: { x, y, w, h } }
  const removed = reactive([])         // 已删除的控件 id
  const dragging = ref(null)           // 当前拖动的控件 id
  const snap = reactive({ v: [], h: [] })  // 吸附参考线（px，相对画布）
  let fluid = false                    // 新版按画布实际高度定位，拖拽吸附同步按实际高度换算
  let ns = ''                          // 布局命名空间：'' 经典 / 'new' 新版，互不污染
  const storeKey = suffix => 'dash:layout:' + (ns ? ns + ':' : '') + storageKey + suffix
  let boardEl = null                   // 画布 DOM，由 setBoard 注入
  let suppressClickUntil = 0
  let lastPtr = null

  function setBoard(el) { boardEl = el }
  function configure(opts = {}) {
    if (typeof opts.fluid === 'boolean') fluid = opts.fluid
    if (typeof opts.ns === 'string') ns = opts.ns
  }

  function loadLayout(defaults) {
    let saved = {}
    try { saved = JSON.parse(localStorage.getItem(storeKey('')) || '{}') } catch (e) {}
    Object.keys(defaults).forEach(id => {
      const d = defaults[id]
      const s = saved[id]
      layout[id] = {
        x: numOr(s && s.x, d.x),
        y: numOr(s && s.y, d.y),
        w: numOr(s && s.w, d.w),
        h: numOr(s && s.h, d.h)
      }
    })
    let savedRemoved = []
    try { savedRemoved = JSON.parse(localStorage.getItem(storeKey(':removed')) || '[]') } catch (e) {}
    const ids = Array.isArray(savedRemoved)
      ? savedRemoved.filter(id => Object.prototype.hasOwnProperty.call(defaults, id))
      : []
    removed.splice(0, removed.length, ...ids)
  }
  function numOr(v, fb) { return (typeof v === 'number' && isFinite(v)) ? v : fb }
  function saveLayout() {
    try { localStorage.setItem(storeKey(''), JSON.stringify(layout)) } catch (e) {}
  }
  function saveRemoved() {
    try { localStorage.setItem(storeKey(':removed'), JSON.stringify(removed)) } catch (e) {}
  }
  function remove(id) {
    if (!Object.prototype.hasOwnProperty.call(layout, id) || removed.includes(id)) return
    removed.push(id)
    saveRemoved()
  }
  function resetLayout(defaults) {
    Object.keys(defaults).forEach(id => Object.assign(layout[id], defaults[id]))
    removed.splice(0, removed.length)
    saveLayout()
    saveRemoved()
  }
  function shouldSuppressClick() { return Date.now() < suppressClickUntil }

  function onPointerDown(e, id, mode, min) {
    if (e.button !== 0) return
    if (!boardEl || !layout[id]) return
    e.preventDefault()
    const box = boardEl.getBoundingClientRect()
    const start = layout[id]
    const origin = { x: e.clientX, y: e.clientY, lx: start.x, ly: start.y, lw: start.w, lh: start.h }
    lastPtr = origin
    dragging.value = id
    let moved = false

    const SPACING = CTRL_GAP * 2   // 相邻控件之间保持的间距（px）
    // 收集其他控件的视觉边/中线（px，相对画布，已扣 GAP）
    function edges(currentId) {
      // 横向为画布实际宽度；经典纵向按固定基准，新版按画布实际高度，与渲染层一致
      const W = box.width, H = fluid ? Math.max(1, box.height) : BASE_H
      const others = { left: [], right: [], center: [], top: [], bottom: [], middle: [] }
      Object.keys(layout).forEach(other => {
        if (other === currentId) return
        const c = layout[other]
        const l = c.x / 100 * W + CTRL_GAP, r = (c.x + c.w) / 100 * W - CTRL_GAP
        const t = c.y / 100 * H + CTRL_GAP, b = (c.y + c.h) / 100 * H - CTRL_GAP
        others.left.push(l); others.right.push(r); others.center.push((l + r) / 2)
        others.top.push(t); others.bottom.push(b); others.middle.push((t + b) / 2)
      })
      return { W, H, others }
    }
    // 把候选 {v, off, guide} 按 off 偏移后吸附；命中返回 {v, line, delta}
    function snapValue(value, candidates) {
      let best = null, bestD = SNAP_PX + 1
      candidates.forEach(c => {
        const target = c.v + (c.off || 0)
        const d = Math.abs(value - target)
        if (d <= SNAP_PX && d < bestD) { bestD = d; best = { v: target, line: c.guide ? target : null, delta: target - value } }
      })
      if (best) return best
      // 兜底：8px 网格，像素级纠正（不画参考线）
      const grid = Math.round(value / GRID_PX) * GRID_PX
      if (Math.abs(value - grid) <= SNAP_PX) return { v: grid, line: null, delta: grid - value }
      return { v: value, line: null, delta: 0 }
    }
    // 为某条边构造候选：同侧对齐(off 0) + 相邻贴合(off ±SPACING) + 画布边 + 中线
    function cands(edge, e, axis) {
      const o = e.others, out = []
      if (axis === 'x') {
        // 左边缘：对齐左边缘 / 中线对齐 / 贴到别人右侧留 SPACING / 画布左
        if (edge === 'L') {
          o.left.forEach(v => out.push({ v, off: 0, guide: true }))
          o.center.forEach(v => out.push({ v, off: 0, guide: true }))
          o.right.forEach(v => out.push({ v, off: SPACING, guide: false }))
          out.push({ v: 0, off: 0, guide: true })
        } else if (edge === 'R') {
          o.right.forEach(v => out.push({ v, off: 0, guide: true }))
          o.center.forEach(v => out.push({ v, off: 0, guide: true }))
          o.left.forEach(v => out.push({ v, off: -SPACING, guide: false }))
          out.push({ v: e.W, off: 0, guide: true })
        } else { // C
          o.center.forEach(v => out.push({ v, off: 0, guide: true }))
          out.push({ v: e.W / 2, off: 0, guide: true })
        }
      } else {
        if (edge === 'T') {
          o.top.forEach(v => out.push({ v, off: 0, guide: true }))
          o.middle.forEach(v => out.push({ v, off: 0, guide: true }))
          o.bottom.forEach(v => out.push({ v, off: SPACING, guide: false }))
          out.push({ v: 0, off: 0, guide: true })
        } else if (edge === 'B') {
          o.bottom.forEach(v => out.push({ v, off: 0, guide: true }))
          o.middle.forEach(v => out.push({ v, off: 0, guide: true }))
          o.top.forEach(v => out.push({ v, off: -SPACING, guide: false }))
          out.push({ v: e.H, off: 0, guide: true })
        } else { // M
          o.middle.forEach(v => out.push({ v, off: 0, guide: true }))
          out.push({ v: e.H / 2, off: 0, guide: true })
        }
      }
      return out
    }
    // 从某轴的三条参考线里取偏差最小的一次吸附
    function bestOnAxis(points, e, axis) {
      let best = null
      Object.keys(points).forEach(k => {
        const r = snapValue(points[k].v, cands(k, e, axis))
        if (!best || Math.abs(r.delta) < Math.abs(best.delta)) best = { ...r, key: k }
      })
      return best
    }

    const move = (ev) => {
      // 横向按画布实际宽度、纵向按当前模式基准换算，与渲染层保持一致
      const dxPct = (ev.clientX - origin.x) / box.width * 100
      const dyPct = (ev.clientY - origin.y) / (fluid ? Math.max(1, box.height) : BASE_H) * 100
      if (Math.abs(ev.clientX - origin.x) > 3 || Math.abs(ev.clientY - origin.y) > 3) moved = true
      const e = edges(id)
      snap.v = []; snap.h = []
      if (mode === 'move') {
        let x = clamp(origin.lx + dxPct, 0, 100 - start.w)
        let y = clamp(origin.ly + dyPct, 0, 100 - start.h)
        const W = e.W, H = e.H
        const px = {
          L: x / 100 * W + CTRL_GAP, C: (x + start.w / 2) / 100 * W, R: (x + start.w) / 100 * W - CTRL_GAP,
          T: y / 100 * H + CTRL_GAP, M: (y + start.h / 2) / 100 * H, B: (y + start.h) / 100 * H - CTRL_GAP
        }
        const sx = bestOnAxis({ L: { v: px.L }, C: { v: px.C }, R: { v: px.R } }, e, 'x')
        const sy = bestOnAxis({ T: { v: px.T }, M: { v: px.M }, B: { v: px.B } }, e, 'y')
        x = clamp(x + sx.delta / W * 100, 0, 100 - start.w)
        y = clamp(y + sy.delta / H * 100, 0, 100 - start.h)
        start.x = x; start.y = y
        if (sx.line != null) snap.v = [sx.line]
        if (sy.line != null) snap.h = [sy.line]
      } else if (mode === 'resize') {
        let w = clamp(origin.lw + dxPct, min.w, 100 - start.x)
        let h = clamp(origin.lh + dyPct, min.h, 100 - start.y)
        const W = e.W, H = e.H
        const rightPx = (start.x + w) / 100 * W - CTRL_GAP
        const botPx = (start.y + h) / 100 * H - CTRL_GAP
        const sx = snapValue(rightPx, cands('R', e, 'x'))
        const sy = snapValue(botPx, cands('B', e, 'y'))
        w = clamp(w + sx.delta / W * 100, min.w, 100 - start.x)
        h = clamp(h + sy.delta / H * 100, min.h, 100 - start.y)
        start.w = w; start.h = h
        if (sx.line != null) snap.v = [sx.line]
        if (sy.line != null) snap.h = [sy.line]
      }
    }
    const up = () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
      dragging.value = null
      lastPtr = null
      snap.v = []; snap.h = []
      if (moved) { suppressClickUntil = Date.now() + 250; saveLayout() }
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
  }

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)) }

  onBeforeUnmount(() => {
    // 兜底：清理可能残留的监听（正常由 up 移除）
    if (lastPtr) {
      suppressClickUntil = Date.now() + 250
      lastPtr = null
    }
  })

  return { layout, removed, dragging, snap, setBoard, configure, loadLayout, resetLayout, remove, shouldSuppressClick, onPointerDown }
}
