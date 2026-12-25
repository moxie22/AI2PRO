<template>
  <section class="view" id="view-service">
    <div class="sv-wrap" :class="{ 'is-editing': editing }">
      <ActionBar back back-label="返回工作台" back-view="overview"
        title="客服配置"
        :actions="barActions" @action="onBarAction">
        <span v-if="editing" class="sv-editing">编辑中</span>
      </ActionBar>

      <div class="sv-canvas" ref="boardEl">
        <template v-if="editing">
          <span v-for="(x,i) in snap.v" :key="'v'+i" class="snap-line snap-v" :style="{ left: x + 'px' }"></span>
          <span v-for="(y,i) in snap.h" :key="'h'+i" class="snap-line snap-h" :style="{ top: y + 'px' }"></span>
        </template>

        <!-- 基础参数 -->
        <ConfigControl title="基础参数" :pos="pos.basic"
          :dragging="dragging === 'basic'" :editing="editing"
          @move="e => onPointerDown(e,'basic','move')" @resize="e => onPointerDown(e,'basic','resize')">
          <div class="f-grid">
            <label>客服名称<input v-model="cfg.bot_name" @input="touch" placeholder="产品咨询客服"></label>
            <label>欢迎语<input v-model="cfg.welcome" @input="touch" placeholder="你好，有什么可以帮你？"></label>
            <label>模型<input v-model="cfg.model" @input="touch" placeholder="deepseek-chat"></label>
            <label>全局温度 {{ cfg.temperature }}<input type="range" min="0" max="2" step="0.1" v-model.number="cfg.temperature" @input="touch"></label>
            <label>最大输出<input type="number" min="1" max="4000" v-model.number="cfg.max_tokens" @input="touch"></label>
          </div>
        </ConfigControl>

        <!-- 场景参数 -->
        <ConfigControl title="场景参数" :pos="pos.scenes"
          :dragging="dragging === 'scenes'" :editing="editing"
          @move="e => onPointerDown(e,'scenes','move')" @resize="e => onPointerDown(e,'scenes','resize')">
          <div v-for="key in ['chitchat','query','clarify']" :key="key" class="scene-block">
            <b>{{ sceneLabel[key] }}</b>
            <div class="f-grid">
              <label>温度 <input type="number" min="0" max="2" step="0.1" v-model.number="scenes[key].temperature" @input="touch"></label>
              <label>最大输出 <input type="number" min="1" max="4000" v-model.number="scenes[key].max_tokens" @input="touch"></label>
              <template v-if="key === 'clarify'">
                <label>选项数 <input type="number" min="2" max="5" v-model.number="scenes[key].options_count" @input="touch"></label>
                <label>最大轮数 <input type="number" min="1" max="5" v-model.number="scenes[key].max_rounds" @input="touch"></label>
              </template>
            </div>
          </div>
        </ConfigControl>

        <!-- 预处理器 -->
        <ConfigControl title="预处理器" :pos="pos.pre"
          :dragging="dragging === 'pre'" :editing="editing"
          @move="e => onPointerDown(e,'pre','move')" @resize="e => onPointerDown(e,'pre','resize')">
          <label class="sw"><input type="checkbox" v-model="pre.enabled" @change="touch">启用预处理</label>
          <div class="f-grid">
            <label class="sw"><input type="checkbox" v-model="pre.normalize_width" @change="touch">全半角归一化</label>
            <label class="sw"><input type="checkbox" v-model="pre.normalize_space" @change="touch">空白归一化</label>
          </div>
          <div class="dict-field">
            <div class="df-head"><span>纠错词典 <em>{{ (pre.corrections||[]).length }} 条</em></span>
              <button class="mini" title="编辑纠错词典" @click="openDrawer('corrections')">＋</button></div>
            <div class="df-summary" :title="dictSummary(pre.corrections,'from','to')" @click="openDrawer('corrections')">{{ dictSummary(pre.corrections,'from','to') }}</div>
          </div>
          <div class="dict-field">
            <div class="df-head"><span>别名映射 <em>{{ (pre.aliases||[]).length }} 条</em></span>
              <button class="mini" title="编辑别名映射" @click="openDrawer('aliases')">＋</button></div>
            <div class="df-summary" :title="dictSummary(pre.aliases,'from','to')" @click="openDrawer('aliases')">{{ dictSummary(pre.aliases,'from','to') }}</div>
          </div>
        </ConfigControl>

        <!-- 实体识别器（业务实体） -->
        <ConfigControl title="实体识别器" :pos="pos.ent"
          :dragging="dragging === 'ent'" :editing="editing"
          @move="e => onPointerDown(e,'ent','move')" @resize="e => onPointerDown(e,'ent','resize')">
          <label class="sw"><input type="checkbox" v-model="ent.enabled" @change="touch">启用业务实体识别</label>
          <label class="full">实体类型（逗号分隔）<input v-model="entTypes" @input="syncEntTypes" placeholder="brand,category,product_id,city,date,phone,price,email,id_card"></label>
          <div class="dict-field">
            <div class="df-head"><span>词典条目 <em>{{ (ent.dict||[]).length }} 条</em></span>
              <button class="mini" title="编辑词典条目" @click="openDrawer('dict')">＋</button></div>
            <div class="df-summary" :title="dictSummary(ent.dict,'value','type')" @click="openDrawer('dict')">{{ dictSummary(ent.dict,'value','type') }}</div>
          </div>
          <div class="dict-field">
            <div class="df-head"><span>正则规则 <em>{{ (ent.regex||[]).length }} 条</em></span>
              <button class="mini" title="编辑正则规则" @click="openDrawer('regex')">＋</button></div>
            <div class="df-summary" :title="dictSummary(ent.regex,'pattern','type')" @click="openDrawer('regex')">{{ dictSummary(ent.regex,'pattern','type') }}</div>
          </div>
        </ConfigControl>

        <!-- 意图分类器 -->
        <ConfigControl title="意图分类器" :pos="pos.intent"
          :dragging="dragging === 'intent'" :editing="editing"
          @move="e => onPointerDown(e,'intent','move')" @resize="e => onPointerDown(e,'intent','resize')">
          <label class="sw"><input type="checkbox" v-model="clf.enabled" @change="touch">启用意图分类</label>
          <label class="full">置信度阈值 {{ clf.threshold }}<input type="range" min="0" max="1" step="0.05" v-model.number="clf.threshold" @input="touch"></label>
          <div class="dict-field">
            <div class="df-head"><span>意图列表 <em>{{ (clf.intents||[]).length }} 个</em></span>
              <button class="mini" title="编辑意图列表" @click="openDrawer('intents')">＋</button></div>
            <div class="df-summary" :title="intentSummary" @click="openDrawer('intents')">{{ intentSummary }}</div>
          </div>
        </ConfigControl>

        <!-- 命名实体识别系统（通用命名实体） -->
        <ConfigControl title="命名实体识别系统" :pos="pos.ner"
          :dragging="dragging === 'ner'" :editing="editing"
          @move="e => onPointerDown(e,'ner','move')" @resize="e => onPointerDown(e,'ner','resize')">
          <label class="sw"><input type="checkbox" v-model="ner.enabled" @change="touch">启用 NER</label>
          <label class="full">实体类型（逗号分隔）<input v-model="nerTypes" @input="syncNerTypes" placeholder="person,organization,location,time,number"></label>
          <label class="full">识别提示词<textarea rows="2" v-model="ner.prompt" @input="touch"></textarea></label>
          <div class="dict-field">
            <div class="df-head"><span>类型关键词映射 <em>{{ (ner.type_map||[]).length }} 条</em></span>
              <button class="mini" title="编辑类型关键词映射" @click="openDrawer('type_map')">＋</button></div>
            <div class="df-summary" :title="dictSummary(ner.type_map,'type','keywordsText')" @click="openDrawer('type_map')">{{ dictSummary(ner.type_map,'type','keywordsText') }}</div>
          </div>
        </ConfigControl>
      </div>
    </div>

    <DrawerPanel v-model="drawer.open" :title="drawer.title">
      <template v-if="drawer.key === 'intents'">
        <div v-for="(r,i) in clf.intents" :key="i" class="dr-row">
          <div class="dr-row-head"><b>意图 {{ i+1 }}</b><button class="ui-btn ui-btn-danger ui-btn-sm" @click="delRow(clf.intents,i)">删除</button></div>
          <div class="dr-grid">
            <label>意图名<input v-model="r.name" @input="touch" placeholder="如 product_query"></label>
            <label>路由场景<select v-model="r.scene" @change="touch"><option value="chitchat">闲聊</option><option value="query">业务查询</option><option value="clarify">澄清</option></select></label>
            <label>优先级<input type="number" v-model.number="r.priority" @input="touch"></label>
            <label class="dr-sw"><input type="checkbox" v-model="r.enabled" @change="touch">启用</label>
          </div>
          <label class="dr-full">描述<input v-model="r.description" @input="touch" placeholder="这个意图解决什么"></label>
          <label class="dr-full">示例词（逗号分隔）<input :value="examplesText[i]" @input="syncExamples(r,i,$event)" placeholder="你好,在吗,谢谢"></label>
        </div>
        <button v-perm="'btn:service:intent'" class="ui-btn ui-btn-secondary ui-btn-sm" @click="addIntent">＋ 新增意图</button>
      </template>
      <template v-else-if="drawer.rows">
        <div v-for="(r,i) in drawer.rows" :key="i" class="dr-row">
          <div class="dr-row-head"><b>{{ drawer.title }} {{ i+1 }}</b><button class="ui-btn ui-btn-danger ui-btn-sm" @click="delRow(drawer.rows,i)">删除</button></div>
          <div class="dr-grid">
            <label v-for="f in drawer.fields" :key="f.k">{{ f.label }}
              <input v-if="!f.options" v-model="r[f.k]" @input="drawerInput(r,f)" :placeholder="f.ph || ''">
              <select v-else v-model="r[f.k]" @change="touch"><option v-for="op in f.options" :key="op" :value="op">{{ op }}</option></select>
            </label>
          </div>
        </div>
        <button class="ui-btn ui-btn-secondary ui-btn-sm" @click="addDrawerRow">＋ 新增一行</button>
      </template>
    </DrawerPanel>
  </section>
