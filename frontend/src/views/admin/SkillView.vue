<template>
  <section class="view active" id="view-skills" :class="{ 'sk-global-mode': globalEdit }">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="技能中心"
        :actions="barActions"
        @action="onBarAction" />

      <div class="sk-layout">
        <aside class="sk-side">
          <div class="sk-search">
            <input id="skillSearch" class="ui-input" v-model="keyword" placeholder="搜索技能名 / 标识">
            <button v-if="can('btn:skills:save')" id="skillCreate" class="ui-btn ui-btn-other" @click="createSkill">新增</button>
          </div>
          <div class="sk-list" id="skillList">
            <button v-for="s in filtered" :key="s.id" class="sk-item"
              :class="{ active: selectedId === s.id }" :data-skill="s.id" @click="selectSkill(s.id)">
              <div class="sk-item-top">
                <b>{{ s.name }}</b>
              </div>
              <div class="sk-item-code">{{ s.id }} · {{ s.nodes.length }} 节点</div>
            </button>
            <div v-if="!filtered.length" class="ui-empty-card">暂无技能</div>
          </div>
          <div class="sk-side-foot">
            <span>共 {{ skills.length }} 个技能 · 启用 {{ enabledCount }} 个</span>
            <button v-if="can('btn:skills:delete') && draft.id" id="deleteSkill"
              class="ui-btn ui-btn-text" @click="deleteCurrent">删除当前技能</button>
          </div>
        </aside>

        <div class="sk-main" v-if="draft">
          <div class="ui-card sk-meta">
            <h4 class="ui-card-title">技能基本信息</h4>
            <div class="sk-meta-grid">
              <label class="ui-field">技能名称
                <input id="skillName" class="ui-input" v-model="draft.name">
              </label>
              <label class="ui-field">触发关键词（逗号分隔）
                <input id="skillKeywords" class="ui-input" v-model="keywordsText" placeholder="商品, 型号, 推荐">
              </label>
              <label class="ui-field">优先级
                <input id="skillPriority" class="ui-input" type="number" min="0" max="999" v-model.number="draft.priority">
              </label>
              <label class="ui-switch sk-switch"><input id="skillEnabled" type="checkbox" :checked="!!draft.enabled"
                @change="e => { draft.enabled = e.target.checked; touch() }">启用</label>
            </div>
            <label class="ui-field">技能说明
              <input class="ui-input" v-model="draft.description" placeholder="说明该技能适用的业务场景">
            </label>
            <label class="ui-field">技能要求
              <textarea class="ui-textarea" rows="2" v-model="draft.prompt" placeholder="写明模型按编排解决问题时的要求"></textarea>
            </label>
          </div>

          <div class="ui-card sk-canvas-card" :class="{ 'sk-global': globalEdit }">
            <div v-if="globalEdit" class="sk-global-bar">
              <b class="sk-global-name">{{ draft.name }}</b>
              <div class="ui-row-actions sk-global-edit-ops">
                <button class="ui-btn ui-btn-other" @click="addNode('tool')">+ 工具节点</button>
                <button class="ui-btn ui-btn-other" @click="addNode('reason')">+ 推理节点</button>
                <button class="ui-btn ui-btn-other" @click="addNode('end')">+ 输出节点</button>
                <button class="ui-btn ui-btn-other" @click="autoLayout">整理布局</button>
                <button class="ui-btn ui-btn-other" @click="exportImage">导出图片</button>
              </div>
              <div class="ui-row-actions sk-global-ops">
                <button id="skGlobalZoomOut" class="ui-btn ui-btn-other" @click="setZoom(zoom - 0.1)">−</button>
                <span class="sk-global-zoom">{{ Math.round(zoom * 100) }}%</span>
                <button id="skGlobalZoomIn" class="ui-btn ui-btn-other" @click="setZoom(zoom + 0.1)">+</button>
                <button id="skGlobalFit" class="ui-btn ui-btn-other" @click="fitGlobal">适配</button>
                <button v-if="can('btn:skills:save')" id="skGlobalSave" class="ui-btn ui-btn-primary" @click="save">保存编排</button>
                <button id="skGlobalExit" class="ui-btn ui-btn-other" @click="exitGlobal">退出</button>
              </div>
            </div>
            <div v-else class="sk-canvas-head">
              <h4 class="ui-card-title">可视化编排</h4>
              <div class="ui-row-actions">
                <button id="addToolNode" class="ui-btn ui-btn-other" @click="addNode('tool')">+ 工具节点</button>
                <button id="addReasonNode" class="ui-btn ui-btn-other" @click="addNode('reason')">+ 推理节点</button>
                <button id="addEndNode" class="ui-btn ui-btn-other" @click="addNode('end')">+ 输出节点</button>
                <button class="ui-btn ui-btn-other" @click="autoLayout">整理布局</button>
                <button id="exportSkillImage" class="ui-btn ui-btn-other" @click="exportImage">导出图片</button>
              </div>
            </div>
            <div class="sk-canvas-wrap" ref="wrapEl">
              <div class="sk-stage" :style="{ width: canvasWidth * zoom + 'px', height: canvasHeight * zoom + 'px' }">
                <div id="skillCanvas" class="sk-canvas" :class="{ linking: !!linkFrom }"
                  :style="{ width: canvasWidth + 'px', height: canvasHeight + 'px', transform: 'scale(' + zoom + ')' }"
                  @click.self="cancelLink" @pointerdown.self="onCanvasDown" @wheel="onWheel">
                  <svg class="sk-edges" :width="canvasWidth" :height="canvasHeight">
                    <defs>
                      <marker id="skArrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
                        <path d="M 0 0 L 10 5 L 0 10 z" fill="var(--color-primary)"></path>
                      </marker>
                    </defs>
                    <path v-for="e in draft.edges" :key="e.id" class="sk-edge-hit" :d="edgePath(e)"
                      @click.stop="removeEdge(e.id)"></path>
                    <path v-for="e in draft.edges" :key="e.id + '_line'" class="sk-edge" :d="edgePath(e)"
                      marker-end="url(#skArrow)"></path>
                  </svg>
                  <div v-for="n in draft.nodes" :key="n.id" class="sk-node" :class="[n.type, { selected: selectedNodeId === n.id }]"
                    :id="'skNode_' + n.id" :style="{ left: n.x + 'px', top: n.y + 'px' }"
                    @pointerdown="onNodeDown($event, n)" @click.stop="onNodeClick(n)">
                    <div class="sk-node-head">
                      <span class="sk-node-kind">{{ typeLabel(n.type) }}</span>
                      <b>{{ n.name }}</b>
                    </div>
                    <div class="sk-node-body">
                      <span v-if="n.type === 'tool'" class="sk-node-tool">{{ n.tool || '未选择工具' }}</span>
                      <span v-else class="sk-node-prompt">{{ n.prompt || '未填写提示词' }}</span>
                    </div>
                    <span v-if="n.type !== 'start'" class="sk-port sk-port-in" title="连线入口"></span>
                    <span v-if="n.type !== 'end'" class="sk-port sk-port-out" :title="'从 ' + n.name + ' 引出连线'"
                      @pointerdown.stop @click.stop="startLink(n)"></span>
                  </div>
                </div>
              </div>
            </div>
            <div v-if="!globalEdit" class="sk-canvas-foot">
              <span v-if="linkFrom">正在连线：点击目标节点完成连接，按 Esc 取消</span>
              <span v-else>拖拽节点调整位置 · 点击右侧圆点再点目标节点建立连线 · 点击连线删除</span>
              <span class="sk-canvas-count">{{ draft.nodes.length }} 节点 · {{ draft.edges.length }} 连线 · {{ compiledTools.length }} 工具</span>
            </div>
            <div v-if="globalEdit && selectedNode" class="sk-global-panel" id="skillGlobalNodePanel">
              <h4 class="ui-card-title">节点属性</h4>
              <label class="ui-field">节点名称
                <input id="globalNodeName" class="ui-input" v-model="selectedNode.name" @input="touch">
              </label>
              <label v-if="selectedNode.type === 'tool'" class="ui-field">绑定工具
                <select id="globalNodeTool" class="ui-input" v-model="selectedNode.tool" @change="touch">
                  <option value="">请选择工具</option>
                  <option v-for="t in toolCatalog" :key="t.name" :value="t.name">{{ t.name }} · {{ t.description }}</option>
                </select>
              </label>
              <label v-if="selectedNode.type !== 'start'" class="ui-field">节点提示词
                <textarea id="globalNodePrompt" class="ui-textarea" rows="4" v-model="selectedNode.prompt" @input="touch"></textarea>
              </label>
              <label v-if="selectedNode.type === 'tool'" class="ui-field">失败处理
                <select class="ui-input" v-model="selectedNode.on_fail" @change="touch">
                  <option value="fallback_model">转为自身分析补答</option>
                  <option value="stop">停止并说明</option>
                </select>
              </label>
              <div class="ui-row-actions sk-node-ops">
                <button v-if="selectedNode.type !== 'start'" id="globalDeleteNode"
                  v-perm="'btn:skills:save'" class="ui-btn ui-btn-other" @click="deleteNode">删除节点</button>
              </div>
            </div>
          </div>
        </div>

        <aside class="sk-inspector" v-if="draft">
          <div v-if="selectedNode" class="ui-card" id="skillNodePanel">
            <h4 class="ui-card-title">节点属性</h4>
            <label class="ui-field">节点名称
              <input id="nodeName" class="ui-input" v-model="selectedNode.name" @input="touch">
            </label>
            <label v-if="selectedNode.type === 'tool'" class="ui-field">绑定工具
              <select id="nodeTool" class="ui-input" v-model="selectedNode.tool" @change="touch">
                <option value="">请选择工具</option>
                <option v-for="t in toolCatalog" :key="t.name" :value="t.name">{{ t.name }} · {{ t.description }}</option>
              </select>
            </label>
            <label v-if="selectedNode.type !== 'start'" class="ui-field">节点提示词
              <textarea id="nodePrompt" class="ui-textarea" rows="4" v-model="selectedNode.prompt" @input="touch"></textarea>
            </label>
            <label v-if="selectedNode.type === 'tool'" class="ui-field">失败处理
              <select class="ui-input" v-model="selectedNode.on_fail" @change="touch">
                <option value="fallback_model">转为自身分析补答</option>
                <option value="stop">停止并说明</option>
              </select>
            </label>
            <div class="ui-row-actions sk-node-ops">
              <button v-if="selectedNode.type !== 'start'" id="deleteNode"
                v-perm="'btn:skills:save'" class="ui-btn ui-btn-other" @click="deleteNode">删除节点</button>
              <span class="ui-muted">节点类型：{{ typeLabel(selectedNode.type) }}</span>
            </div>
          </div>

          <div class="ui-card">
            <h4 class="ui-card-title">试运行</h4>
            <textarea id="previewInput" class="ui-textarea" rows="2" v-model="sampleInput"
              placeholder="填写访客样例问题"></textarea>
            <div class="ui-row-actions sk-preview-actions">
              <button id="runSkillPreview" v-perm="'btn:skills:run'" class="ui-btn ui-btn-other"
                @click="runPreview">生成编排预览</button>
              <span v-if="preview && !preview.enabled" class="ui-tag ui-tag-gray">技能当前停用</span>
            </div>
            <div v-if="preview" id="skillPreviewResult" class="sk-preview">
              <div class="sk-preview-line">触发命中：<b>{{ preview.matched ? '是' : '否' }}</b>（{{ reasonLabel(preview.match_reason) }}）</div>
              <div class="sk-preview-line">下发工具：{{ preview.tools.length ? preview.tools.join('、') : '无' }}</div>
              <div class="sk-preview-line">执行步骤：{{ preview.steps.map(s => s.order + '.' + s.name).join(' → ') }}</div>
              <div class="sk-preview-line">编排提示词共 {{ preview.prompt_chars }} 字</div>
              <pre class="sk-preview-text">{{ preview.prompt_block }}</pre>
            </div>
          </div>

          <div class="ui-card">
            <h4 class="ui-card-title">调用统计</h4>
            <div class="sk-usage-sum">累计命中 <b>{{ usageTotal }}</b> 次</div>
            <div v-if="usageRecords.length" class="sk-usage-list">
              <div v-for="(r, i) in usageRecords.slice(0, 6)" :key="i" class="sk-usage-item">
                <div class="sk-usage-time">{{ r.time }} · {{ r.skill_name }}</div>
                <div class="sk-usage-q">{{ r.question }}</div>
              </div>
            </div>
            <div v-else class="ui-muted">暂无技能命中记录</div>
          </div>
        </aside>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { store, can, showToast } from '../../store'
