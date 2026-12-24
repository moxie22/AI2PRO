<template>
  <section class="view active" id="view-agents">
    <div class="ag-wrap">
      <ActionBar back back-label="返回工作台" back-view="overview" title="智能体管理"
        :actions="barActions" @action="onBarAction" />

      <div class="ag-main">
        <aside class="ag-side">
          <h4 class="ag-card-title">智能体列表</h4>
          <template v-if="agent">
            <div class="ag-agent active">
              <div class="ag-agent-name">{{ agent.name }}</div>
              <div class="ag-agent-id">{{ agent.id }}</div>
              <label class="ag-sw"><input type="checkbox" :checked="!!agent.enabled" @change="toggleAgent">启用</label>
            </div>
          </template>
          <div class="ag-panel ag-entries">
            <h4 class="ag-card-title">入口开关</h4>
            <button class="ui-btn ui-btn-default ui-btn-sm ag-entry-btn" @click="toggleEntry('chat')">{{ entryLabel('chat') }}</button>
            <button class="ui-btn ui-btn-default ui-btn-sm ag-entry-btn" @click="toggleEntry('go')">{{ entryLabel('go') }}</button>
          </div>
        </aside>

        <div v-if="agent" class="ag-content">
          <div class="ag-panel">
            <h4 class="ag-card-title">执行阶段</h4>
            <div class="ag-stages">
              <button v-for="s in stages" :key="s.code" class="ag-stage"
                :class="{ active: stage === s.code }" @click="stage = s.code">
                <span class="ag-stage-code">{{ s.code }}</span>
                <span class="ag-stage-name">{{ s.name }}</span>
                <span class="ag-stage-driver">{{ s.driver === 'model' ? '模型驱动' : '规则驱动' }}</span>
              </button>
            </div>
          </div>

          <template v-if="stage === 'S4'">
            <div class="ag-panel">
              <div class="ag-panel-head">
                <h4 class="ag-card-title">场景主提示词</h4>
                <div class="ag-tabs">
                  <button v-for="sc in sceneList" :key="sc.key" class="ag-tab"
                    :class="{ active: scene === sc.key }" @click="scene = sc.key">{{ sc.label }}</button>
                </div>
              </div>
              <div class="ag-params">
                <span>温度 {{ sceneCfg.temperature }}</span>
                <span>最大输出 {{ sceneCfg.max_tokens }}</span>
              </div>
              <textarea class="ag-prompt" rows="5" v-model="agent.main_prompts[scene]" @input="touch"
                placeholder="填写场景主提示词"></textarea>
              <div class="ag-foot-row">
                <button class="ui-btn ui-btn-text ui-btn-sm" @click="resetMainPrompt">恢复该场景默认</button>
                <span class="ag-muted">{{ (agent.main_prompts[scene] || '').length }} / 2000</span>
              </div>
            </div>

            <div class="ag-panel">
              <div class="ag-panel-head">
                <h4 class="ag-card-title">动态提示词注入</h4>
                <span class="ag-muted">按序号升序拼接 · {{ enabledCount }} 项启用</span>
              </div>
              <div class="ag-inj-list">
                <div v-for="it in sortedInjections" :key="it.id" class="ag-inj" :class="{ off: !it.enabled }">
                  <label class="ag-switch"><input type="checkbox" :checked="!!it.enabled" @change="e => toggleInj(it, e)"></label>
                  <div class="ag-inj-main">
                    <div class="ag-inj-title"><b>{{ it.name }}</b><span class="ag-code">{{ it.id }}</span>
                      <span v-if="it.source === 'custom'" class="ag-tag">已编辑</span></div>
                    <div class="ag-inj-meta">顺序 {{ it.order }} · {{ condLabel(it.condition) }} · {{ scopeLabel(it.scope) }}</div>
                  </div>
                  <div class="ag-inj-ops">
                    <button class="ui-btn ui-btn-default ui-btn-sm" @click="openInj(it)">编辑</button>
                    <button class="ui-btn ui-btn-text ui-btn-sm" @click="resetInj(it)">恢复默认</button>
                  </div>
                </div>
              </div>
            </div>

            <div class="ag-panel">
              <div class="ag-panel-head"><h4 class="ag-card-title">组装预览</h4></div>
              <div class="ag-preview-input">
                <textarea rows="2" v-model="sampleInput" placeholder="填写访客样例输入"></textarea>
                <button v-perm="'btn:agents:preview'" class="ui-btn ui-btn-primary ui-btn-sm" @click="runPreview">生成预览</button>
              </div>
              <div v-if="preview" class="ag-preview">
                <div class="ag-preview-left">
                  <div class="ag-pv-line">命中场景：{{ sceneLabel[preview.scene] || preview.scene }} · 意图：{{ preview.intent }}</div>
                  <div class="ag-pv-line">主提示词：{{ preview.main_prompt_id }}（{{ preview.main_prompt_chars }} 字）</div>
                  <div v-for="x in preview.injections" :key="x.id" class="ag-pv-line">
                    <span :class="x.triggered ? 'ag-hit' : 'ag-miss'">{{ x.triggered ? '命中' : '未命中' }}</span>
                    {{ nameById[x.id] || x.id }}<template v-if="x.reason"> · {{ reasonLabel(x.reason) }}</template>
                    <template v-if="x.triggered"> · {{ x.chars }} 字</template>
                  </div>
                  <div class="ag-pv-line">系统提示词共 {{ preview.system_chars }} 字<template v-if="preview.truncated"> · 已按上限截断</template></div>
                </div>
                <div class="ag-preview-right">
                  <pre class="ag-pv-text">{{ preview.system }}</pre>
                </div>
              </div>
            </div>
          </template>

          <div v-else class="ag-panel">
            <h4 class="ag-card-title">{{ currentStage.name }}</h4>
            <div class="ag-readonly">
              <div>驱动方式：{{ currentStage.driver === 'model' ? '模型驱动' : '规则驱动' }}</div>
              <div>提示词槽位：{{ currentStage.slots }}</div>
              <div>配置归属：客服配置</div>
            </div>
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="goto('service')">前往客服配置</button>
          </div>
        </div>
      </div>
    </div>

    <DrawerPanel v-model="drawer.open" :title="drawer.title" width="540px">
      <template v-if="editingInj">
        <div class="ag-dr-form">
          <label class="ag-dr-field">片段名称
            <input type="text" v-model="editingInj.name" @input="touch">
          </label>
          <label class="ag-dr-field">提示词正文
            <textarea rows="8" v-model="editingInj.content" @input="touch"></textarea>
          </label>
          <div class="ag-dr-field"><span>生效场景</span>
            <div class="ag-dr-checks">
              <label v-for="sc in sceneList" :key="sc.key" class="ag-dr-check">
                <input type="checkbox" :checked="editingInj.scope.includes(sc.key)"
                  @change="e => toggleScope(sc.key, e)">{{ sc.label }}
              </label>
            </div>
          </div>
          <label class="ag-dr-field">触发条件
            <select v-model="editingInj.condition" @change="touch">
              <option v-for="c in conditionList" :key="c.value" :value="c.value">{{ c.label }}</option>
              <option v-if="isToolCond(editingInj.condition)" :value="editingInj.condition">{{ editingInj.condition }}</option>
              <option v-if="isIntentCond(editingInj.condition)" :value="editingInj.condition">{{ editingInj.condition }}</option>
            </select>
          </label>
          <label class="ag-dr-field">组装顺序
            <input type="number" min="0" max="999" v-model.number="editingInj.order" @input="touch">
          </label>
          <div class="ag-dr-vars">可用变量：{{ (editingInj.vars || []).join('、') || '无' }}</div>
        </div>
      </template>
    </DrawerPanel>
  </section>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { store, can, markDirty, saveConfig, showToast } from '../../store'