</template>

<script setup>
import { computed, reactive, ref, onMounted, watch } from 'vue'
import { store, can, markDirty, saveConfig, showToast } from '../../store'
import ConfigControl from '../../components/dash/ConfigControl.vue'
import ActionBar from '../../components/dash/ActionBar.vue'
import DrawerPanel from '../../components/dash/DrawerPanel.vue'
import { useDragResize } from '../../composables/useDragResize'

const cfg = computed(() => store.cfg)
const editing = ref(false)
const boardEl = ref(null)
const sceneLabel = { chitchat: 'A 闲聊', query: 'B 业务查询', clarify: 'C 澄清' }

/* 内置默认值：线上曾把空数组/空对象存进配置，导致场景参数与意图列表显示为空。
   这里做前端兜底，保证控件始终有可调整的默认值。 */
const SCENE_DEFAULTS = {
  chitchat: { temperature: 2.0, max_tokens: 800, prompt: '你在和客户闲聊，语气自然、亲切、拟人，回答简短。' },
  query: { temperature: 0.3, max_tokens: 800, prompt: '你是一名产品咨询客服，只依据检索到的资料回答，资料外的内容说明不确定。' },
  clarify: { temperature: 0.3, max_tokens: 400, options_count: 4, max_rounds: 3, prompt: '用户表达不够明确，请用一句话澄清他的需求；只提供当前工具能力能够完成的可点击选项。' }
}
const INTENT_DEFAULTS = [
  { name: 'chitchat', scene: 'chitchat', description: '问候、寒暄、感谢、闲聊', examples: ['你好', '在吗', '谢谢', 'hi', '早上好', '你是谁'], priority: 1, enabled: true },
  { name: 'product_query', scene: 'query', description: '查询商品、品牌、品类、规格、价格', examples: ['商品', '产品', '品牌', '价格', '规格', '型号', '推荐', '多少钱'], priority: 5, enabled: true },
  { name: 'knowledge_query', scene: 'query', description: '查询业务知识、文档、知识库', examples: ['知识', '文档', '政策', '流程', '怎么', '为什么', '资料'], priority: 4, enabled: true },
  { name: 'clarify', scene: 'clarify', description: '表达含糊、指代不明、需要澄清', examples: ['那个', '这个怎么样', '帮我查一下', '嗯', '不确定'], priority: 2, enabled: true }
]

