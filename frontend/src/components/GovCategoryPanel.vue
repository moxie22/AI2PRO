<template>
  <div class="ui-panel-stack">
    <div class="ui-card">
      <div class="ui-card-head">
        <div>
          <h3 class="ui-section-title">类目专项治理</h3>
        </div>
        <div class="ui-row-actions">
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="loading" @click="load">刷新</button>
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="acting || !stats.unreviewed" @click="autoAcceptAll">自动采纳高置信度</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="acting || !pendingCommitCount" @click="commitAll">
            {{ acting ? '处理中…' : '批量提交（' + pendingCommitCount + '）' }}
          </button>
        </div>
      </div>

      <div v-if="ontologyCount <= 1" class="ui-alert" style="margin-top:10px">
        <b>提示：</b>本体标准库当前只有 {{ ontologyCount }} 个品类（示例数据），所以候选置信度普遍偏低、多落在「疑似错挂」。补齐 <code>selfhosted/data/ontology.json</code> 的标准品类后，推荐与自动采纳会按真实标准生效。
      </div>

      <div class="ui-stats">
        <button class="ui-stat clickable" :class="{ active: bucket === 'all' }" @click="setBucket('all')">
          <span class="ui-stat-label"><i class="ui-stat-dot primary"></i>纳入治理候选</span>
          <div class="ui-stat-num">{{ stats.total }}</div><div class="ui-stat-sub">有类目推荐结果的商品</div>
        </button>
        <button class="ui-stat clickable" :class="{ active: bucket === 'auto' }" @click="setBucket('auto')">
          <span class="ui-stat-label"><i class="ui-stat-dot ok"></i>自动采纳</span>
          <div class="ui-stat-num">{{ stats.auto }}</div><div class="ui-stat-sub">置信度 ≥ 85%</div>
        </button>
        <button class="ui-stat clickable" :class="{ active: bucket === 'pending' }" @click="setBucket('pending')">
          <span class="ui-stat-label"><i class="ui-stat-dot warn"></i>待确认</span>
          <div class="ui-stat-num">{{ stats.pending }}</div><div class="ui-stat-sub">置信度 50%–85%</div>
        </button>
        <button class="ui-stat clickable" :class="{ active: bucket === 'suspected' }" @click="setBucket('suspected')">
          <span class="ui-stat-label"><i class="ui-stat-dot danger"></i>疑似错挂</span>
          <div class="ui-stat-num">{{ stats.suspected }}</div><div class="ui-stat-sub">置信度 &lt; 50%</div>
        </button>
        <div class="ui-stat">
          <span class="ui-stat-label"><i class="ui-stat-dot"></i>待提交 / 已提交</span>
          <div class="ui-stat-num">{{ pendingCommitCount }} / {{ stats.committed }}</div>
          <div class="ui-stat-sub">已驳回 {{ stats.rejected }} 条</div>
        </div>
      </div>

      <div class="ui-filter-row">
        <input class="ui-input wide" v-model="q" placeholder="搜索商品编码 / 品名 / 原类目 / 目标类目" @keydown.enter="doSearch">
        <select class="ui-select" v-model="review" @change="doSearch">
          <option value="all">全部审核状态</option>
          <option value="unreviewed">未审核人工项</option>
          <option value="pending_commit">已采纳待提交</option>
          <option value="committed">已提交</option>
          <option value="rejected">已驳回</option>
        </select>
        <button class="ui-btn ui-btn-default ui-btn-sm" @click="doSearch">搜索</button>
      </div>

      <div class="ui-table-wrap">
        <DataTable>
          <thead>
            <tr>
              <th>商品</th>
              <th>原类目</th>
              <th>目标标准类目</th>
              <th>置信度</th>
              <th>推荐依据</th>
              <th>分类</th>
              <th>审核状态</th>
              <th style="width:200px">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id">
              <td>
                <div class="ui-table-main">{{ r.name || r.id }}</div>
                <div class="ui-code">{{ r.id }}</div>
              </td>
              <td class="ui-code">{{ r.currentPath || r.currentCategory || '—' }}</td>
              <td>
                <div class="ui-table-main">{{ r.targetName || '—' }}</div>
                <div class="ui-table-sub">{{ r.targetPath }}</div>
              </td>
              <td><span class="ui-tag ui-tag-pill" :class="r.confidence >= 0.85 ? 'ok' : (r.confidence >= 0.5 ? 'warn' : 'muted')">{{ Math.round((r.confidence || 0) * 100) }}%</span></td>
              <td class="ui-code">{{ r.reason }}</td>
              <td><span class="ui-tag ui-tag-pill" :class="bucketClass(r.bucket)"><i></i>{{ r.bucketLabel }}</span></td>
              <td><span class="ui-tag ui-tag-pill" :class="statusClass(r.status)"><i></i>{{ r.status }}</span></td>
              <td>
                <div class="ui-row-actions">
                  <button v-if="r.decision !== 'accepted' && r.decision !== 'override' && !r.committed" class="ui-link-btn" :disabled="acting" @click="reviewRow(r, 'accepted')">采纳建议</button>
                  <button v-if="r.decision !== 'rejected' && !r.committed" class="ui-link-btn" :disabled="acting" @click="reviewRow(r, 'rejected')">驳回</button>
                  <button v-if="!r.committed" class="ui-link-btn" :disabled="acting" @click="openOverride(r)">改判</button>
                  <button v-if="r.decision && !r.committed" class="ui-link-btn" :disabled="acting" @click="reviewRow(r, 'reset')">撤销</button>
                  <span v-if="r.committed" class="ui-sub">已落库</span>
                </div>
              </td>
            </tr>
          </tbody>
        </DataTable>
        <div v-if="!loading && !items.length" class="ui-empty">
          {{ error || '当前筛选下没有类目候选。可调整分类或审核状态，或先补齐本体标准品类的名称/同义词/术语。' }}
        </div>
      </div>

      <div v-if="pageMeta.pages > 1" class="ui-pager">
        <span>共 {{ pageMeta.total }} 条</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
        <span>{{ page }} / {{ pageMeta.pages }}</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page >= pageMeta.pages" @click="goPage(page + 1)">下一页</button>
      </div>
    </div>

    <!-- 改判弹窗 -->
    <ModalDialog :model-value="!!overrideRow" title="改判标准类目" :subtitle="`${overrideRow?.name || overrideRow?.id}`" width="narrow" @update:model-value="overrideRow = null">
            <div class="ui-alert" style="margin-bottom:10px">
              原类目：<b>{{ overrideRow.currentPath || overrideRow.currentCategory || '—' }}</b>　系统推荐：<b>{{ overrideRow.targetPath || overrideRow.targetName }}</b>
            </div>
            <div class="ui-filter-row" style="margin-top:0">
              <input class="ui-input wide" v-model="catKw" placeholder="输入品类名称 / 编码搜索本体类目" @keydown.enter="searchCats">
              <button class="ui-btn ui-btn-default ui-btn-sm" @click="searchCats">搜索</button>
            </div>
            <div class="ui-table-wrap" style="max-height:320px">
              <DataTable v-if="catOptions.length">
                <thead><tr><th>标准类目</th><th>路径</th><th>编码</th><th></th></tr></thead>
                <tbody>
                  <tr v-for="c in catOptions" :key="c.categoryCode">
                    <td class="ui-table-main">{{ c.name }}</td>
                    <td class="ui-code">{{ c.categoryPath }}</td>
                    <td class="ui-code">{{ c.categoryCode }}</td>
                    <td><button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="acting" @click="confirmOverride(c)">改判为此类目</button></td>
                  </tr>
                </tbody>
              </DataTable>
              <div v-else class="ui-empty">没有匹配的本体标准类目。请检查本体标准库数据。</div>
            </div>
            <div v-if="overrideErr" class="ui-alert-error" style="margin-top:8px">{{ overrideErr }}</div>
    
    </ModalDialog>
  </div>
