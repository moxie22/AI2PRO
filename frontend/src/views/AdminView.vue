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
        <button type="button" class="user-chip" title="个人中心" @click="profileOpen = true">
          <span class="avatar"><img v-if="avatarUrl" :src="avatarUrl" alt="头像"><template v-else>{{ userInitial }}</template></span><b>{{ userName }}</b>
        </button>
        <button class="ui-btn ui-btn-default ui-btn-sm" @click="doLogout">退出登录</button>
      </header>

      <component :is="activeComponent" v-if="visibleModules > 0" />
      <div v-else class="ui-empty-card ui-empty-page">
        <h3 class="ui-empty-title">当前账号未分配任何菜单权限</h3>
        <p class="ui-muted">请联系管理员在「系统管理 → 权限管理」中勾选授权后重新登录。</p>
        <button class="ui-btn ui-btn-primary ui-btn-sm" @click="doLogout">切换账号</button>
      </div>
    </main>

    <ProfileDialog v-model="profileOpen" :avatar-url="avatarUrl" />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { store, VIEW_MODULE, VALID_VIEWS, can, loadAll, loadMe, logout } from '../store'
import { api } from '../api'
import { mountWidget } from '../widget'
import ProfileDialog from '../components/ProfileDialog.vue'
import OverviewView from './admin/OverviewView.vue'
import ServiceView from './admin/ServiceView.vue'
import ConversationView from './admin/ConversationView.vue'
import ProductsView from './admin/ProductsView.vue'
import GovernanceView from './admin/GovernanceView.vue'
import CategoryStandardsView from './admin/CategoryStandardsView.vue'
import KbView from './admin/KbView.vue'
import ToolsView from './admin/ToolsView.vue'
import SkillView from './admin/SkillView.vue'
import AgentView from './admin/AgentView.vue'
import UsersView from './admin/UsersView.vue'
import RolesView from './admin/RolesView.vue'
import PermissionsView from './admin/PermissionsView.vue'

const route = useRoute()
const router = useRouter()

const allModules = [
  { key: 'workspace', label: '工作台', icon: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>', items: [{ view: 'overview', title: '工作台驾驶舱' }] },
  { key: 'service', label: '客服中心', icon: '<svg viewBox="0 0 24 24"><path d="M4 5h16v12H8l-4 4V5z"/><path d="M8 10h8M8 13h5"/></svg>', items: [{ view: 'service', title: '客服配置' }, { view: 'conversations', title: '对话管理' }] },
  { key: 'product', label: '商品中心', icon: '<svg viewBox="0 0 24 24"><path d="M3 7l9-4 9 4-9 4-9-4z"/><path d="M3 7v10l9 4 9-4V7M12 11v10"/></svg>', items: [{ view: 'products', title: '商品库' }, { view: 'category-standards', title: '品类标准' }, { view: 'governance', title: '商品治理' }] },
  { key: 'orchestration', label: '编排中心', icon: '<svg viewBox="0 0 24 24"><path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 12l9 5 9-5M3 16l9 5 9-5"/></svg>', items: [{ view: 'kb', title: '知识库' }, { view: 'tools', title: '工具中心' }, { view: 'skills', title: '技能中心' }, { view: 'agents', title: '智能体管理' }] },
  { key: 'system', label: '系统管理', icon: '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2"/><path d="M19 4h2v3M3 17h2"/></svg>', items: [{ view: 'users', title: '用户管理' }, { view: 'roles', title: '角色管理' }, { view: 'permissions', title: '权限管理' }] }
]
const VIEW_PERM = { overview: 'menu:overview', service: 'menu:service', conversations: 'menu:conversations', products: 'menu:products', 'category-standards': 'menu:category-standards', governance: 'menu:governance', kb: 'menu:kb', tools: 'menu:tools', skills: 'menu:skills', agents: 'menu:agents', users: 'menu:users', roles: 'menu:roles', permissions: 'menu:permissions' }
const modules = computed(() => allModules.map(m => Object.assign({}, m, {
  items: m.items.filter(it => can(VIEW_PERM[it.view]))
})).filter(m => m.items.length))
const visibleModules = computed(() => modules.value.length)
const userName = computed(() => (store.user && (store.user.display_name || store.user.username)) || '未登录')
const userInitial = computed(() => userName.value.slice(0, 1).toUpperCase())

const profileOpen = ref(false)
const avatarUrl = ref('')
let avatarObjectUrl = ''
let avatarReqSeq = 0
function clearAvatar() {
  avatarReqSeq++
  if (avatarObjectUrl) { URL.revokeObjectURL(avatarObjectUrl); avatarObjectUrl = '' }
  avatarUrl.value = ''
}
async function refreshAvatar() {
  const fid = store.user && store.user.avatar_file_id
  if (!fid) { clearAvatar(); return }
  const seq = ++avatarReqSeq
  const blob = await api.avatarBlob()
  if (seq !== avatarReqSeq) return
  if (!blob) { clearAvatar(); return }
  if (avatarObjectUrl) URL.revokeObjectURL(avatarObjectUrl)
  avatarObjectUrl = URL.createObjectURL(blob)
  avatarUrl.value = avatarObjectUrl
}
watch(() => store.user && store.user.avatar_file_id, () => { refreshAvatar() })

const comps = {
  overview: OverviewView, service: ServiceView, conversations: ConversationView, products: ProductsView,
  governance: GovernanceView, 'category-standards': CategoryStandardsView, kb: KbView, tools: ToolsView, skills: SkillView, agents: AgentView,
  users: UsersView, roles: RolesView, permissions: PermissionsView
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
  const mod = modules.value.find(m => m.key === modKey)
  if (mod && mod.items.length) goView(mod.items[0].view)
}
function onGoto(e) { goView(e.detail) }
async function doLogout() {
  await logout()
  router.replace('/login')
}

watch(currentView, (v) => {
  store.currentView = v
  document.title = '管理后台 · ' + v
})

onMounted(async () => {
  store.currentView = currentView.value
  await loadMe()
  loadAll()
  mountWidget()
  window.addEventListener('cs-goto', onGoto)
})
onUnmounted(() => {
  window.removeEventListener('cs-goto', onGoto)
  clearAvatar()
})
</script>

<style scoped>
.nav-mod :deep(svg) { width:17px; height:17px; flex:0 0 17px; stroke:var(--brand); fill:none; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round; }
.nav-mod :deep(*) { display:inline; }
.user-chip{display:flex;align-items:center;gap:8px;padding:4px 10px 4px 4px;border:1px solid var(--line);border-radius:20px;background:var(--card2);font-size:var(--font-size-aux);color:var(--muted);cursor:pointer;font-family:inherit}
.user-chip:hover{border-color:var(--brand)}
.user-chip .avatar{width:24px;height:24px;border-radius:50%;background:var(--brand);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:12px;overflow:hidden}
.user-chip .avatar img{width:100%;height:100%;object-fit:cover;display:block}
.user-chip b{color:var(--txt);font-weight:600}
</style>