import { api } from '../../api'
import ActionBar from '../../components/dash/ActionBar.vue'

const NODE_W = 196
const NODE_H = 82
const TYPE_LABEL = { start: '开始', tool: '工具', reason: '推理', end: '输出' }
const REASON_LABEL = { keyword_hit: '关键词命中', fallback: '兜底启用', no_skill_matched: '未命中', empty_input: '空输入' }

const skills = ref([])
const toolCatalog = ref([])
const keyword = ref('')
const selectedId = ref('')
const draft = reactive({ id: '', name: '', description: '', keywords: [], priority: 10,
  enabled: false, prompt: '', nodes: [], edges: [] })
const selectedNodeId = ref('')
const linkFrom = ref('')
const sampleInput = ref('')
const preview = ref(null)
const usage = reactive({ items: [], total_calls: 0, records: [] })
const canvasWidth = ref(820)
const canvasHeight = ref(430)
const globalEdit = ref(false)
const zoom = ref(1)
const wrapEl = ref(null)

let dragging = null
let dirty = false

const filtered = computed(() => {
  const kw = String(keyword.value || '').trim().toLowerCase()
  return skills.value.filter(s => !kw ||
    (s.name + ' ' + s.id + ' ' + s.description).toLowerCase().includes(kw))
})
const enabledCount = computed(() => skills.value.filter(s => s.enabled).length)
const selectedNode = computed(() => (draft.nodes || []).find(n => n.id === selectedNodeId.value) || null)
const keywordsText = computed({
  get: () => (draft.keywords || []).join('，'),
  set: (val) => { draft.keywords = String(val || '').split(/[,，\n]+/).map(x => x.trim()).filter(Boolean) }
})
const compiledTools = computed(() => Array.from(new Set(
  (draft.nodes || []).filter(n => n.type === 'tool' && n.tool).map(n => n.tool))))