</template>

<script setup>
import DataTable from './DataTable.vue'
import { computed, onMounted, ref } from 'vue'
import { store, showToast } from '../store'
import { api } from '../api'

const items = ref([])
const stats = ref({ total: 0, auto: 0, pending: 0, suspected: 0, accepted: 0, rejected: 0, committed: 0, unreviewed: 0 })
const ontologyCount = ref(0)
const pageMeta = ref({ page: 1, pages: 1, total: 0 })
const page = ref(1)
const q = ref('')
const bucket = ref('all')
const review = ref('all')
const loading = ref(false)
const error = ref('')
const acting = ref(false)

const pendingCommitCount = computed(() => Math.max(0, (stats.value.accepted || 0) - (stats.value.committed || 0)))

function bucketClass(b) { return b === 'auto' ? 'ok' : (b === 'pending' ? 'warn' : 'muted') }
function statusClass(s) {
  if (s === '已提交') return 'ok'
  if (s === '待提交') return 'info'
  if (s === '已驳回') return 'danger'
  return 'muted'
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const d = await api.govCategory({
      q: q.value.trim(), bucket: bucket.value, review: review.value, page: page.value, size: 10
    })
    items.value = d.items || []
    stats.value = d.stats || stats.value
    ontologyCount.value = d.ontologyCount || 0
    pageMeta.value = d.page || pageMeta.value
  } catch (e) {
    items.value = []
    error.value = '类目专项治理加载失败：' + e.message
  } finally { loading.value = false }
}
function setBucket(b) { bucket.value = b; page.value = 1; load() }
function doSearch() { page.value = 1; load() }
function goPage(p) { page.value = p; load() }

