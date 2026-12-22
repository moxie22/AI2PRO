<template>
  <div class="gov-manual-panel">
    <div class="gov-manual-inner">
      <div class="flex-card">
        <!-- 顶部：面包屑 + 页面级操作 -->
        <div class="gov-manual-crumb">
          <span>商品中心</span><span>/</span><span class="cur">商品治理</span>
          <span class="ui-count">共 {{ total.toLocaleString() }} 条</span>
          <div class="ui-actions">
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="goProducts">商品库</button>
            <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="!selected.length || previewLoading" @click="openPreview(selected)">
              {{ previewLoading ? '正在生成建议…' : '批量治理（' + selected.length + '）' }}
            </button>
          </div>
        </div>

        <!-- 治理概览：可点击的状态卡片，同时承担状态筛选 -->
        <div class="gov-stats" role="tablist" aria-label="治理状态筛选">
          <button class="stat-card stat-all" :class="{ active: status === 'all' }" role="tab" :aria-selected="status === 'all'" @click="setStatus('all')">
            <span class="stat-label"><i class="stat-dot"></i>全部商品</span>
            <span class="stat-num">{{ stats.total.toLocaleString() }}</span>
            <span class="stat-sub">当前范围全部商品</span>
          </button>
          <button class="stat-card stat-unbound" :class="{ active: status === 'unbound' }" role="tab" :aria-selected="status === 'unbound'" @click="setStatus('unbound')">
            <span class="stat-label"><i class="stat-dot"></i>待挂类目</span>
            <span class="stat-num">{{ stats.unbound.toLocaleString() }}</span>
            <span class="stat-sub">尚未挂到本体标准类目</span>
          </button>
          <button class="stat-card stat-partial" :class="{ active: status === 'partial' }" role="tab" :aria-selected="status === 'partial'" @click="setStatus('partial')">
            <span class="stat-label"><i class="stat-dot"></i>待补属性</span>
            <span class="stat-num">{{ stats.partial.toLocaleString() }}</span>
            <span class="stat-sub">已挂类目但必填属性未齐</span>
          </button>
          <button class="stat-card stat-done" :class="{ active: status === 'done' }" role="tab" :aria-selected="status === 'done'" @click="setStatus('done')">
            <span class="stat-label"><i class="stat-dot"></i>已治理</span>
            <span class="stat-num">{{ stats.done.toLocaleString() }}</span>
            <span class="stat-sub">类目与必填属性均完整</span>
          </button>
        </div>

        <!-- 筛选区：只放筛选控件 -->
        <div class="ui-filter gov-toolbar">
          <input type="text" v-model="kw" placeholder="搜索商品编码 / 品名 / 品牌 / 类目" @keydown.enter="doSearch">
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="doSearch">搜索</button>
          <label class="gov-switch">
            <input type="checkbox" v-model="useLlm">
            <span>模型兜底提取</span>
            <em>规则提取不到的属性再用大模型补，未配置密钥自动跳过</em>
          </label>
          <span class="ui-filter-count">{{ loading ? '加载中…' : '' }}</span>
        </div>

        <div v-if="ontologyChecked && !ontologyCount" class="gov-notice">
          <b>本体标准库暂无品类数据</b>
          <span>当前仅能查看商品治理状态；补齐 <code>selfhosted/data/ontology.json</code> 后即可推荐类目与提取属性。</span>
        </div>

        <!-- 商品列表 -->
        <div class="list-scroll">
          <table class="ui-table">
            <thead>
              <tr>
                <th style="width:40px">
                  <input type="checkbox" :checked="allChecked" :disabled="!items.length" aria-label="全选本页" @change="toggleAll($event.target.checked)">
                </th>
                <th>商品信息</th>
                <th>原类目</th>
                <th>本体类目</th>
                <th>动态属性</th>
                <th>缺失必填</th>
                <th>治理状态</th>
                <th style="width:92px">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="it in items" :key="it.id" :class="{ 'row-selected': selected.includes(it.id) }">
                <td>
                  <input type="checkbox" :checked="selected.includes(it.id)" :aria-label="'选择 ' + (it.name || it.id)" @change="toggleSelect(it.id, $event.target.checked)">
                </td>
                <td>
                  <div class="prod-cell">
                    <img v-if="it.image" class="ui-table-thumb" :src="it.image" :alt="it.name || ''" loading="lazy" @error="hideImg">
                    <div class="prod-cell-txt">
                      <div class="ui-table-main">{{ it.name || '—' }}</div>
                      <div class="ui-table-sub">{{ it.id }}</div>
                    </div>
                  </div>
                </td>
                <td class="cell-muted">{{ it.category || '—' }}</td>
                <td>
                  <span v-if="it.categoryPath" class="ui-tag ui-tag-blue cat-path" :title="it.categoryPath">{{ it.categoryPath }}</span>
                  <span v-else class="cat-empty">未挂载</span>
                </td>
                <td><span class="ui-table-num">{{ it.attrCount || 0 }}</span> <span class="cell-unit">项</span></td>
                <td>
                  <span v-if="it.missingRequired && it.missingRequired.length" class="miss-pill" :title="it.missingRequired.join('、')">
                    缺 {{ it.missingRequired.length }} 项
                  </span>
                  <span v-else class="cell-dash">—</span>
                </td>
                <td>
                  <span class="status-pill" :class="it.govStatus">
                    <i class="dot"></i>{{ statusLabel(it.govStatus) }}
                  </span>
                </td>
                <td>
                  <button class="ui-btn ui-btn-text ui-btn-sm gov-link" :disabled="previewLoading" @click="openPreview([it.id])">
                    {{ it.govStatus === 'done' ? '重新治理' : '去治理' }}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
          <div v-if="!loading && !items.length" class="ui-table-empty">
            {{ error || (status === 'done' ? '还没有已治理的商品，从「待挂类目」开始治理吧。' : '当前筛选下没有匹配的商品。') }}
          </div>
        </div>
        <Pager :page="page" :pages="pages" :total="total" :size="size" @page="onPage" @size="onSize" />
      </div>

    <!-- 治理工作台 -->
    <div v-if="workbench" class="gov-mask" @click.self="closeWorkbench">
      <div class="gov-dialog" role="dialog" aria-label="商品治理工作台">
        <div class="gov-dialog-head">
          <div class="gov-dialog-title">
            <b>商品治理工作台</b>
            <span class="gov-dialog-sub">待确认 {{ cards.length }} 个商品 · 选类目 → 核对属性 → 确认回填</span>
          </div>
          <div class="ui-actions">
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="closeWorkbench">关闭</button>
            <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="applying || !cards.length" @click="applyAll">
              {{ applying ? '正在回填…' : '全部确认回填' }}
            </button>
          </div>
        </div>

        <div class="gov-dialog-body">
          <div v-if="!cards.length" class="ui-table-empty">没有待治理的商品。</div>

          <div v-for="card in cards" :key="card.id" class="gov-card">
            <!-- 卡片头：商品身份 + 状态 + 单条回填 -->
            <div class="gov-card-head">
              <img v-if="card.image" class="gov-thumb" :src="card.image" :alt="card.name || ''" @error="hideImg">
              <div class="gov-prod">
                <div class="gov-prod-title">
                  <span class="ui-table-main">{{ card.name || card.id }}</span>
                  <span class="ui-table-sub">{{ card.id }}</span>
                  <span class="status-pill" :class="card.govStatus"><i class="dot"></i>{{ statusLabel(card.govStatus) }}</span>
                </div>
                <div class="gov-prod-meta" :title="card.title || ''">
                  原类目：{{ card.category || '—' }}<span class="meta-sep">·</span>标题：{{ card.title || '—' }}
                </div>
              </div>
              <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="card.applying || card.extracting || !card.selectedCode" @click="applyCard(card)">
                {{ card.applying ? '回填中…' : '确认回填' }}
              </button>
            </div>

            <div class="gov-steps">
              <!-- 步骤 1：类目 -->
              <div class="gov-step">
                <div class="gov-step-title">
                  <span class="step-no">1</span>重挂本体类目
                  <span class="step-hint">选择系统推荐，或搜索本体品类</span>
                </div>

                <div v-if="card.suggestions && card.suggestions.length" class="cat-options">
                  <label v-for="s in card.suggestions" :key="s.categoryCode"
                    class="cat-option" :class="{ active: card.selectedCode === s.categoryCode }">
                    <input type="radio" :name="'cat-' + card.id" :value="s.categoryCode"
                      :checked="card.selectedCode === s.categoryCode" @change="chooseCategory(card, s.categoryCode)">
                    <span class="cat-option-body">
                      <span class="cat-option-top">
                        <b>{{ s.name }}</b>
                        <span class="conf-pill">置信度 {{ Math.round((s.confidence || 0) * 100) }}%</span>
                      </span>
                      <span class="cat-option-path">{{ s.categoryPath }}</span>
                      <span class="cat-option-why">{{ s.reason }}</span>
                    </span>
                  </label>
                </div>
                <div v-else class="gov-empty-box">
                  未匹配到推荐类目，请在下方搜索并选择本体品类。
                </div>

                <div class="cat-search">
                  <input type="text" v-model="card.catKw" placeholder="输入品类名称 / 编码搜索" @keydown.enter="searchCats(card)">
                  <button class="ui-btn ui-btn-default ui-btn-sm" @click="searchCats(card)">搜索</button>
                </div>
                <div v-if="card.catOptions && card.catOptions.length" class="cat-list">
                  <button v-for="c in card.catOptions" :key="c.categoryCode"
                    class="cat-opt" :class="{ active: card.selectedCode === c.categoryCode }"
                    @click="chooseCategory(card, c.categoryCode)">
                    <b>{{ c.name }}</b>
                    <span>{{ c.categoryPath }}</span>
                  </button>
                </div>

                <div class="cat-chosen" :class="{ empty: !card.selectedCode }">
                  <template v-if="card.selectedCode">
                    <span class="chosen-label">已选类目</span>
                    <b>{{ card.chosen ? card.chosen.name : card.selectedCode }}</b>
                    <span v-if="card.chosen && card.chosen.categoryPath" class="chosen-path">{{ card.chosen.categoryPath }}</span>
                  </template>
                  <template v-else>尚未选择本体类目</template>
                </div>
              </div>

              <!-- 步骤 2：属性 -->
              <div class="gov-step">
                <div class="gov-step-title">
                  <span class="step-no">2</span>属性提取与回填
                  <span v-if="card.extracting" class="step-hint">正在按本体标准提取…</span>
                  <span v-else-if="card.llm && card.llm.used && card.llm.ok" class="source-pill llm">模型已兜底</span>
                  <span v-else-if="card.llm && card.llm.used && !card.llm.ok" class="step-hint warn">模型兜底失败：{{ card.llm.error }}</span>
                </div>

                <div v-if="!card.chosen" class="gov-empty-box">请先在左侧选择本体类目，再按类目标准提取属性。</div>
                <template v-else>
                  <table v-if="card.attrs && card.attrs.length" class="ui-table attr-table">
                    <thead>
                      <tr>
                        <th style="width:44px">回填</th>
                        <th>本体属性</th>
                        <th>属性值</th>
                        <th style="width:78px">来源</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="a in card.attrs" :key="a.name" :class="{ 'attr-off': !a.include }">
                        <td><input type="checkbox" v-model="a.include" :aria-label="'回填 ' + a.name"></td>
                        <td>
                          <span class="attr-name">{{ a.name }}</span>
                          <span v-if="a.required" class="req-tag">必填</span>
                        </td>
                        <td>
                          <input class="ui-input attr-input" type="text" v-model="a.value" :disabled="!a.include" :placeholder="'请输入' + a.name">
                        </td>
                        <td>
                          <span class="source-pill" :class="sourceClass(a.source)">{{ sourceLabel(a.source) }}</span>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                  <div v-else class="gov-empty-box">当前类目下没有可提取的属性。</div>

                  <div v-if="card.missing && card.missing.length" class="miss-box">
                    <b>还有 {{ card.missing.length }} 项本体属性未提取到：</b>{{ card.missing.join('、') }}
                    <span>可在上表对应行手动填写并勾选回填。</span>
                  </div>
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
  </div>