const usageTotal = computed(() => {
  const hit = (usage.items || []).find(x => x.id === draft.id)
  return hit ? hit.call_count : 0
})
const usageRecords = computed(() => (usage.records || []).filter(r => r.skill_id === draft.id))
const barActions = computed(() => can('btn:skills:save')
  ? [{ key: 'global', label: '全局编辑', kind: 'secondary', icon: '⤢' },
     { key: 'save', label: '保存编排', kind: 'primary', icon: '✓' }] : [])

function touch() { dirty = true }
function typeLabel(t) { return TYPE_LABEL[t] || t }
function reasonLabel(r) { return REASON_LABEL[r] || r }
function nodeById(id) { return (draft.nodes || []).find(n => n.id === id) }

function edgePath(e) {
  const a = nodeById(e.from), b = nodeById(e.to)
  if (!a || !b) return ''
  const x1 = a.x + NODE_W, y1 = a.y + NODE_H / 2
  const x2 = b.x, y2 = b.y + NODE_H / 2
  const dx = Math.max(36, Math.abs(x2 - x1) * 0.45)
  return 'M ' + x1 + ' ' + y1 + ' C ' + (x1 + dx) + ' ' + y1 + ', ' + (x2 - dx) + ' ' + y2 + ', ' + x2 + ' ' + y2
}

function applySkill(s) {
  Object.assign(draft, JSON.parse(JSON.stringify(s)))
  draft.keywords = Array.isArray(draft.keywords) ? draft.keywords : []
  draft.nodes = Array.isArray(draft.nodes) ? draft.nodes : []
  draft.edges = Array.isArray(draft.edges) ? draft.edges : []
  selectedNodeId.value = (draft.nodes.find(n => n.type === 'tool') || draft.nodes[0] || {}).id || ''
  linkFrom.value = ''
  preview.value = null
  dirty = false
  fitCanvas()
}

function fitCanvas() {
  const maxX = Math.max(0, ...draft.nodes.map(n => Number(n.x) || 0)) + NODE_W + 40
  const maxY = Math.max(0, ...draft.nodes.map(n => Number(n.y) || 0)) + NODE_H + 40
  canvasWidth.value = Math.max(820, maxX)
  canvasHeight.value = Math.max(430, maxY)
}

async function load(keepId = selectedId.value) {
  try {
    const res = await api.skills()
    skills.value = res.skills || []
    toolCatalog.value = res.tools || []
    usage.items = (res.usage && res.usage.items) || []
    usage.total_calls = (res.usage && res.usage.total_calls) || 0
    usage.records = (res.usage && res.usage.records) || []
    const keep = skills.value.find(s => s.id === keepId) || skills.value[0]
    if (keep) {
      selectedId.value = keep.id
      applySkill(keep)
    } else {
      selectedId.value = ''
      Object.assign(draft, { id: '', name: '', description: '', keywords: [], priority: 10,
        enabled: false, prompt: '', nodes: [], edges: [] })
      selectedNodeId.value = ''
    }
  } catch (e) {
    showToast('技能加载失败：' + e.message, 'err')
  }
}

