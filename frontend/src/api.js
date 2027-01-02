// 后端接口统一封装。对外路径与拆分前一致，Caddy 把 /api/* 反代到后端网关。
const TOKEN_KEY = 'cs_auth_token'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}
export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

function authHeaders(extra = {}) {
  const headers = Object.assign({}, extra)
  const token = getToken()
  if (token) headers.Authorization = 'Bearer ' + token
  return headers
}

function onUnauthorized() {
  setToken('')
  if (window.location.pathname !== '/' && window.location.pathname !== '/login') {
    window.location.href = '/login?redirect=' + encodeURIComponent(window.location.pathname + window.location.search)
  }
}

function qs(params = {}) {
  const p = new URLSearchParams()
  Object.keys(params).forEach(k => {
    const v = params[k]
    if (v !== undefined && v !== null && v !== '') p.set(k, v)
  })
  return p.toString()
}

async function getJson(url) {
  const r = await fetch(url, { headers: authHeaders() })
  if (r.status === 401 && !url.startsWith('/api/auth/login')) onUnauthorized()
  return r.json()
}

async function sendJson(url, method, body) {
  const r = await fetch(url, {
    method,
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: body === undefined ? undefined : JSON.stringify(body)
  })
  let data = {}
  try { data = await r.json() } catch (e) { data = {} }
  if (r.status === 401 && !url.startsWith('/api/auth/login')) onUnauthorized()
  return { ok: r.ok, status: r.status, data }
}

async function postJson(url, body) {
  return sendJson(url, 'POST', body)
}

async function getBlob(url) {
  try {
    const r = await fetch(url, { headers: authHeaders() })
    if (!r.ok) return null
    return await r.blob()
  } catch (e) {
    return null
  }
}