import { api } from '../../api'
import ActionBar from '../../components/dash/ActionBar.vue'
import DrawerPanel from '../../components/dash/DrawerPanel.vue'

const sceneList = [
  { key: 'chitchat', label: '闲聊' },
  { key: 'query', label: '业务查询' },
  { key: 'clarify', label: '澄清' }
]
const sceneLabel = { chitchat: '闲聊', query: '业务查询', clarify: '澄清' }
const stages = [
  { code: 'S1', name: '输入预处理', driver: 'rule', slots: '无' },
  { code: 'S2', name: '识别', driver: 'rule', slots: '预留' },
  { code: 'S3', name: '路由', driver: 'rule', slots: '预留' },
  { code: 'S4', name: '场景执行', driver: 'model', slots: '三场景主提示词与动态注入片段' },
  { code: 'S5', name: '输出校验', driver: 'rule', slots: '无' }
]
const conditionList = [
  { value: 'always_in_scene', label: '命中生效场景时注入' },
  { value: 'kb_hits_not_empty', label: '知识库检索命中资料时注入' },
  { value: 'tool_schema_not_empty', label: '本轮存在可用工具时注入' },
  { value: 'tool_enabled:query_ontology', label: '启用商品品类工具时注入' },
  { value: 'tool_enabled:query_products', label: '启用商品查询工具时注入' },
  { value: 'has_attachments', label: '用户本轮附带文件时注入' }
]
const reasonLabel = {
  scene_not_matched: '场景不符', kb_hits_empty: '知识库无命中',
  tool_schema_empty: '无可用工具', tool_unavailable: '工具未启用',
  no_attachments: '无附件', intent_not_matched: '意图不符', truncated: '长度截断'
}
const condLabel = (c) => {
  const hit = conditionList.find(x => x.value === c)
  if (hit) return hit.label
  if (String(c).startsWith('tool_enabled:')) return '工具启用：' + c.split(':')[1]
  if (String(c).startsWith('intent_in:')) return '意图命中：' + c.split(':')[1]
  return c
}
const scopeLabel = (arr) => (arr || []).map(k => sceneLabel[k] || k).join('、') || '无'
const isToolCond = (c) => String(c).startsWith('tool_enabled:') &&
  !conditionList.some(x => x.value === c)
