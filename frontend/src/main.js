import { createApp } from 'vue'
import App from './App.vue'
import router from './router'

// 全站设计令牌与组件基线（原 public/ui.css 逐字节迁入）
import './styles/ui.css'

createApp(App).use(router).mount('#app')
