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
          <div class="tool-actions">
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="togglePanel(t.name)">测试接口</button>
          </div>
          <div class="testpanel" :class="{ open: openPanel === t.name }">
            <div class="arg" v-for="k in propNames(t)" :key="k">
              <label>{{ k }}{{ isRequired(t, k) ? ' *' : '' }}</label>
              <input class="ui-input" type="text" v-model="argValues[t.name + '.' + k]" :placeholder="t.parameters.properties[k].description || ''">
            </div>
            <button v-perm="'btn:tools:test'" class="ui-btn ui-btn-primary ui-btn-sm" @click="runTest(t)">运行测试</button>
            <div class="test-result" v-text="testResults[t.name] || ''"></div>
          </div>
        </div>
      </div></div>
      <Pager :page="store.toolPage" :pages="toolPages" :total="filtered.length" :size="store.toolSize"
        @page="onPage" @size="onSize" />
    </div>
  </section>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { store, can, markDirty, saveConfig, showToast } from '../../store'
import { api } from '../../api'
import Pager from '../../components/Pager.vue'
import FilterCard from '../../components/FilterCard.vue'
import ActionBar from '../../components/dash/ActionBar.vue'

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

function propNames(t) { return Object.keys((t.parameters && t.parameters.properties) || {}) }
function isRequired(t, k) { return ((t.parameters && t.parameters.required) || []).includes(k) }
function setCat(c) { store.filterCat = c; store.toolPage = 1 }
function reset() { store.search = ''; store.filterCat = '全部'; store.toolPage = 1 }
function onPage(pg) { store.toolPage = pg }
function onSize(sz) { store.toolSize = sz; store.toolPage = 1 }
function toggleTool(t, e) { t.enabled = e.target.checked; markDirty() }
function togglePanel(name) { openPanel.value = openPanel.value === name ? '' : name }
function onBarAction(key) { if (key === 'save') saveConfig() }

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
