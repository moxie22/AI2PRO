// 12 个后端接口统一封装。对外路径与拆分前一致，Caddy 把 /api/* 反代到后端网关。
async function getJson(url) {
  const r = await fetch(url)
  return r.json()
}

async function postJson(url, body, token) {
  const headers = { 'Content-Type': 'application/json' }
  if (token) headers['X-Admin-Token'] = token
  const r = await fetch(url, { method: 'POST', headers, body: JSON.stringify(body) })
  let data = {}
  try { data = await r.json() } catch (e) { data = {} }
  return { ok: r.ok, status: r.status, data }
}

export const api = {
  config: () => getJson('/api/config'),
  saveConfig: (cfg, token) => postJson('/api/config', cfg, token),
  tools: () => getJson('/api/tools'),
  status: () => getJson('/api/status'),
  baseline: () => getJson('/api/baseline'),
  chat: (messages, extra) => postJson('/api/chat', Object.assign({ messages }, extra || {}), ''),
  toolTest: (name, params, token) => postJson('/api/tool/test', { name, params }, token),
  kb: () => getJson('/api/kb'),
  kbSearch: (q) => getJson('/api/kb/search?q=' + encodeURIComponent(q)),
  saveKb: (items, token) => postJson('/api/kb', { items }, token),
  ontologyList: (page, size, q) =>
    getJson('/api/ontology/list?page=' + page + '&size=' + size + '&q=' + encodeURIComponent(q)),
  ontologySearch: (q) => getJson('/api/ontology/search?q=' + encodeURIComponent(q)),
  products: (page, size, q) =>
    getJson('/api/products?page=' + page + '&size=' + size + '&q=' + encodeURIComponent(q)),
  productDetail: (id) => getJson('/api/products/detail?id=' + encodeURIComponent(id)),
  conversations: (qs) => getJson('/api/conversations' + (qs ? '?' + qs : '')),
  conversationDetail: (id) => getJson('/api/conversations/detail?id=' + encodeURIComponent(id))
}