// 默认布局：按用户调整的三列结构固化（左：基础参数+场景参数；中：预处理+实体识别；右：意图分类器+NER）
const defaults = {
  basic:  { x: 0, y: 0, w: 31.999999999999996, h: 22.28834362447338 },
  scenes: { x: 0, y: 22.070446657212862, w: 31.999999999999996, h: 77.92955334278713 },
  pre:    { x: 31.667435145778587, y: 0, w: 33.22863410851364, h: 53.030886554781496 },
  ent:    { x: 31.667435145778587, y: 52.51851083927637, w: 33.22863410851365, h: 47.48148916072363 },
  ner:    { x: 64.52655143398644, y: 35.28707441253407, w: 35.47344856601356, h: 64.71292558746593 },
  intent: { x: 64.52655143398644, y: 0, w: 35.47344856601356, h: 35.28707441253407 }
}
const minSize = { w: 18, h: 16 }
const { layout, dragging, snap, setBoard, loadLayout, resetLayout, shouldSuppressClick, onPointerDown: doPointer } =
  useDragResize('service-config')
const pos = computed(() => layout)

function onPointerDown(e, id, mode) { doPointer(e, id, mode, minSize) }
function toggleEdit() { editing.value = !editing.value }
function resetAll() { resetLayout(defaults) }
function touch() { markDirty() }
function goto(v) { window.dispatchEvent(new CustomEvent('cs-goto', { detail: v })) }

