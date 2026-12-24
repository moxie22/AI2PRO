import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import { can } from './store'

// 全站设计令牌与组件基线（原 public/ui.css 逐字节迁入）
import './styles/ui.css'

const app = createApp(App)
// 按钮级权限：无权限的按钮不渲染
app.directive('perm', {
  mounted(el, binding) {
    if (!can(binding.value)) el.remove()
  }
})
app.use(router).mount('#app')
