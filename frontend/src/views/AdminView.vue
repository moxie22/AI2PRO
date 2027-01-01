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
        <div ref="userMenuRef" class="user-menu">
          <button type="button" class="user-chip" :class="{ open: userMenuOpen }" title="账号菜单" @click="userMenuOpen = !userMenuOpen">
            <span class="avatar"><img v-if="avatarUrl" :src="avatarUrl" alt="头像"><template v-else>{{ userInitial }}</template></span>
            <b>{{ userName }}</b>
            <svg class="user-caret" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>
          </button>
          <div v-if="userMenuOpen" class="user-pop">
            <div class="user-pop-head">
              <span class="user-pop-avatar"><img v-if="avatarUrl" :src="avatarUrl" alt="头像"><template v-else>{{ userInitial }}</template></span>
              <div class="user-pop-info">
                <div class="user-pop-name">{{ userName }}</div>
                <div class="user-pop-sub">@{{ (store.user && store.user.username) || '—' }}</div>
              </div>
            </div>
            <button type="button" class="user-pop-item" @click="openProfileFromMenu">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2"/></svg>
              个人中心
            </button>
            <button type="button" class="user-pop-item danger" @click="onMenuLogout">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="M16 17l5-5-5-5M21 12H9"/></svg>
              退出登录
            </button>
          </div>
        </div>
      </header>

      <component :is="activeComponent" v-if="visibleModules > 0" />
      <div v-else class="ui-empty-card ui-empty-page">
        <h3 class="ui-empty-title">当前账号未分配任何菜单权限</h3>
        <p class="ui-muted">请联系管理员在「系统管理 → 权限管理」中勾选授权后重新登录。</p>
        <button class="ui-btn ui-btn-primary" @click="doLogout">切换账号</button>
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
import WidgetSkinView from './admin/WidgetSkinView.vue'
import SystemConfigView from './admin/SystemConfigView.vue'
import ConnectorView from './admin/ConnectorView.vue'

const route = useRoute()
const router = useRouter()

const allModules = [
  { key: 'workspace', label: '工作台', icon: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>', items: [{ view: 'overview', title: '工作台驾驶舱' }] },
  { key: 'service', label: '客服中心', icon: '<svg viewBox="0 0 24 24"><path d="M4 5h16v12H8l-4 4V5z"/><path d="M8 10h8M8 13h5"/></svg>', items: [{ view: 'service', title: '客服配置' }, { view: 'conversations', title: '对话管理' }] },
  { key: 'product', label: '商品中心', icon: '<svg viewBox="0 0 24 24"><path d="M3 7l9-4 9 4-9 4-9-4z"/><path d="M3 7v10l9 4 9-4V7M12 11v10"/></svg>', items: [{ view: 'products', title: '商品库' }, { view: 'category-standards', title: '品类标准' }, { view: 'governance', title: '商品治理' }] },
  { key: 'orchestration', label: '编排中心', icon: '<svg viewBox="0 0 24 24"><path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 12l9 5 9-5M3 16l9 5 9-5"/></svg>', items: [{ view: 'kb', title: '知识库' }, { view: 'tools', title: '工具中心' }, { view: 'skills', title: '技能中心' }, { view: 'agents', title: '智能体管理' }] },
  { key: 'system', label: '系统管理', icon: '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2"/><path d="M19 4h2v3M3 17h2"/></svg>', items: [{ view: 'system-config', title: '系统配置' }, { view: 'users', title: '用户管理' }, { view: 'roles', title: '角色管理' }, { view: 'permissions', title: '权限管理' }, { view: 'widget-skin', title: '悬浮球形象' }, { view: 'connectors', title: '连接器' }] }
]
const VIEW_PERM = { overview: 'menu:overview', service: 'menu:service', conversations: 'menu:conversations', products: 'menu:products', 'category-standards': 'menu:category-standards', governance: 'menu:governance', kb: 'menu:kb', tools: 'menu:tools', skills: 'menu:skills', agents: 'menu:agents', 'system-config': 'menu:system-config', users: 'menu:users', roles: 'menu:roles', permissions: 'menu:permissions', 'widget-skin': 'menu:widget-skin', connectors: 'menu:connectors' }
const modules = computed(() => allModules.map(m => Object.assign({}, m, {
  items: m.items.filter(it => can(VIEW_PERM[it.view]))
})).filter(m => m.items.length))
const visibleModules = computed(() => modules.value.length)
const userName = computed(() => (store.user && (store.user.display_name || store.user.username)) || '未登录')
const userInitial = computed(() => userName.value.slice(0, 1).toUpperCase())

const profileOpen = ref(false)
const userMenuOpen = ref(false)
const userMenuRef = ref(null)
function openProfileFromMenu() {
  userMenuOpen.value = false
  profileOpen.value = true
}
function onDocClick(e) {
  if (!userMenuOpen.value) return
  if (userMenuRef.value && !userMenuRef.value.contains(e.target)) userMenuOpen.value = false
}
function onMenuLogout() {
  userMenuOpen.value = false
  doLogout()
}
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
watch(() => store.user && store.user.avatar_file_id, () => { refreshAvatar() }, { immediate: true })

const comps = {
  overview: OverviewView, service: ServiceView, conversations: ConversationView, products: ProductsView,
  governance: GovernanceView, 'category-standards': CategoryStandardsView, kb: KbView, tools: ToolsView, skills: SkillView, agents: AgentView,
  users: UsersView, roles: RolesView, permissions: PermissionsView, 'widget-skin': WidgetSkinView, 'system-config': SystemConfigView, connectors: ConnectorView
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
  userMenuOpen.value = false
  document.title = '管理后台 · ' + v
})

