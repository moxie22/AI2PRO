<template>
  <section class="view active" id="view-tools">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="工具中心"
        :actions="can('btn:tools:save') ? [{ key: 'save', label: '保存配置', kind: 'primary', icon: '✓' }] : []" @action="onBarAction" />
      <FilterCard title="筛选条件">
        <input type="text" id="toolSearch" class="ui-input grow" v-model="store.search" placeholder="搜索工具名 / 说明 / 来源">
    <div class="ui-chips" id="catChips">
      <button v-for="c in cats" :key="c" class="ui-chip" :class="{ active: store.filterCat === c }" @click="setCat(c)">{{ c }}</button>
        </div>
        <button class="ui-btn ui-btn-other ui-btn-sm" @click="reset">重置</button>
      </FilterCard>
      <div class="list-scroll"><div class="toolgrid" id="toolGrid">
        <div class="tool" v-for="t in pageTools" :key="t.name" :class="{ off: !t.enabled }">
          <div class="tool-head">
            <span class="tool-name">{{ t.name }}</span>
            <span class="ui-tag ui-tag-blue">{{ t.category }}</span>
            <span class="ui-tag ui-tag-gray">{{ t.source }}</span>
            <label class="ui-switch"><input type="checkbox" :checked="!!t.enabled" @change="toggleTool(t, $event)">启用</label>
          </div>
          <div class="tool-desc">{{ t.description }}</div>
          <div class="tool-params">参数：{{ propNames(t).length ? propNames(t).join(', ') : '无' }}</div>
          <div class="testpanel" :class="{ open: openPanel === t.name }">
            <div class="arg" v-for="k in propNames(t)" :key="k">
              <label>{{ k }}{{ isRequired(t, k) ? ' *' : '' }}</label>
              <input class="ui-input" type="text" v-model="argValues[t.name + '.' + k]" :placeholder="t.parameters.properties[k].description || ''">
            </div>
            <button v-perm="'btn:tools:test'" class="ui-btn ui-btn-primary ui-btn-sm" @click="runTest(t)">运行测试</button>
            <div class="test-result" v-text="testResults[t.name] || ''"></div>
          </div>
          <div class="tool-actions" :id="'toolUsage_' + t.name">
            <span class="tool-calls">累计调用 <b>{{ t.call_count || 0 }}</b> 次</span>
            <div class="ui-row-actions">
              <button class="ui-btn ui-btn-default ui-btn-sm" @click="openUsage(t.name)">调用记录</button>
              <button class="ui-btn ui-btn-default ui-btn-sm" @click="togglePanel(t.name)">测试接口</button>
            </div>
          </div>
        </div>
      </div></div>
      <Pager :page="store.toolPage" :pages="toolPages" :total="filtered.length" :size="store.toolSize"
        @page="onPage" @size="onSize" />
    </div>

    <DrawerPanel :model-value="!!usageName" @update:model-value="closeUsage"
      :title="'调用记录 · ' + usageName" width="640px">
      <div id="toolUsageDrawer" class="tu-wrap">
        <div class="tu-scope">
          累计调用 <b>{{ usageTotal }}</b> 次 · 统计口径：客服对话与视频提取智能体实际触发的工具调用，按 chat_log.tool_calls 与智能体调用累计
        </div>
        <div v-if="usageLoading" class="ui-alert">加载中…</div>
        <div v-else-if="!usageRecords.length" class="ui-empty-card">暂无调用记录</div>
        <div v-else class="tu-list">
          <article v-for="(r, idx) in usageRecords" :key="(r.id || 0) + '-' + r.time + '-' + idx" class="tu-item">
            <div class="tu-head">
              <span class="tu-time">{{ r.time }}</span>
              <span class="ui-tag" :class="r.ok ? 'ui-tag-green' : 'ui-tag-red'">{{ r.ok ? '成功' : '失败' }}</span>
              <span class="tu-meta">访客 {{ r.visitor_id || '—' }} · 会话 {{ r.session_id ? r.session_id.slice(0, 8) : '—' }}</span>
            </div>
            <div class="tu-q">提问：{{ r.question || '—' }}</div>
            <div class="tu-params">参数：{{ fmtJson(r.params) }}</div>
            <div v-if="r.error" class="tu-error">错误：{{ r.error }}</div>
            <div v-else class="tu-result">结果：{{ r.result_summary || '—' }}</div>
          </article>
        </div>
      </div>
    </DrawerPanel>
  </section>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { store, can, markDirty, saveConfig, showToast } from '../../store'