function selectSkill(id) {
  const s = skills.value.find(x => x.id === id)
  if (!s || dirty) {
    if (dirty && !window.confirm('当前编排尚未保存，切换将放弃改动，是否继续？')) return
  }
  selectedId.value = s.id
  applySkill(s)
}

async function createSkill() {
  const base = 'skill_' + Date.now().toString(36).slice(-5)
  const payload = {
    id: base, name: '新技能', description: '', enabled: false, priority: 10,
    keywords: [], prompt: '按编排步骤联动工具或自身能力解决用户问题。',
    nodes: [
      { id: 'n_start', type: 'start', name: '接收问题', tool: '', prompt: '', on_fail: 'fallback_model', x: 40, y: 160 },
      { id: 'n_end', type: 'end', name: '给出答复', tool: '', prompt: '依据查询结果简明回答，不编造信息。',
        on_fail: 'fallback_model', x: 420, y: 160 },
    ],
    edges: [{ id: 'e1', from: 'n_start', to: 'n_end' }],
  }
  try {
    const res = await api.saveSkill(payload)
    if (!res.ok) throw new Error((res.data && res.data.error) || res.status)
    showToast('已创建技能', 'ok')
    await load(base)
  } catch (e) {
    showToast('创建失败：' + e.message, 'err')
  }
}

function addNode(type) {
  const count = draft.nodes.length
  const id = 'n_' + type + '_' + Date.now().toString(36).slice(-4)
  const node = {
    id, type,
    name: type === 'tool' ? '工具节点' : type === 'reason' ? '推理节点' : '输出节点',
    tool: type === 'tool' && toolCatalog.value.length ? toolCatalog.value[0].name : '',
    prompt: type === 'reason' ? '结合前序结果分析用户意图，判断下一步处理方式。'
      : type === 'end' ? '汇总已获取的信息并简洁作答。' : '',
    on_fail: 'fallback_model',
    x: 60 + (count % 3) * 230,
    y: 40 + Math.floor(count / 3) * 120,
  }
  draft.nodes.push(node)
  selectedNodeId.value = id
  fitCanvas()
  touch()
}

function deleteNode() {
  const id = selectedNodeId.value
  const node = nodeById(id)
  if (!node || node.type === 'start') return
  draft.nodes = draft.nodes.filter(n => n.id !== id)
  draft.edges = draft.edges.filter(e => e.from !== id && e.to !== id)
  selectedNodeId.value = draft.nodes[0] ? draft.nodes[0].id : ''
  touch()
}

function startLink(node) {
  linkFrom.value = node.id
  selectedNodeId.value = node.id
}

function cancelLink() {
  linkFrom.value = ''
}

function onNodeClick(node) {
  if (linkFrom.value) {
    const from = linkFrom.value
    linkFrom.value = ''
    if (from === node.id) return
    if (nodeById(from).type === 'end') {
      showToast('输出节点不能引出连线', 'err')
      return
    }
    if (draft.edges.some(e => e.from === from && e.to === node.id)) {
      showToast('这两个节点已连接', 'err')
      return
    }
    draft.edges.push({ id: 'e_' + Date.now().toString(36).slice(-5), from, to: node.id })
    touch()
    return
  }
  selectedNodeId.value = node.id
}

function removeEdge(id) {
  draft.edges = draft.edges.filter(e => e.id !== id)
  touch()
}

function autoLayout() {
  const byType = t => draft.nodes.filter(n => n.type === t)
  const starts = byType('start'), mids = draft.nodes.filter(n => n.type === 'tool' || n.type === 'reason'), ends = byType('end')
  let col = 0
  const place = (list, x) => {
    list.forEach((n, i) => {
      n.x = x
      n.y = 40 + i * 120
    })
  }
  place(starts, 40)
  if (starts.length) col = 260
  place(mids, col)
  if (mids.length) col += 240
  place(ends, col)
  fitCanvas()
  touch()
}

