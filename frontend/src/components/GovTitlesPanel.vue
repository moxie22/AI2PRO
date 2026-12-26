<template>
  <div class="ui-panel-stack">
    <div class="ui-card">
      <div class="ui-card-head">
        <div>
          <h3 class="ui-section-title">商品标题治理</h3>
        </div>
        <div class="ui-row-actions">
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="loading" @click="load">刷新</button>
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="generating" @click="batchGenerate">{{ generating ? '生成中…' : '批量生成候选' }}</button>
        </div>
      </div>

      <div class="ui-stats">
        <button class="ui-stat clickable" :class="{ active: status === '候选' }" @click="setStatus('候选')">
          <span class="ui-stat-label"><i class="ui-stat-dot primary"></i>候选待生效</span>
          <div class="ui-stat-num">{{ stats.candidate }}</div><div class="ui-stat-sub">已通过自检，等待采纳</div>
        </button>
        <button class="ui-stat clickable" :class="{ active: status === '生效中' }" @click="setStatus('生效中')">
          <span class="ui-stat-label"><i class="ui-stat-dot ok"></i>生效中</span>
          <div class="ui-stat-num">{{ stats.active }}</div><div class="ui-stat-sub">标准标题已写入商品</div>
        </button>
        <button class="ui-stat clickable" :class="{ active: status === '待属性补齐' }" @click="setStatus('待属性补齐')">
          <span class="ui-stat-label"><i class="ui-stat-dot warn"></i>待属性补齐</span>
          <div class="ui-stat-num">{{ stats.pendingAttr }}</div><div class="ui-stat-sub">缺少可拼装要素</div>
        </button>
        <div class="ui-stat">
          <span class="ui-stat-label"><i class="ui-stat-dot danger"></i>自检拦截</span>
          <div class="ui-stat-num">{{ stats.blocked }}</div><div class="ui-stat-sub">幻觉词/营销词不入候选</div>
        </div>
        <button class="ui-stat clickable" :class="{ active: status === '已回退' }" @click="setStatus('已回退')">
          <span class="ui-stat-label"><i class="ui-stat-dot"></i>已回退</span>
          <div class="ui-stat-num">{{ stats.rolledBack }}</div><div class="ui-stat-sub">可重新采纳候选</div>
        </button>
      </div>

      <div class="ui-filter-row">
        <input class="ui-input wide" v-model="q" placeholder="搜索商品编码 / 品名 / 原始标题 / 候选标题" @keydown.enter="doSearch">
        <select class="ui-select" v-model="status" @change="doSearch">
          <option value="all">全部标题状态</option>
          <option value="候选">候选</option>
          <option value="生效中">生效中</option>
          <option value="待属性补齐">待属性补齐</option>
          <option value="已回退">已回退</option>
        </select>
        <select class="ui-select" v-model="style" @change="doSearch">
          <option value="all">对照展示：简洁 + 详细</option>
          <option value="简洁">只看简洁候选</option>
          <option value="详细">只看详细候选</option>
        </select>
        <button class="ui-btn ui-btn-default ui-btn-sm" @click="doSearch">搜索</button>
      </div>

      <div class="ui-table-wrap">
        <DataTable>
          <thead>
            <tr>
              <th>商品</th>
              <th style="min-width:190px">原始标题（只读）</th>
              <th style="min-width:190px">{{ style === '详细' ? '详细候选' : '简洁候选' }}</th>
              <th v-if="style === 'all'" style="min-width:190px">详细候选</th>
              <th style="min-width:180px">自检 / 当前状态</th>
              <th>版本</th>
              <th style="width:230px">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id">
              <td>
                <div class="ui-table-main">{{ r.name || r.id }}</div>
                <div class="ui-code">{{ r.id }}</div>
                <div class="ui-table-sub">{{ r.categoryName || r.category || '—' }}</div>
              </td>
              <td class="ui-code">{{ r.originalTitle || '—' }}</td>
              <td>
                <div class="gt-title-box b">{{ style === '详细' ? (r.detailCandidate || r.candidate || '—') : (r.candidate || '—') }}</div>
                <div v-if="r.titleStatus === '生效中'" class="ui-table-sub" style="margin-top:4px">当前生效：{{ r.currentTitle }}</div>
              </td>
              <td v-if="style === 'all'">
                <div class="gt-title-box">{{ r.detailCandidate || r.candidate || '—' }}</div>
              </td>
              <td>
                <span class="ui-tag ui-tag-pill" :class="r.selfCheck === '通过' ? 'ok' : 'danger'"><i></i>{{ r.selfCheck }}</span>
                <span class="ui-tag ui-tag-pill" :class="statusClass(r.titleStatus)" style="margin-left:4px"><i></i>{{ r.titleStatus }}</span>
                <div class="ui-table-sub" style="margin-top:4px">{{ r.reason }}</div>
                <div v-if="r.evidence && r.evidence.length" class="ui-table-sub">依据：{{ r.evidence.join('、') }}</div>
              </td>
              <td>
                <span class="ui-code">v{{ r.version }}</span>
                <div v-if="r.history && r.history.length" class="ui-table-sub">历史 {{ r.history.length }} 版</div>
              </td>
              <td>
                <div class="ui-row-actions">
                  <button v-if="r.candidate && r.titleStatus !== '生效中'" class="ui-link-btn" :disabled="actingId === r.id" @click="adopt(r)">采纳生效</button>
                  <button v-if="r.candidate" class="ui-link-btn" :disabled="actingId === r.id" @click="openEdit(r)">编辑候选</button>
                  <button class="ui-link-btn" :disabled="actingId === r.id" @click="regen(r)">重新生成</button>
                  <button v-if="r.titleStatus === '生效中'" class="ui-link-btn danger" :disabled="actingId === r.id" @click="rollback(r)">回退上一版</button>
                  <button class="ui-link-btn" @click="openHistory(r)">版本历史</button>
                </div>
              </td>
            </tr>
          </tbody>
        </DataTable>
        <div v-if="!loading && !items.length" class="ui-empty">
          {{ error || '当前筛选下没有标题治理记录。' }}
        </div>
      </div>

      <div v-if="pageMeta.pages > 1" class="ui-pager">
        <span>共 {{ pageMeta.total }} 条</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
        <span>{{ page }} / {{ pageMeta.pages }}</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page >= pageMeta.pages" @click="goPage(page + 1)">下一页</button>
      </div>
    </div>

    <!-- 编辑候选弹窗 -->
    <ModalDialog :model-value="!!editRow" title="编辑候选标题" :subtitle="`${editRow?.name || editRow?.id}`" @update:model-value="editRow = null">
            <div class="ui-alert" style="margin-bottom:10px">
              原始标题（只读）：<b>{{ editRow.originalTitle }}</b><br>
              自检规则：不得包含营销词；英文/数字词需能在品牌、名称或属性值中找到，否则会被拦截。
            </div>
            <div class="ui-title-compare">
              <div>
                <div class="ui-sub" style="margin-bottom:4px">原始标题</div>
                <div class="gt-title-box">{{ editRow.originalTitle || '—' }}</div>
              </div>
              <div>
                <div class="ui-sub" style="margin-bottom:4px">简洁候选</div>
                <div class="gt-title-box">{{ editRow.candidate || '—' }}</div>
              </div>
              <div>
                <div class="ui-sub" style="margin-bottom:4px">详细候选</div>
                <div class="gt-title-box">{{ editRow.detailCandidate || '—' }}</div>
              </div>
            </div>
            <div style="margin-top:10px">
              <div class="ui-sub" style="margin-bottom:4px">编辑候选（也可点下方按钮直接套用简洁/详细候选）</div>
              <textarea class="ui-input" v-model="editTitle" rows="2" style="width:100%;height:auto;padding:8px 10px"></textarea>
              <div class="ui-row-actions" style="margin-top:6px">
                <button class="ui-btn ui-btn-default ui-btn-sm" @click="editTitle = editRow.candidate">套用简洁候选</button>
                <button class="ui-btn ui-btn-default ui-btn-sm" @click="editTitle = editRow.detailCandidate">套用详细候选</button>
              </div>
            </div>
            <div v-if="editErr" class="ui-alert-error" style="margin-top:8px">{{ editErr }}</div>
    
      <template #footer>
              <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="actingId === editRow.id" @click="saveEdit">保存并生效</button>
    
      </template>
    </ModalDialog>

    <!-- 版本历史弹窗 -->
    <ModalDialog :model-value="!!historyRow" title="标题版本历史" :subtitle="`${historyRow?.name || historyRow?.id}`" width="narrow" @update:model-value="historyRow = null">
            <div class="ui-alert" style="margin-bottom:10px">原始标题：<b>{{ historyRow.originalTitle || '—' }}</b>（永不覆盖）</div>
            <DataTable>
              <thead><tr><th>版本</th><th>标题</th><th>时间</th></tr></thead>
              <tbody>
                <tr v-if="historyRow.currentTitle">
                  <td class="ui-code">v{{ historyRow.version }}（当前）</td>
                  <td>{{ historyRow.currentTitle }}</td>
                  <td class="ui-code">{{ historyRow.updatedAt || '—' }}</td>
                </tr>
                <tr v-for="(h, i) in [...historyRow.history].reverse()" :key="i">
                  <td class="ui-code">v{{ h.version }}</td>
                  <td>{{ h.title }}</td>
                  <td class="ui-code">{{ h.at || '—' }}</td>
                </tr>
              </tbody>
            </DataTable>
            <div v-if="!historyRow.currentTitle && !historyRow.history.length" class="ui-empty">暂无已生效版本，当前仍为候选状态。</div>
    
    </ModalDialog>
  </div>
