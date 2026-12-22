<template>
  <section class="view active" id="view-kb">
    <div class="view-scroll view-col">
      <div class="ui-crumb"><button class="ui-crumb-link" @click="goto('ontology')">编排中心</button><span class="ui-tag ui-tag-blue">RAG</span>
        <div class="ui-actions">
          <button class="ui-btn ui-btn-default ui-btn-sm" id="kbSaveBtn" @click="saveKB">保存知识库</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" id="kbAddBtn" @click="addItem">+ 新增一条</button>
        </div>
      </div>
      <div class="card">
        <h4>检索测试</h4>
        <div class="ui-filter tight">
          <input type="text" id="kbQuery" class="grow" v-model="query" placeholder="例如：招牌拿铁多少钱？" @keydown.enter="doSearch">
          <button class="ui-btn ui-btn-default ui-btn-sm" id="kbSearchBtn" @click="doSearch">检索一下</button>
        </div>
        <div id="kbSearchResult" class="kb-result">
          <div v-if="searchMsg" class="kb-empty" v-text="searchMsg"></div>
          <div v-for="(h, i) in hits" :key="i" class="kb-hit">
            <div class="kb-hit-head"><span class="kb-hit-title">{{ h.title || ('知识 ' + h.id) }}</span><span class="kb-score">相关度 {{ h.score }}</span></div>
            <div class="kb-hit-body">{{ h.content }}</div>
          </div>
        </div>
      </div>
      <div class="card flex-card kb-entries">
        <h4>知识条目 <span id="kbTotal" class="ui-count">共 {{ kb.length }} 条</span><span id="kbDirtyInfo" class="ui-filter-count">{{ store.kbDirty ? '有未保存的改动' : '' }}</span></h4>
        <div class="list-scroll"><div id="kbList">
          <div v-if="!kb.length" class="kb-empty">还没有知识条目，点「+ 新增一条」开始。</div>
          <div v-for="(it, i) in pageItems" :key="it.id" class="kbitem">
            <div class="kbitem-head">
              <span class="kbnum">{{ pageStart + i + 1 }}</span>
              <input type="text" class="kb-title" v-model="it.title" placeholder="条目标题，例如：营业时间" @input="markKbDirty">
              <button class="kb-del" title="删除这条" @click="delItem(it.id)">×</button>
            </div>
            <textarea class="kb-content" rows="2" v-model="it.content" placeholder="这条知识的具体内容，写成明确的事实" @input="markKbDirty"></textarea>
          </div>
        </div></div>
      </div>
      <div id="kbPagerWrap">
        <div class="ui-pager" v-if="kb.length">
          <button class="ui-pager-item" :disabled="kbPage <= 1" @click="kbPage > 1 && (kbPage--)">‹</button>
          <span class="ui-filter-count">第 {{ kbPage }} / {{ kbPages }} 页</span>
          <button class="ui-pager-item" :disabled="kbPage >= kbPages" @click="kbPage < kbPages && (kbPage++)">›</button>
          <select class="ui-pager-size" :value="kbSize" @change="setKbSize($event)">
            <option v-for="s in [5,8,10,20,50]" :key="s" :value="s">{{ s }} 条/页</option>
          </select>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { store, showToast } from '../../store'
import { api } from '../../api'

const kb = computed(() => store.kb)
const kbPage = computed({ get: () => store.kbPage, set: v => { store.kbPage = v } })
const kbSize = computed(() => store.kbSize)
const kbPages = computed(() => Math.max(1, Math.ceil(kb.value.length / kbSize.value)))
const pageStart = computed(() => (kbPage.value - 1) * kbSize.value)
const pageItems = computed(() => kb.value.slice(pageStart.value, pageStart.value + kbSize.value))

const query = ref('')
const hits = ref([])
const searchMsg = ref('')

watch(kbPages, (pages) => { if (kbPage.value > pages) kbPage.value = pages })

function markKbDirty() { store.kbDirty = true }
function delItem(id) {
  if (!confirm('删除这条知识？记得点「保存知识库」才生效。')) return
  const i = kb.value.findIndex(x => x.id === id)
  if (i >= 0) kb.value.splice(i, 1)
  markKbDirty()
}
function addItem() {
  kb.value.push({ id: Date.now(), title: '', content: '' })
  kbPage.value = Math.ceil(kb.value.length / kbSize.value)
  markKbDirty()
}
function setKbSize(e) { store.kbSize = Number(e.target.value); store.kbPage = 1 }
function goto(view) { window.dispatchEvent(new CustomEvent('cs-goto', { detail: view })) }

async function saveKB() {
  if (!store.token.trim()) { showToast('请先在右上角填写管理口令', 'err'); return }
  const items = kb.value.filter(x => x.title.trim() || x.content.trim())
  if (!items.length && kb.value.length) { showToast('请至少填写一条内容完整的信息', 'err'); return }
  try {
    const res = await api.saveKb(items, store.token.trim())
    if (res.ok) {
      store.kb = (res.data.items || []).map(x => ({ id: x.id, title: x.title || '', content: x.content || '' }))
      store.kbDirty = false
      showToast('知识库已保存 · 访客下次提问生效', 'ok')
    } else {
      showToast('保存失败：' + (res.data.error || res.status), 'err')
    }
  } catch (e) {
    showToast('保存失败：' + e.message, 'err')
  }
}

async function doSearch() {
  const q = query.value.trim()
  if (!q) { showToast('先输入一个问题', 'err'); return }
  hits.value = []
  searchMsg.value = '检索中…'
  try {
    const d = await api.kbSearch(q)
    if (!d.hits || !d.hits.length) { hits.value = []; searchMsg.value = '没有命中知识库条目，客服会按编排口径回答。'; return }
    searchMsg.value = ''
    hits.value = d.hits
  } catch (e) {
    hits.value = []
    searchMsg.value = '检索失败：' + e.message
  }
}

async function loadKB() {
  try {
    const d = await api.kb()
    store.kb = (d.items || []).map(x => ({ id: x.id, title: x.title || '', content: x.content || '' }))
    store.kbDirty = false
  } catch (e) {
    showToast('知识库加载失败：' + e.message, 'err')
  }
}
watch(() => store.kb.length, (n) => { if (n === 0) loadKB() }, { immediate: true })
loadKB()
</script>
