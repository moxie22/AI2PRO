// 悬浮客服为原生单文件例外：按页面加载，首页与后台均挂载，保持单一对话入口。
// widget.js 自身 mount 幂等（重复调用直接返回），这里只保证脚本仅加载一次。
let loadPromise = null

export function mountWidget() {
  if (window.ChatWidget) {
    window.ChatWidget.mount()
    return
  }
  if (loadPromise) {
    loadPromise.then(() => window.ChatWidget && window.ChatWidget.mount())
    return
  }
  loadPromise = new Promise((resolve) => {
    const s = document.createElement('script')
    s.src = '/widget.js?v=20261229c'
    s.onload = () => resolve()
    s.onerror = () => resolve()
    document.head.appendChild(s)
  })
  loadPromise.then(() => window.ChatWidget && window.ChatWidget.mount())
}