function onNodeDown(e, node) {
  if (e.button !== 0) return
  dragging = { kind: 'node', node, x: e.clientX, y: e.clientY, nx: Number(node.x) || 0, ny: Number(node.y) || 0 }
  selectedNodeId.value = node.id
}
function onCanvasDown(e) {
  if (!globalEdit.value || e.button !== 0 || !wrapEl.value) return
  dragging = { kind: 'pan', x: e.clientX, y: e.clientY,
    sx: wrapEl.value.scrollLeft, sy: wrapEl.value.scrollTop }
}
function onPointerMove(e) {
  if (!dragging) return
  const dx = e.clientX - dragging.x, dy = e.clientY - dragging.y
  if (Math.abs(dx) + Math.abs(dy) < 2) return
  if (dragging.kind === 'pan') {
    if (wrapEl.value) {
      wrapEl.value.scrollLeft = dragging.sx - dx
      wrapEl.value.scrollTop = dragging.sy - dy
    }
    return
  }
  dragging.node.x = Math.max(0, Math.round(dragging.nx + dx / zoom.value))
  dragging.node.y = Math.max(0, Math.round(dragging.ny + dy / zoom.value))
  fitCanvas()
  touch()
}
function onPointerUp() {
  dragging = null
}
function setZoom(v) {
  if (!globalEdit.value || !wrapEl.value) return
  const el = wrapEl.value
  const cx = el.scrollLeft + el.clientWidth / 2
  const cy = el.scrollTop + el.clientHeight / 2
  const next = Math.max(0.35, Math.min(1.6, Math.round(v * 100) / 100))
  const ratio = next / zoom.value
  zoom.value = next
  nextTick(() => {
    el.scrollLeft = Math.max(0, cx * ratio - el.clientWidth / 2)
    el.scrollTop = Math.max(0, cy * ratio - el.clientHeight / 2)
  })
}
function onWheel(e) {
  if (!globalEdit.value || !wrapEl.value) return
  e.preventDefault()
  const el = wrapEl.value
  const rect = el.getBoundingClientRect()
  const px = e.clientX - rect.left + el.scrollLeft
  const py = e.clientY - rect.top + el.scrollTop
  const next = Math.max(0.35, Math.min(1.6, zoom.value * (e.deltaY < 0 ? 1.1 : 1 / 1.1)))
  const ratio = next / zoom.value
  zoom.value = next
  nextTick(() => {
    el.scrollLeft = Math.max(0, px * ratio - (e.clientX - rect.left))
    el.scrollTop = Math.max(0, py * ratio - (e.clientY - rect.top))
  })
}
function fitGlobal() {
  if (!globalEdit.value || !wrapEl.value || !draft.nodes.length) return
  const xs = draft.nodes.map(n => Number(n.x) || 0)
  const ys = draft.nodes.map(n => Number(n.y) || 0)
  const minX = Math.min(...xs), minY = Math.min(...ys)
  const maxX = Math.max(...xs)
  const contentW = Math.max(1, maxX + NODE_W - minX)
  const contentH = Math.max(1, Math.max(...ys) + NODE_H - minY)
  // 以实际挂载的属性浮层为准，避免进入全局编辑时 Vue 尚未渲染面板导致按全宽适配
  const hasPanel = !!document.querySelector('#skillGlobalNodePanel')
  const reserve = (hasPanel && wrapEl.value.clientWidth > 900) ? 316 : 48
  const availW = Math.max(240, wrapEl.value.clientWidth - reserve)
  const availH = Math.max(200, wrapEl.value.clientHeight - 40)
  // 按画布绝对右边界（含 minX 偏移）约束缩放，保证 scrollLeft=0 时也不越过属性浮层
  const fitW = availW - 16
  zoom.value = Math.max(0.35, Math.min(1.25, fitW / Math.max(1, maxX + NODE_W), availH / contentH))
  nextTick(() => {
    const el = wrapEl.value
    if (!el) return
    // 居中于未被右侧节点属性浮层遮挡的可用区，避免右侧节点被面板压住
    el.scrollLeft = Math.max(0, (minX + contentW / 2) * zoom.value - (el.clientWidth - reserve) / 2)
    el.scrollTop = Math.max(0, (minY + contentH / 2) * zoom.value - el.clientHeight / 2)
  })
}
function enterGlobal() {
  globalEdit.value = true
  linkFrom.value = ''
  nextTick(() => nextTick(fitGlobal))
}
function exitGlobal() {
  globalEdit.value = false
  zoom.value = 1
  linkFrom.value = ''
}
function onKeydown(e) {
  if (e.key !== 'Escape') return
  if (linkFrom.value) cancelLink()
  else if (globalEdit.value) exitGlobal()
}

async function save() {
  try {
    const res = await api.saveSkill({
      id: draft.id, name: draft.name, description: draft.description,
      keywords: draft.keywords, priority: draft.priority, enabled: draft.enabled,
      prompt: draft.prompt, nodes: draft.nodes, edges: draft.edges,
    })
    if (!res.ok) throw new Error((res.data && res.data.error) || res.status)
    showToast('技能编排已保存', 'ok')
    await load((res.data && res.data.skill && res.data.skill.id) || selectedId.value)
  } catch (e) {
    showToast('保存失败：' + e.message, 'err')
  }
}

async function deleteCurrent() {
  if (!draft.id || !window.confirm('删除技能「' + draft.name + '」？')) return
  try {
    const res = await api.deleteSkill(draft.id)
    if (!res.ok) throw new Error((res.data && res.data.error) || res.status)
    showToast('技能已删除', 'ok')
    await load('')
  } catch (e) {
    showToast('删除失败：' + e.message, 'err')
  }
}

async function runPreview() {
  try {
    preview.value = await api.previewSkill({
      id: draft.id, name: draft.name, description: draft.description,
      keywords: draft.keywords, priority: draft.priority, enabled: draft.enabled,
      prompt: draft.prompt, nodes: draft.nodes, edges: draft.edges,
    }, sampleInput.value)
  } catch (e) {
    showToast('试运行失败：' + e.message, 'err')
  }
}

