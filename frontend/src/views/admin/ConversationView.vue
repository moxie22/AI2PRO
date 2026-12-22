<template>
  <section class="view" id="view-conversations">
    <div class="cv-wrap">
      <div class="ui-crumb"><button class="ui-crumb-link" @click="goto('service')">客服中心</button><span>/ 对话管理</span></div>
      <div class="cv-filter">
        <input v-model="f.start" type="date" title="开始日期">
        <input v-model="f.end" type="date" title="结束日期">
        <input v-model="f.visitor_id" placeholder="访客 ID">
        <input v-model="f.session_id" placeholder="会话 ID">
        <select v-model="f.scene"><option value="">全部场景</option><option value="chitchat">闲聊</option><option value="query">业务查询</option><option value="clarify">澄清</option></select>
        <select v-model="f.intent"><option value="">全部意图</option><option value="chitchat">闲聊</option><option value="product_query">商品查询</option><option value="knowledge_query">知识查询</option><option value="clarify">澄清</option></select>
        <input v-model="f.q" placeholder="关键词">
        <button class="ui-btn ui-btn-primary ui-btn-sm" @click="load(1)">查询</button>
        <button class="ui-btn ui-btn-default ui-btn-sm" @click="reset">重置</button>
      </div>

      <div v-if="data.available === false" class="cv-unavailable">MySQL 不可用，无法读取对话记录。请检查数据库服务。</div>

      <table class="ui-table cv-table">
        <thead><tr><th>提问时间</th><th>访客 ID</th><th>会话 ID</th><th>场景</th><th>意图</th><th>用户输入</th><th>回复摘要</th><th>置信度</th><th>耗时</th><th></th></tr></thead>
        <tbody>
          <template v-for="row in data.items" :key="row.id">
            <tr class="cv-row" @click="toggle(row.id)">
              <td class="mono">{{ fmtTime(row.created_at) }}</td>
              <td class="mono">{{ short(row.visitor_id) }}</td>
              <td class="mono">{{ short(row.session_id) }}</td>
              <td><span class="tag">{{ sceneName(row.route_scene) }}</span></td>
              <td>{{ row.intent || '—' }}</td>
              <td class="ellip">{{ row.raw_input || '—' }}</td>
              <td class="ellip">{{ row.reply || '—' }}</td>
              <td class="mono">{{ row.intent_confidence != null ? Number(row.intent_confidence).toFixed(2) : '—' }}</td>
              <td class="mono">{{ row.total_ms }}ms</td>
              <td><button class="mini">{{ openId === row.id ? '收起' : '详情' }}</button></td>
            </tr>
            <tr v-if="openId === row.id" class="cv-detail-row"><td colspan="10">
              <div v-if="detail.loading" class="cv-loading">加载中…</div>
              <div v-else-if="detail.trace" class="chain">
                <div class="chain-node"><b>① 用户输入</b><div>方式：{{ detail.trace.input.source }}</div><pre>{{ detail.trace.input.raw }}</pre></div>
                <div class="chain-node"><b>② 预处理</b><pre>{{ pretty(detail.trace.preprocess) }}</pre></div>
                <div class="chain-node"><b>③ 识别</b><div>意图：{{ detail.trace.recognize.intent }} · 置信度 {{ detail.trace.recognize.confidence }}</div>
                  <div>业务实体：{{ pretty(detail.trace.recognize.entities) }}</div>
                  <div>命名实体：{{ pretty(detail.trace.recognize.ner) }}</div></div>
                <div class="chain-node"><b>④ 路由</b><div>场景：{{ sceneName(detail.trace.route.scene) }}</div><div>理由：{{ detail.trace.route.reason }}</div></div>
                <div class="chain-node"><b>⑤ 场景执行</b><div>参数：{{ pretty(detail.trace.execution.scene_params) }}</div>
                  <div>RAG 命中：{{ pretty(detail.trace.execution.rag_hits) }}</div>
                  <div>工具调用：{{ pretty(detail.trace.execution.tool_calls) }}</div></div>
                <div class="chain-node"><b>⑥ 回复</b><pre>{{ detail.trace.reply.text }}</pre>
                  <div v-if="detail.trace.reply.options && detail.trace.reply.options.length">选项：{{ detail.trace.reply.options.map(o => o.label).join(' / ') }}</div>
                  <div>选中：{{ detail.trace.reply.selected_option || '—' }}</div>
                  <details class="chain-trace"><summary>链路明细 · {{ detail.trace.reply.total_ms }}ms</summary><pre>{{ pretty(detail.trace.reply.trace) }}</pre></details></div>
              </div>
            </td></tr>
          </template>
          <tr v-if="!data.items.length"><td colspan="10" class="cv-empty">暂无对话记录</td></tr>
        </tbody>
      </table>

      <div class="cv-pager">
        <span>共 {{ data.total }} 条 · {{ data.page }}/{{ Math.max(1, data.pages) }} 页</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="data.page <= 1" @click="load(data.page-1)">上一页</button>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="data.page >= data.pages" @click="load(data.page+1)">下一页</button>
        <select v-model.number="f.size" @change="load(1)"><option :value="10">10 条</option><option :value="20">20 条</option><option :value="50">50 条</option></select>
      </div>
    </div>
  </section>
