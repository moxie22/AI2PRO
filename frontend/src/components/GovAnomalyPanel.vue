<template>
  <div class="ui-panel-stack">
    <div class="ui-card">
      <div class="ui-card-head">
        <div>
          <h3 class="ui-section-title">属性合理性检测</h3>
        </div>
        <div class="ui-row-actions">
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="loading" @click="load">刷新</button>
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="!exportList.length" @click="downloadExport">
            导出清单（{{ exportList.length }}）
          </button>
        </div>
      </div>

      <div class="ui-stats">
        <div class="ui-stat"><span class="ui-stat-label"><i class="ui-stat-dot danger"></i>待处理</span><div class="ui-stat-num">{{ stats.pending }}</div><div class="ui-stat-sub">检测出的异常项共 {{ stats.total }}</div></div>
        <div class="ui-stat"><span class="ui-stat-label"><i class="ui-stat-dot ok"></i>今日已修正</span><div class="ui-stat-num">{{ stats.todayFixed }}</div><div class="ui-stat-sub">累计已修正 {{ stats.fixed }}</div></div>
        <div class="ui-stat"><span class="ui-stat-label"><i class="ui-stat-dot"></i>今日误报</span><div class="ui-stat-num">{{ stats.todayFalsePositive || 0 }}</div><div class="ui-stat-sub">累计误报 {{ stats.falsePositive }}</div></div>
        <div class="ui-stat"><span class="ui-stat-label"><i class="ui-stat-dot ok"></i>建议采纳率</span><div class="ui-stat-num">{{ Math.round((stats.adoptRate || 0) * 100) }}%</div><div class="ui-stat-sub">已判定项中采纳建议占比</div></div>
        <div class="ui-stat"><span class="ui-stat-label"><i class="ui-stat-dot warn"></i>误报率</span><div class="ui-stat-num">{{ Math.round((stats.falsePositiveRate || 0) * 100) }}%</div><div class="ui-stat-sub">误报数 / 已判定数</div></div>
      </div>

      <div class="ui-filter-row">
        <input class="ui-input wide" v-model="q" placeholder="搜索商品编码 / 品名 / 属性 / 异常值" @keydown.enter="doSearch">
        <select class="ui-select" v-model="atype" @change="doSearch">
          <option value="all">全部异常类型</option>
          <option value="值范围">值范围</option>
          <option value="格式">格式</option>
          <option value="单位">单位</option>
          <option value="类目错配">类目错配</option>
        </select>
        <select class="ui-select" v-model="severity" @change="doSearch">
          <option value="all">全部严重度</option>
          <option value="高">高</option><option value="中">中</option><option value="低">低</option>
        </select>
        <select class="ui-select" v-model="status" @change="doSearch">
          <option value="all">全部处理状态</option>
          <option value="待处理">待处理</option>
          <option value="已修正">已修正</option>
          <option value="已标误报">已标误报</option>
        </select>
        <button class="ui-btn ui-btn-default ui-btn-sm" @click="doSearch">搜索</button>
      </div>

      <div class="ui-table-wrap">
        <DataTable>
          <thead>
            <tr>
              <th>商品</th>
              <th>标准类目</th>
              <th>异常类型 / 严重度</th>
              <th>异常属性</th>
              <th>当前值 → 建议值</th>
              <th>证据</th>
              <th>建议来源</th>
              <th>处理状态</th>
              <th style="width:220px">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.key">
              <td>
                <div class="ui-table-main">{{ r.name || r.id }}</div>
                <div class="ui-code">{{ r.id }}</div>
              </td>
              <td class="ui-code">{{ r.categoryName || '—' }}</td>
              <td>
                <div><span class="ui-tag ui-tag-pill danger ui-tag-red"><i></i>{{ r.type }}</span></div>
                <div class="ui-table-sub">{{ r.severity }}严重度</div>
              </td>
              <td>{{ r.attrName }}</td>
              <td>
                <div class="ui-code">{{ r.currentValue }}</div>
                <div>→ <b>{{ r.suggestValue }}</b></div>
              </td>
              <td class="ui-code" style="max-width:220px">{{ r.evidence }}</td>
              <td>{{ r.source }}</td>
              <td>
                <span class="ui-tag ui-tag-pill" :class="r.status === '已修正' ? 'ok' : (r.status === '已标误报' ? 'muted' : 'warn')"><i></i>{{ r.status }}</span>
                <div v-if="r.handledAt" class="ui-table-sub">{{ r.handledAt }}</div>
              </td>
              <td>
                <div v-if="r.status === '待处理'" class="ui-row-actions">
                  <button class="ui-link-btn" :disabled="acting" @click="adopt(r)">采纳建议</button>
                  <button class="ui-link-btn" :disabled="acting" @click="openFix(r)">填写修正值</button>
                  <button class="ui-link-btn danger" :disabled="acting" @click="falsePositive(r)">标记误报</button>
                  <button class="ui-link-btn" @click="toggleExport(r)">{{ isExported(r) ? '移出导出' : '加入导出' }}</button>
                </div>
                <div v-else class="ui-row-actions">
                  <span class="ui-sub">{{ r.note || '已处理' }}</span>
                  <button class="ui-link-btn" @click="toggleExport(r)">{{ isExported(r) ? '移出导出' : '加入导出' }}</button>
                </div>
              </td>
            </tr>
          </tbody>
        </DataTable>
        <div v-if="!loading && !items.length" class="ui-empty">
          {{ error || (stats.total === 0 ? '当前商品库未检测到异常（示例商品属性均合规）；导入含异常值商品后会自动按规则检出。' : '当前筛选下没有匹配的异常项，可调整异常类型 / 严重度 / 处理状态。') }}
        </div>
      </div>

      <div v-if="pageMeta.pages > 1" class="ui-pager">
        <span>共 {{ pageMeta.total }} 条</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
        <span>{{ page }} / {{ pageMeta.pages }}</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page >= pageMeta.pages" @click="goPage(page + 1)">下一页</button>
      </div>
    </div>

    <!-- 修正值弹窗 -->
    <ModalDialog :model-value="!!fixRow" title="填写修正值" :subtitle="`${fixRow?.name} / ${fixRow?.attrName}`" width="narrow" @update:model-value="fixRow = null">
            <div class="ui-alert" style="margin-bottom:10px">
              异常类型：<b>{{ fixRow.type }}</b> · 当前值：<b>{{ fixRow.currentValue }}</b><br>
              建议值：<b>{{ fixRow.suggestValue }}</b><br>
              证据：{{ fixRow.evidence }}
            </div>
            <input class="ui-input" style="width:100%" v-model="fixValue" placeholder="请输入修正后的属性值">
            <div v-if="fixRow.type === '类目错配'" class="ui-sub" style="margin-top:8px">类目错配修正会改挂标准类目，此处填写值不生效，仅确认改挂建议类目。</div>
            <div v-if="fixErr" class="ui-alert-error" style="margin-top:8px">{{ fixErr }}</div>
    
      <template #footer>
              <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="acting" @click="saveFix">{{ acting ? '保存中…' : '确认修正并回填' }}</button>
    
      </template>
    </ModalDialog>
  </div>
