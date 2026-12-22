<template>
  <div class="wrap">
    <header>
      <span class="head-avatar">{{ headAvatar }}</span>
      <span class="name">{{ botName }}</span>
      <span id="status">{{ status }}</span>
      <a class="home-link" href="/">首页</a>
    </header>
    <div id="msgs">
      <div v-for="(m, i) in messages" :key="i" class="row" :class="[m.role === 'user' ? 'user' : 'bot', m.trace && hasTrace(m.trace) ? 'with-trace' : '']">
        <div class="bubble">{{ m.text }}</div>
        <div v-if="m.options && m.options.length" class="options">
          <button v-for="(o, oi) in m.options" :key="oi" class="opt" @click="chooseOption(o)">{{ o.label || o.value }}</button>
        </div>
        <details v-if="m.trace && hasTrace(m.trace)" class="trace">
          <summary>{{ traceSummary(m.trace) }}</summary>
          <div class="trace-body">
            <div v-for="(r, ri) in m.trace.rounds" :key="ri" class="trace-round">
              <div class="trace-h">第 {{ r.round }} 轮
                <span>模型 {{ r.model_ms != null ? r.model_ms + 'ms' : '—' }} · 本轮 {{ r.round_ms != null ? r.round_ms + 'ms' : '—' }}</span>
              </div>
              <div v-for="(inp, ii) in (r.input || [])" :key="ii" class="trace-sec">
                <div class="trace-lbl">输入 · {{ inp.role || '' }}</div>
                <pre class="trace-pre">{{ inp.content == null ? '' : String(inp.content) }}</pre>
              </div>
              <div v-if="r.output" class="trace-sec">
                <div class="trace-lbl">输出</div>
                <pre class="trace-pre">{{ r.output }}</pre>
              </div>
              <div v-for="(tc, ti) in (r.tool_calls || [])" :key="ti" class="trace-tool">
                <b>工具 · {{ tc.name }}{{ tc.ms != null ? ' · ' + tc.ms + 'ms' : '' }}</b>
                <div class="trace-sec"><div class="trace-lbl">参数</div><pre class="trace-pre">{{ pretty(tc.params == null ? {} : tc.params) }}</pre></div>
                <div class="trace-sec"><div class="trace-lbl">返回</div><pre class="trace-pre">{{ pretty(tc.result == null ? {} : tc.result) }}</pre></div>
              </div>
            </div>
            <div v-if="m.trace.usage" class="trace-usage">{{ usageText(m.trace.usage) }}</div>
          </div>
        </details>
      </div>
    </div>
    <div class="foot">
      <input type="text" id="input" v-model="draft" :placeholder="placeholder" @keydown.enter="send('text')">
      <button id="mic" class="mic" :class="{ on: voiceOn }" :disabled="!voiceSupported" :title="voiceSupported ? (voiceOn ? '停止录音' : '语音输入') : '浏览器不支持语音输入'" @click="toggleVoice">
        <svg viewBox="0 0 24 24"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4M8 22h8"/></svg>
      </button>
      <button id="send" :disabled="busy" @click="send('text')">发送</button>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, nextTick } from 'vue'
import { api } from '../api'
import { mountWidget } from '../widget'

const messages = ref([])
const draft = ref('')
const busy = ref(false)
const botName = ref('客服')
const headAvatar = ref('客')
const placeholder = ref('输入你的问题，回车发送')
const status = ref('')
const voiceSupported = !!(window.SpeechRecognition || window.webkitSpeechRecognition)
const voiceOn = ref(false)
let recognition = null
let history = []
let visitorId = ''
const entry = (location.pathname || '').toLowerCase().includes('admin') ? 'admin' : 'chat'

function ensureVisitor() {
  try {
    visitorId = localStorage.getItem('cw_visitor_id') || ''
    if (!visitorId) {
      visitorId = (window.crypto && crypto.randomUUID) ? crypto.randomUUID()
        : ('v' + Date.now().toString(36) + Math.random().toString(36).slice(2))
      localStorage.setItem('cw_visitor_id', visitorId)
    }
  } catch (e) { visitorId = 'anonymous' }
}