function exportImage() {
  if (!draft.id || !draft.nodes.length) {
    showToast('当前没有可导出的编排', 'err')
    return
  }
  const cs = getComputedStyle(document.documentElement)
  const cv = (k, fb) => (cs.getPropertyValue(k) || '').trim() || fb
  const C = {
    primary: cv('--color-primary', '#3370ff'),
    success: cv('--color-success', '#2ea121'),
    warning: cv('--color-warning', '#ff8800'),
    text: cv('--color-text', '#1f2329'),
    sub: cv('--color-text-secondary', '#646a73'),
    mute: cv('--color-text-tertiary', '#8f959e'),
    line: cv('--color-border', '#dee0e3'),
    line2: cv('--color-border-light', '#eff0f1'),
    bg: cv('--color-bg', '#ffffff'),
    font: cv('--font-family', 'sans-serif'),
    mono: cv('--font-mono', 'monospace'),
  }
  const KIND_COLOR = { start: C.success, tool: C.primary, reason: C.warning, end: C.sub }
  const PAD = 28

  const measure = document.createElement('canvas').getContext('2d')
  measure.font = '12px ' + C.font
  const wrap = (text, maxW, maxLines, font) => {
    if (font) measure.font = font
    else measure.font = '12px ' + C.font
    const src = String(text || '').replace(/\s+/g, ' ').trim()
    if (!src) return []
    const lines = []
    let cur = ''
    for (let i = 0; i < src.length; i++) {
      const next = cur + src[i]
      if (measure.measureText(next).width > maxW && cur) {
        if (lines.length + 1 === maxLines) {
          let tail = next + src.slice(i + 1)
          while (tail.length > 1 && measure.measureText(tail + '…').width > maxW) tail = tail.slice(0, -1)
          lines.push(tail + '…')
          return lines
        }
        lines.push(cur)
        cur = src[i]
      } else cur = next
    }
    if (cur) lines.push(cur)
    return lines
  }
  const ellipsis = (text, maxW, font) => {
    if (font) measure.font = font
    const src = String(text || '')
    if (measure.measureText(src).width <= maxW) return src
    let s = src
    while (s.length > 1 && measure.measureText(s + '…').width > maxW) s = s.slice(0, -1)
    return s + '…'
  }
  const roundRect = (ctx, x, y, w, h, r) => {
    ctx.beginPath()
    ctx.moveTo(x + r, y)
    ctx.arcTo(x + w, y, x + w, y + h, r)
    ctx.arcTo(x + w, y + h, x, y + h, r)
    ctx.arcTo(x, y + h, x, y, r)
    ctx.arcTo(x, y, x + w, y, r)
    ctx.closePath()
  }

  const maxNx = Math.max(0, ...draft.nodes.map(n => Number(n.x) || 0))
  const maxNy = Math.max(0, ...draft.nodes.map(n => Number(n.y) || 0))
  let maxEdgeX = 0
  for (const e of draft.edges) {
    const a = nodeById(e.from), b = nodeById(e.to)
    if (!a || !b) continue
    const x1 = a.x + NODE_W, x2 = b.x
    maxEdgeX = Math.max(maxEdgeX, x1 + Math.max(36, Math.abs(x2 - x1) * 0.45))
  }
  const graphW = Math.max(760, maxNx + NODE_W + 40, maxEdgeX + 24)
  const graphH = Math.max(360, maxNy + NODE_H + 40)
  const W = PAD * 2 + graphW
  const textW = graphW - 140
  const descLines = wrap(draft.description, textW, 2)
  const promptLines = wrap(draft.prompt, textW, 2)
  const headH = 78 + (descLines.length ? 10 + descLines.length * 18 : 0)
    + (promptLines.length ? 10 + promptLines.length * 18 : 0) + 14
  const H = PAD + headH + graphH + PAD

  const scale = 2
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(W * scale)
  canvas.height = Math.round(H * scale)
  const ctx = canvas.getContext('2d')
  ctx.scale(scale, scale)

  ctx.fillStyle = C.bg
  ctx.fillRect(0, 0, W, H)

  ctx.fillStyle = C.text
  ctx.font = '600 20px ' + C.font
  ctx.textBaseline = 'middle'
  ctx.fillText(ellipsis(draft.name || '未命名技能', W - PAD * 2 - 120, ctx.font), PAD, PAD + 12)

  const badge = draft.enabled ? '启用' : '停用'
  ctx.font = '12px ' + C.font
  const badgeW = ctx.measureText(badge).width + 18
  roundRect(ctx, W - PAD - badgeW, PAD + 2, badgeW, 22, 11)
  ctx.fillStyle = draft.enabled ? '#e8f7e6' : '#f1f2f3'
  ctx.fill()
  ctx.fillStyle = draft.enabled ? C.success : C.mute
  ctx.fillText(badge, W - PAD - badgeW + 9, PAD + 13)

  const kw = (draft.keywords || []).join('、') || '无'
  ctx.fillStyle = C.mute
  ctx.font = '12px ' + C.mono
  ctx.fillText(ellipsis(draft.id + '  ·  关键词：' + kw + '  ·  优先级 ' + (draft.priority ?? 0)
    + '  ·  ' + draft.nodes.length + ' 节点 / ' + compiledTools.value.length + ' 工具', W - PAD * 2, ctx.font), PAD, PAD + 46)

  let y = PAD + 68
  ctx.strokeStyle = C.line2
  ctx.lineWidth = 1
  ctx.beginPath()
  ctx.moveTo(PAD, y)
  ctx.lineTo(W - PAD, y)
  ctx.stroke()
  y += 10

  ctx.font = '12px ' + C.font
  if (descLines.length) {
    ctx.fillStyle = C.mute
    ctx.fillText('说明', PAD, y + 9)
    ctx.fillStyle = C.sub
    descLines.forEach((ln, i) => ctx.fillText(ln, PAD + 40, y + 9 + i * 18))
    y += 10 + descLines.length * 18
  }
  if (promptLines.length) {
    ctx.fillStyle = C.mute
    ctx.fillText('要求', PAD, y + 9)
    ctx.fillStyle = C.sub
    promptLines.forEach((ln, i) => ctx.fillText(ln, PAD + 40, y + 9 + i * 18))
    y += 10 + promptLines.length * 18
  }

  const gx = PAD, gy = PAD + headH
  roundRect(ctx, gx, gy, graphW, graphH, 10)
  ctx.fillStyle = '#fafbfc'
  ctx.fill()
  ctx.strokeStyle = C.line2
  ctx.stroke()
  ctx.fillStyle = C.line
  for (let x = gx + 9; x < gx + graphW - 4; x += 18) {
    for (let z = gy + 9; z < gy + graphH - 4; z += 18) ctx.fillRect(x, z, 1, 1)
  }

  ctx.strokeStyle = C.primary
  ctx.lineWidth = 2
  for (const e of draft.edges) {
    const a = nodeById(e.from), b = nodeById(e.to)
    if (!a || !b) continue
    const x1 = gx + a.x + NODE_W, y1 = gy + a.y + NODE_H / 2
    const x2 = gx + b.x, y2 = gy + b.y + NODE_H / 2
    const dx = Math.max(36, Math.abs(x2 - x1) * 0.45)
    ctx.beginPath()
    ctx.moveTo(x1, y1)
    ctx.bezierCurveTo(x1 + dx, y1, x2 - dx, y2, x2, y2)
    ctx.stroke()
    ctx.fillStyle = C.primary
    ctx.beginPath()
    ctx.moveTo(x2, y2)
    ctx.lineTo(x2 - 9, y2 - 4.5)
    ctx.lineTo(x2 - 9, y2 + 4.5)
    ctx.closePath()
    ctx.fill()
  }

  for (const n of draft.nodes) {
    const nx = gx + n.x, ny = gy + n.y
    const accent = KIND_COLOR[n.type] || C.sub
    ctx.save()
    ctx.shadowColor = 'rgba(31,35,41,.08)'
    ctx.shadowBlur = 8
    ctx.shadowOffsetY = 2
    roundRect(ctx, nx, ny, NODE_W, NODE_H, 10)
    ctx.fillStyle = C.bg
    ctx.fill()
    ctx.restore()
    ctx.strokeStyle = C.line
    ctx.lineWidth = 1
    ctx.stroke()
    ctx.save()
    roundRect(ctx, nx, ny, NODE_W, NODE_H, 10)
    ctx.clip()
    ctx.fillStyle = accent
    ctx.fillRect(nx, ny, 3, NODE_H)
    ctx.restore()

    ctx.font = '11px ' + C.font
    ctx.fillStyle = C.mute
    ctx.fillText(typeLabel(n.type), nx + 12, ny + 19)
    ctx.font = '600 13px ' + C.font
    ctx.fillStyle = C.text
    ctx.fillText(ellipsis(n.name, NODE_W - 66, ctx.font), nx + 46, ny + 19)
    ctx.font = n.type === 'tool' ? '11px ' + C.mono : '11px ' + C.font
    ctx.fillStyle = n.type === 'tool' ? C.primary : C.sub
    const body = n.type === 'tool' ? (n.tool || '未选择工具') : (n.prompt || '未填写提示词')
    const lines = wrap(body, NODE_W - 24, 2, ctx.font)
    lines.forEach((ln, i) => ctx.fillText(ln, nx + 12, ny + 45 + i * 16))

    if (n.type !== 'start') {
      ctx.beginPath()
      ctx.arc(nx, ny + 34, 5, 0, Math.PI * 2)
      ctx.fillStyle = C.bg
      ctx.fill()
      ctx.strokeStyle = C.primary
      ctx.lineWidth = 2
      ctx.stroke()
    }
    if (n.type !== 'end') {
      ctx.beginPath()
      ctx.arc(nx + NODE_W, ny + 34, 5, 0, Math.PI * 2)
      ctx.fillStyle = C.bg
      ctx.fill()
      ctx.strokeStyle = C.primary
      ctx.lineWidth = 2
      ctx.stroke()
    }
  }

  try {
    const url = canvas.toDataURL('image/png')
    const a = document.createElement('a')
    a.href = url
    a.download = String(draft.name || draft.id).replace(/[\\/:*?"<>|]/g, '_') + '_编排图.png'
    document.body.appendChild(a)
    a.click()
    a.remove()
    showToast('编排图片已导出', 'ok')
  } catch (e) {
    showToast('导出图片失败：' + e.message, 'err')
  }
}

function onBarAction(key) {
  if (key === 'save') save()
  else if (key === 'global') enterGlobal()
}

onMounted(() => {
  window.addEventListener('pointermove', onPointerMove)
  window.addEventListener('pointerup', onPointerUp)
  window.addEventListener('keydown', onKeydown)
  load()
})
onBeforeUnmount(() => {
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  window.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.sk-layout{display:grid;grid-template-columns:240px minmax(0,1fr) 300px;gap:12px;flex:1;min-height:0}
.sk-side{background:var(--sidebar);border:1px solid var(--line);border-radius:var(--radius-lg);display:flex;flex-direction:column;min-height:0;overflow:hidden}
.sk-search{display:flex;gap:6px;padding:10px;border-bottom:1px solid var(--line2)}
.sk-list{flex:1;overflow:auto;padding:6px}
.sk-item{width:100%;text-align:left;border:1px solid transparent;background:transparent;border-radius:var(--radius);padding:8px 10px;cursor:pointer;display:flex;flex-direction:column;gap:4px}
.sk-item:hover{background:var(--color-bg-hover)}
.sk-item.active{background:var(--color-primary-bg);border-color:var(--color-primary)}
.sk-item-top{display:flex;align-items:center;gap:6px}
.sk-item-top b{font-size:var(--font-size-body);color:var(--color-text);font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sk-item.active .sk-item-top b{color:var(--color-primary)}
.sk-item-code{font-family:var(--mono);font-size:var(--font-size-caption);color:var(--color-text-tertiary)}
.sk-side-foot{display:flex;align-items:center;justify-content:space-between;gap:6px;padding:6px 8px;border-top:1px solid var(--line2);font-size:var(--font-size-caption);color:var(--color-text-tertiary)}
.sk-main{display:flex;flex-direction:column;gap:12px;min-width:0;min-height:0;overflow:auto}
.sk-meta,.sk-canvas-card{padding:12px 14px}
.sk-meta-grid{display:grid;grid-template-columns:1fr 1.3fr 90px auto;gap:10px;align-items:end;margin:8px 0}
.sk-switch{padding-bottom:7px}
.sk-meta .ui-field{display:flex;flex-direction:column;gap:4px;margin-bottom:8px;font-size:var(--font-size-aux);color:var(--color-text-secondary)}
.sk-canvas-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:10px}
.sk-canvas-head .ui-row-actions{flex-wrap:nowrap}
.sk-canvas-wrap{overflow:auto;border:1px solid var(--line2);border-radius:var(--radius);background:var(--color-bg-layout)}
.sk-canvas{position:relative;background-image:radial-gradient(var(--color-border) 1px,transparent 1px);background-size:18px 18px}
.sk-canvas.linking{cursor:crosshair}
.sk-edges{position:absolute;inset:0;pointer-events:none}
.sk-edge{fill:none;stroke:var(--color-primary);stroke-width:2}
.sk-edge-hit{fill:none;stroke:transparent;stroke-width:14;pointer-events:stroke;cursor:pointer}
.sk-edge-hit:hover + .sk-edge{stroke:var(--color-danger);stroke-width:3}
.sk-node{position:absolute;width:196px;height:82px;border:1px solid var(--line);border-radius:var(--radius-lg);background:var(--card);box-shadow:var(--shadow-card);padding:8px 10px;cursor:grab;user-select:none;display:flex;flex-direction:column;gap:6px}
.sk-node.selected{border-color:var(--color-primary);box-shadow:0 0 0 2px var(--color-primary-bg)}
.sk-node.start{border-left:3px solid var(--color-success)}
.sk-node.tool{border-left:3px solid var(--color-primary)}
.sk-node.reason{border-left:3px solid var(--color-warning)}
.sk-node.end{border-left:3px solid var(--color-text-secondary)}
.sk-node-head{display:flex;align-items:center;gap:6px;min-width:0}
.sk-node-kind{font-size:var(--font-size-caption);color:var(--color-text-tertiary);border:1px solid var(--line2);border-radius:var(--radius-sm);padding:1px 4px;flex:0 0 auto}
.sk-node-head b{font-size:var(--font-size-aux);color:var(--color-text);font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sk-node-body{font-size:var(--font-size-caption);color:var(--color-text-secondary);line-height:1.4;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.sk-node-tool{font-family:var(--mono);color:var(--color-primary)}
.sk-port{position:absolute;top:34px;width:12px;height:12px;border-radius:50%;background:var(--card);border:2px solid var(--color-primary)}
.sk-port-in{left:-7px}
.sk-port-out{right:-7px;cursor:crosshair}
.sk-port-out:hover{background:var(--color-primary)}
.sk-canvas-foot{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:8px;font-size:var(--font-size-caption);color:var(--color-text-tertiary)}
.sk-inspector{background:var(--sidebar);border:1px solid var(--line);border-radius:var(--radius-lg);padding:12px;display:flex;flex-direction:column;gap:12px;min-height:0;overflow:auto}
.sk-inspector .ui-card{padding:12px;border:1px solid var(--line2);border-radius:var(--radius);background:var(--card)}
.sk-inspector .ui-field{display:flex;flex-direction:column;gap:4px;margin-bottom:8px;font-size:var(--font-size-aux);color:var(--color-text-secondary)}
.sk-node-ops{margin-top:8px}
.sk-preview-actions{margin:8px 0}
.sk-preview{border-top:1px solid var(--line2);padding-top:8px;display:flex;flex-direction:column;gap:5px}
.sk-preview-line{font-size:var(--font-size-caption);color:var(--color-text-secondary);line-height:1.6}
.sk-preview-text{font-family:var(--mono);font-size:var(--font-size-caption);color:var(--color-text);background:var(--color-bg-layout);border:1px solid var(--line2);border-radius:var(--radius-sm);padding:8px;white-space:pre-wrap;word-break:break-word;max-height:220px;overflow:auto}
.sk-usage-sum{font-size:var(--font-size-aux);color:var(--color-text-secondary);margin-bottom:8px}
.sk-usage-sum b{color:var(--color-primary)}
.sk-usage-list{display:flex;flex-direction:column;gap:6px}
.sk-usage-item{border-top:1px solid var(--line2);padding-top:6px}
.sk-usage-time{font-size:var(--font-size-caption);font-family:var(--mono);color:var(--color-text-tertiary)}
.sk-usage-q{font-size:var(--font-size-caption);color:var(--color-text-secondary);line-height:1.5}
/* 全局编辑：画布铺满视口，收起三栏与基本信息，属性随选随出 */
.sk-global-mode .sk-side,.sk-global-mode .sk-meta,.sk-global-mode .sk-inspector,.sk-global-mode .view-scroll>.action-bar{display:none}
.sk-global-mode .view-scroll{padding:0;overflow:hidden}
.sk-canvas-card.sk-global{position:fixed;inset:0;z-index:320;margin:0;padding:0;border:0;border-radius:0;display:flex;flex-direction:column;background:var(--color-bg-layout)}
.sk-global-bar{flex:0 0 auto;display:flex;align-items:center;justify-content:space-between;gap:12px;height:48px;padding:0 16px;background:var(--card);border-bottom:1px solid var(--line2)}
.sk-global-name{min-width:0;font-size:var(--font-size-body);font-weight:600;color:var(--color-text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sk-global-ops,.sk-global-edit-ops{flex-wrap:nowrap}
.sk-global-edit-ops{padding-left:12px;border-left:1px solid var(--line2)}
.sk-global-zoom{font-family:var(--mono);font-size:var(--font-size-caption);color:var(--color-text-secondary);min-width:42px;text-align:center}
.sk-canvas-card.sk-global .sk-canvas-wrap{flex:1;min-height:0;border:0;border-radius:0}
.sk-stage{position:relative}
.sk-canvas-card.sk-global .sk-canvas{transform-origin:0 0}
.sk-canvas-card.sk-global .sk-canvas-wrap{cursor:grab}
.sk-canvas-card.sk-global .sk-canvas-wrap:active{cursor:grabbing}
.sk-global-panel{position:fixed;right:16px;top:64px;bottom:16px;width:280px;z-index:330;background:var(--card);border:1px solid var(--line);border-radius:var(--radius-lg);box-shadow:var(--shadow-pop);padding:12px;display:flex;flex-direction:column;overflow:auto}
.sk-global-panel .ui-field{display:flex;flex-direction:column;gap:4px;margin-bottom:8px;font-size:var(--font-size-aux);color:var(--color-text-secondary)}
</style>
