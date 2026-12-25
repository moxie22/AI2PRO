<template>
  <section class="view active" id="view-products">
    <!-- 商品详情页 -->
    <div v-if="routeId" class="view-scroll view-col">
      <ActionBar use-emit-back back-label="返回商品列表" title="商品详情" @back="backToList" />

      <div v-if="detailLoading" class="ui-table-empty">加载中…</div>
      <div v-else-if="detailError" class="ui-table-empty">{{ detailError }}</div>
      <div v-else-if="detail" class="pd-wrap">
        <!-- 商品概览 -->
        <section class="pd-panel pd-head">
          <div class="pd-thumb">
            <img v-if="detail.image" :src="detail.image" :alt="detail.name || ''" @error="hideImg">
            <div v-else class="pd-thumb-empty">暂无图片</div>
          </div>
          <div class="pd-head-main">
            <h2 class="pd-title">{{ detail.name || '—' }}</h2>
            <div class="pd-meta">
              <span class="pd-meta-item">
                <span class="pd-meta-label">系统SKU</span>
                <span class="pd-meta-val mono">{{ detail.id || '—' }}</span>
                <button v-if="detail.id" type="button" class="pd-copy" title="复制系统SKU" @click="copyText(detail.id)">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
                </button>
              </span>
              <span class="pd-meta-sep"></span>
              <span class="pd-meta-item"><span class="pd-meta-label">品牌</span><span class="pd-meta-val pd-ellipsis" :title="detail.brand || ''">{{ detail.brand || '—' }}</span></span>
              <span class="pd-meta-sep"></span>
              <span class="pd-meta-item"><span class="pd-meta-label">原类目</span><span class="pd-meta-val pd-ellipsis" :title="detail.category || ''">{{ detail.category || '—' }}</span></span>
              <span class="pd-meta-sep"></span>
              <span class="pd-meta-item"><span class="pd-meta-label">来源</span><span class="pd-meta-val pd-ellipsis" :title="detail.source || ''">{{ detail.source || '—' }}</span></span>
            </div>
          </div>
          <div class="pd-head-side">
            <span class="pd-status" :class="govStatus.tone">{{ govStatus.label }}</span>
            <button type="button" class="ui-btn ui-btn-primary pd-btn" @click="goGovernance">去商品治理</button>
          </div>
        </section>

        <!-- 分区页签 -->
        <nav class="pd-tabs" aria-label="详情分区导航">
          <button v-for="t in detailTabs" :key="t.key" type="button" :class="{ active: activeTab === t.key }"
            @click="scrollToSection(t.key)">{{ t.label }}</button>
        </nav>

        <div class="pd-layout">
          <div class="pd-main-col">
            <!-- 基本信息 -->
            <section id="pd-sec-basic" class="pd-panel pd-section">
              <div class="pd-panel-head"><h3>基本信息</h3></div>
              <div class="pd-panel-body pd-panel-body-flush">
                <table class="pd-desc">
                  <colgroup><col style="width:108px"><col><col style="width:108px"><col></colgroup>
                  <tbody>
                    <tr><th>商品名称</th><td colspan="3">{{ detail.name || '—' }}</td></tr>
                    <tr><th>品牌</th><td>{{ detail.brand || '—' }}</td><th>更新时间</th><td class="mono">{{ detail.updatedAt || '—' }}</td></tr>
                    <tr><th>标题</th><td colspan="3">{{ detail.title || '—' }}</td></tr>
                    <tr><th>原类目</th><td colspan="3">{{ detail.category || '—' }}</td></tr>
                  </tbody>
                </table>
              </div>
            </section>

            <!-- 编码与来源 -->
            <section id="pd-sec-source" class="pd-panel pd-section">
              <div class="pd-panel-head"><h3>编码与来源</h3></div>
              <div class="pd-panel-body pd-panel-body-flush">
                <table class="pd-desc">
                  <colgroup><col style="width:108px"><col><col style="width:108px"><col></colgroup>
                  <tbody>
                    <tr>
                      <th>系统SKU</th>
                      <td><div class="pd-code"><span class="mono">{{ detail.id || '—' }}</span><button v-if="detail.id" type="button" class="pd-copy" title="复制" @click="copyText(detail.id)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg></button></div></td>
                      <th>系统SPU</th>
                      <td><div class="pd-code"><span class="mono">{{ detail.systemSpu || '—' }}</span><button v-if="detail.systemSpu" type="button" class="pd-copy" title="复制" @click="copyText(detail.systemSpu)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg></button></div></td>
                    </tr>
                    <tr>
                      <th>商品ID</th>
                      <td colspan="3"><div class="pd-code"><span class="mono">{{ detail.sourceProductId || '—' }}</span><button v-if="detail.sourceProductId" type="button" class="pd-copy" title="复制" @click="copyText(detail.sourceProductId)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg></button></div></td>
                    </tr>
                    <tr>
                      <th>商品来源</th><td>{{ detail.source || '—' }}</td>
                      <th>供应商</th><td>{{ detail.supplier || '—' }}</td>
                    </tr>
                    <tr>
                      <th>供应商SKU</th>
                      <td colspan="3"><div class="pd-code"><span class="mono">{{ detail.supplierSku || '—' }}</span><button v-if="detail.supplierSku" type="button" class="pd-copy" title="复制" @click="copyText(detail.supplierSku)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg></button></div></td>
                    </tr>
                    <tr>
                      <th>上游SPU</th>
                      <td><div class="pd-code"><span class="mono">{{ detail.upstreamSpu || '—' }}</span><button v-if="detail.upstreamSpu" type="button" class="pd-copy" title="复制" @click="copyText(detail.upstreamSpu)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg></button></div></td>
                      <th>上游SKU</th>
                      <td><div class="pd-code"><span class="mono">{{ detail.upstreamSku || '—' }}</span><button v-if="detail.upstreamSku" type="button" class="pd-copy" title="复制" @click="copyText(detail.upstreamSku)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg></button></div></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            <!-- 动态属性 -->
            <section id="pd-sec-attrs" class="pd-panel pd-section">
              <div class="pd-panel-head">
                <h3>动态属性 <span class="pd-count">（{{ (detail.attrs || []).length }} 项）</span></h3>
              </div>
              <div class="pd-panel-body pd-panel-body-flush">
                <table v-if="(detail.attrs || []).length" class="pd-attr-table">
                  <colgroup><col style="width:26%"><col><col style="width:20%"></colgroup>
                  <thead><tr><th>属性名</th><th>属性值</th><th>来源</th></tr></thead>
                  <tbody>
                    <tr v-for="(a, i) in detail.attrs" :key="i">
                      <td class="pd-attr-name">{{ a.name }}</td>
                      <td>{{ a.value || '—' }}</td>
                      <td><span class="pd-source"><span class="pd-source-dot" :class="a.source || 'existing'"></span>{{ sourceLabel(a.source) }}</span></td>
                    </tr>
                  </tbody>
                </table>
                <div v-else class="ui-table-empty" style="padding:24px">该商品暂无动态属性。</div>
              </div>
            </section>
          </div>

          <aside class="pd-side-col">
            <!-- 类目与治理 -->
            <section id="pd-sec-governance" class="pd-panel pd-section">
              <div class="pd-panel-head"><h3>类目与治理</h3></div>
              <div class="pd-panel-body">
                <div class="pd-alert" :class="govStatus.tone">
                  <span class="pd-alert-icon">!</span>
                  <div>
                    <div class="pd-alert-title">{{ govStatus.label }}</div>
                    <div class="pd-alert-desc">{{ govStatus.desc }}</div>
                  </div>
                </div>
                <div class="pd-side-row">
                  <div class="pd-side-k">原类目</div>
                  <div class="pd-side-v">{{ detail.category || '—' }}</div>
                </div>
                <div class="pd-side-row">
                  <div class="pd-side-k">本体类目</div>
                  <div class="pd-side-v">
                    <template v-if="detail.categoryCode || detail.categoryName || detail.categoryPath">
                      <div>{{ detail.categoryName || detail.categoryPath || detail.categoryCode }}</div>
                      <div v-if="detail.categoryPath" class="pd-ontology-path">{{ detail.categoryPath }}</div>
                    </template>
                    <span v-else class="ui-empty">未挂载</span>
                  </div>
                </div>
                <div class="pd-side-row">
                  <div class="pd-side-k">缺失必填属性</div>
                  <div class="pd-side-v">
                    <div v-if="detail.missingRequired && detail.missingRequired.length" class="pd-missing-wrap">
                      <span v-for="m in detail.missingRequired" :key="m" class="pd-missing-item">{{ m }}</span>
                    </div>
                    <span v-else class="ui-empty">—</span>
                  </div>
                </div>
                <div class="pd-side-row">
                  <div class="pd-side-k">标准标题</div>
                  <div class="pd-side-v">{{ detail.stdTitle || '—' }}</div>
                </div>
                <div class="pd-side-row">
                  <div class="pd-side-k">标题状态</div>
                  <div class="pd-side-v">{{ detail.titleStatus || '—' }}</div>
                </div>
                <button type="button" class="ui-btn ui-btn-other pd-btn pd-go-btn" @click="goGovernance">前往商品治理</button>
              </div>
            </section>

            <!-- 时间信息 -->
            <section id="pd-sec-time" class="pd-panel pd-section">
              <div class="pd-panel-head"><h3>时间信息</h3></div>
              <div class="pd-panel-body pd-time-body">
                <div class="pd-side-row">
                  <div class="pd-side-k">创建时间</div>
                  <div class="pd-side-v mono">{{ detail.createdAt || '—' }}</div>
                </div>
                <div class="pd-side-row">
                  <div class="pd-side-k">更新时间</div>
                  <div class="pd-side-v mono">{{ detail.updatedAt || '—' }}</div>
                </div>
              </div>
            </section>
          </aside>
        </div>
      </div>
      <div v-else class="ui-table-empty">商品不存在或已删除。</div>
    </div>

    <!-- 商品库列表 -->
    <div v-else class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="商品中心">
        <a v-perm="'btn:products:import'" class="ui-btn ui-btn-secondary ui-btn-sm" href="/api/products/template" download>下载Excel模板</a>
        <button v-perm="'btn:products:import'" class="ui-btn ui-btn-primary ui-btn-sm" @click="showImport = true">导入Excel</button>
        <button v-perm="'btn:products:import'" class="ui-btn ui-btn-default ui-btn-sm" :disabled="rebuilding" @click="rebuildEmbeddings">{{ rebuilding ? '重建中…' : '重建商品向量' }}</button>
        <button class="ui-btn ui-btn-other ui-btn-sm" @click="goGovernance">商品治理</button>
      </ActionBar>
      <div class="flex-card">

        <FilterCard title="筛选条件">
          <input type="text" id="prodSearch" class="grow" v-model="kw" placeholder="搜索编码 / 品名 / 品牌 / 类目 / 属性，回车查询" @keydown.enter="doSearch">
          <select v-model="bound" @change="doSearch">
            <option value="all">全部类目状态</option>
            <option value="bound">已挂本体类目</option>
            <option value="unbound">未挂本体类目</option>
          </select>
          <button class="ui-btn ui-btn-secondary ui-btn-sm" @click="doSearch">查询</button>
          <button class="ui-btn ui-btn-other ui-btn-sm" @click="reset">重置</button>
          <span class="ui-filter-count">{{ loading ? '加载中…' : '' }}</span>
        </FilterCard>

        <div class="list-scroll">
          <table class="ui-table">
            <thead>
              <tr>
                <th style="width:64px">主图</th>
                <th>商品品名 / 编码</th>
                <th>品牌</th>
                <th>原类目</th>
                <th>本体类目</th>
                <th>标题</th>
                <th>属性</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="it in items" :key="it.id" class="ui-table-row-click" @click="openDetail(it.id)">
                <td><img class="ui-table-thumb" :src="it.image || ''" :alt="it.name || ''" loading="lazy" @error="hideImg"></td>
                <td>
                  <div class="ui-table-main">{{ it.name || '—' }}</div>
                  <div class="ui-table-sub">{{ it.id }}</div>
                </td>
                <td>{{ it.brand || '—' }}</td>
                <td>{{ it.category || '—' }}</td>
                <td>
                  <span v-if="it.categoryPath" class="ui-tag ui-tag-blue" :title="it.categoryPath">{{ it.categoryPath }}</span>
                  <span v-else class="ui-tag ui-tag-gray">未挂载</span>
                </td>
                <td class="ui-table-ellipsis" :title="it.title || ''">{{ it.title || '—' }}</td>
                <td><span class="ui-table-num">{{ it.attrCount || 0 }} 项</span></td>
              </tr>
            </tbody>
          </table>
          <div v-if="!loading && !items.length" class="ui-table-empty">{{ error || '没有匹配的商品。' }}</div>
        </div>
        <Pager :page="page" :pages="pages" :total="total" :size="size"
          @page="onPage" @size="onSize" />
      </div>
    </div>

    <ProductImportModal :visible="showImport" @update:visible="showImport = $event" @imported="onImported" />
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../../api'
import Pager from '../../components/Pager.vue'
import FilterCard from '../../components/FilterCard.vue'
import ProductImportModal from '../../components/ProductImportModal.vue'
import ActionBar from '../../components/dash/ActionBar.vue'
import { showToast } from '../../store'

