import { createRouter, createWebHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import ChatView from './views/ChatView.vue'
import AdminView from './views/AdminView.vue'

// 对外路径零改动：/ 首页，/chat 对话，/admin 入口，/admin/{view} 七个后台视图。
const routes = [
  { path: '/', name: 'home', component: HomeView },
  { path: '/home.html', redirect: '/' },
  { path: '/chat', name: 'chat', component: ChatView },
  { path: '/index.html', redirect: '/chat' },
  { path: '/admin', redirect: '/admin/overview' },
  { path: '/admin.html', redirect: '/admin/overview' },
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

export default createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior() {
    return { top: 0 }
  }
})
