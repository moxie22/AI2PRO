import { createApp } from 'vue'
import ConnectorView from './views/admin/ConnectorView.vue'
import { can, loadMe } from './store'

export async function mountConnector(el) {
  if (!el || el.__connectorMounted) return
  el.__connectorMounted = true
  await loadMe()
  const app = createApp(ConnectorView)
  app.directive('perm', {
    mounted(node, binding) {
      if (!can(binding.value)) node.remove()
    }
  })
  app.mount(el)
}
