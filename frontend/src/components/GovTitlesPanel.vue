<template>
  <div class="gt-panel">
    <div class="gt-card">
      <div class="gt-head">
        <div>
          <h3 class="gt-title">商品标题治理</h3>
          <div class="gt-sub">从品牌、名称与属性值生成候选标题并做自检（禁止营销词/属性表外词）；候选默认不生效，原始标题永不覆盖；支持采纳生效、编辑候选、重新生成、回退上一版与版本历史。</div>
        </div>
        <div class="gt-actions">
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="loading" @click="load">刷新</button>
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="generating" @click="batchGenerate">{{ generating ? '生成中…' : '批量生成候选' }}</button>
        </div>
      </div>

      <div class="gt-stats">
        <button class="gt-stat clickable" :class="{ active: status === '候选' }" @click="setStatus('候选')">
          <span class="gt-stat-label"><i class="gt-stat-dot primary"></i>候选待生效</span>
          <div class="gt-stat-num">{{ stats.candidate }}</div><div class="gt-stat-sub">已通过自检，等待采纳</div>
        </button>
        <button class="gt-stat clickable" :class="{ active: status === '生效中' }" @click="setStatus('生效中')">
          <span class="gt-stat-label"><i class="gt-stat-dot ok"></i>生效中</span>
          <div class="gt-stat-num">{{ stats.active }}</div><div class="gt-stat-sub">标准标题已写入商品</div>
        </button>
        <button class="gt-stat clickable" :class="{ active: status === '待属性补齐' }" @click="setStatus('待属性补齐')">
          <span class="gt-stat-label"><i class="gt-stat-dot warn"></i>待属性补齐</span>
          <div class="gt-stat-num">{{ stats.pendingAttr }}</div><div class="gt-stat-sub">缺少可拼装要素</div>
        </button>
        <div class="gt-stat">
          <span class="gt-stat-label"><i class="gt-stat-dot danger"></i>自检拦截</span>
          <div class="gt-stat-num">{{ stats.blocked }}</div><div class="gt-stat-sub">幻觉词/营销词不入候选</div>
        </div>
        <button class="gt-stat clickable" :class="{ active: status === '已回退' }" @click="setStatus('已回退')">
          <span class="gt-stat-label"><i class="gt-stat-dot"></i>已回退</span>
          <div class="gt-stat-num">{{ stats.rolledBack }}</div><div class="gt-stat-sub">可重新采纳候选</div>
        </button>
      </div>

      <div class="gt-filter">
        <input class="gt-input wide" v-model="q" placeholder="搜索商品编码 / 品名 / 原始标题 / 候选标题" @keydown.enter="doSearch">
        <select class="gt-select" v-model="status" @change="doSearch">
          <option value="all">全部标题状态</option>
          <option value="候选">候选</option>
          <option value="生效中">生效中</option>
          <option value="待属性补齐">待属性补齐</option>
          <option value="已回退">已回退</option>
        </select>
        <select class="gt-select" v-model="style" @change="doSearch">
          <option value="all">对照展示：简洁 + 详细</option>
          <option value="简洁">只看简洁候选</option>
          <option value="详细">只看详细候选</option>
        </select>
        <button class="ui-btn ui-btn-default ui-btn-sm" @click="doSearch">搜索</button>
      </div>

      <div class="gt-table-wrap">
        <table class="gt-table">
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
                <div class="gt-cell-main">{{ r.name || r.id }}</div>
                <div class="gt-code">{{ r.id }}</div>
                <div class="gt-cell-sub">{{ r.categoryName || r.category || '—' }}</div>
              </td>
              <td class="gt-cell-muted">{{ r.originalTitle || '—' }}</td>
              <td>
                <div class="gt-title-box b">{{ style === '详细' ? (r.detailCandidate || r.candidate || '—') : (r.candidate || '—') }}</div>
                <div v-if="r.titleStatus === '生效中'" class="gt-cell-sub" style="margin-top:4px">当前生效：{{ r.currentTitle }}</div>
              </td>
              <td v-if="style === 'all'">
                <div class="gt-title-box">{{ r.detailCandidate || r.candidate || '—' }}</div>
              </td>
              <td>
                <span class="gt-pill" :class="r.selfCheck === '通过' ? 'ok' : 'danger'"><i></i>{{ r.selfCheck }}</span>
                <span class="gt-pill" :class="statusClass(r.titleStatus)" style="margin-left:4px"><i></i>{{ r.titleStatus }}</span>
                <div class="gt-cell-sub" style="margin-top:4px">{{ r.reason }}</div>
                <div v-if="r.evidence && r.evidence.length" class="gt-cell-sub">依据：{{ r.evidence.join('、') }}</div>
              </td>
              <td>
                <span class="gt-code">v{{ r.version }}</span>
                <div v-if="r.history && r.history.length" class="gt-cell-sub">历史 {{ r.history.length }} 版</div>
              </td>
              <td>
                <div class="gt-actions">
                  <button v-if="r.candidate && r.titleStatus !== '生效中'" class="gt-link-btn" :disabled="actingId === r.id" @click="adopt(r)">采纳生效</button>
                  <button v-if="r.candidate" class="gt-link-btn" :disabled="actingId === r.id" @click="openEdit(r)">编辑候选</button>
                  <button class="gt-link-btn" :disabled="actingId === r.id" @click="regen(r)">重新生成</button>
                  <button v-if="r.titleStatus === '生效中'" class="gt-link-btn danger" :disabled="actingId === r.id" @click="rollback(r)">回退上一版</button>
                  <button class="gt-link-btn" @click="openHistory(r)">版本历史</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="!loading && !items.length" class="gt-empty">
          {{ error || '当前筛选下没有标题治理记录。' }}
        </div>
      </div>

      <div v-if="pageMeta.pages > 1" class="gt-pager">
        <span>共 {{ pageMeta.total }} 条</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
        <span>{{ page }} / {{ pageMeta.pages }}</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page >= pageMeta.pages" @click="goPage(page + 1)">下一页</button>
      </div>
    </div>

    <!-- 编辑候选弹窗 -->
    <div v-if="editRow" class="gt-modal-mask" @click.self="editRow = null">
      <div class="gt-modal">
        <div class="gt-modal-head">
          <div><b>编辑候选标题</b><span class="gt-sub"> · {{ editRow.name || editRow.id }}</span></div>
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="editRow = null">关闭</button>
        </div>
        <div class="gt-modal-body">
          <div class="gt-note" style="margin-bottom:10px">
            原始标题（只读）：<b>{{ editRow.originalTitle }}</b><br>
            自检规则：不得包含营销词；英文/数字词需能在品牌、名称或属性值中找到，否则会被拦截。
          </div>
          <div class="gt-title-compare">
            <div>
              <div class="gt-sub" style="margin-bottom:4px">原始标题</div>
              <div class="gt-title-box">{{ editRow.originalTitle || '—' }}</div>
            </div>
            <div>
              <div class="gt-sub" style="margin-bottom:4px">简洁候选</div>
              <div class="gt-title-box">{{ editRow.candidate || '—' }}</div>
            </div>
            <div>
              <div class="gt-sub" style="margin-bottom:4px">详细候选</div>
              <div class="gt-title-box">{{ editRow.detailCandidate || '—' }}</div>
            </div>
          </div>
          <div style="margin-top:10px">
            <div class="gt-sub" style="margin-bottom:4px">编辑候选（也可点下方按钮直接套用简洁/详细候选）</div>
            <textarea class="gt-input" v-model="editTitle" rows="2" style="width:100%;height:auto;padding:8px 10px"></textarea>
            <div class="gt-actions" style="margin-top:6px">
              <button class="ui-btn ui-btn-default ui-btn-sm" @click="editTitle = editRow.candidate">套用简洁候选</button>
              <button class="ui-btn ui-btn-default ui-btn-sm" @click="editTitle = editRow.detailCandidate">套用详细候选</button>
            </div>
          </div>
          <div v-if="editErr" class="gt-error" style="margin-top:8px">{{ editErr }}</div>
        </div>
        <div class="gt-modal-foot">
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="editRow = null">取消</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="actingId === editRow.id" @click="saveEdit">保存并生效</button>
        </div>
      </div>
    </div>

    <!-- 版本历史弹窗 -->
    <div v-if="historyRow" class="gt-modal-mask" @click.self="historyRow = null">
      <div class="gt-modal narrow">
        <div class="gt-modal-head">
          <div><b>标题版本历史</b><span class="gt-sub"> · {{ historyRow.name || historyRow.id }}</span></div>
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="historyRow = null">关闭</button>
        </div>
        <div class="gt-modal-body">
          <div class="gt-note" style="margin-bottom:10px">原始标题：<b>{{ historyRow.originalTitle || '—' }}</b>（永不覆盖）</div>
          <table class="gt-table">
            <thead><tr><th>版本</th><th>标题</th><th>时间</th></tr></thead>
            <tbody>
              <tr v-if="historyRow.currentTitle">
                <td class="gt-code">v{{ historyRow.version }}（当前）</td>
                <td>{{ historyRow.currentTitle }}</td>
                <td class="gt-cell-muted">{{ historyRow.updatedAt || '—' }}</td>
              </tr>
              <tr v-for="(h, i) in [...historyRow.history].reverse()" :key="i">
                <td class="gt-code">v{{ h.version }}</td>
                <td>{{ h.title }}</td>
                <td class="gt-cell-muted">{{ h.at || '—' }}</td>
              </tr>
            </tbody>
          </table>
          <div v-if="!historyRow.currentTitle && !historyRow.history.length" class="gt-empty">暂无已生效版本，当前仍为候选状态。</div>
        </div>
        <div class="gt-modal-foot"><button class="ui-btn ui-btn-default ui-btn-sm" @click="historyRow = null">关闭</button></div>
      </div>
    </div>
  </div>
</template>

<script setup>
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
function requireToken() {
  if (!store.token.trim()) { showToast('请先在右上角填写管理口令', 'err'); return '' }
  return store.token.trim()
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
  const token = requireToken()
  if (!token) return
  actingId.value = r.id
  try {
    const res = await api.govTitleAdopt(r.id, r.candidate, token)
    if (!res.ok) { showToast(res.data.error || '采纳失败', 'err'); return }
    showToast('标题已生效（v' + res.data.version + '），原始标题保留', 'ok')
    await load()
  } catch (e) { showToast('采纳失败：' + e.message, 'err') }
  finally { actingId.value = '' }
}
async function rollback(r) {
  const token = requireToken()
  if (!token) return
  actingId.value = r.id
  try {
    const res = await api.govTitleRollback(r.id, token)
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
  const token = requireToken()
  if (!token) return
  const title = editTitle.value.trim()
  if (!title) { editErr.value = '标题不能为空'; return }
  actingId.value = editRow.value.id
  editErr.value = ''
  try {
    const res = await api.govTitleAdopt(editRow.value.id, title, token)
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
</script>