function toggleVoice() {
  if (!voiceSupported) return
  if (recognition) { recognition.stop(); recognition = null; voiceOn.value = false; return }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition
  const rec = new SR()
  rec.lang = 'zh-CN'
  rec.interimResults = false
  rec.maxAlternatives = 1
  rec.onresult = (e) => { draft.value = e.results[0][0].transcript || '' }
  rec.onerror = () => { voiceOn.value = false; recognition = null }
  rec.onend = () => { voiceOn.value = false; recognition = null }
  try { rec.start(); recognition = rec; voiceOn.value = true } catch (e) { voiceOn.value = false }
}

function hasTrace(t) { return !!(t && Array.isArray(t.rounds) && t.rounds.length) }
function pretty(v) { return JSON.stringify(v, null, 2) }
function traceSummary(t) {
  const toolCount = t.rounds.reduce((n, r) => n + (r.tool_calls ? r.tool_calls.length : 0), 0)
  return '查看链路 · ' + (t.total_ms != null ? t.total_ms + 'ms' : '—')
    + ' · ' + t.rounds.length + ' 轮 · ' + toolCount + ' 次工具'
}
function usageText(u) {
  return u.total != null
    ? ('Token · 输入 ' + (u.prompt == null ? '—' : u.prompt)
       + ' · 输出 ' + (u.completion == null ? '—' : u.completion) + ' · 合计 ' + u.total)
    : (u.note || 'Token · 接口未提供')
}
function scrollBottom() {
  nextTick(() => { const el = document.getElementById('msgs'); if (el) el.scrollTop = el.scrollHeight })
}

async function send(source, selectedOption) {
  const text = draft.value.trim()
  if (!text || busy.value) return
  busy.value = true
  draft.value = ''
  messages.value.push({ role: 'user', text })
  history.push({ role: 'user', content: text })
  const pending = { role: 'bot', text: '思考中…', pending: true }
  messages.value.push(pending)
  scrollBottom()
  try {
    const { data } = await api.chat(history, {
      visitor_id: visitorId, entry,
      input_source: source || 'text', selected_option: selectedOption || ''
    })
    const reply = data.reply || ('出错了：' + (data.error || '请求失败'))
    const idx = messages.value.indexOf(pending)
    if (idx >= 0) messages.value.splice(idx, 1)
    const options = (data.route && data.route.options) || []
    messages.value.push({ role: 'bot', text: reply, trace: data.trace, options })
    history.push({ role: 'assistant', content: reply })
  } catch (e) {
    const idx = messages.value.indexOf(pending)
    if (idx >= 0) messages.value.splice(idx, 1)
    messages.value.push({ role: 'bot', text: '连接失败：' + e.message })
  } finally {
    busy.value = false
    scrollBottom()
  }
}

function chooseOption(o) {
  draft.value = o.value || o.label || ''
  send('option', o.value || o.label || '')
}

onMounted(async () => {
  ensureVisitor()
  mountWidget()
  try {
    const cfg = await api.config()
    botName.value = cfg.bot_name || '客服'
    headAvatar.value = (cfg.bot_name || '客').charAt(0)
    placeholder.value = cfg.welcome || '输入你的问题，回车发送'
    document.title = cfg.bot_name || '产品咨询客服'
    messages.value.push({ role: 'bot', text: placeholder.value })
  } catch (e) {
    status.value = '配置加载失败：' + e.message
  }
})
</script>