const isIntentCond = (c) => String(c).startsWith('intent_in:')

const agent = computed(() => store.cfg && store.cfg.agents && store.cfg.agents.customer_service)
const stage = ref('S4')
const scene = ref('query')
const currentStage = computed(() => stages.find(s => s.code === stage.value) || stages[3])
const sceneCfg = computed(() => ((store.cfg && store.cfg.scenes) || {})[scene.value] || {})
const sortedInjections = computed(() =>
  [...((agent.value && agent.value.injections) || [])]
    .sort((a, b) => (a.order || 0) - (b.order || 0) || String(a.id).localeCompare(String(b.id))))
const enabledCount = computed(() => sortedInjections.value.filter(x => x.enabled).length)
const nameById = computed(() =>
  Object.fromEntries(sortedInjections.value.map(x => [x.id, x.name || x.id])))
const barActions = computed(() => [
  { key: 'reset', label: '恢复默认', kind: 'secondary', icon: '↺' },
  ...(can('btn:agents:save') ? [{ key: 'save', label: '保存配置', kind: 'primary', icon: '✓' }] : [])
])
const entries = computed(() => (store.cfg && store.cfg.entries) || {})
function entryLabel(key) {
  const name = key === 'chat' ? '客服入口' : '围棋入口'
  return entries.value[key] === false ? '启动' + name : '关闭' + name
}
async function toggleEntry(key) {
  if (!store.cfg.entries) store.cfg.entries = { chat: true, go: true, pos: { chat: { x: 0, y: 0 }, go: { x: 0, y: 0 } } }
  store.cfg.entries[key] = store.cfg.entries[key] === false
  await saveConfig()
  showToast((key === 'chat' ? '客服入口' : '围棋入口') +
    (store.cfg.entries[key] ? '已启动' : '已关闭'), 'ok')
}