</template>

<script setup>
import DataTable from './DataTable.vue'
import { onMounted, ref } from 'vue'
import { store, showToast } from '../store'
import { api } from '../api'

const items = ref([])
const stats = ref({ candidate: 0, active: 0, pendingAttr: 0, rolledBack: 0, blocked: 0 })
const pageMeta = ref({ page: 1, pages: 1, total: 0 })
const page = ref(1)
const q = ref('')
const status = ref('all')
const style = ref('all')
const loading = ref(false)
const error = ref('')
const actingId = ref('')
const generating = ref(false)

function statusClass(s) {
  if (s === '生效中') return 'ok'
  if (s === '候选') return 'info'
  if (s === '待属性补齐') return 'warn'
  if (s === '已回退') return 'danger'
  return 'muted'
}
async function load() {
  loading.value = true
  error.value = ''
  try {
    const d = await api.govTitles({ q: q.value.trim(), status: status.value, page: page.value, size: 10 })
    items.value = d.items || []
    stats.value = d.stats || stats.value
    pageMeta.value = d.page || pageMeta.value
  } catch (e) {
    items.value = []
    error.value = '商品标题治理加载失败：' + e.message
  } finally { loading.value = false }
}
function setStatus(s) { status.value = status.value === s ? 'all' : s; page.value = 1; load() }
function doSearch() { page.value = 1; load() }
function goPage(p) { page.value = p; load() }