onMounted(async () => {
  store.currentView = currentView.value
  await loadMe()
  loadAll()
  mountWidget()
  window.addEventListener('cs-goto', onGoto)
  document.addEventListener('click', onDocClick)
})
onUnmounted(() => {
  window.removeEventListener('cs-goto', onGoto)
  document.removeEventListener('click', onDocClick)
  clearAvatar()
})
</script>

<style scoped>
.nav-mod :deep(svg) { width:17px; height:17px; flex:0 0 17px; stroke:var(--brand); fill:none; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round; }
.nav-mod :deep(*) { display:inline; }
.user-menu{position:relative}
.user-chip{display:flex;align-items:center;gap:8px;padding:4px 8px 4px 4px;border:1px solid transparent;border-radius:20px;background:transparent;font-size:var(--font-size-aux);color:var(--muted);cursor:pointer;font-family:inherit;transition:background .15s,border-color .15s}
.user-chip:hover,.user-chip.open{background:var(--card2);border-color:var(--line2)}
.user-chip .avatar{width:28px;height:28px;border-radius:50%;background:var(--brand);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:12px;overflow:hidden;flex:none}
.user-chip .avatar img{width:100%;height:100%;object-fit:cover;display:block}
.user-chip b{color:var(--txt);font-weight:600;max-width:120px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.user-caret{width:12px;height:12px;color:var(--dim);flex:none;transition:transform .15s}
.user-chip.open .user-caret{transform:rotate(180deg)}
.user-pop{position:absolute;right:0;top:calc(100% + 8px);z-index:150;width:224px;padding:6px;background:var(--card);border:1px solid var(--line2);border-radius:8px;box-shadow:var(--shadow-pop)}
.user-pop-head{display:flex;align-items:center;gap:10px;padding:8px 8px 10px;margin-bottom:6px;border-bottom:1px solid var(--line2)}
.user-pop-avatar{width:38px;height:38px;border-radius:50%;background:var(--brand);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:15px;overflow:hidden;flex:none}
.user-pop-avatar img{width:100%;height:100%;object-fit:cover;display:block}
.user-pop-info{min-width:0;display:flex;flex-direction:column;gap:1px}
.user-pop-name{font-size:var(--font-size-sm);font-weight:600;color:var(--txt);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.user-pop-sub{font-size:var(--font-size-aux);color:var(--dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.user-pop-item{display:flex;align-items:center;gap:8px;width:100%;padding:8px 10px;border:0;border-radius:6px;background:transparent;color:var(--txt);font-size:var(--font-size-sm);font-family:inherit;cursor:pointer;text-align:left;transition:background .15s,color .15s}
.user-pop-item svg{width:15px;height:15px;flex:none;color:var(--muted)}
.user-pop-item:hover{background:var(--color-bg-layout)}
.user-pop-item.danger{color:var(--err)}
.user-pop-item.danger svg{color:var(--err)}
.user-pop-item.danger:hover{background:rgba(245,74,69,.08)}
</style>
