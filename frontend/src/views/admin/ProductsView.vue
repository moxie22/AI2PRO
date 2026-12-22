<template>
  <section class="view active" id="view-products">
    <!-- 商品详情页 -->
    <div v-if="routeId" class="view-scroll view-col">
      <div class="ui-crumb">
        <button class="ui-crumb-link" @click="backToList">商品中心</button>
        <span>/</span>
        <button class="ui-crumb-link" @click="backToList">商品库</button>
        <span>/</span>
        <span class="cur">{{ routeId }}</span>
      </div>

      <div v-if="detailLoading" class="ui-table-empty">加载中…</div>
      <div v-else-if="detailError" class="ui-table-empty">{{ detailError }}</div>
      <div v-else-if="detail" class="prod-detail">
        <div class="prod-detail-head">
          <h3 class="ui-page-title">{{ detail.name || '—' }}</h3>
          <span class="ui-tag ui-tag-gray">{{ detail.id }}</span>
          <button class="ui-btn ui-btn-default ui-btn-sm" style="margin-left:auto" @click="backToList">返回列表</button>
        </div>
        <div class="prod-detail-grid">
          <img class="prod-hero" :src="detail.image || ''" :alt="detail.name || ''" @error="hideImg">
          <div class="prod-fields">
            <div class="prod-field" v-for="f in detailFields" :key="f.lab">
              <div class="lab">{{ f.lab }}</div>
              <div class="val" :class="{ mono: f.mono }">{{ f.val || '—' }}</div>
            </div>
          </div>
        </div>

        <div class="prod-section">
          <h4>
            本体类目
            <span v-if="detail.categoryCode" class="ui-tag ui-tag-blue">{{ detail.categoryCode }}</span>
            <span v-else class="ui-tag ui-tag-gray">未挂载</span>
          </h4>
          <div v-if="detail.categoryPath" class="prod-path">{{ detail.categoryPath }}</div>
          <div v-else class="prod-tip">该商品尚未挂到本体标准类目，可到「商品治理」生成类目推荐并回填属性。</div>
          <div v-if="detail.missingRequired && detail.missingRequired.length" class="prod-miss">
            缺少必填属性：{{ detail.missingRequired.join('、') }}
          </div>
        </div>

        <div class="prod-section">
          <h4>动态属性 <span class="ui-table-tag">{{ (detail.attrs || []).length }} 项</span></h4>
          <table v-if="(detail.attrs || []).length" class="ui-table">
            <thead><tr><th>属性名</th><th>属性值</th><th>来源</th></tr></thead>
            <tbody>
              <tr v-for="(a, i) in detail.attrs" :key="i">
                <td>{{ a.name }}</td>
                <td>{{ a.value || '—' }}</td>
                <td><span class="ui-tag" :class="sourceClass(a.source)">{{ sourceLabel(a.source) }}</span></td>
              </tr>
            </tbody>
          </table>
          <div v-else class="ui-table-empty" style="padding:20px">该商品暂无动态属性。</div>
        </div>
      </div>
      <div v-else class="ui-table-empty">商品不存在或已删除。</div>
    </div>

    <!-- 商品库列表 -->
    <div v-else class="view-scroll view-col">
      <div class="flex-card">
        <div class="ui-crumb">
          <span>商品中心</span><span>/</span><span class="cur">商品库</span>
          <span class="ui-count" id="prodTotal">共 {{ total.toLocaleString() }} 条</span>
          <div class="ui-actions">
            <a class="ui-btn ui-btn-default ui-btn-sm" href="/api/products/template" download>下载Excel模板</a>
            <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="importing" @click="pickFile">
              {{ importing ? '导入中…' : '导入Excel' }}
            </button>
            <input ref="fileInput" type="file" accept=".xlsx" style="display:none" @change="onFile">
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="goGovernance">商品治理</button>
          </div>
        </div>

        <div class="ui-filter">
          <input type="text" id="prodSearch" v-model="kw" placeholder="搜索编码 / 品名 / 品牌 / 类目 / 属性，回车搜索" @keydown.enter="doSearch">
          <select v-model="bound" class="prod-select" @change="doSearch">
            <option value="all">全部类目状态</option>
            <option value="bound">已挂本体类目</option>
            <option value="unbound">未挂本体类目</option>
          </select>
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="doSearch">搜索</button>
          <span class="ui-filter-count">{{ loading ? '加载中…' : '' }}</span>
        </div>

        <div v-if="importResult" class="import-result">
          <div class="import-head">
            <b>导入完成：</b>
            <span>共 {{ importResult.total }} 条，新增 {{ importResult.created }}，更新 {{ importResult.updated }}，失败 {{ importResult.failed }}</span>
            <button class="import-close" @click="importResult = null">×</button>
          </div>
          <ul v-if="importResult.errors && importResult.errors.length" class="import-errors">
            <li v-for="(e, i) in importResult.errors" :key="i">第 {{ e.row }} 行：{{ e.msg }}</li>
          </ul>
        </div>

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
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { store, showToast } from '../../store'
import { api } from '../../api'
import Pager from '../../components/Pager.vue'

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
const importing = ref(false)
const importResult = ref(null)
const fileInput = ref(null)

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
function onPage(pg) { page.value = pg; loadList() }
function onSize(sz) { size.value = sz; page.value = 1; loadList() }