async function batchGenerate() {
  generating.value = true
  try {
    const res = await api.govTitleGenerate(null)
    if (res.ok) showToast('已批量生成候选：' + res.data.generated + ' 条通过自检，拦截 ' + res.data.blocked + ' 条；候选不自动生效', 'ok')
    await load()
  } catch (e) { showToast('批量生成失败：' + e.message, 'err') }
  finally { generating.value = false }
}
async function regen(r) {
  try {
    const res = await api.govTitleGenerate([r.id])
    if (res.ok) showToast('已重新生成候选：' + (res.data.items[0]?.candidate || '—'), 'ok')
    await load()
  } catch (e) { showToast('重新生成失败：' + e.message, 'err') }
}
async function adopt(r) {
  actingId.value = r.id
  try {
    const res = await api.govTitleAdopt(r.id, r.candidate)
    if (!res.ok) { showToast(res.data.error || '采纳失败', 'err'); return }
    showToast('标题已生效（v' + res.data.version + '），原始标题保留', 'ok')
    await load()
  } catch (e) { showToast('采纳失败：' + e.message, 'err') }
  finally { actingId.value = '' }
}
async function rollback(r) {
  actingId.value = r.id
  try {
    const res = await api.govTitleRollback(r.id)
    if (!res.ok) { showToast(res.data.error || '回退失败', 'err'); return }
    showToast('已回退标题版本', 'ok')
    await load()
  } catch (e) { showToast('回退失败：' + e.message, 'err') }
  finally { actingId.value = '' }
}

// ---- 编辑候选 ----
const editRow = ref(null)
const editTitle = ref('')
const editErr = ref('')
function openEdit(r) {
  editRow.value = r
  editTitle.value = r.candidate || ''
  editErr.value = ''
}
async function saveEdit() {
  const title = editTitle.value.trim()
  if (!title) { editErr.value = '标题不能为空'; return }
  actingId.value = editRow.value.id
  editErr.value = ''
  try {
    const res = await api.govTitleAdopt(editRow.value.id, title)
    if (!res.ok) { editErr.value = res.data.error || '保存失败'; return }
    showToast('编辑后的标题已生效（v' + res.data.version + '）', 'ok')
    editRow.value = null
    await load()
  } catch (e) { editErr.value = '保存失败：' + e.message }
  finally { actingId.value = '' }
}

// ---- 版本历史 ----
const historyRow = ref(null)
function openHistory(r) { historyRow.value = r }

onMounted(load)
import ModalDialog from './ModalDialog.vue'
</script>

<style scoped>
.gt-title-box { border: 1px solid var(--color-border-light); border-radius: var(--radius); padding: 8px 10px;
  font-size: var(--font-size-sm); line-height: 1.6; background: var(--color-bg-layout);
  color: var(--color-text); min-height: 54px; word-break: break-all; }
.gt-title-box.b { background: var(--color-bg); border-color: var(--color-primary); }
</style>