async function reviewRow(r, decision, categoryCode = '') {
  acting.value = true
  try {
    const res = await api.govCategoryReview(r.id, decision, categoryCode)
    if (!res.ok) { showToast(res.data.error || '操作失败', 'err'); return }
    const label = { accepted: '已采纳建议', rejected: '已驳回', override: '已改判', reset: '已撤销判定' }[decision] || '已更新'
    showToast(label, 'ok')
    await load()
  } catch (e) { showToast('操作失败：' + e.message, 'err') }
  finally { acting.value = false }
}
async function autoAcceptAll() {
  acting.value = true
  try {
    const res = await api.govCategoryAutoAccept(token)
    if (!res.ok) { showToast(res.data.error || '操作失败', 'err'); return }
    showToast('已自动采纳 ' + (res.data.accepted || 0) + ' 条高置信度候选，请检查后批量提交', 'ok')
    await load()
  } catch (e) { showToast('操作失败：' + e.message, 'err') }
  finally { acting.value = false }
}
async function commitAll() {
  acting.value = true
  try {
    const res = await api.govCategoryCommit(null)
    if (!res.ok) { showToast(res.data.error || '提交失败', 'err'); return }
    showToast('已提交落库 ' + (res.data.updated || 0) + ' 件商品' + (res.data.message ? '（' + res.data.message + '）' : ''), 'ok')
    await load()
  } catch (e) { showToast('提交失败：' + e.message, 'err') }
  finally { acting.value = false }
}

// ---- 改判 ----
const overrideRow = ref(null)
const catKw = ref('')
const catOptions = ref([])
const overrideErr = ref('')
async function openOverride(r) {
  overrideRow.value = r
  overrideErr.value = ''
  catKw.value = ''
  await searchCats()
}
async function searchCats() {
  try {
    const d = await api.productCategories(catKw.value.trim(), 50)
    catOptions.value = d.items || []
  } catch (e) { catOptions.value = [] }
}
async function confirmOverride(c) {
  acting.value = true
  overrideErr.value = ''
  try {
    const res = await api.govCategoryReview(overrideRow.value.id, 'override', c.categoryCode)
    if (!res.ok) { overrideErr.value = res.data.error || '改判失败'; return }
    showToast('已改判为「' + c.name + '」，可稍后批量提交', 'ok')
    overrideRow.value = null
    await load()
  } catch (e) { overrideErr.value = '改判失败：' + e.message }
  finally { acting.value = false }
}

onMounted(load)
import ModalDialog from './ModalDialog.vue'
</script>