export const api = {
  // ---- 系统管理：登录、用户、角色与权限 ----
  login: (username, password) => postJson('/api/auth/login', { username, password }),
  logout: () => postJson('/api/auth/logout', {}),
  me: () => getJson('/api/auth/me'),
  updateProfile: (payload) => sendJson('/api/auth/profile', 'PUT', payload),
  changeOwnPassword: (payload) => postJson('/api/auth/password', payload),
  uploadAvatar: (payload) => postJson('/api/auth/avatar', payload),
  avatarBlob: () => getBlob('/api/auth/avatar'),
  permissionCatalog: () => getJson('/api/permissions/catalog'),
  roles: () => getJson('/api/roles'),
  createRole: (payload) => postJson('/api/roles', payload),
  updateRole: (payload) => sendJson('/api/roles', 'PUT', payload),
  saveRolePermissions: (id, permissions) => postJson('/api/roles/permissions', { id, permissions }),
  deleteRole: (id) => sendJson('/api/roles?id=' + encodeURIComponent(id), 'DELETE'),
  users: () => getJson('/api/users'),
  createUser: (payload) => postJson('/api/users', payload),
  updateUser: (payload) => sendJson('/api/users', 'PUT', payload),
  resetPassword: (id, password) => postJson('/api/users/password', { id, password }),
  deleteUser: (id) => sendJson('/api/users?id=' + encodeURIComponent(id), 'DELETE'),
  assignUserRoles: (id, role_ids) => postJson('/api/users/roles', { id, role_ids }),

  config: () => getJson('/api/config'),
  siteConfig: () => getJson('/api/site-config'),
  saveSiteConfig: (formData) => {
    const headers = authHeaders()
    delete headers['Content-Type']
    return fetch('/api/site-config', { method: 'POST', headers, body: formData })
      .then(async (r) => {
        let data = {}
        try { data = await r.json() } catch (e) { data = {} }
        if (r.status === 401) onUnauthorized()
        return { ok: r.ok, status: r.status, data }
      })
  },
  widgetSkin: () => getJson('/api/widget-skin'),
  saveWidgetSkin: (payload) => postJson('/api/widget-skin', payload),
  resetWidgetSkin: () => sendJson('/api/widget-skin', 'DELETE'),
  changelog: (before, size) => getJson('/api/changelog' + (before || size ? '?' + qs({ before, size }) : '')),
  agentDefaults: (agent) => getJson('/api/agent/defaults' + (agent ? '?agent=' + encodeURIComponent(agent) : '')),
  agentPreview: (payload) => postJson('/api/agent/preview', payload),
  productAuditInfo: () => getJson('/api/product-audit/info'),
  productAuditBatches: () => getJson('/api/product-audit/batches'),
  productAuditResult: (id) => getJson('/api/product-audit/result?id=' + encodeURIComponent(id)),
  saveConfig: (cfg) => postJson('/api/config', cfg),
  tools: () => getJson('/api/tools'),
  toolUsage: (name, limit) => getJson('/api/tool/usage?' + qs({ name, limit })),

  // ---- 技能中心：编排、试运行与调用统计 ----
  skills: () => getJson('/api/skills'),
  saveSkill: (payload) => sendJson('/api/skills', 'PUT', payload),
  deleteSkill: (id) => sendJson('/api/skills?id=' + encodeURIComponent(id), 'DELETE'),
  previewSkill: async (skill, sampleInput) => {
    const res = await postJson('/api/skills/preview', { skill, sample_input: sampleInput })
    if (!res.ok) throw new Error((res.data && res.data.error) || res.status)
    return res.data
  },
  skillUsage: (limit) => getJson('/api/skills/usage' + (limit ? '?limit=' + limit : '')),
  status: () => getJson('/api/status'),
  baseline: () => getJson('/api/baseline'),
  chat: (messages, extra) => postJson('/api/chat', Object.assign({ messages }, extra || {})),
  toolTest: (name, params) => postJson('/api/tool/test', { name, params }),
  kb: () => getJson('/api/kb'),
  kbSearch: (q) => getJson('/api/kb/search?q=' + encodeURIComponent(q)),
  saveKb: (items) => postJson('/api/kb', { items }),

  // ---- 知识库 Wiki：主页、库、文档、留言、检索 ----
  wikiOverview: () => getJson('/api/kb/wiki/overview'),
  wikiLibraries: () => getJson('/api/kb/wiki/libraries'),
  wikiCreateLibrary: (payload) => postJson('/api/kb/wiki/libraries', payload),
  wikiUpdateLibrary: (payload) => sendJson('/api/kb/wiki/libraries', 'PUT', payload),
  wikiDeleteLibrary: (id) => sendJson('/api/kb/wiki/libraries?id=' + encodeURIComponent(id), 'DELETE'),
  wikiDocs: (libraryId = '') => getJson('/api/kb/wiki/docs' + (libraryId ? '?library_id=' + encodeURIComponent(libraryId) : '')),
  wikiRegisterDoc: (payload) => postJson('/api/kb/wiki/docs', payload),
  wikiUpload: (payload) => postJson('/api/kb/wiki/upload', payload),
  wikiDeleteDoc: (id) => sendJson('/api/kb/wiki/docs?id=' + encodeURIComponent(id), 'DELETE'),
  wikiDocDetail: (id) => getJson('/api/kb/wiki/docs/detail?id=' + encodeURIComponent(id)),
  wikiComments: (docId) => getJson('/api/kb/wiki/comments?doc_id=' + encodeURIComponent(docId)),
  wikiAddComment: (payload) => postJson('/api/kb/wiki/comments', payload),
  wikiDeleteComment: (id) => sendJson('/api/kb/wiki/comments?id=' + encodeURIComponent(id), 'DELETE'),
  wikiSearch: (q) => getJson('/api/kb/wiki/search?q=' + encodeURIComponent(q)),
  filePreview: (id) => getJson('/api/file/preview?id=' + encodeURIComponent(id)),
  ontologyList: (page, size, q) =>
    getJson('/api/ontology/list?page=' + page + '&size=' + size + '&q=' + encodeURIComponent(q)),
  ontologyTree: (path = '', q = '') =>
    getJson('/api/products/ontology/tree?' + qs({ path, q })),
  ontologyDetail: (code) =>
    getJson('/api/products/ontology/detail?code=' + encodeURIComponent(code)),
  ontologySearch: (q) => getJson('/api/ontology/search?q=' + encodeURIComponent(q)),
  ontologyImportPreview: (fileId) =>
    postJson('/api/products/ontology/import/preview', { fileId }),
  ontologyImportCommit: (fileId) =>
    postJson('/api/products/ontology/import/commit', { fileId }),
  ontologyImportRecords: (page = 1, size = 10) =>
    getJson('/api/products/ontology/import/records?' + qs({ page, size })),
  ontologyImportRecordDetail: (batchNo) =>
    getJson('/api/products/ontology/import/records/detail?id=' + encodeURIComponent(batchNo)),
  ontologyImportRollback: (batchNo) =>
    postJson('/api/products/ontology/import/rollback', { batchNo }),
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
  importProducts: (payload) => postJson('/api/products/import', payload),
  importFromFile: (payload) => postJson('/api/products/import', payload),
  uploadFile: (payload) => postJson('/api/file/upload', payload),
  importPreview: (fileId) => postJson('/api/products/import/preview', { fileId }),
  importRecords: (page = 1, size = 10) =>
    getJson('/api/products/import/records?' + qs({ page, size })),
  importRecordDetail: (id) =>
    getJson('/api/products/import/records/detail?id=' + encodeURIComponent(id)),
  governanceStats: (q = '') => getJson('/api/products/governance/stats?q=' + encodeURIComponent(q)),
  governancePreview: (ids, useLlm = false) =>
    postJson('/api/products/governance/preview', { ids, use_llm: !!useLlm }),
  governanceExtract: (id, categoryCode, useLlm = false) =>
    postJson('/api/products/governance/extract', { id, categoryCode, use_llm: !!useLlm }),
  governanceApply: (items) => postJson('/api/products/governance/apply', { items }),

  // ---- 治理任务中心（批次 / 专项治理 / 异常检测 / 标题治理）----
  govTasks: (params) => getJson('/api/products/governance/tasks?' + qs(params)),
  govTask: (id) => getJson('/api/products/governance/tasks/detail?id=' + encodeURIComponent(id)),
  govTaskCreate: (payload) => postJson('/api/products/governance/tasks/create', payload),
  govTaskRun: (id) => postJson('/api/products/governance/tasks/run', { id }),
  govTaskJudge: (id, productId, conclusion, note) =>
    postJson('/api/products/governance/tasks/judge', { id, productId, conclusion, note }),
  govTaskAccept: (id) => postJson('/api/products/governance/tasks/accept', { id }),
  govTaskRollback: (id, reason) => postJson('/api/products/governance/tasks/rollback', { id, reason }),
  govTaskTerminate: (id, reason) => postJson('/api/products/governance/tasks/terminate', { id, reason }),

  govCategory: (params) => getJson('/api/products/governance/category?' + qs(params)),
  govCategoryReview: (id, decision, categoryCode) =>
    postJson('/api/products/governance/category/review', { id, decision, categoryCode }),
  govCategoryAutoAccept: () => postJson('/api/products/governance/category/auto_accept', {}),
  govCategoryCommit: (ids) => postJson('/api/products/governance/category/commit', { ids }),

  govAttrs: (params) => getJson('/api/products/governance/attrs?' + qs(params)),
  govAttrFill: (id, attrName, value) =>
    postJson('/api/products/governance/attrs/fill', { id, attrName, value }),
  govAttrRerunAi: (id, attrName) =>
    postJson('/api/products/governance/attrs/rerun_ai', { id, attrName }),

  govAnomalies: (params) => getJson('/api/products/governance/anomalies?' + qs(params)),
  govAnomalyAction: (payload) =>
    postJson('/api/products/governance/anomalies/action', payload),

  govTitles: (params) => getJson('/api/products/governance/titles?' + qs(params)),
  govTitleGenerate: (ids) => postJson('/api/products/governance/titles/generate', { ids }),
  govTitleAdopt: (id, title) =>
    postJson('/api/products/governance/titles/adopt', { id, title }),
  govTitleRollback: (id) =>
    postJson('/api/products/governance/titles/rollback', { id }),

  rebuildEmbeddings: (refType) =>
    postJson('/api/embeddings/rebuild', { ref_type: refType }),

  // ---- 系统管理：连接器 ----
  connectors: () => getJson('/api/connectors'),
  saveConnectors: (payload) => sendJson('/api/connectors', 'PUT', payload),
  testConnector: (platform) => postJson('/api/connectors/test', { platform }),
  sendConnectorMsg: (payload) => postJson('/api/connectors/send', payload),
  pushConnectorEvent: (payload) => postJson('/api/connectors/event', payload),
  connectorMessages: (params) => getJson('/api/connectors/messages?' + qs(params))
}