const route = useRoute()
const router = useRouter()
const routeId = computed(() => route.params.id || '')

// ---- 列表状态 ----
const items = ref([])
const total = ref(0)
const page = ref(1)
const pages = ref(1)
const size = ref(10)
const kw = ref('')
const bound = ref('all')
const loading = ref(false)
const error = ref('')
const showImport = ref(false)
const rebuilding = ref(false)

let loadSeq = 0
async function loadList() {
  const seq = ++loadSeq
  loading.value = true
  error.value = ''
  try {
    const d = await api.products(page.value, size.value, kw.value.trim(), { bound: bound.value })
    if (seq !== loadSeq) return
    items.value = d.items || []
    total.value = d.total || 0
    page.value = d.page || 1
    pages.value = d.pages || 1
    size.value = d.size || size.value
  } catch (e) {
    if (seq !== loadSeq) return
    items.value = []
    error.value = '商品库加载失败：' + e.message
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}
function doSearch() { page.value = 1; if (routeId.value) backToList(); else loadList() }
function reset() { kw.value = ''; bound.value = 'all'; doSearch() }
function onPage(pg) { page.value = pg; loadList() }
function onSize(sz) { size.value = sz; page.value = 1; loadList() }

// ---- Excel 导入 ----
function onImported() {
  page.value = 1
  loadList()
}

// ---- 详情 ----
const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref('')
const activeTab = ref('basic')
const detailTabs = [
  { key: 'basic', label: '基本信息' },
  { key: 'source', label: '编码与来源' },
  { key: 'attrs', label: '动态属性' },
  { key: 'governance', label: '类目与治理' },
  { key: 'time', label: '时间信息' }
]
const govStatus = computed(() => {
  const it = detail.value || {}
  if (!it.categoryCode) {
    return {
      tone: 'warn', label: '未挂本体类目',
      desc: '该商品尚未挂到本体标准类目，可到「商品治理」生成类目推荐并回填属性。'
    }
  }
  if (it.missingRequired && it.missingRequired.length) {
    return { tone: 'danger', label: '待补必填属性', desc: '已挂本体类目，但仍有必填属性未补齐。' }
  }
  return { tone: 'success', label: '已治理', desc: '已挂本体类目且必填属性完整。' }
})

const SOURCE_LABELS = { existing: '已有', rule: '规则提取', llm: '模型提取', import: 'Excel 导入', manual: '人工' }
function sourceLabel(s) { return SOURCE_LABELS[s] || s || '—' }
function hideImg(e) { e.target.style.visibility = 'hidden' }

function scrollToSection(key) {
  activeTab.value = key
  const el = document.getElementById('pd-sec-' + key)
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function fallbackCopy(text) {
  const ta = document.createElement('textarea')
  ta.value = text
  ta.style.position = 'fixed'
  ta.style.opacity = '0'
  document.body.appendChild(ta)
  ta.select()
  try { document.execCommand('copy') } catch (e) { /* noop */ }
  document.body.removeChild(ta)
}

async function copyText(text) {
  const val = String(text || '').trim()
  if (!val) return
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(val)
    else fallbackCopy(val)
  } catch (e) {
    fallbackCopy(val)
  }
  showToast('已复制', 'ok')
}

let detailReq = 0
async function loadDetail(id) {
  const seq = ++detailReq
  detailLoading.value = true
  detailError.value = ''
  detail.value = null
  activeTab.value = 'basic'
  try {
    const d = await api.productDetail(id)
    if (seq !== detailReq) return
    if (d.found) detail.value = d.item
    else detailError.value = '商品不存在：' + id
  } catch (e) {
    if (seq !== detailReq) return
    detailError.value = '详情加载失败：' + e.message
  } finally {
    if (seq === detailReq) detailLoading.value = false
  }
}
function openDetail(id) { router.push('/admin/products/' + encodeURIComponent(id)) }
function backToList() { router.push('/admin/products'); }
function goGovernance() {
  const id = routeId.value
  router.push(id ? { path: '/admin/governance', query: { productId: id } } : '/admin/governance')
}
async function rebuildEmbeddings() {
  if (rebuilding.value) return
  rebuilding.value = true
  try {
    const r = await api.rebuildEmbeddings('product')
    if (r.ok && r.data && r.data.ok) showToast('商品向量已重建 ' + r.data.count + ' 条', 'ok')
    else showToast((r.data && r.data.error) || '商品向量重建失败', 'err')
  } catch (e) {
    showToast('商品向量重建失败', 'err')
  } finally {
    rebuilding.value = false
  }
}

watch(routeId, (id) => {
  if (id) loadDetail(id)
  else loadList()
}, { immediate: true })
</script>

<style scoped>
.flex-card { display: flex; flex-direction: column; min-height: 0; flex: 1; }
.mono { font-family: var(--font-mono); }

/* ===== 商品详情 ===== */
.pd-wrap { display: flex; flex-direction: column; gap: 12px; padding-bottom: 8px; }
.pd-panel {
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
}
.pd-head { display: flex; align-items: center; gap: 16px; padding: 16px 20px; }
.pd-thumb {
  width: 80px; height: 80px; flex: 0 0 80px;
  border: 1px solid var(--color-border-light); border-radius: var(--radius);
  overflow: hidden; background: var(--color-bg-layout);
  display: flex; align-items: center; justify-content: center;
}
.pd-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.pd-thumb-empty { font-size: var(--font-size-aux); color: var(--color-text-tertiary); }
.pd-head-main { min-width: 0; flex: 1; }
.pd-title { margin: 0 0 8px; font-size: var(--font-size-page); font-weight: 600; line-height: 1.45; color: var(--color-text); }
.pd-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 16px; font-size: var(--font-size-sm); color: var(--color-text-tertiary); }
.pd-meta-item { display: inline-flex; align-items: center; gap: 5px; min-width: 0; max-width: 100%; }
.pd-meta-label { color: var(--color-text-tertiary); white-space: nowrap; }
.pd-meta-val { color: var(--color-text); }
.pd-ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 320px; }
.pd-meta-sep { width: 1px; height: 12px; background: var(--color-border); }
.pd-copy {
  display: inline-flex; align-items: center; justify-content: center;
  width: 20px; height: 20px; flex: 0 0 20px; padding: 0; border: 0;
  border-radius: var(--radius-sm); background: transparent;
  color: var(--color-text-tertiary); cursor: pointer;
}
.pd-copy:hover { background: var(--color-primary-bg); color: var(--color-primary); }
.pd-copy svg { width: 13px; height: 13px; }
.pd-head-side { display: flex; align-items: center; gap: 10px; flex: 0 0 auto; }
.pd-status {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 2px 8px; border-radius: var(--radius-sm);
  font-size: var(--font-size-sm); line-height: 1.5; white-space: nowrap;
}
.pd-status::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.pd-status.warn { color: var(--color-warning); background: rgba(255, 136, 0, .10); }
.pd-status.danger { color: var(--color-danger); background: rgba(245, 74, 69, .10); }
.pd-status.success { color: var(--color-success); background: rgba(46, 161, 33, .10); }
.pd-btn { font-size: var(--font-size-sm); padding: 4px 12px; }
.pd-btn-block { width: 100%; }

