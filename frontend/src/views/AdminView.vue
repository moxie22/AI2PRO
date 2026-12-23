<template>
  <div class="app">
    <aside class="sidebar">
      <div class="brand"><h1><span class="logo">C</span>管理后台</h1></div>
      <nav class="nav">
        <template v-for="mod in modules" :key="mod.key">
          <button class="nav-mod" :class="{ open: openModule === mod.key }" @click="openFirst(mod.key)">
            <span v-html="mod.icon"></span>{{ mod.label }}
          </button>
          <div class="nav-sub" :class="{ open: openModule === mod.key }">
            <button v-for="item in mod.items" :key="item.view" class="nav-item"
              :class="{ active: currentView === item.view }"
              :data-view="item.view" @click="goView(item.view)">{{ item.title }}</button>
          </div>
        </template>
      </nav>
      <div class="side-foot"><a href="/" target="_blank">打开网站首页 ↗</a></div>
    </aside>

    <main class="main">
      <header class="topbar">
        <div class="version-pill"><code id="versionCode">{{ versionCode }}</code></div>
        <div class="spacer"></div>
        <div class="token-wrap"><span>口令</span><input type="text" id="token" v-model="store.token"
          placeholder="ADMIN_TOKEN" autocomplete="off" @input="persistToken">
          <label class="remember"><input type="checkbox" id="remember" v-model="store.remember" @change="persistToken">记住</label></div>
        <button class="ui-btn ui-btn-default ui-btn-sm" id="reloadBtn" @click="reloadAll">重新加载</button>
        <button class="ui-btn ui-btn-primary" id="saveBtn" :class="{ hot: store.dirty }" @click="saveConfig">
          保存配置<span class="dirty" id="dirtyTag" :style="{ display: store.dirty ? 'inline-block' : 'none' }"></span>
        </button>
      </header>

      <component :is="activeComponent" />
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { store, VIEW_MODULE, VALID_VIEWS, restoreToken, persistToken, loadAll, showToast, markClean } from '../store'
import { api } from '../api'
import { mountWidget } from '../widget'
import OverviewView from './admin/OverviewView.vue'
import ServiceView from './admin/ServiceView.vue'
import ConversationView from './admin/ConversationView.vue'
import ProductsView from './admin/ProductsView.vue'
import GovernanceView from './admin/GovernanceView.vue'
import OntologyView from './admin/OntologyView.vue'
import KbView from './admin/KbView.vue'
import ToolsView from './admin/ToolsView.vue'
import AgentView from './admin/AgentView.vue'

const route = useRoute()
const router = useRouter()

const modules = [
  { key: 'workspace', label: '工作台', icon: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>', items: [{ view: 'overview', title: '工作台驾驶舱' }] },
  { key: 'service', label: '客服中心', icon: '<svg viewBox="0 0 24 24"><path d="M4 5h16v12H8l-4 4V5z"/><path d="M8 10h8M8 13h5"/></svg>', items: [{ view: 'service', title: '客服配置' }, { view: 'conversations', title: '对话管理' }] },
  { key: 'product', label: '商品中心', icon: '<svg viewBox="0 0 24 24"><path d="M3 7l9-4 9 4-9 4-9-4z"/><path d="M3 7v10l9 4 9-4V7M12 11v10"/></svg>', items: [{ view: 'products', title: '商品库' }, { view: 'governance', title: '商品治理' }] },
  { key: 'orchestration', label: '编排中心', icon: '<svg viewBox="0 0 24 24"><path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 12l9 5 9-5M3 16l9 5 9-5"/></svg>', items: [{ view: 'ontology', title: '本体标准' }, { view: 'kb', title: '知识库' }, { view: 'tools', title: '工具中心' }, { view: 'agents', title: '智能体管理' }] }
]

const comps = {
  overview: OverviewView, service: ServiceView, conversations: ConversationView, products: ProductsView,
  governance: GovernanceView, ontology: OntologyView, kb: KbView, tools: ToolsView, agents: AgentView
}

const currentView = computed(() => {
  if (route.name === 'product-detail') return 'products'
  return VALID_VIEWS.includes(route.params.view) ? route.params.view : 'overview'
})
const activeComponent = computed(() => comps[currentView.value])
const openModule = computed(() => VIEW_MODULE[currentView.value] || 'workspace')
const versionCode = computed(() => {
  if (!store.baseline) return '—'
  const key = VIEW_MODULE[currentView.value] || 'workspace'
  const m = (store.baseline.modules || []).find(x => x.key === key)
  return m ? m.version : '—'
})

function goView(view) {
  store.currentView = view
  router.push('/admin/' + view)
}
function openFirst(modKey) {
  const mod = modules.find(m => m.key === modKey)
  if (mod && mod.items.length) goView(mod.items[0].view)
}
function onGoto(e) { goView(e.detail) }
function onSaveCfg() { saveConfig() }
async function reloadAll() { await loadAll() }

async function saveConfig() {
  if (!store.token.trim()) { showToast('请先在右上角填写管理口令', 'err'); return }
  const cfg = JSON.parse(JSON.stringify(store.cfg || {}))
  cfg.temperature = parseFloat(cfg.temperature)
  cfg.max_tokens = parseInt(cfg.max_tokens)
  cfg.tools_enabled = store.tools.filter(t => t.enabled).map(t => t.name)
  try {
    const res = await api.saveConfig(cfg, store.token.trim())
    if (res.ok) {
      markClean()
      showToast('已保存 · 访客下次提问生效', 'ok')
      persistToken()
      await loadAll()
    } else {
      showToast('保存失败：' + (res.data.error || res.status), 'err')
    }
  } catch (e) {
    showToast('保存失败：' + e.message, 'err')
  }
}

watch(currentView, (v) => {
  store.currentView = v
  document.title = '管理后台 · ' + v
})

onMounted(() => {
  restoreToken()
  store.currentView = currentView.value
  loadAll()
  mountWidget()
  window.addEventListener('cs-goto', onGoto)
  window.addEventListener('cs-save-config', onSaveCfg)
})
onUnmounted(() => {
  window.removeEventListener('cs-goto', onGoto)
  window.removeEventListener('cs-save-config', onSaveCfg)
})
</script>

<style scoped>
.nav-mod :deep(svg) { width:17px; height:17px; flex:0 0 17px; stroke:var(--brand); fill:none; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round; }
.nav-mod :deep(*) { display:inline; }
</style>
