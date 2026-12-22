<template>
  <div class="gt-panel">
    <div class="gt-card">
      <div class="gt-head">
        <div>
          <h3 class="gt-title">属性专项治理</h3>
          <div class="gt-sub">按本体属性标准检查已挂类目商品：直采（已有标准属性）/ 归一（名称或枚举归一）/ AI 兜底（模型补缺）/ 未补缺；支持人工补录（来源记人工）、批量采纳、重跑 AI 补缺与导出。</div>
        </div>
        <div class="gt-actions">
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="loading" @click="load">刷新</button>
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="!items.length" @click="exportCsv">导出当前页 CSV</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="acting || !adoptableRows.length" @click="adoptPage">
            {{ acting ? '处理中…' : '批量采纳当前页（' + adoptableRows.length + '）' }}
          </button>
        </div>
      </div>

      <div class="gt-stats">
        <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot primary"></i>属性记录</span><div class="gt-stat-num">{{ stats.records }}</div><div class="gt-stat-sub">已挂类目商品 {{ stats.boundProducts }} 件</div></div>
        <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot ok"></i>已补全</span><div class="gt-stat-num">{{ stats.filled }}</div><div class="gt-stat-sub">直采 + 归一 + AI</div></div>
        <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot"></i>直采</span><div class="gt-stat-num">{{ stats.direct }}</div><div class="gt-stat-sub">已有属性名值一致</div></div>
        <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot"></i>归一</span><div class="gt-stat-num">{{ stats.normalized }}</div><div class="gt-stat-sub">规则/别名归一</div></div>
        <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot"></i>AI 兜底</span><div class="gt-stat-num">{{ stats.ai }}</div><div class="gt-stat-sub">模型补缺</div></div>
        <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot danger"></i>未补缺</span><div class="gt-stat-num">{{ stats.missing }}</div><div class="gt-stat-sub">待补录/丢弃</div></div>
      </div>

      <div v-if="!loading && stats.boundProducts === 0" class="gt-note" style="margin-top:10px">
        <b>还没有已挂本体标准类目的商品。</b>属性专项治理依赖商品先绑到本体类目：可到「单品治理」或「类目专项治理」完成挂类目后，再来本页按标准补全属性。当前本体标准库品类数：{{ knownCategories }}。
      </div>

      <div class="gt-filter">
        <input class="gt-input wide" v-model="q" placeholder="搜索商品编码 / 品名 / 属性名 / 属性值" @keydown.enter="doSearch">
        <select class="gt-select" v-model="route" @change="doSearch">
          <option value="all">全部处理路数</option>
          <option value="直采">直采</option>
          <option value="归一">归一</option>
          <option value="AI兜底">AI 兜底</option>
          <option value="未补缺">未补缺</option>
        </select>
        <select class="gt-select" v-model="source" @change="doSearch">
          <option value="all">全部来源</option>
          <option value="直采">直采</option>
          <option value="归一">归一</option>
          <option value="规则">规则</option>
          <option value="AI预填">AI 预填</option>
          <option value="人工">人工</option>
          <option value="未补缺">未补缺</option>
        </select>
        <button class="ui-btn ui-btn-default ui-btn-sm" @click="doSearch">搜索</button>
      </div>

      <div class="gt-table-wrap">
        <table class="gt-table">
          <thead>
            <tr>
              <th>商品编码 / 商品</th>
              <th>标准类目</th>
              <th>属性名</th>
              <th>原始值</th>
              <th>标准值</th>
              <th>处理路数</th>
              <th>来源</th>
              <th>置信度</th>
              <th>批次 / 时间</th>
              <th style="width:170px">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id + r.attrName">
              <td>
                <div class="gt-cell-main">{{ r.name || '—' }}</div>
                <div class="gt-code">{{ r.id }}</div>
              </td>
              <td class="gt-cell-muted">{{ r.categoryPath || r.categoryName || '—' }}</td>
              <td>{{ r.attrName }}</td>
              <td class="gt-cell-muted">{{ r.rawValue || '—' }}</td>
              <td>
                <span v-if="r.standardValue">{{ r.standardValue }}</span>
                <span v-else class="gt-cell-muted">—</span>
              </td>
              <td><span class="gt-pill" :class="routeClass(r.route)"><i></i>{{ r.route }}</span></td>
              <td>{{ r.source }}</td>
              <td class="gt-code">{{ r.confidence ? Math.round(r.confidence * 100) + '%' : '—' }}</td>
              <td>
                <div>实时</div>
                <div class="gt-cell-sub">{{ r.updatedAt || '—' }}</div>
              </td>
              <td>
                <div class="gt-actions">
                  <button v-if="r.standardValue && r.source !== '人工'" class="gt-link-btn" :disabled="acting" @click="adoptRow(r)">采纳</button>
                  <button class="gt-link-btn" :disabled="acting" @click="openFill(r)">{{ r.route === '未补缺' ? '人工补录' : '修正值' }}</button>
                  <button v-if="r.route === '未补缺'" class="gt-link-btn" :disabled="acting || rerunning === r.id + r.attrName" @click="rerunAi(r)">重跑AI</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="!loading && !items.length" class="gt-empty">
          {{ error || (stats.boundProducts === 0 ? '当前没有可治理的已挂类目商品。' : '当前筛选下没有属性记录。') }}
        </div>
      </div>

      <div v-if="pageMeta.pages > 1" class="gt-pager">
        <span>共 {{ pageMeta.total }} 条</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
        <span>{{ page }} / {{ pageMeta.pages }}</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page >= pageMeta.pages" @click="goPage(page + 1)">下一页</button>
      </div>
    </div>

    <!-- 补录 / 修正弹窗 -->
    <div v-if="fillRow" class="gt-modal-mask" @click.self="fillRow = null">
      <div class="gt-modal narrow">
        <div class="gt-modal-head">
          <div><b>{{ fillRow.route === '未补缺' ? '人工补录属性' : '修正属性值' }}</b><span class="gt-sub"> · {{ fillRow.name }} / {{ fillRow.attrName }}</span></div>
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="fillRow = null">关闭</button>
        </div>
        <div class="gt-modal-body">
          <div class="gt-note" style="margin-bottom:10px">
            商品编码：<b>{{ fillRow.id }}</b> · 标准属性：<b>{{ fillRow.attrName }}</b> · 当前值：{{ fillRow.standardValue || fillRow.rawValue || '未补缺' }}<br>
            人工补录/修正后来源记为「人工」，成本归属人工操作；若该值不再可信需丢弃，可在「属性合理性检测」中标记误报留痕。
          </div>
          <input class="gt-input" style="width:100%" v-model="fillValue" :placeholder="'请输入标准' + fillRow.attrName + '值'">
          <div v-if="fillErr" class="gt-error" style="margin-top:8px">{{ fillErr }}</div>
        </div>
        <div class="gt-modal-foot">
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="fillRow = null">取消</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="acting" @click="saveFill">{{ acting ? '保存中…' : '保存并回填' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { store, showToast } from '../store'
import { api } from '../api'

const items = ref([])
const stats = ref({ records: 0, filled: 0, direct: 0, normalized: 0, ai: 0, missing: 0, boundProducts: 0 })
const pageMeta = ref({ page: 1, pages: 1, total: 0 })
const knownCategories = ref(0)
const page = ref(1)
const q = ref('')
const route = ref('all')
const source = ref('all')
const loading = ref(false)
const error = ref('')
const acting = ref(false)
const rerunning = ref('')

const adoptableRows = computed(() => items.value.filter(r => r.standardValue && r.route !== '未补缺'))

function routeClass(r) {
  if (r === '直采') return 'ok'
  if (r === '归一') return 'info'
  if (r === 'AI兜底') return 'warn'
  return 'danger'
}
function requireToken() {
  if (!store.token.trim()) { showToast('请先在右上角填写管理口令', 'err'); return '' }
  return store.token.trim()
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const d = await api.govAttrs({
      q: q.value.trim(), route: route.value, source: source.value, page: page.value, size: 15
    })
    items.value = d.items || []
    stats.value = d.stats || stats.value
    knownCategories.value = d.knownCategories || 0
    pageMeta.value = d.page || pageMeta.value
  } catch (e) {
    items.value = []
    error.value = '属性专项治理加载失败：' + e.message
  } finally { loading.value = false }
}
function doSearch() { page.value = 1; load() }
function goPage(p) { page.value = p; load() }

async function adoptRow(r) {
  const token = requireToken()
  if (!token) return
  acting.value = true
  try {
    const res = await api.governanceApply([{
      id: r.id, attrs: [{ name: r.attrName, value: r.standardValue, source: r.route === 'AI兜底' ? 'llm' : 'rule' }]
    }], token)
    if (!res.ok) { showToast(res.data.error || '采纳失败', 'err'); return }
    showToast('已采纳：' + r.attrName + ' = ' + r.standardValue, 'ok')
    await load()
  } catch (e) { showToast('采纳失败：' + e.message, 'err') }
  finally { acting.value = false }
}
async function adoptPage() {
  const token = requireToken()
  if (!token) return
  acting.value = true
  try {
    const payload = adoptableRows.value.map(r => ({
      id: r.id, attrs: [{ name: r.attrName, value: r.standardValue, source: r.route === 'AI兜底' ? 'llm' : 'rule' }]
    }))
    const res = await api.governanceApply(payload, token)
    if (!res.ok) { showToast(res.data.error || '批量采纳失败', 'err'); return }
    showToast('已批量采纳 ' + (res.data.updated || 0) + ' 件商品属性', 'ok')
    await load()
  } catch (e) { showToast('批量采纳失败：' + e.message, 'err') }
  finally { acting.value = false }
}
async function rerunAi(r) {
  const token = requireToken()
  if (!token) return
  rerunning.value = r.id + r.attrName
  try {
    const res = await api.govAttrRerunAi(r.id, r.attrName, token)
    if (!res.ok) { showToast(res.data.error || '重跑 AI 失败', 'err'); return }
    showToast('AI 已补全：' + r.attrName + ' = ' + res.data.value, 'ok')
    await load()
  } catch (e) { showToast('重跑 AI 失败：' + e.message, 'err') }
  finally { rerunning.value = '' }
}

// ---- 补录 / 修正 ----
const fillRow = ref(null)
const fillValue = ref('')
const fillErr = ref('')
function openFill(r) {
  fillRow.value = r
  fillValue.value = r.standardValue || ''
  fillErr.value = ''
}
async function saveFill() {
  const token = requireToken()
  if (!token) return
  const val = fillValue.value.trim()
  if (!val) { fillErr.value = '请输入属性值'; return }
  acting.value = true
  fillErr.value = ''
  try {
    const res = await api.govAttrFill(fillRow.value.id, fillRow.value.attrName, val, token)
    if (!res.ok) { fillErr.value = res.data.error || '保存失败'; return }
    showToast('已保存并回填，来源记为人工', 'ok')
    fillRow.value = null
    await load()
  } catch (e) { fillErr.value = '保存失败：' + e.message }
  finally { acting.value = false }
}

function exportCsv() {
  const head = ['商品编码', '商品', '标准类目', '属性名', '原始值', '标准值', '处理路数', '来源', '置信度', '批次', '时间']
  const esc = v => '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"'
  const lines = [head.map(esc).join(',')]
  items.value.forEach(r => {
    lines.push([r.id, r.name, r.categoryPath || r.categoryName, r.attrName, r.rawValue, r.standardValue,
      r.route, r.source, r.confidence, '实时', r.updatedAt].map(esc).join(','))
  })
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = '属性专项治理明细.csv'
  a.click()
  URL.revokeObjectURL(a.href)
}

onMounted(load)
</script>