import { api } from '../../api'
import Pager from '../../components/Pager.vue'
import FilterCard from '../../components/FilterCard.vue'
import ActionBar from '../../components/dash/ActionBar.vue'
import DrawerPanel from '../../components/dash/DrawerPanel.vue'

const cats = computed(() => ['全部'].concat(Array.from(new Set(store.tools.map(t => t.category)))))
const filtered = computed(() => {
  const kw = String(store.search || '').trim().toLowerCase()
  return store.tools.filter(t => {
    if (store.filterCat !== '全部' && t.category !== store.filterCat) return false
    if (kw && !(t.name + ' ' + t.description + ' ' + t.source).toLowerCase().includes(kw)) return false
    return true
  })
})
const toolPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / store.toolSize)))
const pageTools = computed(() => {
  const start = (store.toolPage - 1) * store.toolSize
  return filtered.value.slice(start, start + store.toolSize)
})

const openPanel = ref('')
const argValues = reactive({})
const testResults = reactive({})
const usageName = ref('')
const usageRecords = ref([])
const usageTotal = ref(0)
const usageLoading = ref(false)

function propNames(t) { return Object.keys((t.parameters && t.parameters.properties) || {}) }
function isRequired(t, k) { return ((t.parameters && t.parameters.required) || []).includes(k) }
function setCat(c) { store.filterCat = c; store.toolPage = 1 }
function reset() { store.search = ''; store.filterCat = '全部'; store.toolPage = 1 }
function onPage(pg) { store.toolPage = pg }
function onSize(sz) { store.toolSize = sz; store.toolPage = 1 }
function toggleTool(t, e) { t.enabled = e.target.checked; markDirty() }
function togglePanel(name) { openPanel.value = openPanel.value === name ? '' : name }
function onBarAction(key) { if (key === 'save') saveConfig() }
function fmtJson(v) { try { return JSON.stringify(v || {}) } catch (e) { return String(v || '') } }
function closeUsage() { usageName.value = '' }
async function openUsage(name) {
  usageName.value = name
  usageRecords.value = []
  usageTotal.value = 0
  usageLoading.value = true
  try {
    const res = await api.toolUsage(name, 50)
    usageRecords.value = Array.isArray(res && res.records) ? res.records : []
    usageTotal.value = Number(res && res.total_calls) || 0
  } catch (e) {
    usageRecords.value = []
  } finally {
    usageLoading.value = false
  }
}

async function runTest(t) {
  const params = {}
  propNames(t).forEach(k => {
    const v = String(argValues[t.name + '.' + k] || '').trim()
    if (!v) return
    const type = t.parameters.properties[k].type || 'string'
    params[k] = (type === 'integer' || type === 'number') ? Number(v) : v
  })
  testResults[t.name] = '运行中…'
  try {
    const res = await api.toolTest(t.name, params)
    const body = res.data || {}
    if (body.ok) {
      const payload = body.data !== undefined ? body.data : Object.fromEntries(
        Object.entries(body).filter(([key]) => key !== 'ok')
      )
      testResults[t.name] = JSON.stringify(payload, null, 2)
    } else {
      testResults[t.name] = '失败：' + (body.error || res.status)
    }
  } catch (e) {
    testResults[t.name] = '失败：' + e.message
  }
}
</script>

<style scoped>
.tool-actions{margin-top:auto;padding-top:10px;border-top:1px solid var(--line2);display:flex;align-items:center;gap:8px;flex:0 0 auto}
.tool-actions .ui-row-actions{margin-left:auto}
.tool-calls{font-size:var(--font-size-aux);color:var(--color-text-secondary)}
.tool-calls b{color:var(--brand);font-weight:600}
.tu-wrap{display:flex;flex-direction:column;gap:12px}
.tu-scope{font-size:var(--font-size-aux);color:var(--color-text-secondary);background:var(--card2);border:1px solid var(--line2);border-radius:6px;padding:8px 10px;line-height:1.6}
.tu-scope b{color:var(--brand)}
.tu-list{display:flex;flex-direction:column;gap:10px}
.tu-item{border:1px solid var(--line2);border-radius:8px;padding:10px 12px;background:var(--card)}
.tu-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px}
.tu-time{font-family:var(--mono);font-size:var(--font-size-caption);color:var(--txt)}
.tu-meta{margin-left:auto;font-size:var(--font-size-caption);color:var(--dim)}
.tu-q,.tu-params,.tu-result,.tu-error{font-size:var(--font-size-aux);line-height:1.6;color:var(--color-text-secondary);word-break:break-word}
.tu-error{color:var(--err)}
.tu-params,.tu-result{font-family:var(--mono);font-size:var(--font-size-caption)}
</style>
