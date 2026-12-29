import { reactive } from 'vue'
import { api, getToken, setToken } from './api'

// 原 public/admin/app.js 的全局 state、toast、loadAll 迁到此处，单例共享。
export const store = reactive({
  user: null,
  perms: [],
  catalog: null,
  cfg: {},
  tools: [],
  status: {},
  kb: [],
  kbDirty: false,
  filterCat: '全部',
  search: '',
  toolPage: 1,
  toolSize: 8,
  kbPage: 1,
  kbSize: 10,
  ont: { total: 0, page: 1, pages: 1, size: 20, q: '', items: [] },
  prod: { total: 0, page: 1, pages: 1, size: 5, q: '', items: [], loaded: false },
  baseline: null,
  currentView: 'overview',
  dirty: false,
  uptimeBase: 0,
  uptimeAt: 0,
  toastMsg: '',
  toastType: '',
  toastShow: false
})

export const FIELDS = ['bot_name', 'welcome', 'model', 'temperature', 'max_tokens']
// 视图 → 版本模块 key
export const VIEW_MODULE = {
  overview: 'workspace', service: 'service', conversations: 'service', products: 'product',
  governance: 'product', 'category-standards': 'product', kb: 'orchestration', tools: 'orchestration',
  skills: 'orchestration', agents: 'orchestration', users: 'system', permissions: 'system', connectors: 'system'
}
export const VALID_VIEWS = ['overview', 'service', 'conversations', 'products', 'governance', 'category-standards', 'kb', 'tools', 'skills', 'agents', 'users', 'permissions', 'connectors']

let toastTimer = null
export function showToast(msg, type) {
  store.toastMsg = msg
  store.toastType = type || ''
  store.toastShow = true
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { store.toastShow = false }, 2800)
}

export function markDirty() { store.dirty = true }
export function markClean() { store.dirty = false }

function normalizeConfig() {
  const cfg = JSON.parse(JSON.stringify(store.cfg || {}))
  for (const row of ((cfg.entity_recognizer || {}).dict || [])) delete row.aliasesText
  for (const row of ((cfg.ner || {}).type_map || [])) delete row.keywordsText
  for (const row of ((cfg.intent_classifier || {}).intents || [])) delete row.examplesText
  cfg.temperature = parseFloat(cfg.temperature)
  cfg.max_tokens = parseInt(cfg.max_tokens)
  cfg.tools_enabled = store.tools.filter(t => t.enabled).map(t => t.name)
  return cfg
}

export async function saveConfig() {
  const cfg = normalizeConfig()
  try {
    const res = await api.saveConfig(cfg)
    if (res.ok) {
      if (!res.changed) {
        showToast('当前配置无变化，请检查提交的配置信息')
        return
      }
      markClean()
      showToast('配置已更新', 'ok')
      await loadAll()
    } else {
      showToast('保存失败：' + (res.data.error || res.status), 'err')
    }
  } catch (e) {
    showToast('保存失败：' + e.message, 'err')
  }
}

export function can(code) {
  return !!code && store.perms.includes(code)
}

export function applyUser(user) {
  if (user && user.username) {
    store.user = user
    store.perms = user.permissions || []
  }
}

export async function loadMe() {
  if (!getToken()) {
    store.user = null
    store.perms = []
    return null
  }
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const me = await api.me()
      if (me && me.username && Array.isArray(me.permissions)) {
        store.user = me
        store.perms = me.permissions
        return me
      }
      store.user = null
      store.perms = []
      setToken('')
      return null
    } catch (e) {
      if (attempt === 0) await new Promise(r => setTimeout(r, 500))
    }
  }
  store.user = null
  store.perms = []
  return null
}

export async function logout() {
  try { await api.logout() } catch (e) { /* ignore */ }
  setToken('')
  store.user = null
  store.perms = []
}

export function fmtUptime(s) {
  const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), sec = s % 60
  return (h ? h + ':' : '') + String(m).padStart(h ? 2 : 1, '0') + ':' + String(sec).padStart(2, '0')
}

export async function loadAll() {
  try {
    const [cfg, toolsRes, status, baseline] = await Promise.all([
      api.config(), api.tools(), api.status(), api.baseline()
    ])
    store.cfg = cfg
    store.tools = (toolsRes && toolsRes.tools) || []
    store.status = status
    store.baseline = baseline
    FIELDS.forEach(f => { if (cfg[f] !== undefined) store.cfg[f] = cfg[f] })
    markClean()
    return true
  } catch (e) {
    showToast('加载失败：' + e.message, 'err')
    return false
  }
}