// 配置对象引用（loadAll 后才有值），缺省结构兜底
function ensure(key) {
  if (!cfg.value[key] || typeof cfg.value[key] !== 'object') cfg.value[key] = {}
  return cfg.value[key]
}
const scenes = computed(() => ensure('scenes'))
const pre = computed(() => ensure('preprocessor'))
const ent = computed(() => ensure('entity_recognizer'))
const clf = computed(() => ensure('intent_classifier'))
const ner = computed(() => ensure('ner'))

// 场景对象兜底：缺场景或缺字段时用内置默认值补齐（问题4：场景参数要有默认值）
watch(scenes, (s) => {
  ;['chitchat', 'query', 'clarify'].forEach(k => {
    const d = SCENE_DEFAULTS[k]
    if (!s[k]) s[k] = { ...d }
    else Object.keys(d).forEach(f => {
      if (s[k][f] === undefined || s[k][f] === null || s[k][f] === '') s[k][f] = d[f]
    })
  })
}, { immediate: true, deep: true })

const entTypes = ref('')
const nerTypes = ref('')
const examplesText = reactive({})
function syncEntTypes() { ent.value.types = entTypes.value.split(',').map(x => x.trim()).filter(Boolean); touch() }
function syncNerTypes() { ner.value.types = nerTypes.value.split(',').map(x => x.trim()).filter(Boolean); touch() }
function syncAliases(r) { r.aliases = String(r.aliasesText || '').split(',').map(x => x.trim()).filter(Boolean); touch() }
function syncNerKeywords(r) { r.keywords = String(r.keywordsText || '').split(',').map(x => x.trim()).filter(Boolean); touch() }
function syncExamples(r, i, e) {
  const val = e ? e.target.value : examplesText[i]
  if (e) examplesText[i] = val
  r.examples = String(val || '').split(',').map(x => x.trim()).filter(Boolean)
  touch()
}
function addRow(obj, key, tpl) {
  if (!Array.isArray(obj[key])) obj[key] = []
  obj[key].push(JSON.parse(JSON.stringify(tpl)))
  touch()
}
function delRow(arr, i) { if (Array.isArray(arr)) { arr.splice(i, 1); touch() } }

function hydrateText() {
  entTypes.value = (ent.value.types || []).join(',')
  nerTypes.value = (ner.value.types || []).join(',')
  ;(ent.value.dict || []).forEach(r => { r.aliasesText = (r.aliases || []).join(',') })
  ;(ner.value.type_map || []).forEach(r => { r.keywordsText = (r.keywords || []).join(',') })
  // 意图列表兜底：线上存了空数组时用内置默认补齐
  if (!Array.isArray(clf.value.intents) || !clf.value.intents.length) {
    clf.value.intents = JSON.parse(JSON.stringify(INTENT_DEFAULTS))
  }
  ;(clf.value.intents || []).forEach((r, i) => { examplesText[i] = (r.examples || []).join(',') })
}