</template>

<script setup>
import { computed, ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { store, showToast } from '../store'
import { api } from '../api'
import Pager from './Pager.vue'

const router = useRouter()

// ---- 列表与概览 ----
const items = ref([])
const total = ref(0)
const page = ref(1)
const pages = ref(1)
const size = ref(10)
const kw = ref('')
const status = ref('all')
const loading = ref(false)
const error = ref('')
const selected = ref([])
const useLlm = ref(false)
const ontologyCount = ref(0)
const ontologyChecked = ref(false)
const stats = ref({ total: 0, unbound: 0, partial: 0, done: 0 })

let listSeq = 0
async function loadList() {
  const seq = ++listSeq
  loading.value = true
  error.value = ''
  try {
    const d = await api.products(page.value, size.value, kw.value.trim(), { status: status.value })
    if (seq !== listSeq) return
    items.value = d.items || []
    total.value = d.total || 0
    page.value = d.page || 1
    pages.value = d.pages || 1
    size.value = d.size || size.value
    const ids = new Set(items.value.map(x => x.id))
    selected.value = selected.value.filter(id => ids.has(id))
  } catch (e) {
    if (seq !== listSeq) return
    items.value = []
    error.value = '商品列表加载失败：' + e.message
  } finally {
    if (seq === listSeq) loading.value = false
  }
}
async function loadStats() {
  try {
    const d = await api.governanceStats(kw.value.trim())
    stats.value = { total: d.total || 0, unbound: d.unbound || 0, partial: d.partial || 0, done: d.done || 0 }
  } catch (e) { /* 概览失败不打断列表 */ }
}
async function checkOntology() {
  try {
    const d = await api.productCategories('', 1)
    ontologyCount.value = d.total || 0
  } catch (e) { /* 忽略，预览接口会再给提示 */ }
  ontologyChecked.value = true
}
function doSearch() { page.value = 1; loadList(); loadStats() }
function setStatus(s) {
  if (status.value === s) return
  status.value = s
  page.value = 1
  selected.value = []
  loadList()
}
function onPage(pg) { page.value = pg; loadList() }
function onSize(sz) { size.value = sz; page.value = 1; loadList() }
function goProducts() { router.push('/admin/products') }

const allChecked = computed(() => items.value.length > 0 && items.value.every(it => selected.value.includes(it.id)))
function toggleAll(checked) {
  selected.value = checked ? items.value.map(it => it.id) : []
}
function toggleSelect(id, checked) {
  if (checked) { if (!selected.value.includes(id)) selected.value.push(id) }
  else selected.value = selected.value.filter(x => x !== id)
}

function statusLabel(s) {
  if (s === 'done') return '已治理'
  if (s === 'partial') return '待补属性'
  if (s === 'unbound') return '待挂类目'
  return '—'
}
const SOURCE_LABELS = { existing: '已有', rule: '规则提取', llm: '模型提取', import: 'Excel导入', manual: '人工' }
function sourceLabel(s) { return SOURCE_LABELS[s] || s || '—' }
function sourceClass(s) {
  if (s === 'llm') return 'llm'
  if (s === 'rule') return 'rule'
  if (s === 'existing') return 'existing'
  return 'gray'
}
function hideImg(e) { e.target.style.visibility = 'hidden' }

// ---- 治理工作台 ----
const workbench = ref(false)
const previewLoading = ref(false)
const applying = ref(false)
const cards = ref([])

function buildAttrs(rawAttrs, chosen) {
  const attrs = (rawAttrs || []).map(a => ({
    name: a.name, value: a.value || '', source: a.source || '', required: !!a.required, include: true
  }))
  if (chosen && chosen.attrs) {
    for (const spec of chosen.attrs) {
      const name = String(spec.name || '').trim()
      if (name && !attrs.some(a => a.name === name)) {
        attrs.push({ name, value: '', source: '', required: !!spec.required, include: false })
      }
    }
  }
  return attrs
}

function makeCard(raw) {
  const ext = raw.extraction || { attrs: [], missing: [], llm: {} }
  return {
    id: raw.id,
    name: raw.name,
    image: raw.image,
    category: raw.category,
    title: raw.title,
    govStatus: raw.govStatus,
    suggestions: raw.suggestions || [],
    chosen: raw.chosen || null,
    selectedCode: raw.chosen ? raw.chosen.categoryCode : '',
    attrs: buildAttrs(ext.attrs, raw.chosen),
    missing: ext.missing || [],
    llm: ext.llm || {},
    extracting: false,
    applying: false,
    catKw: '',
    catOptions: [],
    searchSeq: 0
  }
}

async function openPreview(ids) {
  if (!ids || !ids.length) return
  previewLoading.value = true
  try {
    const res = await api.governancePreview(ids, useLlm.value)
    const data = res.data || {}
    ontologyCount.value = data.ontologyCount || 0
    ontologyChecked.value = true
    const found = (data.items || []).filter(x => x.found)
    cards.value = found.map(makeCard)
    workbench.value = true
    if (!ontologyCount.value) showToast('本体标准库为空，无法推荐类目和提取属性', 'err')
  } catch (e) {
    showToast('生成治理建议失败：' + e.message, 'err')
  } finally {
    previewLoading.value = false
  }
}
function closeWorkbench() {
  workbench.value = false
  cards.value = []
}
async function chooseCategory(card, code) {
  if (!code || card.extracting) return
  card.selectedCode = code
  card.extracting = true
  card.searchSeq++
  const seq = card.searchSeq
  try {
    const res = await api.governanceExtract(card.id, code, useLlm.value)
    if (seq !== card.searchSeq) return
    const d = res.data || {}
    if (!d.found) { showToast(d.error || '类目不存在', 'err'); return }
    card.chosen = d.onto
    const ext = d.extraction || { attrs: [], missing: [], llm: {} }
    card.attrs = buildAttrs(ext.attrs, d.onto)
    card.missing = ext.missing || []
    card.llm = ext.llm || {}
  } catch (e) {
    showToast('属性提取失败：' + e.message, 'err')
  } finally {
    if (seq === card.searchSeq) card.extracting = false
  }
}
async function searchCats(card) {
  try {
    const d = await api.productCategories(card.catKw.trim(), 20)
    card.catOptions = d.items || []
    if (!card.catOptions.length) showToast('没有匹配的本体品类', 'err')
  } catch (e) {
    showToast('类目搜索失败：' + e.message, 'err')
  }
}
function buildPayload(card) {
  return {
    id: card.id,
    categoryCode: card.selectedCode,
    attrs: card.attrs.filter(a => a.include && String(a.value || '').trim() !== '')
      .map(a => ({ name: a.name, value: String(a.value).trim(), source: a.source || 'manual' }))
  }
}
async function applyOne(card) {
  if (!card.selectedCode) { showToast('请先选择本体类目', 'err'); return false }
  card.applying = true
  try {
    const res = await api.governanceApply([buildPayload(card)], store.token.trim())
    if (!res.ok) { showToast('回填失败：' + (res.data.error || res.status), 'err'); return false }
    const errs = res.data.errors || []
    if (errs.length) { showToast('回填失败：' + errs[0].msg, 'err'); return false }
    return true
  } catch (e) {
    showToast('回填失败：' + e.message, 'err')
    return false
  } finally {
    card.applying = false
  }
}
async function applyCard(card) {
  if (!store.token.trim()) { showToast('请先在右上角填写管理口令', 'err'); return }
  const ok = await applyOne(card)
  if (ok) {
    cards.value = cards.value.filter(c => c.id !== card.id)
    selected.value = selected.value.filter(id => id !== card.id)
    showToast('已回填：' + card.id, 'ok')
    await Promise.all([loadList(), loadStats()])
  }
}
async function applyAll() {
  if (!store.token.trim()) { showToast('请先在右上角填写管理口令', 'err'); return }
  const targets = cards.value.filter(c => c.selectedCode)
  if (!targets.length) { showToast('没有可回填的商品', 'err'); return }
  applying.value = true
  try {
    const res = await api.governanceApply(targets.map(buildPayload), store.token.trim())
    if (!res.ok) { showToast('回填失败：' + (res.data.error || res.status), 'err'); return }
    const errs = res.data.errors || []
    const failedIds = new Set(errs.map(e => e.id))
    const doneIds = targets.map(c => c.id).filter(id => !failedIds.has(id))
    cards.value = cards.value.filter(c => !doneIds.includes(c.id))
    selected.value = selected.value.filter(id => !doneIds.includes(id))
    showToast('已回填 ' + res.data.updated + ' 个商品' + (errs.length ? '，失败 ' + errs.length + ' 个' : ''), errs.length ? 'err' : 'ok')
    await Promise.all([loadList(), loadStats()])
  } catch (e) {
    showToast('回填失败：' + e.message, 'err')
  } finally {
    applying.value = false
  }
}

onMounted(() => { loadList(); loadStats(); checkOntology() })
</script>

<style scoped>
.flex-card { display: flex; flex-direction: column; min-height: 0; flex: 1; }

/* 操作输入统一控件基线 */
.ui-filter input[type=text],
.cat-search input,
.attr-input {
  font-family: var(--font-family);
  font-size: var(--font-size-body);
  color: var(--color-text);
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  outline: none;
  transition: border-color .2s, box-shadow .2s;
}
.ui-filter input[type=text]:focus,
.cat-search input:focus,
.attr-input:focus {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 2px var(--color-primary-bg);
}
input[type=checkbox], input[type=radio] { accent-color: var(--color-primary); cursor: pointer; }

/* ---- 概览状态卡片 ---- */
.gov-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; flex: 0 0 auto; }
.stat-card {
  position: relative;
  display: flex; flex-direction: column; align-items: flex-start; gap: 4px;
  padding: 12px 16px 12px 18px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  cursor: pointer;
  text-align: left;
  font-family: var(--font-family);
  transition: border-color .2s, background .2s;
  overflow: hidden;
}
.stat-card::before {
  content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
  background: var(--color-border);
}
.stat-card:hover { border-color: var(--color-text-tertiary); }
.stat-card.active { border-color: var(--color-primary); background: var(--color-primary-bg); }
.stat-card.active::before { background: var(--color-primary); }
.stat-label { display: flex; align-items: center; gap: 6px; font-size: var(--font-size-aux); color: var(--color-text-secondary); }
.stat-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--color-text-tertiary); display: inline-block; }
.stat-num { font-family: var(--font-mono); font-size: var(--font-size-metric); line-height: 1.2; font-weight: 600; color: var(--color-text); }
.stat-sub { font-size: var(--font-size-aux); color: var(--color-text-tertiary); }