const drawer = reactive({ open: false, title: '' })
const editingInj = ref(null)
const sampleInput = ref('')
const preview = ref(null)

function touch() { markDirty() }
function goto(v) { window.dispatchEvent(new CustomEvent('cs-goto', { detail: v })) }
function onBarAction(key) {
  if (key === 'save') saveConfig()
  else if (key === 'reset') resetAll()
}
function toggleAgent(e) {
  agent.value.enabled = e.target.checked
  touch()
}
function toggleInj(item, e) {
  item.enabled = e.target.checked
  touch()
}
function openInj(item) {
  editingInj.value = item
  drawer.title = item.name
  drawer.open = true
}
function toggleScope(key, e) {
  const list = editingInj.value.scope || []
  const i = list.indexOf(key)
  if (e.target.checked && i < 0) list.push(key)
  if (!e.target.checked && i >= 0) list.splice(i, 1)
  touch()
}
async function defaults() { return api.agentDefaults() }
async function resetMainPrompt() {
  const d = await defaults()
  agent.value.main_prompts[scene.value] = d.main_prompts[scene.value]
  touch()
  showToast('已恢复默认，点击保存配置生效', 'ok')
}
async function resetInj(item) {
  const d = await defaults()
  const def = (d.injections || []).find(x => x.id === item.id)
  if (!def) return
  Object.assign(item, def)
  touch()
  showToast('已恢复默认，点击保存配置生效', 'ok')
}
async function resetAll() {
  const d = await defaults()
  Object.assign(agent.value, d)
  touch()
  preview.value = null
  showToast('已恢复默认，点击保存配置生效', 'ok')
}
async function runPreview() {
  const res = await api.agentPreview(
    { sample_input: sampleInput.value, agent: 'customer_service', draft: agent.value })
  if (!res.ok) {
    showToast('预览失败：' + (res.data.error || res.status) +
      (res.data.path ? ' · ' + res.data.path : ''), 'err')
    return
  }
  preview.value = res.data
}
</script>

<style scoped>
.ag-wrap{flex:1;min-height:0;display:flex;flex-direction:column;
  padding:var(--page-pad-top) var(--page-pad-x) var(--page-pad-bottom)}
.ag-main{display:flex;gap:12px;min-height:0;flex:1}
.ag-side{flex:0 0 210px;background:var(--color-bg);border:1px solid var(--color-border);
  border-radius:var(--radius-lg);padding:12px;box-shadow:var(--shadow-card);align-self:flex-start;
  max-height:100%;overflow:auto}
.ag-content{flex:1;min-width:0;display:flex;flex-direction:column;gap:12px;overflow:auto}
.ag-panel{background:var(--color-bg);border:1px solid var(--color-border);
  border-radius:var(--radius-lg);padding:12px;box-shadow:var(--shadow-card)}
.ag-card-title{font-size:var(--font-size-aux);font-weight:600;color:var(--color-text);
  line-height:1.4;margin:0 0 10px}
.ag-panel-head{display:flex;align-items:center;gap:12px;margin-bottom:10px}
.ag-panel-head .ag-card-title{margin:0}
.ag-agent{border:1px solid var(--color-border-light);border-radius:var(--radius);padding:10px;cursor:default}
.ag-agent.active{border-color:var(--color-primary);background:var(--color-bg-hover)}
.ag-agent-name{font-size:var(--font-size-aux);font-weight:600;color:var(--color-text)}
.ag-agent-id{font-size:var(--font-size-caption);color:var(--color-text-tertiary);margin:2px 0 8px}
.ag-sw,.ag-dr-check{display:inline-flex;align-items:center;gap:5px;font-size:var(--font-size-aux);
  color:var(--color-text-secondary)}
.ag-stages{display:flex;gap:8px;flex-wrap:wrap}
.ag-stage{display:flex;align-items:center;gap:6px;padding:7px 10px;border:1px solid var(--color-border);
  border-radius:var(--radius);background:var(--color-bg);cursor:pointer;font-size:var(--font-size-aux);
  color:var(--color-text-secondary)}
