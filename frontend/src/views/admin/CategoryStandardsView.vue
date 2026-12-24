<template>
  <section class="view" id="view-category-standards">
    <div class="view-scroll view-col cs-page">
      <ActionBar title="品类标准" :actions="[{ key: 'import', label: '导入类目属性表', kind: 'primary' }, { key: 'records', label: '导入记录' }]" @action="onAction" />

      <div class="cs-hero">
        <div class="cs-hero-main">
          <h2>本体品类标准</h2>
          <p>从一级类目逐级查看标准品类，最终查看该品类的标准商品属性。</p>
          <div class="cs-stats">
            <span><b>{{ rootCount }}</b> 个一级类目</span>
            <i></i>
            <span><b>{{ totalCategories }}</b> 个标准品类</span>
            <i></i>
            <span><b>{{ totalAttrs }}</b> 项标准属性</span>
          </div>
        </div>
        <div class="cs-search">
          <input v-model="keyword" type="text" placeholder="搜索品类名称、编码或路径" @keydown.enter="doSearch">
          <button class="ui-btn ui-btn-primary" @click="doSearch">搜索</button>
          <button v-if="searchMode" class="ui-btn" @click="clearSearch">清除</button>
        </div>
      </div>

      <nav class="cs-crumbs" aria-label="品类路径">
        <button class="cs-crumb" :class="{ current: !crumbs.length && !detailActive && !searchMode }" @click="goRoot">全部品类</button>
        <template v-for="(c, i) in visibleCrumbs" :key="c.path">
          <span class="cs-sep">›</span>
          <button class="cs-crumb" :class="{ current: i === visibleCrumbs.length - 1 }" @click="goCrumb(i)">{{ c.name }}</button>
        </template>
        <span v-if="searchMode" class="cs-search-tip">搜索“{{ lastKeyword }}”</span>
      </nav>

      <div v-if="error" class="cs-state cs-error">
        <span>{{ error }}</span>
        <button class="ui-btn" @click="retry">重新加载</button>
      </div>

      <div v-else-if="detailActive" class="cs-panel cs-detail">
        <div v-if="detailLoading" class="cs-state">正在加载品类参数…</div>
        <template v-else-if="detail">
          <div class="cs-detail-head">
            <div class="cs-detail-title">
              <div>
                <h3>{{ detail.name || '—' }}</h3>
                <div class="cs-detail-meta">
                  <span class="cs-code">{{ detail.categoryCode || detail.ontologyId || '—' }}</span>
                  <span v-if="detail.modelingDepth" class="cs-badge">{{ detail.modelingDepth }}</span>
                  <span v-if="detail.source" class="cs-source">来源：{{ detail.source }}</span>
                </div>
              </div>
              <button class="ui-btn" @click="backFromDetail">返回上级</button>
            </div>
            <div class="cs-detail-stats">
              <span>共 <b>{{ detailAttrCount }}</b> 项属性</span>
              <span>必填 <b>{{ detail.requiredCount || 0 }}</b> 项</span>
            </div>
            <div v-if="detailPathParts.length" class="cs-detail-path">品类路径：{{ detailPathParts.join(' / ') }}</div>
          </div>

          <div v-if="detailAttrs.length" class="cs-table-wrap">
            <table class="cs-table">
              <thead>
                <tr>
                  <th style="min-width:150px">属性名称</th>
                  <th style="width:110px">属性代码</th>
                  <th style="width:76px">类型</th>
                  <th style="width:64px">必填</th>
                  <th style="width:80px">单位</th>
                  <th style="min-width:180px">可选值</th>
                  <th style="min-width:120px">示例</th>
                  <th style="min-width:140px">对象引用</th>
                  <th style="min-width:180px">属性说明</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(a, i) in detailAttrs" :key="a.attrCode || a.name || i">
                  <td class="cs-attr-name">{{ a.name || '—' }}</td>
                  <td class="cs-mono">{{ a.attrCode || '—' }}</td>
                  <td>{{ a.type || '—' }}</td>
                  <td>
                    <span v-if="a.required" class="cs-required">必填</span>
                    <span v-else class="cs-muted">否</span>
                  </td>
                  <td>{{ a.unit || '—' }}</td>
                  <td>
                    <template v-if="(a.values || []).length">
                      <span v-for="v in a.values" :key="v" class="cs-val">{{ v }}</span>
                    </template>
                    <span v-else class="cs-muted">—</span>
                  </td>
                  <td>
                    <template v-if="(a.examples || []).length">
                      <span v-for="v in a.examples" :key="v" class="cs-val muted">{{ v }}</span>
                    </template>
                    <span v-else class="cs-muted">—</span>
                  </td>
                  <td>{{ a.ref || '—' }}</td>
                  <td class="cs-note">{{ a.note || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-else class="cs-state">该品类暂无标准参数。</div>
        </template>
        <div v-else class="cs-state">未找到该品类参数。</div>
      </div>

      <div v-else-if="loading" class="cs-panel cs-state">加载中…</div>

      <div v-else-if="searchMode" class="cs-panel">
        <div class="cs-section-head">
          <h3>搜索结果</h3>
          <span>共匹配 {{ searchMatched }} 个标准品类{{ searchMatched > 80 ? '，展示前 80 个' : '' }}</span>
        </div>
        <div v-if="items.length" class="cs-leaf-list">
          <button v-for="it in items" :key="it.path" class="cs-leaf-row" @click="openLeaf(it)">
            <div class="cs-leaf-main">
              <span class="cs-leaf-name">{{ it.name }}</span>
              <span class="cs-leaf-path">{{ it.path }}</span>
            </div>
            <div class="cs-leaf-meta">
              <span class="cs-mono">{{ it.code }}</span>
              <span>{{ it.attrCount }} 项属性</span>
              <span class="cs-arrow">›</span>
            </div>
          </button>
        </div>
        <div v-else class="cs-state">没有匹配的标准品类，换个关键词试试。</div>
      </div>

      <div v-else class="cs-panel">
        <div class="cs-section-head">
          <h3>{{ sectionTitle }}</h3>
          <span>{{ sectionSubtitle }}</span>
        </div>

        <div v-if="level === 0" class="cs-l1-grid">
          <button v-for="(it, idx) in items" :key="it.path" class="cs-l1-card" @click="openNode(it)">
            <span class="cs-l1-index">{{ String(idx + 1).padStart(2, '0') }}</span>
            <span class="cs-l1-name">{{ it.name }}</span>
            <span class="cs-l1-meta">{{ it.leafCount }} 个标准品类</span>
            <span class="cs-l1-foot">
              <span>{{ it.childCount }} 个二级类目</span>
              <span class="cs-arrow">›</span>
            </span>
          </button>
        </div>

        <div v-else-if="items.length" class="cs-child-list">
          <button v-for="it in items" :key="it.path" class="cs-child-row" @click="openNode(it)">
            <div class="cs-child-main">
              <span class="cs-child-name">{{ it.name }}</span>
              <span v-if="it.hasChildren" class="cs-muted">{{ it.childCount }} 个下级类目</span>
              <span v-else class="cs-muted">四级标准品类</span>
            </div>
            <div class="cs-child-meta">
              <span v-if="it.hasChildren">{{ it.leafCount }} 个标准品类</span>
              <template v-else>
                <span class="cs-mono">{{ it.code }}</span>
                <span>{{ it.attrCount }} 项属性</span>
                <span v-if="it.modelingDepth" class="cs-badge">{{ it.modelingDepth }}</span>
              </template>
              <span class="cs-arrow">›</span>
            </div>
          </button>
        </div>
        <div v-else class="cs-state">该层级暂无可展示的类目。</div>
      </div>
    </div>

    <OntologyImportModal :visible="showImport" :initial-records="initialRecords" @update:visible="showImport = $event" @updated="onImported" />
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '../../api'
import { showToast } from '../../store'
import ActionBar from '../../components/dash/ActionBar.vue'
import OntologyImportModal from '../../components/OntologyImportModal.vue'

const rootCount = ref(0)
const totalCategories = ref(0)
const totalAttrs = ref(0)
const items = ref([])
const level = ref(0)
const parentPath = ref('')
const crumbs = ref([])
const keyword = ref('')
const lastKeyword = ref('')
const searchMode = ref(false)
const searchMatched = ref(0)
const loading = ref(false)
const error = ref('')
const detail = ref(null)
const detailLoading = ref(false)
const showImport = ref(false)
const initialRecords = ref(false)

const detailActive = computed(() => detail.value !== null || detailLoading.value)
const detailAttrs = computed(() => (detail.value && Array.isArray(detail.value.attrs)) ? detail.value.attrs : [])
const detailAttrCount = computed(() => detail.value ? (detail.value.attrCount ?? detailAttrs.value.length) : 0)
const detailPathParts = computed(() => String((detail.value && detail.value.path) || '').split('>').filter(Boolean))
const visibleCrumbs = computed(() => {
  if (detailActive.value && detail.value) return detail.value.crumbs || []
  if (searchMode.value) return []
  return crumbs.value || []
})

const levelNames = ['一级类目', '二级类目', '三级类目', '四级标准品类']
const sectionTitle = computed(() => levelNames[Math.min(level.value, levelNames.length - 1)] || '类目列表')
const sectionSubtitle = computed(() => {
  if (level.value === 0) return `共 ${items.value.length} 个一级类目`
  if (level.value >= 3) return `共 ${items.value.length} 个标准品类，点击查看标准商品属性`
  return `共 ${items.value.length} 个${levelNames[level.value] || '下级类目'}`
})

function applyTotals(d) {
  if (d.rootCount !== undefined) rootCount.value = d.rootCount
  if (d.totalCategories !== undefined) totalCategories.value = d.totalCategories
  if (d.totalAttrs !== undefined) totalAttrs.value = d.totalAttrs
}

async function loadTree(path = '') {
  loading.value = true
  error.value = ''
  detailLoading.value = false
  detail.value = null
  searchMode.value = false
  try {
    const d = await api.ontologyTree(path)
    if (!d || d.ok === false) {
      error.value = (d && d.error) || '类目目录加载失败'
      return
    }
    applyTotals(d)
    parentPath.value = path
    // 接口返回的 level 是当前父节点层级：0 为一级类目首页，1 展示二级，2 展示三级，3 展示四级标准品类
    level.value = Number(d.level || 0)
    items.value = d.items || []
    crumbs.value = d.crumbs || []
  } catch (e) {
    error.value = '类目目录加载失败，请重试'
  } finally {
    loading.value = false
  }
}

async function refreshRootMeta() {
  try {
    const d = await api.ontologyTree('')
    if (d && d.ok) applyTotals(d)
  } catch (e) { /* 仅刷新统计，失败不影响当前内容 */ }
}

async function openNode(node) {
  if (!node) return
  if (!node.hasChildren) {
    openLeaf(node)
    return
  }
  await loadTree(node.path)
}

async function openLeaf(node) {
  detailLoading.value = true
  detail.value = null
  searchMode.value = false
  error.value = ''
  try {
    const d = await api.ontologyDetail(node.code)
    if (d && d.ok && d.item) {
      detail.value = d.item
    } else {
      showToast((d && d.error) || '该品类不存在或已更新', 'err')
      await loadTree(parentPath.value)
    }
  } catch (e) {
    showToast('品类参数加载失败，请重试', 'err')
    detail.value = null
  } finally {
    detailLoading.value = false
  }
}

async function doSearch() {
  const q = keyword.value.trim()
  if (!q) {
    clearSearch()
    return
  }
  lastKeyword.value = q
  loading.value = true
  error.value = ''
  detail.value = null
  searchMode.value = true
  parentPath.value = ''
  try {
    const d = await api.ontologyTree('', q)
    if (!d || d.ok === false) {
      error.value = (d && d.error) || '搜索失败'
      items.value = []
      return
    }
    items.value = d.items || []
    searchMatched.value = d.matched || items.value.length
  } catch (e) {
    error.value = '搜索失败，请重试'
    items.value = []
  } finally {
    loading.value = false
  }
}

function clearSearch() {
  keyword.value = ''
  lastKeyword.value = ''
  searchMode.value = false
  items.value = []
  loadTree('')
}

async function goRoot() {
  if (searchMode.value) keyword.value = ''
  await loadTree('')
}

async function goCrumb(index) {
  if (detailActive.value) {
    const list = visibleCrumbs.value
    if (index === list.length - 1) return
    detail.value = null
    detailLoading.value = false
    keyword.value = ''
    await loadTree(list[index].path)
    return
  }
  if (searchMode.value) {
    keyword.value = ''
    searchMode.value = false
  }
  const list = visibleCrumbs.value
  if (index === list.length - 1) return
  await loadTree(index < 0 ? '' : list[index].path)
}

async function backFromDetail() {
  const list = visibleCrumbs.value
  detail.value = null
  if (list.length >= 2) {
    await loadTree(list[list.length - 2].path)
  } else {
    await loadTree('')
  }
}

function retry() {
  if (searchMode.value) doSearch()
  else if (detail.value) openLeaf(detail.value)
  else loadTree(parentPath.value)
}

function onAction(key) {
  if (key === 'import') {
    initialRecords.value = false
    showImport.value = true
  } else if (key === 'records') {
    initialRecords.value = true
    showImport.value = true
  }
}

async function onImported() {
  if (detail.value && detail.value.categoryCode) {
    const d = await api.ontologyDetail(detail.value.categoryCode)
    if (d && d.ok && d.item) {
      detail.value = d.item
      refreshRootMeta()
      return
    }
    showToast('当前品类已不存在，已返回一级类目', 'warn')
    await loadTree('')
    return
  }
  if (searchMode.value) {
    keyword.value = ''
    await loadTree('')
    return
  }
  await loadTree(parentPath.value)
  if (error.value && parentPath.value) await loadTree('')
}

onMounted(() => loadTree(''))
</script>

<style scoped>
.cs-page { gap: 12px; }
.cs-hero { flex: 0 0 auto; display: flex; align-items: center; justify-content: space-between; gap: 24px; padding: 20px 22px; background: var(--card); border: 1px solid var(--line); border-radius: var(--radius-lg); box-shadow: var(--shadow-card); }
.cs-hero-main { min-width: 0; }
.cs-hero h2 { font-size: var(--font-size-lead); font-weight: 650; color: var(--txt); margin-bottom: 4px; }
.cs-hero p { margin: 0 0 12px; color: var(--muted); font-size: var(--font-size-body); }
.cs-stats { display: flex; align-items: center; gap: 12px; color: var(--muted); font-size: var(--font-size-sm); flex-wrap: wrap; }
.cs-stats b { font-family: var(--font-mono); color: var(--brand); font-size: var(--font-size-section); font-weight: 650; margin-right: 2px; }
.cs-stats i { width: 1px; height: 14px; background: var(--line); }
.cs-search { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }
.cs-search input { width: 260px; height: 34px; padding: 0 10px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--card); color: var(--txt); font-size: var(--font-size-body); outline: none; }
.cs-search input:focus { border-color: var(--brand); box-shadow: 0 0 0 2px var(--color-primary-bg); }
.cs-crumbs { flex: 0 0 auto; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; min-height: 28px; padding: 2px 2px 0; }
.cs-crumb { border: 0; background: none; padding: 2px 4px; color: var(--muted); font-size: var(--font-size-sm); cursor: pointer; border-radius: var(--radius-sm); }
.cs-crumb:hover { color: var(--brand); background: var(--color-primary-bg); }
.cs-crumb.current { color: var(--txt); font-weight: 600; cursor: default; }
.cs-sep { color: var(--dim); font-size: var(--font-size-body); }
.cs-search-tip { margin-left: 8px; color: var(--muted); font-size: var(--font-size-sm); }
.cs-panel { flex: 0 0 auto; background: var(--card); border: 1px solid var(--line); border-radius: var(--radius-lg); box-shadow: var(--shadow-card); padding: 18px 20px 20px; }
.cs-section-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
.cs-section-head h3 { font-size: var(--font-size-section); font-weight: 650; color: var(--txt); }
.cs-section-head span { color: var(--muted); font-size: var(--font-size-sm); }

/* 一级类目 13 个卡片 */
.cs-l1-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.cs-l1-card { position: relative; display: flex; flex-direction: column; align-items: flex-start; gap: 4px; min-height: 144px; padding: 16px 16px 14px; border: 1px solid var(--line); border-radius: var(--radius-lg); background: var(--card); cursor: pointer; text-align: left; transition: border-color .15s, box-shadow .15s, transform .15s; }
.cs-l1-card:hover { border-color: var(--brand); box-shadow: 0 6px 18px rgba(51,112,255,.12); transform: translateY(-1px); }
.cs-l1-index { font-family: var(--font-mono); font-size: var(--font-size-sm); color: var(--brand); background: var(--color-primary-bg); border-radius: var(--radius-sm); padding: 1px 6px; margin-bottom: 6px; }
.cs-l1-name { font-size: var(--font-size-section); font-weight: 650; color: var(--txt); }
.cs-l1-meta { color: var(--muted); font-size: var(--font-size-sm); }
.cs-l1-foot { display: flex; align-items: center; justify-content: space-between; width: 100%; margin-top: auto; padding-top: 10px; border-top: 1px solid var(--line2); color: var(--muted); font-size: var(--font-size-sm); }
.cs-arrow { color: var(--brand); font-size: var(--font-size-page); line-height: 1; }

/* 二~四级列表 */
.cs-child-list { display: flex; flex-direction: column; }
.cs-child-row { display: flex; align-items: center; justify-content: space-between; gap: 16px; width: 100%; padding: 14px 12px; border: 0; border-bottom: 1px solid var(--line2); background: none; cursor: pointer; text-align: left; transition: background .12s; }
.cs-child-row:last-child { border-bottom: 0; }
.cs-child-row:hover { background: var(--card2); }
.cs-child-main { display: flex; align-items: center; gap: 12px; min-width: 0; flex-wrap: wrap; }
.cs-child-name { font-size: var(--font-size-body); font-weight: 600; color: var(--txt); }
.cs-child-meta { display: flex; align-items: center; gap: 12px; flex: 0 0 auto; color: var(--muted); font-size: var(--font-size-sm); }
.cs-muted { color: var(--dim); font-size: var(--font-size-sm); }
.cs-mono { font-family: var(--font-mono); font-size: var(--font-size-sm); color: var(--muted); }
.cs-badge { display: inline-flex; align-items: center; padding: 1px 7px; border-radius: var(--radius-pill); background: var(--color-primary-bg); color: var(--brand); font-size: var(--font-size-aux); font-weight: 600; }

/* 搜索结果 */
.cs-leaf-list { display: flex; flex-direction: column; }
.cs-leaf-row { display: flex; align-items: center; justify-content: space-between; gap: 16px; width: 100%; padding: 12px; border: 0; border-bottom: 1px solid var(--line2); background: none; text-align: left; cursor: pointer; }
.cs-leaf-row:hover { background: var(--card2); }
.cs-leaf-main { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.cs-leaf-name { font-size: var(--font-size-body); font-weight: 600; color: var(--txt); }
.cs-leaf-path { color: var(--muted); font-size: var(--font-size-sm); }
.cs-leaf-meta { display: flex; align-items: center; gap: 12px; flex: 0 0 auto; color: var(--muted); font-size: var(--font-size-sm); }

/* 品类参数详情 */
.cs-detail-head { padding-bottom: 14px; border-bottom: 1px solid var(--line2); margin-bottom: 14px; }
.cs-detail-title { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.cs-detail-title h3 { font-size: var(--font-size-page); font-weight: 650; color: var(--txt); margin-bottom: 6px; }
.cs-detail-meta { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; color: var(--muted); font-size: var(--font-size-sm); }
.cs-code { font-family: var(--font-mono); color: var(--muted); }
.cs-source { color: var(--muted); }
.cs-detail-stats { display: flex; align-items: center; gap: 18px; margin-top: 12px; color: var(--muted); font-size: var(--font-size-sm); }
.cs-detail-stats b { color: var(--brand); font-family: var(--font-mono); font-size: var(--font-size-section); }
.cs-detail-path { margin-top: 8px; color: var(--muted); font-size: var(--font-size-sm); }
.cs-table-wrap { width: 100%; overflow-x: auto; }
.cs-table { width: 100%; border-collapse: collapse; font-size: var(--font-size-sm); }
.cs-table th { padding: 10px 10px; background: var(--card2); color: var(--muted); font-weight: 600; text-align: left; white-space: nowrap; border-bottom: 1px solid var(--line); }
.cs-table td { padding: 10px 10px; border-bottom: 1px solid var(--line2); color: var(--txt); vertical-align: top; line-height: 1.55; }
.cs-table tbody tr:hover { background: var(--card2); }
.cs-attr-name { font-weight: 600; white-space: nowrap; }
.cs-required { display: inline-block; padding: 0 6px; border-radius: var(--radius-sm); background: rgba(255,136,0,.12); color: #d97706; font-size: var(--font-size-aux); font-weight: 600; white-space: nowrap; }
.cs-val { display: inline-block; margin: 0 6px 4px 0; padding: 1px 7px; border-radius: var(--radius-sm); background: var(--card2); color: var(--txt); font-size: var(--font-size-aux); }
.cs-val.muted { color: var(--muted); }
.cs-note { color: var(--muted); }
.cs-state { padding: 28px 12px; text-align: center; color: var(--muted); font-size: var(--font-size-body); }
.cs-error { display: flex; align-items: center; justify-content: center; gap: 12px; flex-direction: column; background: var(--card); border: 1px solid var(--line); border-radius: var(--radius-lg); }
.cs-error span { color: var(--danger); }

@media (max-width: 980px) {
  .cs-hero { flex-direction: column; align-items: stretch; }
  .cs-search input { width: 100%; flex: 1; }
  .cs-child-row, .cs-leaf-row { align-items: flex-start; flex-direction: column; }
  .cs-child-meta, .cs-leaf-meta { flex-wrap: wrap; }
}
</style>