/* ---------- 字典抽屉编辑 ---------- */
const DRAWER_TITLES = {
  corrections: '纠错词典', aliases: '别名映射', dict: '词典条目', regex: '正则规则',
  type_map: '类型关键词映射', intents: '意图列表'
}
const drawer = reactive({ open: false, key: '', title: '', sub: '', rows: null, fields: [] })
function openDrawer(key) {
  drawer.key = key
  drawer.title = DRAWER_TITLES[key] || key
  if (key === 'intents') { drawer.rows = null; drawer.fields = [] }
  else if (key === 'corrections' || key === 'aliases') {
    drawer.rows = key === 'corrections' ? (pre.value.corrections || (pre.value.corrections = [])) : (pre.value.aliases || (pre.value.aliases = []))
    drawer.fields = [{ k: 'from', label: key === 'corrections' ? '错误写法' : '别名' }, { k: 'to', label: key === 'corrections' ? '正确写法' : '标准词' }]
  } else if (key === 'dict') {
    drawer.rows = ent.value.dict || (ent.value.dict = [])
    drawer.fields = [{ k: 'value', label: '标准值' }, { k: 'type', label: '类型' }, { k: 'aliasesText', label: '别名(逗号分隔)' }, { k: 'intent', label: '关联意图' }]
  } else if (key === 'regex') {
    drawer.rows = ent.value.regex || (ent.value.regex = [])
    drawer.fields = [{ k: 'pattern', label: '正则表达式' }, { k: 'type', label: '类型' }]
  } else if (key === 'type_map') {
    drawer.rows = ner.value.type_map || (ner.value.type_map = [])
    drawer.fields = [{ k: 'type', label: '类型' }, { k: 'keywordsText', label: '关键词(逗号分隔)' }]
  }
  drawer.open = true
}
function drawerInput(row, f) {
  if (f.k === 'aliasesText') syncAliases(row)
  else if (f.k === 'keywordsText') syncNerKeywords(row)
  else touch()
}
function addDrawerRow() {
  const tpl = { corrections: { from: '', to: '' }, aliases: { from: '', to: '' },
    dict: { value: '', type: 'brand', aliases: [], aliasesText: '', intent: '' },
    regex: { pattern: '', type: 'product_id' }, type_map: { type: '', keywords: [], keywordsText: '' } }
  if (Array.isArray(drawer.rows)) drawer.rows.push(JSON.parse(JSON.stringify(tpl[drawer.key] || {})))
  touch()
}
function addIntent() {
  if (!Array.isArray(clf.value.intents)) clf.value.intents = []
  clf.value.intents.push({ name: '', scene: 'query', description: '', examples: [], priority: 3, enabled: true })
  examplesText[clf.value.intents.length - 1] = ''
  touch()
}
function dictSummary(rows, k1, k2) {
  const arr = rows || []
  if (!arr.length) return '未配置，点＋新增'
  return arr.map(r => [r[k1], r[k2]].filter(Boolean).join('→')).join('  ·  ')
}
const intentSummary = computed(() => {
  const arr = clf.value.intents || []
  if (!arr.length) return '未配置，点＋新增'
  return arr.map(r => (r.name || '未命名') + '(' + sceneLabel[r.scene] + ')').join('  ·  ')
})

/* ---------- 标准按钮栏 ---------- */
// 布局类操作（恢复默认布局）仅在编辑态出现；保存配置是业务数据保存，与布局编辑无关，常显
const barActions = computed(() => {
  const acts = [
    { key: 'conversations', label: '对话管理', kind: 'other', icon: '▤' },
    { key: 'agents', label: '提示词维护', kind: 'other', icon: '✎' },
    { key: 'edit', label: editing.value ? '完成编辑' : '编辑布局', kind: 'secondary', icon: '⠿' }
  ]
  if (can('btn:service:save')) acts.splice(2, 0, { key: 'save', label: '保存配置', kind: 'primary', icon: '✓' })
  if (editing.value) acts.push({ key: 'reset', label: '恢复默认布局', kind: 'danger-plain', icon: '↺' })
  return acts
})
function onBarAction(key) {
  if (key === 'conversations') goto('conversations')
  else if (key === 'agents') goto('agents')
  else if (key === 'save') saveConfig()
  else if (key === 'edit') editing.value = !editing.value
  else if (key === 'reset') { resetAll(); showToast('已恢复默认布局', 'ok') }
}

// 旧默认布局坐标（026 初版），用于迁移：用户此前看到的是这份默认，替换为新默认；
// 用户真实拖拽过的自定义布局不在此列，予以保留。
const OLD_DEFAULTS = {
  basic:  { x: 0,  y: 0,  w: 34, h: 34 },
  scenes: { x: 34, y: 0,  w: 33, h: 48 },
  pre:    { x: 67, y: 0,  w: 33, h: 48 },
  ent:    { x: 0,  y: 34, w: 34, h: 66 },
  intent: { x: 34, y: 48, w: 33, h: 52 },
  ner:    { x: 67, y: 48, w: 33, h: 52 }
}
function migrateOldLayout() {
  try {
    const key = 'dash:layout:service-config'
    const raw = localStorage.getItem(key)
    if (!raw) return
    const saved = JSON.parse(raw)
    const ids = Object.keys(OLD_DEFAULTS)
    // 每一项都与旧默认完全一致 → 判定为从未自定义，清掉让新默认生效
    const isOldDefault = ids.every(id => saved[id] &&
      ['x', 'y', 'w', 'h'].every(k => Math.abs(saved[id][k] - OLD_DEFAULTS[id][k]) < 0.01))
    if (isOldDefault) localStorage.removeItem(key)
  } catch (e) {}
}