.ag-stage.active{border-color:var(--color-primary);color:var(--color-primary);background:var(--color-bg-hover)}
.ag-stage-code{font-family:var(--font-mono);font-weight:600}
.ag-stage-driver{font-size:var(--font-size-caption);color:var(--color-text-tertiary)}
.ag-tabs{display:flex;gap:4px}
.ag-tab{padding:5px 12px;border:1px solid var(--color-border);border-radius:var(--radius-sm);
  background:var(--color-bg);font-size:var(--font-size-aux);color:var(--color-text-secondary);cursor:pointer}
.ag-tab.active{border-color:var(--color-primary);color:var(--color-primary);background:var(--color-bg-hover)}
.ag-params{display:flex;gap:16px;font-size:var(--font-size-caption);color:var(--color-text-tertiary);margin-bottom:8px}
.ag-prompt,.ag-preview-input textarea,.ag-dr-field textarea,.ag-dr-field input,.ag-dr-field select{
  width:100%;padding:7px 9px;border:1px solid var(--color-border);border-radius:var(--radius-sm);
  font-size:var(--font-size-aux);color:var(--color-text);background:var(--color-bg);box-sizing:border-box}
.ag-foot-row{display:flex;align-items:center;justify-content:space-between;margin-top:6px}
.ag-muted{font-size:var(--font-size-caption);color:var(--color-text-tertiary)}
.ag-inj-list{display:flex;flex-direction:column;gap:6px}
.ag-inj{display:flex;align-items:center;gap:10px;padding:8px 10px;border:1px solid var(--color-border-light);
  border-radius:var(--radius)}
.ag-inj.off{opacity:.58}
.ag-inj-main{flex:1;min-width:0}
.ag-inj-title{display:flex;align-items:center;gap:8px;font-size:var(--font-size-aux);color:var(--color-text)}
.ag-code,.ag-tag{font-size:var(--font-size-caption);color:var(--color-text-tertiary);
  font-family:var(--font-mono)}
.ag-tag{border:1px solid var(--color-border);border-radius:var(--radius-sm);padding:0 5px}
.ag-inj-meta{font-size:var(--font-size-caption);color:var(--color-text-tertiary);margin-top:2px}
.ag-inj-ops{display:flex;gap:6px;flex:0 0 auto}
.ag-preview-input{display:flex;gap:8px;align-items:flex-start}
.ag-preview-input textarea{flex:1}
.ag-preview{display:flex;gap:12px;margin-top:10px;border-top:1px solid var(--color-border-light);padding-top:10px}
.ag-preview-left{flex:0 0 42%;min-width:0}
.ag-preview-right{flex:1;min-width:0}
.ag-pv-line{font-size:var(--font-size-caption);color:var(--color-text-secondary);line-height:1.7}
.ag-hit{color:var(--color-primary);font-weight:600;margin-right:4px}
.ag-miss{color:var(--color-text-tertiary);margin-right:4px}
.ag-pv-text{margin:0;padding:8px;border:1px solid var(--color-border-light);border-radius:var(--radius-sm);
  background:var(--color-bg-layout);font-size:var(--font-size-caption);color:var(--color-text);
  white-space:pre-wrap;word-break:break-word;max-height:260px;overflow:auto}
.ag-readonly{display:flex;flex-direction:column;gap:6px;font-size:var(--font-size-aux);
  color:var(--color-text-secondary);margin-bottom:10px}
.ag-dr-form{display:flex;flex-direction:column;gap:12px}
.ag-dr-field{display:flex;flex-direction:column;gap:5px;font-size:var(--font-size-aux);
  color:var(--color-text-secondary)}
.ag-dr-checks{display:flex;gap:14px}
.ag-dr-vars{font-size:var(--font-size-caption);color:var(--color-text-tertiary)}
.ag-entries{margin-top:12px;display:flex;flex-direction:column;gap:6px}
.ag-entry-btn{width:100%;text-align:center}
</style>