</template>

<script setup>
import DataTable from './DataTable.vue'
import { onMounted, ref } from 'vue'
import { store, showToast } from '../store'
import { api } from '../api'

const items = ref([])
const stats = ref({ pending: 0, fixed: 0, falsePositive: 0, todayFixed: 0, todayFalsePositive: 0, total: 0, adoptRate: 0, falsePositiveRate: 0 })
const pageMeta = ref({ page: 1, pages: 1, total: 0 })
const page = ref(1)
const q = ref('')
const atype = ref('all')
const severity = ref('all')
const status = ref('all')
const loading = ref(false)
const error = ref('')
const acting = ref(false)
const exportList = ref([])

async function load() {
  loading.value = true
  error.value = ''
  try {
    const d = await api.govAnomalies({
      q: q.value.trim(), type: atype.value, severity: severity.value, status: status.value,
      page: page.value, size: 10
    })
    items.value = d.items || []
    stats.value = d.stats || stats.value
    pageMeta.value = d.page || pageMeta.value
  } catch (e) {
    items.value = []
    error.value = '属性合理性检测加载失败：' + e.message
  } finally { loading.value = false }
}
function doSearch() { page.value = 1; load() }
function goPage(p) { page.value = p; load() }

async function act(r, action, value = '', okMsg = '已处理') {
  acting.value = true
  try {
    const res = await api.govAnomalyAction({ id: r.id, key: r.key, action, value })
    if (!res.ok) { showToast(res.data.error || '操作失败', 'err'); return false }
    showToast(okMsg, 'ok')
    await load()
    return true
  } catch (e) { showToast('操作失败：' + e.message, 'err'); return false }
  finally { acting.value = false }
}
function adopt(r) {
  return act(r, 'adopt', '', r.type === '类目错配' ? '已确认改挂建议类目' : '已采纳建议并回填')
}
function falsePositive(r) {
  return act(r, 'false_positive', '人工标记为误报', '已标记误报并留痕')
}
const fixRow = ref(null)
const fixValue = ref('')
const fixErr = ref('')
function openFix(r) {
  fixRow.value = r
  fixValue.value = r.suggestValue || ''
  fixErr.value = ''
}
async function saveFix() {
  if (fixRow.value.type !== '类目错配' && !fixValue.value.trim()) {
    fixErr.value = '请输入修正值'
    return
  }
  acting.value = true
  fixErr.value = ''
  try {
    const res = await api.govAnomalyAction({
      id: fixRow.value.id, key: fixRow.value.key, action: 'fix', value: fixValue.value.trim()
    })
    if (!res.ok) { fixErr.value = res.data.error || '修正失败'; return }
    showToast('已修正并回填', 'ok')
    fixRow.value = null
    await load()
  } catch (e) { fixErr.value = '修正失败：' + e.message }
  finally { acting.value = false }
}

// ---- 导出清单 ----
function isExported(r) { return exportList.value.some(x => x.key === r.key) }
function toggleExport(r) {
  if (isExported(r)) exportList.value = exportList.value.filter(x => x.key !== r.key)
  else exportList.value.push({ ...r })
}
function downloadExport() {
  const head = ['商品编码', '商品', '标准类目', '异常类型', '严重度', '异常属性', '当前值', '建议值', '证据', '建议来源', '处理状态']
  const esc = v => '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"'
  const lines = [head.map(esc).join(',')]
  exportList.value.forEach(r => {
    lines.push([r.id, r.name, r.categoryName, r.type, r.severity, r.attrName, r.currentValue,
      r.suggestValue, r.evidence, r.source, r.status].map(esc).join(','))
  })
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = '属性合理性检测异常清单.csv'
  a.click()
  URL.revokeObjectURL(a.href)
}

onMounted(load)
import ModalDialog from './ModalDialog.vue'
</script>