.stat-unbound .stat-dot { background: var(--color-warning); }
.stat-unbound .stat-num { color: var(--color-warning); }
.stat-unbound::before { background: rgba(255,136,0,.55); }
.stat-unbound.active { border-color: var(--color-warning); background: rgba(255,136,0,.08); }
.stat-unbound.active::before { background: var(--color-warning); }

.stat-partial .stat-dot { background: var(--color-danger); }
.stat-partial .stat-num { color: var(--color-danger); }
.stat-partial::before { background: rgba(245,74,69,.55); }
.stat-partial.active { border-color: var(--color-danger); background: rgba(245,74,69,.08); }
.stat-partial.active::before { background: var(--color-danger); }

.stat-done .stat-dot { background: var(--color-success); }
.stat-done .stat-num { color: var(--color-success); }
.stat-done::before { background: rgba(46,161,33,.55); }
.stat-done.active { border-color: var(--color-success); background: rgba(46,161,33,.08); }
.stat-done.active::before { background: var(--color-success); }

/* ---- 筛选区 ---- */
.gov-toolbar { margin-bottom: 10px; }
.gov-switch { display: inline-flex; align-items: center; gap: 6px; font-size: var(--font-size-aux); color: var(--color-text-secondary); white-space: nowrap; }
.gov-switch em { font-style: normal; color: var(--color-text-tertiary); font-size: var(--font-size-aux); }
@media (max-width: 1180px) { .gov-switch em { display: none; } }