</template>

<script setup>
import { reactive, ref, onMounted } from 'vue'
import { api } from '../../api'

const f = reactive({ start: '', end: '', visitor_id: '', session_id: '', scene: '', intent: '', q: '', page: 1, size: 10 })
const data = reactive({ available: true, items: [], total: 0, page: 1, size: 10, pages: 0 })
const openId = ref(null)
const detail = reactive({ loading: false, trace: null })

async function load(page) {
  f.page = page || 1
  try {
    const params = new URLSearchParams()
    Object.keys(f).forEach(k => { if (f[k] !== '' && f[k] != null) params.set(k, f[k]) })
    const res = await api.conversations(params.toString())
    Object.assign(data, res)
  } catch (e) {
    data.available = false
  }
}
function reset() {
  Object.assign(f, { start: '', end: '', visitor_id: '', session_id: '', scene: '', intent: '', q: '', page: 1 })
  load(1)
}
async function toggle(id) {
  if (openId.value === id) { openId.value = null; return }
  openId.value = id
  detail.loading = true
  detail.trace = null
  try {
    const res = await api.conversationDetail(id)
    detail.trace = res.trace || null
  } finally {
    detail.loading = false
  }
}
function sceneName(s) { return ({ chitchat: '闲聊', query: '业务查询', clarify: '澄清' })[s] || s || '—' }
function short(v) { return v ? String(v).slice(0, 8) : '—' }
function fmtTime(v) { return v ? String(v).slice(0, 19) : '—' }
function pretty(v) { return typeof v === 'string' ? v : JSON.stringify(v, null, 1) }
function goto(v) { window.dispatchEvent(new CustomEvent('cs-goto', { detail: v })) }
onMounted(() => load(1))
</script>

<style scoped>
.cv-wrap{height:100%;display:flex;flex-direction:column;min-height:0;overflow:auto;padding:0 2px}
.cv-filter{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
.cv-filter input,.cv-filter select{height:30px;padding:0 8px;border:1px solid var(--color-border);border-radius:var(--radius);font-size:var(--font-size-aux);background:var(--color-bg);color:var(--color-text)}
.cv-filter input{width:130px}
.cv-unavailable{padding:12px;background:rgba(227,77,89,.08);color:var(--color-danger);border-radius:var(--radius);margin-bottom:8px}
.cv-table{width:100%;font-size:var(--font-size-aux)}
.cv-table td,.cv-table th{padding:7px 8px;text-align:left;white-space:nowrap}
.cv-row{cursor:pointer}
.cv-row:hover{background:var(--color-bg-hover)}
.mono{font-family:var(--font-mono);color:var(--color-text-secondary)}
.ellip{max-width:180px;overflow:hidden;text-overflow:ellipsis}
.tag{display:inline-block;padding:2px 7px;border-radius:var(--radius-pill);background:var(--color-primary-bg);color:var(--color-primary)}
.mini{padding:2px 8px;border:1px solid var(--color-border);border-radius:var(--radius-sm);background:var(--color-bg);cursor:pointer;font-size:var(--font-size-aux)}
.cv-detail-row td{white-space:normal;background:var(--color-bg-layout)}
.chain{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px;padding:8px}
.chain-node{padding:8px 10px;border:1px solid var(--color-border);border-radius:var(--radius);background:var(--color-bg)}
.chain-node b{display:block;font-size:var(--font-size-aux);color:var(--color-primary);margin-bottom:5px}
.chain-node div{font-size:var(--font-size-aux);color:var(--color-text-secondary);margin-top:3px}
.chain-node pre{margin:4px 0 0;padding:6px;background:var(--color-bg-layout);border-radius:var(--radius-sm);font-size:11px;white-space:pre-wrap;word-break:break-word;max-height:120px;overflow:auto;color:var(--color-text-secondary)}
.chain-trace{margin-top:5px}
.chain-trace summary{cursor:pointer;font-size:var(--font-size-aux);color:var(--color-text-tertiary)}
.cv-empty{text-align:center;color:var(--color-text-tertiary);padding:24px}
.cv-pager{display:flex;align-items:center;gap:8px;padding:10px 0;font-size:var(--font-size-aux);color:var(--color-text-secondary)}
.cv-pager select{height:30px;padding:0 6px;border:1px solid var(--color-border);border-radius:var(--radius);background:var(--color-bg)}
.cv-loading,.cv-pager span{margin-right:auto}
</style>