.pd-tabs {
  display: flex; align-items: center; gap: 0;
  background: var(--color-bg); border: 1px solid var(--color-border);
  border-radius: var(--radius-lg); padding: 0 8px;
  box-shadow: var(--shadow-card);
}
.pd-tabs button {
  border: 0; background: transparent; height: 42px; padding: 0 14px;
  font-size: var(--font-size-body); color: var(--color-text-secondary);
  cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -1px;
}
.pd-tabs button:hover { color: var(--color-primary); }
.pd-tabs button.active { color: var(--color-primary); font-weight: 500; border-bottom-color: var(--color-primary); }

.pd-layout { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 12px; align-items: start; }
.pd-main-col, .pd-side-col { min-width: 0; display: flex; flex-direction: column; gap: 12px; }
.pd-section { scroll-margin-top: 12px; }
.pd-panel-head { padding: 12px 16px; border-bottom: 1px solid var(--color-border-light); }
.pd-panel-head h3 { margin: 0; font-size: var(--font-size-section); font-weight: 600; color: var(--color-text); line-height: 1.5; }
.pd-count { font-size: var(--font-size-sm); font-weight: 400; color: var(--color-text-tertiary); }
.pd-panel-body { padding: 14px 16px; }
.pd-panel-body-flush { padding: 0; }
.pd-time-body { padding-top: 8px; padding-bottom: 8px; }