.gov-notice {
  display: flex; flex-direction: column; gap: 2px;
  margin-bottom: 10px; padding: 9px 12px;
  background: rgba(255,136,0,.08);
  border: 1px solid rgba(255,136,0,.25);
  border-radius: var(--radius-lg);
  font-size: var(--font-size-aux); color: var(--color-text-secondary);
}
.gov-notice b { color: var(--color-warning); font-weight: 600; }
.gov-notice code { font-family: var(--font-mono); color: var(--color-text); }

/* ---- 列表单元 ---- */
.prod-cell { display: flex; align-items: center; gap: 10px; min-width: 0; }
.prod-cell .ui-table-thumb { width: 42px; height: 42px; flex: 0 0 42px; }
.prod-cell-txt { min-width: 0; }
.cell-muted { color: var(--color-text-secondary); }
.cell-unit { font-size: var(--font-size-aux); color: var(--color-text-tertiary); margin-left: 2px; }
.cell-dash { color: var(--color-text-tertiary); }
.cat-path { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: inline-block; vertical-align: middle; }
.cat-empty { color: var(--color-text-tertiary); font-size: var(--font-size-aux); }
.miss-pill {
  display: inline-block; padding: 1px 8px; border-radius: var(--radius-sm);
  font-size: var(--font-size-aux); font-weight: 600;
  background: rgba(245,74,69,.1); color: var(--color-danger);
  white-space: nowrap;
}
.status-pill {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 2px 10px; border-radius: var(--radius-pill);
  font-size: var(--font-size-aux); font-weight: 600; white-space: nowrap;
}
.status-pill .dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; flex: 0 0 6px; }
.status-pill.unbound { color: var(--color-warning); background: rgba(255,136,0,.12); }
.status-pill.partial { color: var(--color-danger); background: rgba(245,74,69,.1); }
.status-pill.done { color: var(--color-success); background: rgba(46,161,33,.1); }
.row-selected td { background: var(--color-primary-bg); }
.gov-link { color: var(--color-primary); font-weight: 600; }
.gov-link:hover { background: var(--color-primary-bg); color: var(--color-primary-active); }