onMounted(() => {
  setBoard(boardEl.value)
  migrateOldLayout()
  loadLayout(defaults)
  hydrateText()
})
watch(() => store.cfg, () => hydrateText(), { deep: true })
</script>

<style scoped>
.sv-wrap{height:100%;display:flex;flex-direction:column;min-height:0;padding:var(--page-pad-top) var(--page-pad-x) var(--page-pad-bottom)}
.sv-editing{font-size:var(--font-size-aux);color:var(--color-primary)}
/* 画布左右外扩 6px，抵消 ConfigControl 的 CTRL_GAP，使 x=0 的卡片左边缘与页面内容左边界（对话管理筛选卡片）对齐 */
.sv-canvas{flex:1;min-height:0;position:relative;overflow:hidden;background:var(--color-bg-layout);border-radius:var(--radius);margin:0 -6px}
.snap-line{position:absolute;background:var(--color-primary);opacity:.5;pointer-events:none;z-index:9}
.snap-v{top:0;bottom:0;width:1px}.snap-h{left:0;right:0;height:1px}
.f-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:6px 10px}
.f-grid label,.full{display:flex;flex-direction:column;gap:3px;font-size:var(--font-size-aux);color:var(--color-text-secondary);min-width:0}
.f-grid input,.full input,.full textarea,.row input,.row select,.intent-row input{width:100%;padding:4px 7px;border:1px solid var(--color-border);
  border-radius:var(--radius-sm);font-size:var(--font-size-aux);color:var(--color-text);background:var(--color-bg);min-width:0}
.full{margin-top:6px}
.sw{flex-direction:row!important;align-items:center;gap:5px!important}
.sw input{width:auto!important}
.scene-block{padding:6px 0;border-bottom:1px solid var(--color-border-light)}
.scene-block b{font-size:var(--font-size-aux);color:var(--color-primary)}
.tbl-title{display:flex;align-items:center;gap:6px;margin:7px 0 4px;font-size:var(--font-size-aux);font-weight:600;color:var(--color-text-secondary)}
.mini{width:20px;height:20px;padding:0;border:1px solid var(--color-border);border-radius:var(--radius-sm);
  background:var(--color-bg);color:var(--color-text-secondary);cursor:pointer;line-height:1}
.mini:hover{border-color:var(--color-primary);color:var(--color-primary)}
.rows{display:flex;flex-direction:column;gap:4px}
.row{display:flex;align-items:center;gap:5px}
.row.wrap{flex-wrap:wrap}
.row.wrap input{flex:1 1 40%}
.intent-row{padding:5px;border:1px solid var(--color-border-light);border-radius:var(--radius-sm)}
/* 字典一行摘要：点击打开抽屉编辑 */
.dict-field{margin:7px 0;border:1px solid var(--color-border-light);border-radius:var(--radius-sm);overflow:hidden}
.df-head{display:flex;align-items:center;justify-content:space-between;padding:4px 7px;background:var(--color-bg-layout);
  font-size:var(--font-size-aux);font-weight:600;color:var(--color-text-secondary)}
.df-head em{font-style:normal;font-weight:400;color:var(--color-text-tertiary);margin-left:4px}
.df-summary{padding:5px 7px;font-size:var(--font-size-aux);color:var(--color-text);cursor:pointer;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.df-summary:hover{color:var(--color-primary);background:var(--color-bg-hover)}
/* 抽屉内编辑行 */
.dr-row{padding:10px 12px;margin-bottom:10px;border:1px solid var(--color-border-light);border-radius:var(--radius);background:var(--color-bg)}
.dr-row-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:8px}
.dr-row-head b{font-size:var(--font-size-aux);color:var(--color-primary)}
.dr-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}
.dr-grid label,.dr-full{display:flex;flex-direction:column;gap:3px;font-size:var(--font-size-aux);color:var(--color-text-secondary)}
.dr-full{margin-top:8px}
.dr-sw{flex-direction:row!important;align-items:center;gap:6px!important}
.dr-sw input{width:auto!important}
</style>