.pd-desc { width: 100%; border-collapse: collapse; table-layout: fixed; }
.pd-desc th, .pd-desc td {
  border-bottom: 1px solid var(--color-border-light);
  border-right: 1px solid var(--color-border-light);
  padding: 9px 12px; text-align: left; vertical-align: middle;
  font-size: var(--font-size-body); line-height: 1.5; word-break: break-word;
}
.pd-desc th {
  background: rgba(31, 35, 41, .025);
  color: var(--color-text-secondary);
  font-weight: 400; font-size: var(--font-size-sm);
}
.pd-desc td { color: var(--color-text); }
.pd-desc tr:last-child th, .pd-desc tr:last-child td { border-bottom: 0; }
.pd-desc th:last-child, .pd-desc td:last-child { border-right: 0; }
.pd-desc .mono { font-size: var(--font-size-sm); }
.pd-code { display: flex; align-items: center; gap: 4px; min-width: 0; }
.pd-code .mono { overflow-wrap: anywhere; }

.pd-attr-table { width: 100%; border-collapse: collapse; table-layout: fixed; }
.pd-attr-table th {
  text-align: left; font-size: var(--font-size-sm); font-weight: 500;
  color: var(--color-text-secondary); background: rgba(31, 35, 41, .025);
  padding: 10px 14px; border-bottom: 1px solid var(--color-border-light);
}
.pd-attr-table td {
  padding: 11px 14px; font-size: var(--font-size-body);
  border-bottom: 1px solid var(--color-border-light); vertical-align: top; word-break: break-word;
}
.pd-attr-table tr:last-child td { border-bottom: 0; }
.pd-attr-name { font-weight: 500; }
.pd-source { display: inline-flex; align-items: center; gap: 6px; font-size: var(--font-size-sm); color: var(--color-text-secondary); }
.pd-source-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--color-text-tertiary); flex: 0 0 6px; }
.pd-source-dot.import { background: var(--color-warning); }
.pd-source-dot.rule { background: var(--color-success); }
.pd-source-dot.llm { background: #7c4dff; }
.pd-source-dot.manual { background: var(--color-primary); }

.pd-alert {
  display: flex; gap: 10px; padding: 10px 12px;
  border-radius: var(--radius); background: rgba(255, 136, 0, .08);
  border: 1px solid rgba(255, 136, 0, .22); margin-bottom: 12px;
}
.pd-alert.danger { background: rgba(245, 74, 69, .07); border-color: rgba(245, 74, 69, .22); }
.pd-alert.success { background: rgba(46, 161, 33, .07); border-color: rgba(46, 161, 33, .22); }
.pd-alert-icon {
  width: 18px; height: 18px; flex: 0 0 18px; border-radius: 50%;
  background: rgba(255, 136, 0, .22); color: var(--color-warning);
  display: inline-flex; align-items: center; justify-content: center;
  font-size: var(--font-size-aux); font-weight: 600; margin-top: 1px;
}
.pd-alert.danger .pd-alert-icon { background: rgba(245, 74, 69, .18); color: var(--color-danger); }
.pd-alert.success .pd-alert-icon { background: rgba(46, 161, 33, .18); color: var(--color-success); }
.pd-alert-title { font-size: var(--font-size-body); font-weight: 500; color: var(--color-text); line-height: 1.4; }
.pd-alert-desc { font-size: var(--font-size-sm); color: var(--color-text-secondary); line-height: 1.55; margin-top: 2px; }
.pd-side-row {
  display: grid; grid-template-columns: 88px minmax(0, 1fr); gap: 8px;
  padding: 8px 0; border-bottom: 1px solid var(--color-border-light);
  font-size: var(--font-size-sm); line-height: 1.55;
}
.pd-side-row:last-of-type { border-bottom: 0; }
.pd-side-k { color: var(--color-text-secondary); }
.pd-side-v { color: var(--color-text); word-break: break-word; }
.pd-ontology-path { color: var(--color-text-secondary); margin-top: 2px; font-size: var(--font-size-aux); }
.pd-empty { color: var(--color-text-tertiary); }
.pd-missing-wrap { display: flex; flex-wrap: wrap; gap: 4px; }
.pd-missing-item { color: var(--color-danger); background: rgba(245, 74, 69, .10); padding: 1px 6px; border-radius: var(--radius-sm); font-size: var(--font-size-sm); }
.pd-go-btn { width: 100%; margin-top: 12px; }

@media (max-width: 1100px) {
  .pd-layout { grid-template-columns: minmax(0, 1fr) 290px; }
  .pd-ellipsis { max-width: 220px; }
}
@media (max-width: 900px) {
  .pd-layout { grid-template-columns: minmax(0, 1fr); }
  .pd-side-col { display: grid; grid-template-columns: 1fr 1fr; align-items: start; }
}
@media (max-width: 720px) {
  .pd-head { flex-wrap: wrap; align-items: flex-start; padding: 14px; }
  .pd-head-side { width: 100%; }
  .pd-meta-sep { display: none; }
  .pd-ellipsis { max-width: 200px; }
  .pd-side-col { display: flex; }
  .pd-tabs { overflow-x: auto; }
  .pd-tabs button { white-space: nowrap; padding: 0 11px; }
  .pd-desc { table-layout: auto; }
}
</style>