/* ---- 治理工作台 ---- */
.gov-mask {
  position: fixed; inset: 0; z-index: 60;
  background: rgba(31,35,41,.45);
  display: flex; align-items: center; justify-content: center; padding: 24px;
}
.gov-dialog {
  width: min(1120px, 96vw); height: min(88vh, 880px);
  background: var(--color-bg-layout);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-pop);
  display: flex; flex-direction: column; overflow: hidden;
}
.gov-dialog-head {
  display: flex; align-items: center; gap: 12px;
  padding: 12px 18px;
  background: var(--color-bg);
  border-bottom: 1px solid var(--color-border-light);
  flex: 0 0 auto;
}
.gov-dialog-title { display: flex; align-items: baseline; gap: 10px; min-width: 0; }
.gov-dialog-title b { font-size: var(--font-size-section); color: var(--color-text); white-space: nowrap; }
.gov-dialog-sub { font-size: var(--font-size-aux); color: var(--color-text-secondary); }
.gov-dialog-body { flex: 1; min-height: 0; overflow-y: auto; padding: 14px 18px 20px; }

.gov-card {
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  margin-bottom: 14px;
  overflow: hidden;
}
.gov-card-head {
  display: flex; align-items: center; gap: 12px;
  padding: 12px 16px;
  background: var(--color-bg);
  border-bottom: 1px solid var(--color-border-light);
}
.gov-thumb { width: 48px; height: 48px; flex: 0 0 48px; object-fit: cover; border-radius: var(--radius); border: 1px solid var(--color-border); background: var(--color-bg-layout); }
.gov-prod { flex: 1; min-width: 0; }
.gov-prod-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.gov-prod-meta { margin-top: 2px; font-size: var(--font-size-aux); color: var(--color-text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.meta-sep { margin: 0 8px; color: var(--color-text-disabled); }

.gov-steps { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); }
.gov-step { padding: 14px 16px 16px; min-width: 0; }
.gov-step + .gov-step { border-left: 1px solid var(--color-border-light); }
.gov-step-title { display: flex; align-items: center; gap: 7px; font-size: var(--font-size-body); font-weight: 600; color: var(--color-text); margin-bottom: 10px; }
.step-no {
  width: 18px; height: 18px; border-radius: 50%;
  display: inline-flex; align-items: center; justify-content: center;
  background: var(--color-primary-bg); color: var(--color-primary);
  font-family: var(--font-mono); font-size: var(--font-size-aux); font-weight: 600;
}
.step-hint { font-weight: 400; font-size: var(--font-size-aux); color: var(--color-text-tertiary); }
.step-hint.warn { color: var(--color-warning); }

.cat-options { display: flex; flex-direction: column; gap: 8px; }
.cat-option {
  display: flex; align-items: flex-start; gap: 9px;
  padding: 9px 11px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-bg);
  cursor: pointer;
  transition: border-color .15s, background .15s;
}
.cat-option:hover { border-color: var(--color-primary); }
.cat-option input { margin-top: 3px; }
.cat-option.active { border-color: var(--color-primary); background: var(--color-primary-bg); }
.cat-option-body { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.cat-option-top { display: flex; align-items: center; gap: 8px; }
.cat-option-top b { font-size: var(--font-size-body); color: var(--color-text); font-weight: 600; }
.conf-pill { padding: 1px 7px; border-radius: var(--radius-pill); background: var(--color-bg-layout); color: var(--color-text-secondary); font-family: var(--font-mono); font-size: var(--font-size-aux); }
.cat-option-path { font-size: var(--font-size-aux); color: var(--color-text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cat-option-why { font-size: var(--font-size-aux); color: var(--color-primary); }

.cat-search { display: flex; align-items: center; gap: 8px; margin-top: 10px; }
.cat-search input { flex: 1; min-width: 0; height: 34px; padding: 0 10px; font-size: var(--font-size-aux); }
.cat-search .ui-btn { height: 34px; }
.cat-list { display: flex; flex-direction: column; gap: 4px; margin-top: 8px; max-height: 148px; overflow-y: auto; }
.cat-opt {
  display: flex; align-items: baseline; gap: 8px;
  text-align: left; padding: 6px 10px;
  border: 1px solid var(--color-border); border-radius: var(--radius);
  background: var(--color-bg); cursor: pointer;
  font-family: var(--font-family); font-size: var(--font-size-aux);
  transition: border-color .15s, background .15s;
}
.cat-opt:hover { border-color: var(--color-primary); }
.cat-opt.active { border-color: var(--color-primary); background: var(--color-primary-bg); }
.cat-opt b { color: var(--color-text); font-weight: 600; white-space: nowrap; }
.cat-opt span { color: var(--color-text-tertiary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.cat-chosen {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-top: 10px; padding: 8px 10px;
  border-radius: var(--radius);
  background: var(--color-primary-bg); color: var(--color-text);
  font-size: var(--font-size-aux);
}
.cat-chosen.empty { background: var(--color-bg-layout); color: var(--color-text-tertiary); }
.chosen-label { color: var(--color-text-secondary); }
.chosen-path { color: var(--color-text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.gov-empty-box {
  padding: 14px 12px; border-radius: var(--radius-lg);
  border: 1px dashed var(--color-border);
  background: var(--color-bg-layout);
  color: var(--color-text-tertiary);
  font-size: var(--font-size-aux);
  text-align: center;
}

.attr-table th, .attr-table td { padding: 7px 8px; }
.attr-table th { background: var(--color-bg-layout); }
.attr-name { font-weight: 600; color: var(--color-text); }
.req-tag {
  margin-left: 6px; padding: 0 5px; border-radius: var(--radius-sm);
  font-size: var(--font-size-aux); font-weight: 600;
  color: var(--color-danger); background: rgba(245,74,69,.1);
}
.attr-input { width: 100%; height: 30px; padding: 0 8px; font-size: var(--font-size-aux); }
.attr-input:disabled { color: var(--color-text-disabled); background: var(--color-bg-layout); border-color: var(--color-border-light); }
.attr-off td { opacity: .55; }
.source-pill {
  display: inline-block; padding: 1px 7px; border-radius: var(--radius-sm);
  font-size: var(--font-size-aux); font-weight: 600; white-space: nowrap;
}
.source-pill.rule { color: var(--color-success); background: rgba(46,161,33,.1); }
.source-pill.llm { color: var(--color-primary); background: var(--color-primary-bg); }
.source-pill.existing { color: var(--color-text-secondary); background: var(--color-bg-layout); }
.source-pill.manual, .source-pill.gray { color: var(--color-text-tertiary); background: var(--color-bg-layout); }

.miss-box {
  margin-top: 10px; padding: 8px 10px;
  border-radius: var(--radius);
  background: rgba(255,136,0,.08);
  border: 1px solid rgba(255,136,0,.25);
  font-size: var(--font-size-aux); color: var(--color-text-secondary);
  line-height: 1.6;
}
.miss-box b { color: var(--color-warning); font-weight: 600; }
.miss-box span { display: block; color: var(--color-text-tertiary); }

@media (max-width: 980px) {
  .gov-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .gov-steps { grid-template-columns: 1fr; }
  .gov-step + .gov-step { border-left: 0; border-top: 1px solid var(--color-border-light); }
}
</style>