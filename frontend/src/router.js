import { createRouter, createWebHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import AdminView from './views/AdminView.vue'
import LoginView from './views/LoginView.vue'
import { getToken } from './api'
import { store, can, loadMe, showToast } from './store'

// 客服会话统一由悬浮组件承载（首页与后台均挂载），不再保留独立 /chat 页面。
// /chat 与 /index.html 重定向到首页，保持旧链接可达。
const routes = [
  { path: '/', name: 'home', component: HomeView },
  { path: '/home.html', redirect: '/' },
  { path: '/chat', redirect: '/' },
  { path: '/index.html', redirect: '/' },
  { path: '/login', name: 'login', component: LoginView },
  { path: '/admin', redirect: '/admin/overview' },
  { path: '/admin.html', redirect: '/admin/overview' },
  // 原「编排中心 → 本体标准」已并入「商品中心 → 品类标准」，旧链接跳转到新页面
  { path: '/admin/ontology', redirect: '/admin/category-standards' },
  // 商品详情独立路由，必须在通用 /admin/:view/:extra 之前
  { path: '/admin/products/:id', name: 'product-detail', component: AdminView, props: true },
  {
    path: '/admin/:view',
    name: 'admin',
    component: AdminView,
    props: true
  },
  // 其它后台路径回退到驾驶舱，避免 history 直达 404
  { path: '/admin/:view/:extra(.*)', redirect: '/admin/overview' },
  { path: '/:pathMatch(.*)*', redirect: '/' }
]

// 视图 -> 菜单权限码，与后端 auth.VIEW_MENU_PERM 保持一致
export const VIEW_PERM = {
  overview: 'menu:overview',
  service: 'menu:service',
  conversations: 'menu:conversations',
  products: 'menu:products',
  'category-standards': 'menu:category-standards',
  governance: 'menu:governance',
  kb: 'menu:kb',
  tools: 'menu:tools',
  skills: 'menu:skills',
  agents: 'menu:agents',
  'system-config': 'menu:system-config',
  users: 'menu:users',
  roles: 'menu:roles',
  permissions: 'menu:permissions',
  'widget-skin': 'menu:widget-skin',
  connectors: 'menu:connectors'
}

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior() {
    return { top: 0 }
  }
})

router.beforeEach(async (to) => {
  const path = to.path
  if (path === '/login') {
    if (getToken()) {
      const me = await loadMe()
      if (me) return typeof to.query.redirect === 'string' && to.query.redirect.startsWith('/admin')
        ? to.query.redirect : '/admin/overview'
    }
    return true
  }
  if (path === '/' || path === '/home.html' || path === '/chat' || path === '/index.html') return true

  const me = store.user || await loadMe()
  if (!me) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  const view = to.name === 'product-detail' ? 'products' : (to.params.view || '')
  const need = VIEW_PERM[view]
  if (need && !can(need)) {
    const first = Object.keys(VIEW_PERM).find(v => can(VIEW_PERM[v]))
    if (first && to.path !== '/admin/' + first) {
      showToast('当前账号无该页面权限', 'err')
      return '/admin/' + first
    }
  }
  return true
})

export default router
