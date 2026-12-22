<template>
  <section class="view" id="view-products">
    <div class="view-scroll view-col">
      <div v-if="!detail" id="prodListPane" class="flex-card">
        <ActionBar back back-label="返回工作台" back-view="overview" title="商品中心" :subtitle="totalText" />
        <div class="ui-filter">
          <input type="text" id="prodSearch" v-model="kw" placeholder="搜索商品品名 / 品牌 / 类目" @keydown.enter="doSearch">
          <button class="ui-btn ui-btn-default ui-btn-sm" id="prodSearchBtn" @click="doSearch">搜索</button>
        </div>
        <div class="list-scroll">
          <table class="ui-table">
            <thead><tr><th>主图</th><th>商品品名</th><th>品牌</th><th>类目</th><th>标题</th><th>动态属性</th></tr></thead>
            <tbody id="prodRows">
              <tr v-for="it in items" :key="it.id" class="ui-table-row-click" @click="openProduct(it.id)">
                <td><img class="ui-table-thumb" :src="it.image || ''" :alt="it.name || ''" loading="lazy" @error="hideImg"></td>
                <td><div class="ui-table-main">{{ it.name || '—' }}</div><div class="ui-table-sub">{{ it.id || '' }}</div></td>
                <td>{{ it.brand || '—' }}</td>
                <td><span class="ui-table-tag">{{ it.category || '—' }}</span></td>
                <td class="ui-table-ellipsis" :title="it.title || ''">{{ it.title || '—' }}</td>
                <td><span class="ui-table-num">{{ it.attrCount || 0 }} 项</span></td>
              </tr>
            </tbody>
          </table>
          <div class="ui-table-empty" id="prodEmpty" v-if="!items.length" v-text="emptyText"></div>
        </div>
        <Pager :page="p.page" :pages="p.pages" :total="p.total" :size="p.size"
          @page="onPage" @size="onSize" />
      </div>
      <div v-else id="prodDetailPane" class="prod-detail">
        <ActionBar back use-emit-back back-label="返回商品列表" title="商品详情" @back="backToList" />
        <div class="prod-detail-head"><h3 class="ui-page-title">{{ detail.name || '—' }}</h3></div>
        <div class="prod-detail-grid">
          <img class="prod-hero" :src="detail.image || ''" :alt="detail.name || ''" @error="hideImg">
          <div class="prod-fields">
            <div class="prod-field" v-for="f in fixedFields" :key="f.lab">
              <div class="lab">{{ f.lab }}</div>
              <div class="val" :class="{ mono: f.mono }">{{ f.val || '—' }}</div>
            </div>
          </div>
        </div>
        <div class="prod-section">
          <h4>动态属性 <span class="ui-table-tag">{{ (detail.attrs || []).length }} 项</span></h4>
          <table v-if="(detail.attrs || []).length" class="ui-table">
            <thead><tr><th>属性名</th><th>属性值</th></tr></thead>
            <tbody><tr v-for="(a, i) in detail.attrs" :key="i"><td>{{ a.name }}</td><td>{{ a.value }}</td></tr></tbody>
          </table>
          <div v-else class="ui-table-empty" style="padding:20px">该商品无动态属性。</div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { store, showToast } from '../../store'
import { api } from '../../api'
import Pager from '../../components/Pager.vue'
import ActionBar from '../../components/dash/ActionBar.vue'

const p = computed(() => store.prod)
const items = computed(() => p.value.items || [])
const totalText = computed(() => '共 ' + (p.value.total || 0).toLocaleString() + ' 条')
const emptyText = ref('没有匹配的商品。')
const kw = ref('')
const detail = ref(null)
const fixedFields = computed(() => {
  const it = detail.value || {}
  return [
    { lab: '商品编码', val: it.id, mono: true }, { lab: '商品品名', val: it.name },
    { lab: '品牌', val: it.brand }, { lab: '类目', val: it.category }, { lab: '标题', val: it.title }
  ]
})

let loadSeq = 0
async function loadProducts() {
  const seq = ++loadSeq
  const target = p.value
  let d
  try {
    d = await api.products(target.page, target.size, target.q)
  } catch (e) {
    if (seq !== loadSeq) return
    target.items = []
    emptyText.value = '商品库加载失败：' + e.message
    return
  }
  if (seq !== loadSeq) return
  target.total = d.total || 0
  target.page = d.page || 1
  target.pages = d.pages || 1
  target.size = d.size || 5
  target.items = d.items || []
  target.loaded = true
  emptyText.value = '没有匹配的商品。'
}
function doSearch() { p.value.q = kw.value.trim(); p.value.page = 1; loadProducts() }
function onPage(pg) { p.value.page = pg; loadProducts() }
function onSize(sz) { p.value.size = sz; p.value.page = 1; loadProducts() }
function backToList() { detail.value = null }
function hideImg(e) { e.target.style.visibility = 'hidden' }

async function openProduct(id) {
  try {
    const d = await api.productDetail(id)
    if (!d.found) { showToast('商品不存在', 'err'); return }
    detail.value = d.item
  } catch (e) {
    showToast('详情加载失败：' + e.message, 'err')
  }
}

watch(() => p.value.loaded, (loaded) => { if (!loaded) loadProducts() }, { immediate: true })
</script>