<style scoped>
.wrap { max-width:760px; margin:0 auto; height:100vh; display:flex; flex-direction:column; background:#fff; }
header { padding:16px 20px; background:#fff; border-bottom:1px solid var(--ant-color-border-secondary); display:flex; align-items:center; gap:10px; flex:0 0 auto; }
.head-avatar { width:34px; height:34px; border-radius:50%; background:var(--ant-color-primary); color:#fff; display:flex; align-items:center; justify-content:center; font-weight:600; }
header .name { font-size:16px; font-weight:600; }
header #status { font-size:12px; color:var(--ant-color-text-tertiary); margin-left:auto; }
.home-link { font-size:13px; color:var(--ant-color-primary); text-decoration:none; }
#msgs { flex:1; overflow-y:auto; padding:20px; background:var(--color-bg-layout); }
.row { display:flex; margin-bottom:16px; }
.row.user { justify-content:flex-end; }
.bubble { max-width:78%; padding:10px 14px; border-radius:10px; line-height:1.65; white-space:pre-wrap; word-break:break-word; font-size:14px; }
.bot .bubble { background:#fff; border:1px solid var(--ant-color-border-secondary); border-top-left-radius:3px; }
.user .bubble { background:var(--ant-color-primary); color:#fff; border-top-right-radius:3px; }
.foot { padding:12px 18px; background:#fff; border-top:1px solid var(--ant-color-border-secondary); display:flex; gap:10px; flex:0 0 auto; }
#input { flex:1; min-width:0; padding:9px 13px; border:1px solid var(--ant-color-border); border-radius:var(--ant-radius); font-size:14px; outline:none; font-family:var(--ant-font); transition:all .2s; }
#input:focus { border-color:var(--ant-color-primary); box-shadow:0 0 0 2px var(--color-primary-bg); }
#send { padding:0 22px; background:var(--ant-color-primary); color:#fff; border:0; border-radius:var(--ant-radius); font-size:14px; cursor:pointer; font-family:var(--ant-font); }
#send:hover { background:var(--ant-color-primary-hover); }
#send:disabled { opacity:.55; cursor:not-allowed; }
.mic { width:38px; flex:0 0 38px; padding:0; border:1px solid var(--ant-color-border); border-radius:var(--ant-radius); background:#fff; color:var(--ant-color-text-secondary); cursor:pointer; display:flex; align-items:center; justify-content:center; }
.mic svg { width:17px; height:17px; fill:none; stroke:currentColor; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round; }
.mic.on { color:var(--ant-color-danger,#f54a45); border-color:var(--ant-color-danger,#f54a45); }
.mic:disabled { opacity:.4; cursor:not-allowed; }
.options { display:flex; flex-wrap:wrap; gap:6px; margin:-6px 0 16px; }
.opt { padding:5px 11px; border:1px solid var(--ant-color-primary); border-radius:var(--ant-radius-pill,999px); background:var(--color-primary-bg); color:var(--ant-color-primary); font-size:13px; cursor:pointer; }
.opt:hover { background:var(--ant-color-primary); color:#fff; }
.row.bot.with-trace { flex-direction:column; align-items:flex-start; }
.row.bot.with-trace .bubble { max-width:100%; }
.trace { width:min(480px,100%); margin-top:6px; border:1px solid var(--ant-color-border-secondary); border-radius:var(--ant-radius); overflow:hidden; background:var(--color-bg-layout); }
.trace>summary { cursor:pointer; padding:7px 11px; font-size:12px; color:var(--ant-color-text-secondary); list-style:none; display:flex; align-items:center; gap:8px; user-select:none; }
.trace>summary::-webkit-details-marker { display:none; }
.trace>summary::before { content:'▸'; font-size:11px; color:var(--ant-color-text-tertiary); transition:transform .15s; }
.trace[open]>summary::before { transform:rotate(90deg); }
.trace>summary:hover { background:var(--ant-color-bg-hover); }
.trace-body { padding:2px 11px 11px; border-top:1px solid var(--ant-color-border-secondary); }
.trace-round { padding:9px 0; border-bottom:1px solid var(--ant-color-border-secondary); }
.trace-round:last-child { border-bottom:0; }
.trace-h { font-size:12px; font-weight:600; color:var(--ant-color-primary); margin-bottom:6px; display:flex; gap:10px; flex-wrap:wrap; }
.trace-h span { font-weight:400; color:var(--ant-color-text-tertiary); }
.trace-sec { margin-top:6px; }
.trace-lbl { font-size:11px; color:var(--ant-color-text-tertiary); margin-bottom:3px; font-weight:600; }
.trace-pre { margin:0; padding:7px 9px; background:#fff; border:1px solid var(--ant-color-border-secondary); border-radius:var(--ant-radius-sm); font-size:11.5px; line-height:1.55; color:var(--ant-color-text-secondary); white-space:pre-wrap; word-break:break-word; max-height:150px; overflow:auto; font-family:ui-monospace,SFMono-Regular,Consolas,monospace; }
.trace-tool { padding:7px 9px; background:#fff; border:1px solid var(--ant-color-border-secondary); border-radius:var(--ant-radius-sm); margin-bottom:6px; }
.trace-tool b { font-size:11.5px; color:var(--ant-color-primary); }
.trace-usage { font-size:11px; color:var(--ant-color-text-tertiary); margin-top:6px; }
</style>