// ---- Excel 导入 ----
function pickFile() {
  if (!store.token.trim()) { showToast('请先在右上角填写管理口令', 'err'); return }
  if (fileInput.value) { fileInput.value.value = ''; fileInput.value.click() }
}
function onFile(e) {
  const file = e.target.files && e.target.files[0]
  if (!file) return
  if (!/\.xlsx$/i.test(file.name)) { showToast('请选择 .xlsx 文件', 'err'); return }
  importing.value = true
  const reader = new FileReader()
  reader.onload = async () => {
    try {
      const res = await api.importProducts({ filename: file.name, content: String(reader.result || '') }, store.token.trim())
      if (!res.ok) {
        showToast('导入失败：' + (res.data.error || res.status), 'err')
        return
      }
      importResult.value = res.data
      showToast('导入完成：新增 ' + res.data.created + '，更新 ' + res.data.updated + '，失败 ' + res.data.failed, res.data.failed ? 'err' : 'ok')
      page.value = 1
      await loadList()
    } catch (err) {
      showToast('导入失败：' + err.message, 'err')
    } finally {
      importing.value = false
    }
  }
  reader.onerror = () => { importing.value = false; showToast('读取文件失败', 'err') }
  reader.readAsDataURL(file)
}

// ---- 详情 ----
const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref('')
const detailFields = computed(() => {
  const it = detail.value || {}
  return [
    { lab: '商品编码', val: it.id, mono: true },
    { lab: '商品品名', val: it.name },
    { lab: '品牌', val: it.brand },
    { lab: '标题', val: it.title },
    { lab: '原类目', val: it.category },
    { lab: '本体类目', val: it.categoryName ? it.categoryName + (it.categoryCode ? '（' + it.categoryCode + '）' : '') : '' },
    { lab: '更新时间', val: it.updatedAt, mono: true }
  ]
})
const SOURCE_LABELS = { existing: '已有', rule: '规则提取', llm: '模型提取', import: 'Excel导入', manual: '人工' }
function sourceLabel(s) { return SOURCE_LABELS[s] || s || '—' }
function sourceClass(s) {
  if (s === 'llm') return 'src-llm'
  if (s === 'rule') return 'src-rule'
  if (s === 'import') return 'src-import'
  return 'ui-tag-gray'
}
function hideImg(e) { e.target.style.visibility = 'hidden' }

let detailReq = 0
async function loadDetail(id) {
  const seq = ++detailReq
  detailLoading.value = true
  detailError.value = ''
  detail.value = null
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
function goGovernance() { router.push('/admin/governance') }

watch(routeId, (id) => {
  if (id) loadDetail(id)
  else loadList()
}, { immediate: true })
</script>

<style scoped>
.flex-card { display: flex; flex-direction: column; min-height: 0; flex: 1; }
.prod-select { width: 150px; height: 34px; padding: 0 10px; }
.import-result { margin-bottom: 12px; padding: 10px 14px; background: var(--card2); border: 1px solid var(--line); border-radius: 8px; font-size: var(--font-size-aux); }
.import-head { display: flex; align-items: center; gap: 8px; }
.import-close { margin-left: auto; border: 0; background: none; cursor: pointer; font-size: 16px; color: var(--muted); }
.import-errors { margin: 6px 0 0 18px; color: var(--err); max-height: 120px; overflow: auto; }
.prod-path { font-size: var(--font-size-body); color: var(--txt); }
.prod-tip { font-size: var(--font-size-aux); color: var(--muted); }
.prod-miss { margin-top: 8px; font-size: var(--font-size-aux); color: var(--err); }
.src-llm { background: rgba(124,77,255,.12); color: #7c4dff; }
.src-rule { background: rgba(46,161,33,.12); color: var(--ok); }
.src-import { background: rgba(255,136,0,.12); color: var(--warn); }
</style>