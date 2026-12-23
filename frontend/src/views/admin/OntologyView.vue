<template>
  <section class="view" id="view-ontology">
    <div class="view-scroll view-col">
<ActionBar back back-label="返回编排中心" back-view="ontology" title="本体标准"
        :actions="[{ key: 'import', label: '导入本体', kind: 'primary' }]" @action="onAction" />
      <div class="card flex-card">
        <div class="ui-filter">
          <input type="text" id="ontSearch" v-model="kw" placeholder="搜索品类 / 别名 / 编码" @keydown.enter="doSearch">
          <button class="ui-btn ui-btn-default ui-btn-sm" id="ontSearchBtn" @click="doSearch">搜索</button>
        </div>
        <div id="ontHead" class="ont-head"><span>品类</span><span>编码</span><span>属性数</span><span>来源</span></div>
        <div class="list-scroll"><div id="ontList">
          <div v-if="!loaded" class="testing">加载中…</div>
          <div v-else-if="!items.length" class="kb-empty">没有匹配的本体品类。</div>
          <div v-else class="ont-row" v-for="(it, idx) in items" :key="idx">
            <div class="ont-line" @click="toggle(idx)">
              <span class="ont-name">{{ it.name || '—' }}</span>
              <span class="ont-code">{{ it.categoryCode || it.ontologyId || '—' }}</span>
              <span class="ont-num">{{ (it.attrs || []).length }} 项</span>
              <span class="ont-src" :title="it.source || ''">{{ it.source || '—' }}</span>
            </div>
            <div class="ont-detail" :class="{ open: openIdx === idx }">
              <div v-if="syns(it).length" class="ont-syn"><b>别名：</b>{{ syns(it).join('、') }}</div>
              <table v-if="(it.attrs || []).length" class="ui-table">
                <thead><tr><th>属性</th><th>类型</th><th>单位</th><th>可选值 / 示例</th><th>必填</th><th>备注</th></tr></thead>
                <tbody><tr v-for="(a, ai) in it.attrs" :key="ai">
                  <td>{{ a.name || '' }}</td><td>{{ a.type || '' }}</td><td>{{ a.unit || '' }}</td>
                  <td :class="{ 'ui-table-accent': vals(a).length }">{{ vals(a).join('、') }}</td>
                  <td>{{ a.required ? '是' : '' }}</td><td>{{ a.note || '' }}</td>
                </tr></tbody>
              </table>
              <div v-if="(it.exclusions || []).length" class="ont-excl"><b>排除：</b>{{ it.exclusions.join('；') }}</div>
              <div v-if="it.source" class="ont-excl"><b>来源：</b>{{ String(it.source) }}</div>
              <div v-if="!extended(it)" class="ont-syn">该条目无扩展属性。</div>
            </div>
          </div>
        </div></div>
        <Pager :page="o.page" :pages="o.pages" :total="o.total" :size="o.size"
          @page="onPage" @size="onSize" />
      </div>
    </div>
    <OntologyImportModal :visible="showImport" @update:visible="showImport = $event" @updated="onImported" />
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { store } from '../../store'
import { api } from '../../api'
import Pager from '../../components/Pager.vue'
import ActionBar from '../../components/dash/ActionBar.vue'
import OntologyImportModal from '../../components/OntologyImportModal.vue'

const o = computed(() => store.ont)
const items = computed(() => o.value.items || [])
const kw = ref('')
const loaded = ref(false)
const openIdx = ref(-1)
const showImport = ref(false)

function syns(it) { return (it.synonyms || []).filter(Boolean) }
function vals(a) { return (a.values || []).concat(a.examples || []) }
function extended(it) {
  return syns(it).length || (it.attrs || []).length || (it.exclusions || []).length || !!it.source
}
function toggle(idx) { openIdx.value = openIdx.value === idx ? -1 : idx }

async function loadOntology() {
  const target = o.value
  try {
    const d = await api.ontologyList(target.page, target.size, target.q)
    target.total = d.total || 0
    target.page = d.page || 1
    target.pages = d.pages || 1
    target.size = d.size || 20
    target.items = d.items || []
  } catch (e) {
    loaded.value = true
    return
  }
  loaded.value = true
  openIdx.value = -1
}
function doSearch() { o.value.q = kw.value.trim(); o.value.page = 1; loadOntology() }
function onPage(pg) { o.value.page = pg; loadOntology() }
function onSize(sz) { o.value.size = sz; o.value.page = 1; loadOntology() }
function onAction(key) { if (key === 'import') showImport.value = true }
function onImported() { o.value.page = 1; loadOntology() }

watch(() => o.value.items.length, (n) => { if (n === 0 && !loaded.value) loadOntology() }, { immediate: true })
</script>
