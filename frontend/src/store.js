import { reactive } from 'vue'
import { api } from './api'

// 原 public/admin/app.js 的全局 state、token 持久化、toast、loadAll 迁到此处，单例共享。
export const store = reactive({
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
  token: '',
  remember: false,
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
  governance: 'product', ontology: 'orchestration', kb: 'orchestration', tools: 'orchestration',
  agents: 'orchestration'
}
export const VALID_VIEWS = ['overview', 'service', 'conversations', 'products', 'governance', 'ontology', 'kb', 'tools', 'agents']

let toastTimer = null
export function showToast(msg, type) {
  store.toastMsg = msg
  store.toastType = type || ''
  store.toastShow = true
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { store.toastShow = false }, 2800)
}

export function restoreToken() {
  try {
    store.token = localStorage.getItem('cs_token') || ''
    store.remember = !!store.token
  } catch (e) { /* 存储不可用时保持空 */ }
}

export function persistToken() {
  try {
    if (store.remember) localStorage.setItem('cs_token', store.token.trim())
    else localStorage.removeItem('cs_token')
  } catch (e) { /* 忽略 */ }
}

export function markDirty() { store.dirty = true }
export function markClean() { store.dirty = false }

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
