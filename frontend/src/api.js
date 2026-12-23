// 12 个后端接口统一封装。对外路径与拆分前一致，Caddy 把 /api/* 反代到后端网关。
function qs(params = {}) {
  const p = new URLSearchParams()
  Object.keys(params).forEach(k => {
    const v = params[k]
    if (v !== undefined && v !== null && v !== '') p.set(k, v)
  })
  return p.toString()
}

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
  changelog: (before, size) => getJson('/api/changelog' + (before || size ? '?' + qs({ before, size }) : '')),
  agentDefaults: () => getJson('/api/agent/defaults'),
  agentPreview: (payload, token) => postJson('/api/agent/preview', payload, token),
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
products: (page, size, q, extra = {}) => {
    const params = new URLSearchParams({ page, size, q })
    if (extra.bound) params.set('bound', extra.bound)
    if (extra.status) params.set('status', extra.status)
    if (extra.batchId) params.set('batchId', extra.batchId)
    if (extra.change) params.set('change', extra.change)
    return getJson('/api/products?' + params.toString())
  },
  productDetail: (id) => getJson('/api/products/detail?id=' + encodeURIComponent(id)),
  conversations: (qs) => getJson('/api/conversations' + (qs ? '?' + qs : '')),
  conversationDetail: (id) => getJson('/api/conversations/detail?id=' + encodeURIComponent(id)),
  productCategories: (q = '', limit = 100) =>
    getJson('/api/products/categories?q=' + encodeURIComponent(q) + '&limit=' + encodeURIComponent(limit)),
  importProducts: (payload, token) => postJson('/api/products/import', payload, token),
  importFromFile: (payload, token) => postJson('/api/products/import', payload, token),
  uploadFile: (payload, token) => postJson('/api/file/upload', payload, token),
  importPreview: (fileId, token) => postJson('/api/products/import/preview', { fileId }, token),
  importRecords: (page = 1, size = 10) =>
    getJson('/api/products/import/records?' + qs({ page, size })),
  importRecordDetail: (id) =>
    getJson('/api/products/import/records/detail?id=' + encodeURIComponent(id)),
  governanceStats: (q = '') => getJson('/api/products/governance/stats?q=' + encodeURIComponent(q)),
  governancePreview: (ids, useLlm = false) =>
    postJson('/api/products/governance/preview', { ids, use_llm: !!useLlm }, ''),
  governanceExtract: (id, categoryCode, useLlm = false) =>
    postJson('/api/products/governance/extract', { id, categoryCode, use_llm: !!useLlm }, ''),
  governanceApply: (items, token) => postJson('/api/products/governance/apply', { items }, token),

  // ---- 治理任务中心（批次 / 专项治理 / 异常检测 / 标题治理）----
  govTasks: (params) => getJson('/api/products/governance/tasks?' + qs(params)),
  govTask: (id) => getJson('/api/products/governance/tasks/detail?id=' + encodeURIComponent(id)),
  govTaskCreate: (payload, token) => postJson('/api/products/governance/tasks/create', payload, token),
  govTaskRun: (id, token) => postJson('/api/products/governance/tasks/run', { id }, token),
  govTaskJudge: (id, productId, conclusion, note, token) =>
    postJson('/api/products/governance/tasks/judge', { id, productId, conclusion, note }, token),
  govTaskAccept: (id, token) => postJson('/api/products/governance/tasks/accept', { id }, token),
  govTaskRollback: (id, reason, token) => postJson('/api/products/governance/tasks/rollback', { id, reason }, token),
  govTaskTerminate: (id, reason, token) => postJson('/api/products/governance/tasks/terminate', { id, reason }, token),

  govCategory: (params) => getJson('/api/products/governance/category?' + qs(params)),
  govCategoryReview: (id, decision, categoryCode, token) =>
    postJson('/api/products/governance/category/review', { id, decision, categoryCode }, token),
  govCategoryAutoAccept: (token) => postJson('/api/products/governance/category/auto_accept', {}, token),
  govCategoryCommit: (ids, token) => postJson('/api/products/governance/category/commit', { ids }, token),

  govAttrs: (params) => getJson('/api/products/governance/attrs?' + qs(params)),
  govAttrFill: (id, attrName, value, token) =>
    postJson('/api/products/governance/attrs/fill', { id, attrName, value }, token),
  govAttrRerunAi: (id, attrName, token) =>
    postJson('/api/products/governance/attrs/rerun_ai', { id, attrName }, token),

  govAnomalies: (params) => getJson('/api/products/governance/anomalies?' + qs(params)),
  govAnomalyAction: (payload, token) =>
    postJson('/api/products/governance/anomalies/action', payload, token),

  govTitles: (params) => getJson('/api/products/governance/titles?' + qs(params)),
  govTitleGenerate: (ids) => postJson('/api/products/governance/titles/generate', { ids }, ''),
  govTitleAdopt: (id, title, token) =>
    postJson('/api/products/governance/titles/adopt', { id, title }, token),
  govTitleRollback: (id, token) =>
    postJson('/api/products/governance/titles/rollback', { id }, token)
}
